"""Website builder for ea_print_pages (stage 8). For now: the start page with the volumes and their parts.

  python -m ea_print.site --out ~/Repos/ea_print_pages
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

from . import config

HEAD = """<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bände · Eidgenössische Abschiede</title>
<link rel="stylesheet" href="assets/vs-base.css"><link rel="stylesheet" href="assets/style.css"></head>
<body data-up="">
<header class="top"><div class="wrap row">
<a class="brand" href="index.html">Eidgenössische Abschiede <span class="accent">neu gelesen</span></a>
<span class="tagline">Amtliche Sammlung der ältern Eidgenössischen Abschiede 1245–1798</span>
<span class="badge-alpha">im Aufbau</span></div>
<div class="band"><nav class="wrap"><a href="index.html">Bände</a>
<a href="https://thodel.github.io/ssrq_print_pages/">SSRQ Druckbände ↗</a>
<a href="https://thodel.github.io/vernetzte-schweiz/">Vernetzte Schweiz ↗</a></nav></div></header>
<main class="wrap">"""

FOOT = """</main><footer class="foot"><div class="wrap"><p><b>Diese Website</b> (Code, Gestaltung, Struktur) steht unter der
<a href="LICENSE">MIT-Lizenz</a>. Die <b>Eidgenössischen Abschiede</b> (gedruckt 1839–1886) sind gemeinfrei; die hier
erzeugten Daten (Transkriptionen, Register, Verknüpfungen) stehen unter
<a href="https://creativecommons.org/publicdomain/zero/1.0/deed.de">CC0 1.0</a>. Maschinell gelesen, nicht die
massgebliche Ausgabe. Vorlagen: Digitalisate der ULB Düsseldorf und der Bayerischen Staatsbibliothek.
Gestaltung nach <a href="https://thodel.github.io/vernetzte-schweiz/">Vernetzte Schweiz</a>.</p></div></footer></body></html>"""

KIND_DE = {"edition": "Abschiede", "beilagen": "Beilagen/Anhang", "register": "Register"}


def num(n: int) -> str:
    return f"{n:,}".replace(",", "\u202f")


def build(out: Path):
    with config.VOLUMES_TSV.open() as fh:
        vols = list(csv.DictReader(fh, delimiter="\t"))
    total = sum(int(v["pages"]) for v in vols)
    items = []
    for v in vols:
        st = json.loads((config.STRUCTURE_DIR / f"{v['volume']}.json").read_text())
        parts = [p["title"].rstrip(".") for p in st["parts"] if p["kind"] in ("edition", "beilagen", "anhang", "register")]
        items.append(f'<li data-kind="druck"><b>Bd. {html.escape(v["band"])}</b> · {html.escape(v["period"].replace("-", "–"))} '
                     f'<span class="vol">{v["volume"]}</span> <span class="pill">{num(int(v["pages"]))} S.</span>'
                     f'<br><small>{html.escape(" · ".join(dict.fromkeys(parts)))}</small></li>')
    body = (f'<section class="hero"><p class="kicker">Amtliche Sammlung der ältern Eidgenössischen Abschiede</p>'
            f'<h1>Die Eidgenössischen Abschiede, neu gelesen und vernetzt</h1>'
            f'<p class="lead">{len(vols)} Bände und Teilbände mit {num(total)} Seiten Fraktur werden mit einem Vision-Sprachmodell '
            f'neu gelesen, in Abschiede zerlegt (Nummer, Ort, Datum, Archive, Gesandte — und der Text der Verhandlungen), '
            f'über ein gemeinsames Register erschlossen und mit den '
            f'<a href="https://thodel.github.io/ssrq_print_pages/">SSRQ-Druckbänden</a>, dem HLS und Wikidata verknüpft.</p>'
            f'<p><b>Stand:</b> Vorbereitung — Inventar und Lesetest. Noch keine Texte.</p></section>'
            f'<section><h2>Bände</h2><ul class="vols">{"".join(items)}</ul></section>')
    (out / "index.html").write_text(HEAD + body + FOOT)
    print("wrote", out / "index.html")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("~/Repos/ea_print_pages").expanduser())
    build(ap.parse_args().out)


if __name__ == "__main__":
    main()
