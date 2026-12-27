"""주변 병원 홈페이지 확인.

1) robots.txt가 허용하는 공개 페이지만, 한 시간에 한 번 읽는다. 거부 응답이 오면 물러난다.
2) 글자에서 비교 시술과 가격을 찾아 지금 값과 견준다. 같으면 확인일만 고친다.
3) 다르면 '확인 대기'에 올린다. 사람이 '반영'을 눌러야 비교에 쓰인다.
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
TREAT = re.compile(r"보톡스|필러|슈링크|울쎄라|써마지|리쥬란|쥬베룩|인모드|제모|토닝|스킨|부스터|점빼|점제거|주사|리프팅|스컬|레이저|관리|필링|패키지")
PERIOD = re.compile(r"(\d{1,2})\s*[./월]\s*(\d{1,2})\s*일?\s*(?:\([월화수목금토일]\))?\s*[~∼–-]\s*(?:20\d\d\s*[./년]\s*)?(\d{1,2})\s*[./월]\s*(\d{1,2})|(\d{1,2})\s*[./월]\s*(\d{1,2})\s*일?\s*(?:\([월화수목금토일]\))?\s*까지")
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


def lines(html):
    """화면에 보이는 글을 줄 단위로, 그림은 주소로 뽑는다"""
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript", "svg", "template", "iframe"]): t.decompose()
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
    imgs = sorted({urlsplit(i.get("src") or i.get("data-src") or "").path for i in soup.find_all("img")} - {""})
    links = [(a.get_text(" ", strip=True), a["href"]) for a in soup.find_all("a", href=True)]
    return out, imgs, links


def matches(words, text):
    """찾는말 규칙: 띄어쓰기는 '모두 포함', /는 '하나라도', !는 '있으면 제외'"""
    t = re.sub(r"\s+", "", text).lower()
    ok = bool(words)
    for w in words.lower().split():
        any_of = lambda s: any(x and x in t for x in s.split("/"))
        ok = ok and (not any_of(w[1:]) if w.startswith("!") else any_of(w))
    return ok


def find_prices(text, items):
    """줄 목록에서 시술마다 (이벤트가, 정가)를 찾는다. 이름 줄에 가격이 없으면 바로 아래 줄을 본다"""
    found = {}
    for n, line in enumerate(text):
        if not TREAT.search(line) or len(line) > 160: continue
        hit = [i for i in items if matches(i["찾는말"] or "", line)]
        if not hit: continue
        nums = money(line)
        for below in text[n + 1:n + 5]:
            if len(nums) >= 2 or TREAT.search(below) and not money(below): break
            if TREAT.search(below) and nums: break
            nums += money(below)
        if not nums: continue
        pair = (min(nums[:2]), max(nums[:2]) if len(nums) > 1 and max(nums[:2]) > min(nums[:2]) else None)
        for i in hit: found.setdefault(i["시술ID"], []).append(pair)
    return {k: min(v, key=lambda p: p[0]) + (len({p[0] for p in v}),) for k, v in found.items()}


def end_of(text):
    """이벤트 종료일. 페이지 안의 기간 표시가 하나로 모일 때만 쓴다"""
    t, ends = db.now().date(), set()
    for line in text:
        for m in PERIOD.finditer(line):
            mm, dd = (int(m[3]), int(m[4])) if m[3] else (int(m[5]), int(m[6]))
            for y in (t.year, t.year + 1):
                try: d = date(y, mm, dd)
                except ValueError: break
                if d >= t - timedelta(days=45): ends.add(d.isoformat()); break
    return ends.pop() if len(ends) == 1 else None


def vat_of(text):
    s = re.sub(r"\s+", "", " ".join(text)).lower()
    a, b = bool(re.search(r"(vat|부가세|부가가치세)[^가-힣]{0,3}별도", s)), bool(re.search(r"(vat|부가세|부가가치세)[^가-힣]{0,3}포함", s))
    return "별도" if a and not b else "포함" if b and not a else "미표기"


# ── 한 병원 확인 ───────────────────────────────────────────
def _page(cid, url):
    """한 페이지를 읽어 (줄, 그림, 링크)를 돌려준다. 읽지 않아야 하면 None"""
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
    got = lines(r.content[:3_000_000])
    readable = sum(len(re.findall(r"[가-힣]", s)) for s in got[0]) >= 200
    note("확인" if readable else "글자 없음", 실패=0)
    return got, old


def clinic(c):
    """병원 한 곳의 첫 화면과 이벤트·가격 페이지를 읽고 달라진 점을 '확인 대기'에 올린다"""
    cid, home = c["병원ID"], c["홈페이지"]
    items = db.rows("SELECT * FROM 시술 WHERE 사용=1 AND 찾는말<>''")
    todo, seen, all_text, news, whole = [home] + [u for u in (c["감시주소"] or "").split() if u], [], [], [], True
    delay = max(2.0, float(robots(home).crawl_delay(ROBOT) or 0))
    while todo and len(seen) < 5:
        url = todo.pop(0)
        if url in seen: continue
        if seen: time.sleep(min(delay, 20))
        seen.append(url)
        got, old = _page(cid, url)
        if not got:
            whole = whole and not (old and old["줄"])           # 전에 읽던 페이지를 이번에 못 읽었으면 '사라짐'을 따지지 않는다
            continue
        text, imgs, links = got
        if url == home:                                        # 첫 화면에서 이벤트·가격 메뉴를 찾아 함께 본다
            for name, href in links:
                u = urljoin(url, href).split("#")[0]
                if urlsplit(u).netloc == urlsplit(home).netloc and (MENU.search(name) or MENU.search(href)) and u not in todo + seen and len(todo) < 3: todo.append(u)
        all_text += text
        keep = [re.sub(r"\bD\s*-\s*\d+|\d+:\d\d:\d\d", "", s)[:140] for s in text if money(s) or PERIOD.search(s) or re.search(r"진료|휴진|점심", s) and re.search(r"\d", s)]
        keep = list(dict.fromkeys(keep))[:400]
        if old and old["줄"] is not None:
            a, b = json.loads(old["줄"]), json.loads(old["그림"] or "[]")
            plus, minus, pics = [s for s in keep if s not in a], [s for s in a if s not in keep], [i for i in imgs if i not in b]
            if plus or minus or pics: news.append((url, plus, minus, pics))
        db.run("UPDATE 페이지 SET 줄=?, 그림=? WHERE 주소=?", json.dumps(keep, ensure_ascii=False), json.dumps(imgs[:400]), url)
    if not all_text: return 0
    return _prices(c, items, all_text, seen, whole) + _others(c, items, news)


def _prices(c, items, text, urls, whole=True):
    """찾은 가격을 지금 값과 견준다"""
    cid, vat, end, made = c["병원ID"], vat_of(text), end_of(text), 0
    found, names, same_new_end, cur_end = find_prices(text, items), {i["시술ID"]: i for i in items}, [], ""
    for iid, (event, regular, many) in found.items():
        cur = db.one("SELECT * FROM 가격 WHERE 병원ID=? AND 시술ID=? ORDER BY 번호 DESC LIMIT 1", cid, iid)
        name = " ".join(x for x in (names[iid]["기준"] if names[iid]["기준"] in ("국산", "앨러간") else "", names[iid]["이름"]) if x)
        if cur and cur["이벤트가"] == event:
            db.run("UPDATE 가격 SET 확인일=? WHERE 번호=?", db.today(), cur["번호"])
            if end and end != cur["종료일"] and end >= db.today(): same_new_end.append(iid); cur_end = cur["종료일"] or cur_end
            continue
        info = dict(시술ID=iid, 이벤트가=event, 정가=regular, VAT=vat if vat != "미표기" or not cur else cur["VAT"], 종료일=end, 조건=cur["조건"] if cur else "", 여럿=many)
        made += _propose(c, name, f"{cur['이벤트가']:,}원" if cur and cur["이벤트가"] else "", f"{event:,}원", info, urls[0])
    if same_new_end:
        until = lambda d: f"{int(d[5:7])}월 {int(d[8:])}일까지" if d else ""
        made += _propose(c, "이벤트 기간", until(cur_end), f"{until(end)} (가격이 그대로인 시술 {len(same_new_end)}개)", dict(시술목록=same_new_end, 종료일=end), urls[0])
    before = {k for r in db.rows("SELECT 찾은가격 FROM 페이지 WHERE 병원ID=? AND 찾은가격 IS NOT NULL", cid) for k in json.loads(r["찾은가격"])}
    for iid in before - set(found) if whole else ():            # 전에는 읽혔는데 이번에 사라진 가격
        cur = db.one("SELECT * FROM 가격 WHERE 병원ID=? AND 시술ID=? ORDER BY 번호 DESC LIMIT 1", cid, iid)
        if iid in names and cur and cur["이벤트가"]: made += _propose(c, names[iid]["이름"], f"{cur['이벤트가']:,}원", "페이지에서 사라짐", dict(시술ID=iid, 이벤트가=None), urls[0])
    db.run("UPDATE 페이지 SET 찾은가격=? WHERE 주소=?", json.dumps(sorted(set(found) | (set() if whole else before))), urls[0])
    return made


def _propose(c, what, before, after, info, url):
    """'확인 대기' 한 건을 만든다. 같은 내용이 이미 있거나 사람이 무시한 값이면 만들지 않는다"""
    last = db.one("SELECT * FROM 변경이력 WHERE 병원ID=? AND 항목=? ORDER BY 번호 DESC LIMIT 1", c["병원ID"], what)
    if last and last["새값"] == after and last["상태"] in ("대기", "무시"): return 0
    if last and last["상태"] == "대기": db.run("UPDATE 변경이력 SET 상태='지난값' WHERE 번호=?", last["번호"])
    db.add("변경이력", 시각=db.stamp(), 병원ID=c["병원ID"], 항목=what, 이전값=before, 새값=after, 주소=url, 상태="대기", 자료=json.dumps(info, ensure_ascii=False))
    return 1


def _others(c, items, news):
    """비교 시술이 아닌 문구나 그림이 바뀐 것은 한 건으로 묶어 알린다"""
    plus = [s for n in news for s in n[1] if not any(matches(i["찾는말"], s) for i in items) and not (PERIOD.search(s) and not money(s) and end_of([s]))]      # 기간만 적힌 줄은 '이벤트 기간'이 따로 알린다
    minus = [s for n in news for s in n[2] if not any(matches(i["찾는말"], s) for i in items)]
    pics = sum(len(n[3]) for n in news)
    if not (plus or minus or pics): return 0
    text = " / ".join(plus[:6]) or (f"새 그림 {pics}개" if pics else "문구가 지워짐")
    return _propose(c, "홈페이지 문구", " / ".join(minus[:6]), text[:600], dict(문구=True, 그림=pics), news[0][0])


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
