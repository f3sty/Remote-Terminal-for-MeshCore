"""Text-safe SMAZ message bodies carried by ordinary MeshCore text packets.

See MESSAGE_COMPRESSION_LICENSES.txt for upstream notices.
"""

import base64
from typing import Literal

Compression = Literal["none", "smaz", "smaz2"]

# Original SMAZ reverse codebook (antirez/smaz, BSD-3-Clause).
_SMAZ = (
    b" |the|e|t|a|of|o|and|i|n|s|e |r| th| t|in|he|th|h|he |to|\r\n|l|s |d| a|an|er|c| o|d |on|"
    b" of|re|of |t |, |is|u|at|   |n |or|which|f|m|as|it|that|\n|was|en|  | w|es| an| i|\r|f |g|p|nd|"
    b" s|nd |ed |w|ed|http://|for|te|ing|y |The| c|ti|r |his|st| in|ar|nt|,| to|y|ng| h|with|le|al|"
    b'to |b|ou|be|were| b|se|o |ent|ha|ng |their|"|hi|from| f|in |de|ion|me|v|.|ve|all|re |ri|ro|'
    b"is |co|f t|are|ea|. |her| m|er | p|es |by|they|di|ra|ic|not|s, |d t|at |ce|la|h |ne|as |tio|"
    b"on |n t|io|we| a |om|, a|s o|ur|li|ll|ch|had|this|e t|g |e\r\n| wh|ere| co|e o|a |us| d|ss|"
    b'\n\r\n|\r\n\r|="| be| e|s a|ma|one|t t|or |but|el|so|l |e s|s,|no|ter| wa|iv|ho|e a| r|hat|'
    b"s t|ns|ch |wh|tr|ut|/|have|ly |ta| ha| on|tha|-| l|ati|en |pe| re|there|ass|si| fo|wa|ec|our|"
    b"who|its|z|fo|rs|>|ot|un|<|im|th |nc|ate|><|ver|ad| we|ly|ee| n|id| cl|ac|il|</|rt| wi|div|e, |"
    b" it|whi| ma|ge|x|e c|men|.com"
).split(b"|")
_SMAZ_CODES = {entry: i for i, entry in enumerate(_SMAZ)}
_SMAZ_MAX_ENTRY = max(map(len, _SMAZ))

# antirez/smaz2 at 71ecc43e9f4f992a3d160494ab780e81efb743da (MIT).
# The C implementation's 256 addressable words are authoritative, not the README
# or the trailing "still" initializer (which has no 8-bit code).
_WORDS = (
    b"that this with from your have more will home about page search free other information time they "
    b"what which their news there only when contact here business also help view online first been would were "
    b"some these click like service than find date back people list name just over year into email health "
    b"world next used work last most music data make them should product post city policy number such "
    b"please available copyright support message after best software then good video well where info right public "
    b"high school through each order very privacy book item company read group need many user said does under "
    b"general research university january mail full review program life know games days management part could great "
    b"united real international center ebay must store travel comment made development report detail line term before "
    b"hotel send type because local those using result office education national design take posted internet "
    b"address community within state area want phone shipping reserved subject between forum family long based code "
    b"show even black check special price website index being women much sign file link open today technology "
    b"south case project same version section found sport house related security both county american game member "
    b"power while care network down computer system three total place following download without access think "
    b"north resource current media control water history picture size personal since including guide shop "
    b"directory board location change white text small rating rate government child during return student shopping "
    b"account site level digital profile previous form event love main another class"
).split()
_BIGRAM_BYTES = (
    b"intherreheanonesorteattistenntartondalitseediseangoulecomeneriroderaioicliofasetvetasihamaecomceelllca"
    b"urlachhidihofonsotacnarssoprrtsassusnoiltsemctgeloeebetrnipeiepancpooldaadviunamutwimoshyoaiewowos"
    b"fiepttmiopiaweagsuiddoooirspplscaywaigeirylytuulivimabty"
)
_BIGRAMS = [_BIGRAM_BYTES[i : i + 2] for i in range(0, len(_BIGRAM_BYTES), 2)]
_BIGRAM_CODES = {entry: i + 128 for i, entry in reversed(list(enumerate(_BIGRAMS)))}

# Generous compared to the RF text budget; bound untrusted input and expansion.
MAX_DECOMPRESSED_BYTES = 4096
_MAX_BASE64_CHARS = 1024


def _compress_smaz(data: bytes) -> bytes:
    result = bytearray()
    literals = bytearray()

    def flush() -> None:
        if len(literals) == 1:
            result.append(254)
        elif literals:
            result.extend((255, len(literals) - 1))
        result.extend(literals)
        literals.clear()

    i = 0
    while i < len(data):
        for length in range(min(_SMAZ_MAX_ENTRY, len(data) - i), 0, -1):
            code = _SMAZ_CODES.get(data[i : i + length])
            if code is not None:
                flush()
                result.append(code)
                i += length
                break
        else:
            literals.append(data[i])
            i += 1
            if len(literals) == 256:
                flush()
    flush()
    return bytes(result)


def _compress_smaz2(data: bytes) -> bytes:
    result = bytearray()
    i = 0
    verbatim = 0
    while i < len(data):
        leading_space = data[i] == 32
        if len(data) - i >= 4:
            for code, word in enumerate(_WORDS):
                if data.startswith(word, i + leading_space):
                    i += len(word) + leading_space
                    trailing_space = not leading_space and data[i : i + 1] == b" "
                    result.extend((8 if leading_space else 7 if trailing_space else 6, code))
                    i += trailing_space
                    verbatim = 0
                    break
            else:
                code = None
            if code is not None:
                continue
        byte = data[i]
        bigram = _BIGRAM_CODES.get(data[i : i + 2])
        if bigram is not None:
            result.append(bigram)
            i += 2
            verbatim = 0
            continue
        if byte == 0 or 9 <= byte < 128:
            result.append(byte)
            verbatim = 0
        else:
            verbatim += 1
            if verbatim == 1:
                result.extend((1, byte))
            else:
                result.append(byte)
                result[-1 - verbatim] = verbatim
                if verbatim == 5:
                    verbatim = 0
        i += 1
    return bytes(result)


def _decompress(data: bytes, *, smaz2: bool) -> str:
    result = bytearray()
    i = 0
    while i < len(data):
        code = data[i]
        i += 1
        if smaz2:
            if 1 <= code <= 5:
                size = code
            elif 6 <= code <= 8:
                word = _WORDS[data[i]]
                i += 1
                chunk = (b" " if code == 8 else b"") + word + (b" " if code == 7 else b"")
                size = 0
            else:
                chunk = _BIGRAMS[code - 128] if code >= 128 else bytes((code,))
                size = 0
        elif code < 254:
            chunk = _SMAZ[code]
            size = 0
        elif code == 254:
            size = 1
        else:
            size = data[i] + 1
            i += 1

        if size:
            end = i + size
            if end > len(data):
                raise ValueError("Truncated SMAZ literal")
            chunk = data[i:end]
            i = end
        if len(result) + len(chunk) > MAX_DECOMPRESSED_BYTES:
            raise ValueError("SMAZ output exceeds limit")
        result.extend(chunk)
    if not result or b"\x00" in result:
        raise ValueError("Invalid message body")
    return result.decode("utf-8")


def decode_message_body(text: str) -> tuple[str, str | None]:
    """Return the display text and retain the wire body only on successful decoding."""
    prefix, _, encoded = text.partition(":")
    if prefix not in ("s", "s2") or not (0 < len(encoded) <= _MAX_BASE64_CHARS):
        return text, None
    try:
        data = base64.b64decode(encoded, validate=True)
        return _decompress(data, smaz2=prefix == "s2"), text
    except (ValueError, IndexError):
        return text, None


def decode_legacy_message_text(
    text: str, *, channel: bool, sender_name: str | None
) -> tuple[str, str | None]:
    """Recover a stored envelope while preserving any channel sender prefix."""
    if not channel:
        return decode_message_body(text)
    prefix = ""
    if sender_name:
        candidate = f"{sender_name}: "
        if text.startswith(candidate):
            prefix = candidate
    elif ": s:" in text or ": s2:" in text:
        sender, separator, _ = text.partition(": ")
        prefix = sender + separator
    body, wire_body = decode_message_body(text[len(prefix) :])
    return prefix + body, wire_body


def compression_from_wire_body(wire_body: str | None) -> Compression:
    """Identify the codec for a wire body already validated at ingest or send time."""
    if wire_body is not None:
        if wire_body.startswith("s:"):
            return "smaz"
        if wire_body.startswith("s2:"):
            return "smaz2"
    return "none"


def encode_message_body(text: str, compression: Compression) -> tuple[str, Compression]:
    """Return the actual wire body and mode, falling back if compression does not save bytes."""
    if compression == "none":
        return text, "none"
    data = text.encode("utf-8")
    if len(data) > MAX_DECOMPRESSED_BYTES or b"\x00" in data:
        return text, "none"
    if compression == "smaz":
        prefix, compressed = "s:", _compress_smaz(data)
    else:
        prefix, compressed = "s2:", _compress_smaz2(data)
    encoded = base64.b64encode(compressed).decode("ascii")
    wire = prefix + encoded
    return (wire, compression) if len(wire) < len(data) else (text, "none")
