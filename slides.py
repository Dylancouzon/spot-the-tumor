"""Package the slide fields and transform annotation coordinates into the game viewport."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from spatial import games, read

dest = Path("hunt/fields")
dest.mkdir(exist_ok=True)
# Level zero dimensions from the TIFF headers. Point grid and XML scale are 1:16.
dims = [(57344, 86016), (116224, 87040), (96651, 197226), (168448, 74240)]
boxes = [
    (0, 310, 3584, 5080),
    (0, 0, 7280, 5350),
    (340, 3540, 5240, 7910),
    (4420, 0, 10490, 4470),
]
for i in (219, 220, 229, 230, 231, 232, 242, 243):
    x, y, _ = read("092_1")["tiles"][i]
    with Image.open("raw/092_1.png") as source:
        source.crop((x, y, x + 192, y + 192)).save(dest / f"{i}.webp", quality=94)
fields = []
for i, case in enumerate(games):
    box = boxes[i]
    im = Image.open("raw/" + case + ".png").crop(box)
    # Some scanners write unacquired background blocks as black.
    arr = np.array(im)
    arr[(arr.max(2) < 6)] = [244, 242, 244]
    im = Image.fromarray(arr)
    if i == 0:
        im = im.transpose(Image.Transpose.ROTATE_90)

    def point(x, y):
        return [y - box[1], box[2] - x] if i == 0 else [x - box[0], y - box[1]]

    outlines = []
    for a in ET.parse("raw/" + case + ".xml").findall(".//Annotation"):
        pts = [
            point(float(c.get("X")) / 16, float(c.get("Y")) / 16)
            for c in a.findall(".//Coordinate")
        ]
        outlines.append({"points": pts, "exclude": a.get("PartOfGroup") == "Exclusion"})
    mask = Image.new("1", im.size)
    for poly in sorted(outlines, key=lambda p: p["exclude"]):
        assert all(
            0 <= x <= im.width and 0 <= y <= im.height for x, y in poly["points"]
        )
        ImageDraw.Draw(mask).polygon(
            [tuple(p) for p in poly["points"]], fill=int(not poly["exclude"])
        )
    frac = mask.histogram()[1] / (im.width * im.height)
    tiles = [point(x + 96, y + 96) for x, y, _ in read(case)["tiles"]]
    fields.append(
        dict(
            id=case,
            dims=dims[i],
            box=box,
            rotated=i == 0,
            w=im.width,
            h=im.height,
            polys=outlines,
            frac=frac,
            tiles=tiles,
        )
    )
    im.thumbnail((3800, 3200))
    im.save(dest / (case + ".webp"), quality=87)
    print(case, len(tiles) * 121, frac)
(dest / "fields.json").write_text(json.dumps(fields, separators=(",", ":")))
