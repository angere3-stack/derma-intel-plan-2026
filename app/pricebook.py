"""멜로우 수가표 PDF를 읽어 항목 표로 바꾼다.

읽는 순서
1) PDF의 글자를 위치, 글꼴, 크기와 함께 꺼낸다.
2) 같은 줄에 붙어 있는 같은 글꼴끼리 이어 '덩어리'로 만든다.
3) 덩어리를 분류 제목 / 시술 이름 / 구분(1회, 국산, 1cc ...) / 가격으로 나눈다.
4) 가격마다 자기 시술 이름과 구분을 찾아 표의 한 줄로 만든다.
5) PDF 안의 가격 숫자를 하나도 빠뜨리지 않았는지 스스로 검사한다.
"""
import re
from collections import Counter
from dataclasses import dataclass, field

from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LTContainer

PRICE = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3})+(?!\d)")
CLINIC = "멜로우피부과의원"


@dataclass
class Run:
    """같은 줄, 같은 글꼴로 이어진 글자 덩어리"""
    chars: list                                       # [(글자, 왼쪽, 오른쪽)]
    y: float                                          # 위에서부터 잰 글자 밑줄 높이
    size: float
    weight: str                                       # black, bold, semi, medium, header, light
    price: int = 0
    used: bool = False
    marks: list = field(default_factory=list)

    @property
    def text(self): return re.sub(r"\s+", " ", "".join(c[0] for c in self.chars)).strip()
    @property
    def x0(self): return self.chars[0][1]
    @property
    def x1(self): return self.chars[-1][2]
    @property
    def cx(self): return (self.x0 + self.x1) / 2

    def cut(self, a, b, price=0):
        part = self.chars[a:b]
        while part and part[0][0].isspace(): part = part[1:]
        while part and part[-1][0].isspace(): part = part[:-1]
        return Run(part, self.y, self.size, self.weight, price) if part else None


def _weight(font):
    f = font.lower()
    if "black" in f: return "black"
    if "semibold" in f: return "semi"
    if "bold" in f or "neoh" in f: return "bold"
    if "medium" in f: return "medium"
    if "thin" in f: return "header"                   # 보톡스 표의 '국산, 코어톡스' 머리글
    return "light"


def _chars(obj):
    if isinstance(obj, LTChar):
        yield obj
    elif isinstance(obj, LTContainer):
        for o in obj:
            yield from _chars(o)


def _runs(page):
    """한 쪽의 글자를 덩어리로 묶는다"""
    lines = {}
    for c in _chars(page):
        key = (c.fontname, round(c.size, 1), round(c.matrix[5]))
        near = next((k for k in (key, (key[0], key[1], key[2] - 1), (key[0], key[1], key[2] + 1)) if k in lines), key)
        lines.setdefault(near, []).append(c)
    runs = []
    for (font, size, _), cs in lines.items():
        cs.sort(key=lambda c: c.x0)
        y = page.height - sum(c.matrix[5] for c in cs) / len(cs)
        cur, last = [], None
        for c in cs:
            t = c.get_text()
            if t.isspace():
                if cur: cur.append((" ", c.x0, c.x1))
                continue
            if last is not None and c.x0 - last > 0.9 * size:   # 많이 떨어져 있으면 다른 덩어리
                runs.append(Run(cur, y, size, _weight(font)))
                cur = []
            elif last is not None and c.x0 - last > 0.28 * size and not cur[-1][0].isspace():
                cur.append((" ", last, c.x0))
            cur.append((t, c.x0, c.x1))
            last = c.x1
        if cur: runs.append(Run(cur, y, size, _weight(font)))
    for r in runs:
        while r.chars and r.chars[-1][0].isspace(): r.chars.pop()
    return [r for r in runs if r.chars]


def _split_prices(runs):
    """'300,000 / 800,000'처럼 가격이 섞인 덩어리를 가격 단위로 쪼갠다"""
    out = []
    for r in runs:
        raw = "".join(c[0] for c in r.chars)
        hits = list(PRICE.finditer(raw)) if r.weight in ("black", "semi", "bold") else []
        if not hits:
            out.append(r)
            continue
        pos = 0
        for h in hits:
            before = r.cut(pos, h.start())
            if before and before.text.strip("/ >"): out.append(before)
            p = r.cut(h.start(), h.end(), int(h.group().replace(",", "")))
            out.append(p)
            pos = h.end()
        tail = raw[pos:].strip()
        if "상이" in tail: out[-1].marks.append("크기에 따라 다름")
        elif tail and tail.strip("/원 "): out.append(r.cut(pos, len(r.chars)))
    return [r for r in out if r]


def _overlap(a, b, slack=3):
    return min(a.x1, b.x1) - max(a.x0, b.x0) > -slack


def _clean(s):
    s = re.sub(r"\s+", " ", s).strip(" *:>")
    if s.startswith("[") and s.endswith("]"): s = s[1:-1]
    s = re.sub(r"\s*([()+/,])\s*", lambda m: {"+": " + ", "/": " / ", ",": ", "}.get(m[1], m[1]), s)
    return re.sub(r"\)(?=[\w가-힣])", ") ", s).strip()


def _parse_page(page, num):
    runs = _split_prices(_runs(page))
    titles = sorted((r for r in runs if r.size >= 16 and r.weight == "bold"), key=lambda r: r.y)
    if not titles:
        return [], 0, [], []
    top = titles[0].y - 6
    body = [r for r in runs if r.y > top and r not in titles]
    prices = sorted((r for r in body if r.price), key=lambda r: (round(r.y / 4), r.x0))
    # '1140,000'이나 '30000'처럼 가격 글꼴인데 가격으로 읽히지 않은 숫자 (쉼표 오타). 조용히 빠뜨리지 않게 따로 모은다
    odd = [m for r in body if not r.price and r.weight in ("black", "semi", "bold") for m in re.findall(r"\d[\d,.]*\d", r.text) if len(re.sub(r"\D", "", m)) >= 4]
    names = [r for r in body if r.weight == "bold" and 10.8 <= r.size < 16 and not r.price]
    rows = lambda y, tol=8: [r for r in body if abs(r.y - y) <= tol]

    # 이름 오른쪽에 붙은 괄호 설명과 배지(여드름, 흉터 ...)를 이름에 합친다
    names.sort(key=lambda r: (r.y, r.x0))
    label, merged = {}, set()
    for n in names:
        if id(n) in merged: continue
        text, right = n.text, n.x1
        for r in sorted(rows(n.y, 5), key=lambda r: r.x0):
            if r is n or r.price or r.x0 < right - 2: continue
            gap = r.x0 - right
            badge = r.weight == "medium" and gap < 12
            joined = gap < 8 and (r.weight == "light" and r.text.startswith("(") or r.weight == "bold" and r.size == n.size)
            if not (badge or joined): break
            text += " " + (r.text.replace(" ", "") if badge else r.text)
            right = r.x1
            if joined: merged.add(id(r)); r.used = True
        label[id(n)] = (_clean(text), right)
    names = [n for n in names if id(n) not in merged and not n.text.startswith("*")]

    light = [r for r in body if r.weight == "light"]
    in_text = lambda r: any(abs(q.y - r.y) <= 3 and (abs(q.x1 - r.x0) < 4 or abs(r.x1 - q.x0) < 4) for q in light)
    quals = [r for r in body if not r.price and not r.used and 9 <= r.size <= 11 and r.weight in ("semi", "header", "black")
             and len(r.text) <= 18 and "성분" not in r.text and not in_text(r)]
    vat = "별도" if any("VAT" in r.text and "별도" in r.text for r in runs) else \
          "포함" if any("VAT" in r.text and "포함" in r.text for r in runs) else ""
    title_of = lambda r: next((t for t in reversed(titles) if t.y <= r.y + 8), titles[0])

    def name_of(p):
        """가격이 속한 시술 이름: 같은 줄 왼쪽이 먼저, 없으면 바로 위 줄"""
        t = title_of(p)
        same = [n for n in names if abs(n.y - p.y) <= 8 and n.x0 < p.x0 and title_of(n) is t]
        if same: return max(same, key=lambda n: n.x0)
        above = [n for n in names if n.y < p.y and title_of(n) is t]
        if not above: return None
        y = max(n.y for n in above)
        line = [n for n in above if y - n.y <= 8]
        return min(line, key=lambda n: abs(n.cx - p.cx))

    owner = {id(p): name_of(p) for p in prices}
    priced = {id(n) for n in owner.values() if n}
    # 가격 없이 '1cc' 같은 머리글만 있는 이름은 아래 항목들의 묶음 제목이다 (예: 코 필러)
    groups = [n for n in names if id(n) not in priced and
              (n.text.startswith("멜로우 솔루션") or any(abs(q.y - n.y) <= 8 and q.x0 > n.x1 for q in quals))]

    def left_of(p):
        """가격 바로 왼쪽의 구분. 사이에 다른 가격이 있으면 없는 것으로 본다"""
        n = owner[id(p)]
        edge = label[id(n)][1] if n and abs(n.y - p.y) <= 8 else (n.x0 - 70 if n else 0)
        row = [r for r in body if (r.price or r in quals) and abs(r.y - p.y) <= 8 and edge - 2 <= r.x0 < p.x0 and r is not p]
        near = max(row, key=lambda r: r.x0) if row else None
        return near if near is not None and not near.price else None

    def header_of(p, own):
        """가격 위쪽에 있는 열 머리글"""
        n, t = owner[id(p)], title_of(p)
        best = None
        for q in quals:
            if q.y > p.y - 8 or title_of(q) is not t and abs(q.y - t.y) > 8 or not _overlap(q, p): continue
            if any(r.price and abs(r.y - q.y) <= 8 and 0 < r.x0 - q.x1 < 30 for r in body): continue   # 다른 가격의 구분
            on_name = [m for m in names if abs(m.y - q.y) <= 8 and m.x0 < q.x0]
            if on_name and on_name[-1] is not n and on_name[-1] not in groups: continue               # 다른 시술의 머리글
            if best is None or q.y > best.y: best = q
        if best is None or n is None: return None
        inside = best.y >= n.y - 26                                                                   # 이름 근처나 안쪽
        return best if inside or not own else None

    items = []
    for p in prices:
        n, t = owner[id(p)], title_of(p)
        own = left_of(p)
        if own is not None and "추가 시" in own.text or n is None and own is None:
            opt = [r for r in body if not r.price and abs(r.y - p.y) <= 8 and r.x0 < p.x0 and r.weight == "semi"]
            text = " ".join(r.text for r in sorted(opt, key=lambda r: r.x0))
            base = label[id(n)][0] + " · " if n else ""
            items.append(dict(cat=_clean(t.text), grp="", name=base + _clean(text) or "이름 확인 필요", unit="추가", price=p.price,
                              vat=vat, note="추가 비용", page=num, _y=n.y if n else p.y, _x=n.x0 if n else p.x0))
            continue
        row = sorted((r for r in body if r.price and abs(r.y - p.y) <= 8 and owner[id(r)] is n), key=lambda r: r.x0)
        first = left_of(row[0]) if row else None
        shared = own is None and first is not None                         # '양쪽'처럼 줄 전체에 걸린 구분
        single = own is not None and len(row) > 1 and left_of(row[1]) is None
        head = header_of(p, own is not None and not single)
        name, parts = label[id(n)][0] if n else "이름 확인 필요", []
        for q in ((first if shared else own), head):
            s = _clean(q.text) if q is not None else ""
            if q is not None and q.text.startswith("[") and s[:2] == name[:2]: name, s = s, ""   # [리쥬란 힐러 2cc]
            if s and s not in parts: parts.append(s)
        grp = None
        for g in reversed(groups):
            if n is None or g.y >= n.y or title_of(g) is not t: continue
            if g.text.startswith("멜로우 솔루션"): grp = g if n.size < 12 else None
            else: grp = g if head is not None and abs(head.y - g.y) <= 8 else None
            if (g.text.startswith("멜로우 솔루션")) == (n.size < 12): break
        items.append(dict(cat=_clean(t.text), grp=label[id(grp)][0] if grp else "", name=name,
                          unit=" · ".join(parts), price=p.price, vat=vat, note=", ".join(p.marks), page=num,
                          _y=n.y if n else p.y, _x=n.x0 if n else p.x0))
    order = []
    for t in titles:
        part = [i for i in items if i["cat"] == _clean(t.text)]
        spots = {(round(i["_y"] / 8), i["_x"]) for i in part}
        two = sum(c == 2 for c in Counter(y for y, _ in spots).values()) >= 3
        order += sorted(part, key=lambda i: (i["_x"] > 220, i["_y"], i["_x"]) if two else (round(i["_y"] / 8), i["_x"]))
    return order, len(prices), [_clean(t.text) for t in titles], odd


def key_of(it):
    """판이 바뀌어도 같은 항목인지 알아보는 열쇠 (띄어쓰기 차이는 무시)"""
    return "|".join(re.sub(r"\s+", "", str(it.get(k) or "")) for k in ("cat", "grp", "name", "unit")).lower()


def parse_pdf(path):
    """수가표 PDF 한 부를 읽는다. 돌려주는 값: 항목 목록, 판 정보, 검사 결과"""
    items, found, texts, cats, odd = [], 0, [], [], []
    for num, page in enumerate(extract_pages(path, laparams=None), 1):
        texts.append("".join(c.get_text() for c in _chars(page)))
        got, n, titles, strange = _parse_page(page, num)
        odd += [f"{num}쪽 {s}" for s in strange]
        items += got
        found += n
        cats += titles
    whole = re.sub(r"\s+", "", "".join(texts))
    # 가격이 하나뿐인 항목의 '1회'는 기본 단위라 지운다
    count = Counter((i["cat"], i["grp"], i["name"]) for i in items)
    for i in items:
        if i["unit"] == "1회" and count[(i["cat"], i["grp"], i["name"])] == 1: i["unit"] = ""
        i["key"] = key_of(i)
        i.pop("_y"), i.pop("_x")
    ver = re.search(r"(V\d+)_?(20\d{2})(\d{2})(\d{2})", whole)
    dup = [k for k, c in Counter(i["key"] for i in items).items() if c > 1]
    problems = []
    if not whole:
        problems.append("글자가 들어 있지 않은 PDF입니다. 글꼴을 윤곽선으로 바꾸지 않은 PDF가 필요합니다.")
    elif CLINIC not in whole:
        problems.append("멜로우피부과의원 수가표가 아닌 것 같습니다.")
    if whole and not items: problems.append("가격을 하나도 찾지 못했습니다.")
    lost = [i for i in items if i["name"] == "이름 확인 필요"]
    if lost: problems.append(f"시술 이름을 찾지 못한 가격이 {len(lost)}개 있습니다.")
    if odd: problems.append(f"가격으로 읽지 못한 숫자가 {len(odd)}개 있습니다. 쉼표 위치를 확인해 주세요: {', '.join(odd[:3])}{' 등' if len(odd) > 3 else ''}")
    if dup: problems.append(f"같은 항목이 두 번 나온 곳이 {len(dup)}개 있습니다.")
    if items and not all(i["vat"] for i in items): problems.append("VAT 표기를 찾지 못한 쪽이 있습니다.")
    return dict(items=items, categories=list(dict.fromkeys(cats)), problems=problems, duplicates=dup, found=found,
                version=ver[1] if ver else "", date=f"{ver[2]}-{ver[3]}-{ver[4]}" if ver else "")


def compare(old, new):
    """이전 판과 새 판을 비교한다"""
    a, b = {i["key"]: i for i in old}, {i["key"]: i for i in new}
    changed = [dict(b[k], before=a[k]["price"]) for k in b if k in a and a[k]["price"] != b[k]["price"]]
    return dict(changed=changed, added=[b[k] for k in b if k not in a], removed=[a[k] for k in a if k not in b])


def odd_packages(items):
    """여러 번 묶음이 1회 가격보다 회당 비싼 항목을 찾는다 (수가표 오타 의심)"""
    single = {}
    out = []
    for i in items:
        m = re.search(r"(?:^|· )(\d+)회$", i["unit"])
        base = (i["cat"], i["grp"], i["name"], re.sub(r"(?:^|· )\d+회$", "", i["unit"]))
        if m and m[1] == "1": single[base] = i["price"]
        elif m and base in single and i["price"] / int(m[1]) > single[base]:
            out.append(dict(i, single=single[base], per=round(i["price"] / int(m[1]))))
    return out
