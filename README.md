# GeekCleaner

Windows 软件卸载、残留清理与磁盘空间分析工具。**Python 3 标准库 + tkinter，运行期零第三方依赖**，可打包为单文件 exe。

[English quick start](#english-quick-start) · [模块双语说明 / Module Reference](MODULES.md) · [安全策略 / Security](SECURITY.md) · 许可证 / License：[MIT](LICENSE)

> **本工具会真实卸载软件、删除文件与注册表项，请逐项确认后执行。**「空间分析」四个板块为只读，不含任何删除入口。
> **This tool really uninstalls software and deletes files and registry keys — review every item first.** The four Space Analysis pages are read-only and expose no delete action.

---

## 功能 / Features

界面分两组共 8 个板块，**每个板块的中英逐项说明见 [MODULES.md](MODULES.md)**。
The UI has 8 pages in two groups; **[MODULES.md](MODULES.md) documents every page and source module in both languages**.

### 卸载与清理 / Uninstall & Cleanup　（可写 / Writable）

| 板块 / Page | 说明 / Description |
|---|---|
| **已安装软件**<br>*Installed Software* | HKLM/HKCU × 32/64 位共 4 个注册表视图 + Store/UWP 应用；同名合并去重；**默认隐藏系统组件 / 驱动 / 系统运行库**；多选批量卸载，自动识别 MSI 静默、NSIS `/S`、InnoSetup `/VERYSILENT`。<br>*Reads 4 registry views (HKLM/HKCU × 32/64-bit) plus Store/UWP apps; merges duplicate names; hides system components, drivers and runtimes by default; batch uninstall with automatic MSI silent, NSIS `/S` and InnoSetup `/VERYSILENT` detection.* |
| **卸载残留**<br>*Uninstall Leftovers* | 失效卸载项、残留安装目录、遗留注册表键；卸载历史持久化，重启后仍能定向扫描。<br>*Detects broken uninstall entries, leftover install folders and orphaned registry keys; persisted uninstall history keeps targeted scans working after a reboot.* |
| **空间垃圾**<br>*Junk Files* | 临时文件、浏览器缓存、缩略图、崩溃转储、更新下载、回收站等多类垃圾，默认勾选可一键清理。<br>*Temp files, browser caches, thumbnails, crash dumps, update downloads, Recycle Bin and more; pre-selected for one-click cleanup.* |
| **操作日志**<br>*Activity Log* | 扫描 / 卸载 / 清理全过程记录，按级别着色并带图标。<br>*Full record of scans, uninstalls and cleanups, colour-coded by severity with per-row icons.* |

### 空间分析 / Space Analysis　（只读 / Read-only）

| 板块 / Page | 说明 / Description |
|---|---|
| **空间总览**<br>*Space Overview* | 所有分区容量与使用率、4 张空间 KPI、文件类别分布、占用最高的 Top 10 目录。<br>*Capacity and usage for every partition, 4 space KPIs, a category breakdown and the top 10 largest directories.* |
| **分区文件**<br>*Partition Files* | 按分区逐级下钻，**查看所有文件与文件夹**，面包屑导航、占比条、右键复制/定位。<br>*Drill down through a partition to see all files and folders, with breadcrumbs, size bars and right-click copy / reveal actions.* |
| **大文件榜**<br>*Largest Files* | 全分区最大的 200 个文件，按大小 / 类别 / 阈值筛选。<br>*The 200 largest files on the partition, filterable by size, category and threshold.* |
| **文件类型**<br>*File Types* | 扩展名聚合（文件数、总大小、平均大小、空间占比），点击类别联动大文件榜。<br>*Aggregates extensions by file count, total size, average size and share of space; clicking a category filters the Largest Files page.* |

## 安全机制

| 机制 | 说明 |
|---|---|
| 只读分析 | 空间分析的 4 个板块不写盘、不删文件；只做 `os.scandir` 与元数据查询，从不打开文件内容 |
| 回收站 | 文件残留与垃圾目录默认送回收站，可恢复 |
| 注册表备份 | 删除注册表项前用 `winreg` 原生导出 UTF-16 `.reg` 备份到桌面 `GeekCleaner备份` |
| 路径保护 | 关键系统目录保护白名单与垃圾路径白名单分离，被占用文件自动跳过 |
| 系统组件保护 | SystemApps / 框架包禁止卸载并默认隐藏；低置信残留项默认不勾选 |
| 显式确认 | 所有写操作都需勾选 + 二次确认，每次清理生成报告 |
| 扫描上限 | 单次分区扫描 50 秒 / 150 万节点，可取消；超时明确标注「部分统计」 |
| 隐私 | 不联网、无遥测、不上传任何数据，全部结果留在本机 |

## 快速开始

### 方式 A：下载 Release（推荐）

每个版本附 **两个独立 exe**，功能完全一致、仅界面语言不同。**直接点击文件名即可下载**（约 11 MB）：

| 下载链接 | 语言 | 大小 |
|---|---|---|
| [GeekCleaner-zh-CN.exe](https://github.com/lee-ch098/GeekCleaner/releases/latest/download/GeekCleaner-zh-CN.exe) | 简体中文 | 11.1 MB |
| [GeekCleaner-en-US.exe](https://github.com/lee-ch098/GeekCleaner/releases/latest/download/GeekCleaner-en-US.exe) | English | 11.1 MB |

链接始终指向**最新版 Release**。也可以打开 [Releases 页面](https://github.com/lee-ch098/GeekCleaner/releases) → 展开 **Assets** 手动下载。

> **注意**：`*.sha256` 只有几十字节，是纯文本校验值，**不是程序**，请勿当成 exe 下载。
> 若浏览器拦截 exe，点「保留」；仍不行就到 Assets 列表里点同名文件。

下载后先核对对应的 `.sha256`，双击运行（自动请求管理员权限）。单文件、无需安装 Python。

### 方式 B：源码运行

默认中文界面；英文版由 `localize.py` 生成，详见[双语版本](#双语版本)。

```bat
git clone https://github.com/<your-github-user>/GeekCleaner.git
cd GeekCleaner
py -3 main.py --selftest
py -3 main.py
```

需要 Python 3.10+（推荐 3.12）且带 tkinter；仅 Windows。

### 方式 C：自行构建两个 exe

```bat
py -3 -m pip install -r requirements-build.txt
build.bat
```

`build.bat` 依次构建中文版、生成英文源码树、构建英文版，产物在 `dist\GeekCleaner-zh-CN.exe` 与 `dist\GeekCleaner-en-US.exe`，并把中文版复制到桌面 `GeekCleaner.exe`。

## 自检与测试

| 命令 | 作用 |
|---|---|
| `py -3 verify.py` | 安全回归测试（29 项）：只操作自建临时目录与测试注册表键，不碰既有数据 |
| `py -3 main.py --selftest` | 无界面核心自检，结果写到桌面 `GeekCleaner自检.txt` |
| `py -3 main.py --ui-smoke` | 界面构建自检，验证主题 / 图标 / Tcl-Tk 资源 |
| `py -3 icons.py` | 校验 60 枚行图标生成与解码 |
| `py -3 ui_smoke.py` | GUI 交互冒烟：8 页切换、筛选、排序、下钻、导出 |
| `py -3 ui_shot.py` | 生成 8 页真实窗口截图（开发期需 `pip install pillow`） |
| `py -3 i18n.py` | 英文翻译字典覆盖率（缺口数应为 0） |
| `py -3 i18n_probe.py` | 验证 tkinter 文本出口的翻译钩子 |
| `py -3 localize.py` | 生成 `_build_en/` 英文源码树，可在其中复跑上述全部测试 |

## 双语版本

中文与英文是两个独立 exe，**业务逻辑完全相同**，只有界面文本不同：

- `i18n.py`：翻译字典 + `tr()`；在 tkinter 的文本出口（控件 text / 表格 values / 弹窗 / 日志 / 窗口标题 / 自检报告）挂翻译钩子。中文版 `LANG="zh"`，`tr()` 恒等返回，零副作用。
- `localize.py`：把源码逐字复制到 `_build_en/`，**只把 `i18n.LANG` 改成 `"en"`**，再用同一条 PyInstaller 命令打包。
- **功能性中文字符串一律不翻译**：驱动/系统软件识别、软件品牌图标、垃圾类别匹配都依赖中文关键词去匹配注册表里的真实软件名，翻译会破坏功能。因此英文版仍默认隐藏相同的 100 项系统/驱动组件。
- 表格里的中文软件名、发布者、卷标、路径属于外部数据，保持原样不翻译。
- 按钮 / Chip / KPI / 导航按翻译后的文本自动计算宽度并做省略处理，避免英文被裁切。
- 英文版自检报告单独命名为 `GeekCleaner_SelfTest_EN.txt` / `GeekCleaner_UISelfTest_EN.txt`，不会覆盖中文版报告。

## 技术栈

- **运行期**：Python 标准库（`winreg` / `ctypes` / `os.scandir` / `subprocess` / `tkinter`）；图标由 `icons.py` 手写 RGBA PNG 经 base64 注入 `PhotoImage`，**无外部素材、无第三方运行时依赖**。
- **构建期**：仅 PyInstaller；`GeekCleaner.ico` 由 `make_icon.py`（标准库）生成。
- **开发期**：`ui_shot.py` 截图需要 Pillow；其余测试脚本均为标准库。
- UI 采用自绘组件（`theme.py`）：M3 蓝色 token、8pt 网格、圆角按钮 / 卡片 / 胶囊、斑马纹表格、行级专属图标。

## 目录结构 / Project Layout

文件索引如下；**每个源码模块的中英双语职责说明见 [MODULES.md](MODULES.md)**。
A quick file index is below; **[MODULES.md](MODULES.md) carries the bilingual responsibility of every module**.

```
core.py       软件扫描 / 残留检测 / 卸载 / 安全清理（业务内核）
disk.py       只读磁盘分析内核：分区枚举 / 目录树 / 大文件 / 类型聚合
space.py      空间分析 4 页 UI 与自绘图表组件
theme.py      设计系统：色彩 token / 字体 / 圆角组件
icons.py      60 枚行图标（纯标准库生成）
ui.py         主窗口与交互
main.py       入口：UAC 提权 / 自检 / GUI
verify.py     安全回归测试
i18n.py       显示层翻译字典 + tkinter 文本出口钩子
localize.py   生成 _build_en/ 英文源码树（仅切换 LANG）
i18n_probe.py 翻译钩子覆盖验证
build.bat     本地一键构建中 / 英两个 exe
publish.ps1   一键发布到 GitHub（凭证走本地文件）
```

## 已知限制

- **仅 Windows**：依赖 `winreg`、UWP / `Get-AppxPackage`、Windows 回收站 API。
- **杀软误报**：PyInstaller 单文件 + 卸载/删除能力容易被启发式引擎误报；请核对 SHA256 或从源码自行构建。
- 交互型卸载器可能仍需手动点击完成；送回收站的项目需清空回收站后才真正释放空间。
- 系统菜单与确认弹窗为 Windows 原生样式；长路径在表格内按列宽截断，可右键复制完整路径。
- 大文件榜只保留全分区 Top 200；扫描达到上限时结果为部分统计（界面会标注）。

## 发布流程（维护者）

CI 在 GitHub 官方 `windows-latest` runner 上**从源码重新构建**，不上传任何本地产物。

```powershell
copy publish.config.example.json publish.config.json
# 1. 填写 GitHubUser
# 2. 在 Tokens (classic) 页生成 PAT：只勾 repo + workflow，过期建议 7 天
#    写入 TokenFile 指向的本地文件（一行纯文本）；发布后可立即 revoke
# 3. 该文件与 publish.config.json 均已在 .gitignore 中排除
powershell -ExecutionPolicy Bypass -File publish.ps1
```

脚本会创建/连接仓库、提交、推送 `main` 并打 tag；`.github/workflows/build.yml` 检测到 `v*` tag 后自动跑回归、打包 exe、生成 SHA256 并发布 Release。若 gh CLI 更顺手，也可自行 `gh repo create` + `gh release create`。

> 本机截图（`ui_*.png`）与自检报告含本机软件清单与用户路径，已由 `.gitignore` 排除，请勿手动提交。如需配图，请自行生成脱敏截图。

## English Quick Start

A Windows-only uninstaller, leftover cleaner and read-only disk space analyzer built with the Python standard library and tkinter (no runtime dependencies). Each Release ships two standalone builds — [GeekCleaner-zh-CN.exe](https://github.com/lee-ch098/GeekCleaner/releases/latest/download/GeekCleaner-zh-CN.exe) (Chinese UI) and [GeekCleaner-en-US.exe](https://github.com/lee-ch098/GeekCleaner/releases/latest/download/GeekCleaner-en-US.exe) (English UI) — identical logic, different display language. Click the links or expand **Assets** on the [Releases page](https://github.com/lee-ch098/GeekCleaner/releases); the `*.sha256` files are tiny text checksums, **not** the programs. Verify the matching `.sha256` before running (requests administrator rights). To build both from source: `py -3 -m pip install -r requirements-build.txt` then `build.bat`. To run tests: `py -3 verify.py`, `py -3 i18n_probe.py` and `py -3 main.py --selftest`. All four "Space Analysis" pages are strictly read-only; uninstall and cleanup actions always require explicit selection plus confirmation, with registry backups and Recycle Bin recovery. See [MODULES.md](MODULES.md) for a bilingual, per-module reference covering all 8 UI pages and every source file, and [SECURITY.md](SECURITY.md) before filing issues.

## License

[MIT](LICENSE) © 2026 GeekCleaner contributors.
