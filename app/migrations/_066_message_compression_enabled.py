import aiosqlite


async def migrate(conn: aiosqlite.Connection) -> None:
    async with conn.execute("PRAGMA table_info(app_settings)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    if columns and "message_compression_enabled" not in columns:
        await conn.execute(
            "ALTER TABLE app_settings ADD COLUMN message_compression_enabled INTEGER NOT NULL DEFAULT 0"
        )
