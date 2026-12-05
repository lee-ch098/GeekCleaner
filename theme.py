# -*- coding: utf-8 -*-
"""GeekCleaner 设计系统：Material 3 色彩 token + 8pt 网格 + Canvas 自绘组件。

将 UI 设计系统的规范映射到 tkinter/ttk 可实现范围：
- 色彩：M3 Blue tonal palette + 中性灰阶 + 语义色（WCAG AA 对比度）
- 排版：15 / 11 / 10 / 9pt 四级字阶，标题与正文形成字重对比
- 间距：4pt 子网格（4/8/12/16/24/32/40/48）
- 圆角：卡片 12 / 按钮 10 / 胶囊全圆角
- 状态：Default / Hover / Active / Focus / Disabled 全覆盖
"""
from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import i18n
import icons

# ---------------------------------------------------------------- 色彩 token
PRIMARY = "#0B57D0"
PRIMARY_HOVER = "#0A4CBB"
PRIMARY_PRESSED = "#08409E"
ON_PRIMARY = "#FFFFFF"
PRIMARY_CONTAINER = "#D9E5FF"
PRIMARY_CONTAINER_SOFT = "#EEF4FF"
ON_PRIMARY_CONTAINER = "#0A3280"

SURFACE = "#FFFFFF"
SURFACE_DIM = "#F5F8FC"
SURFACE_VARIANT = "#EDF2F9"
SURFACE_ROW_ALT = "#F6F9FE"
SURFACE_HOVER = "#EAF2FE"
OUTLINE = "#DAE3EF"
OUTLINE_VARIANT = "#E9EEF6"

ON_SURFACE = "#161B26"
ON_SURFACE_VARIANT = "#5A6578"
ON_SURFACE_MUTED = "#8B95A7"

SUCCESS = "#0E7A4E"
WARNING = "#9A5B00"
ERROR = "#C62828"
ERROR_HOVER = "#AD2222"
ERROR_PRESSED = "#931C1C"
ACCENT = "#0E7490"

# 图表系列色（与上方语义色同色系，用于分区/类型条形图）
SERIES = ["#0B57D0", "#0E7490", "#0E7A4E", "#9A5B00", "#6844B8",
          "#B03A6B", "#0F6FA8", "#5B687C"]

# ---------------------------------------------------------------- 间距 / 圆角
S1, S2, S3, S4, S5, S6, S8, S10, S12 = 4, 8, 12, 16, 20, 24, 32, 40, 48
R_CARD, R_BTN, R_CHIP = 12, 10, 999

# ---------------------------------------------------------------- 字阶
F = {
    "display": ("Microsoft YaHei UI", 15, "bold"),
    "title": ("Microsoft YaHei UI", 11, "bold"),
    "body": ("Microsoft YaHei UI", 10),
    "body_b": ("Microsoft YaHei UI", 10, "bold"),
    "label": ("Microsoft YaHei UI", 9),
    "label_b": ("Microsoft YaHei UI", 9, "bold"),
    "num": ("Segoe UI", 12, "bold"),
    "metric": ("Segoe UI", 14, "bold"),
    "mono": ("Consolas", 9),
}


def init_fonts(root=None):
    """按系统可用字体做优雅降级（打包到其他机器也不会用到缺失字体）。"""
    try:
        fams = set(tkfont.families(root))
    except Exception:
        fams = set()
    body = next((x for x in ("Microsoft YaHei UI", "Noto Sans SC", "Segoe UI") if x in fams),
                "Microsoft YaHei UI")
    num = "Segoe UI" if "Segoe UI" in fams else body
    mono = "Consolas" if "Consolas" in fams else body
    F.update({
        "display": (body, 15, "bold"),
        "title": (body, 11, "bold"),
        "body": (body, 10),
        "body_b": (body, 10, "bold"),
        "label": (body, 9),
        "label_b": (body, 9, "bold"),
        "num": (num, 12, "bold"),
        "metric": (num, 14, "bold"),
        "mono": (mono, 9),
    })


# ---------------------------------------------------------------- 布局状态
def packed(widget) -> bool:
    """安全判断 widget 是否由 pack 管理（pack_info 对未 pack 会抛 TclError）。"""
    try:
        return bool(widget.pack_info())
    except tk.TclError:
        return False


def placed(widget) -> bool:
    """安全判断 widget 是否由 place 管理。"""
    try:
        return bool(widget.place_info())
    except tk.TclError:
        return False


# ---------------------------------------------------------------- 绘图基础
def rounded_rect(cv, x0, y0, x1, y1, r, fill, outline="", width=1, tags=()):
    """用平滑多边形逼近圆角矩形；fill='' 表示仅描边。"""
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    if r <= 0:
        return cv.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline,
                                   width=width, tags=tags)
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for d in range(0, 91, 15):
            a = math.radians(a0 + d)
            pts.extend((cx + r * math.cos(a), cy + r * math.sin(a)))
    return cv.create_polygon(pts, smooth=True, fill=fill, outline=outline,
                             width=width, tags=tags)


def draw_icon(cv, key, x, y, color, tags=()):
    """16x16 线性图标，x/y 为左上角；与文字基线对齐。"""
    if key == "sw":
        cv.create_rectangle(x + 1, y + 1, x + 15, y + 15, outline=color, width=1.3, tags=tags)
        for dy, ln in ((5, 10), (8, 10), (11, 6)):
            cv.create_line(x + 4, y + dy, x + 4 + ln, y + dy, fill=color, width=1.3, tags=tags)
    elif key == "res":
        cv.create_polygon(x + 7, y + 1, x + 13, y + 7, x + 7, y + 13, x + 1, y + 7,
                          outline=color, fill="", width=1.3, tags=tags)
        cv.create_line(x + 7, y + 4, x + 7, y + 10, fill=color, width=1.3, tags=tags)
        cv.create_line(x + 4, y + 7, x + 10, y + 7, fill=color, width=1.3, tags=tags)
    elif key == "junk":
        cv.create_line(x + 3, y + 4, x + 13, y + 4, fill=color, width=1.3, tags=tags)
        cv.create_line(x + 6, y + 2, x + 10, y + 2, fill=color, width=1.3, tags=tags)
        cv.create_rectangle(x + 4, y + 5, x + 12, y + 15, outline=color, width=1.3, tags=tags)
        cv.create_line(x + 7, y + 8, x + 7, y + 12, fill=color, width=1.3, tags=tags)
        cv.create_line(x + 9, y + 8, x + 9, y + 12, fill=color, width=1.3, tags=tags)
    else:  # log
        for dy, ln in ((4, 11), (8, 8), (12, 11)):
            cv.create_line(x + 2, y + dy, x + 2 + ln, y + dy, fill=color, width=1.3, tags=tags)


# ---------------------------------------------------------------- 按钮
_VARIANTS = {
    "filled":   dict(bg=PRIMARY, fg=ON_PRIMARY, hover=PRIMARY_HOVER,
                     press=PRIMARY_PRESSED, line=""),
    "tonal":    dict(bg=PRIMARY_CONTAINER, fg=ON_PRIMARY_CONTAINER, hover="#C9DAFF",
                     press="#B9CEFA", line=""),
    "outlined": dict(bg=SURFACE, fg=PRIMARY, hover=SURFACE_VARIANT,
                     press="#E1E9F5", line=OUTLINE),
    "text":     dict(bg=None, fg=ON_SURFACE_VARIANT, hover=SURFACE_VARIANT,
                     press="#E1E9F5", line=""),
    "danger":   dict(bg=ERROR, fg="#FFFFFF", hover=ERROR_HOVER,
                     press=ERROR_PRESSED, line=""),
}


class RoundedButton(tk.Canvas):
    """M3 五层级按钮，含 hover / active / focus / disabled 状态。"""

    def __init__(self, master, text, command=None, variant="outlined",
                 height=40, min_width=84, padx=S5, parent_bg=SURFACE, icon=None):
        self._text = text
        self._command = command
        self._variant = variant
        self._height = height
        self._parent_bg = parent_bg
        self._icon = icon
        self._padx, self._min_width = padx, min_width
        self._hover = self._pressed = self._focus = False
        self._enabled = True
        width = max(min_width, tkfont.Font(font=F["body_b"]).measure(i18n.tr(text))
                    + padx * 2 + (30 if icon else 0))
        super().__init__(master, width=width, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0, takefocus=1)
        self._width = width
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e: self._state(hover=True))
        self.bind("<Leave>", lambda _e: self._state(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda _e: self._state(pressed=True) if self._enabled else None)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda _e: self._state(focus=True))
        self.bind("<FocusOut>", lambda _e: self._state(focus=False))
        self.bind("<KeyPress-Return>", lambda _e: self._fire())
        self.bind("<KeyPress-space>", lambda _e: self._fire())
        self._draw()

    def _state(self, **kw):
        changed = False
        for k, v in kw.items():
            attr = "_" + k
            if getattr(self, attr) != v:
                setattr(self, attr, v)
                changed = True
        if changed:
            self._draw()

    def _release(self, _e):
        was = self._pressed
        self._state(pressed=False)
        if was and self._enabled and self._hover:
            self._fire()

    def _fire(self):
        if self._enabled and self._command:
            self._command()

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        if not enabled:
            self._hover = self._pressed = False
        self._draw()

    def _colors(self):
        v = _VARIANTS[self._variant]
        if not self._enabled:
            return SURFACE_VARIANT, ON_SURFACE_MUTED, OUTLINE_VARIANT
        if self._pressed:
            bg = v["press"]
        elif self._hover:
            bg = v["hover"]
        else:
            bg = v["bg"] if v["bg"] is not None else self._parent_bg
        return bg, v["fg"], v["line"]

    def _draw(self):
        self.delete("all")
        w = self.winfo_width() or self._width
        h = self.winfo_height() or self._height
        bg, fg, line = self._colors()
        inset = 1 if self._pressed and self._enabled else 0
        rounded_rect(self, 1 + inset, 1 + inset, w - 1 - inset, h - 2 - inset,
                     R_BTN, fill=bg, outline=line, width=1)
        if self._focus and self._enabled:
            rounded_rect(self, 0, 0, w - 1, h - 1, R_BTN + 1,
                         fill="", outline=PRIMARY, width=2)
        if self._icon:
            img = icons.get(self._icon, "plain", color=fg)
            tw = tkfont.Font(font=F["body_b"]).measure(i18n.tr(self._text))
            x0 = max(8, (w - (24 + 6 + tw)) // 2)
            if img:
                self.create_image(x0, h // 2, image=img, anchor="w")
            self.create_text(x0 + 30, h // 2, text=self._text, anchor="w",
                             fill=fg, font=F["body_b"])
        else:
            self.create_text(w // 2, h // 2, text=self._text, fill=fg, font=F["body_b"])

    def set_label(self, text, command=None):
        self._text = text
        if command is not None:
            self._command = command
        width = max(self._min_width,
                    tkfont.Font(font=F["body_b"]).measure(i18n.tr(text))
                    + self._padx * 2 + (30 if self._icon else 0))
        if width != self._width:
            self._width = width
            self.configure(width=width)
        self._draw()


# ---------------------------------------------------------------- 胶囊标签
_TONES = {
    "neutral": (SURFACE_VARIANT, ON_SURFACE_VARIANT, OUTLINE_VARIANT),
    "primary": (PRIMARY_CONTAINER, ON_PRIMARY_CONTAINER, ""),
    "success": ("#E4F3EA", SUCCESS, ""),
    "warning": ("#FFF1DC", WARNING, ""),
    "danger":  ("#FBE9E9", ERROR, ""),
}


class Chip(tk.Canvas):
    def __init__(self, master, text, tone="neutral", parent_bg=SURFACE_DIM,
                 height=26, min_width=32, padx=S3):
        self._text = str(text)
        self._tone = tone
        self._parent_bg = parent_bg
        self._height = height
        self._min_width, self._padx = min_width, padx
        width = max(min_width, tkfont.Font(font=F["label"]).measure(i18n.tr(self._text)) + padx * 2)
        super().__init__(master, width=width, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0)
        self._width = width
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    def set(self, text=None, tone=None):
        if text is not None:
            self._text = str(text)
        if tone is not None:
            self._tone = tone
        width = max(self._min_width,
                    tkfont.Font(font=F["label"]).measure(i18n.tr(self._text)) + self._padx * 2)
        if width != self._width:
            self._width = width
            self.configure(width=width)
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width() or self._width
        h = self.winfo_height() or self._height
        bg, fg, line = _TONES.get(self._tone, _TONES["neutral"])
        rounded_rect(self, 1, 1, w - 1, h - 2, h // 2, fill=bg, outline=line, width=1)
        self.create_text(w // 2, h // 2, text=self._text, fill=fg, font=F["label"])


# ---------------------------------------------------------------- KPI 指标卡
class Metric(tk.Canvas):
    """tonal 图标 + 大数字 + 标签，左缘语义色条；用于标题行内联 KPI 带。"""

    def __init__(self, master, label, value="0", icon="app", tone="primary",
                 width=112, height=52, parent_bg=SURFACE_DIM):
        self._label, self._value = label, str(value)
        self._icon, self._tone = icon, tone
        self._w, self._h = width, height
        super().__init__(master, width=width, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0)
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    def set(self, value=None, tone=None):
        if value is not None:
            self._value = str(value)
        if tone is not None:
            self._tone = tone
        self._draw()

    def set_meta(self, label=None, icon=None, tone=None):
        """切换指标语义（空间总览页复用同一组 KPI 卡）。"""
        changed = False
        for attr, value in (("_label", label), ("_icon", icon), ("_tone", tone)):
            if value is not None and getattr(self, attr) != value:
                setattr(self, attr, value)
                changed = True
        if changed:
            self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width() or self._w
        h = self.winfo_height() or self._h
        rounded_rect(self, 1, 1, w - 1, h - 2, 10,
                     fill=SURFACE, outline=OUTLINE, width=1)
        accent = _TONES.get(self._tone, _TONES["neutral"])[1]
        rounded_rect(self, 1, 11, 4, h - 12, 1.5, fill=accent, outline="", width=1)
        img = icons.get(self._icon, "plain", color=accent)
        if img:
            self.create_image(12, h // 2, image=img, anchor="w")
        numfont = F["metric"]
        if tkfont.Font(font=F["metric"]).measure(str(self._value)) > max(20, w - 50):
            numfont = (F["metric"][0], 12, "bold")  # 长数值（如 186.0 MB）自动缩字号
        self.create_text(44, h // 2 - 9, text=self._value, anchor="w",
                         font=numfont, fill=ON_SURFACE)
        label = i18n.metric_label(self._label)
        labelfont = tkfont.Font(font=F["label"])
        avail = max(20, w - 50)
        if labelfont.measure(label) > avail:
            while len(label) > 1 and labelfont.measure(label + "…") > avail:
                label = label[:-1]
            label += "…"
        self.create_text(44, h // 2 + 10, text=label, anchor="w",
                         font=F["label"], fill=ON_SURFACE_VARIANT)


# ---------------------------------------------------------------- 筛选胶囊
class ToggleChip(tk.Canvas):
    """可点击筛选 Chip：选中 tonal、悬停描边、未选中中性。"""

    def __init__(self, master, text, command, selected=False, height=26,
                 parent_bg=SURFACE, padx=S3):
        self._text, self._command = str(text), command
        self._selected, self._hover = bool(selected), False
        self._h, self._padx = height, padx
        width = max(44, tkfont.Font(font=F["label"]).measure(i18n.tr(self._text)) + padx * 2)
        super().__init__(master, width=width, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0)
        self._width = width
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e: self._state(True))
        self.bind("<Leave>", lambda _e: self._state(False))
        self.bind("<ButtonRelease-1>", lambda _e: self._command and self._command())
        self._draw()

    def _state(self, value):
        if self._hover != value:
            self._hover = value
            self._draw()

    def set_selected(self, value):
        if self._selected != bool(value):
            self._selected = bool(value)
            self._draw()

    def set_text(self, text):
        text = str(text)
        if text == self._text:
            return
        self._text = text
        width = max(44, tkfont.Font(font=F["label"]).measure(i18n.tr(text)) + self._padx * 2)
        if width != self._width:
            self._width = width
            self.configure(width=width)
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width() or self._width
        h = self.winfo_height() or self._h
        if self._selected:
            bg, fg, line = PRIMARY_CONTAINER, ON_PRIMARY_CONTAINER, ""
        elif self._hover:
            bg, fg, line = SURFACE_VARIANT, PRIMARY, OUTLINE
        else:
            bg, fg, line = SURFACE, ON_SURFACE_VARIANT, OUTLINE
        rounded_rect(self, 1, 1, w - 1, h - 2, h // 2,
                     fill=bg, outline=line, width=1)
        self.create_text(w // 2, h // 2, text=self._text, fill=fg,
                         font=F["label_b"] if self._selected else F["label"])


# ---------------------------------------------------------------- 空 / 加载状态
class EmptyState(tk.Frame):
    """表格无数据时的居中结果态；busy=True 时副标题显示脉冲加载点。"""

    def __init__(self, master, width=320, height=214, parent_bg=SURFACE):
        super().__init__(master, bg=parent_bg, width=width, height=height)
        self.pack_propagate(False)
        self._action = None
        self._glyph = None
        self._busy = False
        self._step = 0
        self._base_sub = ""

        self.cv = tk.Canvas(self, width=96, height=96, bg=parent_bg,
                            highlightthickness=0, bd=0)
        self.cv.pack(pady=(0, S2))
        self.cv.create_oval(6, 6, 90, 90, fill=SURFACE_VARIANT, outline="")
        for x, y in ((10, 48), (86, 48), (48, 8), (48, 88), (18, 20), (78, 76)):
            self.cv.create_oval(x - 2, y - 2, x + 2, y + 2,
                                fill=OUTLINE, outline="")
        self.title = tk.Label(self, text="", font=F["title"], bg=parent_bg,
                              fg=ON_SURFACE)
        self.title.pack(pady=(S2, 0))
        self.sub = tk.Label(self, text="", font=F["label"], bg=parent_bg,
                            fg=ON_SURFACE_VARIANT, wraplength=290, justify="center")
        self.sub.pack(pady=(S1, 0))
        self.action = RoundedButton(self, "刷新扫描", None, "outlined", 34, 108,
                                    parent_bg=parent_bg, icon="refresh")
        self.action.pack(pady=(S4, 0))

    def show(self, icon, title, sub, action_text=None, action=None, busy=False):
        self.cv.delete("glyph")
        base = icons.get(icon, "badge")
        self._glyph = base.zoom(2, 2) if base else None
        if self._glyph:
            self.cv.create_image(48, 48, image=self._glyph, tags="glyph")
        self.title.configure(text=title)
        self._base_sub = sub
        self.sub.configure(text=sub)
        self._busy, self._action = busy, action
        if action_text and action and not busy:
            self.action.set_label(action_text, action)
            if not packed(self.action):
                self.action.pack(pady=(S4, 0))
        elif packed(self.action):
            self.action.pack_forget()

    def pulse(self):
        if not self._busy or not placed(self):
            return
        self._step = (self._step + 1) % 4
        self.sub.configure(text=self._base_sub + " " + "·" * (self._step or 1))


# ---------------------------------------------------------------- 卡片
class Card(tk.Frame):
    """圆角描边卡片，内容放在 .body 中（M3 outlined card）。"""

    def __init__(self, master, pad=0, parent_bg=SURFACE_DIM, bg=SURFACE, radius=R_CARD):
        super().__init__(master, bg=parent_bg, highlightthickness=0, bd=0)
        self._pad, self._bg, self._radius, self._parent_bg = pad, bg, radius, parent_bg
        self.cv = tk.Canvas(self, bg=parent_bg, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.body = tk.Frame(self.cv, bg=bg, highlightthickness=0, bd=0)
        self._win = self.cv.create_window((pad, pad), window=self.body, anchor="nw")
        self.cv.bind("<Configure>", self._resize)

    def _resize(self, e):
        self.cv.delete("cardbg")
        rounded_rect(self.cv, 1, 1, max(2, e.width - 2), max(2, e.height - 2),
                     self._radius, fill=self._bg, outline=OUTLINE, width=1, tags="cardbg")
        self.cv.tag_lower("cardbg")
        self.cv.itemconfig(self._win, width=max(1, e.width - 2 * self._pad),
                           height=max(1, e.height - 2 * self._pad))
        self.cv.coords(self._win, self._pad, self._pad)


# ---------------------------------------------------------------- 搜索框
class SearchBox(tk.Canvas):
    def __init__(self, master, textvariable, width=228, height=38, parent_bg=SURFACE):
        super().__init__(master, width=width, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0)
        self._width, self._height, self._parent_bg = width, height, parent_bg
        self._focus = False
        self._entry = tk.Entry(self, textvariable=textvariable, font=F["body"],
                               relief="flat", bd=0, bg=SURFACE_VARIANT,
                               fg=ON_SURFACE, insertbackground=PRIMARY,
                               highlightthickness=0, disabledbackground=SURFACE_VARIANT)
        self._win = self.create_window((34, 3), window=self._entry, anchor="nw")
        self._entry.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self._entry.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    def _set_focus(self, value):
        self._focus = value
        self._draw()

    def _draw(self):
        self.delete("glass")
        w = self.winfo_width() or self._width
        h = self.winfo_height() or self._height
        rounded_rect(self, 1, 1, w - 1, h - 2, h // 2,
                     fill=SURFACE_VARIANT, outline=PRIMARY if self._focus else OUTLINE,
                     width=2 if self._focus else 1, tags="glass")
        self.create_oval(13, h // 2 - 7, 24, h // 2 + 4,
                         outline=PRIMARY if self._focus else ON_SURFACE_MUTED,
                         width=1.4, tags="glass")
        self.create_line(24, h // 2 + 4, 28, h // 2 + 8,
                         fill=PRIMARY if self._focus else ON_SURFACE_MUTED,
                         width=1.4, tags="glass")
        self.itemconfig(self._win, width=max(1, w - 36 - 26))
        self.coords(self._win, 34, max(2, (h - 22) // 2))
        self.tag_raise(self._win)


# ---------------------------------------------------------------- 侧栏导航项
class NavItem(tk.Canvas):
    def __init__(self, master, key, label, command, count="0",
                 height=44, parent_bg=SURFACE_DIM):
        self._key, self._label, self._command = key, label, command
        self._count, self._height, self._parent_bg = str(count), height, parent_bg
        self._selected = self._hover = self._pressed = False
        super().__init__(master, height=height, bg=parent_bg,
                        highlightthickness=0, bd=0, takefocus=1)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e: self._state(hover=True))
        self.bind("<Leave>", lambda _e: self._state(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda _e: self._state(pressed=True))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<KeyPress-Return>", lambda _e: self._command())
        self._draw()

    def _state(self, **kw):
        changed = False
        for k, v in kw.items():
            attr = "_" + k
            if getattr(self, attr) != v:
                setattr(self, attr, v)
                changed = True
        if changed:
            self._draw()

    def _release(self, _e):
        was = self._pressed
        self._state(pressed=False)
        if was and self._hover:
            self._command()

    def set_selected(self, value: bool):
        if self._selected != value:
            self._selected = value
            self._draw()

    def set_count(self, value):
        self._count = str(value)
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width() or 200
        h = self.winfo_height() or self._height
        if self._selected:
            bg, fg, icon = PRIMARY_CONTAINER, ON_PRIMARY_CONTAINER, PRIMARY
        elif self._hover:
            bg, fg, icon = SURFACE_VARIANT, ON_SURFACE, PRIMARY
        else:
            bg, fg, icon = self._parent_bg, ON_SURFACE_VARIANT, ON_SURFACE_MUTED
        inset = 1 if self._pressed else 0
        rounded_rect(self, S2 + inset, 2 + inset, w - S2 - inset, h - 3 - inset,
                     R_BTN, fill=bg, outline="", width=1)
        if self._selected:
            rounded_rect(self, S2, 10, S2 + 3, h - 11, 2,
                         fill=PRIMARY, outline="", width=1)
        img = icons.get(self._key, "plain", color=icon)
        if img:
            self.create_image(18, h // 2, image=img, anchor="w")
        else:
            draw_icon(self, self._key, 22, h // 2 - 8, icon)
        cw = max(24, tkfont.Font(font=F["label"]).measure(self._count) + 16)
        label = i18n.tr(self._label)
        navfont = tkfont.Font(font=F["body_b"] if self._selected else F["body"])
        avail = max(30, w - S4 - cw - 62)
        if navfont.measure(label) > avail:
            while len(label) > 1 and navfont.measure(label + "…") > avail:
                label = label[:-1]
            label += "…"
        self.create_text(50, h // 2, text=label, fill=fg,
                         font=F["body_b"] if self._selected else F["body"], anchor="w")
        rounded_rect(self, w - S4 - cw, h // 2 - 10, w - S4, h // 2 + 10, 10,
                     fill=SURFACE if self._selected else SURFACE_VARIANT,
                     outline=OUTLINE_VARIANT, width=1)
        self.create_text(w - S4 - cw / 2, h // 2, text=self._count,
                         fill=PRIMARY if self._selected else ON_SURFACE_VARIANT,
                         font=F["label"])


# ---------------------------------------------------------------- ttk 样式
def apply_style(root):
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure("GC.Treeview", font=F["body"], rowheight=36,
                 background=SURFACE, fieldbackground=SURFACE,
                 foreground=ON_SURFACE, borderwidth=0, relief="flat")
    st.configure("GC.Treeview.Heading", font=F["label_b"],
                 background=SURFACE_VARIANT, foreground=ON_SURFACE_VARIANT,
                 relief="flat", borderwidth=0, padding=(S3, S2))
    st.map("GC.Treeview.Heading", background=[("active", "#E1EAF7")])
    st.map("GC.Treeview", background=[("selected", PRIMARY_CONTAINER)],
           foreground=[("selected", ON_PRIMARY_CONTAINER)])
    st.configure("GC.Vertical.TScrollbar", background="#C9D5E6",
                 troughcolor=SURFACE, bordercolor=SURFACE,
                 arrowcolor=ON_SURFACE_VARIANT, relief="flat", width=10)
    st.configure("GC.Horizontal.TScrollbar", background="#C9D5E6",
                 troughcolor=SURFACE, bordercolor=SURFACE,
                 arrowcolor=ON_SURFACE_VARIANT, relief="flat")
    st.configure("GC.TCheckbutton", font=F["label"], background=SURFACE,
                 foreground=ON_SURFACE_VARIANT, relief="flat", padding=(S2, S1))
    st.map("GC.TCheckbutton", background=[("active", SURFACE)],
           foreground=[("active", PRIMARY)])
    st.configure("GC.Horizontal.TProgressbar", background=PRIMARY,
                 troughcolor=SURFACE_VARIANT, bordercolor=SURFACE_VARIANT,
                 lightcolor=PRIMARY, darkcolor=PRIMARY, thickness=6)
    st.configure("GC.TFrame", background=SURFACE_DIM)
    st.configure("GC.TLabel", background=SURFACE_DIM, foreground=ON_SURFACE, font=F["body"])
    return st
