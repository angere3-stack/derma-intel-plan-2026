"""언제 무엇을 조사할지 정하고, '지금 조사' 버튼과 알림을 맡는다."""
import threading
import time
from datetime import datetime

from . import collect, db, push, rules, watch
from .collect import Skip, log

# 이름, 화면에 보이는 말, 하는 일, 자동 주기(초)
STEPS = [("상권", "천호역 상권", lambda force: collect.markets(), 600), ("홈페이지", "주변 병원 홈페이지", watch.homes, 3600),
         ("위치", "지정 위치 병원·상가", collect.spots, 21600), ("앱", "유명 앱 평가와 순위", lambda force: collect.apps(), 10800), ("네이버", "네이버 블로그와 검색", lambda force: collect.naver(), 43200)]
NAMES = {s[0]: s for s in STEPS}
_busy = {s[0]: threading.Lock() for s in STEPS}
_run, _guard = {}, threading.Lock()


def step(name, force=False):
    """한 가지를 조사하고 결과를 남긴다. 상태: 성공, 안내(인증키 필요 등), 실패"""
    with _busy[name]:
        try: state, text = "성공", NAMES[name][2](force)
        except Skip as e: state, text = "안내", str(e)
        except Exception as e:
            log.exception("%s 조사 실패", name) if not isinstance(e, RuntimeError) else log.warning("%s: %s", name, e)
            state, text = "실패", str(e) if isinstance(e, RuntimeError) else "자료를 읽는 중 문제가 생겼습니다"
        old = db.one("SELECT 성공시각 FROM 수집상태 WHERE 이름=?", name)
        db.add("수집상태", "INSERT OR REPLACE", 이름=name, 시각=db.stamp(), 성공시각=db.stamp() if state == "성공" else old and old["성공시각"], 상태=state, 내용=text)
        return state, text


def survey(who):
    """'지금 조사': 다섯 가지를 동시에 시작한다. 이미 돌고 있으면 그대로 둔다"""
    with _guard:
        if _run and not _run["끝"]: return _run
        _run.clear()
        _run.update(시작=db.stamp(), 끝="", 누가=who, 단계={s[0]: dict(이름=s[1], 상태="진행", 내용="") for s in STEPS})
    def one(name):
        state, text = step(name, True)
        _run["단계"][name].update(상태=state, 내용=text)
    def boss():
        crew = [threading.Thread(target=one, args=(s[0],), daemon=True) for s in STEPS]
        for t in crew: t.start()
        for t in crew: t.join(180)
        _run["끝"] = db.stamp()
        db.add("조사기록", 시작=_run["시작"], 끝=_run["끝"], 누가=who, 결과=rules.json.dumps(_run["단계"], ensure_ascii=False))
    threading.Thread(target=boss, daemon=True).start()
    return _run


def progress(): return _run or None
def states(): return [dict(r, 이름표=NAMES[r["이름"]][1]) for r in db.rows("SELECT * FROM 수집상태") if r["이름"] in NAMES]


# ── 알림 ────────────────────────────────────────────────
def quiet():
    t, a, b = db.now().strftime("%H:%M"), db.get("조용한시작"), db.get("조용한끝")
    return a <= t < b if a <= b else t >= a or t < b


def notices():
    """지금 알릴 만한 것: (키, 제목, 내용, 탭, 관리자만)"""
    out = [(f"user-{u['이메일']}", "새 사용자가 기다립니다", f"{u['이름'] or u['이메일']} 님을 허용할까요?", "더보기", True) for u in db.rows("SELECT * FROM 사용자 WHERE 상태='대기'")]
    wait = {}
    for r in db.rows("SELECT i.번호, i.항목, i.새값, b.짧은이름 FROM 변경이력 i JOIN 병원 b USING(병원ID) WHERE i.상태='대기' ORDER BY i.번호"): wait.setdefault(r["짧은이름"], []).append(r)
    on = {r["번호"] for r in db.rows("SELECT 번호 FROM 규칙 WHERE 사용=1 AND 알림=1")}
    if 3 in on:
        for name, rs in wait.items():
            top = next((r for r in rs if r["항목"] != "홈페이지 문구"), rs[-1])
            out.append((f"wait-{name}-{rs[-1]['번호']}", f"{name} 홈페이지가 바뀌었습니다", f"{top['항목']}: {top['새값']}"[:90] + (f" 외 {len(rs) - 1}건" if len(rs) > 1 else ""), "지금", False))
    out += [(s["키"], "주변 병원 소식" if s["규칙"] in (3, 4, 8) else "멜로우와 다른 점", s["문장"], s["탭"], False) for s in rules.everything()["문장"] if s["규칙"] in on and s["규칙"] != 3]
    for s in db.rows("SELECT * FROM 수집상태 WHERE 상태='실패'"):
        if s["성공시각"] and (db.now() - datetime.fromisoformat(s["성공시각"])).total_seconds() > 86400:
            out.append((f"fail-{s['이름']}-{db.today()}", "하루 넘게 갱신되지 않은 자료가 있습니다", f"{NAMES[s['이름']][1]}: {s['내용']}", "더보기", True))
    return out


def notify():
    """아직 안 알린 것만 보낸다. 밤에는 미뤘다가 아침에 보낸다"""
    if quiet() or db.get("알림켬") != "1": return
    done = {r["키"] for r in db.rows("SELECT 키 FROM 알림기록")}
    new = [n for n in notices() if n[0] not in done]
    phones = db.one("SELECT count(*) n FROM 아이폰")["n"]
    for k, title, body, tab, admin in new:
        n = push.send(title, body, tab, admin)[0] if phones else 0
        db.add("알림기록", "INSERT OR IGNORE", 키=k, 시각=db.stamp(), 제목=title, 내용=body, 탭=tab, 받는사람="관리" if admin else "모두", 보냄=n)


def due():
    """지금 조사할 차례인 것. 실패한 것은 다음 차례까지 기다리지 않고 15분 뒤 다시 한다"""
    seen = {r["이름"]: r for r in db.rows("SELECT * FROM 수집상태")}
    late = lambda r, sec: (db.now() - datetime.fromisoformat(r["시각"])).total_seconds() >= sec
    return [name for name, _, _, every in STEPS if name not in seen or late(seen[name], min(every, 900) if seen[name]["상태"] == "실패" else every)]


def loop():
    """20초마다 할 일이 있는지 본다"""
    last_note, last_backup = 0, ""
    while True:
        try:
            for name in due(): step(name)
            if time.time() - last_note > 60: last_note = time.time(); notify()
            if last_backup != db.today() and db.now().hour >= 3: db.backup(); last_backup = db.today()
        except Exception: log.exception("예약 실행 중 문제")
        time.sleep(20)


def start(): threading.Thread(target=loop, daemon=True, name="예약").start()
