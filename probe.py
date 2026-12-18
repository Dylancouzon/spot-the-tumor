"""Linear PCam probe selected only on validation and a separate Qdrant nearest-neighbor reference."""

import hashlib
import json
from pathlib import Path

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client import models as m
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, roc_auc_score
from sklearn.preprocessing import StandardScaler

root = Path("raw/pcam")


def split(name):
    a = np.load(root / (name + ".npz"))
    x = np.load(root / (name + ".npy")).astype("float64")
    assert len(x) == len(a["idx"]) and len(x) == len(a["y"]) and x.shape[1] == 768
    return (
        x,
        a["y"],
        a["idx"],
        set(hashlib.sha256(im).hexdigest() for im in a["images"]),
    )


x, y, idx, h = split("train")
v, vy, _, vh = split("valid")
t, ty, ti, th = split("test")
assert not h & th and not vh & th and not h & vh
scaler = StandardScaler().fit(x)
best = -1
for a in [1, 10, 100, 1000, 10000]:
    clf = LogisticRegression(alpha=a, max_iter=2000).fit(scaler.transform(x), y)
    acc = balanced_accuracy_score(vy, clf.predict(scaler.transform(v)))
    if acc > best:
        best = acc
        model = clf
score = model.decision_function(scaler.transform(t))
print("linear", best, model.alpha, balanced_accuracy_score(ty, score >= 0), flush=True)
db = QdrantClient(url="http://127.0.0.1:6358")
name = "pcam_patch_reference_4096_v1"
if not db.collection_exists(name):
    db.create_collection(
        name, vectors_config=m.VectorParams(size=768, distance=m.Distance.COSINE)
    )
db.upload_collection(
    name, vectors=x.astype("float32"), ids=list(range(len(x))), wait=True
)
assert db.count(name, exact=True).count == len(x)


def neighbors(queries):
    inds = []
    for i in range(0, len(queries), 64):
        batch = db.query_batch_points(
            name,
            [
                m.QueryRequest(
                    query=q.tolist(),
                    limit=31,
                    params=m.SearchParams(exact=True),
                    with_payload=False,
                )
                for q in queries[i : i + 64]
            ],
        )
        inds.extend([[p.id for p in res.points] for res in batch])
    return np.array(inds)


vi = neighbors(v)
k = max(
    [1, 3, 5, 7, 11, 15, 21, 31],
    key=lambda k: balanced_accuracy_score(vy, y[vi[:, :k]].mean(1) > 0.5),
)
top = neighbors(t)[:, :k]
pred = y[top].mean(1)
print("knn", k, balanced_accuracy_score(ty, pred > 0.5))


def metrics(scores, threshold):
    tn, fp, fn, tp = confusion_matrix(ty, scores >= threshold).ravel().tolist()
    return dict(
        tp=tp,
        tn=tn,
        fp=fp,
        fn=fn,
        auc=round(roc_auc_score(ty, scores), 5),
        balanced=balanced_accuracy_score(ty, scores >= threshold),
    )


result = dict(
    alpha=model.alpha,
    k=k,
    n=len(ty),
    train=len(y),
    valid=len(vy),
    probe=metrics(score, 0),
    neighbors=metrics(pred, 0.5),
    records=[
        dict(
            index=int(i),
            label=int(l),
            linear=round(float(s), 6),
            votes=int(y[ids].sum()),
            neighbors=idx[ids].tolist(),
        )
        for i, l, s, ids in zip(ti, ty, score, top)
    ],
)
Path("hunt/fields/patch.json").write_text(json.dumps(result, separators=(",", ":")))
from PIL import Image

images = np.load(root / "test.npz")["images"]
for label in [0, 1]:
    i = np.flatnonzero(ty == label)[0]
    Image.fromarray(images[i]).save(f"hunt/fields/pcam{label}.webp", lossless=True)
