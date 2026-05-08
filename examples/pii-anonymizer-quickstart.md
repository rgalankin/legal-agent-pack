<!-- pii-anonymizer-quickstart: без YAML frontmatter (GitHub convention) -->

# pii-anonymizer-light v2 - quick start

Lightweight, reversible PII anonymizer for Russian-language legal texts.

> **Architecture inspired by** Microsoft Presidio (MIT) and ELS-RD/anonymisation (Apache-2.0). Code in `core/scripts/pii_anonymizer_light.py` is original work.

## When to use

- You need to send a draft (court motion, complaint, internal note) to an LLM provider but cannot leak personal data.
- You want to anonymize attachments before forwarding them to a contractor or third-party reviewer.
- You need a deterministic, reversible mapping so the cleaned text can be restored verbatim before signing.

## Architecture (4 layers)

| Layer | Engine                      | Catches                                          |
| ----- | --------------------------- | ------------------------------------------------ |
| 1     | Presidio built-in           | email, phone, IP, credit card, IBAN, URL         |
| 2     | Presidio custom recognizers | INN, SNILS, OGRN, RU passport, driver license    |
| 3     | Natasha NER                 | persons, locations, organizations (Russian)      |
| 4     | Standalone regex            | court case numbers, RUB amounts, RU dates        |

Layers run independently; overlapping spans are resolved by score (highest wins, ties broken by length).

## Install

```bash
pip install presidio-analyzer presidio-anonymizer natasha pyyaml
```

`spaCy` with `ru_core_news_sm` is **not** required: Presidio runs in pattern-only mode and Natasha covers Russian NER.

## Anonymize

```bash
python3 core/scripts/pii_anonymizer_light.py \
    --input  /path/to/draft.txt \
    --output /path/to/draft.anon.txt \
    --mapping /path/to/draft.mapping.json
```

Output:

```text
[ok] Anonymized -> /path/to/draft.anon.txt
[ok] Mapping    -> /path/to/draft.mapping.json (17 unique placeholders)
[ok] Elapsed    : 1.84s for 4 829 chars
```

The mapping file looks like:

```json
{
  "<PERSON_1>": "Светлов А.А.",
  "<EMAIL_ADDRESS_1>": "alice@example.org",
  "<RU_INN_1>": "1234567890",
  "<RUB_AMOUNT_1>": "100 000 руб."
}
```

## Reverse (finalize before signing)

```bash
python3 core/scripts/pii_anonymizer_light.py \
    --input  /path/to/draft.cleaned-by-llm.txt \
    --output /path/to/draft.final.txt \
    --mapping /path/to/draft.mapping.json \
    --reverse
```

Reverse mode replaces every placeholder back with the original token using the mapping JSON. Replacements are applied longest-first to avoid prefix collisions.

## Custom configuration

Drop a YAML file with overrides (any subset of `score_threshold`, `presidio_entities`, `custom_recognizers`, `natasha_mapping`, `placeholder_template`):

```yaml
score_threshold: 0.5
custom_recognizers:
  - name: INTERNAL_TICKET
    regex: '\bSUP-\d{4,6}\b'
    score: 0.9
```

Pass it with `--config /path/to/custom.yml`. Top-level keys replace defaults wholesale (lists are not merged element-by-element).

## Programmatic API

```python
from pii_anonymizer_light import anonymize, reverse, load_config

cfg = load_config(None)  # defaults
text = "ИНН 1234567890 у Светлова А.А., тел. +7 916 555 1212."
anon, mapping = anonymize(text, config=cfg)
assert reverse(anon, mapping) == text
```

## Limitations

- Phone numbers in arbitrary formats may slip past Presidio - tune `score_threshold` or extend `custom_recognizers`.
- Natasha NER is statistical: rare names may be missed. Always review the output before sharing.
- The default INN regex matches any 10/12-digit run; combine with the `context: ["ИНН"]` cue or supply a checksum filter for stricter detection.
- The script does not handle DOCX/PDF directly - convert to plain text first (e.g. via `pandoc`, `pdftotext`).

## Tests

```bash
python3 -m unittest core.scripts.tests.test_pii_anonymizer_light -v
```

The test suite (9 tests) covers the four layers, reverse round-trip, custom config override, duplicate-token handling, INN/OGRN overlap, performance on a 100 KB input, and a full CLI cycle.
