# -*- coding: utf-8 -*-
"""显示层国际化：中文为源语言，英文版只在 UI 文本出口做翻译。

设计约束（重要）：
- **绝不改动功能性中文字符串**。驱动/系统软件识别、软件品牌图标、垃圾类别匹配
  都依赖中文关键词去匹配注册表里的软件名；它们保留中文，英文版功能完全一致。
- 翻译只作用于「渲染到界面的字符串」：tkinter 控件的 text / values / messagebox /
  日志 Text.insert / 窗口标题 / 报告文本，比较逻辑拿到的仍是原始中文值。
- 中文版 LANG="zh"，tr() 恒等返回，行为与未加 i18n 时完全一致。
- 英文版由 localize.py 生成：仅把本文件的 LANG 改为 "en"，其余源码逐字复制。
"""
from __future__ import annotations

import re

LANG = "zh"  # localize.py 会在英文构建目录里把这一行改为 LANG = "en"

_ZH_RE = re.compile(r"[\u4e00-\u9fff]")

# 中文 -> 英文。按 key 长度降序做子串替换：长句优先、短语兜底。
# 刻意不收录 "驱动" / "驱动程序" / "运行库" / "系统软件" 等单词：
# 它们是真实软件名的一部分，翻译会破坏表格里的软件名称显示。
EN: dict[str, str] = {
    # ---- 导航 / 页面 ----
    "卸载与清理": "Uninstall & Cleanup",
    "空间分析": "Space Analysis",
    "已安装软件": "Installed Software",
    "卸载残留": "Uninstall Leftovers",
    "空间垃圾": "Junk Files",
    "操作日志": "Activity Log",
    "空间总览": "Space Overview",
    "分区文件": "Partition Files",
    "大文件榜": "Largest Files",
    "文件类型": "File Types",
    "来自注册表卸载项与 Store 应用，勾选后可批量卸载":
        "From registry uninstall entries and Store apps; select items to batch uninstall",
    "失效卸载项、残留目录与遗留注册表键，默认不勾选需人工确认":
        "Stale uninstall entries, leftover folders and registry keys; not selected by default",
    "临时文件、缓存与错误报告，默认勾选可一键清理":
        "Temp files, caches and error reports; selected by default for one-click cleanup",
    "扫描、卸载与清理的完整执行记录": "Full execution log of scans, uninstalls and cleanups",
    "所有分区容量、文件类型分布与占用最高的目录，全程只读":
        "Capacity of every drive, file type breakdown and largest folders — read-only",
    "按分区逐级下钻，查看所有文件与文件夹的实际占用":
        "Drill down per drive to inspect every file and folder",
    "全分区最大的 200 个文件，可按大小 / 类别 / 阈值筛选":
        "Top 200 largest files, filterable by size / category / threshold",
    "按扩展名聚合数量与占用，点击类别联动大文件页":
        "Aggregated by extension; click a category to filter largest files",

    # ---- 按钮 ----
    "刷新扫描": "Rescan",
    "批量卸载": "Uninstall Selected",
    "深度大小": "Measure Sizes",
    "清空选择": "Clear Selection",
    "导出报告": "Export Report",
    "一键清理": "Clean Now",
    "扫描当前分区": "Scan This Drive",
    "返回上一级": "Go Up",
    "打开目录": "Open Folder",
    "导出清单": "Export List",
    "重新扫描": "Rescan",
    "打开所在目录": "Open Location",
    "扫描此分区": "Scan This Drive",
    "清空搜索": "Clear Search",
    "仅卸载此软件": "Uninstall This Only",
    "进入此文件夹": "Enter This Folder",
    "复制路径": "Copy Path",
    "勾选 / 取消勾选": "Toggle Selection",
    "全选": "Select All",
    "上一级": "Up",

    # ---- 选项条 ----
    "显示系统组件 / 驱动 / 运行库": "Show system / driver / runtime components",
    "包含 Store 应用": "Include Store apps",
    "深度残留扫描（含无主目录）": "Deep leftover scan (incl. orphan folders)",
    "静默卸载优先": "Prefer silent uninstall",
    "彻底删除（跳过回收站，不可恢复）": "Permanent delete (skip Recycle Bin, unrecoverable)",
    "不修改 / 不删除任何文件": "No files are modified or deleted",
    "上限 50 秒 / 150 万节点（超出会标注「部分统计」）":
        "Limits: 50 s / 1.5M nodes (marked as partial when exceeded)",

    # ---- 表格列 ----
    "路径 / 注册表项": "Path / Registry Key",
    "安装位置": "Install Path",
    "安装日期": "Install Date",
    "发布者": "Publisher",
    "置信度": "Confidence",
    "占最大项": "vs Largest",
    "项目数": "Items",
    "修改时间": "Modified",
    "完整路径": "Full Path",
    "所在目录": "Folder",
    "文件名": "File Name",
    "扩展名": "Extension",
    "空间占比": "Space Share",
    "可释放": "Reclaimable",
    "平均大小": "Avg Size",
    "总大小": "Total Size",
    "文件数": "Files",
    "版本": "Version",
    "名称": "Name",
    "类型": "Type",
    "占用": "Size",
    "大小": "Size",
    "类别": "Category",
    "路径": "Path",
    "说明": "Notes",
    "文件夹": "Folder",
    "文件": "File",

    # ---- KPI / 指标 ----
    "可释放空间": "Reclaimable",
    "本次已释放": "Freed This Run",
    "分区数量": "Drives",
    "合计容量": "Total Capacity",
    "已用空间": "Used",
    "可用空间": "Free",

    # ---- 筛选 Chip ----
    "Store 系统组件": "Store System Components",
    "Store 应用": "Store Apps",
    "系统组件": "System Components",
    "失效卸载项": "Stale Uninstall Entries",
    "注册表残留": "Registry Leftovers",
    "文件残留": "File Leftovers",
    "无主目录": "Orphan Folders",
    "失效项": "Stale",
    "注册表": "Registry",
    "无主目录": "Orphans",
    "错误报告": "Error Reports",
    "回收站": "Recycle Bin",
    "压缩": "Archives",
    "代码": "Code",
    "数据库": "Database",
    "系统": "System",
    "文档": "Documents",
    "图片": "Images",
    "视频": "Videos",
    "音频": "Audio",
    "程序": "Programs",
    "其它": "Other",
    "全部": "All",
    "缓存": "Cache",
    "临时": "Temp",
    "报告": "Reports",
    "分区": "Drives",

    # ---- 卡片标题 ----
    "点击分区进入文件浏览": "Click a drive to browse its files",
    "按文件类别聚合": "Aggregated by file category",
    "占用最高的目录": "Largest Folders",
    "点击类别查看该类文件": "Click a category to view its files",
    "Top 10 · 点击可逐层下钻": "Top 10 · Click to drill down",
    "磁盘空间": "Disk Space",
    "空间构成": "Space Breakdown",
    "分区容量": "Drive Capacity",
    "类别占比": "Category Share",
    "本地运行": "Runs locally",

    # ---- 空 / 加载状态 ----
    "正在只读遍历文件与目录，请稍候": "Read-only traversal in progress, please wait",
    "正在扫描分区…": "Scanning drive…",
    "没有匹配的结果": "No matching results",
    "换个关键词，或清除筛选后再看": "Try another keyword or clear the filters",
    "此目录还没有内容": "This folder is empty",
    "进入分区后双击文件夹可逐层查看所有文件":
        "Open a drive, then double-click folders to browse all files",
    "尚未生成大文件榜": "Largest-file list not generated yet",
    "扫描分区后即可按大小查看占用最高的文件":
        "Scan a drive to see the files using the most space",
    "尚未统计文件类型": "File types not analyzed yet",
    "扫描分区后即可按扩展名查看空间分布":
        "Scan a drive to see space distribution by extension",
    "暂未扫描 · 点击「扫描当前分区」生成":
        "Not scanned yet · click Scan This Drive to generate",
    "未检测到可用分区": "No usable drives detected",
    "尚未扫描文件地图 · 点击「扫描当前分区」开始只读分析":
        "File map not scanned · click Scan This Drive for read-only analysis",

    # ---- 状态栏 / 摘要栏 / 筛选信息 ----
    "勾选软件后点「批量卸载」 · 卸载记录会自动用于下次残留扫描":
        "Select apps then click Uninstall Selected · history feeds the next leftover scan",
    "默认隐藏": "Hidden by default",
    "项系统/驱动": " system/driver items",
    "（选项栏可开启显示）": " (enable in the options bar)",
    "注册表项删除前自动导出 .reg 备份 · 低置信项默认不勾选":
        "Registry keys are backed up to .reg before deletion · low-confidence items unselected",
    "系统垃圾只清空目录内容 · 文件残留默认送回收站，可恢复":
        "Junk folders are emptied (not deleted) · leftovers go to Recycle Bin",
    "日志仅保存在本次会话 · 不上传任何数据": "Logs stay in this session · nothing is uploaded",
    "只读分析，不会修改任何文件": "Read-only analysis, no files modified",
    "正在只读扫描文件地图…": "Scanning file map (read-only)…",
    "只读浏览，不会修改任何文件": "Read-only browsing, no files modified",
    "只读分析 · 不修改": "Read-only · no changes",
    "正在处理…": "Working…",
    "待卸载": "to uninstall",
    "垃圾类别": "junk categories",
    "当前页已选": "Selected on this page",
    "项待卸载": "queued for uninstall",
    "已选": "Selected",
    "项 · 预计": "items · est.",
    "显示": "Showing",
    "项": "items",
    "行": "rows",
    "搜索「": "search: ",
    "已扫描": "scanned",
    "未扫描": "not scanned",
    "部分统计": "partial",
    "共": "total",
    "个分区 · 点击分区卡下钻": "drives · click a card to drill down",
    "当前目录": "Current folder",
    "大文件": "Largest files",
    "项 · 双击定位": "items · double-click to locate",
    "扩展名": "extensions",
    "类 · 点击类别联动大文件页": "types · click a category to filter largest files",
    "按大小降序": "Sorted by size (desc)",
    "全分区最大的 200 个文件": "Top 200 files on this drive",
    "当前筛选：": "Filter: ",
    "双击定位到所在目录": "double-click to open its folder",

    # ---- 弹窗 ----
    "确认批量卸载": "Confirm Batch Uninstall",
    "确认退出": "Confirm Exit",
    "卸载流程结束": "Uninstall Finished",
    "已跳过系统软件": "System Items Skipped",
    "清理完成": "Cleanup Complete",
    "关于 GeekCleaner": "About GeekCleaner",
    "将依次卸载": "The following will be uninstalled in order:",
    "卸载程序可能弹窗，请在完成后回到本窗口查看结果。":
        "Uninstallers may show their own dialogs. Return here for the results.",
    "确认继续？": "Continue?",
    "仍有任务在执行，确定退出？": "A task is still running. Exit anyway?",
    "请先在「已安装软件」页勾选要卸载的软件。":
        "Select apps on the Installed Software page first.",
    "卸载命令已全部执行完毕。": "All uninstall commands have been executed.",
    "正在重新扫描，卸载残留会出现在「卸载残留」页，勾选后可一键清理。":
        "Rescanning now; leftovers appear on the Uninstall Leftovers page.",
    "这些项目默认隐藏且不参与卸载；如需管理，请先勾选":
        "These items are hidden by default and excluded from uninstall. Enable",
    "「显示系统组件 / 驱动 / 运行库」。": "Show system / driver / runtime components to manage them.",
    "项为系统/框架组件，将被跳过不卸载。":
        "items are system/framework components and will be skipped.",
    "报告已保存到：": "Report saved to:",
    "是否打开？": "Open it?",

    # ---- 日志 / 动态文本常用片段 ----
    "开始扫描：注册表卸载项 ...": "Scanning registry uninstall entries ...",
    "开始扫描": "Starting scan",
    "扫描完成：": "Scan complete: ",
    "个软件（显示": " apps (showing ",
    "默认隐藏": "hidden by default",
    "项系统组件/驱动/运行库） /": " system/driver/runtime items) /",
    "项残留 / 默认可清理": " leftovers / default reclaimable",
    "检测已卸载软件的残留 ...": "Detecting leftovers of uninstalled software ...",
    "统计可清理的系统垃圾 ...": "Measuring reclaimable junk files ...",
    "已加载": "Loaded",
    "条卸载历史，用于定向扫描残留": " uninstall history entries for targeted leftover scan",
    "深度扫描安装目录实际占用 ...": "Measuring actual install folder sizes ...",
    "深度大小扫描完成，占用列已更新为实际目录大小":
        "Size column updated with actual folder sizes",
    "--- 卸载进度": "--- Uninstall progress",
    "批量卸载结束：执行": "Batch uninstall finished: ",
    "完成": "Done",
    "未完成": "Incomplete",
    "开始": "Started",
    "的文件地图（只读，不会修改任何文件）": " file map (read-only, no files modified)",
    "扫描完成：": "Scan complete: ",
    "个节点": " nodes",
    "个文件 /": " files /",
    "（部分统计）": " (partial)",
    "扫描提前结束：": "Scan stopped early: ",
    "（结果为部分统计）": " (partial result)",
    "已遍历": "Traversed",
    "个文件/目录，累计": " files/folders, totaling ",
    "已列出": "Listed",
    "个直接子项 /": " direct children / ",
    "切换到分区": "Switched to drive",
    "文件地图就绪：": " file map ready: ",
    "个文件 /": " files / ",
    "已复制：": "Copied: ",
    "路径不存在或为注册表项：": "Path missing or is a registry key: ",
    "打开失败：": "Open failed: ",
    "已跳过": "Skipped",
    "项系统组件 / 驱动 / 系统运行库。": " system / driver / runtime items.",
    "扫描未返回结果": "Scan returned no result",
    "已有磁盘任务在执行，请稍候": "A disk task is already running, please wait",
    "（只读，不修改任何文件）": " (read-only, no files modified)",
    "当前页没有可导出的清单": "Nothing to export on this page",
    "清单导出未生成": "Export produced no CSV",
    "文件清单已导出：": "File list exported: ",
    "清单导出失败：": "Export failed: ",
    "清理完成：立即释放": "Cleanup complete: freed ",
    "释放": "freed",
    "成功": "ok",
    "跳过": "skipped",
    "失败": "failed",
    "请稍候": "please wait",
    "只读": "read-only",
    "不修改任何文件": "no files modified",

    # ---- 菜单 / 标题栏 / 关于 / 空状态补充 ----
    "GeekCleaner — 软件卸载与残留清理": "GeekCleaner — Uninstall, Cleanup & Space Recovery",
    "GeekCleaner - 软件卸载与残留清理": "GeekCleaner - Uninstall, Cleanup & Space Recovery",
    "软件卸载 · 残留清理 · 空间回收": "Uninstall · Cleanup · Space Recovery",
    "没有可清理的垃圾": "No junk to clean",
    "临时目录与缓存均为空，稍后再来看看": "Temp folders and caches are empty; check back later",
    "尚未扫描到软件": "No software scanned yet",
    "点击「刷新扫描」读取注册表卸载项与 Store 应用":
        "Click Rescan to read registry uninstall entries and Store apps",
    "没有发现卸载残留": "No uninstall leftovers found",
    "系统很干净，可勾选「深度残留扫描」再检查一次":
        "System is clean; enable Deep leftover scan to check again",
    "打开备份目录": "Open Backup Folder",
    "导出扫描报告": "Export Scan Report",
    "清空当前页选择": "Clear Page Selection",
    "全选当前页": "Select All on Page",
    "深度大小扫描": "Measure Folder Sizes",
    "深度残留扫描": "Deep Leftover Scan",
    "管理员模式": "Administrator",
    "磁盘信息不可用": "Disk info unavailable",
    "0 软件": "0 apps",
    "0 残留": "0 leftovers",
    " · 点击下钻": " · click to drill down",
    "正在扫描…": "Scanning…",
    "软件示例：": "Sample apps:",
    "垃圾 Top5：": "Top 5 junk categories:",
    "GeekCleaner 界面自检": "GeekCleaner UI Self-Test",
    "通过": "Passed",
    "异常": "Exception",
    "已隐藏": "Hidden",
    "扫描": "Scan",
    "关于": "About",
    "操作": "Actions",
    "帮助": "Help",
    "退出": "Exit",
    "筛选": "Filter",
    "级别": "Level",
    "信息": "Info",
    "警告": "Warning",
    "错误": "Error",
    "拒绝": "Rejected",
    "不存在": "Missing",
    "注意": "Note",
    "保护": "Protected",
    "需人工": "Manual",
    "进度": "Progress",
    "提示": "Hint",
    "成功": "Success",
    "高": "High",
    "中": "Medium",
    "低": "Low",

    # ---- 关于 / 清理确认弹窗（相邻字符串会拼成整段，按短语覆盖）----
    "扫描来源：": "Scan sources:",
    "安全策略：": "Safety policy:",
    "位视图的": "-bit views of",
    "注册表项、": "registry entries, ",
    "孤立安装目录": "orphaned install folders",
    "遗留注册表键": "leftover registry keys",
    "系统临时/缓存垃圾": "system temp / cache junk",
    "卸载历史保存在": "Uninstall history is stored in",
    "重启后仍可定向扫描其残留": "and survives restarts for targeted leftover scans",
    "所有删除都需要先勾选并二次确认": "every deletion requires selection and confirmation",
    "注册表项删除前导出 .reg 备份到桌面":
        "registry keys are exported to .reg on the Desktop before deletion",
    "文件残留默认送回收站": "file leftovers go to the Recycle Bin by default",
    "系统垃圾目录只清空内容、保留目录": "junk folders are emptied, not deleted",
    "系统关键目录白名单保护": "critical system folders are whitelist-protected",
    "被占用文件自动跳过": "locked files are skipped",
    "每次清理生成报告": "each cleanup writes a report",
    "记录释放空间与备份路径": "recording freed space and backup paths",
    "低置信度项目默认不勾选": "low-confidence items are unselected by default",
    "请人工核对后再处理": "review manually before acting",
    "共选中": "Selected",
    "项（其中注册表项": " items (including ",
    "个）。": " registry keys).",
    "预计立即释放：": "Freed immediately: ",
    "移入回收站（需清空后才释放）：": "Moved to Recycle Bin (freed after emptying): ",
    "注册表项删除前自动导出 .reg 备份到桌面":
        "registry keys are exported to .reg on the Desktop before deletion",
    "系统关键目录命中白名单将被拒绝删除":
        "critical system folders are blocked by the whitelist",
    "被程序占用的文件会自动跳过": "files in use are skipped automatically",
    "文件残留默认移入回收站，可恢复": "file leftovers go to the Recycle Bin and can be restored",

    # ---- 数据值/类别名：完整词优先，避免 "用户TempFile" 这类拼接式翻译 ----
    "用户临时": "User Temp Files",
    "系统临时": "System Temp Files",
    "更新下载": "Update Downloads",
    "预读取": "Prefetch",
    "edge 浏览器": "Edge Browser",
    "edge 代码": "Edge Code Cache",
    "chrome 浏览器": "Chrome Browser",
    "chrome 代码": "Chrome Code Cache",
    "缩略图": "Thumbnails",
    "崩溃转储": "Crash Dumps",
    "传递优化": "Delivery Optimization",
    "失效卸载项": "Stale Uninstall Entries",
    "注册表残留": "Registry Leftovers",
    "文件残留": "File Leftovers",
    "无主目录": "Orphan Folders",
    "注册表项": "Registry Key",
    "系统运行库": "System Runtime",
    "系统组件": "System Components",
    "默认隐藏": "Hidden by default",

    # ---- 自检报告字段 ----
    "GeekCleaner 自检报告": "GeekCleaner Self-Test Report",
    "GeekCleaner 界面自检": "GeekCleaner UI Self-Test",
    "时间：": "Time: ",
    "已打包：": "Packaged: ",
    "解释器：": "Interpreter: ",
    "桌面：": "Desktop: ",
    "管理员权限：": "Administrator rights: ",
    "磁盘分区：": "Disk drives: ",
    "已安装软件：": "Installed software: ",
    "默认隐藏系统组件/驱动/运行库：": "Hidden system/driver/runtime items: ",
    "失效卸载项：": "Stale uninstall entries: ",
    "卸载历史记录：": "Uninstall history: ",
    "残留注册表项：": "Registry leftovers: ",
    "残留目录：": "Leftover folders: ",
    "垃圾类别：": "Junk categories: ",
    "扫描耗时：": "Scan time: ",
    "界面显示": "shown",
    "结论：核心扫描通过（本次为只读自检，未删除任何内容）。":
        "Conclusion: core scan passed (read-only self-test; nothing deleted).",
    "结论：GUI 构建通过（设计系统 / 行图标 / Tcl-Tk 资源均已正确打包）":
        "Conclusion: GUI build passed (design system / row icons / Tcl-Tk resources packaged correctly)",
    "结论：GUI 构建失败": "Conclusion: GUI build FAILED",
    "设计系统主色：": "Design primary color: ",
    "窗口尺寸：": "Window size: ",
    "数据表：": "Data tables: ",
    "空间表格": "space tables",
    "按钮：": "Buttons: ",
    "导航：": "Navigation: ",
    "页面：": "Pages: ",
    "行图标：": "Row icons: ",
    "解码失败": "decode failures",
    "表格行绑定": "row icon binding",
    "视觉组件：": "UI components: ",
    "空状态": "Empty states",
    "摘要栏": "Summary bar",
    "空间板块：": "Space modules: ",
    "内核自检": "kernel self-test",
    "默认隐藏：": "Hidden by default: ",
    "当前页：": "Current page: ",
    "项 · 界面显示": " items · shown",
    "个分区": " drives",
    "枚 /": " icons /",

    # ---- 短化与补词（后定义覆盖前值；英文普遍比中文长，需压缩）----
    "批量卸载": "Uninstall",
    "深度大小": "Measure",
    "清空选择": "Clear",
    "导出报告": "Export",
    "一键清理": "Clean",
    "全选": "All",
    "扫描当前分区": "Scan Drive",
    "返回上一级": "Up",
    "打开目录": "Open",
    "导出清单": "Export",
    "安装位置": "Path",
    "安装日期": "Date",
    "可释放": "Free",
    "总大小": "Total",
    "平均大小": "Average",
    "空间占比": "Share",
    "路径 / 注册表项": "Path / Key",
    "当前页已选": "Selected",
    "垃圾类别": "junk",
    "项待卸载": " queued",
    "（选项栏可开启显示）": " (options)",
    "项系统/驱动": " sys/driver items",
    "勾选软件后点「批量卸载」 · 卸载记录会自动用于下次残留扫描":
        "Select apps, then Uninstall · history powers the next leftover scan",
    "日志仅保存在本次会话 · 不上传任何数据": "Logs stay local · no upload",
    "只读分析  ·  不修改 / 不删除任何文件  ·  范围：当前分区  ·  上限 50 秒 / 150 万节点（超出会标注「部分统计」）":
        "Read-only analysis · no files modified or deleted · scope: current drive · limits 50 s / 1.5M nodes",
    "✓ 注册表删除前自动备份\n✓ 文件残留默认进回收站":
        "✓ Registry keys backed up before deletion\n✓ File leftovers go to Recycle Bin",
    "数据不出本机": "data stays local",
    "范围：当前分区": "scope: current drive",
    "只读分析": "Read-only analysis",
    "已用": "Used",
    "可用": "Free",
    "剩余": "Free",
    "可清理": "Reclaimable",
    "本地磁盘": "Local Disk",
    "未知文件系统": "Unknown FS",
    " 文件 /": " files /",
    "个分区 · 点击分区卡下钻": " drives · click a card to drill down",

    # ---- 状态栏动态 Chip / 侧栏提示精修 ----
    "已安装软件": "Installed Apps",
    "✓ 注册表删除前自动备份\n✓ 文件残留默认进回收站":
        "✓ .reg backup before delete\n✓ Leftovers → Recycle Bin",
    "软件": "apps",
    "残留": "leftovers",
    "彻底删除（跳过回收站，不可恢复）": "Permanent delete (no Recycle Bin)",
}

_METRIC_SHORT = {
    "已安装软件": "Apps",
    "卸载残留": "Leftovers",
    "可释放空间": "Free",
    "本次已释放": "Freed",
    "分区数量": "Drives",
    "合计容量": "Capacity",
    "已用空间": "Used",
    "可用空间": "Free",
}

_SORTED: list[tuple[str, str]] = sorted(EN.items(), key=lambda p: -len(p[0]))


def tr(text):
    """显示层翻译：中文版恒等；英文版按长句优先做子串替换。"""
    if LANG != "en" or not isinstance(text, str) or not _ZH_RE.search(text):
        return text
    for zh, en in _SORTED:
        if zh in text:
            text = text.replace(zh, en)
    return text


def metric_label(text: str) -> str:
    """KPI 卡专用：英文模式用更短的词，避免长标签被 112px 卡片裁掉。"""
    if LANG == "en" and text in _METRIC_SHORT:
        return _METRIC_SHORT[text]
    return tr(text)


def install():
    """在 tkinter 的文本出口挂上翻译钩子；中文版直接返回，零副作用。"""
    if LANG != "en":
        return
    import tkinter as tk
    from tkinter import messagebox, ttk

    # 1) 绝大多数控件：构造 / configure / Canvas.create_text / Menu label 都走 _options
    _orig_options = tk.Misc._options

    def _options(self, cnf, kw=None):
        out = _orig_options(self, cnf, kw)
        if not out:
            return out
        items = list(out)
        for i in range(len(items) - 1):
            if items[i] == "-text" and isinstance(items[i + 1], str):
                items[i + 1] = tr(items[i + 1])
            elif items[i] == "-label" and isinstance(items[i + 1], str):
                items[i + 1] = tr(items[i + 1])
            elif items[i] == "-title" and isinstance(items[i + 1], str):
                items[i + 1] = tr(items[i + 1])
        return tuple(items) if isinstance(out, tuple) else items

    tk.Misc._options = _options

    # 2) 日志窗口：Text.insert
    _orig_insert = tk.Text.insert

    def _insert(self, index, chars, *args):
        if isinstance(chars, str):
            chars = tr(chars)
        return _orig_insert(self, index, chars, *args)

    tk.Text.insert = _insert

    # 3) 表格行值：Treeview.insert(values=...)
    _orig_tv_insert = ttk.Treeview.insert

    def _tv_insert(self, parent, index, iid=None, **kw):
        vals = kw.get("values")
        if vals:
            kw["values"] = tuple(tr(v) if isinstance(v, str) else v for v in vals)
        if "text" in kw and isinstance(kw["text"], str):
            kw["text"] = tr(kw["text"])
        return _orig_tv_insert(self, parent, index, iid, **kw)

    ttk.Treeview.insert = _tv_insert

    # 4) 表格表头（部分版本不经 _options）
    _orig_heading = ttk.Treeview.heading

    def _heading(self, column, option=None, **kw):
        if "text" in kw and isinstance(kw["text"], str):
            kw["text"] = tr(kw["text"])
        return _orig_heading(self, column, option, **kw)

    ttk.Treeview.heading = _heading

    # 5) 消息弹窗
    for _name in ("showinfo", "showwarning", "showerror",
                  "askyesno", "askokcancel", "askretrycancel", "askyesnocancel"):
        _orig_mb = getattr(messagebox, _name, None)
        if not _orig_mb:
            continue

        def _mb(*args, _fn=_orig_mb, **kw):
            args = tuple(tr(a) if isinstance(a, str) else a for a in args)
            kw = {k: tr(v) if isinstance(v, str) else v for k, v in kw.items()}
            return _fn(*args, **kw)

        setattr(messagebox, _name, _mb)

    # 6) 窗口标题
    _orig_title = tk.Wm.title

    def _title(self, string=None):
        return _orig_title(self, tr(string) if isinstance(string, str) else string)

    tk.Wm.title = _title


def coverage_report() -> list[str]:
    """自检用：返回界面源码里含中文但字典未覆盖的字符串（用于迭代补翻译）。"""
    import os
    import tokenize

    out = []
    root = os.path.dirname(os.path.abspath(__file__))
    for name in ("ui.py", "space.py", "theme.py", "main.py"):
        path = os.path.join(root, name)
        try:
            with open(path, encoding="utf-8-sig") as fh:
                for tok in tokenize.generate_tokens(fh.readline):
                    if tok.type != tokenize.STRING:
                        continue
                    # docstring 与本地文件名不做翻译，不计入缺口
                    if tok.string.startswith(('"""', "'''")):
                        continue
                    s = tok.string.strip("\"'")
                    if ".txt" in s or ".csv" in s:
                        continue
                    if _ZH_RE.search(s) and tr(s) == s:
                        out.append(f"{name}: {s[:70]}")
        except (OSError, tokenize.TokenError):
            continue
    return out


if __name__ == "__main__":
    LANG = "en"  # 覆盖率报告按英文模式计算
    print("LANG", LANG, "| entries", len(EN))
    print("SAMPLE:", tr("已安装软件"), "|", tr("刷新扫描"), "|",
          tr("显示 129 / 129 项 · 已隐藏 100 项系统/驱动"))
    gaps = coverage_report()
    print("UNCOVERED", len(gaps))
    for x in gaps[:25]:
        print("  ", x)
