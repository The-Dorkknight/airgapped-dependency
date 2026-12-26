"""The web page must give the same answers as airgap.py. Run: python3 -m unittest discover -s tests
Needs Node 18+ (skipped without it). The build tests also need PyPI.

Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]
import airgap  # noqa: E402
from test_airgap import ONLINE, write  # noqa: E402

NODE = shutil.which("node")


def js(**job):
    p = subprocess.run([NODE, os.path.join(HERE, "web_engine.js")], input=json.dumps(job), capture_output=True,
                       text=True, encoding="utf-8")
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def py_imports(src):
    import ast
    v = airgap._ImportVisitor()
    v.visit(ast.parse(src))
    return v.found


TRICKY = '''"""import fake1"""
import os, serial.tools as st, numpy as np; import yaml
from PIL import (Image,  # import fake2
    ImageDraw)
from . import sibling
from .x import y
s = "import fake3" + 'from fake4 import x' + f"""
import fake5
"""
r = r"\\"" ; import raw1
if True: import oneline
try: import opt1
except ImportError: opt1 = None
try:
    import opt2
    try:
        import inner
    except OSError:
        import inner_fallback
except (ValueError, ModuleNotFoundError):
    import fallback
else:
    import other
finally:
    import fin
try:
    import must
except OSError:
    pass
def f(a: int = 3, b=lambda q: q) -> dict:
    x = {"a": 1, "b": [2,
      3]}
    from deep.er import z
    return importlib.import_module("dyn.amic"), __import__('dun'), import_module(name), import_module(f"no{a}")
import \\
  long_name
class A(Base): import incls
import tail'''


class SiteFiles(unittest.TestCase):
    def test_data_js_matches_airgap_py(self):
        p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build_web.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_page_is_self_contained_and_relative(self):
        t = open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8").read()
        self.assertTrue(os.path.exists(os.path.join(ROOT, "docs", ".nojekyll")))
        for ref in re.findall(r'(?:src|href)="([^"$]+)"', t):
            if ref.startswith("https://"):
                continue
            self.assertFalse(ref.startswith(("/", "http:")), ref)
            self.assertTrue(os.path.exists(os.path.join(ROOT, "docs", ref)), ref)
        self.assertNotRegex(t, r'<script[^>]+src="https?:')

    def test_launchers(self):
        for f in ("Airgap-Linux.sh", "Airgap-Mac.command"):
            self.assertTrue(os.access(os.path.join(ROOT, f), os.X_OK), f)
            self.assertEqual(subprocess.run(["sh", "-n", os.path.join(ROOT, f)]).returncode, 0)
        self.assertIn(b"\r\n", open(os.path.join(ROOT, "Airgap-Windows.bat"), "rb").read())

    def test_no_pages_workflow(self):                 # Pages must stay on "Deploy from a branch", main, /docs
        d = os.path.join(ROOT, ".github", "workflows")
        for f in os.listdir(d):
            self.assertNotIn("deploy-pages", open(os.path.join(d, f), encoding="utf-8").read())


@unittest.skipUnless(NODE, "Node is not installed")
class SameAsPython(unittest.TestCase):
    maxDiff = None

    def scan_both(self, root):
        a, b = airgap.scan(root), js(do="scan", root=root)
        for p in a["packages"] + b["packages"]:
            p["imports"] = sorted(p["imports"])
        self.assertEqual(a["packages"], b["packages"])
        self.assertEqual(a["python_files"], b["python_files"])
        return a

    def test_tricky_source(self):
        self.assertEqual(sorted(map(list, py_imports(TRICKY))), sorted(js(do="imports", sources=[TRICKY])[0]))

    def test_small_projects(self):
        d = tempfile.mkdtemp()
        write(d, "app.py", TRICKY)
        write(d, "pkg/__init__.py", "import requests\n")
        write(d, "venv/lib.py", "import notme\n")
        write(d, "tests/test_a.py", "import pytest\n")
        write(d, "requirements.txt", "pyserial>=3.5\nPillow\nnumpy==2.0 ; python_version>'3.9'\n-r x.txt\n")
        write(d, "requirements-dev.txt", "black[d]==24.1  # style\n")
        write(d, "pyproject.toml", '[project]\ndependencies = [\n "flask>=3",\n "rich"\n]\n')
        write(d, "airgap.json", '{"packages": ["rich==13.0", "extra-one"]}')
        self.assertGreater(len(self.scan_both(d)["packages"]), 8)
        self.scan_both(ROOT)

    def test_every_file_of_the_standard_library(self):
        """Hundreds of real files: the browser's reader must find exactly the imports Python's own parser finds."""
        base = sysconfig.get_paths()["stdlib"]
        names, srcs, want = [], [], []
        for d, dirs, fs in os.walk(base):
            dirs[:] = [x for x in dirs if x not in ("site-packages", "dist-packages", "test", "tests", "__pycache__", "lib2to3")]
            for f in fs:
                if f.endswith(".py"):
                    try:
                        s = open(os.path.join(d, f), encoding="utf-8").read()
                        w = sorted(map(list, py_imports(s)))
                    except (SyntaxError, ValueError):
                        continue
                    names.append(f), srcs.append(s), want.append(w)
        self.assertGreater(len(srcs), 150)
        for n, w, g in zip(names, want, js(do="imports", sources=srcs)):
            self.assertEqual(w, g if g == "error" else sorted(g), n)

    def test_versions_and_markers(self):
        try:
            import pip._vendor  # noqa: F401
            from pip._vendor.packaging.markers import Marker
            from pip._vendor.packaging.specifiers import SpecifierSet
        except ImportError:
            self.skipTest("this pip has no packaging inside")
        vs = ["1.0", "1.0.0", "1.0a1", "1.0b2.dev1", "1.0rc1", "1.0.post1", "1.0.dev3", "1.1", "2.0", "1.10", "1.9.3",
              "1!0.5", "1.0+cu121", "1.0.1.dev4", "3.5", "2.0.0rc1", "1.0.post1.dev2"]
        ss = ["==1.0", "==1.*", "==1.0.*", "!=1.0", "!=1.0.*", ">=1.0", ">1.0", "<1.1", "<=1.0", "~=1.0", "~=1.0.0",
              ">=1.0a1", "<2.0", ">=1.0,<2,!=1.10", "<1.0rc1", ">1.0.post1", "==1.0+cu121", "===1.0", ">=1.0.dev1", "<1.0.post1"]
        rows = [(v, s) for v in vs for s in ss]
        want = [SpecifierSet(s).contains(v, prereleases=True) for v, s in rows]
        got = js(do="specs", rows=rows)
        self.assertEqual([], [(r, w) for r, w, g in zip(rows, want, got) if w != g])
        ms = ['sys_platform == "win32"', "sys_platform != 'win32' and extra == 'standard'", 'python_version < "3.9"',
              '(os_name == "nt" or platform_system == "Linux") and python_full_version >= "3.8.1"', 'extra == "Dev_x"',
              'platform_machine in "x86_64 AMD64"', '"linux" in sys_platform', 'platform_machine not in "arm64"',
              'python_version == "3.12.*"', 'implementation_name == "cpython" and python_version >= "3.10"']
        rows = [(m, t, e) for m in ms for t in airgap.TARGETS for e in ("", "standard", "dev-x")]
        want = [Marker(m).evaluate(dict(airgap.target_env(t, "3.12.10"), extra=e)) for m, t, e in rows]
        self.assertEqual([], [(r, w) for r, w, g in zip(rows, want, js(do="markers", rows=rows)) if w != g])

    def test_installer_scripts_are_identical(self):
        for target in airgap.TARGETS:
            for app, extras in (("", []), ("demo", ["driver.zip", "b.exe"])):
                d = os.path.join(tempfile.mkdtemp(), f"demo-airgap-{target}-py3.12")
                os.makedirs(d)
                f = airgap.TARGETS[target]["py_file"].format(v="3.12.10")
                airgap.write_scripts(d, target, "3.12.10", f, app, extras)
                want = {n: open(os.path.join(d, n), encoding="utf-8", newline="").read() for n in os.listdir(d)}
                self.assertEqual(want, js(do="scripts", args=["demo", target, "3.12.10", f, app, extras]))


@unittest.skipUnless(NODE and ONLINE, "needs Node and PyPI")
class WebBuild(unittest.TestCase):
    def web(self, d, **o):
        out = os.path.join(d, "web.zip")
        root = o.pop("root", None)
        fake = o.pop("fake", False)
        r = js(do="build", o=o, out=out, root=root, fake=fake)
        zipfile.ZipFile(out).testzip()
        subprocess.run(["unzip", "-qo", out, "-d", d], check=True)      # keeps the executable bits
        return r, os.path.join(d, r["zipName"][:-4])

    def test_same_wheels_as_pip(self):
        for target, python, pk in (("windows-amd64", "3.12.10", ["tqdm", "pandas", "pyserial>=3.5"]),
                                   ("windows-x86", "3.8.10", ["pyserial==3.5", "requests"]),
                                   ("windows-amd64", "3.12.10", ["uvicorn[standard]"]),
                                   ("macos-arm64", "3.12.10", ["numpy", "loguru"]),
                                   ("macos-x86_64", "3.11.9", ["Pillow"]),
                                   ("linux-aarch64", "3.11.0", ["opencv-python", "pytest"])):
            with self.subTest(target=target, packages=pk):
                d = tempfile.mkdtemp()
                a = airgap.build("", pk, target, python, include_python=False, out_dir=d, make_zip=False, say=lambda s: None)
                b, _ = self.web(tempfile.mkdtemp(), name="", packages=pk, target=target, python=python)
                self.assertEqual((a["wheels"], a["failed"]), (b["wheels"], b["failed"]))

    def test_web_bundle_checks_itself_and_installs_offline(self):
        d = tempfile.mkdtemp()
        proj = os.path.join(d, "my app & co")
        write(proj, "main.py", "import serial\n")
        write(proj, "go.sh", "#!/bin/sh\n")
        pyv = "%d.%d.0" % sys.version_info[:2]
        r, b = self.web(d, name="my app & co", packages=["pyserial", "tqdm"], target="linux-x86_64", python=pyv, root=proj)
        self.assertEqual(r["failed"], [])
        self.assertTrue(os.access(os.path.join(b, "Install.sh"), os.X_OK))
        self.assertTrue(os.access(os.path.join(b, "app", "my-app-co", "go.sh"), os.X_OK))
        venv = os.path.join(d, "venv")
        subprocess.run([sys.executable, "-m", "venv", venv], check=True)
        env = dict(os.environ, PATH=os.path.join(venv, "bin") + os.pathsep + os.environ["PATH"], https_proxy="http://127.0.0.1:9",
                   HTTPS_PROXY="http://127.0.0.1:9")
        p = subprocess.run(["sh", "Install.sh"], cwd=b, env=env, input="\n", capture_output=True, text=True)
        self.assertIn("Done.", p.stdout, p.stdout + p.stderr)
        c = subprocess.run([os.path.join(venv, "bin", "python"), "-c", "import serial, tqdm; print(serial.__version__)"], capture_output=True, text=True)
        self.assertEqual(c.stdout.strip(), "3.5", c.stderr)
        with open(os.path.join(b, "requirements.txt"), "a") as f:
            f.write("# tampered\n")
        self.assertEqual(subprocess.run([sys.executable, "install_check.py"], cwd=b, capture_output=True).returncode, 1)

    def test_missing_package_is_reported(self):
        r, b = self.web(tempfile.mkdtemp(), name="", packages=["pyserial", "no-such-package-zzz-9"], target="windows-amd64",
                        python="3.12.10", fake=True)
        self.assertEqual(r["failed"], ["no-such-package-zzz-9"])
        self.assertEqual(r["python_installer"], "python-3.12.10-amd64.exe")
        self.assertIn(b"\r\n", open(os.path.join(b, "Install.bat"), "rb").read())


if __name__ == "__main__":
    unittest.main()
