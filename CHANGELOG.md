# Changelog - Airgapped Dependency

## 0.2.0-wip - 2026-12-23 12:00

**Now a web app**, and still a download that runs from source.
- New `docs/airgap.js`: scans, works out dependencies, downloads, checks and zips inside the browser. No server, no
  Python. Pick or drop a folder or a zip. Works from github.io or opened from disk.
- One page (`docs/index.html`) for both versions; it uses `airgap.py` when a launcher started it. Replaces `web/`.
- Python installer in the browser: download it, add it, and its name and size are checked.
- Package names link to PyPI, so a guessed name can be checked.
- **Fixed:** packages that only the target needs were left out (`tqdm` for Windows had no `colorama`), so the offline
  install would fail; packages only this computer needs are no longer packed. `uvicorn[standard]` for Windows works.
- **Fixed (security):** the local server could serve files outside its web folder, and answered other web pages.
- **Fixed:** odd characters in a project name could break the installer scripts.
- Failed downloads no longer flood the log. Linux builds from glibc 2.17 to 2.28 are all considered.
- Launchers renamed: `Airgap-Linux.sh`, `Airgap-Windows.bat`, `Airgap-Mac.command`.
- Tested for real on Linux: 25 tests, including browser engine against Python's parser and pip; full builds in Chromium
  from a sub-path, from disk, at phone size and with the local app; the python.org download.
- Not tested: Install.bat and the launchers on Windows and Mac, Firefox, Safari, a real phone, a real 7th-gen i3.

## 0.1.0-wip - 2026-12-22 12:10

First build.
- Scanner: reads imports with `ast` (never runs the code), skips the standard library and the project's own modules,
  maps import names to PyPI names (serial -> pyserial, PIL -> Pillow ...), marks optional imports and ones used only
  by tests/tools/docs, and merges requirements*.txt, pyproject.toml and airgap.json.
- Builder: `pip download` for the target platform and Python version (plus pip itself). A package without a wheel is
  built locally if it is pure Python, otherwise reported as missing. The Python installer comes from python.org, and
  any extra URLs are downloaded too. Writes sha256 checksums for every file and makes a zip.
- Target installers: `Install.bat` (finds or installs Python per user, no admin, verifies, `pip --no-index`),
  `Install.sh` / `Install.command`.
- Web UI (standard library server) with a folder browser, package table, live log, heartbeat and Stop button.
  Command line: `scan` / `build`. Launchers: Airgap.sh / .command / .bat.
- Tested: 11 tests; a Linux offline install in a fresh venv; Windows, macOS and pure/compiled wheel selection.
  Not yet tested: Install.bat on real Windows, and the python.org download (blocked in the build sandbox).
