import pytest

from app.channel_constants import PUBLIC_CHANNEL_KEY
from app.migrations import run_migrations, set_version
from app.repository import MessageRepository


@pytest.mark.asyncio
async def test_recovers_stored_smaz_messages_in_chat_and_search(test_db, client):
    examples = [
        (
            "s:/kkjCrsmFh5N8LQKu0ENtQRsPgMmLCwks2xKbBcveyVfvxAtDVs7Eg==",
            "It should still show the same stuff, sometimes it misses them though",
        ),
        (
            "s:/kTtN1OuAPkjs2wAO09aV4YC+iNnewv+aqQjXEQC/j8=",
            "Did anyone get some garbled text from me just before?",
        ),
        (
            "s:/k8GEiT+SQA735J1LTwhpms4dSmOMMoCbnmx7GAh0CcKbm55/k0EU1zuCGFJGv4nI4EKPIlHWt+KWtogTtz+Pw==",
            "Ooh, I got a compression icon on that one.. but no repeats... "
            "Maybe client can't display both bits of info?",
        ),
    ]
    dm_key = "aa" * 32
    channel_wire, channel_plain = examples[0]
    channel_id = await MessageRepository.create(
        msg_type="CHAN",
        conversation_key=PUBLIC_CHANNEL_KEY,
        text=f"s: {channel_wire}",
        sender_name="s",
        sender_timestamp=100,
        received_at=100,
    )
    assert (
        await MessageRepository.create(
            msg_type="CHAN",
            conversation_key=PUBLIC_CHANNEL_KEY,
            text=f"s: {channel_plain}",
            sender_name="s",
            sender_timestamp=100,
            received_at=100,
        )
        is not None
    )  # Same dedup key after decoding; keep both rows.
    dm_wire, dm_plain = examples[1]
    dm_id = await MessageRepository.create(
        msg_type="PRIV",
        conversation_key=dm_key,
        text=dm_wire,
        sender_timestamp=101,
        received_at=101,
        txt_type=2,
    )
    bare_wire, bare_plain = examples[2]
    bare_id = await MessageRepository.create(
        msg_type="CHAN",
        conversation_key=PUBLIC_CHANNEL_KEY,
        text=bare_wire,
        sender_timestamp=102,
        received_at=102,
    )
    malformed_id = await MessageRepository.create(
        msg_type="CHAN",
        conversation_key=PUBLIC_CHANNEL_KEY,
        text="Alice: s:!invalid!",
        sender_timestamp=103,
        received_at=103,
    )

    await set_version(test_db.conn, 66)
    assert await run_migrations(test_db.conn) == 1
    await test_db.conn.commit()

    response = await client.get("/api/messages")
    assert response.status_code == 200
    messages = {message["id"]: message for message in response.json()}
    for message_id, expected in (
        (channel_id, f"s: {channel_plain}"),
        (dm_id, dm_plain),
        (bare_id, bare_plain),
    ):
        assert messages[message_id]["text"] == expected
        assert messages[message_id]["compression_used"] == "smaz"
        assert "wire_body" not in messages[message_id]
    assert messages[malformed_id]["text"] == "Alice: s:!invalid!"
    assert messages[malformed_id]["compression_used"] == "none"

    response = await client.get("/api/messages", params={"q": "garbled text"})
    assert response.status_code == 200
    assert [message["id"] for message in response.json()] == [dm_id]
