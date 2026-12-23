<img src="assets/droidasc-icon-512.png" width="96" alt="droidasc icon">

# droidasc — 极速 Android APK / DEX 分析技能

[English](README.md) | **简体中文**

一个 Agent 技能：把 [ASC（Droid ASC）](https://github.com/MG1937/ASC)——**专为 Agent 与移动研究员打造的极速、轻量 Android 反编译器**——封装成开箱即用的 **APK 与裸 DEX 分析**工具。

本技能在上游 `droidasc` CLI 之上加了一层无第三方依赖的包装脚本（`skills/droidasc/scripts/asc.py`）：

- 让 `droidasc` 运行在**独立的 Python 虚拟环境**里，首次使用时创建一次，之后直接复用；
- 默认跟踪 PyPI 上的**最新版 `droidasc`**，并提供 `update` 命令适配其快速迭代节奏；
- 原生支持**裸 `.dex` 文件**（上游只认 APK/ZIP）；
- 附带面向 Agent 的命令参考与实战分析配方。

---

## 为什么选 ASC

传统 Android 反编译器（如 JADX）需要先完整解压 APK、构建庞大的全局索引与交叉引用表，往往占用数 GB 内存才能返回一个结果。ASC 把编译产物当作**只读数据库**，按需提取代码：

- **零预处理、零磁盘缓存**——无状态、零额外开销的引擎，直接查询编译产物；
- **直接探测 Deflate 比特流**——用稠密 Huffman 查找表提取核心元数据，完全不触碰无关数据块；
- **利用 R8 编译器行为**——R8 的确定性常量重定位与指令去重留下高度集中的物理布局，ASC 将其转化为极速的跨 DEX 代码搜索；
- **O(1) 指令定位**——把原始字节码偏移映射回方法，无需构建笨重的映射表；
- **内存中最小化重建 DEX**——只提取目标类及其依赖，动态重建一个最小且自洽的 DEX 用于即时反编译；
- **查询毫秒级、内存几十 MB**——适合 Agent 在普通机器上连续分析几十甚至上百个 APK；而 JADX 光预加载就要占用数 GB。

> 该引擎以 *"Droid ASC: R8 Compiler Optimization as a DeCompiler Primitive"* 在
> [Black Hat Europe Arsenal](https://blackhat.com/europe/arsenal/schedule/index.html#droid-asc-r8-compiler-optimization-as-a-decompiler-primitive-54834)
> 发表。上游另有 1:1 重写的 Rust 版本
> [rust_ASC](https://github.com/MG1937/rust_ASC)（约快 10 倍，16 线程 4 秒反编译 383 MB APK）；
> **本技能封装的是 Python 版 `droidasc` CLI**。

### 基准测试（上游数据，10 线程）

全局字符串引用搜索：

| 工具 | TelegramX (59 MB) | WhatsApp (130 MB) | Grab (228 MB) | Lark (352 MB) |
|---|---:|---:|---:|---:|
| **ASC** | **322 ms** | **418 ms** | **806 ms** | **1.597 s** |
| JADX | 20 s | 32 s | 2 m 14 s | 8 m 2 s |

ASC 比 JADX 快 **62x–302x**。

单类反编译：

| 工具 | TelegramX (59 MB) | WhatsApp (130 MB) | Grab (228 MB) | Lark (352 MB) |
|---|---:|---:|---:|---:|
| **ASC** | **157 ms** | **141 ms** | **165 ms** | **303 ms** |
| JADX | 6 s | 15 s | 37 s | 1 m 32 s |

ASC 比 JADX 快 **38x–304x**。

CLI 内存占用：

| 工具 | TelegramX (59 MB) | WhatsApp (130 MB) | Grab (228 MB) | Lark (352 MB) |
|---|---:|---:|---:|---:|
| **ASC** | **36 MB** | **36 MB** | **58 MB** | **141 MB** |
| JADX | 1,016 MB | 2.1 GB | 7.1 GB | 13.2 GB |

ASC 内存占用比 JADX 少 **28x–125x**，且**磁盘缓存 0 MB**（JADX 最多写入 322 MB）。JADX 在最大目标上做全局搜索时内存溢出（仅搜索到约 49%），而 ASC 全部完成。

352 MB 商业 APK 实测演示：全局交叉引用搜索 1.79 秒，目标类反编译 177 毫秒，占用 141 MB 内存。

**本技能在上游之上额外提供：** 专用 Python 虚拟环境（创建一次、每次复用）、原生支持裸 `.dex` 输入、适配快速迭代的 `update` 命令，以及面向 Agent 的命令参考与分析配方。

## 功能特性

| 能力 | 说明 |
|---|---|
| 列出类 | `listclass` — 按定义顺序输出 Dalvik 描述符，支持前缀过滤 |
| 单类反编译 | `getclass` — 将单个类反编译为 Java 风格源码 |
| 反汇编为 smali | `disassemble` — 整个类或指定精确签名的方法，可选调试信息 |
| 解码 Manifest | `getmanifest` — 将 AndroidManifest.xml 输出为格式化 XML（仅 APK） |
| 交叉引用搜索 | `findrefs` — 跨全部 DEX 搜索字符串/类型/方法/字段引用，以及 `extends`/`impl` |
| 裸 DEX 输入 | `.dex` 自动打包为临时单条目 ZIP，再走标准 APK 路径分析 |
| 多 DEX | 支持 `classes*.dex`、`classes2.dex`… 以及 DEX 041 逻辑容器 |
| 专用环境 | `~/.droidasc/venv`，首次自动创建，之后每次调用直接复用 |
| 更新依赖 | `asc.py update` 将 `droidasc` 及其依赖升级到最新发布版 |
| 环境诊断 | `asc.py doctor` 只读检查环境状态、启动器与版本 |

## 环境要求

- **Python 3.8+** — 任意解释器都可运行 `scripts/asc.py`（仅用标准库），用于引导创建专用虚拟环境。
- **首次安装需要网络**：从 PyPI 安装 `droidasc`。若直连 pip 失败且本机 `127.0.0.1:7890` 在监听，包装器会自动在命令行带上 `--proxy` 重试一次（不写入任何配置文件）。
- **Windows / Linux / macOS**。本机在 Windows + Git Bash 下实测通过。

## 安装

### 让 Agent 自己装

把下面这段直接发给你的 Agent：

> 请帮我安装 droidasc 技能：克隆仓库 https://github.com/Jayvinz/ASC-skill ，然后把
> `skills/droidasc/` 目录复制到你这个 Agent 加载用户级 `SKILL.md` 技能的位置（父目录
> 不存在就创建）。装完后确认 SKILL.md 存在于该路径，并把路径告诉我。

### 手动安装

```bash
git clone https://github.com/Jayvinz/ASC-skill.git
cp -r ASC-skill/skills/droidasc <你的技能目录>/
```

Windows（PowerShell）：

```powershell
git clone https://github.com/Jayvinz/ASC-skill.git
Copy-Item -Recurse ASC-skill\skills\droidasc <你的技能目录>\
```

`<你的技能目录>` 是 Agent 扫描 `SKILL.md` 格式技能的那个文件夹。不确定在哪，直接问它："你从哪里加载技能？"

WorkBuddy 的用户级路径是：

```
~/.workbuddy/skills/droidasc/          （Windows：C:\Users\<用户>\.workbuddy\skills\droidasc）
```

无需手动 `pip install`：专用环境会在首次使用时自动创建，也可以显式创建：

```bash
SKILL=~/.workbuddy/skills/droidasc   # 换成你的实际安装路径
python "$SKILL/scripts/asc.py" setup
```

### WorkBuddy 图形界面安装（推荐，免命令行）

<img src="assets/workbuddy-gui-install.png" alt="WorkBuddy 技能面板：左侧「专家·技能·连接器」，顶部「技能」标签，SkillHub 子标签，搜索 ASC Android 反编译 后点卡片右侧的加号安装">

1. 打开 WorkBuddy 左侧「专家·技能·连接器」，切到顶部的「技能」标签。
2. 点开「SkillHub」子标签，搜索 `ASC Android 反编译`（显示名称，搜 `ASC` 也可以）。
3. 点技能卡片右侧的 **＋** 即可安装。装完即生效，之后在对话里提出 APK/DEX 分析需求就会自动调用。

> 列表数据来自 SkillHub，刚发布的版本可能需要一点时间才显示出来。若商店里暂时搜不到，可在同一面板点「添加技能 → 上传技能」，把 `skills/droidasc` 文件夹（或 Releases 里的 `droidasc-<version>.zip`）拖进对话框安装；也可以退回到上面的手动安装。

### 验证安装

```bash
SKILL=~/.workbuddy/skills/droidasc   # 换成你的实际安装路径
python "$SKILL/scripts/asc.py" doctor
```

环境就绪后的典型输出：

```
env dir  : C:\Users\<用户>\.droidasc\venv
env state: ready
source   : dedicated
launcher : C:\Users\<用户>\.droidasc\venv\Scripts\python.exe -m droidasc
version  : <当前安装的 droidasc 版本>
status   : OK
```

首次 `doctor` 只检查不创建环境；跑一次 `setup`（或任意分析命令）即可引导创建。

## 快速开始

```bash
SKILL=~/.workbuddy/skills/droidasc
ASC="python $SKILL/scripts/asc.py"
```

```bash
# APK 摸底
$ASC getmanifest app.apk -o AndroidManifest.xml
$ASC listclass   app.apk --prefix com.example -o classes.txt
$ASC getclass    app.apk com.example.Main -o Main.java
$ASC disassemble app.apk com.example.Main --method 'run(I)V'

# 交叉引用（string/type 参数为正则表达式）
$ASC findrefs app.apk --threads 8 string 'https?://' -o urls.txt
$ASC findrefs app.apk method verifySign --class com.example.SignUtil
$ASC findrefs app.apk extends android.app.Activity
$ASC findrefs app.apk impl android.os.IInterface

# 裸 DEX 用法完全一致
$ASC listclass classes.dex
$ASC getclass  classes.dex com.example.Main
$ASC findrefs  classes.dex string token
```

类名同时接受点分形式（`com.example.Main`）与 Dalvik 形式（`Lcom/example/Main;`）。

## 子命令

| 目的 | 命令 |
|---|---|
| 列出全部类 | `asc.py listclass <input> [--prefix com.example] [-o FILE]` |
| 解码 AndroidManifest.xml | `asc.py getmanifest <input> [-o FILE]` |
| 单类反编译为 Java | `asc.py getclass <input> <class> [-o FILE]` |
| 反汇编为 smali | `asc.py disassemble <input> <class> [--debuginfo] [--method 'sig'] [-o FILE]` |
| 搜索字符串引用 | `asc.py findrefs <input> string <regex>` |
| 搜索类型引用 | `asc.py findrefs <input> type <描述符片段>` |
| 搜索方法引用 | `asc.py findrefs <input> method <名> [--class <声明类>] [--fuzzy-class]` |
| 搜索字段引用 | `asc.py findrefs <input> field <名> [--class <声明类>] [--fuzzy-class]` |
| 查找子类 | `asc.py findrefs <input> extends <class>` |
| 查找接口实现 | `asc.py findrefs <input> impl <interface>` |

通用选项：`--threads N`（默认 8，大 APK 建议 8–16）、`--debug`（耗时诊断）、`-o FILE`（输出到文件）。注意：`findrefs` 的 `--threads` / `--debug` 必须写在查询类型（`string`、`type`、`method`、`field`、`extends`、`impl`）**之前**；`-o` 可放在末尾。

### 包装器管理命令

| 命令 | 说明 |
|---|---|
| `asc.py setup [--force]` | 创建（或修复）专用环境，安装最新版 `droidasc`；`--force` 删除旧环境后重建 |
| `asc.py update [--pre]` | 将 `droidasc` 及依赖升级到 PyPI 最新发布版，打印 `before / after / status`；`--pre` 允许预发布版 |
| `asc.py doctor` | 只读检查 wrapper、Python、环境目录/状态、启动器、版本、状态 |
| `asc.py --help` | 包装器帮助 |

## 输入格式

| 输入 | 行为 |
|---|---|
| `.apk` | 直接分析 |
| 根目录含 `classes*.dex` 的 `.zip` | 直接分析；支持多 DEX 与 DEX 041 容器 |
| 裸 `.dex`（`dex\n035\0` … `041`） | 自动打包为临时 STORED ZIP（条目名 `classes.dex`），命令结束自动删除；`getmanifest` 不可用（manifest 只在 APK 中） |
| `.xapk` / `.apks` 等嵌套容器 | 提前报错并提示：先解压，再传内部 `.apk` |
| 根目录无 `classes*.dex` 的 ZIP | 类/引用类命令提前报错并说明原因 |

## 输出行为

| 命令 | stdout | 带 `-o FILE` 时 |
|---|---|---|
| `getclass` | Java 风格源码 | 仍打印到 stdout，同时写文件 |
| `disassemble` | smali | 只写文件 |
| `listclass` | 每行一个 Dalvik 描述符 | 只写文件 |
| `getmanifest` | 格式化 XML | 仍打印并写文件 |
| `findrefs` | 引用结果行 | 仍打印并写文件 |

引用结果格式：

```
<dex> | <所在类>-><所在方法> | matched=(<命中的目标>)
classes.dex | Lcom/example/Test;->first | matched=(token)
classes.dex | Landroidx/core/app/ComponentActivity; extends Landroid/app/Activity;
```

## 专用 Python 环境

`droidasc` 运行在自己的虚拟环境中，与宿主 Python 以及 WorkBuddy 托管环境完全隔离。

- **默认位置**：`~/.droidasc/venv`（可用 `DROIDASC_VENV` 覆盖）。
- **首次使用**：执行 `python -m venv` 与 `pip install droidasc`（PyPI 最新发布版），进度输出到 stderr（`[droidasc] one-time setup: ...`）。
- **后续调用**：直接复用环境（Windows：`<venv>/Scripts/python.exe -m droidasc`；其他平台：`<venv>/bin/python -m droidasc`），不触发 pip、不联网。
- **并发保护**：首次创建由 `~/.droidasc/venv.lock` 目录锁保证单飞（锁内记录持有进程的 pid）：持有进程已退出时立即清理，否则超过 10 分钟视为陈旧锁自动清理。
- **失败处理**：pip 失败时，若 `127.0.0.1:7890` 在监听则自动带 `--proxy` 重试一次；仍失败则临时回退到本机已有的 `droidasc` 并输出警告（`source: fallback`），下次调用会再次尝试创建专用环境。
- **固定版本（可选）**：设置 `DROIDASC_VERSION=0.1.2.post6`（或任意 pip requirement，如 `droidasc>=0.1.2`）；不设置或 `latest` 即跟踪最新版。
- **启动器解析顺序**：专用环境 → 自动创建 → 回退（`DROIDASC_CMD`、`PATH`、WorkBuddy 环境、当前解释器）。

## 环境变量

| 变量 | 作用 |
|---|---|
| `DROIDASC_VENV` | 覆盖专用虚拟环境路径（默认 `~/.droidasc/venv`） |
| `DROIDASC_VERSION` | 固定 `droidasc` 版本或 requirement；默认最新 |
| `DROIDASC_CMD` | 强制指定 `droidasc` 可执行文件（仅回退用） |

## 项目结构

```
ASC-skill/
├── skills/
│   └── droidasc/
│       ├── SKILL.md                  # Agent 技能指令（中文）
│       ├── scripts/
│       │   └── asc.py                # 统一入口：专用环境管理 + 裸 DEX 支持
│       └── references/
│           ├── commands.md           # 完整 CLI 参考、匹配语义、输出样例、退出码
│           └── workflows.md          # 分析配方：初筛、密钥搜索、调用链、批量分析
├── assets/
│   ├── droidasc-icon-512.png         # 仓库 / SkillHub 图标（512px RGBA 圆角）
│   ├── droidasc-icon-128.png         # 128px 缩小版
│   └── workbuddy-gui-install.png     # WorkBuddy 图形界面安装章节使用的截图
├── README.md                         # 项目文档，英文（默认）
├── README.zh-CN.md                   # 项目文档，中文
├── skills.sh.json                    # skills.sh 分组配置
├── .github/workflows/package.yml     # 打 tag → 校验 + 打包 SkillHub zip + 发 Release
├── tests/
│   └── test_asc.py                   # 包装器单元测试（标准库 unittest，CI 中运行）
├── LICENSE                           # Apache-2.0
└── .gitattributes / .gitignore
```

## 退出码（`scripts/asc.py`）

| 退出码 | 含义 |
|---|---|
| 0 | 成功（或 `--help`、`doctor`、`setup`、`update`） |
| 1 | 上游 `droidasc` 报错，或 `setup` / `update` 失败 |
| 2 | 包装器预检失败：裸 DEX 跑 `getmanifest`、嵌套 APK 容器、根目录无 `classes*.dex` |
| 127 | 专用环境创建失败且没有可回退的 `droidasc` |
| 130 | 中断（Ctrl+C） |

## 故障排查

| 现象 | 处理 |
|---|---|
| `droidasc not available` / `source: fallback` | 运行 `python "$SKILL/scripts/asc.py" setup` 查看 pip 输出；用 `doctor` 检查；或设 `DROIDASC_CMD` 指向现成可执行文件 |
| `Error: Class L...; not found in APK.` | 先 `listclass <input> --prefix <片段>` 确认准确描述符 |
| `Error: EOCD not found` | 输入不是合法 APK/ZIP/DEX：检查扩展名、是否截断或加密 |
| `Input looks like a container archive (XAPK/APKS) ...` | 解压容器，传入内部单个 `.apk` |
| `getmanifest needs an APK ...` | manifest 只存在于 APK；裸 DEX 请用其他子命令 |
| `findrefs method ... --class X` 结果为空 | `--class` 是成员的**声明类**；可去掉该参数或加 `--fuzzy-class` |
| 反编译源码异常/不完整 | 用 `disassemble` 看 smali；R8 优化后的代码反编译结果可能只是近似 |

## 致谢与许可

- 上游引擎：[MG1937/ASC](https://github.com/MG1937/ASC) — Apache-2.0。ASC 的 Android 逆向与 DEX 分析基础来自 Androguard 项目。
- 本技能：包装脚本、专用环境管理、文档与参考。同样以 Apache-2.0 发布（见 [LICENSE](LICENSE)）。

## 相关文档

- [SKILL.md](skills/droidasc/SKILL.md) — Agent 技能指令（中文）
- [references/commands.md](skills/droidasc/references/commands.md) — 完整 CLI 参考
- [references/workflows.md](skills/droidasc/references/workflows.md) — 分析配方
- 上游：<https://github.com/MG1937/ASC> · Rust 版：<https://github.com/MG1937/rust_ASC>
