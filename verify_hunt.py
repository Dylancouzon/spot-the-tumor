"""Independently check grouped cosine results and the spatial mapping."""

import json
from pathlib import Path

import numpy as np

from spatial import collection, db, games, read, search, target

fields = json.loads(Path("hunt/fields/fields.json").read_text())


def inside(poly, x, y):
    hit = False
    for (xa, ya), (xb, yb) in zip(poly, poly[1:] + poly[:1]):
        if (ya > y) != (yb > y) and x < (xb - xa) * (y - ya) / (yb - ya) + xa:
            hit = not hit
    return hit


q = target()
q = q / np.linalg.norm(q)
result = search()
assert len(result["results"]) == 4
count = 0
for case, f in zip(games, fields, strict=True):
    v = np.load("raw/" + case + "-dense.npy").reshape(-1, 768).astype("float32")
    count += len(v)
    scores = (v @ q) / np.linalg.norm(v, axis=1)
    idx = scores.argmax()
    p = result["results"][case]
    assert abs(p["score"] - scores[idx]) < 1e-5
    j, k = divmod(int(idx), 121)
    tx, ty, _ = read(case)["tiles"][j]
    assert (
        abs(p["x"] - tx - 192 * ((k % 11) + 0.5) / 11) < 1e-5
        and abs(p["y"] - ty - 192 * ((k // 11) + 0.5) / 11) < 1e-5
    )
    a, b, r, _ = f["box"]
    x, y = (p["y"] - b, r - p["x"]) if f["rotated"] else (p["x"] - a, p["y"] - b)
    hit = (
        sum(
            (-1 if poly["exclude"] else 1)
            for poly in f["polys"]
            if inside(poly["points"], x, y)
        )
        > 0
    )
    print(case, "score", scores[idx], x, y, "inside", hit)
assert count == db.count(collection, exact=True).count
print(count, result["ms"])
Path("hunt/fields/picks.json").write_text(json.dumps(result))
