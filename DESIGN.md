# DESIGN

## Границы сервиса

Сервис хранит только процесс согласования.
Внешние сущности (publication, scenario, edit, external, пользователи, workspace) передаются как внешние идентификаторы и не валидируются через соседние сервисы.

## Модель данных

Таблицы:

- approval_requests: заявка и текущее состояние;
- approval_request_events: аудит успешных изменений (кто/что/когда);
- idempotency_records: защита от дублей клиентских POST-запросов;
- outbox_events: события для последующей интеграции.

Ключевые поля approval_requests:

- workspace_id: граница изоляции;
- source_type/source_id: внешний объект на согласовании;
- status: pending/approved/rejected/cancelled;
- created_by_user_id, decision_by_user_id;
- decision_comment/decision_reason;
- timestamps: created_at/updated_at/finalized_at.

## Переходы состояний

Разрешены только переходы из pending:

- pending -> approved
- pending -> rejected
- pending -> cancelled

Любая попытка изменить уже финализированную заявку возвращает 409.

## Изоляция workspace

Все чтения и изменения всегда фильтруются по workspace_id из path.
Auth stub принудительно проверяет совпадение X-Workspace-Id и workspace_id из path.

## Обработка повторов (idempotency)

Для POST создания обязателен Idempotency-Key.
Идемпотентность scoped по tuple:

- workspace_id
- user_id
- action
- idempotency_key

Сохраняется hash payload.
Если ключ уже использован с другим payload, возвращается 409.
Если payload совпадает, возвращается уже созданная сущность.

## Аудит и события

Каждое успешное изменение пишет:

- запись в approval_request_events (action, actor, payload_json);
- запись в outbox_events (event_type, aggregate_id, payload_json).

Это обеспечивает трассировку и готовность к интеграции через event publisher позже.

## Защита от утечек чувствительных данных

Сервис использует простую redaction-функцию для строковых полей (email, URL, длинные token-like строки) перед записью в ответы/аудит/outbox.
Также в события отправляется только whitelisted payload с бизнес-полями процесса согласования.

## Известные компромиссы

- Auth является локальной заглушкой на заголовках, без JWT/подписи/источника доверия.
- reviewerUserIds хранится как JSON-строка в одной колонке для простоты (без отдельной many-to-many таблицы).
- Нет фонового воркера публикации outbox-событий, только персистентный outbox.
