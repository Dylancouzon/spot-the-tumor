"""Download one reduced-resolution image per slide, skipping full resolution tiles."""

import csv
import struct
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import tifffile
from PIL import Image

from acquire import Ranges, base

folder = Path("raw/cohort")
folder.mkdir(exist_ok=True)
rows = [
    r for r in csv.DictReader(open("raw/stages.csv")) if r["patient"].endswith(".tif")
]
assert len(rows) == 500
local = threading.local()


class Reader(Ranges):
    def __init__(self, url):
        if not hasattr(local, "session"):
            local.session = requests.Session()
        self.session = local.session
        self.url = url
        self.length = 2**48
        self.pos = 0
        self.cache = {}
        self.fetch(0, 1024)

    def fetch(self, start, n):
        r = self.session.get(
            self.url, headers={"Range": f"bytes={start}-{start + n - 1}"}, timeout=45
        )
        assert r.status_code == 206, r.status_code
        self.length = int(r.headers["Content-Range"].split("/")[-1])
        self.cache[start] = r.content
        return r.content

    def read(self, n=-1):
        if self.pos >= self.length:
            return b""
        n = min(n, self.length - self.pos)
        for start, b in self.cache.items():
            if start <= self.pos and self.pos + n <= start + len(b):
                self.pos += n
                return b[self.pos - n - start : self.pos - start]
        b = self.fetch(self.pos, max(n, 8192))
        self.pos += n
        return b[:n]


def download(row):
    name = row["patient"]
    dest = folder / (name + ".png")
    if dest.exists():
        return
    for attempt in range(3):
        try:
            f = Reader(base + "images/" + name)
            h = f.cache[0]
            assert h[:4] == b"II+\x00"
            offset = struct.unpack_from("<Q", h, 8)[0]
            for level in range(7):
                raw = f.fetch(offset, 8192 if level == 6 else 1024)
                num = struct.unpack_from("<Q", raw)[0]
                if level == 6:
                    break
                offset = struct.unpack_from("<Q", raw, 8 + num * 20)[0]
                assert offset
            f.cache[0] = h[:8] + struct.pack("<Q", offset) + h[16:]
            with tifffile.TiffFile(f) as t:
                p = t.pages[0]
                start = min(
                    a for a, b in zip(p.dataoffsets, p.databytecounts) if b and a
                )
                end = max(a + b for a, b in zip(p.dataoffsets, p.databytecounts))
                assert 0 < end - start < 20_000_000
                f.fetch(start, end - start)
                im = Image.fromarray(p.asarray(maxworkers=1))
                im.save(dest, compress_level=1)
                return im.size
        except Exception as e:
            if not attempt:
                print(name, repr(e), flush=True)
            time.sleep(1 + attempt)
    print("FAIL", name, flush=True)


if __name__ == "__main__":
    from random import Random

    Random(42).shuffle(rows)
    with ThreadPoolExecutor(12) as pool:
        for i, x in enumerate(
            pool.map(download, rows[: int(sys.argv[1]) if len(sys.argv) > 1 else None])
        ):
            if i % 10 == 0:
                print(i, x, flush=True)
