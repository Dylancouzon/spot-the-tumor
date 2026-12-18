"""Verify the Qdrant vote against exhaustive cosine search and export the first example of each outcome."""

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.stats import binomtest
from sklearn.preprocessing import normalize

fields = Path("hunt/fields")
root = Path("raw/pcam")
p = json.loads((fields / "patch.json").read_text())
x, t = [normalize(np.load(root / (s + ".npy"))) for s in ("train", "test")]
train, test = [np.load(root / (s + ".npz")) for s in ("train", "test")]
train_imgs, test_imgs = train["images"], test["images"]
sim = t @ x.T
idx = train["idx"]
labels = train["y"]
truth = test["y"]
cases = {}
for i, r in enumerate(p["records"]):
    assert r["label"] == truth[i] and r["index"] == test["idx"][i]
    ids = np.searchsorted(idx, r["neighbors"])
    assert np.array_equal(idx[ids], r["neighbors"])
    assert labels[ids].sum() == r["votes"]
    assert np.max(abs(sim[i, ids] - np.sort(sim[i])[::-1][: p["k"]])) < 3e-6
    positive = r["votes"] > p["k"] / 2
    key = ("t" if positive == bool(r["label"]) else "f") + ("p" if positive else "n")
    if key in cases:
        continue
    cases[key] = dict(
        index=r["index"],
        votes=r["votes"],
        labels=labels[ids].tolist(),
        similarity=sim[i, ids].round(4).tolist(),
    )
    for j, img in enumerate([test_imgs[i], *train_imgs[ids]]):
        Image.fromarray(img).save(fields / f"vote-{key}-{j}.webp", quality=92)
assert len(cases) == 4
p["examples"] = cases
for name in ["probe", "neighbors"]:
    r = p[name]
    r["ci"] = list(binomtest(r["tp"] + r["tn"], p["n"]).proportion_ci())
print(p["neighbors"])
(fields / "patch.json").write_text(json.dumps(p, separators=(",", ":")))
