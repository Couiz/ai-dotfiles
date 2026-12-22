import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

WRAPPER = Path(__file__).resolve().parent / "wsl/wsb.exe"


@unittest.skipUnless(Path("/mnt/c").is_dir(), "needs /mnt/c")
class WrapperTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.stop = self.home / ".cache/wsb-last-stop"
        bin = self.home / "windows"
        bin.mkdir()
        real = bin / "wsb.exe"
        real.write_text('#!/bin/sh\necho "$PWD"\nprintf "<%s>\\n" "$@"\nexit 7\n')
        real.chmod(0o755)
        self.path = f"{WRAPPER.parent}:{bin}:{os.environ['PATH']}"

    def run_wsb(self, *args, cwd="/mnt/c"):
        env = os.environ | {"HOME": str(self.home), "PATH": self.path}
        return subprocess.run(["wsb.exe", *args], cwd=cwd, env=env, capture_output=True, text=True)

    def test_windows_folder_passes_through(self):
        result = self.run_wsb("exec", "-c", "cmd /c dir")
        self.assertEqual(result.stdout, "/mnt/c\n<exec>\n<-c>\n<cmd /c dir>\n")
        self.assertEqual((result.stderr, result.returncode), ("", 7))

    def test_linux_folder_is_replaced_and_reported(self):
        result = self.run_wsb("list", cwd=self.home)
        self.assertEqual(result.stdout, "/mnt/c\n<list>\n")
        self.assertIn("Next time: cd /mnt/c", result.stderr)
        self.assertEqual(len(result.stderr.splitlines()), 1)

    def test_stop_keeps_the_exit_code_and_is_remembered(self):
        self.assertEqual(self.run_wsb("stop", "--id", "1").returncode, 7)
        self.assertTrue(self.stop.exists())

    def test_waits_only_for_the_rest_of_the_pause(self):
        self.stop.parent.mkdir()
        for age, waits in ((13, True), (16, False), (-3600, False)):
            self.stop.touch()
            os.utime(self.stop, (time.time() - age,) * 2)
            start = time.monotonic()
            result = self.run_wsb("list")
            self.assertEqual("waiting" in result.stderr, waits, age)
            self.assertLess(time.monotonic() - start, 5)

    def test_missing_cli(self):
        self.path = f"{WRAPPER.parent}:/usr/bin:/bin"
        self.assertEqual(self.run_wsb("list").returncode, 127)


if __name__ == "__main__":
    unittest.main()
