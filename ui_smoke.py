# -*- coding: utf-8 -*-
"""GUI 冒烟测试：构建窗口 -> 等待真实扫描 -> 校验表格 / 筛选 / 空态 / 8 个板块。

空间板块使用临时目录构造的隔离快照，不扫描真实分区、不写任何用户文件。
"""
import os
import shutil
import tempfile

import core
import disk
import space
import theme
import ui

app = ui.App()
app.auto_disk_scan = False

SANDBOX = tempfile.mkdtemp(prefix="gc_space_smoke_")
os.makedirs(os.path.join(SANDBOX, "BigDir"), exist_ok=True)
with open(os.path.join(SANDBOX, "BigDir", "movie.mp4"), "wb") as f:
    f.write(b"x" * (2 * 1024 * 1024))
with open(os.path.join(SANDBOX, "notes.txt"), "wb") as f:
    f.write(b"n" * 2048)
snap = disk.scan_any(SANDBOX, max_seconds=5)
snap.by_path = {"c:\\": list(snap.root_node.children)}
app.disk_snapshots["C:"] = snap
space.render_all(app)

state = {"n": 0}


def finish():
    rows = {t: len(app.trees[t].get_children()) for t in app.trees}
    print("BUSY:", app._busy, "| DISK BUSY:", app.disk_busy)
    print("ROWS:", rows, "| objects:", len(app.software), len(app.residuals), len(app.junk))
    print("DEFAULT CHECKED junk:", len(app.checked["junk"]), "res:", len(app.checked["res"]))
    if app.all_data["sw"]:
        iid = app.all_data["sw"][0][0]
        before = app.trees["sw"].set(iid, "sel")
        app._toggle("sw", iid)
        after = app.trees["sw"].set(iid, "sel")
        print("TOGGLE:", before, "->", after)
        assert before != after, "勾选切换失败"
    print("STATUS:", app.status.cget("text"))
    assert rows["sw"] > 0, "软件表未渲染"
    assert rows["junk"] > 0, "垃圾表未渲染"

    # 清理页视觉层交互：筛选 / 空状态 / 排序指示 / 页面切换 / 摘要栏
    app._set_filter("sw", "MSI")
    msi_rows = len(app.trees["sw"].get_children())
    print("FILTER MSI:", msi_rows, "/", rows["sw"])
    assert 0 < msi_rows < rows["sw"], "类别筛选未生效"
    app._set_filter("sw", "all")
    assert len(app.trees["sw"].get_children()) == rows["sw"], "恢复全部失败"

    app.var_search.set("__NO_SUCH_SOFTWARE__")
    assert theme.placed(app.empty_states["sw"]), "搜索无结果态未显示"
    app.var_search.set("")
    assert not theme.placed(app.empty_states["sw"]), "空状态未自动隐藏"

    app._sort("sw", "name")
    print("HEADING:", app.trees["sw"].heading("name", "text"))
    assert "↑" in app.trees["sw"].heading("name", "text"), "排序指示缺失"
    for t in ("junk", "res", "log", "sw"):
        app._switch_tab(t)
    print("FOOTER:", app.footer_text.cget("text"))
    assert app.footer_text.cget("text"), "摘要栏未更新"
    assert len(app.metrics) == 4, "KPI 指标卡缺失"

    # ---- 默认隐藏系统组件 / 驱动 / 系统运行库 ----
    print("SOFTWARE:", len(app.all_software), "total /", len(app.software),
          "visible /", len(app.hidden_software), "hidden")
    assert app.all_software and len(app.software) < len(app.all_software), "默认隐藏未生效"
    assert all(not core.is_system_software(o)[0] for _i, o in app.all_data["sw"]), \
        "隐藏项仍进入了表格数据"
    cats = {}
    for _x, c in app.hidden_software:
        cats[c] = cats.get(c, 0) + 1
    print("HIDDEN CATEGORIES:", cats)
    hidden_ids = {x.uid for x, _c in app.hidden_software}
    app._select_all(True)
    assert not (set(app.checked["sw"]) & hidden_ids), "隐藏项被全选包含"
    app._select_all(False)
    # 打开开关后可见集恢复全量（直接重放内存数据，不重扫）
    app.var_system.set(True)
    app._apply_scan(app.all_software, app.residuals, app.junk)
    assert len(app.software) == len(app.all_software) and not app.hidden_software
    app.var_system.set(False)
    app._apply_scan(app.all_software, app.residuals, app.junk)
    assert len(app.software) < len(app.all_software)
    print("HIDE SYSTEM OK")

    # ---- 空间分析 4 个板块 ----
    print("SPACE SNAPSHOT:", snap.total_files, "files /",
          snap.total_size, "B /", len(snap.ext), "ext /", len(snap.big), "big")
    assert len(app.nav_items) == 8 and len(app.pages) == 8, "板块数量不对"
    assert len(app.space_trees) == 3, "空间表格数量不对"

    app._switch_tab("overview")
    assert theme.packed(app.action_groups["space"]), "空间按钮组未显示"
    assert not theme.packed(app.action_groups["clean"]), "清理按钮组未隐藏"
    assert not theme.packed(app.danger_btn), "危险按钮未隐藏"
    assert app.metrics["sw_count"]._label == "分区数量", "空间 KPI 未切换"
    assert len(app.space_widgets["overview"]["drives"]._drives) >= 1, "分区卡无数据"
    assert len(app.filter_chips["overview"]) >= 1, "分区筛选 Chip 缺失"
    assert len(app.space_widgets["overview"]["cats"]._rows) >= 1, "类型分布图无数据"
    print("OVERVIEW OK | drives", len(app.drives), "cats",
          len(app.space_widgets["overview"]["cats"]._rows),
          "dirs", len(app.space_widgets["overview"]["dirs"]._rows))

    app._switch_tab("disk")
    n_disk = len(app.space_trees["disk"].get_children())
    print("DISK ROWS:", n_disk, "| crumb", len(app.space_widgets["disk"]["crumb"]._parts))
    assert n_disk >= 2, "分区文件表未渲染"
    assert len(app.space_widgets["disk"]["crumb"]._parts) >= 1, "面包屑缺失"
    space._sort_space(app, "disk", "size")
    assert "↓" in app.space_trees["disk"].heading("size", "text") or \
           "↑" in app.space_trees["disk"].heading("size", "text"), "空间表排序指示缺失"

    app._switch_tab("files")
    n_files = len(app.space_trees["files"].get_children())
    print("FILES ROWS:", n_files)
    assert n_files >= 1, "大文件榜未渲染"
    space.set_threshold(app, 100)
    assert len(app.space_trees["files"].get_children()) == 0, "大小阈值筛选未生效"
    space.set_threshold(app, 0)
    space.set_category(app, "文档")
    assert len(app.space_trees["files"].get_children()) == 0, "类别筛选未生效"
    space.set_category(app, "视频")
    assert len(app.space_trees["files"].get_children()) >= 1, "类别筛选未恢复"
    space.set_category(app, "全部")

    app._switch_tab("types")
    n_types = len(app.space_trees["types"].get_children())
    print("TYPES ROWS:", n_types, "| bars",
          len(app.space_widgets["types"]["cats"]._rows))
    assert n_types >= 2, "文件类型表未渲染"

    # 目录树下钻 / 面包屑 / 上一级（同步注入缓存，不启动后台任务）
    child = os.path.join(SANDBOX, "BigDir")
    parent = os.path.dirname(child)
    snap.by_path[child.lower()] = disk.scan_children(child, 5).children
    snap.by_path[parent.lower()] = list(snap.root_node.children)
    app.disk_cwd = child
    app._switch_tab("disk")
    assert len(app.space_trees["disk"].get_children()) == 1, "子目录内容未渲染"
    crumbs = len(app.space_widgets["disk"]["crumb"]._parts)
    print("DRILL DOWN:", app.disk_cwd, "| rows 1 | crumbs", crumbs)
    assert crumbs >= 2, "下钻后面包屑未更新"
    space.go_up(app)
    assert app.disk_cwd == parent, "上一级路径不正确"
    assert len(app.space_trees["disk"].get_children()) == 2, "上一级内容未渲染"
    print("GO UP OK:", app.disk_cwd)

    # 分区切换（关闭自动扫描，只验证状态与重渲染）
    space.set_drive(app, "E:")
    assert app.disk_active == "E:" and app.disk_cwd == "E:\\", "分区切换失败"
    app._switch_tab("overview")
    assert len(app.space_widgets["overview"]["drives"]._drives) == len(app.drives)
    print("DRIVE SWITCH OK:", app.disk_active)

    # 清单导出：重定向到隔离目录，不写用户桌面
    app.disk_active, app.disk_cwd = "C:", "C:\\"
    app._switch_tab("disk")
    saved = core.BACKUP_DIR
    core.BACKUP_DIR = SANDBOX
    try:
        space.export_list(app)
        csvs = [f for f in os.listdir(SANDBOX) if f.endswith(".csv")]
        assert csvs, "清单导出未生成 CSV"
        with open(os.path.join(SANDBOX, csvs[0]), encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
        assert len(lines) >= 2, "清单 CSV 无数据行"
        print("EXPORT OK:", csvs[0], len(lines) - 1, "行")
    finally:
        core.BACKUP_DIR = saved

    app._switch_tab("sw")
    assert theme.packed(app.action_groups["clean"]), "清理按钮组未恢复"
    assert not theme.packed(app.action_groups["space"]), "空间按钮组未隐藏"
    assert app.metrics["sw_count"]._label == "已安装软件", "KPI 未恢复"
    print("UI SMOKE OK")
    app.destroy()
    shutil.rmtree(SANDBOX, ignore_errors=True)


def wait():
    state["n"] += 1
    ready = (not app._busy and app.software
             and len(app.trees["sw"].get_children()) > 0)
    if ready or state["n"] > 120:
        finish()
    else:
        app.after(500, wait)


app.after(800, wait)
app.mainloop()
