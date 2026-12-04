"""Stage 2 — page transcriptions -> one TEI file per volume (out/tei/<vol>.xml).

Every OCR block becomes an element carrying its label, so nothing is lost before segmentation decides what it is:

  <pb n="179" facs="EA_4_1b.pdf#page=201" xml:id="EA_4_1b_p0201" type="edition" resp="#gemini-3.8-flash"/>
  <fw type="header">Mai 1529. 179</fw>
  <ab type="TEXT"><lb n="1"/>zu berathen, … <hi rend="bold">q.</hi> Es weiß …</ab>
  <ab type="NOTES">…</ab>

pb/@n is the printed page from the PDF bookmarks (config/structure), else the number in the running head.
pb/@type is the part of the volume (front, edition, beilagen, anhang, register, corrigenda, cover).
lb/@n counts the lines of the page from the top (the EA print has no line numbers; this is our own address).
Readings: several page databases may be given (--db); the first one with an `ok` row for a page wins, so a Gemini
run can be completed by qwen readings (pages blocked by RECITATION).

  python -m ea_print.tei [--volume EA_4_1b] [--db data/gemini38/pages.db --db data/pages.db]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from pathlib import Path

from lxml import etree

from . import config, norm
from .inventory import inserted, reading_order

TEI_NS = "http://www.tei-c.org/ns/1.0"
XML_NS = "http://www.w3.org/XML/1998/namespace"
E = lambda tag, **kw: etree.Element(f"{{{TEI_NS}}}{tag}", **kw)
SE = lambda parent, tag, **kw: etree.SubElement(parent, f"{{{TEI_NS}}}{tag}", **kw)

MARG = re.compile(r"\s*⟦m:([^⟧]*)⟧\s*")
INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|\^\{[^}]*\})")
PAGENO = re.compile(r"(?:^|\s)(\d{1,4})(?:\s|$)")


def add_inline(parent, text: str):
    """Append text after the parent's last child, with **bold**, *italic*, ^{sup} as hi elements."""
    last = parent[-1] if len(parent) else None
    for part in INLINE.split(text):
        if not part:
            continue
        if INLINE.fullmatch(part):
            if part.startswith("**"):
                el, val = SE(parent, "hi", rend="bold"), part[2:-2]
            elif part.startswith("*"):
                el, val = SE(parent, "hi", rend="italic"), part[1:-1]
            else:
                el, val = SE(parent, "hi", rend="sup"), part[2:-1]
            el.text = val
            last = el
        elif last is None:
            parent.text = (parent.text or "") + part
        else:
            last.tail = (last.tail or "") + part


def readings(dbs: list[Path], volume: str) -> dict[int, tuple[str, str, str]]:
    """page -> (status, text, model): the first database with an ok reading wins, else the first with any row."""
    out: dict[int, tuple[str, str, str]] = {}
    for db in dbs:
        if not db.exists():
            continue
        con = sqlite3.connect(db)
        for page, status, text, model in con.execute(
                "SELECT page, status, text, model FROM pages WHERE volume=?", (volume,)):
            if page not in out or (out[page][0] != "ok" and status == "ok"):
                out[page] = (status, text or "", model or "")
    return out


def header_number(blocks) -> str | None:
    for lab, ls in blocks:
        if lab == "HEADER":
            m = PAGENO.search(" ".join(ls))
            if m:
                return m.group(1)
    return None


def build_volume(vol: dict, dbs: list[Path]) -> tuple[etree._ElementTree, dict]:
    st = json.loads((config.STRUCTURE_DIR / f"{vol['volume']}.json").read_text())
    pm = {p["pdf"]: p for p in st["page_map"]}
    tei = E("TEI", nsmap={None: TEI_NS})
    hdr = SE(tei, "teiHeader")
    fd = SE(hdr, "fileDesc")
    SE(SE(fd, "titleStmt"), "title").text = (f"Amtliche Sammlung der ältern Eidgenössischen Abschiede, "
                                             f"Bd. {vol['band']} ({vol['period']}) — {vol['volume']}, maschinell gelesen")
    pub = SE(fd, "publicationStmt")
    SE(pub, "p").text = "Maschinelle Transkription, nicht die massgebliche Ausgabe. Daten CC0 1.0; die Vorlage ist gemeinfrei."
    SE(SE(fd, "sourceDesc"), "bibl").text = f"{vol['volume']}.pdf (ULB Düsseldorf)"
    SE(SE(hdr, "encodingDesc"), "p").text = (
        "Seiten-OCR mit einem Vision-Sprachmodell (pb/@resp), Bild 2× Lanczos. ab/@type = Blocklabel der OCR; "
        "lb/@n = Zeile der Seite von oben; pb/@n = gedruckte Seite; pb/@type = Teil des Bandes.")
    body = SE(SE(tei, "text"), "body")
    div = SE(body, "div", type="volume")
    rd = readings(dbs, vol["volume"])
    stats = {"pages": int(vol["pages"]), "read": 0, "missing": 0, "models": {}}
    extra = {r["page"]: f"{r['source']}_{int(r['leaf']):05d}" for r in inserted(vol["volume"])}   # leaf of another scan
    for page in reading_order(vol["volume"], int(vol["pages"])):
        status, text, model = rd.get(page, ("pending", "", ""))
        blocks = norm.blocks(text) if status == "ok" else []
        info = pm.get(page, {})
        src = extra[page] if page in extra else f"{vol['volume']}.pdf"
        pb = SE(div, "pb", facs=f"{src}#page={page + 1}")
        pb.set(f"{{{XML_NS}}}id", f"{vol['volume']}_p{page + 1:04d}")
        n = info.get("printed") or header_number(blocks)
        if n:
            pb.set("n", n)
        if info.get("kind"):
            pb.set("type", info["kind"])
        if info.get("section"):
            pb.set("subtype", info["section"][:120])
        if status != "ok":
            pb.set("ana", f"ocr-{status}")
            stats["missing"] += 1
            continue
        stats["read"] += 1
        stats["models"][model] = stats["models"].get(model, 0) + 1
        pb.set("resp", f"#{model}")
        ln = 0
        for lab, ls in blocks:
            if lab == "HEADER":
                SE(div, "fw", type="header").text = " ".join(ls)
                ln += len(ls)
                continue
            ab = SE(div, "ab", type=lab)
            for s in ls:
                ln += 1
                SE(ab, "lb", n=str(ln))
                for mm in MARG.finditer(s):
                    SE(ab, "note", place="margin").text = mm.group(1)
                add_inline(ab, MARG.sub(" ", s).strip() + "\n")
    return etree.ElementTree(tei), stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", help="one volume or a comma-separated list")
    ap.add_argument("--db", action="append", type=Path, help="page database(s), in order of precedence")
    a = ap.parse_args()
    dbs = a.db or [config.DB_PATH]
    out = config.OUT_DIR / "tei"
    out.mkdir(parents=True, exist_ok=True)
    want = set(a.volume.split(",")) if a.volume else None
    with config.VOLUMES_TSV.open() as fh:
        vols = [v for v in csv.DictReader(fh, delimiter="\t") if not want or v["volume"] in want]
    for v in vols:
        tree, stats = build_volume(v, dbs)
        if not stats["read"]:
            continue
        path = out / f"{v['volume']}.xml"
        tree.write(str(path), xml_declaration=True, encoding="utf-8", pretty_print=True)
        print(path, f"{stats['read']}/{stats['pages']} pages", stats["models"], flush=True)


if __name__ == "__main__":
    main()
