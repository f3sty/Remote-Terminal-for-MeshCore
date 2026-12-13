import aiosqlite

from app.message_compression import decode_legacy_message_text


async def migrate(conn: aiosqlite.Connection) -> None:
    """Recover incoming messages stored before compression was recognized."""
    async with conn.execute("PRAGMA table_info(messages)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    if not {"id", "text", "type", "txt_type", "outgoing", "sender_name", "wire_body"} <= columns:
        return

    async with conn.execute(
        """
        SELECT id, text, type, sender_name FROM messages
        WHERE outgoing = 0 AND wire_body IS NULL AND (
            (type = 'CHAN' AND (text GLOB '*: s:*' OR text GLOB '*: s2:*'))
            OR ((type = 'CHAN' OR (type = 'PRIV' AND txt_type IN (0, 2)))
                AND (text GLOB 's:*' OR text GLOB 's2:*'))
        )
        """
    ) as cursor:
        candidates = await cursor.fetchall()

    updates = []
    for message_id, text, msg_type, sender_name in candidates:
        decoded, wire_body = decode_legacy_message_text(
            text, channel=msg_type == "CHAN", sender_name=sender_name
        )
        if wire_body is not None:
            updates.append((decoded, wire_body, message_id))

    # Preserve both IDs and their packet/path links if the plaintext dedup key
    # already exists. Such rows are decoded when read instead.
    if updates:
        await conn.executemany(
            "UPDATE OR IGNORE messages SET text = ?, wire_body = ? WHERE id = ?", updates
        )
