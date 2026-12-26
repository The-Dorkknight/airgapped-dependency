#!/usr/bin/env python3
"""Airgapped Dependency - scan a Python project, download everything it needs on a connected machine, and pack it
into one folder with a double-click installer for a machine that has no internet.

  python3 airgap.py                         open the web UI (http://127.0.0.1:8770)
  python3 airgap.py scan  PROJECT           list the packages the project imports
  python3 airgap.py build PROJECT --target windows-amd64 [--python 3.12.10] [--no-python] [--app] [--extra URL]

Standard library only (Python 3.8+). Downloads use pip (wheels) and urllib (the Python installer, extras).
The same page also runs with no Python at all at https://The-Dorkknight.github.io/airgapped-dependency/ : there
docs/airgap.js does this file's job in the browser. After changing a table or template here, run tools/build_web.py.

PolyForm Noncommercial 1.0.0. Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""
import argparse
import ast
import datetime
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import threading
import time
import urllib.request
import zipfile

__version__ = "0.2.0-wip"
__build_date__ = "2026-12-23 12:00"

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Airgap")
DEFAULT_PYTHON = "3.12.10"          # last 3.12 release with Windows/macOS installers on python.org

SKIP_DIRS = {".git", ".hg", ".svn", "__pycache__", ".venv", "venv", "env", "node_modules", "build", "dist",
             ".tox", ".mypy_cache", ".pytest_cache", "site-packages", ".idea", ".vscode"}
DEV_DIRS = {"tests", "test", "docs", "doc", "tools", "examples", "example", "scripts", "benchmarks"}

# import name -> PyPI name, where they differ
PYPI_NAME = {
    "serial": "pyserial", "PIL": "Pillow", "cv2": "opencv-python", "yaml": "PyYAML", "sklearn": "scikit-learn",
    "skimage": "scikit-image", "bs4": "beautifulsoup4", "Crypto": "pycryptodome", "Cryptodome": "pycryptodomex",
    "usb": "pyusb", "dateutil": "python-dateutil", "dotenv": "python-dotenv", "win32api": "pywin32",
    "win32con": "pywin32", "win32gui": "pywin32", "win32com": "pywin32", "pywintypes": "pywin32",
    "win32file": "pywin32", "win32process": "pywin32", "pythoncom": "pywin32", "gi": "PyGObject",
    "OpenGL": "PyOpenGL", "attr": "attrs", "jwt": "PyJWT", "magic": "python-magic", "docx": "python-docx",
    "pptx": "python-pptx", "fitz": "PyMuPDF", "zmq": "pyzmq", "hid": "hidapi", "can": "python-can",
    "websocket": "websocket-client", "socks": "PySocks", "OpenSSL": "pyOpenSSL", "Xlib": "python-xlib",
    "mpl_toolkits": "matplotlib", "serial_asyncio": "pyserial-asyncio", "telegram": "python-telegram-bot",
    "Levenshtein": "python-Levenshtein", "wx": "wxPython", "PyQt5": "PyQt5", "PySide6": "PySide6",
    "github": "PyGithub", "git": "GitPython", "slugify": "python-slugify", "multipart": "python-multipart",
    "pkg_resources": "setuptools", "google": "protobuf", "ruamel": "ruamel.yaml", "smbus": "smbus2",
    "pyximport": "Cython", "Bio": "biopython", "nacl": "PyNaCl", "lz4": "lz4", "snappy": "python-snappy",
    "pyrealsense2": "pyrealsense2", "open3d": "open3d", "OCC": "cadquery-ocp", "OCP": "cadquery-ocp",
    "psycopg2": "psycopg2-binary", "MySQLdb": "mysqlclient", "kivy": "Kivy", "pygame": "pygame",
}
NOT_ON_PYPI = {"FreeCAD", "FreeCADGui", "Part", "Mesh", "Sketcher", "Draft", "bpy", "bmesh", "mathutils", "cura",
               "UM", "_tkinter", "maya", "hou", "adsk", "arcpy", "pya", "qgis"}
STDLIB_EXTRA = {"winreg", "msvcrt", "winsound", "_winapi", "nt", "ntpath", "_overlapped", "msilib", "_msi",
                "posix", "pwd", "grp", "termios", "fcntl", "resource", "_posixsubprocess", "tty", "pty",
                "readline", "curses", "__future__", "tomllib", "zoneinfo", "graphlib"}

TARGETS = {
    "windows-amd64": dict(os="windows", platform="win_amd64", py_file="python-{v}-amd64.exe", folder="Python{mm}"),
    "windows-x86": dict(os="windows", platform="win32", py_file="python-{v}.exe", folder="Python{mm}-32"),
    "windows-arm64": dict(os="windows", platform="win_arm64", py_file="python-{v}-arm64.exe", folder="Python{mm}-arm64"),
    "macos-arm64": dict(os="macos", platform="macosx_11_0_arm64", py_file="python-{v}-macos11.pkg", folder=""),
    "macos-x86_64": dict(os="macos", platform="macosx_10_9_x86_64", py_file="python-{v}-macos11.pkg", folder=""),
    "linux-x86_64": dict(os="linux", platform="manylinux2014_x86_64", py_file="", folder=""),
    "linux-aarch64": dict(os="linux", platform="manylinux2014_aarch64", py_file="", folder=""),
}
MAC_EXTRA = {"arm64": ["macosx_11_0_universal2", "macosx_10_9_universal2", "macosx_12_0_arm64", "macosx_13_0_arm64",
                       "macosx_14_0_arm64"],
             "x86_64": ["macosx_10_12_x86_64", "macosx_10_13_x86_64", "macosx_10_15_x86_64", "macosx_11_0_x86_64",
                        "macosx_10_9_universal2", "macosx_11_0_universal2"]}
# glibc 2.17 up to 2.28 (Debian 10, Ubuntu 18.10 and newer), oldest first, then the plain names
LINUX_EXTRA = {a: [f"manylinux_2_{n}_{a}" for n in range(17, 29)] + [f"linux_{a}"] for a in ("x86_64", "aarch64")}


# ================================================================================================= scanning
def _stdlib_names():
    names = set(getattr(sys, "stdlib_module_names", ())) | STDLIB_EXTRA | set(sys.builtin_module_names)
    return names


STDLIB = _stdlib_names()
_STDPATH = os.path.normcase(sysconfig.get_paths()["stdlib"])


def is_stdlib(name):
    if name in STDLIB:
        return True
    if getattr(sys, "stdlib_module_names", None):
        return False
    try:                                           # Python < 3.10: ask the import system
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return False
    if spec is None or spec.origin is None:
        return False
    if spec.origin in ("built-in", "frozen"):
        return True
    o = os.path.normcase(spec.origin)
    return o.startswith(_STDPATH) and "site-packages" not in o and "dist-packages" not in o


def _walk(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith("."))
        yield d, dirs, files


def local_modules(root):
    """Names that a project can import from itself: every .py file stem and every folder holding .py files."""
    names = set()
    for d, dirs, files in _walk(root):
        py = [f for f in files if f.endswith(".py")]
        for f in py:
            names.add(f[:-3])
        if py and d != root:
            names.add(os.path.basename(d))
    return names


class _ImportVisitor(ast.NodeVisitor):
    def __init__(self):
        self.found = []                            # (top-level name, optional?)
        self._optional = 0

    def visit_Try(self, node):
        handles = any(h.type is None or "ImportError" in ast.dump(h.type) or "ModuleNotFoundError" in ast.dump(h.type)
                      or "Exception" in ast.dump(h.type) for h in node.handlers)
        if handles:
            self._optional += 1
            for n in node.body:
                self.visit(n)
            self._optional -= 1
            for n in node.handlers + node.orelse + node.finalbody:
                self.visit(n)
        else:
            self.generic_visit(node)

    visit_TryStar = visit_Try

    def visit_Import(self, node):
        for a in node.names:
            self.found.append((a.name.split(".")[0], self._optional > 0))

    def visit_ImportFrom(self, node):
        if node.level == 0 and node.module:
            self.found.append((node.module.split(".")[0], self._optional > 0))

    def visit_Call(self, node):                    # importlib.import_module("x") / __import__("x")
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
        if name in ("import_module", "__import__") and node.args and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, str):
            self.found.append((node.args[0].value.split(".")[0], True))
        self.generic_visit(node)


def _req_name(line):
    line = line.split("#")[0].strip()
    if not line or line.startswith(("-", "git+", "http")):
        return None
    m = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*(.*)", line)
    if not m:
        return None
    spec = m.group(3).split(";")[0].strip()
    return m.group(1) + (m.group(2) or ""), spec


def declared_requirements(root):
    """Requirements written down by the project: requirements*.txt, pyproject.toml, airgap.json."""
    out = {}
    for f in sorted(os.listdir(root)):
        p = os.path.join(root, f)
        if re.fullmatch(r"requirements.*\.txt", f, re.I):
            for line in open(p, encoding="utf-8", errors="replace"):
                r = _req_name(line)
                if r:
                    out.setdefault(r[0], dict(spec=r[1], source=f, dev="dev" in f.lower() or "test" in f.lower()))
    pp = os.path.join(root, "pyproject.toml")
    if os.path.exists(pp):
        text = open(pp, encoding="utf-8", errors="replace").read()
        m = re.search(r"^\s*dependencies\s*=\s*\[(.*?)\]", text, re.S | re.M)
        if m:
            for item in re.findall(r"[\"']([^\"']+)[\"']", m.group(1)):
                r = _req_name(item)
                if r:
                    out.setdefault(r[0], dict(spec=r[1], source="pyproject.toml", dev=False))
    aj = os.path.join(root, "airgap.json")
    if os.path.exists(aj):
        try:
            j = json.load(open(aj, encoding="utf-8"))
            for pkg in j.get("packages", []):
                r = _req_name(pkg)
                if r:
                    out[r[0]] = dict(spec=r[1], source="airgap.json", dev=False)
        except ValueError:
            pass
    return out


def scan(root):
    """Find the third-party packages a project needs. Returns a dict the UI and the CLI both use."""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise ValueError(f"not a folder: {root}")
    local = local_modules(root)
    imports = {}                                   # top name -> {files:set, optional:bool, dev_only:bool}
    errors, nfiles = [], 0
    for d, dirs, files in _walk(root):
        rel_dir = os.path.relpath(d, root)
        in_dev = rel_dir.split(os.sep)[0] in DEV_DIRS
        for f in files:
            if not f.endswith(".py"):
                continue
            path = os.path.join(d, f)
            nfiles += 1
            try:
                tree = ast.parse(open(path, "rb").read(), filename=path)
            except (SyntaxError, ValueError) as e:
                errors.append(f"{os.path.relpath(path, root)}: {e.__class__.__name__}: {e}")
                continue
            v = _ImportVisitor()
            v.visit(tree)
            dev_file = in_dev or f.startswith(("test_", "make_", "setup")) or f.endswith("_test.py")
            for name, optional in v.found:
                e = imports.setdefault(name, dict(files=set(), optional=True, dev_only=True))
                e["files"].add(os.path.relpath(path, root))
                e["optional"] = e["optional"] and optional
                e["dev_only"] = e["dev_only"] and dev_file
    packages = {}
    for name, e in sorted(imports.items(), key=lambda x: x[0].lower()):
        if is_stdlib(name) or name in local or name.startswith("_"):
            continue
        pkg = PYPI_NAME.get(name, name)
        p = packages.setdefault(pkg, dict(package=pkg, imports=[], files=set(), optional=True, dev_only=True,
                                          on_pypi=name not in NOT_ON_PYPI, source="imports", spec=""))
        p["imports"].append(name)
        p["files"] |= e["files"]
        p["optional"] = p["optional"] and e["optional"]
        p["dev_only"] = p["dev_only"] and e["dev_only"]
    for pkg, r in declared_requirements(root).items():
        base = pkg.split("[")[0]
        hit = next((k for k in packages if k.lower().replace("_", "-") == base.lower().replace("_", "-")), None)
        if hit:
            packages[hit].update(spec=r["spec"], source=packages[hit]["source"] + " + " + r["source"])
            if not r["dev"]:
                packages[hit]["dev_only"] = False
        else:
            packages[pkg] = dict(package=pkg, imports=[], files=set(), optional=False, dev_only=r["dev"],
                                 on_pypi=True, source=r["source"], spec=r["spec"])
    out = []
    for p in packages.values():
        p["files"] = sorted(p["files"])[:12]
        p["selected"] = p["on_pypi"] and not p["dev_only"]
        if not p["on_pypi"]:
            p["note"] = "comes with its host program (not on PyPI)"
        elif p["dev_only"]:
            p["note"] = "only used by tests / tools / docs"
        elif p["optional"]:
            p["note"] = "optional: the code copes without it"
        else:
            p["note"] = ""
        out.append(p)
    out.sort(key=lambda p: (not p["selected"], p["package"].lower()))
    return dict(project=root, name=os.path.basename(root), python_files=nfiles, packages=out, errors=errors[:20],
                scanned=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))


# ================================================================================================= building
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def find_pip():
    """The pip that downloads the wheels on this (connected) machine."""
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "--version"], capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            return [sys.executable, "-m", "pip"]
    except Exception:
        pass
    return None


def _run(cmd, say, stop=None):
    say("$ " + " ".join(cmd[2:] if cmd[:2] == [sys.executable, "-m"] else cmd))
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    for line in p.stdout:
        line = line.rstrip()
        if line and not line.startswith(("  Downloading", "     ", "    ")) and " depends on " not in line \
                and "Ignoring version" not in line and "does not provide the extra" not in line:
            say("  " + (line if len(line) < 400 else line[:397] + "..."))
        if stop and stop():
            p.terminate()
    return p.wait()


def download(url, dest, say, stop=None):
    """urllib download with a progress line every 2 s. Accepts file:// URLs (used by the tests)."""
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": f"airgapped-dependency/{__version__}"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done, last = 0, time.time()
        while True:
            if stop and stop():
                raise RuntimeError("stopped")
            b = r.read(1 << 16)
            if not b:
                break
            f.write(b)
            done += len(b)
            if time.time() - last > 2:
                last = time.time()
                say(f"  ... {done / 1e6:.1f} MB" + (f" of {total / 1e6:.1f} MB" if total else ""))
    os.replace(tmp, dest)
    return done


def python_url(version, target):
    t = TARGETS[target]
    if not t["py_file"]:
        return None
    return f"https://www.python.org/ftp/python/{version}/" + t["py_file"].format(v=version)


def platform_args(target):
    t = TARGETS[target]
    plats = [t["platform"]]
    if t["os"] == "macos":
        plats += MAC_EXTRA["arm64" if target.endswith("arm64") else "x86_64"]
    if t["os"] == "linux":
        plats += LINUX_EXTRA["x86_64" if "x86_64" in target else "aarch64"]
    out = []
    for p in plats:
        out += ["--platform", p]
    return out


def canon(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def safe_name(name):
    """A project name that is safe inside a batch file, a shell script and a zip path."""
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-.") or "project"


def target_env(target, python_version):
    """The PEP 508 marker values of the TARGET computer (pip itself would use this computer's)."""
    t = TARGETS[target]
    full = python_version if python_version.count(".") >= 2 else python_version + ".0"
    machine = {"windows-amd64": "AMD64", "windows-x86": "x86", "windows-arm64": "ARM64", "macos-arm64": "arm64",
               "macos-x86_64": "x86_64", "linux-x86_64": "x86_64", "linux-aarch64": "aarch64"}[target]
    o = {"windows": ("nt", "win32", "Windows"), "macos": ("posix", "darwin", "Darwin"),
         "linux": ("posix", "linux", "Linux")}[t["os"]]
    return dict(os_name=o[0], sys_platform=o[1], platform_system=o[2], platform_machine=machine,
                python_version=".".join(full.split(".")[:2]), python_full_version=full, platform_release="",
                platform_version="", implementation_name="cpython", implementation_version=full,
                platform_python_implementation="CPython")


def wheel_meta(path):
    """(name, version, [Requires-Dist...]) from a wheel."""
    import email.parser
    with zipfile.ZipFile(path) as z:
        n = min((x for x in z.namelist() if x.endswith(".dist-info/METADATA")), key=len)
        m = email.parser.Parser().parsestr(z.read(n).decode("utf-8", "replace"), headersonly=True)
    return m["Name"], m["Version"], m.get_all("Requires-Dist") or []


def complete_for_target(wheels, roots, target, python_version, fetch, say, stop=None):
    """Make wheels/ hold exactly what the TARGET needs. `pip download --platform` reads markers such as
    `sys_platform == "win32"` for the computer it runs on, so Windows-only packages go missing and Linux-only ones
    slip in. This walks the wheels' own metadata with the target's marker values, fetches what is missing with
    fetch(requirement) and drops what is not needed. Returns the requirements that could not be met."""
    try:
        import pip._vendor  # noqa: F401  (some distributions hook their own copies in here)
        from pip._vendor.packaging.requirements import Requirement
        from pip._vendor.packaging.version import Version
    except ImportError:
        say("  ! this pip has no 'packaging' inside: packages only the target needs were not checked")
        return []
    env, tried = target_env(target, python_version), set()
    while True:
        have = {}
        for w in os.listdir(wheels):
            name, ver, req = wheel_meta(os.path.join(wheels, w))
            have.setdefault(canon(name), []).append((Version(ver), w, req))
        for v in have.values():
            v.sort(key=lambda x: x[0], reverse=True)
        specs, extras, queue, keep, unmet = {}, {}, [], {}, {}

        def need(req, extra=""):
            if req.marker and not req.marker.evaluate(dict(env, extra=extra)):
                return
            k = canon(req.name)
            new = str(req.specifier) not in specs.setdefault(k, []) or not set(req.extras) <= extras.setdefault(k, set())
            if new or k not in keep:
                if str(req.specifier) not in specs[k]:
                    specs[k].append(str(req.specifier))
                extras.setdefault(k, set()).update(req.extras)
                keep.setdefault(k, None)
                queue.append(k)
        for x in roots:
            need(Requirement(x))
        while queue:
            k = queue.pop(0)
            full = Requirement(k + ",".join(s for s in specs[k] if s))
            ok = [c for c in have.get(k, []) if full.specifier.contains(c[0], prereleases=True)]
            if not ok:
                unmet[k] = str(full)
                continue
            unmet.pop(k, None)
            keep[k] = ok[0]
            for line in ok[0][2]:
                sub = Requirement(line)
                for e in [""] + sorted(extras[k]):
                    need(sub, e)
        todo = [r for r in unmet.values() if r not in tried]
        if not todo:
            break
        say(f"  {target} also needs: " + ", ".join(todo))
        for x in todo:
            if stop and stop():
                raise RuntimeError("stopped")
            tried.add(x)
            fetch(x)
    used = {c[1] for c in keep.values() if c}
    for w in os.listdir(wheels):
        if w not in used:
            os.remove(os.path.join(wheels, w))
            say(f"  {w}: not needed on {target}, dropped")
    return sorted(unmet.values())


def build(project, packages, target="windows-amd64", python_version=DEFAULT_PYTHON, include_python=True,
          include_app=False, extras=(), out_dir=DEFAULT_OUT, make_zip=True, say=print, stop=None,
          python_source=None):
    """Make the offline bundle. `packages` = list of requirement strings. Returns a summary dict."""
    if target not in TARGETS:
        raise ValueError(f"unknown target {target}; one of {', '.join(TARGETS)}")
    t = TARGETS[target]
    project = os.path.abspath(project) if project else ""
    name = safe_name(os.path.basename(project)) if project else "packages"
    if not re.fullmatch(r"3\.\d+(\.\d+)?", python_version):
        raise ValueError('the Python version must look like "3.12.10"')
    mm = "".join(python_version.split(".")[:2])
    pyver = ".".join(python_version.split(".")[:2])
    bundle_name = f"{name}-airgap-{target}-py{pyver}"
    bundle = os.path.join(os.path.abspath(out_dir), bundle_name)
    if os.path.exists(bundle):
        shutil.rmtree(bundle)
    wheels = os.path.join(bundle, "wheels")
    os.makedirs(wheels)
    t0 = time.time()
    say(f"Airgapped Dependency {__version__}: {bundle_name}")
    pip = find_pip()
    if not pip:
        raise RuntimeError("pip is missing on this machine. Linux Mint / Ubuntu: sudo apt install python3-pip")

    # 1. wheels for the target
    pkgs = [p.strip() for p in packages if p.strip()]
    if any(p.startswith("-") for p in pkgs):
        raise ValueError("a package name cannot start with '-'")
    failed = []
    base = pip + ["download", "--dest", wheels, "--only-binary=:all:", "--python-version", pyver,
                  "--implementation", "cp", "--disable-pip-version-check", "--progress-bar", "off"] + platform_args(target)
    say(f"1/5 Wheels for {target}, Python {pyver}: {', '.join(pkgs) or '(none)'} + pip")

    def fetch(p):                                  # one package, without its dependencies
        if _run(base + ["--no-deps", p], say, stop) == 0:
            return
        say(f"  {p}: no ready-made wheel for {target}. Trying to build one here (works for pure-Python packages)")
        tmp = os.path.join(bundle, "_built")
        if _run(pip + ["wheel", "--no-deps", "--wheel-dir", tmp, "--disable-pip-version-check", p], say, stop) == 0:
            for w in os.listdir(tmp):
                if w.endswith("-none-any.whl"):    # a locally built wheel must be pure Python to be any use
                    shutil.move(os.path.join(tmp, w), os.path.join(wheels, w))
                else:
                    say(f"  {p}: it builds a compiled wheel for THIS machine only - left out")
        shutil.rmtree(tmp, ignore_errors=True)

    if _run(base + pkgs + ["pip"], say, stop) != 0:
        say("  The group download failed; fetching the packages one at a time.")
        for p in pkgs + ["pip"]:
            if stop and stop():
                raise RuntimeError("stopped")
            fetch(p)
    if stop and stop():
        raise RuntimeError("stopped")
    for w in os.listdir(wheels):
        if not w.endswith(".whl"):                 # an sdist slipped in: the target cannot build it offline
            os.remove(os.path.join(wheels, w))
    failed += complete_for_target(wheels, pkgs + ["pip"], target, python_version, fetch, say, stop)
    whl = sorted(os.listdir(wheels))
    say(f"  {len(whl)} wheel(s): " + ", ".join(whl))

    # 2. Python installer
    py_file = ""
    if include_python and t["py_file"]:
        os.makedirs(os.path.join(bundle, "python"))
        py_file = t["py_file"].format(v=python_version)
        dest = os.path.join(bundle, "python", py_file)
        url = python_source or python_url(python_version, target)
        say(f"2/5 Python {python_version} installer: {url}")
        try:
            n = download(url, dest, say, stop)
            say(f"  {n / 1e6:.1f} MB")
        except Exception as e:
            shutil.rmtree(os.path.join(bundle, "python"), ignore_errors=True)
            py_file = ""
            failed.append(f"python-{python_version}")
            say(f"  ! could not download the Python installer ({e}). The bundle will need Python already installed.")
    else:
        say("2/5 Python installer: " + ("not used on Linux (the system python3 is used)" if t["os"] == "linux"
                                        else "left out"))

    # 3. extras (any file: a driver, a tool...)
    extra_files = []
    if extras:
        os.makedirs(os.path.join(bundle, "extras"))
        say(f"3/5 Extras: {len(extras)}")
        for url in extras:
            fn = re.sub(r"[^A-Za-z0-9._-]+", "_", url.rstrip("/").split("/")[-1].split("?")[0]) or "extra.bin"
            if fn == "download":                   # sourceforge-style .../file.zip/download
                fn = re.sub(r"[^A-Za-z0-9._-]+", "_", url.rstrip("/").split("/")[-2])
            try:
                download(url, os.path.join(bundle, "extras", fn), say, stop)
                extra_files.append(fn)
                say(f"  {fn}")
            except Exception as e:
                failed.append(url)
                say(f"  ! {url}: {e}")
    else:
        say("3/5 Extras: none")

    # 4. the app itself
    if include_app and project:
        say(f"4/5 Copying the app ({name}) into the bundle")
        out_parent = os.path.abspath(out_dir)
        shutil.copytree(project, os.path.join(bundle, "app", name), ignore=lambda d, fs: [
            f for f in fs if f in SKIP_DIRS or os.path.abspath(os.path.join(d, f)) == out_parent])
    else:
        say("4/5 App copy: left out")

    # 5. installer scripts + manifest
    say("5/5 Installer and checksums")
    reqs = []
    for w in whl:
        parts = w.split("-")
        if parts[0].lower() != "pip":
            reqs.append(f"{parts[0].replace('_', '-')}=={parts[1]}")
    with open(os.path.join(bundle, "requirements.txt"), "w", newline="\n") as f:
        f.write("# installed offline from wheels/ by Airgapped Dependency\n" + "\n".join(reqs) + "\n")
    write_scripts(bundle, target, python_version, py_file, name if include_app and project else "", extra_files)
    files = {}
    for d, _, fs in os.walk(bundle):
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, bundle).replace(os.sep, "/")
            if rel != "manifest.json":
                files[rel] = dict(sha256=sha256(p), bytes=os.path.getsize(p))
    manifest = dict(tool=f"airgapped-dependency {__version__}", built=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                    project=name, target=target, python=python_version, python_installer=py_file,
                    requirements=reqs, extras=extra_files, failed=failed, files=files)
    with open(os.path.join(bundle, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    size = sum(v["bytes"] for v in files.values())
    zpath = ""
    if make_zip:
        zpath = bundle + ".zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for d, _, fs in os.walk(bundle):
                for f in fs:
                    p = os.path.join(d, f)
                    zi = zipfile.ZipInfo.from_file(p, os.path.join(bundle_name, os.path.relpath(p, bundle)))
                    if f.endswith((".sh", ".command")):
                        zi.external_attr = 0o755 << 16
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    with open(p, "rb") as fh:
                        z.writestr(zi, fh.read())
    say(f"Done in {time.time() - t0:.0f} s: {size / 1e6:.1f} MB" + (f" -> {zpath}" if zpath else f" -> {bundle}"))
    if failed:
        say("! Missing from the bundle: " + ", ".join(failed))
    return dict(bundle=bundle, zip=zpath, wheels=whl, failed=failed, megabytes=round(size / 1e6, 1),
                python_installer=py_file, requirements=reqs)


# ------------------------------------------------------------------------------------------- target-side scripts
CHECK_PY = r'''"""Checks the bundle before installing: every file's sha256, and the Python version. Standard library only."""
import hashlib, json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
m = json.load(open(os.path.join(here, "manifest.json")))
bad = []
for rel, info in m["files"].items():
    p = os.path.join(here, *rel.split("/"))
    if not os.path.exists(p):
        bad.append("missing " + rel)
        continue
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    if h.hexdigest() != info["sha256"]:
        bad.append("changed " + rel)
want = ".".join(m["python"].split(".")[:2])
have = "%d.%d" % sys.version_info[:2]
print("Bundle %s for %s, built %s" % (m["project"], m["target"], m["built"]))
print("Files: %d checked, %d problems" % (len(m["files"]), len(bad)))
for b in bad[:20]:
    print("  ! " + b)
compiled = [r for r in m["files"] if r.startswith("wheels/") and not r.endswith("-none-any.whl")
            and "-py3-none" not in r and "-abi3-" not in r]
if have != want:
    print("Python here is %s, the wheels were fetched for %s." % (have, want))
    if compiled:
        print("  ! These wheels are compiled for %s and will not install on %s:" % (want, have))
        for c in compiled:
            print("    " + c)
        bad.append("python version")
    else:
        print("  All wheels are pure Python, so that is fine.")
sys.exit(1 if bad else 0)
'''

WIN_BAT = r'''@echo off
rem Airgapped Dependency {version} - offline installer for {project} ({target}, Python {pyver}). Double-click me.
setlocal EnableExtensions
cd /d "%~dp0"
title Installing {project} offline
echo.
echo  Airgapped Dependency {version}  -  {project}  ({target}, Python {pyver})
echo  No internet is used. Nothing outside this folder is downloaded.
echo.
call :findpy
if not defined PYEXE if exist "python\{py_file}" (
  echo  Python {pyver} not found. Installing it for this user only (no admin needed^)...
  echo  This takes a minute or two. Please wait.
  "python\{py_file}" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_test=0 Shortcuts=0
  call :findpy
)
if not defined PYEXE (
  echo  ! Python 3 was not found and could not be installed.
  echo    Install Python {pyver} by hand, then double-click this file again.
  goto :fail
)
echo  Using Python: "%PYEXE%"
echo.
echo  [1/3] Checking the bundle...
"%PYEXE%" install_check.py
if errorlevel 1 goto :fail
echo.
echo  [2/3] Installing packages from the wheels folder...
"%PYEXE%" -m pip --version >nul 2>nul
if errorlevel 1 (
  for %%W in (wheels\pip-*.whl) do "%PYEXE%" "%%W\pip" install --no-index --find-links wheels "%%W"
)
"%PYEXE%" -m pip install --no-index --find-links wheels --disable-pip-version-check --no-warn-script-location -r requirements.txt
if errorlevel 1 goto :fail
echo.
echo  [3/3] Checking the packages import...
"%PYEXE%" -m pip check
{app_block}
echo.
echo  Done. {project} has everything it needs.
echo.
pause
exit /b 0

:fail
echo.
echo  Something went wrong - see the lines above. Nothing was downloaded.
pause
exit /b 1

:findpy
set "PYEXE="
for /f "delims=" %%i in ('py -{pyver} -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if defined PYEXE goto :eof
if exist "%LOCALAPPDATA%\Programs\Python\{folder}\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\{folder}\python.exe"
if defined PYEXE goto :eof
if exist "%ProgramFiles%\Python{mm}\python.exe" set "PYEXE=%ProgramFiles%\Python{mm}\python.exe"
if defined PYEXE goto :eof
if exist "python\{py_file}" goto :eof
for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if defined PYEXE goto :eof
for /f "delims=" %%i in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
goto :eof
'''

WIN_APP_BLOCK = r'''echo.
echo  The app is in: app\{app}
if exist "app\{app}\*.bat" (
  for %%L in ("app\{app}\*.bat") do echo    start it with %%~nxL
)'''

UNIX_SH = r'''#!/bin/sh
# Airgapped Dependency {version} - offline installer for {project} ({target}, Python {pyver}). Double-click or ./{me}
cd "$(dirname "$0")" || exit 1
echo ""
echo " Airgapped Dependency {version}  -  {project}  ({target}, Python {pyver})"
echo " No internet is used."
echo ""
findpy() {{
  PYEXE=""
  for c in python{pyver} python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys; sys.exit(0 if sys.version_info[:2] == ({pymaj}, {pymin}) else 1)" 2>/dev/null; then PYEXE=$(command -v "$c"); return; fi
  done
  [ -n "{py_file}" ] && [ -f "python/{py_file}" ] && return
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" 2>/dev/null; then PYEXE=$(command -v "$c"); return; fi
  done
}}
pause_end() {{ printf "\n Press Enter to close. "; read -r _; }}
findpy
if [ -z "$PYEXE" ] && [ -n "{py_file}" ] && [ -f "python/{py_file}" ]; then
  echo " Python {pyver} not found. Opening its installer - follow it, then come back here."
  open -W "python/{py_file}" 2>/dev/null || sudo installer -pkg "python/{py_file}" -target /
  findpy
fi
if [ -z "$PYEXE" ]; then
  echo " ! Python 3 was not found. Linux: install python3 from your system's installer media, then run me again."
  pause_end; exit 1
fi
echo " Using Python: $PYEXE"
echo ""
echo " [1/3] Checking the bundle..."
"$PYEXE" install_check.py || {{ pause_end; exit 1; }}
echo ""
echo " [2/3] Installing packages from the wheels folder..."
if "$PYEXE" -m pip --version >/dev/null 2>&1; then PIP="$PYEXE -m pip"; else W=$(ls wheels/pip-*.whl | head -n 1); PIP="$PYEXE $W/pip"; fi
OPTS="--no-index --find-links wheels --disable-pip-version-check --no-warn-script-location"
$PIP install $OPTS -r requirements.txt 2>/tmp/airgap-pip.err || \
  $PIP install $OPTS --user -r requirements.txt 2>/tmp/airgap-pip.err || \
  $PIP install $OPTS --user --break-system-packages -r requirements.txt || {{ cat /tmp/airgap-pip.err; pause_end; exit 1; }}
echo ""
echo " [3/3] Checking the packages..."
$PIP check
{app_block}
echo ""
echo " Done. {project} has everything it needs."
pause_end
'''


UNIX_APP_BLOCK = '''echo ""
echo " The app is in: app/{app}"
ls app/{app}/*.sh app/{app}/*.command 2>/dev/null'''

README_OFFLINE = """{project} - offline bundle for {target}, Python {pyver}
Made by Airgapped Dependency {version}.

1. Copy this whole folder to the offline computer (USB stick).
2. Double-click {runner}.
   It checks every file against manifest.json, installs Python {pyver} for this user if it is missing
   (no admin on Windows), then installs the packages from wheels/ without the internet.
{extras_txt}
Nothing in this folder downloads anything.
"""


def write_scripts(bundle, target, python_version, py_file, app, extra_files):
    t = TARGETS[target]
    pyver = ".".join(python_version.split(".")[:2])
    mm = "".join(python_version.split(".")[:2])
    folder = t["folder"].format(mm=mm) if t["folder"] else ""
    project = os.path.basename(bundle).split("-airgap-")[0]
    with open(os.path.join(bundle, "install_check.py"), "w", newline="\n") as f:
        f.write(CHECK_PY)
    if t["os"] == "windows":
        app_block = WIN_APP_BLOCK.format(app=app) if app else ""
        text = WIN_BAT.format(version=__version__, project=project, target=target, pyver=pyver, mm=mm,
                              py_file=py_file or "none.exe", folder=folder, app_block=app_block)
        with open(os.path.join(bundle, "Install.bat"), "w", newline="\r\n") as f:
            f.write(text)
        runner = "Install.bat"
    else:
        maj, mi = pyver.split(".")
        app_block = UNIX_APP_BLOCK.format(app=app) if app else ""
        names = ["Install.command", "Install.sh"] if t["os"] == "macos" else ["Install.sh"]
        for me in names:
            text = UNIX_SH.format(version=__version__, project=project, target=target, pyver=pyver, pymaj=maj,
                                  pymin=mi, py_file=py_file, app_block=app_block, me=me)
            p = os.path.join(bundle, me)
            with open(p, "w", newline="\n") as f:
                f.write(text)
            os.chmod(p, 0o755)
        runner = names[0]
    extras_txt = ("\nExtras (in extras/, not installed automatically):\n" +
                  "\n".join("  " + e for e in extra_files) + "\n") if extra_files else ""
    with open(os.path.join(bundle, "README-OFFLINE.txt"), "w", newline="\r\n" if t["os"] == "windows" else "\n") as f:
        f.write(README_OFFLINE.format(project=project, target=target, pyver=pyver, version=__version__, runner=runner,
                                      extras_txt=extras_txt))


# ================================================================================================= web UI
class Job:
    def __init__(self):
        self.lines, self.running, self.result, self.error = [], False, None, ""
        self.started = 0.0
        self._stop = threading.Event()
        self.lock = threading.Lock()

    def say(self, s):
        with self.lock:
            self.lines.append(f"{time.time() - self.started:6.1f}s  {s}")
            del self.lines[:-2000]

    def start(self, fn):
        with self.lock:
            if self.running:
                raise RuntimeError("a build is already running")
            self.lines, self.result, self.error, self.running = [], None, "", True
            self.started = time.time()
            self._stop.clear()

        def body():
            try:
                self.result = fn(self.say, self._stop.is_set)
            except Exception as e:
                self.error = str(e)
                self.say("! " + str(e))
            finally:
                self.running = False
        threading.Thread(target=body, daemon=True).start()

    def stop(self):
        self._stop.set()

    def state(self, since=0):
        with self.lock:
            return dict(running=self.running, lines=self.lines[since:], count=len(self.lines), result=self.result,
                        error=self.error, elapsed=round(time.time() - self.started, 1) if self.started else 0)


JOB = Job()


def list_dir(path):
    path = os.path.abspath(os.path.expanduser(path or "~"))
    if not os.path.isdir(path):
        path = os.path.expanduser("~")
    dirs = []
    try:
        for n in sorted(os.listdir(path), key=str.lower):
            p = os.path.join(path, n)
            if os.path.isdir(p) and not n.startswith("."):
                has_py = any(f.endswith(".py") for f in os.listdir(p)) if os.access(p, os.R_OK) else False
                dirs.append(dict(name=n, py=has_py))
    except OSError:
        pass
    return dict(path=path, parent=os.path.dirname(path), dirs=dirs[:400],
                has_py=any(f.endswith(".py") for f in os.listdir(path)) if os.access(path, os.R_OK) else False)


def serve(port=8770, open_browser=True, start_dir=None):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    web = os.path.normpath(os.path.join(HERE, "docs"))   # the same page GitHub Pages serves

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _local(self):
            """Only this computer's own page may talk to us, not some other web page open in the browser."""
            port = self.server.server_address[1]
            ok = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origin = self.headers.get("Origin")
            if self.headers.get("Host") in ok and (origin is None or origin.split("://")[-1] in ok):
                return True
            self._send(403, {"error": "only the page opened by Airgapped Dependency may use this"})
            return False

        def _send(self, code, body, ctype="application/json"):
            b = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if not self._local():
                return None
            path, _, q = self.path.partition("?")
            qs = dict(x.split("=", 1) for x in q.split("&") if "=" in x)
            unq = lambda s: urllib.request.unquote(s.replace("+", " "))
            if path == "/api/info":
                return self._send(200, dict(version=__version__, build=__build_date__, targets=list(TARGETS),
                                            python=DEFAULT_PYTHON, out=DEFAULT_OUT, start=start_dir or os.getcwd(),
                                            pip=bool(find_pip()), host_python=sys.version.split()[0],
                                            platform=sys.platform))
            if path == "/api/ls":
                return self._send(200, list_dir(unq(qs.get("path", ""))))
            if path == "/api/job":
                return self._send(200, JOB.state(int(qs.get("since", 0))))
            f = "index.html" if path in ("/", "") else path.lstrip("/")
            p = os.path.normpath(os.path.join(web, unq(f)))
            if not p.startswith(web + os.sep) or not os.path.isfile(p):
                return self._send(404, {"error": "not found"})
            ctype = {"html": "text/html; charset=utf-8", "js": "text/javascript", "css": "text/css",
                     "svg": "image/svg+xml", "webp": "image/webp", "png": "image/png", "jpg": "image/jpeg",
                     "pdf": "application/pdf"}.get(p.rsplit(".", 1)[-1], "application/octet-stream")
            return self._send(200, open(p, "rb").read(), ctype)

        def do_POST(self):
            if not self._local():
                return None
            n = int(self.headers.get("Content-Length") or 0)
            try:
                b = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send(400, {"error": "bad json"})
            try:
                if self.path == "/api/scan":
                    return self._send(200, scan(b["project"]))
                if self.path == "/api/build":
                    args = dict(project=b.get("project") or "", packages=b.get("packages") or [],
                                target=b.get("target") or "windows-amd64",
                                python_version=b.get("python") or DEFAULT_PYTHON,
                                include_python=bool(b.get("include_python", True)),
                                include_app=bool(b.get("include_app")), extras=b.get("extras") or [],
                                out_dir=b.get("out") or DEFAULT_OUT, make_zip=bool(b.get("zip", True)))
                    JOB.start(lambda say, stop: build(say=say, stop=stop, **args))
                    return self._send(200, {"ok": True})
                if self.path == "/api/stop":
                    JOB.stop()
                    return self._send(200, {"ok": True})
                if self.path == "/api/open":
                    p = b.get("path") or DEFAULT_OUT
                    opener = {"darwin": "open", "win32": "explorer"}.get(sys.platform, "xdg-open")
                    subprocess.Popen([opener, p if os.path.isdir(p) else os.path.dirname(p)])
                    return self._send(200, {"ok": True})
            except Exception as e:
                return self._send(400, {"error": str(e)})
            return self._send(404, {"error": "not found"})

    for p in range(port, port + 20):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), H)
            break
        except OSError:
            continue
    else:
        sys.exit("no free port")
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Airgapped Dependency {__version__} (built {__build_date__}) at {url}  - Ctrl+C to quit")
    if open_browser:
        import webbrowser
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


# ================================================================================================= CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__} ({__build_date__})")
    sub = ap.add_subparsers(dest="cmd")
    g = sub.add_parser("gui", help="open the web UI (the default)")
    g.add_argument("--port", type=int, default=8770)
    g.add_argument("--no-browser", action="store_true")
    g.add_argument("project", nargs="?")
    s = sub.add_parser("scan", help="list the packages a project imports")
    s.add_argument("project")
    s.add_argument("--json", action="store_true")
    b = sub.add_parser("build", help="make an offline bundle")
    b.add_argument("project", nargs="?", default="", help="project folder to scan (optional with --package)")
    b.add_argument("--target", default="windows-amd64", choices=list(TARGETS))
    b.add_argument("--python", default=DEFAULT_PYTHON, help=f"Python version on the target (default {DEFAULT_PYTHON})")
    b.add_argument("--package", action="append", default=[], help="add a package (repeatable), e.g. pyserial==3.5")
    b.add_argument("--only", action="store_true", help="use only --package, do not scan")
    b.add_argument("--dev", action="store_true", help="also include packages only used by tests/tools/docs")
    b.add_argument("--no-python", action="store_true", help="do not bundle the Python installer")
    b.add_argument("--app", action="store_true", help="copy the project itself into the bundle")
    b.add_argument("--extra", action="append", default=[], help="also download this URL into extras/ (repeatable)")
    b.add_argument("--out", default=DEFAULT_OUT)
    b.add_argument("--no-zip", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd in (None, "gui"):
        serve(getattr(a, "port", 8770), not getattr(a, "no_browser", False), getattr(a, "project", None))
        return 0
    print(f"Airgapped Dependency {__version__} (built {__build_date__})")
    if a.cmd == "scan":
        r = scan(a.project)
        if a.json:
            print(json.dumps(r, indent=1))
            return 0
        print(f"{r['project']}: {r['python_files']} Python files")
        for p in r["packages"]:
            print(f"  [{'x' if p['selected'] else ' '}] {p['package'] + p['spec']:<28} "
                  f"{', '.join(p['files'][:3])}{'  - ' + p['note'] if p['note'] else ''}")
        for e in r["errors"]:
            print("  ! " + e)
        return 0
    pkgs = list(a.package)
    if a.project and not a.only:
        r = scan(a.project)
        pkgs += [p["package"] + p["spec"] for p in r["packages"]
                 if p["on_pypi"] and (p["selected"] or (a.dev and p["dev_only"]))]
    res = build(a.project, pkgs, a.target, a.python, not a.no_python, a.app, a.extra, a.out, not a.no_zip)
    return 1 if res["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
