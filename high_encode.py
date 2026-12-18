from time import sleep, time

import numpy as np
from PIL import Image

from encoder import load
from hires import N, dest, rows


def run():
    model = load()
    if model.device.type == "mps":
        model.half()
    model[0].processor.image_processor.max_soft_tokens = 140
    start = time()
    print(model.device, model.dtype, flush=True)
    while True:
        pending = [
            r["patient"] for r in rows if not (dest / (r["patient"] + ".npy")).exists()
        ]
        if not pending:
            break
        s = next((s for s in pending if (dest / (s + ".npz")).exists()), None)
        if not s:
            sleep(2)
            continue
        inputs = [
            {"image": Image.fromarray(a)} for a in np.load(dest / (s + ".npz"))["tiles"]
        ]
        v = model.encode(
            inputs, batch_size=N, normalize_embeddings=True, show_progress_bar=False
        ).astype("float32")
        assert (
            v.shape == (N, 768)
            and np.isfinite(v).all()
            and np.allclose(np.linalg.norm(v, axis=1), 1, atol=0.005)
        )
        np.save(dest / (s + ".npy"), v)
        if len(pending) % 10 == 0 or len(pending) > 497:
            print(501 - len(pending), round(time() - start, 2), flush=True)


if __name__ == "__main__":
    run()
