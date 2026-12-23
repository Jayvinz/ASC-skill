import importlib.util
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

ASC_PATH = Path(__file__).resolve().parents[1] / "skills" / "droidasc" / "scripts" / "asc.py"
_spec = importlib.util.spec_from_file_location("asc", ASC_PATH)
asc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(asc)

DEX_HEADER = b"dex\n035\x00" + b"\x00" * 104
APK_HEADER = b"PK\x03\x04" + b"\x00" * 104


def write(path, data):
    Path(path).write_bytes(data)
    return str(path)


class SniffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_dex_magic(self):
        p = write(os.path.join(self.tmp.name, "a.dex"), DEX_HEADER)
        self.assertEqual(asc.sniff(p), "dex")

    def test_zip_magic(self):
        p = write(os.path.join(self.tmp.name, "a.apk"), APK_HEADER)
        self.assertEqual(asc.sniff(p), "zip")

    def test_unknown_and_missing(self):
        p = write(os.path.join(self.tmp.name, "a.bin"), b"hello world")
        self.assertIsNone(asc.sniff(p))
        self.assertIsNone(asc.sniff(os.path.join(self.tmp.name, "missing.apk")))


class ZipReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def make_zip(self, name, entries):
        p = os.path.join(self.tmp.name, name)
        with zipfile.ZipFile(p, "w") as zf:
            for e in entries:
                zf.writestr(e, b"x")
        return p

    def test_root_dex_and_manifest(self):
        p = self.make_zip(
            "app.apk",
            ["classes.dex", "classes2.dex", "lib/arm64-v8a/libx.so", "AndroidManifest.xml"],
        )
        root_dex, nested, manifest = asc.zip_report(p)
        self.assertEqual(root_dex, ["classes.dex", "classes2.dex"])
        self.assertEqual(nested, [])
        self.assertTrue(manifest)

    def test_nested_apk_container(self):
        p = self.make_zip("bundle.xapk", ["com.demo.apk", "manifest.json"])
        root_dex, nested, manifest = asc.zip_report(p)
        self.assertEqual(root_dex, [])
        self.assertEqual(nested, ["com.demo.apk"])
        self.assertFalse(manifest)

    def test_bad_zip(self):
        p = write(os.path.join(self.tmp.name, "bad.zip"), b"PK\x03\x04not a zip")
        self.assertIsNone(asc.zip_report(p))


class LocateInputTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dex = write(os.path.join(self.tmp.name, "old.dex"), DEX_HEADER)
        self.apk = write(os.path.join(self.tmp.name, "app.apk"), APK_HEADER)

    def test_input_after_subcommand(self):
        self.assertEqual(asc.locate_input(["getclass", self.apk, "com.Foo"]), 1)

    def test_skips_output_value_before_input(self):
        argv = ["getclass", "-o", self.dex, self.apk, "com.Foo"]
        self.assertEqual(asc.locate_input(argv), 3)

    def test_skips_class_value_before_input(self):
        argv = ["findrefs", "--class", self.apk, self.dex, "method", "foo"]
        self.assertEqual(asc.locate_input(argv), 3)

    def test_missing_input(self):
        argv = ["listclass", os.path.join(self.tmp.name, "nope.apk")]
        self.assertIsNone(asc.locate_input(argv))


class PackageSpecTest(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.pop("DROIDASC_VERSION", None)
        self.addCleanup(self.restore)

    def restore(self):
        if self._old is None:
            os.environ.pop("DROIDASC_VERSION", None)
        else:
            os.environ["DROIDASC_VERSION"] = self._old

    def test_default_latest(self):
        self.assertEqual(asc._package_spec(), "droidasc")

    def test_latest_word(self):
        os.environ["DROIDASC_VERSION"] = "latest"
        self.assertEqual(asc._package_spec(), "droidasc")

    def test_plain_version(self):
        os.environ["DROIDASC_VERSION"] = "0.1.2.post6"
        self.assertEqual(asc._package_spec(), "droidasc==0.1.2.post6")

    def test_full_requirement(self):
        os.environ["DROIDASC_VERSION"] = "droidasc>=0.1.2"
        self.assertEqual(asc._package_spec(), "droidasc>=0.1.2")


class LockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lock = os.path.join(self.tmp.name, "venv.lock")

    def make_lock(self, pid_text):
        os.mkdir(self.lock)
        if pid_text is not None:
            Path(self.lock, "pid").write_text(pid_text, encoding="utf8")

    def test_owner_alive_not_stale(self):
        self.make_lock(str(os.getpid()))
        self.assertFalse(asc._lock_is_stale(self.lock))

    def test_dead_owner_is_stale(self):
        self.make_lock("999999999")
        self.assertTrue(asc._lock_is_stale(self.lock))

    def test_old_lock_without_pid_is_stale(self):
        self.make_lock(None)
        old = time.time() - asc.LOCK_STALE_SECONDS - 10
        os.utime(self.lock, (old, old))
        self.assertTrue(asc._lock_is_stale(self.lock))

    def test_fresh_lock_without_pid_not_stale(self):
        self.make_lock(None)
        self.assertFalse(asc._lock_is_stale(self.lock))

    def test_release_own_lock(self):
        self.make_lock(str(os.getpid()))
        asc._release_own_lock(self.lock)
        self.assertFalse(os.path.exists(self.lock))

    def test_release_keeps_foreign_lock(self):
        self.make_lock("12345")
        asc._release_own_lock(self.lock)
        self.assertTrue(os.path.isdir(self.lock))

    def test_pid_liveness(self):
        self.assertFalse(asc._pid_alive(999999999))
        self.assertTrue(asc._pid_alive(os.getpid()))


if __name__ == "__main__":
    unittest.main()
