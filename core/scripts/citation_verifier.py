#!/usr/bin/env python3
"""citation_verifier.py - deterministic verification of Russian-law citations.

Three-tier lookup pipeline:
    1. Local Snapshot of Plenum decisions (offline, primary for Plenum items).
    2. publication.pravo.gov.ru (primary for code articles and federal laws).
    3. Russian-Law-MCP (https://russian-law-mcp.fly.dev/mcp) - tertiary
       cross-validation; never blocks the pipeline on errors.

KILLCRITIC two-pass review:
    Pass 1 - structural lookup (does the provision exist in any source?).
    Pass 2 - semantic verdict (current redaction, common misuses, context).

Five KILLCRITIC verdicts:
    OK_VERIFIED        - the cite is valid and current.
    CHECK              - human review required (e.g. ambiguous misuse).
    OUTDATED_REDACTION - the cited provision lost legal force.
    DO_NOT_USE         - the cite is incorrect or forbidden by policy.
    UNRELATED          - the cite exists but does not apply to the context.

Usage:
    citation_verifier.py --doc <path.md>  --output result.json
    citation_verifier.py --text "ст. 333 ГК РФ"  --output result.json --no-mcp
    citation_verifier.py --doc <path.md>  --output result.json --strict
    citation_verifier.py --doc <path.md>  --output result.json \\
        --snapshots-dir ./snapshots --config ./citation-verifier.yml

Configuration file (YAML) controls the blacklist, lookup endpoints, timeouts
and cache. The default config ships at:
    core/scripts/config/citation-verifier-defaults.yml

License: MIT (see LICENSE).
"""

# Some inline comments are bilingual (en/ru) where the local-jurisdiction
# nuance reads more naturally in Russian. The public API and docstrings are
# English-only.

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None  # graceful degradation - works offline too

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover
    yaml = None


# ---------------------------------------------------------------------------
# Constants and types
# ---------------------------------------------------------------------------
SCRIPT_VERSION = "1.0.0"
CitationStatus = Literal[
    "OK_VERIFIED",
    "CHECK",
    "OUTDATED_REDACTION",
    "DO_NOT_USE",
    "UNRELATED",
]

DEFAULT_CONFIG_PATH = (
    Path(__file__).parent / "config" / "citation-verifier-defaults.yml"
)
LOG = logging.getLogger("citation-verifier")


# ---------------------------------------------------------------------------
# Citation regex (extraction)
# ---------------------------------------------------------------------------
# Russian-law codes covered: civil, civil-procedure, arbitration-procedure,
# administrative-procedure, criminal, criminal-procedure, administrative-offences,
# family, labour, tax, budget.
CODES = "ГК|ГПК|АПК|КАС|УК|УПК|КоАП|СК|ТК|НК|БК"

# Variants supported:
#   "ст. 333 ч. 2 ГПК РФ"   (part after article)
#   "ч. 2 ст. 333 ГПК РФ"   (part before article)
#   "ст. 333 ГК РФ"         (no part)
RE_ARTICLE_CODE_AFTER = re.compile(
    rf"ст\.?\s*(?P<num>\d+(?:\.\d+)?)(?:\s*ч\.?\s*(?P<part>\d+))?"
    rf"\s*(?P<doc>{CODES})\s*РФ",
    flags=re.IGNORECASE,
)
RE_ARTICLE_CODE_BEFORE = re.compile(
    rf"ч\.?\s*(?P<part>\d+)\s*ст\.?\s*(?P<num>\d+(?:\.\d+)?)"
    rf"\s*(?P<doc>{CODES})\s*РФ",
    flags=re.IGNORECASE,
)

RE_ARTICLE_FZ_AFTER = re.compile(
    r"ст\.?\s*(?P<num>\d+(?:\.\d+)?)(?:\s*ч\.?\s*(?P<part>\d+))?\s*ФЗ-(?P<fz>\d+)",
    flags=re.IGNORECASE,
)
RE_ARTICLE_FZ_BEFORE = re.compile(
    r"ч\.?\s*(?P<part>\d+)\s*ст\.?\s*(?P<num>\d+(?:\.\d+)?)\s*ФЗ-(?P<fz>\d+)",
    flags=re.IGNORECASE,
)
RE_ARTICLE_FZ_LONG = re.compile(
    r"ст\.?\s*(?P<num>\d+(?:\.\d+)?)(?:\s*ч\.?\s*(?P<part>\d+))?"
    r"\s*Федерального\s+закона\s*(?:№|N)\s*(?P<fz>\d+)-ФЗ",
    flags=re.IGNORECASE,
)

RE_PLEENUM_FULL = re.compile(
    r"п\.?\s*(?P<num>\d+)\s*Постановления\s+Пленума\s+ВС\s+РФ"
    r"\s*(?:№|N)\s*(?P<pn>\d+)\s*от\s*\d+\.\d+\.(?P<year>\d{4})",
    flags=re.IGNORECASE,
)
RE_PLEENUM_SHORT = re.compile(
    r"п\.?\s*(?P<num>\d+)\s*Пленума\s*(?:ВС\s*РФ\s*)?"
    r"(?:№|N)\s*(?P<pn>\d+)(?:\s*от\s*\d+\.\d+\.(?P<year>\d{4}))?",
    flags=re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------
def load_config(config_path: Path | None = None) -> dict[str, Any]:
    """Load defaults YAML, optionally merged with a user-supplied override."""
    if yaml is None:
        LOG.warning("PyYAML not installed - using built-in fallback config")
        return _builtin_config()

    base: dict[str, Any] = {}
    if DEFAULT_CONFIG_PATH.exists():
        try:
            base = yaml.safe_load(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:  # pragma: no cover
            LOG.warning("default config parse error: %s", exc)
            base = _builtin_config()
    else:
        base = _builtin_config()

    if config_path and config_path.exists():
        try:
            user_cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            base = _deep_merge(base, user_cfg)
        except yaml.YAMLError as exc:
            LOG.warning("user config parse error %s: %s", config_path, exc)

    return base


def _builtin_config() -> dict[str, Any]:
    """Minimal fallback config used when PyYAML/defaults file is missing."""
    return {
        "blacklist": [],
        "pravo_gov_ru": {
            "base_url": "http://publication.pravo.gov.ru",
            "timeout_sec": 10,
            "user_agent": "citation-verifier/1.0",
        },
        "russian_law_mcp": {
            "enabled": True,
            "endpoint": "https://russian-law-mcp.fly.dev/mcp",
            "timeout_sec": 5,
        },
        "cache": {
            "dir": "~/.cache/citation-verifier",
            "ttl_days": 30,
        },
    }


def _deep_merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        elif isinstance(v, list) and isinstance(out.get(k), list):
            out[k] = out[k] + v
        else:
            out[k] = v
    return out


# ---------------------------------------------------------------------------
# Pass 0 - extract citations
# ---------------------------------------------------------------------------
def _add_unique(citations: list[dict], cand: dict) -> None:
    """Deduplicate by (ref, position)."""
    key = (cand["ref"], cand["position"])
    for c in citations:
        if (c["ref"], c["position"]) == key:
            return
    citations.append(cand)


def extract_citations(text: str) -> list[dict]:
    """Extract all law citations from a free-form text.

    Returns a list of dicts with keys:
        ref, type, document, number, part, position
        (plus pleenum_n / pleenum_year for Plenum items)
    """
    if not text:
        return []
    citations: list[dict] = []

    # Plenum patterns first - longest match wins; otherwise an article regex
    # would partially consume them.
    for m in RE_PLEENUM_FULL.finditer(text):
        _add_unique(citations, {
            "ref": (
                f"п. {m.group('num')} Пленума ВС РФ "
                f"№ {m.group('pn')}/{m.group('year')}"
            ),
            "type": "pleenum",
            "document": f"Пленум-{m.group('pn')}",
            "number": m.group("num"),
            "part": None,
            "position": m.start(),
            "pleenum_n": m.group("pn"),
            "pleenum_year": m.group("year"),
        })
    for m in RE_PLEENUM_SHORT.finditer(text):
        # Skip if a full-form match was registered at the same position.
        if any(abs(c["position"] - m.start()) < 5 for c in citations
               if c["type"] == "pleenum"):
            continue
        year = m.group("year")
        ref = f"п. {m.group('num')} Пленума № {m.group('pn')}"
        if year:
            ref += f"/{year}"
        _add_unique(citations, {
            "ref": ref,
            "type": "pleenum",
            "document": f"Пленум-{m.group('pn')}",
            "number": m.group("num"),
            "part": None,
            "position": m.start(),
            "pleenum_n": m.group("pn"),
            "pleenum_year": year,
        })

    # Code articles (part-after).
    for m in RE_ARTICLE_CODE_AFTER.finditer(text):
        part = m.group("part")
        ref = f"ст. {m.group('num')}"
        if part:
            ref += f" ч. {part}"
        ref += f" {m.group('doc').upper()} РФ"
        _add_unique(citations, {
            "ref": ref,
            "type": "article",
            "document": m.group("doc").upper(),
            "number": m.group("num"),
            "part": part,
            "position": m.start(),
        })
    # Code articles (part-before).
    for m in RE_ARTICLE_CODE_BEFORE.finditer(text):
        ref = (
            f"ч. {m.group('part')} ст. {m.group('num')} "
            f"{m.group('doc').upper()} РФ"
        )
        _add_unique(citations, {
            "ref": ref,
            "type": "article",
            "document": m.group("doc").upper(),
            "number": m.group("num"),
            "part": m.group("part"),
            "position": m.start(),
        })

    # Federal-law articles ("ФЗ-NNN").
    for m in RE_ARTICLE_FZ_AFTER.finditer(text):
        part = m.group("part")
        ref = f"ст. {m.group('num')}"
        if part:
            ref += f" ч. {part}"
        ref += f" ФЗ-{m.group('fz')}"
        _add_unique(citations, {
            "ref": ref,
            "type": "article",
            "document": f"ФЗ-{m.group('fz')}",
            "number": m.group("num"),
            "part": part,
            "position": m.start(),
        })
    for m in RE_ARTICLE_FZ_BEFORE.finditer(text):
        ref = (
            f"ч. {m.group('part')} ст. {m.group('num')} "
            f"ФЗ-{m.group('fz')}"
        )
        _add_unique(citations, {
            "ref": ref,
            "type": "article",
            "document": f"ФЗ-{m.group('fz')}",
            "number": m.group("num"),
            "part": m.group("part"),
            "position": m.start(),
        })
    for m in RE_ARTICLE_FZ_LONG.finditer(text):
        part = m.group("part")
        ref = f"ст. {m.group('num')}"
        if part:
            ref += f" ч. {part}"
        ref += f" ФЗ-{m.group('fz')}"
        _add_unique(citations, {
            "ref": ref,
            "type": "article",
            "document": f"ФЗ-{m.group('fz')}",
            "number": m.group("num"),
            "part": part,
            "position": m.start(),
        })

    citations.sort(key=lambda c: c["position"])
    return citations


# ---------------------------------------------------------------------------
# HTTP cache (pravo.gov.ru / MCP results)
# ---------------------------------------------------------------------------
def _cache_key(prefix: str, payload: str) -> str:
    h = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}__{h}"


def _cache_path(cache_dir: Path, key: str) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{key}.json"


def _cache_get(cache_dir: Path, key: str, ttl_days: int) -> dict | None:
    p = _cache_path(cache_dir, key)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        cached_at = datetime.fromisoformat(data["_cached_at"])
        if datetime.now(timezone.utc) - cached_at > timedelta(days=ttl_days):
            return None
        return data["payload"]
    except (json.JSONDecodeError, KeyError, ValueError):
        return None


def _cache_set(cache_dir: Path, key: str, payload: dict) -> None:
    p = _cache_path(cache_dir, key)
    body = {
        "_cached_at": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }
    p.write_text(
        json.dumps(body, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Lookup #1 - Plenum snapshot (offline)
# ---------------------------------------------------------------------------
def _snapshot_path(snapshots_dir: Path, pleenum_n: str,
                    year: str | None) -> Path | None:
    """Find a snapshot file under <snapshots_dir>/N<NNN>-<YYYY>.json."""
    if not snapshots_dir.exists():
        return None
    if year:
        candidate = snapshots_dir / f"N{pleenum_n}-{year}.json"
        if candidate.exists():
            return candidate
    # Fallback - any year.
    for p in snapshots_dir.glob(f"N{pleenum_n}-*.json"):
        return p
    return None


def lookup_snapshot(citation: dict, snapshots_dir: Path) -> dict | None:
    """Look up a Plenum item in a local snapshot."""
    if citation["type"] != "pleenum":
        return None
    pleenum_n = citation.get("pleenum_n")
    year = citation.get("pleenum_year")
    if not pleenum_n:
        return None

    path = _snapshot_path(snapshots_dir, pleenum_n, year)
    if not path:
        return None
    try:
        snap = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        LOG.warning("snapshot read error %s: %s", path, exc)
        return None

    item = next(
        (it for it in snap.get("items", [])
         if str(it.get("n")) == str(citation["number"])),
        None,
    )
    if not item:
        return {
            "found": False,
            "source": "snapshot",
            "snapshot_path": str(path),
            "details": (
                f"Item {citation['number']} not present in Plenum "
                f"N{pleenum_n}/{year or '?'} snapshot."
            ),
        }
    return {
        "found": True,
        "source": "snapshot",
        "snapshot_path": str(path),
        "topic": item.get("topic"),
        "status_in_snapshot": item.get("status", "active"),
        "common_misuses": item.get("common_misuses", []),
        "verified_on": snap.get("verified_on"),
    }


# ---------------------------------------------------------------------------
# Lookup #2 - publication.pravo.gov.ru
# ---------------------------------------------------------------------------
def lookup_pravo_gov_ru(citation: dict, cfg: dict, cache_dir: Path,
                         ttl_days: int) -> dict:
    """Primary lookup for code articles / federal laws via pravo.gov.ru.

    The site has no public JSON API for individual articles, so this function
    issues a best-effort HTTP GET and inspects the response. On any error or
    timeout the result degrades gracefully with status='unavailable'.
    """
    key = _cache_key(
        "pravo",
        json.dumps(citation, sort_keys=True, ensure_ascii=False),
    )
    cached = _cache_get(cache_dir, key, ttl_days)
    if cached is not None:
        cached["_from_cache"] = True
        return cached

    if requests is None:
        result = {
            "found": False,
            "source": "pravo.gov.ru",
            "status": "unavailable",
            "reason": "requests not installed",
        }
        _cache_set(cache_dir, key, result)
        return result

    base_url = cfg.get("pravo_gov_ru", {}).get(
        "base_url", "http://publication.pravo.gov.ru"
    )
    timeout = cfg.get("pravo_gov_ru", {}).get("timeout_sec", 10)
    user_agent = cfg.get("pravo_gov_ru", {}).get(
        "user_agent", "citation-verifier/1.0"
    )

    # Document-code mapping is not contractually stable; users should override
    # via config when the upstream registry changes.
    doc_map = cfg.get("pravo_gov_ru", {}).get("doc_codes", {
        "ГПК": "9000123",
        "ГК": "9000124",
        "АПК": "9000125",
        "КАС": "9000126",
        "УК": "9000127",
        "УПК": "9000128",
        "КоАП": "9000129",
        "СК": "9000130",
        "НК": "9000131",
        "ТК": "9000132",
        "БК": "9000133",
    })
    doc_code = doc_map.get(citation.get("document", ""))
    fz = citation.get("document", "")
    url = None
    if doc_code:
        url = f"{base_url}/document/view/{doc_code}/article-{citation['number']}"
    elif fz.startswith("ФЗ-"):
        fz_num = fz.split("-", 1)[1]
        url = f"{base_url}/document/fz/{fz_num}/article-{citation['number']}"
    if not url:
        result = {
            "found": False,
            "source": "pravo.gov.ru",
            "status": "unsupported",
        }
        _cache_set(cache_dir, key, result)
        return result

    try:
        resp = requests.get(
            url,
            timeout=timeout,
            headers={"User-Agent": user_agent},
        )
        if resp.status_code == 404:
            result = {
                "found": False,
                "source": "pravo.gov.ru",
                "status": "not_found",
                "url": url,
            }
        elif 200 <= resp.status_code < 300:
            body = resp.text.lower() if hasattr(resp, "text") else ""
            outdated = any(
                marker in body
                for marker in ("утратил силу", "утратила силу")
            )
            result = {
                "found": True,
                "source": "pravo.gov.ru",
                "status": "outdated" if outdated else "active",
                "url": url,
                "checked_redaction": (
                    datetime.now(timezone.utc).date().isoformat()
                ),
            }
        else:
            result = {
                "found": False,
                "source": "pravo.gov.ru",
                "status": f"http_{resp.status_code}",
                "url": url,
            }
    except Exception as exc:  # network failure - degrade
        LOG.info("pravo.gov.ru unavailable: %s", exc)
        result = {
            "found": False,
            "source": "pravo.gov.ru",
            "status": "unavailable",
            "reason": str(exc)[:200],
        }

    _cache_set(cache_dir, key, result)
    return result


# ---------------------------------------------------------------------------
# Lookup #3 - Russian-Law-MCP (tertiary)
# ---------------------------------------------------------------------------
def lookup_russian_law_mcp(citation: dict, cfg: dict, cache_dir: Path,
                            ttl_days: int) -> dict | None:
    """Tertiary cross-validation via hosted MCP.

    Never blocks the pipeline on network errors or timeouts.
    """
    if requests is None:
        return None
    mcp_cfg = cfg.get("russian_law_mcp", {})
    if not mcp_cfg.get("enabled", True):
        return None

    key = _cache_key(
        "mcp",
        json.dumps(citation, sort_keys=True, ensure_ascii=False),
    )
    cached = _cache_get(cache_dir, key, ttl_days)
    if cached is not None:
        cached["_from_cache"] = True
        return cached

    endpoint = mcp_cfg.get(
        "endpoint", "https://russian-law-mcp.fly.dev/mcp"
    )
    timeout = mcp_cfg.get("timeout_sec", 5)

    try:
        payload = {
            "tool": "validate_citation",
            "arguments": {"citation_ref": citation["ref"]},
        }
        resp = requests.post(endpoint, json=payload, timeout=timeout)
        if resp.status_code != 200:
            return None
        data = resp.json() if hasattr(resp, "json") else {}
        result = {
            "source": "russian-law-mcp",
            "valid": data.get("valid"),
            "provision_exists": data.get("provision_exists"),
            "details": data.get("details"),
        }
        _cache_set(cache_dir, key, result)
        return result
    except Exception as exc:
        LOG.info("Russian-Law-MCP unavailable: %s", exc)
        return None


# ---------------------------------------------------------------------------
# KILLCRITIC Pass 2 - semantic verdict
# ---------------------------------------------------------------------------
def _match_blacklist(citation: dict,
                      blacklist: list[dict]) -> dict | None:
    """Find the first blacklist rule matching the citation."""
    for rule in blacklist:
        match = rule.get("match", {})
        ok = True
        for k, v in match.items():
            cval = citation.get(k)
            if k == "part":
                # Empty string in config means "no part component".
                cval = cval or ""
            if str(cval) != str(v):
                ok = False
                break
        if ok:
            return rule
    return None


def killcritic_pass2(citation: dict, snapshot_res: dict | None,
                      pravo_res: dict | None, mcp_res: dict | None,
                      blacklist: list[dict]) -> dict:
    """Compose a final verdict from all lookup results.

    Returns: {status, source, details, common_misuses}.
    """
    sources_used: list[str] = []
    common_misuses: list[str] = []
    details_parts: list[str] = []

    # ---- 1. Blacklist (deterministic verdicts from config)
    rule = _match_blacklist(citation, blacklist)
    if rule:
        return {
            "status": rule["status"],
            "source": rule.get("source", "config:blacklist"),
            "details": rule.get("details", ""),
            "common_misuses": rule.get("common_misuses", []),
        }

    # ---- 2. Snapshot-based verdict (primary for Plenum items)
    if snapshot_res and snapshot_res.get("found"):
        sources_used.append("snapshot")
        misuses = snapshot_res.get("common_misuses") or []
        common_misuses.extend(misuses)
        snap_status = snapshot_res.get("status_in_snapshot", "active")
        if snap_status in ("amended", "outdated", "superseded"):
            return {
                "status": "OUTDATED_REDACTION",
                "source": "+".join(sources_used),
                "details": (
                    f"Snapshot reports status='{snap_status}' "
                    f"(verified_on={snapshot_res.get('verified_on')})"
                ),
                "common_misuses": common_misuses,
            }
        if misuses:
            return {
                "status": "CHECK",
                "source": "+".join(sources_used),
                "details": (
                    f"Item found in snapshot "
                    f"(verified_on={snapshot_res.get('verified_on')}). "
                    f"Human review required: common misuses present."
                ),
                "common_misuses": common_misuses,
            }
        details_parts.append(
            f"snapshot verified_on={snapshot_res.get('verified_on')}"
        )
    elif (snapshot_res
          and snapshot_res.get("found") is False
          and citation["type"] == "pleenum"):
        # Snapshot exists but does not contain the cited item.
        sources_used.append("snapshot")
        return {
            "status": "DO_NOT_USE",
            "source": "+".join(sources_used),
            "details": snapshot_res.get(
                "details", "Item not present in snapshot."
            ),
            "common_misuses": [],
        }

    # ---- 3. pravo.gov.ru-based verdict
    if pravo_res:
        sources_used.append("pravo.gov.ru")
        if pravo_res.get("found") and pravo_res.get("status") == "outdated":
            return {
                "status": "OUTDATED_REDACTION",
                "source": "+".join(sources_used),
                "details": (
                    "pravo.gov.ru: provision marked as having lost legal force."
                ),
                "common_misuses": common_misuses,
            }
        if pravo_res.get("found") and pravo_res.get("status") == "active":
            details_parts.append(
                f"pravo.gov.ru: active, "
                f"checked={pravo_res.get('checked_redaction')}"
            )
        elif pravo_res.get("status") == "not_found":
            sources_used.append("pravo.gov.ru:not_found")
        elif pravo_res.get("status") == "unavailable":
            details_parts.append(
                "pravo.gov.ru unavailable - falling back to other sources"
            )

    # ---- 4. MCP cross-validation (tertiary)
    if mcp_res:
        sources_used.append("russian-law-mcp")
        if mcp_res.get("valid") is False:
            details_parts.append("MCP: valid=false")
        elif mcp_res.get("provision_exists") is False:
            details_parts.append("MCP: provision_exists=false")

    # ---- 5. Final verdict
    if "snapshot" in sources_used or "pravo.gov.ru" in sources_used:
        if common_misuses:
            return {
                "status": "CHECK",
                "source": "+".join(sources_used) if sources_used else "fallback",
                "details": "; ".join(details_parts) or (
                    "Provision found. Common misuses present."
                ),
                "common_misuses": common_misuses,
            }
        return {
            "status": "OK_VERIFIED",
            "source": "+".join(sources_used),
            "details": "; ".join(details_parts) or "Provision verified.",
            "common_misuses": [],
        }

    # Nothing found - escalate to human review.
    return {
        "status": "CHECK",
        "source": "no-source-available",
        "details": (
            "No source could verify the citation. Manual review required."
        ),
        "common_misuses": common_misuses,
    }


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------
def verify_text(text: str, cfg: dict, snapshots_dir: Path,
                 mcp_enabled: bool = True,
                 cache_dir: Path | None = None) -> dict:
    """Verify all citations in a free-form text. Returns a structured report."""
    citations = extract_citations(text)
    enriched: list[dict] = []
    by_status: dict[str, int] = {
        k: 0 for k in (
            "OK_VERIFIED", "CHECK", "OUTDATED_REDACTION",
            "DO_NOT_USE", "UNRELATED",
        )
    }
    blacklist = cfg.get("blacklist", []) or []
    cache_cfg = cfg.get("cache", {})
    if cache_dir is None:
        cache_dir = Path(
            os.path.expanduser(
                cache_cfg.get("dir", "~/.cache/citation-verifier")
            )
        )
    ttl_days = int(cache_cfg.get("ttl_days", 30))

    for c in citations:
        snap_res = (
            lookup_snapshot(c, snapshots_dir)
            if c["type"] == "pleenum" else None
        )
        pravo_res = (
            lookup_pravo_gov_ru(c, cfg, cache_dir, ttl_days)
            if c["type"] == "article" else None
        )
        mcp_res = (
            lookup_russian_law_mcp(c, cfg, cache_dir, ttl_days)
            if mcp_enabled and c["type"] == "article" else None
        )

        verdict = killcritic_pass2(c, snap_res, pravo_res, mcp_res, blacklist)
        enriched.append({
            "ref": c["ref"],
            "type": c["type"],
            "document": c.get("document"),
            "number": c.get("number"),
            "part": c.get("part"),
            "position": c["position"],
            "status": verdict["status"],
            "source": verdict["source"],
            "details": verdict["details"],
            "common_misuses": verdict.get("common_misuses", []),
        })
        by_status[verdict["status"]] = by_status.get(verdict["status"], 0) + 1

    blockers: list[str] = []
    if by_status.get("OUTDATED_REDACTION"):
        blockers.append(f"{by_status['OUTDATED_REDACTION']} OUTDATED_REDACTION")
    if by_status.get("DO_NOT_USE"):
        blockers.append(f"{by_status['DO_NOT_USE']} DO_NOT_USE")
    if by_status.get("UNRELATED"):
        blockers.append(f"{by_status['UNRELATED']} UNRELATED")

    return {
        "tool": "citation-verifier",
        "version": SCRIPT_VERSION,
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "snapshots_dir": str(snapshots_dir),
        "mcp_enabled": mcp_enabled,
        "total_citations": len(enriched),
        "by_status": by_status,
        "citations": enriched,
        "ready_to_finalize": len(blockers) == 0,
        "blockers": blockers,
    }


def verify_doc(doc_path: Path, cfg: dict, snapshots_dir: Path,
                mcp_enabled: bool = True,
                cache_dir: Path | None = None) -> dict:
    """Verify citations in a Markdown document on disk."""
    text = doc_path.read_text(encoding="utf-8")
    result = verify_text(
        text, cfg, snapshots_dir,
        mcp_enabled=mcp_enabled, cache_dir=cache_dir,
    )
    result["doc_path"] = str(doc_path)
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Verify Russian-law citations (3-tier lookup + KILLCRITIC)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  citation_verifier.py --doc path.md --output result.json\n"
            "  citation_verifier.py --text 'ст. 333 ГК РФ' "
            "--output result.json --no-mcp\n"
            "  citation_verifier.py --doc path.md --output result.json "
            "--strict\n"
            "  citation_verifier.py --doc path.md --output result.json "
            "--snapshots-dir ./snapshots --config ./my-config.yml\n"
        ),
    )
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--doc", type=Path,
                     help="Path to a Markdown document")
    src.add_argument("--text", type=str,
                     help="Raw text to verify")

    parser.add_argument("--output", type=Path, required=True,
                        help="Path to result.json")
    parser.add_argument(
        "--snapshots-dir", type=Path,
        default=Path("./snapshots"),
        help="Directory with N<NNN>-<YYYY>.json Plenum snapshots "
             "(default: ./snapshots)",
    )
    parser.add_argument(
        "--config", type=Path, default=None,
        help="Path to a user config (YAML); merged on top of defaults.",
    )
    parser.add_argument(
        "--cache-dir", type=Path, default=None,
        help="Override cache directory (defaults to config.cache.dir).",
    )
    parser.add_argument("--no-mcp", action="store_true",
                        help="Disable Russian-Law-MCP cross-validation")
    parser.add_argument(
        "--strict", action="store_true",
        help="Exit 1 when blockers are present "
             "(DO_NOT_USE / OUTDATED_REDACTION / UNRELATED)",
    )
    parser.add_argument("--verbose", action="store_true",
                        help="Verbose logging")

    args = parser.parse_args(argv)
    _setup_logging(args.verbose)

    cfg = load_config(args.config)
    mcp_enabled = not args.no_mcp

    if args.doc:
        if not args.doc.exists():
            LOG.error("Document not found: %s", args.doc)
            return 2
        result = verify_doc(
            args.doc, cfg, args.snapshots_dir,
            mcp_enabled=mcp_enabled, cache_dir=args.cache_dir,
        )
    else:
        result = verify_text(
            args.text, cfg, args.snapshots_dir,
            mcp_enabled=mcp_enabled, cache_dir=args.cache_dir,
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    LOG.info(
        "verified=%d ready_to_finalize=%s blockers=%s",
        result["total_citations"],
        result["ready_to_finalize"],
        result["blockers"],
    )

    if args.strict and not result["ready_to_finalize"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
