import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import tifffile
from PIL import Image

base = "https://camelyon-dataset.s3.us-west-2.amazonaws.com/CAMELYON17/"
from patients import cases


class Ranges(io.RawIOBase):
    def __init__(self, url):
        self.session = requests.Session()
        self.url = url
        self.length = int(self.session.head(url).headers["Content-Length"])
        self.pos = 0
        self.cache = {}

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, n, whence=0):
        self.pos = [0, self.pos, self.length][whence] + n
        return self.pos

    def read(self, n=-1):
        if n < 0:
            n = self.length - self.pos
        if not n or self.pos >= self.length:
            return b""
        for start, b in self.cache.items():
            if start <= self.pos and start + len(b) >= self.pos + n:
                self.pos += n
                return b[self.pos - start - n : self.pos - start]
        end = min(self.length, self.pos + max(n, 65536))
        r = self.session.get(
            self.url, headers={"Range": f"bytes={self.pos}-{end - 1}"}, timeout=90
        )
        assert r.status_code == 206
        self.cache[self.pos] = r.content
        self.pos += min(n, len(r.content))
        return r.content[:n]

    def readinto(self, b):
        x = self.read(len(b))
        b[: len(x)] = x
        return len(x)


def acquire(case):
    name = "patient_" + case.replace("_", "_node_")
    dest = Path("raw") / case
    if case != "000_0":
        xml = requests.get(base + "annotations/" + name + ".xml")
        xml.raise_for_status()
        dest.with_suffix(".xml").write_bytes(xml.content)
    f = Ranges(base + "images/" + name + ".tif")
    with tifffile.TiffFile(f) as tif:
        page = tif.pages[4]
        print(case, tif.pages[0].shape, page.shape, flush=True)
        f.seek(page.dataoffsets[0])
        f.read(page.dataoffsets[-1] + page.databytecounts[-1] - page.dataoffsets[0])
        im = Image.fromarray(page.asarray())
        im.save(str(dest) + ".png")
        im.thumbnail((300, 300))
        im.save(str(dest) + "sm.png")


if __name__ == "__main__":
    Path("raw").mkdir(exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(acquire, sys.argv[1:] or cases))
