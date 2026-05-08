#!/usr/bin/env python3
"""
Точечный патч DOCX-файла с сохранением исходного форматирования.

Принципы:
1. **СОХРАНИТЬ исходное форматирование** — НЕ перегенерировать DOCX с нуля.
   Используем `python-docx` для in-place правок: ищем параграф по тексту,
   заменяем содержимое run, не трогая стили/шрифты/выравнивание.
2. **АРХИВИРОВАТЬ старую версию** перед патчем — `_архив_версий/<имя>_v<N>.docx`.
3. **Создать новую версию** — `<имя>_v<N+1>.docx` рядом с исходником.
4. Никогда не перезаписывать существующий файл — всегда инкремент версии.

Использование:
  python3 patch_docx_inplace.py <input.docx> <patches.yml>

Формат YAML с патчами:
---
output_version: "1.3"  # необязательно: явно указать версию
patches:
  - find: "точный текст для поиска"
    replace: "новый текст"
  - find_regex: "регулярка"  # альтернатива find
    replace: "новый текст"
  - find: "название документа УВЕДОМЛЕНИЕ"
    replace: "название документа ОБРАЩЕНИЕ"
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "pyyaml", "--quiet"], check=True)
    import yaml

try:
    from docx import Document
except ImportError:
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "python-docx", "--quiet"], check=True)
    from docx import Document


VERSION_RE = re.compile(r"_v(\d+)\.(\d+)\.docx$", re.IGNORECASE)


def parse_version(filename: str) -> tuple[int, int] | None:
    m = VERSION_RE.search(filename)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


def make_version_name(input_path: Path, target_version: str) -> Path:
    """Заменить версию в имени файла или добавить её."""
    base = input_path.stem
    new_base = re.sub(r"_v\d+\.\d+$", f"_v{target_version}", base)
    if new_base == base:
        new_base = f"{base}_v{target_version}"
    return input_path.parent / f"{new_base}.docx"


def increment_version(input_path: Path) -> str:
    parsed = parse_version(input_path.name)
    if parsed is None:
        return "1.1"
    major, minor = parsed
    return f"{major}.{minor + 1}"


def archive_old_versions(folder: Path, base_name_pattern: str) -> list[Path]:
    """Перемещает все DOCX, соответствующие шаблону, в _архив_версий/.
    Не трогает файлы которые уже в _архив_версий.
    """
    archive_dir = folder / "_архив_версий"
    archive_dir.mkdir(exist_ok=True)

    moved = []
    for f in folder.glob(f"{base_name_pattern}*.docx"):
        if "_архив_версий" in f.parts:
            continue
        target = archive_dir / f.name
        # Если такой уже есть в архиве — добавить timestamp
        if target.exists():
            from datetime import datetime
            ts = datetime.now().strftime("%Y%m%d%H%M%S")
            target = archive_dir / f"{f.stem}__archived_{ts}{f.suffix}"
        shutil.move(str(f), str(target))
        moved.append(target)
    return moved


def apply_patches_to_paragraph(p, patches: list[dict]) -> int:
    """Применяет патчи к одному параграфу. Возвращает число применённых замен."""
    count = 0
    for patch in patches:
        find = patch.get("find")
        find_regex = patch.get("find_regex")
        replace = patch["replace"]

        # Собираем полный текст параграфа из run'ов
        full_text = "".join(r.text for r in p.runs)

        if find and find in full_text:
            new_text = full_text.replace(find, replace)
            # Записываем в первый run, остальные очищаем
            if p.runs:
                p.runs[0].text = new_text
                for r in p.runs[1:]:
                    r.text = ""
            count += 1
        elif find_regex and re.search(find_regex, full_text):
            new_text = re.sub(find_regex, replace, full_text)
            if p.runs:
                p.runs[0].text = new_text
                for r in p.runs[1:]:
                    r.text = ""
            count += 1

    return count


def patch_docx(input_path: Path, patches: list[dict],
               output_version: str | None = None) -> Path:
    """Применяет патчи и сохраняет как новую версию."""
    # 1. Определить целевую версию
    target_version = output_version or increment_version(input_path)
    output_path = make_version_name(input_path, target_version)

    # 2. Открыть исходник, применить патчи
    doc = Document(str(input_path))
    total_applied = 0
    for p in doc.paragraphs:
        total_applied += apply_patches_to_paragraph(p, patches)

    # Также обработать таблицы
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    total_applied += apply_patches_to_paragraph(p, patches)

    # 3. Сохранить новую версию
    doc.save(str(output_path))

    print(f"[OK] Применено патчей: {total_applied}")
    print(f"[OK] Новая версия: {output_path}")

    # 4. Архивировать ПРЕДЫДУЩИЕ версии (но НЕ исходник, который нужно сохранить)
    folder = input_path.parent
    base_match = re.match(r"(.+?)(_v\d+\.\d+)?$", input_path.stem)
    if base_match:
        base_name = base_match.group(1)
        # Архивируем все версии < target_version
        target_tuple = tuple(int(x) for x in target_version.split("."))
        for f in folder.glob(f"{base_name}_v*.docx"):
            if f == output_path:
                continue
            v = parse_version(f.name)
            if v and v < target_tuple:
                archive_dir = folder / "_архив_версий"
                archive_dir.mkdir(exist_ok=True)
                target = archive_dir / f.name
                if not target.exists():
                    shutil.move(str(f), str(target))
                    print(f"[ARCHIVE] {f.name} → _архив_версий/")

    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("input_docx", help="Исходный DOCX (с ручным форматированием)")
    parser.add_argument("patches_yml", help="YAML-файл со списком патчей")
    parser.add_argument("--output-version", default=None,
                        help="Явная новая версия (например '1.3'). По умолчанию +0.1")
    args = parser.parse_args()

    input_path = Path(args.input_docx)
    patches_path = Path(args.patches_yml)

    if not input_path.exists():
        print(f"[ERR] DOCX не найден: {input_path}", file=sys.stderr)
        return 1
    if not patches_path.exists():
        print(f"[ERR] YAML не найден: {patches_path}", file=sys.stderr)
        return 1

    # Проверка материализации
    if input_path.stat().st_size > 0:
        with open(input_path, "rb") as f:
            first_byte = f.read(1)
        if not first_byte:
            print(f"[ERR] Файл cloud-only (0 байт читается). Откройте его в Finder/Word "
                  f"для материализации, затем повторите.", file=sys.stderr)
            return 2

    data = yaml.safe_load(patches_path.read_text(encoding="utf-8"))
    patches = data["patches"]
    output_version = args.output_version or data.get("output_version")

    output = patch_docx(input_path, patches, output_version=output_version)
    print(f"\n[DONE] Новая версия готова: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
