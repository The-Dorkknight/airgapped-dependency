#!/usr/bin/env python3
"""Add every build in the git history to docs/HISTORY.md (entries already there are kept). Run before trimming.
Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
Licensed under the PolyForm Noncommercial License 1.0.0. No warranty."""
import pathlib, re, subprocess

R = pathlib.Path(__file__).resolve().parent.parent
OUT = R / "docs/HISTORY.md"
CODE = (".py", ".js", ".html", ".sh", ".bat", ".command", ".yml")
git = lambda *a: subprocess.run(["git", "-C", str(R), *a], check=True, capture_output=True, text=True).stdout
old = {m[1]: m[0].strip() for m in re.finditer(r"## (\S+) .*?(?=\n## |\Z)", OUT.read_text(encoding="utf-8"), re.S)} if OUT.exists() else {}
builds = []
for c in git("rev-list", "--reverse", "HEAD").split():
    m = re.search(r'^__version__ = "(.+)"', git("show", f"{c}:airgap.py"), re.M)
    rows = [l.split("\t") for l in git("show", "--root", "--no-renames", "--numstat", "--format=", c).splitlines() if l]
    rows = [r for r in rows if r[2] != "docs/HISTORY.md"]
    n = lambda k: sum(int(r[k]) for r in rows if r[k].isdigit())
    top = sorted((r for r in rows if r[2].endswith(CODE)), key=lambda r: -int(r[0]) - int(r[1]))[:10]
    date = git("log", "-1", "--format=%ad", "--date=format:%Y-%m-%d", c).strip()
    if m and m[1] not in old:
        old[m[1]] = "\n".join([f"## {m[1]} ({date})", "", f"{len(rows)} files changed, +{n(0)} / -{n(1)} lines.", "",
                               "| Code file | Added | Removed |", "| --- | --- | --- |"] + [f"| `{r[2]}` | {r[0]} | {r[1]} |" for r in top])
OUT.write_text("# Build history\n\nMade by `tools/history_log.py`. What changed and why is in the [changelog](../CHANGELOG.md).\n\n"
               + "\n\n".join(reversed(old.values())) + "\n", encoding="utf-8")
print("HISTORY.md:", ", ".join(old))
