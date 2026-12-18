import json
from pathlib import Path

import numpy as np
from PIL import Image

from encoder import load
from patients import size

model = load()
model[0].processor.image_processor.max_soft_tokens = 140
outputs = []


def capture(kwargs, out):
    ids = kwargs["input_ids"].cpu()
    # Each input has one square image. Extract only its projected visual states.
    mask = ids == base.config.image_token_id
    assert mask.sum(dim=1).unique().numel() == 1
    v = out.last_hidden_state.detach().cpu()[mask].reshape(len(ids), -1, 768)
    assert v.shape[1] == 121, v.shape
    outputs.append(v.detach().cpu().numpy())


print(type(model[0].auto_model), flush=True)
base = model[0].auto_model
forward = base.forward


def wrapped(*args, **kw):
    out = forward(*args, **kw)
    capture(kw, out)
    return out


base.forward = wrapped
for case in ["092_1", "044_4", "099_4", "012_0", "096_0"]:
    path = Path(f"raw/{case}-dense.npy")
    if path.exists():
        continue
    image = Image.open("raw/" + case + ".png")
    tiles = json.loads(Path("raw/" + case + ".json").read_text())["tiles"]
    if case == "092_1":
        tiles = [t for t in tiles if t[2] >= 0.5]
    inputs = [{"image": image.crop((x, y, x + size, y + size))} for x, y, _ in tiles]
    outputs.clear()
    for n in range(0, len(inputs), 12):
        model.encode(inputs[n : n + 12], batch_size=12, show_progress_bar=False)
        assert len(outputs) == n // 12 + 1
        if n % 60 == 0:
            print(case, n, len(inputs), flush=True)
    np.save(path, np.concatenate(outputs).astype("float16"))
