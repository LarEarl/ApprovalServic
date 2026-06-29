# approval-service

Backend-сервис для согласования контента перед публикацией.

## Возможности

- создание заявки на согласование;
- получение списка заявок в workspace;
- получение одной заявки;
- approve/reject/cancel;
- изоляция данных по workspace;
- idempotency для предотвращения дублей;
- аудит успешных изменений;
- outbox-таблица для последующей интеграции событиями.

## Стек

- Python 3.12
- FastAPI
- SQLAlchemy 2
- Alembic
- PostgreSQL или SQLite
- Pytest

## Auth stub (локально)

Каждый запрос должен содержать заголовки:

- X-Workspace-Id: идентификатор workspace
- X-User-Id: идентификатор пользователя
- X-Actions: список действий через запятую

Сопоставление действий:

- approval:read: чтение заявок
- approval:create: создание заявки
- approval:decide: approve/reject
- approval:cancel: cancel

Проверка workspace:

- X-Workspace-Id должен совпадать со workspace_id в path.

## Idempotency

Для создания заявки требуется заголовок:

- Idempotency-Key

Повтор POST с тем же ключом и тем же payload возвращает уже созданную заявку (HTTP 200).
Повтор с тем же ключом, но другим payload возвращает HTTP 409.

Для approve/reject/cancel Idempotency-Key опционален.

## Запуск локально (SQLite)

1. Установить зависимости:

```bash
pip install -r requirements.txt
```

2. Скопировать env:

```bash
cp .env.example .env
```

3. Применить миграции:

```bash
alembic upgrade head
```

4. Запустить сервис:

```bash
uvicorn app.main:app --reload
```

Сервис: http://localhost:8000
Swagger: http://localhost:8000/docs

## Запуск в Docker

```bash
docker compose up --build
```

## Тесты

```bash
pytest -q
```

## Примеры API

Создание:

```bash
curl -X POST "http://localhost:8000/api/v1/workspaces/ws_1/approval-requests" \
  -H "Content-Type: application/json" \
  -H "X-Workspace-Id: ws_1" \
  -H "X-User-Id: usr_1" \
  -H "X-Actions: approval:create" \
  -H "Idempotency-Key: create-001" \
  -d '{
    "sourceType": "publication",
    "sourceId": "pub_123",
    "title": "Instagram reel draft",
    "description": "Needs final approval",
    "reviewerUserIds": ["usr_1", "usr_2"]
  }'
```

Approve:

```bash
curl -X POST "http://localhost:8000/api/v1/workspaces/ws_1/approval-requests/<request_id>/approve" \
  -H "Content-Type: application/json" \
  -H "X-Workspace-Id: ws_1" \
  -H "X-User-Id: usr_2" \
  -H "X-Actions: approval:decide" \
  -d '{"comment": "Approved"}'
```
