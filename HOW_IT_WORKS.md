# How it works

## One page, two engines

`docs/index.html` is the whole user interface. When it opens it looks for the Python program behind it:

- **Not there** (github.io, or the file opened from disk): `docs/airgap.js` does the work inside the browser.
- **There** (started with a launcher): `airgap.py` does the work with pip, and can also use your folders directly.

Both use the same tables and the same installer scripts. `tools/build_web.py` copies them from `airgap.py` into
`docs/data.js`, and a test fails if they ever differ.

## What happens

1. **Scan.** Every `.py` file is read, never run. Imports are listed; the standard library and the project's own
   modules are left out. `requirements*.txt`, `pyproject.toml` and `airgap.json` are read too.
2. **Work out the full list.** Each package says what else it needs, with rules such as "only on Windows". Those rules
   are answered for the *offline* computer, not for yours.
3. **Pick the files.** For each package: the newest version that fits every rule, in the build that suits the target.
   If several builds fit, the one that works on the oldest systems is used.
4. **Download.** From PyPI, compared with PyPI's sha256 checksum.
5. **Pack.** Wheels, installer scripts and a manifest with a checksum for every file, in one zip.

## What it sends, and where

| From | To | What |
| --- | --- | --- |
| Browser version | pypi.org, files.pythonhosted.org | Names of the packages you ticked, and what they need |
| Browser version | A link you typed under "Extra files" | An ordinary download |
| Downloaded app | the same, plus python.org | The Python installer |

Your code is not uploaded anywhere. There is no tracking, no account, and no server of ours. (GitHub hosts the page,
so GitHub sees a normal page visit.)

## What it changes

- **Your computer:** nothing but the bundle it saves. The downloaded app writes to `~/Airgap/` and replaces an older
  bundle of the same name there.
- **The offline PC:** installs Python for the current user if it is missing (only if you included it), then the
  packages into that Python. Nothing is downloaded there.

## The local server

The downloaded app opens a small web server on `127.0.0.1`, reachable only from your own computer. It refuses requests
that come from any other web page.

## Why this is a web app and not a download

It is light (under 100 KB of page and code), needs no driver or native code, and PyPI lets web pages read its files.
Only python.org does not, which is why the Python installer takes two taps.
