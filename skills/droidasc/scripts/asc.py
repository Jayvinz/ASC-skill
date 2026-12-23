#!/usr/bin/env python3
"""ASC (droidasc) launcher with a dedicated Python environment and raw-DEX support.

Two jobs:

1. Dedicated environment: droidasc runs from its own virtualenv
   (``~/.droidasc/venv`` by default, override with ``DROIDASC_VENV``). It is
   created once on first use and reused on every later call. No dependency on
   the host Python environment (except the stdlib needed to run this file).
2. Raw-DEX support: upstream ``droidasc`` only accepts APK/ZIP archives that
   carry ``classes*.dex`` at the archive root. This wrapper sniffs the input by
   magic bytes and, for a raw DEX, packs it into a temporary single-entry ZIP
   (STORED, no re-compression) so every upstream subcommand (getclass /
   disassemble / listclass / findrefs) works unchanged.

Standard library only: any Python 3.8+ interpreter can run this file.

Usage:
    python asc.py <subcommand> <input> [upstream args...]
    python asc.py setup [--force]   # create / rebuild the dedicated env now
    python asc.py update [--pre]    # upgrade droidasc + deps to the latest release
    python asc.py doctor            # inspect env + launcher (read-only)
"""

import glob
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

DEX_MAGIC = b"dex\n"
ZIP_MAGICS = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
SUBCMDS = ("getclass", "disassemble", "listclass", "getmanifest", "findrefs")
# Upstream options that take a separate value argument.
VALUE_OPTIONS = ("-o", "--class", "--threads", "--method", "--prefix")

# By default the dedicated env tracks the latest PyPI release (droidasc is
# iterating fast). Set DROIDASC_VERSION to pin a specific version instead.
DEFAULT_VENV = os.path.join("~", ".droidasc", "venv")
PROXY_HOST = "127.0.0.1"
PROXY_PORT = 7890
LOCK_STALE_SECONDS = 600
LOCK_WAIT_SECONDS = LOCK_STALE_SECONDS + 60


def eprint(*args):
    print(*args, file=sys.stderr)


def sniff(path):
    """Return 'dex', 'zip' or None based on file magic."""
    try:
        with open(path, "rb") as fp:
            head = fp.read(8)
    except OSError:
        return None
    if len(head) >= 8 and head[:4] == DEX_MAGIC and head[7:8] == b"\x00":
        return "dex"
    if head[:4] in ZIP_MAGICS:
        return "zip"
    return None


# --------------------------------------------------------------------------
# Dedicated environment
# --------------------------------------------------------------------------

def env_dir():
    raw = os.environ.get("DROIDASC_VENV") or DEFAULT_VENV
    return os.path.abspath(os.path.expanduser(raw))


def _venv_python(venv):
    if os.name == "nt":
        return os.path.join(venv, "Scripts", "python.exe")
    return os.path.join(venv, "bin", "python")


def _env_has_droidasc(venv):
    if not os.path.isfile(_venv_python(venv)):
        return False
    if os.name == "nt":
        pkgs = [os.path.join(venv, "Lib", "site-packages", "droidasc")]
    else:
        pkgs = glob.glob(os.path.join(venv, "lib", "python*", "site-packages", "droidasc"))
    return any(os.path.isdir(p) for p in pkgs)


def dedicated_launcher():
    """Launcher list when the dedicated env is ready, else None (fast check)."""
    venv = env_dir()
    if _env_has_droidasc(venv):
        return [_venv_python(venv), "-m", "droidasc"]
    return None


def _proxy_available(host=PROXY_HOST, port=PROXY_PORT):
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _package_spec():
    """Pip requirement for droidasc. Default: latest release from PyPI."""
    pin = (os.environ.get("DROIDASC_VERSION") or "").strip()
    if not pin or pin.lower() == "latest":
        return "droidasc"
    if pin.startswith("droidasc"):
        return pin
    return f"droidasc=={pin}"


def _pip_install(py, extra=(), upgrade=False):
    cmd = [
        py, "-m", "pip", "install",
        "--disable-pip-version-check", "--no-input",
    ]
    if upgrade:
        cmd.append("--upgrade")
    cmd.extend(extra)
    cmd.append(_package_spec())
    return subprocess.run(cmd).returncode


def _pip_install_with_proxy_retry(py, extra=(), upgrade=False):
    rc = _pip_install(py, extra=extra, upgrade=upgrade)
    if rc != 0:
        # Downloads that fail are retried through the local proxy client,
        # injected on this command line only (nothing is persisted).
        if _proxy_available():
            eprint(f"[droidasc] direct install failed; retrying via local proxy "
                   f"{PROXY_HOST}:{PROXY_PORT}")
            rc = _pip_install(py, extra=("--proxy", f"http://{PROXY_HOST}:{PROXY_PORT}", *extra),
                              upgrade=upgrade)
    return rc


def _launcher_version(launcher):
    try:
        proc = subprocess.run(
            launcher + ["--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    except OSError:
        return ""
    return proc.stdout.strip() if proc.returncode == 0 else ""


def _pid_alive(pid):
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _lock_is_stale(lock):
    """Stale when the owner process is gone, or the lock is older than the limit."""
    try:
        with open(os.path.join(lock, "pid"), encoding="utf8") as fp:
            pid = int(fp.read().strip())
    except (OSError, ValueError):
        pid = None
    if pid is not None and not _pid_alive(pid):
        return True
    try:
        return time.time() - os.path.getmtime(lock) > LOCK_STALE_SECONDS
    except OSError:
        return False


def _remove_lock(lock):
    try:
        os.remove(os.path.join(lock, "pid"))
    except OSError:
        pass
    try:
        os.rmdir(lock)
    except OSError:
        pass


def _release_own_lock(lock):
    """Remove the lock only if this process still owns it."""
    try:
        with open(os.path.join(lock, "pid"), encoding="utf8") as fp:
            if fp.read().strip() != str(os.getpid()):
                return
    except OSError:
        pass
    _remove_lock(lock)


def bootstrap_env(force=False):
    """Create (or repair) the dedicated venv. Returns launcher list or None."""
    venv = env_dir()
    lock = venv + ".lock"

    # Single-flight lock: concurrent first runs wait instead of racing on pip.
    deadline = time.time() + LOCK_WAIT_SECONDS
    while True:
        try:
            os.makedirs(os.path.dirname(venv) or ".", exist_ok=True)
            os.mkdir(lock)
            try:
                with open(os.path.join(lock, "pid"), "w", encoding="utf8") as fp:
                    fp.write(str(os.getpid()))
            except OSError:
                pass
            break
        except FileExistsError:
            if not force:
                ready = dedicated_launcher()
                if ready:
                    return ready
            if _lock_is_stale(lock):
                _remove_lock(lock)
                continue
            if time.time() > deadline:
                eprint(f"[droidasc] timed out waiting for environment lock: {lock}")
                return None
            time.sleep(0.5)
        except OSError as exc:
            eprint(f"[droidasc] cannot create lock {lock}: {exc}")
            return None

    try:
        if force and os.path.isdir(venv):
            try:
                shutil.rmtree(venv)
            except OSError as exc:
                eprint(f"[droidasc] cannot remove old environment {venv}: {exc}")
                return None
        if _env_has_droidasc(venv):
            return dedicated_launcher()

        py = _venv_python(venv)
        if not os.path.isfile(py):
            if os.path.isdir(venv):
                shutil.rmtree(venv, ignore_errors=True)
            eprint(f"[droidasc] one-time setup: creating dedicated Python environment at {venv}")
            proc = subprocess.run([sys.executable, "-m", "venv", venv])
            if proc.returncode != 0 or not os.path.isfile(py):
                eprint("[droidasc] failed to create the virtualenv (python -m venv)")
                return None

        spec = _package_spec()
        label = spec if spec != "droidasc" else "droidasc (latest)"
        eprint(f"[droidasc] one-time setup: installing {label} ...")
        rc = _pip_install_with_proxy_retry(py)
        if rc != 0:
            eprint("[droidasc] pip install failed; the dedicated environment is incomplete.")
            return None

        if not _env_has_droidasc(venv):
            eprint("[droidasc] install finished but droidasc was not found in the environment")
            return None
        launcher = dedicated_launcher()
        if not _launcher_version(launcher):
            eprint("[droidasc] droidasc is installed but does not start; run `setup --force`")
            return None
        return launcher
    finally:
        _release_own_lock(lock)


def find_fallback_launcher():
    """Existing droidasc outside the dedicated env (used only if setup fails)."""
    env = os.environ.get("DROIDASC_CMD")
    if env:
        return [env]

    exe = shutil.which("droidasc")
    if exe:
        return [exe]

    # WorkBuddy ships droidasc in its managed Python env; look there next.
    home = os.path.expanduser("~")
    envs_dir = os.path.join(home, ".workbuddy", "binaries", "python", "envs")
    if os.path.isdir(envs_dir):
        for name in sorted(os.listdir(envs_dir)):
            if os.name == "nt":
                cand = os.path.join(envs_dir, name, "Scripts", "droidasc.exe")
            else:
                cand = os.path.join(envs_dir, name, "bin", "droidasc")
            if os.path.isfile(cand):
                return [cand]

    probe = subprocess.run(
        [sys.executable, "-c", "import droidasc"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if probe.returncode == 0:
        return [sys.executable, "-m", "droidasc"]
    return None


def resolve_launcher(auto_create=True):
    """Return (launcher, source). source is 'dedicated' or 'fallback'."""
    launcher = dedicated_launcher()
    if launcher:
        return launcher, "dedicated"
    if auto_create:
        launcher = bootstrap_env()
        if launcher:
            return launcher, "dedicated"
    launcher = find_fallback_launcher()
    if launcher:
        if auto_create:
            eprint("[droidasc] WARNING: dedicated environment unavailable; "
                   "falling back to: " + " ".join(launcher))
        return launcher, "fallback"
    return None, None


def locate_input(argv):
    """Index of the input file inside argv (argv[0] is the subcommand)."""
    skip_next = False
    for i in range(1, len(argv)):
        arg = argv[i]
        if skip_next:
            skip_next = False
            continue
        if arg in VALUE_OPTIONS:
            skip_next = True
            continue
        if arg.startswith("-"):
            continue
        if os.path.isfile(arg) and sniff(arg) is not None:
            return i
    return None


def zip_report(path):
    """Inspect a ZIP-like input. Returns (root_dex, nested_apks, has_manifest)."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
    except (zipfile.BadZipFile, OSError, RuntimeError):
        return None
    root_dex = [
        n for n in names
        if "/" not in n and n.startswith("classes") and n.endswith(".dex")
    ]
    nested_apks = [n for n in names if n.lower().endswith(".apk")]
    has_manifest = "AndroidManifest.xml" in names
    return root_dex, nested_apks, has_manifest


def run_launcher(launcher, argv):
    try:
        proc = subprocess.run(launcher + argv)
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        eprint(f"[droidasc] cannot run launcher {' '.join(launcher)}: {exc}")
        return 127
    return proc.returncode


def cmd_doctor():
    venv = env_dir()
    ready = _env_has_droidasc(venv)
    print("wrapper  :", os.path.abspath(__file__))
    print("python   :", sys.executable)
    print("env dir  :", venv)
    print("env state:", "ready" if ready else "not created yet (auto-created on first use; run `setup` to create now)")
    launcher, source = resolve_launcher(auto_create=False)
    if not launcher:
        print("status   : ERROR - droidasc is not available")
        print("fix      : python asc.py setup   (creates the dedicated environment)")
        return 1
    print("source   :", source)
    print("launcher :", " ".join(launcher))
    ver = _launcher_version(launcher)
    print("version  :", ver or "unknown")
    if not ver:
        print("status   : ERROR - launcher failed")
        return 1
    print("status   : OK")
    print("update   : python asc.py update   (upgrade droidasc to the latest release)")
    return 0


def cmd_setup(argv):
    force = "--force" in argv or "-f" in argv
    launcher = bootstrap_env(force=force)
    if not launcher:
        eprint("setup failed")
        return 1
    ver = _launcher_version(launcher)
    if not ver:
        eprint("setup failed: droidasc in the dedicated environment does not run")
        return 1
    print("environment:", env_dir())
    print("droidasc   :", ver)
    print("status     : OK")
    return 0


def cmd_update(argv):
    pre = "--pre" in argv
    venv = env_dir()
    if not _env_has_droidasc(venv):
        # Nothing installed yet: create the dedicated env with the latest release.
        launcher = bootstrap_env()
        if not launcher:
            eprint("update failed: could not create the dedicated environment")
            return 1
        print("environment:", venv)
        print("droidasc   :", _launcher_version(launcher) or "unknown")
        print("status     : OK (environment created with the latest release)")
        return 0

    py = _venv_python(venv)
    launcher = [py, "-m", "droidasc"]
    before = _launcher_version(launcher) or "unknown"
    extra = ("--pre",) if pre else ()
    eprint(f"[droidasc] updating droidasc in {venv} (installed: {before}) ...")
    rc = _pip_install_with_proxy_retry(py, extra=extra, upgrade=True)
    if rc != 0:
        eprint("update failed")
        return 1
    after = _launcher_version(launcher) or "unknown"
    print("environment:", venv)
    print("before     :", before)
    print("after      :", after)
    print("status     :", "updated" if after != before else "already up to date")
    return 0


def main(argv):
    if not argv:
        print(__doc__.strip())
        return 0
    if argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    if argv[0] == "doctor":
        return cmd_doctor()
    if argv[0] == "setup":
        return cmd_setup(argv[1:])
    if argv[0] == "update":
        return cmd_update(argv[1:])

    if argv[0] not in SUBCMDS:
        # --version / -V / anything else: hand over unchanged.
        launcher, _source = resolve_launcher()
        if not launcher:
            eprint("droidasc not available. Run `python asc.py setup` to create the dedicated environment.")
            return 127
        return run_launcher(launcher, argv)

    launcher, _source = resolve_launcher()
    if not launcher:
        eprint(
            "droidasc not available.\n"
            "Run `python asc.py setup` to create the dedicated environment\n"
            "(or set DROIDASC_CMD to an existing droidasc executable).\n"
            "Run `python asc.py doctor` to inspect the lookup."
        )
        return 127

    subcmd = argv[0]
    idx = locate_input(argv)
    if idx is None:
        # Missing / unknown input: let upstream emit its own error message.
        return run_launcher(launcher, argv)

    input_path = argv[idx]
    kind = sniff(input_path)

    if kind == "dex":
        if subcmd == "getmanifest":
            eprint(
                "getmanifest needs an APK: AndroidManifest.xml does not exist in a raw DEX.\n"
                "Run getmanifest on the source APK; use listclass/getclass/disassemble/findrefs on the DEX."
            )
            return 2

        # Pack the raw DEX into a temporary STORED zip (classes.dex at root)
        # and let upstream run its normal APK path against it.
        fd, tmp_path = tempfile.mkstemp(prefix="droidasc_", suffix=".apk")
        os.close(fd)
        try:
            with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_STORED) as zf:
                zf.write(input_path, "classes.dex")
            new_argv = list(argv)
            new_argv[idx] = tmp_path
            return run_launcher(launcher, new_argv)
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    if kind == "zip":
        report = zip_report(input_path)
        if report is not None:
            root_dex, nested_apks, has_manifest = report
            if not root_dex:
                if nested_apks and not has_manifest:
                    eprint(
                        "Input looks like a container archive (XAPK/APKS) with "
                        f"{len(nested_apks)} nested APK(s) and no classes*.dex at its root.\n"
                        "Unzip it and pass one inner APK to droidasc, e.g.:\n"
                        "  unzip -o <archive> -d <dir>   then   ... <dir>/<name>.apk"
                    )
                    return 2
                if subcmd in SUBCMDS and subcmd != "getmanifest":
                    eprint(
                        "No classes*.dex at the archive root; upstream droidasc only scans "
                        "root-level classes*.dex entries."
                    )
                    return 2
        return run_launcher(launcher, argv)

    # Unrecognized content: pass through so upstream reports the error.
    return run_launcher(launcher, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
