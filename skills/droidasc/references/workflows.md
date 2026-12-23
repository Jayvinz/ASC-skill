# droidasc 分析配方

约定（Git Bash / Linux / macOS；PowerShell 把 `$SKILL` 换成 `%USERPROFILE%\.workbuddy\skills\droidasc` 并使用引号）：

```bash
SKILL="$HOME/.workbuddy/skills/droidasc"
ASC="python $SKILL/scripts/asc.py"
```

以下 `$ASC ...` 表示展开成 `python .../asc.py ...`；若在非交互脚本里用，直接写完整命令或先 `SKILL=...` 再 `python "$SKILL/scripts/asc.py"`。

---

## 配方 1：APK 三分钟初筛

```bash
APP=target.apk; OUT=analysis; mkdir -p "$OUT"

# 1) Manifest（包名、权限、组件、入口 Activity）
$ASC getmanifest "$APP" -o "$OUT/manifest.xml" >/dev/null
grep -oE 'package="[^"]+"|android:name="[^"]+"|uses-permission[^>]*' "$OUT/manifest.xml" | head -40

# 2) 类清单（落盘后本地过滤）
$ASC listclass "$APP" -o "$OUT/classes.txt"
wc -l "$OUT/classes.txt"
# 包分布 top 20：取 "Lpkg/sub/Cls;" 的包段
sed -E 's#^L(.*)/[^/]+;$#\1#' "$OUT/classes.txt" | sort | uniq -c | sort -rn | head -20

# 3) 可疑类名（加固壳/反射/加载器/root/风控/网络）
grep -iE 'shell|stub|proxy|loader|reflect|dexclass|root|hook|xposed|frida|sign|security|crypto|http|socket' "$OUT/classes.txt" | head -30

# 4) 入口与四大组件候选
$ASC findrefs "$APP" extends android.app.Activity          -o "$OUT/activities.txt" >/dev/null
$ASC findrefs "$APP" extends android.app.Service           -o "$OUT/services.txt"   >/dev/null
$ASC findrefs "$APP" extends android.content.BroadcastReceiver -o "$OUT/receivers.txt" >/dev/null
$ASC findrefs "$APP" extends android.content.ContentProvider   -o "$OUT/providers.txt" >/dev/null
```

读 `manifest.xml` 时优先看：`android:exported="true"`、`<intent-filter>`、`android:permission`、`android:debuggable`、`android:allowBackup`、`usesCleartextTraffic`。

## 配方 2：从字符串线索定位代码

```bash
# URL / 域名 / 接口路径（正则；-o 落盘，stdout 丢弃）
$ASC findrefs "$APP" string 'https?://' -o "$OUT/urls.txt" >/dev/null

# 密钥/令牌/口令字面量（正则或关键词逐个搜）
for p in 'api[_-]?key' 'secret' 'password' 'passwd' 'Bearer ' 'Authorization' 'aes' 'signature' 'token'; do
  echo "### $p"
  $ASC findrefs "$APP" string "$p" | head -20
done

# 命中行形如：classes.dex | Lcom/x/Auth;->login | matched=(https://api.example.com/v1/login)
# 直接反编译命中行里 "|" 后面的类（去掉 ; 和 L 前后缀）：
$ASC getclass "$APP" com.x.Auth -o "$OUT/Auth.java" >/dev/null
$ASC disassemble "$APP" com.x.Auth -o "$OUT/Auth.smali"
```

要点：`string` 查询是**正则**，搜字面括号/方括号要加反斜杠；`.` 会通配任意字符。命中粒度是方法。

## 配方 3：谁调用了这个方法 / 谁读写这个字段

```bash
# 按方法名全局搜（不知道声明类时）
$ASC findrefs "$APP" method verifySign | head -30

# 已知声明类（--class 是声明类，不是调用方）
$ASC findrefs "$APP" method verifySign --class com.x.SignUtil

# 声明类只记得片段
$ASC findrefs "$APP" method verifySign --class sign --fuzzy-class

# 字段读写点
$ASC findrefs "$APP" field deviceId | head -30
$ASC findrefs "$APP" field deviceId --class com.x.DeviceInfo

# 对每个命中方法深入：反汇编目标方法核对调用上下文
$ASC disassemble "$APP" Lcom/x/PayActivity\; --method 'onCreate(Landroid/os/Bundle;)V'
```

规则：`--class` 写**被引用成员的声明类**；`findrefs method` 命中行里 `|` 右侧是"包含该调用的方法"（调用方），`matched=(...)` 里是真正被引用的目标。

## 配方 4：枚举实现类 / 子类（SDK 入口、AIDL、插件化）

```bash
$ASC findrefs "$APP" impl android.os.IInterface        # AIDL / Binder 服务实现
$ASC findrefs "$APP" impl java.lang.Runnable            # 线程/异步任务
$ASC findrefs "$APP" extends android.app.Application
$ASC findrefs "$APP" extends com.x.BaseSdk              # 某 SDK 基类（点分或 Dalvik 均可）
```

`extends`/`impl` 只查 class_def 直接声明的父类/接口，不含传递关系；对结果再查一轮即可展开多级继承。

## 配方 5：只拿到 DEX（脱壳 dump / split dex / 从 APK 抽出）

裸 `.dex` 直接当输入，包装器自动处理，不需要手工打包：

```bash
$ASC listclass classes.dex
$ASC getclass classes.dex com.x.Main -o Main.java
$ASC disassemble classes.dex com.x.Main --method 'run()V'
$ASC findrefs classes.dex string 'https?://'
$ASC findrefs classes.dex extends android.app.Activity
# getmanifest 不可用（manifest 不在 dex 里）——有原 APK 时对它跑 getmanifest
```

**多个 dex 想合并分析**（跨 dex 的 listclass / findrefs / getclass 一次搞定）：把所有 dex 按 `classes.dex`、`classes2.dex`… 命名放在同一目录，打成根目录 ZIP 再传给 asc.py：

```bash
(cd extracted && zip -0 -q ../bundle.zip classes.dex classes2.dex classes3.dex)
$ASC listclass bundle.zip
$ASC findrefs bundle.zip --threads 8 string token
$ASC getclass bundle.zip com.x.Main
```

跨 dex 引用（`classes2.dex` 里调用 `classes.dex` 里的方法）也能被 `findrefs` 搜到；条目名必须是归档根级的 `classes*.dex`（`zip -0` 存储不压缩更快；勿用会带目录前缀的打包方式）。

## 配方 6：批量分析多个 APK

```bash
mkdir -p "$OUT"
for f in apks/*.apk; do
  b=$(basename "$f" .apk)
  $ASC listclass "$f" -o "$OUT/$b.classes.txt"
  $ASC getmanifest "$f" -o "$OUT/$b.manifest.xml" >/dev/null
  $ASC findrefs "$f" --threads 4 string 'https?://' -o "$OUT/$b.urls.txt" >/dev/null
  echo "done: $b ($(wc -l < "$OUT/$b.classes.txt") classes)"
done
```

ASC 内存占用低（几十 MB 级）、零磁盘缓存，可连续跑很多个；需要并行时每个进程 `--threads 4`，同时跑 2–4 个即可，不要与 `--threads 16` 叠满。

## 配方 7：大 APK 与输出量控制

- 扫描阶段 `--threads 8~16`；单类操作不用加。
- `listclass` / `findrefs` 一律 `-o` 落盘，再 `grep -i`、`wc -l`、`sed -n '1,80p'` 分段读，避免一次灌进上下文。
- `getclass` 即使带 `-o` 也会打印源码，脚本里重定向 `>/dev/null`。
- `findrefs` 带 `-o` 同样会打印 stdout，不想刷屏加 `>/dev/null`。
- 反汇编只看一个方法：`disassemble <in> <class> --method 'name(args)ret'`；签名不确定就先 `getclass` 看 Java 声明（或先全类 disassemble 找 `## METHOD:` 行）。
- 反编译结果可疑时（R8 优化过的代码可能不完整）：用 `disassemble --debuginfo` 看真实指令流；方法内联导致找不到原逻辑时用 `findrefs method` 找被内联前的调用点/合成 lambda 类（`$$ExternalSyntheticLambda`、`lambda$...` 命名会直接暴露原方法名）。

## 配方 8：一条龙（字符串命中 → 交叉引用 → 读源码）

1. `$ASC findrefs app.apk string 'encrypt' -o enc.txt` — 得到 `classes.dex | Lcom/x/Crypto;->encode | matched=(...)`
2. `$ASC getclass app.apk com.x.Crypto -o Crypto.java` — 读实现
3. `$ASC findrefs app.apk method encode --class com.x.Crypto` — 谁调用它
4. 对调用方 `getclass` 或 `disassemble --method` 读上下文；字段藏值就 `findrefs field <名>` 顺藤摸瓜
5. 需要看协议/常量字符串：再对命中的常量或 URL 做 `findrefs string`
