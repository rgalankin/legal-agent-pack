#!/usr/bin/env python3
"""
Сборка пакета приложений к процессуальному документу с автоподсчётом страниц.

Принимает YAML-манифест с описанием приложений (источник + целевое имя) и:
1. Создаёт целевую папку `Приложения/` рядом с основным документом.
2. Копирует/конвертирует каждое приложение под именем `Прил_NN_<описание>.<ext>`.
3. Считает количество СТРАНИЦ (PDF) или ЛИСТОВ (PDF: страниц / 2 округлённое вверх; DOCX: оценка) для каждого приложения.
4. Генерирует фрагмент текста раздела «Приложения» с корректным количеством листов.
5. Опционально пишет markdown-сводку рядом с пакетом.

Зависимости: pypdf (есть), python-docx (есть), pdfunite (есть, для merge).

Использование:
  python3 build_attachments_pack.py <manifest.yml>
  python3 build_attachments_pack.py <manifest.yml> --merge-pdf-into <out.pdf>

Формат манифеста (YAML):
---
target_folder: "/абсолютный/путь/<Папка_документа>/Приложения"
output_text: "/абсолютный/путь/приложения-фрагмент.md"
attachments:
  - num: 1
    title: "Копия ходатайства заявителя от DD.MM.YYYY"
    source: "/абсолютный/путь/исходник.docx"
    target_name: "Прил_01_Краткое_описание.docx"
  - num: 2
    title: "Копия квитанции о подаче через ЕПГУ N <номер>"
    source: "/абсолютный/путь/квитанция.pdf"
    target_name: "Прил_02_Квитанция_ЕПГУ.pdf"
"""
from __future__ import annotations

import argparse
import math
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("[!] pyyaml не установлен. Устанавливаю…", file=sys.stderr)
    subprocess.run([sys.executable, "-m", "pip", "install", "pyyaml", "--quiet"], check=True)
    import yaml

try:
    from pypdf import PdfReader
except ImportError:
    print("[!] pypdf не установлен. Устанавливаю…", file=sys.stderr)
    subprocess.run([sys.executable, "-m", "pip", "install", "pypdf", "--quiet"], check=True)
    from pypdf import PdfReader

try:
    from docx import Document
except ImportError:
    print("[!] python-docx не установлен. Устанавливаю…", file=sys.stderr)
    subprocess.run([sys.executable, "-m", "pip", "install", "python-docx", "--quiet"], check=True)
    from docx import Document


def count_pages_pdf(path: Path) -> int:
    """Точное количество страниц в PDF через pypdf."""
    reader = PdfReader(str(path))
    return len(reader.pages)


def count_pages_docx(path: Path) -> tuple[int, str]:
    """Количество страниц в DOCX.

    Приоритет:
    1. Реальная конвертация в PDF через soffice/libreoffice → точно через pypdf.
    2. docProps/app.xml (если Word записал Pages) — может быть неточным,
       помечаем как «приблизительно».
    3. Оценка по знакам — НЕНАДЁЖНО, помечаем как «грубая оценка, требует проверки».
    """
    import zipfile
    import re
    import shutil
    import tempfile

    # 1. Если есть soffice/libreoffice — точная конвертация
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                result = subprocess.run(
                    [soffice, "--headless", "--convert-to", "pdf",
                     "--outdir", tmpdir, str(path)],
                    capture_output=True, timeout=60,
                )
                if result.returncode == 0:
                    pdf_files = list(Path(tmpdir).glob("*.pdf"))
                    if pdf_files:
                        pages = len(PdfReader(str(pdf_files[0])).pages)
                        return pages, "soffice→PDF→pypdf (точно)"
        except (subprocess.TimeoutExpired, Exception):
            pass

    # 2. app.xml
    try:
        with zipfile.ZipFile(str(path)) as z:
            try:
                app_xml = z.read("docProps/app.xml").decode("utf-8")
                m = re.search(r"<Pages>(\d+)</Pages>", app_xml)
                if m:
                    pages = int(m.group(1))
                    if pages > 0:
                        return pages, "DOCX app.xml (Word)"
            except KeyError:
                pass
    except zipfile.BadZipFile:
        pass

    # 3. Грубая оценка
    doc = Document(str(path))
    total_chars = sum(len(p.text) for p in doc.paragraphs)
    pages = max(1, math.ceil(total_chars / 2500))
    return pages, "ГРУБАЯ ОЦЕНКА по знакам — ТРЕБУЕТ ПРОВЕРКИ через PDF"


def count_pages_image(path: Path) -> int:
    """Изображение = 1 лист."""
    return 1


def count_pages(path: Path) -> tuple[int, str]:
    """Возвращает (количество_страниц, метод_подсчёта)."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            return count_pages_pdf(path), "pypdf (точно)"
        except Exception as e:
            return 1, f"pypdf failed: {e}"
    if suffix in (".docx", ".doc"):
        try:
            return count_pages_docx(path)
        except Exception as e:
            return 1, f"docx failed: {e}"
    if suffix in (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"):
        return count_pages_image(path), "изображение = 1 лист"
    if suffix in (".txt", ".md"):
        # ~3500 знаков на страницу для txt
        try:
            text = path.read_text(encoding="utf-8")
            pages = max(1, math.ceil(len(text) / 3500))
            return pages, "txt оценка по знакам"
        except Exception:
            return 1, "txt fallback"
    return 1, "неизвестный формат"


def pages_to_listov(pages: int) -> int:
    """Количество ЛИСТОВ из количества СТРАНИЦ (двусторонняя печать).

    Для процессуальных документов в РФ: «лист» = 2 страницы (face+back).
    Но для электронной подачи через ЕПГУ принято считать «лист» = «страница»
    (документы не печатаются). По умолчанию используем pages == листов.
    """
    return pages


def declension_listov(n: int) -> str:
    """Правильное склонение «лист» в зависимости от числа."""
    if n % 100 in (11, 12, 13, 14):
        return f"{n} л."
    last = n % 10
    if last == 1:
        return f"{n} л."  # один лист
    if last in (2, 3, 4):
        return f"{n} л."  # два/три/четыре листа
    return f"{n} л."  # пять листов и т.д.


def process_manifest(manifest_path: Path, merge_pdf_into: Path | None = None) -> int:
    data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))

    target_folder = Path(data["target_folder"])
    target_folder.mkdir(parents=True, exist_ok=True)

    output_text_path = data.get("output_text")
    output_text_path = Path(output_text_path) if output_text_path else None

    attachments = data["attachments"]

    print(f"\n=== Сборка пакета приложений ===")
    print(f"Целевая папка: {target_folder}")
    print(f"Приложений в манифесте: {len(attachments)}\n")

    results = []
    for att in attachments:
        num = att["num"]
        title = att["title"]
        source = Path(att["source"])
        target_name = att["target_name"]
        target_path = target_folder / target_name

        if not source.exists():
            print(f"[ERR] Прил_{num:02}: источник не найден — {source}")
            results.append({
                "num": num, "title": title, "target_name": target_name,
                "pages": 0, "method": "ОТСУТСТВУЕТ", "ok": False,
            })
            continue

        # Копировать (если ещё не там)
        if not target_path.exists() or target_path.stat().st_size != source.stat().st_size:
            shutil.copy2(str(source), str(target_path))

        pages, method = count_pages(target_path)
        listov = pages_to_listov(pages)

        results.append({
            "num": num, "title": title, "target_name": target_name,
            "pages": pages, "listov": listov, "method": method, "ok": True,
            "source": str(source), "target": str(target_path),
        })

        print(f"[{num:02}] {target_name}")
        print(f"     {pages} стр. ({listov} л.) — {method}")

    # Генерация фрагмента «Приложения»
    print("\n=== Фрагмент текста для документа ===\n")
    lines = ["Приложения:", ""]
    for r in results:
        title = r["title"].rstrip(".").rstrip()
        if r["ok"]:
            listov_text = declension_listov(r["listov"]).rstrip(".")
            lines.append(f"{r['num']}. {title} — {listov_text}.")
        else:
            lines.append(f"{r['num']}. {title} — [ИСТОЧНИК НЕ НАЙДЕН].")
    fragment = "\n".join(lines)
    print(fragment)

    if output_text_path:
        output_text_path.parent.mkdir(parents=True, exist_ok=True)
        # Markdown-сводка с метаданными
        md_lines = [
            "# Сводка по приложениям",
            "",
            f"Целевая папка: `{target_folder}`",
            f"Всего приложений: {len(results)}",
            f"Совокупное число листов: {sum(r['listov'] for r in results if r['ok'])}",
            "",
            "## Детализация",
            "",
            "| № | Файл | Страниц | Метод подсчёта | Статус |",
            "|---|------|---------|----------------|--------|",
        ]
        for r in results:
            status = "✅" if r["ok"] else "❌"
            md_lines.append(
                f"| {r['num']} | `{r['target_name']}` | {r.get('pages', '—')} | {r['method']} | {status} |"
            )
        md_lines.append("")
        md_lines.append("## Текст раздела «Приложения» (для копирования в DOCX)")
        md_lines.append("")
        md_lines.append("```")
        md_lines.append(fragment)
        md_lines.append("```")
        output_text_path.write_text("\n".join(md_lines), encoding="utf-8")
        print(f"\n[OK] Сводка записана: {output_text_path}")

    # Опционально — объединить все PDF в один итоговый файл
    if merge_pdf_into:
        pdf_files = [Path(r["target"]) for r in results
                     if r["ok"] and Path(r["target"]).suffix.lower() == ".pdf"]
        if pdf_files:
            cmd = ["pdfunite"] + [str(p) for p in pdf_files] + [str(merge_pdf_into)]
            subprocess.run(cmd, check=True)
            print(f"[OK] Объединённый PDF: {merge_pdf_into}")

    failed = [r for r in results if not r["ok"]]
    return 0 if not failed else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("manifest", help="YAML-манифест с описанием приложений")
    parser.add_argument("--merge-pdf-into", default=None,
                        help="Опциональный путь для итогового объединённого PDF")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    if not manifest_path.exists():
        print(f"[ERR] Манифест не найден: {manifest_path}", file=sys.stderr)
        return 1

    merge = Path(args.merge_pdf_into) if args.merge_pdf_into else None
    return process_manifest(manifest_path, merge_pdf_into=merge)


if __name__ == "__main__":
    sys.exit(main())
