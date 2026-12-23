<img src="assets/droidasc-icon-512.png" width="96" alt="droidasc icon">

# droidasc — Fast Android APK / DEX Analysis Skill

**English** | [简体中文](README.zh-CN.md)

An Agent Skill that packages [ASC (Droid ASC)](https://github.com/MG1937/ASC) — a
**super FAST and lightweight Android decompiler designed for Agents / Mobile
Researchers** — into a ready-to-use tool for **APK and raw DEX analysis**.

The skill adds a thin, dependency-free wrapper (`skills/droidasc/scripts/asc.py`)
on top of the upstream `droidasc` CLI:

- runs `droidasc` from its **own dedicated Python virtualenv**, created once on
  first use and reused afterwards;
- tracks the **latest PyPI release** of `droidasc` and provides an `update`
  command for its fast release cadence;
- accepts **raw `.dex` files** transparently (upstream only accepts APK/ZIP);
- ships practical command references and analysis recipes for agents.

---

## Why ASC

Traditional Android decompilers (e.g. JADX) inflate the whole APK, build heavy
global indexes and cross-reference tables, and can consume gigabytes of RAM
before returning a single result. ASC treats the compiled artifact as a
**read-only database** and extracts code on demand:

- **No preprocessing, no disk cache** — a stateless, zero-overhead engine that
  queries the compiled artifact directly;
- **Probes straight into the Deflate bitstream** with dense Huffman lookup
  tables, extracting core metadata without touching irrelevant data blocks;
- **Weaponizes R8 compiler behavior** — deterministic constant relocation and
  instruction deduplication leave highly concentrated physical layouts, which
  ASC turns into lightning-fast cross-DEX code search;
- **O(1) instruction locating** maps raw bytecode offsets back to methods
  without building heavy mapping tables;
- **Minimal in-memory DEX reconstruction** — only the target class and its
  dependencies are rebuilt into a small, self-consistent DEX for instant
  decompilation;
- **Milliseconds per query, tens of MB of RAM** — practical for agents that
  analyze dozens or hundreds of APKs in a row on modest machines, where JADX
  alone needs several GB just to preload.

> Presented at [Black Hat Europe Arsenal](https://blackhat.com/europe/arsenal/schedule/index.html#droid-asc-r8-compiler-optimization-as-a-decompiler-primitive-54834)
> as *"Droid ASC: R8 Compiler Optimization as a DeCompiler Primitive"*.
> The upstream project also ships a 1:1 Rust rewrite,
> [rust_ASC](https://github.com/MG1937/rust_ASC), which is ~10x faster and
> decompiles a 383 MB APK in 4 seconds with 16 threads; **this skill wraps the
> Python `droidasc` CLI**.

### Benchmarks (upstream, 10 threads)

Global string xref search:

| Tool | TelegramX (59 MB) | WhatsApp (130 MB) | Grab (228 MB) | Lark (352 MB) |
|---|---:|---:|---:|---:|
| **ASC** | **322 ms** | **418 ms** | **806 ms** | **1.597 s** |
| JADX | 20 s | 32 s | 2 m 14 s | 8 m 2 s |

ASC is **62x–302x faster** than JADX on global string xref search.

Single-class decompile:

| Tool | TelegramX (59 MB) | WhatsApp (130 MB) | Grab (228 MB) | Lark (352 MB) |
|---|---:|---:|---:|---:|
| **ASC** | **157 ms** | **141 ms** | **165 ms** | **303 ms** |
| JADX | 6 s | 15 s | 37 s | 1 m 32 s |

ASC is **38x–304x faster** than JADX on single-class decompile.

CLI memory usage:

| Tool | TelegramX (59 MB) | WhatsApp (130 MB) | Grab (228 MB) | Lark (352 MB) |
|---|---:|---:|---:|---:|
| **ASC** | **36 MB** | **36 MB** | **58 MB** | **141 MB** |
| JADX | 1,016 MB | 2.1 GB | 7.1 GB | 13.2 GB |

ASC uses **28x–125x less memory** than JADX, with **0 MB disk cache** (JADX
writes up to 322 MB). JADX runs out of memory on the largest target during the
global search (~49% searched), while ASC completes every target.

Live demo on a 352 MB commercial APK: global cross-reference search in 1.79 s,
target-class decompilation in 177 ms, 141 MB RAM.

**What this skill adds on top of upstream:** a dedicated Python virtualenv
(created once, reused on every call), transparent raw `.dex` input, a `update`
command for the fast release cadence, and agent-oriented command references and
analysis recipes.

## Features

| Capability | Details |
|---|---|
| List classes | `listclass` — Dalvik descriptors in definition order, optional prefix filter |
| Decompile one class | `getclass` — Java-style source for a single class |
| Disassemble to smali | `disassemble` — whole class or one exact method, optional debug info |
| Decode manifest | `getmanifest` — AndroidManifest.xml as formatted XML (APK only) |
| Cross references | `findrefs` — string / type / method / field / `extends` / `impl` across all DEX entries |
| Raw DEX input | `.dex` files are auto-wrapped into a temporary single-entry ZIP, then handled by the normal APK path |
| Multi-DEX | `classes*.dex`, `classes2.dex`, … and DEX 041 logical containers |
| Dedicated environment | `~/.droidasc/venv`, auto-created once, reused on every call |
| Updates | `asc.py update` upgrades `droidasc` and its dependencies to the latest release |
| Diagnostics | `asc.py doctor` reports environment state, launcher, version (read-only) |

## Requirements

- **Python 3.8+** — any interpreter can run `scripts/asc.py` (standard library
  only). It is used to bootstrap the dedicated virtualenv.
- **Network access on first setup** to install `droidasc` from PyPI. If a direct
  pip download fails and a local HTTP proxy is listening on `127.0.0.1:7890`,
  the wrapper retries once with `--proxy` on that command line only (nothing is
  written to any config file).
- **Windows, Linux or macOS.** Tested on Windows with Git Bash.

## Install

### Let your agent install it

Paste this to your agent:

> Please install the droidasc skill for me: clone the repository
> https://github.com/Jayvinz/ASC-skill and copy the `skills/droidasc/` folder into
> the directory where this agent loads user-level `SKILL.md`-format skills
> (create parent directories if missing). When done, confirm that SKILL.md
> exists at the installed path and report the path back to me.

### Manual install

```bash
git clone https://github.com/Jayvinz/ASC-skill.git
cp -r ASC-skill/skills/droidasc <your-agent-skills-dir>/
```

Windows (PowerShell):

```powershell
git clone https://github.com/Jayvinz/ASC-skill.git
Copy-Item -Recurse ASC-skill\skills\droidasc <your-agent-skills-dir>\
```

`<your-agent-skills-dir>` is the folder your agent scans for `SKILL.md`-format
skills. Not sure where that is? Ask it: "which directory do you load skills
from?"

For WorkBuddy the user-level path is:

```
~/.workbuddy/skills/droidasc/          (Windows: C:\Users\<user>\.workbuddy\skills\droidasc)
```

No manual `pip install` is required — the dedicated environment is created on
first use, or explicitly with:

```bash
SKILL=~/.workbuddy/skills/droidasc   # replace with your actual install path
python "$SKILL/scripts/asc.py" setup
```

### WorkBuddy GUI install (recommended, no terminal)

<img src="assets/workbuddy-gui-install.png" alt="WorkBuddy skills panel: 专家·技能·连接器 in the left sidebar, the 技能 tab on top, the SkillHub tab, searching for ASC Android 反编译 and clicking the plus on the card">

1. Open **专家·技能·连接器** in WorkBuddy's left sidebar and switch to the
   **技能** tab.
2. Open the **SkillHub** tab and search for `ASC Android 反编译` (the display
   name; `ASC` works too).
3. Click the **＋** on the skill card. It is active immediately — then just ask
   for APK/DEX analysis in any conversation.

> Listing data comes from SkillHub, so a freshly published version may take a
> moment to show up. If the store search does not find it yet, use
> **添加技能 → 上传技能** in the same panel and drop the `skills/droidasc`
> folder (or the `droidasc-<version>.zip` release asset) into the dialog, or
> fall back to the manual install above.

### Verify the install

```bash
SKILL=~/.workbuddy/skills/droidasc   # replace with your actual install path
python "$SKILL/scripts/asc.py" doctor
```

Expected output once the environment is ready:

```
env dir  : C:\Users\<user>\.droidasc\venv
env state: ready
source   : dedicated
launcher : C:\Users\<user>\.droidasc\venv\Scripts\python.exe -m droidasc
version  : <installed droidasc version>
status   : OK
```

The first `doctor` run only inspects; it does not create the environment. Run
`setup` (or any analysis command) once to bootstrap it.

## Quick start

```bash
SKILL=~/.workbuddy/skills/droidasc
ASC="python $SKILL/scripts/asc.py"
```

```bash
# APK triage
$ASC getmanifest app.apk -o AndroidManifest.xml
$ASC listclass   app.apk --prefix com.example -o classes.txt
$ASC getclass    app.apk com.example.Main -o Main.java
$ASC disassemble app.apk com.example.Main --method 'run(I)V'

# Cross references (string/type patterns are regular expressions)
$ASC findrefs app.apk --threads 8 string 'https?://' -o urls.txt
$ASC findrefs app.apk method verifySign --class com.example.SignUtil
$ASC findrefs app.apk extends android.app.Activity
$ASC findrefs app.apk impl android.os.IInterface

# Raw DEX works the same way
$ASC listclass classes.dex
$ASC getclass  classes.dex com.example.Main
$ASC findrefs  classes.dex string token
```

Class names accept both dotted (`com.example.Main`) and Dalvik
(`Lcom/example/Main;`) forms.

## Subcommands

| Purpose | Command |
|---|---|
| List all classes | `asc.py listclass <input> [--prefix com.example] [-o FILE]` |
| Decode AndroidManifest.xml | `asc.py getmanifest <input> [-o FILE]` |
| Decompile one class to Java | `asc.py getclass <input> <class> [-o FILE]` |
| Disassemble to smali | `asc.py disassemble <input> <class> [--debuginfo] [--method 'sig'] [-o FILE]` |
| Find string references | `asc.py findrefs <input> string <regex>` |
| Find type references | `asc.py findrefs <input> type <descriptor-fragment>` |
| Find method references | `asc.py findrefs <input> method <name> [--class <declaring-class>] [--fuzzy-class]` |
| Find field references | `asc.py findrefs <input> field <name> [--class <declaring-class>] [--fuzzy-class]` |
| Find subclasses | `asc.py findrefs <input> extends <class>` |
| Find interface implementations | `asc.py findrefs <input> impl <interface>` |

Common options: `--threads N` (default 8; use 8–16 for large APKs), `--debug`
(timing diagnostics), `-o FILE` (write output to a file). For `findrefs`,
`--threads` / `--debug` must come **before** the query type (`string`, `type`,
`method`, `field`, `extends`, `impl`); `-o` may come last.

### Wrapper management commands

| Command | Description |
|---|---|
| `asc.py setup [--force]` | Create (or repair) the dedicated environment with the latest `droidasc`; `--force` deletes and rebuilds it |
| `asc.py update [--pre]` | Upgrade `droidasc` and its dependencies to the latest PyPI release; prints `before / after / status`. `--pre` allows pre-releases |
| `asc.py doctor` | Read-only inspection of wrapper, Python, environment directory/state, launcher, version, status |
| `asc.py --help` | Wrapper help |

## Input formats

| Input | Behavior |
|---|---|
| `.apk` | Analyzed directly |
| `.zip` with root-level `classes*.dex` | Analyzed directly; multi-DEX and DEX 041 containers supported |
| Raw `.dex` (`dex\n035\0` … `041`) | Auto-packed into a temporary STORED ZIP as `classes.dex`, then removed after the command; `getmanifest` is unavailable (manifest lives in the APK) |
| `.xapk` / `.apks` containers with nested APKs | Rejected with an actionable message: unzip and pass an inner APK |
| ZIP with no root-level `classes*.dex` | Rejected for class/reference commands with a clear message |

## Output behavior

| Command | stdout | With `-o FILE` |
|---|---|---|
| `getclass` | Java-style source | still prints to stdout and writes the file |
| `disassemble` | smali | writes the file only |
| `listclass` | one Dalvik descriptor per line | writes the file only |
| `getmanifest` | formatted XML | still prints and writes the file |
| `findrefs` | reference lines | still prints and writes the file |

Reference output format:

```
<dex> | <containing class>-><containing method> | matched=(<matched target>)
classes.dex | Lcom/example/Test;->first | matched=(token)
classes.dex | Landroidx/core/app/ComponentActivity; extends Landroid/app/Activity;
```

## Dedicated environment

`droidasc` runs from its own virtualenv, isolated from the host and from
WorkBuddy's managed Python environments.

- **Default location**: `~/.droidasc/venv` (override with `DROIDASC_VENV`).
- **First use**: runs `python -m venv` and `pip install droidasc` (latest PyPI
  release) with progress on stderr (`[droidasc] one-time setup: ...`).
- **Later calls**: reuse the environment directly (`<venv>/Scripts/python.exe -m
  droidasc` on Windows, `<venv>/bin/python -m droidasc` elsewhere) — no pip, no
  network.
- **Concurrency**: first-time creation is guarded by a `~/.droidasc/venv.lock`
  directory lock that records the owner's process id. A lock whose owner is
  gone is cleared at once; any lock older than 10 min is treated as stale.
- **Failure handling**: if pip fails, it retries once through
  `127.0.0.1:7890` when that port is listening; if still failing, the wrapper
  temporarily falls back to any existing `droidasc` on the machine and prints a
  warning (`source: fallback`). The next call tries the dedicated environment
  again.
- **Pinning (optional)**: set `DROIDASC_VERSION=0.1.2.post6` (or any pip
  requirement such as `droidasc>=0.1.2`). Unset or `latest` tracks the latest
  release.
- **Launcher resolution order**: dedicated environment → auto-create →
  fallback (`DROIDASC_CMD`, `PATH`, WorkBuddy envs, current interpreter).

## Environment variables

| Variable | Purpose |
|---|---|
| `DROIDASC_VENV` | Override the dedicated virtualenv path (default `~/.droidasc/venv`) |
| `DROIDASC_VERSION` | Pin a `droidasc` version or requirement; default = latest |
| `DROIDASC_CMD` | Force a specific `droidasc` executable (fallback only) |

## Project structure

```
ASC-skill/
├── skills/
│   └── droidasc/
│       ├── SKILL.md                  # Agent-facing skill instructions (Chinese)
│       ├── scripts/
│       │   └── asc.py                # Unified launcher: dedicated env + raw DEX support
│       └── references/
│           ├── commands.md           # Full CLI reference, matching semantics, output samples, exit codes
│           └── workflows.md          # Analysis recipes: triage, secret hunting, call graphs, batches
├── assets/
│   ├── droidasc-icon-512.png         # Repository / SkillHub icon (512px RGBA, rounded)
│   ├── droidasc-icon-128.png         # 128px downscale
│   └── workbuddy-gui-install.png     # Screenshot for the WorkBuddy GUI install section
├── README.md                         # Project documentation, English (default)
├── README.zh-CN.md                   # Project documentation, Chinese
├── skills.sh.json                    # skills.sh registry grouping
├── .github/workflows/package.yml     # Tag push → validate + package SkillHub zip + Release
├── tests/
│   └── test_asc.py                   # Wrapper unit tests (stdlib unittest, run in CI)
├── LICENSE                           # Apache-2.0
└── .gitattributes / .gitignore
```

## Exit codes (`scripts/asc.py`)

| Code | Meaning |
|---|---|
| 0 | Success (or `--help`, `doctor`, `setup`, `update`) |
| 1 | Upstream `droidasc` error, or `setup` / `update` failure |
| 2 | Wrapper pre-check failed: `getmanifest` on raw DEX, nested APK container, no root-level `classes*.dex` |
| 127 | Dedicated environment could not be created and no fallback `droidasc` exists |
| 130 | Interrupted (Ctrl+C) |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `droidasc not available` / `source: fallback` | Run `python "$SKILL/scripts/asc.py" setup` and read the pip output; check `doctor`; or set `DROIDASC_CMD` to an existing executable |
| `Error: Class L...; not found in APK.` | Confirm the descriptor via `listclass <input> --prefix <fragment>` |
| `Error: EOCD not found` | Input is not a valid APK/ZIP/DEX; check extension, truncation or encryption |
| `Input looks like a container archive (XAPK/APKS) ...` | Unzip the container and pass an inner `.apk` |
| `getmanifest needs an APK ...` | Manifest only exists in the APK; use other subcommands for raw DEX |
| `findrefs method ... --class X` returns nothing | `--class` is the member's **declaring** class; drop it or add `--fuzzy-class` |
| Decompiled source looks odd/incomplete | Inspect smali with `disassemble`; R8-optimized code may decompile approximately |

## Credits and license

- Upstream engine: [MG1937/ASC](https://github.com/MG1937/ASC) — Apache-2.0.
  ASC builds on the Androguard project for Android reverse-engineering and DEX
  analysis foundations.
- This skill: wrapper script, dedicated-environment management, documentation
  and references. Released under Apache-2.0 (see [LICENSE](LICENSE)).

## See also

- [SKILL.md](skills/droidasc/SKILL.md) — agent instructions (Chinese)
- [references/commands.md](skills/droidasc/references/commands.md) — complete CLI reference
- [references/workflows.md](skills/droidasc/references/workflows.md) — analysis recipes
- Upstream: <https://github.com/MG1937/ASC> · Rust port: <https://github.com/MG1937/rust_ASC>
