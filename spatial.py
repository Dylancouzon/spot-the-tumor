"""Index contextual image tokens. No target label is stored in Qdrant."""

import time
from pathlib import Path

import numpy as np
from qdrant_client import models as m

from grouped import db, read

collection = "scope_hunt_cam17_140_v1"
games = ["044_4", "099_4", "012_0", "096_0"]


def build():
    if not db.collection_exists(collection):
        db.create_collection(
            collection,
            vectors_config=m.VectorParams(size=768, distance=m.Distance.COSINE),
            optimizers_config=m.OptimizersConfigDiff(indexing_threshold=0),
        )
        db.create_payload_index(
            collection, "patient", m.PayloadSchemaType.KEYWORD, wait=True
        )
    for idx, case in enumerate(games):
        path = Path(f"raw/{case}-dense.npy")
        if not path.exists():
            raise FileNotFoundError("Run dense.py before indexing.")
        v = np.load(path).reshape(-1, 768).astype(np.float32)
        assert np.isfinite(v).all() and len(v) == len(read(case)["tiles"]) * 121
        print("upload", case, len(v), flush=True)
        db.upload_collection(
            collection,
            vectors=v,
            ids=range(idx * 100000, idx * 100000 + len(v)),
            payload=({"patient": case} for _ in v),
            batch_size=256,
            wait=True,
        )
        print("done", case, flush=True)
    db.update_collection(
        collection, optimizers_config=m.OptimizersConfigDiff(indexing_threshold=20000)
    )


def target():
    x = np.load("raw/092_1-dense.npy").astype(np.float32)
    return x.mean(axis=(0, 1)).tolist()


def locate(point):
    case = point.payload["patient"]
    tile, pos = divmod(point.id % 100000, 121)
    x, y, _ = read(case)["tiles"][tile]
    return dict(
        x=x + 192 * ((pos % 11) + 0.5) / 11,
        y=y + 192 * ((pos // 11) + 0.5) / 11,
        score=point.score,
    )


def search():
    q = target()
    start = time.perf_counter()
    groups = db.query_points_groups(
        collection,
        query=q,
        group_by="patient",
        limit=4,
        group_size=1,
        with_payload=True,
        search_params=m.SearchParams(exact=True),
    ).groups
    ms = (time.perf_counter() - start) * 1000
    return dict(ms=round(ms, 2), results={g.id: locate(g.hits[0]) for g in groups})


if __name__ == "__main__":
    build()
    print(search())
