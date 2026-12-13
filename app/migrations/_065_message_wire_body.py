import aiosqlite

from app.migrations._064_repeater_neighbors import migrate as ensure_repeater_neighbors


async def migrate(conn: aiosqlite.Connection) -> None:
    # Both changes originally used version 64 on separate branches. A database
    # already at 64 may have skipped either one when those branches merged.
    async with conn.execute("PRAGMA table_info(messages)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    if columns and "wire_body" not in columns:
        await conn.execute("ALTER TABLE messages ADD COLUMN wire_body TEXT")
    await ensure_repeater_neighbors(conn)
