# -*- coding: utf-8 -*-
"""GeekCleaner 行图标库：纯标准库绘制 RGBA 图标，供表格行 / 导航使用。

设计约束：
- 零第三方运行依赖：手写 PNG 编码 -> tk.PhotoImage(data=base64)，Tk 8.6 原生支持
- 3x 超采样 + 盒式降采样抗锯齿，24x24 输出
- 两种风格：badge（tonal 圆角底，表格行）/ plain（透明单色，侧栏导航）
- 按软件品牌、安装类型、残留类别、垃圾类别分配「自己的图标」
"""
from __future__ import annotations

import base64
import binascii
import math
import struct
import tkinter as tk
import zlib

SIZE = 24
SS = 3
N = SIZE * SS

# ---------------------------------------------------------------- 配色
# (tonal 底, 符号主色)
TONE = {
    "blue":    ("#E7F0FE", "#1A63D8"),
    "indigo":  ("#EAEBFB", "#4B50B8"),
    "violet":  ("#F1EAFE", "#7A45C9"),
    "slate":   ("#EDF1F6", "#5B687C"),
    "teal":    ("#E2F4F3", "#0B7C8C"),
    "green":   ("#E4F3EA", "#0E7A4E"),
    "amber":   ("#FFF2DC", "#9A5B00"),
    "red":     ("#FBE9E9", "#C62828"),
    "pink":    ("#FCEAF1", "#B03A6B"),
    "cyan":    ("#E2F2FB", "#0F6FA8"),
    "orange":  ("#FEEBDD", "#B45309"),
    "purple":  ("#EFEBFB", "#6844B8"),
    "chrome":  ("#FDECEA", "#D94A38"),
    "edge":    ("#E3F0FB", "#0F6CBD"),
    "firefox": ("#FDEBDD", "#DD5B0C"),
    "python":  ("#E9F0F7", "#2F6690"),
    "nvidia":  ("#EDF6DF", "#5C9A13"),
    "adobe":   ("#FDE9E7", "#D62B1F"),
    "git":     ("#FDEBDD", "#D9530B"),
    "steam":   ("#E7EDF3", "#26415C"),
    "wechat":  ("#E3F7EC", "#0BA45C"),
    "qq":      ("#E3F4FD", "#0E93D0"),
    "java":    ("#FDEBDD", "#C6560B"),
    "node":    ("#E6F4E8", "#3E8C3A"),
    "vscode":  ("#E4F0FA", "#0877BE"),
    "msoffice": ("#FDEAE3", "#CF3F12"),
    "7zip":    ("#FBF1DC", "#A9791B"),
}

# 图标 key -> 配色 key
PALETTE = {
    "app": "blue", "msi": "indigo", "store": "violet", "system": "slate",
    "framework": "slate", "driver": "teal", "browser": "cyan", "dev": "blue",
    "office": "msoffice", "media": "pink", "security": "green",
    "database": "purple", "game": "violet", "archive": "7zip", "runtime": "purple",
    "chrome": "chrome", "edge": "edge", "firefox": "firefox", "python": "python",
    "nvidia": "nvidia", "adobe": "adobe", "microsoft": "blue", "vscode": "vscode",
    "git": "git", "steam": "steam", "wechat": "wechat", "qq": "qq",
    "java": "java", "node": "node", "7zip": "7zip", "docker": "cyan",
    "reg": "red", "orphan": "amber", "folder": "blue", "file": "slate",
    "history": "violet",
    "mail": "orange", "cloud": "cyan", "tools": "teal",
    "terminal": "purple", "chat": "green",
    "refresh": "blue", "trash": "red", "checkall": "green",
    "overview": "blue", "disk": "cyan", "files": "orange", "types": "purple",
    "temp": "cyan", "systmp": "slate", "update": "blue", "report": "orange",
    "prefetch": "teal", "cache_edge": "edge", "cache_chrome": "chrome",
    "cache_code": "purple", "thumb": "pink", "crash": "red",
    "delivery": "indigo", "recycle": "green",
}


def _rgb(h):
    h = str(h).lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


# ---------------------------------------------------------------- 像素画笔
class _Painter:
    """逻辑坐标 0..24，内部 3x 超采样；所有绘制为不透明覆盖或挖空。"""

    def __init__(self):
        self.buf = bytearray(4 * N * N)  # r,g,b,a

    def _box(self, x0, y0, x1, y1, test, color):
        px0 = max(0, int(x0 * SS) - 1)
        px1 = min(N, int(x1 * SS) + 2)
        py0 = max(0, int(y0 * SS) - 1)
        py1 = min(N, int(y1 * SS) + 2)
        col = None if color is None else _rgb(color)
        for py in range(py0, py1):
            ly = (py + 0.5) / SS
            for px in range(px0, px1):
                lx = (px + 0.5) / SS
                if not test(lx, ly):
                    continue
                i = (py * N + px) * 4
                if col is None:
                    self.buf[i] = self.buf[i + 1] = self.buf[i + 2] = self.buf[i + 3] = 0
                else:
                    self.buf[i], self.buf[i + 1], self.buf[i + 2], self.buf[i + 3] = (
                        col[0], col[1], col[2], 255)

    def rr(self, x0, y0, x1, y1, r, color):
        cx0, cx1 = x0 + r, x1 - r
        cy0, cy1 = y0 + r, y1 - r

        def t(lx, ly):
            cx = min(max(lx, cx0), cx1)
            cy = min(max(ly, cy0), cy1)
            return (lx - cx) ** 2 + (ly - cy) ** 2 <= r * r
        self._box(x0, y0, x1, y1, t, color)

    def rr_border(self, x0, y0, x1, y1, r, w, color):
        self.rr(x0, y0, x1, y1, r, color)
        self.rr(x0 + w, y0 + w, x1 - w, y1 - w, max(0, r - w), None)

    def rect(self, x0, y0, x1, y1, color):
        self.rr(x0, y0, x1, y1, 0, color)

    def rect_border(self, x0, y0, x1, y1, w, color):
        self.rect(x0, y0, x1, y1, color)
        self.rect(x0 + w, y0 + w, x1 - w, y1 - w, None)

    def line(self, x0, y0, x1, y1, w, color):
        half = w / 2
        dx, dy = x1 - x0, y1 - y0
        den = dx * dx + dy * dy

        def t(lx, ly):
            if den:
                u = min(1.0, max(0.0, ((lx - x0) * dx + (ly - y0) * dy) / den))
                qx, qy = x0 + u * dx, y0 + u * dy
            else:
                qx, qy = x0, y0
            return (lx - qx) ** 2 + (ly - qy) ** 2 <= half * half
        self._box(min(x0, x1) - half, min(y0, y1) - half,
                  max(x0, x1) + half, max(y0, y1) + half, t, color)

    def ell(self, cx, cy, rx, ry, color):
        def t(lx, ly):
            return ((lx - cx) / rx) ** 2 + ((ly - cy) / ry) ** 2 <= 1
        self._box(cx - rx, cy - ry, cx + rx, cy + ry, t, color)

    def ell_border(self, cx, cy, rx, ry, w, color):
        self.ell(cx, cy, rx, ry, color)
        self.ell(cx, cy, max(0.1, rx - w), max(0.1, ry - w), None)

    def arc(self, cx, cy, rx, ry, a0, a1, w, color):
        def t(lx, ly):
            dx, dy = (lx - cx) / rx, (ly - cy) / ry
            d = dx * dx + dy * dy
            if not (1 - w / min(rx, ry)) ** 2 <= d <= 1:
                return False
            ang = math.degrees(math.atan2(dy, dx)) % 360
            a0n, a1n = a0 % 360, a1 % 360
            if a1 - a0 >= 360:
                return True
            if a0n <= a1n:
                return a0n <= ang <= a1n
            return ang >= a0n or ang <= a1n
        self._box(cx - rx, cy - ry, cx + rx, cy + ry, t, color)

    def poly(self, pts, color):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        seg = list(zip(pts, pts[1:] + pts[:1]))

        def t(lx, ly):
            inside = False
            for (ax, ay), (bx, by) in seg:
                if (ay > ly) != (by > ly):
                    xx = ax + (ly - ay) * (bx - ax) / (by - ay)
                    if lx < xx:
                        inside = not inside
            return inside
        self._box(min(xs), min(ys), max(xs), max(ys), t, color)

    def badge(self, color):
        self.rr(1, 1, 23, 23, 7, color)

    def rows(self):
        out = []
        for y in range(SIZE):
            row = bytearray()
            for x in range(SIZE):
                r = g = b = cnt = a_sum = 0
                for dy in range(SS):
                    for dx in range(SS):
                        i = (((y * SS + dy) * N) + x * SS + dx) * 4
                        if self.buf[i + 3]:
                            r += self.buf[i]
                            g += self.buf[i + 1]
                            b += self.buf[i + 2]
                            cnt += 1
                        a_sum += self.buf[i + 3]
                if cnt:
                    r, g, b = r // cnt, g // cnt, b // cnt
                row += bytes((r, g, b, a_sum // (SS * SS)))
            out.append(row)
        return out


def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF))


def _png(rows):
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))


# ---------------------------------------------------------------- 图标符号
SYM = {}


def sym(name):
    def deco(fn):
        SYM[name] = fn
        return fn
    return deco


@sym("app")
def _(c, f, b):
    c.rr_border(4, 4.5, 20, 19.5, 2.2, 1.3, f)
    c.line(4.5, 9.5, 19.5, 9.5, 1.2, f)
    for x in (7, 9.6, 12.2):
        c.ell(x, 7.1, 0.75, 0.75, f)
    c.line(7.5, 13.2, 16.5, 13.2, 1.2, f)
    c.line(7.5, 16.2, 13.5, 16.2, 1.2, f)


@sym("msi")
def _(c, f, b):
    c.rr_border(5, 8.5, 19, 20, 1.6, 1.3, f)
    c.line(12, 3, 12, 11.5, 1.5, f)
    c.poly([(9, 8.5), (15, 8.5), (12, 12)], f)
    c.line(8, 14.5, 16, 14.5, 1.1, f)


@sym("store")
def _(c, f, b):
    for x, y in ((4.5, 4.5), (13, 4.5), (4.5, 13), (13, 13)):
        c.rr(x, y, x + 6.5, y + 6.5, 1.8, f)


@sym("system")
def _(c, f, b):
    c.poly([(12, 3), (20, 6), (19, 13), (12, 21), (5, 13), (5, 6)], f)
    c.poly([(12, 5.5), (17.6, 7.6), (16.8, 12.4), (12, 18.3),
            (7.2, 12.4), (6.4, 7.6)], None)
    c.line(9, 12, 11.3, 14.6, 1.5, f)
    c.line(11.3, 14.6, 15.8, 9.3, 1.5, f)


@sym("framework")
def _(c, f, b):
    for y in (4, 9.5, 15):
        c.poly([(12, y), (20.5, y + 2.6), (12, y + 5.2), (3.5, y + 2.6)], f)
        c.poly([(12, y + 1.3), (17.4, y + 2.6), (12, y + 3.9), (6.6, y + 2.6)], None)


@sym("driver")
def _(c, f, b):
    c.rr_border(7, 7, 17, 17, 1.4, 1.3, f)
    c.rect(10.4, 10.4, 13.6, 13.6, f)
    for p in (9.3, 12, 14.7):
        c.line(p, 4.3, p, 7, 1.1, f)
        c.line(p, 17, p, 19.7, 1.1, f)
        c.line(4.3, p, 7, p, 1.1, f)
        c.line(17, p, 19.7, p, 1.1, f)


@sym("browser")
def _(c, f, b):
    c.ell_border(12, 12, 8, 8, 1.3, f)
    c.line(12, 4, 12, 20, 1.1, f)
    c.line(4, 12, 20, 12, 1.1, f)
    c.arc(12, 12, 8, 8, 210, 330, 1.0, f)


@sym("dev")
def _(c, f, b):
    c.line(9.5, 7, 5.5, 12, 1.5, f)
    c.line(5.5, 12, 9.5, 17, 1.5, f)
    c.line(14.5, 7, 18.5, 12, 1.5, f)
    c.line(18.5, 12, 14.5, 17, 1.5, f)
    c.line(13.7, 5, 10.3, 19, 1.3, f)


@sym("office")
def _(c, f, b):
    c.rect_border(6, 3, 18, 21, 1.3, f)
    c.poly([(13.5, 3), (18, 7.5), (13.5, 7.5)], f)
    for y, x2 in ((11, 15), (14, 15), (17, 12.5)):
        c.line(9, y, x2, y, 1.1, f)


@sym("media")
def _(c, f, b):
    c.ell_border(12, 12, 8.2, 8.2, 1.4, f)
    c.poly([(10.2, 8), (10.2, 16), (16.8, 12)], f)


@sym("security")
def _(c, f, b):
    c.arc(12, 10.5, 4.2, 4.2, 180, 360, 1.4, f)
    c.line(8, 10.5, 8, 12, 1.4, f)
    c.line(16, 10.5, 16, 12, 1.4, f)
    c.rr(5.6, 10.5, 18.4, 20, 2.2, f)
    c.ell(12, 14.6, 1.25, 1.25, None)
    c.rect(11.4, 15.4, 12.6, 18, None)


@sym("database")
def _(c, f, b):
    c.ell(12, 6.5, 7, 2.5, f)
    c.ell(12, 6.5, 5.7, 1.5, None)
    c.line(5, 6.5, 5, 17.5, 1.3, f)
    c.line(19, 6.5, 19, 17.5, 1.3, f)
    c.arc(12, 12, 7, 2.5, 0, 180, 1.2, f)
    c.arc(12, 17.5, 7, 2.5, 0, 180, 1.2, f)


@sym("game")
def _(c, f, b):
    c.rr_border(3, 8, 21, 18, 4.5, 1.3, f)
    c.line(8, 11, 8, 15, 1.3, f)
    c.line(6, 13, 10, 13, 1.3, f)
    c.ell(15.5, 11.8, 1.15, 1.15, f)
    c.ell(18, 14.4, 1.15, 1.15, f)


@sym("archive")
def _(c, f, b):
    c.rect_border(6, 4, 18, 20, 1.3, f)
    c.line(12, 4, 12, 20, 1.1, f)
    for y in (7.5, 11, 14.5):
        c.rect(9.6, y, 11.1, y + 1.6, f)
        c.rect(12.9, y, 14.4, y + 1.6, f)


@sym("runtime")
def _(c, f, b):
    c.rr_border(4, 4, 20, 20, 4, 1.3, f)
    c.ell(12, 12, 3.2, 3.2, f)
    for x, y in ((12, 2), (22, 12), (12, 22), (2, 12)):
        c.ell(x, y, 1.5, 1.5, f)


@sym("mail")
def _(c, f, b):
    c.rr_border(3.5, 6, 20.5, 18.5, 1.6, 1.3, f)
    c.line(4, 6.8, 12, 13.2, 1.3, f)
    c.line(20, 6.8, 12, 13.2, 1.3, f)


@sym("cloud")
def _(c, f, b):
    for x, y, rx, ry in ((8, 13, 4, 3.6), (15.5, 12.5, 4.4, 4), (12, 10, 3.8, 3.8)):
        c.ell(x, y, rx, ry, f)
    c.rect(7, 13, 19, 17.2, f)
    c.line(4, 19.5, 20, 19.5, 1.4, f)


@sym("tools")
def _(c, f, b):
    c.ell(12, 12, 5.4, 5.4, f)
    c.ell(12, 12, 2.1, 2.1, None)
    for x, y in ((12, 3.8), (12, 20.2), (3.8, 12), (20.2, 12),
                 (6.2, 6.2), (17.8, 6.2), (6.2, 17.8), (17.8, 17.8)):
        c.ell(x, y, 1.7, 1.7, f)


@sym("terminal")
def _(c, f, b):
    c.rr_border(3, 5, 21, 19, 2, 1.3, f)
    c.line(6.4, 9.4, 9.5, 12, 1.3, f)
    c.line(9.5, 12, 6.4, 14.6, 1.3, f)
    c.line(11.8, 15.2, 17, 15.2, 1.3, f)


@sym("chat")
def _(c, f, b):
    c.rr_border(3.5, 5, 17.5, 16, 2.2, 1.3, f)
    c.poly([(6, 15.5), (6, 20), (10.6, 15.5)], f)
    for x in (7.4, 10.5, 13.6):
        c.ell(x, 10.5, 0.9, 0.9, f)


@sym("refresh")
def _(c, f, b):
    c.arc(12, 12, 7.5, 7.5, 0, 300, 1.7, f)
    c.poly([(16, 2), (21, 4.5), (18, 9.5)], f)


@sym("trash")
def _(c, f, b):
    c.rect(4, 6, 20, 8, f)
    c.rect(9, 3.5, 15, 5.5, f)
    c.poly([(5.5, 9.5), (18.5, 9.5), (17.4, 20.5), (6.6, 20.5)], f)
    c.poly([(7.6, 11.5), (16.4, 11.5), (15.7, 18.5), (8.3, 18.5)], None)
    for x in (10.2, 13.8):
        c.line(x, 12.5, x, 17.5, 1.0, f)


@sym("checkall")
def _(c, f, b):
    c.rr_border(2.5, 3.5, 9, 10.5, 1.2, 1.2, f)
    c.line(4.2, 7, 5.7, 8.5, 1.3, f)
    c.line(5.7, 8.5, 8, 5.2, 1.3, f)
    c.line(11, 5.5, 20.5, 5.5, 1.3, f)
    c.line(11, 9, 20.5, 9, 1.3, f)
    c.rr_border(2.5, 13, 9, 20, 1.2, 1.2, f)
    c.line(11, 15, 20.5, 15, 1.3, f)
    c.line(11, 18.5, 17.5, 18.5, 1.3, f)


@sym("overview")
def _(c, f, b):
    c.line(3, 20.5, 21, 20.5, 1.4, f)
    c.rect(5, 12, 8.6, 19.5, f)
    c.rect(10.2, 6.5, 13.8, 19.5, f)
    c.rect(15.4, 10, 19, 19.5, f)
    c.poly([(10.2, 3.2), (13.8, 3.2), (12, 6)], f)


@sym("disk")
def _(c, f, b):
    c.rr_border(2.5, 5, 21.5, 19, 3.2, 1.5, f)
    c.ell_border(11.5, 12, 5.2, 5.2, 1.4, f)
    c.ell(11.5, 12, 1.6, 1.6, f)
    c.ell(19.1, 16.5, 1.1, 1.1, f)


@sym("files")
def _(c, f, b):
    c.rr_border(3, 3.5, 16, 21, 1.8, 1.4, f)
    for y, ln in ((9, 8), (13, 8), (17, 5)):
        c.line(5.8, y, 5.8 + ln, y, 1.2, f)
    c.rect(18, 11, 21, 20.5, f)
    c.poly([(19.5, 4), (22, 8.5), (17, 8.5)], f)


@sym("types")
def _(c, f, b):
    c.rr(3, 3, 10.5, 10.5, 2, f)
    c.ell(17, 7, 3.7, 3.7, f)
    c.poly([(7, 13), (3.5, 20.5), (10.5, 20.5)], f)
    c.rr(13.5, 13.5, 21, 21, 2, f)


# ---- 品牌 ----
@sym("chrome")
def _(c, f, b):
    c.ell(12, 12, 8, 8, f)
    c.line(12, 12, 12, 4, 1.2, b)
    c.line(12, 12, 18.9, 16, 1.2, b)
    c.line(12, 12, 5.1, 16, 1.2, b)
    c.ell(12, 12, 3.6, 3.6, b)
    c.ell(12, 12, 2.7, 2.7, "#1A73E8")


@sym("edge")
def _(c, f, b):
    c.ell_border(12, 12, 8, 8, 2.5, f)
    c.arc(12, 12, 8, 8, 190, 350, 2.2, f)
    c.ell(9.4, 8.6, 3.3, 3.3, f)


@sym("firefox")
def _(c, f, b):
    c.ell_border(12, 12, 8, 8, 1.5, f)
    c.poly([(7, 16.5), (8.5, 12), (10.5, 7.5), (13, 10), (16.5, 9),
            (17.5, 14.5), (14.5, 18.5)], f)
    c.poly([(10, 14.5), (11.5, 11.5), (14.6, 12.8), (15, 15.8), (12.5, 17)], b)


@sym("python")
def _(c, f, b):
    c.rr(4, 4.5, 13.5, 13.5, 3.2, f)
    c.ell(10.6, 10.6, 1.1, 1.1, b)
    c.rr(10.5, 10.5, 20, 19.5, 3.2, "#E3B428")
    c.ell(17.4, 17.4, 1.1, 1.1, b)
    c.rect(10.5, 4.5, 13.5, 7, None)


@sym("nvidia")
def _(c, f, b):
    c.arc(12, 12, 8.5, 5.2, 180, 360, 1.6, f)
    c.arc(12, 12, 8.5, 5.2, 0, 180, 1.6, f)
    c.ell(12, 12, 3.2, 2.4, f)
    c.ell(12, 12, 1.5, 1.1, b)


@sym("adobe")
def _(c, f, b):
    c.poly([(12, 3), (3.5, 20.5), (8.5, 20.5), (12, 12.5)], f)
    c.poly([(12, 3), (20.5, 20.5), (15.8, 20.5), (12, 12.5)], f)
    c.rect(9.2, 15.2, 14.8, 18, f)
    c.rect(10.4, 16.2, 13.6, 20.5, None)


@sym("microsoft")
def _(c, f, b):
    c.rect(4, 4, 11, 11, "#F25022")
    c.rect(13, 4, 20, 11, "#7FBA00")
    c.rect(4, 13, 11, 20, "#00A4EF")
    c.rect(13, 13, 20, 20, "#FFB900")


@sym("vscode")
def _(c, f, b):
    c.poly([(6.5, 7), (9.5, 3.5), (20, 6), (20, 18), (9.5, 20.5), (6.5, 17)], f)
    c.poly([(9.5, 9), (17.5, 9.4), (17.5, 14.6), (9.5, 15)], b)
    c.poly([(6.5, 10), (9.5, 9), (9.5, 15), (6.5, 14)], f)


@sym("git")
def _(c, f, b):
    c.line(7, 5.5, 7, 18.5, 1.5, f)
    c.line(7.5, 11, 16, 11, 1.5, f)
    c.ell(7, 5.5, 2.1, 2.1, f)
    c.ell(7, 18.5, 2.1, 2.1, f)
    c.ell(17, 11, 2.1, 2.1, f)


@sym("steam")
def _(c, f, b):
    c.ell_border(12, 12, 8, 8, 1.5, f)
    c.ell(15.4, 9.2, 3.1, 3.1, f)
    c.ell(15.4, 9.2, 1.7, 1.7, None)
    c.ell(8.2, 15.4, 2.6, 2.6, f)
    c.ell(8.2, 15.4, 1.2, 1.2, None)
    c.line(10.4, 13.6, 13.4, 10.8, 1.2, f)


@sym("wechat")
def _(c, f, b):
    c.ell(9.4, 10, 5.2, 4.1, f)
    c.ell(15.2, 14.4, 4.1, 3.3, f)
    c.ell(7.7, 8.8, 0.75, 0.75, b)
    c.ell(11.2, 8.8, 0.75, 0.75, b)
    c.ell(13.9, 13.6, 0.62, 0.62, b)
    c.ell(16.6, 13.6, 0.62, 0.62, b)


@sym("qq")
def _(c, f, b):
    c.ell(12, 10.5, 6.6, 6.3, f)
    c.poly([(8, 15), (6, 20), (11, 17.5)], f)
    c.ell(9.7, 9.4, 0.9, 1.1, b)
    c.ell(14.3, 9.4, 0.9, 1.1, b)


@sym("java")
def _(c, f, b):
    c.rect_border(6, 8, 16, 19, 1.3, f)
    c.arc(16.5, 12, 3.2, 3.2, 270, 90, 1.2, f)
    c.arc(9, 5, 2, 2, 200, 340, 1.0, f)
    c.arc(13, 5, 2, 2, 200, 340, 1.0, f)


@sym("node")
def _(c, f, b):
    pts = [(12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5)]
    c.poly(pts, f)
    c.poly([(12, 6.5), (17, 9.5), (17, 14.5), (12, 17.5), (7, 14.5), (7, 9.5)], None)


@sym("7zip")
def _(c, f, b):
    c.rect_border(5.5, 5, 18.5, 19, 1.3, f)
    c.rect(9.5, 5, 14.5, 19, f)
    for y in (8, 11.5, 15):
        c.rect(10.6, y, 13.4, y + 1.4, None)


@sym("docker")
def _(c, f, b):
    for x, y in ((5, 12), (9, 12), (13, 12), (9, 8)):
        c.rect(x, y, x + 3.3, y + 3, f)
    c.arc(17.5, 15, 5, 4, 180, 360, 1.4, f)
    c.line(4, 16, 20, 16, 1.5, f)


# ---- 卸载残留 ----
@sym("reg")
def _(c, f, b):
    for y in (4.5, 9.5, 14.5):
        c.rect(4, y, 9, y + 3.4, f)
        c.line(10.5, y + 1.7, 20, y + 1.7, 1.3, f)
    c.rect(4, 4.5, 9, 18, None)
    c.rect(4, 4.5, 5.6, 18, f)


@sym("orphan")
def _(c, f, b):
    c.arc(9, 12, 5, 4, 90, 270, 1.5, f)
    c.arc(15, 12, 5, 4, 270, 450, 1.5, f)
    c.line(5, 19, 19, 5, 1.5, f)


@sym("folder")
def _(c, f, b):
    c.poly([(3, 6), (10, 6), (12, 8.5), (21, 8.5), (21, 19), (3, 19)], f)
    c.poly([(4.6, 10), (19.4, 10), (19.4, 17.5), (4.6, 17.5)], b)
    c.line(7, 13, 17, 13, 1.1, f)


@sym("file")
def _(c, f, b):
    c.rect_border(6, 3, 18, 21, 1.3, f)
    c.poly([(13.5, 3), (18, 7.5), (13.5, 7.5)], f)
    for y in (11, 14, 17):
        c.line(9, y, 15.5, y, 1.1, f)


@sym("history")
def _(c, f, b):
    c.ell_border(12, 12, 8, 8, 1.4, f)
    c.line(12, 7, 12, 12.4, 1.4, f)
    c.line(12, 12.4, 16, 14.6, 1.4, f)
    c.line(12, 2.5, 12, 4.5, 1.4, f)


# ---- 空间垃圾 ----
@sym("temp")
def _(c, f, b):
    c.poly([(12, 3), (17.5, 10), (16, 17), (12, 21), (8, 17), (6.5, 10)], f)
    c.poly([(12, 10.5), (14, 14.5), (12, 19), (10, 14.5)], b)


@sym("systmp")
def _(c, f, b):
    c.poly([(4, 5), (14, 5), (20, 8), (20, 19), (4, 19)], f)
    c.line(4, 9, 20, 9, 1.2, b)
    c.rect(7, 12, 17, 13.4, b)
    c.rect(7, 15.5, 14, 16.9, b)


@sym("update")
def _(c, f, b):
    c.arc(12, 12, 8, 8, 200, 340, 1.6, f)
    c.line(4.5, 20, 19.5, 20, 1.5, f)
    c.line(12, 5, 12, 14, 1.6, f)
    c.poly([(8.5, 11), (15.5, 11), (12, 15.5)], f)


@sym("report")
def _(c, f, b):
    c.poly([(12, 3), (21, 19), (3, 19)], f)
    c.poly([(12, 7), (18.4, 17.4), (5.6, 17.4)], b)
    c.rect(11.1, 10, 12.9, 14.4, f)
    c.ell(12, 16, 0.95, 0.95, f)


@sym("prefetch")
def _(c, f, b):
    c.poly([(13.5, 2.5), (6, 13), (11, 13), (9.5, 21.5), (18, 10), (13, 10)], f)


@sym("cache_edge")
def _(c, f, b):
    c.ell_border(12, 12, 8, 8, 2.6, f)
    c.arc(12, 12, 8, 8, 190, 350, 2.2, f)
    c.rect(4, 11, 12, 13, f)


@sym("cache_chrome")
def _(c, f, b):
    c.ell(12, 12, 8, 8, f)
    c.line(12, 12, 12, 4, 1.2, b)
    c.line(12, 12, 18.9, 16, 1.2, b)
    c.line(12, 12, 5.1, 16, 1.2, b)
    c.ell(12, 12, 3.4, 3.4, b)
    c.line(8, 8, 16, 16, 1.1, b)


@sym("cache_code")
def _(c, f, b):
    c.rr_border(4, 5, 20, 19, 2, 1.3, f)
    c.line(9, 9.5, 6.5, 12, 1.2, f)
    c.line(6.5, 12, 9, 14.5, 1.2, f)
    c.line(15, 9.5, 17.5, 12, 1.2, f)
    c.line(17.5, 12, 15, 14.5, 1.2, f)


@sym("thumb")
def _(c, f, b):
    c.rr_border(3.5, 5, 20.5, 19, 1.8, 1.3, f)
    c.ell(8, 9.5, 1.7, 1.7, f)
    c.poly([(4.5, 17), (10, 11.5), (14, 15), (17, 12.5), (19.5, 17)], f)


@sym("crash")
def _(c, f, b):
    c.line(4, 8, 9, 5, 1.5, f)
    c.line(9, 5, 8, 11, 1.5, f)
    c.line(8, 11, 14, 9, 1.5, f)
    c.line(14, 9, 13, 16, 1.5, f)
    c.line(13, 16, 20, 13, 1.5, f)
    c.rect(11, 17, 13, 21, f)


@sym("delivery")
def _(c, f, b):
    # 云 + 向下箭头（传递优化 / 分发缓存）
    for x, y, rx, ry in ((7.5, 9.5, 3.2, 2.9), (15.5, 9.3, 3.4, 3.2),
                         (12, 7.6, 3.3, 3.3)):
        c.ell(x, y, rx, ry, f)
    c.rect(6, 9.5, 18.6, 12.4, f)
    c.line(12, 13.5, 12, 19, 1.5, f)
    c.poly([(9, 16.5), (15, 16.5), (12, 20.5)], f)


@sym("recycle")
def _(c, f, b):
    c.poly([(12, 3.5), (20, 6), (19, 11), (12, 8), (5, 11), (4, 6)], f)
    c.poly([(12, 6), (17.6, 7.6), (17, 9.4), (12, 7.7), (7, 9.4), (6.4, 7.6)], None)
    c.rect(5.5, 10.5, 18.5, 12.5, f)
    c.rect(7, 12.5, 17, 20, f)
    c.rect(9.5, 13.6, 10.7, 18.6, None)
    c.rect(13.3, 13.6, 14.5, 18.6, None)


# ---------------------------------------------------------------- 生成 / 缓存
_ROOT = None
_CACHE: dict[tuple[str, str, str], tk.PhotoImage] = {}

# 侧栏导航复用同一套图形语汇
ALIAS = {"sw": "app", "res": "orphan", "junk": "recycle", "log": "history"}


def init(root):
    global _ROOT
    _ROOT = root


def get(key: str, style: str = "badge", color: str | None = None) -> tk.PhotoImage | None:
    """惰性生成并缓存图标；失败返回 None（界面自动回退为无图标）。

    style=badge 用 tonal 圆角底（表格行）；plain 为透明单色（侧栏导航）。
    """
    key = ALIAS.get(key, key)
    key = key if key in SYM else "app"
    ck = (key, style, str(color))
    if ck in _CACHE:
        return _CACHE[ck]
    bg, fg = TONE.get(PALETTE.get(key, "blue"), TONE["blue"])
    c = _Painter()
    if style == "badge":
        c.badge(bg)
        SYM[key](c, fg, bg)
    else:
        SYM[key](c, color or fg, None)
    try:
        data = base64.b64encode(_png(c.rows())).decode("ascii")
        img = tk.PhotoImage(master=_ROOT, data=data)
    except Exception:
        return None
    _CACHE[ck] = img
    return img


# ---------------------------------------------------------------- 分类映射
# 顺序敏感：先匹配具体产品，再匹配泛化厂商
_BRANDS = [
    (("visual studio code", "vs code", "vscode"), "vscode"),
    (("visual studio",), "dev"),
    (("microsoft edge", "edge browser"), "edge"),
    (("google chrome", "chrome browser"), "chrome"),
    (("mozilla firefox", "firefox"), "firefox"),
    (("microsoft office", "office 20", "word", "excel", "powerpoint", "wps"), "office"),
    (("python",), "python"),
    (("nvidia", "geforce", "radeon", "amd software"), "nvidia"),
    (("adobe", "acrobat", "photoshop", "creative cloud"), "adobe"),
    (("java", "jdk", "jre", "openjdk"), "java"),
    (("node.js", "nodejs"), "node"),
    (("git",), "git"),
    (("steam",), "steam"),
    (("微信", "wechat", "weixin"), "wechat"),
    (("qq", "腾讯qq"), "qq"),
    (("7-zip", "7zip", "winrar", "bandizip"), "7zip"),
    (("docker",), "docker"),
    (("microsoft 365", "microsoft store", "microsoft teams",
      "windows ", ".net", "dotnet", "powershell"), "microsoft"),
]

_JUNK = [
    ("用户临时", "temp"), ("系统临时", "systmp"),
    ("更新下载", "update"), ("错误报告", "report"), ("预读取", "prefetch"),
    ("edge 浏览器", "cache_edge"), ("edge 代码", "cache_code"),
    ("chrome 浏览器", "cache_chrome"), ("chrome 代码", "cache_code"),
    ("缩略图", "thumb"), ("崩溃转储", "crash"), ("传递优化", "delivery"),
    ("回收站", "recycle"),
]


def icon_for(tab: str, obj) -> str:
    """返回该行专属图标 key。"""
    if tab == "sw":
        name = str(getattr(obj, "name", "") or "").lower()
        for words, key in _BRANDS:
            if any(w in name for w in words):
                return key
        kind = str(getattr(obj, "kind", "") or "")
        if "系统组件" in kind or "framework" in kind:
            return "system"
        if "Store" in kind:
            return "store"
        if kind == "MSI":
            return "msi"
        low = name
        if any(k in low for k in ("driver", "驱动", "chipset", "intel ", "realtek",
                                  "graphics", "显卡")):
            return "driver"
        if any(k in low for k in ("redistributable", "runtime", "c++", "framework")):
            return "framework"
        if any(k in low for k in ("mail", "邮箱", "outlook", "foxmail", "thunderbird")):
            return "mail"
        if any(k in low for k in ("cloud", "云盘", "onedrive", "dropbox", "同步",
                                  "vmware", "virtualbox")):
            return "cloud"
        if any(k in low for k in ("terminal", "shell", "putty", "console")):
            return "terminal"
        if any(k in low for k in ("chat", "聊天", "telegram", "discord", "slack",
                                  "钉钉", "飞书", "会议")):
            return "chat"
        if any(k in low for k in ("aida", "tool", "工具", "manager", "utility",
                                  "tweak", "benchmark", "诊断")):
            return "tools"
        if any(k in low for k in ("sdk", "visual", "code", "developer", "编译器")):
            return "dev"
        if any(k in low for k in ("sql", "database", "redis", "mysql")):
            return "database"
        if any(k in low for k in ("antivirus", "defender", "安全", "杀毒", "vpn", "防火墙")):
            return "security"
        if any(k in low for k in ("game", "游戏", "launcher", "epic", "steam",
                                  "5e", "battle", "anticheat")):
            return "game"
        if any(k in low for k in ("zip", "rar", "压缩")):
            return "archive"
        if any(k in low for k in ("player", "media", "视频", "音乐")):
            return "media"
        if any(k in low for k in ("chrome", "edge", "browser", "浏览器")):
            return "browser"
        return "app"

    if tab == "res":
        cat = str(getattr(obj, "category", "") or "")
        if getattr(obj, "is_registry", False) or "注册表" in cat or "卸载项" in cat:
            return "reg"
        if "无主" in cat:
            return "history"
        if "文件残留" in cat:
            return "folder"
        if "孤儿" in cat or "失效" in cat:
            return "orphan"
        return "file"

    cat = str(getattr(obj, "category", "") or "")
    low = cat.lower()
    for word, key in _JUNK:
        if word in low:
            return key
    if "cache" in low or "缓存" in cat:
        return "cache_code"
    return "temp"


def available() -> int:
    return len(SYM)


if __name__ == "__main__":
    r = tk.Tk()
    r.withdraw()
    init(r)
    bad = []
    for k in SYM:
        im = get(k)
        if im is None or im.width() != SIZE or im.height() != SIZE:
            bad.append(k)
        p = get(k, "plain")
        if p is None:
            bad.append(k + "/plain")
    print("ICONS", len(SYM), "| BAD", bad, "| CACHE", len(_CACHE))
    assert not bad, "图标生成失败：" + str(bad)
    print("ICON LIB OK")
    r.destroy()
