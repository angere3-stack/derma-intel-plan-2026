"""규칙, 가격 비교, 홈페이지 확인, 공공 자료 수집, 알림 암호 시험"""
import json
from datetime import datetime

import pytest

import fake
from app import collect, db, jobs, push, rules, watch


# ── 규칙과 계산 ───────────────────────────────────────────
def test_open_state():
    h = dict(시작="10:00", 마감="19:00")
    at = lambda s: rules.open_state(h, "13:00-14:00", datetime.fromisoformat(s))["상태"]
    assert [at(f"2026-12-29 {t}") for t in ("09:59", "10:00", "12:59", "13:00", "14:00", "18:59", "19:00")] == ["진료 전", "진료 중", "진료 중", "점심", "진료 중", "진료 중", "마감"]
    assert at("2027-01-02 13:30") == "진료 중"                 # 토요일은 점심 없이 진료
    assert rules.open_state(None, None, datetime(2026, 12, 29))["상태"] == "모름"


@pytest.mark.parametrize("m,lo,hi,want", [(22000, 10890, 10890, "비쌈"), (66000, 14000, 15400, "비쌈"), (11000, 10000, 11000, "비슷"), (10000, 19000, 20900, "저렴"), (11500, 10000, 11000, "VAT 확인"), (9400, 10000, 11000, "VAT 확인")])
def test_judge(m, lo, hi, want): assert rules.judge(m, lo, hi, 0.1) == want


def test_vat(): assert (rules.with_vat(9900, "별도"), rules.with_vat(9900, "포함"), rules.with_vat(8900, "미표기")) == ((10890, 10890), (9900, 9900), (8900, 9790))
def test_josa(): assert [rules.josa(w) for w in ("유앤아이", "톡스앤필", "눈밑(1회)", "300샷")] == ["유앤아이는", "톡스앤필은", "눈밑(1회)는", "300샷은"]
def test_holiday(): assert rules.holiday(datetime(2027, 1, 1).date()) == "신정" and rules.holiday(datetime(2026, 12, 29).date()) is None and rules.holiday(datetime(2027, 2, 8).date())


def test_prices_and_sentences(fresh):
    b = rules.everything()
    p = {x["id"]: x for x in b["가격"]}
    assert p["wrinkle"]["멜로우"]["값"] == 22000 and p["shurink"]["멜로우"]["값"] == 165000 and p["armpit"]["멜로우"]["값"] == 22000      # 예시 수가표에 VAT 10%와 곱하기를 적용한 값
    assert [(r["이름"], r["낮"], r["높"]) for r in p["wrinkle"]["목록"]] == [("닥터에버스", 8900, 9790), ("유앤아이", 10890, 10890), ("리즈온", 19000, 20900)]
    assert p["wrinkle"]["통계"]["순위"] == 1 and p["wrinkle"]["통계"]["중간"] == [10890, 10890]
    assert next(r for r in p["jaw"]["목록"] if r["이름"] == "톡스앤필")["상태"] == "끝남"        # 11월 30일에 끝난 이벤트는 비교에서 뺀다
    text = [s["문장"] for s in b["문장"]]
    assert "오늘 19:00 마감 뒤에도 주변 9곳이 진료합니다." in text
    assert "유앤아이 이벤트 가격 6개가 2일 뒤(12월 31일) 끝납니다." in text
    assert all(s["근거"] or s["규칙"] == 1 for s in b["문장"])
    assert not any("undefined" in t or "None" in t or "nan" in t for t in text)


def test_growth_rules(fresh):
    for cid, old, new in (("mellow", 2380, 2395), ("uni", 25000, 25396)):
        db.run("DELETE FROM 채널기록 WHERE 병원ID=? AND 플랫폼='카카오톡'", cid)
        db.add("채널기록", 병원ID=cid, 플랫폼="카카오톡", 날짜="2026-12-01", 친구수=old)
        db.add("채널기록", 병원ID=cid, 플랫폼="카카오톡", 날짜="2026-12-29", 친구수=new)
    assert "최근 4주 카카오톡 친구가 멜로우 15명, 유앤아이 396명 늘었습니다." in [s["문장"] for s in rules.everything()["문장"]]


def test_crowd_rule(fresh):
    for week in (1, 2, 3, 4):
        for m in (0, 10, 20): db.add("상권기록", 장소="POI050", 시각=f"2026-12-{29 - 7 * week:02d} 18:{m:02d}", 인구최소=9000, 인구최대=11000, 자료="{}")
    db.add("상권기록", 장소="POI050", 시각="2026-12-29 18:25", 인구최소=13000, 인구최대=15000, 혼잡도="붐빔", 자료="{}")
    m = rules.market()
    assert m["평소"] == dict(평균=10000, 주=4, 차이=40) and m["기록일수"] == 5
    assert "지금 천호역 인구가 평소 화요일 18시보다 40% 많습니다." in [s["문장"] for s in rules.everything()["문장"]]


# ── 홈페이지 확인 ──────────────────────────────────────────
def test_text_tools():
    assert watch.money("9,900원 19,000원 1.5만원 1만 5천원 친구 25,396명 300샷 29000원 02-487-8733") == [9900, 19000, 15000, 15000, 29000]
    assert watch.matches("턱보톡스/사각턱 국산 !코어톡스", "국산 사각턱 보톡스") and not watch.matches("턱보톡스/사각턱 !코어톡스", "턱보톡스 코어톡스") and not watch.matches("", "아무 글")
    assert watch.end_of(["12/1~12/31 이벤트", "12월 31일까지"]) == "2026-12-31" and watch.end_of(["1월 5일 ~ 1월 31일"]) == "2027-01-31" and watch.end_of(["12/31까지", "1/10까지"]) is None
    assert (watch.vat_of(["VAT 별도"]), watch.vat_of(["부가세 포함 가격"]), watch.vat_of(["가격표"])) == ("별도", "포함", "미표기")


def only_uni(base):
    db.run("UPDATE 병원 SET 자동확인=0")
    db.run("UPDATE 병원 SET 자동확인=1, 홈페이지=? WHERE 병원ID='uni'", base + "/")
def again(): db.run("UPDATE 페이지 SET 확인시각='2026-12-29 10:00:00', 다음시각=NULL")
waiting = lambda: db.rows("SELECT * FROM 변경이력 WHERE 상태='대기' ORDER BY 번호")
now_price = lambda iid="wrinkle": next((r for p in rules.prices() if p["id"] == iid for r in p["목록"] if r["병원ID"] == "uni"), None)


def test_homepage_flow(fresh):
    only_uni(fresh)
    db.run("UPDATE 가격 SET 확인일='2026-12-20' WHERE 병원ID='uni'")
    assert watch.homes() == "1곳 확인, 바뀐 것 0건"
    assert waiting() == [] and now_price()["확인일"] == "2026-12-29" and now_price("jaw")["확인일"] == "2026-12-29" and now_price("skinbotox")["확인일"] == "2026-12-29"
    paths = [p for h, p, a in fake.STATE["log"]]
    assert paths == ["/robots.txt", "/", "/event"] and not any("ellow" in (a or "") for h, p, a in fake.STATE["log"])      # 막은 곳(/about)은 읽지 않고, 병원 이름도 밝히지 않는다
    assert "10분" in watch.homes()                                                # 버튼을 연달아 눌러도 다시 읽지 않는다
    again(); fake.STATE["uni"] = (8800, 19000, "1/1~1/31")
    assert "바뀐 것" in watch.homes()
    w = {r["항목"]: r for r in waiting()}
    assert (w["국산 주름보톡스 1부위"]["이전값"], w["국산 주름보톡스 1부위"]["새값"]) == ("9,900원", "8,800원") and "1월" not in w["국산 주름보톡스 1부위"]["새값"]
    assert w["이벤트 기간"]["새값"].startswith("1월 31일까지 (") and w["이벤트 기간"]["이전값"] == "12월 31일까지" and now_price()["표시"] == 9900                     # 누르기 전에는 그대로
    again(); watch.homes()
    assert len(waiting()) == len(w)                                              # 같은 내용은 한 번만
    for r in waiting(): watch.settle(r["번호"], "반영", "시험")
    assert (now_price()["표시"], now_price()["종료"], now_price()["VAT"], now_price("jaw")["종료"]) == (8800, "2027-01-31", "별도", "2027-01-31")
    again(); fake.STATE["uni"] = (7700, 19000, "1/1~1/31"); watch.homes()
    for r in waiting(): watch.settle(r["번호"], "무시", "시험")
    again(); watch.homes()
    assert waiting() == [] and now_price()["표시"] == 8800                             # 무시한 값은 다시 묻지 않는다


def test_new_text_is_grouped(fresh):
    only_uni(fresh); watch.homes(); again()
    fake.STATE["extra"] = "<p>필러 1cc 150,000원</p><p>인모드 40,000원</p><img src='/img/new.jpg'>"
    watch.homes()
    w = waiting()
    assert len(w) == 1 and w[0]["항목"] == "홈페이지 문구" and "필러 1cc 150,000원" in w[0]["새값"] and json.loads(w[0]["자료"])["그림"] == 1


def test_broken_page_is_not_removal(fresh):
    """이벤트 페이지만 고장 나면 '사라짐'으로 보지 않고, 되살아난 뒤 정말 없어졌을 때만 알린다"""
    only_uni(fresh); fake.STATE["event"] = "<p>점빼기 1개 5,000원</p>"
    watch.homes()
    for r in waiting(): watch.settle(r["번호"], "반영", "시험")
    assert now_price("mole")["표시"] == 5000
    again(); fake.STATE["block"] = "event"; watch.homes()
    assert waiting() == []
    again(); fake.STATE.update(block=0, event=""); watch.homes()
    assert [(r["항목"], r["새값"]) for r in waiting() if r["항목"] != "홈페이지 문구"] == [("점 제거 1개", "페이지에서 사라짐")]


def test_refusal_backs_off(fresh):
    only_uni(fresh); fake.STATE["block"] = 403
    for _ in range(3): watch.homes(); again()
    c = db.one("SELECT 자동확인 FROM 병원 WHERE 병원ID='uni'")
    assert c["자동확인"] == 0 and db.one("SELECT count(*) n FROM 변경이력 WHERE 항목 LIKE '%멈췄습니다'")["n"] == 1


def test_robots_blocks(fresh):
    only_uni(fresh); fake.STATE["block"] = "robots"; watch.homes()
    assert [p for h, p, a in fake.STATE["log"]] == ["/robots.txt"] and db.one("SELECT 결과 FROM 페이지")["결과"] == "막힘"


# ── 공공 자료 ─────────────────────────────────────────────
def test_steps(fresh):
    assert jobs.step("상권") == ("안내", "서울 열린데이터광장 인증키를 넣으면 볼 수 있습니다")
    db.put("키_서울", "bad"); assert jobs.step("상권")[0] == "실패" and "인증키가 유효하지" in jobs.step("상권")[1]
    db.put("키_서울", "good"); assert jobs.step("상권")[0] == "성공"
    m = rules.market(); assert m["시각"].startswith("2026-12-29 18:") and len(m["예측"]) == 12 and m["결제"]["건수"] == 64
    db.put("키_공공", "nope"); assert jobs.step("위치", True)[0] == "실패"
    db.put("키_공공", "good%2Bkey%3D%3D")                                            # 웹 주소용으로 바뀐 키도 받아들인다
    assert jobs.step("위치", True) == ("성공", "천호역 500m 안 피부과 진료 18곳 · 상가 1,860곳")
    p = rules.places()[0]; assert p["병원"]["반경"]["500"]["전문의"] == 4 and p["상가"]["의원"] == 150 and p["상가"]["미용"] == 210
    assert jobs.step("앱")[0] == "성공"
    a = rules.apps()[0]; assert (a["이름"], a["지금"]["순위"], a["지금"]["평가수"], a["지금"]["평점"]) == ("강남언니", 3, 61234, 4.81)
    db.put("키_네이버ID", "a"); db.put("키_네이버비밀", "b"); assert jobs.step("네이버")[0] == "성공" and rules.naver()[0]["최근글"] == 37


def test_open_close(fresh):
    db.put("키_공공", "good+key==")
    jobs.step("위치", True); assert not db.rows("SELECT * FROM 변경이력")
    fake.STATE["extra"] = "open"; jobs.step("위치", True)
    assert db.one("SELECT 항목, 새값 FROM 변경이력") == dict(항목="개원", 새값="새로연의원 (210m)")
    fake.STATE["extra"] = ""; jobs.step("위치", True)
    assert [r["항목"] for r in db.rows("SELECT 항목 FROM 변경이력 ORDER BY 번호")] == ["개원", "폐업"]
    assert any("새 병원이 등록됐습니다: 새로연의원" in s["문장"] for s in rules.everything()["문장"])


# ── 알림 ────────────────────────────────────────────────
def test_push_vector():
    """RFC 8291 부록 A의 예제와 똑같은 암호문이 나와야 한다"""
    from cryptography.hazmat.primitives.asymmetric import ec
    mine = ec.derive_private_key(int.from_bytes(push.raw("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
    got = push.encrypt(b"When I grow up, I want to be a watermelon", "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4", "BTBZMqHH6r4Tts7J_aSIgg", push.raw("DGv6ra1nlYgDCS1FRnbzlw"), mine)
    assert push.b64(got) == "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    assert push.allowed("https://web.push.apple.com/x") and not push.allowed("https://evil.com/push.apple.com") and not push.allowed("http://web.push.apple.com/x")


def test_notify_once_and_quiet(fresh, monkeypatch):
    db.add("사용자", 이메일="a@x.y", 이름="나", 권한="관리", 상태="허용")
    db.add("사용자", 이메일="b@x.y", 이름="실장님", 권한="사용", 상태="허용")
    key = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
    for m in "ab": db.add("아이폰", 이메일=m + "@x.y", 주소=f"{fresh}/push/{m}", 공개키=key, 비밀값="BTBZMqHH6r4Tts7J_aSIgg")
    monkeypatch.setattr(jobs, "quiet", lambda: True); jobs.notify(); assert fake.STATE["push"] == []
    monkeypatch.setattr(jobs, "quiet", lambda: False); jobs.notify(); n = len(fake.STATE["push"])
    assert n == 4                                                                    # 이벤트 종료 임박 2건 × 아이폰 2대
    jobs.notify(); assert len(fake.STATE["push"]) == n
    head = fake.STATE["push"][0][0]; assert head["Content-Encoding"] == "aes128gcm" and head["Authorization"].startswith("vapid t=")
    db.add("사용자", 이메일="c@x.y", 이름="처음 온 사람", 권한="사용", 상태="대기"); jobs.notify()
    assert len(fake.STATE["push"]) == n + 1                                              # 새 사용자 알림은 관리자에게만


def test_quiet_hours(fresh, monkeypatch):
    for t, want in (("08:59", True), ("09:00", False), ("20:59", False), ("21:00", True)):
        monkeypatch.setattr(db, "now", lambda t=t: datetime.fromisoformat(f"2026-12-29 {t}:00")); assert jobs.quiet() is want


# ── 예약과 정리 ────────────────────────────────────────────
def test_due(fresh):
    assert jobs.due() == [s[0] for s in jobs.STEPS]
    for name, at, state in (("상권", "18:31:00", "성공"), ("홈페이지", "18:20:00", "실패"), ("위치", "13:00:00", "성공"), ("앱", "18:30:00", "실패"), ("네이버", "18:00:00", "안내")):
        db.add("수집상태", "INSERT OR REPLACE", 이름=name, 시각=f"2026-12-29 {at}", 상태=state, 내용="")
    assert jobs.due() == ["홈페이지"]


def test_backup_and_tidy(fresh):
    for d in ("2026-12-01", "2026-12-29"): db.add("상권기록", 장소="POI050", 시각=f"{d} 10:00", 인구최소=1, 인구최대=2, 자료='{"예측": []}')
    db.backup()
    assert [(r["인구최대"], r["자료"]) for r in db.rows("SELECT * FROM 상권기록 ORDER BY 시각")] == [(2, ""), (2, '{"예측": []}')]
    assert len(list((db.DATA / "백업").glob("*.db"))) == 1 and rules.market("POI050")["높"] == 2


def test_owner_becomes_admin(fresh, monkeypatch):
    from app import server
    db.add("사용자", 이메일="me@example.com", 이름="Me", 권한="사용", 상태="대기")                      # 테일스케일보다 먼저 들어온 경우
    monkeypatch.setattr(server, "owner", lambda: ("", "")); assert server.identify() is False
    monkeypatch.setattr(server, "owner", lambda: ("me@example.com", "studio.test.ts.net")); assert server.identify() is True
    assert db.one("SELECT 권한, 상태 FROM 사용자") == dict(권한="관리", 상태="허용") and db.get("주소") == "https://studio.test.ts.net:9500"
