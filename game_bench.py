"""Compare the same query with and without grouping. Time only the game call."""

import json
from pathlib import Path

import numpy as np
from qdrant_client import models as m

from spatial import collection, db, games, locate, search, target

folder = Path("hunt/fields")
fields = json.loads((folder / "fields.json").read_text())


def inside(poly, x, y):
    pts = poly["points"]
    return (
        sum(
            (a > y) != (b > y) and x < (v - u) * (y - a) / (b - a) + u
            for (u, a), (v, b) in zip(pts, pts[1:] + pts[:1])
        )
        % 2
    )


def score(picks):
    out = []
    for field in fields:
        p = picks[field["id"]]
        a, b, r, _ = field["box"]
        x, y = (
            (p["y"] - b, r - p["x"]) if field["rotated"] else (p["x"] - a, p["y"] - b)
        )
        out.append(
            sum(
                (-1 if poly["exclude"] else 1) * inside(poly, x, y)
                for poly in field["polys"]
            )
            > 0
        )
    return out


assert db.count(collection, exact=True).count == 115313
assert [f["id"] for f in fields] == games
for i in range(10):
    search()
runs = [search() for _ in range(200)]
assert all(r["results"] == runs[0]["results"] for r in runs)
ms = [r["ms"] for r in runs]
hits = score(runs[0]["results"])
assert hits == [True, False, True, True]
plain = db.query_points(
    collection, query=target(), limit=4, search_params=m.SearchParams(exact=True)
).points
plain = [games.index(point.payload["patient"]) + 1 for point in plain]
grouped = [games.index(key) + 1 for key in runs[0]["results"]]
individual = []
for q in np.load("raw/092_1-dense.npy").astype(np.float32).mean(axis=1):
    groups = db.query_points_groups(
        collection,
        query=q.tolist(),
        group_by="patient",
        limit=4,
        group_size=1,
        search_params=m.SearchParams(exact=True),
    ).groups
    individual.append(score({g.id: locate(g.hits[0]) for g in groups}))
data = dict(
    version=db.info().version,
    p50=round(float(np.median(ms)), 1),
    p95=round(float(np.percentile(ms, 95)), 1),
    hits=hits,
    plain=plain,
    grouped=grouped,
    individual=individual,
)
print(data, sum(map(sum, individual)))
(folder / "bench.json").write_text(json.dumps(dict(**data, ms=ms)))
