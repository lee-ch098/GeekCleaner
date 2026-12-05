# -*- coding: utf-8 -*-
"""GeekCleaner 核心：软件扫描、残留检测、批量卸载、安全清理。

设计约束：
- 只读扫描与写操作严格分离；删除前必须经 UI 显式勾选 + 二次确认。
- 注册表项删除前先导出 .reg 备份到桌面。
- 文件项默认送回收站；仅系统垃圾目录直接清空（内容删除，不删目录本身）。
- 所有路径操作受白名单保护，禁止触碰系统关键目录。
"""
from __future__ import annotations

import ctypes
import fnmatch
import i18n
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import winreg
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

NOOP: Callable[[str], None] = lambda _s: None


def _e(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


SYSTEMDRIVE = _e("SystemDrive", "C:")
USERPROFILE = _e("USERPROFILE", os.path.expanduser("~"))
DESKTOP = os.path.join(USERPROFILE, "Desktop")
APPDATA = _e("APPDATA")
LOCALAPPDATA = _e("LOCALAPPDATA")
PROGRAMDATA = _e("PROGRAMDATA", SYSTEMDRIVE + r"\ProgramData")
WINDIR = _e("WINDIR", SYSTEMDRIVE + r"\Windows")
PROGRAM_FILES = _e("ProgramFiles", SYSTEMDRIVE + r"\Program Files")
PF_X86 = _e("ProgramFiles(x86)", SYSTEMDRIVE + r"\Program Files (x86)")
BACKUP_DIR = os.path.join(DESKTOP, "GeekCleaner备份")
RECENT_FILE = os.path.join(LOCALAPPDATA, "GeekCleaner", "recent_uninstalled.json")

UNINSTALL_SUBKEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
HIVE_MAP = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}
VIEW_MAP = {"64": winreg.KEY_WOW64_64KEY, "32": winreg.KEY_WOW64_32KEY}

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------------------------------------------------------------- 工具函数

def human_size(n: float) -> str:
    n = max(0, int(n or 0))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} TB"


def dir_size(path: str, limit: int = 20000) -> int:
    """迭代式统计目录大小，跳过符号链接，忽略无权限项。

    limit 限制遍历条目数，避免深度扫描时卡在超大目录上。
    """
    total = 0
    checked = 0
    stack = [path]
    seen = set()
    while stack and checked < limit:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for ent in it:
                    checked += 1
                    if checked > limit:
                        break
                    try:
                        if ent.is_symlink():
                            continue
                        if ent.is_dir(follow_symlinks=False):
                            low = ent.path.lower()
                            if low not in seen:
                                seen.add(low)
                                stack.append(ent.path)
                        else:
                            total += ent.stat(follow_symlinks=False).st_size
                    except (OSError, ValueError):
                        continue
        except (OSError, ValueError):
            continue
    return total


def clean_path(p: str) -> str:
    if not p:
        return ""
    s = os.path.expandvars(str(p).strip().strip('"').strip("'"))
    if not s:
        return ""
    return os.path.normpath(s)


def safe_filename(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(s))[:60]


def _q(key, name, default=None):
    try:
        value, _ = winreg.QueryValueEx(key, name)
        return value
    except OSError:
        return default


def _open_view(hive: int, sub: str, view: int, access: int = winreg.KEY_READ):
    return winreg.OpenKey(hive, sub, 0, access | view)


# ---------------------------------------------------------------- 数据模型

@dataclass
class Software:
    uid: str
    name: str
    version: str = ""
    publisher: str = ""
    location: str = ""
    uninstall: str = ""
    quiet_uninstall: str = ""
    icon: str = ""
    install_date: str = ""
    size_kb: int = 0
    real_size: int | None = None
    reg_path: str = ""
    hive: str = "HKLM"
    view: str = "64"
    subkey: str = ""
    kind: str = "Win32"
    system_component: bool = False
    package_full_name: str = ""
    guid: str = ""

    @property
    def size_bytes(self) -> int:
        return self.real_size if self.real_size is not None else int(self.size_kb or 0) * 1024


# ---------------------------------------------------------------- 系统/驱动软件判定
# 只用于「默认隐藏」，不做删除判断；规则刻意收窄，避免误伤 Edge / Office / SDK 等普通软件。
_DRIVER_RE = re.compile(
    r"(?i)(\bdrivers?\b|驱动程序|驱动包|chipset|芯片组|graphics driver|"
    r"audio driver|ethernet controller|^amd chipset|"
    r"^(nvidia|intel|realtek|amd)\b.*(driver|驱动))")

_SYS_RUNTIME_RE = re.compile(
    r"(?i)(visual c\+\+|vcredist|redistributable|\.net (framework|runtime|core)|"
    r"asp\.net|windows desktop runtime|windows.*runtime|directx|webview2 runtime|"
    r"msxml|update health tools|^update for .*windows|^kb\d{6,}|system software|"
    r"系统软件|运行库|系统组件|service pack|windows sdk|winappruntime|"
    r"languageexperiencepack)")

_BUILTIN_PREFIX = (
    "microsoft.windows.", "microsoft.winappruntime", "microsoft.languageexperiencepack",
    "microsoft.aad.", "microsoft.bioenrollment", "microsoftwindows.", "windows.",
)


def is_system_software(sw: "Software") -> tuple[bool, str]:
    """判定是否属于默认隐藏的「系统组件 / 驱动 / 系统软件」。

    返回 (是否隐藏, 分类)。分类用于界面提示与自检报告。
    """
    kind = str(getattr(sw, "kind", "") or "").strip()
    if kind == "Store 系统组件" or bool(getattr(sw, "system_component", False)):
        return True, "系统组件"
    low = str(getattr(sw, "name", "") or "").strip().lower()
    publisher = str(getattr(sw, "publisher", "") or "").lower()
    if _DRIVER_RE.search(low):
        return True, "驱动程序"
    if _SYS_RUNTIME_RE.search(low):
        return True, "系统运行库"
    if kind == "Store 应用" and low.startswith(_BUILTIN_PREFIX):
        return True, "Windows 内置组件"
    # 微软发布的 Windows 更新 / 健康工具（补丁类，名称不一定带 KB 前缀）
    if ("microsoft" in publisher and "windows" in low
            and ("update" in low or "health" in low)):
        return True, "系统更新工具"
    return False, ""


@dataclass
class Residual:
    rid: str
    category: str
    name: str
    path: str
    size: int = 0
    confidence: str = "中"
    note: str = ""
    hive: str = ""
    view: str = ""
    subkey: str = ""
    is_registry: bool = False
    direct_delete: bool = False
    clear_contents: bool = False
    recycle_bin: bool = False
    default_selected: bool = True
    protected: bool = False
    pattern: str = ""


# ---------------------------------------------------------------- 已装软件扫描

_PATCH_RE = re.compile(r"(?i)^KB\d{6,}")
_GUID_RE = re.compile(r"(?i)\{[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\}")


def _enum_uninstall_entries():
    """遍历 4 个视图下的全部卸载项，产出原始字典（含无 DisplayName 的孤儿）。"""
    for hive_name, hive in HIVE_MAP.items():
        for view_name, view in VIEW_MAP.items():
            try:
                root = _open_view(hive, UNINSTALL_SUBKEY, view)
            except OSError:
                continue
            try:
                count = winreg.QueryInfoKey(root)[0]
                for i in range(count):
                    try:
                        sub = winreg.EnumKey(root, i)
                    except OSError:
                        continue
                    try:
                        k = winreg.OpenKey(root, sub, 0, winreg.KEY_READ | view)
                    except OSError:
                        continue
                    try:
                        yield {
                            "hive": hive_name,
                            "view": view_name,
                            "sub": sub,
                            "reg_path": f"{hive_name}\\{UNINSTALL_SUBKEY}\\{sub}",
                            "name": str(_q(k, "DisplayName", "") or "").strip(),
                            "version": str(_q(k, "DisplayVersion", "") or ""),
                            "publisher": str(_q(k, "Publisher", "") or ""),
                            "location": clean_path(str(_q(k, "InstallLocation", "") or "")),
                            "uninstall": str(_q(k, "UninstallString", "") or ""),
                            "quiet": str(_q(k, "QuietUninstallString", "") or ""),
                            "icon": str(_q(k, "DisplayIcon", "") or ""),
                            "date": str(_q(k, "InstallDate", "") or ""),
                            "size_kb": int(_q(k, "EstimatedSize", 0) or 0),
                            "system": int(_q(k, "SystemComponent", 0) or 0),
                            "parent": str(_q(k, "ParentKeyName", "") or ""),
                            "release": str(_q(k, "ReleaseType", "") or ""),
                        }
                    finally:
                        winreg.CloseKey(k)
            finally:
                winreg.CloseKey(root)


def scan_installed(include_system: bool = False, progress: Callable[[str], None] = NOOP) -> list[Software]:
    result: list[Software] = []
    seen: set[str] = set()
    for d in _enum_uninstall_entries():
        name = d["name"]
        if not name:
            continue
        is_patch = (d["release"].lower() in ("security update", "update", "hotfix", "service pack")
                    or bool(_PATCH_RE.match(name)))
        is_sys = bool(d["system"]) or bool(d["parent"]) or is_patch
        if is_sys and not include_system:
            continue
        uid = f"{d['hive']}|{d['view']}|{d['sub'].lower()}"
        if uid in seen:
            continue
        seen.add(uid)

        u = d["uninstall"]
        guid_m = _GUID_RE.search(u) or _GUID_RE.search(d["sub"])
        guid = guid_m.group(0) if guid_m else ""
        is_msi = bool(_GUID_RE.fullmatch(d["sub"])) or "msiexec" in u.lower()
        location = d["location"]
        if not location and d["icon"]:
            icon = clean_path(d["icon"].split(",")[0])
            if os.path.isfile(icon):
                location = os.path.dirname(icon)
        date = d["date"]
        if re.fullmatch(r"\d{8}", date):
            date = f"{date[:4]}-{date[4:6]}-{date[6:]}"

        result.append(Software(
            uid=uid, name=name, version=d["version"], publisher=d["publisher"],
            location=location, uninstall=u, quiet_uninstall=d["quiet"],
            icon=d["icon"], install_date=date, size_kb=d["size_kb"],
            reg_path=d["reg_path"], hive=d["hive"], view=d["view"], subkey=d["sub"],
            kind="MSI" if is_msi else "Win32",
            system_component=is_sys, guid=guid,
        ))
    # 同一软件可能同时出现在 HKLM/HKCU 或 32/64 视图，按名称+版本+发布者合并
    merged: dict[tuple[str, str, str], Software] = {}
    for s in result:
        key = (s.name.lower().strip(), s.version.lower().strip(), s.publisher.lower().strip())
        old = merged.get(key)
        if old is None or (len(s.uninstall) > len(old.uninstall)):
            merged[key] = s
    result = list(merged.values())
    progress(f"注册表卸载项扫描完成：{len(result)} 个软件")
    return sorted(result, key=lambda s: s.name.lower())


def scan_appx(progress: Callable[[str], None] = NOOP) -> list[Software]:
    """枚举当前用户 Store / UWP 应用。失败时静默降级。"""
    ps = ("[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
          "Get-AppxPackage | Where-Object { $_.InstallLocation } | "
          "Select-Object Name, PackageFullName, Version, Publisher, InstallLocation, "
          "SignatureKind, IsFramework, IsResourcePackage | "
          "ConvertTo-Json -Compress -Depth 3")
    try:
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120, creationflags=CREATE_NO_WINDOW,
        )
        data = json.loads(cp.stdout or "[]")
        if isinstance(data, dict):
            data = [data]
    except Exception as ex:
        progress(f"Store 应用扫描跳过（{type(ex).__name__}）")
        return []
    out = []
    for d in data:
        full = str(d.get("PackageFullName", "") or "")
        if not full:
            continue
        loc = clean_path(str(d.get("InstallLocation", "") or ""))
        # SystemApps 下的包属于 Windows 系统组件（登录/生物识别/OOBE 等），禁止卸载
        in_systemapps = "\\systemapps\\" in loc.lower()
        is_system = (str(d.get("SignatureKind", "") or "") == "System"
                     or bool(d.get("IsFramework")) or bool(d.get("IsResourcePackage"))
                     or in_systemapps)
        out.append(Software(
            uid="appx|" + full, name=str(d.get("Name", "") or full),
            version=str(d.get("Version", "") or ""),
            publisher=str(d.get("Publisher", "") or ""),
            location=loc,
            kind="Store 系统组件" if is_system else "Store 应用",
            package_full_name=full,
        ))
    progress(f"Store 应用扫描完成：{len(out)} 个")
    return out


def measure_sizes(softwares: list[Software], progress: Callable[[str], None] = NOOP) -> None:
    """深度扫描：计算安装目录实际占用（就地更新 real_size）。"""
    done = 0
    for s in softwares:
        if s.location and os.path.isdir(s.location):
            s.real_size = dir_size(s.location)
            done += 1
    progress(f"深度大小扫描完成：已统计 {done} 个安装目录")


# ---------------------------------------------------------------- 残留识别辅助

_STOPWORDS = {
    "microsoft", "windows", "software", "tools", "tool", "app", "application",
    "update", "service", "system", "driver", "common", "files", "program",
    "setup", "install", "installer", "the", "inc", "ltd", "llc", "corp",
    "corporation", "limited", "co", "company", "technologies", "technology",
    "international", "version", "runtime", "redistributable", "package",
    "client", "components", "framework", "library", "sdk", "x64", "x86",
    "64bit", "32bit", "china", "cn", "com", "www", "http", "https",
}


def _norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[™®©()\[\]{}.,_+!\-/\\]", " ", s)
    s = re.sub(r"\b(v?\d+(\.\d+)+|\d{4}|x64|x86|64bit|32bit)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9\u4e00-\u9fff]+", _norm(s)) if t not in _STOPWORDS and len(t) > 1}


def name_match(a: str, b: str) -> bool:
    na, nb = _norm(a), _norm(b)
    if not na or not nb or len(na) < 3 or len(nb) < 3:
        return False
    if na in _STOPWORDS or nb in _STOPWORDS:
        return False
    if na == nb:
        return True
    if len(na) >= 5 and (na in nb or nb in na):
        return True
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    inter = len(ta & tb)
    return inter >= 2 and inter / min(len(ta), len(tb)) >= 0.6


PROTECTED_NAMES = {
    "windows", "system32", "syswow64", "winsxs", "program files", "program files (x86)",
    "users", "programdata", "$recycle.bin", "system volume information", "common files",
    "microsoft", "windowsapps", "desktop", "documents", "downloads", "appdata", "temp",
    "internet explorer", "windows defender", "nvidia corporation", "intel", "realtek",
    "amd", "package cache", "installer", "msbuild", "reference assemblies", "windows nt",
    "windows media player", "windows mail", "windows photo viewer", "dotnet", "comms",
    "microsoft shared", "microsoft help", "windows kits", "windows portable devices",
    "windowsupdate", "windows security", "default", "public", "all users", "system",
    "config", "drivers", "fonts", "inf", "logs", "boot", "perflogs", "recovery",
    "onedrive", "onenote", "start menu", "templates", "cursors", "globalization",
    "ime", "speech", "twain_32", "debug", "help", "resources", "servicing", "softwaredistribution",
}

PROTECTED_REG_KEYS = {
    "microsoft", "windows", "classes", "clients", "policies", "wow6432node",
    "registeredapplications", "oem", "intel", "nvidia corporation", "policies",
    "windows nt", "microsoft shared", "classes", "description", "secure",
    "scheduler", "setup", "system", "categoryids", "wow6432node\\microsoft",
}


def is_protected_path(path: str) -> bool:
    p = os.path.normpath(path).lower().rstrip("\\")
    parts = [x for x in p.split("\\") if x]
    if len(parts) < 3:
        return True
    if parts[-1].lower() in PROTECTED_NAMES:
        return True
    for root in (WINDIR, SYSTEMDRIVE + "\\", PROGRAM_FILES, PF_X86, USERPROFILE):
        if p == os.path.normpath(root).lower().rstrip("\\"):
            return True
    return False


def _exe_from_cmd(cmd: str) -> str | None:
    if not cmd:
        return None
    s = os.path.expandvars(cmd.strip())
    if s.startswith('"'):
        j = s.find('"', 1)
        s = s[1:j] if j > 1 else ""
    else:
        parts = s.split()
        s = parts[0] if parts else ""
    if not s.lower().endswith(".exe"):
        return None
    if not os.path.dirname(s) or os.path.basename(s).lower() in ("msiexec.exe", "rundll32.exe", "explorer.exe"):
        return None
    return s


# ---------------------------------------------------------------- 卸载历史（跨会话残留指纹）

def load_recent() -> list[dict]:
    try:
        with open(RECENT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [d for d in data if isinstance(d, dict) and d.get("name")]
    except (OSError, ValueError):
        return []


def mark_uninstalled(sw: Software) -> None:
    """记录一次卸载，供后续（含重启后）定向扫描残留文件与注册表。"""
    rec = {
        "name": sw.name,
        "publisher": sw.publisher,
        "location": sw.location,
        "time": datetime.now().isoformat(timespec="seconds"),
    }
    data = [d for d in load_recent()
            if d.get("name", "").lower().strip() != sw.name.lower().strip()]
    data.append(rec)
    try:
        os.makedirs(os.path.dirname(RECENT_FILE), exist_ok=True)
        with open(RECENT_FILE, "w", encoding="utf-8") as f:
            json.dump(data[-200:], f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def active_uninstall_history(installed: list[Software]) -> list[dict]:
    """剔除仍存在于已装列表中的记录（卸载未成功的情况）。"""
    names = {s.name.lower().strip() for s in installed if s.name}
    return [r for r in load_recent()
            if r.get("name", "").lower().strip() not in names]


def _fingerprints(orphans: list[dict], recent: list[dict]) -> list[dict]:
    fps = [{"name": o["name"], "publisher": o.get("publisher", ""),
            "confidence": o.get("confidence", "中"), "source": "失效卸载项"}
           for o in orphans if o.get("name")]
    fps += [{"name": r["name"], "publisher": r.get("publisher", ""),
             "confidence": "中", "source": "卸载历史"}
            for r in recent if r.get("name")]
    return fps


# ---------------------------------------------------------------- 孤儿卸载项

def scan_orphan_uninstall(progress: Callable[[str], None] = NOOP) -> list[dict]:
    """找出软件已卸载但注册表卸载项仍在的残留。

    严格排除以下正常形态，避免误报：
      - 无 DisplayName 的 Windows 占位键 / MSI 组件键
      - SystemComponent、带 ParentKeyName 的子组件、补丁
      - 无卸载命令但安装目录仍存在的驱动子组件（NVIDIA / Intel 等常见形态）
    """
    out = []
    for d in _enum_uninstall_entries():
        name = (d["name"] or "").strip()
        if not name or d["system"] or d["parent"] or _PATCH_RE.match(name):
            continue
        if d["release"].lower() in ("security update", "update", "hotfix", "service pack"):
            continue
        u = (d["uninstall"] or "").strip()
        q = (d["quiet"] or "").strip()
        has_cmd = bool(u or q)
        loc = d["location"]
        loc_exists = bool(loc) and os.path.isdir(loc)

        reasons = []
        exe = _exe_from_cmd(u or q)
        if has_cmd and exe and not os.path.exists(exe):
            reasons.append("卸载程序文件已不存在")
        if loc and not loc_exists:
            reasons.append("安装目录已不存在")
        if not has_cmd:
            # 无卸载命令且目录还在 => 视为正常组件占位键，不报
            if not loc or loc_exists:
                continue
        if not reasons:
            continue
        out.append({
            **d,
            "reasons": reasons,
            "confidence": "高" if "卸载程序文件已不存在" in reasons else "中",
        })
    progress(f"失效卸载项检测完成：{len(out)} 项（已排除系统/驱动占位键）")
    return out


# ---------------------------------------------------------------- 残留目录

SCAN_ROOTS = [
    ("Program Files", PROGRAM_FILES),
    ("Program Files (x86)", PF_X86),
    ("本地 Programs", os.path.join(LOCALAPPDATA, "Programs")),
    ("AppData\\Roaming", APPDATA),
    ("AppData\\Local", LOCALAPPDATA),
    ("ProgramData", PROGRAMDATA),
]


def scan_leftover_dirs(orphans: list[dict], installed: list[Software],
                       deep: bool = False, recent: list[dict] | None = None,
                       progress: Callable[[str], None] = NOOP) -> list[Residual]:
    """按失效卸载项 + 卸载历史在常见安装根下找残留目录。

    deep=True 额外列出无主目录（低置信、默认不勾选）。
    """
    fps = _fingerprints(orphans, recent or [])
    known = [s.name for s in installed if s.name] + [s.publisher for s in installed if s.publisher]
    out: list[Residual] = []
    seen: set[str] = set()
    scanned = 0
    for label, root in SCAN_ROOTS:
        if not root or not os.path.isdir(root):
            continue
        try:
            entries = list(os.scandir(root))
        except OSError:
            continue
        for ent in entries:
            try:
                if not ent.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            nm = ent.name
            if nm.lower() in PROTECTED_NAMES:
                continue
            low = ent.path.lower()
            if low in seen:
                continue
            seen.add(low)
            if any(name_match(nm, x) for x in known):
                # 一级是共享发布者目录（如 AppData\Adobe），继续查二级产品目录
                try:
                    with os.scandir(ent.path) as sub_it:
                        subs = [x for x in sub_it if x.is_dir(follow_symlinks=False)]
                except OSError:
                    subs = []
                for sub in subs:
                    sname = sub.name
                    if sname.lower() in PROTECTED_NAMES or any(name_match(sname, x) for x in known):
                        continue
                    hit = [f for f in fps if name_match(sname, f["name"])]
                    skey = sub.path.lower()
                    if not hit or skey in seen:
                        continue
                    seen.add(skey)
                    out.append(Residual(
                        rid="dir|" + skey, category="文件残留", name=f"{nm}\\{sname}",
                        path=sub.path, size=dir_size(sub.path),
                        confidence=hit[0]["confidence"],
                        note=f"{label} · 匹配「{hit[0]['name']}」（{hit[0]['source']}）的二级数据目录",
                        default_selected=False,
                    ))
                continue  # 一级目录仍被已装软件占用
            matched = [f for f in fps
                       if name_match(nm, f["name"]) or name_match(nm, f.get("publisher", ""))]
            scanned += 1
            if scanned % 40 == 0:
                progress(f"残留目录扫描中：已检查 {scanned} 个目录 ...")
            if matched:
                out.append(Residual(
                    rid="dir|" + low, category="文件残留", name=nm, path=ent.path,
                    size=dir_size(ent.path), confidence=matched[0]["confidence"],
                    note=f"{label} · 匹配「{matched[0]['name']}」（{matched[0]['source']}）的残留目录",
                    default_selected=False,
                ))
            elif deep:
                out.append(Residual(
                    rid="dir|" + low, category="无主目录", name=nm, path=ent.path,
                    size=dir_size(ent.path), confidence="低",
                    note=f"{label} · 未匹配到任何已装软件（需人工确认，可能是绿色软件或自己存放的数据）",
                    default_selected=False,
                ))
    progress(f"残留目录扫描完成：{len(out)} 项")
    return sorted(out, key=lambda r: -r.size)


# ---------------------------------------------------------------- 残留注册表键

def scan_leftover_registry(orphans: list[dict], installed: list[Software],
                           recent: list[dict] | None = None,
                           progress: Callable[[str], None] = NOOP) -> list[Residual]:
    fps = _fingerprints(orphans, recent or [])
    known = [s.name for s in installed if s.name] + [s.publisher for s in installed if s.publisher]
    out = []
    roots = [
        ("HKCU", winreg.HKEY_CURRENT_USER, r"SOFTWARE"),
        ("HKLM", winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE"),
    ]
    for hive_name, hive, sub in roots:
        for view_name, view in VIEW_MAP.items():
            try:
                root = _open_view(hive, sub, view)
            except OSError:
                continue
            try:
                count = winreg.QueryInfoKey(root)[0]
                names = []
                for i in range(count):
                    try:
                        names.append(winreg.EnumKey(root, i))
                    except OSError:
                        continue
                for nm in names:
                    if nm.lower() in PROTECTED_REG_KEYS:
                        continue
                    if any(name_match(nm, x) for x in known):
                        continue
                    matched = [f for f in fps
                               if name_match(nm, f["name"]) or name_match(nm, f.get("publisher", ""))]
                    if not matched:
                        continue
                    full = f"{sub}\\{nm}"
                    out.append(Residual(
                        rid=f"reg|{hive_name}|{view_name}|{full.lower()}",
                        category="注册表残留", name=nm,
                        path=f"{hive_name}\\{full}",
                        confidence="中",
                        note=f"{view_name} 位视图 · 匹配「{matched[0]['name']}」（{matched[0]['source']}）遗留（删除前自动导出备份）",
                        hive=hive_name, view=view_name, subkey=full,
                        is_registry=True, default_selected=False,
                    ))
            finally:
                winreg.CloseKey(root)
    # 去重（同一键在两个视图下可能重复出现）
    uniq = {r.rid: r for r in out}
    progress(f"残留注册表键扫描完成：{len(uniq)} 项")
    return list(uniq.values())


def orphan_registry_items(orphans: list[dict]) -> list[Residual]:
    """把孤儿卸载项本身转成可勾选的注册表清理项。"""
    out = []
    for o in orphans:
        label = o["name"] or o["sub"]
        out.append(Residual(
            rid=f"orphan|{o['hive']}|{o['view']}|{o['sub'].lower()}",
            category="失效卸载项", name=label, path=o["reg_path"],
            confidence=o["confidence"],
            note="；".join(o["reasons"]) + "（删除前自动导出备份）",
            hive=o["hive"], view=o["view"],
            subkey=f"{UNINSTALL_SUBKEY}\\{o['sub']}",
            is_registry=True, default_selected=False,
        ))
    return out


# ---------------------------------------------------------------- 系统垃圾

def _junk_rules() -> list[tuple[str, str, str, bool]]:
    """(类别, 路径, 模式, 是否删除目录内容)"""
    return [
        ("用户临时文件", os.path.join(LOCALAPPDATA, "Temp"), "内容", True),
        ("系统临时文件", os.path.join(WINDIR, "Temp"), "内容", True),
        ("Windows 更新下载缓存", os.path.join(WINDIR, "SoftwareDistribution", "Download"), "内容", True),
        ("错误报告(用户)", os.path.join(LOCALAPPDATA, "Microsoft", "Windows", "WER"), "内容", True),
        ("错误报告(系统)", os.path.join(PROGRAMDATA, "Microsoft", "Windows", "WER"), "内容", True),
        ("预读取文件", os.path.join(WINDIR, "Prefetch"), "内容", True),
        ("Edge 浏览器缓存", os.path.join(LOCALAPPDATA, "Microsoft", "Edge", "User Data", "Default", "Cache"), "内容", True),
        ("Edge 代码缓存", os.path.join(LOCALAPPDATA, "Microsoft", "Edge", "User Data", "Default", "Code Cache"), "内容", True),
        ("Chrome 浏览器缓存", os.path.join(LOCALAPPDATA, "Google", "Chrome", "User Data", "Default", "Cache"), "内容", True),
        ("Chrome 代码缓存", os.path.join(LOCALAPPDATA, "Google", "Chrome", "User Data", "Default", "Code Cache"), "内容", True),
        ("缩略图缓存", os.path.join(LOCALAPPDATA, "Microsoft", "Windows", "Explorer"), "thumbcache", False),
        ("崩溃转储", os.path.join(LOCALAPPDATA, "CrashDumps"), "内容", True),
        ("传递优化缓存", os.path.join(WINDIR, "ServiceProfiles", "NetworkService", "AppData", "Local", "Microsoft", "Windows", "DeliveryOptimization"), "内容", True),
    ]


def _recycle_bin_size() -> int:
    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]
    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    try:
        ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
        return int(info.i64Size)
    except Exception:
        return 0


def scan_junk(progress: Callable[[str], None] = NOOP) -> list[Residual]:
    out = []
    for label, path, mode, clear in _junk_rules():
        if not path or not os.path.isdir(path):
            continue
        if mode == "thumbcache":
            size = 0
            count = 0
            try:
                for ent in os.scandir(path):
                    if ent.is_file() and ent.name.lower().startswith("thumbcache") and ent.name.lower().endswith(".db"):
                        try:
                            size += ent.stat().st_size
                            count += 1
                        except OSError:
                            pass
            except OSError:
                pass
            if not count:
                continue
            note = f"{count} 个缩略图数据库文件（正在被资源管理器占用的会跳过）"
        else:
            size = dir_size(path)
            if size <= 0:
                continue
            note = "清空该目录下的内容（保留目录本身，程序占用中的文件自动跳过）"
        out.append(Residual(
            rid="junk|" + path.lower(), category=label, name=os.path.basename(path) or path,
            path=path, size=size, confidence="高", note=note,
            direct_delete=True, clear_contents=(mode != "thumbcache"),
            pattern="thumbcache_*.db" if mode == "thumbcache" else "",
            default_selected=True,
        ))
        progress(f"垃圾扫描：{label} {human_size(size)}")
    rb = _recycle_bin_size()
    if rb > 0:
        out.append(Residual(
            rid="junk|recyclebin", category="回收站", name="回收站", path="<回收站>",
            size=rb, confidence="高", note="清空后不可恢复，默认不勾选",
            recycle_bin=True, default_selected=False,
        ))
    progress(f"系统垃圾扫描完成：{len(out)} 类")
    return sorted(out, key=lambda r: -r.size)


# ---------------------------------------------------------------- 卸载

def build_uninstall(sw: Software, silent: bool = True) -> tuple[str | None, bool, str]:
    """返回 (命令行, 是否静默, 说明)。"""
    if sw.kind.startswith("Store"):
        if sw.kind == "Store 系统组件":
            return None, True, "系统/框架组件，禁止通过本工具卸载"
        if not sw.package_full_name:
            return None, True, "缺少包全名"
        cmd = ("powershell -NoProfile -NonInteractive -Command "
               f"\"Remove-AppxPackage -Package '{sw.package_full_name}'\"")
        return cmd, True, "移除当前用户的 Store 应用"
    if silent and sw.quiet_uninstall.strip():
        return sw.quiet_uninstall, True, "使用厂商提供的静默卸载串"
    u = (sw.uninstall or sw.quiet_uninstall).strip()
    if not u:
        return None, False, "注册表未提供卸载命令"
    guid = sw.guid
    if not guid:
        m = _GUID_RE.search(u)
        guid = m.group(0) if m else ""
    if guid and ("msiexec" in u.lower() or sw.kind == "MSI"):
        return f"msiexec.exe /x {guid} " + ("/qb /norestart" if silent else ""), silent, "Windows Installer 卸载"
    if silent:
        low = u.lower()
        if re.search(r"unins\d{3}\.exe", low):
            return u + " /VERYSILENT /SUPPRESSMSGBOXES /NORESTART", True, "InnoSetup 静默卸载"
        if re.search(r"(uninstall|uninst)\.exe", low):
            return u + " /S", True, "NSIS 静默卸载（推测，失败可改用交互模式）"
    return u, False, "交互卸载（卸载器窗口可能需要手动点击）"


def run_uninstall(sw: Software, silent: bool = True, timeout: int = 300,
                  log: Callable[[str], None] = NOOP) -> tuple[bool, str]:
    cmd, _is_silent, note = build_uninstall(sw, silent)
    if not cmd:
        return False, note
    log(f"卸载「{sw.name}」[{note}]")
    try:
        cp = subprocess.run(cmd, shell=True, timeout=timeout, capture_output=True,
                            text=True, errors="replace", creationflags=CREATE_NO_WINDOW)
        tail = (cp.stderr or cp.stdout or "").strip()[-200:]
        return True, f"退出码 {cp.returncode}" + (f"；{tail}" if tail else "")
    except subprocess.TimeoutExpired:
        return False, f"超过 {timeout}s 未结束（可能在等待交互）"
    except Exception as ex:
        return False, f"{type(ex).__name__}: {ex}"


# ---------------------------------------------------------------- 删除实现

class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("wFunc", ctypes.c_uint),
        ("pFrom", ctypes.c_void_p),
        ("pTo", ctypes.c_void_p),
        ("fFlags", ctypes.c_uint16),
        ("fAnyOperationsAborted", ctypes.c_int32),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", ctypes.c_wchar_p),
    ]


FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400
FOF_NOCONFIRMMKDIR = 0x0200


def send_to_recycle_bin(path: str) -> tuple[bool, str]:
    """把文件/目录送入回收站（可恢复）。"""
    if not os.path.exists(path):
        return False, "路径不存在"
    buf = ctypes.create_unicode_buffer(path + "\0")
    op = _SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.cast(buf, ctypes.c_void_p)
    op.pTo = None
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
    try:
        rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        return rc == 0 and not op.fAnyOperationsAborted, f"SHFileOperation rc={rc}"
    except Exception as ex:
        return False, f"{type(ex).__name__}: {ex}"


def _rm_error(func, path, _exc):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def remove_tree(path: str) -> bool:
    try:
        shutil.rmtree(path, onerror=_rm_error)
        return True
    except OSError:
        return False


def is_whitelisted_junk_path(path: str) -> bool:
    """垃圾清理只接受规则表明确定义的目录，禁止任意路径传入。"""
    p = os.path.normpath(path).lower().rstrip("\\")
    return any(os.path.normpath(root).lower().rstrip("\\") == p
               for _label, root, _mode, _clear in _junk_rules() if root)


def clear_directory(path: str, log: Callable[[str], None] = NOOP,
                    pattern: str = "") -> tuple[int, int, int]:
    """清空目录内容但不删除目录本身，返回 (释放字节, 成功数, 失败数)。

    pattern 非空时只删除匹配的文件，不递归删除子目录。
    """
    freed = ok = fail = 0
    if not os.path.isdir(path):
        return 0, 0, 0
    try:
        entries = list(os.scandir(path))
    except OSError:
        return 0, 0, 0
    for ent in entries:
        try:
            if ent.is_symlink():
                continue
            if pattern:
                if ent.is_dir(follow_symlinks=False):
                    continue
                if not fnmatch.fnmatch(ent.name.lower(), pattern.lower()):
                    continue
            is_dir = ent.is_dir(follow_symlinks=False)
            size = dir_size(ent.path) if is_dir else ent.stat(follow_symlinks=False).st_size
        except (OSError, ValueError):
            continue
        try:
            if is_dir:
                if not remove_tree(ent.path):
                    raise OSError("rmtree failed")
            else:
                try:
                    os.remove(ent.path)
                except PermissionError:
                    os.chmod(ent.path, stat.S_IWRITE)
                    os.remove(ent.path)
            freed += size
            ok += 1
        except OSError as ex:
            fail += 1
            log(f"跳过（被占用或无权限）：{ent.name} - {type(ex).__name__}")
    return freed, ok, fail


def _hex_bytes(data: bytes) -> str:
    return ",".join(f"{b:02x}" for b in data)


def _reg_value_line(name: str, val, typ: int) -> str:
    disp = "@" if not name else '"' + str(name).replace("\\", "\\\\").replace('"', '\\"') + '"'
    if typ == winreg.REG_SZ:
        text = str(val).replace("\\", "\\\\").replace('"', '\\"')
        return f'{disp}="{text}"'
    if typ == winreg.REG_DWORD:
        return f"{disp}=dword:{int(val) & 0xFFFFFFFF:08x}"
    if typ == winreg.REG_QWORD:
        return f"{disp}=hex(b):{_hex_bytes(int(val).to_bytes(8, 'little'))}"
    if typ == winreg.REG_EXPAND_SZ:
        raw = str(val).encode("utf-16-le") + b"\x00\x00"
        return f"{disp}=hex(2):{_hex_bytes(raw)}"
    if typ == winreg.REG_MULTI_SZ:
        parts = list(val) if isinstance(val, (list, tuple)) else [str(val)]
        raw = b"".join(s.encode("utf-16-le") + b"\x00\x00" for s in parts) + b"\x00\x00"
        return f"{disp}=hex(7):{_hex_bytes(raw)}"
    if isinstance(val, bytes):
        prefix = "hex:" if typ in (winreg.REG_BINARY, winreg.REG_NONE) else f"hex({typ}):"
        return f"{disp}={prefix}{_hex_bytes(val)}"
    return f'{disp}="{str(val)}"'


def export_reg_key(item: Residual, backup_dir: str) -> str:
    """用 winreg 原生导出可被 regedit 直接导入的 .reg 备份（UTF-16LE + BOM）。"""
    hive = HIVE_MAP.get(item.hive, winreg.HKEY_CURRENT_USER)
    view = VIEW_MAP.get(item.view, winreg.KEY_WOW64_64KEY)
    display_root = f"{item.hive}\\{item.subkey}"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    target = os.path.join(backup_dir, f"{stamp}_{safe_filename(item.name)}.reg")
    lines = ["Windows Registry Editor Version 5.00", ""]
    found = [False]

    def walk(rel: str, display: str):
        try:
            k = _open_view(hive, rel, view)
        except OSError:
            return
        found[0] = True
        try:
            lines.append("")
            lines.append(f"[{display}]")
            i = 0
            while True:
                try:
                    name, val, typ = winreg.EnumValue(k, i)
                except OSError:
                    break
                lines.append(_reg_value_line(name, val, typ))
                i += 1
            children = []
            i = 0
            while True:
                try:
                    children.append(winreg.EnumKey(k, i))
                except OSError:
                    break
                i += 1
        finally:
            winreg.CloseKey(k)
        for child in children:
            walk(rel + "\\" + child, display + "\\" + child)

    try:
        walk(item.subkey, display_root)
        if not found[0]:
            return ""
        os.makedirs(backup_dir, exist_ok=True)
        with open(target, "w", encoding="utf-16", newline="\r\n") as f:
            f.write("\n".join(lines) + "\n")
        return target if os.path.isfile(target) else ""
    except OSError:
        return ""


def delete_reg_tree(item: Residual) -> tuple[bool, str]:
    hive = HIVE_MAP.get(item.hive, winreg.HKEY_CURRENT_USER)
    view = VIEW_MAP.get(item.view, winreg.KEY_WOW64_64KEY)
    sub = item.subkey

    def _recurse(root_key, rel: str):
        try:
            k = winreg.OpenKey(root_key, rel, 0, winreg.KEY_ALL_ACCESS | view)
        except OSError:
            return
        try:
            while True:
                try:
                    child = winreg.EnumKey(k, 0)
                except OSError:
                    break
                _recurse(root_key, rel + "\\" + child)
        finally:
            winreg.CloseKey(k)
        try:
            winreg.DeleteKeyEx(root_key, rel, view, 0)
        except OSError:
            pass

    try:
        _recurse(hive, sub)
        # 校验是否真的删掉
        try:
            k = _open_view(hive, sub, view)
            winreg.CloseKey(k)
            return False, "删除未生效（权限不足或键被占用）"
        except OSError:
            return True, "已删除"
    except Exception as ex:
        return False, f"{type(ex).__name__}: {ex}"


def empty_recycle_bin() -> tuple[bool, str]:
    SHERB_NOCONFIRMATION = 0x1
    SHERB_NOPROGRESSUI = 0x2
    SHERB_NOSOUND = 0x4
    try:
        rc = ctypes.windll.shell32.SHEmptyRecycleBinW(
            None, None, SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND)
        return rc == 0, f"rc={rc}"
    except Exception as ex:
        return False, f"{type(ex).__name__}: {ex}"


# ---------------------------------------------------------------- 清理编排

def clean_items(items: list[Residual], force_delete: bool = False,
                log: Callable[[str], None] = NOOP,
                progress: Callable[[str], None] = NOOP) -> dict:
    """执行清理。返回统计字典。

    force_delete=True 时文件项不再送回收站，直接删除（立即释放空间）。
    注册表项始终先导出备份。
    """
    os.makedirs(BACKUP_DIR, exist_ok=True)
    freed = recycled = 0
    ok = fail = 0
    lines: list[str] = []
    total = len(items)

    for idx, it in enumerate(items, 1):
        progress(f"[{idx}/{total}] {it.category} - {it.name}")
        try:
            if it.recycle_bin:
                size_before = _recycle_bin_size()
                succeed, msg = empty_recycle_bin()
                if succeed:
                    freed += size_before
                    ok += 1
                    lines.append(f"[回收站] 已清空，释放 {human_size(size_before)}（不可恢复）")
                    log(f"回收站已清空：{msg}")
                else:
                    fail += 1
                    lines.append(f"[回收站] 清空失败：{msg}")
                    log(f"回收站清空失败：{msg}")
                continue

            if it.is_registry:
                backup = export_reg_key(it, BACKUP_DIR)
                if not backup:
                    fail += 1
                    lines.append(f"[注册表] 备份失败，跳过删除：{it.path}")
                    log(f"备份失败，跳过：{it.path}")
                    continue
                succeed, msg = delete_reg_tree(it)
                if succeed:
                    ok += 1
                    lines.append(f"[注册表] 已删除 {it.path}；备份 {backup}")
                    log(f"已删除注册表项 {it.path}")
                else:
                    fail += 1
                    lines.append(f"[注册表] 删除失败 {it.path}：{msg}；备份 {backup}")
                    log(f"注册表删除失败：{it.path} {msg}")
                continue

            if not os.path.exists(it.path):
                fail += 1
                lines.append(f"[文件] 路径不存在：{it.path}")
                continue
            if it.direct_delete:
                if not is_whitelisted_junk_path(it.path):
                    fail += 1
                    lines.append(f"[文件] 非规则内垃圾路径，拒绝删除：{it.path}")
                    log(f"非白名单垃圾路径拦截：{it.path}")
                    continue
            elif is_protected_path(it.path):
                fail += 1
                lines.append(f"[文件] 命中保护白名单，拒绝删除：{it.path}")
                log(f"保护拦截：{it.path}")
                continue

            if it.direct_delete or force_delete:
                if it.pattern:
                    got, succ, bad = clear_directory(it.path, log, pattern=it.pattern)
                elif it.clear_contents or it.direct_delete:
                    got, succ, bad = clear_directory(it.path, log)
                else:
                    old = dir_size(it.path)
                    got, succ, bad = (old, 1, 0) if remove_tree(it.path) else (0, 0, 1)
                freed += got
                ok += succ
                fail += bad
                lines.append(f"[文件] 清空/删除 {it.path}，释放 {human_size(got)}，跳过 {bad} 项")
                log(f"已清理 {it.path}：释放 {human_size(got)}，跳过 {bad} 项")
            else:
                succeed, msg = send_to_recycle_bin(it.path)
                if succeed:
                    recycled += it.size
                    ok += 1
                    lines.append(f"[文件] 已移入回收站 {it.path}（{human_size(it.size)}，需清空回收站才真正释放）")
                    log(f"已送回收站：{it.path}")
                else:
                    fail += 1
                    lines.append(f"[文件] 移入回收站失败 {it.path}：{msg}")
                    log(f"回收站失败：{it.path} {msg}")
        except Exception as ex:
            fail += 1
            lines.append(f"[异常] {it.path}: {type(ex).__name__}: {ex}")
            log(f"清理异常：{it.path} {ex}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = os.path.join(BACKUP_DIR, f"清理报告_{stamp}.txt")
    header = [
        "GeekCleaner 清理报告",
        f"时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        f"处理项：{total}  成功：{ok}  失败/跳过：{fail}",
        f"立即释放空间：{human_size(freed)}",
        f"移入回收站（未释放）：{human_size(recycled)}",
        f"注册表备份目录：{BACKUP_DIR}",
        "-" * 70,
    ]
    try:
        with open(report, "w", encoding="utf-8-sig") as f:
            f.write("\n".join(header + lines) + "\n")
    except OSError as ex:
        log(f"报告写入失败：{ex}")
        report = ""

    return {
        "total": total, "ok": ok, "fail": fail,
        "freed": freed, "recycled": recycled,
        "report": report, "backup_dir": BACKUP_DIR, "lines": lines,
    }


def write_scan_report(softwares: list[Software], residuals: list[Residual],
                      path: str = "") -> str:
    path = path or os.path.join(BACKUP_DIR, f"扫描报告_{datetime.now():%Y%m%d_%H%M%S}.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = ["GeekCleaner 扫描报告", f"时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
             f"已安装软件：{len(softwares)} 个", f"可清理项：{len(residuals)} 项",
             "=" * 70, "", "【已安装软件】"]
    for s in softwares:
        lines.append(f"{s.name}\t{s.version}\t{s.publisher}\t{s.kind}\t{human_size(s.size_bytes)}\t{s.location}")
    lines += ["", "【可清理项】"]
    for r in residuals:
        lines.append(f"{r.category}\t{r.name}\t{r.confidence}\t{human_size(r.size)}\t{r.path}\t{r.note}")
    if i18n.LANG == "en":
        # 只翻译报告标题与分组名；数据行（软件名、路径）保持原样
        lines = [i18n.tr(x) if (i < 7 or x.startswith("【")) else x
                 for i, x in enumerate(lines)]
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines) + "\n")
    return path


def ensure_admin(argv: list[str] | None = None) -> bool:
    """源码运行时自提权；打包成 exe 且使用 --uac-admin 时已是管理员。"""
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return True
    except Exception:
        return False
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--no-uac" in argv or "--selftest" in argv:
        return False
    frozen = getattr(sys, "frozen", False)
    exe = sys.executable
    args = subprocess.list2cmdline(argv if frozen else
                                   [os.path.abspath(sys.argv[0])] + argv)
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, args, None, 1)
        if int(rc) > 32:
            sys.exit(0)
    except Exception:
        pass
    return False
