"""Measure sampling coverage on the independently outlined subset after sampling."""

import json
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw

from catalog import base, files
from cohort import folder as source
from hires import dest, rows

folder = Path("raw/outline_audit")
folder.mkdir(exist_ok=True)


def fetch(s):
    p = folder / (s + ".xml")
    if not p.exists():
        r = requests.get(base + "CAMELYON17/annotations/" + s + ".xml", timeout=60)
        r.raise_for_status()
        ET.fromstring(r.content)
        p.write_bytes(r.content)


def measure(p):
    name = p.stem + ".tif"
    with np.load(dest / (name + ".npz")) as d:
        coords = d["coords"]
        h, w = d["shape"]
    im = Image.new("1", (w, h))
    draw = ImageDraw.Draw(im)
    polys = []
    for a in sorted(
        ET.parse(p).findall(".//Annotation"),
        key=lambda a: a.get("PartOfGroup") == "Exclusion",
    ):
        assert a.get("PartOfGroup") in ("Tumor", "Exclusion")
        pts = [
            (float(c.get("X")) / 16, float(c.get("Y")) / 16)
            for c in a.findall(".//Coordinate")
        ]
        draw.polygon(pts, fill=int(a.get("PartOfGroup") == "Tumor"))
        polys.append([[round(x), round(y)] for x, y in pts])
    total = im.histogram()[1]
    pixels = [im.crop((x, y, x + 384, y + 384)).histogram()[1] for y, x in coords]
    covered = sum(pixels)
    thumb = Image.open(source / (name + ".png")).crop((0, 0, int(w / 4), int(h / 4)))
    arr = np.asarray(thumb).copy()
    arr[arr.max(2) < 10] = 245
    thumb = Image.fromarray(arr)
    thumb.thumbnail((780, 780))
    thumb.save(Path("hunt/fields") / (p.stem + ".webp"), quality=82)
    first = next((i + 1 for i, v in enumerate(pixels) if v), None)
    assert 0 <= covered <= total and total
    return dict(
        slide=name,
        fields=coords[:, ::-1].tolist(),
        first=first,
        width=int(w),
        height=int(h),
        polys=polys,
        label=next(r["stage"] for r in rows if r["patient"] == name),
        intersect=covered > 0,
        area=round(covered / total, 6),
    )


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, files("annotations")))
    audit = [measure(p) for p in sorted(folder.glob("*.xml"))]
    assert len(audit) == 50
    print(sum(a["intersect"] for a in audit))
    Path("hunt/fields/audit.json").write_text(json.dumps(audit))
