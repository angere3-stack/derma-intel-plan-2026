"""수가표 비교 시험. 가격은 모두 지어낸 예시다.
실제 수가표 PDF를 한 줄씩 대조하는 시험은 병원 내부 자료라 저장소에 올리지 않는다."""
from app import db
from app.pricebook import compare, odd_packages

items = lambda: db.read_book(db.BOOK.read_text(encoding="utf-8"))[0]


def test_sample_is_used():
    assert db.BOOK.name == "수가표_예시.txt" and len(items()) == 20 and len({i["key"] for i in items()}) == 20


def test_write_and_read_again():
    assert db.read_book(db.write_book(items(), "V1", "2026-11-01"))[0] == items()


def test_suspicious_packages():
    assert [(o["name"], o["unit"], o["per"], o["single"]) for o in odd_packages(items())] == [("예시 크기", "5회", 50000, 40000)]


def test_compare():
    old = items()
    new = [dict(i) for i in old if i["name"] != "예시 크림"]
    new[0]["price"] += 10000
    new.append(dict(new[1], name="새 시술", key="새"))
    d = compare(old, new)
    assert len(d["changed"]) == 1 and d["changed"][0]["before"] == old[0]["price"]
    assert [i["name"] for i in d["added"]] == ["새 시술"] and [i["name"] for i in d["removed"]] == ["예시 크림"]
