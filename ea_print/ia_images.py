"""External page images from archive.org (BSB / Google scans of the EA), for the `ext` image variant.

The BSB scans are 1800–2500 px wide against 1000 px in the ULB PDFs. archive.org serves every leaf through IIIF.
Leaf numbers differ from our PDF page index by a per-volume offset, found by `align` (image correlation of
downscaled pages) and stored in config/ia_items.tsv.

  python -m ea_print.ia_images align EA_4_1c 11365668bsb --pages 115,325,836
  python -m ea_print.ia_images fetch --sample config/p1_sample.tsv
"""
from __future__ import annotations

import argparse
import csv
import io
import time
from pathlib import Path

import httpx
from PIL import Image, ImageOps

from . import config
from .ocr import page_image

ITEMS_TSV = config.CONFIG_DIR / "ia_items.tsv"
UA = {"User-Agent": "ea_print research client (University of Bern, Digital Humanities)"}


def leaf_url(item: str, leaf: int, width: str = "max") -> str:
    path = f"{item}%2f{item}_jp2.zip%2f{item}_jp2%2f{item}_{leaf:04d}.jp2"
    size = "max" if width == "max" else f"{width},"
    return f"https://iiif.archive.org/image/iiif/3/{path}/full/{size}/0/default.jpg"


def get(c: httpx.Client, url: str) -> bytes:
    for i in range(4):
        r = c.get(url)
        if r.status_code == 200:
            return r.content
        time.sleep(5 * (i + 1))
    r.raise_for_status()
    return b""


def _thumb(b: bytes) -> Image.Image:
    im = ImageOps.autocontrast(Image.open(io.BytesIO(b)).convert("L"))
    return im.resize((60, 84))


def _diff(a: Image.Image, b: Image.Image) -> float:
    return sum(abs(x - y) for x, y in zip(a.getdata(), b.getdata())) / (60 * 84)


def items() -> dict[str, dict]:
    if not ITEMS_TSV.exists():
        return {}
    with ITEMS_TSV.open() as fh:
        return {r["volume"]: r for r in csv.DictReader(fh, delimiter="\t")}


def cmd_align(volume: str, item: str, pages: list[int], span: int = 12):
    c = httpx.Client(timeout=120, follow_redirects=True, headers=UA)
    votes = {}
    for p in pages:
        ours = _thumb(page_image(volume, p, "native")[0])
        scores = []
        for off in range(-span, span + 1):
            leaf = p + off
            if leaf < 0:
                continue
            try:
                scores.append((_diff(ours, _thumb(get(c, leaf_url(item, leaf, "200")))), off))
            except httpx.HTTPError:
                continue
        scores.sort()
        print(volume, p, "best offsets", scores[:3], flush=True)
        votes[scores[0][1]] = votes.get(scores[0][1], 0) + 1
    off = max(votes, key=votes.get)
    rows = items()
    rows[volume] = {"volume": volume, "item": item, "offset": str(off), "votes": f"{votes[off]}/{len(pages)}"}
    with ITEMS_TSV.open("w") as fh:
        w = csv.DictWriter(fh, ["volume", "item", "offset", "votes"], delimiter="\t")
        w.writeheader()
        w.writerows(rows.values())
    print(f"{volume} = {item}, leaf = page {off:+d} ({votes[off]}/{len(pages)} pages agree)")


def cmd_fetch(sample: Path):
    its = items()
    c = httpx.Client(timeout=180, follow_redirects=True, headers=UA)
    with sample.open() as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            it = its.get(r["volume"])
            if not it:
                continue
            p = int(r["page"])
            out = config.IMAGE_DIR / r["volume"] / f"{p:04d}.jpg"
            if out.exists():
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(get(c, leaf_url(it["item"], p + int(it["offset"]))))
            print("fetched", out, flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("align")
    a1.add_argument("volume")
    a1.add_argument("item")
    a1.add_argument("--pages", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--sample", type=Path, default=config.CONFIG_DIR / "p1_sample.tsv")
    a = ap.parse_args()
    if a.cmd == "align":
        cmd_align(a.volume, a.item, [int(x) for x in a.pages.split(",")])
    else:
        cmd_fetch(a.sample)


if __name__ == "__main__":
    main()
