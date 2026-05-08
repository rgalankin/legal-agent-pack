#!/usr/bin/env python3
"""validate.py — проверка целостности pack или workspace.

Режимы:
    --mode pack       — проверить сам legal-agent-pack
    --mode workspace  — проверить результат install.py

Использование:

    python3 tools/validate.py /path/to/workspace --mode workspace
    python3 tools/validate.py . --mode pack

Exit codes:
    0 — OK
    1 — errors
    2 — warnings only (при --strict)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from lib.frontmatter import parse_frontmatter  # noqa: E402
from lib.placeholders import find_remaining  # noqa: E402

PACK_ROOT = SCRIPT_DIR.parent

log = logging.getLogger("legal-pack-validate")


def setup_logging(verbose: bool = False) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.setLevel(logging.DEBUG if verbose else logging.INFO)
    log.addHandler(handler)


# ---------------------------------------------------------------------------
# Pack-level checks
# ---------------------------------------------------------------------------


def check_manifest(pack_root: Path) -> list[str]:
    """Проверить manifest.json."""
    errors: list[str] = []
    manifest_path = pack_root / "manifest.json"
    if not manifest_path.is_file():
        errors.append("manifest.json отсутствует")
        return errors
    try:
        with manifest_path.open(encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        errors.append(f"manifest.json некорректен: {exc}")
        return errors

    for key in ("name", "version", "components", "placeholders"):
        if key not in data:
            errors.append(f"manifest.json: отсутствует ключ '{key}'")
    return errors


def check_pack_structure(pack_root: Path) -> list[str]:
    """Проверить наличие ключевых файлов в pack."""
    errors: list[str] = []
    expected = [
        "manifest.json",
        "README.md",
        "LICENSE",
        "core/identity",
        "core/skills",
        "core/scripts",
        "profiles/family",
        "tools",
    ]
    for rel in expected:
        if not (pack_root / rel).exists():
            errors.append(f"Отсутствует {rel}")
    return errors


def check_templates_have_placeholders(pack_root: Path) -> list[str]:
    """Проверить что *.template.* содержат хотя бы один `{{...}}`."""
    warnings: list[str] = []
    identity_dir = pack_root / "core" / "identity"
    if not identity_dir.is_dir():
        return warnings
    for f in identity_dir.iterdir():
        if ".template" in f.name and f.is_file():
            content = f.read_text(encoding="utf-8")
            if not find_remaining(content):
                warnings.append(f"{f.name}: template без placeholders (подозрительно)")
    return warnings


def check_whitelist(pack_root: Path) -> list[str]:
    """Проверить наличие и корректность whitelist.yml."""
    errors: list[str] = []
    wpath = pack_root / "whitelist.yml"
    if not wpath.is_file():
        errors.append("whitelist.yml отсутствует в корне pack")
        return errors
    try:
        import yaml

        with wpath.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        if not isinstance(data, dict):
            errors.append("whitelist.yml должен содержать словарь")
        elif "deny_patterns" not in data and "entries" not in data:
            errors.append("whitelist.yml: ожидается ключ 'entries' или 'deny_patterns'")
    except Exception as exc:
        errors.append(f"whitelist.yml: ошибка парсинга — {exc}")
    return errors


# ---------------------------------------------------------------------------
# Workspace-level checks
# ---------------------------------------------------------------------------


def check_no_remaining_placeholders(workspace: Path) -> list[str]:
    """Проверить что в .md/.yml/.json нет оставшихся {{...}} (кроме whitelist-templates)."""
    errors: list[str] = []
    for ext in (".md", ".yml", ".yaml", ".json"):
        for f in workspace.rglob(f"*{ext}"):
            # Игнор внутри .claude/skills/ — там могут быть примеры с {{...}}
            if "/.claude/skills/" in str(f):
                continue
            try:
                content = f.read_text(encoding="utf-8")
            except OSError:
                continue
            remaining = find_remaining(content)
            if remaining:
                errors.append(f"{f.relative_to(workspace)}: незаполненные placeholders {remaining}")
    return errors


def check_yaml_frontmatter(workspace: Path) -> list[str]:
    """Проверить YAML frontmatter на ключевых .md."""
    errors: list[str] = []
    required_files = ["AGENTS.md", "CLAUDE.md", "IDENTITY.md", "SOUL.md", "USER.md", "TOOLS.md", "INDEX.md", "MEMORY.md"]
    for fname in required_files:
        f = workspace / fname
        if not f.is_file():
            errors.append(f"Отсутствует {fname}")
            continue
        content = f.read_text(encoding="utf-8")
        data, _, _ = parse_frontmatter(content)
        if data is None:
            errors.append(f"{fname}: невалидный YAML frontmatter")
            continue
        # Проверить, что плейсхолдер-флаг снят
        if data.get("placeholder") is True:
            errors.append(f"{fname}: остался placeholder: true")
    return errors


def check_config_yml(workspace: Path) -> list[str]:
    """Проверить config.yml."""
    errors: list[str] = []
    cfg_path = workspace / "config.yml"
    if not cfg_path.is_file():
        errors.append("config.yml отсутствует")
        return errors
    try:
        import yaml

        with cfg_path.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except Exception as exc:
        errors.append(f"config.yml: парсинг — {exc}")
        return errors
    if not isinstance(data, dict):
        errors.append("config.yml должен быть dict")
        return errors
    return errors


def check_scripts_syntax(workspace: Path) -> list[str]:
    """Проверить синтаксис .py в scripts/."""
    errors: list[str] = []
    scripts_dir = workspace / "scripts"
    if not scripts_dir.is_dir():
        return errors
    import py_compile

    for py in scripts_dir.glob("*.py"):
        try:
            py_compile.compile(str(py), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(f"scripts/{py.name}: syntax error — {exc.msg}")
    return errors


def check_skills_yaml(workspace: Path) -> list[str]:
    """Проверить YAML frontmatter в SKILL__*.md."""
    errors: list[str] = []
    skills_dir = workspace / ".claude" / "skills"
    if not skills_dir.is_dir():
        return errors
    for skill_md in skills_dir.rglob("SKILL*.md"):
        content = skill_md.read_text(encoding="utf-8")
        data, _, _ = parse_frontmatter(content)
        if data is None:
            errors.append(f".claude/skills/{skill_md.relative_to(skills_dir)}: невалидный YAML")
            continue
        for key in ("type", "status"):
            if key not in data:
                errors.append(f".claude/skills/{skill_md.relative_to(skills_dir)}: отсутствует {key}")
    return errors


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def report(errors: list[str], warnings: list[str], fmt: str) -> None:
    if fmt == "json":
        print(json.dumps({"errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
        return
    if errors:
        log.info("ERRORS (%d):", len(errors))
        for e in errors:
            log.info("  ! %s", e)
    if warnings:
        log.info("\nWARNINGS (%d):", len(warnings))
        for w in warnings:
            log.info("  ~ %s", w)
    if not errors and not warnings:
        log.info("OK — проблем не найдено.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Валидация legal-agent-pack или workspace.")
    parser.add_argument("path", nargs="?", default=".", type=Path, help="Путь")
    parser.add_argument("--mode", choices=["pack", "workspace"], default="workspace")
    parser.add_argument("--strict", action="store_true", help="Падать на warnings")
    parser.add_argument("--report-format", choices=["text", "json"], default="text")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    setup_logging(args.verbose)
    target = args.path.expanduser().resolve()

    errors: list[str] = []
    warnings: list[str] = []

    if args.mode == "pack":
        log.info("Validate pack: %s", target)
        errors.extend(check_manifest(target))
        errors.extend(check_pack_structure(target))
        warnings.extend(check_templates_have_placeholders(target))
        # whitelist может быть необязателен пока pack в draft
        for issue in check_whitelist(target):
            warnings.append(issue)
    else:
        log.info("Validate workspace: %s", target)
        errors.extend(check_yaml_frontmatter(target))
        errors.extend(check_no_remaining_placeholders(target))
        errors.extend(check_config_yml(target))
        errors.extend(check_scripts_syntax(target))
        errors.extend(check_skills_yaml(target))

    report(errors, warnings, args.report_format)

    if errors:
        return 1
    if warnings and args.strict:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
