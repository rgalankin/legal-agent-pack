#!/usr/bin/env python3
"""confidentiality-sweep.py — СТРОГИЙ блокер на утечки персональных данных.

Сканирует .md/.yml/.py/.json в pack или workspace по 6 категориям regex
(ФИО кириллицей, email, телефон РФ, ИНН, СНИЛС, номер дела, кадастровый, адреса)
с учётом whitelist.yml в корне pack.

CEO-decision (2026-05-01): exit 1 при ЛЮБОМ срабатывании, --strict default true.

Использование:

    python3 tools/confidentiality-sweep.py
    python3 tools/confidentiality-sweep.py --target /tmp/test-workspace
    python3 tools/confidentiality-sweep.py --whitelist whitelist.yml --report report.json

Exit codes:
    0 — clean (0 findings)
    1 — findings (strict default)
    2 — whitelist invalid / load failed
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    print("ОШИБКА: PyYAML не установлен. pip3 install pyyaml")
    sys.exit(2)

SCRIPT_DIR = Path(__file__).resolve().parent
PACK_ROOT = SCRIPT_DIR.parent

log = logging.getLogger("confidentiality-sweep")


def setup_logging(verbose: bool = False) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.setLevel(logging.DEBUG if verbose else logging.INFO)
    log.addHandler(handler)


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------


@dataclass
class Pattern:
    name: str
    regex: re.Pattern[str]
    severity: str  # "high" | "medium" | "low"
    description: str


PATTERNS: list[Pattern] = [
    Pattern(
        name="email",
        regex=re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
        severity="high",
        description="Email-адреса",
    ),
    Pattern(
        name="phone_ru",
        regex=re.compile(r"(?:\+7|\b8)\s?\(?\d{3}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b"),
        severity="high",
        description="Российские телефоны (+7 / 8)",
    ),
    Pattern(
        name="inn",
        regex=re.compile(r"\b(\d{10}|\d{12})\b"),
        severity="medium",
        description="ИНН (10 или 12 цифр)",
    ),
    Pattern(
        name="snils",
        regex=re.compile(r"\b\d{3}-\d{3}-\d{3}\s\d{2}\b"),
        severity="high",
        description="СНИЛС",
    ),
    Pattern(
        name="case_number",
        regex=re.compile(r"\b\d{1,5}[-/]\d{1,5}/(?:19|20)\d{2}\b"),
        severity="medium",
        description="Номер дела NN-NN/YYYY",
    ),
    Pattern(
        name="cadastral",
        regex=re.compile(r"\b\d{2}:\d{2}:\d{6,7}:\d+\b"),
        severity="high",
        description="Кадастровый номер",
    ),
    Pattern(
        name="cyrillic_fio",
        regex=re.compile(r"\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?\b"),
        severity="medium",
        description="Кириллические тройки (вероятное ФИО)",
    ),
    Pattern(
        name="street_address",
        regex=re.compile(
            r"\b(?:ул(?:ица|\.)|пр(?:оспект|-кт|\.)|пер(?:еулок|\.)|б-р|бульвар|шоссе)\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?,?\s*д(?:ом|\.)?\s*\d+",
            re.IGNORECASE,
        ),
        severity="medium",
        description="Конкретный адрес (улица + дом)",
    ),
]


@dataclass
class Finding:
    file: str
    line: int
    pattern: str
    severity: str
    matched: str
    context: str = ""


@dataclass
class Whitelist:
    domains: set[str] = field(default_factory=set)
    names: set[str] = field(default_factory=set)
    placeholders: set[str] = field(default_factory=set)
    emails: set[str] = field(default_factory=set)
    documentation_examples: list[re.Pattern[str]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Whitelist loading
# ---------------------------------------------------------------------------


def load_whitelist(path: Path) -> Whitelist:
    """Загрузить whitelist.yml. Если нет — вернуть пустой (НО предупредить)."""
    wl = Whitelist()
    if not path.is_file():
        log.warning("whitelist.yml не найден: %s — sweep будет очень строгим", path)
        return wl
    try:
        with path.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
    except yaml.YAMLError as exc:
        log.error("whitelist.yml некорректен: %s", exc)
        sys.exit(2)
    if not isinstance(data, dict):
        log.error("whitelist.yml должен быть dict")
        sys.exit(2)

    wl.domains = set(data.get("allowed_domains", []) or [])
    wl.names = set(data.get("allowed_names", []) or [])
    wl.placeholders = set(data.get("allowed_placeholders", []) or [])
    wl.emails = set(data.get("allowed_emails", []) or [])
    for pat in data.get("documentation_examples", []) or []:
        try:
            wl.documentation_examples.append(re.compile(pat))
        except re.error as exc:
            log.warning("Bad documentation_examples regex '%s': %s", pat, exc)
    return wl


# ---------------------------------------------------------------------------
# Whitelisting logic
# ---------------------------------------------------------------------------


def is_whitelisted(finding_text: str, pattern_name: str, whitelist: Whitelist, surrounding_line: str) -> bool:
    """Проверить, входит ли finding в whitelist."""
    # 1. Точное совпадение в whitelist
    if pattern_name == "email":
        for domain in whitelist.domains:
            if finding_text.lower().endswith("@" + domain.lower()):
                return True
        if finding_text.lower() in {e.lower() for e in whitelist.emails}:
            return True
    if pattern_name == "cyrillic_fio":
        if finding_text in whitelist.names:
            return True
    # 2. Окружающая строка содержит маркер «пример», «например»
    for pat in whitelist.documentation_examples:
        if pat.search(surrounding_line):
            return True
    # 3. Внутри `{{...}}` placeholder
    if "{{" in surrounding_line and "}}" in surrounding_line:
        for ph in whitelist.placeholders:
            if "{{" + ph + "}}" in surrounding_line and finding_text in surrounding_line:
                # Если найденный текст НЕ совпадает с placeholder, пропускаем
                # но не ослабляем — оставляем общее правило для пары
                return True
    # 4. Домены — для email/url
    return False


# ---------------------------------------------------------------------------
# File scanning
# ---------------------------------------------------------------------------


DEFAULT_EXTS = {".md", ".yml", ".yaml", ".json", ".py", ".txt"}
DEFAULT_EXCLUDES = {".git", ".venv", "node_modules", "_archive", "__pycache__"}

# Файлы для разработчиков pack, НЕ попадающие в workspace получателя.
# Они описывают правила/примеры utечек как «чего нельзя» и сами их содержат.
DEFAULT_FILE_EXCLUDES = {
    "_README",  # core/identity/_README, core/skills/_README, и т.п.
    "ROADMAP",  # внутренний для команды pack
    "SDD",  # ради безопасности — только если найдётся в pack
}


def iter_files(target: Path, includes: list[str], excludes: list[str], scan_dev_docs: bool) -> list[Path]:
    """Найти файлы для сканирования.

    `scan_dev_docs=False` (default) пропускает _README/ROADMAP/SDD внутри pack
    (документы для разработчиков pack, содержат «чего нельзя» как пример).
    """
    files: list[Path] = []
    for f in target.rglob("*"):
        if not f.is_file():
            continue
        # Исключения по частям пути
        if any(part in DEFAULT_EXCLUDES for part in f.parts):
            continue
        if any(ex in str(f) for ex in excludes):
            continue
        if f.suffix not in DEFAULT_EXTS:
            continue
        # whitelist.yml сам себя не сканируем
        if f.name == "whitelist.yml":
            continue
        # Файлы для разработчиков pack
        if not scan_dev_docs:
            stem = f.stem
            # стандартный формат _README__YYYYMMDD-NN
            base = stem.split("__", 1)[0]
            if base in DEFAULT_FILE_EXCLUDES:
                continue
        files.append(f)
    return files


def scan_file(file: Path, whitelist: Whitelist, root: Path) -> list[Finding]:
    """Сканировать файл по всем паттернам."""
    findings: list[Finding] = []
    try:
        text = file.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return findings

    lines = text.splitlines()
    rel = str(file.relative_to(root)) if file.is_relative_to(root) else str(file)

    for line_no, line in enumerate(lines, start=1):
        for pattern in PATTERNS:
            for m in pattern.regex.finditer(line):
                matched = m.group(0)
                if is_whitelisted(matched, pattern.name, whitelist, line):
                    continue
                # Дополнительные эвристики:
                # - cyrillic_fio: пропустить устойчивые юридические/гос. конструкции
                if pattern.name == "cyrillic_fio":
                    lower = line.lower()
                    if any(kw in lower for kw in (
                        "пленум", "постановлени", "конституционн", "верховн",
                        "пример:", "например", "пушкин",
                    )):
                        continue
                    # Конструкции с «Российской Федерации» / «Совета Федерации» / «Государственной Думы»
                    institutional = (
                        "российской федерации", "российская федерация",
                        "совета федерации", "совет федерации",
                        "государственной думы", "государственная дума",
                        "верховного суда", "конституционного суда",
                        "уголовного кодекса", "уголовный кодекс",
                        "гражданского кодекса", "гражданский кодекс",
                        "семейного кодекса", "семейный кодекс",
                        "арбитражного суда", "арбитражный суд",
                        "почта россии", "почтой россии", "почты россии",
                        "генеральной прокуратуры", "генеральная прокуратура",
                        "приказ минздрава", "приказ минюста", "приказ генпрокуратуры",
                        "управление росреестра", "федеральная служба",
                        "кодекса российской",
                    )
                    if any(inst in lower for inst in institutional):
                        continue
                    # Слова с заглавной буквы, не являющиеся ФИО (стоп-список первых слов)
                    first_word = matched.split()[0].lower()
                    stop_first_words = {
                        "если", "как", "каков", "какой", "какая", "какие",
                        "что", "когда", "где", "почему", "зачем", "сколько",
                        "без", "после", "перед", "при", "для", "согласно",
                        "лог", "готовность", "приказ", "постановление",
                        "кодекс", "пленум", "регламент", "глава", "часть",
                        "раздел", "пункт", "статья",
                    }
                    if first_word in stop_first_words:
                        continue
                # - inn: пропустить если внутри номера телефона/даты
                if pattern.name == "inn":
                    if matched.startswith("2026") or matched.startswith("2025"):
                        continue
                    # ID-токены (timestamp) в frontmatter и naming
                    if "id:" in line.lower() or "__" in line or "id=" in line.lower():
                        continue
                findings.append(
                    Finding(
                        file=rel,
                        line=line_no,
                        pattern=pattern.name,
                        severity=pattern.severity,
                        matched=matched,
                        context=line.strip()[:120],
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def report_findings(findings: list[Finding], fmt: str, report_path: Path | None) -> None:
    """Вывести и/или сохранить отчёт."""
    if fmt == "json" or report_path:
        payload: dict[str, Any] = {
            "total": len(findings),
            "by_severity": {
                "high": sum(1 for f in findings if f.severity == "high"),
                "medium": sum(1 for f in findings if f.severity == "medium"),
                "low": sum(1 for f in findings if f.severity == "low"),
            },
            "findings": [asdict(f) for f in findings],
        }
        s = json.dumps(payload, ensure_ascii=False, indent=2)
        if fmt == "json":
            print(s)
        if report_path:
            report_path.write_text(s, encoding="utf-8")
            log.info("Отчёт сохранён: %s", report_path)
        return

    if not findings:
        log.info("0 findings — pack чист.")
        return

    log.info("FINDINGS (%d):", len(findings))
    by_sev: dict[str, list[Finding]] = {"high": [], "medium": [], "low": []}
    for f in findings:
        by_sev[f.severity].append(f)
    for sev in ("high", "medium", "low"):
        if not by_sev[sev]:
            continue
        log.info("\n  [%s] (%d):", sev.upper(), len(by_sev[sev]))
        for f in by_sev[sev]:
            log.info("    %s:%d — %s — %r", f.file, f.line, f.pattern, f.matched)
            log.info("      ctx: %s", f.context)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Confidentiality sweep — поиск утечек ПД.")
    parser.add_argument("--target", type=Path, default=PACK_ROOT, help="Что сканировать")
    parser.add_argument("--whitelist", type=Path, help="Путь к whitelist.yml")
    parser.add_argument("--report", type=Path, help="Путь для JSON-отчёта")
    parser.add_argument("--report-format", choices=["text", "json"], default="text")
    parser.add_argument("--strict", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--include", action="append", default=[], help="Доп. glob")
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument(
        "--scan-dev-docs", action="store_true",
        help="Сканировать _README/ROADMAP/SDD (по умолчанию они исключены)",
    )
    args = parser.parse_args()

    setup_logging(args.verbose)
    target = args.target.expanduser().resolve()
    if not target.exists():
        log.error("Target не существует: %s", target)
        return 2

    wl_path = args.whitelist or (PACK_ROOT / "whitelist.yml")
    whitelist = load_whitelist(wl_path)
    log.info(
        "Whitelist: domains=%d names=%d placeholders=%d emails=%d examples=%d",
        len(whitelist.domains), len(whitelist.names),
        len(whitelist.placeholders), len(whitelist.emails),
        len(whitelist.documentation_examples),
    )

    files = iter_files(target, args.include, args.exclude, args.scan_dev_docs)
    log.info("Сканирую %d файлов в %s", len(files), target)

    all_findings: list[Finding] = []
    for f in files:
        all_findings.extend(scan_file(f, whitelist, target))

    report_findings(all_findings, args.report_format, args.report)

    if all_findings and args.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
