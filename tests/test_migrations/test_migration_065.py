import aiosqlite
import pytest

from app.migrations import get_version, run_migrations
from app.migrations._064_repeater_neighbors import migrate as migrate_repeater_neighbors


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "has_neighbors, has_wire_body", [(True, False), (False, True), (True, True)]
)
async def test_upgrade_from_version_64(has_neighbors: bool, has_wire_body: bool) -> None:
    async with aiosqlite.connect(":memory:") as conn:
        await conn.execute("CREATE TABLE contacts (public_key TEXT PRIMARY KEY)")
        await conn.execute("CREATE TABLE messages (text TEXT NOT NULL)")
        await conn.execute("INSERT INTO messages (text) VALUES ('old message')")
        if has_wire_body:
            await conn.execute("ALTER TABLE messages ADD COLUMN wire_body TEXT")
            await conn.execute("UPDATE messages SET wire_body = 's:compressed'")
        neighbor = ("repeater", "neighbor", 4.5, 100, 101)
        neighbor_insert = (
            "INSERT INTO repeater_neighbors "
            "(public_key, neighbor_prefix, snr, last_heard_at, updated_at) VALUES (?, ?, ?, ?, ?)"
        )
        if has_neighbors:
            await migrate_repeater_neighbors(conn)
            await conn.execute(neighbor_insert, neighbor)
        await conn.execute("PRAGMA user_version = 64")
        await conn.commit()

        await run_migrations(conn)
        assert await get_version(conn) >= 65

        async with conn.execute("SELECT text, wire_body FROM messages") as cursor:
            assert await cursor.fetchall() == [
                ("old message", "s:compressed" if has_wire_body else None)
            ]
        if not has_neighbors:
            await conn.execute(neighbor_insert, neighbor)
        async with conn.execute(
            "SELECT public_key, neighbor_prefix, snr, last_heard_at, updated_at FROM repeater_neighbors"
        ) as cursor:
            assert await cursor.fetchall() == [neighbor]
