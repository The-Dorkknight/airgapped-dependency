# Research and design notes

Findings from building 0.1.0 and 0.2.0 (22 and 23 December 2026). Each says how it was checked.

## 1. pip answers "only on Windows" for the wrong computer

`pip download --platform win_amd64` picks Windows *files*, but it reads dependency rules such as
`sys_platform == "win32"` for the computer it runs on. On Linux this means:

- `tqdm` for Windows came **without** `colorama`, so the offline install would have failed.
- `uvicorn[standard]` for Windows failed outright, because pip wanted `uvloop`, which has no Windows build.
- `ipython` for Windows brought `pexpect` and `ptyprocess`, which Windows does not use.

**Checked:** with real packages, pip 26.x on Linux. Version 0.1.0 had this fault.
**Fix:** after pip's download, the app reads the wheels' own metadata, answers the rules for the *target*, fetches what
is missing and drops what is not needed. The browser engine does it that way from the start.

## 2. What a web page may download

| Site | Lets web pages read it? | Used for |
| --- | --- | --- |
| pypi.org (`/simple/…`, JSON) | yes | versions, files, checksums |
| files.pythonhosted.org | yes | wheels, and their small `.metadata` files |
| python.org/ftp | **no** | the Python installer, so the person downloads it and adds it |
| api.nuget.org | yes | not used, see "Ideas" |

**Checked:** by reading each site's `Access-Control-Allow-Origin` header on 23 December 2026, and by real builds in
Chromium. A site can change this at any time.

## 3. Why JavaScript and not Python in the browser

Pyodide (Python compiled for the browser) would run `airgap.py`'s scanner unchanged, but it is a download of several
megabytes, and pip cannot run in it as it does on a computer, so the package picker had to be written either way. Plain
JavaScript is under 100 KB with the page and starts at once on an old PC. The price is two versions of the same logic,
so the tests compare them:

| Test | Compared with |
| --- | --- |
| Imports in every readable file of Python's standard library, plus a file of nasty cases | Python's own parser |
| 340 version rules and 210 "only on …" rules | the `packaging` library inside pip |
| Installer scripts for all 7 targets | byte for byte with `airgap.py` |
| Wheels chosen for 6 mixes of target, Python version and packages | pip |
| A Linux bundle made by the browser engine | installed offline in a clean environment |

## 4. Choosing between builds of the same version

The first browser build picked the *newest* system (numpy for macOS 14). pip picks the *oldest* (macOS 11), which runs
on more computers. We rarely know how old the offline computer is, so the oldest wins now.

## 5. Zip details that matter

- Files are stored, not compressed: wheels are zip files already.
- Unix permissions are written, so `Install.sh` and `Install.command` stay double-clickable after unzipping.
- Project names are reduced to letters, digits, `.`, `_` and `-`, because they end up inside a batch file.

## 6. Security faults found and fixed in the local server

- `../` in the address could read files outside the web folder (0.1.0).
- Any web page open in the same browser could have sent it commands (0.1.0). It now checks who is asking.

## Decisions

| Decision | Instead of | Why |
| --- | --- | --- |
| One page for both versions | a separate web edition | two pages drift apart |
| No packaged `.exe` | PyInstaller builds | the app needs a real Python with pip; the browser version covers people without one |
| Finished site committed in `docs/` | a publishing workflow | fewer things to break |
| No signature check of the Python installer | GPG or Sigstore in the app | not written yet; the manifest records its checksum |

## Not tested

`Install.bat` on real Windows; `Install.command` on a Mac; the Windows and Mac launchers; Firefox and Safari; a real
phone (only a phone-sized window); a 7th-gen Core i3; bundles over about 50 MB in the browser.

## Ideas

- NuGet carries a Windows Python package and does allow web pages. It could remove the two taps, but it is not the
  normal installer, so it needs testing on real Windows first.
- Read a project straight from a public GitHub address.
- Save the unpacked folder directly to the USB stick (Chromium only).
