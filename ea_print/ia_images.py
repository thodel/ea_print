"""External page images from archive.org (BSB / Google scans of the EA), for the `ext` image variant.

The BSB scans are 1650–2500 px wide (JP2, fetched straight from the item's zip) against 1000 px in the ULB PDFs. archive.org serves every leaf through IIIF.
Leaf numbers differ from our PDF page index by a per-volume offset, found by `align` (image correlation of
downscaled pages) and stored in config/ia_items.tsv.

  python -m ea_print.ia_images align EA_4_1c 11365668bsb
  python -m ea_print.ia_images fetch --sample config/p1_sample.tsv
"""
from __future__ import annotations

import argparse
import csv
import io
import time
from pathlib import Path

import httpx
from PIL import Image

from . import config

ITEMS_TSV = config.CONFIG_DIR / "ia_items.tsv"
UA = {"User-Agent": "ea_print research client (University of Bern, Digital Humanities)"}


def leaf_url(item: str, leaf: int, width: str = "max") -> str:
    """The leaf's JP2 straight out of the item's zip (IIIF renders on the fly and hangs on some leaves)."""
    return f"https://archive.org/download/{item}/{item}_jp2.zip/{item}_jp2%2F{item}_{leaf:04d}.jp2"


def get(c: httpx.Client, url: str) -> bytes:
    for i in range(4):
        r = c.get(url)
        if r.status_code == 200:
            return r.content
        time.sleep(5 * (i + 1))
    r.raise_for_status()
    return b""


def items() -> dict[str, dict]:
    if not ITEMS_TSV.exists():
        return {}
    with ITEMS_TSV.open() as fh:
        return {r["volume"]: r for r in csv.DictReader(fh, delimiter="\t")}


MAP_DIR = config.CONFIG_DIR / "ia_map"


def cmd_align(volume: str, item: str):
    """Page -> leaf through the printed page numbers: ours from the PDF bookmarks, archive.org's from its
    `<item>_page_numbers.json` (hOCR page-number detection). The offset changes where one scan lacks covers or
    blank leaves (EA_4_1c: +2 in Teil 1, -9 in Teil 2), so it is stored per page; pages without a number take the
    offset of the nearest numbered page. (Image correlation of thumbnails did not work: Fraktur pages look alike.)"""
    import collections
    import json
    c = httpx.Client(timeout=120, follow_redirects=True, headers=UA)
    pn = json.loads(get(c, f"https://archive.org/download/{item}/{item}_page_numbers.json"))["pages"]
    leaves = collections.defaultdict(list)
    for x in pn:
        if x.get("pageNumber"):
            leaves[x["pageNumber"]].append(x["leafNum"])
    st = json.loads((config.STRUCTURE_DIR / f"{volume}.json").read_text())["page_map"]
    known = {}
    for p in st:
        cand = leaves.get(p["printed"] or "", [])
        if len(cand) == 1:
            known[p["pdf"]] = cand[0] - p["pdf"]
    if not known:
        raise SystemExit(f"{volume}: no printed page numbers in common with {item}")
    keys = sorted(known)
    out = {}
    for p in st:
        i = p["pdf"]
        near = min(keys, key=lambda k: abs(k - i))
        out[i] = i + known.get(i, known[near])
    MAP_DIR.mkdir(parents=True, exist_ok=True)
    (MAP_DIR / f"{volume}.json").write_text(json.dumps({"volume": volume, "item": item, "leaf": out}))
    offs = collections.Counter(known.values())
    rows = items()
    rows[volume] = {"volume": volume, "item": item, "offset": "map",
                    "votes": f"{len(known)}/{len(st)} pages by number; offsets {dict(offs.most_common(3))}"}
    with ITEMS_TSV.open("w") as fh:
        w = csv.DictWriter(fh, ["volume", "item", "offset", "votes"], delimiter="\t")
        w.writeheader()
        w.writerows(rows.values())
    print(volume, item, rows[volume]["votes"])


def leaf_of(volume: str, page: int) -> int:
    import json
    return json.loads((MAP_DIR / f"{volume}.json").read_text())["leaf"][str(page)]


def cmd_fetch(sample: Path):
    its = items()
    c = httpx.Client(timeout=180, follow_redirects=True, headers=UA)
    with sample.open() as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            it = its.get(r["volume"])
            if not it:
                continue
            p = int(r["page"])
            out = config.IMAGE_DIR / r["volume"] / f"{p:04d}.png"
            if out.exists():
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            Image.open(io.BytesIO(get(c, leaf_url(it["item"], leaf_of(r["volume"], p))))).convert("L").save(out)
            print("fetched", out, flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("align")
    a1.add_argument("volume")
    a1.add_argument("item")
    f = sub.add_parser("fetch")
    f.add_argument("--sample", type=Path, default=config.CONFIG_DIR / "p1_sample.tsv")
    a = ap.parse_args()
    if a.cmd == "align":
        cmd_align(a.volume, a.item)
    else:
        cmd_fetch(a.sample)


if __name__ == "__main__":
    main()
