#!/usr/bin/env python3
"""Copy the tables and installer templates from airgap.py into docs/data.js, so the web page and the Python app
can never disagree about them.

  python3 tools/build_web.py           write docs/data.js
  python3 tools/build_web.py --check   exit 1 if docs/data.js is out of date (used by the tests)

Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import airgap as a  # noqa: E402

OUT = os.path.join(ROOT, "docs", "data.js")
HEAD = ("// Made by tools/build_web.py from airgap.py. Do not edit by hand.\n"
        "// Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)\n"
        "// Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.\n")


def old_stdlib():
    """Names already listed: the standard library differs per Python version, so the list only ever grows."""
    try:
        m = re.search(r'"STDLIB":(\[.*?\])', open(OUT, encoding="utf-8").read(), re.S)
        return set(json.loads(m.group(1)))
    except (OSError, AttributeError, ValueError):
        return set()


def text():
    d = dict(
        VERSION=a.__version__, BUILD_DATE=a.__build_date__, DEFAULT_PYTHON=a.DEFAULT_PYTHON,
        SKIP_DIRS=sorted(a.SKIP_DIRS), DEV_DIRS=sorted(a.DEV_DIRS), PYPI_NAME=a.PYPI_NAME,
        NOT_ON_PYPI=sorted(a.NOT_ON_PYPI), STDLIB=sorted(old_stdlib() | set(a.STDLIB)), TARGETS=a.TARGETS,
        ENV={t: a.target_env(t, "0.0.0") for t in a.TARGETS},
        CHECK_PY=a.CHECK_PY, WIN_BAT=a.WIN_BAT, WIN_APP_BLOCK=a.WIN_APP_BLOCK, UNIX_SH=a.UNIX_SH,
        UNIX_APP_BLOCK=a.UNIX_APP_BLOCK, README_OFFLINE=a.README_OFFLINE)
    body = ",\n".join(f'"{k}":{json.dumps(v, separators=(",", ":"))}' for k, v in d.items())
    return HEAD + "globalThis.AIRGAP_DATA = {\n" + body + "\n};\n"


if __name__ == "__main__":
    new = text()
    if "--check" in sys.argv:
        same = os.path.exists(OUT) and open(OUT, encoding="utf-8").read() == new
        print("docs/data.js is " + ("up to date" if same else "OUT OF DATE: run python3 tools/build_web.py"))
        sys.exit(0 if same else 1)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    print(f"wrote docs/data.js ({len(new) // 1024} KB)")
