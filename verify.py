# -*- coding: utf-8 -*-
"""安全回归自测：只操作自建的临时目录与测试注册表键，不触碰任何既有数据。

明确不测试「清空回收站」——那会删除用户回收站里的既有文件。
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import winreg

import core
import disk

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = ""):
    print(("PASS  " if cond else "FAIL  ") + name + (f"  |  {detail}" if detail else ""))
    if not cond:
        FAILED.append(name)


def main() -> int:
    sw = core.scan_installed()
    keys = [(s.name.lower(), s.version, s.publisher.lower()) for s in sw]
    check("软件扫描与去重", len(sw) > 0 and len(keys) == len(set(keys)), f"{len(sw)} 个软件")

    appx = core.scan_appx()
    check("Store 应用扫描无异常", isinstance(appx, list), f"{len(appx)} 个")

    orphans = core.scan_orphan_uninstall()
    check("失效项均具名称", all(x["name"].strip() for x in orphans), f"{len(orphans)} 项")
    check("已排除系统占位键",
          not any(x["sub"] in ("IE40", "DirectDrawEx", "AddressBook", "Fontcore") for x in orphans))
    check("已排除驱动子组件", not any(x["name"].startswith("NVIDIA ") for x in orphans))

    check("Temp 属于垃圾白名单",
          core.is_whitelisted_junk_path(os.path.join(core.LOCALAPPDATA, "Temp")))
    check("System32 不属于垃圾白名单",
          not core.is_whitelisted_junk_path(r"C:\Windows\System32"))
    check("System32 命中残留保护", core.is_protected_path(r"C:\Windows\System32"))

    tmp = os.path.join(tempfile.gettempdir(), "gc_verify_" + str(int(time.time())))
    os.makedirs(os.path.join(tmp, "sub"), exist_ok=True)
    for fn in ("thumbcache_1.db", "other.db", "keep.txt"):
        with open(os.path.join(tmp, fn), "wb") as f:
            f.write(b"x" * 100)
    with open(os.path.join(tmp, "sub", "thumbcache_2.db"), "wb") as f:
        f.write(b"x" * 100)
    freed, ok, bad = core.clear_directory(tmp, pattern="thumbcache_*.db")
    check("pattern 只删匹配文件",
          os.path.isfile(os.path.join(tmp, "keep.txt"))
          and os.path.isfile(os.path.join(tmp, "other.db"))
          and not os.path.exists(os.path.join(tmp, "thumbcache_1.db")),
          f"释放 {freed}B / 成功 {ok} / 跳过 {bad}")
    check("pattern 不递归子目录", os.path.isfile(os.path.join(tmp, "sub", "thumbcache_2.db")))
    shutil.rmtree(tmp, ignore_errors=True)

    rbdir = os.path.join(tempfile.gettempdir(), "gc_verify_rb_" + str(int(time.time())))
    os.makedirs(rbdir, exist_ok=True)
    with open(os.path.join(rbdir, "a.txt"), "wb") as f:
        f.write(b"probe")
    succeed, msg = core.send_to_recycle_bin(rbdir)
    check("文件送回收站", succeed and not os.path.exists(rbdir), msg)

    testsub = r"SOFTWARE\GeekCleanerVerify"
    try:
        winreg.DeleteKeyEx(winreg.HKEY_CURRENT_USER, testsub, winreg.KEY_WOW64_64KEY, 0)
    except OSError:
        pass
    k = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, testsub, 0,
                           winreg.KEY_ALL_ACCESS | winreg.KEY_WOW64_64KEY)
    winreg.SetValueEx(k, "Probe", 0, winreg.REG_SZ, "verify")
    winreg.CloseKey(k)
    item = core.Residual(rid="verify", category="注册表残留", name="GeekCleanerVerify",
                         path="HKCU\\" + testsub, hive="HKCU", view="64",
                         subkey=testsub, is_registry=True)
    backup = core.export_reg_key(item, core.BACKUP_DIR)
    check("注册表删除前导出备份", bool(backup) and os.path.isfile(backup), str(backup))
    okdel, dmsg = core.delete_reg_tree(item)
    try:
        k2 = winreg.OpenKey(winreg.HKEY_CURRENT_USER, testsub, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        winreg.CloseKey(k2)
        gone = False
    except OSError:
        gone = True
    check("注册表递归删除", okdel and gone, dmsg)
    if backup and os.path.isfile(backup):
        os.remove(backup)

    fake = core.Software(uid="x", name="Fake MSI", kind="MSI",
                         guid="{12345678-1234-1234-1234-123456789012}",
                         uninstall="MsiExec.exe /X{12345678-1234-1234-1234-123456789012}")
    cmd, _silent, note = core.build_uninstall(fake, True)
    check("MSI 静默卸载命令", "msiexec.exe /x" in cmd.lower() and "/qb" in cmd, cmd)

    # 8 卸载历史 -> 定向残留扫描闭环（隔离环境，不污染真实历史文件）
    sandbox = os.path.join(tempfile.gettempdir(), "gc_verify_scan_" + str(int(time.time())))
    os.makedirs(os.path.join(sandbox, "OldVendor", "SomeOldApp"), exist_ok=True)
    os.makedirs(os.path.join(sandbox, "GhostProduct"), exist_ok=True)
    with open(os.path.join(sandbox, "GhostProduct", "leftover.dat"), "wb") as f:
        f.write(b"x" * 50)
    saved_roots, saved_recent = core.SCAN_ROOTS, core.RECENT_FILE
    try:
        core.SCAN_ROOTS = [("测试根", sandbox)]
        core.RECENT_FILE = os.path.join(sandbox, "recent.json")
        installed = [core.Software(uid="a", name="OldVendor Suite", publisher="OldVendor")]
        core.mark_uninstalled(core.Software(uid="g", name="GhostProduct", publisher="Ghost Vendor"))
        core.mark_uninstalled(core.Software(uid="s", name="SomeOldApp", publisher="OldVendor"))
        recent = core.active_uninstall_history(installed)
        found = {r.name for r in core.scan_leftover_dirs([], installed, False, recent)}
        check("卸载历史跨会话持久化", len(core.load_recent()) == 2, f"{len(recent)} 条有效")
        check("历史 -> 一级残留目录", "GhostProduct" in found, str(sorted(found)))
        check("历史 -> 二级数据目录", "OldVendor\\SomeOldApp" in found)
    finally:
        core.SCAN_ROOTS, core.RECENT_FILE = saved_roots, saved_recent
        shutil.rmtree(sandbox, ignore_errors=True)

    # ---- 空间分析内核（只读，仅扫描自建临时目录）----
    drives = disk.list_drives()
    check("分区枚举", len(drives) > 0 and all(d.total > 0 for d in drives),
          ", ".join(f"{d.letter} {core.human_size(d.total)} {d.ratio:.0%}"
                    for d in drives))
    probe = os.path.join(tempfile.gettempdir(), "gc_disk_verify_" + str(int(time.time())))
    os.makedirs(os.path.join(probe, "Media"), exist_ok=True)
    big = 3 * 1024 * 1024
    with open(os.path.join(probe, "Media", "clip.mp4"), "wb") as f:
        f.write(b"m" * big)
    with open(os.path.join(probe, "readme.txt"), "wb") as f:
        f.write(b"r" * 512)
    snap = disk.scan_any(probe, max_seconds=5)
    check("目录树大小与文件数",
          snap.total_size == big + 512 and snap.total_files == 2
          and not snap.truncated,
          f"{snap.total_size} B / {snap.total_files} 文件 / {snap.nodes} 节点")
    check("扩展名分类", ".mp4" in snap.ext and disk.category(".mp4")[0] == "视频",
          str(list(snap.ext)))
    check("大文件榜", len(snap.big) == 1 and snap.big[0].name == "clip.mp4",
          str([(n.name, n.size) for n in snap.big]))
    browse = disk.scan_children(probe, max_seconds=5)
    check("按需列出直接子项",
          len(browse.children) == 2 and browse.total_size == big + 512,
          str([(n.name, n.size, n.is_dir) for n in browse.children]))
    check("Top 目录只取一级", all(n.depth == 1 for n in disk.top_dirs(snap)),
          str([(n.name, n.depth) for n in disk.top_dirs(snap)]))
    check("空间快照可浏览", bool(snap.by_path) and len(disk.ext_rows(snap)) >= 2,
          f"{len(snap.by_path)} 缓存 / {len(disk.ext_rows(snap))} 扩展名")
    shutil.rmtree(probe, ignore_errors=True)

    # ---- 默认隐藏规则：系统组件 / 驱动 / 系统运行库（纯判定，不涉及任何写操作）----
    def probe_sw(name, kind="Win32", publisher="", system=False):
        return core.Software(uid="probe", name=name, kind=kind,
                             publisher=publisher, system_component=system)

    cases = [
        ("NVIDIA 图形驱动程序 617.14", True),
        ("NVIDIA HD 音频驱动程序 1.4.6.3", True),
        ("Realtek High Definition Audio Driver", True),
        ("AMD Chipset Software", True),
        ("NVIDIA PhysX 系统软件 9.26.0703", True),
        ("Microsoft Visual C++ 2015 Redistributable", True),
        ("Microsoft Windows Desktop Runtime - 8.0.30 (x86)", True),
        ("Microsoft Update Health Tools", True),
        ("Update for x64-based Windows Systems (KB5001716)", True),
        ("Microsoft Edge", False),
        ("Microsoft Office 专业增强版 2019 - zh-cn", False),
        ("Microsoft Build of OpenJDK 17", False),
        ("NVIDIA App 11.0.9.565", False),
        ("NVIDIA FrameView SDK 1.9", False),
        ("AMD Ryzen Master SDK", False),
        ("MSI Center SDK", False),
        ("Elytra Anti-Cheat Framework", False),
        ("驱动总裁", False),
    ]
    wrong = [(n, core.is_system_software(probe_sw(n))[0])
             for n, want in cases
             if core.is_system_software(probe_sw(n))[0] != want]
    check("系统/驱动判定且普通软件不误杀", not wrong, str(wrong))
    check("Store 系统组件默认隐藏",
          core.is_system_software(probe_sw("Microsoft.AAD.BrokerPlugin",
                                           "Store 系统组件"))[0])
    check("Windows 内置组件默认隐藏",
          core.is_system_software(probe_sw("windows.immersivecontrolpanel",
                                           "Store 应用"))[0])
    check("普通 Store 应用保留",
          not core.is_system_software(probe_sw("Microsoft.MSPaint", "Store 应用"))[0])
    check("注册表 SystemComponent 默认隐藏",
          core.is_system_software(probe_sw("Some Component", system=True))[0])
    real_sw = core.scan_installed() + core.scan_appx()
    n_hidden = sum(1 for x in real_sw if core.is_system_software(x)[0])
    check("本机默认隐藏生效", 0 < n_hidden < len(real_sw),
          f"{len(real_sw)} 项中隐藏 {n_hidden}，显示 {len(real_sw) - n_hidden}")

    print("\n结果：" + ("全部通过" if not FAILED else f"{len(FAILED)} 项失败 -> {FAILED}"))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
