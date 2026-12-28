"""접속 허용, 수가표 올리기, 입력과 조사 버튼 시험"""
import io
import json
import time

import pytest

import fake
from app import db, pricebook, rules, server

BOSS, STAFF = {"Tailscale-User-Login": "me@example.com", "Tailscale-User-Name": "Me"}, {"Tailscale-User-Login": "staff@example.com", "Tailscale-User-Name": "=?utf-8?q?=EC=8B=A4=EC=9E=A5?="}


@pytest.fixture()
def web(fresh):
    db.put("관리자", "me@example.com"); db.put("이름표", "studio.test.ts.net")
    c = server.app.test_client()
    c.do = lambda 일, who=BOSS, **v: c.post("/api/do", json={"일": 일, **v}, headers={**who, "X-App": "mellow"})
    c.all = lambda who=BOSS: c.get("/api/all", headers=who)
    return c


def test_only_allowed_people(web):
    assert web.get("/api/all").status_code == 403                                    # 이름표 없는 접속
    assert web.all().status_code == 200 and web.all().json["나"]["권한"] == "관리"
    r = web.all(STAFF); assert r.status_code == 403 and r.json["막힘"] == "대기"
    assert web.do("조사", STAFF).status_code == 403 and web.get("/api/export.xlsx", headers=STAFF).status_code == 403
    assert [u["이름"] for u in web.all().json["사용자"]] == ["Me", "실장"]
    web.do("사용자", 이메일="staff@example.com", 상태="허용"); r = web.all(STAFF)
    assert r.status_code == 200 and r.json["사용자"] == [] and web.do("사용자", STAFF, 이메일="x@y.z", 상태="허용").status_code == 400
    web.do("사용자", 이메일="staff@example.com", 상태="삭제"); assert web.all(STAFF).json["막힘"] == "대기"
    web.do("사용자", 이메일="new@example.com", 상태="허용"); assert web.all({"Tailscale-User-Login": "New@Example.com"}).status_code == 200


def test_foreign_requests_refused(web):
    assert web.get("/", headers={"Host": "evil.example"}).status_code == 403 and web.get("/", headers={"Host": "studio.test.ts.net:9500"}).status_code == 200
    assert web.post("/api/do", json={"일": "조사"}, headers=BOSS).status_code == 403
    assert web.get("/..%2fserver.py").status_code in (403, 404) and web.get("/health").json["ok"]


def test_survey_button(web):
    db.run("UPDATE 병원 SET 자동확인=0 WHERE 병원ID<>'uni'"); db.run("UPDATE 병원 SET 홈페이지=?, 감시주소=NULL WHERE 병원ID='uni'", fake.start() + "/")
    db.put("키_서울", "good"); db.put("키_공공", "good+key==")
    assert web.do("조사").json["끝"] == ""
    for _ in range(100):
        r = web.get("/api/run", headers=BOSS).json
        if r["끝"]: break
        time.sleep(0.05)
    assert {k: v["상태"] for k, v in r["단계"].items()} == dict(상권="성공", 홈페이지="성공", 위치="성공", 앱="성공", 네이버="안내")
    d = web.all().json; assert d["위치"][0]["상권"]["낮"] and d["앱"][0]["지금"]["순위"] == 3 and d["지난조사"]["누가"] == "Me"


def test_key_is_tested_and_hidden(web):
    assert web.do("키저장", 이름="키_서울", 값="bad1").json["상태"] == "실패"
    r = web.do("키저장", 이름="키_서울", 값=" good\n"); assert r.json["상태"] == "성공"
    assert web.all().json["열쇠"]["키_서울"] is True and '"good"' not in web.all().text
    assert web.do("키저장", 이름="키_서울", 값="<b>").status_code == 400


def test_inputs(web):
    ok = web.do("가격저장", 병원ID="generis", 시술ID="wrinkle", 이벤트가="12,000", VAT="별도", 종료일="2027-01-31"); assert ok.status_code == 200
    p = lambda i: next(p for p in web.all().json["가격"] if p["id"] == i)
    r = next(r for r in p("wrinkle")["목록"] if r["병원ID"] == "generis"); assert (r["낮"], r["상태"], r["출처"]) == (13200, "진행", "직접 입력 (Me)")
    assert "숫자만" in web.do("가격저장", 병원ID="generis", 시술ID="wrinkle", 이벤트가="만원").json["안내"]
    assert "빠릅니다" in web.do("가격저장", 병원ID="generis", 시술ID="wrinkle", 이벤트가="9000", 시작일="2027-01-31", 종료일="2027-01-01").json["안내"]
    web.do("가격저장", 병원ID="generis", 시술ID="wrinkle", 이벤트가=""); assert not any(r["병원ID"] == "generis" for r in p("wrinkle")["목록"])
    web.do("가격저장", 병원ID="mellow", 시술ID="wrinkle", 이벤트가="19000", VAT="별도", 종료일="2027-01-31"); assert p("wrinkle")["멜로우"]["값"] == 20900 and "이벤트" in p("wrinkle")["멜로우"]["근거"]
    web.do("채널저장", 병원ID="mellow", 값={"구글": {"평점": "4.9", "리뷰수": "30"}, "카카오톡": {"친구수": ""}, "가짜": {"친구수": "1"}})
    g = next(c for c in web.all().json["채널"] if c["이름"] == "구글"); m = next(r for r in g["목록"] if r["병원ID"] == "mellow"); assert (m["수"], m["평점"], m["확인일"]) == (30, 4.9, "2026-12-29")
    web.do("시간저장", 병원ID="mellow", 시간=[["10:00", "20:30"]] * 5 + [["09:30", "16:00"], None], 점심="13:00-14:00")
    assert not any("마감 뒤에도" in s["문장"] and "9곳" in s["문장"] for s in web.all().json["문장"])
    assert "월요일" in web.do("시간저장", 병원ID="mellow", 시간=[["20:00", "10:00"]] + [None] * 6, 점심="").json["안내"]
    web.do("병원저장", 이름="새봄피부과의원 천호점", 묶음="피부과 전문의", 홈페이지="https://example.com", 자동확인=True, 비교=True); assert web.all().json["병원"][-1]["짧은이름"] == "새봄"
    assert "https" in web.do("병원저장", 병원ID="uni", 홈페이지="javascript:alert(1)").json["안내"]
    web.do("시술저장", 이름="인모드 1부위", 분류="리프팅", 곱=1, 수가표키="", 찾는말="인모드"); assert web.all().json["가격"][-1]["이름"] == "인모드 1부위"
    web.do("규칙저장", 번호=1, 값="10", 사용=True, 알림=True); assert not any(s["규칙"] == 1 and s["등급"] == "뒤처짐" for s in web.all().json["문장"])
    hit = web.get("/api/places?q=%EC%84%B1%EC%88%98%EC%97%AD", headers=BOSS).json; assert hit[0]["이름"] == "성수역"
    db.put("키_서울", "good"); db.put("키_공공", "good+key=="); r = web.do("위치추가", **hit[0]); assert "피부과 진료 18곳" in r.json["내용"], r.json
    pl = web.all().json["위치"]; assert pl[1]["이름"] == "성수역" and pl[1]["장소이름"] == "성수카페거리" and pl[1]["상권"]["낮"]
    assert web.do("위치삭제", 위치ID=pl[0]["위치ID"]).status_code == 400 and web.do("위치삭제", 위치ID=pl[1]["위치ID"]).status_code == 200


def test_excel(web):
    from openpyxl import load_workbook
    db.add("변경이력", 시각=db.stamp(), 병원ID="uni", 항목="문구", 이전값="", 새값="=1+1", 상태="무시")
    wb = load_workbook(io.BytesIO(web.get("/api/export.xlsx", headers=BOSS).data))
    assert wb.sheetnames == ["가격 비교", "진료시간", "친구·리뷰 기록", "앱 입점", "수가표", "상권 기록", "지정 위치 병원", "변경 이력"]
    assert all("내부 참고용" in ws["A1"].value for ws in wb) and wb["수가표"].max_row == 22 and wb["변경 이력"]["E3"].data_type == "s"
    ws = wb["가격 비교"]; assert all(ws.cell(r, 14).value for r in range(3, ws.max_row + 1))                        # 출처가 빠진 줄이 없다


# ── 수가표 올리기 ───────────────────────────────────────────
def test_upload(web, monkeypatch):
    items, head = db.read_book(db.BOOK.read_text(encoding="utf-8"))
    real = dict(items=items, version=head["판"], date=head["기준일"], found=len(items), problems=[])
    send = lambda data=b"%PDF-1.4 sample": web.post("/api/book", data={"file": (io.BytesIO(data), "수가표.pdf")}, headers={**BOSS, "X-App": "mellow"})
    assert "PDF 파일만" in send(b"hello").json["안내"] and "읽지 못했습니다" in send(b"%PDF-1.4 broken").json["안내"]
    monkeypatch.setattr(pricebook, "parse_pdf", lambda p: real); assert send().json["결과"] == "같음" and web.all().json["수가표"]["원본"]

    def month(date, edit):
        items = [dict(i) for i in real["items"]]; items = edit(items)
        monkeypatch.setattr(pricebook, "parse_pdf", lambda p: dict(real, items=items, date=date, version="V2", problems=[]))
    def jan(items):
        for i in items:
            if i["name"] == "이마" and "국산" in i["unit"]: i["price"] = 25000
        return [i for i in items if i["name"] != "예시 크림"] + [dict(items[0], name="새 시술", key="보톡스||새시술|")]
    month("2027-01-02", jan); r = send().json
    assert r["결과"] == "반영" and [len(r["요약"][k]) for k in ("변경", "추가", "삭제")] == [1, 1, 1] and r["요약"]["변경"][0]["이전"] == 20000
    d = web.all().json; assert d["수가표"]["지금"]["판"] == "V2" and next(p for p in d["가격"] if p["id"] == "wrinkle")["멜로우"]["값"] == 27500      # 올리자마자 비교 가격도 바뀐다
    web.do("수가표", 판ID=d["수가표"]["이전"]["판ID"], 결정="반영"); assert web.all().json["수가표"]["지금"]["판"] == "V1"

    month("2026-10-01", jan); r = send().json; assert r["결과"] == "확인 필요" and "오래된 파일" in r["요약"]["확인"][0] and web.all().json["수가표"]["지금"]["판"] == "V1"
    web.do("수가표", 판ID=r["판ID"], 결정="취소"); assert web.all().json["수가표"]["대기"] is None
    month("2027-02-01", lambda items: [i for i in items if i["page"] > 5]); r = send().json; assert r["결과"] == "확인 필요" and any("사라집니다" in t for t in r["요약"]["확인"]) and "턱보톡스 50U" in r["요약"]["끊김"]
    web.do("수가표", 판ID=r["판ID"], 결정="반영"); p = next(p for p in web.all().json["가격"] if p["id"] == "jaw"); assert p["끊김"] and p["멜로우"] is None


def test_start_without_price_list(web, monkeypatch, tmp_path):
    """저장소를 새로 받아 설치하면 수가표가 없다. 그래도 열리고, 앱에서 PDF를 올리면 채워진다"""
    items, head = db.read_book(db.BOOK.read_text(encoding="utf-8"))
    monkeypatch.setattr(db, "DATA", tmp_path); monkeypatch.setattr(db, "BOOK", tmp_path / "없음.txt"); db.init()
    db.put("관리자", "me@example.com"); db.put("이름표", "studio.test.ts.net")
    d = web.all().json; assert d["수가표"]["지금"] is None and all(p["멜로우"] is None and not p["끊김"] for p in d["가격"])
    monkeypatch.setattr(pricebook, "parse_pdf", lambda p: dict(items=items, version="V1", date="2026-11-01", found=20, problems=[]))
    r = web.post("/api/book", data={"file": (io.BytesIO(b"%PDF-1.4 sample"), "수가표.pdf")}, headers={**BOSS, "X-App": "mellow"}).json
    assert r["결과"] == "반영" and next(p for p in web.all().json["가격"] if p["id"] == "wrinkle")["멜로우"]["값"] == 22000


def test_price_extras(web):
    """정가·VAT·마취비·관리비가 화면 자료와 엑셀까지 이어진다"""
    one = lambda c: next(r for p in web.all().json["가격"] if p["id"] == "wrinkle" for r in p["목록"] if r["병원ID"] == c)
    before = one("uni"); assert before["마취"] is None and before["관리"] is None and before["정가"] == 19000
    web.do("가격저장", 병원ID="uni", 시술ID="wrinkle", 이벤트가="9900", 정가="19000", VAT="별도", 마취="포함", 관리="별도")
    r = one("uni"); assert (r["마취"], r["관리"], r["표시"], r["낮"]) == ("포함", "별도", 9900, before["낮"])          # 표시만 하고 비교 가격은 그대로다
    web.do("가격저장", 병원ID="uni", 시술ID="wrinkle", 이벤트가="9900", VAT="별도", 마취="<b>", 관리=""); assert one("uni")["마취"] is None and one("uni")["관리"] is None
    web.do("가격저장", 병원ID="mellow", 시술ID="wrinkle", 이벤트가="22000", 정가="33000", VAT="포함", 마취="포함", 종료일="2027-01-31")
    m = next(p for p in web.all().json["가격"] if p["id"] == "wrinkle")["멜로우"]; assert (m["값"], m["VAT"], m["정가"], m["마취"], m["이벤트"]) == (22000, "포함", 33000, "포함", True)
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(web.get("/api/export.xlsx", headers=BOSS).data))["가격 비교"]
    line = next([c.value for c in x] for x in ws.iter_rows(min_row=3) if x[1].value.startswith("주름보톡스") and x[2].value == "국산" and x[3].value == "멜로우"); assert line[5] == "포함" and line[15] == "포함"


def test_listings(web):
    row = lambda c: next(x["값"] for x in web.all().json["입점"]["목록"] if x["병원ID"] == c)
    assert row("uni")[0]["상태"] == "입점" and row("uni")[0]["이벤트"] == 0 and row("mellow")[0]["상태"] == "없음" and row("uni")[1] is None
    assert web.do("입점저장", 병원ID="uni", 값={"바비톡": {"상태": "입점", "이벤트": "3"}, "강남언니": {"상태": "", "이벤트": ""}}).status_code == 200
    assert row("uni")[1]["이벤트"] == 3 and row("uni")[0]["확인일"] == "2026-12-28"                                 # 고르지 않은 앱은 확인일이 바뀌지 않는다
    for bad in ({"바비톡": {"상태": "", "이벤트": "3"}}, {"바비톡": {"상태": "없음", "이벤트": "3"}}, {"바비톡": {"상태": "입점", "이벤트": "많음"}}, {"바비톡": {"상태": ""}}, {"모르는앱": {"상태": "입점"}}):
        assert web.do("입점저장", 병원ID="uni", 값=bad).status_code == 400
    web.do("입점저장", 병원ID="uni", 값={"바비톡": {"상태": "없음"}}); assert row("uni")[1]["상태"] == "없음" and row("uni")[1]["이벤트"] is None
    n = db.one("SELECT count(*) n FROM 입점")["n"]; db.init(); assert db.one("SELECT count(*) n FROM 입점")["n"] == n      # 다시 켜도 처음 자료가 겹쳐 들어가지 않는다


def test_old_storage_gets_new_columns(web):
    db.run("DROP TABLE 입점"); db.run("ALTER TABLE 가격 DROP COLUMN 마취"); db.run("ALTER TABLE 가격 DROP COLUMN 관리"); n = db.one("SELECT count(*) n FROM 가격")["n"]
    db.init(); db.init(); assert db.one("SELECT count(*) n FROM 가격")["n"] == n and "마취" in db.one("SELECT * FROM 가격") and db.one("SELECT 1 FROM 입점")


def test_gangnam_link_opens_the_app_site(web):
    assert web.all().json["플랫폼"]["강남언니"] == "https://unni.app/search?q={q}"


def test_강남언니_정리자료():
    u = rules.unni()
    if u is None: pytest.skip("강남언니 자료는 저장소에 올리지 않는다")
    assert u["확인일"] and u["시술"] and u["할일"] and all(r["주소"].startswith("https://unni.app/events/") for r in u["국내"])
    assert "작성자" not in json.dumps(u, ensure_ascii=False)
