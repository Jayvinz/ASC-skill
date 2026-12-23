# droidasc 命令参考

包装入口：`python "$SKILL/scripts/asc.py" ...`（`SKILL="$HOME/.workbuddy/skills/droidasc"`）。
包装器有两个职责：管理 droidasc 的专用 Python 环境；预处理输入并透传参数给上游 `droidasc`（默认跟踪 PyPI 最新发布版）。所有子命令、选项与输出均与上游一致。

## 1. 专用环境与包装器行为

### 专用 Python 环境（创建一次，之后复用）

- 默认位置：`~/.droidasc/venv`（Windows `%USERPROFILE%\.droidasc\venv`）；环境变量 `DROIDASC_VENV` 可覆盖。
- 首次运行任一子命令时自动 `python -m venv` + `pip install droidasc`（**默认装 PyPI 最新版**；droidasc 迭代快，不写死版本）；进度打印到 stderr（`[droidasc] one-time setup: ...`）。
- 就绪判定：venv 的 python 存在且 `site-packages/droidasc` 存在；就绪后每次直接调用 `[<venv>/Scripts/python.exe, -m, droidasc]`（POSIX 为 `<venv>/bin/python`），不再触发 pip 或网络。
- 并发首次启动用 `~/.droidasc/venv.lock` 目录锁单飞（锁内 pid 文件记录持有进程）：持有进程已退出则立即清理，超过 10 分钟视为陈旧锁自动清理。
- 直连 pip 失败且本机 `127.0.0.1:7890` 在监听时，自动带 `--proxy http://127.0.0.1:7890` 重试一次（仅命令行注入，不写任何配置文件）；仍失败则回退到本机已有的 droidasc，并在 stderr 打 `WARNING`（`source: fallback`）。
- `asc.py setup [--force]`：立即创建/修复专用环境（按最新版安装）；`--force` 在拿到锁之后删除旧环境并重装，删除失败会直接报错。
- `asc.py update [--pre]`：在专用环境里 `pip install --upgrade droidasc`，升级 droidasc 及其依赖到最新发布版；打印 `before / after / status`（`updated` 或 `already up to date`）。`--pre` 允许预发布版。环境尚未创建时等价于 `setup`（直接按最新版创建）。pip 失败同样走 `127.0.0.1:7890` 代理重试。
- `asc.py doctor`：只读检查（不创建环境），打印 `wrapper / python / env dir / env state / source / launcher / version / status` 并提示 `update` 命令。
- 固定版本（可选）：`DROIDASC_VERSION=0.1.2.post6`（或完整 requirement 如 `droidasc>=0.1.2`），不设或 `latest` = 跟最新。

`droidasc` 启动命令解析顺序：
1. 专用环境就绪 → 直接复用（`source: dedicated`）
2. 未就绪 → 自动创建（bootstrap），成功即用
3. 创建失败才回退（`source: fallback`）：`DROIDASC_CMD` → `PATH` 里的 `droidasc` → `~/.workbuddy/binaries/python/envs/*/Scripts/droidasc.exe`（或 `.../bin/droidasc`）→ 当前解释器可 `import droidasc` 时用 `python -m droidasc`

### 退出码

| 退出码 | 含义 |
|---|---|
| 0 | 成功（或 `--help` / `doctor` / `setup` / `update`） |
| 1 | 上游 `droidasc` 报错（class not found、EOCD not found、无效正则、IO 错误等），或 `setup` 失败 |
| 2 | 包装器预检失败：裸 dex 跑 `getmanifest`、嵌套 APK 容器、根目录无 `classes*.dex` |
| 127 | 专用环境创建失败且没有可回退的 droidasc |
| 130 | Ctrl+C 中断 |

### 输入识别

按文件头魔数，不看扩展名：
- `dex\n0xx\0` → 裸 DEX。`getclass/disassemble/listclass/findrefs` 时包装成临时 `classes.dex` ZIP（STORED，不重新压缩）再执行，结束后删除临时文件。
- `PK..` → ZIP/APK。根目录有 `classes*.dex` 或 `AndroidManifest.xml` 则透传；若内含嵌套 `.apk` 且无根级 dex/manifest（典型 `.xapk`/`.apks`）→ 退出码 2 并给出解压提示；若对 `getclass/disassemble/listclass/findrefs` 传入根目录无 `classes*.dex` 的 zip → 退出码 2。
- 其他 → 透传给上游，由其报错。

## 2. 子命令

### 2.1 `listclass` — 列出类

```
asc.py listclass <input> [--prefix PREFIX] [-o FILE] [--threads N] [--debug]
```

- 输出：每行一个 Dalvik 类描述符（如 `Lcom/poc/Main;`），按 class_def 定义顺序、跨所有 entries 按归档顺序输出（确定性）。
- `--prefix`：字符串前缀过滤。`com.poc` 自动转 `Lcom/poc`；`Lcom/poc` 原样使用。**不是包边界**：`com.poc` 也命中 `Lcom/pocfoo/X;`，收紧写 `com.poc.`。大小写敏感。
- `-o`：只写文件，不打印 stdout。省略时写 stdout。
- 支持 DEX 041 逻辑容器（一个 entry 内多个逻辑 dex）与损坏索引的安全处理。

### 2.2 `getclass` — 单类反编译为 Java

```
asc.py getclass <input> <class> [-o FILE] [--threads N] [--debug]
```

- `<class>`：`com.poc.Main` 或 `Lcom/poc/Main;`。
- 输出：Java 风格源码到 stdout；给 `-o` 时**同时**写文件（不是二选一）。
- 定位到目标类后只在内存里重建最小 DEX 再反编译；找不到报 `Error: Class L...; not found in APK.`。
- 源码基于 Androguard 反编译器，R8 激进优化后的代码（内联、常量折叠、去重）可能出现 `// if (0 != 0)` 类近似注释或非标准结构，属正常现象。

### 2.3 `disassemble` — 反汇编为 smali

```
asc.py disassemble <input> <class> [-o FILE] [--method SIG] [--debuginfo] [--debug] [--threads N]
```

- `<class>` 同上。
- `--method SIG`：只输出一个精确签名的方法，例如 `run(I)V`、`onCreate(Landroid/os/Bundle;)V`、`<init>()V`。**只给方法名会被拒绝**；先用 `getclass` 或全类 `disassemble` 确认签名。
- `--debuginfo`：输出 DEX 调试指令 `.line` 与 `.local`/`.param` 局部变量信息（类带 debug_info 时）。
- `--debug`：附加指令偏移注释与各阶段耗时（stderr）。
- `-o`：只写文件；省略写 stdout。
- 输出结构：`# CLASS: L...;` 头、`.class/.super/.source`、`# interfaces`、`# fields`、`# direct/virtual methods`，每个方法前有 `## METHOD: <修饰符> <名> (<参数>)<返回>` 标记，字段/方法可带 `.annotation runtime ...`。

### 2.4 `getmanifest` — 解码 AndroidManifest.xml

```
asc.py getmanifest <input> [-o FILE] [--debug]
```

- 仅 APK/含根级 `AndroidManifest.xml` 的 ZIP 可用；裸 dex 会被包装器拦截（退出码 2）。
- 输出格式化 XML 到 stdout；`-o` 时同时写文件。
- 失败示例：zip 中缺 `AndroidManifest.xml` 时上游抛 `Error: There is no item named 'AndroidManifest.xml' in the archive`（退出码 1）。

### 2.5 `findrefs` — 跨 DEX 交叉引用搜索

```
asc.py findrefs <input> <query-type> [查询参数] [-o FILE] [--threads N] [--debug]
```

`--threads N`（默认 8）控制扫描进程/线程池并发；多个 dex 的命中按完成顺序流式输出。
`-o` 定义在各 query-type 上可放末尾；`--threads` / `--debug` 只定义在 `findrefs` 父解析器上，**必须写在 query-type（string/type/method/field/extends/impl）之前**，例如 `findrefs app.apk --threads 8 string token`；写在 `token` 之后会报 `unrecognized arguments: --threads`。

| query-type | 参数语法 | 匹配语义 |
|---|---|---|
| `string` | `string <pattern>` | `<pattern>` 按 **Python 正则**在 MUTF-8 字符串表上搜索；命中的字符串若出现在某方法的指令（const-string 等）中则输出调用点。普通子串即模糊搜；`.` 为通配符，元字符需转义 |
| `type` | `type <pattern>` | 同上正则语义，作用于**类型描述符字符串**（如 `Lcom/poc/Main;`）。因 `.` 是通配符，点分名 `com.poc.Main` 恰好也匹配斜杠描述符；精确字面量写 `Lexample/Target;` 或转义点 |
| `method` | `method [<name>] [--class <clz>] [--fuzzy-class]` | `<name>` 子串匹配方法名；`--class` 为被引用方法的**声明类**（点分/Dalvik 精确匹配），`--fuzzy-class` 时按描述符片段模糊匹配。至少给 name 或 class 之一 |
| `field` | `field [<name>] [--class <clz>] [--fuzzy-class]` | 同 `method`，作用于字段名与声明类 |
| `extends` | `extends <class>` | 找出直接继承该类的类（class_def 的 superclass 表）；目标可为点分或 Dalvik，内部统一成精确描述符 |
| `impl` | `impl <interface>` | 找出直接实现该接口的类（class_def 的 interfaces 表） |

输出行格式：

```
# string / type / method / field
<dex名> | <命中引用所在的类;-><所在方法> | matched=(<命中的字符串/类型/方法/字段>)
# 一个方法命中多个目标时，matched 内用 "; " 连接；同一行只代表一个引用方法
classes.dex | Lexample/Test;->first | matched=(token)
classes.dex | Lexample/Test;->run | matched=(Lexample/Target;->callToMethod)
classes.dex | Lexample/Test;->run | matched=(Lexample/Test;->a)
classes.dex | Lcom/google/android/material/timepicker/ClockFaceView;->setHandRotation | matched=(Lcom/google/android/material/timepicker/ClockHandView;->setHandRotation)

# extends / impl
<dex名> | <子类/实现类> extends <目标>  (或 implements)
classes.dex | Lexample/Rich; extends Ljava/lang/Object;
classes.dex | Landroidx/core/app/ComponentActivity; extends Landroid/app/Activity;
classes.dex | Landroid/support/v4/app/INotificationSideChannel; implements Landroid/os/IInterface;
```

注意：
- `extends`/`impl` 只反映 class_def 里直接写明的继承/接口，不展开继承链传递关系；需要间接子类就对每个结果再查一次或组合 grep。
- 命中点粒度是"包含该引用的方法"，不是指令偏移；`<init>` 表示构造器。
- `-o` 写文件的同时仍会打印 stdout。

## 3. 全局/通用选项

| 选项 | 适用 | 说明 |
|---|---|---|
| `--threads N`（别名 `--thread`） | 全部 | worker 数，默认 8；`listclass`/`getclass`/`disassemble` 用线程池，`findrefs` 用进程池（Windows 为 spawn，启动额外 ~百毫秒） |
| `--debug` | 全部 | 输出耗时、扫描 entry 数、inflate/lookup 微秒级日志（`findrefs` 的 `--debug` 需写在 `extends/impl` 子命令之前或由父解析器接住） |
| `-o FILE` / `--output FILE` | 全部 | 输出文件，UTF-8、LF 换行 |
| `-h` / `--help` | 每个子命令 | 上游 argparse 帮助（细分子命令也有，如 `findrefs string -h`） |
| `-V` / `--version` | 顶层 | 打印当前专用环境里的 droidasc 版本（随 `update` 变化；实测基线 `0.1.2.post6`） |

## 4. 输出样例（真实运行节选）

`getclass`（`example.Rich`）：

```java
package example;
public class Rich implements example.Marker {
    public int value;
    public int run(int p2) { ... }
}
```

`disassemble`（`example.Rich`，节选）：

```smali
# CLASS: Lexample/Rich;
.class public Lexample/Rich;
.super Ljava/lang/Object;
.source "Rich.java"

## METHOD: public run (I)I
.method public run(I)I
    .locals 1
    const/4 v0, 0
    return v0
.end method
```

`findrefs extends`（真实 9.5MB DEX）：

```
classes.dex | Landroidx/core/app/ComponentActivity; extends Landroid/app/Activity;
```

## 5. 上游错误信息对照

| 报错 | 原因 |
|---|---|
| `Error: EOCD not found` | 文件不是 ZIP（含裸 dex 直接喂给上游或损坏/截断文件） |
| `Error: Class Lx/y; not found in APK.` | 类不在该文件任何 `classes*.dex` 中 |
| `Error: class query needs at least one of class or method name` | `findrefs method/field` 没给名字也没给 `--class` |
| `Error: missing ), unterminated subpattern ...` | `findrefs string/type` 的正则非法（未转义元字符） |
| `Error: There is no item named 'AndroidManifest.xml' in the archive` | zip 无 manifest，`getmanifest` 失败 |
| `Error: worker count must be greater than zero` / `Worker count must be greater than zero` | `--threads 0` |
