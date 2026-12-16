import json
import aiosqlite

DB_PATH = "shop.db"

DEMO_KEYS = {
    "spotify_1m": [f"SPOTIFY-PREM-2026-{i:04d}" for i in range(1001, 1006)],
    "netflix_1m": [f"NETFLIX-4K-ACC-{i:04d}:pass{i}" for i in range(2001, 2006)],
    "chatgpt_1m": [f"GPT-PLUS-KEY-{i:04d}" for i in range(3001, 3006)],
    "discord_1m": [f"DISCORD-NITRO-{i:04d}" for i in range(4001, 4006)],
    "steam_1000": [f"STEAM-1000R-{i:04d}-XXXX" for i in range(5001, 5006)],
    "psplus_1m": [f"PSPLUS-EXTRA-{i:04d}" for i in range(6001, 6006)],
}


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT,
                username TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS stock_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id TEXT NOT NULL,
                key_value TEXT NOT NULL,
                is_sold INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                client_name TEXT,
                items_json TEXT NOT NULL,
                total_amount INTEGER NOT NULL,
                status TEXT DEFAULT 'pending',
                delivered_keys TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Загружаем демо-ключи, если склад пустой
        async with db.execute("SELECT COUNT(*) FROM stock_keys") as cursor:
            count = (await cursor.fetchone())[0]
        if count == 0:
            for prod_id, keys in DEMO_KEYS.items():
                for k in keys:
                    await db.execute(
                        "INSERT INTO stock_keys (product_id, key_value) VALUES (?, ?)",
                        (prod_id, k),
                    )
        await db.commit()


async def add_user(user_id: int, full_name: str, username: str | None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO users (user_id, full_name, username) VALUES (?, ?, ?)",
            (user_id, full_name, username or ""),
        )
        await db.commit()


async def create_order(user_id: int, client_name: str, items: list, total_amount: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO orders (user_id, client_name, items_json, total_amount) VALUES (?, ?, ?, ?)",
            (user_id, client_name, json.dumps(items, ensure_ascii=False), total_amount),
        )
        await db.commit()
        return cursor.lastrowid


async def get_order(order_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id, user_id, client_name, items_json, total_amount, status FROM orders WHERE id = ?",
            (order_id,),
        ) as cursor:
            return await cursor.fetchone()


async def fulfill_order(order_id: int) -> list[tuple[str, str]]:
    """Списывает ключи со склада и помечает заказ оплаченным."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT items_json FROM orders WHERE id = ?", (order_id,)
        ) as cursor:
            row = await cursor.fetchone()
        if not row:
            return []

        items = json.loads(row[0])
        delivered = []

        for item in items:
            prod_id = item["id"]
            title = item["title"]
            qty = int(item["qty"])

            async with db.execute(
                "SELECT id, key_value FROM stock_keys WHERE product_id = ? AND is_sold = 0 LIMIT ?",
                (prod_id, qty),
            ) as cur:
                rows = await cur.fetchall()

            for key_id, key_val in rows:
                await db.execute("UPDATE stock_keys SET is_sold = 1 WHERE id = ?", (key_id,))
                delivered.append((title, key_val))

            # Если ключей на складе не хватило, помечаем для ручной выдачи
            for _ in range(qty - len(rows)):
                delivered.append((title, "⏳ Ключ будет выдан менеджером в течение 5 минут"))

        await db.execute(
            "UPDATE orders SET status = 'paid', delivered_keys = ? WHERE id = ?",
            (json.dumps(delivered, ensure_ascii=False), order_id),
        )
        await db.commit()
        return delivered


async def get_user_orders(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id, total_amount, delivered_keys, created_at FROM orders WHERE user_id = ? AND status = 'paid' ORDER BY id DESC LIMIT 10",
            (user_id,),
        ) as cursor:
            return await cursor.fetchall()


async def get_stock_summary():
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT product_id, COUNT(*) FROM stock_keys WHERE is_sold = 0 GROUP BY product_id"
        ) as cursor:
            return dict(await cursor.fetchall())


async def add_keys(product_id: str, keys: list[str]) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        for k in keys:
            await db.execute(
                "INSERT INTO stock_keys (product_id, key_value) VALUES (?, ?)",
                (product_id, k),
            )
        await db.commit()
        return len(keys)


async def get_stats():
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as c:
            users_count = (await c.fetchone())[0]
        async with db.execute("SELECT COUNT(*), COALESCE(SUM(total_amount), 0) FROM orders WHERE status = 'paid'") as c:
            orders_count, revenue = await c.fetchone()
        return users_count, orders_count, revenue

async def get_all_user_ids() -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]