"""Read the pinned Dell download and construct exactly one known UPG in RAM."""

import hashlib
import struct
import zlib
from pathlib import Path

from . import scaler

PKG_SIZE = 9_992_733
PKG_SHA256 = "d5e5bc614d11e6eda4260ecadf9f88d9fac4ea72018ac9438f8e8122ef2e9cf5"
UPG_SIZE = 2_712_793
STOCK_SHA256 = "06b26c9677a79b0157eddd372268b518182c43e8c032639856abfd5deca90d71"
PATCHED_SHA256 = "0aa032ae51293a8fa80ee99a7eb5fa38004a2b593484c54bbb86bf2f1aaed489"
ORIGINAL_CODE = "bf5835b13d5fc2191b34096d4de4f4e40a101f78d5cf6fbb40c64629a4ebf6e6"
PATCHED_CODE = "6320058e40b9b65e3612a901c61f9a52c047a690391b62fb3195d3991c4abdc5"
CODE_SIZE = 1_270_696

# Absolute offsets in this exact UPG. The other two records are read-only.
RECORD = 32 + 2 * 80
COMPONENT = 0x14D25E
COMPONENT_SIZE = 0x14926C
HEADER = COMPONENT + 0x10000
APP = COMPONENT + 0x30080
STREAM = 0x1B931E
END = 0x22DB3D
TRAILER = END - 6
CRC = 0x2964B6


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inflate(data, size, window):
    """Require one complete stream with exactly the expected output length."""
    decoder = zlib.decompressobj(window)
    result = decoder.decompress(data, size + 1)
    require(
        len(result) == size
        and decoder.eof
        and not decoder.unused_data
        and not decoder.unconsumed_tail,
        "Unexpected compressed stream length or trailing data",
    )
    return result


def read_file(path: Path):
    require(path.is_file(), f"Expected a regular file at {path}")
    with path.open("rb") as handle:
        data = handle.read(PKG_SIZE + 1)
    require(
        len(data) in (PKG_SIZE, UPG_SIZE),
        "Wrong file size. Use the Dell M2B208 Mac .pkg or original .UPG",
    )
    return data


def stock_image(data):
    """Extract only the UPG from the exact Mac package. No installer is run."""
    if len(data) == PKG_SIZE:
        require(
            sha256(data) == PKG_SHA256,
            "Unrecognized installer. Expected Dell RGK6R for macOS",
        )
        # Only this pinned XAR is supported. Its Payload is a gzip-compressed
        # cpio archive. Slice the one known member without following any paths.
        archive = inflate(data[20_305 : 20_305 + 9_969_412], 14_944_256, 31)
        data = archive[5_537_814 : 5_537_814 + UPG_SIZE]
    digest = sha256(data)
    require(digest != PATCHED_SHA256, "Already patched. Use verify to check this file")
    require(
        len(data) == UPG_SIZE and digest == STOCK_SHA256,
        "Unknown firmware. Only the original P3421W M2B208 image is supported",
    )
    return data


def _crc_entry(byte):
    value = byte << 24
    for _ in range(8):
        top = value & 0x80000000
        value = ((value << 1) & 0xFFFFFFFF) ^ (0x04C11DB7 if top else 0)
    return value


_CRC_TABLE = tuple(_crc_entry(i) for i in range(256))


def crc32_msb(data):
    """MST9U CRC-32, MSB first, initial value and final XOR both zero."""
    crc = 0
    for byte in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _CRC_TABLE[(crc >> 24) ^ byte]
    return crc


def sum16(data):
    return sum(data) & 0xFFFF


def _u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def _check_layout(data):
    require(
        len(data) == UPG_SIZE
        and data[:6] == b"M2B208"
        and data[8:14] == b"P3421W"
        and data[17] == 3,
        "Unexpected UPG identity",
    )
    require(
        struct.unpack_from("<II", data, RECORD + 26) == (COMPONENT, COMPONENT_SIZE),
        "Unexpected scaler directory entry",
    )
    prefix = _u32(data, APP + 0x1100 + 0x4E)
    require(
        APP + prefix == STREAM and _u32(data, HEADER + 4) + prefix == scaler.BASE,
        "Unexpected scaler code address",
    )
    require(
        COMPONENT + _u32(data, HEADER + 12) == END
        and COMPONENT + _u32(data, HEADER + 32) == CRC,
        "Unexpected scaler bounds",
    )
    require(
        _u32(data, TRAILER) == CODE_SIZE and data[END - 2 : END] == b"\xfe\x79",
        "Unexpected scaler trailer",
    )


def _checksums(data):
    """Recompute the four fields in dependency order, retaining every offset."""
    buf = bytearray(data)
    struct.pack_into("<I", buf, HEADER + 20, crc32_msb(buf[APP:END]))
    struct.pack_into(">I", buf, CRC, crc32_msb(buf[COMPONENT:CRC]))
    total = sum16(buf[COMPONENT : COMPONENT + COMPONENT_SIZE])
    struct.pack_into("<H", buf, RECORD + 62, total)
    struct.pack_into("<H", buf, RECORD + 78, sum16(buf[RECORD : RECORD + 78]))
    return bytes(buf)


def _decode(data, expected_code, expected_sum):
    _check_layout(data)
    require(
        sum16(data[COMPONENT : COMPONENT + COMPONENT_SIZE]) == expected_sum,
        "Unexpected scaler checksum",
    )
    require(_checksums(data) == data, "Scaler CRC or directory checksum mismatch")
    code = inflate(data[STREAM:TRAILER], CODE_SIZE, -15)
    require(sha256(code) == expected_code, "Unexpected decoded program")
    return code


def _pack(code):
    # Flush two DEFLATE blocks at input positions chosen to fit the original
    # slot exactly. A different, valid DEFLATE encoding can still be unsuitable.
    encoder = zlib.compressobj(9, zlib.DEFLATED, -15, 6)
    parts = []
    left = 0
    for right in (720_896, 1_249_334):
        parts.append(encoder.compress(code[left:right]))
        parts.append(encoder.flush(zlib.Z_BLOCK))
        left = right
    parts.extend((encoder.compress(code[left:]), encoder.flush()))
    packed = b"".join(parts)
    require(
        len(packed) == TRAILER - STREAM,
        f"zlib {zlib.ZLIB_RUNTIME_VERSION} produced an unexpected length. No usable build",
    )
    return packed


def _check_changes(before, after):
    allowed = (
        (RECORD + 62, RECORD + 64),
        (RECORD + 78, RECORD + 80),
        (HEADER + 20, HEADER + 24),
        (STREAM, TRAILER),
        (CRC, CRC + 4),
    )
    left = 0
    for start, stop in allowed:
        require(before[left:start] == after[left:start], "Unexpected UPG edit")
        left = stop
    require(before[left:] == after[left:], "Unexpected change after the scaler CRC")


def verify(data):
    """Recognize only the exact custom UPG used in the hardware test."""
    require(
        len(data) == UPG_SIZE and sha256(data) == PATCHED_SHA256,
        "File does not match the hardware-tested custom UPG",
    )
    return _decode(data, PATCHED_CODE, 0x33E9)


def build(source):
    """Build in memory. Refuse to return any variation on the test artifact."""
    stock = stock_image(source)
    old = _decode(stock, ORIGINAL_CODE, 0xA9B9)
    new = scaler.edit(old)
    require(sha256(new) == PATCHED_CODE, "Unexpected selector edit")
    packed = _pack(new)
    result = _checksums(stock[:STREAM] + packed + stock[TRAILER:])
    _check_changes(stock, result)
    decoded = verify(result)
    require(decoded == new, "Compressed program failed to round-trip")
    counts = scaler.compare(old, decoded)
    require(counts == (378, 14, 9), "Incomplete geometry checks")
    return result, counts
