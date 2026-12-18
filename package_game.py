import base64
import json
import os
import shutil
from pathlib import Path

src = Path("hunt")


def uri(p, mime):
    return "data:" + mime + ";base64," + base64.b64encode(p.read_bytes()).decode()


dest = Path("game-dist")
dest.mkdir(exist_ok=True)
html = (src / "index.html").read_text()
css = (src / "style.css").read_text()
html = html.replace(
    '"qdrant.svg"', '"' + uri(src / "qdrant.svg", "image/svg+xml") + '"'
)
for logo in ("github.svg","huggingface.svg"):
    html=html.replace('"'+logo+'"','"'+uri(src/logo,'image/svg+xml')+'"')
css = css.replace("mona.woff2", uri(src / "mona.woff2", "font/woff2"))
html = html.replace(
    '<link rel="stylesheet" href="style.css" />', "<style>" + css + "</style>"
)
bundle = dict(
    **{
        name: json.loads((src / f"fields/{name}.json").read_text())
        for name in ("hires", "evidence", "patch", "comparison")
    },
    audit=json.loads((src / "fields/audit.json").read_text()),
    baseline=json.loads((src / "fields/baseline.json").read_text()),
    detection=json.loads((src / "fields/detection.json").read_text()),
    bench=json.loads((src / "fields/bench.json").read_text()),
    fields=json.loads((src / "fields/fields.json").read_text()),
    picks=json.loads((src / "fields/picks.json").read_text()),
    bots={p.stem: uri(p, "image/png") for p in (src / "qbot").glob("*.png")},
    images={p.stem: uri(p, "image/webp") for p in (src / "fields").glob("*.webp")},
)
html = html.replace(
    '<script type="module" src="app.js"></script>',
    "<script>window.bundle="
    + json.dumps(bundle, separators=(",", ":"))
    + '</script><script type="module">'
    + (src / "app.js").read_text()
    + "</script>",
)
assert 'src="app.js"' not in html and 'href="style.css"' not in html
(dest / "spot-the-tumor.html").write_text(html)
web = Path("game-web")
import sys
from html import escape
from tempfile import TemporaryDirectory

domain = os.getenv("VERCEL_PROJECT_PRODUCTION_URL") or os.getenv("VERCEL_URL")
origin = (
    sys.argv[1].rstrip("/")
    if len(sys.argv) > 1
    else ("https://" + domain if domain else "")
)
card = Path("spot-the-tumor.jpg")
meta = f"""
    <meta property="og:title" content="Spot the tumor · You vs. Qbot" />
    <meta property="og:description" content="Four pathology slides. Can you beat Qbot? Explore the results from EmbeddingGemma Biomed and Qdrant." />
    <meta name="twitter:card" content="summary_large_image" />
    <meta property="og:image" content="{escape(origin + "/" + card.name)}" />
    <meta property="og:image:width" content="1200" />
    <meta property="og:image:height" content="630" />
    <meta property="og:type" content="website" />
    <meta name="twitter:image" content="{escape(origin + "/" + card.name)}" />
    <meta property="og:image:alt" content="Qbot waves beside a lymph node slide in Spot the tumor." />
"""
if origin:
    meta += f'<link rel="canonical" href="{escape(origin)}/" /><meta property="og:url" content="{escape(origin)}/" />'
with TemporaryDirectory() as tmp:
    root = Path(tmp) / "web"
    shutil.copytree(src, root)
    shutil.copy2(card, root)
    (root / "index.html").write_text(
        (src / "index.html")
        .read_text()
        .replace('<html lang="en">', '<html lang="en" data-static>')
        .replace("</head>", meta + "</head>")
    )
    shutil.make_archive("spot-the-tumor-web", "zip", root)
    shutil.copytree(root, web, dirs_exist_ok=True)
