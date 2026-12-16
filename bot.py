import asyncio
import json
import logging
import os
from datetime import datetime

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from dotenv import load_dotenv

import db

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
PAYMENT_TOKEN = os.getenv("PAYMENT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://greenload1.github.io/keyvault-miniapp/")
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shop.db")

if not BOT_TOKEN or not PAYMENT_TOKEN:
    raise ValueError("Проверь BOT_TOKEN и PAYMENT_TOKEN в файле .env")

PRODUCT_NAMES = {
    "spotify_1m": "🎧 Spotify Premium (1 мес)",
    "netflix_1m": "🎬 Netflix Premium (1 мес)",
    "chatgpt_1m": "🤖 ChatGPT Plus (1 мес)",
    "discord_1m": "💬 Discord Nitro (1 мес)",
    "steam_1000": "🎮 Steam 1 000 ₽",
    "psplus_1m": "🕹️ PS Plus Extra (1 мес)",
}

PRODUCT_PRICES = {
    "spotify_1m": 390,
    "netflix_1m": 690,
    "chatgpt_1m": 2190,
    "discord_1m": 590,
    "steam_1000": 1090,
    "psplus_1m": 1490,
}

PROMOS = {
    "KEY10": 10,
    "VIP20": 20,
}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


class AddKeysFSM(StatesGroup):
    product_id = State()
    keys_text = State()


class BroadcastFSM(StatesGroup):
    message = State()


def main_menu_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛍 Открыть магазин KEYVAULT", web_app=WebAppInfo(url=WEBAPP_URL))],
            [KeyboardButton(text="📦 Мои покупки"), KeyboardButton(text="💬 Поддержка")],
        ],
        resize_keyboard=True,
    )


def admin_kb():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📊 Статистика и выручка", callback_data="adm_stats")],
            [InlineKeyboardButton(text="📦 Остатки ключей", callback_data="adm_stock")],
            [InlineKeyboardButton(text="➕ Загрузить ключи", callback_data="adm_add_keys")],
            [InlineKeyboardButton(text="📢 Рассылка клиентам", callback_data="adm_broadcast")],
            [InlineKeyboardButton(text="💾 Скачать бэкап БД", callback_data="adm_backup")],
        ]
    )


# --- БЭКАП БАЗЫ ДАННЫХ ---
async def send_db_backup(chat_id: int, auto: bool = False):
    if not os.path.exists(DB_PATH):
        if not auto:
            await bot.send_message(chat_id, "⚠️ Файл базы данных shop.db не найден.")
        return

    date_str = datetime.now().strftime("%Y-%m-%d_%H-%M")
    backup_file = FSInputFile(DB_PATH, filename=f"keyvault_backup_{date_str}.db")
    caption = (
        f"💾 Автоматический бэкап базы данных ({date_str})"
        if auto
        else f"💾 Резервная копия базы данных ({date_str})"
    )
    await bot.send_document(chat_id=chat_id, document=backup_file, caption=caption)


async def daily_backup_task():
    while True:
        await asyncio.sleep(86400)  # 24 часа
        if ADMIN_ID:
            try:
                await send_db_backup(ADMIN_ID, auto=True)
            except Exception as e:
                logging.error(f"Ошибка автобэкапа БД: {e}")


# --- КЛИЕНТСКАЯ ЧАСТЬ ---
@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await db.add_user(message.from_user.id, message.from_user.full_name, message.from_user.username)
    await message.answer(
        f"Привет, {message.from_user.first_name}! 👋\n\n"
        "Добро пожаловать в <b>KEYVAULT</b> — маркет цифровых товаров с мгновенной автовыдачей 24/7.\n\n"
        "🎁 Промокод на первый заказ: <code>KEY10</code> (−10%)\n\n"
        "👇 Нажми <b>«🛍 Открыть магазин KEYVAULT»</b> ниже, чтобы открыть витрину:",
        reply_markup=main_menu_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "💬 Поддержка")
async def support_info(message: types.Message):
    await message.answer(
        "💬 <b>Поддержка KEYVAULT</b>\n\n"
        "Если возник вопрос по активации ключа или заказу — напишите менеджеру: @keyvault_support\n"
        "Среднее время ответа: 5 минут.",
        parse_mode="HTML",
    )


@dp.message(F.text == "📦 Мои покупки")
async def my_purchases(message: types.Message):
    orders = await db.get_user_orders(message.from_user.id)
    if not orders:
        await message.answer("У вас пока нет оплаченных покупок.")
        return

    for order_id, total, keys_json, created_at in orders:
        delivered = json.loads(keys_json) if keys_json else []
        lines = [f"• <b>{title}</b>: <code>{val}</code>" for title, val in delivered]
        await message.answer(
            f"🧾 <b>Заказ #{order_id}</b> ({total:,} ₽)\n"
            f"{chr(10).join(lines)}".replace(",", " "),
            parse_mode="HTML",
        )


# --- ПРИЕМ КОРЗИНЫ ИЗ MINI APP И ОПЛАТА ---
@dp.message(F.web_app_data)
async def handle_webapp_data(message: types.Message):
    try:
        data = json.loads(message.web_app_data.data)
        raw_items = data.get("items", [])
        promo_code = (data.get("promo") or "").strip().upper()
    except Exception:
        await message.answer("Не удалось прочитать данные корзины. Попробуйте еще раз.")
        return

    if not raw_items:
        await message.answer("Корзина пуста.")
        return

    # Серверный пересчет цен (защита от подмены на фронтенде)
    verified_items = []
    subtotal = 0
    prices = []
    desc_lines = []

    for item in raw_items:
        pid = item.get("id")
        qty = int(item.get("qty", 0))
        if pid in PRODUCT_PRICES and qty > 0:
            unit_price = PRODUCT_PRICES[pid]
            title = item.get("title", PRODUCT_NAMES.get(pid, pid))
            line_sum = unit_price * qty
            subtotal += line_sum
            verified_items.append({"id": pid, "title": title, "price": unit_price, "qty": qty})
            prices.append(LabeledPrice(label=f"{title} × {qty}", amount=line_sum * 100))
            desc_lines.append(f"{title} × {qty}")

    if not verified_items or subtotal <= 0:
        await message.answer("Корзина пуста.")
        return

    discount = 0
    if promo_code in PROMOS:
        discount_pct = PROMOS[promo_code]
        discount = round(subtotal * discount_pct / 100)
        if discount > 0:
            prices.append(
                LabeledPrice(
                    label=f"Промокод {promo_code} (−{discount_pct}%)",
                    amount=-discount * 100,
                )
            )
            desc_lines.append(f"промокод {promo_code} (−{discount_pct}%)")

    total = max(subtotal - discount, 1)

    order_id = await db.create_order(
        user_id=message.from_user.id,
        client_name=message.from_user.full_name,
        items=verified_items,
        total_amount=total,
    )

    await message.answer_invoice(
        title=f"Заказ #{order_id} в KEYVAULT",
        description="Состав заказа: " + ", ".join(desc_lines),
        payload=f"order_{order_id}",
        provider_token=PAYMENT_TOKEN,
        currency="RUB",
        prices=prices,
    )


@dp.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: types.PreCheckoutQuery):
    await pre_checkout_query.answer(ok=True)


@dp.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    payload = message.successful_payment.invoice_payload
    order_id = int(payload.split("_", 1)[1])
    total_rub = message.successful_payment.total_amount // 100

    delivered = await db.fulfill_order(order_id)
    keys_text = "\n".join([f"🔑 <b>{title}</b>:\n<code>{val}</code>" for title, val in delivered])

    await message.answer(
        f"✅ <b>Оплата прошла успешно!</b> (Заказ #{order_id})\n\n"
        f"Ваши цифровые товары:\n{keys_text}\n\n"
        "Нажмите на ключ, чтобы скопировать его. Все покупки также сохранены в разделе «📦 Мои покупки».",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )

    try:
        await bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                f"💰 <b>Новая продажа #{order_id}</b>\n\n"
                f"👤 Покупатель: {message.from_user.full_name}\n"
                f"💵 Сумма: <b>{total_rub:,} ₽</b>\n"
                f"📦 Выдано позиций: {len(delivered)}"
            ).replace(",", " "),
            parse_mode="HTML",
        )
    except Exception as e:
        logging.error(f"Ошибка уведомления админу: {e}")


# --- АДМИН-ПАНЕЛЬ (/admin) ---
@dp.message(Command("admin"))
async def admin_panel(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    await state.clear()
    await message.answer(
        "⚙️ <b>Админ-панель KEYVAULT</b>\n\nВыберите раздел:",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "adm_stats")
async def adm_stats(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    users_count, orders_count, revenue = await db.get_stats()
    await callback.message.edit_text(
        "📊 <b>Статистика KEYVAULT</b>\n\n"
        f"👥 Пользователей: <b>{users_count}</b>\n"
        f"🧾 Оплаченных заказов: <b>{orders_count}</b>\n"
        f"💰 Общая выручка: <b>{revenue:,} ₽</b>".replace(",", " "),
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@dp.callback_query(F.data == "adm_stock")
async def adm_stock(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    stock = await db.get_stock_summary()
    lines = [
        f"• {name}: <b>{stock.get(pid, 0)} шт.</b>"
        for pid, name in PRODUCT_NAMES.items()
    ]
    await callback.message.edit_text(
        "📦 <b>Остатки ключей на складе:</b>\n\n" + "\n".join(lines),
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@dp.callback_query(F.data == "adm_add_keys")
async def adm_add_keys_choose(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=name, callback_data=f"addk_{pid}")]
            for pid, name in PRODUCT_NAMES.items()
        ]
    )
    await state.set_state(AddKeysFSM.product_id)
    await callback.message.edit_text("Выберите товар, для которого загружаем ключи:", reply_markup=kb)
    await callback.answer()


@dp.callback_query(AddKeysFSM.product_id, F.data.startswith("addk_"))
async def adm_add_keys_input(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    pid = callback.data.split("_", 1)[1]
    await state.update_data(product_id=pid)
    await state.set_state(AddKeysFSM.keys_text)
    await callback.message.edit_text(
        f"Отправьте новые ключи для <b>{PRODUCT_NAMES[pid]}</b> (каждый ключ с новой строки):",
        parse_mode="HTML",
    )
    await callback.answer()


@dp.message(AddKeysFSM.keys_text)
async def adm_add_keys_save(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    data = await state.get_data()
    keys = [line.strip() for line in (message.text or "").splitlines() if line.strip()]
    if not keys:
        await message.answer("Не увидел ключей. Отправьте текстом.")
        return

    added = await db.add_keys(data["product_id"], keys)
    await state.clear()
    await message.answer(
        f"✅ Загружено ключей для <b>{PRODUCT_NAMES[data['product_id']]}</b>: <b>{added} шт.</b>",
        reply_markup=main_menu_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "adm_backup")
async def adm_backup(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.answer("Отправляю бэкап...")
    try:
        await send_db_backup(callback.from_user.id, auto=False)
    except Exception as e:
        logging.error(f"Ошибка ручного бэкапа БД: {e}")
        await callback.message.answer(f"⚠️ Не удалось отправить бэкап: {e}")


# --- РАССЫЛКА КЛИЕНТАМ ---
@dp.callback_query(F.data == "adm_broadcast")
async def adm_broadcast_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    await state.set_state(BroadcastFSM.message)
    await callback.message.edit_text(
        "📢 <b>Рассылка по базе клиентов</b>\n\n"
        "Отправьте сообщение (текст или фото с подписью), которое нужно разослать всем пользователям.\n"
        "Для отмены отправьте /admin.",
        parse_mode="HTML",
    )
    await callback.answer()


@dp.message(BroadcastFSM.message)
async def adm_broadcast_send(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    await state.clear()
    user_ids = await db.get_all_user_ids()
    sent, failed = 0, 0

    for uid in user_ids:
        try:
            await message.copy_to(chat_id=uid)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)

    await message.answer(
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"📨 Доставлено: <b>{sent}</b>\n"
        f"⚠️ Ошибок (заблокировали бота): <b>{failed}</b>",
        reply_markup=admin_kb(),
        parse_mode="HTML",
    )


async def main():
    await db.init_db()
    backup_task = asyncio.create_task(daily_backup_task())
    print("Магазин KEYVAULT (Mini App + Промокоды + Рассылка + Автобэкап) запущен! Нажмите Ctrl+C для остановки.")
    try:
        await dp.start_polling(bot)
    finally:
        backup_task.cancel()


if __name__ == "__main__":
    asyncio.run(main())
