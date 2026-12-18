import os

import torch
from sentence_transformers import SentenceTransformer


def load():
    return SentenceTransformer(
        os.environ.get("BIOLENS_MODEL", "google/embeddinggemma-biomed"),
        revision="a25d1dc4e8aa30d1c18f0dec5562e8fdeb08ef56",
        model_kwargs={"dtype": torch.float32},
        config_kwargs={"audio_config": None},
    )
