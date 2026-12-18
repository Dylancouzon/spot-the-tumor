"""Connection and local slide metadata for the four-round game."""

import json
import os
from pathlib import Path

from qdrant_client import QdrantClient

db = QdrantClient(
    url=os.getenv("QDRANT_URL", "http://127.0.0.1:6358"),
    api_key=os.getenv("QDRANT_API_KEY"),
)


def read(case):
    return json.loads(Path("raw/" + case + ".json").read_text())
