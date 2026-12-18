import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

cases = ["092_1", "096_0", "099_4", "044_4", "012_0", "000_0"]
size = 192


def process(case):
    image = Image.open("raw/" + case + ".png").convert("RGB")
    mask = Image.new("1", image.size)
    polygons = []
    if case != "000_0":
        for item in ET.parse("raw/" + case + ".xml").findall(".//Annotation"):
            pts = [
                (float(c.get("X")) / 16, float(c.get("Y")) / 16)
                for c in item.findall(".//Coordinate")
            ]
            positive = item.get("PartOfGroup") == "Tumor"
            polygons.append(pts)
            ImageDraw.Draw(mask).polygon(pts, fill=int(positive))
    tiles = []
    for y in range(0, image.height - size + 1, size):
        for x in range(0, image.width - size + 1, size):
            box = (x, y, x + size, y + size)
            a = np.asarray(image.crop(box), dtype=np.int16)
            if ((a[:, :, 2] - a[:, :, 1]) > 14).mean() < 0.22:
                continue
            tiles.append([x, y, round(mask.crop(box).histogram()[1] / size**2, 6)])
    print(case, len(tiles), sum(t[2] >= 0.5 for t in tiles), flush=True)
    return {"case": case, "tiles": tiles, "polygons": polygons}


if __name__ == "__main__":
    for case in cases:
        if Path("raw/" + case + ".png").exists():
            Path("raw/" + case + ".json").write_text(json.dumps(process(case)))
