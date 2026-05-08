"""
test_pleenum_collector.py — tests for pleenum_collector.py.

Run:
    cd core/scripts
    python3 -m pytest tests/test_pleenum_collector.py -v
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "pleenum_collector.py"
spec = importlib.util.spec_from_file_location("pleenum_collector", SCRIPT_PATH)
pc = importlib.util.module_from_spec(spec)
sys.modules["pleenum_collector"] = pc
spec.loader.exec_module(pc)


# ---------------------------------------------------------------------------
# Unit: html_to_plain_text
# ---------------------------------------------------------------------------
def test_html_to_plain_text_basic():
    html = "<p>Привет, <b>мир</b>!</p><p>Второй абзац.</p>"
    text = pc.html_to_plain_text(html)
    assert "Привет," in text
    assert "мир" in text
    assert "Второй абзац" in text
    html2 = "<script>alert(1)</script><p>Текст</p>"
    text2 = pc.html_to_plain_text(html2)
    assert "alert" not in text2
    assert "Текст" in text2


def test_html_to_plain_text_entities():
    html = "<p>&laquo;Алименты&raquo; &mdash; ст.&nbsp;81 СК&nbsp;РФ</p>"
    text = pc.html_to_plain_text(html)
    assert "Алименты" in text


# ---------------------------------------------------------------------------
# Unit: extract_items
# ---------------------------------------------------------------------------
def test_extract_items_basic():
    text = """Постановление Пленума ВС РФ № 56 от 26.12.2017

1. Алиментные обязательства регулируются Семейным кодексом РФ. Размер алиментов на одного ребёнка установлен в размере 1/4 от заработка.

2. При взыскании алиментов суд учитывает материальное и семейное положение сторон. Размер алиментов может быть изменён в зависимости от обстоятельств.

3. Индексация алиментов в твёрдой денежной сумме производится пропорционально росту прожиточного минимума."""
    items = pc.extract_items(text)
    assert len(items) == 3
    assert items[0].n == "1"
    assert items[1].n == "2"
    assert items[2].n == "3"
    assert "Семейным кодексом" in items[0].text


def test_extract_items_skips_short_garbage():
    text = """1. А.

2. Полный пункт второй: алиментные обязательства регулируются Семейным кодексом РФ, размер 1/4 от заработка на одного ребёнка по ст. 81 СК.

3. Третий пункт: индексация ТДС-алиментов пропорциональна росту прожиточного минимума, согласно ст. 117 СК РФ."""
    items = pc.extract_items(text)
    nums = [it.n for it in items]
    assert "1" not in nums
    assert "2" in nums
    assert "3" in nums


def test_extract_items_monotonic():
    text = """1. Первый пункт постановления Пленума: ст. 81 СК РФ устанавливает размер алиментов в долях от заработка родителей.

2. Второй пункт: индексация по ст. 117 СК РФ производится пропорционально росту ПМ ребёнка субъекта РФ.

3. Третий пункт описывает порядок взыскания задолженности по алиментам в соответствии со ст. 113 СК РФ."""
    items = pc.extract_items(text)
    assert len(items) == 3
    assert [it.n for it in items] == ["1", "2", "3"]


def test_extract_items_empty():
    assert pc.extract_items("") == []
    assert pc.extract_items("Plain text without numbering") == []


# ---------------------------------------------------------------------------
# Unit: extract_title
# ---------------------------------------------------------------------------
def test_extract_title_finds():
    text = (
        "Постановление Пленума Верховного Суда Российской Федерации "
        "от 26 декабря 2017 г. N 56 «О применении судами законодательства»"
    )
    t = pc.extract_title(text, 56, 2017)
    assert "Пленума" in t


def test_extract_title_fallback():
    t = pc.extract_title("Текст без заголовка", 7, 2016)
    assert "№ 7" in t
    assert "2016" in t


# ---------------------------------------------------------------------------
# Unit: build_snapshot
# ---------------------------------------------------------------------------
def test_build_snapshot():
    plain = """Постановление Пленума ВС РФ от 26.12.2017 № 56

1. Алиментные обязательства регулируются Семейным кодексом РФ, размер на одного ребёнка установлен ст. 81.

2. Индексация ТДС-алиментов производится пропорционально росту ПМ субъекта РФ согласно ст. 117 СК РФ."""
    snap = pc.build_snapshot(56, 2017, plain, "https://vsrf.ru/test")
    assert snap.pleenum_number == 56
    assert snap.year == 2017
    assert len(snap.items) == 2
    assert snap.url_official == "https://vsrf.ru/test"


# ---------------------------------------------------------------------------
# Unit: snapshot_to_template_dict
# ---------------------------------------------------------------------------
def test_snapshot_to_template_dict():
    snap = pc.PleenumSnapshot(
        pleenum_number=56,
        year=2017,
        title="Постановление Пленума № 56",
        url_official="https://vsrf.ru/56",
        items=[
            pc.PleenumItem(n="1", text="Первый пункт длинный текст..." * 3),
        ],
    )
    d = pc.snapshot_to_template_dict(snap)
    assert d["id"] == "pleenum-vs-rf-56-2017"
    assert d["url_official"] == "https://vsrf.ru/56"
    assert d["total_items"] == 1
    assert d["items"][0]["n"] == "1"
    assert "common_misuses" in d["items"][0]
    assert "applicable_when" in d["items"][0]


# ---------------------------------------------------------------------------
# Unit: validate_output
# ---------------------------------------------------------------------------
def test_validate_output_ok():
    data = {
        "id": "pleenum-vs-rf-1-2024",
        "title": "T",
        "url_official": "https://x",
        "verified_on": "2026-05-08",
        "items": [
            {"n": "1", "text": "x" * 100, "status": "active"},
        ],
    }
    assert pc.validate_output(data) == []


def test_validate_output_missing_field():
    data = {"id": "x", "title": "T"}
    errs = pc.validate_output(data)
    assert any("url_official" in e for e in errs)


def test_validate_output_empty_items():
    data = {
        "id": "x", "title": "T", "url_official": "u",
        "verified_on": "2026-05-08", "items": [],
    }
    errs = pc.validate_output(data)
    assert any("empty" in e.lower() for e in errs)


# ---------------------------------------------------------------------------
# Integration: run() with local HTML input
# ---------------------------------------------------------------------------
def _make_synthetic_html(items_count: int = 5) -> str:
    """Synthetic HTML mimicking a Plenum publication with N items."""
    items_html = ""
    for i in range(1, items_count + 1):
        items_html += (
            f"<p><b>{i}.</b> Это содержательный пункт постановления номер {i} "
            f"который описывает применение норм Семейного кодекса РФ "
            f"в части ст. 81, 83, 117 СК РФ при рассмотрении дел "
            f"о взыскании алиментов на несовершеннолетних детей. "
            f"Текст пункта должен быть достаточно длинным для прохождения "
            f"фильтрации по минимальной длине (30+ символов).</p>"
        )
    return (
        "<html><body>"
        "<h1>Постановление Пленума Верховного Суда Российской Федерации "
        "от 26 декабря 2017 г. № 56 «О применении судами законодательства»</h1>"
        f"{items_html}"
        "</body></html>"
    )


def test_run_with_html_input(tmp_path: Path):
    html = _make_synthetic_html(items_count=5)
    html_file = tmp_path / "input.html"
    html_file.write_text(html, encoding="utf-8")

    out_path = tmp_path / "N56-2017.json"
    rc = pc.run(
        pleenum_number=56,
        year=2017,
        output_path=out_path,
        html_input=html_file,
    )
    assert rc == 0
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["id"] == "pleenum-vs-rf-56-2017"
    assert data["total_items"] == 5
    assert len(data["items"]) == 5
    assert data["items"][0]["n"] == "1"
    assert "_collector_note" in data
    assert pc.validate_output(data) == []


def test_run_no_input_source(tmp_path: Path):
    rc = pc.run(
        pleenum_number=56,
        year=2017,
        output_path=tmp_path / "out.json",
    )
    assert rc == 1


def test_run_html_not_found(tmp_path: Path):
    rc = pc.run(
        pleenum_number=56,
        year=2017,
        output_path=tmp_path / "out.json",
        html_input=tmp_path / "nope.html",
    )
    assert rc == 1


def test_run_empty_html(tmp_path: Path):
    html = tmp_path / "empty.html"
    html.write_text("<html><body><p>Hello world without items</p></body></html>",
                    encoding="utf-8")
    rc = pc.run(
        pleenum_number=99,
        year=2099,
        output_path=tmp_path / "out.json",
        html_input=html,
    )
    assert rc == 2


# ---------------------------------------------------------------------------
# Unit: guess_url_for_pleenum
# ---------------------------------------------------------------------------
def test_guess_url_for_pleenum():
    urls = pc.guess_url_for_pleenum(56, 2017)
    assert isinstance(urls, list)
    assert len(urls) >= 1
    assert any("legalacts" in u for u in urls)


# ---------------------------------------------------------------------------
# Edge: load_template
# ---------------------------------------------------------------------------
def test_load_template_default():
    """Default template exists and is parseable."""
    data = pc.load_template()
    assert isinstance(data, dict)
    assert "items" in data


def test_load_template_missing(tmp_path: Path):
    with pytest.raises(pc.TemplateError):
        pc.load_template(tmp_path / "nope.json")


def test_load_template_invalid(tmp_path: Path):
    bad = tmp_path / "bad.json"
    bad.write_text("{ invalid json", encoding="utf-8")
    with pytest.raises(pc.TemplateError):
        pc.load_template(bad)


def test_run_with_invalid_template(tmp_path: Path):
    """Custom invalid template -> exit 3."""
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    html = tmp_path / "in.html"
    html.write_text(_make_synthetic_html(3), encoding="utf-8")
    rc = pc.run(
        pleenum_number=1,
        year=2024,
        output_path=tmp_path / "o.json",
        html_input=html,
        template_path=bad,
    )
    assert rc == 3


# ---------------------------------------------------------------------------
# _make_topic
# ---------------------------------------------------------------------------
def test_make_topic_short_text():
    short = "Алиментные обязательства."
    assert pc._make_topic(short) == "Алиментные обязательства."


def test_make_topic_long_text():
    long = (
        "Очень длинное первое предложение которое значительно превышает лимит "
        "в восемьдесят символов и должно быть обрезано с многоточием в конце."
    )
    topic = pc._make_topic(long)
    assert len(topic) <= 80
    assert topic.endswith("...")


# ---------------------------------------------------------------------------
# fetch_html error path (mocked requests)
# ---------------------------------------------------------------------------
def test_fetch_html_404(monkeypatch):
    import requests

    class FakeResp:
        status_code = 404
        encoding = "utf-8"
        apparent_encoding = "utf-8"
        text = "Not Found"

    def fake_get(url, headers=None, timeout=None, allow_redirects=None):
        return FakeResp()

    monkeypatch.setattr(requests, "get", fake_get)
    with pytest.raises(pc.FetchError):
        pc.fetch_html("https://example.com/nope")


def test_fetch_html_ok(monkeypatch):
    import requests

    class FakeResp:
        status_code = 200
        encoding = "utf-8"
        apparent_encoding = "utf-8"
        text = "<html><body>Hello</body></html>"

    def fake_get(url, headers=None, timeout=None, allow_redirects=None):
        return FakeResp()

    monkeypatch.setattr(requests, "get", fake_get)
    html = pc.fetch_html("https://example.com/ok")
    assert "Hello" in html


def test_run_fetch_mode(tmp_path: Path, monkeypatch):
    """run() with --fetch and explicit --url uses the mocked requests."""
    import requests

    class FakeResp:
        status_code = 200
        encoding = "utf-8"
        apparent_encoding = "utf-8"
        text = _make_synthetic_html(3)

    def fake_get(url, headers=None, timeout=None, allow_redirects=None):
        return FakeResp()

    monkeypatch.setattr(requests, "get", fake_get)
    out_path = tmp_path / "out.json"
    rc = pc.run(
        pleenum_number=7,
        year=2016,
        output_path=out_path,
        url="https://vsrf.ru/documents/own/8358/",
        fetch=True,
    )
    assert rc == 0
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["id"] == "pleenum-vs-rf-7-2016"
