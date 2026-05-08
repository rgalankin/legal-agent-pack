#!/usr/bin/env python3
"""
pleenum_collector.py — Semi-manual scraper for VS RF Plenum Resolutions
into a structured JSON snapshot.

Purpose (v0)
------------
When counsel encounters a citation to a VS RF Plenum that is not yet in the
local Snapshot collection, this script bootstraps the JSON skeleton from a
template. Counsel later fills in by hand:
  - common_misuses — known misuses of each item;
  - applicable_when — context for AI (use in claim / complaint / motion);
  - tags / domain.

Algorithm (v0)
--------------
1. With `--html-input <path>`: parse a locally saved HTML file (recommended
   for CI and offline workflows).
2. With `--fetch --url <url>`: download via `requests` from a single URL.
3. With `--fetch` and no URL: try a heuristic URL search (best-effort,
   third-party sites; verify before relying on results).
4. Items are extracted by a regex heuristic: a line that starts with `N.`
   where N is 1..150.
5. The output JSON follows the bundled template schema with empty
   `applicable_when` / `common_misuses` (filled later by counsel).
6. The output is structurally validated before being written.

Usage (3 modes)
---------------
    # Mode 1: offline from a local HTML (recommended in CI)
    python3 pleenum_collector.py --pleenum-number 56 --year 2017 \\
        --html-input ./saved.html \\
        --output ./N56-2017.json

    # Mode 2: explicit URL
    python3 pleenum_collector.py --pleenum-number 7 --year 2016 \\
        --url https://vsrf.ru/documents/own/8358/ \\
        --fetch \\
        --output ./N7-2016.json

    # Mode 3: number + year only (heuristic URL search; best-effort)
    python3 pleenum_collector.py --pleenum-number 56 --year 2017 \\
        --fetch \\
        --output ./N56-2017.json

Exit codes
----------
    0 — success, JSON written
    1 — invalid input (no --html-input, --url or --fetch)
    2 — external service unavailable (fetch failed or 0 items extracted)
    3 — invalid template / output validation failed

NOTE v0: This is a semi-manual mode. A future v2 (fully automatic with item
auto-classification) is out of scope for this release.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = SCRIPT_DIR / "data" / "pleenum-snapshot__template.json"

DEFAULT_USER_AGENT = (
    "legal-agent-pack/pleenum-collector/0.1 (legal-aid; +https://github.com/)"
)

VSRF_BASE = "https://vsrf.ru"
PRAVO_BASE = "http://pravo.gov.ru"
LEGALACTS_BASE = "https://legalacts.ru"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger("pleenum-collector")


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------
class CollectorError(Exception):
    """Base exception."""


class InputError(CollectorError):
    """Invalid input (no source)."""


class FetchError(CollectorError):
    """Could not download."""


class TemplateError(CollectorError):
    """Template missing or invalid."""


class ParseError(CollectorError):
    """Could not extract items from HTML."""


# ---------------------------------------------------------------------------
# Domain model
# ---------------------------------------------------------------------------
@dataclass
class PleenumItem:
    """One Plenum item."""
    n: str
    text: str
    topic: str = ""
    status: str = "active"
    common_misuses: list[str] = field(default_factory=list)
    applicable_when: str = ""
    amended_by: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass
class PleenumSnapshot:
    """Full snapshot of a Plenum."""
    pleenum_number: int
    year: int
    title: str = ""
    url_official: str = ""
    items: list[PleenumItem] = field(default_factory=list)
    domain: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Template loading
# ---------------------------------------------------------------------------
def load_template(path: Path | None = None) -> dict[str, Any]:
    """Load the JSON snapshot template."""
    p = path or DEFAULT_TEMPLATE
    if not p.exists():
        raise TemplateError(f"Template not found: {p}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TemplateError(f"Invalid JSON in template {p}: {exc}") from exc


# ---------------------------------------------------------------------------
# HTML fetching
# ---------------------------------------------------------------------------
def fetch_html(url: str, timeout: int = 30) -> str:
    """Download HTML via `requests`. Raises FetchError on network/non-200."""
    try:
        import requests  # type: ignore
    except ImportError as exc:
        raise FetchError(
            "requests is not installed: pip install requests"
        ) from exc

    try:
        resp = requests.get(
            url,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            timeout=timeout,
            allow_redirects=True,
        )
    except Exception as exc:
        raise FetchError(f"Network error for {url}: {exc}") from exc

    if resp.status_code != 200:
        raise FetchError(f"HTTP {resp.status_code} from {url}")

    if resp.encoding is None or resp.encoding.lower() == "iso-8859-1":
        resp.encoding = resp.apparent_encoding or "utf-8"
    return resp.text


def guess_url_for_pleenum(pleenum_number: int, year: int) -> list[str]:
    """Return a list of candidate URLs (third-party sources). Best-effort."""
    candidates = [
        f"{LEGALACTS_BASE}/sud/postanovlenie-plenuma-verkhovnogo-suda-rf-"
        f"ot-_{year}-n-{pleenum_number}/",
        f"{PRAVO_BASE}/proxy/ips/?searchres=&bpas=cd00000&"
        f"a3=12&a3type=1&a3value=&a6=&a6type=1&a6value=&"
        f"a15=&a15type=1&a15value=&a7type=1&a7from=&a7to=&"
        f"a7date=&a8=&a8type=2&a1={pleenum_number}&a0=&a16=&"
        f"a16type=1&a16value=&a17=&a17type=1&a17value=&a4=&"
        f"a4type=1&a4value=&a23=&a23type=1&a23value=",
    ]
    return candidates


# ---------------------------------------------------------------------------
# HTML -> plain text
# ---------------------------------------------------------------------------
TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"[ \t ]+")
MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def html_to_plain_text(html: str) -> str:
    """Strip HTML to plain text without BeautifulSoup. Preserve newlines after
    block tags (p, div, br, li, h*)."""
    html = re.sub(
        r"<(script|style)[^>]*>.*?</\1>",
        "",
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    html = re.sub(
        r"</(p|div|li|h[1-6])\s*>|<br\s*/?>",
        "\n",
        html,
        flags=re.IGNORECASE,
    )
    text = TAG_RE.sub(" ", html)
    text = (
        text.replace("&nbsp;", " ")
            .replace("&laquo;", "<<").replace("&raquo;", ">>")
            .replace("&mdash;", "-").replace("&ndash;", "-")
            .replace("&quot;", '"').replace("&apos;", "'")
            .replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    )
    text = WHITESPACE_RE.sub(" ", text)
    text = MULTI_NEWLINE_RE.sub("\n\n", text)
    return text.strip()


# ---------------------------------------------------------------------------
# Item extraction
# ---------------------------------------------------------------------------
# Item start pattern: 1-3 digits + dot + whitespace, then a capital letter
# (Cyrillic or Latin) or an opening quote.
ITEM_START_RE = re.compile(
    r"(?:^|\n)\s*(?P<n>\d{1,3})\.\s+(?=[А-ЯA-ZЁ<\"])",
    re.MULTILINE,
)


def extract_items(plain_text: str) -> list[PleenumItem]:
    """Extract Plenum items from plain text.

    Logic: locate all occurrences of `N. ...` where N is a number; treat
    each as the start of an item that runs until the next item (or end of
    text). Filter out junk: items must be 30..8000 chars.

    Enforce monotonic numbering: items must go 1, 2, 3, ... (gaps allowed
    for repealed items, but no rollbacks like 1, 2, 1).
    """
    matches = list(ITEM_START_RE.finditer(plain_text))
    if not matches:
        return []

    candidates: list[tuple[int, int, int]] = []
    for m in matches:
        n = int(m.group("n"))
        candidates.append((n, m.start(), m.end()))

    chain: list[tuple[int, int, int]] = []
    expected = 1
    for cand in candidates:
        n, start, body_start = cand
        if not chain:
            if n == 1:
                chain.append(cand)
                expected = 2
            continue
        last_n = chain[-1][0]
        if n >= expected and n <= last_n + 5:
            chain.append(cand)
            expected = n + 1

    if not chain:
        return []

    items: list[PleenumItem] = []
    for i, (n, _start, body_start) in enumerate(chain):
        body_end = chain[i + 1][1] if i + 1 < len(chain) else len(plain_text)
        body = plain_text[body_start:body_end].strip()
        body = re.sub(r"\s+", " ", body).strip()
        if len(body) < 30 or len(body) > 8000:
            continue
        items.append(PleenumItem(
            n=str(n),
            text=body,
            topic=_make_topic(body),
            status="active",
        ))
    return items


def _make_topic(text: str, max_len: int = 80) -> str:
    """Make a short topic line from the first sentence of an item."""
    first_sentence = re.split(r"[.!?]\s", text, maxsplit=1)[0]
    if len(first_sentence) <= max_len:
        return first_sentence
    return first_sentence[: max_len - 3].rstrip() + "..."


# ---------------------------------------------------------------------------
# Title extraction
# ---------------------------------------------------------------------------
TITLE_RE = re.compile(
    r"Постановлени[ея]\s+Пленума\s+Верховного\s+Суда\s+Российской\s+Федерации.*?"
    r"(?:от\s+\d{1,2}[.\s]\d{1,2}[.\s]\d{4}|от\s+[\dа-я.\s]+\d{4})\s*[<\"]?[^\n<\"]+",
    re.IGNORECASE | re.DOTALL,
)


def extract_title(plain_text: str, fallback_n: int, fallback_year: int) -> str:
    """Try to extract the full title; fall back to a synthesized one."""
    m = TITLE_RE.search(plain_text)
    if m:
        return re.sub(r"\s+", " ", m.group(0)).strip()
    return f"Постановление Пленума ВС РФ № {fallback_n} от {fallback_year} г."


# ---------------------------------------------------------------------------
# Snapshot assembly
# ---------------------------------------------------------------------------
def build_snapshot(
    pleenum_number: int,
    year: int,
    plain_text: str,
    source_url: str,
) -> PleenumSnapshot:
    """Assemble a PleenumSnapshot from extracted text."""
    items = extract_items(plain_text)
    title = extract_title(plain_text, pleenum_number, year)
    return PleenumSnapshot(
        pleenum_number=pleenum_number,
        year=year,
        title=title,
        url_official=source_url,
        items=items,
        domain=[],
    )


def snapshot_to_template_dict(snap: PleenumSnapshot) -> dict[str, Any]:
    """Convert a PleenumSnapshot into a dict matching the template schema."""
    today = date.today().isoformat()
    next_review = date(date.today().year + (date.today().month + 3 - 1) // 12,
                       ((date.today().month + 3 - 1) % 12) + 1, 1).isoformat()
    return {
        "id": f"pleenum-vs-rf-{snap.pleenum_number}-{snap.year}",
        "version": "v0.1",
        "title": snap.title,
        "url_official": snap.url_official,
        "verified_on": today,
        "next_review": next_review,
        "domain": snap.domain or [],
        "owner": "shared",
        "total_items": len(snap.items),
        "_collector_note": (
            "Generated by pleenum_collector.py v0 (semi-manual mode). "
            "Counsel must fill in: common_misuses, applicable_when, tags, domain."
        ),
        "items": [
            {
                "n": it.n,
                "topic": it.topic,
                "text": it.text,
                "status": it.status,
                "common_misuses": it.common_misuses,
                "applicable_when": it.applicable_when,
                "amended_by": it.amended_by,
                "tags": it.tags,
            }
            for it in snap.items
        ],
    }


# ---------------------------------------------------------------------------
# Output validation
# ---------------------------------------------------------------------------
def validate_output(data: dict[str, Any]) -> list[str]:
    """Lightweight structural validation. Returns a list of errors (empty = OK)."""
    errors: list[str] = []
    for f_ in ("id", "title", "url_official", "verified_on", "items"):
        if f_ not in data:
            errors.append(f"Missing field {f_}")
    if "items" in data:
        if not isinstance(data["items"], list):
            errors.append("items must be a list")
        elif not data["items"]:
            errors.append("items is empty - check source HTML or regex heuristic")
        else:
            for i, it in enumerate(data["items"]):
                for f_ in ("n", "text", "status"):
                    if f_ not in it:
                        errors.append(f"items[{i}]: missing field {f_}")
                if "text" in it and len(str(it["text"])) < 30:
                    errors.append(f"items[{i}]: text too short")
    return errors


# ---------------------------------------------------------------------------
# Runner / CLI
# ---------------------------------------------------------------------------
def run(
    pleenum_number: int,
    year: int,
    output_path: Path,
    html_input: Path | None = None,
    url: str | None = None,
    fetch: bool = False,
    template_path: Path | None = None,
) -> int:
    """Programmatic entry-point.

    Source priority for HTML:
      1. --html-input — preferred (offline, deterministic).
      2. --fetch + --url — single URL fetch.
      3. --fetch with no --url — heuristic URL search.
      4. Otherwise — InputError.
    """
    if html_input is None and not fetch:
        log.error("Provide --html-input or --fetch (with --url)")
        return 1

    try:
        load_template(template_path)
    except TemplateError as exc:
        log.error("Template: %s", exc)
        return 3

    html: str = ""
    source_url = url or ""
    try:
        if html_input is not None:
            if not html_input.exists():
                log.error("HTML not found: %s", html_input)
                return 1
            html = html_input.read_text(encoding="utf-8", errors="replace")
            if not source_url:
                source_url = f"file://{html_input}"
        elif fetch:
            urls_to_try = [url] if url else guess_url_for_pleenum(pleenum_number, year)
            last_exc: Exception | None = None
            for u in urls_to_try:
                if not u:
                    continue
                try:
                    log.info("Fetching %s", u)
                    html = fetch_html(u)
                    source_url = u
                    break
                except FetchError as e:
                    last_exc = e
                    continue
            if not html:
                log.error(
                    "Could not fetch any URL: %s",
                    last_exc or "verify the Plenum number/year",
                )
                return 2
    except FetchError as exc:
        log.error("Fetch error: %s", exc)
        return 2

    plain = html_to_plain_text(html)
    snap = build_snapshot(pleenum_number, year, plain, source_url)

    if not snap.items:
        log.error(
            "Extracted 0 items (text_len=%d). "
            "HTML format may be non-standard or this is not a Plenum.",
            len(plain),
        )
        return 2

    out_dict = snapshot_to_template_dict(snap)

    errors = validate_output(out_dict)
    if errors:
        log.error("Output validation failed: %s", errors)
        return 3

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(out_dict, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    log.info(
        "Done: No.%d/%d items=%d -> %s",
        pleenum_number, year, len(snap.items), output_path,
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Semi-manual scraper for VS RF Plenum Resolutions into a JSON "
            "snapshot. v0: bootstraps the skeleton; counsel fills "
            "common_misuses / applicable_when by hand."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--pleenum-number", type=int, required=True,
                        help="Plenum number (e.g. 56)")
    parser.add_argument("--year", type=int, required=True,
                        help="Year of issue (e.g. 2017)")
    parser.add_argument("--output", required=True, help="Path to N{N}-{YYYY}.json")
    parser.add_argument(
        "--html-input",
        default=None,
        help="Local HTML file (preferred mode; deterministic)",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="URL of the Plenum on vsrf.ru / legalacts.ru / pravo.gov.ru",
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Download HTML over the network (requires --url or heuristic URL search)",
    )
    parser.add_argument(
        "--template",
        default=None,
        help=f"Template path (default {DEFAULT_TEMPLATE})",
    )
    args = parser.parse_args()

    return run(
        pleenum_number=args.pleenum_number,
        year=args.year,
        output_path=Path(args.output).expanduser(),
        html_input=Path(args.html_input).expanduser() if args.html_input else None,
        url=args.url,
        fetch=args.fetch,
        template_path=Path(args.template).expanduser() if args.template else None,
    )


if __name__ == "__main__":
    sys.exit(main())
