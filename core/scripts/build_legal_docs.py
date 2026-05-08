#!/usr/bin/env python3
"""
Генератор DOCX процессуальных документов по канон-layout legal-agent-pack
из MD-исходников. Поддерживает ГПК, АПК, КАС, УПК, КоАП.

Извлекает текст между ```...``` маркерами в MD-файле, разбивает по пустым
строкам на абзацы, склеивает строки внутри абзаца, применяет канон-layout
(Times New Roman 10, 1.5, поля 30/15/20/20 мм; формат A4; шапка LEFT с левым
отступом 8.5 см; жирные лейблы блоков; короткое тире `-`) и сохраняет DOCX
в указанную папку.

Эвристика заголовков:
  - короткая строка БОЛЬШИМИ БУКВАМИ или начинающаяся с римской цифры I-VIII —
    жирный, центрированный, без отступа первой строки;
  - строка вида "1.", "2.1.", "I.", "ПРОШУ" — выделить как раздел.

Использование:
  python3 build_legal_docs.py <md-исходник> <выходной-docx> [--header-all-addressee]

Опции:
  --header-all-addressee   Все блоки шапки до заголовка документа рендерятся
                           со сдвигом вправо (HEADER_LEFT_INDENT_CM). Применяется
                           к классическим исковым заявлениям, где истец, ответчик
                           и заинтересованные лица идут в правой колонке листа.

Пример:
  python3 build_legal_docs.py \\
    <workspace>/трек-N-<описание>/иск__YYYYMMDD.md \\
    "<workspace>/трек-N-<описание>/01_Иск_v1.0.docx"
"""
from __future__ import annotations

import re
import sys
import subprocess
from pathlib import Path

try:
    from docx import Document
    from docx.shared import Pt, Cm, Mm
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError:
    print("[!] python-docx не установлен. Устанавливаю…", file=sys.stderr)
    subprocess.run([sys.executable, "-m", "pip", "install", "python-docx", "--quiet"], check=True)
    from docx import Document
    from docx.shared import Pt, Cm, Mm
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement


CODE_FENCE_RE = re.compile(r"^```\s*$", re.MULTILINE)

# Стандартный размер шрифта процессуальных документов legal-agent-pack.
# Times New Roman 10 pt, межстрочный 1.5, поля 30/15/20/20 мм
# (см. docs/canonical-layout.md). КАС/ГПК/АПК/УПК не предъявляют требований
# к размеру шрифта; 10 pt — стандарт продукта для плотности и читаемости.
LEGAL_FONT_SIZE = 10

# Левый отступ адресной шапки (правая половина страницы).
HEADER_LEFT_INDENT_CM = 8.5

# Лейблы блоков шапки, которые рендерятся ЖИРНЫМ
# (см. docs/canonical-layout.md).
HEADER_BOLD_LABELS = (
    "Административный истец:",
    "Административный ответчик",   # включая «Административный ответчик 1:», «4:» и т. д.
    "Административные ответчики",  # включая «Административные ответчики 1-3»
    "Заинтересованное лицо:",
    "Заинтересованные лица:",
    "Истец:",
    "Ответчик:",
    "Должник:",
    "Заявитель:",
    "Взыскатель:",
    "Третье лицо:",
    "Третьи лица:",
    "В интересах несовершеннолетнего:",
    "Несовершеннолетний:",
)


def is_header_bold_label(line: str) -> bool:
    """Лейбл блока шапки, который должен быть выделен жирным."""
    stripped = line.strip()
    return any(stripped.startswith(prefix) for prefix in HEADER_BOLD_LABELS)


def looks_like_person_name(line: str) -> bool:
    """Похоже ли строка на ФИО физлица (для bold-эвристики после лейбла).

    Принимает: «Иванов Иван Иванович», «Петрова (Сидорова) Мария Сергеевна»,
                «ГУФССП России по г. <субъект>» (тоже выделяется как наименование ответчика).
    Отвергает: «(место нахождения единое:...» , «1. Судебный пристав...», «Адрес:», «Тел.:».
    """
    s = line.strip()
    if not s:
        return False
    # Не должно начинаться с открывающей скобки, цифры, тире
    if s[0] in ("(", "-", "—") or s[0].isdigit():
        return False
    # Не должно начинаться с типичных полей реквизитов
    bad_prefixes = ("Адрес", "Тел", "E-mail", "Email", "СНИЛС", "ИНН", "Паспорт",
                    "(", "место рождения", "Код:")
    if any(s.startswith(prefix) for prefix in bad_prefixes):
        return False
    # Должно начинаться с заглавной буквы
    return s[0].isupper()


# Регексп строки даты+подписи в концовке документа:
# «DD» <месяц> YYYY года ... Фамилия И. О. _______________
SIGNATURE_LINE_RE = re.compile(
    r'^[«"]?(\d{1,2}|_+)[»"]?\s+\S+\s+\d{4}\s*(г\.|год[а-я]*)?\s+'
)


def normalize_dashes_for_legal(text: str) -> str:
    """Заменяет длинное (—, U+2014) и среднее (–, U+2013) тире на короткое (-, U+002D)
    в соответствии с canon-layout legal-agent-pack (см. docs/canonical-layout.md).
    """
    return text.replace("—", "-").replace("–", "-")


def extract_code_block(md_text: str) -> str:
    """Извлекает первый ```...``` блок в MD и нормализует тире."""
    matches = list(CODE_FENCE_RE.finditer(md_text))
    if len(matches) < 2:
        raise ValueError("В MD нет парных тройных бэктиков ```")
    start = matches[0].end()
    end = matches[1].start()
    block = md_text[start:end].strip("\n")
    block = normalize_dashes_for_legal(block)
    return block


def is_section_heading(line: str) -> bool:
    """Эвристика: римская цифра + точка / пробел + ЗАГЛАВНЫЕ — это заголовок раздела."""
    stripped = line.strip()
    if not stripped:
        return False
    # Римская нумерация: I. II. III. IV. V. VI. VII. VIII. IX. X.
    if re.match(r"^[IVXL]+\.\s+[А-ЯA-Z]", stripped):
        return True
    # ПРОШУ / УВЕДОМЛЕНИЕ / ЖАЛОБА
    if stripped.upper() == stripped and len(stripped) > 3 and len(stripped.split()) <= 6:
        return True
    return False


def is_subsection(line: str) -> bool:
    """Эвристика подзаголовка: '1. ', '2.1. ', '###'."""
    stripped = line.strip()
    if re.match(r"^### \d", stripped) or re.match(r"^\d+\.\s+[А-ЯA-Z]", stripped):
        return True
    return False


def is_centered_block(block: str) -> bool:
    """Блок считается центрированным, если все строки начинаются с >=4 пробелов
    и нет ни одной строки, явно начинающейся с цифры, дефиса или буквенного
    маркера списка в начале."""
    lines = [line for line in block.split("\n") if line.strip()]
    if not lines:
        return False
    # Если хотя бы одна строка начинается с цифры/дефиса/буквенного списка
    # «а)», «б)»... — это пункт списка, не центр.
    for line in lines:
        if re.match(r"^\s*([0-9]+[\.)]|[-—•]|[а-яa-zё][\)\.])\s", line):
            return False
    leading = [len(line) - len(line.lstrip(" ")) for line in lines]
    return min(leading) >= 4


NUMBERED_RE = re.compile(r"^\s*(\d+[А-ЯA-Z]?(?:\.\d+)*\.)\s+(.+)$")
ATTACHMENT_RE = re.compile(r"^(\d+)\.\s+\*?\*?(.+?)\*?\*?\s*$")


def split_numbered_list(block: str) -> list[str] | None:
    """Если блок содержит несколько последовательных нумерованных пунктов (1. 2. 3. ...),
    возвращает список абзацев. Иначе None."""
    lines = [line for line in block.split("\n") if line.strip()]
    if len(lines) < 2:
        return None
    # Найти строки, начинающиеся с N. или N.M.
    items: list[list[str]] = []
    current: list[str] | None = None
    for line in lines:
        m = NUMBERED_RE.match(line)
        if m:
            if current is not None:
                items.append(current)
            current = [line.strip()]
        else:
            if current is None:
                # Текст до первого нумерованного пункта — отдельный
                return None
            current.append(line.strip())
    if current is not None:
        items.append(current)
    # Если найдено хотя бы 2 пункта, считаем что это список
    if len(items) < 2:
        return None
    return [" ".join(parts) for parts in items]


def is_address_header_block(block: str) -> bool:
    """Адресный блок (адресат, заявитель, реквизиты ИП до заголовка документа):
    начинаются с 'Прокурору', 'Начальнику', 'От:', 'Исполнительное производство', и т. п."""
    first_line = block.lstrip().split("\n", 1)[0].strip()
    if re.match(
        r"^(Прокурору|Начальнику|Старшему|Председателю|Судье|В\s|От:|От\s+|Кому|"
        r"Заявитель|Истец|Ответчик|Должник|Взыскатель|"
        r"Исполнительное\s+производство|Дело\s+№|УИД|"
        r"СПИ|Судебный|Арбитражный|Районный|Мировой|"
        r"В\s+Арбитраж|В\s+Кассационн|В\s+Апелляционн)",
        first_line,
        re.IGNORECASE,
    ):
        return True
    return False


def is_document_title_block(block: str) -> bool:
    """Заголовок документа: УВЕДОМЛЕНИЕ, ЖАЛОБА, ХОДАТАЙСТВО, ЗАЯВЛЕНИЕ, ВОЗРАЖЕНИЯ, ИСК, АПЕЛЛЯЦИЯ, КАССАЦИЯ."""
    lines = [line.strip() for line in block.split("\n") if line.strip()]
    if not lines:
        return False
    title_words = ("ЖАЛОБА", "УВЕДОМЛЕНИЕ", "ХОДАТАЙСТВО", "ЗАЯВЛЕНИЕ",
                   "ВОЗРАЖЕНИЯ", "ОБЪЯСНЕНИЯ", "АПЕЛЛЯЦИОННАЯ",
                   "КАССАЦИОННАЯ", "ИСКОВОЕ", "АПЕЛЛЯЦИЯ", "КАССАЦИЯ",
                   "ОБРАЩЕНИЕ", "ОТЗЫВ", "ПРЕТЕНЗИЯ")
    if any(lines[0].upper().startswith(w) or w in lines[0].upper() for w in title_words):
        # Это короткий блок (≤6 строк) с заглавными буквами
        if len(lines) <= 8:
            return True
    return False


def apply_gost(doc: Document) -> None:
    """Оформление процессуального документа по canon-layout legal-agent-pack:
    Times New Roman {LEGAL_FONT_SIZE}pt, межстрочный 1.5, поля 30/15/20/20 мм,
    формат A4. См. docs/canonical-layout.md."""
    section = doc.sections[0]
    # ВАЖНО: формат A4 задаётся явно. По умолчанию python-docx создаёт документ
    # в US Letter (215.9×279.4 мм), который отвергается Госуслугами и
    # zakaznoe.pochta.ru с ошибкой «Неверный размер документов».
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(20)
    section.bottom_margin = Mm(20)
    section.left_margin = Mm(30)
    section.right_margin = Mm(15)

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(LEGAL_FONT_SIZE)
    pf = style.paragraph_format
    pf.line_spacing = 1.5
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.first_line_indent = Cm(1.25)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)

    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
        rfonts.set(qn(f"w:{attr}"), "Times New Roman")


def add_para(doc: Document, text: str, *, bold: bool = False,
             align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent: bool = True,
             size: int = LEGAL_FONT_SIZE) -> None:
    p = doc.add_paragraph()
    p.alignment = align
    if not indent:
        p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run(text)
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
        rfonts.set(qn(f"w:{attr}"), "Times New Roman")


def add_blank(doc: Document) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)


def render_address_line(doc: Document, text: str, *, sdvig_vpravo: bool,
                        bold: bool = False) -> None:
    """Одна строка адресной шапки — без отступа первой строки, левое выравнивание."""
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if sdvig_vpravo:
        p.paragraph_format.left_indent = Cm(HEADER_LEFT_INDENT_CM)
    run = p.add_run(text)
    run.font.name = "Times New Roman"
    run.font.size = Pt(LEGAL_FONT_SIZE)
    if bold:
        run.bold = True
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
        rfonts.set(qn(f"w:{attr}"), "Times New Roman")


def render_address_block(doc: Document, block: str, *, mode: str) -> None:
    """Блок адресной шапки.

    mode = 'addressee' → сдвиг вправо (для адресата документа).
    mode = 'applicant' → слева (для заявителя/реквизитов ИП).

    Эвристика жирного выделения (см. docs/canonical-layout.md):
    - Лейблы блоков (Административный истец/ответчик, Заинтересованное лицо) → bold.
    - Имя сразу после такого лейбла → bold.
    """
    sdvig = mode == "addressee"
    raw_lines = block.split("\n")
    prev_was_label = False
    for line in raw_lines:
        stripped = line.strip()
        if not stripped:
            add_blank(doc)
            prev_was_label = False
            continue
        is_label = is_header_bold_label(stripped)
        # Лейбл → жирный. Имя сразу после лейбла → жирный, но
        # только если строка действительно похожа на ФИО или название
        # организации (а не «(...)», «1. ...», «Адрес: ...» и т. п.).
        bold = is_label or (prev_was_label and looks_like_person_name(stripped))
        render_address_line(doc, stripped, sdvig_vpravo=sdvig, bold=bold)
        # «Имя сразу после лейбла» работает только для одной следующей строки,
        # дальше идут реквизиты — сбрасываем флаг.
        prev_was_label = is_label


def render_block(doc: Document, block: str, *, in_header: bool = False,
                 mode: str = "applicant") -> None:
    """Рендер одного блока (между двумя пустыми строками).

    in_header — True пока не встретили заголовок документа (УВЕДОМЛЕНИЕ/ЖАЛОБА...).
    mode — 'addressee' (сдвиг вправо) или 'applicant' (слева).
    """
    if not block.strip():
        add_blank(doc)
        return

    # Шапка документа: адресный блок (адресат и/или заявитель)
    if in_header:
        render_address_block(doc, block, mode=mode)
        return

    lines = [line for line in block.split("\n") if line.strip() != ""]
    if not lines:
        return

    first_line = lines[0].strip()

    # «Приложения:» — жирным, JUSTIFY (см. docs/canonical-layout.md).
    # Гарантируем пустую строку перед заголовком раздела.
    if first_line == "Приложения:" and len(lines) == 1:
        last_para_text = doc.paragraphs[-1].text.strip() if doc.paragraphs else ""
        if last_para_text:
            add_blank(doc)
        add_para(doc, "Приложения:", bold=True,
                 align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=False, size=LEGAL_FONT_SIZE)
        return

    # Дата+подпись — обеспечиваем пустую строку перед, без жирного.
    # Распознаём паттерн: «DD» <месяц> YYYY года ... ФИО ___...
    if (len(lines) == 1
            and SIGNATURE_LINE_RE.match(first_line)
            and ("____" in first_line or re.search(r"[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.", first_line))):
        # Гарантируем пустую строку ПЕРЕД подписью: если последний параграф документа
        # не пустой - добавляем разделитель.
        last_para_text = doc.paragraphs[-1].text.strip() if doc.paragraphs else ""
        if last_para_text:
            add_blank(doc)
        # Если в подписи нет линии для рукописной подписи - дописываем «_______________».
        if "____" not in first_line:
            first_line = first_line.rstrip() + " _______________"
        add_para(doc, first_line, bold=False,
                 align=WD_ALIGN_PARAGRAPH.LEFT, indent=False, size=LEGAL_FONT_SIZE)
        return

    # Центрированный блок (заголовок документа, блок подписи)
    if is_centered_block(block):
        # Эвристика: если строки "ЗАГЛАВНЫМИ" и центрированы — это заголовок документа
        is_title = all(
            (line.strip().upper() == line.strip() and len(line.strip()) > 2)
            or line.strip().startswith(("ЖАЛОБА", "УВЕДОМЛЕНИЕ", "ХОДАТАЙСТВО",
                                        "ЗАЯВЛЕНИЕ", "ВОЗРАЖЕНИЯ", "ОБЪЯСНЕНИЯ",
                                        "ИСК", "АПЕЛЛЯЦИЯ", "КАССАЦИЯ"))
            for line in lines
        )
        joined_title = " ".join(line.strip() for line in lines)
        if is_title and len(joined_title) < 250:
            add_para(doc, joined_title, bold=True,
                     align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, size=LEGAL_FONT_SIZE)
        else:
            for line in lines:
                add_para(doc, line.strip(), bold=False,
                         align=WD_ALIGN_PARAGRAPH.CENTER, indent=False)
        return

    # Заголовок раздела (I. II. III. + ЗАГЛАВНЫЕ) — только если короткий
    if is_section_heading(first_line) and len(lines) <= 3:
        joined = " ".join(line.strip() for line in lines)
        if len(joined) < 200:
            add_para(doc, joined, bold=True,
                     align=WD_ALIGN_PARAGRAPH.CENTER, indent=False)
            return

    # Подзаголовок (### 1.; 1. ЗАГЛАВНЫЕ)
    if first_line.startswith("### "):
        title = re.sub(r"^### ", "", first_line).strip()
        title = re.sub(r"\*\*(.+?)\*\*", r"\1", title)
        add_para(doc, title, bold=True,
                 align=WD_ALIGN_PARAGRAPH.LEFT, indent=False)
        rest = lines[1:]
        if rest:
            rest_text = " ".join(line.strip() for line in rest)
            rest_text = re.sub(r"\*\*(.+?)\*\*", r"\1", rest_text)
            add_para(doc, rest_text)
        return

    # Нумерованный список (1. ... 2. ... 3. ...) — каждый пункт = отдельный параграф
    numbered = split_numbered_list(block)
    if numbered is not None:
        for item in numbered:
            text = re.sub(r"\*\*(.+?)\*\*", r"\1", item)
            add_para(doc, text)
        return

    # Маркированный список (-, —, •)
    if all(re.match(r"^\s*[-—•]\s", line) for line in lines):
        for line in lines:
            text = re.sub(r"^\s*[-—•]\s+", "— ", line)
            text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
            add_para(doc, text)
        return

    # Буквенный список (а) б) в) ...) — каждый пункт отдельный параграф,
    # JUSTIFY + indent. Используется для подпунктов в просительной части иска
    # и в просительных пунктах процессуальных документов.
    if all(re.match(r"^\s*[а-яa-zё][\)\.]\s", line) for line in lines) and len(lines) >= 2:
        for line in lines:
            text = re.sub(r"^\s*", "", line)
            text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
            add_para(doc, text)
        return

    # Обычный абзац: склеиваем строки одного блока в один параграф
    joined = " ".join(line.strip() for line in lines)
    joined = re.sub(r"\*\*(.+?)\*\*", r"\1", joined)
    add_para(doc, joined)


def build_docx(md_path: Path, out_path: Path, *,
               header_all_addressee: bool = False) -> None:
    md_text = md_path.read_text(encoding="utf-8")
    body = extract_code_block(md_text)

    # Разбиваем на блоки по пустым строкам
    blocks = re.split(r"\n\s*\n", body)

    doc = Document()
    apply_gost(doc)

    in_header = True
    mode = "addressee"
    addressee_seen = False
    for idx, block in enumerate(blocks):
        if in_header and is_document_title_block(block):
            # Заголовок документа по canon-layout legal-agent-pack
            # (см. docs/canonical-layout.md):
            # - 1-е логическое предложение (название) → CENTER + B
            # - 2-е логическое предложение (подзаголовок «об оспаривании...») → CENTER + B
            # - всё остальное (про главу 22, ст. 85-87, ходатайство...) → CENTER без B
            #
            # MD-исходник может разбивать одно «логическое предложение» на несколько
            # физических строк. Считаем, что новое логическое предложение начинается
            # со строки, начинающейся с «об ...», «(глава ...» или «(ст. ...» (что
            # сигналит о подзаголовке/перечислении норм после основного названия).
            title_lines = [line.strip() for line in block.split("\n") if line.strip()]
            # Группируем строки по логическим предложениям
            sentences: list[list[str]] = [[]]
            for li, raw_line in enumerate(title_lines):
                if li > 0 and (raw_line.startswith("об ") or raw_line.startswith("Об ")
                               or raw_line.startswith("(глава ") or raw_line.startswith("(ст. ")
                               or raw_line.startswith("с ходатайством")):
                    sentences.append([])
                sentences[-1].append(raw_line)
            for si, sentence_lines in enumerate(sentences):
                clean = re.sub(r"\*\*(.+?)\*\*", r"\1", " ".join(sentence_lines))
                make_bold = si < 2  # первые два логических предложения жирные
                add_para(doc, clean, bold=make_bold,
                         align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, size=LEGAL_FONT_SIZE)
            add_blank(doc)
            in_header = False
            continue

        if in_header:
            # До заголовка документа — это адресный блок
            # Эвристика: первый блок = адресат, последующие = заявитель/ИП
            first_line = block.lstrip().split("\n", 1)[0].strip()
            is_addressee_block = bool(re.match(
                r"^(Прокурору|Начальнику|Старшему|Председателю|Судье|В\s|Кому)",
                first_line, re.IGNORECASE,
            ))
            if is_addressee_block:
                mode = "addressee"
                addressee_seen = True
            elif header_all_addressee and addressee_seen:
                # Canon-layout legal-agent-pack для классических исковых заявлений
                # (см. docs/canonical-layout.md): вся шапка до заголовка документа
                # со сдвигом вправо.
                mode = "addressee"
            else:
                mode = "applicant"
            render_block(doc, block, in_header=True, mode=mode)
            continue

        # После заголовка — обычное содержимое
        render_block(doc, block, in_header=False)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    print(f"[OK] {out_path}")
    print(f"     Размер: {out_path.stat().st_size} байт")


def main() -> int:
    args = sys.argv[1:]
    header_all_addressee = False
    if "--header-all-addressee" in args:
        header_all_addressee = True
        args.remove("--header-all-addressee")
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 1
    md_path = Path(args[0])
    out_path = Path(args[1])
    if not md_path.exists():
        print(f"[ERR] MD-исходник не найден: {md_path}", file=sys.stderr)
        return 1
    build_docx(md_path, out_path, header_all_addressee=header_all_addressee)
    return 0


if __name__ == "__main__":
    sys.exit(main())
