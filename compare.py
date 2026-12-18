"""Compare patch methods on the same split, with paired stratified bootstrap intervals."""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler, normalize

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("raw/pcam")
out = Path("hunt/fields")
results = json.loads((out / "patch.json").read_text())


def data(split):
    a = np.load(folder / f"{split}.npz")
    hist = np.array(
        [
            [np.bincount(p[:, :, i].ravel() // 16, minlength=16) for i in range(3)]
            for p in a["images"]
        ]
    ).reshape(len(a["y"]), 48)
    return (
        a["y"],
        a["idx"],
        normalize(np.load(folder / f"{split}.npy").astype(float)),
        hist,
    )


y, ids, x, h = data("train")
vy, _, v, vh = data("valid")
ty, testids, t, th = data("test")
rows = results["records"]
assert np.array_equal(testids, [r["index"] for r in rows]) and np.array_equal(
    ty, [r["label"] for r in rows]
)
centers = normalize(np.stack([x[y == i].mean(0) for i in (0, 1)]))
nearest = np.searchsorted(ids, [r["neighbors"][0] for r in rows])
assert np.array_equal(ids[nearest], [r["neighbors"][0] for r in rows])
scaler = StandardScaler().fit(h)
models = [
    LogisticRegression(alpha=a, max_iter=2000).fit(scaler.transform(h), y)
    for a in (1, 10, 100, 1000, 10000)
]
color = max(models, key=lambda m: m.score(scaler.transform(vh), vy))
pred = {
    "Qdrant · 11 neighbors": np.array([r["votes"] > 5 for r in rows]),
    "Linear classifier": np.array([r["linear"] >= 0 for r in rows]),
    "Single neighbor": y[nearest],
    "Nearest class mean": (t @ centers.T).argmax(1),
    "Color histogram": color.predict(scaler.transform(th)),
}
rng = np.random.default_rng(847)
sample = np.hstack([rng.choice(np.flatnonzero(ty == i), (5000, 1024)) for i in (0, 1)])
stats = []


def ci(x):
    return np.quantile(x, [0.025, 0.975]).round(6).tolist()


for name, p in pred.items():
    ok = p == ty
    stats.append(
        dict(
            name=name,
            correct=int(ok.sum()),
            tp=int(ok[ty == 1].sum()),
            tn=int(ok[ty == 0].sum()),
            accuracy=ok.mean(),
            ci=ci(ok[sample].mean(1)),
        )
    )
assert [s["correct"] for s in stats[:2]] == [1879, 1878]
a, b = [(p == ty).astype(int) for p in list(pred.values())[:2]]
d = dict(
    methods=stats,
    delta=ci((a - b)[sample].mean(1)),
    onlyVote=int(sum(a > b)),
    onlyLinear=int(sum(b > a)),
    alpha=color.alpha,
)
print(d)
d["predictions"] = [
    dict(
        index=int(testids[i]),
        label=int(ty[i]),
        calls=[int(p[i]) for p in pred.values()],
    )
    for i in range(len(ty))
]

train_images = np.load(folder / "train.npz")["images"]
test_images = np.load(folder / "test.npz")["images"]
differences = []
for i in np.flatnonzero(a != b):
    row = rows[i]
    loc = np.searchsorted(ids, row["neighbors"])
    assert np.array_equal(ids[loc], row["neighbors"])
    assert y[loc].sum() == row["votes"]
    strip = np.hstack([test_images[i], *train_images[loc]])
    Image.fromarray(strip).save(out / f"discord-{row['index']}.webp", quality=93)
    differences.append(
        dict(
            index=row["index"],
            label=row["label"],
            votes=row["votes"],
            linear=int(row["linear"] >= 0),
            labels=y[loc].tolist(),
        )
    )
d["discordant"] = differences
(out / "comparison.json").write_text(json.dumps(d, separators=(",", ":")))
