---
id: 20260501140000-02
title: "Customization Guide — настройка pack после install"
summary: >
  Руководство по настройке агента после установки pack: проверка placeholders, заполнение
  config.yml, добавление собственных скиллов, расширение HEARTBEAT.md, интеграция с CRM.
  Этап I (placeholder) — финал на этапе X.
type: spec
status: draft
tags: [docops/guide, project/legal-agent-pack]
source: agent-creator
ai_weight: high
created: 2026-05-01
updated: 2026-05-01
placeholder: true
placeholder_version: 2026-05-01-v1
---

# Customization Guide — настройка pack после install

> ⚠️ **Этот файл — placeholder этапа I.** Финальный текст готовится на этапе X (technical-writer). Текущее состояние: каркас разделов с TODO-маркерами.

---

## TODO-секции (этап X — technical-writer)

### 1. Проверка после install

[TODO: чеклист первых проверок после install.py — открыть AGENTS.md, проверить что все `{{...}}` заменены, открыть config.yml, убедиться что agent_id корректный.]

[TODO: команды для verification — `validate.py --mode workspace`, что означает успех/ошибка.]

### 2. Корректировка identity

[TODO: как менять SOUL.md (характер) после install — что можно править, что нельзя; примеры разных стилей (циничный / эмпатичный / прямой).]

[TODO: как менять IDENTITY.md (имя, должность) — куда ещё это распространяется (subagent def в `~/.claude/agents/`).]

### 3. Заполнение профиля клиента (USER.md)

[TODO: какие данные обязательны (ФИО, email), какие опциональны (предпочтения, контекст).]

[TODO: правила работы с конфиденциальными данными (раздел USER.md "ВАЖНЫЕ ФАКТЫ") — что писать, что НЕ писать.]

### 4. Расширение HEARTBEAT.md (мониторинг дедлайнов)

[TODO: как добавить отслеживание собственных дедлайнов; ссылка на скилл `deadline-escalation`.]

[TODO: формат heartbeat-state.json для дедупликации.]

### 5. Добавление собственных скиллов

[TODO: использовать `_SKILL.template/` из `profiles/_PROFILE.template/domain-skills/`. Структура SKILL__20260501200004-01.md, обязательные поля, frontmatter.]

[TODO: куда класть свой скилл — в `<workspace>/.claude/skills/<name>/SKILL__20260501200004-01.md` (локально для агента) или контрибутить обратно в pack.]

### 6. Интеграция с CRM / задачник

[TODO: как агент интегрируется с системой задач (Bitrix24 / state/tasks.json / Linear / etc.). Pack v1.0 не предписывает конкретное решение — пользователь подключает сам.]

### 7. Интеграция с Google Drive

[TODO: использовать `gog` CLI или официальный Google Drive API. Заполнение `GDRIVE_BASE_PATH` в TOOLS.md. Структура папок дел.]

### 8. Подключение к KB (knowledge base)

[TODO: подключить семантический поиск (kb-server MCP), если есть. Параметр `KB_DOMAIN` в config.yml. Альтернатива: skill `kb-search-first` работает в режиме «нет KB → искать в файлах workspace через Glob/Grep».]

### 9. Обновление до новой версии pack

[TODO: процедура `git pull` + повторный install с флагом `--update`. Что мигрируется автоматически, что вручную (SOUL.md / USER.md — пользовательские, не перезаписываются).]

### 10. Troubleshooting

[TODO: типовые проблемы и решения.
- "{{...}} остались в файлах после install" — запустить `validate.py`, посмотреть какие.
- "Confidentiality sweep ругается на легитимные имена" — добавить в `whitelist.yml`.
- "Скрипт build_legal_docs.py падает на DOCX" — проверить установку python-docx.
- "Skill не активируется" — проверить, что SKILL__20260501200004-01.md в правильной директории + frontmatter валиден.]

---

## Связанные документы

- [`docs/universal-vs-specific__20260501140000-01.md`](universal-vs-specific__20260501140000-01.md)
- [`docs/extending-pack__20260501203100-04.md`](extending-pack__20260501203100-04.md) — для создания собственного профиля (этап X)
- [`docs/canonical-layout.md`](canonical-layout.md) — DOCX-стандарт (этап X)
- [`INSTALL__20260501185647.md`](../INSTALL__20260501185647.md) — установка с нуля
