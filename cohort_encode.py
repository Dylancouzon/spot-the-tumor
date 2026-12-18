"""Encode six tissue views per slide. No labels or annotation coordinates used."""

from time import sleep, time

import numpy as np
from PIL import Image

from cohort import folder, rows
from encoder import load


def views(path):
    im = Image.open(path).convert("RGB")
    if im.height > im.width:
        im = im.transpose(Image.Transpose.ROTATE_90)
    a = np.asarray(im).copy()
    a[a.max(2) < 10] = 245
    im = Image.fromarray(a)
    small = np.asarray(im.resize((300, 200)), dtype=np.int16)
    mask = (small[:, :, 2] - small[:, :, 1] > 12) & (small[:, :, 0] > 50)
    y, x = np.where(mask)
    if len(x) > 50:
        x0, x1 = np.percentile(x, [0.5, 99.5])
        y0, y1 = np.percentile(y, [0.5, 99.5])
        im = im.crop(
            (
                int(x0 * im.width / 300),
                int(y0 * im.height / 200),
                int((x1 + 1) * im.width / 300),
                int((y1 + 1) * im.height / 200),
            )
        )
    w, h = im.size
    for j in range(2):
        for i in range(3):
            crop = im.crop((w * i // 3, h * j // 2, w * (i + 1) // 3, h * (j + 1) // 2))
            yield {"image": crop.resize((384, 384), Image.Resampling.LANCZOS)}


if __name__ == "__main__":
    model = load()
    model[0].processor.image_processor.max_soft_tokens = 140
    print(model.device, flush=True)
    start = time()
    for iteration in range(500):
        pending = [
            r["patient"]
            for r in rows
            if not (folder / (r["patient"] + ".npy")).exists()
        ]
        if not pending:
            break
        batch = [s for s in pending if (folder / (s + ".png")).exists()][:3]
        if not batch:
            sleep(2)
            continue
        inputs = [v for s in batch for v in views(folder / (s + ".png"))]
        v = model.encode(
            inputs, batch_size=18, normalize_embeddings=True, show_progress_bar=False
        ).reshape(len(batch), 6, 768)
        assert np.isfinite(v).all()
        for s, vec in zip(batch, v):
            np.save(folder / (s + ".npy"), vec)
        print(500 - len(pending) + len(batch), round(time() - start, 1), flush=True)
