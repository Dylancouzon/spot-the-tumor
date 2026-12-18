"""A deterministic subset of the PatchCamelyon benchmark. Preserve published splits."""

import io
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import requests
from PIL import Image

from encoder import load

root = Path("raw/pcam")
root.mkdir(exist_ok=True)
rev = "e4bd149e7a868a9d811fdd9f9a9fb78c05c104ab"
repo = "1aurent/PatchCamelyon"
counts = {"train": 4096, "valid": 1024, "test": 2048}


def download(s):
    info = requests.get(
        "https://huggingface.co/api/datasets/" + repo + "/revision/" + rev
    )
    info.raise_for_status()
    name = next(
        f["rfilename"]
        for f in info.json()["siblings"]
        if "data/" + s + "-00000" in f["rfilename"]
    )
    dest = root / (s + ".parquet")
    if not dest.exists():
        with requests.get(
            "https://huggingface.co/datasets/" + repo + "/resolve/" + rev + "/" + name,
            stream=True,
            timeout=120,
        ) as r:
            r.raise_for_status()
            with dest.with_suffix(".tmp").open("wb") as file:
                for b in r.iter_content(2**20):
                    file.write(b)
        pq.ParquetFile(dest.with_suffix(".tmp"))
        dest.with_suffix(".tmp").replace(dest)
    file = pq.ParquetFile(dest)
    labels = file.read(columns=["label"])["label"].to_numpy()
    rng = np.random.default_rng(20261218)
    idx = np.sort(
        np.concatenate(
            [
                rng.choice(np.where(labels == v)[0], counts[s] // 2, replace=False)
                for v in (0, 1)
            ]
        )
    )
    images = []
    pos = 0
    for batch in file.iter_batches(batch_size=512):
        local = idx[(idx >= pos) & (idx < pos + len(batch))] - pos
        for i in local:
            b = batch.column("image")[int(i)].as_py()["bytes"]
            im = Image.open(io.BytesIO(b)).convert("RGB")
            assert im.size == (96, 96)
            images.append(np.asarray(im))
        pos += len(batch)
    assert len(images) == len(idx)
    np.savez(root / (s + ".npz"), images=images, y=labels[idx].astype("int32"), idx=idx)
    print(name, len(idx), flush=True)


def encode():
    model = load()
    if model.device.type == "mps":
        model.half()
    model[0].processor.image_processor.max_soft_tokens = 280
    start = time.time()
    for split in counts:
        images = np.load(root / (split + ".npz"))["images"]
        parts = []
        for i in range(0, len(images), 32):
            p = root / f"{split}-{i}.npy"
            if not p.exists():
                emb = model.encode(
                    [{"image": Image.fromarray(a)} for a in images[i : i + 32]],
                    batch_size=32,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )
                assert np.isfinite(emb).all()
                np.save(p, emb.astype("float32"))
            parts.append(np.load(p))
            if i % 256 == 0:
                print(split, i, round(time.time() - start, 2), flush=True)
        np.save(root / (split + ".npy"), np.concatenate(parts))


if __name__ == "__main__":
    if "download" in sys.argv:
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(download, counts))
    else:
        encode()
