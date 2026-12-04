"""Stage 0 — inventory from the PDF bookmarks.

The ULB Düsseldorf PDFs carry a full bookmark tree: level-2 parts (Titel, Vorwort, Abschiede, Beilagen, Anhang,
Register, Berichtigungen, Herrschaftsangelegenheiten …), deeper sections (number blocks "100 - 199", Herrschaften
such as "Landgrafschaft Thurgau.") and one bookmark per page with the printed page number ("Seite 179") or
"[Seite]" for unnumbered pages. This replaces the running-head page mapping that ssrq_print needed.

Writes config/volumes.tsv and config/structure/<vol>.json:
  {"volume", "pages", "parts": [{title, kind, first, last}], "page_map": [{pdf, printed, kind, section}]}
pdf = 0-based page index; kind = front | edition | beilagen | anhang | register | corrigenda | cover.

  python -m ea_print.inventory --src ~/Documents/EA
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

import pymupdf

from . import config

PAGE_RE = re.compile(r"^(?:Seite\s+(\S+)|\[Seite\])$")
RANGE_RE = re.compile(r"^\d+\s*-\s*\d+$")
KINDS = [
    (re.compile(r"^(Vorderdeckel|Rückdeckel)"), "cover"),
    (re.compile(r"^(Titel|Vorwort|Nachwort|Verzeichni|Uebersicht|Inhalt)"), "front"),
    (re.compile(r"^Beilagen"), "beilagen"),
    (re.compile(r"^(Erster |Zweiter )?Anhang"), "anhang"),
    (re.compile(r"^Register"), "register"),
    (re.compile(r"^(Berichtig|Druckfehler|Corrigenda)"), "corrigenda"),
]


def kind_of(title: str) -> str:
    for rx, k in KINDS:
        if rx.match(title.strip()):
            return k
    return "edition"   # Abschiede, Abschnitt, Allgemeiner Theil, Herrschafts-/Schirmortsangelegenheiten, Stände …


def sources(path: Path = config.SOURCES_TSV) -> list[dict]:
    with path.open() as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def structure(doc: pymupdf.Document, volume: str) -> dict:
    toc = doc.get_toc()
    n = doc.page_count
    # level-2 parts; split PDFs with two "Teile" (T.1 / T.2) repeat the level-1 head, which we ignore
    parts = []
    for i, (lvl, title, page) in enumerate(toc):
        if lvl != 2 or PAGE_RE.match(title):
            continue
        parts.append({"title": title.strip(), "kind": kind_of(title), "first": page - 1})
    for a, b in zip(parts, parts[1:] + [None]):
        a["last"] = (b["first"] - 1) if b else n - 1
    page_map = [{"pdf": p, "printed": None, "kind": None, "section": None} for p in range(n)]
    for part in parts:
        for p in range(part["first"], part["last"] + 1):
            page_map[p]["kind"] = part["kind"]
            page_map[p]["section"] = part["title"]
    # deeper sections (not page bookmarks, not number blocks) refine `section` from their page on
    secs = sorted(((page - 1, title.strip()) for lvl, title, page in toc
                   if lvl >= 3 and not PAGE_RE.match(title) and not RANGE_RE.match(title)), key=lambda x: x[0])
    for p, title in secs:
        for q in range(p, n):
            if q > p and any(s[0] == q for s in secs):
                break
            if page_map[q]["kind"] != page_map[p]["kind"]:
                break
            page_map[q]["section"] = title
    for lvl, title, page in toc:
        m = PAGE_RE.match(title)
        if m and 0 < page <= n and m.group(1):
            page_map[page - 1]["printed"] = m.group(1)
    return fix_printed(fill_printed(split_register({"volume": volume, "pages": n, "parts": parts, "page_map": page_map})))


def page_order(volume: str) -> tuple[list[list[int]], set[int]]:
    """config/page_order.tsv: leaves scanned in the wrong order (runs of PDF pages from 0, in reading order) and
    leaves scanned twice. Found from the page numbers in the running heads and from equal readings."""
    runs, double = [], set()
    f = config.CONFIG_DIR / "page_order.tsv"
    if f.exists():
        with f.open() as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                if r["volume"] == volume:
                    ps = [int(x) for x in r["pages"].split()]
                    if r["what"] == "order":
                        runs.append(ps)
                    elif r["what"] == "double":
                        double.update(ps)
    return runs, double


def inserted(volume: str) -> list[dict]:
    """config/page_insert.tsv: leaves missing in our scan, read from another one (BSB): after which PDF page they
    belong, their own page index (9000 + printed page), the printed page and the source."""
    f = config.CONFIG_DIR / "page_insert.tsv"
    if not f.exists():
        return []
    with f.open() as fh:
        return [{**r, "after": int(r["after"]), "page": int(r["page"])} for r in csv.DictReader(fh, delimiter="\t")
                if r["volume"] == volume]


def reading_order(volume: str, n: int) -> list[int]:
    """The PDF pages (from 0) of a volume in reading order, without double scans."""
    runs, double = page_order(volume)
    out = list(range(n))
    for run in runs:
        out[min(run):max(run) + 1] = run
    out = [p for p in out if p not in double]
    for r in reversed(inserted(volume)):
        out.insert(out.index(r["after"]) + 1, r["page"])
    return out


def fix_printed(st: dict) -> dict:
    """The printed numbers of those pages: the bookmarks count on as if the leaves were in order."""
    runs, double = page_order(st["volume"])
    pm = st["page_map"]
    for run in runs:
        nums = sorted((pm[p]["printed"] for p in run), key=int)
        for p, x in zip(run, nums):
            pm[p]["printed"] = x
    for p in double:
        pm[p]["printed"] = None
    with (config.CONFIG_DIR / "page_order.tsv").open() as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r["volume"] == st["volume"] and r["what"] == "printed":   # "first last shift" against the bookmarks
                a, b, d = (int(x) for x in r["pages"].split())
                for p in range(a, b + 1):
                    pm[p]["printed"] = str(int(pm[p]["printed"]) + d)
    for r in inserted(st["volume"]):
        if not any(p["pdf"] == r["page"] for p in pm):
            near = pm[r["after"]]
            pm.append({"pdf": r["page"], "printed": r["printed"], "kind": near["kind"], "section": near["section"]})
    return st


def fill_printed(st: dict, back: int = 5) -> dict:
    """Page bookmarks missing here and there (Bd. 8 S. 309–311, 681–683): a gap between two numbered pages whose
    numbers differ by exactly the number of PDF pages between them is filled; at the start of a part, up to `back`
    pages before its first numbered page are counted back. Never across parts or into covers and front matter."""
    pm = st["page_map"]
    num = [(i, int(p["printed"])) for i, p in enumerate(pm) if (p["printed"] or "").isdigit()]
    ok = lambda i, j: all(pm[k]["kind"] == pm[i]["kind"] and pm[k]["kind"] not in ("cover", "front")  # noqa: E731
                          for k in range(i, j + 1))
    for (i, x), (j, y) in zip(num, num[1:]):
        if j - i > 1 and y - x == j - i and ok(i, j):
            for k in range(i + 1, j):
                if not pm[k]["printed"]:
                    pm[k]["printed"] = str(x + k - i)
    firsts = {}
    for i, x in num:
        firsts.setdefault(pm[i]["kind"], (i, x))
    for kind, (i, x) in firsts.items():
        k = i - 1
        while k >= 0 and i - k <= back and x - (i - k) >= 1 and not pm[k]["printed"] and ok(k, i):
            pm[k]["printed"] = str(x - (i - k))
            k -= 1
    return st


def split_register(st: dict) -> dict:
    """A part "Anhang und Register" (Bd. 4/1a) holds the register too: its register sections become register pages,
    and the part is split where the first of them starts."""
    reg = re.compile(r"^Register|-Register")
    parts = []
    for part in st["parts"]:
        first = next((p for p in range(part["first"], part["last"] + 1)
                      if part["kind"] == "anhang" and reg.search(st["page_map"][p]["section"] or "")), None)
        if first is None:
            parts.append(part)
            continue
        if first > part["first"]:
            parts.append({**part, "last": first - 1})
        parts.append({"title": st["page_map"][first]["section"], "kind": "register", "first": first, "last": part["last"]})
        for p in range(first, part["last"] + 1):
            st["page_map"][p]["kind"] = "register"
    st["parts"] = parts
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=Path("~/Documents/EA").expanduser(),
                    help="folder with the original ULB file names")
    ap.add_argument("--link", type=Path, help="also hard-link the PDFs as <id>.pdf into this folder")
    a = ap.parse_args()
    config.STRUCTURE_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for s in sources():
        f = a.src / s["file"]
        doc = pymupdf.open(f)
        st = structure(doc, s["volume"])
        (config.STRUCTURE_DIR / f"{s['volume']}.json").write_text(json.dumps(st, ensure_ascii=False, indent=0))
        img = doc[min(40, doc.page_count - 1)].get_images()
        width = doc.extract_image(img[0][0])["width"] if img else 0
        counts = {}
        for pm in st["page_map"]:
            counts[pm["kind"]] = counts.get(pm["kind"], 0) + 1
        rows.append({"volume": s["volume"], "band": s["band"], "period": s["period"], "pages": doc.page_count,
                     "edition": counts.get("edition", 0), "beilagen": counts.get("beilagen", 0) + counts.get("anhang", 0),
                     "register": counts.get("register", 0),
                     "printed_known": sum(1 for pm in st["page_map"] if pm["printed"]), "img_width": width,
                     "has_text": int(any(doc[p].get_text().strip() for p in range(30, min(40, doc.page_count))))})
        if a.link:
            a.link.mkdir(parents=True, exist_ok=True)
            dst = a.link / f"{s['volume']}.pdf"
            if not dst.exists():
                dst.hardlink_to(f)
        print(*rows[-1].values(), sep="\t", flush=True)
    with config.VOLUMES_TSV.open("w") as fh:
        w = csv.DictWriter(fh, rows[0].keys(), delimiter="\t")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
