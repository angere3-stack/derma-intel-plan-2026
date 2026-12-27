import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
os.environ.setdefault("MELLOW_NOJOBS", "1")
os.environ["MELLOW_NOW"] = "2026-12-29 18:40:00"          # 화요일 저녁
os.environ["MELLOW_DATA"] = tempfile.mkdtemp()
os.environ["MELLOW_BOOK"] = str(ROOT / "tests" / "수가표_예시.txt")      # 지어낸 가격. 실제 수가표는 시험에 쓰지 않는다
os.environ.pop("MELLOW_DEV", None)
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"


@pytest.fixture()
def fresh(monkeypatch):
    """시험마다 새 저장소와 가짜 서버를 준비한다"""
    import fake
    from app import collect, db, watch
    folder = Path(tempfile.mkdtemp())
    monkeypatch.setattr(db, "DATA", folder)
    monkeypatch.setattr(watch.time, "sleep", lambda s: None)
    watch._robots.clear()
    fake.STATE.update(uni=(9900, 19000, "12/1~12/31"), block=0, log=[], push=[], apps=0, extra="", event="")
    base = fake.start()
    fake.plug(base)
    def local_only(url, *a, **k):
        assert url.startswith("http://127.0.0.1"), f"시험이 진짜 홈페이지에 접속하려 함: {url}"
        return collect.fetch(url, *a, **k)
    monkeypatch.setattr(watch, "fetch", local_only)
    db.init()
    yield base
    shutil.rmtree(folder, ignore_errors=True)
