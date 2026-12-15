# Лабораторная работа №3. Декомпозиция и проектирование микросервисной системы

## Предметная область: сервис бронирования коворкингов

### 1. Описание предметной области

Система обслуживает сеть коворкингов: клиенты бронируют рабочие места и переговорные комнаты на нужный интервал, оплачивают бронь онлайн и получают доступ в помещение по QR-коду. Администраторы управляют пространствами, тарифами и расписанием, а система доступа контролирует вход. Основные пользователи — клиенты (физические лица и компании), администраторы коворкинга и внешние системы: платёжный шлюз и SMS/email-провайдер.

#### Акторы

| Актор | Тип | Описание |
|-------|-----|----------|
| Клиент | пользователь | Бронирует место, оплачивает, получает доступ |
| Администратор | пользователь | Управляет пространствами, тарифами, расписанием |
| Платёжный шлюз | внешняя система | Подтверждает оплату, возвраты |
| SMS/email-провайдер | внешняя система | Отправка уведомлений и кодов доступа |
| Система контроля доступа | внешняя система | Турникет/замок, проверяет QR |

#### Пользовательские сценарии

1. Как клиент, я хочу найти свободное рабочее место на нужную дату, чтобы забронировать его.
2. Как клиент, я хочу забронировать место с удержанием на 15 минут, чтобы успеть оплатить.
3. Как клиент, я хочу оплатить бронь онлайн, чтобы подтвердить её.
4. Как клиент, я хочу получить QR-код доступа после оплаты, чтобы войти в коворкинг.
5. Как клиент, я хочу отменить бронь и получить возврат, если планы изменились.
6. Как администратор, я хочу добавить новое пространство и тариф, чтобы сдавать его в аренду.
7. Как администратор, я хочу видеть расписание и загрузку, чтобы планировать ресурсы.
8. Как система, я хочу автоматически освобождать место, если бронь не оплачена за 15 минут.

#### Доменные события

`ПространствоСоздано`, `ТарифИзменён`, `БроньСоздана`, `МестоУдержано`, `ОплатаНачата`, `ОплатаПрошла`, `ОплатаОтклонена`, `БроньПодтверждена`, `БроньИстекла`, `БроньОтменена`, `ВозвратВыполнен`, `ДоступВыдан`, `УведомлениеОтправлено`.

#### Ограниченные контексты и глоссарии

| Контекст | Термины (значение именно здесь) |
|----------|--------------------------------|
| Каталог пространств | **Пространство** — физическая зона с рабочими местами и комнатами; **Место** — единица бронирования; **Тариф** — цена за час/день; **Расписание** — доступность мест по времени |
| Бронирование | **Бронь** — резерв места на интервал; **Удержание** — временная блокировка места на 15 минут; **Статус** — PENDING_PAYMENT / CONFIRMED / CANCELLED / EXPIRED |
| Оплата | **Платёж** — попытка списания; **Возврат** — компенсация; **Статус платежа** — INITIATED / SUCCEEDED / FAILED / REFUNDED |
| Доступ | **Пропуск** — QR-код на вход; **Проверка** — факт прохода; **Срок действия** — окно брони |
| Уведомления | **Шаблон** — текст письма/SMS; **Отправка** — факт доставки; **Канал** — email/SMS |

Важно: «Бронь» в контексте оплаты — это только `bookingId` и сумма, а в контексте доступа — `bookingId`, место и окно времени. Это разные модели, поэтому общая сущность «Бронь» на всю систему не делается.

### 2. Карточки сервисов

#### workspace-service

| Поле | Значение |
|------|----------|
| Название | `workspace-service` |
| Ответственность | Управляет пространствами, местами, тарифами и расписанием доступности |
| Владеет данными | Пространство, Место, Тариф, Расписание |
| Предоставляет | `GET /api/v1/spaces`, `GET /api/v1/spaces/{id}/slots`, `POST /internal/v1/spaces/{id}/reserve`; события `workspace.created`, `slot.reserved`, `slot.released` |
| Зависит от | Никого синхронно; подписан на `booking.expired`, `booking.cancelled` для освобождения мест |
| Нефункциональные требования | Чтение в 100 раз чаще записи; кэш расписания; задержка < 100 мс; критичность средняя |
| Обоснование границы | Высокая нагрузка на чтение и отдельная частота изменений (администратор меняет тарифы редко, клиенты читают часто) — масштабируется и кэшируется отдельно |

#### booking-service

| Поле | Значение |
|------|----------|
| Название | `booking-service` |
| Ответственность | Создаёт бронь, удерживает место на 15 минут, ведёт статус брони |
| Владеет данными | Бронь, УдержаниеМеста |
| Предоставляет | `POST /api/v1/bookings`, `GET /api/v1/bookings/{id}`, `DELETE /api/v1/bookings/{id}`; события `booking.created`, `booking.confirmed`, `booking.expired`, `booking.cancelled` |
| Зависит от | `workspace-service` (проверка слота), `payment-service` (создание платежа); подписан на `payment.completed`, `payment.failed` |
| Нефункциональные требования | Ядро бизнеса; конкуренция за места; задержка < 300 мс; критичность высокая |
| Обоснование границы | Своя сложная логика конкуренции и удержаний; при изменении правил брони меняется только этот сервис |

#### payment-service

| Поле | Значение |
|------|----------|
| Название | `payment-service` |
| Ответственность | Создаёт платёж, принимает результат от шлюза, выполняет возвраты |
| Владеет данными | Платёж, Возврат |
| Предоставляет | `POST /internal/v1/payments`, `POST /internal/v1/refunds`; события `payment.completed`, `payment.failed`, `refund.completed` |
| Зависит от | Внешний платёжный шлюз; подписан на `booking.cancelled` для возврата |
| Нефункциональные требования | Интеграция с внешней системой; аудит; задержка < 500 мс; критичность высокая |
| Обоснование границы | Внешняя интеграция и отдельные требования к аудиту; сбой оплаты не должен ломать каталог и бронирование |

#### access-service

| Поле | Значение |
|------|----------|
| Название | `access-service` |
| Ответственность | Выдаёт QR-пропуск после подтверждения брони и проверяет проход |
| Владеет данными | Пропуск, Проверка |
| Предоставляет | `GET /api/v1/passes/{bookingId}`, `POST /internal/v1/access/verify`; событие `access.granted` |
| Зависит от | Подписан на `booking.confirmed`; вызывает внешнюю систему контроля доступа |
| Нефункциональные требования | Низкая задержка проверки (< 200 мс); критичность средняя |
| Обоснование границы | Отдельная предметная область (физический доступ), свой жизненный цикл пропуска, не влияет на бронирование |

#### notification-service

| Поле | Значение |
|------|----------|
| Название | `notification-service` |
| Ответственность | Отправляет письма и SMS: подтверждение, QR-код, напоминания, истечение брони |
| Владеет данными | ИсторияОтправок, Шаблон |
| Предоставляет | Подписан на `booking.confirmed`, `booking.expired`, `payment.failed`; событие `notification.sent` |
| Зависит от | Внешний SMS/email-провайдер |
| Нефункциональные требования | Асинхронно; сбой не должен ломать основной сценарий; критичность низкая |
| Обоснование границы | Не влияет на основной сценарий, можно масштабировать и повторять доставку независимо |

Итого **5 бизнес-сервисов** (в пределах 4–7). API Gateway, Keycloak и инфраструктура в это число не входят.

#### Отвергнутый вариант разбиения

Рассматривали объединение `booking-service` и `payment-service` в один `order-service`. Отказались: оплата интегрируется с внешним шлюзом, требует отдельного аудита и возвратов, а сбой платёжного шлюза не должен блокировать создание броней. Также рассматривали отдельный `user-service`, но отказались — авторизацию закрывает Keycloak, а профиль клиента не является самостоятельной бизнес-возможностью на этом этапе.

### 3. Выбранное ПО

| Компонент | Кто использует | Обоснование |
|-----------|----------------|-------------|
| PostgreSQL (отдельная БД на сервис) | workspace, booking, payment, access | Транзакции и связи между сущностями: бронь ↔ удержание, платёж ↔ возврат; строгая схема |
| Redis | workspace, booking | Кэш расписания (чтение в 100 раз чаще записи); удержание места как ключ с TTL 15 минут |
| MongoDB | notification | Журнал отправок с разной структурой для email/SMS; гибкая схема |
| Apache Kafka | booking, payment, access, notification | События читают несколько независимых подписчиков; повторное чтение и порядок по ключу `bookingId` |
| Keycloak | Gateway | OAuth 2.0 / OpenID Connect без собственной реализации |
| Nginx (или Kong) | Вход для клиента | Маршрутизация, проверка JWT, rate limiting |
| MinIO (S3) | access | Хранение сгенерированных QR-изображений, если понадобится |

### 4. Схема взаимодействий

#### Архитектурная схема

См. `docs/architecture.png` (исходник — `docs/architecture.drawio`).

Узлы: `Клиент (web/mobile)` → `API Gateway (Nginx)` → сервисы `workspace`, `booking`, `payment`, `access`, `notification`. У каждого сервиса — своя БД (PostgreSQL/Redis/MongoDB). Отдельно — `Kafka`, `Keycloak`, внешние системы `Платёжный шлюз`, `SMS/email`, `Система контроля доступа`.

| № | Инициатор → получатель | Тип | Подпись |
|---|------------------------|-----|---------|
| 1 | Клиент → Gateway | sync | HTTPS |
| 2 | Gateway → workspace | sync | `GET /api/v1/spaces/{id}/slots` |
| 3 | Gateway → booking | sync | `POST /api/v1/bookings` |
| 4 | booking → workspace | sync | `POST /internal/v1/spaces/{id}/reserve` |
| 5 | booking → payment | sync | `POST /internal/v1/payments` |
| 6 | payment → Платёжный шлюз | sync | HTTPS |
| 7 | payment → Kafka | async | `payment.completed` / `payment.failed` |
| 8 | Kafka → booking | async | подписка на `payment.*` |
| 9 | booking → Kafka | async | `booking.confirmed` / `booking.expired` / `booking.cancelled` |
| 10 | Kafka → access | async | подписка на `booking.confirmed` |
| 11 | Kafka → notification | async | подписка на `booking.confirmed`, `booking.expired`, `payment.failed` |
| 12 | access → Система контроля доступа | sync | HTTPS |
| 13 | notification → SMS/email | sync | HTTPS |

Сплошные стрелки — sync, пунктирные — async через Kafka.

#### Диаграмма последовательности: успешный сценарий

См. `docs/sequence-booking-success.png`.

1. Клиент → Gateway: `POST /api/v1/bookings` + `Idempotency-Key`.
2. Gateway → booking: проксирует запрос.
3. booking → workspace: `POST /internal/v1/spaces/{id}/reserve` — проверить и удержать место.
4. workspace → Redis: `SET hold:{bookingId} TTL 900`.
5. workspace → booking: `200 OK`, `expiresAt`.
6. booking → payment: `POST /internal/v1/payments`.
7. payment → Платёжный шлюз: создать платёж.
8. payment → booking: `201 Created`, `paymentUrl`.
9. booking → Клиент (через Gateway): `201 Created`, `status=PENDING_PAYMENT`, `paymentUrl`.
10. Клиент оплачивает → Платёжный шлюз → payment: webhook `payment.completed`.
11. payment → Kafka: `payment.completed` (ключ `bookingId`).
12. Kafka → booking: событие.
13. booking → БД: `status=CONFIRMED`.
14. booking → Kafka: `booking.confirmed`.
15. Kafka → access: создать пропуск; Kafka → notification: отправить письмо с QR.
16. access → Kafka: `access.granted`; notification → Kafka: `notification.sent`.

#### Диаграмма последовательности: сбой оплаты (сага)

См. `docs/sequence-booking-failure.png`.

1–9 как выше, бронь в `PENDING_PAYMENT`, место удержано.
10. Платёжный шлюз → payment: `payment.failed`.
11. payment → Kafka: `payment.failed`.
12. Kafka → booking: событие.
13. booking → БД: `status=CANCELLED`.
14. booking → workspace: `POST /internal/v1/spaces/{id}/release` — компенсация, снять удержание.
15. workspace → Redis: `DEL hold:{bookingId}`.
16. booking → Kafka: `booking.cancelled`.
17. Kafka → notification: письмо об отмене.

#### Обработка сбоев

| Сбой | Поведение |
|------|-----------|
| Пользователь не оплатил за 15 минут | TTL в Redis истекает; фоновая задача booking переводит бронь в `EXPIRED` и публикует `booking.expired`; workspace освобождает место по событию |
| Оплата пришла после истечения | booking видит `EXPIRED` и публикует команду `refund.requested`; payment выполняет возврат и публикует `refund.completed` |
| Событие доставлено дважды | booking хранит обработанные `eventId` и игнорирует повтор; операции идемпотентны по `Idempotency-Key` |
| payment недоступен при создании брони | booking возвращает `503`, место не удерживается (или удержание снимается компенсацией) |
| workspace недоступен | booking возвращает `503`, бронь не создаётся; клиент может повторить с тем же `Idempotency-Key` |

### 5. Перечень событий

| Топик | Событие | Издатель | Подписчики | Схема |
|-------|---------|----------|------------|-------|
| `bookings` | `booking.created` | booking | notification | `BookingEvent` |
| `bookings` | `booking.confirmed` | booking | access, notification | `BookingEvent` |
| `bookings` | `booking.expired` | booking | workspace, notification | `BookingEvent` |
| `bookings` | `booking.cancelled` | booking | workspace, payment, notification | `BookingEvent` |
| `payments` | `payment.completed` | payment | booking | `PaymentEvent` |
| `payments` | `payment.failed` | payment | booking, notification | `PaymentEvent` |
| `payments` | `refund.completed` | payment | booking | `PaymentEvent` |
| `access` | `access.granted` | access | notification | `AccessEvent` |

Общая структура события:

```json
{
  "eventId": "3f6c2b0e-8d1a-4c57-9e2f-5a1b7c9d0e44",
  "eventType": "payment.completed",
  "schemaVersion": 1,
  "occurredAt": "2026-10-01T18:04:12Z",
  "payload": {
    "paymentId": "b2e0c7f4-1a93-4f0d-8c6e-7d25a1e9f310",
    "bookingId": "9a4d1e2c-6b7f-4a08-b3c5-0e1f2d3c4b5a",
    "amount": 900.00,
    "currency": "RUB"
  }
}
### 6. Ссылки на OpenAPI-файлы

- [workspace-service.yaml](api/workspace-service.yaml)
- [booking-service.yaml](api/booking-service.yaml)
- [payment-service.yaml](api/payment-service.yaml)
- [access-service.yaml](api/access-service.yaml)
- [notification-service.yaml](api/notification-service.yaml)




## ЛР4: Реализация микросервисов

### Реализованные сервисы
- workspace-service (порт 8001) — пространства и слоты
- payment-service (порт 8002) — платежи и возвраты
- booking-service (порт 8003) — брони, оркестратор саги
- access-service (порт 8004) — QR-пропуска
- api-gateway (порт 8000) — единая точка входа
- mock payment gateway (порт 8090) — заглушка платёжного шлюза

### Синхронные взаимодействия
- Gateway → workspace: `GET /api/v1/spaces/{id}/slots`
- booking → workspace: `POST /internal/v1/spaces/{id}/reserve`
- booking → payment: `POST /internal/v1/payments`
- booking → workspace: `POST /internal/v1/spaces/{id}/release`

### Асинхронные взаимодействия
- payment.completed / payment.failed → booking (in-memory broker)
- booking.confirmed → access
- booking.cancelled → workspace (компенсация)

### Сага
Создание брони → резерв слота → создание платежа → ожидание оплаты.
При payment.failed — статус CANCELLED, слот освобождается (компенсация).
При payment.completed — статус CONFIRMED, access-service выдаёт QR.

### Моки
- Платёжный шлюз — mocks/payment_gateway.py (порт 8090)
- Брокер — in-memory (services/common/broker.py)

### Запуск
docker compose up -d --build

### Сценарии
См. docs/demo-scenarios.md



## ЛР5: CI/CD

[![CI/CD Microservices](https://github.com/OWNER/REPO/actions/workflows/ci.yml/badge.svg)](https://github.com/OWNER/REPO/actions/workflows/ci.yml)

Пайплайн настроен в `.github/workflows/ci.yml`.

### Что делает пайплайн
- **Триггер**: push в `main` и pull request в `main`.
- **Матрица**: 5 сервисов (`workspace`, `payment`, `booking`, `access`, `gateway`) проверяются параллельно.
- **Этапы**: checkout → Python 3.11 → зависимости → проверка синтаксиса → unit-тесты → сборка Docker-образа.
- **CD**: для `booking` при push в `main` — публикация образа в GitHub Container Registry (`ghcr.io`).

### Секреты
`secrets.GITHUB_TOKEN` — встроенный, в коде не хранится.

### Проверка локально
```bash
python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))"
docker build -t test .
pytest services/ -q#   d a n i i l l a b a  
 