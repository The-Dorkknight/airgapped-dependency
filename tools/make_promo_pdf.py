#!/usr/bin/env python3
"""Make the two picture-led PDFs to record and narrate over (tall 9:16, wide 16:10), plus the captions file.
Needs: pip install pillow playwright cairosvg; python -m playwright install chromium.
Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
Licensed under the PolyForm Noncommercial License 1.0.0. No warranty."""
import io, pathlib, sys, tempfile
import cairosvg
from PIL import Image
from playwright.sync_api import sync_playwright

R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import airgap  # noqa: E402
T, IMG = pathlib.Path(tempfile.mkdtemp()), R / "docs/images"
SITE = "The-Dorkknight.github.io/<wbr>airgapped-dependency"
# caption, short text, picture, crop for the tall version (left, top, right, bottom as fractions), what to say
PAGES = [
    ("Airgapped Dependency", "Python apps on computers that never go online.", "icon-512.png", None,
     "Some computers must never touch the internet. Here is how I get Python apps onto them."),
    ("The offline PC problem", "One app needs a package, that package needs another, and pip only works online.", "flow.svg", None,
     "One app needs a package, that package needs another, and the installer wants the internet. So this does it with a USB stick."),
    ("Drop in your project", "It reads the code, never runs it, and lists what the app needs. Your files stay on your device.", "scan.webp", (.01, .15, .5, .93),
     "Drop the project folder on the page. It reads the code and lists every package it needs. Nothing is uploaded."),
    ("Pick the offline computer", "Windows, Mac or Linux. Add the Python installer if it has none.", "target.webp", (.01, .01, .56, .86),
     "Tell it what the offline computer is. If it has no Python, add the installer too."),
    ("One zip, everything checked", "Every file gets a checksum, so a bad copy on the stick is caught.", "build.webp", (.01, .01, .54, 1),
     "Press build. You get one zip with everything in it, and a checksum for every file."),
    ("Works from a phone", "It runs in the browser. Nothing to install on this side either.", "phone.webp", None,
     "It all runs in the browser, so there is nothing to install on this side either."),
    ("Try it", SITE, "icon-512.png", None,
     "The link is in the description. It is a work in progress, so tell me what breaks."),
]


def pic(name, crop, width, tag):
    p = IMG / name
    im = Image.open(io.BytesIO(cairosvg.svg2png(url=str(p), output_width=1600))) if p.suffix == ".svg" else Image.open(p)
    im = im.convert("RGBA")
    if name == "flow.svg" and tag == "tall":           # the wide drawing becomes three stacked parts
        w, h = im.size
        cuts = [im.crop((int(a * w), int(.13 * h), int(b * w), int(.76 * h))) for a, b in ((.024, .309), (.41, .59), (.691, .976))]
        im = Image.new("RGBA", (max(c.width for c in cuts) + 40, sum(c.height for c in cuts) + 40), "#fffdf8")
        y = 10
        for c in cuts:
            im.paste(c, ((im.width - c.width) // 2, y), c)
            y += c.height + 10
    elif crop:
        w, h = im.size
        im = im.crop((int(crop[0] * w), int(crop[1] * h), int(crop[2] * w), int(crop[3] * h)))
    bg = Image.new("RGB", im.size, "#12514d" if name.startswith("icon") else "#fffdf8")
    bg.paste(im, mask=im.split()[3])
    bg.thumbnail((width, 1800))
    out = T / f"{tag}-{pathlib.Path(name).stem}.jpg"
    bg.save(out, quality=78, progressive=True)
    return out.as_uri()


BASE = """*{box-sizing:border-box;margin:0}body{font-family:Inter,"DejaVu Sans",sans-serif;color:#1d2530}
.p{display:flex;overflow:hidden;break-after:page;position:relative;background:linear-gradient(160deg,#fffdf8 0%,#d9efed 75%,#9fd8cb 100%)}
.p.end{background:linear-gradient(160deg,#12514d,#1f8a70);color:#fff}.icon img{border:0;border-radius:23%;background:none;box-shadow:none}.end h1,.end b{color:#fff!important}h1{color:#12514d;line-height:1.08;letter-spacing:-.02em}
.p:last-child{break-after:auto}img{border-radius:28px;border:6px solid #12514d;box-shadow:0 18px 44px #12514d44;background:#fffdf8}
.pill{align-self:flex-start;background:#a5600f;color:#fff;border-radius:60px;padding:8px 26px;font-weight:700;font-size:26px;margin-top:30px}"""
SHAPES = {
    "shorts": (1080, 1920, """.p{width:1080px;height:1920px;flex-direction:column;padding:180px 150px 0 80px}h1{font-size:86px}.t{font-size:44px;line-height:1.35;margin-top:26px;margin-bottom:8px}
      .pic{margin-top:52px}.pic img{width:850px;max-height:1060px;object-fit:contain;display:block}.phone img{width:auto}.icon img{width:760px}"""),
    "screen": (1920, 1200, """.p{width:1920px;height:1200px;align-items:center;gap:70px;padding:70px}.txt{width:560px;flex:none;display:flex;flex-direction:column}h1{font-size:74px}.t{font-size:36px;line-height:1.4;margin-top:26px}
      .pic{flex:1;display:flex;justify-content:center}.pic img{max-width:100%;max-height:1050px}.icon img{width:620px}"""),
}
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-proxy-server", "--allow-file-access-from-files"])
    for shape, (w, h, css) in SHAPES.items():
        tag, body = ("tall" if shape == "shorts" else "wide"), ""
        for i, (cap, text, name, crop, _) in enumerate(PAGES):
            icon, last = name.startswith("icon"), i == len(PAGES) - 1
            extra = f'<span class="pill">{airgap.__version__} · WORK IN PROGRESS</span>' if icon else ""
            body += (f'<div class="p{" end" if last else ""}"><div class="txt"><h1>{cap}</h1><div class="t">{text}</div>{extra}</div>'
                     f'<div class="pic{" icon" if icon else ""}{" phone" if name in ("phone.webp", "flow.svg") else ""}"><img src="{pic(name, crop if tag == "tall" else None, 1080 if tag == "tall" else 1400, tag)}"></div></div>')
        (T / "p.html").write_text(f'<!doctype html><meta charset="utf-8"><style>@page{{size:{w}px {h}px;margin:0}}{BASE}{css}</style>{body}', encoding="utf-8")
        pg = b.new_page()
        pg.goto((T / "p.html").as_uri())
        out = R / f"docs/Airgapped-Dependency-promo-{shape}.pdf"
        pg.pdf(path=str(out), width=f"{w}px", height=f"{h}px", print_background=True, prefer_css_page_size=True)
        print(f"wrote {out.name} ({out.stat().st_size // 1024} KB)", flush=True)
    b.close()

ts = lambda s: f"{int(s // 3600):02}:{int(s % 3600 // 60):02}:{int(s % 60):02},{int(s * 1000 % 1000):03}"
srt, t = "", 0.0
md = "# Narration\n\nOne or two lines per page. Total about {total} seconds.\n\n"
for i, (cap, *_, say) in enumerate(PAGES, 1):
    d = max(4.5, len(say.split()) / 2.6)
    srt += f"{i}\n{ts(t)} --> {ts(t + d)}\n{say}\n\n"
    md += f"**Page {i}: {cap}** ({d:.0f} s)\n\n> {say}\n\n"
    t += d
md += ("## For the upload\n\n**Short title:** Python on a PC that never goes online\n\n**Description:** Pack everything a Python app needs into one "
       "zip, from your browser. Work in progress.\nhttps://The-Dorkknight.github.io/airgapped-dependency/\nhttps://github.com/The-Dorkknight/airgapped-dependency\n\n"
       "**Hashtags:** #python #airgapped #windows\n\nThe screenshots show a small example project.\n")
(R / "docs/promo/NARRATION.md").write_text(md.format(total=round(t)), encoding="utf-8")
(R / "docs/promo/captions.srt").write_text(srt, encoding="utf-8")
