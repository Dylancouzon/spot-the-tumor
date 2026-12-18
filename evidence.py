"""Paired slide bootstrap conditional on five centers and their fitted models."""

import json
from pathlib import Path

import numpy as np
from scipy.stats import rankdata
from sklearn.metrics import roc_curve

root = Path("hunt/fields")


def read(name):
    return json.loads((root / (name + ".json")).read_text())


a, b = read("hires"), read("detection")
assert all(
    (x["slide"], x["label"], x["center"]) == (y["slide"], y["label"], y["center"])
    for x, y in zip(a["records"], b["records"], strict=True)
)
y = np.array([r["label"] != "negative" for r in a["records"]])
g = np.array([r["center"] for r in a["records"]])
rng = np.random.default_rng(123)
ids = np.concatenate(
    [
        rng.choice(
            np.flatnonzero((g == i) & (y == k)),
            size=(2000, int(((g == i) & (y == k)).sum())),
            replace=True,
        )
        for i in range(5)
        for k in (True, False)
    ],
    axis=1,
)


def run(data):
    score = np.array([r["score"] for r in data["records"]])
    f, t, _ = roc_curve(y, score)
    yy = y[ids]
    s = score[ids]
    auc = ((rankdata(s, axis=1) * yy).sum(1) - 182 * 183 / 2) / (182 * 318)
    p = s >= 0
    balanced = ((p & yy).sum(1) / 182 + ((~p) & (~yy)).sum(1) / 318) / 2
    return dict(
        roc=np.stack([f, t], axis=1).round(5).tolist(),
        aucCI=ci(auc),
        balancedCI=ci(balanced),
    ), auc


def ci(v):
    return np.quantile(v, [0.025, 0.975]).round(4).tolist()


h, x = run(a)
l, z = run(b)
out = dict(high=h, low=l, differenceCI=ci(x - z))
(root / "evidence.json").write_text(json.dumps(out, separators=(",", ":")))
print(h["aucCI"], l["aucCI"], out["differenceCI"])
