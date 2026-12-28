"""화면 확인용: 가짜 자료로 채운 서버를 연다.  python tests/demo.py [포트] [비움]"""
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
port, empty = (sys.argv + ["8899"])[1], "비움" in sys.argv
os.environ.update(MELLOW_NOJOBS="1", MELLOW_DATA=tempfile.mkdtemp(), MELLOW_DEV="me@example.com", MELLOW_PORT=port, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
os.environ.setdefault("MELLOW_NOW", "2026-12-29 18:40:00")
os.environ.setdefault("MELLOW_BOOK", str(ROOT / "tests" / "수가표_예시.txt"))

import fake
from app import collect, db, jobs, server, watch

base = fake.start(); fake.plug(base); db.init(); db.put("관리자", "me@example.com")
watch.time = type("t", (), {"sleep": staticmethod(lambda s: None), "monotonic": __import__("time").monotonic, "time": __import__("time").time})
if not empty:
    now = db.now()
    with_rows = []
    t = now - timedelta(days=29)
    while t < now - timedelta(minutes=20):
        lo, hi = fake.crowd(t, 0.86)
        with_rows.append(("POI050", f"{t:%Y-%m-%d %H:%M}", lo, hi, "{}")); t += timedelta(minutes=30)
    for r in with_rows: db.run("INSERT OR REPLACE INTO 상권기록(장소,시각,인구최소,인구최대,자료) VALUES(?,?,?,?,?)", *r)
    for k, v in dict(키_서울="good", 키_공공="good+key==", 키_네이버ID="a", 키_네이버비밀="b").items(): db.put(k, v)
    s = next(h for h in __import__("app.seed", fromlist=["x"]).stations() if "성수" in h[0])
    db.add("위치", 이름="성수역", 위도=s[1], 경도=s[2], 기준=0, 장소="POI068")
    for c, a, b in (("mellow", 2380, 2395), ("uni", 24990, 25396), ("drevers", 3010, 3120)):
        db.add("채널기록", 병원ID=c, 플랫폼="카카오톡", 날짜="2026-12-01", 친구수=a); db.add("채널기록", 병원ID=c, 플랫폼="카카오톡", 날짜="2026-12-29", 친구수=b)
    db.run("UPDATE 병원 SET 자동확인=0 WHERE 병원ID<>'uni'"); db.run("UPDATE 병원 SET 홈페이지=?, 감시주소=NULL WHERE 병원ID='uni'", base + "/")
    for name in ("상권", "위치", "앱", "네이버", "홈페이지"): print(name, jobs.step(name, True))
    db.run("UPDATE 페이지 SET 확인시각='2026-12-29 10:00:00', 다음시각=NULL"); fake.STATE["uni"] = (8800, 19000, "1/1~1/31"); fake.STATE["extra"] = "".join(f"<p>{n} {w}원</p>" for n, w in (("필러 1cc", "150,000"), ("인모드 FX", "110,000"), ("피코토닝 5회", "250,000"), ("윤곽주사 3cc", "45,000"), ("LDM 물방울 리프팅", "70,000"), ("스킨보톡스 + 리쥬란 패키지", "290,000"), ("아쿠아필", "30,000")))
    db.run("UPDATE 앱기록 SET 시각='2026-12-02 10:00:00', 평가수=평가수-800")
    fake.STATE["apps"] = 0; print(jobs.step("앱", True), jobs.step("홈페이지", True))
    db.add("사용자", 이메일="staff@example.com", 이름="실장", 권한="사용", 상태="대기")
print("ready", flush=True)
server.app.run("127.0.0.1", int(port), threaded=True)
