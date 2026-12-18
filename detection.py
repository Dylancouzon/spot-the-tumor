"""Five-fold slide classification. A complete hospital is held out per fold."""

import json
from pathlib import Path
from time import perf_counter

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client import models as m
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

from cohort import folder, rows


def choose(encoded, y, centers, held):
    """Select by mean validation AUC across the four training hospitals."""
    avg, maximum, std = encoded.mean(1), encoded.max(1), encoded.std(1)
    variants = {
        "mean": avg,
        "mean_max": np.hstack([avg, maximum]),
        "variation": std,
        "mean_var": np.hstack([avg, std]),
        "max": maximum,
    }
    best = -1
    for name, features in variants.items():
        for alpha in (1, 100, 1000, 10000):
            aucs = []
            for val in range(5):
                if val == held:
                    continue
                mask = (centers != held) & (centers != val)
                scaler = StandardScaler().fit(features[mask])
                clf = LogisticRegression(
                    alpha=alpha, class_weight="balanced", max_iter=800
                ).fit(scaler.transform(features[mask]), y[mask])
                scores = clf.decision_function(
                    scaler.transform(features[centers == val])
                )
                aucs.append(roc_auc_score(y[centers == val], scores))
            if np.mean(aucs) > best:
                best = np.mean(aucs)
                selection = (name, features, alpha)
    return selection


def evaluate(baseline=False, high=False):
    cases = [r["patient"] for r in rows]
    assert len(set(cases)) == len(cases) == 500
    centers = np.array([int(r["center"]) for r in rows])
    labels = np.array([r["stage"] for r in rows])
    assert set(labels) == {"negative", "itc", "micro", "macro"}
    y = (labels != "negative").astype(int)
    assert y.sum() == 182
    source = folder.parent / "hires" if high else folder
    encoded = np.stack([np.load(source / (s + ".npy")) for s in cases]).astype(
        "float64"
    )
    assert encoded.shape == (500, 24 if high else 6, 768) and np.isfinite(encoded).all()

    scores = np.full(len(rows), np.nan)
    client = QdrantClient(url="http://127.0.0.1:6358")
    # One score is a dot product with the weights plus the intercept.

    timings = []
    folds = []
    for hospital in range(5):
        train = centers != hospital
        test = np.flatnonzero(~train)
        assert len(test) == 100 and np.isnan(scores[test]).all()
        if baseline:
            pooling, features, alpha = (
                "mean_max",
                np.hstack([encoded.mean(1), encoded.max(1)]),
                1,
            )
        else:
            pooling, features, alpha = choose(encoded, y, centers, hospital)
        name = ("cam17_hires_v1_" if high else "cam17_slide_features_loco_v2_") + str(
            features.shape[1]
        )
        if not client.collection_exists(name):
            client.create_collection(
                name,
                vectors_config=m.VectorParams(
                    size=features.shape[1], distance=m.Distance.DOT
                ),
            )
        scaler = StandardScaler().fit(features[train])
        x = scaler.transform(features)
        model = LogisticRegression(
            alpha=alpha, class_weight="balanced", max_iter=2000
        ).fit(x[train], y[train])
        client.upload_collection(
            name,
            vectors=x[test].astype("float32"),
            ids=test.tolist(),
            payload=({"center": hospital} for _ in test),
            wait=True,
        )
        query = model.coef_[0].tolist()
        condition = m.Filter(
            must=[m.FieldCondition(key="center", match=m.MatchValue(value=hospital))]
        )

        def ranked():
            t = perf_counter()
            points = client.query_points(
                name,
                query=query,
                query_filter=condition,
                limit=100,
                search_params=m.SearchParams(exact=True),
                with_payload=False,
            ).points
            return points, (perf_counter() - t) * 1000

        points, _ = ranked()
        for _ in range(20):
            points, dt = ranked()
            timings.append(round(dt, 3))
        assert set(p.id for p in points) == set(test)
        for p in points:
            scores[p.id] = p.score + model.intercept_[0]
        check = model.decision_function(x[test])
        assert (
            np.allclose(check, scores[test], atol=1e-4)
            and ((check >= 0) == (scores[test] >= 0)).all()
        )
        folds.append(
            dict(
                center=hospital,
                pooling=pooling,
                alpha=alpha,
                auc=round(roc_auc_score(y[test], scores[test]), 4),
                positive=int(y[test].sum()),
                correct=int(((scores[test] >= 0) == y[test]).sum()),
            )
        )
    assert np.isfinite(scores).all()
    flagged = scores >= 0
    stats = {
        label: dict(
            n=int((labels == label).sum()), flagged=int(flagged[labels == label].sum())
        )
        for label in sorted(set(labels.tolist()))
    }
    tp = int(flagged[y == 1].sum())
    tn = int((~flagged)[y == 0].sum())
    summary = dict(
        tp=tp,
        tn=tn,
        fn=182 - tp,
        fp=318 - tn,
        auc=round(roc_auc_score(y, scores), 4),
        averagePrecision=round(average_precision_score(y, scores), 4),
        byLabel=stats,
        folds=folds,
        p50=round(float(np.median(timings)), 2),
        p95=round(float(np.percentile(timings, 95)), 2),
    )
    print(summary, flush=True)
    out = Path("hunt/fields") / ("baseline.json" if baseline else "detection.json")
    if high:
        out = Path("hunt/fields/hires.json")
    records = [
        dict(
            slide=case,
            center=int(centers[i]),
            label=labels[i],
            score=round(float(scores[i]), 7),
            flagged=bool(flagged[i]),
        )
        for i, case in enumerate(cases)
    ]
    out.write_text(
        json.dumps(dict(**summary, records=records, ms=timings), separators=(",", ":"))
    )


if __name__ == "__main__":
    import sys

    if "--high" in sys.argv:
        evaluate(high=True)
    else:
        evaluate(True)
        evaluate()
