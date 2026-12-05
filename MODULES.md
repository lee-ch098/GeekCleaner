# 模块说明 / Module Reference

本文件逐一说明 GeekCleaner 的**界面板块、源码模块与开发脚本**，中文与英文一一对应。
This file documents every **UI page, source module and development script**. Each Chinese entry has a matching English entry.

界面用语以英文版为准，取自 [`i18n.py`](i18n.py) 的导航翻译；文中英文模块名与软件内显示一致。
UI terminology follows the English build and comes from the navigation strings in [`i18n.py`](i18n.py), so the names below match what the app actually displays.

> **只读边界 / Read-only boundary**
> 「空间分析」的 4 个板块不写盘、不删文件，也不读取文件内容；所有卸载与清理只发生在「卸载与清理」组，且必须勾选 + 二次确认。
> The four Space Analysis pages never write, never delete and never open file contents. All uninstall and cleanup actions live in the Uninstall & Cleanup group and require explicit selection plus a second confirmation.

---

## 一、界面板块 / UI Pages

共 8 个板块，分两组 / 8 pages in two groups.

### 1.1 卸载与清理 / Uninstall & Cleanup　（可写 / Writable）

| 板块 / Page | 说明 / Description |
|---|---|
| **已安装软件**<br>*Installed Software* | 读取 HKLM/HKCU × 32/64 位共 4 个注册表视图与 Store/UWP 应用；同名合并去重；**默认隐藏系统组件 / 驱动 / 系统运行库**；支持多选批量卸载，自动识别 MSI 静默参数、NSIS `/S`、InnoSetup `/VERYSILENT`。<br>*Reads 4 registry views (HKLM/HKCU × 32/64-bit) plus Store/UWP apps; merges duplicate names; hides system components, drivers and runtimes by default; supports batch uninstall with automatic detection of MSI silent switches, NSIS `/S` and InnoSetup `/VERYSILENT`.* |
| **卸载残留**<br>*Uninstall Leftovers* | 识别失效卸载项、残留安装目录与遗留注册表键；卸载历史持久化保存，重启后仍可定向扫描。<br>*Detects broken uninstall entries, leftover install folders and orphaned registry keys; uninstall history is persisted so targeted scans still work after a reboot.* |
| **空间垃圾**<br>*Junk Files* | 临时文件、浏览器缓存、缩略图、崩溃转储、更新下载、回收站等多类垃圾，默认勾选可一键清理。<br>*Temp files, browser caches, thumbnails, crash dumps, update downloads, Recycle Bin and more; pre-selected for one-click cleanup.* |
| **操作日志**<br>*Activity Log* | 记录扫描 / 卸载 / 清理全过程，按级别着色并带行级图标；仅保存在本次会话，不上传。<br>*Records every scan, uninstall and cleanup; colour-coded by severity with per-row icons. Kept in the current session only, never uploaded.* |

### 1.2 空间分析 / Space Analysis　（只读 / Read-only）

| 板块 / Page | 说明 / Description |
|---|---|
| **空间总览**<br>*Space Overview* | 所有分区的容量与使用率、4 张空间 KPI、按文件类别的空间构成、占用最高的 Top 10 目录；点击分区卡或目录可下钻。<br>*Capacity and usage for every partition, 4 space KPIs, a category breakdown and the top 10 largest directories; click a drive card or a directory to drill down.* |
| **分区文件**<br>*Partition Files* | 按分区逐级下钻，**查看所有文件与文件夹**；面包屑导航、相对占比条、项目数、修改时间，右键可复制路径或打开所在目录。<br>*Drill down through a partition to **browse all files and folders**, with breadcrumbs, relative-size bars, item counts and modification times; right-click to copy a path or reveal its folder.* |
| **大文件榜**<br>*Largest Files* | 全分区最大的 200 个文件，按大小降序；可按类别、阈值（≥100 MB / ≥500 MB / ≥1 GB）筛选，双击定位。<br>*The 200 largest files on the partition, sorted by size; filter by category or threshold (≥100 MB / ≥500 MB / ≥1 GB) and double-click to locate.* |
| **文件类型**<br>*File Types* | 按扩展名聚合文件数、总大小、平均大小与空间占比；点击类别条形榜联动大文件榜。<br>*Aggregates extensions by file count, total size, average size and share of space; clicking a category bar filters the Largest Files page.* |

---

## 二、源码模块 / Source Modules

运行期只依赖 Python 标准库；模块之间按「内核 → UI → 入口」分层 / Runtime depends on the standard library only; layers are kernel → UI → entry point.

| 文件 / File | 职责 / Responsibility |
|---|---|
| `core.py` | 软件扫描、残留检测、卸载与安全清理，业务内核。<br>*App scanning, leftover detection, uninstall and safe cleanup — the business core.* |
| `disk.py` | 只读磁盘分析内核：分区枚举、目录树递归统计、大文件与类型聚合；跳过符号链接，带超时 / 节点数 / 深度上限与取消。<br>*Read-only disk analysis kernel: partition enumeration, recursive directory statistics, largest files and extension aggregation; skips symlinks and enforces time / node / depth limits with cancellation.* |
| `space.py` | 空间分析 4 页 UI 与自绘图表组件（分区容量条、双列条形榜、面包屑）。<br>*UI for the 4 Space Analysis pages plus custom-drawn widgets (drive bars, two-column bar lists, breadcrumbs).* |
| `theme.py` | 设计系统：色彩 token、字体、圆角按钮 / 卡片 / 胶囊、KPI 与导航组件。<br>*Design system: colour tokens, fonts, rounded buttons / cards / chips, KPI and navigation widgets.* |
| `icons.py` | 60 枚行级专属图标，用标准库手写 RGBA PNG 经 base64 注入 `PhotoImage`，无外部素材。<br>*60 per-row icons, hand-built as RGBA PNGs injected into `PhotoImage` via base64 — no external assets.* |
| `ui.py` | 主窗口、8 页导航、表格 / 筛选 / 排序、上下文按钮组与操作日志。<br>*Main window, 8-page navigation, tables / filters / sorting, contextual action bars and the activity log.* |
| `main.py` | 程序入口：UAC 提权、命令行自检（`--selftest` / `--ui-smoke`）、GUI 启动与异常落盘。<br>*Entry point: UAC elevation, CLI self-tests (`--selftest` / `--ui-smoke`), GUI launch and crash reporting.* |
| `i18n.py` | 显示层翻译字典与 `tr()`；在 tkinter 文本出口挂钩子。中文版 `LANG="zh"` 恒等返回，英文版 `LANG="en"`。<br>*Display-layer translation dictionary and `tr()` with tkinter text-output hooks. `LANG="zh"` is a no-op; the English build uses `LANG="en"`.* |
| `localize.py` | 生成 `_build_en/` 英文源码树：逐字复制源码，仅把 `LANG` 改成 `"en"`，再用同一条打包命令构建。<br>*Builds the `_build_en/` English source tree: copies sources verbatim, flips only `LANG` to `"en"`, then reuses the same build command.* |
| `verify.py` | 29 项安全回归：只操作自建临时目录与测试注册表键，不触碰既有数据。<br>*29 safety regression checks that only touch self-created temp directories and test registry keys.* |
| `i18n_probe.py` | 验证翻译钩子覆盖 9 类 tkinter 文本出口。<br>*Verifies the translation hooks cover all 9 tkinter text-output surfaces.* |
| `ui_smoke.py` | GUI 交互冒烟：8 页切换、筛选、排序、目录下钻、分区切换、CSV 导出。<br>*GUI interaction smoke test: 8-page switching, filters, sorting, directory drill-down, drive switching and CSV export.* |
| `ui_shot.py` | 生成 8 页真实窗口截图，用于视觉验收（开发期需要 Pillow）。<br>*Generates 8 real window screenshots for visual review (needs Pillow during development).* |
| `icon_sheet.py` | 生成图标总览图，便于核对 60 枚图标。<br>*Generates the icon sheet used to review all 60 icons.* |
| `make_icon.py` | 用标准库生成 `GeekCleaner.ico` 应用图标。<br>*Generates the `GeekCleaner.ico` application icon using the standard library.* |

---

## 三、自检与测试 / Self-checks & Tests

| 命令 / Command | 用途 / Purpose |
|---|---|
| `py -3 verify.py` | 安全回归测试（29 项）。<br>*Safety regression suite (29 checks).* |
| `py -3 main.py --selftest` | 无界面核心自检，报告写到桌面 `GeekCleaner自检.txt`。<br>*Headless core self-test; writes `GeekCleaner自检.txt` on the Desktop.* |
| `py -3 main.py --ui-smoke` | 界面构建自检，验证主题 / 图标 / Tcl-Tk 资源。<br>*GUI build self-test covering theme, icons and Tcl-Tk resources.* |
| `py -3 icons.py` | 校验 60 枚行图标的生成与解码。<br>*Validates generation and decoding of all 60 row icons.* |
| `py -3 ui_smoke.py` | GUI 交互冒烟：8 页切换、筛选、排序、下钻、导出。<br>*GUI interaction smoke test: page switching, filters, sorting, drill-down and export.* |
| `py -3 ui_shot.py` | 生成 8 页真实窗口截图。<br>*Generates screenshots of all 8 pages.* |
| `py -3 i18n.py` | 检查英文翻译字典覆盖率，缺口数应为 0。<br>*Checks English dictionary coverage; the gap count must be 0.* |
| `py -3 i18n_probe.py` | 验证 tkinter 文本出口的翻译钩子。<br>*Verifies the tkinter text-output translation hooks.* |
| `py -3 localize.py` | 生成 `_build_en/`，可在其中复跑上述全部测试。<br>*Generates `_build_en/`, where the full test suite can be re-run.* |

---

## 四、构建、发布与文档 / Build, Publish & Docs

| 文件 / File | 用途 / Purpose |
|---|---|
| `build.bat` | 本地一键构建中文版与英文版两个 exe，并把中文版复制到桌面。<br>*One-click local build of both executables; also copies the Chinese build to the Desktop.* |
| `publish.ps1` | 一键发布到 GitHub：建仓 / 连接、提交、推送 `main`、打 tag；凭证从本地文件读取。<br>*One-click GitHub publishing: create/attach repo, commit, push `main`, create a tag; credentials are read from a local file.* |
| `publish.config.example.json` | 发布配置模板（用户名 / 仓库名 / 可见性 / tag / 凭证文件名）。<br>*Publishing config template (user, repo name, visibility, tag, credential file).* |
| `requirements-build.txt` | 构建期唯一依赖：PyInstaller；运行期零依赖。<br>*The only build-time dependency: PyInstaller. No runtime dependencies.* |
| `.github/workflows/build.yml` | Windows CI：回归 → 双语打包 → 生成 SHA256 → 由 tag 触发自动发布 Release。<br>*Windows CI: regression → bilingual builds → SHA256 → automatic Release on tag push.* |
| `.gitignore` | 排除构建产物、本机截图、自检报告与所有凭证文件。<br>*Excludes build output, local screenshots, self-test reports and every credential file.* |
| `README.md` | 项目首页：功能、安全机制、快速开始、双语版本说明。<br>*Project home: features, safety model, quick start and bilingual build notes.* |
| `MODULES.md` | 本文件：所有模块的双语逐项说明。<br>*This file: bilingual per-module reference.* |
| `SECURITY.md` | 安全策略、能力边界、供应链与杀软误报说明。<br>*Security policy, capability boundaries, supply chain and antivirus false-positive notes.* |
| `LICENSE` | MIT 许可证。<br>*MIT license.* |

---

## 五、目录与配置 / Directories & Config

| 路径 / Path | 用途 / Purpose |
|---|---|
| `dist/` | 构建产出的两个 exe 与 SHA256（不入库）。<br>*Built executables and checksums (not committed).* |
| `_build_en/` | `localize.py` 生成的英文源码树（不入库）。<br>*English source tree generated by `localize.py` (not committed).* |
| `GeekCleaner备份/` | 删除注册表项前导出的 UTF-16 `.reg` 备份，位于桌面。<br>*UTF-16 `.reg` backups exported before registry deletion, stored on the Desktop.* |
| `github_token.txt` / `publish.config.json` | 本地凭证与发布配置，被 `.gitignore` 排除，发布后应立即 revoke 并删除 token。<br>*Local credential and publish config, excluded by `.gitignore`; revoke the token and delete the file right after publishing.* |

---

返回 [README.md](README.md) ｜ Back to [README.md](README.md)
