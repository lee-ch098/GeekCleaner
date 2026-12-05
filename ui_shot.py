# -*- coding: utf-8 -*-
"""生成真实窗口截图用于视觉验收：8 个板块逐页出图。

空间页先做一次限时只读分区扫描，确保截图展示真实文件分布而非空状态。
"""
from __future__ import annotations

import os

from PIL import ImageGrab

import ui

app = ui.App()
app.disk_seconds = 15.0  # 截图用的限时扫描，避免长时间占用
state = {"n": 0, "i": 0, "s": 0}
BASE = os.path.dirname(os.path.abspath(__file__))
PAGES = [("sw", "ui_preview.png"), ("res", "ui_res.png"),
         ("junk", "ui_junk.png"), ("log", "ui_log.png"),
         ("overview", "ui_overview.png"), ("disk", "ui_disk.png"),
         ("files", "ui_files.png"), ("types", "ui_types.png")]


def prepare():
    try:
        app.attributes("-topmost", True)
        app.lift()
        app.geometry("+24+24")
        app.update_idletasks()
        app.update()
    except Exception as ex:
        print("WARN prepare:", ex)
    app.after(500, step)


def shot(key, name):
    try:
        full = ImageGrab.grab()
        pw, ph = full.size
        logical_w = max(1, app.winfo_screenwidth())
        scale = pw / logical_w
        x, y = app.winfo_rootx(), app.winfo_rooty()
        w, h = app.winfo_width(), app.winfo_height()
        bbox = (max(0, int((x - 8) * scale)), max(0, int((y - 40) * scale)),
                min(pw, int((x + w + 8) * scale)),
                min(ph, int((y + h + 8) * scale)))
        img = full.crop(bbox)
        img.save(os.path.join(BASE, name))
        print("SHOT", key, name, img.size, "| scale", round(scale, 3))
    except Exception as ex:
        print("SHOT FAILED", key, ex)


def step():
    if state["i"] >= len(PAGES):
        print("ALL SHOTS DONE")
        app.destroy()
        return
    key, name = PAGES[state["i"]]
    app._switch_tab(key)
    app.update_idletasks()
    app.update()
    app.after(320, lambda: capture_then_next(key, name))


def capture_then_next(key, name):
    shot(key, name)
    state["i"] += 1
    app.after(100, step)


def wait_space():
    state["s"] += 1
    if not app.disk_busy or state["s"] > 90:
        print("SPACE SCAN READY | busy", app.disk_busy, "| waits", state["s"])
        prepare()
    else:
        app.after(500, wait_space)


def wait():
    state["n"] += 1
    ready = (not app._busy and app.software
             and len(app.trees["sw"].get_children()) > 0)
    if ready or state["n"] > 120:
        app._switch_tab("overview")  # 触发只读分区扫描（auto_disk_scan=True）
        app.after(300, wait_space)
    else:
        app.after(500, wait)


app.after(800, wait)
app.mainloop()
