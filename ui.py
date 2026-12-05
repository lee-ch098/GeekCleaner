# -*- coding: utf-8 -*-
"""GeekCleaner 图形界面：M3 设计系统布局 + 三张可勾选表格 + 批量操作 + 异步日志。"""
from __future__ import annotations

import os
import queue
import shutil
import threading
import tkinter as tk
import traceback
from datetime import datetime
from tkinter import messagebox, ttk

import core
import disk
import i18n
import icons
import space
import theme as T

COLS = {
    "sw": [
        ("name", "名称", 195, "w"),
        ("version", "版本", 78, "w"),
        ("publisher", "发布者", 128, "w"),
        ("kind", "类型", 86, "center"),
        ("size", "占用", 82, "e"),
        ("location", "安装位置", 186, "w"),
        ("date", "安装日期", 90, "center"),
    ],
    "res": [
        ("category", "类别", 86, "w"),
        ("name", "名称", 140, "w"),
        ("confidence", "置信度", 68, "center"),
        ("size", "占用", 82, "e"),
        ("path", "路径 / 注册表项", 240, "w"),
        ("note", "说明", 220, "w"),
    ],
    "junk": [
        ("category", "类别", 140, "w"),
        ("path", "路径", 280, "w"),
        ("size", "可释放", 96, "e"),
        ("note", "说明", 280, "w"),
    ],
}

NAV_GROUPS = [
    ("卸载与清理", [("sw", "已安装软件"), ("res", "卸载残留"),
                 ("junk", "空间垃圾"), ("log", "操作日志")]),
    ("空间分析", [("overview", "空间总览"), ("disk", "分区文件"),
                ("files", "大文件榜"), ("types", "文件类型")]),
]
NAV = [item for _group, items in NAV_GROUPS for item in items]

PAGE_META = {
    "sw": ("已安装软件", "来自注册表卸载项与 Store 应用，勾选后可批量卸载"),
    "res": ("卸载残留", "失效卸载项、残留目录与遗留注册表键，默认不勾选需人工确认"),
    "junk": ("空间垃圾", "临时文件、缓存与错误报告，默认勾选可一键清理"),
    "log": ("操作日志", "扫描、卸载与清理的完整执行记录"),
    "overview": ("空间总览", "所有分区容量、文件类型分布与占用最高的目录，全程只读"),
    "disk": ("分区文件", "按分区逐级下钻，查看所有文件与文件夹的实际占用"),
    "files": ("大文件榜", "全分区最大的 200 个文件，可按大小 / 类别 / 阈值筛选"),
    "types": ("文件类型", "按扩展名聚合数量与占用，点击类别联动大文件页"),
}

FILTERS = {
    "sw": [("all", "全部"), ("Win32", "Win32"), ("MSI", "MSI"),
           ("Store 应用", "Store 应用"), ("Store 系统组件", "系统组件")],
    "res": [("all", "全部"), ("失效卸载项", "失效项"), ("注册表残留", "注册表"),
            ("文件残留", "文件"), ("无主目录", "无主目录")],
    "junk": [("all", "全部"), ("缓存", "缓存"), ("临时", "临时"),
             ("错误报告", "报告"), ("回收站", "回收站")],
    "log": [], "overview": [], "disk": [], "files": [], "types": [],
}

METRIC_SPEC = [
    ("sw_count", "已安装软件", "app", "primary"),
    ("res_count", "卸载残留", "orphan", "warning"),
    ("free", "可释放空间", "temp", "success"),
    ("freed", "本次已释放", "recycle", "neutral"),
]

EMPTY_META = {
    "sw": ("app", "尚未扫描到软件", "点击「刷新扫描」读取注册表卸载项与 Store 应用"),
    "res": ("system", "没有发现卸载残留", "系统很干净，可勾选「深度残留扫描」再检查一次"),
    "junk": ("recycle", "没有可清理的垃圾", "临时目录与缓存均为空，稍后再来看看"),
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        i18n.install()  # 中文版无副作用；英文版在 tkinter 文本出口挂翻译钩子
        T.init_fonts(self)
        icons.init(self)
        self.title("GeekCleaner — 软件卸载与残留清理")
        self.geometry("1280x840")
        self.minsize(1080, 640)
        self.configure(bg=T.SURFACE_DIM)
        self._center()

        self._busy = False
        self.software: list[core.Software] = []          # 当前可见（默认不含系统/驱动）
        self.all_software: list[core.Software] = []      # 本次扫描全量（残留检测用）
        self.hidden_software: list[tuple[core.Software, str]] = []  # (软件, 分类)
        self.residuals: list[core.Residual] = []
        self.junk: list[core.Residual] = []
        self.all_data: dict[str, list[tuple[str, object]]] = {"sw": [], "res": [], "junk": []}
        self.checked: dict[str, set[str]] = {"sw": set(), "res": set(), "junk": set()}
        self.sort_state: dict[str, tuple[str, bool]] = {}
        self.trees: dict[str, ttk.Treeview] = {}
        self.hsbs: dict[str, ttk.Scrollbar] = {}
        self.buttons: list[T.RoundedButton] = []
        self.nav_items: dict[str, T.NavItem] = {}
        self.pages: dict[str, tk.Frame] = {}
        self.chips: dict[str, T.Chip] = {}
        self.metrics: dict[str, T.Metric] = {}
        self.empty_states: dict[str, T.EmptyState] = {}
        self.filter_chips: dict[str, dict[str, T.ToggleChip]] = {}
        self.filter_key: dict[str, str] = {t: "all" for t in ("sw", "res", "junk")}
        self._filter_widgets: list[tk.Widget] = []
        self.freed_total = 0
        self._pulse_on = False
        self.active_tab = "sw"
        self._hover_iid = None
        self._log_icons = {}
        self.METRIC_SPEC = METRIC_SPEC

        # ---- 空间分析板块状态（只读，与卸载/清理状态隔离）----
        self.drives: list[disk.Drive] = []
        self.disk_active = ""
        self.disk_cwd = ""
        self.disk_snapshots: dict[str, disk.Snapshot] = {}
        self.space_widgets: dict[str, dict] = {}
        self.space_trees: dict[str, ttk.Treeview] = {}
        self.space_hsbs: dict[str, ttk.Scrollbar] = {}
        self.space_rows: dict[str, dict] = {}
        self.space_cache: dict[str, list] = {t: [] for t in space.TABS}
        self.space_sort: dict[str, tuple[str, bool]] = {}
        self.space_filter = {"threshold": 0, "category": "全部"}
        self.disk_cancel = threading.Event()
        self.disk_busy = False
        self.disk_seconds = 50.0
        self.auto_disk_scan = True
        self._space_requested = False
        self._space_hover = None
        self.space_scan_button = None
        self.action_groups: dict[str, tk.Frame] = {}
        self.danger_btn = None
        space.ensure_drives(self)

        self.var_system = tk.BooleanVar(value=False)
        self.var_appx = tk.BooleanVar(value=True)
        self.var_deep = tk.BooleanVar(value=False)
        self.var_silent = tk.BooleanVar(value=True)
        self.var_force = tk.BooleanVar(value=False)
        self.var_search = tk.StringVar(value="")

        T.apply_style(self)
        self._build_menu()
        self._build_appbar()
        self._build_shell()
        self._build_status()
        self._switch_tab("sw")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._log("就绪。点击「刷新扫描」开始；卸载与清理均需先勾选再确认。")
        self.after(300, self.do_scan)

    # ------------------------------------------------------------ 布局骨架
    def _center(self):
        self.update_idletasks()
        w = max(self.winfo_width(), 1280)
        h = max(self.winfo_height(), 840)
        x = max(0, (self.winfo_screenwidth() - w) // 2)
        y = max(0, (self.winfo_screenheight() - h) // 2)
        self.geometry(f"+{x}+{y}")

    def _build_menu(self):
        m = tk.Menu(self, bg=T.SURFACE, fg=T.ON_SURFACE, relief="flat", bd=0,
                    activebackground=T.PRIMARY_CONTAINER,
                    activeforeground=T.ON_PRIMARY_CONTAINER, font=T.F["label"])
        f = tk.Menu(m, tearoff=0, bg=T.SURFACE, fg=T.ON_SURFACE, relief="flat",
                    activebackground=T.PRIMARY_CONTAINER, font=T.F["label"])
        f.add_command(label="导出扫描报告", command=self.do_export)
        f.add_command(label="打开备份目录", command=self.do_open_backup)
        f.add_separator()
        f.add_command(label="退出", command=self._on_close)
        m.add_cascade(label="文件", menu=f)

        o = tk.Menu(m, tearoff=0, bg=T.SURFACE, fg=T.ON_SURFACE, relief="flat",
                    activebackground=T.PRIMARY_CONTAINER, font=T.F["label"])
        o.add_command(label="刷新扫描", command=self.do_scan)
        o.add_command(label="深度大小扫描", command=self.do_measure)
        o.add_separator()
        o.add_command(label="全选当前页", command=lambda: self._select_all(True))
        o.add_command(label="清空当前页选择", command=lambda: self._select_all(False))
        o.add_separator()
        o.add_command(label="批量卸载", command=self.do_uninstall)
        o.add_command(label="一键清理", command=self.do_clean)
        m.add_cascade(label="操作", menu=o)

        h = tk.Menu(m, tearoff=0, bg=T.SURFACE, fg=T.ON_SURFACE, relief="flat",
                    activebackground=T.PRIMARY_CONTAINER, font=T.F["label"])
        h.add_command(label="关于与安全说明", command=self.do_about)
        m.add_cascade(label="帮助", menu=h)
        self.config(menu=m)

    def _build_appbar(self):
        bar = tk.Frame(self, bg=T.SURFACE, height=72)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)
        tk.Frame(bar, bg=T.OUTLINE_VARIANT, height=1).pack(side="bottom", fill="x")

        logo = tk.Canvas(bar, width=36, height=36, bg=T.SURFACE,
                         highlightthickness=0, bd=0)
        T.rounded_rect(logo, 0, 0, 35, 35, 10, fill=T.PRIMARY)
        logo.create_line(10, 18, 15, 23, fill=T.ON_PRIMARY, width=2.6,
                         capstyle="round", joinstyle="round")
        logo.create_line(15, 23, 26, 12, fill=T.ON_PRIMARY, width=2.6,
                         capstyle="round", joinstyle="round")
        logo.pack(side="left", padx=(T.S6, T.S3), pady=T.S4)

        titles = tk.Frame(bar, bg=T.SURFACE)
        titles.pack(side="left")
        tk.Label(titles, text="GeekCleaner", font=T.F["display"],
                 bg=T.SURFACE, fg=T.ON_SURFACE).pack(anchor="w")
        tk.Label(titles, text="软件卸载 · 残留清理 · 空间回收", font=T.F["label"],
                 bg=T.SURFACE, fg=T.ON_SURFACE_VARIANT).pack(anchor="w", pady=(1, 0))

        right = tk.Frame(bar, bg=T.SURFACE)
        right.pack(side="right", padx=T.S6)
        self.chips["role"] = T.Chip(right, "管理员模式", "primary", parent_bg=T.SURFACE)
        self.chips["role"].pack(side="left", padx=(0, T.S3))
        T.SearchBox(right, self.var_search, parent_bg=T.SURFACE).pack(side="left", padx=(0, T.S3))
        b = T.RoundedButton(right, "关于", self.do_about, "text", 40, 72,
                            parent_bg=T.SURFACE)
        b.pack(side="left")
        self.var_search.trace_add("write", lambda *_: self._render_current())

    def _build_shell(self):
        shell = tk.Frame(self, bg=T.SURFACE_DIM)
        shell.pack(side="top", fill="both", expand=True)

        side = tk.Frame(shell, bg=T.SURFACE_DIM, width=216)
        side.pack(side="left", fill="y", padx=(T.S6, T.S4), pady=T.S4)
        side.pack_propagate(False)
        self._build_sidebar(side)

        main = tk.Frame(shell, bg=T.SURFACE_DIM)
        main.pack(side="left", fill="both", expand=True, padx=(0, T.S6), pady=T.S4)
        self._build_main(main)

    def _build_sidebar(self, side):
        for gi, (group, items) in enumerate(NAV_GROUPS):
            tk.Label(side, text=group, font=T.F["label_b"], bg=T.SURFACE_DIM,
                     fg=T.ON_SURFACE_MUTED).pack(
                anchor="w", padx=(T.S4, 0),
                pady=(T.S2 if gi == 0 else T.S4, T.S2))
            for key, label in items:
                item = T.NavItem(side, key, label,
                                 lambda k=key: self._switch_tab(k),
                                 count="0", height=38, parent_bg=T.SURFACE_DIM)
                item.pack(fill="x", pady=1)
                self.nav_items[key] = item

        tk.Frame(side, bg=T.OUTLINE_VARIANT, height=1).pack(fill="x", pady=(T.S4, T.S3))
        tk.Label(side,
                 text="✓ 注册表删除前自动备份\n✓ 文件残留默认进回收站",
                 font=T.F["label"], bg=T.SURFACE_DIM, fg=T.ON_SURFACE_VARIANT,
                 justify="left").pack(anchor="w", padx=(T.S4, 0))

        disk_card = T.Card(side, pad=T.S4, parent_bg=T.SURFACE_DIM)
        disk_card.configure(height=132)
        disk_card.pack_propagate(False)
        disk_card.pack(side="bottom", fill="x", pady=(T.S4, 0))
        tk.Label(disk_card.body, text="磁盘空间", font=T.F["title"], bg=T.SURFACE,
                 fg=T.ON_SURFACE).pack(anchor="w")
        self.disk_label = tk.Label(disk_card.body, text="", font=T.F["label"],
                                   bg=T.SURFACE, fg=T.ON_SURFACE_VARIANT)
        self.disk_label.pack(anchor="w", pady=(T.S1, 0))
        self.disk_bar = tk.Canvas(disk_card.body, width=168, height=10, bg=T.SURFACE,
                                  highlightthickness=0, bd=0)
        self.disk_bar.pack(anchor="w", pady=(T.S2, 0))
        self.disk_sub = tk.Label(disk_card.body, text="", font=T.F["label"],
                                 bg=T.SURFACE, fg=T.ON_SURFACE_MUTED)
        self.disk_sub.pack(anchor="w", pady=(T.S1, 0))
        self._update_disk()

    def _update_disk(self):
        """侧栏磁盘概览：已用占比 + 可清理量（绿色段）。"""
        total = used = 0
        try:
            root = os.environ.get("SystemDrive", "C:") + "\\"
            du = shutil.disk_usage(root)
            total, used = du.total, du.used
        except OSError:
            pass
        free = sum(x.size for x in self.junk)
        self.disk_label.configure(text=(f"已用 {core.human_size(used)} / "
                                        f"{core.human_size(total)}" if total else "磁盘信息不可用"))
        self.disk_sub.configure(text=f"可清理 {core.human_size(free)}   ·   v1.0")
        cv = self.disk_bar
        cv.delete("all")
        w = cv.winfo_width() or 168
        T.rounded_rect(cv, 0, 1, w - 1, 9, 4,
                       fill=T.SURFACE_VARIANT, outline="", width=1)
        if total:
            used_w = max(2, int(w * used / total))
            T.rounded_rect(cv, 0, 1, used_w, 9, 4,
                           fill=T.PRIMARY, outline="", width=1)
            if free:
                seg = max(6, int(w * free / total))
                T.rounded_rect(cv, max(0, used_w - seg), 1, used_w, 9, 3,
                               fill=T.SUCCESS, outline="", width=1)

    def _build_main(self, main):
        head = tk.Frame(main, bg=T.SURFACE_DIM, height=64)
        head.pack(side="top", fill="x")
        head.pack_propagate(False)
        self.page_icon = tk.Label(head, bg=T.SURFACE_DIM)
        self.page_icon.pack(side="left", padx=(0, T.S3), pady=(T.S3, 0))
        hleft = tk.Frame(head, bg=T.SURFACE_DIM)
        hleft.pack(side="left", pady=(T.S2, 0))
        self.page_title = tk.Label(hleft, text="", font=T.F["display"],
                                   bg=T.SURFACE_DIM, fg=T.ON_SURFACE)
        self.page_title.pack(anchor="w")
        self.page_sub = tk.Label(hleft, text="", font=T.F["label"],
                                 bg=T.SURFACE_DIM, fg=T.ON_SURFACE_VARIANT)
        self.page_sub.pack(anchor="w", pady=(1, 0))

        kpi = tk.Frame(head, bg=T.SURFACE_DIM)
        kpi.pack(side="right", pady=(T.S2, 0))
        for key, label, icon, tone in METRIC_SPEC:
            m = T.Metric(kpi, label, "—", icon, tone, parent_bg=T.SURFACE_DIM)
            m.pack(side="left", padx=(0, T.S2))
            self.metrics[key] = m

        actions = T.Card(main, pad=T.S3, parent_bg=T.SURFACE_DIM)
        actions.configure(height=64)
        actions.pack_propagate(False)
        actions.pack(side="top", fill="x")
        self._build_actions(actions.body)

        self.opts_clean = tk.Frame(main, bg=T.SURFACE_VARIANT, height=40)
        self.opts_clean.pack(side="top", fill="x", pady=(T.S3, 0))
        self.opts_clean.pack_propagate(False)
        self._build_options(self.opts_clean)

        self.opts_space = tk.Frame(main, bg=T.SURFACE_VARIANT, height=34)
        self.opts_space.pack_propagate(False)
        tk.Label(self.opts_space,
                 text="只读分析  ·  不修改 / 不删除任何文件  ·  范围：当前分区"
                      "  ·  上限 50 秒 / 150 万节点（超出会标注「部分统计」）",
                 font=T.F["label"], bg=T.SURFACE_VARIANT,
                 fg=T.ON_SURFACE_VARIANT).pack(side="left", padx=(T.S4, 0),
                                               pady=(T.S2, 0))

        self.content_card = T.Card(main, pad=T.S3, parent_bg=T.SURFACE_DIM)
        self.content_card.pack(side="top", fill="both", expand=True, pady=(T.S3, 0))
        self.filter_bar = tk.Frame(self.content_card.body, bg=T.SURFACE, height=34)
        self.filter_bar.pack(side="top", fill="x")
        self.filter_bar.pack_propagate(False)
        self.filter_left = tk.Frame(self.filter_bar, bg=T.SURFACE)
        self.filter_left.pack(side="left", pady=(T.S1, 0))
        self.filter_caption = tk.Label(self.filter_left, text="筛选", font=T.F["label_b"],
                                       bg=T.SURFACE, fg=T.ON_SURFACE_MUTED)
        self.filter_caption.pack(side="left", padx=(T.S1, T.S3))
        self.filter_info = tk.Label(self.filter_bar, text="", font=T.F["label"],
                                    bg=T.SURFACE, fg=T.ON_SURFACE_MUTED)
        self.filter_info.pack(side="right", padx=(0, T.S2))

        self.page_footer = tk.Frame(self.content_card.body, bg=T.SURFACE_VARIANT,
                                    height=30)
        self.page_footer.pack(side="bottom", fill="x")
        self.page_footer.pack_propagate(False)
        self.footer_text = tk.Label(self.page_footer, text="", font=T.F["label"],
                                    bg=T.SURFACE_VARIANT, fg=T.ON_SURFACE_VARIANT)
        self.footer_text.pack(side="left", padx=(T.S3, 0))
        self.footer_right = tk.Label(self.page_footer, text="", font=T.F["label"],
                                     bg=T.SURFACE_VARIANT, fg=T.ON_SURFACE_MUTED)
        self.footer_right.pack(side="right", padx=(0, T.S3))

        for tab, _label in NAV:
            page = tk.Frame(self.content_card.body, bg=T.SURFACE)
            self.pages[tab] = page
            if tab in space.TABS:
                space.build_page(self, page, tab)
            elif tab == "log":
                self._make_log(page)
            else:
                self.trees[tab] = self._make_tree(page, tab)
                self.empty_states[tab] = T.EmptyState(page, parent_bg=T.SURFACE)

    def _build_actions(self, body):
        clean = tk.Frame(body, bg=T.SURFACE)
        clean.pack(side="left")
        space_group = tk.Frame(body, bg=T.SURFACE)  # 初始不显示
        self.action_groups = {"clean": clean, "space": space_group}

        spec = [
            ("刷新扫描", self.do_scan, "filled", 96, "refresh"),
            ("批量卸载", self.do_uninstall, "tonal", 96, "trash"),
            ("深度大小", self.do_measure, "outlined", 96, "database"),
            ("全选", lambda: self._select_all(True), "outlined", 72, "checkall"),
            ("清空选择", lambda: self._select_all(False), "outlined", 88, "file"),
            ("导出报告", self.do_export, "outlined", 96, "office"),
        ]
        for text, cmd, variant, minw, ico in spec:
            b = T.RoundedButton(clean, text, cmd, variant, 40, minw,
                                parent_bg=T.SURFACE, icon=ico)
            b.pack(side="left", padx=(0, T.S2))
            self.buttons.append(b)

        space_spec = [
            ("扫描当前分区", self.do_space_scan, "filled", 112, "refresh"),
            ("返回上一级", self.do_space_up, "outlined", 96, "folder"),
            ("打开目录", self.do_space_open, "outlined", 88, "folder"),
            ("导出清单", self.do_space_export, "outlined", 88, "office"),
        ]
        for i, (text, cmd, variant, minw, ico) in enumerate(space_spec):
            b = T.RoundedButton(space_group, text, cmd, variant, 40, minw,
                                parent_bg=T.SURFACE, icon=ico)
            b.pack(side="left", padx=(0, T.S2))
            self.buttons.append(b)
            if i == 0:
                self.space_scan_button = b

        danger = T.RoundedButton(body, "一键清理", self.do_clean, "danger", 40, 108,
                                 parent_bg=T.SURFACE, icon="recycle")
        danger.pack(side="right")
        self.buttons.append(danger)
        self.danger_btn = danger

    def _build_options(self, parent):
        opts = [
            ("显示系统组件 / 驱动 / 运行库", self.var_system, self.do_scan),
            ("包含 Store 应用", self.var_appx, self.do_scan),
            ("深度残留扫描（含无主目录）", self.var_deep, self.do_scan),
            ("静默卸载优先", self.var_silent, None),
            ("彻底删除（跳过回收站，不可恢复）", self.var_force, None),
        ]
        for text, var, cmd in opts:
            tk.Checkbutton(parent, text=text, variable=var, command=cmd,
                           font=T.F["label"], bg=T.SURFACE_VARIANT,
                           fg=T.ON_SURFACE_VARIANT, selectcolor=T.SURFACE,
                           activebackground=T.SURFACE_VARIANT,
                           activeforeground=T.PRIMARY, highlightthickness=0,
                           bd=0, padx=0, pady=0).pack(side="left",
                                                       padx=(T.S4, 0), pady=(T.S2, 0))

    def _make_log(self, parent):
        self.log_text = tk.Text(parent, font=T.F["mono"], wrap="word",
                                bg=T.SURFACE, fg=T.ON_SURFACE, relief="flat",
                                bd=0, padx=T.S4, pady=T.S3, spacing1=2, spacing3=2,
                                insertbackground=T.PRIMARY,
                                selectbackground=T.PRIMARY_CONTAINER)
        sb = ttk.Scrollbar(parent, orient="vertical", style="GC.Vertical.TScrollbar",
                           command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=sb.set, state="disabled")
        for name, color in (("ok", T.SUCCESS), ("warn", T.WARNING),
                            ("err", T.ERROR), ("scan", T.PRIMARY),
                            ("info", T.ON_SURFACE_VARIANT)):
            self.log_text.tag_configure(name, foreground=color)
        sb.pack(side="right", fill="y", pady=T.S2)
        self.log_text.pack(side="left", fill="both", expand=True, pady=T.S2)

    def _make_tree(self, parent, tab):
        cols = [("sel", "", 40, "center")] + COLS[tab]
        ids = [c[0] for c in cols]
        # #0 树列专门承载该行的专属图标（按品牌 / 类型 / 类别着色）
        tree = ttk.Treeview(parent, columns=ids, show="tree headings",
                            selectmode="extended", style="GC.Treeview")
        tree.heading("#0", text="")
        tree.column("#0", width=42, minwidth=42, stretch=False, anchor="center")
        for cid, title, width, anchor in cols:
            tree.heading(cid, text=title,
                         command=lambda t=tab, c=cid: self._sort(t, c) if c != "sel" else None)
            tree.column(cid, width=width, anchor=anchor,
                        stretch=(cid in ("location", "path", "note", "name")))
        vsb = ttk.Scrollbar(parent, orient="vertical", style="GC.Vertical.TScrollbar",
                            command=tree.yview)
        hsb = ttk.Scrollbar(parent, orient="horizontal",
                            style="GC.Horizontal.TScrollbar", command=tree.xview)
        self.hsbs[tab] = hsb
        tree.configure(yscrollcommand=vsb.set,
                       xscrollcommand=lambda lo, hi, t=tab: self._xcmd(t, lo, hi))
        vsb.pack(side="right", fill="y", pady=T.S2)
        hsb.pack(side="bottom", fill="x")
        tree.pack(side="left", fill="both", expand=True, pady=T.S2)
        tree.bind("<Configure>", lambda _e, t=tab: self._sync_hsb(t), add="+")

        tree.tag_configure("hover", background=T.SURFACE_HOVER)
        tree.tag_configure("checked", background=T.PRIMARY_CONTAINER_SOFT)
        tree.tag_configure("zebra", background=T.SURFACE_ROW_ALT)
        tree.tag_configure("high", foreground=T.SUCCESS)
        tree.tag_configure("mid", foreground=T.WARNING)
        tree.tag_configure("low", foreground=T.ON_SURFACE_MUTED)
        tree.bind("<Button-1>", lambda e, t=tab: self._on_click(t, e))
        tree.bind("<Double-1>", lambda e, t=tab: self._on_double(t, e))
        tree.bind("<Button-3>", lambda e, t=tab: self._on_right(t, e))
        tree.bind("<Motion>", lambda e, t=tab: self._on_hover(t, e))
        return tree

    def _xcmd(self, tab, lo, hi):
        """水平滚动条按需显示：列宽能容纳时隐藏，真实溢出时才出现。"""
        hsb = self.hsbs.get(tab)
        if not hsb:
            return
        try:
            hsb.set(lo, hi)
            need = (float(hi) - float(lo)) < 0.999
            shown = T.packed(hsb)
            if need and not shown:
                hsb.pack(side="bottom", fill="x", before=self.trees[tab])
            elif not need and shown:
                hsb.pack_forget()
        except (tk.TclError, ValueError):
            pass

    def _sync_hsb(self, tab):
        tree = self.trees.get(tab)
        if tree:
            try:
                self._xcmd(tab, *tree.xview())
            except tk.TclError:
                pass

    def _build_status(self):
        bar = tk.Frame(self, bg=T.SURFACE, height=48)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)
        tk.Frame(bar, bg=T.OUTLINE_VARIANT, height=1).pack(side="top", fill="x")

        row = tk.Frame(bar, bg=T.SURFACE)
        row.pack(fill="both", expand=True, padx=T.S6)
        self.chips["sw"] = T.Chip(row, "0 软件", "neutral", parent_bg=T.SURFACE)
        self.chips["res"] = T.Chip(row, "0 残留", "warning", parent_bg=T.SURFACE)
        self.chips["free"] = T.Chip(row, "0 B 可释放", "success", parent_bg=T.SURFACE)
        for key in ("sw", "res", "free"):
            self.chips[key].pack(side="left", padx=(0, T.S2))
        self.status = tk.Label(row, text="", font=T.F["label"], bg=T.SURFACE,
                               fg=T.ON_SURFACE_VARIANT, anchor="w")
        self.status.pack(side="left", padx=(T.S2, 0), fill="x", expand=True)
        tk.Label(row, text="本地运行 · 数据不出本机", font=T.F["label"],
                 bg=T.SURFACE, fg=T.ON_SURFACE_MUTED).pack(side="right",
                                                            padx=(0, T.S4))
        self.pbar = ttk.Progressbar(row, style="GC.Horizontal.TProgressbar",
                                    mode="indeterminate", length=160)
        self.pbar.pack(side="right")
        self._update_status()

    # ------------------------------------------------------------ 页面与表格交互
    def _current_tab(self):
        return self.active_tab

    def _switch_tab(self, tab):
        self.active_tab = tab
        for key, item in self.nav_items.items():
            item.set_selected(key == tab)
        for key, page in self.pages.items():
            page.pack_forget()
        self.pages[tab].pack(fill="both", expand=True)
        title, sub = PAGE_META[tab]
        self.page_title.configure(text=title)
        self.page_sub.configure(text=sub)
        self.page_icon.configure(image=icons.get(tab, "badge"))
        self._rebuild_filters(tab)
        self._update_headings(tab)
        self._sync_empty(tab)
        self._update_status()
        space.on_enter(self, tab)

    def _render_current(self):
        tab = self._current_tab()
        if tab in self.trees:
            self._render_tab(tab)
        elif tab in space.TABS:
            space.render_current(self)
        self._update_status()

    # ------------------------------------------------------------ 筛选 / 结果态
    def _rebuild_filters(self, tab):
        for widget in self._filter_widgets:
            widget.destroy()
        self._filter_widgets = []
        self.filter_chips = {tab: {}}
        if tab in space.TABS:
            space.build_filters(self, tab)
            return
        if tab == "log":
            self.filter_caption.configure(text="级别")
            for label, tone in (("信息", "neutral"), ("成功", "success"),
                                ("警告", "warning"), ("错误", "danger")):
                ch = T.Chip(self.filter_left, label, tone, parent_bg=T.SURFACE)
                ch.pack(side="left", padx=(0, T.S2))
                self._filter_widgets.append(ch)
            self.filter_info.configure(text="按级别着色 · 共 4 类")
            return
        self.filter_caption.configure(text="筛选")
        for key, label in FILTERS[tab]:
            ch = T.ToggleChip(self.filter_left, label,
                              command=lambda k=key, t=tab: self._set_filter(t, k),
                              selected=(self.filter_key.get(tab) == key),
                              parent_bg=T.SURFACE)
            ch.pack(side="left", padx=(0, T.S2))
            self._filter_widgets.append(ch)
            self.filter_chips[tab][key] = ch
        self._update_filter_counts(tab)

    def _set_filter(self, tab, key):
        self.filter_key[tab] = key
        for k, ch in self.filter_chips.get(tab, {}).items():
            ch.set_selected(k == key)
        self._render_tab(tab)
        self._update_status()

    def _match_filter(self, tab, obj, key):
        if key == "all":
            return True
        if tab == "sw":
            kind = str(getattr(obj, "kind", "") or "")
            return (key in kind) if key == "Store 系统组件" else (kind == key)
        return key in str(getattr(obj, "category", "") or "")

    def _update_filter_counts(self, tab):
        rows = self.all_data.get(tab, [])
        for key, label in FILTERS.get(tab, []):
            ch = self.filter_chips.get(tab, {}).get(key)
            if not ch:
                continue
            n = (len(rows) if key == "all" else
                 sum(1 for _, o in rows if self._match_filter(tab, o, key)))
            try:
                ch.set_text(f"{label} {n}")
            except tk.TclError:
                pass

    def _update_filter_info(self, tab, shown, total):
        kw = self.var_search.get().strip()
        text = f"显示 {shown} / {total} 项"
        if tab == "sw" and self.hidden_software:
            text += f"   ·   已隐藏 {len(self.hidden_software)} 项系统/驱动"
        if kw:
            text += f"   ·   搜索「{kw}」"
        self.filter_info.configure(text=text)

    def _sync_empty(self, tab):
        if tab not in self.trees:
            return
        shown = len(self.trees[tab].get_children())
        self._toggle_empty(tab, shown)
        self._update_filter_info(tab, shown, len(self.all_data.get(tab, ())))

    def _toggle_empty(self, tab, shown):
        es = self.empty_states.get(tab)
        if not es:
            return
        if shown:
            if T.placed(es):
                es.place_forget()
            return
        kw = self.var_search.get().strip()
        if kw:
            es.show("browser", "没有匹配的结果",
                    f"没有包含「{kw}」的条目，试试更换关键词或清除筛选",
                    "清空搜索", lambda: self.var_search.set(""))
        elif self._busy:
            es.show("history", "正在扫描…",
                    "正在读取注册表、Store 应用与系统缓存", busy=True)
        else:
            icon, title, sub = EMPTY_META[tab]
            if tab == "res":
                action_text, action = "深度残留扫描", self._deep_scan
            else:
                action_text, action = "刷新扫描", self.do_scan
            es.show(icon, title, sub, action_text, action)
        if not T.placed(es):
            es.place(relx=0.5, rely=0.52, anchor="center")

    def _deep_scan(self):
        self.var_deep.set(True)
        self.do_scan()

    def _update_headings(self, tab):
        tree = self.trees.get(tab)
        if not tree:
            return
        cur = self.sort_state.get(tab)
        for cid, title, _w, _a in COLS[tab]:
            arrow = ""
            if cur and cur[0] == cid:
                arrow = "  ↓" if cur[1] else "  ↑"
            tree.heading(cid, text=title + arrow)

    def _update_footer(self, tab):
        if tab == "sw":
            left = "勾选软件后点「批量卸载」 · 卸载记录会自动用于下次残留扫描"
            if self.hidden_software:
                left += (f" · 默认隐藏 {len(self.hidden_software)} 项系统/驱动"
                         "（选项栏可开启显示）")
            right = f"{len(self.checked['sw'])} 项待卸载"
        elif tab == "res":
            left = "注册表项删除前自动导出 .reg 备份 · 低置信项默认不勾选"
            right = f"已选 {len(self.checked['res'])} 项"
        elif tab == "junk":
            size = sum(x.size for x in self.junk if x.rid in self.checked["junk"])
            left = "系统垃圾只清空目录内容 · 文件残留默认送回收站，可恢复"
            right = f"已选 {len(self.checked['junk'])} 项 · 预计 {core.human_size(size)}"
        elif tab in space.TABS:
            left, right = space.footer(self, tab)
        else:
            left = "日志仅保存在本次会话 · 不上传任何数据"
            right = "本地运行"
        self.footer_text.configure(text=left)
        self.footer_right.configure(text=right)

    def _on_click(self, tab, event):
        tree = self.trees[tab]
        if tree.identify("region", event.x, event.y) not in ("cell", "tree"):
            return
        if tree.identify_column(event.x) not in ("#0", "#1"):
            return
        iid = tree.identify_row(event.y)
        if iid:
            self._toggle(tab, iid)

    def _toggle(self, tab, iid):
        s = self.checked[tab]
        if iid in s:
            s.discard(iid)
            val = "☐"
        else:
            s.add(iid)
            val = "☑"
        try:
            self.trees[tab].set(iid, "sel", val)
            self._refresh_row_tags(tab, iid)
        except tk.TclError:
            pass
        self._update_status()

    def _row_tags(self, tab, iid, obj, index):
        tags = []
        if iid == self._hover_iid:
            tags.append("hover")
        if iid in self.checked[tab]:
            tags.append("checked")
        elif index % 2:
            tags.append("zebra")
        conf = getattr(obj, "confidence", "")
        if conf == "高":
            tags.append("high")
        elif conf == "中":
            tags.append("mid")
        elif conf == "低":
            tags.append("low")
        return tuple(tags)

    def _refresh_row_tags(self, tab, iid):
        tree = self.trees.get(tab)
        if not tree or not tree.exists(iid):
            return
        obj = dict(self.all_data.get(tab, ())).get(iid)
        if obj is None:
            return
        try:
            idx = tree.index(iid)
        except tk.TclError:
            idx = 0
        tree.item(iid, tags=self._row_tags(tab, iid, obj, idx))

    def _on_hover(self, tab, event):
        tree = self.trees[tab]
        iid = tree.identify_row(event.y)
        if iid == self._hover_iid:
            return
        old, self._hover_iid = self._hover_iid, iid
        if old and tree.exists(old):
            self._refresh_row_tags(tab, old)
        if iid and tree.exists(iid):
            self._refresh_row_tags(tab, iid)

    def _on_double(self, tab, event):
        tree = self.trees[tab]
        iid = tree.identify_row(event.y)
        if not iid:
            return
        obj = dict(self.all_data[tab]).get(iid)
        if obj and not getattr(obj, "is_registry", False) and getattr(obj, "path", ""):
            self._open_path(obj.path)

    def _on_right(self, tab, event):
        tree = self.trees[tab]
        iid = tree.identify_row(event.y)
        if not iid:
            return
        tree.selection_set(iid)
        obj = dict(self.all_data[tab]).get(iid)
        if not obj:
            return
        menu = tk.Menu(self, tearoff=0, bg=T.SURFACE, fg=T.ON_SURFACE,
                       relief="flat", bd=0, font=T.F["body"],
                       activebackground=T.PRIMARY_CONTAINER,
                       activeforeground=T.ON_PRIMARY_CONTAINER)
        menu.add_command(label="勾选 / 取消勾选", command=lambda: self._toggle(tab, iid))
        if getattr(obj, "path", ""):
            menu.add_command(label="复制路径", command=lambda: self._copy(obj.path))
            if not getattr(obj, "is_registry", False):
                menu.add_command(label="打开所在目录", command=lambda: self._open_path(obj.path))
        if tab == "sw":
            menu.add_command(label="仅卸载此软件", command=lambda: self.do_uninstall([obj]))
        self.tk.call("tk_popup", menu, event.x_root, event.y_root)

    def _copy(self, text):
        self.clipboard_clear()
        self.clipboard_append(str(text))
        self._log(f"已复制：{text}")

    def _open_path(self, path):
        p = str(path)
        target = p if os.path.isdir(p) else (os.path.dirname(p) if os.path.isfile(p) else p)
        try:
            if os.path.isdir(target):
                os.startfile(target)
            else:
                self._log(f"路径不存在或为注册表项：{p}")
                self.clipboard_clear()
                self.clipboard_append(p)
        except OSError as ex:
            self._log(f"打开失败：{ex}")

    def _select_all(self, select: bool):
        tab = self._current_tab()
        if tab not in self.trees:
            return
        if select:
            self.checked[tab] = {iid for iid, _ in self.all_data[tab]}
        else:
            self.checked[tab].clear()
        self._render_tab(tab)
        self._update_status()

    def _sort(self, tab, key):
        cur = self.sort_state.get(tab)
        rev = not cur[1] if cur and cur[0] == key else False
        self.sort_state[tab] = (key, rev)
        self._update_headings(tab)
        self._render_tab(tab)

    def _sort_value(self, obj, key):
        if key == "size":
            return obj.size if isinstance(obj, core.Residual) else obj.size_bytes
        if key == "confidence":
            return {"高": 3, "中": 2, "低": 1}.get(getattr(obj, "confidence", ""), 0)
        return str(getattr(obj, key, "") or "").lower()

    def _row_values(self, tab, obj):
        if tab == "sw":
            return (obj.name, obj.version, obj.publisher, obj.kind,
                    core.human_size(obj.size_bytes), obj.location, obj.install_date)
        if tab == "res":
            return (obj.category, obj.name, obj.confidence,
                    core.human_size(obj.size), obj.path, obj.note)
        return (obj.category, obj.path, core.human_size(obj.size), obj.note)

    def _render_tab(self, tab):
        tree = self.trees[tab]
        tree.delete(*tree.get_children())
        kw = self.var_search.get().strip().lower()
        fkey = self.filter_key.get(tab, "all")
        total = len(self.all_data[tab])
        rows = [(i, o) for i, o in self.all_data[tab]
                if self._match_filter(tab, o, fkey)]
        if tab in self.sort_state:
            key, rev = self.sort_state[tab]
            rows.sort(key=lambda p: self._sort_value(p[1], key), reverse=rev)
        shown = 0
        for idx, (iid, obj) in enumerate(rows):
            vals = self._row_values(tab, obj)
            if kw and kw not in " ".join(str(v) for v in vals).lower():
                continue
            sel = "☑" if iid in self.checked[tab] else "☐"
            tree.insert("", "end", iid=iid, values=(sel,) + vals,
                        image=icons.get(icons.icon_for(tab, obj)),
                        tags=self._row_tags(tab, iid, obj, idx))
            shown += 1
        self._toggle_empty(tab, shown)
        self._update_filter_info(tab, shown, total)

    def _update_status(self):
        n_sw, n_res, n_junk = len(self.software), len(self.residuals), len(self.junk)
        junk_size = sum(x.size for x in self.junk if x.rid in self.checked["junk"])
        res_size = sum(x.size for x in self.residuals if x.rid in self.checked["res"])
        if "sw" in self.chips:
            self.chips["sw"].set(f"{n_sw} 软件")
            self.chips["res"].set(f"{n_res} 残留", "warning" if n_res else "neutral")
            self.chips["free"].set(f"{core.human_size(junk_size + res_size)} 可释放")
        tab = self._current_tab()
        counts = {
            "sw": n_sw, "res": n_res, "junk": n_junk, "log": "—",
            "overview": len(self.drives),
            "disk": len(self.space_cache.get("disk", ())),
            "files": len(self.space_cache.get("files", ())),
            "types": len(self.space_cache.get("types", ())),
        }
        for key, item in self.nav_items.items():
            item.set_count(counts.get(key, 0))
        if self.metrics:
            if tab in space.TABS:
                space.update_metrics(self)
            else:
                space.restore_metrics(self)
                self.metrics["sw_count"].set(str(n_sw))
                self.metrics["res_count"].set(str(n_res), "warning" if n_res else "neutral")
                self.metrics["free"].set(core.human_size(sum(x.size for x in self.junk)))
                self.metrics["freed"].set(core.human_size(self.freed_total)
                                          if self.freed_total else "—")
        if hasattr(self, "disk_bar"):
            self._update_disk()
        if tab in space.TABS:
            txt = (f"{self.disk_active}  ·  {self.disk_cwd}  ·  "
                   + ("正在只读扫描文件地图…" if self.disk_busy else "只读浏览，不会修改任何文件"))
        else:
            cur = len(self.checked.get(tab, ()))
            txt = (f"当前页已选 {cur}   ·   待卸载 {len(self.checked['sw'])}   ·   "
                   f"垃圾类别 {n_junk}")
        if self._busy:
            txt += "   ·   正在处理…"
        self.status.configure(text=txt)
        if hasattr(self, "pbar"):
            shown = T.packed(self.pbar)
            if self._busy and not shown:
                self.pbar.pack(side="right", padx=(T.S2, 0))
            elif not self._busy and shown:
                self.pbar.pack_forget()
        if hasattr(self, "footer_text"):
            self._update_footer(tab)

    # ------------------------------------------------------------ 日志与异步
    _LOG_STYLE = {
        "err": ("crash", T.ERROR), "warn": ("report", T.WARNING),
        "ok": ("system", T.SUCCESS), "scan": ("history", T.PRIMARY),
        "info": ("file", T.ON_SURFACE_VARIANT),
    }

    def _log_icon(self, kind):
        if kind not in self._log_icons:
            key, color = self._LOG_STYLE[kind]
            base = icons.get(key, "plain", color=color)
            self._log_icons[kind] = base.subsample(2, 2) if base else None
        return self._log_icons[kind]

    def _log(self, msg):
        text = str(msg)
        low = text.lower()
        if ("失败" in text or "错误" in text or "异常" in text or "拒绝" in text
                or "未完成" in text or "不存在" in text or "traceback" in low):
            kind = "err"
        elif any(k in text for k in ("跳过", "警告", "注意", "保护", "占用", "需人工")):
            kind = "warn"
        elif any(k in text for k in ("完成", "释放", "成功")):
            kind = "ok"
        elif any(k in text for k in ("开始", "扫描", "进度")):
            kind = "scan"
        else:
            kind = "info"
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        img = self._log_icon(kind)
        if img:
            self.log_text.image_create("end", image=img)
        self.log_text.insert("end", f" [{ts}] {text}\n", kind)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_buttons(self, enabled: bool):
        for b in self.buttons:
            b.set_enabled(enabled)

    def _start_pulse(self):
        self._pulse_on = True

        def tick():
            if not self._pulse_on:
                return
            try:
                for es in self.empty_states.values():
                    es.pulse()
                self.after(320, tick)
            except tk.TclError:
                pass
        self.after(320, tick)

    def _async(self, work, done):
        if self._busy:
            return
        self._busy = True
        self._set_buttons(False)
        self.pbar.start(14)
        self._update_status()
        self._sync_empty(self._current_tab())
        self._start_pulse()
        q: queue.Queue = queue.Queue()

        def runner():
            try:
                res = work(lambda s: q.put(("log", s)))
                q.put(("done", res))
            except Exception:
                q.put(("log", traceback.format_exc(limit=4)))
                q.put(("done", None))

        threading.Thread(target=runner, daemon=True).start()

        def poll():
            try:
                while True:
                    kind, payload = q.get_nowait()
                    if kind == "log":
                        self._log(str(payload))
                    elif kind == "done":
                        self._busy = False
                        self._pulse_on = False
                        self._set_buttons(True)
                        self.pbar.stop()
                        self._update_status()
                        self._sync_empty(self._current_tab())
                        done(payload)
                        return
            except queue.Empty:
                pass
            if self._busy:
                self.after(90, poll)

        self.after(90, poll)

    # ------------------------------------------------------------ 扫描
    def do_scan(self):
        inc_sys = self.var_system.get()
        inc_appx = self.var_appx.get()
        deep = self.var_deep.get()

        def work(log):
            log("开始扫描：注册表卸载项 ...")
            sw = core.scan_installed(inc_sys, log)
            if inc_appx:
                sw = sw + core.scan_appx(log)
            log("检测已卸载软件的残留 ...")
            orphans = core.scan_orphan_uninstall(log)
            recent = core.active_uninstall_history(sw)
            reg = core.orphan_registry_items(orphans)
            reg += core.scan_leftover_registry(orphans, sw, recent, log)
            dirs = core.scan_leftover_dirs(orphans, sw, deep, recent, log)
            if recent:
                log(f"已加载 {len(recent)} 条卸载历史，用于定向扫描残留")
            log("统计可清理的系统垃圾 ...")
            junk = core.scan_junk(log)
            total = sum(x.size for x in junk if x.default_selected)
            n_hidden = 0 if inc_sys else sum(1 for x in sw
                                             if core.is_system_software(x)[0])
            log(f"扫描完成：{len(sw)} 个软件（显示 {len(sw) - n_hidden} 项，"
                f"默认隐藏 {n_hidden} 项系统组件/驱动/运行库） / "
                f"{len(reg) + len(dirs)} 项残留 / 默认可清理 {core.human_size(total)}")
            return sw, reg + dirs, junk

        def done(res):
            if res:
                self._apply_scan(*res)

        self._async(work, done)

    def _apply_scan(self, sw, res, junk):
        # 全量集供残留检测/统计，all_data 只放可见集：
        # 隐藏项因此不可能被勾选、全选、批量卸载或导出。
        show_system = self.var_system.get()
        self.all_software = list(sw)
        self.hidden_software = []
        visible = []
        for x in sw:
            hidden, cat = core.is_system_software(x)
            if hidden and not show_system:
                self.hidden_software.append((x, cat))
            else:
                visible.append(x)
        self.software, self.residuals, self.junk = visible, res, junk
        prev = {t: set(self.checked[t]) for t in self.checked}
        self.all_data = {
            "sw": [(x.uid, x) for x in visible],
            "res": [(x.rid, x) for x in res],
            "junk": [(x.rid, x) for x in junk],
        }
        for tab in ("sw", "res", "junk"):
            valid = {iid for iid, _ in self.all_data[tab]}
            if not prev[tab]:
                self.checked[tab] = {iid for iid, obj in self.all_data[tab]
                                     if getattr(obj, "default_selected", False)}
            else:
                self.checked[tab] = prev[tab] & valid
        self.checked["sw"] = prev["sw"] & {iid for iid, _ in self.all_data["sw"]}
        for tab in ("sw", "res", "junk"):
            self._render_tab(tab)
        self._update_filter_counts(self._current_tab())
        self._update_status()

    def do_measure(self):
        sw = list(self.software)

        def work(log):
            log("深度扫描安装目录实际占用 ...")
            core.measure_sizes(sw, log)
            return True

        def done(_res):
            self._render_tab("sw")
            self._log("深度大小扫描完成，占用列已更新为实际目录大小")

        self._async(work, done)

    # ------------------------------------------------------------ 卸载
    def do_uninstall(self, explicit=None):
        if self._busy:
            return
        if explicit is not None:
            targets = list(explicit)
        else:
            chosen = self.checked["sw"]
            lookup = dict(self.all_data["sw"])
            targets = [lookup[i] for i in chosen if i in lookup]
        if not targets:
            messagebox.showinfo("提示", "请先在「已安装软件」页勾选要卸载的软件。")
            return
        # 防御右键「仅卸载此软件」等显式入口：默认隐藏项一律不参与卸载
        if not self.var_system.get():
            blocked = [x for x in targets if core.is_system_software(x)[0]]
            if blocked:
                targets = [x for x in targets if not core.is_system_software(x)[0]]
                messagebox.showinfo(
                    "已跳过系统软件",
                    f"已跳过 {len(blocked)} 项系统组件 / 驱动 / 系统运行库。\n\n"
                    "这些项目默认隐藏且不参与卸载；如需管理，请先勾选"
                    "「显示系统组件 / 驱动 / 运行库」。")
                if not targets:
                    return
        preview = "\n".join(f"  - {x.name}  {x.version}  [{x.kind}]" for x in targets[:15])
        if len(targets) > 15:
            preview += f"\n  ... 共 {len(targets)} 个"
        n_sys = sum(1 for x in targets if x.kind == "Store 系统组件")
        warn = f"\n注意：其中 {n_sys} 项为系统/框架组件，将被跳过不卸载。" if n_sys else ""
        if not messagebox.askyesno(
                "确认批量卸载",
                f"将依次卸载 {len(targets)} 个软件：{warn}\n\n{preview}\n\n"
                "卸载程序可能弹窗，请在完成后回到本窗口查看结果。\n确认继续？"):
            return
        silent = self.var_silent.get()

        def work(log):
            ok = bad = 0
            for i, sw in enumerate(targets, 1):
                log(f"--- 卸载进度 {i}/{len(targets)} ---")
                succeed, msg = core.run_uninstall(sw, silent=silent, log=log)
                core.mark_uninstalled(sw)  # 记录卸载历史，供自动残留扫描使用
                ok += int(succeed)
                bad += int(not succeed)
                log(f"{'完成' if succeed else '未完成'}：{sw.name} | {msg}")
            log(f"批量卸载结束：执行 {ok} / 异常 {bad}")
            return ok, bad

        def done(_res):
            messagebox.showinfo("卸载流程结束", "卸载命令已全部执行完毕。\n\n"
                               "正在重新扫描，卸载残留会出现在「卸载残留」页，勾选后可一键清理。")
            self.after(150, self.do_scan)

        self._async(work, done)

    # ------------------------------------------------------------ 清理
    def do_clean(self):
        if self._busy:
            return
        items = []
        for tab in ("res", "junk"):
            lookup = dict(self.all_data[tab])
            items += [lookup[i] for i in self.checked[tab] if i in lookup]
        if not items:
            messagebox.showinfo("提示", "请先在「卸载残留」或「空间垃圾」页勾选要清理的项目。")
            return
        direct = sum(x.size for x in items if x.direct_delete or self.var_force.get() or x.recycle_bin)
        recycled = sum(x.size for x in items if not (x.direct_delete or self.var_force.get() or x.recycle_bin))
        n_reg = sum(1 for x in items if x.is_registry)
        force = self.var_force.get()
        msg = (f"共选中 {len(items)} 项（其中注册表项 {n_reg} 个）。\n"
               f"预计立即释放：{core.human_size(direct)}\n"
               f"移入回收站（需清空后才释放）：{core.human_size(recycled)}\n\n"
               "安全策略：\n"
               "  - 注册表项删除前自动导出 .reg 备份到桌面 GeekCleaner备份 目录\n"
               "  - 系统关键目录命中白名单将被拒绝删除\n"
               "  - 被程序占用的文件会自动跳过\n"
               "  - 文件残留默认移入回收站，可恢复\n")
        if force:
            msg += "\n注意：已勾选「彻底删除」，文件将不进回收站且不可恢复！\n"
        if not messagebox.askyesno("确认一键清理", msg + "\n确认执行？"):
            return

        def work(log):
            log(f"开始清理 {len(items)} 项 ...")
            res = core.clean_items(items, force_delete=force, log=log)
            log(f"清理完成：立即释放 {core.human_size(res['freed'])}，"
                f"移入回收站 {core.human_size(res['recycled'])}，失败 {res['fail']} 项")
            return res

        def done(res):
            if not res:
                return
            self.freed_total += int(res.get("freed", 0) or 0)
            messagebox.showinfo(
                "清理完成",
                f"处理 {res['total']} 项：成功 {res['ok']}，失败/跳过 {res['fail']}\n\n"
                f"立即释放空间：{core.human_size(res['freed'])}\n"
                f"移入回收站：{core.human_size(res['recycled'])}（清空回收站后生效）\n\n"
                f"注册表备份：{res['backup_dir']}\n"
                f"清理报告：{res['report'] or '写入失败'}")
            if res["report"] and messagebox.askyesno("查看报告", "是否打开清理报告？"):
                try:
                    os.startfile(res["report"])
                except OSError:
                    pass
            self.after(150, self.do_scan)

        self._async(work, done)

    # ------------------------------------------------------------ 空间板块转发
    def do_space_scan(self):
        space.start_scan(self, force=True)

    def do_space_up(self):
        space.go_up(self)

    def do_space_open(self):
        space.open_current(self)

    def do_space_export(self):
        space.export_list(self)

    # ------------------------------------------------------------ 其他
    def do_export(self):
        try:
            path = core.write_scan_report(self.software, self.residuals + self.junk)
        except OSError as ex:
            messagebox.showerror("导出失败", str(ex))
            return
        self._log(f"扫描报告已导出：{path}")
        if messagebox.askyesno("导出完成", f"报告已保存到：\n{path}\n\n是否打开？"):
            try:
                os.startfile(path)
            except OSError:
                pass

    def do_open_backup(self):
        os.makedirs(core.BACKUP_DIR, exist_ok=True)
        try:
            os.startfile(core.BACKUP_DIR)
        except OSError as ex:
            messagebox.showerror("打开失败", str(ex))

    def do_about(self):
        messagebox.showinfo(
            "关于 GeekCleaner",
            "GeekCleaner - 软件卸载与残留清理\n\n"
            "扫描来源：\n"
            "  HKLM/HKCU × 32/64 位视图的 Uninstall 注册表项、Store 应用\n"
            "  失效卸载项、孤立安装目录、遗留注册表键、系统临时/缓存垃圾\n"
            "  卸载历史保存在 %LOCALAPPDATA%\\GeekCleaner，重启后仍可定向扫描其残留\n\n"
            "安全策略：\n"
            "  1. 所有删除都需要先勾选并二次确认\n"
            "  2. 注册表项删除前导出 .reg 备份到桌面\n"
            "  3. 文件残留默认送回收站；系统垃圾目录只清空内容、保留目录\n"
            "  4. 系统关键目录白名单保护，被占用文件自动跳过\n"
            "  5. 每次清理生成报告，记录释放空间与备份路径\n\n"
            "低置信度项目默认不勾选，请人工核对后再处理。")

    def _on_close(self):
        if (self._busy or self.disk_busy) and not messagebox.askyesno(
                "确认退出", "仍有任务在执行，确定退出？"):
            return
        self.disk_cancel.set()
        self.auto_disk_scan = False
        self.destroy()
