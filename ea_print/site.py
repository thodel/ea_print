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
import re
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from lxml import etree

from . import site_suchvergleich, chains, config, lang, piecelinks, site_extra, site_map, site_register, site_sections, site_zeitschriften

T = "{http://www.tei-c.org/ns/1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"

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
    ("s/volltext.html", "Freie Suche", "die freie Suche über alle Abschiede, Punkte und Aktenstücke"),
    ("s/documents.html", "Stückverzeichnis", "das Verzeichnis aller Abschiede aller Bände (Nummer, Ort, Datum, Art der Versammlung)"),
    ("s/aehnlichkeit.html", "Ähnlichkeit", "die Karte der Abschiede nach inhaltlicher Ähnlichkeit (2D und 3D)"),
    ("r/index.html", "Register", "das Super-Register (Personen, Familien, Orte, Organisationen, Sachen) und das Gesandtenregister"),
    ("k/karte.html", "Karte", "die Karte der Tagungsorte und der Orte aus den Registern"),
    ("k/orte.html", "Orte", "die Liste der Tagungsorte mit Zeitverlauf"),
    ("k/ketten.html", "Ketten", "die Gegenstände, die über mehrere Jahre wiederkehren, als Zeitlinie"),
    ("r/sankey.html", "Verflechtung", "die Verflechtung von Orten, Gesandten und Registertypen"),
    ("s/verweise.html", "Verweise", "die Verweise zwischen den Abschieden und von den SSRQ-Druckbänden auf die Abschiede"),
    ("s/zeitschriften.html", "Zeitschriften", "die Aufsätze auf e-periodica, die die Abschiede anführen"),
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


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_") or "x"


def piece_file(pid: str) -> str:
    return f"d/{slug(pid.split('-', 1)[1])}.html"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.open()] if path.exists() else []


BLOCK_DE = {"HEADING": "Kopf", "ARCHIVE": "Überlieferung", "ENVOYS": "Gesandte", "TEXT": "Verhandlungen",
            "QUOTE": "Wortlaut", "SOURCE": "Aktenstück", "NOTES": "Anmerkungen", "INDEX": "Register", "OTHER": "Sonstiges"}
ITEM_KIND_DE = {"referat": "Bericht des Bearbeiters", "quelle": "Wortlaut der Quelle",
                "referat+quelle": "Bericht mit Wortlaut", "other": "Sonstiges", "index": "Register", "heading": "Zwischentitel"}
INL = re.compile(r"(\^\{[^}]*\}|\*\*[^*]+\*\*|„[^“]{2,}“)")


def rich(text: str) -> str:
    """Escape, then superscripts, bold item letters and quoted source wording (in „…“) as marked-up spans."""
    out = []
    for i, part in enumerate(INL.split(text or "")):
        if not i % 2:                       # between the matches; may start with an unclosed „
            out.append(e(part))
        elif part.startswith("^{"):
            out.append(f"<sup>{e(part[2:-1])}</sup>")
        elif part.startswith("**"):
            out.append(f"<b>{e(part[2:-2])}</b>")
        else:
            out.append(f'<q class="src">{e(part[1:-1])}</q>')
    return "".join(out)


GUILLEMETS = re.compile(r"([«»])([^«»„“]{30,})([«»])")


def rich_lang(text: str) -> str:
    """rich() with the language of Latin, French and Italian wording (lang attribute, WCAG 3.1.2): whole stretches,
    and in the German around them the quotations."""
    text = text or ""
    out = []
    for k, t in lang.segments(text, [m.span() for m in INL.finditer(text)]):
        h = rich(t)
        if k:
            out.append(f'<span lang="{k}">{h}</span>')
            continue
        h = re.sub(r'<q class="src">(.*?)</q>', lambda m: f'<q class="src" lang="{d}">{m.group(1)}</q>'
                   if (d := lang.dominant(html.unescape(m.group(1)))) else m.group(0), h)
        out.append(GUILLEMETS.sub(lambda m: f'{m.group(1)}<span lang="{d}">{m.group(2)}</span>{m.group(3)}'
                                  if "<" not in m.group(2) and (d := lang.dominant(html.unescape(m.group(2))))
                                  else m.group(0), h))
    return "".join(out)


def ab_html(ab) -> str:
    lines, cur = [], ""
    for node in ab.iter():
        tag = etree.QName(node).localname
        if tag == "lb" and cur.strip():
            lines.append(cur)
            cur = ""
        if tag == "hi" and node.get("rend") == "sup":
            cur += "^{" + (node.text or "") + "}"
        elif tag == "hi" and node.get("rend") == "bold":
            cur += "**" + (node.text or "") + "**"
        elif tag not in ("lb", "ab") and node.text or tag == "ab" and node.text:
            cur += node.text
        if node is not ab and node.tail:
            cur += node.tail
    if cur.strip():
        lines.append(cur)
    k = ab.get("type")
    return (f'<div class="blk {k.lower()}"><span class="lab">{e(BLOCK_DE.get(k, k))}</span>'
            + "".join(f'<span class="l">{rich(x.strip())}</span>' for x in lines if x.strip()) + "</div>")


KIND_DE = {"front": "Titelei und Verzeichnisse", "edition": "Abschiede", "beilagen": "Beilagen", "anhang": "Anhang",
           "register": "Register", "corrigenda": "Berichtigungen", "cover": "Einband"}


# the first edition of Bd. 1 and its register: read, but shown through Bd. 1 of 1874 (ea_print.edition1839)
FIRST_EDITION = {
    "EA_1_1839": "<p class='meta'>Erste Ausgabe von Bd. 1 (Kopp, Lucern 1839), gelesen mit qwen. Sie wird nicht als "
                 "eigener Band gegliedert: ihre 194 Abschiede und 32 Beilagen sind über das Datum den Stücken von "
                 "<a href='../EA_1/index.html'>Bd. 1 (1874)</a> zugeordnet (186 bzw. 31), damit das Register von 1864 "
                 "auf diese verweist.</p>",
    "EA_1_REG": "<p class='meta'>Register zu Band 1 (Lucern 1864) — zur ersten Ausgabe von 1839: arabische Zahlen "
                "sind deren Textseiten, römische die Seiten der Beilagen. Seine Einträge stehen im "
                "<a href='../../r/index.html'>Register</a> mit „1839:“ vor der Seitenzahl; der Link führt zum Stück "
                "in <a href='../EA_1/index.html'>Bd. 1 (1874)</a>, das an jenem Tag steht.</p>"}


# read and worked into the register, but not split into pieces: they double Bd. 1 (1874), whose pieces the site shows
FOLDED = set(FIRST_EDITION)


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
               FIRST_EDITION.get(name) or "<p class='todo'>Noch nicht verarbeitet (OCR läuft oder steht aus).</p>"
        gliederung = ('<h2>Gliederung (aus dem Digitalisat)</h2><table class="pieces"><thead><tr><th>Teil</th>'
                      f'<th>Art</th><th>PDF-Seiten</th></tr></thead><tbody>{parts}</tbody></table>')
        if status[name]:
            build_volume(out, v, head, gliederung)
        else:
            write(out / "v" / name / "index.html", page(vl(v), head + note + gliederung, 2,
                                                         [("Bände", "index.html"), (vl(v), "")]))

    reg = site_register.build(out, page, write)
    from . import site_search
    site_search.build_search(out, page, write)
    from . import site_fulltext
    site_fulltext.build_fulltext(out, write)
    site_suchvergleich.build(out, write)
    build_simmap(out)
    site_extra.build_sankey(out, page, write)
    site_extra.build_verweise(out, page, write)
    site_zeitschriften.build(out, page, write)
    site_extra.build_analysis(out, page, write, BUILD)
    sections = site_sections.build(out, page, write)
    karte = site_map.build(out, page, write)
    orte = site_map.build_orte(out, page, write)
    ketten = chains.build(out, page, write)

    # home: hero with search and key figures, volumes as cards by Band (ssrq_print: by canton)
    counted = [v for v in vols if v["volume"] not in excl]
    by_band = defaultdict(list)
    for v in vols:
        by_band[v["band"].split(" ")[0].split("/")[0]].append(v)
    def done(v: dict) -> bool:
        return status[v["volume"]] or v["volume"] in FOLDED

    def pill(v: dict) -> str:
        return "ins Register eingearbeitet" if v["volume"] in FOLDED else "1. Aufl." if v["volume"] in excl else "Druck"

    roman = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V", "6": "VI", "7": "VII", "8": "VIII"}
    cards = []
    for b in sorted(by_band, key=int):
        lis = "".join(f'<li class="{"done" if done(v) else "todo"}" data-kind="druck">'
                      f'<a href="v/{v["volume"]}/index.html">{e(title_of(v))}</a> <span class="vol">{e(vl(v))}</span> '
                      f'<span class="pill druck">{pill(v)}</span></li>'
                      for v in by_band[b])
        cards.append(f'<div class="card"><h3>Band {roman.get(b, b)}</h3><ul>{lis}</ul></div>')
    pages = sum(int(v["pages"]) for v in counted)
    kpis = [("Bände verarbeitet", f"{sum(done(v) for v in counted)} / {len(counted)}", "cat-source"),
            ("Seiten", num(pages), ""), ("Stücke", num(reg["documents"]) if reg["documents"] else "–", ""),
            ("Registereinträge", num(reg["clusters"]) if reg["clusters"] else "–", "cat-pers"),
            ("Gesandte", num(reg["envoys"]) if reg["envoys"] else "–", "cat-ann")]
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
            'Die 1. Auflage von Band I (1839) und ihr Register (1864) sind gelesen und ins Register eingearbeitet; '
            'die Abschiede selbst zeigt die Site nach der 2. Auflage (1874).</p>'
            '<div class="cantons">' + "".join(cards) + "</div></section>")
    write(out / "index.html", page("Bände", body, 0))
    print(f"site: {sum(done(v) for v in vols)}/{len(vols)} volumes processed "
          f"({sum(status.values())} split, {len(FOLDED & set(status))} in the register) -> {out}")


def build_pages_json(out: Path, v: dict, recs: list[dict]) -> int:
    """pages.json for the page browser (app.js #pager), from the volume TEI."""
    name = v["volume"]
    tei = config.OUT_DIR / "tei" / f"{name}.xml"
    if not tei.exists():
        return 0
    starts: dict[int, list] = {}
    for r in recs:
        if r["pages"]:
            starts.setdefault(r["pages"][0], []).append([r["id"], f"{r['no']}{r['sub'] or ''}",
                                                         (r.get("kind") or r.get("date_text") or "")[:80]])
    pages, cur = [], None
    for el in etree.parse(str(tei)).find(f".//{T}body/{T}div"):
        tag = etree.QName(el).localname
        if tag == "pb":
            idx = int(el.get("facs").rsplit("=", 1)[1]) - 1
            cur = {"i": idx, "n": el.get("n"), "s": (el.get("ana") or "").replace("ocr-", ""), "h": "", "b": [], "v": "",
                   "d": starts.get(idx, [])}
            if (m := re.match(r"(bsb\d+)_(\d+)#", el.get("facs"))):   # a leaf missing in the ULB scan (config/page_insert.tsv)
                cur["v"] = f"https://www.digitale-sammlungen.de/de/view/{m.group(1)}?page={int(m.group(2))}"
                cur["x"] = 1
            if cur["s"] == "pending":
                cur["s"] = "noch nicht gelesen"
            pages.append(cur)
        elif tag == "fw" and cur is not None:
            cur["h"] = "".join(el.itertext())
        elif tag == "ab" and cur is not None:
            cur["b"].append([el.get("type"), ab_html(el)])
    read = [p for p in pages if not p["s"]]
    write(out / "v" / name / "pages.json", json.dumps({"volume": name, "pdf": "", "pages": read},
                                                       ensure_ascii=False, separators=(",", ":")))
    return len(read)


_QW_IDS: set[str] | None = None


def mehr(uid: str, label: str = "Mehr davon") -> str:
    """Link from a piece page to «Mehr davon» in the free search (docs/PLAN_suche.md step 6), only for units that
    have a qwen vector (out/embed/punkt.json, referat.json)."""
    global _QW_IDS
    if _QW_IDS is None:
        E = config.OUT_DIR / "embed"
        _QW_IDS = {x["id"] for f in ("punkt.json", "referat.json") if (E / f).exists()
                   for x in json.loads((E / f).read_text())}
        if _QW_IDS:
            from .site_fulltext import article_units
            _QW_IDS = {u for u in _QW_IDS if "#art-" not in u} | {u for u, (_, same) in article_units().items() if same and u in _QW_IDS}
    if uid not in _QW_IDS:
        return ""
    from urllib.parse import quote
    return f' <a class="mehr" href="../../../s/volltext.html?wie={quote(uid, safe="")}">{e(label)}</a>'


def href(pid: str | None, anchor: str = "") -> str | None:
    """Link from a piece page (v/<vol>/d/...) to another piece, also in another volume."""
    if not pid:
        return None
    return f"../../{pid.split('-', 1)[0]}/{piece_file(pid)}" + (f"#{anchor}" if anchor else "")


def target_html(tg: dict) -> str:
    art = tg.get("art")
    lab = tg.get("herrschaft") or "Herrschaftsangelegenheiten"
    if art:
        lab += f", Art. {art}" + (f"–{tg['art_to']}" if tg.get("art_to") and tg["art_to"] != art else "")
    if tg.get("topic"):
        lab += f" ({tg['topic']})"
    h = href(tg.get("piece"), f"art-{art}" if art and not tg.get("no_article") else "")
    if not h:
        return f'→ {e(lab)} <span class="meta">(Artikel nicht gefunden)</span>'
    return f'→ <a href="{e(h)}">{e(lab)}</a>' + (' <span class="meta">(Artikelnummer dort nicht gefunden)</span>' if tg.get("no_article") else "")


def herrschaft_html(v: dict, r: dict) -> str:
    arts = r.get("articles") or []
    pages = "S. " + "–".join(dict.fromkeys([r["printed"][0], r["printed"][-1]])) if r["printed"] else ""
    part = "Herrschaftsangelegenheiten" if r["part"] == "herrschaft" else "Schirmortsangelegenheiten"
    meta = " · ".join(x for x in (part, r.get("date_text") or "", pages, f"{len(arts)} Artikel") if x)
    body = (f'<h1>{e(r["section"].rstrip(". *)"))}</h1><p class="meta">{e(meta)}</p>'
            f'<p class="links"><a href="../p.html#{r["pages"][0] if r["pages"] else 0}">Seite im OCR</a> '
            f'<a href="../index.html">Band {e(vl(v))}</a></p>')
    if r.get("intro"):
        body += ('<section class="description"><h2>Beamte und Übersichten</h2>'
                 + "".join(f'<p>{"<b>" + e(i["head"]) + ".</b> " if i.get("head") else ""}{rich(i["text"])}</p>'
                           for i in r["intro"]) + "</section>")
    first: dict[str, int] = {}
    for a in arts:
        if a["topic"]:
            first.setdefault(a["topic"], a["no"])
    by_year = bool(arts) and not first          # divided by years only, as printed (Bellenz, Grandson, Murten, …)
    years: dict[int, int] = {}
    for a in arts if by_year else []:
        if a.get("year"):
            years.setdefault(a["year"], a["no"])
    if len(years) > 1:
        body += '<p class="meta">Jahre: ' + " · ".join(f'<a href="#art-{n}">{y}</a>' for y, n in years.items()) + "</p>"
    if len(first) > 1:
        body += '<p class="meta">Themen: ' + " · ".join(f'<a href="#art-{n}">{e(t)}</a>' for t, n in first.items()) + "</p>"
    out, cur_t, cur_s, cur_y = [], None, None, None
    for a in arts:
        if by_year and a.get("year") and a["year"] != cur_y:
            cur_y = a["year"]
            out.append(f"<h3>{cur_y}</h3>")
        if a["topic"] != cur_t:
            cur_t, cur_s = a["topic"], None
            if cur_t:
                out.append(f"<h3>{e(cur_t)}</h3>")
        if a["sub"] != cur_s:
            # "Benedictinerkloster Rheinau · Rechte des Abts": only the levels that change
            old, new = (cur_s or "").split(" · "), (a["sub"] or "").split(" · ")
            cur_s = a["sub"]
            same = next((i for i, (x, y) in enumerate(zip(old, new)) if x != y), min(len(old), len(new)))
            for i, t in enumerate(new[same:] if len(new) > same else []):
                if t:
                    out.append(f"<h{min(same + i, 2) + 4}>{e(t)}</h{min(same + i, 2) + 4}>")
        if a.get("orte"):
            out.append(f'<p class="meta">[{e(a["orte"])}]</p>')
        links = []
        for x in a.get("absch", []):
            h = href(x.get("piece"))
            lab = f"Abschied Nr. {x['no']}" + (f" {x['sig']}" if x.get("sig") else "")
            links.append(f'<a href="{e(h)}">{e(lab)}</a>' if h else e(lab))
        for x in a.get("from", []):
            lab = f"Nr. {x['piece'].split('-', 1)[1].lstrip('0')}" + (f" {x['sig']}" if x.get("sig") else "")
            links.append(f'<a href="{e(href(x["piece"]))}">verhandelt in {e(lab)}</a>')
        yr = f'<span class="meta">({a["year"]})</span> ' if a.get("year") else ""
        lk = '<span class="meta"> · ' + " · ".join(links) + "</span>" if links else ""
        more = "".join(f'<span id="art-{n}"></span>' for n in range(a["no"] + 1, a.get("to", a["no"]) + 1))
        nos = f'{a["no"]}–{a["to"]}' if a.get("to") else a["no"]
        out.append(f'<div class="item referat" id="art-{a["no"]}">{more}<b class="sig">Art. {nos}.</b> {yr}{rich_lang(a["text"])}{lk}'
                   f'{mehr(r["id"] + "#art-" + str(a["no"]))}{site_extra.cited_mark(r["id"], "art-" + str(a["no"]))}</div>')
    body += f'<section class="edition"><h2>Artikel</h2>{"".join(out)}</section>'
    if r.get("notes"):
        body += ('<section class="notes"><h2>Anmerkungen</h2>' + "".join(f"<p>{rich_lang(n)}</p>" for n in r["notes"])
                 + "</section>")
    whole = mehr(r["id"], "Mehr davon: inhaltlich nahe Stellen in allen Bänden")
    body += f'<p class="meta">{whole}</p>' if whole else ""
    return (body + chains.chain_section(r["id"]) + piecelinks.related_section(r["id"]) + site_register.piece_section(r["id"])
            + site_extra.cited_section(r["id"]) + site_zeitschriften.section(r["id"]))


def piece_html(v: dict, r: dict) -> str:
    if r["part"] in ("herrschaft", "schirmort"):
        return herrschaft_html(v, r)
    no = f"{r['no']}{r['sub'] or ''}" if r["no"] is not None else ""
    title = r.get("kind") or (r.get("heading") or [""])[-1]
    meta = " · ".join(x for x in (r.get("place"), r.get("date_text"), r.get("section") if r["part"] == "edition" and
                                  r.get("section") and not r.get("date_text") else None,
                                  {"beilagen": "Beilage", "anhang": "Anhang"}.get(r["part"]),
                                  "S. " + "–".join(dict.fromkeys([r["printed"][0], r["printed"][-1]])) if r["printed"] else None) if x)
    body = (f'<h1><span class="no">{e(no)}</span> {e(title)}</h1><p class="meta">{e(meta)}</p>'
            f'<p class="links"><a href="../p.html#{r["pages"][0] if r["pages"] else 0}">Seite im OCR</a> '
            f'<a href="../index.html">Band {e(vl(v))}</a></p>')
    if r.get("no_read") is not None:
        body += (f'<p class="meta">Die Nummer ist aus der Reihenfolge berichtigt; im Druck oder in der maschinellen Lesung '
                 f'steht {e(r["no_read"])}.</p>')
    sb = ""
    if r.get("heading"):
        sb += f'<dt>Kopf</dt><dd>{"<br>".join(rich(x) for x in r["heading"])}</dd>'
    if (ab := r.get("about")) and ab.get("piece"):   # Anhang note of Bd. 7–8: the Abschied it belongs to
        sig = f', {ab["sig"]}' if ab.get("sig") else ""
        pg = f' (S. {", ".join(ab["pages"])})' if ab.get("pages") else ""
        sb += (f'<dt>Zu</dt><dd><a href="{site_register.piece_href(ab["piece"], "../../../")}">'
               f'{e(site_register.piece_label(ab["piece"]))}{e(sig)}</a>{e(pg)}</dd>')
    if r.get("date_from"):
        iso = r["date_from"] + ("" if r["date_to"] == r["date_from"] else f" – {r['date_to']}")
        sb += f'<dt>Datum</dt><dd>{e(r["date_text"])} <span class="meta">({e(iso)})</span></dd>'
    if r.get("place"):
        sb += f'<dt>Ort</dt><dd>{e(r["place"])}</dd>'
    if r.get("kind"):
        sb += f'<dt>Art</dt><dd>{e(r["kind"])}</dd>'
    if r.get("archives"):
        sb += "<dt>Überlieferung</dt><dd><ul>" + "".join(f"<li>{rich(a)}</li>" for a in r["archives"]) + "</ul></dd>"
    sb += site_extra.same_text_row(r["id"])
    if ls := lang.languages(lang.piece_texts(r)):
        sb += ("<dt>Fremdsprachiger Wortlaut</dt><dd>" + ", ".join(
            f'<a href="../../../s/documents.html#sprache={k}">{lang.LANG_DE[k]}</a>' for k in ls) + "</dd>")
    if sb:
        body += f'<section class="description"><h2>Stückbeschreibung</h2><dl class="sb">{sb}</dl></section>'
    if r.get("envoys"):
        rows = "".join(f'<tr><td>{e(x["ort"])}{" <span class=meta>(" + e(x["sub"]) + ")</span>" if x.get("sub") else ""}</td>'
                       f'<td>{envoy_name(r["id"], i, x["name"])}{" <span class=meta title=\"im Druck eingeklammert: aus anderer Quelle als dem Abschied\">(andere Quelle)</span>" if x.get("bracket") else ""}</td><td>{e(x.get("amt") or "")}</td></tr>' for i, x in enumerate(r["envoys"]))
        body += ('<section class="envoys"><h2>Gesandte</h2><table class="pieces"><thead><tr><th>Ort</th><th>Name</th>'
                 f'<th>Amt</th></tr></thead><tbody>{rows}</tbody></table></section>')
    if r.get("items"):
        its = "".join(f'<div class="item {e(i["kind"].replace("+", "-"))}"{" id=" + chr(34) + e(i["pid"]) + chr(34) if i.get("pid") else ""} title="{e(ITEM_KIND_DE.get(i["kind"], i["kind"]))}">'
                      f'{"<b class=sig>" + e(i["sig"]) + ".</b> " if i["sig"] else ""}{rich_lang(i["text"])}'
                      f'{" " + target_html(i["target"]) if i.get("target") else ""}'
                      f'{mehr(r["id"] + "#" + (i.get("pid") or "p-" + str(i.get("sig") or 0)))}{site_extra.cited_mark(r["id"], i.get("pid"))}</div>'
                      for i in r["items"])
        body += f'<section class="edition"><h2>Verhandlungen</h2>{its}</section>'
    if r.get("source"):
        body += ('<section class="edition source" id="akt"><h2>Aktenstück (Wortlaut)</h2>'
                 + "".join(f"<p>{rich_lang(x['text'])}</p>" for x in r["source"]) + "</section>")
    if r.get("refs") or r.get("xrefs"):
        body += ('<section class="notes"><h2>Verweise</h2>' + "".join(f"<p>{rich(x)}</p>" for x in r.get("refs", []))
                 + "".join(f"<p>{target_html(x)}</p>" for x in r.get("xrefs", [])) + "</section>")
    if r.get("notes"):
        body += ('<section class="notes"><h2>Anmerkungen</h2>' + "".join(f"<p>{rich_lang(n)}</p>" for n in r["notes"])
                 + "</section>")
    whole = mehr(r["id"], "Mehr davon: inhaltlich nahe Stellen in allen Bänden")
    body += f'<p class="meta">{whole}</p>' if whole else ""
    return (body + chains.chain_section(r["id"]) + piecelinks.related_section(r["id"]) + site_register.piece_section(r["id"])
            + site_extra.cited_section(r["id"]) + site_zeitschriften.section(r["id"]))


def envoy_name(pid: str, i: int, name: str) -> str:
    h = site_register.envoy_href(pid, i)
    return f'<a href="{e(h)}">{e(name)}</a>' if h else e(name)


def build_volume(out: Path, v: dict, head: str, gliederung: str) -> None:
    name = v["volume"]
    recs = jsonl(config.OUT_DIR / "split" / f"{name}.jsonl")
    vdir = out / "v" / name
    nread = build_pages_json(out, v, recs)
    write(vdir / "p.html", page(f"{vl(v)} · Seiten", head + '<div id="pager" data-volume="' + e(name) + '"></div>', 2,
                                [("Bände", "index.html"), (vl(v), f"v/{name}/index.html"), ("Seiten", "")]))
    rows, group = [], None
    for r in recs:
        g = {"edition": r.get("section") or "Abschiede", "beilagen": "Beilagen", "anhang": "Anhang",
             "herrschaft": "Herrschaftsangelegenheiten", "schirmort": "Schirmortsangelegenheiten"}[r["part"]]
        if g != group:
            group = g
            rows.append(f'<tr class="grp"><td colspan="5">{e(g)}</td></tr>')
        no = f"{r['no']}{r['sub'] or ''}" if r["no"] is not None else ""
        crumb = f"Nr. {no}" if no else (r.get("section") or "").rstrip(". *)")
        write(vdir / piece_file(r["id"]), page(f"{vl(v)} {crumb}", piece_html(v, r), 3,
                                               [("Bände", "index.html"), (vl(v), f"v/{name}/index.html"), (crumb, "")]))
        title = r.get("kind") or " ".join(r.get("heading") or [])[:120]
        if r["part"] in ("herrschaft", "schirmort"):
            title = crumb + " · " + str(len(r.get("articles") or [])) + " Artikel"
        pg = r["printed"][0] if r["printed"] else ""
        rows.append(f'<tr data-year="{r.get("year") or ""}"><td class="no">{e(no)}</td><td>{e(r.get("date_text") or "")}</td>'
                    f'<td>{e(r.get("place") or "")}</td><td><a href="{piece_file(r["id"])}">{e(title or "—")}</a>'
                    f'{" <span class=meta>· " + str(len(r["envoys"])) + " Gesandte</span>" if r.get("envoys") else ""}</td>'
                    f'<td class="pg"><a href="p.html#{r["pages"][0] if r["pages"] else 0}">{e(pg)}</a></td></tr>')
    rep_p = config.OUT_DIR / "split" / f"{name}.report.json"
    rep = json.loads(rep_p.read_text()) if rep_p.exists() else {}
    nreg = site_register.volume_register(out, name, vl(v), page, write)
    body = (head + f'<p class="links"><a href="p.html#{0}">Seiten (OCR)</a>'
            f'{" <a href=register.html>Register (" + str(nreg) + " Einträge)</a>" if nreg else ""}'
            f'{" <a href=../../s/vorwort/" + name + ".html>Vorwort</a>" if site_sections.prefaces(name) else ""}</p>'
            f'<p class="meta">{len(recs)} Stücke · {nread} von {v["pages"]} Seiten gelesen'
            f'{" · " + str(rep.get("unread_pages")) + " Seiten noch offen" if rep.get("unread_pages") else ""}</p>'
            '<h2>Stückverzeichnis</h2><div class="ctl wide" data-yslider="ptab"></div>'
            '<p><input class="filter" data-target="ptab" placeholder="Filter: Ort, Art, Datum …"></p>'
            '<table class="pieces" id="ptab"><thead><tr><th>Nr.</th><th>Datum</th><th>Ort</th><th>Art / Titel</th>'
            f'<th>Seite</th></tr></thead><tbody>{"".join(rows)}</tbody></table>' + gliederung)
    write(vdir / "index.html", page(vl(v), body, 2, [("Bände", "index.html"), (vl(v), "")]))


THREE = ('<script type="importmap">{"imports": {"three": "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js", '
         '"three/addons/": "https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"}}</script>')
D3 = '<script src="https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js"></script>'


def build_simmap(out: Path) -> int:
    """Map of the Abschiede and Herrschaft articles by similarity, 2D and 3D (ea_print.embmap, issue #1)."""
    src = config.OUT_DIR / "embed" / "map_referat.json"
    if not src.exists():
        return 0
    m = json.loads(src.read_text())
    write(out / "s" / "map" / "referat.json", json.dumps(m, ensure_ascii=False, separators=(",", ":")))
    body = ('<h1>Ähnlichkeit der Abschiede</h1>'
            '<p class="lead">Jeder Punkt ist ein Abschied oder ein Artikel der Herrschaftsangelegenheiten. Nahe beieinander liegen '
            'Texte mit ähnlichem Inhalt, nach maschinellen Einbettungen des Bearbeitertexts (qwen3-embedding-4b), mit UMAP auf '
            'zwei bzw. drei Dimensionen gebracht. Die Gruppen sind maschinell gebildet und nach ihren typischen Wörtern benannt. '
            'Ziehen und Mausrad: verschieben und zoomen; Klick (3D: Doppelklick) auf einen Punkt zeigt das Stück.</p>'
            '<div id="simmap" data-up="../"></div>'
            '<p class="meta">Die Achsen haben keine Bedeutung; nur Nähe zählt. «3D mit Zeitachse»: Lage aus der 2D-Karte, '
            f'Höhe = Jahr. Stand: {len(m["rows"])} Einheiten aus den bisher gegliederten Bänden.</p>')
    write(out / "s" / "aehnlichkeit.html", page("Ähnlichkeit der Abschiede", body, 1,
          [("Stückverzeichnis", "s/documents.html"), ("Ähnlichkeit", "")],
          head=D3 + THREE + f'<script type="module" src="../assets/simmap.js?v={BUILD}"></script>'))
    return len(m["rows"])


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
