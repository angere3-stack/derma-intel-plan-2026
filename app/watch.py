"""주변 병원 홈페이지 확인.

1) robots.txt가 허용하는 공개 페이지만, 한 시간에 한 번 읽는다. 거부 응답이 오면 물러난다.
2) 화면을 '상품 칸'(이름과 가격이 함께 든 상자)으로 나눠 비교 시술과 같은 상품을 찾는다.
   묶음 상품, 용량·횟수·제조사가 다른 상품은 비교하지 않는다.
3) 지금 값과 같으면 확인일만 고친다. 다르면 '확인 대기'에 올리고, 사람이 '반영'을 눌러야 비교에 쓴다.
"""
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from urllib import robotparser
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Comment

from . import db
from .collect import fetch, log

ROBOT = "PageWatch"
INLINE = {"span", "b", "strong", "em", "i", "font", "small", "del", "s", "strike", "u", "sup", "sub", "mark", "ins", "label"}
MONEY = re.compile(r"(?<![\d,.])(?:(\d{1,3}(?:,\d{3})+)|(\d{4,8})(?=\s*원)|(\d{1,4}(?:\.\d{1,2})?)\s*만\s*(?:(\d)\s*천)?(?=\s*원|\s|$|[)~/+]))(?!\s*(?:명|회|개|건|샷|줄|cc|만|년))")
MENU = re.compile(r"이벤트|event|가격|price|비급여|수가", re.I)
PERIOD = re.compile(r"(\d{1,2})\s*[./월]\s*(\d{1,2})\s*일?\s*(?:\([월화수목금토일]\))?\s*[~∼–-]\s*(?:(?:20)?\d\d\s*[./년]\s*)?(\d{1,2})\s*[./월]\s*(\d{1,2})|(\d{1,2})\s*[./월]\s*(\d{1,2})\s*일?\s*(?:\([월화수목금토일]\))?\s*까지")
FILES = re.compile(r"\.(?:xlsx?|pdf|hwpx?|docx?|pptx?|zip|jpe?g|png|gif|webp|mp4)$", re.I)
# 용량과 횟수: '2cc', '300샷', '3회', '50유닛'
AMOUNT = re.compile(r"(\d+(?:\.\d+)?)\s*(cc|ml|만\s*줄|줄|샷|회|부위|병|바이알|vial|실린지|시린지|앰플|유닛|단위|u(?![a-z])|개(?!월)|포인트)", re.I)
UNIT = {"ml": "cc", "유닛": "u", "단위": "u", "바이알": "병", "vial": "병", "실린지": "병", "시린지": "병", "앰플": "병", "포인트": "개"}
SWAP = ({"cc", "병"}, {"개", "부위"})                              # 같은 것을 다르게 세는 단위. 서로 다르면 비교하지 않는다
# 상품 이름이 아니라 구분만 적힌 글: '국산 프리미엄', '1회', '얼굴 개당'
LABEL = re.compile(r"국산|수입|독일산?|영국산?|미국산?|프리미엄|정품|여성|남성|여자|남자|얼굴|바디|전체|부분|개당|기본|이벤트|할인|특가|정상가|정가|체험가|BEST|NEW|HOT|PICK|EVENT|SALE|[^가-힣A-Za-z]", re.I)
PRICE_WORD = re.compile(r"정가|할인가|이벤트가|판매가|회원가|원가|기존가|소비자가|최저가|할인|부터|VAT|부가세|별도|포함|만\s*원|원|[\d,.%↓▼→~\-–()\[\]/:*\s]", re.I)
BUTTON = re.compile(r"^(?:자세히.*|시술 ?담기|장바구니.*|선택 ?취소|더 ?보기.*|예약.*|상담.*|닫기|문의.*|[^가-힣A-Za-z]*)$")
TAX = {"별도": " +VAT"}                                            # 화면의 큰 숫자는 VAT 포함이라, 조건에 적는 홈페이지 가격에는 표시를 붙인다
# 아무나 받을 수 없는 가격
LIMIT = [(name, re.compile(p)) for name, p in (("첫 방문", r"첫\s*방문|신규\s*(?:고객|환자|회원)|웰컴"), ("카카오톡 친구", r"(?:카카오톡|카톡)\s*(?:플러스\s*)?친구"),
         ("금·토", r"(?<![가-힣])금\s*[,·/]?\s*토(?![가-힣]*(?:스|탈|닝))|금요일\s*[,·/]?\s*토요일|주말"), ("화·수·목", r"(?<![가-힣])화\s*[/·,]?\s*수\s*[/·,]?\s*목"), ("평일", r"평일\s*(?:한정|전용|이벤트|특가|할인)"))]
PRICED = re.compile(r" [\d,]+원$")
NOTHING = re.compile(r"[\d.,\s]*만?\s*원|[\d.\s]+%")                      # 정가를 안 적은 '0만원', 할인율 '50%'처럼 이름도 가격도 아닌 글
_robots, _lock = {}, threading.Lock()


# ── 접속 예절 ─────────────────────────────────────────────
def robots(url):
    """robots.txt를 하루 한 번 읽는다. 없으면 허용, 막혀 있거나 고장이면 접속하지 않는다"""
    u = urlsplit(url)
    root = f"{u.scheme}://{u.netloc}"
    hit = _robots.get(root)
    if hit and time.time() - hit[0] < 86400: return hit[1]
    rp = robotparser.RobotFileParser(root + "/robots.txt")
    r = fetch(root + "/robots.txt")
    if r.status_code in (401, 403) or r.status_code >= 500: rp.disallow_all = True
    elif r.status_code >= 400: rp.allow_all = True
    else: rp.parse(r.content.decode("utf-8", "replace").splitlines())
    rp.modified()
    _robots[root] = (time.time(), rp)
    return rp


def money(text):
    """글에서 가격을 찾는다: 9,900 / 15000원 / 9.9만원 / 1만 5천원"""
    out = []
    for m in MONEY.finditer(text):
        n = int(m[1].replace(",", "")) if m[1] else int(m[2]) if m[2] else round(float(m[3]) * 10000) + int(m[4] or 0) * 1000
        if 1000 <= n <= 30_000_000: out.append(n)
    return out


def read(html, url=""):
    """페이지 하나를 제목, 줄, 상품 칸, 그림 주소, 링크로 나누고 VAT 표시와 이벤트 종료일을 찾는다"""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True).split("|")[0] if soup.title else ""
    for t in soup(["script", "style", "noscript", "svg", "template", "iframe"]): t.decompose()
    text, found = lines(soup), cards(soup)
    inside = {s for c in found for s in (c["글"] or [[]])[0]}                # 상품 칸 안의 기간은 그 상품만의 것이라 페이지 전체 기간으로 보지 않는다
    return dict(주소=url, 제목=title, 줄=text, 칸=found, VAT=vat_of(text), 종료일=end_of([s for s in text if s not in inside]), 그림=sorted({urlsplit(i.get("src") or i.get("data-src") or "").path for i in soup.find_all("img")} - {""}),
                링크=[(a.get_text(" ", strip=True), a["href"]) for a in soup.find_all("a", href=True)])


def lines(soup):
    """화면에 보이는 글을 줄 단위로 뽑는다"""
    out, cur = [], []
    def flush():
        s = re.sub(r"\s+", " ", " ".join(cur)).strip()
        if s: out.append(s)
        cur.clear()
    def walk(node):
        for c in node.children:
            if isinstance(c, Comment): continue
            if isinstance(c, str): cur.append(str(c))
            elif c.name in INLINE: walk(c)
            else: flush(); walk(c); flush()
    walk(soup.body or soup)
    flush()
    return out


def cards(soup):
    """상품 칸을 찾는다: {값: [가격], 부터: 시작 가격인지, 글: [가까운 글, 그 바깥 글, ...]}

    안쪽 상자부터 바깥으로 나오면서, 가격을 처음 감싸는 상자의 글을 그 가격의 이름으로 삼는다.
    그래서 이름이 가격보다 위에 있든 아래에 있든 옆 상품과 섞이지 않는다."""
    def walk(node):                                                 # [("글", 줄) 또는 ("칸", [칸, ...])]
        seq, cur = [], []
        def flush():
            s = re.sub(r"\s+", " ", " ".join(cur)).strip(); cur.clear()
            if not s: return
            nums = money(s)
            if not nums:
                if not NOTHING.fullmatch(s): seq.append(("글", s))
                return
            label = re.sub(r"\s+", " ", re.sub(r"(?<![가-힣])원(?![가-힣])", " ", MONEY.sub(" ", s))).strip()
            seq.append(("칸", [dict(값=nums, 부터="부터" in s, 글=[[label]] if PRICE_WORD.sub("", label) else [])]))
        def go(n):
            for c in n.children:
                if isinstance(c, Comment): continue
                if isinstance(c, str): cur.append(str(c))
                elif c.name in INLINE and not any(getattr(k, "name", None) and k.name not in INLINE for k in c.children): go(c)
                else: flush(); seq.extend(walk(c))
        go(node); flush()
        return wrap(seq) if any(kind == "칸" for kind, _ in seq) else seq
    def wrap(seq):                                                  # 상자 하나를 닫는다: 안의 글을 가격 칸에 이름으로 붙인다
        runs = []
        for kind, v in seq:
            if not runs or runs[-1][0] != kind: runs.append((kind, []))
            box = runs[-1][1]
            if kind == "글": box.append(v); continue
            for c in v:
                if box and not c["글"] and not box[-1]["글"]: box[-1]["값"] += c["값"]; box[-1]["부터"] |= c["부터"]      # 정가와 이벤트가는 한 칸
                else: box.append(c)
        at, text_first = [i for i, r in enumerate(runs) if r[0] == "칸"], runs[0][0] == "글"
        for i in at:
            if len(at) == 1: near = [s for kind, v in runs if kind == "글" for s in v]
            else: j = i - 1 if text_first else i + 1; near = runs[j][1] if 0 <= j < len(runs) else []
            near = [s for s in near if not BUTTON.match(s) and len(s) <= 160]
            near = near[-8:] if text_first and len(at) > 1 else near[:8]
            for c in runs[i][1] if near else ():
                if len(c["글"]) < 5: c["글"].append(near)
        return [("칸", [c for i in at for c in runs[i][1]])]
    out = walk(soup.body or soup)
    return out[0][1] if out and out[0][0] == "칸" else []


def matches(words, text):
    """찾는말 규칙: 띄어쓰기는 '모두 포함', /는 '하나라도', !는 '있으면 제외'"""
    t = re.sub(r"\s+", "", text).lower()
    ok = bool(words)
    for w in words.lower().split():
        any_of = lambda s: any(x and x in t for x in s.split("/"))
        ok = ok and (not any_of(w[1:]) if w.startswith("!") else any_of(w))
    return ok


def amount(text):
    """'2cc 3회' → {'cc': {2.0}, '회': {3.0}},  '부위당' → {'부위': {1.0}}"""
    out = {u: {1.0} for u in re.findall(r"(?<!\d)(?<!\d )(부위|개|회)\s*당", text)}
    for n, u in AMOUNT.findall(text):
        u = re.sub(r"\s", "", u.lower()); out.setdefault(UNIT.get(u, u), set()).add(float(n))
    return out


def bundle(text):
    """'슈링크 300샷 + 주름보톡스'처럼 여러 시술을 묶은 이름인지. 'HB+'는 제품 이름, '3회 패키지'는 같은 시술 묶음이라 괜찮다"""
    s = re.sub(r"(?i)(hb)\s*[+＋](?!\s*[가-힣])|\d+\s*회\s*(?:패키지|세트)", r"\1", text)
    return bool(re.search(r"\S\s*[+＋]\s*\S|^\s*[+＋]|[+＋]\s*$|패키지|세트", s))


def named(text):
    """'국산 프리미엄', '1회'처럼 구분만 적힌 글이 아니라 상품 이름이 적혀 있는지"""
    return len(LABEL.sub("", AMOUNT.sub("", text))) > 1


def fit(item, card, page):
    """상품 칸이 비교 시술과 같은 상품이면 가격과 조건을, 아니면 None을 돌려준다"""
    need, text, deep = [w for w in item["찾는말"].split() if not w.startswith("!")], [], -1
    hits = lambda s: sum(matches(w, s) for w in need)
    for deep, level in enumerate(card["글"][:3]):
        text += sorted((s for s in level if s[0] not in "#※"), key=hits, reverse=True)      # 해시태그와 단서는 이름이 아니다
        if matches(" ".join(need), "|".join(text)): break
        if any(named(s) and not hits(s) for s in text): return None            # 다른 이름이 적혀 있으면 위 제목까지 올라가지 않는다
    else: return None
    if not matches(item["찾는말"], "|".join(text)) or any(bundle(s) for s in text if hits(s) or len(s) < 3): return None
    if len(set(card["값"])) > 2: return None                                # 가격이 셋 이상이면 어느 것인지 알 수 없다
    have = {}
    for s in text:                                                          # 용량과 횟수는 가격에 가까운 글, 그중 이름이 적힌 줄의 것을 먼저 믿는다
        for unit, n in amount(s).items(): have.setdefault(unit, n)
    if not have and "전체" not in "".join(text): return None                   # 수량 없이 '30,000원부터'만 적힌 대표 가격은 더 적은 용량의 값일 때가 많다
    want, each, notes = amount(f"{item['이름']} {item['기준']}"), "회당" in f"{item['이름']}{item['기준']}", []
    if each: want.pop("회", None)
    else: want.setdefault("회", {1.0})
    for unit, n in want.items():
        if unit in have:
            if not n & have[unit]: return None
        elif any(unit in g and g & set(have) for g in SWAP): return None
        elif n != {1.0}:                                                    # 1회, 1부위, 1개는 흔히 생략하지만 300샷, 3회가 없으면 다른 상품일 수 있다
            if unit != "cc" or "전체" not in "".join(text): return None
            notes.append("용량 표시 없음")
    times = max(have.get("회", {1.0})) if each else 1
    if card["부터"]: notes.append("'부터' 가격")
    near = [s for lv in card["글"][:deep + 1] for s in lv]                       # 조건은 상품 이름, 바로 바깥 제목, 안내 문구, 페이지 제목에서 찾는다
    for k, lv in enumerate(card["글"][deep + 1:]):
        if len(set(lv)) <= 4: near += [s for s in lv if k == 0 or re.search("적용|한정|혜택", s)]      # 글이 많으면 메뉴 목록이라 건너뛴다
    limit = [name for name, p in LIMIT if any(p.search(s) for s in near + [page["제목"]])]
    end = next((e for lv in card["글"][:deep + 1] for e in [end_of(lv)] if e), None) or page["종료일"]
    if end and end < db.today() and end != page["종료일"]: return None              # 이 상품의 이벤트 기간이 지났다
    vat = next((v for lv in card["글"] for v in [vat_of(lv)] if v != "미표기"), page["VAT"])
    if each and times > 1: notes.append(f"{times:.0f}회 {min(card['값']):,}원" + TAX.get(vat, ""))
    event, regular = round(min(card["값"]) / times), round(max(card["값"]) / times)
    return dict(이벤트가=event, 정가=regular if regular > event else None, 제한=limit, 참고=notes, VAT=vat, 종료일=end, 주소=page["주소"],
                상품=" · ".join(dict.fromkeys([s for s in text if not named(s)] + (sorted((s for s in text if hits(s) == len(need)), key=lambda s: not amount(s))[:1] or [s for s in text if hits(s)])))[:80])


def find_prices(pages, items):
    """시술마다 가격 하나를 고른다. 누구나 받는 가격을 앞세우고, 첫 방문처럼 조건이 붙은 더 싼 가격은 조건 글로 남긴다"""
    out = {}
    for it in items:
        rows = []
        for p in pages:
            for c in p["칸"]:
                if r := fit(it, c, p): c["비교"] = 1; rows.append(r)
        if not rows: continue
        open_to_all = [r for r in rows if not r["제한"]]
        best, low = min(open_to_all or rows, key=lambda r: r["이벤트가"]), min(rows, key=lambda r: r["이벤트가"])
        notes = ["·".join(best["제한"])] if best["제한"] else [f"{'·'.join(low['제한'])} {low['이벤트가']:,}원" + TAX.get(low["VAT"], "")] if low["이벤트가"] < best["이벤트가"] else []
        out[it["시술ID"]] = dict(best, 조건=", ".join(notes + best["참고"]), 여럿=len({r["이벤트가"] for r in open_to_all or rows}))
    return out


def name_of(card):
    """상품 칸의 이름. '1회', '국산'처럼 구분만 적혀 있으면 바깥 제목까지 붙인다"""
    out = []
    for deep, level in enumerate(card["글"][:3]):
        level = [s for s in level if s[0] not in "#※" and "님" not in s]        # '권**님이 예약했어요' 같은 남의 정보는 담지 않는다
        out = (level[:3] if not deep else [s for s in level if named(s)][:1]) + out
        if any(named(s) for s in out): return " · ".join(dict.fromkeys(out))
    return ""


def signs(page):
    """다음에 읽을 때 견줄 것. {'상품 이름 가격' 또는 기간·진료 안내 줄: 비교에 쓴 상품이면 1}"""
    tidy = lambda s, n: re.sub(r"\s+", " ", re.sub(r"\bD\s*-\s*\d+|\d+:\d\d:\d\d", "", s)).strip()[:n].strip()          # 남은 날짜·시간은 저절로 바뀐다
    out = {tidy(s, 140): 0 for s in page["줄"] if len(s) <= 120 and not s.startswith("오늘") and not money(s) and (PERIOD.search(s) or re.search(r"진료|휴진|점심", s) and re.search(r"\d", s))}
    for c in page["칸"]:
        if name := tidy(name_of(c), 80): key = f"{name} {min(c['값']):,}원"; out[key] = max(out.get(key, 0), c.get("비교", 0))
    return out


def end_of(text):
    """이벤트 종료일. 글 안의 기간이 하나로 모일 때만 쓴다. 해가 적혀 있지 않으면 오늘과 가장 가까운 해로 본다"""
    t, ends = db.now().date(), set()
    for line in text:
        for m in PERIOD.finditer(line):
            mm, dd = (int(m[3]), int(m[4])) if m[3] else (int(m[5]), int(m[6]))
            try: ends.add(min((date(y, mm, dd) for y in (t.year - 1, t.year, t.year + 1)), key=lambda d: abs(d - t)).isoformat())
            except ValueError: continue
    coming = {e for e in ends if e >= t.isoformat()} or ends
    return coming.pop() if len(coming) == 1 else None


def vat_of(text):
    s = re.sub(r"\s+", "", " ".join(text)).lower()
    a, b = bool(re.search(r"(vat|부가세|부가가치세)[^가-힣]{0,3}별도", s)), bool(re.search(r"(vat|부가세|부가가치세)[^가-힣]{0,3}포함", s))
    return "별도" if a and not b else "포함" if b and not a else "미표기"


# ── 한 병원 확인 ───────────────────────────────────────────
def _page(cid, url):
    """한 페이지를 읽어 나눈 것을 돌려준다. 읽지 않아야 하면 None"""
    old = db.one("SELECT * FROM 페이지 WHERE 주소=?", url)
    note = lambda result, **k: db.add("페이지", "INSERT OR REPLACE", **{**(old or dict(주소=url, 병원ID=cid, 줄=None, 그림=None, 실패=0, 찾은가격=None)), "확인시각": db.stamp(), "결과": result, "다음시각": None, **k})
    if old and old["다음시각"] and old["다음시각"] > db.stamp(): return None, old
    if not robots(url).can_fetch(ROBOT, url):
        note("막힘", 다음시각=(db.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"))
        return None, old
    r = fetch(url)
    if r.status_code in (401, 403, 429, 503):
        fails = (old or {}).get("실패", 0) + 1
        wait = int(r.headers["Retry-After"]) if r.headers.get("Retry-After", "").isdigit() else 0
        note("거부", 실패=fails, 다음시각=(db.now() + timedelta(seconds=max(wait, 21600 * fails))).strftime("%Y-%m-%d %H:%M:%S"))
        if fails >= 3:
            db.run("UPDATE 병원 SET 자동확인=0 WHERE 병원ID=?", cid)
            db.add("변경이력", 시각=db.stamp(), 병원ID=cid, 항목="홈페이지 자동 확인을 멈췄습니다", 이전값="", 새값="접속을 세 번 거부해 직접 입력으로 바꿨습니다", 주소=url, 상태="알림")
        return None, old
    if urlsplit(r.url).netloc != urlsplit(url).netloc and not robots(r.url).can_fetch(ROBOT, r.url):      # 다른 곳으로 넘어갔으면 그곳의 규칙도 따른다
        note("막힘", 다음시각=(db.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"))
        return None, old
    if r.status_code != 200 or "html" not in r.headers.get("Content-Type", "html"):
        note(f"오류 {r.status_code}", 실패=(old or {}).get("실패", 0) + 1)
        return None, old
    got = read(r.content[:3_000_000], url)
    readable = sum(len(re.findall(r"[가-힣]", s)) for s in got["줄"]) >= 200
    note("확인" if readable else "글자 없음", 실패=0)
    return got, old


def clinic(c):
    """병원 한 곳의 첫 화면과 이벤트·가격 페이지를 읽고 달라진 점을 '확인 대기'에 올린다"""
    cid, home = c["병원ID"], c["홈페이지"]
    items = db.rows("SELECT * FROM 시술 WHERE 사용=1 AND 찾는말<>''")
    todo, seen, pages, whole = [home] + (c["감시주소"] or "").split(), [], [], True
    explore = len(todo) == 1                                       # 볼 곳을 정해 두지 않은 병원만 메뉴를 따라간다
    delay = max(2.0, float(robots(home).crawl_delay(ROBOT) or 0))
    while todo and len(seen) < 10:
        url = todo.pop(0)
        if url in seen: continue
        if seen: time.sleep(min(delay, 20))
        seen.append(url)
        got, old = _page(cid, url)
        if not got:
            whole = whole and not (old and old["줄"])           # 전에 읽던 페이지를 이번에 못 읽었으면 '사라짐'을 따지지 않는다
            continue
        if url == home and explore:                            # 첫 화면에서 이벤트·가격 메뉴를 찾아 함께 본다
            for name, href in got["링크"]:
                u = urljoin(url, href).split("#")[0]
                if urlsplit(u).netloc == urlsplit(home).netloc and (MENU.search(name) or MENU.search(href)) and not FILES.search(urlsplit(u).path) and u not in todo + seen and len(todo) < 3: todo.append(u)
        pages.append(dict(got, 전=old))
    if not pages: return 0
    vat = {p["VAT"] for p in pages} - {"미표기"}
    for p in pages: p["VAT"] = next(iter(vat)) if len(vat) == 1 else p["VAT"]      # 한 페이지에만 적어 둔 병원이 많아, 서로 어긋나지 않으면 모든 페이지에 쓴다
    return _prices(c, items, pages, whole) + _others(c, pages)


def _prices(c, items, pages, whole=True):
    """찾은 가격을 지금 값과 견준다"""
    cid, home, made = c["병원ID"], c["홈페이지"], 0
    found, names, longer, cur_end = find_prices(pages, items), {i["시술ID"]: i for i in items}, {}, ""
    for iid, got in found.items():
        event, end = got["이벤트가"], got["종료일"]
        cur = db.one("SELECT * FROM 가격 WHERE 병원ID=? AND 시술ID=? ORDER BY 번호 DESC LIMIT 1", cid, iid)
        name = " ".join(x for x in (names[iid]["기준"] if names[iid]["기준"] in ("국산", "앨러간") else "", names[iid]["이름"]) if x)
        info = dict({k: got[k] for k in ("이벤트가", "정가", "종료일", "조건", "상품", "여럿")}, 시술ID=iid, VAT=got["VAT"] if got["VAT"] != "미표기" or not cur else cur["VAT"])
        if cur and cur["이벤트가"] == event:
            db.run("UPDATE 가격 SET 확인일=? WHERE 번호=?", db.today(), cur["번호"])
            if end and end != cur["종료일"] and end >= db.today(): longer.setdefault(end, []).append(iid); cur_end = cur["종료일"] or cur_end
            if whole and (cur["조건"] or "") != got["조건"] and "원" in (cur["조건"] or "") + got["조건"]:      # 비교 가격은 같아도 '첫 방문 1,900원'이 바뀌면 알린다
                made += _propose(c, name, cur["조건"] or "조건 없음", got["조건"] or "조건 없음", info, got["주소"])
            continue
        made += _propose(c, name, f"{cur['이벤트가']:,}원" if cur and cur["이벤트가"] else "", f"{event:,}원", info, got["주소"])
    for end, same in longer.items():
        until = lambda d: f"{int(d[5:7])}월 {int(d[8:])}일까지" if d else ""
        made += _propose(c, "이벤트 기간", until(cur_end), f"{until(end)} (가격이 그대로인 시술 {len(same)}개)", dict(시술목록=same, 종료일=end), found[same[0]]["주소"])
    before = {k for r in db.rows("SELECT 찾은가격 FROM 페이지 WHERE 병원ID=? AND 찾은가격 IS NOT NULL", cid) for k in json.loads(r["찾은가격"])}
    for iid in before - set(found) if whole else ():            # 전에는 읽혔는데 이번에 사라진 가격
        cur = db.one("SELECT * FROM 가격 WHERE 병원ID=? AND 시술ID=? ORDER BY 번호 DESC LIMIT 1", cid, iid)
        if iid in names and cur and cur["이벤트가"]: made += _propose(c, names[iid]["이름"], f"{cur['이벤트가']:,}원", "페이지에서 사라짐", dict(시술ID=iid, 이벤트가=None), cur["출처"] or home)
    db.run("UPDATE 페이지 SET 찾은가격=? WHERE 주소=?", json.dumps(sorted(set(found) | (set() if whole else before))), home)
    return made


def _propose(c, what, before, after, info, url):
    """'확인 대기' 한 건을 만든다. 같은 내용이 이미 있거나 사람이 무시한 값이면 만들지 않는다"""
    last = db.one("SELECT * FROM 변경이력 WHERE 병원ID=? AND 항목=? ORDER BY 번호 DESC LIMIT 1", c["병원ID"], what)
    if last and last["새값"] == after and last["상태"] in ("대기", "무시"): return 0
    if last and last["상태"] == "대기": db.run("UPDATE 변경이력 SET 상태='지난값' WHERE 번호=?", last["번호"])
    db.add("변경이력", 시각=db.stamp(), 병원ID=c["병원ID"], 항목=what, 이전값=before, 새값=after, 주소=url, 상태="대기", 자료=json.dumps(info, ensure_ascii=False))
    return 1


def _others(c, pages):
    """비교에 쓰지 않는 상품, 안내 문구, 그림이 바뀐 것을 한 건으로 묶어 알리고, 다음에 견줄 것을 적어 둔다"""
    load, file = lambda r: json.loads(r["줄"]) if r and (r["줄"] or "").startswith("{") else None, lambda path: path.rsplit("/", 1)[-1]
    saved = db.rows("SELECT 줄, 그림 FROM 페이지 WHERE 병원ID=?", c["병원ID"])
    known, drawn = {s for r in saved for s in load(r) or ()}, {file(i) for r in saved for i in json.loads(r["그림"] or "[]")}      # 그림은 파일 이름으로 견준다. 홈페이지를 고치면 폴더 이름만 바뀌기도 한다
    now = {p["주소"]: signs(p) for p in pages}
    every, plus, minus, pics = {s for d in now.values() for s in d}, {}, {}, {}
    for p in pages:
        url, old = p["주소"], load(p["전"])
        if old is not None:                                                 # 처음 읽은 페이지는 견줄 것이 없다
            plus.update({s: url for s, used in now[url].items() if s not in known and not used})
            minus.update({s: url for s, used in old.items() if s not in every and not used})
            pics.update({i: url for i in p["그림"] if file(i) not in drawn})
        db.run("UPDATE 페이지 SET 줄=?, 그림=? WHERE 주소=?", json.dumps(now[url], ensure_ascii=False), json.dumps(p["그림"]), url)
    was, text = dict(s.rsplit(" ", 1) for s in minus if PRICED.search(s)), []
    for s in plus:
        name, _, won = s.rpartition(" ")
        if PRICED.search(s): text.append(f"{name} {was.pop(name)} → {won}" if name in was else f"{s} (새 상품)")
        elif not (PERIOD.search(s) and end_of([s])): text.append(s)            # 기간은 '이벤트 기간'이 따로 알린다
    text += [f"새 그림 {len(pics)}개"] * bool(pics) + [f"{name} {won} (없어짐)" for name, won in was.items()] + [f"{s} (지워짐)" for s in minus if not PRICED.search(s) and not PERIOD.search(s)]
    if not text: return 0
    last = db.one("SELECT 자료 FROM 변경이력 WHERE 병원ID=? AND 항목='홈페이지 문구' AND 상태='대기' ORDER BY 번호 DESC LIMIT 1", c["병원ID"])
    text += [s for s in (json.loads(last["자료"]).get("목록", []) if last else []) if s not in text]          # 아직 안 본 것은 뒤에 이어 붙인다
    return _propose(c, "홈페이지 문구", "", " / ".join(text[:6])[:600] + (f" 외 {len(text) - 6}건" if len(text) > 6 else ""), dict(문구=True, 그림=len(pics), 목록=text[:100]), [*plus.values(), *pics.values(), *minus.values()][0])


def homes(force=False):
    """자동 확인을 켠 병원을 모두 읽는다. 서로 다른 홈페이지라 동시에 읽고, 같은 곳은 10분 안에 다시 읽지 않는다"""
    if not _lock.acquire(blocking=False): return "이미 확인하고 있습니다"
    try:
        todo, skipped = [], 0
        for c in db.rows("SELECT * FROM 병원 WHERE 자동확인=1 AND 비교=1 AND 홈페이지<>''"):
            last = db.one("SELECT max(확인시각) t FROM 페이지 WHERE 병원ID=?", c["병원ID"])["t"]
            if last and (db.now() - datetime.fromisoformat(last)).total_seconds() < 600: skipped += 1
            else: todo.append(c)
        def job(c):
            try: return clinic(c)
            except Exception as e:
                log.warning("홈페이지 %s: %s", c["병원ID"], e)
                return e
        with ThreadPoolExecutor(4) as pool: got = list(pool.map(job, todo))
        bad = [c["짧은이름"] for c, g in zip(todo, got) if isinstance(g, Exception)]
        new = sum(g for g in got if isinstance(g, int))
        if todo and len(bad) == len(todo): raise RuntimeError("홈페이지에 연결하지 못했습니다")
        text = f"{len(todo) - len(bad)}곳 확인, 바뀐 것 {new}건" if todo else f"{skipped}곳은 10분 안에 이미 확인해 다시 읽지 않았습니다"
        return text + (f", 연결 안 됨: {', '.join(bad)}" if bad else "")
    finally: _lock.release()


def settle(num, decision, who):
    """확인 대기 한 건을 반영하거나 무시한다"""
    r = db.one("SELECT * FROM 변경이력 WHERE 번호=? AND 상태='대기'", num)
    if not r: return
    info = json.loads(r["자료"] or "{}")
    if decision == "반영":
        for iid in info.get("시술목록", []):
            db.run("UPDATE 가격 SET 종료일=?, 확인일=? WHERE 번호=(SELECT max(번호) FROM 가격 WHERE 병원ID=? AND 시술ID=?)", info["종료일"], db.today(), r["병원ID"], iid)
        if info.get("시술ID"):
            db.add("가격", 병원ID=r["병원ID"], 시술ID=info["시술ID"], 이벤트가=info.get("이벤트가"), 정가=info.get("정가"), VAT=info.get("VAT") or "미표기", 조건=info.get("조건") or "", 종료일=info.get("종료일"),
                   출처=r["주소"], 확인일=db.today(), 등록=db.stamp(), 등록자=who)
    db.run("UPDATE 변경이력 SET 상태=?, 처리자=?, 처리시각=? WHERE 번호=?", decision, who, db.stamp(), num)
