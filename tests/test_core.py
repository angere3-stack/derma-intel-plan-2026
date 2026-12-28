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
    db.add("가격", 병원ID="toxnfill", 시술ID="jaw", 이벤트가=29000, VAT="별도", 종료일="2026-11-30", 확인일="2026-12-27")
    b = rules.everything()
    p = {x["id"]: x for x in b["가격"]}
    assert p["wrinkle"]["멜로우"]["값"] == 22000 and p["shurink"]["멜로우"]["값"] == 165000 and p["armpit"]["멜로우"]["값"] == 22000      # 예시 수가표에 VAT 10%와 곱하기를 적용한 값
    assert [(r["이름"], r["낮"], r["높"]) for r in p["wrinkle"]["목록"]] == [("유앤아이", 10890, 10890), ("닥터에버스", 20900, 20900), ("리즈온", 20900, 20900), ("톡스앤필", 36300, 36300)]
    assert p["wrinkle"]["통계"]["순위"] == 2 and p["wrinkle"]["통계"]["중간"] == [20900, 20900]
    assert next(r for r in p["jaw"]["목록"] if r["이름"] == "톡스앤필")["상태"] == "끝남"        # 11월 30일에 끝난 이벤트는 비교에서 뺀다
    text = [s["문장"] for s in b["문장"]]
    assert "오늘 19:00 마감 뒤에도 주변 9곳이 진료합니다." in text
    assert "유앤아이 이벤트 가격 11개가 2일 뒤(12월 31일) 끝납니다." in text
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


# 실제 홈페이지 네 곳의 짜임새를 본뜬 상품 칸. 가격은 지어낸 값이다
BOX = "<li class='price_box'><div><p>{0}</p></div><div><p><span>{1}</span>원</p><p><span>{2}</span>원</p></div><div><p>{3}</p></div></li>"
NAME_BELOW = "<p>이벤트 기간 : 2026.12.01 ~ 2026.12.31</p><p>※ VAT 별도</p><ul><li>전체보기</li><li>첫방문 이벤트</li><li>20주년 이벤트</li><li>리프팅</li><li>제모</li></ul><ul>" + "".join(BOX.format(*r) for r in (
    ("첫방문 이벤트_쁘띠", "4,000", "2,000", "주름보톡스 1부위 (국산)"), ("첫방문 이벤트_쁘띠", "16,000", "8,000", "턱보톡스 50U (국산)"), ("국산 보톡스", "20,000", "10,000", "주름보톡스 1부위 (국산)"),
    ("독일산 보톡스", "9,000", "7,000", "주름보톡스 1부위 (독일산)"), ("국산 보톡스", "26,000", "16,000", "턱보톡스 50U (국산)"), ("리프팅 특가", "190,000", "99,000", "슈링크 유니버스 300샷 + 주름보톡스 3부위"),
    ("슈링크 유니버스", "180,000", "95,000", "슈링크 유니버스 300샷"), ("울쎄라", "900,000", "500,000", "울쎄라 모공삭제 패키지 I"), ("윤곽 관리", "300,000", "7,000", "#사각턱개선 #브이라인 50유닛"),
    ("리쥬란 스킨부스터", "90,000", "40,000", "리쥬란 스킨부스터 (MTS) 2cc"), ("리쥬란 힐러", "350,000", "180,000", "리쥬란 힐러 2cc 1회"), ("쥬베룩 볼륨", "330,000", "170,000", "쥬베룩 볼륨 2cc 1회"),
    ("여성 상체 제모", "19,000", "9,900", "겨드랑이 or 인중 3회 체험가"), ("남성 상체 제모", "9,000", "3,000", "겨드랑이 3회 체험가"))) + "</ul>"
ROW = "<label><div><input type='checkbox'><span>{0}</span></div><div><span>{1}만</span><span>{2}원</span></div></label>"
GROUP = lambda name, desc, *rows: f"<div class='item-group'><div><span>{name}</span></div><div>{desc}</div><div>{''.join(ROW.format(*r) for r in rows)}</div></div>"
TITLE_ABOVE = "<p>26.12.01~26.12.31 | VAT 별도</p><div><h2>보톡스</h2>" + GROUP("주름보톡스 1부위당", "표정주름 완화+탄력까지", ("국산", "2.2", "19,000"), ("국산 프리미엄", "3.4", "29,000"), ("독일산/영국산", "4.5", "15,000")) + GROUP("쥬베룩 볼륨 1병(8cc)", "자연스러운 볼륨", ("1회", "58", "500,000"), ("3회", "152", "1,300,000")) \
    + "</div><div><h2>레이저 제모</h2><div><h3>여성 제모 (5회 기준)</h3>" + GROUP("겨드랑이", "", ("1회", "0.6", "5,000"), ("5회", "2.4", "20,000")) + "</div><div><h3>남성 제모 (5회 기준)</h3>" + GROUP("겨드랑이", "", ("5회", "1.2", "10,000")) + "</div></div>"
EVENT = lambda name, when, old, new: f"<div><div><p><span>{name}</span> <a>자세히 보기 -></a></p><p>{when}</p><div><del>{old}원</del><div><b>{new}</b><span>원</span></div></div></div><div><button>시술 담기</button><button>선택 취소</button></div></div>"
WITH_BUTTONS = "<p>부가세 10% 별도</p>" + EVENT("[EVENT] [국산] 턱 톡신 50U", "", "55,000", "29,000") + EVENT("[EVENT] [국산] 주름 톡신 1부위", "12월11일 ~ 12월31일", "59,000", "35,000") + EVENT("[EVENT] 슈링크 300샷", "11월13일 ~ 11월30일", "300,000", "50,000") \
    + "<ul><li><a><b>리쥬란힐러</b><p>229,000 원 부터</p></a></li></ul><div><p>오리지날 리쥬란힐러 1CC</p><p>229,000원</p></div><div><p>오리지날 리쥬란힐러2cc</p><p>390,000원</p></div>"
SLIDE = lambda group, name, new, old, text: f"<div><div><div>{group}</div><div>{name}</div><div><dl><dd><div>{new}만원</div><div>{old}만원</div></dd></dl></div><div>{text}</div></div></div>"
SLIDES = "<div>" + SLIDE("톡신 이벤트", "턱보톡스(국산) 50단위", "2.9", "5.5", "V라인 마무리까지") + SLIDE("톡신 이벤트", "국산 나비존 스킨보톡스", "4.9", "9", "매끄러운 모공") + SLIDE("톡신 이벤트", "얼굴전체 스킨보톡스(국산)", "12.9", "25", "잔주름을 한 번에") \
    + SLIDE("필러 이벤트", "쥬베룩볼륨 볼류마이징 1병 3회 패키지", "119", "200", "서서히 차오르는") + SLIDE("제모 이벤트", "(여)겨드랑이5회", "5", "7.5", "레이저 제모") \
    + SLIDE("스킨부스터 이벤트", "리쥬란힐러 2cc 1회", "23", "0", "속부터 채우는") + "</div>"


def test_real_layouts(fresh):
    items = db.rows("SELECT * FROM 시술")
    def look(html, title=""):
        got = watch.find_prices([watch.read(f"<html><head><title>{title} | 병원</title></head><body>{html}</body></html>".encode(), "https://a.kr/")], items)
        return {k: (v["이벤트가"], v["정가"], v["조건"]) for k, v in got.items()}, got
    a, got = look(NAME_BELOW)
    assert a == dict(wrinkle=(10000, 20000, "첫 방문 2,000원 +VAT"), jaw=(16000, 26000, "첫 방문 8,000원 +VAT"), shurink=(95000, 180000, ""), rejuran=(180000, 350000, ""), armpit=(3300, 6333, "3회 9,900원 +VAT"))
    assert (got["wrinkle"]["VAT"], got["wrinkle"]["종료일"], got["wrinkle"]["상품"]) == ("별도", "2026-12-31", "주름보톡스 1부위 (국산)")
    a, got = look(TITLE_ABOVE)
    assert a == dict(wrinkle=(19000, 22000, ""), volume1=(500000, 580000, ""), volume3=(1300000, 1520000, ""), armpit=(4000, 4800, "5회 20,000원 +VAT")) and got["wrinkle"]["종료일"] == "2026-12-31"
    a, got = look(WITH_BUTTONS)
    assert a == dict(jaw=(29000, 55000, ""), wrinkle=(35000, 59000, ""), rejuran=(390000, None, ""))                     # 끝난 이벤트, '부터' 가격, 1cc는 뺀다
    assert got["wrinkle"]["종료일"] == "2026-12-31" and got["jaw"]["종료일"] is None and got["jaw"]["VAT"] == "별도"
    assert look(SLIDES)[0] == dict(jaw=(29000, 55000, ""), skinbotox=(129000, 250000, "용량 표시 없음"), volume3=(1190000, 2000000, ""), armpit=(10000, 15000, "5회 50,000원"), rejuran=(230000, None, ""))      # 정가 '0만원'은 이름도 가격도 아니다
    row = GROUP("주름보톡스 1부위(국산)", "", ("1회", "1.7", "8,900"))
    assert look(row, "첫방문이벤트")[0]["wrinkle"][2] == "첫 방문" and look(row + "<p>※카카오톡 플러스친구 혜택</p>", "SUPER SALE 금토이벤트")[0]["wrinkle"][2] == "카카오톡 친구·금·토"


def test_names_for_changes():
    page = lambda html: watch.signs(watch.read(f"<html><body>{html}</body></html>".encode()))
    assert list(page(TITLE_ABOVE))[1:3] == ["주름보톡스 1부위당 · 국산 19,000원", "주름보톡스 1부위당 · 국산 프리미엄 29,000원"] and "겨드랑이 · 5회 20,000원" in page(TITLE_ABOVE)
    assert "첫방문 이벤트_쁘띠 · 주름보톡스 1부위 (국산) 2,000원" in page(NAME_BELOW) and "[EVENT] 슈링크 300샷 · 11월13일 ~ 11월30일 50,000원" in page(WITH_BUTTONS)
    assert page("<div><p>강동점 10:13 김**님이 예약했어요!</p><p>수분관리 30,000원</p></div><p>오늘 진료시간은 21:00까지</p><p>점심 13:00~14:00</p>") == {"점심 13:00~14:00": 0, "수분관리 30,000원": 0}


def test_amounts():
    assert watch.amount("리쥬란 2cc 3회") == {"cc": {2}, "회": {3}} and watch.amount("주름보톡스 1부위당 50유닛") == {"부위": {1}, "u": {50}} and watch.amount("얼굴 개당") == {"개": {1}} and watch.amount("쥬베룩 볼륨 1앰플") == {"병": {1}}
    assert watch.bundle("슈링크 300샷＋리쥬란") and watch.bundle("2＋1부위") and watch.bundle("V라인 패키지") and not watch.bundle("리쥬란 HB+ 1cc") and not watch.bundle("쥬베룩볼륨 1병 3회 패키지")
    assert watch.end_of(["08월11일 ~ 08월31일"]) == "2026-08-31" and watch.end_of(["11/1~11/30", "26.12.01~26.12.31"]) == "2026-12-31"
    assert not [n for n, p in watch.LIMIT if p.search("현금, 토스 결제") or p.search("평일/토 진료시간과 동일") or p.search("첫시술 추천")]


def only_uni(base):
    db.run("UPDATE 병원 SET 자동확인=0")
    db.run("UPDATE 병원 SET 자동확인=1, 홈페이지=?, 감시주소=NULL WHERE 병원ID='uni'", base + "/")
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
    assert json.loads(w["국산 주름보톡스 1부위"]["자료"])["상품"] == "주름보톡스 1부위 (국산)"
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
    fake.STATE["extra"] = "<p>오늘 천호점의 진료시간은 21:00 까지입니다.</p>"; watch.homes()
    assert waiting() == []                                                       # 날마다 저절로 바뀌는 줄은 알리지 않는다
    again(); fake.STATE["extra"] = "<p>필러 1cc 150,000원</p><p>인모드 40,000원</p><img src='/img/new.jpg'>"
    watch.homes()
    w = waiting()
    assert [r["항목"] for r in w] == ["홈페이지 문구"] and json.loads(w[0]["자료"])["그림"] == 1
    assert json.loads(w[0]["자료"])["목록"] == ["필러 1cc 150,000원 (새 상품)", "인모드 40,000원 (새 상품)", "새 그림 1개"]
    again(); fake.STATE["extra"] = "<p>필러 1cc 150,000원</p><p>인모드 30,000원</p><p>1월 1일 휴진합니다</p><img src='/v2/img/new.jpg'>"; watch.homes()
    w = waiting()                                                                # 아직 안 본 것은 뒤에 이어 붙이고, 폴더 이름만 바뀐 그림은 알리지 않는다
    assert len(w) == 1 and json.loads(w[0]["자료"])["목록"] == ["1월 1일 휴진합니다", "인모드 40,000원 → 30,000원", "필러 1cc 150,000원 (새 상품)", "인모드 40,000원 (새 상품)", "새 그림 1개"]
    watch.settle(w[0]["번호"], "무시", "시험"); again(); fake.STATE["extra"] = "<p>필러 1cc 150,000원</p>"; watch.homes()
    assert json.loads(waiting()[0]["자료"])["목록"] == ["인모드 30,000원 (없어짐)", "1월 1일 휴진합니다 (지워짐)"]


def test_moved_or_first_seen_is_not_news(fresh):
    only_uni(fresh); fake.STATE["extra"] = "<p>필러 1cc 150,000원</p>"; watch.homes(); again()
    fake.STATE.update(extra="", event="<p>필러 1cc 150,000원</p>"); watch.homes()
    assert waiting() == []                                                       # 다른 페이지로 옮긴 상품은 새 상품도, 없어진 상품도 아니다
    db.run("UPDATE 페이지 SET 줄='[\"예전 방식으로 적은 줄\"]'"); again(); fake.STATE["extra"] = "<p>인모드 40,000원</p>"; watch.homes()
    assert waiting() == []                                                       # 견줄 것이 없으면(처음이거나 예전 방식) 적어 두기만 한다


def test_first_visit_price_change(fresh):
    only_uni(fresh); watch.homes(); again()
    assert waiting() == [] and now_price()["조건"] == "첫 방문 1,900원 +VAT"
    fake.STATE["extra"] = "<div><p>[첫방문] 주름보톡스 1부위 (국산)</p><p>1,100원</p></div>"; watch.homes()
    w = waiting(); assert [(r["항목"], r["이전값"], r["새값"]) for r in w] == [("국산 주름보톡스 1부위", "첫 방문 1,900원 +VAT", "첫 방문 1,100원 +VAT")]
    watch.settle(w[0]["번호"], "반영", "시험")
    assert (now_price()["표시"], now_price()["조건"]) == (9900, "첫 방문 1,100원 +VAT")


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
    a = rules.apps()[0]; assert (a["이름"], a["지금"]["순위"], a["지금"]["평가수"], a["지금"]["평점"], a["지금"]["분야"]) == ("강남언니", 3, 61234, 4.81, "의료")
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
