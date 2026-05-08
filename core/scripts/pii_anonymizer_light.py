#!/usr/bin/env python3
"""
pii_anonymizer_light.py - lightweight PII anonymizer for Russian legal texts.

Architecture inspired by Microsoft Presidio (MIT) and
ELS-RD/anonymisation (Apache-2.0). Code is original work.

Overview
--------
A four-layer pipeline that masks personally identifiable information
(PII) in plain-text documents and stores a reverse mapping so that the
original tokens can be restored at the finalization stage.

    Layer 1 - Presidio built-in recognizers.
        Email, phone, IP address, credit card, IBAN, URL.
    Layer 2 - Custom Presidio PatternRecognizers for Russia.
        INN (10/12 digits), SNILS, OGRN, Russian passport,
        driver license.
    Layer 3 - Natasha NER for Russian.
        Persons, locations, organizations using NewsNERTagger.
    Layer 4 - Custom regex outside Presidio.
        Russian court case numbers, RUB amounts, Russian date formats.

The placeholder format is configurable (default: ``<LABEL_N>``). A
JSON mapping file is written alongside the anonymized text so that the
process is fully reversible.

Usage
-----
Anonymize::

    python3 pii_anonymizer_light.py \\
        --input  document.txt \\
        --output anonymized.txt \\
        --mapping mapping.json \\
        [--config custom-patterns.yml]

Reverse (restore originals before signing / submission)::

    python3 pii_anonymizer_light.py \\
        --input  anonymized.txt \\
        --output finalized.txt \\
        --mapping mapping.json \\
        --reverse

Dependencies
------------
* presidio-analyzer, presidio-anonymizer  (MIT)
* natasha                                  (MIT)
* pyyaml                                   (MIT)

If ``spaCy`` with ``ru_core_news_sm`` is unavailable in the runtime
environment, the script still works because Presidio is used in
"pattern-only" mode (no NLP engine) and Russian NER is delegated to
Natasha.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Optional dependencies. Each is imported lazily so that ``--help`` works
# even when the heavy libraries are not yet installed.
# ---------------------------------------------------------------------------


def _require(module_name: str, install_hint: str | None = None) -> Any:
    """Import a module or print a clear installation message and exit."""
    try:
        return __import__(module_name)
    except ImportError as exc:
        hint = install_hint or f"pip install {module_name}"
        print(f"[!] Missing dependency '{module_name}'. Install with: {hint}",
              file=sys.stderr)
        print(f"    Original error: {exc}", file=sys.stderr)
        sys.exit(2)


# ---------------------------------------------------------------------------
# Default config (mirrors core/scripts/config/pii-anonymizer-defaults.yml).
# ---------------------------------------------------------------------------

DEFAULT_CONFIG: dict[str, Any] = {
    "score_threshold": 0.4,
    "presidio_entities": [
        "EMAIL_ADDRESS",
        "PHONE_NUMBER",
        "IP_ADDRESS",
        "CREDIT_CARD",
        "IBAN_CODE",
        "URL",
    ],
    "custom_recognizers": [
        {
            "name": "RU_INN",
            "regex": r"\b\d{10}\b|\b\d{12}\b",
            "score": 0.45,
            "context": ["ИНН", "инн"],
        },
        {
            "name": "RU_SNILS",
            "regex": r"\b\d{3}-\d{3}-\d{3}\s?\d{2}\b",
            "score": 0.85,
            "context": ["СНИЛС", "снилс"],
        },
        {
            "name": "RU_OGRN",
            "regex": r"\b\d{13}\b|\b\d{15}\b",
            "score": 0.5,
            "context": ["ОГРН", "огрн"],
        },
        {
            "name": "RU_PASSPORT",
            "regex": r"\b\d{2}\s?\d{2}\s?\d{6}\b",
            "score": 0.5,
            "context": ["паспорт", "Паспорт", "серия"],
        },
        {
            "name": "RU_DRIVER_LICENSE",
            "regex": r"\b\d{2}\s?[А-Я]{2}\s?\d{6}\b",
            "score": 0.6,
            "context": ["удостоверение", "ВУ"],
        },
        {
            "name": "RU_CASE_NUMBER",
            "regex": r"\b\d{1,3}[А-Яа-я]?[-–]\d{1,5}/\d{4}\b",
            "score": 0.7,
        },
        {
            "name": "RUB_AMOUNT",
            "regex": (
                r"\b\d{1,3}(?:[\s ]\d{3})*(?:[.,]\d{1,2})?"
                r"\s?(?:руб(?:лей|\.)?|РУБ|RUB|₽)"
            ),
            "score": 0.6,
        },
        {
            "name": "RU_DATE",
            "regex": (
                r"\b\d{1,2}\.\d{1,2}\.\d{4}\b|"
                r"\b\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|"
                r"июля|августа|сентября|октября|ноября|декабря)\s+\d{4}\b"
            ),
            "score": 0.55,
        },
    ],
    "natasha_mapping": {
        "PER": "PERSON",
        "LOC": "LOCATION",
        "ORG": "ORGANIZATION",
    },
    "placeholder_template": "<{label}_{idx}>",
}


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(order=True)
class Span:
    """A detected PII span in the source text."""

    start: int
    end: int
    label: str = field(compare=False)
    text: str = field(compare=False)
    score: float = field(compare=False, default=1.0)
    source: str = field(compare=False, default="presidio")


# ---------------------------------------------------------------------------
# Layer 1 + 2: Presidio analyzer with custom recognizers
# ---------------------------------------------------------------------------


class PresidioLayer:
    """Wrapper around Presidio AnalyzerEngine.

    Builds a single analyzer that covers built-in EN recognizers
    (Layer 1) and custom Russian PatternRecognizers (Layer 2).
    """

    def __init__(self, config: dict[str, Any]) -> None:
        from presidio_analyzer import AnalyzerEngine, PatternRecognizer, Pattern

        self._config = config
        self._engine = AnalyzerEngine()

        # Layer 2: custom Russian recognizers.
        for spec in config.get("custom_recognizers", []):
            pattern = Pattern(
                name=f"{spec['name']}_pattern",
                regex=spec["regex"],
                score=float(spec.get("score", 0.5)),
            )
            recognizer = PatternRecognizer(
                supported_entity=spec["name"],
                patterns=[pattern],
                context=spec.get("context", []),
            )
            self._engine.registry.add_recognizer(recognizer)

        builtin = list(config.get("presidio_entities", []))
        custom = [r["name"] for r in config.get("custom_recognizers", [])]
        self._entities = builtin + custom

    def analyze(self, text: str) -> list[Span]:
        threshold = float(self._config.get("score_threshold", 0.4))
        results = self._engine.analyze(
            text=text,
            entities=self._entities,
            language="en",
            score_threshold=threshold,
        )
        spans: list[Span] = []
        for r in results:
            spans.append(
                Span(
                    start=r.start,
                    end=r.end,
                    label=r.entity_type,
                    text=text[r.start:r.end],
                    score=float(r.score),
                    source="presidio",
                )
            )
        return spans


# ---------------------------------------------------------------------------
# Layer 3: Natasha NER for Russian
# ---------------------------------------------------------------------------


class NatashaLayer:
    """Russian NER using natasha.NewsNERTagger."""

    def __init__(self, config: dict[str, Any]) -> None:
        from natasha import (
            Doc,
            NewsEmbedding,
            NewsNERTagger,
            Segmenter,
        )

        self._Doc = Doc
        self._segmenter = Segmenter()
        self._emb = NewsEmbedding()
        self._tagger = NewsNERTagger(self._emb)
        self._mapping: dict[str, str] = config.get("natasha_mapping", {})

    def analyze(self, text: str) -> list[Span]:
        doc = self._Doc(text)
        doc.segment(self._segmenter)
        doc.tag_ner(self._tagger)
        spans: list[Span] = []
        for span in doc.spans:
            label = self._mapping.get(span.type, span.type)
            spans.append(
                Span(
                    start=span.start,
                    end=span.stop,
                    label=label,
                    text=text[span.start:span.stop],
                    score=0.85,
                    source="natasha",
                )
            )
        return spans


# ---------------------------------------------------------------------------
# Layer 4: standalone custom regex (defensive net)
# ---------------------------------------------------------------------------


_LAYER4_FALLBACK = [
    ("RU_CASE_NUMBER", r"\b\d{1,3}[А-Яа-я]?[-–]\d{1,5}/\d{4}\b"),
    (
        "RUB_AMOUNT",
        r"\b\d{1,3}(?:[\s ]\d{3})*(?:[.,]\d{1,2})?"
        r"\s?(?:руб(?:лей|\.)?|РУБ|RUB|₽)",
    ),
    (
        "RU_DATE",
        r"\b\d{1,2}\.\d{1,2}\.\d{4}\b|"
        r"\b\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|"
        r"июля|августа|сентября|октября|ноября|декабря)\s+\d{4}\b",
    ),
]


def regex_layer(text: str) -> list[Span]:
    """Run a thin regex pass independent of Presidio.

    Catches patterns that may slip through Presidio when score
    thresholds are tuned aggressively.
    """
    spans: list[Span] = []
    for label, pattern in _LAYER4_FALLBACK:
        for match in re.finditer(pattern, text):
            spans.append(
                Span(
                    start=match.start(),
                    end=match.end(),
                    label=label,
                    text=match.group(0),
                    score=0.5,
                    source="regex",
                )
            )
    return spans


# ---------------------------------------------------------------------------
# Span resolution and placeholder assignment
# ---------------------------------------------------------------------------


def _resolve_overlaps(spans: list[Span]) -> list[Span]:
    """Drop overlapping spans, preferring higher score and longer length.

    Two spans overlap if their byte ranges intersect. The kept span is
    the one with the highest score; ties are broken by length.
    """
    spans_sorted = sorted(
        spans,
        key=lambda s: (-s.score, -(s.end - s.start), s.start),
    )
    kept: list[Span] = []
    occupied: list[tuple[int, int]] = []
    for span in spans_sorted:
        overlap = False
        for (a, b) in occupied:
            if span.start < b and span.end > a:
                overlap = True
                break
        if not overlap:
            kept.append(span)
            occupied.append((span.start, span.end))
    kept.sort(key=lambda s: s.start)
    return kept


def _assign_placeholders(
    spans: list[Span],
    placeholder_template: str,
) -> tuple[list[tuple[Span, str]], dict[str, str]]:
    """Assign stable placeholders and build the reverse mapping.

    Identical text values within the same label get the same
    placeholder (e.g. "Иванов И.И." -> ``<PERSON_1>`` everywhere).
    """
    counters: dict[str, int] = {}
    text_to_ph: dict[tuple[str, str], str] = {}
    mapping: dict[str, str] = {}
    annotated: list[tuple[Span, str]] = []
    for span in spans:
        key = (span.label, span.text)
        if key in text_to_ph:
            ph = text_to_ph[key]
        else:
            counters[span.label] = counters.get(span.label, 0) + 1
            ph = placeholder_template.format(
                label=span.label,
                idx=counters[span.label],
            )
            text_to_ph[key] = ph
            mapping[ph] = span.text
        annotated.append((span, ph))
    return annotated, mapping


def _apply_replacements(text: str,
                        annotated: list[tuple[Span, str]]) -> str:
    """Apply replacements right-to-left so offsets stay valid."""
    annotated_sorted = sorted(annotated, key=lambda x: x[0].start, reverse=True)
    out = text
    for span, ph in annotated_sorted:
        out = out[:span.start] + ph + out[span.end:]
    return out


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def load_config(path: Path | None) -> dict[str, Any]:
    """Load YAML config from ``path`` and merge over defaults.

    A missing file falls back to ``DEFAULT_CONFIG``. Top-level keys
    in the user file override defaults; lists are replaced wholesale,
    not merged element-by-element.
    """
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
    if path is None:
        return cfg
    yaml = _require("yaml", "pip install pyyaml")
    with open(path, "r", encoding="utf-8") as fp:
        user = yaml.safe_load(fp) or {}
    for key, value in user.items():
        cfg[key] = value
    return cfg


def anonymize(
    text: str,
    config: dict[str, Any] | None = None,
    use_natasha: bool = True,
) -> tuple[str, dict[str, str]]:
    """Anonymize ``text`` and return ``(anonymized_text, mapping)``.

    The mapping maps placeholder -> original token. To restore the
    original text call :func:`reverse` with the same mapping.
    """
    cfg = config or DEFAULT_CONFIG

    spans: list[Span] = []
    spans.extend(PresidioLayer(cfg).analyze(text))
    if use_natasha:
        try:
            spans.extend(NatashaLayer(cfg).analyze(text))
        except Exception as exc:  # pragma: no cover - defensive
            print(f"[!] Natasha layer disabled: {exc}", file=sys.stderr)
    spans.extend(regex_layer(text))

    spans = _resolve_overlaps(spans)
    annotated, mapping = _assign_placeholders(
        spans,
        cfg.get("placeholder_template", "<{label}_{idx}>"),
    )
    out_text = _apply_replacements(text, annotated)
    return out_text, mapping


def reverse(text: str, mapping: dict[str, str]) -> str:
    """Restore originals using ``mapping`` (placeholder -> original).

    Replacements are applied longest-key-first to avoid partial
    overlaps when one placeholder is a prefix of another.
    """
    out = text
    for ph in sorted(mapping.keys(), key=len, reverse=True):
        out = out.replace(ph, mapping[ph])
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pii_anonymizer_light.py",
        description=(
            "Lightweight PII anonymizer for Russian legal texts "
            "(Presidio + Natasha + regex)."
        ),
    )
    p.add_argument("--input", required=True, type=Path,
                   help="Input text file (UTF-8)")
    p.add_argument("--output", required=True, type=Path,
                   help="Output file path")
    p.add_argument("--mapping", required=True, type=Path,
                   help="Reverse-mapping JSON file path")
    p.add_argument("--config", type=Path, default=None,
                   help="Optional YAML override of default patterns")
    p.add_argument("--reverse", action="store_true",
                   help="Reverse mode: restore originals using --mapping")
    p.add_argument("--no-natasha", action="store_true",
                   help="Disable Natasha layer (Presidio + regex only)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    text = args.input.read_text(encoding="utf-8")

    if args.reverse:
        if not args.mapping.is_file():
            print(f"[!] Mapping file not found: {args.mapping}", file=sys.stderr)
            return 2
        mapping = json.loads(args.mapping.read_text(encoding="utf-8"))
        out = reverse(text, mapping)
        args.output.write_text(out, encoding="utf-8")
        print(f"[ok] Reversed -> {args.output} "
              f"({len(mapping)} placeholders restored)")
        return 0

    cfg = load_config(args.config)
    started = time.perf_counter()
    out_text, mapping = anonymize(
        text,
        config=cfg,
        use_natasha=not args.no_natasha,
    )
    elapsed = time.perf_counter() - started

    args.output.write_text(out_text, encoding="utf-8")
    args.mapping.write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[ok] Anonymized -> {args.output}")
    print(f"[ok] Mapping    -> {args.mapping} "
          f"({len(mapping)} unique placeholders)")
    print(f"[ok] Elapsed    : {elapsed:.2f}s "
          f"for {len(text)} chars")
    return 0


if __name__ == "__main__":
    sys.exit(main())
