# -*- coding: utf-8 -*-
"""空间分析板块：总览 / 分区文件 / 大文件 / 文件类型。

与原有「卸载清理」业务完全解耦：本模块只读、只展示、只定位，不提供删除入口。
app 为 ui.App 实例；所有状态挂在 app 上，页面组件挂在 app.space_widgets[tab]。
"""
from __future__ import annotations

import csv
import os
import queue
import threading
import time
import traceback
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import core
import disk
import icons
import theme as T

TABS = ("overview", "disk", "files", "types")

DISK_COLS = [
    ("name", "名称", 210, "w"),
    ("kind", "类型", 84, "center"),
    ("size", "大小", 96, "e"),
    ("ratio", "占最大项", 88, "e"),
    ("items", "项目数", 84, "e"),
    ("mtime", "修改时间", 126, "center"),
    ("path", "完整路径", 220, "w"),
]
FILES_COLS = [
    ("name", "文件名", 230, "w"),
    ("size", "大小", 96, "e"),
    ("cat", "类别", 90, "center"),
    ("ext", "扩展名", 90, "center"),
    ("mtime", "修改时间", 126, "center"),
    ("dir", "所在目录", 260, "w"),
]
TYPES_COLS = [
    ("ext", "扩展名", 120, "w"),
    ("cat", "类别", 120, "center"),
    ("count", "文件数", 110, "e"),
    ("size", "总大小", 120, "e"),
    ("avg", "平均大小", 120, "e"),
    ("ratio", "空间占比", 110, "e"),
]

THRESHOLDS = [(0, "全部"), (100, "≥100 MB"), (500, "≥500 MB"), (1024, "≥1 GB")]
CATEGORIES = ["全部", "文档", "图片", "视频", "音频", "压缩包", "程序", "代码", "数据库", "系统", "其它"]

EMPTY_HINT = {
    "disk": ("folder", "此目录还没有内容", "进入分区后双击文件夹可逐层查看所有文件"),
    "files": ("files", "尚未生成大文件榜", "扫描分区后即可按大小查看占用最高的文件"),
    "types": ("types", "尚未统计文件类型", "扫描分区后即可按扩展名查看空间分布"),
}


# ---------------------------------------------------------------- 自绘组件
class BarList(tk.Canvas):
    """横向条形榜：图标 + 主/副标题 + 数值 + 占比条，支持 1/2 列、悬停与点击下钻。"""

    def __init__(self, master, on_pick=None, row_h=44, parent_bg=T.SURFACE, cols=1):
        self._rows: list[dict] = []
        self._on_pick = on_pick
        self._row_h = row_h
        self._cols = max(1, cols)
        self._hover = -1
        super().__init__(master, bg=parent_bg, highlightthickness=0, bd=0)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda _e: self._hover_off())
        self.bind("<Button-1>", self._click)

    def set_rows(self, rows):
        self._rows = list(rows)
        self._hover = -1
        self._draw()

    def _hover_off(self):
        if self._hover != -1:
            self._hover = -1
            self._draw()

    def _slot(self, x, y, w):
        colw = max(1, (w - 8) // self._cols)
        row = max(0, int(y // self._row_h))
        col = min(self._cols - 1, max(0, int(x // colw)))
        return row * self._cols + col

    def _motion(self, event):
        w = self.winfo_width() or 420
        idx = self._slot(event.x, event.y, w)
        new = idx if 0 <= idx < len(self._rows) else -1
        if new != self._hover:
            self._hover = new
            self._draw()

    def _click(self, event):
        w = self.winfo_width() or 420
        idx = self._slot(event.x, event.y, w)
        if self._on_pick and 0 <= idx < len(self._rows):
            self._on_pick(self._rows[idx])

    def _draw(self):
        self.delete("all")
        w = self.winfo_width() or 420
        h = self.winfo_height() or 200
        if not self._rows:
            self.create_text(w // 2, min(70, h // 2),
                             text="暂未扫描 · 点击「扫描当前分区」生成",
                             fill=T.ON_SURFACE_MUTED, font=T.F["label"])
            return
        maxv = max((r.get("value", 0) for r in self._rows), default=0) or 1
        colw = max(1, (w - 8) // self._cols)
        visible_rows = max(1, h // self._row_h)
        for idx, row in enumerate(self._rows[:visible_rows * self._cols]):
            r, c = divmod(idx, self._cols)
            y = r * self._row_h + 2
            x0, x1 = 4 + c * colw, 4 + (c + 1) * colw - 8
            if x1 - x0 < 130:
                continue
            if idx == self._hover:
                T.rounded_rect(self, x0 - 2, y - 1, x1 + 2, y + self._row_h - 4, 8,
                               fill=T.SURFACE_HOVER, outline="", width=1)
            img = icons.get(row.get("icon", "file"), "badge")
            if img:
                self.create_image(x0 + 2, y + self._row_h * 0.36,
                                  image=img, anchor="w")
            self.create_text(x0 + 32, y + self._row_h * 0.19,
                             text=str(row.get("label", ""))[:26],
                             anchor="w", font=T.F["body_b"], fill=T.ON_SURFACE)
            self.create_text(x0 + 32, y + self._row_h * 0.53,
                             text=str(row.get("sub", ""))[:34],
                             anchor="w", font=T.F["label"], fill=T.ON_SURFACE_MUTED)
            self.create_text(x1, y + self._row_h * 0.19,
                             text=str(row.get("text", "")),
                             anchor="e", font=T.F["num"], fill=T.ON_SURFACE)
            bx0, bx1 = x0 + 32, x1
            by = y + self._row_h - 9
            T.rounded_rect(self, bx0, by, bx1, by + 4, 2,
                           fill=T.SURFACE_VARIANT, outline="", width=1)
            frac = max(0.0, min(1.0, row.get("value", 0) / maxv))
            if frac > 0:
                T.rounded_rect(self, bx0, by,
                               max(bx0 + 3, bx0 + (bx1 - bx0) * frac), by + 4, 2,
                               fill=row.get("color", T.PRIMARY), outline="", width=1)


class DrivePanel(tk.Canvas):
    """分区容量卡：盘符 / 卷标 / 使用率 / 容量条，点击整行进入该分区。"""

    def __init__(self, master, on_pick=None, row_h=64, parent_bg=T.SURFACE):
        self._drives: list[disk.Drive] = []
        self._on_pick = on_pick
        self._row_h = row_h
        self._hover = -1
        super().__init__(master, bg=parent_bg, highlightthickness=0, bd=0)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda _e: self._hover_off())
        self.bind("<Button-1>", self._click)

    def set_drives(self, drives):
        self._drives = list(drives)
        self._hover = -1
        self._draw()

    def _hover_off(self):
        if self._hover != -1:
            self._hover = -1
            self._draw()

    def _motion(self, event):
        idx = int(event.y // self._row_h)
        new = idx if 0 <= idx < len(self._drives) else -1
        if new != self._hover:
            self._hover = new
            self._draw()

    def _click(self, event):
        idx = int(event.y // self._row_h)
        if self._on_pick and 0 <= idx < len(self._drives):
            self._on_pick(self._drives[idx].letter)

    def _draw(self):
        self.delete("all")
        w = self.winfo_width() or 420
        h = self.winfo_height() or 200
        if not self._drives:
            self.create_text(w // 2, min(60, h // 2), text="未检测到可用分区",
                             fill=T.ON_SURFACE_MUTED, font=T.F["label"])
            return
        visible = max(1, min(len(self._drives), h // self._row_h))
        for i, d in enumerate(self._drives[:visible]):
            y = i * self._row_h + 2
            if i == self._hover:
                T.rounded_rect(self, 2, y - 1, w - 3, y + self._row_h - 4, 8,
                               fill=T.SURFACE_HOVER, outline="", width=1)
            cy1 = y + self._row_h * 0.18
            cy2 = y + self._row_h * 0.48
            by = y + self._row_h - 12
            img = icons.get("disk", "badge")
            if img:
                self.create_image(8, y + self._row_h * 0.33, image=img, anchor="w")
            self.create_text(40, cy1, text=d.letter, anchor="w",
                             font=T.F["title"], fill=T.ON_SURFACE)
            if d.label:
                lw = tkfont.Font(font=T.F["title"]).measure(d.letter)
                self.create_text(46 + lw, cy1, text=d.label[:18], anchor="w",
                                 font=T.F["body"], fill=T.ON_SURFACE_VARIANT)
            self.create_text(40, cy2,
                             text=f"{d.kind} · {d.fs or '未知文件系统'}   "
                                  f"可用 {core.human_size(d.free)}",
                             anchor="w", font=T.F["label"], fill=T.ON_SURFACE_MUTED)
            ratio = d.ratio
            tone = T.ERROR if ratio >= 0.90 else T.WARNING if ratio >= 0.75 else T.SUCCESS
            self.create_text(w - 8, cy1, text=f"{ratio:.1%} 已用",
                             anchor="e", font=T.F["num"], fill=tone)
            self.create_text(w - 8, cy2,
                             text=f"{core.human_size(d.used)} / {core.human_size(d.total)}",
                             anchor="e", font=T.F["label"], fill=T.ON_SURFACE_VARIANT)
            x0, x1 = 40, w - 8
            T.rounded_rect(self, x0, by, x1, by + 7, 3,
                           fill=T.SURFACE_VARIANT, outline="", width=1)
            fill_w = max(3, (x1 - x0) * min(1.0, ratio))
            T.rounded_rect(self, x0, by, x0 + fill_w, by + 7, 3,
                           fill=tone, outline="", width=1)


class CrumbBar(tk.Canvas):
    """可点击的路径面包屑；超宽时自动省略左侧层级。"""

    def __init__(self, master, on_pick=None, parent_bg=T.SURFACE):
        self._parts: list[tuple[str, str]] = []
        self._hits: list[tuple[int, int, str]] = []
        self._on_pick = on_pick
        super().__init__(master, height=32, bg=parent_bg,
                         highlightthickness=0, bd=0)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", self._click)

    def set_path(self, path):
        drive, tail = os.path.splitdrive(path)
        root = (drive or "C:") + "\\"
        parts = [(root, root)]
        cur = root
        for seg in [s for s in tail.split("\\") if s]:
            cur = os.path.join(cur, seg)
            parts.append((seg, cur))
        self._parts = parts
        self._draw()

    def _click(self, event):
        for x0, x1, path in self._hits:
            if x0 <= event.x <= x1:
                if self._on_pick:
                    self._on_pick(path)
                return

    def _draw(self):
        self.delete("all")
        w = self.winfo_width() or 420
        font = tkfont.Font(font=T.F["body"])
        self._hits = []
        x = 6
        if not self._parts:
            return
        # 先测量，宽度不足时从左侧省略
        widths = [font.measure(p[0]) + 22 for p in self._parts]
        start = 0
        if sum(widths) > w - 10 and len(self._parts) > 2:
            acc = 0
            start = len(self._parts) - 1
            for i in range(len(self._parts) - 1, 0, -1):
                acc += widths[i]
                if acc > w - 60:
                    start = i
                    break
                start = i - 1
        if start > 0:
            self.create_text(x, 16, text="…  ›", anchor="w",
                             font=T.F["body"], fill=T.ON_SURFACE_MUTED)
            x += 34
        for i in range(start, len(self._parts)):
            label, path = self._parts[i]
            tw = widths[i] - 22
            if x + tw + 24 > w and i < len(self._parts) - 1:
                break
            is_last = i == len(self._parts) - 1
            self.create_text(x, 16, text=label, anchor="w",
                             font=T.F["body_b"] if is_last else T.F["body"],
                             fill=T.PRIMARY if is_last else T.ON_SURFACE_VARIANT)
            self._hits.append((x - 4, x + tw + 4, path))
            x += tw + 10
            if not is_last:
                self.create_text(x, 16, text="›", anchor="w",
                                 font=T.F["body"], fill=T.ON_SURFACE_MUTED)
                x += 14


# ---------------------------------------------------------------- 页面构建
def _card(parent, title, subtitle="", action=None):
    """带标题的圆角卡片，返回 (外层 Frame, body)；action=(文字, 回调) 放标题行右侧。"""
    holder = tk.Frame(parent, bg=T.SURFACE)
    card = T.Card(holder, pad=T.S3, parent_bg=T.SURFACE)
    card.pack(fill="both", expand=True)
    head = tk.Frame(card.body, bg=T.SURFACE)
    head.pack(anchor="w", fill="x", pady=(0, T.S2))
    tk.Label(head, text=title, font=T.F["title"], bg=T.SURFACE,
             fg=T.ON_SURFACE).pack(side="left")
    sub_label = None
    if subtitle:
        sub_label = tk.Label(head, text=subtitle, font=T.F["label"], bg=T.SURFACE,
                             fg=T.ON_SURFACE_MUTED)
        sub_label.pack(side="left", padx=(T.S3, 0))
    if action:
        text, cmd = action
        T.RoundedButton(head, text, cmd, "text", 28, 84,
                        parent_bg=T.SURFACE, icon="refresh").pack(side="right")
    return holder, card.body, sub_label


def _tree(app, parent, cols, tab):
    ids = [c[0] for c in cols]
    tree = ttk.Treeview(parent, columns=ids, show="tree headings",
                        style="GC.Treeview", selectmode="extended")
    tree.heading("#0", text="")
    tree.column("#0", width=40, minwidth=40, stretch=False, anchor="center")
    for cid, title, width, anchor in cols:
        tree.heading(cid, text=title,
                     command=lambda c=cid, t=tab: _sort_space(app, t, c))
        tree.column(cid, width=width, anchor=anchor,
                    stretch=(cid in ("name", "path", "dir")))
    vsb = ttk.Scrollbar(parent, orient="vertical",
                        style="GC.Vertical.TScrollbar", command=tree.yview)
    hsb = ttk.Scrollbar(parent, orient="horizontal",
                        style="GC.Horizontal.TScrollbar", command=tree.xview)
    tree.configure(yscrollcommand=vsb.set,
                   xscrollcommand=lambda lo, hi, t=tab, s=hsb: _xcmd(app, t, s, lo, hi))
    vsb.pack(side="right", fill="y", pady=T.S2)
    hsb.pack(side="bottom", fill="x")
    tree.pack(side="left", fill="both", expand=True, pady=T.S2)
    tree.tag_configure("zebra", background=T.SURFACE_ROW_ALT)
    tree.tag_configure("hover", background=T.SURFACE_HOVER)
    tree.tag_configure("isdir", font=T.F["body_b"])
    tree.bind("<Configure>", lambda _e, t=tab, s=hsb: _xcmd(app, t, s, *tree.xview()),
              add="+")
    tree.bind("<Motion>", lambda e, t=tab: _on_hover(app, t, e))
    tree.bind("<Double-1>", lambda e, t=tab: _on_double(app, t, e))
    tree.bind("<Button-3>", lambda e, t=tab: _on_right(app, t, e))
    app.space_trees[tab] = tree
    app.space_hsbs[tab] = hsb
    return tree


def _xcmd(app, tab, hsb, lo, hi):
    try:
        hsb.set(lo, hi)
        need = (float(hi) - float(lo)) < 0.999
        shown = T.packed(hsb)
        if need and not shown:
            hsb.pack(side="bottom", fill="x", before=app.space_trees[tab])
        elif not need and shown:
            hsb.pack_forget()
    except (tk.TclError, ValueError):
        pass


def build_page(app, parent, tab):
    w: dict = {}
    app.space_widgets[tab] = w
    if tab == "overview":
        top = tk.Frame(parent, bg=T.SURFACE, height=200)
        top.pack(side="top", fill="x")
        top.pack_propagate(False)
        left, body, _ = _card(top, "分区容量", "点击分区进入文件浏览")
        left.pack(side="left", fill="both", expand=True, padx=(0, T.S2))
        w["drives"] = DrivePanel(body, on_pick=lambda letter: _pick_drive(app, letter),
                                 row_h=44)
        w["drives"].pack(fill="both", expand=True)
        right, body2, _ = _card(
            top, "空间构成", "按文件类别聚合",
            action=("重新扫描", lambda: start_scan(app, force=True)))
        right.pack(side="left", fill="both", expand=True)
        w["cats"] = BarList(body2, on_pick=lambda r: _pick_category(app, r), row_h=34)
        w["cats"].pack(fill="both", expand=True)

        mid, body3, sub_label = _card(parent, "占用最高的目录",
                                      "Top 10 · 点击可逐层下钻")
        w["scan_label"] = sub_label
        mid.pack(side="top", fill="both", expand=True, pady=(T.S2, 0))
        w["dirs"] = BarList(body3, on_pick=lambda r: _pick_dir(app, r),
                            row_h=38, cols=2)
        w["dirs"].pack(fill="both", expand=True)
    elif tab == "disk":
        bar = tk.Frame(parent, bg=T.SURFACE, height=44)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)
        w["crumb"] = CrumbBar(bar, on_pick=lambda p: enter_dir(app, p))
        w["crumb"].pack(side="left", fill="both", expand=True)
        w["up"] = T.RoundedButton(bar, "上一级", lambda: go_up(app),
                                  "outlined", 32, 76, parent_bg=T.SURFACE,
                                  icon="folder")
        w["up"].pack(side="right", padx=(T.S2, 0))
        w["open"] = T.RoundedButton(bar, "打开目录", lambda: open_current(app),
                                    "outlined", 32, 92, parent_bg=T.SURFACE,
                                    icon="folder")
        w["open"].pack(side="right", padx=(T.S2, 0))
        _tree(app, parent, DISK_COLS, tab)
        w["empty"] = T.EmptyState(parent, parent_bg=T.SURFACE)
        app.empty_states[tab] = w["empty"]
    elif tab == "files":
        bar = tk.Frame(parent, bg=T.SURFACE, height=36)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)
        w["hint"] = tk.Label(bar, text="", font=T.F["label"], bg=T.SURFACE,
                             fg=T.ON_SURFACE_VARIANT)
        w["hint"].pack(side="left", padx=(T.S1, 0))
        _tree(app, parent, FILES_COLS, tab)
        w["empty"] = T.EmptyState(parent, parent_bg=T.SURFACE)
        app.empty_states[tab] = w["empty"]
    else:  # types
        top = tk.Frame(parent, bg=T.SURFACE, height=200)
        top.pack(side="top", fill="x")
        top.pack_propagate(False)
        holder, body, _ = _card(top, "类别占比", "点击类别查看该类文件")
        holder.pack(fill="both", expand=True)
        w["cats"] = BarList(body, on_pick=lambda r: _pick_category(app, r),
                            row_h=40, cols=2)
        w["cats"].pack(fill="both", expand=True)
        _tree(app, parent, TYPES_COLS, tab)
        w["empty"] = T.EmptyState(parent, parent_bg=T.SURFACE)
        app.empty_states[tab] = w["empty"]


# ---------------------------------------------------------------- 状态与筛选
def ensure_drives(app):
    if not app.drives:
        app.drives = disk.list_drives()
        if not app.disk_active:
            app.disk_active = disk.default_letter(app.drives)
        if not app.disk_cwd:
            app.disk_cwd = app.disk_active + "\\"


def set_action_group(app, tab):
    want = "space" if tab in TABS else "clean"
    for key, frame in app.action_groups.items():
        if key == want:
            if not T.packed(frame):
                frame.pack(side="left")
        elif T.packed(frame):
            frame.pack_forget()
    clean_opts = getattr(app, "opts_clean", None)
    space_opts = getattr(app, "opts_space", None)
    if clean_opts and space_opts:
        before = app.content_card
        if want == "space":
            if T.packed(clean_opts):
                clean_opts.pack_forget()
            if not T.packed(space_opts):
                space_opts.pack(side="top", fill="x", pady=(T.S3, 0), before=before)
        else:
            if T.packed(space_opts):
                space_opts.pack_forget()
            if not T.packed(clean_opts):
                clean_opts.pack(side="top", fill="x", pady=(T.S3, 0), before=before)

    danger = app.danger_btn
    if want == "clean":
        if not T.packed(danger):
            danger.pack(side="right")
    elif T.packed(danger):
        danger.pack_forget()


def build_filters(app, tab):
    """全局筛选条：分区切换 + 当前页专属筛选。"""
    ensure_drives(app)
    app.filter_caption.configure(text="分区")
    for d in app.drives:
        ch = T.ToggleChip(app.filter_left, f"{d.letter} {d.ratio:.0%}",
                          command=lambda l=d.letter: set_drive(app, l),
                          selected=(d.letter == app.disk_active),
                          parent_bg=T.SURFACE)
        ch.pack(side="left", padx=(0, T.S2))
        app._filter_widgets.append(ch)
        app.filter_chips[tab][d.letter] = ch
    if tab in ("files", "types"):
        sep = tk.Label(app.filter_left, text="│", font=T.F["label"],
                       bg=T.SURFACE, fg=T.OUTLINE)
        sep.pack(side="left", padx=(0, T.S2))
        app._filter_widgets.append(sep)
        options = ([(mb, label) for mb, label in THRESHOLDS] if tab == "files"
                   else [(c, c) for c in CATEGORIES])
        for key, label in options:
            selected = (app.space_filter["threshold"] == key if tab == "files"
                        else app.space_filter["category"] == key)
            ch = T.ToggleChip(app.filter_left, label,
                              command=(lambda k=key: set_threshold(app, k)
                                       if tab == "files" else set_category(app, k)),
                              selected=selected, parent_bg=T.SURFACE)
            ch.pack(side="left", padx=(0, T.S2))
            app._filter_widgets.append(ch)
            app.filter_chips[tab][str(key)] = ch
    app.filter_info.configure(text=_scan_badge(app))


def _scan_badge(app):
    """筛选条右侧只放极短状态，完整统计交给底部摘要栏 / 总览副标题。"""
    snap = app.disk_snapshots.get(app.disk_active)
    if not snap:
        return "未扫描"
    return "部分统计" if snap.truncated else "已扫描"


def _scan_info(app):
    snap = app.disk_snapshots.get(app.disk_active)
    if not snap:
        return f"{app.disk_active} · 尚未扫描文件地图"
    extra = " · 部分统计" if snap.truncated else ""
    return (f"{app.disk_active} · {snap.total_files:,} 文件 / "
            f"{snap.nodes:,} 节点 / {snap.elapsed:.1f}s{extra}")


def set_drive(app, letter):
    app.disk_active = letter
    app.disk_cwd = letter + "\\"
    app._log(f"切换到分区 {letter}")
    if letter not in app.disk_snapshots and app.auto_disk_scan and not app.disk_busy:
        start_scan(app)
    render_all(app)
    app._update_status()
    app.after(0, lambda: app._rebuild_filters(app.active_tab))


def set_threshold(app, mb):
    app.space_filter["threshold"] = mb
    render_current(app)
    app._update_status()
    app.after(0, lambda: app._rebuild_filters(app.active_tab))


def set_category(app, cat):
    app.space_filter["category"] = cat
    render_current(app)
    app._update_status()
    app.after(0, lambda: app._rebuild_filters(app.active_tab))


def _pick_drive(app, letter):
    set_drive(app, letter)
    app._switch_tab("disk")


def _pick_dir(app, row):
    node = row.get("payload")
    if node is not None:
        app._switch_tab("disk")
        enter_dir(app, node.path)


def _pick_category(app, row):
    label = row.get("payload")
    if label:
        set_category(app, label)
        app._switch_tab("files")


def _compact(n):
    """KPI 卡专用的紧凑容量格式，避免长数字把第 4 张卡挤出边界。"""
    if n >= 1024 ** 4:
        return f"{n / 1024 ** 4:.1f} TB"
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.0f} GB"
    return core.human_size(n)


def update_metrics(app):
    ensure_drives(app)
    total = sum(d.total for d in app.drives)
    used = sum(d.used for d in app.drives)
    spec = [
        ("sw_count", "分区数量", "disk", "primary", str(len(app.drives))),
        ("res_count", "合计容量", "database", "neutral", _compact(total)),
        ("free", "已用空间", "overview", "warning", _compact(used)),
        ("freed", "可用空间", "recycle", "success", _compact(total - used)),
    ]
    for key, label, icon, tone, value in spec:
        m = app.metrics[key]
        m.set_meta(label, icon, tone)
        m.set(value, tone)


def restore_metrics(app):
    for key, label, icon, tone in app.METRIC_SPEC:
        app.metrics[key].set_meta(label, icon, tone)


def footer(app, tab):
    snap = app.disk_snapshots.get(app.disk_active)
    base = (f"{app.disk_active} · 只读分析 · " +
            (f"{snap.total_files:,} 文件 / {snap.nodes:,} 节点 / {snap.elapsed:.1f}s"
             + ("（部分统计）" if snap.truncated else "") if snap else "尚未扫描文件地图"))
    if tab == "overview":
        return base, f"{len(app.drives)} 个分区 · 点击分区卡下钻"
    if tab == "disk":
        return base, f"当前目录 {app.disk_cwd}"
    if tab == "files":
        n = len(app.space_cache.get("files", []))
        return base, f"大文件 {n} 项 · 双击定位"
    n = len(app.space_cache.get("types", []))
    return base, f"扩展名 {n} 类 · 点击类别联动大文件页"


# ---------------------------------------------------------------- 后台扫描
def _set_scan_state(app, enabled):
    btn = app.space_widgets.get("overview", {}).get("rescan")
    if btn:
        btn.set_enabled(enabled)
    btn = getattr(app, "space_scan_button", None)
    if btn:
        btn.set_enabled(enabled)


def run_disk_task(app, work, done, label):
    """独立于清理任务的只读后台通道，支持取消与进度日志。"""
    if app.disk_busy:
        app._log("已有磁盘任务在执行，请稍候")
        return
    app.disk_busy = True
    app.disk_cancel.clear()
    _set_scan_state(app, False)
    app._log(f"开始{label}（只读，不修改任何文件）")
    render_current(app)  # 让当前页立即切到「正在扫描」结果态
    q: queue.Queue = queue.Queue()

    def runner():
        try:
            result = work(lambda s: q.put(("log", s)))
            q.put(("done", result))
        except Exception:
            q.put(("log", traceback.format_exc(limit=4)))
            q.put(("done", None))

    threading.Thread(target=runner, daemon=True).start()

    def poll():
        try:
            while True:
                kind, payload = q.get_nowait()
                if kind == "log":
                    app._log(str(payload))
                else:
                    app.disk_busy = False
                    _set_scan_state(app, True)
                    done(payload)
                    return
        except queue.Empty:
            pass
        except tk.TclError:
            return  # 窗口已关闭，后台线程会在自身上限内自然结束
        try:
            if app.disk_busy:
                app.after(120, poll)
        except tk.TclError:
            pass

    app.after(120, poll)


def start_scan(app, force=False, letter=None):
    target = letter or app.disk_active or disk.default_letter(app.drives)

    def work(log):
        return disk.scan_partition(target, max_seconds=app.disk_seconds,
                                   progress=log, cancel=app.disk_cancel)

    def done(snap):
        if snap is None:
            app._log("分区扫描未返回结果")
            return
        app.disk_snapshots[target] = snap
        app.disk_active = target
        app.disk_cwd = snap.root
        app.drives = disk.refresh_drives(app.drives)
        app._log(f"{target} 文件地图就绪：{snap.total_files:,} 个文件 / "
                 f"{core.human_size(snap.total_size)}"
                 + ("（部分统计）" if snap.truncated else ""))
        render_all(app)
        app._update_status()
        app._rebuild_filters(app.active_tab)

    if not force and target in app.disk_snapshots:
        render_all(app)
        return
    run_disk_task(app, work, done, f"扫描分区 {target}")


def enter_dir(app, path):
    snap = app.disk_snapshots.get(app.disk_active)
    if snap is None:
        start_scan(app)
        return
    key = path.lower()
    if key in snap.by_path:
        app.disk_cwd = path
        render_current(app)
        app._update_status()
        return

    def work(log):
        return disk.scan_children(path, max_seconds=25,
                                  progress=log, cancel=app.disk_cancel)

    def done(browse):
        if browse is None:
            return
        snap.by_path[key] = browse.children
        app.disk_cwd = path
        app._log(f"已列出 {path}：{len(browse.children)} 个直接子项 / "
                 f"{core.human_size(browse.total_size)}"
                 + ("（部分统计）" if browse.truncated else ""))
        render_current(app)
        app._update_status()

    run_disk_task(app, work, done, f"浏览目录 {path}")


def go_up(app):
    cur = app.disk_cwd.rstrip("\\")
    parent = os.path.dirname(cur)
    root = (app.disk_active + "\\").rstrip("\\")
    if not parent or len(parent) < len(root):
        parent = app.disk_active + "\\"
    app.disk_cwd = parent
    snap = app.disk_snapshots.get(app.disk_active)
    if snap and parent.lower() not in snap.by_path:
        enter_dir(app, parent)
        return
    render_current(app)
    app._update_status()


def open_current(app):
    app._open_path(app.disk_cwd)


def export_list(app):
    rows = app.space_cache.get(app.active_tab, [])
    if not rows:
        app._log("当前页没有可导出的清单")
        return
    cols = {"disk": DISK_COLS, "files": FILES_COLS, "types": TYPES_COLS}[app.active_tab]
    os.makedirs(core.BACKUP_DIR, exist_ok=True)
    out = os.path.join(core.BACKUP_DIR,
                       f"文件清单_{app.active_tab}_{app.disk_active.strip(':')}_"
                       f"{time.strftime('%Y%m%d_%H%M%S')}.csv")
    try:
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([c[1] for c in cols])
            for _obj, vals, _sort in rows:
                writer.writerow(list(vals))
    except OSError as ex:
        app._log(f"导出清单失败：{ex}")
        return
    app._log(f"文件清单已导出：{out}")


# ---------------------------------------------------------------- 渲染
def _kw(app):
    return app.var_search.get().strip().lower()


def _cache_disk(app):
    snap = app.disk_snapshots.get(app.disk_active)
    nodes = snap.by_path.get(app.disk_cwd.lower(), []) if snap else []
    nodes = sorted(nodes, key=lambda n: n.size, reverse=True)
    biggest = max((n.size for n in nodes), default=0) or 1
    out = []
    for n in nodes:
        items = n.files + n.dirs if n.is_dir else "—"
        vals = (n.name, "文件夹" if n.is_dir else (n.ext.upper() or "文件"),
                core.human_size(n.size), f"{n.size / biggest * 100:.1f}%",
                str(items) if isinstance(items, int) else items,
                disk.fmt_time(n.mtime), n.path)
        sort = {"name": n.name.lower(), "kind": n.kind, "size": n.size,
                "ratio": n.size, "items": n.files + n.dirs,
                "mtime": n.mtime, "path": n.path.lower()}
        out.append((n, vals, sort))
    return out


def _cache_files(app):
    snap = app.disk_snapshots.get(app.disk_active)
    if not snap:
        return []
    mb = app.space_filter["threshold"]
    cat = app.space_filter["category"]
    out = []
    for n in disk.file_rows(snap):
        label, _icon, _tone = disk.category(n.ext)
        if n.size < mb * 1024 * 1024:
            continue
        if cat != "全部" and label != cat:
            continue
        vals = (n.name, core.human_size(n.size), label, n.ext,
                disk.fmt_time(n.mtime), os.path.dirname(n.path))
        sort = {"name": n.name.lower(), "size": n.size, "cat": label,
                "ext": n.ext, "mtime": n.mtime, "dir": n.path.lower()}
        out.append((n, vals, sort))
    return out


def _cache_types(app):
    snap = app.disk_snapshots.get(app.disk_active)
    if not snap:
        return []
    cat = app.space_filter["category"]
    total = sum(v[1] for v in snap.ext.values()) or 1
    out = []
    for ext, count, size, label, _icon in disk.ext_rows(snap):
        if cat != "全部" and label != cat:
            continue
        vals = (ext, label, f"{count:,}", core.human_size(size),
                core.human_size(size / count), f"{size / total * 100:.1f}%")
        sort = {"ext": ext, "cat": label, "count": count, "size": size,
                "avg": size / count, "ratio": size}
        out.append((ext, vals, sort))
    return out


def _bars_overview(app, snap):
    w = app.space_widgets["overview"]
    w["drives"].set_drives(app.drives)
    if not snap:
        w["cats"].set_rows([])
        w["dirs"].set_rows([])
        w["scan_label"].configure(text="Top 10 · 点击可逐层下钻 · 尚未扫描")
        return
    cats = disk.category_rows(snap)
    cat_total = sum(c[2] for c in cats) or 1
    w["cats"].set_rows([
        {"label": label, "sub": f"{count:,} 个文件 · 占 {size / cat_total * 100:.1f}%",
         "value": size, "text": core.human_size(size), "icon": icon,
         "color": T.SERIES[i % len(T.SERIES)], "payload": label}
        for i, (label, count, size, icon) in enumerate(cats)
    ])
    w["dirs"].set_rows([
        {"label": n.name, "sub": n.path, "value": n.size,
         "text": core.human_size(n.size), "icon": "folder",
         "color": T.SERIES[i % len(T.SERIES)], "payload": n}
        for i, n in enumerate(disk.top_dirs(snap, 10))
    ])
    w["scan_label"].configure(
        text=(f"Top 10 · {snap.total_files:,} 文件 / "
              f"{core.human_size(snap.total_size)} / {snap.elapsed:.1f}s"
              + (" · 部分统计" if snap.truncated else " · 点击下钻")))


def _bars_types(app, snap):
    w = app.space_widgets["types"]
    if not snap:
        w["cats"].set_rows([])
        return
    cats = disk.category_rows(snap)
    total = sum(c[2] for c in cats) or 1
    w["cats"].set_rows([
        {"label": label, "sub": f"{count:,} 个文件 · {size / total * 100:.1f}%",
         "value": size, "text": core.human_size(size), "icon": icon,
         "color": T.SERIES[i % len(T.SERIES)], "payload": label}
        for i, (label, count, size, icon) in enumerate(cats)
    ])


def _render_tree(app, tab):
    tree = app.space_trees.get(tab)
    if not tree:
        return
    rows = app.space_cache.get(tab, [])
    state = app.space_sort.get(tab)
    if state:
        cid, rev = state
        rows = sorted(rows, key=lambda r: r[2].get(cid, ""), reverse=rev)
    cols = {"disk": DISK_COLS, "files": FILES_COLS, "types": TYPES_COLS}[tab]
    for cid, title, _w, _a in cols:
        arrow = ""
        if state and state[0] == cid:
            arrow = "  ↓" if state[1] else "  ↑"
        tree.heading(cid, text=title + arrow)
    kw, shown = _kw(app), 0
    tree.delete(*tree.get_children())
    app.space_rows[tab] = {}
    for idx, (obj, vals, _sort) in enumerate(rows[:disk.MAX_ROWS]):
        if kw and kw not in " ".join(str(v) for v in vals).lower():
            continue
        iid = f"r{idx}"
        app.space_rows[tab][iid] = obj
        if tab == "disk":
            ico = disk.icon_for_node(obj)
        elif tab == "files":
            ico = disk.icon_for_node(obj)
        else:
            _label, ico, _tone = disk.category(str(obj))
        tags = []
        if idx % 2:
            tags.append("zebra")
        if tab == "disk" and getattr(obj, "is_dir", False):
            tags.append("isdir")
        tree.insert("", "end", iid=iid, values=vals,
                    image=icons.get(ico, "badge"), tags=tuple(tags))
        shown += 1
    _toggle_empty(app, tab, shown)
    _xcmd(app, tab, app.space_hsbs[tab], *tree.xview())
    app.filter_info.configure(text=f"{shown} 行")


def _toggle_empty(app, tab, shown):
    es = app.space_widgets.get(tab, {}).get("empty")
    if not es:
        return
    if shown:
        if T.placed(es):
            es.place_forget()
        return
    icon, title, sub = EMPTY_HINT[tab]
    if app.disk_busy:
        es.show("history", "正在扫描分区…", "正在只读遍历文件与目录，请稍候", busy=True)
    elif _kw(app):
        es.show("browser", "没有匹配的结果", "换个关键词，或清除筛选后再看",
                "清空搜索", lambda: app.var_search.set(""))
    else:
        es.show(icon, title, sub, "扫描当前分区", lambda: start_scan(app, force=True))
    if not T.placed(es):
        es.place(relx=0.5, rely=0.52, anchor="center")


def render_tab(app, tab):
    snap = app.disk_snapshots.get(app.disk_active)
    if tab == "disk":
        app.space_cache[tab] = _cache_disk(app)
        w = app.space_widgets.get(tab, {})
        if "crumb" in w:
            w["crumb"].set_path(app.disk_cwd)
    elif tab == "files":
        app.space_cache[tab] = _cache_files(app)
        w = app.space_widgets.get(tab, {})
        if "hint" in w:
            cat = app.space_filter["category"]
            mb = app.space_filter["threshold"]
            w["hint"].configure(
                text=f"按大小降序 · 全分区最大的 200 个文件 · 当前筛选："
                     f"{cat} / {dict(THRESHOLDS).get(mb, '全部')}"
                     "   ·   双击定位到所在目录")
    elif tab == "types":
        app.space_cache[tab] = _cache_types(app)
        _bars_types(app, snap)
    else:
        _bars_overview(app, snap)
    if tab in app.space_trees:
        _render_tree(app, tab)


def render_current(app):
    tab = app.active_tab
    if tab in TABS:
        render_tab(app, tab)


def render_all(app):
    for tab in TABS:
        render_tab(app, tab)


def on_enter(app, tab):
    set_action_group(app, tab)
    if tab not in TABS:
        return
    ensure_drives(app)
    render_current(app)
    if (app.disk_active not in app.disk_snapshots and app.auto_disk_scan
            and not app.disk_busy and not app._space_requested):
        app._space_requested = True
        start_scan(app)


# ---------------------------------------------------------------- 表格交互
def _sort_space(app, tab, cid):
    cur = app.space_sort.get(tab)
    rev = not cur[1] if cur and cur[0] == cid else False
    app.space_sort[tab] = (cid, rev)
    _render_tree(app, tab)


def _on_hover(app, tab, event):
    tree = app.space_trees[tab]
    iid = tree.identify_row(event.y)
    old = getattr(app, "_space_hover", None)
    if old == iid:
        return
    app._space_hover = iid
    for other in (old, iid):
        if other and tree.exists(other):
            idx = int(other[1:]) if other.startswith("r") else 0
            tags = ("zebra",) if idx % 2 else ()
            if tab == "disk":
                obj = app.space_rows[tab].get(other)
                if getattr(obj, "is_dir", False):
                    tags += ("isdir",)
            if other == iid:
                tags += ("hover",)
            try:
                tree.item(other, tags=tags)
            except tk.TclError:
                pass


def _on_double(app, tab, event):
    tree = app.space_trees[tab]
    iid = tree.identify_row(event.y)
    obj = app.space_rows.get(tab, {}).get(iid)
    if obj is None:
        return
    if tab == "disk" and getattr(obj, "is_dir", False):
        enter_dir(app, obj.path)
    elif tab == "files":
        app._open_path(obj.path)
    elif tab == "types":
        set_category(app, disk.category(str(obj))[0])
        app._switch_tab("files")


def _on_right(app, tab, event):
    tree = app.space_trees[tab]
    iid = tree.identify_row(event.y)
    obj = app.space_rows.get(tab, {}).get(iid)
    if obj is None:
        return
    tree.selection_set(iid)
    path = obj.path if isinstance(obj, disk.Node) else ""
    menu = tk.Menu(app, tearoff=0, bg=T.SURFACE, fg=T.ON_SURFACE,
                   relief="flat", bd=0, font=T.F["body"],
                   activebackground=T.PRIMARY_CONTAINER,
                   activeforeground=T.ON_PRIMARY_CONTAINER)
    if path:
        menu.add_command(label="复制路径", command=lambda: app._copy(path))
        menu.add_command(label="打开所在目录", command=lambda: app._open_path(path))
    if tab == "disk" and getattr(obj, "is_dir", False):
        menu.add_command(label="进入此文件夹", command=lambda: enter_dir(app, path))
    if tab == "types":
        label = disk.category(str(obj))[0]
        menu.add_command(label=f"只看「{label}」文件",
                         command=lambda: (set_category(app, label),
                                          app._switch_tab("files")))
    app.tk.call("tk_popup", menu, event.x_root, event.y_root)
