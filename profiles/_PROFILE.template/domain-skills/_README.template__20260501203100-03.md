---
id: 20260501203100-03
title: "Domain-skills — инструкция по наполнению"
summary: >
  Руководство по созданию отраслевых скиллов в profiles/<my-domain>/domain-skills/.
  Что должно быть в domain-skill сверх 14 core/skills, как именовать,
  как маркировать через applies_to_profiles, как избежать дублирования с core.
type: reference
status: active
tags: [legal-product/agent-pack, docops/agentops]
source: agent-creator
ai_weight: high
created: 2026-05-01
updated: 2026-05-01
---

# Domain-skills — инструкция по наполнению

> Эта папка (`profiles/<my-domain>/domain-skills/`) содержит **отраслевые скиллы** — операции, которые применимы ТОЛЬКО в данной отрасли права. Универсальные операции (workflow документов, KB-FIRST, защита от ФССП и т.д.) лежат в `core/skills/` и НЕ дублируются здесь.

---

## 1. Когда нужен domain-skill, а когда хватит core

### 1.1. Правило «нерастворимости»

Скилл попадает в `domain-skills/`, если он **не растворяется** в `core/skills/` через параметризацию `{{PRIMARY_CODE}}` / `{{COURT_PORTAL_URL}}`. Тест:

> «Может ли этот скилл применяться юристом другой отрасли с другим набором placeholders?»
> - **Да** → перенести в `core/skills/` (через параметризацию).
> - **Нет** → оставить в `domain-skills/`.

### 1.2. Примеры

**✅ Правильно отраслевые (из profiles/family/domain-skills/):**

- `alimony-reduction-strategy` — опирается на ст. 83, 119 СК РФ. В арбитраже нет аналога.
- `child-residence-claim` — ст. 65 СК РФ, орган опеки, психолог. Только семейка.
- `marital-debt-division` — ст. 39, 45 СК РФ + анализ брачного договора. Только семейка.

**❌ Неправильно отраслевые (должны быть в core/):**

- ~~`family-document-draft`~~ — workflow процессуальных документов одинаков везде, нужно использовать `core/skills/draft-legal-document` с `{{PRIMARY_CODE}}=ГПК`.
- ~~`family-fssp-defense`~~ — ФЗ-229 универсален, использовать `core/skills/enforcement-defense`.
- ~~`family-cassation-strategy`~~ — основания кассации параметризуемы через `{{PRIMARY_CODE}}.379.7`, использовать `core/skills/appeal-or-cassation-strategy`.

---

## 2. Структура domain-skill

Один скилл = одна поддиректория:

```
profiles/<my-domain>/domain-skills/<skill-name>/
├── SKILL__YYYYMMDDHHMMSS-NN.md     # инструкция для агента (обязателен YAML)
├── examples/                        # опционально: 1-3 канонических примера
│   └── example-1__YYYYMMDDHHMMSS-NN.md
└── README.md                        # опционально: для людей
```

### 2.1. Именование папки скилла

- Формат: `<verb-noun-modifier>` в kebab-case
- Длина: 2-4 слова
- Глагол первый, чтобы триггер был понятен агенту

**✅ Хорошие имена:**
- `alimony-reduction-strategy`
- `bankruptcy-petition-draft`
- `injunction-request`
- `wage-claim-strategy`

**❌ Плохие имена:**
- `family-stuff` (не описательно)
- `алименты` (кириллица в имени папки запрещена DocOps-стандартом)
- `do-thing-when-client-needs-something` (слишком длинно)

### 2.2. SKILL__YYYYMMDDHHMMSS-NN.md — обязательный frontmatter

```yaml
---
id: YYYYMMDDhhmmss-NN
title: "Skill: <название скилла>"
type: legal-skill
status: active
tags: [legal/skill, skill/<skill-name>, legal/<my-domain>]
source: skill-creator
ai_weight: high
created: YYYY-MM-DD
updated: YYYY-MM-DD
applies_to_profiles: [<my-domain>]      # ОБЯЗАТЕЛЬНО — НЕ _all
applies_to_environments: [kb_enabled, kb_disabled]   # либо подмножество
---
```

**Важные поля:**

| Поле | Значение | Зачем |
|------|----------|-------|
| `type` | `legal-skill` | Распознаётся docops-lint и DocOps-Schema |
| `applies_to_profiles` | `[<my-domain>]` | НЕ `_all` — иначе скилл должен быть в `core/skills/` |
| `applies_to_environments` | список из `kb_enabled` / `kb_disabled` | Поддержка получателей без KB-инфраструктуры (CEO-decision §11.Q5) |
| `tags` | минимум 3: `legal/skill`, `skill/<имя>`, `legal/<my-domain>` | Поиск и фильтрация |

---

## 3. Что должен содержать domain-skill сверх core

### 3.1. Структура содержимого

Минимальная структура SKILL__20260501230400-01.md:

```markdown
# Skill: <название>

## Триггер

(когда агент применяет этот скилл — фраза CEO/клиента, тип задачи)

## Когда НЕ применять

(перечислить случаи, когда скилл не подходит — отсылка к core/skills/<other>)

## Алгоритм

1. Шаг 1
2. Шаг 2
...

## Отраслевые нормы

(ссылка на statutes-registry__20260501230100-01.md + конкретные статьи, актуальные для скилла,
с пометкой «провалидировано WebFetch DD.MM.YYYY»)

## Пример (canonical)

(1-2 канонических примера с входом и ожидаемым результатом)

## KILLCRITIC-проверки

(специфические для отрасли проверки — какие нормы НЕ цитировать,
какие документы НЕ запрашивать, какие ошибки типичны)

## Связь с core/skills

(перечислить core/skills, которые скилл вызывает или дополняет)
```

### 3.2. Что обязательно сверх core

- **Отраслевые нормы** в явном виде (со ссылкой на statutes-registry__20260501230100-01.md и пометкой WebFetch-валидации).
- **Отраслевые KILLCRITIC-проверки** (типичные ошибки именно в этой отрасли).
- **Связь с core/skills** — карта вызовов универсальных скиллов.

### 3.3. Что НЕ должно дублироваться из core

- Workflow подачи через Госуслуги (это в `core/skills/gosuslugi-filing-rules`).
- Реестр приложений и матрица допустимости (это в `core/skills/attachments-registry-check`).
- KB-FIRST-policy (это в `core/skills/kb-search-first`).
- Канонический layout DOCX (это в `core/skills/draft-legal-document` + `core/scripts/build_legal_docs.py`).

Если скилл нуждается в одном из перечисленного — **вызывать из core**, а не дублировать.

---

## 4. Минимум и рекомендация

### 4.1. Минимум для v1.0 профиля

**1 domain-skill** — иначе профиль не считается законченным (нет ничего отраслевого, кроме PROFILE__20260501230000-01.md и statutes-registry__20260501230100-01.md). Можно так выпустить, но это ослабляет ценность профиля.

### 4.2. Рекомендация

**3-4 domain-skills**, покрывающих ключевые операции отрасли:

- 1 скилл по основным искам/жалобам (например, для трудового права — `wage-claim-strategy`)
- 1 скилл по специфическим процедурам (например, для арбитража — `bankruptcy-petition-draft`)
- 1 скилл по защите (например, для административного — `appeal-administrative-decision`)
- 1 скилл по контрагенту/оппоненту (например, для корпоративного — `corporate-dispute-strategy`)

### 4.3. Максимум

**7-8 domain-skills**. Если больше — это сигнал, что профиль слишком широкий и его стоит разделить (например, `arbitration` → `commercial-arbitration` + `bankruptcy`).

---

## 5. Чеклист созданного domain-skill

- [ ] Папка названа в kebab-case, формат `<verb-noun-modifier>`
- [ ] Есть `SKILL__YYYYMMDDHHMMSS-NN.md` с валидным YAML frontmatter
- [ ] `type: legal-skill`
- [ ] `applies_to_profiles: [<my-domain>]` — НЕ `_all`
- [ ] `applies_to_environments` указан (минимум один из `kb_enabled` / `kb_disabled`)
- [ ] Тэги включают `legal/skill`, `skill/<name>`, `legal/<my-domain>`
- [ ] Раздел «Триггер» описывает фразу-активатор
- [ ] Раздел «Когда НЕ применять» отсылает к core/skills (если применимо)
- [ ] Раздел «Алгоритм» — пошаговый
- [ ] Раздел «Отраслевые нормы» — со ссылкой на statutes-registry__20260501230100-01.md
- [ ] Раздел «KILLCRITIC-проверки» содержит минимум 2 типичные ошибки отрасли
- [ ] Раздел «Связь с core/skills» — карта вызовов
- [ ] Минимум 1 канонический пример
- [ ] Скилл прошёл `docops-lint.py`
- [ ] Скилл прошёл `confidentiality-sweep.py` — без имён клиентов

---

## Связанные документы

- [`../PROFILE.template__20260501203100-01.md`](../PROFILE.template__20260501203100-01.md) — обзор отрасли
- [`../statutes-registry.template__20260501203100-02.md`](../statutes-registry.template__20260501203100-02.md) — реестр норм
- [`../../../docs/extending-pack__20260501203100-04.md`](../../../docs/extending-pack__20260501203100-04.md) — пошаговый гайд создания профиля
- [`../../../core/skills/`](../../../core/skills/) — 14 универсальных скиллов (для справки, что НЕ дублировать)
