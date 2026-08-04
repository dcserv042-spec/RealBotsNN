import aiosqlite
from config import DATABASE_PATH, OWNER_ID

async def init_db():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                balance REAL DEFAULT 0,
                earned REAL DEFAULT 0,
                successful_numbers INTEGER DEFAULT 0,
                is_blocked INTEGER DEFAULT 0,
                is_admin INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                phone TEXT,
                status TEXT DEFAULT 'waiting',
                admin_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS withdrawals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount REAL,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        # Default price
        await db.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('price', '5')"
        )
        # Ensure owner is admin
        if OWNER_ID:
            await db.execute(
                "INSERT OR IGNORE INTO users (user_id, username, is_admin) VALUES (?, ?, 1)",
                (OWNER_ID, "owner")
            )
            await db.execute(
                "UPDATE users SET is_admin = 1 WHERE user_id = ?",
                (OWNER_ID,)
            )
        await db.commit()


async def get_user(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cursor:
            return await cursor.fetchone()


async def ensure_user(user_id: int, username: str | None):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        user = await get_user(user_id)
        if not user:
            is_admin = 1 if user_id == OWNER_ID else 0
            await db.execute(
                "INSERT INTO users (user_id, username, is_admin) VALUES (?, ?, ?)",
                (user_id, username or "", is_admin)
            )
            await db.commit()
        else:
            if username and user["username"] != username:
                await db.execute(
                    "UPDATE users SET username = ? WHERE user_id = ?",
                    (username, user_id)
                )
                await db.commit()
        return await get_user(user_id)


async def is_blocked(user_id: int) -> bool:
    user = await get_user(user_id)
    return bool(user and user["is_blocked"])


async def is_admin(user_id: int) -> bool:
    if user_id == OWNER_ID:
        return True
    user = await get_user(user_id)
    return bool(user and user["is_admin"])


async def is_owner(user_id: int) -> bool:
    return user_id == OWNER_ID


async def get_price() -> float:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT value FROM settings WHERE key = 'price'"
        ) as cursor:
            row = await cursor.fetchone()
            return float(row[0]) if row else 5.0


async def set_price(price: float):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('price', ?)",
            (str(price),)
        )
        await db.commit()


async def update_balance(user_id: int, amount: float):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, user_id)
        )
        await db.commit()


async def set_balance(user_id: int, amount: float):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET balance = ? WHERE user_id = ?",
            (amount, user_id)
        )
        await db.commit()


async def add_earned(user_id: int, amount: float):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET earned = earned + ?, successful_numbers = successful_numbers + 1, balance = balance + ? WHERE user_id = ?",
            (amount, amount, user_id)
        )
        await db.commit()


async def get_all_users():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE user_id != 0 ORDER BY user_id"
        ) as cursor:
            return await cursor.fetchall()


async def get_admins():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE is_admin = 1 OR user_id = ? ORDER BY user_id",
            (OWNER_ID,)
        ) as cursor:
            return await cursor.fetchall()


async def set_admin(user_id: int, value: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET is_admin = ? WHERE user_id = ?",
            (value, user_id)
        )
        await db.commit()


async def block_user(user_id: int, value: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET is_blocked = ? WHERE user_id = ?",
            (value, user_id)
        )
        await db.commit()


async def add_to_queue(user_id: int, phone: str) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO queue (user_id, phone, status) VALUES (?, ?, 'waiting')",
            (user_id, phone)
        )
        await db.commit()
        return cursor.lastrowid


async def get_queue():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT q.*, u.username FROM queue q JOIN users u ON q.user_id = u.user_id WHERE q.status = 'waiting' ORDER BY q.created_at"
        ) as cursor:
            return await cursor.fetchall()


async def get_queue_count() -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM queue WHERE status = 'waiting'"
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_queue_item(queue_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT q.*, u.username FROM queue q JOIN users u ON q.user_id = u.user_id WHERE q.id = ?",
            (queue_id,)
        ) as cursor:
            return await cursor.fetchone()


async def update_queue_status(queue_id: int, status: str, admin_id: int | None = None):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        if admin_id is not None:
            await db.execute(
                "UPDATE queue SET status = ?, admin_id = ? WHERE id = ?",
                (status, admin_id, queue_id)
            )
        else:
            await db.execute(
                "UPDATE queue SET status = ? WHERE id = ?",
                (status, queue_id)
            )
        await db.commit()


async def get_active_by_admin(admin_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT q.*, u.username FROM queue q JOIN users u ON q.user_id = u.user_id WHERE q.admin_id = ? AND q.status IN ('taken', 'code_requested') ORDER BY q.created_at DESC LIMIT 1",
            (admin_id,)
        ) as cursor:
            return await cursor.fetchone()


async def create_withdrawal(user_id: int, amount: float) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO withdrawals (user_id, amount) VALUES (?, ?)",
            (user_id, amount)
        )
        await db.commit()
        return cursor.lastrowid


async def get_pending_withdrawals():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT w.*, u.username FROM withdrawals w JOIN users u ON w.user_id = u.user_id WHERE w.status = 'pending' ORDER BY w.created_at"
        ) as cursor:
            return await cursor.fetchall()


async def update_withdrawal(wid: int, status: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE withdrawals SET status = ? WHERE id = ?",
            (status, wid)
        )
        await db.commit()


async def get_withdrawal(wid: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT w.*, u.username FROM withdrawals w JOIN users u ON w.user_id = u.user_id WHERE w.id = ?",
            (wid,)
        ) as cursor:
            return await cursor.fetchone()
