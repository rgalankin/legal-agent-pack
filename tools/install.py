#!/usr/bin/env python3
"""install.py — интерактивный bootstrap legal-agent-pack.

Разворачивает workspace юриста на основе manifest.json + profiles/<NAME>/.
Детерминированный (без AI). Поддерживает интерактивный (--interactive) и
non-interactive (--config) режимы.

Использование:

    python3 tools/install.py --profile family --output-dir ~/legal-workspace
    python3 tools/install.py --profile family --output-dir /tmp/test --config tools/test-config.yml
    python3 tools/install.py --dry-run

Exit codes:
    0  - успех
    1  - ошибка manifest / структуры pack
    2  - отсутствует обязательный placeholder / валидация не прошла
    3  - конфликт (output-dir не пуст без --force)
    4  - confidentiality-sweep failed после установки

Зависимости: PyYAML.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

try:
    import yaml
except ImportError:
    print("ОШИБКА: PyYAML не установлен. Запустите: pip3 install pyyaml")
    sys.exit(1)

# Локальные импорты
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from lib.placeholders import (  # noqa: E402
    derive_defaults,
    find_remaining,
    substitute,
    validate_placeholder,
)

PACK_ROOT = SCRIPT_DIR.parent

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

log = logging.getLogger("legal-pack-install")


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.setLevel(level)
    log.addHandler(handler)


# ---------------------------------------------------------------------------
# Manifest loading
# ---------------------------------------------------------------------------


def load_manifest(pack_root: Path) -> dict[str, Any]:
    """Прочитать и валидировать manifest.json."""
    manifest_path = pack_root / "manifest.json"
    if not manifest_path.is_file():
        log.error("Не найден manifest.json: %s", manifest_path)
        sys.exit(1)

    try:
        with manifest_path.open(encoding="utf-8") as fh:
            manifest = json.load(fh)
    except json.JSONDecodeError as exc:
        log.error("manifest.json некорректен: %s", exc)
        sys.exit(1)

    if manifest.get("version_status") == "deprecated":
        log.error("Этот pack помечен как deprecated. Установка отклонена.")
        sys.exit(1)

    required_keys = ("name", "version", "components", "placeholders")
    for key in required_keys:
        if key not in manifest:
            log.error("manifest.json не содержит обязательный ключ '%s'", key)
            sys.exit(1)

    return manifest


def resolve_identity_file(pack_root: Path, declared_name: str) -> Path | None:
    """Найти реальный файл по объявленному в manifest имени.

    Поддерживает оба варианта:
    - точное совпадение: HEARTBEAT.md, config.template.yml
    - имя без timestamp: AGENTS.template.md → AGENTS.template__YYYYMMDDhhmmss-NN.md
    """
    identity_dir = pack_root / "core" / "identity"
    direct = identity_dir / declared_name
    if direct.is_file():
        return direct

    # Попытка матчинга по prefix __<timestamp>
    if ".template" in declared_name:
        # AGENTS.template.md → ищем AGENTS.template__*.md
        prefix, _, ext_part = declared_name.partition(".template")
        ext = ext_part if ext_part.startswith(".") else ".md"
        if ext_part.startswith("."):
            ext = ext_part
        for f in identity_dir.iterdir():
            if not f.is_file():
                continue
            if f.name.startswith(f"{prefix}.template__") and f.suffix == ext:
                return f
    return None


def validate_pack_structure(pack_root: Path, manifest: dict[str, Any]) -> list[str]:
    """Проверить, что все объявленные в манифесте файлы существуют.

    Returns: список проблем (пустой если ОК).
    """
    issues: list[str] = []

    identity_files = (
        manifest.get("components", {}).get("core", {}).get("identity", {}).get("files", [])
    )
    for fname in identity_files:
        if resolve_identity_file(pack_root, fname) is None:
            issues.append(f"core/identity/{fname} отсутствует (или его *__timestamp вариант)")

    return issues


# ---------------------------------------------------------------------------
# Placeholder collection
# ---------------------------------------------------------------------------


def prompt_value(name: str, required: bool, default: Optional[str] = None) -> str:
    """Запросить значение у пользователя."""
    suffix = ""
    if default:
        suffix = f" [{default}]"
    elif not required:
        suffix = " [optional]"
    while True:
        try:
            raw = input(f"  {name}{suffix}: ").strip()
        except EOFError:
            raw = ""
        value = raw or (default or "")
        if not value and required:
            print(f"    {name} обязателен. Повторите.")
            continue
        ok, err = validate_placeholder(name, value) if value else (True, "")
        if not ok:
            print(f"    {err}")
            continue
        return value


def collect_placeholders(
    manifest: dict[str, Any],
    interactive: bool,
    config_file: Optional[Path],
    profile: Optional[str],
) -> dict[str, str]:
    """Собрать значения placeholders из --config или интерактивно."""
    required = manifest["placeholders"].get("required", [])
    optional = manifest["placeholders"].get("optional", [])

    values: dict[str, str] = {}

    # Загрузка из config-файла
    if config_file:
        if not config_file.is_file():
            log.error("Config-файл не найден: %s", config_file)
            sys.exit(2)
        with config_file.open(encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh) or {}
        if not isinstance(cfg, dict):
            log.error("Config-файл должен содержать словарь.")
            sys.exit(2)
        # Привести ключи к UPPER
        values.update({str(k).upper(): str(v) for k, v in cfg.items() if v is not None})

    # Подставить --profile если указан
    if profile and "PROFILE" not in values:
        values["PROFILE"] = profile

    # Применить derived defaults (PROFILE → PRIMARY_CODE и т.п.)
    values = derive_defaults(values)

    if interactive:
        log.info("\n=== Заполнение обязательных placeholders ===")
        for name in required:
            if values.get(name):
                # Дать возможность подтвердить/изменить
                continue
            values[name] = prompt_value(name, required=True)
        # После заполнения PROFILE — пересобрать defaults
        values = derive_defaults(values)
        log.info("\n=== Опциональные placeholders (Enter — пропустить) ===")
        for name in optional:
            if values.get(name):
                continue
            values[name] = prompt_value(name, required=False)

    # Дозаполнить базовые derived
    if "CREATED_DATE" not in values:
        values["CREATED_DATE"] = datetime.now().strftime("%Y-%m-%d")

    # Финальная валидация required
    missing = []
    for name in required:
        if not values.get(name):
            missing.append(name)
            continue
        ok, err = validate_placeholder(name, values[name])
        if not ok:
            log.error("Невалидное значение %s: %s", name, err)
            sys.exit(2)

    if missing:
        log.error("Отсутствуют обязательные placeholders: %s", ", ".join(missing))
        log.error("Используйте --interactive или --config с заполненными значениями.")
        sys.exit(2)

    return values


# ---------------------------------------------------------------------------
# Workspace creation
# ---------------------------------------------------------------------------


def ensure_output_dir(output_dir: Path, force: bool, dry_run: bool) -> None:
    """Подготовить output-директорию."""
    if output_dir.exists():
        non_empty = any(output_dir.iterdir())
        if non_empty and not force:
            log.error(
                "Целевая директория %s не пуста. Используйте --force для перезаписи.",
                output_dir,
            )
            sys.exit(3)
        if force and non_empty and not dry_run:
            log.warning("Очистка существующей директории %s (--force)", output_dir)
            shutil.rmtree(output_dir)
            output_dir.mkdir(parents=True)
    else:
        if not dry_run:
            output_dir.mkdir(parents=True, exist_ok=True)


def install_identity(
    pack_root: Path,
    output_dir: Path,
    manifest: dict[str, Any],
    values: dict[str, str],
    dry_run: bool,
) -> tuple[int, list[str]]:
    """Скопировать identity templates с подстановкой placeholders."""
    files = manifest["components"]["core"]["identity"]["files"]
    total_replacements = 0
    all_missing: list[str] = []

    for fname in files:
        src = resolve_identity_file(pack_root, fname)
        if src is None:
            log.warning("Skip (не найден): %s", fname)
            continue
        # Имя в workspace: убираем .template и __<id>-NN
        target_name = strip_template_suffix(src.name)
        dst = output_dir / target_name

        log.debug("identity: %s → %s", fname, target_name)
        if dry_run:
            log.info("  [dry-run] установить %s", target_name)
            continue

        content = src.read_text(encoding="utf-8")
        new_content, missing = substitute(content, values)
        if missing:
            all_missing.extend(missing)
        # Снять флаг placeholder в frontmatter (косметика)
        new_content = _flip_placeholder_flag(new_content)
        dst.write_text(new_content, encoding="utf-8")
        total_replacements += content.count("{{") - len(missing) * 2

    return total_replacements, sorted(set(all_missing))


def strip_template_suffix(filename: str) -> str:
    """`AGENTS.template__20260501203001-01.md` → `AGENTS.md`."""
    # 1. Убрать `.template` если есть
    if ".template" in filename:
        # AGENTS.template__20260501203001-01.md → AGENTS.md
        # config.template.yml → config.yml
        prefix, _, rest = filename.partition(".template")
        ext = ""
        if rest.startswith("."):
            # config.template.yml → rest = ".yml"
            ext = rest
        elif rest.startswith("__"):
            # AGENTS.template__...-01.md → ext = ".md"
            dot = rest.rfind(".")
            if dot != -1:
                ext = rest[dot:]
        return prefix + ext
    # Файл 1:1 (HEARTBEAT.md) — оставляем как есть
    return filename


def _flip_placeholder_flag(content: str) -> str:
    """Поменять `placeholder: true` → `placeholder: false`, status → active."""
    out = content.replace("placeholder: true", "placeholder: false")
    out = out.replace("status: draft", "status: active")
    return out


def install_skills(
    pack_root: Path, output_dir: Path, dry_run: bool
) -> int:
    """Скопировать core/skills/ → output_dir/.claude/skills/."""
    src = pack_root / "core" / "skills"
    if not src.is_dir():
        log.warning("core/skills/ не найдена, пропускаю.")
        return 0
    dst = output_dir / ".claude" / "skills"
    return _copy_tree(src, dst, dry_run, label="skills")


def install_scripts(
    pack_root: Path, output_dir: Path, dry_run: bool
) -> int:
    """Скопировать core/scripts/ → output_dir/scripts/."""
    src = pack_root / "core" / "scripts"
    if not src.is_dir():
        log.warning("core/scripts/ не найдена, пропускаю.")
        return 0
    dst = output_dir / "scripts"
    count = _copy_tree(src, dst, dry_run, label="scripts")
    # chmod +x на .py
    if not dry_run and dst.is_dir():
        for py_file in dst.glob("*.py"):
            try:
                py_file.chmod(0o755)
            except OSError:
                pass
    return count


def install_profile(
    pack_root: Path,
    output_dir: Path,
    profile: str,
    values: dict[str, str],
    dry_run: bool,
) -> int:
    """Скопировать profiles/<profile>/ с подстановкой placeholders."""
    src = pack_root / "profiles" / profile
    if not src.is_dir():
        log.warning("profiles/%s/ не найден, пропускаю.", profile)
        return 0
    dst = output_dir / "profile"
    return _copy_tree_with_substitution(src, dst, values, dry_run, label=f"profile/{profile}")


def _copy_tree(src: Path, dst: Path, dry_run: bool, label: str) -> int:
    """Простое копирование дерева."""
    count = 0
    for item in src.rglob("*"):
        if item.name == ".gitkeep":
            continue
        rel = item.relative_to(src)
        target = dst / rel
        if item.is_dir():
            if not dry_run:
                target.mkdir(parents=True, exist_ok=True)
        else:
            if dry_run:
                log.info("  [dry-run] %s: %s", label, rel)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)
            count += 1
    return count


def _copy_tree_with_substitution(
    src: Path, dst: Path, values: dict[str, str], dry_run: bool, label: str
) -> int:
    """Копирование с подстановкой placeholders в text-файлах."""
    text_exts = {".md", ".yml", ".yaml", ".txt", ".py", ".json"}
    count = 0
    for item in src.rglob("*"):
        if item.name == ".gitkeep":
            continue
        rel = item.relative_to(src)
        target_name = strip_template_suffix(item.name)
        target = dst / rel.parent / target_name
        if item.is_dir():
            if not dry_run:
                target.mkdir(parents=True, exist_ok=True)
            continue
        if dry_run:
            log.info("  [dry-run] %s: %s", label, rel)
            count += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if item.suffix in text_exts:
            content = item.read_text(encoding="utf-8")
            new_content, _ = substitute(content, values)
            new_content = _flip_placeholder_flag(new_content)
            target.write_text(new_content, encoding="utf-8")
        else:
            shutil.copy2(item, target)
        count += 1
    return count


def create_runtime_files(output_dir: Path, dry_run: bool) -> None:
    """Создать tasks.json и MEMORY.md если их нет."""
    tasks = output_dir / "tasks.json"
    if not tasks.exists():
        if dry_run:
            log.info("  [dry-run] создать tasks.json")
        else:
            tasks.write_text(json.dumps({"tasks": []}, indent=2, ensure_ascii=False), encoding="utf-8")

    # MEMORY.md уже создан из шаблона (MEMORY.template__...md → MEMORY.md), не трогаем.


# ---------------------------------------------------------------------------
# Post-install validation
# ---------------------------------------------------------------------------


def run_post_validate(output_dir: Path) -> bool:
    """Запустить validate.py на output-dir."""
    validate_script = SCRIPT_DIR / "validate.py"
    if not validate_script.is_file():
        log.warning("validate.py не найден, пропускаю post-install проверку.")
        return True
    cmd = [sys.executable, str(validate_script), str(output_dir), "--mode", "workspace"]
    log.info("Запуск: %s", " ".join(cmd))
    res = subprocess.run(cmd, check=False)
    return res.returncode == 0


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(
        description="legal-agent-pack: установка workspace юриста.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--profile", default="family", help="Имя профиля (default: family)")
    parser.add_argument("--output-dir", required=True, type=Path, help="Куда развернуть workspace")
    parser.add_argument("--config", type=Path, help="YAML с заполненными placeholders (non-interactive)")
    parser.add_argument("--interactive", action="store_true", help="Интерактивный режим (вопросы)")
    parser.add_argument("--dry-run", action="store_true", help="Показать план без записи")
    parser.add_argument("--force", action="store_true", help="Перезаписать output-dir, если не пуст")
    parser.add_argument("--no-validate", action="store_true", help="Не запускать validate.py после установки")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    setup_logging(args.verbose)

    pack_root = PACK_ROOT
    log.info("Pack root: %s", pack_root)

    manifest = load_manifest(pack_root)
    issues = validate_pack_structure(pack_root, manifest)
    if issues:
        log.error("Pack невалиден:")
        for issue in issues:
            log.error("  - %s", issue)
        return 1

    log.info("Manifest: %s v%s", manifest["name"], manifest["version"])

    output_dir = args.output_dir.expanduser().resolve()
    ensure_output_dir(output_dir, args.force, args.dry_run)

    # Сбор placeholders
    if not args.interactive and not args.config:
        log.error("Укажите --interactive или --config <path.yml>.")
        return 2

    values = collect_placeholders(manifest, args.interactive, args.config, args.profile)
    log.info("Собрано placeholders: %d", len(values))

    # Установка
    log.info("\n--- Установка identity ---")
    n_replacements, missing = install_identity(pack_root, output_dir, manifest, values, args.dry_run)
    if missing:
        log.warning("Незаполненные placeholders в identity: %s", missing)

    log.info("\n--- Установка skills ---")
    n_skills = install_skills(pack_root, output_dir, args.dry_run)

    log.info("\n--- Установка scripts ---")
    n_scripts = install_scripts(pack_root, output_dir, args.dry_run)

    log.info("\n--- Установка profile=%s ---", args.profile)
    n_profile = install_profile(pack_root, output_dir, args.profile, values, args.dry_run)

    log.info("\n--- Runtime файлы ---")
    create_runtime_files(output_dir, args.dry_run)

    log.info("\n=== SUMMARY ===")
    log.info("Workspace: %s", output_dir)
    log.info("Identity templates: ~%d замен", n_replacements)
    log.info("Skills files: %d", n_skills)
    log.info("Scripts: %d", n_scripts)
    log.info("Profile files: %d", n_profile)

    if args.dry_run:
        log.info("DRY RUN — изменений не записано.")
        return 0

    # Post-install validate
    if not args.no_validate:
        log.info("\n--- Post-install validation ---")
        if not run_post_validate(output_dir):
            log.error("validate.py упал — workspace требует ручной проверки.")
            return 4

    log.info("\nГотово. Workspace развернут в: %s", output_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
