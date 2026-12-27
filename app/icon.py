"""홈 화면 아이콘을 그린다: 파란 바탕에 막대 세 개, 가운데가 멜로우."""
import struct
import zlib
from functools import lru_cache

BARS = [(0.22, 0.46, 0.36), (0.42, 0.24, 1.0), (0.62, 0.56, 0.36)]      # 왼쪽, 위, 진하기 (크기에 대한 비율)
W, R, BOTTOM = 0.16, 0.035, 0.78


def _cover(x, y, a, b, c, d, r):
    """둥근 네모 안쪽이면 1, 가장자리는 부드럽게"""
    dx, dy = max(a + r - x, x - (c - r), 0), max(b + r - y, y - (d - r), 0)
    return min(max(r + 0.5 - (dx * dx + dy * dy) ** 0.5, 0), 1)


@lru_cache(8)
def png(n):
    rows = bytearray()
    for y in range(n):
        rows.append(0)
        base = [round(a + (b - a) * y / n) for a, b in ((0x3D, 0x1B), (0x94, 0x64), (0xF0, 0xBE))]
        for x in range(n):
            k = sum(_cover(x + .5, y + .5, l * n, t * n, (l + W) * n, BOTTOM * n, R * n) * s for l, t, s in BARS)
            rows += bytes(round(c + (255 - c) * k) for c in base)
    part = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(bytes(rows), 9)) + part(b"IEND", b"")
