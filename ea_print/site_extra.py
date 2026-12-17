"""Site pages «Verflechtung» (r/sankey.html), «Verweise» (s/verweise.html) and «Auswertung» (a/index.html), and the
SSRQ citations on the piece pages (cited_section). After ssrq_print.site (build_sankey, build_links, build_analysis).

Data: out/split, out/superindex (ea_print.superindex), out/verweise (ea_print.verweise), out/analysis (ea_print.analysis).
"""
from __future__ import annotations

import csv
import json
import re
import shutil
from collections import Counter, defaultdict
from functools import cache
from html import escape
from pathlib import Path

from . import config
from .site_register import data as reg_data, letter, piece_href, piece_label, vol_label
from .superindex import TYPES, jsonl
from .verweise import SSRQ_URL

D3 = ('<script src="https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js"></script>'
      '<script src="https://cdn.jsdelivr.net/npm/d3-sankey@0.12.3/dist/d3-sankey.min.js"></script>')
TYPE_DE = {"persons": "Personen", "families": "Familien", "places": "Orte", "orgs": "Körperschaften", "subjects": "Sachen"}
ORT_NORM = {"Lucern": "Luzern", "Ury": "Uri", "Rapperschwyl": "Rapperswil", "Rottweil": "Rotweil", "Konstanz": "Constanz",
            "Straßburg": "Strassburg", "Bünden": "Graubünden", "III Bünde": "Graubünden", "Drei Bünde": "Graubünden",
            "Obwalden": "Unterwalden", "Nidwalden": "Unterwalden", "Abt St. Gallen": "Abt von St. Gallen"}


def e(s) -> str:
    return escape(str(s or ""), quote=True)


@cache
def back_references() -> dict:
    d = config.OUT_DIR / "verweise"
    if (d / "ssrq.jsonl").exists() and not (d / "rueckverweise.json").exists():
        raise SystemExit("out/verweise is older than the back references: run python -m ea_print.verweise")
    return json.loads((d / "rueckverweise.json").read_text()) if (d / "rueckverweise.json").exists() else {}


def place_name(anchor: str | None) -> str:
    """The cited place within a piece: «Art. 43», «c», or the piece as a whole."""
    if not anchor:
        return ""
    return f"Art. {anchor[4:]}" if anchor.startswith("art-") else anchor.removeprefix("p-")


def cited_mark(pid: str, anchor: str | None) -> str:
    """Beside an article or letter: the way to the later note at the end of the page, if the SSRQ cite this place."""
    n = sum(1 for r in (back_references().get(pid) or {}).get("stueck", []) if anchor and r["anchor"] == anchor)
    if not n:
        return ""
    tip = f"Nachträglicher Hinweis: {n} {'Verweis' if n == 1 else 'Verweise'} der Rechtsquellen (SSRQ) auf diese Stelle"
    return f' <a class="rueck-marke" href="#rueck-{e(anchor)}" title="{tip}">↩ SSRQ{" " + str(n) if n > 1 else ""}</a>'


def cited_section(pid: str) -> str:
    """Last on a piece page (depth 3), set off from the edition: which pieces of the SSRQ print volumes cite this piece.
    A note of this website, made from the citations in the SSRQ; the printed Abschiede do not have it."""
    back = back_references().get(pid)
    if not back:
        return ""

    def li(r):
        raw = " · ".join(f"«{e(x)}»" for x in r["raw"])
        title = r["title"] if len(r["title"]) <= 160 else r["title"][:160].rsplit(" ", 1)[0] + " …"
        return (f'<li><a href="{SSRQ_URL}{e(r["page"])}">SSRQ {e(r["label"])} ↗</a>{" " + e(title) if title else ""} '
                f'<span class="meta">zitiert als {raw}</span></li>')

    sure, page = back["stueck"], back["seite"]
    body = ""
    if sure:
        groups: dict = {}
        for r in sure:
            groups.setdefault(r["anchor"], []).append(r)
        if list(groups) == [None]:
            body += f'<ul>{"".join(map(li, sure))}</ul>'
        else:
            rows = "".join((f'<dt id="rueck-{e(a)}"><a href="#{e(a)}">zu {e(place_name(a))}</a></dt>' if a else "<dt>zum Stück</dt>")
                           + f'<dd><ul>{"".join(map(li, g))}</ul></dd>' for a, g in groups.items())
            body += f'<dl class="sb">{rows}</dl>'
    if page:
        body += ('<h3>Nur über die Seite bestimmt</h3><p class="meta">Das Zitat führt auf eine Druckseite, auf der auch dieses Stück '
                 f'steht; ob dieses gemeint ist, lässt sich daraus nicht sicher sagen.</p><ul>{"".join(map(li, page))}</ul>')
    return ('<aside class="rueck" id="rueckverweise" aria-labelledby="rueck-titel">'
            '<p class="rueck-kopf"><b>Nachträglicher Hinweis</b> – nicht Teil der gedruckten Abschiede</p>'
            f'<h2 id="rueck-titel">{"Auf dieses Stück verweisen die Rechtsquellen" if sure else "Möglicher Verweis aus den Rechtsquellen"}</h2>'
            '<p class="meta">Für diese Website ergänzt: Stücke der gedruckten Bände der Sammlung Schweizerischer Rechtsquellen (SSRQ), '
            f'die auf diese Stelle der Abschiede verweisen. Maschinell aus den Zitaten gelesen.</p>{body}</aside>')


@cache
def same_text() -> dict[str, list[dict]]:
    """config/gleicher_text.tsv: the same charter or letter printed in another edition (SSRQ, Quellenwerk) or elsewhere
    in the Abschiede; found by shared word sequences, each pair compared. ziel: URL, or a piece id of the Abschiede."""
    out: dict[str, list[dict]] = {}
    for r in csv.DictReader((config.CONFIG_DIR / "gleicher_text.tsv").open(encoding="utf-8"), delimiter="\t"):
        out.setdefault(r["id"], []).append(r)
    return out


def same_text_row(pid: str) -> str:
    """On a piece page (depth 3): a line of the description that leads to the other print of the same text."""
    from .site_register import piece_href
    lis = []
    for r in same_text().get(pid, []):
        outside = r["ziel"].startswith("https://")
        url = r["ziel"] if outside else piece_href(r["ziel"], "../../../")
        lis.append(f'<li><a href="{e(url)}">{e(r["edition"])}{" ↗" if outside else ""}</a>: {e(r["titel"])} '
                   f'<span class="meta">({e(r["umfang"])})</span></li>')
    return f'<dt>Auch gedruckt in</dt><dd><ul>{"".join(lis)}</ul></dd>' if lis else ""


# ---------------------------------------------------------------- Verflechtung

def century(y) -> str:
    return f"{(int(y) - 1) // 100 + 1}. Jh." if y else "ohne Jahr"


def build_sankey(out: Path, page, write) -> int:
    """Envoy appearances: sending Ort -> meeting place (the 18 most frequent, the rest together) -> century."""
    rows = []
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for r in jsonl(path):
            for en in r.get("envoys") or []:
                o = ORT_NORM.get(en.get("ort") or "", en.get("ort") or "")
                if o:
                    rows.append((o, (r.get("place") or "").strip(" .") or "ohne Ort", r.get("year")))
    if not rows:
        return 0
    top_o = {o for o, _ in Counter(o for o, _, _ in rows).most_common(16)}
    top_p = {p for p, _ in Counter(p for _, p, _ in rows).most_common(18)}
    flows = Counter()
    for o, p, y in rows:
        a = o if o in top_o else "andere Orte"
        b = "in " + (p if p in top_p else "anderen Orten")
        flows[(a, b)] += 1
        flows[(b, century(y))] += 1
    write(out / "r" / "sankey.json", json.dumps({
        "heads": ["Ort der Gesandten", "Tagungsort", "Jahrhundert"],
        "flows": [[a, b, n] for (a, b), n in flows.items()]}, ensure_ascii=False))
    write(out / "r" / "sankey.html", page("Verflechtung", (
        '<h1>Verflechtung: Gesandte, Tagungsorte, Jahrhunderte</h1><p class="intro">Wer schickte Gesandte wohin, und wann? '
        'Jede Linie zählt Auftritte von Gesandten (' + f'{len(rows):,}'.replace(",", "'") + ' aus den Gesandtenlisten der Abschiede), vom Ort, den sie '
        'vertraten, zum Tagungsort und weiter zum Jahrhundert. Die kleineren Orte und Tagungsorte sind zusammengefasst. '
        'Ein Klick auf einen Strom öffnet das Gesandtenregister.</p><div id="sankey"></div>'
        '<p class="meta">Grundlage: Stückbeschreibungen (maschinell gegliedert); Ob- und Nidwalden als Unterwalden, '
        'Bünden als Graubünden zusammengefasst.</p>'), 1,
        [("Register", "r/index.html"), ("Verflechtung", "")], head=D3))
    return len(rows)


# ---------------------------------------------------------------- Verweise

def build_verweise(out: Path, page, write) -> dict:
    src = config.OUT_DIR / "verweise"
    inn, ss = jsonl(src / "intern.jsonl"), jsonl(src / "ssrq.jsonl")
    if not inn and not ss:
        return {}
    # SSRQ -> EA: matrix canton x Band, and the list
    bands = sorted({x["band"] for x in ss})
    roman = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII"}
    mat = Counter((x["ssrq_label"].split(" ")[0], x["band"]) for x in ss)      # «SG III/2, Nr. 55»
    kts = sorted({k for k, _ in mat}, key=lambda k: -sum(n for (a, _), n in mat.items() if a == k))
    mx = max(mat.values()) if mat else 1
    cell = lambda n: (f'<td style="background:rgba(210,25,56,{0.08 + 0.6 * n / mx:.2f})">{n}</td>' if n else "<td></td>")  # noqa: E731
    matrix = ('<table class="pieces"><thead><tr><th>SSRQ ↓ / EA →</th>' + "".join(f"<th>Bd. {roman[b]}</th>" for b in bands)
              + "<th>Σ</th></tr></thead><tbody>" + "".join(
                  f'<tr><td>{e(k)}</td>{"".join(cell(mat.get((k, b), 0)) for b in bands)}'
                  f'<td><b>{sum(mat.get((k, b), 0) for b in bands)}</b></td></tr>' for k in kts) + "</tbody></table>")
    lv = Counter(x["level"] for x in ss)
    LV = {"stueck": "Stück", "seite": "Seite", "band": "Band", "unklar": "unklar"}

    def target(x):
        if x["level"] == "stueck":
            return f'<a href="{e(piece_href(x["piece"] + ("#" + x["anchor"] if x.get("anchor") else ""), "../"))}">{e(piece_label(x["piece"]))}</a>'
        if x["level"] == "seite":
            return f'<a href="../v/{e(x["volume"])}/p.html#{x["page_index"]}">{e(vol_label(x["volume"]))} S. {e(x["page"])}</a>'
        if x["level"] == "band" and x.get("volume"):
            return f'<a href="../v/{e(x["volume"])}/index.html">{e(vol_label(x["volume"]))}</a>'
        return '<span class="meta">nicht auflösbar</span>'
    srows = "".join(f'<tr><td><a href="{SSRQ_URL}{e(x["ssrq_page"])}">{e(x["ssrq_label"])}</a> {e(x["ssrq_title"][:110])}</td>'
                    f'<td>{e(x["raw"])}</td><td>{target(x)}</td><td>{LV[x["level"]]}</td></tr>'
                    for x in sorted(ss, key=lambda x: (x["band"], x.get("volume") or "", x.get("page") or 0)))
    # inside the EA: volume -> volume
    im = Counter((x["from_volume"], x["to_volume"] or "–", x["kind"]) for x in inn)
    unres = sum(1 for x in inn if not x["to"])
    irows = "".join(f'<tr><td>{e(vol_label(a))}</td><td>{"Abschied → Herrschaftsteil" if k == "verweis" else "Herrschaftsartikel → Abschied"}</td>'
                    f'<td>{e(vol_label(b)) if b != "–" else "<span class=meta>nicht aufgelöst</span>"}</td><td>{n}</td></tr>'
                    for (a, b, k), n in sorted(im.items()))
    body = (
        '<h1>Verweise</h1><p class="intro">Zwei Arten von Verweisen: <b>innerhalb der Abschiede</b> (die Sammelverweise der '
        'Abschiede auf die Herrschaftsangelegenheiten und umgekehrt die Abschiede, die ein Herrschaftsartikel nennt) und '
        '<b>von den SSRQ-Druckbänden auf die Abschiede</b> (jede Zitierung «Eidg. Absch.», «Absch.», «EA» auf den Stückseiten '
        f'der <a href="{SSRQ_URL}index.html">SSRQ-Druckbände</a>); auf den Stückseiten der Abschiede stehen sie als «Nachträglicher '
        'Hinweis», abgesetzt von der Edition. Ebene: <b>Stück</b> = auf den Abschied (bzw. Artikel) '
        'aufgelöst, <b>Seite</b> = auf die Seite, <b>Band</b> = nur auf den Band, <b>unklar</b> = Angaben widersprechen sich.</p>'
        f'<h2>SSRQ → Abschiede</h2><p class="meta">{len(ss)} Zitierungen auf {len({x["ssrq_page"] for x in ss})} SSRQ-Stückseiten · '
        + " · ".join(f"{LV[k]}: {lv.get(k, 0)}" for k in ("stueck", "seite", "band", "unklar")) + '</p>'
        f'<h3>Nach Kanton der SSRQ und Band der Abschiede</h3>{matrix}'
        '<h3>Alle Zitierungen</h3><input class="filter" data-target="stab" placeholder="filtern: Kanton, Band, Ort, Titel …">'
        '<table class="pieces" id="stab"><thead><tr><th>SSRQ-Stück</th><th>Zitierung</th><th>Ziel in den Abschieden</th>'
        f'<th>Ebene</th></tr></thead><tbody>{srows}</tbody></table>'
        f'<h2>Innerhalb der Abschiede</h2><p class="meta">{len(inn)} Verweise, {len(inn) - unres} aufgelöst. Die einzelnen '
        'Verweise stehen auf den Stückseiten (Verhandlungen, «Verweise») und bei den Herrschaftsartikeln '
        '(«Abschied Nr. …», «verhandelt in …»).</p><table class="pieces"><thead><tr><th>von Band</th><th>Art</th>'
        f'<th>nach Band</th><th>Anzahl</th></tr></thead><tbody>{irows}</tbody></table>')
    write(out / "s" / "verweise.html", page("Verweise", body, 1, [("Verweise", "")]))
    return {"intern": len(inn), "ssrq": len(ss)}


# ---------------------------------------------------------------- Auswertung

def build_analysis(out: Path, page, write, build_stamp: str) -> int:
    src = config.OUT_DIR / "analysis"
    if not (src / "meta.json").exists():
        return 0
    shutil.copytree(src, out / "a", dirs_exist_ok=True)
    # register entries per piece page (view «Umfeld»)
    d = reg_data()
    from .site import piece_file
    pages, lab = {}, {}
    for pid, doc in d["docs"].items():
        cids = [c for typ in TYPES for c in (doc.get("register") or {}).get(typ, [])]
        if cids:
            pages[f'v/{doc["volume"]}/{piece_file(pid)}'] = cids
            for c in cids:
                cl = d["clusters"].get(c)
                if cl and c not in lab:
                    lab[c] = [cl["label"], f'r/{cl["_f"]}/{letter(cl["label"])}.html#{c}']
    write(out / "a" / "reg.json", json.dumps({"pages": pages, "lab": lab}, ensure_ascii=False, separators=(",", ":")))
    n = len(json.loads((src / "docs.json").read_text()))
    write(out / "a" / "index.html", page("Auswertung", (
        '<h1>Auswertung der Texte</h1><p class="intro">Häufigkeiten, Zeitverlauf, Kontexte und Umfeld von Wörtern in allen '
        + f'{n:,}'.replace(",", "'") + ' Abschieden und Herrschaftsteilen. Die Facetten links schränken alle Ansichten ein (Abschiede oder '
        'Herrschaftsartikel, Hauptband, Teilband, Zeitraum, Textteil); ein Klick auf ein Wort übernimmt es in die anderen '
        'Ansichten. Textteile: «Bericht der Bearbeiter» (das Referat), «Wortlaut der Quelle» (Zitate und Aktenstücke), Kopf, '
        'Gesandte, Anmerkungen. Grundlage ist der maschinell gelesene Text (Fehler möglich); «normalisiert» gleicht '
        'Schreibungen wie u/v, i/j/y oder Doppelkonsonanten aus.</p>' +
        '<div class="an" id="an"><aside class="an-facets" id="an-facets"><p class="meta">Lädt …</p></aside>'
        '<div class="an-main"><form class="an-q" id="an-q"><input id="an-term" type="search" '
        'placeholder="Wort(e), durch Komma getrennt, z. B. landvogt, zoll*" aria-label="Wörter"><button>Zeigen</button></form>'
        '<div class="an-grid">'
        '<section class="an-view" id="v1"><header><h2>Begriffe</h2><span class="an-modes" id="v1-modes"></span></header><div class="body"></div></section>'
        '<section class="an-view" id="v2"><header><h2>Zeitverlauf</h2></header><div class="body"></div></section>'
        '<section class="an-view wide" id="v3"><header><h2>Kontexte</h2><span id="v3-tools"></span></header><div class="body"></div></section>'
        '<section class="an-view wide" id="v4"><header><h2>Umfeld</h2></header><div class="body"></div></section>'
        '</div></div></div>'), 1, [("Auswertung", "")],
        head=D3 + f'<script defer src="../assets/analysis.js?v={build_stamp}"></script>'))
    return n
