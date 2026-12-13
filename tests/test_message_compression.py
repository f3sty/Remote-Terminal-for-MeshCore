import pytest

from app.channel_constants import PUBLIC_CHANNEL_KEY
from app.decoder import try_decrypt_packet_with_channel_key
from app.message_compression import decode_message_body, encode_message_body


def test_original_smaz_public_channel_capture():
    packet = bytes.fromhex(
        "14c81c000047af64eb8b6e818bfee9635055ec901116ff1f5cf16b9ac3dcd6242d5"
        "f638be2a1a00881597198914846be556b8e80a040b7157c0c8cef4993b0b2654183e"
        "3e8557f9dc7d1d498648b1793ab44536c79256568459f14159d897f7afac67e443d"
        "6cb11abc42eca88571393ddd29f660298e773f50ef151f7d10a5496c79b25181a879"
    )
    result = try_decrypt_packet_with_channel_key(packet, bytes.fromhex(PUBLIC_CHANNEL_KEY))
    assert result is not None
    assert (result.sender, result.timestamp, result.flags) == ("Tombo handheld", 1797130445, 0)
    assert result.message == (
        "Ooh, I got a compression icon on that one.. but no repeats... "
        "Maybe client can't display both bits of info?"
    )


def test_smaz2_reference_tokens_including_zero_word_index():
    # C encoder: 07 00 = 'that ', 07 01 = 'this ', 08 04 = ' your', 08 00 = ' that'.
    assert encode_message_body("that this  your that", "smaz2") == ("s2:BwAHAQgECAA=", "smaz2")
    assert decode_message_body("s2:BwAHAQgECAA=") == "that this  your that"
    assert decode_message_body("s2:gWUgZQ==") == "the e"


@pytest.mark.parametrize("mode", ["smaz", "smaz2"])
def test_unicode_round_trip_and_fallback(mode):
    text = "this message has more information " * 3 + "🛰️ café"
    wire, chosen = encode_message_body(text, mode)
    assert chosen == mode
    assert wire.isascii()
    assert len(wire) < len(text.encode())
    assert decode_message_body(wire) == text
    assert encode_message_body("🛰️", mode) == ("🛰️", "none")


@pytest.mark.parametrize(
    "wire", ["s2:Bg==", "s2:BWFi", "s:/g==", "s:/wJh", "s:!not-base64!", "s2:"]
)
def test_invalid_envelopes_remain_literal(wire):
    assert decode_message_body(wire) == wire
