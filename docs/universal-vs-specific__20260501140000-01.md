---
id: 20260501140000-01
title: "Архитектура pack — что универсально, что отраслево"
summary: >
  Обзор разделения между core/ (универсально-юридическое ядро), profiles/<domain>/ (отраслевая
  специализация) и tools/ (инструменты установки). Объясняет, почему такое разделение и как им
  пользоваться при создании собственного профиля.
type: spec
status: active
tags: [docops/architecture, project/legal-agent-pack, legal/general-civil]
source: agent-creator
ai_weight: high
created: 2026-05-01
updated: 2026-05-01
---

# Архитектура pack — что универсально, что отраслево

> Этот документ объясняет, как устроен `legal-agent-pack` и где проходит граница между «универсальным юристом» и «отраслевым специалистом». Если вы создаёте свой профиль (арбитраж, налоги, трудовые споры) — начните отсюда.

---

## 1. Три слоя pack

```
legal-agent-pack/
├── core/         ← УНИВЕРСАЛЬНО (общее для любой отрасли права)
├── profiles/     ← ОТРАСЛЕВО (свой набор для каждой специализации)
└── tools/        ← ИНСТРУМЕНТАРИЙ УСТАНОВКИ (не часть workspace)
```

### `core/` — универсальное ядро

Содержит то, что справедливо **для любого юриста независимо от отрасли**:

- **`identity/`** — шаблоны характера агента (`AGENTS.template__20260501203001-01.md`, `SOUL.template__20260501203004-01.md`, `IDENTITY.template__20260501203003-01.md`, ...). Параметризованы через `{{LAWYER_FULL_NAME}}`, `{{LAWYER_TITLE}}`, `{{LAWYER_VOICE}}` и др.
- **`skills/`** — 14 операционных скиллов, применимых везде:
  - Workflow процессуальных документов (`draft-legal-document`, `attachments-registry-check`)
  - Защита от ошибок госуслуг и переадресации жалоб (`gosuslugi-filing-rules`, `complaint-anti-bouncing`)
  - Стратегии обжалования (`appeal-or-cassation-strategy` — параметризовано под `PRIMARY_CODE` = ГПК/АПК/КАС)
  - Поведение агента (`kb-search-first`, `session-closing-and-index-sync`, `voice-response`, `find-plan`, `parallel-channels-status-check`)
  - Подготовка к процессу (`court-hearing-prep`, `payment-deferral-strategy`, `enforcement-defense`, `analyze-case-status`)
- **`scripts/`** — 3 Python-скрипта для канон-layout DOCX. Применимы для любой отрасли права РФ, поскольку стандарт оформления судебных документов общий (Times New Roman 10pt, поля 30/15/20/20 мм, тире, no-PDF policy).

### `profiles/<domain>/` — отраслевая специализация

Каждый профиль — отдельный поддиректории. В v1.0 поставляется только `profiles/family/` (семейное право РФ — эталонный профиль). Структура каждого профиля:

- **`PROFILE__20260501230000-01.md`** — обзор отрасли: ключевые порталы, подсудность, особенности процесса.
- **`statutes-registry__20260501230100-01.md`** — реестр актуальных норм отрасли (кодексы, ФЗ, Пленумы ВС, КС РФ).
- **`domain-skills/`** — отраслевые скиллы:
  - В `family/`: `alimony-reduction-strategy`, `child-residence-claim`, `marital-debt-division`.
  - В будущем `arbitration/`: `arbitration-claim-strategy`, `injunction-request`, `bankruptcy-petition`, `corporate-dispute-strategy`.

### `tools/` — инструментарий установки

Скрипты, которые **не попадают в workspace юриста**, а используются один раз при разворачивании или при апгрейде:

- `install.py` — интерактивный bootstrap (9 вопросов → готовый workspace).
- `validate.py` — проверка целостности.
- `confidentiality-sweep.py` — сканер на остаточные ФИО/телефоны/email/ИНН.
- `add-profile.py` — генератор каркаса нового профиля.

---

## 2. Принцип универсализации

### Что считается универсальным

Артефакт попадает в `core/`, если выполняется одно из:

- **Применим в любой отрасли права РФ** (ГПК + АПК + КАС + УПК): пример — `attachments-registry-check` (правила реестра приложений и матрица допустимости по стадиям).
- **Описывает стиль работы агента, а не норму закона**: пример — `kb-search-first`, `session-closing-and-index-sync`.
- **Технический инструмент с параметрами** (placeholders): пример — `analyze-case-status` (URL → `{{COURT_REGISTRY_URL}}`), `appeal-or-cassation-strategy` (нормы → `{{PRIMARY_CODE}}.330` / `.379.7`).

### Что считается отраслевым

Артефакт попадает в `profiles/<domain>/`, если:

- **Привязан к конкретному кодексу или категории дел**: `alimony-reduction-strategy` использует ст. 83, 119 СК РФ — это семейное право.
- **Использует отраслевую правовую логику** (нет аналогии в других отраслях): `child-residence-claim` (ст. 65 СК РФ) — нет смысла в арбитраже.
- **Опирается на специфический регистр доказательств**: ДНК-экспертиза в спорах об отцовстве.

### Серая зона: что-то «частично-отраслевое»

Скиллы вроде `enforcement-defense` (защита от ФССП) применимы и в семейке, и в арбитраже, и в трудовых спорах. Помещаем в `core/`, параметризуем через `{{PRIMARY_CODE}}` и/или `applies_to_profiles: [_all]` в frontmatter.

---

## 3. Placeholders — мост между core/ и профилем

При установке `tools/install.py` спрашивает значения placeholders. Большинство принадлежит к одной из 3 групп:

### 3.1 Идентификация юриста (заполняется самим юристом)

| Placeholder | Пример value |
|-------------|--------------|
| `LAWYER_FULL_NAME` | "Иван Петров" |
| `LAWYER_TITLE` | "Адвокат по арбитражу" |
| `LAWYER_BACKGROUND` | "15 лет в арбитраже, спец. по банкротству" |
| `LAWYER_VOICE` | список фирменных оборотов или "default" |

### 3.2 Выбор профиля (определяет выбор подпапки `profiles/`)

| Placeholder | Пример value |
|-------------|--------------|
| `PROFILE` | `family` / `arbitration` / `tax` / `labor` |
| `PRIMARY_CODE` | `ГПК` / `АПК` / `КАС` |
| `COURT_PORTAL_URL` | `ej.sudrf.ru` / `my.arbitr.ru` |
| `COURT_REGISTRY_URL` | `mos-gorsud.ru` / `kad.arbitr.ru` |

### 3.3 Клиент (для кого работает агент)

| Placeholder | Пример value |
|-------------|--------------|
| `CLIENT_NAME` | "Иванов Сергей Петрович" |
| `CLIENT_EMAIL` | "ivanov@example.ru" |
| `WORKSPACE_PATH` | `~/Documents/my_lawyer` |

Полный список placeholders — в [SDD §6](../../ai_agents/agents/family_lawyer/проект-pack/SDD__20260501.md).

---

## 4. Жизненный цикл при создании своего профиля

Сценарий: коллега-арбитражник получил pack v1.0, хочет развернуть себе агента.

### Шаг 1. Установка core (через `tools/install.py`)

```bash
python3 tools/install.py --output-dir ~/Documents/my_arbitrage_lawyer --profile arbitration
```

`install.py` ищет `profiles/arbitration/`. Если **нет** (как в v1.0):
- Опция (a): запустить с `--profile family` — получить семейного юриста и пользоваться им «как универсальным».
- Опция (b): сначала создать профиль `arbitration` (см. шаг 2), потом install.

### Шаг 2. Создание профиля `arbitration` через `tools/add-profile.py`

```bash
python3 tools/add-profile.py arbitration \
    --domain "АПК" \
    --description "Арбитраж + банкротство"
```

Скрипт скопирует `profiles/_PROFILE.template/` → `profiles/arbitration/` и подставит placeholders.

### Шаг 3. Заполнение профиля (вручную)

Открыть в редакторе:
- `profiles/arbitration/PROFILE__20260501230000-01.md` — описать арбитраж РФ (my.arbitr.ru, kad.arbitr.ru, ВАС → ВС РФ, ст. АПК, особенности апелляции/кассации).
- `profiles/arbitration/statutes-registry__20260501230100-01.md` — заполнить ключевыми нормами АПК + ФЗ-127 + Пленумом ВС № 53.
- `profiles/arbitration/domain-skills/` — скопировать `_SKILL.template/` под каждый отраслевой скилл (`arbitration-claim-strategy`, `bankruptcy-petition` и т.д.).

### Шаг 4. Запуск install с готовым профилем

```bash
python3 tools/install.py --output-dir ~/Documents/my_arbitrage_lawyer --profile arbitration
```

Получается рабочий workspace.

### Шаг 5. Финальная проверка

```bash
python3 tools/validate.py ~/Documents/my_arbitrage_lawyer --mode workspace
python3 tools/confidentiality-sweep.py ~/Documents/my_arbitrage_lawyer
```

Подробности и пример заполнения — в [`docs/extending-pack__20260501203100-04.md`](extending-pack__20260501203100-04.md) (создаётся на Этапе X).

---

## 5. Что НЕ переопределяется отраслевым профилем

Ниже — артефакты `core/`, которые **остаются неизменными** даже если профиль переопределяет смежную область:

- `core/scripts/build_legal_docs.py` — DOCX-layout универсален для всех отраслей права РФ.
- `core/skills/gosuslugi-filing-rules` — правила Госуслуг общие для подачи документов в любой госорган.
- `core/skills/complaint-anti-bouncing` — техника защиты жалоб от переадресации применима везде.
- `core/skills/canonical-layout` (если будет) — стандарт оформления процессуальных документов.

Если у получателя есть необходимость переопределить что-то из `core/` — это **сигнал ошибки в архитектуре**, обратиться к `agent-creator` или открыть issue.

---

## 6. Связанные документы

- [`docs/customization-guide__20260501140000-02.md`](customization-guide__20260501140000-02.md) — настройка после install
- [`docs/extending-pack__20260501203100-04.md`](extending-pack__20260501203100-04.md) — как создать собственный профиль (Этап X)
- [`docs/canonical-layout.md`](canonical-layout.md) — DOCX-стандарт оформления (Этап X)
- [SDD](../../ai_agents/agents/family_lawyer/проект-pack/SDD__20260501.md) — Software Design Document этапа I
