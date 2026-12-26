#!/usr/bin/env python3
"""Make docs/Airgapped-Dependency-manual.pdf from the repo's own documents.
Needs: pip install markdown pillow playwright cairosvg; python -m playwright install chromium. Uses qpdf if present.
Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
Licensed under the PolyForm Noncommercial License 1.0.0. No warranty."""
import io, os, pathlib, re, shutil, subprocess, sys, tempfile
import markdown
from PIL import Image
from playwright.sync_api import sync_playwright

R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import airgap  # noqa: E402
OUT = pathlib.Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else R / "docs/Airgapped-Dependency-manual.pdf"
REPO = "https://github.com/The-Dorkknight/airgapped-dependency"
CH = [("README.md", "Guide"), ("HOW_IT_WORKS.md", "How it works"), ("DESIGN_NOTES.md", "Research and design notes"),
      ("CHANGELOG.md", "Changelog"), ("docs/HISTORY.md", "Build history"), ("THIRD_PARTY.md", "Third-party parts"), ("LICENSE.md", "Licence")]
T = pathlib.Path(tempfile.mkdtemp())


def pic(path):
    """A small JPEG copy, so the PDF stays small."""
    path = pathlib.Path(path)
    out = T / (path.stem + ".jpg")
    if not out.exists():
        if path.suffix == ".svg":
            import cairosvg
            im = Image.open(io.BytesIO(cairosvg.svg2png(url=str(path), output_width=1000)))
        else:
            im = Image.open(path)
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.split()[3])
        bg.thumbnail((1100, 2400))
        bg.save(out, quality=76, progressive=True)
    return out.as_uri()


def chapter(i, f, title):
    s = (R / f).read_text(encoding="utf-8")
    if f != "LICENSE.md":
        s = re.sub(r"\A\s*# .*\n", "", s)
    s = re.sub(r"(?m)^(?!\s*[-|>#]|\s*$)(\S.*)\n(?=- )", r"\1\n\n", s)      # a list needs a blank line before it here
    h = markdown.markdown(s, extensions=["tables", "fenced_code", "sane_lists", "toc"])
    base = (R / f).parent
    h = re.sub(r'id="([^"]+)"', rf'id="c{i}-\1"', h)
    h = re.sub(r'<img([^>]*?)src="([^":]+)"', lambda m: f'<img{m[1]}src="{pic(base / m[2])}"', h)

    def link(m):
        u = m[1]
        if u.startswith("http"):
            return m[0]
        if u.startswith("#"):
            return f'href="#c{i}-{u[1:]}"'
        rel = os.path.relpath(base / u, R).replace(os.sep, "/")
        k = [n for n, (g, _) in enumerate(CH) if g == rel]
        return f'href="#c{k[0]}"' if k else f'href="{REPO}/blob/main/{rel}"'
    h = re.sub(r'href="([^"]+)"', link, h)
    return f'<section class="ch" id="c{i}"><div class="hd">{title}</div>{h}</section>'


CSS = """@page{size:A4;margin:14mm 14mm 16mm}*{box-sizing:border-box}
body{font:10pt/1.45 Inter,"DejaVu Sans",sans-serif;color:#1d2530;margin:0}
.cover{height:262mm;display:flex;flex-direction:column;justify-content:space-between}
.cover h1{font-size:34pt;margin:5mm 0 2mm;color:#12514d;line-height:1.1}.cover p{font-size:14pt;margin:0 0 4mm}
.pill{display:inline-block;background:#a5600f;color:#fff;border-radius:20pt;padding:2pt 11pt;font-weight:700;font-size:10pt}
.cover img.s{width:100%;border:1px solid #ddd6c8;border-radius:8pt}.small{font-size:9pt!important;color:#5d6a78}
.toc a{display:block;padding:5pt 0;border-bottom:1px solid #ddd6c8;color:#12514d;text-decoration:none;font-size:12.5pt}
.ch{break-before:page}.hd{background:linear-gradient(90deg,#12514d,#1f8a70);color:#fff;font-size:21pt;font-weight:700;border-radius:8pt;padding:9pt 14pt;margin-bottom:10pt}
h2{color:#12514d;font-size:15pt;margin:14pt 0 5pt;border-bottom:2px solid #d9efed;break-after:avoid}h3{break-after:avoid}
a{color:#1f6f63}img{max-width:100%;max-height:120mm;border:1px solid #ddd6c8;border-radius:6pt;display:block;margin:4pt auto}
p{orphans:3;widows:3}blockquote{background:#fdf3dc;border-left:5px solid #a5600f;margin:0 0 8pt;padding:6pt 12pt;border-radius:4pt}
table{border-collapse:collapse;width:100%;font-size:9.5pt;margin:6pt 0}tr{break-inside:avoid}td,th{border:1px solid #ddd6c8;padding:3.5pt 6pt;text-align:left;vertical-align:top;overflow-wrap:anywhere}
th{background:#d9efed}tr:nth-child(even) td{background:#faf7f0}code{font:9pt "DejaVu Sans Mono",monospace;background:#eef3f2;border-radius:3pt;padding:0 2.5pt}
pre{background:#11151a;color:#e7ecf2;border-radius:6pt;padding:8pt 11pt;white-space:pre-wrap;break-inside:avoid}pre code{background:none;color:inherit;font-size:8.6pt}"""
img = R / "docs/images"
v = airgap.__version__
html = f"""<!doctype html><meta charset="utf-8"><title>Airgapped Dependency {v}: manual</title><style>{CSS}</style>
<div class="cover"><div><img src="{pic(img / 'icon-512.png')}" style="width:24mm;border:0;margin:0"><h1>Airgapped Dependency</h1>
<p>Get a Python app's dependencies onto a computer that never goes online.</p><span class="pill">WORK IN PROGRESS</span>
<p class="small" style="margin-top:3mm">Manual and research notes · version {v} · built {airgap.__build_date__}</p></div>
<img class="s" src="{pic(img / 'scan.webp')}">
<p class="small">© 2026 Matthew Armstrong · github.com/The-Dorkknight/airgapped-dependency<br>Source-available under PolyForm Noncommercial 1.0.0. No warranty, no liability. Install.bat has not been run on a real Windows PC yet.</p></div>
<div class="toc" style="break-before:page"><div class="hd">Contents</div>{''.join(f'<a href="#c{i}">{i + 1}. {t}</a>' for i, (_, t) in enumerate(CH))}</div>
{''.join(chapter(i, *c) for i, c in enumerate(CH))}"""
(T / "m.html").write_text(html, encoding="utf-8")
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-proxy-server", "--allow-file-access-from-files"])
    pg = b.new_page()
    pg.goto((T / "m.html").as_uri())
    pg.pdf(path=str(T / "m.pdf"), format="A4", print_background=True, display_header_footer=True, prefer_css_page_size=True,
           header_template="<span></span>", footer_template=f'<div style="font:7pt sans-serif;width:100%;text-align:center;color:#777">Airgapped Dependency {v} · work in progress · PolyForm Noncommercial · page <span class="pageNumber"></span> / <span class="totalPages"></span></div>')
    b.close()
if shutil.which("qpdf"):
    subprocess.run(["qpdf", "--object-streams=generate", "--compress-streams=y", "--recompress-flate", str(T / "m.pdf"), str(OUT)], check=True)
else:
    shutil.copy(T / "m.pdf", OUT)
print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")
