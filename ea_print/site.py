"""Stage 8 — static website (GitHub Pages), built like ssrq_print.site: same frame (Vernetzte-Schweiz design, white
top bar, red navigation band), same assets (ea_print/site_assets = ssrq_print/site_assets), same sections.

Built so far (the rest is ported from ssrq_print.site stage by stage, as the data arrives):
  index.html            hero with search and key figures, volumes as cards by Band
  v/<VOL>/index.html    volume: parts from the PDF bookmarks; pieces once segmented
  rechte.html, LICENSE
  placeholder pages for Suche, Stückverzeichnis, Register, Karte, Orte, Verflechtung, Verweise, Auswertung,
  Einleitungen, so the navigation is the same as on ssrq_print_pages from the start

  python -m ea_print.site [--out ~/Repos/ea_print_pages]   (builds in a temporary directory, then rsyncs)
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from . import config

BUILD = time.strftime("%Y%m%d%H%M")  # cache-busting stamp on CSS/JS (GitHub Pages: max-age=600)
SSRQ = "https://thodel.github.io/ssrq_print_pages"


def e(s) -> str:
    return html.escape(str(s or ""), quote=True)


def num(n: int) -> str:
    return f"{n:,}".replace(",", "'")


MIT = """MIT License

Copyright (c) 2026 Tobias Hodel

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

This licence covers the website itself — its code, layout and structure. The contents shown on it are subject to
different rights; see rechte.html.
"""
RIGHTS = """<h1>Rechte und Lizenzen</h1>
<p class="lead">Die Website selbst steht unter der <a href="LICENSE">MIT-Lizenz</a>. Die Eidgenössischen Abschiede
(gedruckt 1839–1886) sind gemeinfrei; die hier erzeugten Daten stehen unter CC0.</p>
<table class="pieces"><thead><tr><th>Inhalt</th><th>Rechte</th><th>Hinweis</th></tr></thead><tbody>
<tr><td>Website: Code, Gestaltung, Struktur, Suchindizes</td><td><a href="LICENSE">MIT</a></td>
<td>Gestaltung nach <a href="https://thodel.github.io/vernetzte-schweiz/">Vernetzte Schweiz</a> und den
<a href="https://thodel.github.io/ssrq_print_pages/">SSRQ-Druckbänden</a>; Schriften Barlow und
<a href="https://github.com/psb1558/Junicode-font">Junicode</a> (Peter S. Baker; beide SIL Open Font License,
<a href="assets/fonts/OFL-Junicode.txt">Lizenz</a>), Leaflet (BSD-2), d3 und d3-sankey (ISC)</td></tr>
<tr><td>Amtliche Sammlung der ältern Eidgenössischen Abschiede (1839–1886): Texte, Register, Seiten</td><td>gemeinfrei</td>
<td>Hier maschinell neu transkribiert (qwen3.8) und gegliedert, mit Lesefehlern; nicht die massgebliche Ausgabe.
Vorlagen: Digitalisate der ULB Düsseldorf und der Bayerischen Staatsbibliothek (über archive.org).</td></tr>
<tr><td>Transkriptionen, Gliederung, Register, Verknüpfungen</td>
<td><a href="https://creativecommons.org/publicdomain/zero/1.0/deed.de">CC0 1.0</a></td><td>frei weiterzuverwenden</td></tr>
<tr><td>Verknüpfungen zu Normdaten</td><td>je Quelle</td><td>HLS: nur Verweise auf <a href="https://hls-dhs-dss.ch">hls-dhs-dss.ch</a>
(© HLS); SSRQ-Personenregister und Königsfelden-Register: Kennungen und Verweise; Wikidata: CC0</td></tr>
<tr><td>Karten</td><td>Kartendaten © OpenStreetMap-Mitwirkende (ODbL)</td><td>Koordinaten aus HLS, Königsfelden und Wikidata (CC0)</td></tr>
</tbody></table>"""

# the same sections as ssrq_print_pages; (href, label, what fills it once built)
SECTIONS = [
    ("s/suche.html", "Suche", "die Volltextsuche über das Super-Register"),
    ("s/documents.html", "Stückverzeichnis", "das Verzeichnis aller Abschiede aller Bände (Nummer, Ort, Datum, Art der Versammlung)"),
    ("r/index.html", "Register", "das Super-Register (Personen, Familien, Orte, Organisationen, Sachen) und das Gesandtenregister"),
    ("k/karte.html", "Karte", "die Karte der Tagungsorte und der Orte aus den Registern"),
    ("k/orte.html", "Orte", "die Ortskarten"),
    ("r/sankey.html", "Verflechtung", "die Verflechtung von Orten, Gesandten und Registertypen"),
    ("s/verweise.html", "Verweise", "die Verweise zwischen den Abschieden und von den SSRQ-Druckbänden auf die Abschiede"),
    ("a/index.html", "Auswertung", "die Auswertung des Korpus"),
    ("s/sections.html", "Einleitungen", "die Vorworte und Verzeichnisse der Bände"),
]


def page(title: str, body: str, depth: int, crumbs: list[tuple[str, str]] | None = None, head: str = "") -> str:
    """Page frame after Vernetzte Schweiz / ssrq_print: white top bar with the brand, red navigation band, grey ground."""
    up = "../" * depth
    nav = " › ".join(f'<a href="{up}{h}">{e(t)}</a>' if h else e(t) for t, h in (crumbs or []))
    links = "".join(f'<a href="{up}{h}">{e(t)}</a>' for h, t, _ in SECTIONS)
    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · Eidgenössische Abschiede</title>
<link rel="stylesheet" href="{up}assets/vs-base.css?v={BUILD}"><link rel="stylesheet" href="{up}assets/style.css?v={BUILD}">{head}</head>
<body data-up="{up}">
<header class="top"><div class="wrap row">
<a class="brand" href="{up}index.html">Eidgenössische Abschiede <span class="accent">neu gelesen</span></a>
<span class="tagline">Amtliche Sammlung der ältern Eidgenössischen Abschiede: Abschiede, Gesandte, Register, Orte</span>
<span class="badge-alpha">Demonstrator</span></div>
<div class="band"><nav class="wrap">
<a href="{up}index.html">Bände</a>{links}<a href="{SSRQ}/index.html">SSRQ Druckbände ↗</a></nav></div></header>
<main class="wrap">{f'<p class="crumbs">{nav}</p>' if nav else ''}{body}</main>
<footer class="foot"><div class="wrap"><p><b>Diese Website</b> (Code, Gestaltung, Struktur) steht unter der
<a href="{up}LICENSE">MIT-Lizenz</a>. <b>Die Eidgenössischen Abschiede</b> (gedruckt 1839–1886) sind gemeinfrei, die hier
erzeugten Daten stehen unter <a href="https://creativecommons.org/publicdomain/zero/1.0/deed.de">CC0</a> — siehe
<a href="{up}rechte.html">Rechte und Lizenzen</a>. Maschinell transkribiert, nicht die massgebliche Ausgabe.
Gestaltung nach <a href="https://thodel.github.io/vernetzte-schweiz/">Vernetzte Schweiz</a>.</p></div></footer>
<script src="{up}assets/app.js?v={BUILD}"></script></body></html>"""


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def vl(v: dict) -> str:
    return f"EA {v['band']}" + (" I" if v["volume"].endswith("_I") else " II" if v["volume"].endswith("_II") else "")


def title_of(v: dict) -> str:
    srcs = {s["volume"]: s for s in csv.DictReader(config.SOURCES_TSV.open(), delimiter="\t")}
    return f"Abschiede {v['period'].replace('-', '–')}" + (f": {srcs[v['volume']]['part']}" if v["volume"] in srcs else "")


KIND_DE = {"front": "Titelei und Verzeichnisse", "edition": "Abschiede", "beilagen": "Beilagen", "anhang": "Anhang",
           "register": "Register", "corrigenda": "Berichtigungen", "cover": "Einband"}


def build(out: Path):
    vols = list(csv.DictReader(config.VOLUMES_TSV.open(), delimiter="\t"))
    excl = {r["volume"]: r for r in csv.DictReader((config.CONFIG_DIR / "exclude.tsv").open(), delimiter="\t")}
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    shutil.copytree(Path(__file__).resolve().parent / "site_assets", out / "assets", dirs_exist_ok=True)
    write(out / ".nojekyll", "")
    write(out / "LICENSE", MIT)
    write(out / "rechte.html", page("Rechte und Lizenzen", RIGHTS, 0, [("Rechte und Lizenzen", "")]))
    for href, label, what in SECTIONS:
        depth = href.count("/")
        write(out / href, page(label, f"<h1>{e(label)}</h1><p class='todo'>Hier entsteht {e(what)}. "
                                      "Die Seite wird gebaut, sobald die Abschiede gelesen und gegliedert sind.</p>",
                               depth, [(label, "")]))

    status = {}
    for v in vols:
        name = v["volume"]
        st = json.loads((config.STRUCTURE_DIR / f"{name}.json").read_text())
        split = config.OUT_DIR / "split" / f"{name}.jsonl"
        status[name] = split.exists()
        parts = "".join(f'<tr><td>{e(p["title"])}</td><td>{e(KIND_DE.get(p["kind"], p["kind"]))}</td>'
                        f'<td>{p["first"] + 1}–{p["last"] + 1}</td></tr>' for p in st["parts"])
        head = (f'<h1>{e(title_of(v))}</h1><p class="meta">{e(vl(v))} · {e(v["period"].replace("-", "–"))}'
                f' · {e(v["pages"])} PDF-Seiten · Fraktur</p>')
        note = ("<p class='todo'>Zurückgestellt: " + e(excl[name]["note"]) + "</p>") if name in excl else \
               "<p class='todo'>Noch nicht verarbeitet (OCR läuft oder steht aus).</p>"
        write(out / "v" / name / "index.html", page(
            vl(v), head + note + '<h2>Gliederung (aus dem Digitalisat)</h2><table class="pieces"><thead><tr><th>Teil</th>'
            f'<th>Art</th><th>PDF-Seiten</th></tr></thead><tbody>{parts}</tbody></table>',
            2, [("Bände", "index.html"), (vl(v), "")]))

    # home: hero with search and key figures, volumes as cards by Band (ssrq_print: by canton)
    counted = [v for v in vols if v["volume"] not in excl]
    by_band = defaultdict(list)
    for v in vols:
        by_band[v["band"].split(" ")[0].split("/")[0]].append(v)
    roman = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V", "6": "VI", "7": "VII", "8": "VIII"}
    cards = []
    for b in sorted(by_band, key=int):
        lis = "".join(f'<li class="{"done" if status[v["volume"]] else "todo"}" data-kind="druck">'
                      f'<a href="v/{v["volume"]}/index.html">{e(title_of(v))}</a> <span class="vol">{e(vl(v))}</span> '
                      f'<span class="pill druck">{"1. Aufl." if v["volume"] in excl else "Druck"}</span></li>'
                      for v in by_band[b])
        cards.append(f'<div class="card"><h3>Band {roman.get(b, b)}</h3><ul>{lis}</ul></div>')
    pages = sum(int(v["pages"]) for v in counted)
    kpis = [("Bände verarbeitet", f"{sum(status[v['volume']] for v in counted)} / {len(counted)}", "cat-source"),
            ("Seiten", num(pages), ""), ("Abschiede", "–", ""), ("Registereinträge", "–", "cat-pers"),
            ("Gesandte", "–", "cat-ann")]
    body = ('<section class="hero"><p class="kicker">Amtliche Sammlung der ältern Eidgenössischen Abschiede · 1245–1798</p>'
            '<h1>Die Eidgenössischen Abschiede, neu gelesen und vernetzt</h1>'
            f'<p class="lead">{len(counted)} Bände und Teilbände mit {num(pages)} Seiten Fraktur, maschinell neu transkribiert '
            'und in Abschiede gegliedert: Nummer, Ort, Datum, Art der Versammlung, Archive und Gesandte als Stückbeschreibung, '
            'getrennt vom Text der Verhandlungen. Die Register aller Bände werden zu einem Super-Register zusammengeführt und '
            f'mit HLS, dem SSRQ-Personenregister, Königsfelden und den <a href="{SSRQ}/index.html">SSRQ-Druckbänden</a> verknüpft.</p>'
            '<form class="searchbar hero-search" action="s/suche.html" role="search"><input class="q" type="search" name="q" '
            'placeholder="Person, Ort, Begriff …" aria-label="Suche"><button type="submit">Suchen</button></form>'
            '<dl class="kpis">' + "".join(f'<div class="{c}"><dt>{e(t)}</dt><dd>{e(x)}</dd></div>' for t, x, c in kpis) +
            '</dl></section><section><h2>Bände</h2>'
            '<p class="meta">Vorlagen: Digitalisate der ULB Düsseldorf (alle Bände) und der Bayerischen Staatsbibliothek. '
            'Die 1. Auflage von Band I (1839) und ein Registerdruck sind zurückgestellt.</p>'
            '<div class="cantons">' + "".join(cards) + "</div></section>")
    write(out / "index.html", page("Bände", body, 0))
    print(f"site: {sum(status.values())}/{len(vols)} volumes processed -> {out}")


def sync(src: Path, dst: Path) -> None:
    """Mirror the build into the pages checkout, keeping its .git."""
    dst.mkdir(parents=True, exist_ok=True)
    subprocess.run(["rsync", "-a", "--delete", "--exclude", ".git", f"{src}/", f"{dst}/"], check=True)
    print(f"site: copied to {dst}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path("~/Repos/ea_print_pages").expanduser()))
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="ea_site_"))
    try:
        build(tmp / "site")
        sync(tmp / "site", Path(a.out))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
