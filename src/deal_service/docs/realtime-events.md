# Realtime Events

## 1. Общая информация

Для обмена событиями в реальном времени между участниками сделки используется связка Deal Service и Gateway Service.

Deal Service отвечает за выполнение бизнес-операций и сохранение изменений в базе данных. После успешного выполнения определённых операций он отправляет событие в Gateway Service.

Gateway Service отвечает за дальнейшую доставку событий участникам соответствующей сделки.

Таким образом, REST API используется для выполнения операций и получения данных, а механизм событий — для уведомления участников об изменениях без необходимости постоянно запрашивать обновления.

## 2. Взаимодействие сервисов

Для отправки событий Deal Service использует HTTP-клиент `httpx`.

Адрес задаёт `GATEWAY_URL`, локально он равен `http://127.0.0.1:8080`. Сервис передаёт служебный токен из `GATEWAY_TOKEN` в каждом запросе.

```http
POST /api/v1/events
Authorization: Bearer <GATEWAY_TOKEN>
```

Отправка реализована в `app/services/event_service.py` с помощью функции `publish_event`.

Каждое событие содержит три основных поля:

| Поле | Тип | Описание |
|---|---|---|
| `event` | string | Название события |
| `room` | string | Идентификатор сделки |
| `payload` | object | Данные, связанные с событием |

Поле `room` содержит идентификатор сделки. Это позволяет Gateway Service определить, к какой группе участников относится событие.

Общая структура HTTP-запроса:

```json
{
    "event": "message.created",
    "room": "deal-001",
    "payload": {
        "id": 10,
        "sender_id": "client-001",
        "text": "Здравствуйте!",
        "attachments": []
    }
}
```

## 3. Типы событий

В текущей реализации Deal Service отправляет пять типов событий.

### 3.1. field.updated

Отправляется после изменения значения поля сделки клиентом.

**Условие отправки:** успешное выполнение запроса `PATCH /deals/{deal_id}/fields/{field_name}`.

Структура события:

```json
{
    "event": "field.updated",
    "room": "deal-001",
    "payload": {
        "fieldName": "brand",
        "value": "Toyota",
        "status": "pending",
        "updatedBy": "client-001"
    }
}
```

Поля `payload`:

| Поле | Тип | Описание |
|---|---|---|
| `fieldName` | string | Название изменённого поля |
| `value` | string | Новое значение |
| `status` | string | После редактирования поле снова ожидает проверки (`pending`) |
| `updatedBy` | string | Идентификатор пользователя, выполнившего изменение |

### 3.2. field.status_updated

Отправляется после изменения статуса проверки поля менеджером.

**Условие отправки:** успешное выполнение запроса `PATCH /deals/{deal_id}/fields/{field_name}/status`.

Структура события:

```json
{
    "event": "field.status_updated",
    "room": "deal-001",
    "payload": {
        "fieldName": "brand",
        "status": "approved",
        "updatedBy": "manager-001"
    }
}
```

Поля `payload`:

| Поле | Тип | Описание |
|---|---|---|
| `fieldName` | string | Название проверенного поля |
| `status` | string | Новый статус поля |
| `updatedBy` | string | Идентификатор менеджера |

Возможные значения `status`:

- `approved` — поле подтверждено;
- `changes_requested` — требуется исправление.

### 3.3. message.created

Отправляется после создания нового сообщения в переписке сделки.

Событие отправляется после `POST /deals/{deal_id}/messages`. При запросе исправления поля после `field.status_updated` также приходит `message.created` с `sender_id` равным `system`. Сообщение получает тот же ID, что и в истории чата.

В качестве `payload` используется структура ответа `build_message_response`.

Пример:

```json
{
    "event": "message.created",
    "room": "deal-001",
    "payload": {
        "id": 10,
        "sender_id": "client-001",
        "text": "Отправляю фотографии автомобиля",
        "created_at": "2026-12-17T10:30:00",
        "attachments": [
            {
                "id": 1,
                "filename": "car.jpg",
                "content_type": "image/jpeg",
                "size_bytes": 204800,
                "status": "attached",
                "download_url": "/deals/deal-001/attachments/1"
            }
        ]
    }
}
```

Поля `payload`:

| Поле | Тип | Описание |
|---|---|---|
| `id` | integer | Идентификатор сообщения |
| `sender_id` | string | Идентификатор отправителя |
| `text` | string или null | Текст сообщения |
| `created_at` | datetime | Дата и время создания |
| `attachments` | array | Список прикреплённых файлов |

Каждое вложение содержит идентификатор, имя файла, MIME-тип, размер, статус и URL для скачивания.

### 3.4. deal.completed

Отправляется после завершения сделки клиентом.

**Условие отправки:** успешное выполнение запроса `POST /deals/{deal_id}/complete`.

В качестве `payload` используется полная структура сделки, сформированная функцией `build_deal_response`.

Пример:

```json
{
    "event": "deal.completed",
    "room": "deal-001",
    "payload": {
        "id": "deal-001",
        "status": "completed",
        "created_at": "2026-12-17T10:00:00",
        "fields": [
            {
                "name": "brand",
                "value": "Toyota",
                "status": "approved"
            }
        ],
        "participants": [
            {
                "user_id": "client-001",
                "role": "client"
            },
            {
                "user_id": "manager-001",
                "role": "manager"
            }
        ],
        "messages": []
    }
}
```

Событие содержит актуальную информацию о сделке после изменения её статуса.

### 3.5. deal.received

Отправляется после подтверждения получения сделки менеджером.

**Условие отправки:** успешное выполнение запроса `POST /deals/{deal_id}/receive`.

В качестве `payload` также используется полная структура сделки.

Пример:

```json
{
    "event": "deal.received",
    "room": "deal-001",
    "payload": {
        "id": "deal-001",
        "status": "received",
        "created_at": "2026-12-17T10:00:00",
        "fields": [
            {
                "name": "brand",
                "value": "Toyota",
                "status": "approved"
            }
        ],
        "participants": [
            {
                "user_id": "client-001",
                "role": "client"
            },
            {
                "user_id": "manager-001",
                "role": "manager"
            }
        ],
        "messages": []
    }
}
```

## 4. Сводная таблица событий

| Событие | Инициатор | Назначение |
|---|---|---|
| `field.updated` | Client | Изменение значения поля |
| `field.status_updated` | Manager | Изменение статуса проверки поля |
| `message.created` | Client / Manager / System | Создание сообщения |
| `deal.completed` | Client | Завершение сделки |
| `deal.received` | Manager | Подтверждение получения сделки |

Все события отправляются в комнату, идентификатор которой совпадает с `deal_id`.

## 5. Отправка событий и обработка ошибок

Отправка событий выполняется после фиксации изменений в базе данных.

Для HTTP-запроса в Gateway Service устанавливается таймаут 5 секунд.

При возникновении HTTP-ошибки:

1. Ошибка записывается в журнал приложения с помощью `logger.exception`.
2. Исключение не передаётся обратно вызывающему маршруту.
3. Результат основной операции в базе данных сохраняется.

Повторная отправка событий в текущей реализации не предусмотрена.

Это означает, что доступность Gateway Service не влияет на возможность выполнения основной бизнес-операции, но доставка уведомления не гарантируется.

## 6. Реализация

Основная логика отправки событий находится в файле:

```text
app/services/event_service.py
```

Функция `publish_event` принимает три аргумента:

```python
publish_event(
    event: str,
    room: str,
    payload: dict,
)
```

Перед отправкой данные преобразуются с помощью `jsonable_encoder`, чтобы обеспечить корректную JSON-сериализацию, в том числе объектов `datetime`.

Вызовы функции расположены в следующих маршрутизаторах:

| Файл | События |
|---|---|
| `routers/fields.py` | `field.updated`, `field.status_updated`, `message.created` |
| `routers/messages.py` | `message.created` |
| `routers/workflow.py` | `deal.completed`, `deal.received` |

Загрузка и удаление вложений сами по себе не сопровождаются отправкой отдельных событий. Информация о вложениях передаётся вместе с событием `message.created`, когда файл прикрепляется к сообщению.
