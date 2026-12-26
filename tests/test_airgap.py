"""Tests for Airgapped Dependency. Run: python3 -m unittest discover -s tests
The build tests download pyserial and pip from PyPI; they are skipped when PyPI cannot be reached.

Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import airgap  # noqa: E402


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def pypi_ok():
    try:
        urllib.request.urlopen("https://pypi.org/simple/pip/", timeout=8).close()
        return True
    except Exception:
        return False


ONLINE = pypi_ok()


class Scan(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        write(self.d, "app.py", "import os, json, serial\nfrom PIL import Image\nimport helpers\nfrom mypkg import x\n"
                                "try:\n    import yaml\nexcept ImportError:\n    yaml = None\n"
                                "import importlib\nm = importlib.import_module('requests')\n")
        write(self.d, "helpers.py", "import winreg, msvcrt\n")
        write(self.d, "mypkg/__init__.py", "from . import thing\n")
        write(self.d, "tests/test_app.py", "import pytest\nimport serial\n")
        write(self.d, "tools/make_doc.py", "import playwright\n")
        write(self.d, "broken.py", "def (:\n")
        write(self.d, "requirements.txt", "pyserial>=3.5\nnumpy==2.0 ; python_version>'3.9'\n")
        write(self.d, "requirements-dev.txt", "pytest\n")
        write(self.d, "plugin.py", "import FreeCAD\n")

    def pk(self):
        return {p["package"]: p for p in airgap.scan(self.d)["packages"]}

    def test_finds_third_party_and_maps_names(self):
        p = self.pk()
        self.assertIn("pyserial", p)
        self.assertIn("Pillow", p)
        self.assertEqual(p["pyserial"]["spec"], ">=3.5")
        self.assertTrue(p["pyserial"]["selected"])

    def test_skips_stdlib_and_local(self):
        p = self.pk()
        for n in ("os", "json", "helpers", "mypkg", "winreg", "msvcrt", "importlib"):
            self.assertNotIn(n, p)

    def test_optional_and_dynamic_imports(self):
        p = self.pk()
        self.assertTrue(p["PyYAML"]["optional"])
        self.assertIn("requests", p)

    def test_dev_only_unticked(self):
        p = self.pk()
        self.assertFalse(p["playwright"]["selected"])
        self.assertFalse(p["pytest"]["selected"])
        self.assertFalse(p["pyserial"]["dev_only"])      # used by app.py too

    def test_requirements_only_package(self):
        p = self.pk()
        self.assertEqual(p["numpy"]["spec"], "==2.0")

    def test_not_on_pypi_and_errors(self):
        r = airgap.scan(self.d)
        p = {x["package"]: x for x in r["packages"]}
        self.assertFalse(p["FreeCAD"]["selected"])
        self.assertTrue(any("broken.py" in e for e in r["errors"]))


class Scripts(unittest.TestCase):
    def test_windows_script(self):
        d = tempfile.mkdtemp()
        b = os.path.join(d, "demo-airgap-windows-amd64-py3.12")
        os.makedirs(b)
        airgap.write_scripts(b, "windows-amd64", "3.12.10", "python-3.12.10-amd64.exe", "demo", [])
        raw = open(os.path.join(b, "Install.bat"), "rb").read()
        self.assertIn(b"\r\n", raw)
        self.assertNotIn(b"\r\r", raw)
        t = raw.decode()
        self.assertIn("InstallAllUsers=0", t)
        self.assertIn(r"Programs\Python\Python312\python.exe", t)
        self.assertIn("py -3.12", t)
        self.assertIn("--no-index", t)
        self.assertNotIn("{", t.replace("%~dp0", ""))      # every template field filled
        depth = 0
        for line in t.splitlines():                        # a ')' in an echo inside a ( ) block must be escaped
            s = line.strip()
            if s == ")":
                depth -= 1
                continue
            if depth and s.startswith("echo") and ")" in s.replace("^)", ""):
                self.fail("unescaped ) inside a block: " + s)
            if s.endswith("("):
                depth += 1
        self.assertEqual(depth, 0)

    def test_x86_folder_and_mac_scripts(self):
        d = tempfile.mkdtemp()
        b = os.path.join(d, "x-airgap-windows-x86-py3.11")
        os.makedirs(b)
        airgap.write_scripts(b, "windows-x86", "3.11.9", "python-3.11.9.exe", "", [])
        self.assertIn(r"Python311-32\python.exe", open(os.path.join(b, "Install.bat")).read())
        m = os.path.join(d, "x-airgap-macos-arm64-py3.12")
        os.makedirs(m)
        airgap.write_scripts(m, "macos-arm64", "3.12.10", "python-3.12.10-macos11.pkg", "", [])
        self.assertTrue(os.access(os.path.join(m, "Install.command"), os.X_OK))
        r = subprocess.run(["sh", "-n", os.path.join(m, "Install.sh")])
        self.assertEqual(r.returncode, 0)

    def test_python_urls(self):
        self.assertEqual(airgap.python_url("3.12.10", "windows-amd64"),
                         "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe")
        self.assertIsNone(airgap.python_url("3.12.10", "linux-x86_64"))


@unittest.skipUnless(ONLINE, "PyPI not reachable")
class Build(unittest.TestCase):
    def test_windows_bundle_with_fake_python(self):
        d = tempfile.mkdtemp()
        fake = os.path.join(d, "py.exe")
        open(fake, "wb").write(os.urandom(5000))
        lines = []
        r = airgap.build("", ["pyserial"], "windows-amd64", include_python=True, out_dir=d,
                         python_source="file://" + fake, say=lines.append)
        self.assertEqual(r["failed"], [])
        self.assertTrue(any(w.startswith("pyserial") for w in r["wheels"]))
        self.assertTrue(any(w.startswith("pip-") for w in r["wheels"]))
        self.assertTrue(os.path.exists(os.path.join(r["bundle"], "python", "python-3.12.10-amd64.exe")))
        self.assertTrue(os.path.getsize(r["zip"]) > 0)
        m = json.load(open(os.path.join(r["bundle"], "manifest.json")))
        self.assertEqual(m["requirements"], ["pyserial==3.5"])
        ok = subprocess.run([sys.executable, "install_check.py"], cwd=r["bundle"], capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stdout)
        with open(os.path.join(r["bundle"], "requirements.txt"), "a") as f:
            f.write("# tampered\n")
        bad = subprocess.run([sys.executable, "install_check.py"], cwd=r["bundle"], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("changed requirements.txt", bad.stdout)

    def test_linux_bundle_installs_offline(self):
        d = tempfile.mkdtemp()
        pyv = "%d.%d.0" % sys.version_info[:2]
        r = airgap.build("", ["pyserial"], "linux-x86_64", python_version=pyv, out_dir=d, make_zip=False,
                         say=lambda s: None)
        venv = os.path.join(d, "venv")
        subprocess.run([sys.executable, "-m", "venv", venv], check=True)
        env = dict(os.environ, PATH=os.path.join(venv, "bin") + os.pathsep + os.environ["PATH"])
        p = subprocess.run(["sh", "Install.sh"], cwd=r["bundle"], env=env, input="\n", capture_output=True, text=True)
        self.assertIn("Done.", p.stdout, p.stdout + p.stderr)
        chk = subprocess.run([os.path.join(venv, "bin", "python"), "-c", "import serial; print(serial.__version__)"],
                             capture_output=True, text=True)
        self.assertEqual(chk.stdout.strip(), "3.5")


    def test_packages_only_the_target_needs(self):
        d = tempfile.mkdtemp()
        r = airgap.build("", ["tqdm"], "windows-amd64", include_python=False, out_dir=d, make_zip=False, say=lambda s: None)
        self.assertTrue(any(w.startswith("colorama") for w in r["wheels"]), r["wheels"])      # Windows only
        r = airgap.build("", ["tqdm"], "linux-x86_64", include_python=False, out_dir=d, make_zip=False, say=lambda s: None)
        self.assertFalse(any(w.startswith("colorama") for w in r["wheels"]), r["wheels"])


class Server(unittest.TestCase):
    def test_other_web_pages_are_refused(self):
        import re
        import urllib.error
        root = os.path.dirname(os.path.abspath(airgap.__file__))
        p = subprocess.Popen([sys.executable, "-u", os.path.join(root, "airgap.py"), "gui", "--no-browser", "--port", "8931"],
                             stdout=subprocess.PIPE, text=True)
        try:
            url = re.search(r"http://\S+/", p.stdout.readline()).group(0)

            def code(path, **h):
                try:
                    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                        urllib.request.Request(url + path, headers=h), timeout=10).status
                except urllib.error.HTTPError as e:
                    return e.code
            self.assertEqual(code(""), 200)
            self.assertEqual(code("airgap.js"), 200)
            self.assertEqual(code("api/info", Origin=url.rstrip("/")), 200)
            self.assertEqual(code("api/info", Origin="https://evil.example"), 403)
            self.assertEqual(code("api/info", Host="evil.example"), 403)
            self.assertEqual(code("../airgap.py"), 404)
            self.assertEqual(code("%2e%2e/airgap.py"), 404)
        finally:
            p.terminate()
            p.wait()
            p.stdout.close()


if __name__ == "__main__":
    unittest.main()
