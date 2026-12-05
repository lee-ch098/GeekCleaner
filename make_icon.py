# -*- coding: utf-8 -*-
"""用纯标准库生成 GeekCleaner.ico（蓝色圆角底 + 白色对勾），供 PyInstaller 使用。"""
import os
import struct
import zlib


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _inside_round_rect(x, y, x0, y0, x1, y1, r):
    if x < x0 or x > x1 or y < y0 or y > y1:
        return False
    dx = dy = 0.0
    if x < x0 + r:
        dx = x0 + r - x
    elif x > x1 - r:
        dx = x - (x1 - r)
    if y < y0 + r:
        dy = y0 + r - y
    elif y > y1 - r:
        dy = y - (y1 - r)
    return dx * dx + dy * dy <= r * r


def _seg_dist(px, py, x1, y1, x2, y2):
    vx, vy = x2 - x1, y2 - y1
    wx, wy = px - x1, py - y1
    denom = vx * vx + vy * vy
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / denom)) if denom else 0.0
    return ((wx - t * vx) ** 2 + (wy - t * vy) ** 2) ** 0.5


def _render(size: int) -> bytes:
    s = size / 64.0
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            px, py = x / s, y / s
            if _inside_round_rect(px, py, 2, 2, 61, 61, 13):
                k = py / 64.0
                color = (int(28 + 6 * k), int(105 - 34 * k), int(232 - 58 * k), 255)
                if (_seg_dist(px, py, 18, 33, 28, 43) <= 3.4 or
                        _seg_dist(px, py, 28, 43, 47, 19) <= 3.4):
                    color = (255, 255, 255, 255)
            else:
                color = (0, 0, 0, 0)
            row += bytes(color)
        rows.append(bytes(row))
    raw = b"".join(b"\x00" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(raw, 9))
            + _chunk(b"IEND", b""))


def build_ico(path: str) -> str:
    images = [(32, _render(32)), (48, _render(48)), (64, _render(64))]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, data = b"", b""
    for size, png in images:
        entries += struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32,
                               len(png), offset + len(data))
        data += png
    with open(path, "wb") as f:
        f.write(header + entries + data)
    return path


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "GeekCleaner.ico")
    print(build_ico(out), os.path.getsize(out), "bytes")
