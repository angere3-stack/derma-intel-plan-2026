"""시험용 가짜 서버: 서울시, 공공데이터포털, 앱스토어, 네이버, 병원 홈페이지, 알림 서버를 흉내 낸다."""
import json
import math
import random
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from app import db

STATE = {"uni": (9900, 19000, "12/1~12/31"), "block": 0, "log": [], "push": [], "apps": 0, "extra": "", "event": ""}


def crowd(t, scale=1.0):
    h = t.hour + t.minute / 60
    base = 3500 + 6500 * math.exp(-((h - 13) / 4.5) ** 2) + 5200 * math.exp(-((h - 18.7) / 2.2) ** 2)
    base *= (1.12 if t.weekday() == 4 else 0.86 if t.weekday() == 6 else 1.0) * scale
    lo = int(base // 500 * 500)
    return lo, lo + (1000 if base < 9000 else 2000)
def level(hi): return "붐빔" if hi > 15000 else "약간 붐빔" if hi > 12500 else "보통" if hi > 9000 else "여유"


def citydata(name, t):
    t = t.replace(second=0, microsecond=0) - timedelta(minutes=t.minute % 5 + 15)
    lo, hi = crowd(t)
    ages = [1.1, 6.2, 17.8, 19.4, 18.9, 17.2, 12.1, 7.3]
    fc = []
    for i in range(1, 13):
        f = (t + timedelta(hours=i)).replace(minute=0)
        a, b = crowd(f)
        fc.append(dict(FCST_TIME=f"{f:%Y-%m-%d %H:%M}", FCST_CONGEST_LVL=level(b), FCST_PPLTN_MIN=str(a), FCST_PPLTN_MAX=str(b)))
    p = dict(AREA_NM=name, AREA_CONGEST_LVL=level(hi), AREA_PPLTN_MIN=str(lo), AREA_PPLTN_MAX=str(hi), MALE_PPLTN_RATE="46.8", FEMALE_PPLTN_RATE="53.2", RESNT_PPLTN_RATE="58.1", NON_RESNT_PPLTN_RATE="41.9",
             PPLTN_TIME=f"{t:%Y-%m-%d %H:%M}", FCST_YN="Y", FCST_PPLTN=fc, **{f"PPLTN_RATE_{i * 10}": str(a) for i, a in enumerate(ages)})
    c = dict(AREA_CMRCL_LVL="보통", AREA_SH_PAYMENT_CNT=64, AREA_SH_PAYMENT_AMT_MIN=1400000, AREA_SH_PAYMENT_AMT_MAX=1450000, CMRCL_TIME=f"{t:%Y%m%d %H%M}",
             CMRCL_RSB=[dict(RSB_LRG_CTGR="음식·음료", RSB_MID_CTGR=m, RSB_PAYMENT_LVL=l, RSB_SH_PAYMENT_CNT=n) for m, l, n in (("한식", "분주한", 21), ("커피/음료", "보통", 17), ("편의점", "보통", 12), ("병원", "한산한", 5))])
    return {"list_total_count": 1, "RESULT": {"RESULT.CODE": "INFO-000", "RESULT.MESSAGE": "정상 처리되었습니다."}, "CITYDATA": dict(AREA_NM=name, AREA_CD="POI050", LIVE_PPLTN_STTS=[p], LIVE_CMRCL_STTS=c)}


def hospitals(q):
    x, y, rnd = float(q["xPos"][0]), float(q["yPos"][0]), random.Random(q["xPos"][0])
    names = ["멜로우피부과의원 천호점", "유앤아이의원", "닥터에버스의원", "톡스앤필의원", "리즈온의원", "차앤박피부과의원", "천호이지함피부과의원", "후즈후피부과의원"] + [f"시험{i}의원" for i in range(26)] + (["새로연의원"] if STATE["extra"] == "open" else [])
    out = []
    for i, n in enumerate(names):
        r, a = (40 + i * 26 if n != "새로연의원" else 210) / 111000, rnd.random() * 6.28
        out.append(f"<item><ykiho>K{n}</ykiho><yadmNm>{n}</yadmNm><clCdNm>의원</clCdNm><addr>서울 강동구 시험로 {i}</addr><estbDd>{'20261015' if n.startswith('시험1') or n == '새로연의원' else '20150301'}</estbDd><drTotCnt>{1 + i % 4}</drTotCnt><XPos>{x + r * 1.26 * math.cos(a)}</XPos><YPos>{y + r * math.sin(a)}</YPos></item>")
    return f"<?xml version='1.0' encoding='UTF-8'?><response><header><resultCode>00</resultCode><resultMsg>NORMAL SERVICE.</resultMsg></header><body><items>{''.join(out)}</items><totalCount>{len(out)}</totalCount></body></response>"


def home():
    e, r, p = STATE["uni"]
    return f"""<html><head><meta charset='utf-8'><title>유앤아이</title><script>var x='99,000원';</script></head><body><nav><a href='/event'>이달의 이벤트</a><a href='/about'>소개</a></nav>
    <h1>12월 이벤트</h1><p>이벤트 기간 {p} · VAT 별도</p><ul>
    <li><a><span>주름보톡스 1부위 (국산)</span> <b>{e:,}</b>원 <del>{r:,}원</del></a></li><li><div>국산 턱보톡스 50U</div><div><del>25,000</del></div><div>15,000</div></li>
    <li><p>[첫방문] 주름보톡스 1부위 (국산)</p><p>1,900원</p></li><li><p>[첫방문] 턱보톡스 50U (국산)</p><p>7,900원</p></li><li><p>스킨보톡스 얼굴전체 (국산)</p><strong>6만원</strong></li><li><p>[첫방문] 스킨보톡스 얼굴 전체 2cc</p><strong>2.9만원</strong></li><li><p>슈링크 유니버스 300샷 + 리쥬란 HB PLUS 1cc</p><p>200,000원</p></li></ul>
    <p>진료시간 평일 10:30 - 20:30 / 토,일 10:00 - 17:00 {'가나다라마바사아자차카타파하' * 20}</p>{STATE['extra'] if STATE['extra'] != 'open' else ''}<img src='/img/a.jpg'></body></html>"""


APPS = [(1035105027, "강남언니 - 1등 피부 성형", 4.8, 61234), (757934825, "바비톡 - AI 피부과", 4.4, 8123), (1228558605, "여신티켓 - 피부시술", 4.8, 11020), (999, "모두닥 : 병원 리뷰", 4.7, 5400)]


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, body, kind="application/json", code=200):
        body = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode()
        self.send_response(code); self.send_header("Content-Type", kind + "; charset=utf-8"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path.startswith("/push"): STATE["push"].append((dict(self.headers), body)); return self.reply(b"", code=201)
        if "datalab" in self.path:
            g = json.loads(body)["keywordGroups"]
            return self.reply({"results": [{"title": x["groupName"], "data": [{"period": "2026-12-21", "ratio": 40 - i * 7}]} for i, x in enumerate(g)]})
        self.reply({}, code=404)
    def do_GET(self):
        u = urlsplit(self.path); q = parse_qs(u.query); path = unquote(u.path)
        STATE["log"].append((self.headers.get("Host"), path, self.headers.get("User-Agent")))
        if path.endswith("/robots.txt"): return self.reply("User-agent: *\nDisallow: /private\nDisallow: /about\n" if STATE["block"] != "robots" else "User-agent: *\nDisallow: /\n", "text/plain")
        if "/json/citydata/" in path:
            if path.startswith("/bad"): return self.reply({"RESULT": {"RESULT.CODE": "INFO-100", "RESULT.MESSAGE": "인증키가 유효하지 않습니다."}})
            return self.reply(citydata(path.split("/")[-1], db.now()))
        if path.startswith("/B55") and q["serviceKey"][0] != "good+key==": return self.reply("<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg></cmmMsgHeader></OpenAPI_ServiceResponse>", "text/xml")
        if path.startswith("/B551182"): return self.reply(hospitals(q), "application/xml")
        if path.startswith("/B553077"):
            kinds = [("음식", "한식", 620), ("소매", "의류", 540), ("수리·개인", "이용·미용", 210), ("교육", "학원", 180), ("보건의료", "의원", 150), ("시설관리·임대", "부동산", 120), ("숙박", "여관", 40)]
            allrows = [dict(bizesNm=f"{m}{i}", indsLclsNm=l, indsMclsNm=m, indsSclsNm=m) for l, m, n in kinds for i in range(n)]
            page, size = int(q["pageNo"][0]), int(q["numOfRows"][0])
            return self.reply({"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE"}, "body": {"items": allrows[(page - 1) * size:page * size], "totalCount": len(allrows)}})
        if path == "/lookup":
            ids = [int(i) for i in q["id"][0].split(",")]
            return self.reply({"results": [dict(trackId=i, trackName=n, averageUserRating=r + 0.0123, userRatingCount=c + STATE["apps"], primaryGenreId=6020, primaryGenreName="Medical", currentVersionReleaseDate="2026-12-20T00:00:00Z") for i, n, r, c in APPS if i in ids]})
        if path == "/search": return self.reply({"results": [dict(trackId=i, trackName=n, userRatingCount=c, primaryGenreName="의료") for i, n, r, c in APPS if q["term"][0] in n]})
        if path.startswith("/kr/rss"): return self.reply({"feed": {"entry": [{"id": {"attributes": {"im:id": str(i)}}} for i in (1, 2, 1035105027, 4, 5, 6, 1228558605, 8, 757934825)]}})
        if path == "/v1/search/blog.json": return self.reply({"total": 1200, "items": [{"postdate": "20261220"}] * 37 + [{"postdate": "20261001"}] * 20})
        if STATE["block"] == 403: return self.reply("no", "text/html", 403)
        if path == "/event" and STATE["block"] == "event": return self.reply("고장", "text/html", 500)
        if path in ("/", "/event"): return self.reply(home() if path == "/" else f"<html><body><p>이벤트 모음</p><p>인모드 FX 1부위 25,000원</p>{STATE['event']}</body></html>", "text/html")
        self.reply("<html><body>없음</body></html>", "text/html", 404)


def start():
    s = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_port}"


def plug(base):
    """수집기가 진짜 서버 대신 가짜 서버를 보게 한다"""
    from app import collect
    collect.SEOUL = collect.DATA_GO = collect.ITUNES = collect.NAVER = base
