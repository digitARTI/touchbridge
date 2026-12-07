"""The one-command installers, and the package they install."""
import importlib
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class PackageTest(unittest.TestCase):
    def setUp(self):
        import tomllib

        self.project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def test_it_installs_the_same_libraries_as_the_requirements_file(self):
        wanted = [line for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").split("\n")
                  if line and not line.startswith(("setuptools", "wheel"))]
        self.assertEqual(self.project["project"]["dependencies"], wanted)

    def test_the_command_starts_the_server(self):
        module, function = self.project["project"]["scripts"]["touchbridge"].split(":")
        self.assertTrue(callable(getattr(importlib.import_module(module), function)))

    def test_the_web_pages_travel_with_the_package(self):
        self.assertIn("static/*", self.project["tool"]["setuptools"]["package-data"]["touchbridge.app"])


class ScriptsTest(unittest.TestCase):
    def test_both_install_the_published_code_with_a_python_that_works(self):
        for name in ("install.sh", "install.ps1"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("https://github.com/digitARTI/touchbridge/archive/refs/heads/main.zip", text, name)
            self.assertRegex(text, r"--python 3\.12", name)
            text.encode("ascii")  # Windows PowerShell 5 misreads anything else

    @unittest.skipIf(sys.platform == "win32", "a Unix shell script")
    def test_mac_script_installs_and_leaves_an_icon_that_starts_touchbridge(self):
        home = Path(tempfile.mkdtemp()) / "casa con spazi"
        tools = home / "tools"
        desktop = home / "Desktop"
        for folder in (tools, desktop):
            folder.mkdir(parents=True)
        calls = home / "calls"

        def program(path, body):
            path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
            path.chmod(path.stat().st_mode | stat.S_IXUSR)

        program(tools / "uv", f'echo "$@" >> "{calls}"\n[ "$1 $2 $3" = "tool dir --bin" ] && echo "{tools}"\nexit 0\n')
        program(tools / "touchbridge", 'echo "avviato $*"\n')
        env = {"HOME": str(home), "PATH": f"{tools}:/usr/bin:/bin", "TOUCHBRIDGE_SOURCE": "/tmp/codice.zip"}
        done = subprocess.run(["sh", str(ROOT / "install.sh")], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("tool install --force --reinstall --python 3.12 /tmp/codice.zip", calls.read_text())
        icon = desktop / "Touchbridge.command"
        self.assertTrue(os.access(icon, os.X_OK))
        started = subprocess.run([str(icon), "--port", "9000"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(started.stdout.strip(), "avviato --port 9000")

    @unittest.skipIf(sys.platform == "win32", "a Unix shell script")
    def test_mac_script_stops_if_the_installation_fails(self):
        home = Path(tempfile.mkdtemp())
        (home / "Desktop").mkdir()
        uv = home / "uv"
        uv.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        uv.chmod(0o755)
        env = {"HOME": str(home), "PATH": f"{home}:/usr/bin:/bin"}
        done = subprocess.run(["sh", str(ROOT / "install.sh")], env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse((home / "Desktop" / "Touchbridge.command").exists())


if __name__ == "__main__":
    unittest.main()
