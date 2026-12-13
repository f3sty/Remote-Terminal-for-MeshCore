import aiosqlite


async def migrate(conn: aiosqlite.Connection) -> None:
    async with conn.execute("PRAGMA table_info(messages)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    if columns and "wire_body" not in columns:
        await conn.execute("ALTER TABLE messages ADD COLUMN wire_body TEXT")
