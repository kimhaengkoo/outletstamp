#!/usr/bin/env python3
"""
아울렛 발도장 — 주요 아울렛 층별 매장 목록 모으기 (GitHub Actions 에서 주 1회 + 수동 실행)

공식 홈페이지에 공개된 '어느 매장이 몇 층(구역)에 있는지' 글자 정보만 모은다. 지도 그림은 모으지 않는다.
  - 신세계사이먼: premiumoutlets.co.kr  /api/store-category/brand-list, food-list (JSON)
  - 롯데:         lotteshopping.com     /store/floor (빌라·층 목록) → /store/floorDetailAjax (층별 매장)
  - 현대:         ehyundai.com          층별 안내 페이지 (층별 매장이 페이지 안에 있음, 타워존은 outletYN=Y)

결과: stores/<아울렛id>.json, stores/index.json
가져오기에 실패한 아울렛은 예전 파일을 그대로 둔다 (빈 목록으로 덮어쓰지 않음).
외부 라이브러리 없이 파이썬 기본 기능만 쓴다.
"""
import datetime
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stores')
# PC 브라우저 이름으로 받는다 (휴대폰 이름이면 롯데·현대가 모양이 다른 모바일 페이지로 보냄)
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/131.0 Safari/537.36 OutletStamp-store-list (+https://kimhaengkoo.github.io/outletstamp/)')

SS = 'https://www.premiumoutlets.co.kr'
LT = 'https://www.lotteshopping.com'
HD = 'https://www.ehyundai.com'

OUTLETS = [
    # id, 이름, 종류, 코드
    ('ss-01', '신세계사이먼 여주 프리미엄 아울렛', 'ss', '01'),
    ('ss-02', '신세계사이먼 파주 프리미엄 아울렛', 'ss', '02'),
    ('ss-03', '신세계사이먼 부산 프리미엄 아울렛', 'ss', '03'),
    ('ss-05', '신세계사이먼 시흥 프리미엄 아울렛', 'ss', '05'),
    ('ss-06', '신세계사이먼 제주 프리미엄 아울렛', 'ss', '06'),
    ('lt-0346', '롯데프리미엄아울렛 이천점', 'lt', '0346'),
    ('lt-0339', '롯데프리미엄아울렛 파주점', 'lt', '0339'),
    ('lt-0362', '롯데프리미엄아울렛 기흥점', 'lt', '0362'),
    ('lt-0406', '롯데프리미엄아울렛 의왕점', 'lt', '0406'),
    ('lt-0352', '롯데프리미엄아울렛 동부산점', 'lt', '0352'),
    ('lt-0331', '롯데프리미엄아울렛 김해점', 'lt', '0331'),
    ('lt-0343', '롯데아울렛 서울역점', 'lt', '0343'),
    ('lt-0350', '롯데몰 광명점', 'lt', '0350'),
    ('lt-0355', '롯데아울렛 광교점', 'lt', '0355'),
    ('lt-0360', '롯데아울렛 고양점', 'lt', '0360'),
    ('lt-0347', '롯데아울렛 고양터미널점', 'lt', '0347'),
    ('lt-0351', '롯데아울렛 구리점', 'lt', '0351'),
    ('lt-0342', '롯데아울렛 청주점', 'lt', '0342'),
    ('lt-0345', '롯데아울렛 부여점', 'lt', '0345'),
    ('lt-0361', '롯데몰 군산점', 'lt', '0361'),
    ('lt-0332', '롯데아울렛 광주수완점', 'lt', '0332'),
    ('lt-0021', '롯데아울렛 광주월드컵점', 'lt', '0021'),
    ('lt-0359', '롯데아울렛 남악점', 'lt', '0359'),
    ('lt-0337', '롯데아울렛 대구율하점', 'lt', '0337'),
    ('lt-0338', '롯데아울렛 이시아폴리스점', 'lt', '0338'),
    ('hd-B00172000', '현대프리미엄아울렛 김포점', 'hd', 'B00172000'),
    ('hd-B00174000', '현대프리미엄아울렛 송도점', 'hd', 'B00174000'),
    ('hd-B00177000', '현대프리미엄아울렛 대전점', 'hd', 'B00177000'),
    ('hd-B00178000', '현대프리미엄아울렛 SPACE 1', 'hd', 'B00178000'),
    ('hd-B00171000', '현대아울렛 가산점', 'hd', 'B00171000'),
    ('hd-B00173000', '현대아울렛 동대문점', 'hd', 'B00173000'),
    ('hd-B00175000', '현대아울렛 가든파이브점', 'hd', 'B00175000'),
    ('hd-B00176000', '현대아울렛 대구점', 'hd', 'B00176000'),
]

LAST = {}

PHONE = re.compile(r'0\d{1,2}-\d{3,4}-\d{4}|1\d{3}-\d{4}')


def get(url, referer=None, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9',
                'Accept': 'text/html,application/json;q=0.9,*/*;q=0.8',
                **({'Referer': referer} if referer else {}),
            })
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
                cs = r.headers.get_content_charset() or 'utf-8'
                text = data.decode(cs, errors='replace')
                LAST.update(url=r.geturl(), status=r.status, size=len(text),
                            title=(re.search(r'<title[^>]*>([^<]{0,80})', text, re.I) or [None, ''])[1].strip())
                return text
        except urllib.error.HTTPError as e:
            last = e
            LAST.update(url=url, status=e.code, size=0, title='')
            if e.code in (403, 404):
                break
            time.sleep(2 + i * 3)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
            time.sleep(2 + i * 3)
    raise RuntimeError(f'{url}: {last}')


# ---------------------------------------------------------------- 작은 HTML 나무 (html.parser)
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}


class Node:
    __slots__ = ('tag', 'attrs', 'kids', 'parent', 'text')

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.kids, self.parent, self.text = tag, dict(attrs), [], parent, []

    def cls(self):
        return (self.attrs.get('class') or '').split()

    def all(self):
        for k in self.kids:
            if isinstance(k, Node):
                yield k
                yield from k.all()

    def find_all(self, pred):
        return [n for n in self.all() if pred(n)]

    def find(self, pred):
        for n in self.all():
            if pred(n):
                return n
        return None

    def string(self):
        out = []
        for k in self.kids:
            out.append(k if isinstance(k, str) else k.string())
        return ' '.join(' '.join(out).split())


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('#root', {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag, [(k, v or '') for k, v in attrs], self.cur)
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.kids.append(Node(tag, [(k, v or '') for k, v in attrs], self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, d):
        if d.strip():
            self.cur.kids.append(d)


def parse(text):
    t = Tree()
    t.feed(text)
    t.close()
    return t.root


def has_cls(name):
    return lambda n: name in n.cls()


# ---------------------------------------------------------------- 층 이름 다듬기
def level_of(s):
    """'L1','1F','1층','B1','G','HIGH STREET (3층)' → '1F' / 'B1' / 'G' / None"""
    s = s.upper()
    m = re.search(r'\bB\s*(\d)', s)
    if m:
        return 'B' + m.group(1)
    m = re.search(r'\bL\s*(\d)', s) or re.search(r'(\d)\s*(?:F\b|층)', s)
    if m:
        return m.group(1) + 'F'
    if re.fullmatch(r'\s*G\s*', s) or re.search(r'\bG\b', s):
        return 'G'
    return None


ZONES = [('THE S MALL', 'S몰'), ('VILLAGE', 'VILLAGE'), ('NORTH', 'NORTH'), ('SOUTH', 'SOUTH'),
         ('WEST', 'WEST'), ('EAST', 'EAST'), ('스포츠관', '스포츠관'), ('테이스트빌리지', 'EAST')]


def ss_floor(area, code):
    a = (area or '').strip()
    au = a.upper()
    zone = None
    for key, name in ZONES:
        if key in au or key in a:
            zone = name
            break
    if not zone and code:
        zone = code.strip().upper() if code.strip().upper() in ('WEST', 'EAST', 'NORTH', 'SOUTH') else None
    lv = level_of(a)
    if zone and lv:
        return f'{zone} {lv}'
    return zone or lv or '기타'


def floor_key(label):
    """정렬: 구역 이름 → 아래층부터 (B2 < B1 < G < 1F < 2F …)"""
    parts = label.rsplit(' ', 1)
    zone, lv = (parts[0], parts[1]) if len(parts) == 2 and re.fullmatch(r'B\d|G|\d+F', parts[1]) else ('', label)
    if re.fullmatch(r'B(\d)', lv):
        n = -int(lv[1:])
    elif lv == 'G':
        n = 0.5
    elif re.fullmatch(r'\d+F', lv):
        n = int(lv[:-1])
    else:
        zone, n = label, 0
    return (zone, n)


# ---------------------------------------------------------------- 신세계사이먼
def fetch_ss(code):
    stores = []
    brands = json.loads(get(f'{SS}/api/store-category/brand-list?storeCode={code}', SS + '/'))
    for cat in brands:
        for b in cat.get('brandList') or []:
            if b.get('excluded'):
                continue
            name = (b.get('brandKorean') or b.get('brandEnglish') or '').strip()
            if not name:
                continue
            area = b.get('brandArea') or ''
            room = str(b.get('brandRoom') or '').strip()
            stores.append({
                'n': html.unescape(name), 'e': html.unescape((b.get('brandEnglish') or '').strip()),
                'f': ss_floor(area, b.get('brandAreaCode') or ''),
                'c': cat.get('categoryName') or '', 'a': ' '.join(x for x in (area, room and f'#{room}') if x),
                't': (b.get('brandTel') or '').strip('- '),
            })
    try:
        foods = json.loads(get(f'{SS}/api/store-category/food-list?language=ko&storeCode={code}', SS + '/'))
    except Exception as e:  # 식당 목록이 없어도 매장 목록은 씀
        print('  food-list 실패:', e)
        foods = []
    for f in foods:
        name = (f.get('name') or '').strip()
        if not name:
            continue
        area = f.get('fnbArea') or ''
        stores.append({
            'n': html.unescape(name), 'e': html.unescape((f.get('nameEnglish') or '').strip()),
            'f': ss_floor(area, ''), 'c': '식당·카페',
            'a': ' '.join(x for x in (area, f.get('option1') and f"#{f.get('option1')}") if x),
            't': (f.get('option2') or '').strip('- '),
        })
    return stores


# ---------------------------------------------------------------- 롯데
def fetch_lt(code):
    page_url = f'{LT}/store/floor?cstrCd={code}'
    root = parse(get(page_url))
    floors = []
    seen = set()
    for n in root.find_all(lambda n: 'data-cstrtowncd' in n.attrs and 'data-flrcd' in n.attrs and 'data-brndcd' not in n.attrs):
        key = (n.attrs['data-cstrtowncd'], n.attrs['data-flrcd'])
        if key in seen:
            continue
        seen.add(key)
        floors.append((n.attrs.get('data-cstrtownnm', '').strip(), key[0], key[1]))
    if not floors:
        raise RuntimeError('층 목록을 못 찾음')
    towns = {t for t, _, _ in floors}
    stores = []
    for town, tcd, fcd in floors:
        lv = level_of(fcd) or (f'{int(fcd)}F' if fcd.isdigit() else fcd)
        label = f'{town} {lv}' if len(towns) > 1 and town else lv
        url = f'{LT}/store/floorDetailAjax?cstrCd={code}&cstrTownCd={tcd}&flrCd={urllib.parse.quote(fcd)}'
        part = parse(get(url, page_url))
        for item in part.find_all(has_cls('__brand')):
            name = item.string()
            if not name:
                continue
            # 분류: 가장 가까운 category-type 조상, 작은 분류: 같은 묶음의 __item-title
            cat, sub, p = '', '', item.parent
            while p is not None:
                if not sub and '__item-wrap' in p.cls():
                    t = p.find(has_cls('__item-title'))
                    sub = t.string() if t else ''
                if 'category-type' in p.attrs and p.attrs['category-type'] != 'all':
                    cat = p.attrs['category-type']
                    break
                p = p.parent
            li = item.parent
            while li is not None and li.tag != 'li':
                li = li.parent
            tel = ''
            if li is not None:
                m = PHONE.search(li.string())
                tel = m.group(0) if m else ''
            stores.append({'n': name, 'f': label, 'c': sub or cat, 'a': '', 't': tel})
        time.sleep(0.4)
    return stores


# ---------------------------------------------------------------- 현대
def fetch_hd(code):
    base = f'{HD}/newPortal/outlet/DP/FG/FG000000_V.do?branchCd={code}'
    first = get(base)
    pages = [('', first)]
    if 'outletYN=Y' in first:                       # 타워존 같은 별관
        try:
            pages.append(('별관' if code == 'B00175000' else '타워존', get(base + '&outletYN=Y', base)))
        except Exception as e:
            print('  별관 실패:', e)
    stores = []
    main_names = None
    for zone, text in pages:
        root = parse(text)
        for tab in root.find_all(lambda n: n.attrs.get('id', '').startswith('tabContentFloor')):
            tit = tab.find(has_cls('guide_cont_tit'))
            if not tit:
                continue
            lv = level_of(tit.string().split(' ')[0]) or tit.string().split(' ')[0]
            label = f'{zone} {lv}' if zone else lv
            cat = ''
            for n in tab.all():
                if n.tag == 'h5':
                    cat = n.string()
                elif n.tag == 'strong' and 'brand' in n.cls():
                    li = n.parent
                    while li is not None and li.tag != 'li':
                        li = li.parent
                    tel = ''
                    if li is not None:
                        t = li.find(has_cls('tel'))
                        tel = t.string() if t else ''
                    if n.string():
                        stores.append({'n': n.string(), 'f': label, 'c': cat, 'a': '', 't': tel})
        names = {s['n'] for s in stores if s['f'].startswith(zone)} if zone else {s['n'] for s in stores}
        if zone and names == main_names:            # 별관 페이지가 본관과 똑같으면 버림
            stores = [s for s in stores if not s['f'].startswith(zone + ' ')]
        if not zone:
            main_names = names
        time.sleep(0.4)
    return stores


# ---------------------------------------------------------------- 모으기
def tidy(stores):
    seen, out = set(), []
    for s in stores:
        s = {k: v for k, v in s.items() if v}
        key = (s['n'], s.get('f'))
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    out.sort(key=lambda s: (floor_key(s.get('f', '')), s['n']))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec='minutes')
    idx_path = os.path.join(OUT, 'index.json')
    try:
        index = json.load(open(idx_path, encoding='utf-8'))
    except Exception:
        index = {'outlets': {}}
    only = set(sys.argv[1:])
    failed = 0
    for oid, name, kind, code in OUTLETS:
        if only and oid not in only:
            continue
        print(f'{oid} {name} …', flush=True)
        try:
            raw = {'ss': fetch_ss, 'lt': fetch_lt, 'hd': fetch_hd}[kind](code)
            stores = tidy(raw)
            if len(stores) < 5:
                raise RuntimeError(f'매장이 너무 적음 ({len(stores)})')
            floors = sorted({s['f'] for s in stores if s.get('f')}, key=floor_key)
            path = os.path.join(OUT, f'{oid}.json')
            old = None
            try:
                old = json.load(open(path, encoding='utf-8'))
            except Exception:
                pass
            same = old and old.get('stores') == stores and old.get('floors') == floors
            data = {'id': oid, 'name': name, 'checked': now, 'updated': old['updated'] if same else now,
                    'floors': floors, 'stores': stores}
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
            index['outlets'][oid] = {'name': name, 'count': len(stores), 'floors': floors,
                                     'updated': data['updated'], 'checked': now, 'ok': True}
            print(f'  매장 {len(stores)}곳, 층·구역 {floors}' + (' (바뀐 것 없음)' if same else ' (갱신)'))
        except Exception as e:
            failed += 1
            print('  실패:', e, '| 마지막 응답:', LAST)
            index['outlets'].setdefault(oid, {'name': name})
            index['outlets'][oid].update({'ok': False, 'error': (str(e) + ' | ' + json.dumps(LAST, ensure_ascii=False))[:400], 'checked': now})
    index['checked'] = now
    with open(idx_path, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    print(f'끝: 실패 {failed}곳')


if __name__ == '__main__':
    main()
