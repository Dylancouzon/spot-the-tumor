"""Recompute the held-out decisions from stored vectors and official labels."""

import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, roc_auc_score
from sklearn.preprocessing import StandardScaler

from cohort import folder, rows

x = np.stack([np.load(folder / (r["patient"] + ".npy")) for r in rows]).astype(
    "float64"
)
y = np.array([int(r["stage"] != "negative") for r in rows])
center = np.array([int(r["center"]) for r in rows])
high = np.stack(
    [np.load(folder.parent / "hires" / (r["patient"] + ".npy")) for r in rows]
).astype("float64")
for version, features, alpha in [
    ("hires", None, None),
    ("baseline", np.hstack([x.mean(1), x.max(1)]), 1),
    ("detection", x.max(1), 1000),
]:
    d = json.loads(Path("hunt/fields/" + version + ".json").read_text())
    assert len(d["records"]) == len(rows) == 500 and len(d["ms"]) == 100
    assert len({r["slide"] for r in d["records"]}) == 500
    assert all(
        r["slide"] == row["patient"]
        and r["label"] == row["stage"]
        and r["center"] == int(row["center"])
        for r, row in zip(d["records"], rows, strict=True)
    )
    scores = np.empty(len(y))
    for val in range(5):
        test = center == val
        train = ~test
        assert test.sum() == 100
        if version == "hires":
            fold = d["folds"][val]
            alpha = fold["alpha"]
            avg, std = high.mean(1), high.std(1)
            features = {
                "mean": avg,
                "max": high.max(1),
                "mean_var": np.hstack([avg, std]),
                "variation": std,
                "mean_max": np.hstack([avg, high.max(1)]),
            }[fold["pooling"]]
        scaler = StandardScaler().fit(features[train])
        clf = LogisticRegression(
            alpha=alpha, class_weight="balanced", max_iter=2000
        ).fit(scaler.transform(features[train]), y[train])
        scores[test] = clf.decision_function(scaler.transform(features[test]))
    assert np.allclose(scores, [r["score"] for r in d["records"]], atol=1e-4)
    assert np.array_equal(scores >= 0, [r["flagged"] for r in d["records"]])
    assert round(roc_auc_score(y, scores), 4) == d["auc"]
    cm = confusion_matrix(y, scores >= 0).ravel()
    assert list(cm) == [d[k] for k in ("tn", "fp", "fn", "tp")]
    print(version, cm, d["auc"])
