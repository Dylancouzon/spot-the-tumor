"""Sample spatially distributed fields directly from TIFF level four without reading annotations."""

import struct
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import tifffile
from PIL import Image

from cohort import Reader, base, folder, rows

dest = folder.parent / "hires"
dest.mkdir(exist_ok=True)
N = 24


def sample(name):
    out = dest / (name + ".npz")
    if out.exists():
        return
    # Locate tissue on the thumbnail, then sample the original high resolution fields.
    f = Reader(base + "images/" + name)
    h = f.cache[0]
    offset = struct.unpack_from("<Q", h, 8)[0]
    for level in range(5):
        raw = f.fetch(offset, 65536 if level == 4 else 1024)
        num = struct.unpack_from("<Q", raw)[0]
        if level == 4:
            break
        offset = struct.unpack_from("<Q", raw, 8 + num * 20)[0]
        assert offset
    f.cache[0] = h[:8] + struct.pack("<Q", offset) + h[16:]
    with tifffile.TiffFile(f) as t:
        p = t.pages[0]
        H, W = p.shape[:2]
        start = min(a for a, b in zip(p.dataoffsets, p.databytecounts) if a and b)
        end = max(a + b for a, b in zip(p.dataoffsets, p.databytecounts))
        assert 0 < end - start < 65_000_000
        f.fetch(start, end - start)
        # Decode individual TIFF tiles on demand to cap memory.
        tw, th = p.tilewidth, p.tilelength
        stride = (W + tw - 1) // tw
        thumb = Image.open(folder / (name + ".png"))
        a = np.array(thumb, dtype=np.int16)
        mask = (a[:, :, 2] - a[:, :, 1] > 12) & (a[:, :, 0] > 50)
        del a
        side = 384
        yy, xx = np.mgrid[: H // side, : W // side]
        density = np.array(
            Image.fromarray(mask.astype("uint8") * 255)
            .crop((0, 0, xx.shape[1] * 96, xx.shape[0] * 96))
            .resize(xx.shape[::-1], Image.Resampling.BOX)
        )
        inds = np.flatnonzero(density >= 64)
        if len(inds) < N:
            inds = np.sort(np.argsort(-density.astype(float).ravel())[:N])
        # Farthest-point sampling over tissue, with a preference for dense fields.
        coords = np.array([yy.ravel()[inds], xx.ravel()[inds]]).T
        weight = density.ravel()[inds].astype(float) / 255 + 0.05
        d = np.full(len(inds), float("inf"))
        picks = []
        j = weight.argmax()
        for _ in range(N):
            picks.append(coords[j] * side)
            d = np.minimum(d, ((coords - coords[j]) ** 2).sum(1))
            j = (d * weight).argmax()
        decoder, tables = p.decode, p.jpegtables
        tiles = np.empty((N, side, side, 3), dtype="uint8")
        for k, (y, x) in enumerate(picks):
            for ty in range(y // th, (y + side - 1) // th + 1):
                for tx in range(x // tw, (x + side - 1) // tw + 1):
                    i = ty * stride + tx
                    f.seek(p.dataoffsets[i])
                    block = (
                        decoder(
                            f.cache[start][
                                p.dataoffsets[i] - start : p.dataoffsets[i]
                                - start
                                + p.databytecounts[i]
                            ],
                            i,
                            jpegtables=tables,
                        )[0]
                        if p.databytecounts[i]
                        else None
                    )
                    u, v = ty * th, tx * tw
                    top, left = max(y, u), max(x, v)
                    bottom, right = min(y + side, u + th), min(x + side, v + tw)
                    tiles[k, top - y : bottom - y, left - x : right - x] = (
                        245
                        if block is None
                        else block[0, top - u : bottom - u, left - v : right - v, :3]
                    )
        tiles[tiles.max(3) < 10] = 245
        np.savez(
            out.with_suffix(".tmp.npz"),
            tiles=tiles,
            coords=picks,
            shape=(H, W),
            density=density,
            selected=len(inds),
        )
        out.with_suffix(".tmp.npz").replace(out)


def run(row):
    for i in range(3):
        try:
            sample(row["patient"])
            return
        except Exception as e:
            print(row["patient"], repr(e), flush=True)
            time.sleep(2)
    raise RuntimeError(row["patient"])


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as pool:
        for n, _ in enumerate(pool.map(run, rows)):
            if n % 10 == 0:
                print(n, flush=True)
