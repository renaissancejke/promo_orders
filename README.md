# Promo Orders

Django REST API для создания заказов с поддержкой промокодов.

## Возможности

- Создание заказов с одним или несколькими товарами
- Применение промокода при оформлении заказа с полной валидацией:
  - Промокод должен существовать
  - Промокод не должен быть просрочен
  - Промокод не должен превышать лимит использований
  - Один пользователь не может использовать один промокод дважды
  - Промокод может быть ограничен определённой категорией товаров
  - Товары, исключённые из акций, никогда не получают скидку
- Атомарное создание заказа — ничего не сохраняется, если хотя бы один шаг валидации не прошёл
- Защита от гонки условий при одновременном использовании промокода через `SELECT FOR UPDATE`

---

## Структура проекта

```
promo_orders/
├── config/                  # Настройки Django, URLs, WSGI
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── orders/                  # Основное приложение
│   ├── models.py            # Доменные модели
│   ├── exceptions.py        # Доменные исключения
│   ├── services.py          # Бизнес-логика (создание заказа, расчёт скидок)
│   ├── serializers.py       # DRF-сериализаторы для входных и выходных данных
│   ├── views.py             # Тонкий API-обработчик
│   ├── urls.py
│   ├── admin.py
│   ├── management/
│   │   └── commands/
│   │       └── seed_data.py # Заполнение БД тестовыми данными
│   └── tests/
│       ├── test_models.py   # Тесты ограничений БД
│       ├── test_services.py # Юнит-тесты бизнес-логики
│       └── test_views.py    # Интеграционные HTTP-тесты
├── manage.py
├── requirements.txt
├── .env.example
└── README.md
```

---

## Быстрый старт

### 1. Клонировать репозиторий и настроить окружение

```bash
git clone <repo-url>
cd promo_orders

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 2. Настроить переменные окружения

```bash
cp .env.example .env
```

Сгенерировать `SECRET_KEY`:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Вставить результат в `.env`. Остальные параметры подходят для локальной разработки без изменений.

### 3. Применить миграции и заполнить тестовыми данными

```bash
python manage.py migrate
python manage.py seed_data
```

Команда `seed_data` создаёт:

| Сущность | Данные |
|----------|--------|
| Пользователи | `alice`, `bob`, `charlie` (пароль: `password`) |
| Категории | Electronics, Clothing, Food |
| Товары | Laptop (1200), Smartphone (800), Headphones (150), T-Shirt (25), Jeans (60), Luxury Watch (5000, **исключён из акций**), Organic Coffee (15), Limited-Edition Sneakers (300, **исключён из акций**) |
| Промокоды | `SUMMER2025` (10%, все категории), `TECH20` (20%, только Electronics), `EXPIRED` (просрочен), `MAXEDOUT` (лимит исчерпан) |

### 4. Запустить сервер разработки

```bash
python manage.py runserver
```

---

## API

### `POST /api/orders/`

Создать новый заказ.

**Тело запроса**

```json
{
  "user_id": 1,
  "goods": [
    { "good_id": 1, "quantity": 2 }
  ],
  "promo_code": "SUMMER2025"
}
```

Поле `promo_code` необязательно.

**Успешный ответ — `201 Created`**

```json
{
  "user_id": 1,
  "order_id": 1,
  "goods": [
    {
      "good_id": 1,
      "quantity": 2,
      "price": "1200.00",
      "discount": "0.100",
      "total": "2160.00"
    }
  ],
  "price": "2400.00",
  "discount": "0.100",
  "total": "2160.00"
}
```

**Ответ с ошибкой — `400 Bad Request`**

```json
{ "error": "Promo code has expired." }
```

или при ошибке валидации входных данных:

```json
{ "errors": { "goods": ["This list may not be empty."] } }
```

### Примеры запросов

```bash
# Без промокода
curl -X POST http://127.0.0.1:8000/api/orders/ \
  -H "Content-Type: application/json" \
  -d '{"user_id": 1, "goods": [{"good_id": 1, "quantity": 1}]}'

# С SUMMER2025 — 10% на всё
curl -X POST http://127.0.0.1:8000/api/orders/ \
  -H "Content-Type: application/json" \
  -d '{"user_id": 1, "goods": [{"good_id": 1, "quantity": 1}], "promo_code": "SUMMER2025"}'

# С TECH20 — 20% только на Electronics, смешанная корзина
curl -X POST http://127.0.0.1:8000/api/orders/ \
  -H "Content-Type: application/json" \
  -d '{"user_id": 2, "goods": [{"good_id": 1, "quantity": 1}, {"good_id": 4, "quantity": 2}], "promo_code": "TECH20"}'

# Просроченный промокод → 400
curl -X POST http://127.0.0.1:8000/api/orders/ \
  -H "Content-Type: application/json" \
  -d '{"user_id": 1, "goods": [{"good_id": 1, "quantity": 1}], "promo_code": "EXPIRED"}'
```

**PowerShell (Windows):**

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/orders/" `
  -Method POST `
  -ContentType "application/json" `
  -Body '{"user_id": 1, "goods": [{"good_id": 1, "quantity": 1}], "promo_code": "SUMMER2025"}'
```

---

## Запуск тестов

```bash
python manage.py test orders
```

С подробным выводом:

```bash
python manage.py test orders --verbosity=2
```

---

## Архитектурные решения

### Сервисный слой (`services.py`)

Вся бизнес-логика находится в `services.py`, полностью отделённом от HTTP-слоя. Обработчик (view) лишь принимает запрос и делегирует работу функции `create_order()`. Это упрощает тестирование без запуска HTTP-стека и позволяет переиспользовать логику — например, из Celery-задачи или management-команды.

### Атомарные транзакции и `SELECT FOR UPDATE`

Создание заказа целиком обёрнуто в `transaction.atomic()`: валидация, создание позиций, запись использования промокода и обновление счётчика выполняются как единая операция. Строка промокода читается через `select_for_update()`, что исключает одновременное прохождение проверки лимита несколькими запросами.

### Расчёт скидки

Скидка применяется на уровне **каждой позиции**. Если промокод ограничен категорией или товар исключён из акций — скидка для этой позиции равна нулю. Поле `discount` на уровне заказа отражает **эффективную (взвешенную) ставку**: сумма скидки ÷ сумма без скидки. При смешанной корзине это значение будет меньше номинала промокода.

### Снапшоты цен

Поля `price`, `discount` и `total` сохраняются в `Order` и `OrderItem` в момент создания. История заказов остаётся корректной даже при последующем изменении цен на товары или условий промокодов.

### Двойная защита уникальности использования промокода

Ограничение `UniqueConstraint(user, promo_code)` работает одновременно на уровне приложения (проверка в сервисе) и на уровне базы данных, обеспечивая защиту от любых краевых случаев, при которых запрос мог бы миновать сервисный слой.