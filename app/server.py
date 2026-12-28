"""아이폰 화면과 맥미니를 잇는 서버. 이 맥 안(127.0.0.1)에서만 열리고, 바깥 연결은 테일스케일이 맡는다."""
import gzip
import io
import json
import logging
import logging.handlers
import os
import re
import subprocess
import tempfile
import threading
import time
from email.header import decode_header, make_header
from pathlib import Path

from flask import Flask, abort, g, jsonify, request, send_file, send_from_directory

from . import collect, db, icon, jobs, pricebook, push, rules, seed, watch

WEB = Path(__file__).parent / "web"
PORT = int(os.environ.get("MELLOW_PORT", 8877))
TAILSCALE = ["/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/usr/local/bin/tailscale", "/opt/homebrew/bin/tailscale"]
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024
app.json.ensure_ascii, app.json.sort_keys = False, False
log = logging.getLogger("mellow")


class Stop(Exception):
    """사용자에게 그대로 보여 줄 안내"""


# ── 누가 접속했나 ────────────────────────────────────────────
def owner():
    """이 맥미니에 로그인된 테일스케일 계정 = 관리자"""
    for exe in TAILSCALE:
        if not os.path.exists(exe): continue
        try:
            s = json.loads(subprocess.run([exe, "status", "--json"], capture_output=True, timeout=15, env={**os.environ, "TAILSCALE_BE_CLI": "1"}).stdout)
            return s["User"][str(s["Self"]["UserID"])]["LoginName"].lower(), s["Self"]["DNSName"].rstrip(".")
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e: log.warning("테일스케일 상태를 읽지 못함: %s", type(e).__name__)
    return "", ""


def identify():
    """관리자 계정과 이 맥미니의 테일스케일 주소를 저장한다"""
    mail, name = owner()
    if not (mail and name): return False
    db.put("관리자", mail); db.put("이름표", name); db.put("주소", f"https://{name}:{os.environ.get('MELLOW_HTTPS', '9500')}")
    db.run("UPDATE 사용자 SET 권한='관리', 상태='허용' WHERE 이메일=?", mail)
    return True


def login():
    """테일스케일이 붙여 준 이름표로 사용자를 알아본다. 처음 온 사람은 '대기'로 두고 관리자가 허용한다"""
    dev = os.environ.get("MELLOW_DEV")
    mail = (request.headers.get("Tailscale-User-Login") or dev or "").strip().lower()
    if not mail: return None
    name = str(make_header(decode_header(request.headers.get("Tailscale-User-Name") or mail.split("@")[0])))
    u = db.one("SELECT * FROM 사용자 WHERE 이메일=?", mail)
    if not u:
        boss = mail == db.get("관리자") or mail == dev
        db.add("사용자", 이메일=mail, 이름=name, 권한="관리" if boss else "사용", 상태="허용" if boss else "대기", 등록=db.stamp(), 최근접속=db.stamp())
        u = db.one("SELECT * FROM 사용자 WHERE 이메일=?", mail)
    elif (u["최근접속"] or "")[:16] != db.stamp()[:16] or not u["이름"]: db.run("UPDATE 사용자 SET 최근접속=?, 이름=? WHERE 이메일=?", db.stamp(), u["이름"] or name, mail)
    return u


@app.before_request
def gate():
    host = request.host.split(":")[0]
    if host not in ("127.0.0.1", "localhost") and host != db.get("이름표"): abort(403)
    if not request.path.startswith("/api/"): return
    if request.method == "POST" and request.headers.get("X-App") != "mellow": abort(403)      # 다른 사이트가 몰래 누르지 못하게 한다
    g.user = login()
    if not g.user: return jsonify(막힘="테일스케일로 접속해야 볼 수 있습니다"), 403
    if g.user["상태"] != "허용": return jsonify(막힘="대기" if g.user["상태"] == "대기" else "거절", 이메일=g.user["이메일"]), 403


@app.after_request
def finish(r):
    r.headers.update({"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-cache" if not request.path.startswith("/api/") else "no-store",
                      "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
    if r.mimetype == "application/json" and "gzip" in request.headers.get("Accept-Encoding", "") and not r.direct_passthrough and len(r.get_data()) > 1500:
        r.set_data(gzip.compress(r.get_data(), 5))
        r.headers["Content-Encoding"] = "gzip"
    return r


@app.errorhandler(Stop)
def stopped(e): return jsonify(안내=str(e)), 400
@app.errorhandler(413)
def too_big(e): return jsonify(안내="파일이 너무 큽니다. 40MB까지 올릴 수 있습니다"), 413
@app.errorhandler(500)
def broken(e): return jsonify(안내="맥미니에서 처리하다 문제가 생겼습니다. 잠시 뒤 다시 눌러 주세요"), 500


# ── 화면 파일 ──────────────────────────────────────────────
@app.get("/")
def index(): return send_from_directory(WEB, "index.html")
@app.get("/<name>")
def shell(name): return send_from_directory(WEB, name)
@app.get("/icon-<int:size>.png")
def icon_file(size): return send_file(io.BytesIO(icon.png(min(max(size, 32), 512))), mimetype="image/png")
@app.get("/health")
def health(): return jsonify(ok=True, 시각=db.stamp())


# ── 자료 ────────────────────────────────────────────────
@app.get("/api/all")
def all_data():
    boss = g.user["권한"] == "관리"
    b = rules.everything()
    b.update(나={k: g.user[k] for k in ("이메일", "이름", "권한")}, 수집=jobs.states(), 조사=jobs.progress(), 지난조사=db.one("SELECT 시작, 끝, 누가 FROM 조사기록 ORDER BY 번호 DESC LIMIT 1"),
             열쇠={k: bool(db.get(k)) for k in KEYS}, 설정={k: db.get(k) for k in db.SETTINGS}, 알림열쇠=push.public_key(), 내아이폰=db.one("SELECT count(*) n FROM 아이폰 WHERE 이메일=?", g.user["이메일"])["n"],
             사용자=db.rows("SELECT * FROM 사용자 ORDER BY 등록") if boss else [])
    return jsonify(b)


@app.get("/api/run")
def run_state(): return jsonify(jobs.progress() or {})


@app.get("/api/places")
def find_place():
    q = request.args.get("q", "").replace(" ", "").removesuffix("역")
    hits = [dict(이름=n + ("" if n.endswith("역") else "역"), 위도=a, 경도=b, 종류="지하철역") for n, a, b in seed.stations() if q and q in n]
    known = {h["이름"] for h in hits}
    hits += [dict(이름=n, 위도=a, 경도=b, 장소=c, 종류="서울시 실시간 장소") for c, n, a, b in seed.hotspots() if q and q in n.replace(" ", "") and n not in known]
    return jsonify(sorted(hits, key=lambda h: (not h["이름"].startswith(q), len(h["이름"])))[:12])


@app.get("/api/apps")
def find_app():
    try: return jsonify(collect.find_app(request.args.get("q", "")[:40]))
    except (RuntimeError, ValueError): raise Stop("앱스토어에 연결하지 못했습니다")


@app.get("/api/book.pdf")
def book_file():
    b = db.current_book()
    f = db.DATA / "수가표" / f"{b['판ID'] if b else 0}.pdf"
    if not f.exists(): raise Stop("이 수가표는 원본 파일이 없습니다")
    return send_file(f, mimetype="application/pdf")


# ── 수가표 올리기 ────────────────────────────────────────────
@app.post("/api/book")
def upload():
    f = request.files.get("file")
    if not f: raise Stop("파일을 고르지 않았습니다")
    head = f.stream.read(5)
    f.stream.seek(0)
    if head != b"%PDF-": raise Stop("PDF 파일만 올릴 수 있습니다")
    with tempfile.NamedTemporaryFile(dir=db.DATA, suffix=".pdf", delete=False) as t: f.save(t)
    path = Path(t.name)
    try:
        try: got = pricebook.parse_pdf(path)
        except Exception as e:
            log.warning("수가표 읽기 실패: %s", type(e).__name__)
            raise Stop("PDF를 읽지 못했습니다. 암호가 걸려 있거나 파일이 손상됐는지 확인해 주세요")
        if not got["items"]: raise Stop(" ".join(got["problems"]) or "가격을 찾지 못했습니다")
        cur = db.current_book()
        old = db.book_items(cur["판ID"]) if cur else []
        diff, doubt = pricebook.compare(old, got["items"]), list(got["problems"])
        if old and not (diff["changed"] or diff["added"] or diff["removed"]):
            if got["date"] and got["date"] != cur["기준일"]: db.run("UPDATE 수가표판 SET 판=?, 기준일=? WHERE 판ID=?", got["version"], got["date"], cur["판ID"])
            if not (db.DATA / "수가표" / f"{cur['판ID']}.pdf").exists(): path.rename(db.DATA / "수가표" / f"{cur['판ID']}.pdf")
            return jsonify(결과="같음", 항목수=len(got["items"]), 판=got["version"], 기준일=got["date"])
        if old:
            if cur["기준일"] and got["date"] and got["date"] < cur["기준일"]: doubt.append(f"지금 쓰는 수가표({cur['기준일']})보다 오래된 파일입니다.")
            if len(diff["removed"]) > len(old) * 0.2: doubt.append(f"항목 {len(diff['removed'])}개가 한꺼번에 사라집니다.")
            if len(diff["changed"]) > len(old) * 0.5: doubt.append(f"가격 {len(diff['changed'])}개가 한꺼번에 바뀝니다.")
        used = {s["수가표키"]: s for s in db.rows("SELECT * FROM 시술 WHERE 사용=1")}
        cut = [used[i["key"]]["이름"] for i in diff["removed"] if i["key"] in used]
        slim = lambda i: dict(이름=" ".join(x for x in (i["cat"], i["name"], i["unit"]) if x), 가격=i["price"], **({"이전": i["before"]} if "before" in i else {}))
        summary = dict(변경=[slim(i) for i in diff["changed"]], 추가=[slim(i) for i in diff["added"]], 삭제=[slim(i) for i in diff["removed"]], 확인=doubt, 끊김=cut)
        db.run("UPDATE 수가표판 SET 상태='취소' WHERE 상태='대기'")
        bid = db.save_book(got["items"], got["version"], got["date"], (f.filename or "수가표.pdf")[-80:], g.user["이름"], "대기", summary)
        path.rename(db.DATA / "수가표" / f"{bid}.pdf")
        if not doubt: use_book(bid)
        return jsonify(결과="확인 필요" if doubt else "반영", 판ID=bid, 항목수=len(got["items"]), 판=got["version"], 기준일=got["date"], 요약=summary)
    finally: path.unlink(missing_ok=True)


def use_book(bid):
    db.run("UPDATE 수가표판 SET 상태='지난판' WHERE 상태='적용'")
    db.run("UPDATE 수가표판 SET 상태='적용' WHERE 판ID=?", bid)


# ── 누르고 입력하는 일 ──────────────────────────────────────────
KEYS = {"키_서울": "상권", "키_공공": "위치", "키_네이버ID": "", "키_네이버비밀": "네이버"}
TODO = {}
def todo(fn): TODO[fn.__name__] = fn; return fn
def boss():
    if g.user["권한"] != "관리": raise Stop("관리자만 할 수 있습니다")
def number(v, what, top=100_000_000):
    s = str(v if v is not None else "").replace(",", "").replace("원", "").strip()
    if not s: return None
    if not re.fullmatch(r"\d+(\.\d+)?", s) or float(s) > top: raise Stop(f"{what}에는 숫자만 넣어 주세요")
    return float(s) if "." in s else int(s)
def day(v, what):
    if not v: return None
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", v): raise Stop(f"{what} 날짜를 확인해 주세요")
    return v
def clinic(cid): return db.one("SELECT * FROM 병원 WHERE 병원ID=?", cid) or abort(404)
def link(v):
    v = (v or "").strip()
    if v and not re.match(r"https?://[^\s]+$", v): raise Stop("주소는 https:// 로 시작해야 합니다")
    return v


@app.post("/api/do")
def do():
    d = request.get_json()
    if d.get("일") not in TODO: abort(400)
    return jsonify(TODO[d["일"]](d) or {"좋아요": True})


@todo
def 조사(d): return jobs.survey(g.user["이름"])
@todo
def 처리(d):
    for n in d["번호"]: watch.settle(n, "반영" if d["결정"] == "반영" else "무시", g.user["이름"])


@todo
def 가격저장(d):
    clinic(d["병원ID"])
    if not db.one("SELECT 1 FROM 시술 WHERE 시술ID=?", d["시술ID"]): abort(404)
    a, b = number(d.get("이벤트가"), "가격"), number(d.get("정가"), "정가")
    if a is not None and a < 100: raise Stop("가격을 원 단위로 넣어 주세요. 예: 9900")
    s, e = day(d.get("시작일"), "시작"), day(d.get("종료일"), "종료")
    if s and e and s > e: raise Stop("종료일이 시작일보다 빠릅니다")
    extra = {k: d[k] if d.get(k) in ("포함", "별도") else None for k in ("마취", "관리")}
    db.add("가격", **extra, 병원ID=d["병원ID"], 시술ID=d["시술ID"], 이벤트가=a, 정가=b, VAT=d["VAT"] if d.get("VAT") in ("별도", "포함") else "미표기", 조건=(d.get("조건") or "")[:60], 시작일=s, 종료일=e,
           출처=link(d.get("출처")) or f"직접 입력 ({g.user['이름']})", 확인일=db.today(), 등록=db.stamp(), 등록자=g.user["이름"])


@todo
def 채널저장(d):
    clinic(d["병원ID"])
    for p, v in d["값"].items():
        if p not in seed.PLATFORMS: continue
        f, s, r = number(v.get("친구수"), f"{p} 친구 수"), number(v.get("평점"), f"{p} 평점", 10), number(v.get("리뷰수"), f"{p} 리뷰 수")
        if f is s is r is None: continue
        db.run("DELETE FROM 채널기록 WHERE 병원ID=? AND 플랫폼=? AND 날짜=?", d["병원ID"], p, db.today())      # 같은 날 다시 넣으면 고쳐 쓴다
        db.add("채널기록", 병원ID=d["병원ID"], 플랫폼=p, 날짜=db.today(), 친구수=f, 평점=s, 리뷰수=r, 등록=db.stamp(), 등록자=g.user["이름"])


@todo
def 입점저장(d):
    clinic(d["병원ID"])
    new = []
    for p, v in d["값"].items():
        state = v.get("상태")
        if p not in seed.LISTED: continue
        n = number(v.get("이벤트"), f"{p} 이벤트 수", 9999)
        if state not in ("입점", "없음"):
            if n is not None: raise Stop(f"{p}에 입점했는지 먼저 골라 주세요")
            continue                                                 # 고르지 않은 앱은 지난 값과 확인일을 그대로 둔다
        if state == "없음" and n: raise Stop(f"{p}에 없는 병원은 이벤트 수를 비워 주세요")
        if isinstance(n, float): raise Stop(f"{p} 이벤트 수를 확인해 주세요")
        new.append((p, state, n if state == "입점" else None))
    if not new: raise Stop("확인한 앱의 상태를 골라 주세요")
    for p, state, n in new: db.add("입점", 병원ID=d["병원ID"], 플랫폼=p, 상태=state, 이벤트=n, 확인일=db.today(), 등록=db.stamp(), 등록자=g.user["이름"])


@todo
def 시간저장(d):
    clinic(d["병원ID"])
    lunch = (d.get("점심") or "").replace(" ", "")
    if lunch and not re.fullmatch(r"\d\d:\d\d-\d\d:\d\d", lunch): raise Stop("점심시간을 확인해 주세요")
    for i, h in enumerate(d["시간"]):
        if h and (not all(re.fullmatch(r"\d\d:\d\d", x or "") for x in h) or h[0] >= h[1]): raise Stop(f"{rules.DAYS[i]}요일 시간을 확인해 주세요")
    for i, h in enumerate(d["시간"]):
        db.add("진료시간", 병원ID=d["병원ID"], 요일=i, 시작=h[0] if h else None, 마감=h[1] if h else None, 출처=f"직접 확인 ({g.user['이름']})", 확인일=db.today(), 등록=db.stamp(), 등록자=g.user["이름"])
    db.run("UPDATE 병원 SET 점심=?, 메모=? WHERE 병원ID=?", lunch, (d.get("메모") or "")[:200], d["병원ID"])


@todo
def 병원저장(d):
    if d.get("병원ID"): cid = clinic(d["병원ID"])["병원ID"]
    else:
        if not (d.get("이름") or "").strip(): raise Stop("병원 이름을 넣어 주세요")
        cid = f"c{db.one('SELECT coalesce(max(rowid),0)+1 n FROM 병원')['n']}"
        db.add("병원", 병원ID=cid, 이름=d["이름"].strip()[:40], 짧은이름=re.sub(r"(피부과)?의원.*", "", d["이름"].strip())[:12] or d["이름"][:12], 순서=99)
    home = link(d.get("홈페이지"))
    if d.get("자동확인") and not home: raise Stop("자동으로 확인하려면 홈페이지 주소가 필요합니다")
    db.run("UPDATE 병원 SET 감시주소=NULL WHERE 병원ID=? AND 홈페이지 IS NOT ?", cid, home)      # 홈페이지가 바뀌면 미리 정해 둔 가격 페이지도 버린다
    db.run("UPDATE 병원 SET 묶음=?, 주소=?, 전화=?, 홈페이지=?, 자동확인=?, 비교=? WHERE 병원ID=?", d.get("묶음") if d.get("묶음") in ("우리", "미용 의원", "피부과 전문의") else "미용 의원",
           (d.get("주소") or "")[:80], re.sub(r"[^\d-]", "", d.get("전화") or ""), home, int(bool(d.get("자동확인"))), 1 if cid == rules.ME else int(d.get("비교", True)), cid)
    db.run("DELETE FROM 페이지 WHERE 병원ID=? AND 결과<>'확인'", cid)
    return {"병원ID": cid}


@todo
def 시술저장(d):
    name = (d.get("이름") or "").strip()[:40]
    if not name: raise Stop("시술 이름을 넣어 주세요")
    k = number(d.get("곱") or 1, "곱하기") or 1
    v = (d.get("분류") or "기타", name, (d.get("기준") or "")[:30], d.get("수가표키") or "", k, (d.get("찾는말") or "")[:200], int(d.get("사용", True)))
    if d.get("시술ID"): db.run("UPDATE 시술 SET 분류=?, 이름=?, 기준=?, 수가표키=?, 곱=?, 찾는말=?, 사용=? WHERE 시술ID=?", *v, d["시술ID"])
    else: db.run("INSERT INTO 시술(분류,이름,기준,수가표키,곱,찾는말,사용,시술ID,순서) VALUES(?,?,?,?,?,?,?,?,99)", *v, f"t{db.one('SELECT coalesce(max(rowid),0)+1 n FROM 시술')['n']}")


@todo
def 규칙저장(d):
    v = number(d.get("값"), "조건 값")
    db.run("UPDATE 규칙 SET 값=coalesce(?,값), 사용=?, 알림=? WHERE 번호=?", v, int(bool(d["사용"])), int(bool(d["알림"])), d["번호"])


@todo
def 키저장(d):
    boss()
    if d["이름"] not in KEYS: abort(400)
    v = re.sub(r"\s", "", d.get("값") or "")
    if v and not re.fullmatch(r"[\w%+/=.-]{4,300}", v, re.A): raise Stop("인증키를 다시 복사해 붙여 넣어 주세요")
    db.put(d["이름"], v)
    if not v or not KEYS[d["이름"]]: return {"상태": "안내", "내용": "저장했습니다" if v else "지웠습니다"}
    state, text = jobs.step(KEYS[d["이름"]], True)                   # 저장하자마자 실제로 되는지 확인한다
    return {"상태": state, "내용": text}


@todo
def 설정저장(d):
    boss()
    for k in ("조용한시작", "조용한끝"):
        if re.fullmatch(r"\d\d:\d\d", d.get(k) or ""): db.put(k, d[k])
    if "알림켬" in d: db.put("알림켬", int(bool(d["알림켬"])))


@todo
def 위치추가(d):
    if db.one("SELECT count(*) n FROM 위치")["n"] >= 6: raise Stop("위치는 6곳까지 넣을 수 있습니다. 안 보는 곳을 지워 주세요")
    lat, lon = float(d["위도"]), float(d["경도"])
    if not (33 < lat < 39 and 124 < lon < 132): raise Stop("우리나라 안의 위치만 조사할 수 있습니다")
    if db.one("SELECT 1 FROM 위치 WHERE 이름=?", d["이름"]): raise Stop("이미 등록한 위치입니다")
    near = min(((collect.meters(lat, lon, a, b), c) for c, _, a, b in seed.hotspots()))
    pid = db.add("위치", 이름=d["이름"][:20], 위도=lat, 경도=lon, 장소=d.get("장소") or (near[1] if near[0] <= 700 else None), 등록=db.stamp())
    place = db.one("SELECT 장소 FROM 위치 WHERE 위치ID=?", pid)["장소"]
    out = []
    for job in [lambda: collect.spots(True, pid)] + ([lambda: "지금 인구 " + collect.seoul(place)] if place else []):
        try: out.append(job())
        except (collect.Skip, RuntimeError) as e: out.append(str(e))
    return {"내용": " · ".join(dict.fromkeys(out))}


@todo
def 위치삭제(d):
    if db.one("SELECT 기준 FROM 위치 WHERE 위치ID=?", d["위치ID"])["기준"]: raise Stop("천호역은 비교 기준이라 지울 수 없습니다")
    db.run("DELETE FROM 위치기록 WHERE 위치ID=?", d["위치ID"])
    db.run("DELETE FROM 위치 WHERE 위치ID=?", d["위치ID"])


@todo
def 앱추가(d):
    db.add("앱", "INSERT OR IGNORE", 앱ID=int(d["앱ID"]), 이름=re.split(r"\s*[-–:|]\s*", d["이름"])[0][:16], 순서=99)
    jobs.step("앱", True)
@todo
def 앱삭제(d): db.run("DELETE FROM 앱 WHERE 앱ID=?", int(d["앱ID"]))


@todo
def 수가표(d):
    b = db.one("SELECT * FROM 수가표판 WHERE 판ID=?", d["판ID"]) or abort(404)
    if d["결정"] == "반영" and b["상태"] in ("대기", "지난판"): use_book(b["판ID"])
    elif d["결정"] == "취소" and b["상태"] == "대기": db.run("UPDATE 수가표판 SET 상태='취소' WHERE 판ID=?", b["판ID"])


@todo
def 사용자(d):
    boss()
    mail = (d.get("이메일") or "").strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", mail): raise Stop("이메일을 확인해 주세요")
    if mail == g.user["이메일"]: raise Stop("내 계정은 바꿀 수 없습니다")
    if d["상태"] == "삭제": db.run("DELETE FROM 아이폰 WHERE 이메일=?", mail); db.run("DELETE FROM 사용자 WHERE 이메일=?", mail)
    elif db.one("SELECT 1 FROM 사용자 WHERE 이메일=?", mail): db.run("UPDATE 사용자 SET 상태=? WHERE 이메일=?", "허용" if d["상태"] == "허용" else "거절", mail)
    else: db.add("사용자", 이메일=mail, 이름=(d.get("이름") or "")[:20], 권한="사용", 상태="허용", 등록=db.stamp())


@todo
def 평가(d): db.add("평가", 시각=db.stamp(), 규칙=int(d["규칙"]), 문장=d["문장"][:200], 도움=int(bool(d["도움"])), 사용자=g.user["이메일"])


@todo
def 알림등록(d):
    s = d["구독"]
    if not push.allowed(s["endpoint"]): raise Stop("이 기기에는 알림을 보낼 수 없습니다")
    db.add("아이폰", "INSERT OR REPLACE", 이메일=g.user["이메일"], 주소=s["endpoint"], 공개키=s["keys"]["p256dh"], 비밀값=s["keys"]["auth"], 등록=db.stamp())
    return 알림시험({})
@todo
def 알림시험(d):
    n, why = push.send("알림이 연결됐습니다", "주변 병원에 중요한 변화가 있으면 이렇게 알려 드립니다.", email=g.user["이메일"])
    if not n: raise Stop(why or "이 계정에 등록된 아이폰이 없습니다")
    return {"내용": "시험 알림을 보냈습니다"}
@todo
def 알림해제(d): db.run("DELETE FROM 아이폰 WHERE 이메일=?", g.user["이메일"])


# ── 엑셀 내보내기 ────────────────────────────────────────────
@app.get("/api/export.xlsx")
def export():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    b, wb = rules.everything(), Workbook()
    wb.remove(wb.active)
    def sheet(title, head, body, widths=()):
        ws = wb.create_sheet(title)
        ws.append([f"내부 참고용 · 환자에게 보여 주거나 광고에 쓰지 마세요 · {b['시각'][:16]} 기준"])
        ws.append(head)
        for r in body:
            ws.append(list(r))
            for c in ws[ws.max_row]:
                if c.data_type == "f": c.data_type = "s"                 # '='로 시작하는 글이 수식으로 바뀌지 않게 한다
        for c in ws[2]: c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="E3EDFA")
        ws["A1"].font = Font(color="B3261E")
        ws.freeze_panes = "A3"
        ws.auto_filter.ref = f"A2:{get_column_letter(len(head))}{ws.max_row}"
        for i in range(len(head)): ws.column_dimensions[get_column_letter(i + 1)].width = widths[i] if i < len(widths) else 14
    sheet("가격 비교", ["분류", "시술", "기준", "병원", "표시 가격", "VAT", "비교 최저", "비교 최고", "정가", "조건", "종료일", "상태", "판정", "출처", "확인일", "마취비", "사후관리비"],
          [x for p in b["가격"] for x in ([[p["분류"], p["이름"], p["기준"], "멜로우", p["멜로우"]["표시"], p["멜로우"]["VAT"], p["멜로우"]["값"], p["멜로우"]["값"], p["멜로우"].get("정가"), p["멜로우"].get("조건") or "", p["멜로우"].get("종료"), "진행", "", p["멜로우"]["근거"], None, p["멜로우"].get("마취"), p["멜로우"].get("관리")]] if p["멜로우"] else []) +
           [[p["분류"], p["이름"], p["기준"], r["이름"], r["표시"], r["VAT"], r["낮"], r["높"], r["정가"], r["조건"], r["종료"], r["상태"], r["비교"], r["출처"], r["확인일"], r["마취"], r["관리"]] for r in p["목록"]]], (10, 26, 18, 12, 12, 8, 12, 12, 12, 30, 12, 8, 10, 50, 12))
    sheet("진료시간", ["병원", "묶음", *rules.DAYS, "점심", "확인일", "메모"], [[c["이름"], c["묶음"], *["모름" if h is None else "휴진" if not h[0] else f"{h[0]}~{h[1]}" for h in c["시간"]], c["점심"], c["시간확인"], c["메모"]] for c in b["병원"]], (26, 14))
    names = {c["병원ID"]: c["이름"] for c in db.rows("SELECT * FROM 병원")}
    sheet("친구·리뷰 기록", ["날짜", "병원", "플랫폼", "친구 수", "평점", "리뷰 수", "입력"], [[r["날짜"], names.get(r["병원ID"]), r["플랫폼"], r["친구수"], r["평점"], r["리뷰수"], r["등록자"]] for r in db.rows("SELECT * FROM 채널기록 ORDER BY 날짜 DESC, 번호")], (12, 26))
    sheet("앱 입점", ["병원", "앱", "상태", "이벤트 수", "확인일"], [[names[c["병원ID"]], p, v["상태"], v["이벤트"], v["확인일"]] for c in b["입점"]["목록"] for p, v in zip(b["입점"]["앱"], c["값"]) if v], (26, 12))
    sheet("수가표", ["분류", "묶음", "이름", "구분", "가격(VAT 별도)", "비고"], [i[:6] for i in b["수가표"]["항목"]], (14, 30, 34, 22, 16, 18))
    sheet("상권 기록", ["장소", "시각", "혼잡도", "인구 최소", "인구 최대", "결제 수준", "결제 건수", "결제 최소", "결제 최대"], [list(r.values()) for r in db.rows("SELECT 장소, 시각, 혼잡도, 인구최소, 인구최대, 결제수준, 결제건수, 결제최소, 결제최대 FROM 상권기록 ORDER BY 시각 DESC LIMIT 20000")], (10, 18))
    sheet("지정 위치 병원", ["위치", "병원", "거리(m)", "피부과의원(전문의)", "종별", "의사 수", "개원일", "주소"], [[p["이름"], h["이름"], h["거리"], "예" if h["전문의"] else "", h["종별"], h["의사"], h["개원"], h["주소"]] for p in b["위치"] if p["병원"] for h in p["병원"]["목록"]], (12, 30, 10, 18, 10, 10, 12, 50))
    sheet("변경 이력", ["시각", "병원", "항목", "이전", "새 값", "상태", "처리자", "주소"], [[r["시각"], names.get(r["병원ID"]), r["항목"], r["이전값"], r["새값"], r["상태"], r["처리자"], r["주소"]] for r in db.rows("SELECT * FROM 변경이력 ORDER BY 번호 DESC LIMIT 5000")], (20, 26, 24, 40, 40))
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return send_file(out, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name=f"멜로우_주변비교_{db.now():%Y%m%d}.xlsx")


def main():
    db.init()
    (db.DATA / "기록").mkdir(exist_ok=True)
    h = logging.handlers.RotatingFileHandler(db.DATA / "기록" / "mellow.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)
    if not identify(): threading.Thread(target=lambda: [time.sleep(30) for _ in iter(identify, True)], daemon=True).start()     # 켜진 직후라 테일스케일이 아직이면 될 때까지 다시 묻는다
    if not os.environ.get("MELLOW_NOJOBS"): jobs.start()
    log.info("시작: 127.0.0.1:%s", PORT)
    from waitress import serve
    serve(app, host="127.0.0.1", port=PORT, threads=8, ident=None)


if __name__ == "__main__": main()
