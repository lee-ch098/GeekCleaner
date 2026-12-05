# -*- coding: utf-8 -*-
"""GeekCleaner 入口：UAC 提权、自检模式、GUI 启动。"""
from __future__ import annotations

import os
import sys
import time
import traceback

import i18n


def selftest() -> int:
    """无界面自检：验证打包后的运行环境与核心只读扫描，结果写到桌面。"""
    import ctypes
    import core
    import disk

    lines = [
        "GeekCleaner 自检报告",
        f"时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Python：{sys.version.split()[0]}",
        f"已打包：{bool(getattr(sys, 'frozen', False))}",
        f"解释器：{sys.executable}",
        f"桌面：{core.DESKTOP}",
    ]
    try:
        lines.append(f"管理员权限：{bool(ctypes.windll.shell32.IsUserAnAdmin())}")
    except Exception as ex:
        lines.append(f"管理员权限：检测失败 {ex}")
    try:
        import tkinter
        lines.append(f"tkinter：{tkinter.TkVersion}")
    except Exception as ex:
        lines.append(f"tkinter：不可用 {ex}")
    try:
        t0 = time.time()
        sw = core.scan_installed()
        appx = core.scan_appx()
        combined = sw + appx
        n_hidden = sum(1 for x in combined if core.is_system_software(x)[0])
        recent = core.active_uninstall_history(sw + appx)
        orphans = core.scan_orphan_uninstall()
        reg = core.orphan_registry_items(orphans) + core.scan_leftover_registry(orphans, sw + appx, recent)
        dirs = core.scan_leftover_dirs(orphans, sw + appx, False, recent)
        junk = core.scan_junk()
        drives = disk.list_drives()
        lines += [
            "-" * 60,
            f"磁盘分区：{len(drives)} 个 · " + "  ".join(
                f"{d.letter} {core.human_size(d.total)} 已用 {d.ratio:.0%}"
                for d in drives),
            f"已安装软件：{len(sw)}（另 Store 应用 {len(appx)}）",
            f"默认隐藏系统组件/驱动/运行库：{n_hidden} 项 · 界面显示 {len(combined) - n_hidden} 项",
            f"失效卸载项：{len(orphans)}",
            f"卸载历史记录：{len(recent)}",
            f"残留注册表项：{len(reg)}",
            f"残留目录：{len(dirs)}",
            f"垃圾类别：{len(junk)}，合计 {core.human_size(sum(x.size for x in junk))}",
            f"扫描耗时：{time.time() - t0:.1f}s",
            "",
            "软件示例：",
        ]
        lines += [f"  {x.name} | {x.version} | {x.kind}" for x in sw[:8]]
        lines += ["", "垃圾 Top5："]
        lines += [f"  {x.category} | {core.human_size(x.size)} | {x.path}" for x in junk[:5]]
        lines += ["", "结论：核心扫描通过（本次为只读自检，未删除任何内容）。"]
    except Exception:
        lines += ["-" * 60, "自检失败：", traceback.format_exc()]

    lines = [i18n.tr(x) for x in lines]  # 英文版自检报告同步英文化
    report = ("GeekCleaner自检.txt" if i18n.LANG != "en"
              else "GeekCleaner_SelfTest_EN.txt")
    out = os.path.join(core.DESKTOP, report)
    try:
        with open(out, "w", encoding="utf-8-sig") as f:
            f.write("\n".join(lines) + "\n")
    except OSError:
        out = os.path.join(os.getcwd(), "GeekCleaner自检.txt")
        with open(out, "w", encoding="utf-8-sig") as f:
            f.write("\n".join(lines) + "\n")
    # --windowed 打包时 sys.stdout 可能为 None
    try:
        print("\n".join(lines))
        print(f"REPORT={out}")
    except (AttributeError, OSError, ValueError):
        pass
    return 0


def ui_selftest() -> int:
    """打包版界面自检：构建窗口后立即销毁，验证 theme / Tcl-Tk 资源完整。"""
    import core

    lines = [
        "GeekCleaner 界面自检",
        f"时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"已打包：{bool(getattr(sys, 'frozen', False))}",
    ]
    try:
        import icons
        import theme
        from ui import App
        lines.append(f"设计系统主色：{theme.PRIMARY}")
        app = App()
        app.auto_disk_scan = False
        app.update_idletasks()
        # 直接灌入一次真实只读扫描，验证默认隐藏规则在打包环境同样生效
        sw_probe = core.scan_installed() + core.scan_appx()
        app._apply_scan(sw_probe, [], [])
        hidden_ok = (bool(app.all_software)
                     and len(app.software) < len(app.all_software)
                     and all(not core.is_system_software(o)[0]
                             for _i, o in app.all_data["sw"]))
        bad = [k for k in icons.SYM if icons.get(k) is None]
        probe = app.trees["sw"]
        iid = probe.insert("", "end", values=("☐",) + ("x",) * 7,
                           image=icons.get("app"))
        bound = bool(probe.item(iid, "image"))

        # 磁盘内核：只扫描自建的隔离临时目录，不触碰真实分区
        import os
        import shutil
        import tempfile

        import disk
        drives = disk.list_drives()
        tmp = tempfile.mkdtemp(prefix="gc_ui_probe_")
        try:
            os.makedirs(os.path.join(tmp, "sub"))
            with open(os.path.join(tmp, "a.txt"), "wb") as f:
                f.write(b"x" * 1000)
            with open(os.path.join(tmp, "sub", "b.mp4"), "wb") as f:
                f.write(b"y" * 2500)
            snap = disk.scan_any(tmp, max_seconds=5)
            kernel_ok = (snap.total_files == 2 and snap.total_size == 3500
                         and not snap.truncated and ".mp4" in snap.ext
                         and len(snap.by_path) == 1)
            kernel_detail = f"{snap.total_files} 文件 / {snap.total_size} B / {snap.nodes} 节点"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        lines += [
            f"窗口尺寸：{app.winfo_width()} x {app.winfo_height()}",
            f"数据表：{len(app.trees)} 页 / 空间表格 {len(app.space_trees)} 页"
            f" / 按钮：{len(app.buttons)} / 导航：{len(app.nav_items)} / 页面：{len(app.pages)}",
            f"行图标：{icons.available()} 枚 / 解码失败 {len(bad)} / 表格行绑定 {'成功' if bound else '失败'}",
            f"视觉组件：KPI {len(app.metrics)} / 筛选 {len(app.filter_chips.get(app.active_tab, {}))}"
            f" / 空状态 {len(app.empty_states)} / 摘要栏 {bool(app.footer_text.cget('text'))}",
            f"空间板块：分区 {len(drives)} 个 / 内核自检 {'通过' if kernel_ok else '异常'}"
            f" ({kernel_detail})",
            f"默认隐藏：{len(sw_probe) - len(app.software)} 项系统/驱动 · "
            f"表格 {len(app.all_data['sw'])} 行 · {'通过' if hidden_ok else '异常'}",
            f"当前页：{app.active_tab}",
        ]
        components_ok = (len(app.metrics) == 4 and len(app.empty_states) == 6
                         and len(app.filter_chips.get(app.active_tab, {})) >= 4
                         and len(app.nav_items) == 8 and len(app.pages) == 8
                         and len(app.space_trees) == 3 and kernel_ok and bool(drives)
                         and hidden_ok)
        app.destroy()
        if bad or not bound or not components_ok:
            raise RuntimeError(
                f"UI 资源异常：icons_bad={bad}, bound={bound}, components={components_ok}")
        lines.append("结论：GUI 构建通过（设计系统 / 行图标 / Tcl-Tk 资源均已正确打包）")
    except Exception:
        lines += ["结论：GUI 构建失败", traceback.format_exc()]

    lines = [i18n.tr(x) for x in lines]
    report = ("GeekCleaner界面自检.txt" if i18n.LANG != "en"
              else "GeekCleaner_UISelfTest_EN.txt")
    out = os.path.join(core.DESKTOP, report)
    try:
        with open(out, "w", encoding="utf-8-sig") as f:
            f.write("\n".join(lines) + "\n")
    except OSError:
        pass
    try:
        print("\n".join(lines))
    except (AttributeError, OSError, ValueError):
        pass
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if "--selftest" in argv:
        return selftest()
    if "--ui-smoke" in argv:
        return ui_selftest()

    import core
    if "--no-uac" not in argv:
        core.ensure_admin()

    from ui import App
    app = App()
    app.mainloop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        try:
            desktop = os.path.join(os.environ.get("USERPROFILE", os.getcwd()), "Desktop")
            path = os.path.join(
                desktop, "GeekCleaner错误.txt" if i18n.LANG != "en"
                else "GeekCleaner_Error_EN.txt")
            with open(path, "w", encoding="utf-8-sig") as f:
                f.write(traceback.format_exc())
        except OSError:
            pass
        raise
