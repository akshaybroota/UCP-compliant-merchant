"""SQLite persistence for checkout sessions and orders (Harry's Book Store)."""

from __future__ import annotations

import json

import aiosqlite

DB_PATH = "bookstore.db"


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS checkout_sessions (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                data JSON NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                checkout_id TEXT NOT NULL,
                status TEXT NOT NULL,
                data JSON NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)
        await db.commit()


async def save_checkout(checkout_id: str, status: str, data: dict) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO checkout_sessions (id, status, data)
               VALUES (?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 status = excluded.status,
                 data = excluded.data,
                 updated_at = datetime('now')""",
            (checkout_id, status, json.dumps(data)),
        )
        await db.commit()


async def get_checkout(checkout_id: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT data FROM checkout_sessions WHERE id = ?", (checkout_id,)
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return json.loads(row[0])


async def save_order(order_id: str, checkout_id: str, status: str, data: dict) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO orders (id, checkout_id, status, data)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 status = excluded.status,
                 data = excluded.data,
                 updated_at = datetime('now')""",
            (order_id, checkout_id, status, json.dumps(data)),
        )
        await db.commit()


async def get_order(order_id: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT data FROM orders WHERE id = ?", (order_id,)
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return json.loads(row[0])
