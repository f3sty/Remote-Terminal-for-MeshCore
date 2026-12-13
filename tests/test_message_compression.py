import json
from unittest.mock import Mock

import pytest

from app.channel_constants import PUBLIC_CHANNEL_KEY
from app.decoder import try_decrypt_packet_with_channel_key
from app.events import dump_ws_event
from app.message_compression import decode_message_body, encode_message_body
from app.repository import MessageRepository, RawPacketRepository
from app.services.messages import create_message_from_decrypted


@pytest.mark.asyncio
async def test_original_smaz_public_channel_capture(test_db, client):
    packet = bytes.fromhex(
        "14c81c000047af64eb8b6e818bfee9635055ec901116ff1f5cf16b9ac3dcd6242d5"
        "f638be2a1a00881597198914846be556b8e80a040b7157c0c8cef4993b0b2654183e"
        "3e8557f9dc7d1d498648b1793ab44536c79256568459f14159d897f7afac67e443d"
        "6cb11abc42eca88571393ddd29f660298e773f50ef151f7d10a5496c79b25181a879"
    )
    result = try_decrypt_packet_with_channel_key(packet, bytes.fromhex(PUBLIC_CHANNEL_KEY))
    assert result is not None
    assert result.wire_body is not None and result.wire_body.startswith("s:")
    assert (result.sender, result.timestamp, result.flags) == ("Tombo handheld", 1797130445, 0)
    assert result.message == (
        "Ooh, I got a compression icon on that one.. but no repeats... "
        "Maybe client can't display both bits of info?"
    )
    packet_id, _ = await RawPacketRepository.create(packet)
    broadcast = Mock()
    message_id = await create_message_from_decrypted(
        packet_id=packet_id,
        channel_key=PUBLIC_CHANNEL_KEY,
        sender=result.sender,
        message_text=result.message,
        timestamp=result.timestamp,
        wire_body=result.wire_body,
        broadcast_fn=broadcast,
    )
    assert message_id is not None
    stored = await MessageRepository.get_by_id(message_id)
    assert stored is not None and stored.wire_body == result.wire_body
    ws_message = json.loads(dump_ws_event(*broadcast.call_args.args))["data"]
    response = await client.get("/api/messages", params={"conversation_key": PUBLIC_CHANNEL_KEY})
    assert response.status_code == 200
    (rest_message,) = response.json()
    for message in (ws_message, rest_message):
        assert message["compression_used"] == "smaz"
        assert message["text"] == f"{result.sender}: {result.message}"
        assert "wire_body" not in message


def test_smaz2_reference_tokens_including_zero_word_index():
    # C encoder: 07 00 = 'that ', 07 01 = 'this ', 08 04 = ' your', 08 00 = ' that'.
    assert encode_message_body("that this  your that", "smaz2") == ("s2:BwAHAQgECAA=", "smaz2")
    assert decode_message_body("s2:BwAHAQgECAA=") == ("that this  your that", "s2:BwAHAQgECAA=")
    assert decode_message_body("s2:gWUgZQ==") == ("the e", "s2:gWUgZQ==")


@pytest.mark.parametrize("mode", ["smaz", "smaz2"])
def test_unicode_round_trip_and_fallback(mode):
    text = "this message has more information " * 3 + "🛰️ café"
    wire, chosen = encode_message_body(text, mode)
    assert chosen == mode
    assert wire.isascii()
    assert len(wire) < len(text.encode())
    assert decode_message_body(wire) == (text, wire)
    assert encode_message_body("🛰️", mode) == ("🛰️", "none")


@pytest.mark.parametrize(
    "wire", ["s2:Bg==", "s2:BWFi", "s:/g==", "s:/wJh", "s:!not-base64!", "s2:"]
)
def test_invalid_envelopes_remain_literal(wire):
    assert decode_message_body(wire) == (wire, None)
