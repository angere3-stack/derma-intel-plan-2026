"""차이 판정과 통계. 화면에 나오는 문장은 모두 아래 규칙 8개에서만 만들어진다."""
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from statistics import median

import holidays

from . import db, pricebook, seed

DAYS = "월화수목금토일"
ME = "mellow"
won = lambda n: f"{round(n):,}원"
span = lambda a, b: won(a) if a == b else f"{round(a):,}~{won(b)}"
mins = lambda s: int(s[:2]) * 60 + int(s[3:5])
load = lambda s: json.loads(s) if s else None
day_ko = lambda s: f"{int(s[5:7])}월 {int(s[8:10])}일"


def josa(word, pair="은는"):
    """받침에 맞는 조사를 붙인다: 유앤아이가, 톡스앤필이"""
    c = re.sub(r"[^가-힣0-9a-zA-Z]", "", word)[-1:] or "가"
    last = c in "013678" if c.isdigit() else c in "lmnrLMNR" if c.isascii() else (ord(c) - 0xAC00) % 28 > 0
    return word + (pair[0] if last else pair[1])


@lru_cache(8)
def _kr(year): return holidays.country_holidays("KR", years=year, language="ko")
def holiday(d): return (_kr(d.year).get(d) or "").replace("신정연휴", "신정") or None
def age(day): return (db.now().date() - date.fromisoformat(day[:10])).days if day else 9999


# ── 진료시간 ─────────────────────────────────────────────
def hours():
    """병원마다 요일별로 가장 나중에 넣은 진료시간"""
    out = defaultdict(dict)
    for r in db.rows("SELECT * FROM 진료시간 ORDER BY 번호"): out[r["병원ID"]][r["요일"]] = r
    return out


def open_state(h, lunch, now, off=None):
    if off: return dict(상태="휴진", 문구=f"{off} 휴진", 분=0)
    if h is None: return dict(상태="모름", 문구="시간 확인 필요", 분=0)
    if not h["시작"]: return dict(상태="휴진", 문구="오늘 휴진", 분=0)
    t, a, b = now.hour * 60 + now.minute, mins(h["시작"]), mins(h["마감"])
    if t < a: return dict(상태="진료 전", 문구=f"{h['시작']} 시작", 분=a - t)
    if t >= b: return dict(상태="마감", 문구=f"{h['마감']} 마감", 분=0)
    if lunch and now.weekday() < 5 and mins(lunch) <= t < mins(lunch[6:]): return dict(상태="점심", 문구=f"{lunch[6:]} 다시 시작", 분=mins(lunch[6:]) - t)
    return dict(상태="진료 중", 문구=f"{h['마감']}까지", 분=b - t)


def clinics(now):
    hs, off = hours(), holiday(now.date())
    pages = defaultdict(list)
    for p in db.rows("SELECT * FROM 페이지"): pages[p["병원ID"]].append(p)
    out = []
    for c in db.rows("SELECT * FROM 병원 WHERE 비교=1 ORDER BY 순서"):
        h = hs.get(c["병원ID"], {})
        today = h.get(now.weekday())
        if off and c["병원ID"] != ME: st = dict(상태="모름", 문구="공휴일 확인 필요", 분=0)
        else: st = open_state(today, c["점심"], now, off if c["병원ID"] == ME else None)
        seen = min((h[d]["확인일"] for d in h), default=None)
        page = max(pages[c["병원ID"]], key=lambda p: p["확인시각"] or "", default=None)
        out.append(dict(c, 지금=st, 시간=[[h[d]["시작"], h[d]["마감"]] if d in h else None for d in range(7)], 시간확인=seen,
                        오래됨=age(seen) > int(db.get("신선도_시간")), 확인=page and dict(시각=page["확인시각"], 결과=page["결과"])))
    return out


# ── 가격 ────────────────────────────────────────────────
def with_vat(p, vat):
    """비교용 가격. VAT 표기가 없으면 포함일 때와 별도일 때를 모두 낸다"""
    if vat == "별도": return round(p * 1.1), round(p * 1.1)
    if vat == "포함": return p, p
    return p, round(p * 1.1)


def price_state(r):
    t = db.today()
    if r["종료일"] and r["종료일"] < t: return "끝남"
    if r["시작일"] and r["시작일"] > t: return "예정"
    return "진행" if age(r["확인일"]) <= int(db.get("신선도_가격")) or r["종료일"] else "오래됨"


def judge(m, lo, hi, limit):
    """멜로우 가격 m을 상대 가격 lo~hi와 비교한다. 두 경우의 결론이 같을 때만 비쌈/저렴으로 본다"""
    big, small = round(m / lo - 1, 6), round(m / hi - 1, 6)          # 딱 10% 차이가 소수 오차로 '비쌈'이 되지 않게 한다
    if small > limit: return "비쌈"
    if big < -limit: return "저렴"
    return "비슷" if (big > limit) == (small > limit) and (big < -limit) == (small < -limit) else "VAT 확인"


def prices(limit=0.1):
    """시술마다 멜로우와 주변 병원의 가격을 VAT 포함으로 맞춰 비교한다"""
    names = {c["병원ID"]: c["짧은이름"] for c in db.rows("SELECT * FROM 병원 WHERE 비교=1")}
    latest = {}
    for r in db.rows("SELECT * FROM 가격 ORDER BY 번호"): latest[r["병원ID"], r["시술ID"]] = r
    book = db.current_book()
    listed = {i["key"]: i for i in db.book_items(book["판ID"])} if book else {}
    out = []
    for it in db.rows("SELECT * FROM 시술 WHERE 사용=1 ORDER BY 순서"):
        src, mine = listed.get(it["수가표키"]), None
        own = latest.get((ME, it["시술ID"]))
        if own and own["이벤트가"] and price_state(own) == "진행":
            mine = dict(표시=own["이벤트가"], 값=with_vat(own["이벤트가"], own["VAT"])[1], 근거="멜로우 이벤트" + (f", {day_ko(own['종료일'])}까지" if own["종료일"] else ""), 조건=own["조건"],
                        이벤트=True, 정가=own["정가"], VAT=own["VAT"], 시작=own["시작일"], 종료=own["종료일"], 마취=own["마취"], 관리=own["관리"])
        elif src:
            p, k = src["price"] * it["곱"], it["곱"]
            how = f" × {k:g}" if k > 1 else f" ÷ {round(1 / k)}" if k < 1 else ""
            mine = dict(표시=round(p), 값=with_vat(p, src["vat"])[1], 근거=f"수가표 {book['판']} {src['name']}{' ' + src['unit'] if src['unit'] else ''} {src['price']:,}원{how}", VAT=src["vat"])
        rivals = []
        for (cid, iid), r in latest.items():
            if iid != it["시술ID"] or cid == ME or cid not in names or not r["이벤트가"]: continue
            lo, hi = with_vat(r["이벤트가"], r["VAT"])
            st = price_state(r)
            rivals.append(dict(병원ID=cid, 이름=names[cid], 낮=lo, 높=hi, 표시=r["이벤트가"], 정가=r["정가"], VAT=r["VAT"], 조건=r["조건"], 시작=r["시작일"], 종료=r["종료일"],
                               출처=r["출처"], 확인일=r["확인일"], 마취=r["마취"], 관리=r["관리"], 상태=st, 비교=judge(mine["값"], lo, hi, limit) if mine and st == "진행" else ""))
        rivals.sort(key=lambda r: (r["상태"] != "진행", r["낮"]))
        live, stat = [r for r in rivals if r["상태"] == "진행"], None
        if live:
            stat = dict(곳=len(live), 최저=[live[0]["낮"], live[0]["높"]], 최저병원=live[0]["이름"], 중간=[median(r["낮"] for r in live), median(r["높"] for r in live)],
                        최고=[max(r["낮"] for r in live), max(r["높"] for r in live)])
            if mine:
                stat.update(비쌈=sum(r["비교"] == "비쌈" for r in live), 저렴=sum(r["비교"] == "저렴" for r in live), 순위=1 + sum(r["낮"] > mine["값"] for r in live),
                            배수=[mine["값"] / live[0]["높"], mine["값"] / live[0]["낮"]], 판정=judge(mine["값"], *stat["중간"], limit), 중간차=round((mine["값"] / ((stat["중간"][0] + stat["중간"][1]) / 2) - 1) * 100))
        out.append(dict(id=it["시술ID"], 분류=it["분류"], 이름=it["이름"], 기준=it["기준"], 수가표키=it["수가표키"], 곱=it["곱"], 찾는말=it["찾는말"], 끊김=bool(book and it["수가표키"] and not src),
                        멜로우=mine, 목록=rivals, 통계=stat))
    return out


def book_view():
    """수가표 화면에 쓰는 자료"""
    cur = db.current_book()
    wait = db.one("SELECT * FROM 수가표판 WHERE 상태='대기' ORDER BY 판ID DESC LIMIT 1")
    items = db.book_items(cur["판ID"]) if cur else []
    prev = db.one("SELECT * FROM 수가표판 WHERE 상태='지난판' ORDER BY 판ID DESC LIMIT 1")
    slim = lambda b: b and dict({k: b[k] for k in ("판ID", "파일", "판", "기준일", "올린시각", "올린사람", "항목수")}, 요약=load(b["요약"]))
    return dict(지금=slim(cur), 대기=slim(wait), 이전=slim(prev), 항목=[[i["cat"], i["grp"], i["name"], i["unit"], i["price"], i["note"], i["key"]] for i in items],
                의심=[dict(이름=f"{o['cat']} {o['name']}", 구분=o["unit"], 가격=o["price"], 회당=o["per"], 한번=o["single"]) for o in pricebook.odd_packages(items)],
                원본=bool(cur and (db.DATA / "수가표" / f"{cur['판ID']}.pdf").exists()))


# ── 상권 · 위치 · 앱 · 채널 ──────────────────────────────────
def market(place="POI050"):
    """서울시 실시간 자료: 지금 값, 최근 24시간, 같은 요일·시각의 4주 평균"""
    r = db.one("SELECT * FROM 상권기록 WHERE 장소=? ORDER BY 시각 DESC LIMIT 1", place)
    if not r: return None
    at, more = datetime.fromisoformat(r["시각"]), load(r["자료"]) or {}
    mid = (r["인구최소"] + r["인구최대"]) / 2
    ago = lambda **k: (at - timedelta(**k)).strftime("%Y-%m-%d %H:%M")
    day = db.rows("SELECT substr(시각,1,13)||':00' 시, avg(인구최소) 낮, avg(인구최대) 높 FROM 상권기록 WHERE 장소=? AND 시각>? GROUP BY 1 ORDER BY 1", place, ago(hours=24))
    week = db.rows("""SELECT CAST(strftime('%w',시각) AS INT) 요일, CAST(strftime('%H',시각) AS INT) 시, avg((인구최소+인구최대)/2.0) 평균, count(DISTINCT substr(시각,1,10)) 날
                      FROM 상권기록 WHERE 장소=? AND 시각>? AND substr(시각,1,10)<? GROUP BY 1,2""", place, ago(days=28)[:10], r["시각"][:10])
    grid = {((w["요일"] + 6) % 7, w["시"]): w for w in week}
    usual = grid.get((at.weekday(), at.hour))
    days = db.one("SELECT count(DISTINCT substr(시각,1,10)) n, min(시각) 처음 FROM 상권기록 WHERE 장소=?", place)
    return dict(장소=place, 시각=r["시각"], 혼잡도=r["혼잡도"], 낮=r["인구최소"], 높=r["인구최대"], 결제=r["결제수준"] and dict(수준=r["결제수준"], 건수=r["결제건수"], 낮=r["결제최소"], 높=r["결제최대"], 시각=r["결제시각"]),
                하루=[[d["시"][11:13], round(d["낮"]), round(d["높"])] for d in day], 예측=more.get("예측", []), 성별=more.get("성별"), 연령=more.get("연령"), 거주=more.get("거주"), 업종=more.get("업종", []),
                평소=usual and dict(평균=round(usual["평균"]), 주=usual["날"], 차이=round((mid / usual["평균"] - 1) * 100)), 요일별=[[round(grid[d, h]["평균"]) if (d, h) in grid else None for h in range(24)] for d in range(7)],
                기록일수=days["n"], 처음=days["처음"], 늦음=(db.now() - at).total_seconds() > 5400)


def places():
    out = []
    for p in db.rows("SELECT * FROM 위치 ORDER BY 기준 DESC, 위치ID"):
        last = lambda kind: db.one("SELECT 시각, 자료 FROM 위치기록 WHERE 위치ID=? AND 종류=? ORDER BY 번호 DESC LIMIT 1", p["위치ID"], kind)
        h, s = last("병원"), last("상가")
        out.append(dict(p, 병원=h and dict(load(h["자료"]), 시각=h["시각"]), 상가=s and dict(load(s["자료"]), 시각=s["시각"]), 상권=market(p["장소"]) if p["장소"] else None,
                        장소이름=next((n for c, n, *_ in seed.hotspots() if c == p["장소"]), None)))
    return out


def growth(records, field, days=28):
    """약 4주 전 기록과 견준 증가 수. 3주 넘게 떨어진 기록이 없으면 None"""
    now = next((r for r in reversed(records) if r[field] is not None), None)
    if not now: return None
    d0 = date.fromisoformat(now["날짜"][:10])
    old = [r for r in records if r[field] is not None and 21 <= (d0 - date.fromisoformat(r["날짜"][:10])).days <= 42]
    if not old: return None
    base = min(old, key=lambda r: abs((d0 - date.fromisoformat(r["날짜"][:10])).days - days))
    return dict(증가=now[field] - base[field], 부터=base["날짜"][:10])


def channels():
    """플랫폼마다 병원별 친구 수·평점·리뷰 수와 4주 증가"""
    names = {c["병원ID"]: c for c in db.rows("SELECT * FROM 병원 WHERE 비교=1 ORDER BY 순서")}
    by = defaultdict(list)
    for r in db.rows("SELECT * FROM 채널기록 ORDER BY 날짜, 번호"):
        if r["병원ID"] in names: by[r["플랫폼"], r["병원ID"]].append(r)
    order = list(seed.PLATFORMS) + sorted({k[0] for k in by} - set(seed.PLATFORMS))
    out = []
    for p in order:
        field, lines = "친구수" if p == "카카오톡" else "리뷰수", []
        for (q, cid), recs in by.items():
            if q != p: continue
            val = lambda f: next((r[f] for r in reversed(recs) if r[f] is not None), None)
            lines.append(dict(병원ID=cid, 이름=names[cid]["짧은이름"], 수=val(field), 평점=val("평점"), 만점=val("만점"), 확인일=recs[-1]["날짜"], 오래됨=age(recs[-1]["날짜"]) > int(db.get("신선도_채널")), 증가=growth(recs, field)))
        lines.sort(key=lambda r: -(r["수"] or 0))
        nums, me = [r["수"] for r in lines if r["수"] is not None], next((r for r in lines if r["병원ID"] == ME), None)
        out.append(dict(이름=p, 단위="명" if p == "카카오톡" else "개", 목록=lines, 통계=dict(곳=len(nums), 평균=round(sum(nums) / len(nums)), 순위=1 + sum(n > me["수"] for n in nums)) if me and me["수"] is not None and len(nums) > 1 else None))
    return out


def listings():
    """병원마다 피부 앱에 등록했는지, 이벤트를 몇 개 하는지. 가장 나중에 확인한 값을 쓴다"""
    last = {(r["병원ID"], r["플랫폼"]): r for r in db.rows("SELECT * FROM 입점 ORDER BY 번호")}
    old = int(db.get("신선도_입점"))
    slim = lambda r: r and dict(상태=r["상태"], 이벤트=r["이벤트"], 확인일=r["확인일"], 오래됨=age(r["확인일"]) > old)
    return dict(앱=seed.LISTED, 목록=[dict(병원ID=c["병원ID"], 이름=c["짧은이름"], 값=[slim(last.get((c["병원ID"], p))) for p in seed.LISTED])
                                  for c in db.rows("SELECT * FROM 병원 WHERE 비교=1 ORDER BY 순서")])


def apps():
    out = []
    for a in db.rows("SELECT * FROM 앱 ORDER BY 순서"):
        recs = db.rows("SELECT *, substr(시각,1,10) 날짜 FROM 앱기록 WHERE 앱ID=? ORDER BY 번호", a["앱ID"])
        out.append(dict(a, 지금=recs[-1] if recs else None, 증가=growth(recs, "평가수")))
    return sorted(out, key=lambda a: -((a["지금"] or {}).get("평가수") or 0))


def naver():
    out = []
    for c in db.rows("SELECT * FROM 병원 WHERE 비교=1 ORDER BY 순서"):
        r = db.one("SELECT * FROM 네이버기록 WHERE 병원ID=? ORDER BY 번호 DESC LIMIT 1", c["병원ID"])
        if r: out.append(dict(병원ID=c["병원ID"], 이름=c["짧은이름"], 글수=r["글수"], 최근글=r["최근글"], 관심도=load(r["관심도"]), 시각=r["시각"]))
    return sorted(out, key=lambda r: -(r["최근글"] or 0))


# ── 규칙 8개 → 문장 ─────────────────────────────────────────
def sentences(cl, pr, ch, mk):
    now, on = db.now(), {r["번호"]: r for r in db.rows("SELECT * FROM 규칙 WHERE 사용=1")}
    out, me = [], next(c for c in cl if c["병원ID"] == ME)
    rivals = [c for c in cl if c["병원ID"] != ME and not c["오래됨"]]

    def say(rule, grade, text, why, tab, key): out.append(dict(규칙=rule, 등급=grade, 문장=text, 근거=why, 탭=tab, 키=f"{rule}:{key}"))

    if 1 in on:
        n, d, off = on[1]["값"], now.weekday(), holiday(now.date())
        today = [(c, c["시간"][d]) for c in rivals if c["시간"][d] and c["시간"][d][0]]
        mine = me["시간"][d]
        if off: say(1, "알림", f"오늘은 공휴일({off})이라 멜로우는 쉽니다. 주변 병원은 공휴일 진료가 제각각이라 비교하지 않습니다.", [], "시간", f"off{now.date()}")
        elif mine and mine[0]:
            late = sorted((x for x in today if x[1][1] > mine[1]), key=lambda x: x[1][1], reverse=True)
            if len(late) >= n: say(1, "뒤처짐", f"오늘 {mine[1]} 마감 뒤에도 주변 {len(late)}곳이 진료합니다.", [[c["짧은이름"], f"{h[1]}까지"] for c, h in late], "시간", f"late{d}")
            slow = sorted((x for x in today if x[1][0] > mine[0]), key=lambda x: x[1][0], reverse=True)
            if len(slow) >= n: say(1, "앞섬", f"오늘 {mine[0]} 시작은 주변 {len(slow)}곳보다 빠릅니다.", [[c["짧은이름"], f"{h[0]} 시작"] for c, h in slow], "시간", f"early{d}")
        elif len(today) >= n: say(1, "뒤처짐", f"오늘 멜로우는 쉬지만 주변 {len(today)}곳은 진료합니다.", [[c["짧은이름"], "~".join(h)] for c, h in today], "시간", f"closed{d}")
    if 2 in on:
        done = [p for p in pr if p["멜로우"] and p["통계"]]
        title = lambda p: f"{p['기준']} {p['이름']}" if p["기준"] in ("국산", "앨러간") else p["이름"] + (f" {p['기준']}" if p["기준"].endswith("묶음") else "")
        why = lambda p: [title(p), f"멜로우 {won(p['멜로우']['값'])} · 최저 {span(*p['통계']['최저'])}"]
        high = sorted((p for p in done if p["통계"]["판정"] == "비쌈"), key=lambda p: -p["통계"]["배수"][0])
        low = sorted((p for p in done if p["통계"]["판정"] == "저렴"), key=lambda p: p["통계"]["배수"][0])
        if high: say(2, "비쌈", f"비교한 시술 {len(done)}개 중 {len(high)}개가 주변 보통 가격보다 비쌉니다.", [why(p) for p in high] + [["참고", "주변은 대부분 이벤트 가격이고, 멜로우는 수가표 가격입니다"]], "가격", "high")
        for p in high[:2]:
            s = p["통계"]
            x = f"{s['배수'][0]:.1f}" if f"{s['배수'][0]:.1f}" == f"{s['배수'][1]:.1f}" else f"{s['배수'][0]:.1f}~{s['배수'][1]:.1f}"
            say(2, "비쌈", f"{josa(title(p))} 멜로우 {won(p['멜로우']['값'])}, 가장 싼 {s['최저병원']} {span(*s['최저'])}입니다. {x}배 차이입니다.", [[r["이름"], span(r["낮"], r["높"]) + (f" · {r['조건']}" if r["조건"] else "")] for r in p["목록"] if r["상태"] == "진행"], "가격", f"high-{p['id']}")
        if low: say(2, "저렴", f"{josa(', '.join(title(p) for p in low))} 주변 보통 가격보다 저렴합니다." if len(low) <= 2 else f"시술 {len(low)}개는 주변 보통 가격보다 저렴합니다.", [why(p) for p in low], "가격", "low")
    if 3 in on:
        week = (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
        for r in db.rows("SELECT i.*, b.짧은이름 FROM 변경이력 i JOIN 병원 b USING(병원ID) WHERE i.상태='반영' AND i.처리시각>? AND i.자료 LIKE '%시술ID%' ORDER BY i.번호 DESC LIMIT 5", week):
            say(3, "알림", f"{josa(r['짧은이름'], '이가')} {r['항목']} 가격을 바꿨습니다. {r['이전값'] or '처음 확인'} → {r['새값']}", [["확인한 날", r["처리시각"][:10]]], "가격", f"chg{r['번호']}")
    if 4 in on:
        ends = defaultdict(list)
        for p in pr:
            for r in p["목록"]:
                if r["종료"] and -7 <= (left := -age(r["종료"])) <= on[4]["값"]: ends[r["병원ID"], r["이름"], r["종료"], left].append([f"{p['기준'] + ' ' if p['기준'] in ('국산', '앨러간') else ''}{p['이름']}", span(r["낮"], r["높"])])
        for (cid, name, end, left), why in sorted(ends.items(), key=lambda x: x[0][3]):
            when = "오늘" if left == 0 else "내일" if left == 1 else f"{left}일 뒤({day_ko(end)})"
            if left >= 0: say(4, "알림", f"{name} 이벤트 가격 {len(why)}개가 {when} 끝납니다.", why, "가격", f"end-{cid}-{end}")
            else: say(4, "알림", f"{name} 이벤트 가격 {len(why)}개가 {day_ko(end)}에 끝났습니다. 새 가격을 확인해 주세요.", why, "가격", f"over-{cid}-{end}")
    for num, plats in ((5, ["카카오톡"]), (6, [p for p in seed.PLATFORMS if p != "카카오톡"])):
        if num not in on: continue
        for c in (c for c in ch if c["이름"] in plats):
            mine = next((r for r in c["목록"] if r["병원ID"] == ME and r["수"] is not None and not r["오래됨"]), None)
            what, u = ("친구", "명") if num == 5 else ("리뷰", "개")
            others = [r for r in c["목록"] if r["병원ID"] != ME and r["수"] is not None and not r["오래됨"]]
            if not mine or not others: continue
            fast = [r for r in others if r["증가"] and mine["증가"] and r["증가"]["증가"] >= on[num]["값"] * max(mine["증가"]["증가"], 1)]
            if fast:
                top = max(fast, key=lambda r: r["증가"]["증가"])
                say(num, "뒤처짐", f"최근 4주 {c['이름']} {what}가 멜로우 {mine['증가']['증가']:,}{u}, {top['이름']} {top['증가']['증가']:,}{u} 늘었습니다.", [[r["이름"], f"+{r['증가']['증가']:,}{u} (지금 {r['수']:,}{u})"] for r in fast], "조사", f"grow-{c['이름']}")
            elif not mine["증가"] and others[0]["수"] >= on[num]["값"] * max(mine["수"], 1):
                top = others[0]
                say(num, "뒤처짐", f"{c['이름']} {josa(what)} {josa(top['이름'], '이가')} {top['수']:,}{u}{'으' if num == 5 else ''}로 멜로우 {mine['수']:,}{u}의 {top['수'] / max(mine['수'], 1):.1f}배입니다.", [[r["이름"], f"{r['수']:,}{u}" + (f" · 평점 {r['평점']:g}" if r["평점"] else "")] for r in c["목록"] if r["수"] is not None] + [["참고", "늘어나는 속도는 4주 뒤부터 비교합니다"]], "조사", f"gap-{c['이름']}")
    if 7 in on and mk and mk["평소"] and mk["평소"]["주"] >= 3 and abs(mk["평소"]["차이"]) > on[7]["값"] and not mk["늦음"]:
        u, at = mk["평소"], datetime.fromisoformat(mk["시각"])
        say(7, "알림", f"지금 천호역 인구가 평소 {DAYS[at.weekday()]}요일 {at.hour}시보다 {abs(u['차이'])}% {'많' if u['차이'] > 0 else '적'}습니다.", [["지금", f"{mk['낮']:,}~{mk['높']:,}명"], [f"최근 {u['주']}주 평균", f"{u['평균']:,}명"]], "조사", f"crowd-{mk['시각'][:10]}")
    if 8 in on:
        for r in db.rows("SELECT * FROM 변경이력 WHERE 항목 IN ('개원','폐업') AND 시각>? ORDER BY 번호 DESC LIMIT 5", (now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")):
            text = f"천호역 {on[8]['값']:g}m 안에 새 병원이 등록됐습니다: {r['새값']}" if r["항목"] == "개원" else f"천호역 {on[8]['값']:g}m 안의 병원이 목록에서 사라졌습니다: {r['이전값']}"
            say(8, "알림", text, [["확인한 날", r["시각"][:10]], ["자료", "심평원 병원정보서비스"]], "조사", f"clinic{r['번호']}")
    rank = {"뒤처짐": 0, "비쌈": 1, "알림": 2, "앞섬": 3, "저렴": 4}
    return sorted(out, key=lambda s: rank[s["등급"]])


def unni():
    """강남언니 공개 화면을 사람이 시켜서 한 번 읽고 정리한 자료. 앱이 스스로 읽으러 가지 않는다"""
    p = Path(__file__).with_name("강남언니.json")
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def everything(user=None):
    """아이폰 화면에 보내는 자료 한 묶음"""
    now = db.now()
    limit = (db.one("SELECT 값 FROM 규칙 WHERE 번호=2") or {"값": 10})["값"] / 100
    cl, pr, ch, pl = clinics(now), prices(limit), channels(), places()
    base = next((p for p in pl if p["기준"]), None)
    mk = base and base["상권"]
    voted = {r["규칙"]: r for r in db.rows("SELECT 규칙, sum(도움) 도움, count(*) 전체 FROM 평가 GROUP BY 규칙")}
    return dict(시각=db.stamp(), 요일=now.weekday(), 공휴일=holiday(now.date()), 병원=cl, 가격=pr, 채널=ch, 위치=pl, 앱=apps(), 입점=listings(), 강남언니=unni(), 네이버=naver(), 수가표=book_view(), 문장=sentences(cl, pr, ch, mk),
                대기=[dict(r, 자료=load(r["자료"])) for r in db.rows("SELECT i.*, b.짧은이름 FROM 변경이력 i LEFT JOIN 병원 b USING(병원ID) WHERE i.상태='대기' ORDER BY i.항목='홈페이지 문구', i.번호 DESC LIMIT 30")],
                이력=db.rows("SELECT i.번호, i.시각, i.항목, i.이전값, i.새값, i.주소, i.상태, i.처리자, b.짧은이름 FROM 변경이력 i LEFT JOIN 병원 b USING(병원ID) WHERE i.상태<>'대기' ORDER BY i.번호 DESC LIMIT 60"),
                규칙=[dict(r, 평가=voted.get(r["번호"])) for r in db.rows("SELECT * FROM 규칙 ORDER BY 번호")], 플랫폼={k: v for k, v in seed.PLATFORMS.items()}, 링크=[[*k, v] for k, v in seed.LINKS.items()])
