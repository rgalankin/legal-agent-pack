#!/usr/bin/env python3
"""add-profile.py — генератор каркаса нового профиля.

Создаёт `profiles/<NAME>/` со скелетом (PROFILE.md, statutes-registry.md,
domain-skills/) на основе `profiles/_PROFILE.template/` и заданных параметров.

Использование:

    python3 tools/add-profile.py --name arbitration --primary-code АПК
    python3 tools/add-profile.py --name tax --primary-code АПК --from-template

Exit codes:
    0 — успех
    1 — name занят
    2 — template не найден
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PACK_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
from lib.placeholders import substitute  # noqa: E402

log = logging.getLogger("add-profile")


def setup_logging(verbose: bool = False) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.setLevel(logging.DEBUG if verbose else logging.INFO)
    log.addHandler(handler)


PRIMARY_CODE_VALUES = {"ГПК", "АПК", "КАС", "УПК", "КоАП"}


def generate_id(suffix: int = 1) -> str:
    return datetime.now().strftime("%Y%m%d%H%M%S") + f"-{suffix:02d}"


PROFILE_TEMPLATE_MD = """---
id: {id}
title: "PROFILE — {{{{PROFILE}}}} (отраслевой обзор)"
type: legal-profile
status: draft
applies_to_profiles: [{name}]
tags: [legal/{name}, legal-product/profile]
source: add-profile
ai_weight: high
created: {date}
updated: {date}
primary_code: "{{{{PRIMARY_CODE}}}}"
---

# Профиль `{{{{PROFILE}}}}`

> Заполнить разделы ниже под отрасль `{{{{PROFILE}}}}` (основной кодекс: `{{{{PRIMARY_CODE}}}}`).

## 1. Ключевые порталы

- TODO: реестры дел (например, `kad.arbitr.ru` для арбитража, `mos-gorsud.ru` для общей юрисдикции)
- TODO: порталы подачи (`my.arbitr.ru` / `ej.sudrf.ru`)

## 2. Подсудность

TODO: описать иерархию судов в этой отрасли.

## 3. Особенности процесса

TODO: специфика — мировые судьи, ускоренное производство, обеспечительные меры и т.п.

## 4. Базовые статуты и Пленумы

См. `statutes-registry.md`.

## 5. Связанные скиллы

- `core/skills/` (универсальные) — все 14
- `domain-skills/` (отраслевые) — добавлять по мере наработки
"""


STATUTES_TEMPLATE_MD = """---
id: {id}
title: "Реестр норм — {{{{PROFILE}}}}"
type: legal-profile
status: draft
applies_to_profiles: [{name}]
tags: [legal/{name}, legal-product/statutes]
source: add-profile
ai_weight: high
created: {date}
updated: {date}
---

# Реестр норм права для профиля `{{{{PROFILE}}}}`

> Подтверждённые ссылки на правовые нормы. Запрещены: устаревшие, выдуманные, неверно цитируемые.

## Основной кодекс: `{{{{PRIMARY_CODE}}}}`

TODO: ключевые статьи + краткое назначение.

## Профильные федеральные законы

TODO

## Постановления Пленумов ВС РФ

TODO

## Постановления Конституционного Суда

TODO

## Запрещённые ссылки (наследие шаблонов)

TODO: вписать сюда выявленные ошибки (статьи утратившие силу, неверная нумерация и т.п.).
"""


def create_profile(
    name: str,
    primary_code: str,
    description: str,
    pack_root: Path,
    from_template: bool,
    dry_run: bool,
) -> int:
    target = pack_root / "profiles" / name
    if target.exists():
        log.error("profiles/%s уже существует.", name)
        return 1

    template_dir = pack_root / "profiles" / "_PROFILE.template"
    if from_template and not template_dir.is_dir():
        log.error("_PROFILE.template/ отсутствует.")
        return 2

    today = datetime.now().strftime("%Y-%m-%d")
    values = {
        "PROFILE": name,
        "PRIMARY_CODE": primary_code,
        "PROFILE_DESCRIPTION": description,
    }

    if dry_run:
        log.info("[dry-run] создать profiles/%s/", name)
        log.info("[dry-run]   PROFILE.md")
        log.info("[dry-run]   statutes-registry.md")
        log.info("[dry-run]   domain-skills/.gitkeep")
        return 0

    target.mkdir(parents=True)
    log.info("Создан: profiles/%s/", name)

    # 1. PROFILE.md
    profile_md_id = generate_id(1)
    profile_md = PROFILE_TEMPLATE_MD.format(id=profile_md_id, name=name, date=today)
    profile_md, _ = substitute(profile_md, values)
    profile_md_path = target / f"PROFILE__{profile_md_id}.md"
    profile_md_path.write_text(profile_md, encoding="utf-8")
    log.info("  + %s", profile_md_path.relative_to(pack_root))

    # 2. statutes-registry.md
    statutes_id = generate_id(2)
    statutes_md = STATUTES_TEMPLATE_MD.format(id=statutes_id, name=name, date=today)
    statutes_md, _ = substitute(statutes_md, values)
    statutes_md_path = target / f"statutes-registry__{statutes_id}.md"
    statutes_md_path.write_text(statutes_md, encoding="utf-8")
    log.info("  + %s", statutes_md_path.relative_to(pack_root))

    # 3. domain-skills/
    skills_dir = target / "domain-skills"
    skills_dir.mkdir()
    (skills_dir / ".gitkeep").write_text("", encoding="utf-8")
    log.info("  + %s/", skills_dir.relative_to(pack_root))

    # 4. Если from_template — скопировать остальное
    if from_template:
        for item in template_dir.rglob("*"):
            if item.name == ".gitkeep":
                continue
            rel = item.relative_to(template_dir)
            dst = target / rel
            if item.is_dir():
                dst.mkdir(parents=True, exist_ok=True)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                content = item.read_text(encoding="utf-8")
                new_content, _ = substitute(content, values)
                dst.write_text(new_content, encoding="utf-8")
                log.info("  + %s (from template)", dst.relative_to(pack_root))

    # 5. Обновить manifest.json
    manifest_path = pack_root / "manifest.json"
    if manifest_path.is_file():
        with manifest_path.open(encoding="utf-8") as fh:
            manifest = json.load(fh)
        shipped = manifest.setdefault("components", {}).setdefault("profiles", {}).setdefault("shipped", [])
        if name not in shipped:
            shipped.append(name)
            with manifest_path.open("w", encoding="utf-8") as fh:
                json.dump(manifest, fh, ensure_ascii=False, indent=2)
            log.info("manifest.json обновлён: profiles.shipped += [%s]", name)

    log.info("\nСледующие шаги:")
    log.info("  1. Заполнить %s/PROFILE__*.md", name)
    log.info("  2. Заполнить %s/statutes-registry__*.md", name)
    log.info("  3. Создать domain-skills/<skill>/SKILL.md", )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Создать новый профиль legal-agent-pack.")
    parser.add_argument("--name", required=True, help="Имя профиля (lowercase)")
    parser.add_argument("--primary-code", required=True, choices=sorted(PRIMARY_CODE_VALUES))
    parser.add_argument("--description", default="", help="Краткое описание профиля")
    parser.add_argument("--from-template", action="store_true", help="Копировать из _PROFILE.template/")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    setup_logging(args.verbose)

    if not args.name.islower() or not args.name.replace("-", "").replace("_", "").isalnum():
        log.error("--name должен быть lowercase, буквы/цифры/дефис/подчёркивание.")
        return 1

    return create_profile(
        name=args.name,
        primary_code=args.primary_code,
        description=args.description,
        pack_root=PACK_ROOT,
        from_template=args.from_template,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    sys.exit(main())
