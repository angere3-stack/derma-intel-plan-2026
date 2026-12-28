"""자료 수집. 공공 API와 로그인 없이 볼 수 있는 공개 페이지만 읽고, 거부하면 멈춘다."""
import json
import logging
import math
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import timedelta
from urllib.parse import quote, unquote

import requests

from . import db, seed

log = logging.getLogger("mellow")
AGENT = "Mozilla/5.0 (compatible; PageWatch/1.0)"
SEOUL, DATA_GO = "http://openapi.seoul.go.kr:8088", "https://apis.data.go.kr"
ITUNES, NAVER = "https://itunes.apple.com", "https://openapi.naver.com"
web = requests.Session()
web.headers["User-Agent"] = AGENT


class Skip(Exception):
    """아직 할 수 없는 일(인증키 없음 등). 고장이 아니라 안내로 보여 준다"""


def key(name, title):
    v = unquote(db.get(name).strip())
    if not v: raise Skip(f"{title} 인증키를 넣으면 볼 수 있습니다")
    return v


def fetch(url, **kw):
    kw.setdefault("timeout", 20)
    try: return web.get(url, **kw)
    except requests.RequestException as e: raise RuntimeError(f"연결하지 못했습니다 ({type(e).__name__})") from None      # 인증키가 든 주소는 남기지 않는다


# ── 1. 천호역 상권: 서울시 실시간 도시데이터 ───────────────────────────
def seoul(place="POI050"):
    name = next((n for c, n, *_ in seed.hotspots() if c == place), "천호역")
    r = fetch(f"{SEOUL}/{key('키_서울', '서울 열린데이터광장')}/json/citydata/1/5/{quote(name)}")
    try: body = r.json()
    except ValueError: raise RuntimeError("서울시가 자료 대신 다른 답을 보냈습니다. 인증키를 확인해 주세요") from None
    d = body.get("CITYDATA")
    if not d:
        res = body.get("RESULT", {})
        raise RuntimeError(f"서울시 응답: {res.get('RESULT.MESSAGE') or res.get('MESSAGE') or '내용 없음'}")
    first = lambda v: v[0] if isinstance(v, list) and v else v if isinstance(v, dict) else {}
    num = lambda v: int(float(v)) if v not in (None, "", "-") else None
    p, m = first(d.get("LIVE_PPLTN_STTS")), first(d.get("LIVE_CMRCL_STTS"))
    if not p.get("PPLTN_TIME"): raise RuntimeError("서울시 자료에 인구 값이 없습니다")
    more = dict(예측=[[f["FCST_TIME"][11:13], num(f["FCST_PPLTN_MIN"]), num(f["FCST_PPLTN_MAX"]), f.get("FCST_CONGEST_LVL")] for f in p.get("FCST_PPLTN") or []],
                성별=[p.get("MALE_PPLTN_RATE"), p.get("FEMALE_PPLTN_RATE")], 연령=[p.get(f"PPLTN_RATE_{a}") for a in range(0, 80, 10)], 거주=[p.get("RESNT_PPLTN_RATE"), p.get("NON_RESNT_PPLTN_RATE")],
                업종=[[b["RSB_MID_CTGR"], b.get("RSB_PAYMENT_LVL"), num(b.get("RSB_SH_PAYMENT_CNT"))] for b in m.get("CMRCL_RSB") or []])
    db.add("상권기록", "INSERT OR REPLACE", 장소=place, 시각=p["PPLTN_TIME"][:16], 혼잡도=p.get("AREA_CONGEST_LVL"), 인구최소=num(p.get("AREA_PPLTN_MIN")), 인구최대=num(p.get("AREA_PPLTN_MAX")),
           결제수준=m.get("AREA_CMRCL_LVL"), 결제건수=num(m.get("AREA_SH_PAYMENT_CNT")), 결제최소=num(m.get("AREA_SH_PAYMENT_AMT_MIN")), 결제최대=num(m.get("AREA_SH_PAYMENT_AMT_MAX")), 결제시각=m.get("CMRCL_TIME"),
           자료=json.dumps(more, ensure_ascii=False), 수집=db.stamp())
    return f"{name} {num(p.get('AREA_PPLTN_MIN')):,}~{num(p.get('AREA_PPLTN_MAX')):,}명, {p.get('AREA_CONGEST_LVL')}"


def markets():
    spots = dict.fromkeys(p["장소"] for p in db.rows("SELECT 장소 FROM 위치 WHERE 장소 IS NOT NULL ORDER BY 기준 DESC"))
    return " · ".join(seoul(s) for s in spots)


# ── 2. 지정 위치: 심평원 병원정보, 상가정보 ─────────────────────────────
def meters(a, b, c, d):
    r = math.radians
    h = math.sin(r(c - a) / 2) ** 2 + math.cos(r(a)) * math.cos(r(c)) * math.sin(r(d - b) / 2) ** 2
    return 12742000 * math.asin(math.sqrt(h))


def _go(path, **q):
    k = key("키_공공", "공공데이터포털")
    r = fetch(f"{DATA_GO}{path}", params={"serviceKey": k, **q}, timeout=30)
    if r.status_code in (401, 403) or "SERVICE_KEY" in r.text[:2000]: raise RuntimeError("공공데이터포털 인증키가 아직 승인되지 않았거나 맞지 않습니다")
    if r.status_code != 200: raise RuntimeError(f"공공데이터포털이 답하지 않습니다 ({r.status_code})")
    return r


def hospitals(p):
    """반경 1km 안의 피부과 진료 기관. 거리로 300m, 500m를 나눠 센다"""
    found, page = {}, 1
    while page <= 10:
        root = ET.fromstring(_go("/B551182/hospInfoServicev2/getHospBasisList", xPos=p["경도"], yPos=p["위도"], radius=1000, dgsbjtCd="14", numOfRows=100, pageNo=page).content)
        items = [{c.tag: (c.text or "").strip() for c in i} for i in root.iter("item")]
        found.update({i.get("ykiho") or i.get("yadmNm"): i for i in items})
        if len(items) < 100: break
        page += 1
    if root.findtext(".//resultCode") not in (None, "00"): raise RuntimeError(f"심평원 응답: {root.findtext('.//resultMsg')}")
    year, out = (db.now() - timedelta(days=365)).strftime("%Y%m%d"), []
    for k, i in found.items():
        try: far = meters(p["위도"], p["경도"], float(i["YPos"]), float(i["XPos"]))
        except (KeyError, ValueError): continue
        out.append(dict(키=k, 이름=i.get("yadmNm", ""), 거리=round(far), 전문의="피부과의원" in i.get("yadmNm", ""), 종별=i.get("clCdNm", ""), 주소=i.get("addr", ""), 개원=i.get("estbDd", ""), 의사=int(i.get("drTotCnt") or 0)))
    out.sort(key=lambda i: i["거리"])
    count = lambda r: dict(전체=sum(i["거리"] <= r for i in out), 전문의=sum(i["거리"] <= r and i["전문의"] for i in out), 새로=sum(i["거리"] <= r and i["개원"] >= year for i in out))
    data = dict(반경={str(r): count(r) for r in (300, 500, 1000)}, 목록=out)
    if p["기준"]: _open_close(p, data)
    db.add("위치기록", 위치ID=p["위치ID"], 종류="병원", 시각=db.stamp(), 자료=json.dumps(data, ensure_ascii=False))
    return f"{p['이름']} 500m 안 피부과 진료 {data['반경']['500']['전체']}곳"


def _open_close(p, new):
    """지난번 목록과 견줘 새로 생기거나 사라진 곳을 변경 이력에 남긴다"""
    old = db.one("SELECT 자료 FROM 위치기록 WHERE 위치ID=? AND 종류='병원' ORDER BY 번호 DESC LIMIT 1", p["위치ID"])
    rule = db.one("SELECT 값 FROM 규칙 WHERE 번호=8")
    if not old or not new["목록"]: return
    near = lambda d: {i["키"]: i for i in d["목록"] if i["거리"] <= rule["값"]}
    a, b = near(json.loads(old["자료"])), near(new)
    if a and len(set(a) - set(b)) > max(3, len(a) / 3): raise RuntimeError("심평원 목록이 갑자기 크게 줄어 이번 결과는 쓰지 않습니다")
    for kind, keys, src in (("개원", set(b) - set(a), b), ("폐업", set(a) - set(b), a)):
        for k in keys:
            text = f"{src[k]['이름']} ({src[k]['거리']}m)"
            db.add("변경이력", 시각=db.stamp(), 병원ID=None, 항목=kind, 이전값=text if kind == "폐업" else "", 새값=text if kind == "개원" else "", 상태="알림", 자료=json.dumps(src[k], ensure_ascii=False))


def shops(p):
    """반경 500m 상가 업종 구성 (소상공인시장진흥공단, 분기마다 갱신)"""
    rows, page = [], 1
    while page <= 8:
        body = _go("/B553077/api/open/sdsc2/storeListInRadius", radius=500, cx=p["경도"], cy=p["위도"], numOfRows=1000, pageNo=page, type="json").json()
        body = body.get("response", body)
        head, b = body.get("header", {}), body.get("body", {})
        if head.get("resultCode") not in ("00", "03", None): raise RuntimeError(f"상가정보 응답: {head.get('resultMsg')}")
        rows += b.get("items") or []
        if len(rows) >= int(b.get("totalCount") or 0) or not b.get("items"): break
        page += 1
    big = Counter(r.get("indsLclsNm") or "기타" for r in rows)
    pick = lambda *w: sum(any(x in f"{r.get('indsMclsNm')} {r.get('indsSclsNm')}" for x in w) for r in rows)
    data = dict(전체=len(rows), 업종=big.most_common(8), 미용=pick("이용", "미용", "피부 관리", "네일"), 의원=pick("의원"), 약국=pick("약국"))
    db.add("위치기록", 위치ID=p["위치ID"], 종류="상가", 시각=db.stamp(), 자료=json.dumps(data, ensure_ascii=False))
    return f"상가 {len(rows):,}곳"


def spots(force=False, only=None):
    """등록한 위치를 모두 조사한다. 하루에 한 번이면 충분한 자료라 그날 조사했으면 건너뛴다"""
    out, errors = [], []
    for p in db.rows("SELECT * FROM 위치 WHERE ? IS NULL OR 위치ID=?", only, only):
        for kind, job in (("병원", hospitals), ("상가", shops)):
            last = db.one("SELECT 시각 FROM 위치기록 WHERE 위치ID=? AND 종류=? ORDER BY 번호 DESC LIMIT 1", p["위치ID"], kind)
            if last and (last["시각"][:10] == db.today()) and not force: continue
            try: out.append(job(p))
            except Skip: raise
            except Exception as e: errors.append(f"{p['이름']} {kind}: {e if isinstance(e, RuntimeError) else '자료 형식이 달라졌습니다'}")
    if errors: raise RuntimeError(" · ".join(out + errors))             # 일부만 됐어도 '문제 있음'으로 알린다
    return " · ".join(out) or "오늘 이미 조사했습니다"


# ── 3. 유명 앱: 애플 앱스토어 공식 조회 ─────────────────────────────────
GENRE = {6000: "비즈니스", 6002: "유틸리티", 6005: "소셜 네트워킹", 6012: "라이프스타일", 6013: "건강 및 피트니스", 6017: "교육", 6020: "의료", 6023: "음식 및 음료", 6024: "쇼핑"}
genre = lambda a: GENRE.get(a.get("primaryGenreId"), a.get("primaryGenreName"))


def apps():
    mine = {a["앱ID"]: a["이름"] for a in db.rows("SELECT * FROM 앱 ORDER BY 순서")}
    if not mine: raise Skip("주변 → 후기에서 앱을 더하면 볼 수 있습니다")
    r = fetch(f"{ITUNES}/lookup", params=dict(id=",".join(map(str, mine)), country="kr"))
    if r.status_code != 200: raise RuntimeError(f"앱스토어가 답하지 않습니다 ({r.status_code})")
    found, charts = r.json().get("results", []), {}
    for a in found:
        g = a.get("primaryGenreId")
        if g not in charts:
            try: charts[g] = [int(e["id"]["attributes"]["im:id"]) for e in fetch(f"{ITUNES}/kr/rss/topfreeapplications/limit=100/genre={g}/json").json()["feed"].get("entry", [])]
            except Exception: charts[g] = None                       # 순위를 못 받아도 평점은 쓴다
        rank = charts[g].index(a["trackId"]) + 1 if charts[g] and a["trackId"] in charts[g] else None
        db.add("앱기록", 앱ID=a["trackId"], 시각=db.stamp(), 평점=round(a.get("averageUserRating") or 0, 2), 평가수=a.get("userRatingCount"), 순위=rank, 분야=genre(a), 갱신일=(a.get("currentVersionReleaseDate") or "")[:10], 제목=a.get("trackName"))
    if not found: raise RuntimeError("앱스토어에서 앱을 찾지 못했습니다")
    return f"앱 {len(found)}개 평가 확인"


def find_app(word):
    r = fetch(f"{ITUNES}/search", params=dict(term=word, country="kr", entity="software", limit=8))
    return [dict(앱ID=a["trackId"], 이름=a["trackName"], 평가수=a.get("userRatingCount"), 분야=genre(a)) for a in r.json().get("results", [])]


# ── 4. 네이버: 블로그 글 수와 검색 관심도 (선택) ───────────────────────────
def naver():
    head = {"X-Naver-Client-Id": key("키_네이버ID", "네이버"), "X-Naver-Client-Secret": key("키_네이버비밀", "네이버")}
    cl = db.rows("SELECT * FROM 병원 WHERE 비교=1 ORDER BY 순서 LIMIT 5")
    month, out = (db.now() - timedelta(days=28)).strftime("%Y%m%d"), {}
    for c in cl:
        r = fetch(f"{NAVER}/v1/search/blog.json", params=dict(query=f"천호 {c['짧은이름']}", display=100, sort="date"), headers=head)
        if r.status_code != 200: raise RuntimeError(f"네이버 응답 {r.status_code}. 인증키를 확인해 주세요")
        d = r.json()
        out[c["병원ID"]] = [d.get("total"), sum(i.get("postdate", "") >= month for i in d.get("items", []))]
        time.sleep(0.2)
    trend = {}
    body = dict(startDate=(db.now() - timedelta(days=84)).strftime("%Y-%m-%d"), endDate=db.today(), timeUnit="week", keywordGroups=[dict(groupName=c["병원ID"], keywords=[f"천호 {c['짧은이름']}", f"{c['짧은이름']} 천호", f"{c['짧은이름']}의원 천호점"]) for c in cl])
    try:
        r = web.post(f"{NAVER}/v1/datalab/search", json=body, headers=head, timeout=20)
        trend = {g["title"]: [[x["period"], x["ratio"]] for x in g["data"]] for g in r.json().get("results", [])}
    except (requests.RequestException, ValueError, KeyError): pass         # 관심도는 없어도 글 수는 쓴다
    for cid, (total, new) in out.items(): db.add("네이버기록", 병원ID=cid, 시각=db.stamp(), 글수=total, 최근글=new, 관심도=json.dumps(trend.get(cid) or []))
    return f"블로그 글 {len(out)}곳 확인"
