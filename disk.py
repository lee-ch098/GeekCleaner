# -*- coding: utf-8 -*-
"""只读磁盘空间分析内核：分区枚举 / 目录树统计 / 大文件 / 文件类型分布。

设计约束：
- 全程只读，不删除、不移动、不修改任何文件或目录。
- 跳过符号链接与 reparse point（junction），避免循环与重复计数。
- 递归深度、节点数、耗时三重上限；超时返回「不完整但可用」的结果并标注。
- 所有遍历支持 cancel（threading.Event）与 progress 回调，供后台线程使用。
"""
from __future__ import annotations

import ctypes
import heapq
import os
import shutil
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import core

NOOP: Callable[[str], None] = lambda _s: None
REPARSE_POINT = 0x400
MAX_DEPTH = 48
MAX_ROWS = 3000

DRIVE_KINDS = {2: "可移动磁盘", 3: "本地磁盘", 4: "网络驱动器",
               5: "光盘驱动器", 6: "内存盘"}


# ---------------------------------------------------------------- 数据结构
@dataclass
class Drive:
    letter: str
    label: str = ""
    kind: str = "本地磁盘"
    fs: str = ""
    total: int = 0
    used: int = 0
    free: int = 0

    @property
    def root(self) -> str:
        return self.letter + "\\"

    @property
    def ratio(self) -> float:
        return self.used / self.total if self.total else 0.0

    @property
    def caption(self) -> str:
        return f"{self.letter} {self.label}" if self.label else self.letter


@dataclass
class Node:
    path: str
    name: str
    is_dir: bool
    size: int = 0
    files: int = 0
    dirs: int = 0
    mtime: float = 0.0
    ext: str = ""
    partial: bool = False
    depth: int = 0
    children: list["Node"] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return "文件夹" if self.is_dir else (self.ext or "文件")


@dataclass
class Snapshot:
    """一次分区扫描的结果；by_path 缓存用户逐级浏览过的目录。"""
    letter: str
    root: str
    root_node: Node
    dirs: list[Node]
    ext: dict[str, list[int]]
    big: list[Node]
    total_size: int
    total_files: int
    total_dirs: int
    nodes: int
    elapsed: float
    truncated: bool
    by_path: dict[str, list[Node]] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return not self.truncated


@dataclass
class Browse:
    """某个目录的直接子项列表（按需扫描，供目录树下钻）。"""
    path: str
    children: list[Node]
    total_size: int
    total_files: int
    nodes: int
    elapsed: float
    truncated: bool


# ---------------------------------------------------------------- 分区枚举
def _volume_info(root: str) -> tuple[str, str]:
    """读取卷标与文件系统；失败时返回空串，不影响容量统计。"""
    try:
        k32 = ctypes.windll.kernel32
        label = ctypes.create_unicode_buffer(256)
        fs = ctypes.create_unicode_buffer(256)
        serial = ctypes.c_ulong(0)
        maxlen = ctypes.c_ulong(0)
        flags = ctypes.c_ulong(0)
        ok = k32.GetVolumeInformationW(
            ctypes.c_wchar_p(root), label, 256,
            ctypes.byref(serial), ctypes.byref(maxlen),
            ctypes.byref(flags), fs, 256)
        if ok:
            return label.value.strip(), fs.value.strip()
    except Exception:
        pass
    return "", ""


def list_drives() -> list[Drive]:
    """枚举所有有容量的逻辑分区（容量信息瞬时可得，无需遍历文件）。"""
    try:
        mask = int(ctypes.windll.kernel32.GetLogicalDrives())
    except Exception:
        mask = 0
    if not mask:
        mask = sum(1 << i for i in range(26)
                   if os.path.exists(chr(65 + i) + ":\\"))
    out: list[Drive] = []
    for i in range(26):
        if not (mask >> i) & 1:
            continue
        letter = chr(65 + i) + ":"
        root = letter + "\\"
        try:
            type_id = int(ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)))
        except Exception:
            type_id = 3
        try:
            du = shutil.disk_usage(root)
        except OSError:
            continue
        if du.total <= 0:
            continue
        label, fs = _volume_info(root)
        out.append(Drive(letter=letter, label=label,
                         kind=DRIVE_KINDS.get(type_id, "其它"), fs=fs,
                         total=int(du.total), used=int(du.used), free=int(du.free)))
    return out


def refresh_drives(drives: list[Drive]) -> list[Drive]:
    """用最新容量刷新已有分区列表（不重新卷标枚举，保证顺序稳定）。"""
    fresh = {d.letter: d for d in list_drives()}
    return [fresh.get(d.letter, d) for d in drives] or list(fresh.values())


def default_letter(drives: list[Drive]) -> str:
    sysdrive = (core.SYSTEMDRIVE or "C:").rstrip("\\/")
    for d in drives:
        if d.letter.lower() == sysdrive.lower():
            return d.letter
    return drives[0].letter if drives else sysdrive


# ---------------------------------------------------------------- 遍历引擎
def _is_link(ent: os.DirEntry) -> bool:
    try:
        if ent.is_symlink():
            return True
        st = ent.stat(follow_symlinks=False)
        return bool(getattr(st, "st_file_attributes", 0) & REPARSE_POINT)
    except (OSError, ValueError):
        return True


def _mtime(path: str) -> float:
    try:
        return os.stat(path, follow_symlinks=False).st_mtime
    except OSError:
        return 0.0


class _Scanner:
    def __init__(self, max_seconds: float = 45.0, max_nodes: int = 400_000,
                 top_files: int = 200, collect: bool = True,
                 progress: Callable[[str], None] = NOOP,
                 cancel: threading.Event | None = None):
        self.max_seconds = max_seconds
        self.max_nodes = max_nodes
        self.top_files = top_files
        self.collect = collect
        self.progress = progress
        self.cancel = cancel
        self.t0 = time.time()
        self.nodes = 0
        self.truncated = False
        self.stopped = False
        self.ext: dict[str, list[int]] = {}
        self.dirs: list[Node] = []
        self._heap: list[tuple[int, int, Node]] = []
        self._seq = 0
        self.total_files = 0
        self.total_size = 0

    def _check(self):
        self.nodes += 1
        if self.stopped:
            return
        if self.cancel is not None and self.cancel.is_set():
            self._halt("扫描已取消")
            return
        if self.nodes >= self.max_nodes:
            self._halt(f"达到 {self.max_nodes:,} 个节点上限")
            return
        if self.nodes % 512 == 0 and time.time() - self.t0 > self.max_seconds:
            self._halt(f"达到 {self.max_seconds:.0f}s 时间上限")
            return
        if self.nodes % 8192 == 0:
            self.progress(f"已遍历 {self.nodes:,} 个文件/目录，"
                          f"累计 {core.human_size(self.total_size)}")

    def _halt(self, why: str):
        self.stopped = True
        self.truncated = True
        self.progress(f"扫描提前结束：{why}（结果为部分统计）")

    def _big_add(self, path: str, name: str, size: int, mtime: float, ext: str):
        if not self.collect or size < 1024 * 1024:
            return
        node = Node(path=path, name=name, is_dir=False, size=size,
                    mtime=mtime, ext=ext)
        item = (size, self._seq, node)
        self._seq += 1
        if len(self._heap) < self.top_files:
            heapq.heappush(self._heap, item)
        elif size > self._heap[0][0]:
            heapq.heapreplace(self._heap, item)

    def walk(self, path: str, name: str, depth: int = 0,
             keep_depth: int = 0, record_dirs: bool = False) -> Node:
        """递归统计一个目录；仅 depth < keep_depth 时保留 children 结构。"""
        node = Node(path=path, name=name, is_dir=True, mtime=_mtime(path),
                    depth=depth)
        if depth > MAX_DEPTH:
            node.partial = True
            self.truncated = True
            return node
        try:
            iterator = os.scandir(path)
        except (OSError, ValueError):
            return node
        with iterator as it:
            for ent in it:
                self._check()
                if self.stopped:
                    node.partial = True
                    break
                try:
                    if _is_link(ent):
                        continue
                    st = ent.stat(follow_symlinks=False)
                    if ent.is_dir(follow_symlinks=False):
                        child = self.walk(ent.path, ent.name, depth + 1,
                                          keep_depth, record_dirs)
                        node.size += child.size
                        node.files += child.files
                        node.dirs += child.dirs + 1
                        node.partial = node.partial or child.partial
                        if depth < keep_depth:
                            node.children.append(child)
                        if record_dirs and 1 <= depth + 1 <= 2:
                            self.dirs.append(child)
                    else:
                        size = int(st.st_size)
                        ext = (os.path.splitext(ent.name)[1].lower()
                               or "(无扩展名)")
                        node.size += size
                        node.files += 1
                        self.total_size += size
                        self.total_files += 1
                        if depth < keep_depth:
                            node.children.append(Node(
                                path=ent.path, name=ent.name, is_dir=False,
                                size=size, mtime=st.st_mtime, ext=ext,
                                depth=depth + 1))
                        if self.collect:
                            row = self.ext.setdefault(ext, [0, 0])
                            row[0] += 1
                            row[1] += size
                            self._big_add(ent.path, ent.name, size,
                                          st.st_mtime, ext)
                except (OSError, ValueError):
                    continue
        return node

    @property
    def elapsed(self) -> float:
        return time.time() - self.t0

    def big_files(self) -> list[Node]:
        return [x[2] for x in sorted(self._heap, key=lambda p: p[0], reverse=True)]


# ---------------------------------------------------------------- 对外扫描 API
def scan_any(root: str, max_seconds: float = 50.0,
             max_nodes: int = 1_500_000, top_files: int = 200,
             progress: Callable[[str], None] = NOOP,
             cancel: threading.Event | None = None) -> Snapshot:
    """统计任意根目录：保留第一层结构，聚合大文件、类型分布与 Top 目录。

    也是 scan_partition 的底层实现；公开给自检用于构造隔离的测试快照。
    """
    root = os.path.normpath(root)
    if not root.endswith("\\"):
        root += "\\"
    sc = _Scanner(max_seconds, max_nodes, top_files, True, progress, cancel)
    progress(f"开始扫描 {root} 的文件地图（只读，不会修改任何文件）")
    node = sc.walk(root, root, 0, keep_depth=1, record_dirs=True)
    snap = Snapshot(
        letter=root.rstrip("\\"), root=root, root_node=node, dirs=sc.dirs,
        ext=sc.ext, big=sc.big_files(), total_size=sc.total_size,
        total_files=sc.total_files, total_dirs=node.dirs,
        nodes=sc.nodes, elapsed=sc.elapsed, truncated=sc.truncated,
    )
    snap.by_path[root.lower()] = list(node.children)
    progress(f"{root} 扫描完成：{sc.nodes:,} 节点 / "
             f"{sc.total_files:,} 文件 / {core.human_size(sc.total_size)} / "
             f"{sc.elapsed:.1f}s" + ("（部分统计）" if sc.truncated else ""))
    return snap


def scan_partition(letter: str, max_seconds: float = 50.0,
                   max_nodes: int = 1_500_000, top_files: int = 200,
                   progress: Callable[[str], None] = NOOP,
                   cancel: threading.Event | None = None) -> Snapshot:
    """整盘统计一次；letter 也可为任意目录路径（自检用）。"""
    root = (letter.rstrip("\\/") + "\\") if len(letter) <= 3 else letter
    snap = scan_any(root, max_seconds, max_nodes, top_files, progress, cancel)
    snap.letter = letter
    return snap


def scan_children(path: str, max_seconds: float = 25.0,
                  max_nodes: int = 300_000,
                  progress: Callable[[str], None] = NOOP,
                  cancel: threading.Event | None = None) -> Browse:
    """列出某目录的全部直接子项（含文件），目录大小递归统计。"""
    sc = _Scanner(max_seconds, max_nodes, 0, False, progress, cancel)
    children: list[Node] = []
    total = files = 0
    try:
        iterator = os.scandir(path)
    except (OSError, ValueError):
        return Browse(path, [], 0, 0, 0, sc.elapsed, True)
    with iterator as it:
        for ent in it:
            sc._check()
            if sc.stopped:
                break
            try:
                if _is_link(ent):
                    continue
                st = ent.stat(follow_symlinks=False)
                if ent.is_dir(follow_symlinks=False):
                    child = sc.walk(ent.path, ent.name, 1, 0, False)
                    children.append(child)
                    total += child.size
                    files += child.files
                else:
                    size = int(st.st_size)
                    ext = (os.path.splitext(ent.name)[1].lower()
                           or "(无扩展名)")
                    children.append(Node(path=ent.path, name=ent.name,
                                         is_dir=False, size=size,
                                         mtime=st.st_mtime, ext=ext))
                    total += size
                    files += 1
            except (OSError, ValueError):
                continue
    children.sort(key=lambda n: n.size, reverse=True)
    return Browse(path, children, total, files, sc.nodes,
                  sc.elapsed, sc.truncated)


# ---------------------------------------------------------------- 聚合与分类
_EXT_GROUPS: list[tuple[str, str, str, frozenset[str]]] = [
    ("文档", "office", "blue", frozenset(
        ".doc .docx .xls .xlsx .ppt .pptx .pdf .txt .md .rtf .csv .odt .epub".split())),
    ("图片", "media", "pink", frozenset(
        ".jpg .jpeg .png .gif .bmp .webp .tif .tiff .svg .ico .heic .psd".split())),
    ("视频", "media", "violet", frozenset(
        ".mp4 .mkv .avi .mov .wmv .flv .webm .m4v .ts .mpg .mpeg".split())),
    ("音频", "media", "cyan", frozenset(
        ".mp3 .wav .flac .aac .m4a .ogg .wma .ape".split())),
    ("压缩包", "archive", "amber", frozenset(
        ".zip .rar .7z .gz .tar .bz2 .xz .iso .cab".split())),
    ("程序", "msi", "indigo", frozenset(
        ".exe .dll .msi .sys .ocx .drv .bin .lib .pdb".split())),
    ("代码", "dev", "teal", frozenset(
        ".py .js .ts .jsx .tsx .java .c .cpp .h .hpp .cs .go .rs .html .css "
        ".json .xml .yml .yaml .sh .ps1 .bat .sql .vue .php .rb".split())),
    ("数据库", "database", "purple", frozenset(
        ".db .sqlite .sqlite3 .mdb .accdb .bak .dmp .mdf .ldf".split())),
    ("系统", "system", "slate", frozenset(
        ".log .tmp .temp .cache .dat .ini .cfg .conf .reg .etl .dmp ".split())),
]


def category(ext: str) -> tuple[str, str, str]:
    """扩展名 -> (类别名, 图标 key, 色系 key)。"""
    e = (ext or "").lower()
    for label, icon, tone, exts in _EXT_GROUPS:
        if e in exts:
            return label, icon, tone
    return "其它", "file", "slate"


def icon_for_node(node: Node) -> str:
    if node.is_dir:
        return "folder"
    _label, icon, _tone = category(node.ext)
    return icon


def ext_rows(snap: Snapshot) -> list[tuple[str, int, int, str, str]]:
    """[(扩展名, 文件数, 总大小, 类别名, 图标 key)]，按大小降序。"""
    rows = []
    for ext, (count, size) in snap.ext.items():
        label, icon, _tone = category(ext)
        rows.append((ext, count, size, label, icon))
    return sorted(rows, key=lambda r: r[2], reverse=True)


def category_rows(snap: Snapshot) -> list[tuple[str, int, int, str]]:
    """按类别聚合：[(类别名, 文件数, 总大小, 图标 key)]。"""
    agg: dict[str, list] = {}
    for ext, count, size, label, icon in ext_rows(snap):
        row = agg.setdefault(label, [0, 0, icon])
        row[0] += count
        row[1] += size
    return [(k, v[0], v[1], v[2]) for k, v in
            sorted(agg.items(), key=lambda p: p[1][1], reverse=True)]


def top_dirs(snap: Snapshot, limit: int = 10) -> list[Node]:
    """只取分区根下的一级目录，避免父子目录重复占位（如 Users / Administrator）。"""
    level1 = [n for n in snap.dirs if n.depth == 1] or list(snap.dirs)
    seen: set[str] = set()
    out: list[Node] = []
    for n in sorted(level1, key=lambda x: x.size, reverse=True):
        low = n.path.lower()
        if low in seen:
            continue
        seen.add(low)
        out.append(n)
        if len(out) >= limit:
            break
    return out


def file_rows(snap: Snapshot) -> list[Node]:
    return sorted(snap.big, key=lambda n: n.size, reverse=True)


def fmt_time(ts: float) -> str:
    if not ts:
        return "—"
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))
    except (OSError, ValueError):
        return "—"


if __name__ == "__main__":
    import tempfile

    ds = list_drives()
    print("DRIVES", [(d.letter, d.label, d.kind, core.human_size(d.total),
                      f"{d.ratio:.1%}") for d in ds])
    tmp = tempfile.mkdtemp(prefix="gc_disk_")
    try:
        os.makedirs(os.path.join(tmp, "sub"))
        with open(os.path.join(tmp, "a.txt"), "wb") as f:
            f.write(b"x" * 1000)
        with open(os.path.join(tmp, "sub", "b.mp4"), "wb") as f:
            f.write(b"y" * 2500)
        b = scan_children(tmp, 3)
        print("BROWSE", [(n.name, n.size, n.is_dir) for n in b.children],
              "| total", b.total_size, "| truncated", b.truncated)
        assert b.total_size == 3500 and b.total_files == 2
        print("DISK KERNEL OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
