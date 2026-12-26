# Airgapped Dependency

> **WORK IN PROGRESS: SOME FEATURES MAY BE BROKEN.** Version **0.2.0-wip**, built 2026-12-23. Bundles are built and
> checked on Linux, and the Linux offline install is tested end to end. **`Install.bat` has not yet been run on a
> real Windows PC.** No warranty, no liability. Source-available, non-commercial.

**Get a Python app's dependencies onto a computer that must never go online.** Scan the project, download everything
for the other computer, carry one zip over on a USB stick, double-click **Install**.

## ▶ [Open the app in your browser](https://The-Dorkknight.github.io/airgapped-dependency/)

Nothing to install. Your files stay on your device.
📘 [Manual (PDF)](docs/Airgapped-Dependency-manual.pdf) · 🎬 Promo pictures to narrate over: [tall](docs/Airgapped-Dependency-promo-shorts.pdf), [wide](docs/Airgapped-Dependency-promo-screen.pdf)

<p align="center"><img src="docs/images/flow.svg" alt="Online computer to USB stick to offline PC" width="100%"></p>

## Use it

**1. Drop in your project.** The folder, or a zip of it. Untick anything you don't want, or add a package by hand.

![Project and package list](docs/images/scan.webp)

**2. Say what the offline computer is.** For a normal Windows 10/11 PC leave `windows-amd64`. If it has no Python,
add the Python installer too (two taps).

![Target computer](docs/images/target.webp)

**3. Build.** You get one zip.

![Build log and result](docs/images/build.webp)

**4. On the offline PC:** unzip, double-click **`Install.bat`** (Windows), `Install.command` (Mac) or `Install.sh` (Linux).

(The screenshots use a small example project.)

## Two ways to run it

| | In the browser | On your own computer |
| --- | --- | --- |
| Start it | [Open the page](https://The-Dorkknight.github.io/airgapped-dependency/) | [Download the source](https://github.com/The-Dorkknight/airgapped-dependency/archive/refs/heads/main.zip), unzip, double-click `Airgap-Linux.sh`, `Airgap-Windows.bat` or `Airgap-Mac.command` |
| Needs | A current browser | Python 3.8+ with pip |
| Finds and downloads packages | yes | yes |
| Python installer | two taps (python.org blocks web pages) | automatic |
| Packages with no ready-made wheel | listed as missing | built here if they are pure Python |
| Extra files from a link | only if that site allows it; otherwise add the file | yes |
| Bundle size | up to 4 GB (large ones need the memory for it) | your disk |

No Python and no internet page? Open `docs/index.html` from the unzipped source: the browser version runs from disk.

On a phone, choose a `.zip` (not every phone browser can pick a folder).

<p align="center"><img src="docs/images/phone.webp" alt="The page on a phone" width="300"></p>

## What's in a bundle

| File | What it does |
| --- | --- |
| `Install.bat` / `Install.sh` / `Install.command` | The double-click installer |
| `wheels/` | Every package and its dependencies, built for the target, plus pip itself |
| `python/python-3.12.10-amd64.exe` | Python installer, installed **for the current user only (no admin)** if it is missing |
| `install_check.py` + `manifest.json` | Checks every file's sha256 before installing; refuses a changed or missing file |
| `requirements.txt` | Exact versions, installed with `pip --no-index` (it cannot go online) |
| `extras/` | Any other files you added (a driver, a tool); copied over, not installed |
| `app/<project>` | Optional copy of the project itself |

## Targets

`windows-amd64`, `windows-x86`, `windows-arm64`, `macos-arm64`, `macos-x86_64`, `linux-x86_64`, `linux-aarch64`.
Python 3.12 needs Windows 10 or 11; for Windows 7 set the Python version to **3.8.10**. Linux bundles use the
target's own `python3`.

## Command line

```sh
python3 airgap.py scan ~/plc-ladder
python3 airgap.py build ~/plc-ladder --target windows-amd64 --app
python3 airgap.py build --only --package pyserial==3.5 --target windows-x86 --python 3.8.10
python3 airgap.py build ~/plc-ladder --extra https://example.org/driver.zip
```

A project can pin its own list in an `airgap.json` file: `{"packages": ["pyserial>=3.5"]}`.

## If something goes wrong

| You see | Do this |
| --- | --- |
| "Missing from the bundle: …" | There is no ready-made wheel for that target and Python version. Try another Python version, or the downloaded app |
| "pypi.org could not be reached" | Check the connection; some work networks and ad blockers stop it |
| "pip is missing here" (downloaded app) | Linux Mint: `sudo apt install python3-pip`, or use the browser version |
| `Install.bat` says a file changed | The copy to the stick went wrong. Copy it again |
| Windows warns about an unknown publisher | The scripts are not signed. "More info", then "Run anyway" |

## Known limits

- **Check the names.** A package name can be a guess from the `import` line. Tap it to see it on PyPI before you build.
- The scanner reads imports. A package loaded some other way (plug-ins, `exec`) needs adding by hand.
- Packages are checked against PyPI's own checksums. The Python installer is recorded in the manifest, but **not**
  checked against python.org's signature.
- Not run yet: `Install.bat` on Windows, `Install.command` on a Mac, the Windows and Mac launchers, Safari, Firefox.

## More

[How it works](HOW_IT_WORKS.md) · [Research and design notes](DESIGN_NOTES.md) · [Changelog](CHANGELOG.md) ·
[Build history](docs/HISTORY.md) · [Third-party parts](THIRD_PARTY.md) · [Contributing](CONTRIBUTING.md) ·
[Security](SECURITY.md)

Tests: `python3 -m unittest discover -s tests` (some need Node 18+ and PyPI). Project started 2026-12-22 12:10.

## Licence

[PolyForm Noncommercial 1.0.0](LICENSE.md): use, change and share it for non-commercial purposes; keep the notice.
Commercial use needs separate permission.

Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
