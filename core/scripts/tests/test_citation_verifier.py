"""Synthetic tests for citation_verifier.py.

All test data is intentionally generic - reference cites are well-known
provisions of Russian law (Civil Code, Civil Procedure Code, federal laws)
and the snapshot fixture is fully synthetic. No client / case / project
specific data is used.

Tests cover:
    - extraction of code-article and Plenum citations;
    - blacklist-driven verdicts (OUTDATED_REDACTION / DO_NOT_USE);
    - snapshot lookups (found / not found / amended / common_misuses);
    - graceful degradation when network sources are unavailable;
    - strict-mode CLI exit code.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

# Make the script importable as a module.
SCRIPT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

import citation_verifier as cv  # noqa: E402

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "sample-snapshots"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _load_default_config() -> dict:
    return cv.load_config(None)


def _no_network_config() -> dict:
    """Config that disables both pravo.gov.ru and MCP in tests."""
    cfg = _load_default_config()
    cfg["russian_law_mcp"]["enabled"] = False
    return cfg


# ---------------------------------------------------------------------------
# 1. Extraction
# ---------------------------------------------------------------------------
def test_extract_code_article_with_part():
    text = "См. ст. 333 ч. 2 ГПК РФ - норма редакции."
    cites = cv.extract_citations(text)
    assert len(cites) == 1
    assert cites[0]["type"] == "article"
    assert cites[0]["document"] == "ГПК"
    assert cites[0]["number"] == "333"
    assert cites[0]["part"] == "2"


def test_extract_pleenum_full_form():
    text = (
        "Согласно п. 27 Постановления Пленума ВС РФ № 56 от 26.12.2017 "
        "следует применять..."
    )
    cites = cv.extract_citations(text)
    assert len(cites) == 1
    assert cites[0]["type"] == "pleenum"
    assert cites[0]["pleenum_n"] == "56"
    assert cites[0]["pleenum_year"] == "2017"
    assert cites[0]["number"] == "27"


def test_extract_multiple_mixed():
    text = (
        "ст. 333 ГК РФ; ст. 380.1 ГПК РФ; "
        "п. 50 Пленума ВС РФ № 56 от 26.12.2017."
    )
    cites = cv.extract_citations(text)
    refs = [c["ref"] for c in cites]
    assert any("333" in r and "ГК" in r for r in refs)
    assert any("380.1" in r and "ГПК" in r for r in refs)
    assert any("Пленум" in r and "56" in r for r in refs)


# ---------------------------------------------------------------------------
# 2. Blacklist-driven verdicts (no network needed)
# ---------------------------------------------------------------------------
def test_blacklist_outdated_redaction(tmp_path):
    cfg = _no_network_config()
    result = cv.verify_text(
        "Применяется ст. 333 ч. 2 ГПК РФ как процессуальная норма.",
        cfg,
        snapshots_dir=tmp_path,  # empty - forces config blacklist hit
        mcp_enabled=False,
        cache_dir=tmp_path / "cache",
    )
    assert result["total_citations"] == 1
    assert result["citations"][0]["status"] == "OUTDATED_REDACTION"
    assert "силу" in result["citations"][0]["details"].lower() or \
           "force" in result["citations"][0]["details"].lower()
    # Strict mode would fail here.
    assert result["ready_to_finalize"] is False


def test_blacklist_do_not_use_for_fz229(tmp_path):
    cfg = _no_network_config()
    result = cv.verify_text(
        "Согласно ст. 33 ч. 4 ФЗ-229 поручение должно быть...",
        cfg,
        snapshots_dir=tmp_path,
        mcp_enabled=False,
        cache_dir=tmp_path / "cache",
    )
    assert result["total_citations"] == 1
    assert result["citations"][0]["status"] == "DO_NOT_USE"


def test_blacklist_outdated_no_part(tmp_path):
    cfg = _no_network_config()
    # Explicitly empty `part` should match a rule with part: "".
    result = cv.verify_text(
        "Применяется ст. 380.1 ГПК РФ.",
        cfg,
        snapshots_dir=tmp_path,
        mcp_enabled=False,
        cache_dir=tmp_path / "cache",
    )
    assert result["total_citations"] == 1
    assert result["citations"][0]["status"] == "OUTDATED_REDACTION"


# ---------------------------------------------------------------------------
# 3. Snapshot lookups
# ---------------------------------------------------------------------------
def test_snapshot_found_active_item():
    citation = {
        "type": "pleenum",
        "pleenum_n": "56",
        "pleenum_year": "2017",
        "number": "27",
    }
    res = cv.lookup_snapshot(citation, FIXTURES_DIR)
    assert res is not None
    assert res["found"] is True
    assert res["status_in_snapshot"] == "active"
    assert res["common_misuses"] == []


def test_snapshot_amended_item_yields_outdated_verdict(tmp_path):
    cfg = _no_network_config()
    text = (
        "См. п. 42 Постановления Пленума ВС РФ № 56 от 26.12.2017."
    )
    result = cv.verify_text(
        text, cfg,
        snapshots_dir=FIXTURES_DIR,
        mcp_enabled=False,
        cache_dir=tmp_path / "cache",
    )
    assert result["total_citations"] == 1
    assert result["citations"][0]["status"] == "OUTDATED_REDACTION"


def test_snapshot_common_misuses_yields_check(tmp_path):
    cfg = _no_network_config()
    text = (
        "Опираемся на п. 50 Постановления Пленума ВС РФ № 56 от 26.12.2017."
    )
    result = cv.verify_text(
        text, cfg,
        snapshots_dir=FIXTURES_DIR,
        mcp_enabled=False,
        cache_dir=tmp_path / "cache",
    )
    assert result["total_citations"] == 1
    assert result["citations"][0]["status"] == "CHECK"
    assert len(result["citations"][0]["common_misuses"]) >= 1


def test_snapshot_missing_item_yields_do_not_use(tmp_path):
    cfg = _no_network_config()
    text = (
        "Ссылаемся на п. 999 Постановления Пленума ВС РФ № 56 от 26.12.2017."
    )
    result = cv.verify_text(
        text, cfg,
        snapshots_dir=FIXTURES_DIR,
        mcp_enabled=False,
        cache_dir=tmp_path / "cache",
    )
    assert result["total_citations"] == 1
    assert result["citations"][0]["status"] == "DO_NOT_USE"


# ---------------------------------------------------------------------------
# 4. Graceful degradation (no network)
# ---------------------------------------------------------------------------
def test_article_without_network_falls_back_to_check(tmp_path, monkeypatch):
    """When pravo.gov.ru is unavailable and no blacklist matches, the verdict
    is CHECK rather than a hard failure."""
    cfg = _no_network_config()

    # Force pravo.gov.ru lookup into "unavailable" status by simulating no
    # `requests` module.
    monkeypatch.setattr(cv, "requests", None)
    result = cv.verify_text(
        "Согласно ст. 333 ГК РФ суд вправе уменьшить...",
        cfg,
        snapshots_dir=tmp_path,
        mcp_enabled=False,
        cache_dir=tmp_path / "cache",
    )
    assert result["total_citations"] == 1
    assert result["citations"][0]["status"] in ("CHECK", "OK_VERIFIED")


# ---------------------------------------------------------------------------
# 5. CLI strict mode
# ---------------------------------------------------------------------------
def test_cli_strict_mode_exits_one_on_blockers(tmp_path, monkeypatch):
    monkeypatch.setattr(cv, "requests", None)
    out = tmp_path / "result.json"
    rc = cv.main([
        "--text", "Применяется ст. 333 ч. 2 ГПК РФ.",
        "--output", str(out),
        "--snapshots-dir", str(tmp_path),
        "--cache-dir", str(tmp_path / "cache"),
        "--no-mcp",
        "--strict",
    ])
    assert rc == 1
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["citations"][0]["status"] == "OUTDATED_REDACTION"


def test_cli_non_strict_mode_exits_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(cv, "requests", None)
    out = tmp_path / "result.json"
    rc = cv.main([
        "--text", "Согласно ст. 333 ГК РФ ...",
        "--output", str(out),
        "--snapshots-dir", str(tmp_path),
        "--cache-dir", str(tmp_path / "cache"),
        "--no-mcp",
    ])
    assert rc == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["total_citations"] == 1


# ---------------------------------------------------------------------------
# 6. Config loading
# ---------------------------------------------------------------------------
def test_default_config_has_blacklist():
    cfg = _load_default_config()
    assert "blacklist" in cfg
    assert isinstance(cfg["blacklist"], list)
    # The shipped defaults include a few illustrative rules.
    assert len(cfg["blacklist"]) >= 1


def test_user_config_extends_blacklist(tmp_path):
    user_cfg = tmp_path / "user.yml"
    user_cfg.write_text(
        "blacklist:\n"
        "  - ref: 'ст. 999 ГК РФ'\n"
        "    match:\n"
        "      type: article\n"
        "      document: ГК\n"
        "      number: '999'\n"
        "      part: ''\n"
        "    status: DO_NOT_USE\n"
        "    details: 'Synthetic test rule.'\n"
        "    source: 'config:test'\n",
        encoding="utf-8",
    )
    cfg = cv.load_config(user_cfg)
    refs = [r.get("ref") for r in cfg["blacklist"]]
    assert "ст. 999 ГК РФ" in refs
