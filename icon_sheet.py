# -*- coding: utf-8 -*-
"""开发验收工具：把图标库拼成一张总览图（不参与打包）。"""
from __future__ import annotations

import io
import os
import tkinter as tk

from PIL import Image, ImageDraw, ImageFont

import icons
from theme import F, ON_SURFACE_VARIANT, SURFACE_DIM, SURFACE

root = tk.Tk()
root.withdraw()
icons.init(root)

CELL_W, CELL_H = 122, 64
COLS = 8
keys = sorted(icons.SYM)
rows = (len(keys) + COLS - 1) // COLS
W, H = COLS * CELL_W, rows * CELL_H + 40

sheet = Image.new("RGB", (W, H), SURFACE_DIM)
d = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 11)
    title_font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 14)
except OSError:
    font = title_font = ImageFont.load_default()

d.text((16, 10), f"GeekCleaner 行图标库  ·  {len(keys)} 枚", fill="#161B26", font=title_font)

for i, key in enumerate(keys):
    cx, cy = (i % COLS) * CELL_W, (i // COLS) * CELL_H + 40
    d.rounded_rectangle((cx + 4, cy + 2, cx + CELL_W - 4, cy + CELL_H - 4),
                        radius=10, fill=SURFACE, outline="#DAE3EF")
    c = icons._Painter()
    bg, fg = icons.TONE.get(icons.PALETTE.get(key, "blue"), icons.TONE["blue"])
    c.badge(bg)
    icons.SYM[key](c, fg, bg)
    im = Image.open(io.BytesIO(icons._png(c.rows()))).convert("RGBA")
    sheet.paste(im, (cx + 12, cy + 18), im)
    d.text((cx + 44, cy + 24), key, fill=ON_SURFACE_VARIANT, font=font)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons_preview.png")
sheet.save(OUT)
print("SHEET", OUT, sheet.size)
root.destroy()
