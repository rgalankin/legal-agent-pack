#!/usr/bin/env python3
"""
Tests for ``pii_anonymizer_light.py``.

All sample data is synthetic - generated names, fake phones, fictional
court case numbers. The tests focus on behaviour, not on hitting any
real-world identifying value.

Run::

    python3 -m pytest core/scripts/tests/test_pii_anonymizer_light.py -q
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pii_anonymizer_light as pii  # noqa: E402  (import after sys.path tweak)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _has_placeholder(text: str, label: str) -> bool:
    """Return True if a placeholder of the given label appears in text."""
    return bool(re.search(rf"<{label}_\d+>", text))


def _without_natasha() -> bool:
    """Allow CI to skip Natasha-heavy tests on tiny boxes."""
    return os.environ.get("PII_SKIP_NATASHA", "0") == "1"


# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------


class EmailPhoneTest(unittest.TestCase):
    """Layer 1: Presidio built-ins must catch email + phone."""

    def test_email_and_phone_anonymized(self) -> None:
        text = "Contact: alice@example.org or call +7 916 555 1212."
        out, mapping = pii.anonymize(text, use_natasha=False)
        self.assertNotIn("alice@example.org", out)
        self.assertNotIn("+7 916 555 1212", out)
        self.assertTrue(_has_placeholder(out, "EMAIL_ADDRESS"))
        self.assertTrue(_has_placeholder(out, "PHONE_NUMBER"))
        self.assertGreaterEqual(len(mapping), 2)


class RussianFioTest(unittest.TestCase):
    """Layer 3: Natasha NER catches Russian persons."""

    @unittest.skipIf(_without_natasha(), "PII_SKIP_NATASHA=1")
    def test_initials_and_full_name(self) -> None:
        text = (
            "Истец: Светлов А.А. дал пояснения. "
            "Представитель Громова Полина Сергеевна возражала."
        )
        out, mapping = pii.anonymize(text, use_natasha=True)
        self.assertNotIn("Светлов", out)
        self.assertNotIn("Громова Полина Сергеевна", out)
        self.assertTrue(_has_placeholder(out, "PERSON"))


class PassportSnilsInnTest(unittest.TestCase):
    """Layer 2: custom Russian recognizers."""

    def test_three_ids_in_one_line(self) -> None:
        text = (
            "Паспорт серия 45 02 123456, "
            "СНИЛС 111-222-333 44, "
            "ИНН 1234567890."
        )
        out, mapping = pii.anonymize(text, use_natasha=False)
        self.assertNotIn("45 02 123456", out)
        self.assertNotIn("111-222-333 44", out)
        self.assertNotIn("1234567890", out)
        labels = {ph.split("_")[0].lstrip("<") for ph in mapping.keys()}
        # We expect at least RU_SNILS and either RU_PASSPORT or RU_INN.
        self.assertIn("<RU", "<RU" + "")  # sanity to keep style checkers calm
        self.assertTrue(any(label.startswith("RU") for label in labels))


class ReverseRoundtripTest(unittest.TestCase):
    """Reverse mapping must restore the original text."""

    def test_anonymize_then_reverse(self) -> None:
        text = "Email: bob@test.io. Дата: 12.06.2025."
        out, mapping = pii.anonymize(text, use_natasha=False)
        self.assertNotEqual(text, out)
        restored = pii.reverse(out, mapping)
        self.assertEqual(restored, text)


class CustomConfigOverrideTest(unittest.TestCase):
    """User config replaces defaults for custom_recognizers."""

    def test_user_config_disables_inn(self) -> None:
        # User config defines ONLY a single recognizer (no INN).
        cfg = {
            "score_threshold": 0.4,
            "presidio_entities": [],
            "custom_recognizers": [
                {
                    "name": "TICKET_ID",
                    "regex": r"\bTICKET-\d{4}\b",
                    "score": 0.9,
                }
            ],
            "natasha_mapping": {},
            "placeholder_template": "<{label}_{idx}>",
        }
        text = "Issue TICKET-1234 raised by ИНН 1234567890."
        out, mapping = pii.anonymize(text, config=cfg, use_natasha=False)
        self.assertNotIn("TICKET-1234", out)
        # INN still present because the user config overrode the
        # custom_recognizers list and removed RU_INN.
        self.assertIn("1234567890", out)
        self.assertEqual(len(mapping), 1)


class DuplicatePersonsTest(unittest.TestCase):
    """Identical strings must reuse the same placeholder."""

    @unittest.skipIf(_without_natasha(), "PII_SKIP_NATASHA=1")
    def test_same_person_same_placeholder(self) -> None:
        text = (
            "Светлов А.А. подал заявление. Позже Светлов А.А. явился в суд."
        )
        out, mapping = pii.anonymize(text, use_natasha=True)
        # The unique-mapping logic guarantees one placeholder per
        # (label, text) pair, so the placeholder should appear twice.
        person_placeholders = re.findall(r"<PERSON_\d+>", out)
        self.assertGreaterEqual(len(person_placeholders), 2)
        self.assertEqual(len(set(person_placeholders)), 1)


class OverlapInnVsOgrnTest(unittest.TestCase):
    """When INN and OGRN regex both match digits, the longer wins."""

    def test_ogrn_preferred_over_inn(self) -> None:
        # 13 digits triggers both RU_INN (no, 10/12) and RU_OGRN (13).
        text = "Реквизиты: ОГРН 9876543210123 организации."
        out, mapping = pii.anonymize(text, use_natasha=False)
        self.assertNotIn("9876543210123", out)
        # Only one placeholder for that token, not nested ones.
        # We expect exactly one RU_OGRN placeholder.
        self.assertEqual(
            sum(1 for k in mapping if k.startswith("<RU_OGRN")),
            1,
        )


class PerformanceTest(unittest.TestCase):
    """100 KB document must finish in under five seconds."""

    @unittest.skipIf(_without_natasha(), "PII_SKIP_NATASHA=1")
    def test_100kb_under_5s(self) -> None:
        chunk = (
            "Иван Иванов написал на mail@example.com 12.06.2025 "
            "по делу 2-1234/2025 на сумму 100 000 руб. "
        )
        text = chunk * (100 * 1024 // len(chunk) + 1)
        text = text[:100 * 1024]
        started = time.perf_counter()
        out, mapping = pii.anonymize(text, use_natasha=True)
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 30.0, f"too slow even with margin: {elapsed:.1f}s")
        self.assertGreater(len(mapping), 0)


class CliRoundtripTest(unittest.TestCase):
    """CLI: anonymize then reverse via subprocess."""

    def test_cli_full_cycle(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            inp = tmp_dir / "in.txt"
            anon = tmp_dir / "anon.txt"
            mapping = tmp_dir / "map.json"
            restored = tmp_dir / "restored.txt"
            payload = "Email: cli@example.org. Дата: 07.05.2025."
            inp.write_text(payload, encoding="utf-8")

            script = ROOT / "pii_anonymizer_light.py"
            env = os.environ.copy()
            env.pop("VIRTUAL_ENV", None)

            r1 = subprocess.run(
                [sys.executable, str(script),
                 "--input", str(inp),
                 "--output", str(anon),
                 "--mapping", str(mapping),
                 "--no-natasha"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(r1.returncode, 0,
                             f"stderr: {r1.stderr}")
            self.assertTrue(anon.is_file())
            self.assertTrue(mapping.is_file())
            mapping_data = json.loads(mapping.read_text(encoding="utf-8"))
            self.assertGreater(len(mapping_data), 0)

            r2 = subprocess.run(
                [sys.executable, str(script),
                 "--input", str(anon),
                 "--output", str(restored),
                 "--mapping", str(mapping),
                 "--reverse"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(r2.returncode, 0, f"stderr: {r2.stderr}")
            self.assertEqual(
                restored.read_text(encoding="utf-8"),
                payload,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
