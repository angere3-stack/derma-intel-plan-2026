"""저장소(SQLite). 값이 바뀌면 옛 줄을 고치지 않고 새 줄로 쌓아 언제 무엇이 바뀌었는지 되짚는다."""
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import seed

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("MELLOW_DATA") or ROOT / "data")
BOOK = Path(os.environ.get("MELLOW_BOOK") or ROOT / "app" / "수가표.txt")      # 처음 넣을 수가표. 병원 내부 자료라 저장소에는 없고, 없으면 앱에서 PDF를 올린다
KST = timezone(timedelta(hours=9))
_fake, _t0 = os.environ.get("MELLOW_NOW"), time.time()          # 시험할 때만 쓰는 가짜 시각


def now():
    if _fake: return datetime.fromisoformat(_fake) + timedelta(seconds=time.time() - _t0)
    return datetime.now(KST).replace(tzinfo=None)
def stamp(): return now().strftime("%Y-%m-%d %H:%M:%S")
def today(): return now().strftime("%Y-%m-%d")


SCHEMA = """
CREATE TABLE IF NOT EXISTS 병원(병원ID TEXT PRIMARY KEY, 이름 TEXT, 짧은이름 TEXT, 묶음 TEXT, 주소 TEXT, 전화 TEXT, 홈페이지 TEXT,
  자동확인 INTEGER DEFAULT 0, 감시주소 TEXT, 점심 TEXT, 출처 TEXT, 메모 TEXT, 순서 INTEGER, 비교 INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS 진료시간(번호 INTEGER PRIMARY KEY, 병원ID TEXT, 요일 INTEGER, 시작 TEXT, 마감 TEXT, 출처 TEXT, 확인일 TEXT, 등록 TEXT, 등록자 TEXT);
CREATE TABLE IF NOT EXISTS 시술(시술ID TEXT PRIMARY KEY, 분류 TEXT, 이름 TEXT, 기준 TEXT, 수가표키 TEXT, 곱 REAL DEFAULT 1, 찾는말 TEXT, 순서 INTEGER, 사용 INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS 가격(번호 INTEGER PRIMARY KEY, 병원ID TEXT, 시술ID TEXT, 이벤트가 INTEGER, 정가 INTEGER, VAT TEXT, 조건 TEXT, 시작일 TEXT, 종료일 TEXT,
  출처 TEXT, 확인일 TEXT, 등록 TEXT, 등록자 TEXT);
CREATE TABLE IF NOT EXISTS 채널기록(번호 INTEGER PRIMARY KEY, 병원ID TEXT, 플랫폼 TEXT, 날짜 TEXT, 친구수 INTEGER, 평점 REAL, 만점 INTEGER, 리뷰수 INTEGER, 등록 TEXT, 등록자 TEXT);
CREATE TABLE IF NOT EXISTS 입점(번호 INTEGER PRIMARY KEY, 병원ID TEXT, 플랫폼 TEXT, 상태 TEXT, 이벤트 INTEGER, 확인일 TEXT, 등록 TEXT, 등록자 TEXT);
CREATE TABLE IF NOT EXISTS 상권기록(장소 TEXT, 시각 TEXT, 혼잡도 TEXT, 인구최소 INTEGER, 인구최대 INTEGER, 결제수준 TEXT, 결제건수 INTEGER, 결제최소 INTEGER, 결제최대 INTEGER,
  결제시각 TEXT, 자료 TEXT, 수집 TEXT, PRIMARY KEY(장소, 시각));
CREATE TABLE IF NOT EXISTS 위치(위치ID INTEGER PRIMARY KEY, 이름 TEXT, 위도 REAL, 경도 REAL, 장소 TEXT, 기준 INTEGER DEFAULT 0, 등록 TEXT);
CREATE TABLE IF NOT EXISTS 위치기록(번호 INTEGER PRIMARY KEY, 위치ID INTEGER, 종류 TEXT, 시각 TEXT, 자료 TEXT);
CREATE TABLE IF NOT EXISTS 앱(앱ID INTEGER PRIMARY KEY, 이름 TEXT, 순서 INTEGER);
CREATE TABLE IF NOT EXISTS 앱기록(번호 INTEGER PRIMARY KEY, 앱ID INTEGER, 시각 TEXT, 평점 REAL, 평가수 INTEGER, 순위 INTEGER, 분야 TEXT, 갱신일 TEXT, 제목 TEXT);
CREATE TABLE IF NOT EXISTS 네이버기록(번호 INTEGER PRIMARY KEY, 병원ID TEXT, 시각 TEXT, 글수 INTEGER, 최근글 INTEGER, 관심도 TEXT);
CREATE TABLE IF NOT EXISTS 변경이력(번호 INTEGER PRIMARY KEY, 시각 TEXT, 병원ID TEXT, 항목 TEXT, 이전값 TEXT, 새값 TEXT, 주소 TEXT, 상태 TEXT, 처리자 TEXT, 처리시각 TEXT, 자료 TEXT);
CREATE TABLE IF NOT EXISTS 페이지(주소 TEXT PRIMARY KEY, 병원ID TEXT, 확인시각 TEXT, 결과 TEXT, 줄 TEXT, 그림 TEXT, 실패 INTEGER DEFAULT 0, 다음시각 TEXT, 찾은가격 TEXT);
CREATE TABLE IF NOT EXISTS 수가표판(판ID INTEGER PRIMARY KEY, 파일 TEXT, 판 TEXT, 기준일 TEXT, 올린시각 TEXT, 올린사람 TEXT, 상태 TEXT, 항목수 INTEGER, 요약 TEXT);
CREATE TABLE IF NOT EXISTS 수가항목(판ID INTEGER, 순서 INTEGER, 키 TEXT, 분류 TEXT, 묶음 TEXT, 이름 TEXT, 구분 TEXT, 가격 INTEGER, VAT TEXT, 비고 TEXT, 쪽 INTEGER, PRIMARY KEY(판ID, 순서));
CREATE TABLE IF NOT EXISTS 규칙(번호 INTEGER PRIMARY KEY, 이름 TEXT, 값 REAL, 단위 TEXT, 알림 INTEGER, 설명 TEXT, 사용 INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS 평가(번호 INTEGER PRIMARY KEY, 시각 TEXT, 규칙 INTEGER, 문장 TEXT, 도움 INTEGER, 사용자 TEXT);
CREATE TABLE IF NOT EXISTS 사용자(이메일 TEXT PRIMARY KEY, 이름 TEXT, 권한 TEXT, 상태 TEXT, 등록 TEXT, 최근접속 TEXT);
CREATE TABLE IF NOT EXISTS 아이폰(번호 INTEGER PRIMARY KEY, 이메일 TEXT, 주소 TEXT UNIQUE, 공개키 TEXT, 비밀값 TEXT, 등록 TEXT, 실패 INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS 알림기록(키 TEXT PRIMARY KEY, 시각 TEXT, 제목 TEXT, 내용 TEXT, 탭 TEXT, 받는사람 TEXT, 보냄 INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS 조사기록(번호 INTEGER PRIMARY KEY, 시작 TEXT, 끝 TEXT, 누가 TEXT, 결과 TEXT);
CREATE TABLE IF NOT EXISTS 수집상태(이름 TEXT PRIMARY KEY, 시각 TEXT, 성공시각 TEXT, 상태 TEXT, 내용 TEXT);
CREATE TABLE IF NOT EXISTS 설정(이름 TEXT PRIMARY KEY, 값 TEXT);
CREATE INDEX IF NOT EXISTS i1 ON 가격(병원ID, 시술ID);
CREATE INDEX IF NOT EXISTS i2 ON 채널기록(병원ID, 플랫폼, 날짜);
CREATE INDEX IF NOT EXISTS i3 ON 변경이력(상태, 시각);
CREATE INDEX IF NOT EXISTS i4 ON 위치기록(위치ID, 종류, 시각);
"""
SETTINGS = {"신선도_가격": "14", "신선도_시간": "90", "신선도_채널": "14", "신선도_입점": "30", "조용한시작": "21:00", "조용한끝": "09:00", "알림켬": "1"}


@contextmanager
def connect():
    c = sqlite3.connect(DATA / "mellow.db", timeout=20)
    c.row_factory = lambda cur, row: {d[0]: v for d, v in zip(cur.description, row)}
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def rows(sql, *a):
    with connect() as c: return c.execute(sql, a).fetchall()
def one(sql, *a):
    with connect() as c: return c.execute(sql, a).fetchone()
def run(sql, *a):
    with connect() as c: return c.execute(sql, a).lastrowid
def add(table, _how="INSERT", **v):
    return run(f"{_how} INTO {table}({','.join(v)}) VALUES({','.join('?' * len(v))})", *v.values())
def get(name, default=""):
    r = one("SELECT 값 FROM 설정 WHERE 이름=?", name)
    return r["값"] if r else SETTINGS.get(name, default)
def put(name, value): add("설정", "INSERT OR REPLACE", 이름=name, 값=str(value))


def init():
    """표를 만들고, 비어 있으면 초기 자료를 넣는다"""
    DATA.mkdir(parents=True, exist_ok=True)
    os.chmod(DATA, 0o700)
    (DATA / "수가표").mkdir(exist_ok=True)
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        have = {r["name"] for r in c.execute("PRAGMA table_info(가격)")}
        for name in ("마취", "관리"):                                    # 먼저 쓰던 저장소에는 없는 칸. 값은 포함·별도, 모르면 비워 둔다
            if name not in have: c.execute(f"ALTER TABLE 가격 ADD COLUMN {name} TEXT")
    if not one("SELECT 1 FROM 병원 LIMIT 1"): _fill()
    if not one("SELECT 1 FROM 입점 LIMIT 1"):
        for cid, p, state, n in seed.table(seed.LISTINGS):
            if one("SELECT 1 FROM 병원 WHERE 병원ID=?", cid): add("입점", 병원ID=cid, 플랫폼=p, 상태=state, 이벤트=int(n) if n else None, 확인일=seed.LISTING_DAY, 등록=stamp(), 등록자="초기 자료")


def _fill():
    t, day, num = stamp(), seed.DAY, lambda s: float(s) if "." in s else int(s) if s else None
    for i, r in enumerate(seed.table(seed.CLINICS)):
        add("병원", **dict(zip("병원ID 이름 짧은이름 묶음 주소 전화 홈페이지 자동확인 점심 출처 메모".split(), r)), 순서=i, 감시주소=seed.WATCH.get(r[0]))
    src = {r[0]: r[9] for r in seed.table(seed.CLINICS)}
    for cid, *days in seed.table(seed.HOURS):
        for d in range(7):
            if days[d] == "=": days[d] = days[d - 1]
            a, _, b = days[d].partition("-")
            add("진료시간", 병원ID=cid, 요일=d, 시작=a or None, 마감=b or None, 출처=src[cid], 확인일=day, 등록=t, 등록자="초기 자료")
    for i, r in enumerate(seed.table(seed.ITEMS, ";")):
        add("시술", 시술ID=r[0], 분류=r[1], 이름=r[2], 기준=r[3], 수가표키=r[4], 곱=float(r[5]), 찾는말=r[6], 순서=i)
    for r in seed.table(seed.PRICES):
        add("가격", 병원ID=r[0], 시술ID=r[1], 이벤트가=num(r[2]), 정가=num(r[3]), VAT=r[4], 조건=r[5], 시작일=r[6] or None, 종료일=r[7] or None, 출처=r[8], 확인일=day, 등록=t, 등록자="초기 자료")
    for r in seed.table(seed.CHANNELS):
        add("채널기록", 병원ID=r[0], 플랫폼=r[1], 날짜=day, 친구수=num(r[2]), 평점=num(r[3]), 만점=num(r[4]), 리뷰수=num(r[5]), 등록=t, 등록자="초기 자료")
    for i, (aid, name) in enumerate(seed.APPS): add("앱", 앱ID=aid, 이름=name, 순서=i)
    for r in seed.table(seed.RULES): add("규칙", 번호=int(r[0]), 이름=r[1], 값=num(r[2]), 단위=r[3], 알림=int(r[4]), 설명=r[5])
    name, lat, lon = seed.stations()[0]
    add("위치", 이름=name + "역", 위도=lat, 경도=lon, 장소="POI050", 기준=1, 등록=t)
    if BOOK.exists():
        items, head = read_book(BOOK.read_text(encoding="utf-8"))
        save_book(items, head["판"], head["기준일"], "초기 자료", "초기 자료", "적용", {})


def read_book(text):
    """'분류|묶음|이름|구분=가격; 구분=가격' 꼴의 글을 항목 목록으로 바꾼다"""
    from .pricebook import key_of
    head, items = {}, []
    for line in text.splitlines():
        if line.startswith("#"):
            head.update(p.split("=") for p in line[1:].split() if "=" in p)
        elif line.strip():
            cat, grp, name, prices = line.split("|")
            for part in prices.split("; "):
                unit, _, p = part.rpartition("=")
                p, _, note = p.partition(" ")
                it = dict(cat=cat, grp=grp, name=name, unit=unit, price=int(p), vat="별도", note=note, page=int(head.get("쪽", 0)))
                items.append(dict(it, key=key_of(it)))
    return items, head


def write_book(items, version, date):
    """항목 목록을 위와 같은 글로 바꾼다"""
    out, last = [f"# 판={version} 기준일={date}"], None
    for i in items:
        if i["page"] != last: out.append(f"# 쪽={i['page']}")
        last, head = i["page"], f"{i['cat']}|{i['grp']}|{i['name']}|"
        cell = f"{i['unit']}={i['price']}" + (f" {i['note']}" if i["note"] else "")
        if out[-1].startswith(head): out[-1] += "; " + cell
        else: out.append(head + cell)
    return "\n".join(out) + "\n"


def save_book(items, version, date, filename, who, status, summary):
    bid = add("수가표판", 파일=filename, 판=version, 기준일=date, 올린시각=stamp(), 올린사람=who, 상태=status, 항목수=len(items), 요약=json.dumps(summary, ensure_ascii=False))
    with connect() as c:
        c.executemany("INSERT INTO 수가항목 VALUES(?,?,?,?,?,?,?,?,?,?,?)", [
            (bid, n, i["key"], i["cat"], i["grp"], i["name"], i["unit"], i["price"], i["vat"], i["note"], i["page"]) for n, i in enumerate(items)])
    return bid


def book_items(bid):
    names = dict(키="key", 분류="cat", 묶음="grp", 이름="name", 구분="unit", 가격="price", VAT="vat", 비고="note", 쪽="page")
    return [{names[k]: v for k, v in r.items() if k in names} for r in rows("SELECT * FROM 수가항목 WHERE 판ID=? ORDER BY 순서", bid)]


def current_book(): return one("SELECT * FROM 수가표판 WHERE 상태='적용' ORDER BY 판ID DESC LIMIT 1")


def backup():
    """하루 한 번 복사본을 만들고 14일치만 남긴다"""
    folder = DATA / "백업"
    folder.mkdir(exist_ok=True)
    with connect() as c, sqlite3.connect(folder / f"mellow-{now():%Y%m%d}.db") as b: c.backup(b)
    b.close()
    for old in sorted(folder.glob("mellow-*.db"))[:-14]:
        if re.fullmatch(r"mellow-\d{8}\.db", old.name): old.unlink()
    ago = lambda d: (now() - timedelta(days=d)).strftime("%Y-%m-%d")
    run("UPDATE 상권기록 SET 자료='' WHERE 시각<? AND 자료<>''", ago(3))               # 지난 인구·결제 숫자는 남기고, 화면에 안 쓰는 상세 자료만 지운다
    run("DELETE FROM 위치기록 WHERE 시각<?", ago(120))
