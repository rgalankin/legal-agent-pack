<!-- README pack: без YAML frontmatter (GitHub convention) -->

# legal-agent-pack

> Universal AI lawyer pack: identity templates, 14 operational skills, 3 DOCX automation scripts, family-law reference profile.

**Status:** `0.1.0-draft` (этап I — каркас, см. `ROADMAP__20260501194747.md`).
**License:** [MIT](LICENSE)
**Min Python:** 3.11

---

## Что это

`legal-agent-pack` — установочный пакет для развёртывания персонального AI-агента-юриста. Содержит:

- **`core/identity/`** — шаблоны `AGENTS.md / CLAUDE.md / SOUL.md / IDENTITY.md / USER.md / HEARTBEAT.md / TOOLS.md / INDEX.md / config.yml` с placeholders.
- **`core/skills/`** — 14 универсальных операционных скиллов: `draft-legal-document`, `complaint-anti-bouncing`, `gosuslugi-filing-rules`, `attachments-registry-check`, `parallel-channels-status-check`, `appeal-or-cassation-strategy`, `kb-search-first`, `session-closing-and-index-sync`, `analyze-case-status`, `court-hearing-prep`, `payment-deferral-strategy`, `enforcement-defense`, `voice-response`, `find-plan`.
- **`core/scripts/`** — 3 Python-скрипта автоматизации DOCX (канон-layout: Times New Roman 10pt, поля 30/15/20/20 мм, шапка 8.5 см, тире `-`, no-PDF policy, версионирование `_v1.0 → _v1.1`, автоподсчёт листов).
- **`profiles/family/`** — эталонный профиль семейного права РФ.
- **`profiles/_PROFILE.template/`** — шаблон для создания собственных профилей (арбитраж, налоги, трудовые споры).
- **`tools/`** — `install.py / validate.py / confidentiality-sweep.py / add-profile.py`.
- **`integrations/`** — опциональные интеграции с внешними сервисами (MCP Russian-Law, MCP DaData, Pleenum Snapshots).

## Для кого

- Юристы-практики РФ, желающие развернуть персонального AI-помощника по своим делам.
- Авторы агентов, которым нужен production-ready каркас identity + skills + canonical-layout DOCX.

## Quick install (по плану — после Этапа VIII)

```bash
git clone https://github.com/<org>/legal-agent-pack.git
cd legal-agent-pack
python3 tools/install.py --output-dir ~/Documents/my_lawyer --profile family
# Ответить на 9 вопросов (имя юриста, имя клиента, путь workspace, ...)
cd ~/Documents/my_lawyer
claude    # запустить агента
```

## Документация

- **`INSTALL__20260501185647.md`** — установка пошагово (черновик; финал — Этап VII).
- **`docs/universal-vs-specific__20260501140000-01.md`** — архитектура: что универсально, что профильно.
- **`docs/customization-guide__20260501140000-02.md`** — как заменить placeholders, что настраивать после install.
- **`docs/canonical-layout.md`** — стандарт оформления процессуальных документов (Этап VII).
- **`docs/killcritic-protocol.md`** — аудит правовых ссылок через WebFetch (Этап VII).
- **`docs/kb-first-policy.md`** — принцип «искать до спроса клиента» (Этап VII).
- **`docs/extending-pack__20260501203100-04.md`** — как создать собственный профиль (Этап VII).
- **`integrations/README.md`** — обзор опциональных интеграций (MCP Russian-Law, MCP DaData, Pleenum Snapshots).

## Состав v1.0

✅ **Включено:**

- `core/` (identity + 14 skills + 3 scripts)
- `profiles/family/` (эталонный профиль семейного права)
- `profiles/_PROFILE.template/` (шаблон для своих профилей)
- `tools/` (install / validate / confidentiality-sweep / add-profile)
- `docs/` (8 документов)
- `integrations/` (MCP Russian-Law, MCP DaData, Pleenum Snapshots template)

❌ **НЕ включено:**
- Профиль `arbitration/` (создаётся коллегой через `add-profile.py`)
- Профили `tax/`, `labor/`, `general-civil/`
- Конкретные дела/документы клиентов авторов (всё за пределами `core/` и `profiles/family/` исключено confidentiality-sweep)
- Интеграции с CRM Bitrix24, DocGen API, Google Drive API (специфика авторов; описаны как опциональные tools)

## Лицензия

[MIT](LICENSE) © 2026 Кредо-Сервис / Roman Galankin

## Состояние разработки

Текущий этап — **I (каркас)**. См. [`ROADMAP__20260501194747.md`](ROADMAP__20260501194747.md).

## Связанные стандарты

- [DocOps/AgentOps](https://github.com/your-org/agentops) — стандарт frontmatter, naming, структуры
