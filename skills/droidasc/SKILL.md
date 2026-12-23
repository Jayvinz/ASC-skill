---
name: droidasc
display_name: ASC Android 反编译（APK/DEX）
display_name_en: Droid ASC APK/DEX Decompiler
description: "面向 APK/DEX 逆向分析的极速 Android 反编译引擎（ASC / droidasc）：列类、单类反编译为 Java、反汇编 smali、解码 AndroidManifest、跨 DEX 交叉引用搜索（字符串/类型/方法/字段/子类/接口实现）。当用户要分析 APK、分析 DEX、反编译 APK/DEX、反汇编 smali、列出 APK 里的类、查看 AndroidManifest/权限/组件、搜字符串引用、查方法/字段/类交叉引用、找子类或接口实现、做 APK 静态分析、Android 逆向、脱壳后分析 dex、找硬编码密钥/URL/接口、替代 jadx 快速定位代码时使用。支持 .apk / .zip（根目录含 classes*.dex）与裸 .dex，速度快、内存占用低，适合批量分析。"
description_zh: "ASC（droidasc）Android 反编译命令行封装：支持 APK/ZIP 与裸 DEX 的 listclass、getclass、disassemble、getmanifest、findrefs；无预处理、毫秒级查询、低内存，适合 Agent 做 APK/DEX 逆向与批量静态分析。"
description_en: "Fast Android decompiler CLI wrapper (ASC / droidasc) for APK and raw DEX analysis: list classes, decompile one class to Java, disassemble smali, decode AndroidManifest, and search cross-references (string/type/method/field/extends/impl)."
version: 1.0.1
author: "Jayvinz"
license: Apache-2.0
tags:
  - android
  - apk
  - dex
  - decompiler
  - reverse-engineering
  - smali
  - manifest
  - findrefs
agent_created: true
---

# Droid ASC — APK / DEX 极速分析与反编译

基于开源项目 [MG1937/ASC](https://github.com/MG1937/ASC)（`droidasc` CLI，Apache-2.0，Black Hat Europe Arsenal 议题）。它跳过传统反编译器的全量预处理，把编译产物当只读数据库按需查询：单类反编译毫秒级、全局字符串引用搜索秒级、零磁盘缓存、内存几十 MB 级；上游基准（59–352 MB APK）比 JADX 快 38x–304x、省 28x–125x 内存，适合 Agent 反复定位与批量分析。

本技能在官方 CLI 之上加了一层薄包装 `scripts/asc.py`：按文件魔数识别输入，**裸 `.dex` 自动打包成临时单条目 ZIP（STORED）再走上游 APK 路径**，因此 APK 与 DEX 共用同一套子命令。

## 调用入口

```bash
SKILL="$HOME/.workbuddy/skills/droidasc"   # 用户级安装位置
# 统一用包装脚本（仅需 Python 3.8+ 标准库，任何解释器可跑）：
python "$SKILL/scripts/asc.py" <子命令> <输入文件> [选项...]
```

- 本机安装路径：`C:/Users/garen/.workbuddy/skills/droidasc`。
- **专用 Python 环境**：droidasc 装在 `~/.droidasc/venv`（本机 `C:/Users/garen/.droidasc/venv`），与宿主/WorkBuddy 的 Python 环境解耦。**首次调用自动创建并安装 PyPI 最新版 droidasc（含依赖），之后每次直接复用**（不联网、不重装）；环境已就绪时启动开销仅包装器本身。droidasc 仍在快速迭代，需要新版本时跑 `update`。
  - **更新依赖**：`python "$SKILL/scripts/asc.py" update` —— 在专用环境里 `pip install --upgrade droidasc` 升到最新发布版并升级依赖，打印 `before → after`（已是最新则 `already up to date`）；加 `--pre` 允许预发布版。
  - 主动创建/重建：`python "$SKILL/scripts/asc.py" setup`（加 `--force` 删除旧环境后按最新版重装）。
  - 改位置：环境变量 `DROIDASC_VENV`；固定某个版本：`DROIDASC_VERSION=0.1.2.post6`（默认不设 = 跟最新）。
  - 创建/更新失败（如无网络）时临时回退到本机已有 droidasc 并在 stderr 打 WARNING，下次调用会再尝试建专用环境；直连 pip 失败且 `127.0.0.1:7890` 在监听时自动带 `--proxy` 重试一次。
- 自检（只读，不创建）：`python "$SKILL/scripts/asc.py" doctor` —— 应显示 `env state: ready`、`source: dedicated`、`status : OK` 及当前版本。
- 更新后若上游 CLI 行为有变化，以 `ASC <子命令> -h` 与实测输出为准。
- `droidasc` 命令本身也可直接用，但它**只认 APK/ZIP**，裸 dex 会报 `EOCD not found` —— 一律优先用 `asc.py`。
- 输入路径含空格时加引号；Git Bash 下用 `/` 分隔路径或 `C:/...` 均可。

## 命令速查

| 目的 | 命令（`ASC` 代表 `python "$SKILL/scripts/asc.py"`） |
|---|---|
| 列出全部类 | `ASC listclass app.apk`（可加 `--prefix com.poc` 过滤） |
| 解码 Manifest | `ASC getmanifest app.apk`（仅 APK/ZIP 可用） |
| 反编译单个类 → Java | `ASC getclass app.apk com.poc.Main` |
| 反汇编类 → smali | `ASC disassemble app.apk com.poc.Main`（可加 `--debuginfo`、`--method 'run(I)V'`） |
| 搜字符串引用 | `ASC findrefs app.apk string <模式>` |
| 搜类型引用 | `ASC findrefs app.apk type <描述符片段>` |
| 搜方法引用 | `ASC findrefs app.apk method <名> [--class <声明类>] [--fuzzy-class]` |
| 搜字段引用 | `ASC findrefs app.apk field <名> [--class <声明类>] [--fuzzy-class]` |
| 找子类 | `ASC findrefs app.apk extends android.app.Activity` |
| 找接口实现 | `ASC findrefs app.apk impl android.os.IInterface` |

通用选项：`--threads N`（默认 8，大 APK 用 8–16）、`--debug`（耗时诊断）、`-o FILE`（写文件；各命令 stdout 行为不同，见下）。每个子命令都有 `-h`：`ASC disassemble -h`。
`findrefs` 的 `--threads` / `--debug` 必须写在查询类型（`string`/`type`/`method`/`field`/`extends`/`impl`）**之前**：`ASC findrefs app.apk --threads 8 string token`；`-o` 可以写在末尾。

## 典型路线

1. **APK 摸底**：`getmanifest` 看包名/权限/exported 组件/入口 Activity → `listclass --prefix <包>` 找可疑类 → `getclass` 精读或 `disassemble` 看关键 smali → `findrefs` 追谁调用了它、用了哪些字符串/字段。
2. **纯 DEX 分析**（脱壳 dump、split dex、从 APK 抽出的 `classes*.dex`）：把 `.dex` 直接当输入，`listclass / getclass / disassemble / findrefs` 全部可用；只有 `getmanifest` 不可用（manifest 只存在于 APK 里）。
3. **线索驱动**：密钥/URL/接口路径 → `findrefs string`；某 SDK 入口或机型判断 → `findrefs type`；某方法被谁调用 → `findrefs method`；枚举 Activity/Service/Receiver 或 AIDL 实现 → `findrefs extends` / `impl`。
4. 具体配方见 `references/workflows.md`；完整参数与匹配语义见 `references/commands.md`。

## 关键事实与坑

- **类名格式**：`com.poc.Main` 与 `Lcom/poc/Main;` 都接受（自动补 `L` 和 `;`）。
- **`--prefix` 是字符串前缀**，不是包边界：`--prefix com.poc` 也匹配 `Lcom/pocfoo/...`；要收紧就写 `--prefix com.poc.`。
- **`--method` 必须给完整签名**，如 `run(I)V`、`onCreate(Landroid/os/Bundle;)V`；只写方法名会报错。不确定签名时先 `getclass` 看声明，或先 `disassemble` 全类再复制 `## METHOD:` 行的签名。
- **`findrefs string/type` 的参数是正则**（对 MUTF-8 字符串表做 `re` 搜索）：普通子串即为模糊搜索；`.` 是通配符（所以 `com.poc.Main` 这种点分名碰巧也能匹配 `Lcom/poc/Main;` —— 因为 `.` 匹配了 `/`）；搜索 `(`、`[`、`$`、`\` 等元字符要转义，否则报 `Error: ...`。`type` 建议直接写描述符片段如 `timepicker/ClockFaceView` 或 `Lexample/Target;`。
- **`--class` 语义**是"被引用方法/字段的**声明类**"（不是调用方所在类）。精确类用点分或 Dalvik 均可；查不到时退回 `--class <片段> --fuzzy-class`（`fuzzy-class` 下点分自动转斜杠匹配描述符片段）。
- **输出行为差异**（脚本化时注意）：
  - `getclass`：总是把源码打到 stdout；给 `-o` 时**同时**写文件。
  - `disassemble`：给 `-o` 只写文件，否则写 stdout。
  - `listclass`：给 `-o` 只写文件，否则写 stdout。
  - `getmanifest`：总是打印 XML；给 `-o` 同时写文件。
  - `findrefs`：结果**同时**写 stdout 和 `-o` 文件（不想看刷屏就加 `-o file >/dev/null`）。
- **输出格式**：
  - `listclass`：每行一个 Dalvik 描述符，按 DEX 定义顺序（多 dex 按归档顺序）。
  - `getclass`：Java 风格源码；R8 深度优化的代码可能带近似注释或不完整结构（反编译器特性）。
  - `disassemble`：smali，含 `# CLASS:`、`## METHOD:` 标记；`--debuginfo` 追加 `.line` 与局部变量指令；`--debug` 加偏移注释与耗时。
  - `getmanifest`：格式化后的 XML 文本。
  - `findrefs`：
    - 字符串/类型/方法/字段：`<dex> | <所在类>-><所在方法> | matched=(<命中的目标>，多个用 ; 连接)`
    - `extends` / `impl`：`<dex> | <类> extends <目标类>` / `<dex> | <类> implements <目标接口>`
- **输入格式**：
  - `.apk` 或根目录含 `classes*.dex` 的 `.zip` → 直接分析；多 dex（`classes2.dex`…）与 DEX 041 容器自动覆盖。
  - 裸 `.dex`（`dex\n035\0`…`041`）→ 包装脚本自动包成临时 STORED zip，命令结束自动删除。
  - `.xapk` / `.apks` 等嵌套容器 → 包装脚本直接报错并提示：先解压，再传内部 `.apk`。
  - 根目录没有 `classes*.dex` 的 zip / 资源分包 → 包装脚本报错。
- **性能与规模**：内存占用低（几十 MB 级）、零磁盘缓存，可连续分析多个 APK；大 APK（数百 MB）用 `--threads 8~16`。`listclass`/`findrefs` 结果可能几千上万行，用 `-o` 落盘后 `grep`/分段读。

## 故障排查

| 现象 | 处理 |
|---|---|
| `Error: Class L...; not found in APK.` | 类名或包前缀写错：先 `listclass <input> --prefix <片段> \| grep -i <关键词>` 拿准确描述符；确认该 dex 确实包含它 |
| `Error: EOCD not found` | 输入既不是 APK/ZIP 也不是合法 DEX：检查扩展名与是否截断/加密；裸 dex 请走 `asc.py` |
| `Input looks like a container archive (XAPK/APKS) ...` | 解压容器，传内部单个 `.apk` |
| `No classes*.dex at the archive root ...` | 输入是不含 dex 的 zip/资源包；换成含 dex 的 APK |
| `getmanifest needs an APK ...` | 对裸 dex 跑了 `getmanifest`；改传 APK，或改用其他子命令 |
| `droidasc not available` / `source: fallback` | 专用环境未建好或创建失败：`python "$SKILL/scripts/asc.py" setup` 重新创建（看 pip 报错）；`doctor` 检查 `env state`；也可设 `DROIDASC_CMD` 指定现成可执行文件 |
| `findrefs method ... --class X` 结果空 | `--class` 应是成员**声明类**；不确定时去掉 `--class` 或加 `--fuzzy-class` |
| `getclass` 源码奇怪/不完整 | 用 `disassemble` 看 smali 更可靠；必要时反汇编后逐方法核对 |

## 参考文件

- `references/commands.md` — 每个子命令的完整语法、匹配语义、输出样例、退出码。
- `references/workflows.md` — 分析配方：APK 初筛、密钥/URL 搜索、导出组件审计、调用链追踪、只拿到 dex 时、批量多 APK。
- 项目文档（仓库根目录，不在技能包内）：`README.md`（英文，默认）/ `README.zh-CN.md`（中文），见 <https://github.com/Jayvinz/ASC-skill>。
