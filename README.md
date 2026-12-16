# 🔐 KEYVAULT — Telegram Shop Bot

Асинхронный Telegram-бот для автоматической продажи цифровых товаров (ключей, подписок, подарочных карт) с мгновенной выдачей, базой данных и встроенной админ-панелью.

**Live Demo:** [@keyvault_demo_bot](https://t.me/keyvault_demo_bot)

---

## ✨ Возможности

### Для покупателей
- **Каталог товаров** с отображением цен и актуального наличия.
- **Автовыдача ключей** сразу после подтверждения оплаты (исключена повторная выдача одного ключа).
- **Мои покупки** — история всех приобретённых товаров и ключей.
- **Поддержка** — быстрый переход к контакту администратора.

### Для администратора (`/admin`)
- 📊 **Статистика и выручка** — количество пользователей, продаж и общая сумма выручки.
- 📦 **Остатки ключей** — мониторинг наличия товаров на складе по каждой позиции.
- ➕ **Загрузка ключей** — массовое добавление новых ключей списком прямо через Telegram.
- 📢 **Рассылка клиентам** — массовая отправка сообщений всем пользователям бота.

---

## 🛠 Стек технологий

- **Python 3.10+**
- **aiogram** — асинхронный фреймворк для Telegram Bot API
- **SQLite** — лёгкая встраиваемая БД для хранения товаров, ключей, заказов и пользователей
- **python-dotenv** — хранение конфигурации и секретов в `.env`
- **systemd (Ubuntu 24.04)** — продакшн-деплой с автоперезапуском 24/7

---

## 📁 Структура проекта

```text
keyvault_shop_bot/
├── bot.py              # Основная логика бота, хэндлеры и админ-панель
├── db.py               # Работа с SQLite (инициализация таблиц, выдача ключей, статистика)
├── requirements.txt    # Зависимости проекта
├── .env.example        # Пример файла с переменными окружения
└── README.md           # Документация
```

---

## 🚀 Локальный запуск

1. **Клонируйте репозиторий:**
   ```bash
   git clone https://github.com/Greenload1/keyvault-miniapp.git
   cd keyvault-miniapp
   ```

2. **Создайте виртуальное окружение и установите зависимости:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # для Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Настройте переменные окружения:**
   Создайте файл `.env` в корне проекта:
   ```env
   BOT_TOKEN=your_telegram_bot_token
   ADMIN_ID=your_telegram_user_id
   ```

4. **Запустите бота:**
   ```bash
   python bot.py
   ```

---

## ☁️ Деплой на Linux VPS (`systemd`)

Пример юнита `/etc/systemd/system/keyvault.service` для круглосуточной работы:

```ini
[Unit]
Description=KEYVAULT Telegram Shop Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/keyvault
ExecStart=/root/keyvault/venv/bin/python /root/keyvault/bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Активация службы:
```bash
systemctl daemon-reload
systemctl enable keyvault
systemctl start keyvault
```

---

## 📬 Контакты

Открыт к заказам на разработку Telegram-ботов под ключ (магазины, CRM-интеграции, платёжные системы, автоматизация бизнеса).
