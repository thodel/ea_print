"""References to the journals on e-periodica (ea_print.eperiodica): the section on the piece page and s/zeitschriften.html.

The articles are in copyright: shown are author, title, journal, page and the citation itself, never a passage of the text.
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from functools import cache
from html import escape
from pathlib import Path

from . import config
from .site_register import piece_href, piece_label, vol_label
from .superindex import jsonl

URL = "https://www.e-periodica.ch/digbib/view?pid={}"
LEVEL = {"stueck": "Stück", "seite": "Seite", "band": "Band", "unklar": "unklar"}


def e(s) -> str:
    return escape(str(s or ""), quote=True)


@cache
def names() -> dict[str, tuple[str, str]]:
    return {r["uid"]: (r["name"], r["kurz"]) for r in csv.DictReader((config.CONFIG_DIR / "zeitschriften.tsv").open(encoding="utf-8"), delimiter="\t")}


@cache
def data() -> dict:
    d = config.OUT_DIR / "verweise"
    if not (d / "eperiodica.jsonl").exists():
        return {"art": {}, "cited": {}, "maybe": {}, "apparat": {}, "rows": []}
    art = {a["pid"]: a for a in jsonl(d / "eperiodica_artikel.jsonl")}
    rows = jsonl(d / "eperiodica.jsonl")
    cited, maybe, app = (defaultdict(lambda: defaultdict(list)) for _ in range(3))
    for r in rows:
        if r["level"] == "stueck":
            cited[r["piece"]][r["pid"]].append(r)
        elif r["level"] == "seite":
            for p in r["pieces"]:
                maybe[p][r["pid"]].append(r)
    for b in jsonl(d / "eperiodica_apparat.jsonl"):
        if b["pid"]:
            app[b["piece"]][b["pid"]].append(b)
    return {"art": art, "cited": cited, "maybe": maybe, "apparat": app, "rows": rows}


def people(a: dict) -> str:
    """«Oechsli, Wilhelm; Schiess, Traugott» -> «Wilhelm Oechsli, Traugott Schiess»."""
    s = a.get("authors")
    s = "; ".join(s) if isinstance(s, list) else s or ""
    return ", ".join(" ".join(reversed(x.strip().split(", ", 1))) for x in s.split(";") if x.strip() and x.strip() != "[s.n.]")


def where(a: dict) -> str:
    name = names().get(a["journal"], (a["journal"], ""))[0]
    vol = f' {a["volume"]}' if a.get("volume") and a["volume"] != a["year"] else ""
    lo, hi = a.get("page_first"), a.get("page_last")
    return f'{name}{vol} ({a["year"]})' + (f', S. {lo}' + (f'–{hi}' if hi and hi != lo else "") if lo else "")


def entry(a: dict) -> str:
    who, title = people(a), (a.get("title") or "ohne Titel").replace(" : ", ": ")
    title = title if len(title) <= 170 else title[:170].rsplit(" ", 1)[0] + " …"
    kind = " [Sammelbesprechung]" if a.get("kind") == "reviews" else ""
    return f'{e(who) + ": " if who else ""}<a href="{e(URL.format(a["pid"]))}">{e(title)} ↗</a>{kind}, {e(where(a))}'


def places(rows: list[dict], most: int = 6) -> str:
    """«S. 221: ‹Absch. II 100 d›» for the citations of one article."""
    seen = list(dict.fromkeys((r.get("page_article"), r["raw"]) for r in rows))
    out = " · ".join((f"S. {p}: " if p else "") + f"«{e(raw)}»" for p, raw in seen[:most])
    return out + (f" · und {len(seen) - most} weitere" if len(seen) > most else "")


def section(pid: str) -> str:
    """Last on a piece page (depth 3): the journals the apparatus names, and the articles that cite the piece."""
    d = data()
    app, sure, page = (d[k].get(pid) or {} for k in ("apparat", "cited", "maybe"))
    page = {k: v for k, v in page.items() if k not in sure}
    if not (app or sure or page):
        return ""
    art, body = d["art"], ""
    order = lambda g: sorted(g.items(), key=lambda x: (art[x[0]]["year"], x[0]))      # noqa: E731
    if app:
        lis = "".join(f'<li>{entry(art[p])} <span class="meta">in den Abschieden: {" · ".join(f"«{e(b["raw"])}»" for b in bs)}</span></li>' for p, bs in order(app))
        body += f'<h3>In diesem Stück angeführt</h3><ul>{lis}</ul>'
    if sure:
        lis = [f'<li>{entry(art[p])} <span class="meta">{places(rs)}</span></li>' for p, rs in order(sure)]
        body += '<h3>Führen dieses Stück an</h3><ul>' + "".join(lis[:12]) + "</ul>"
        if len(lis) > 12:
            body += f'<details><summary>{len(lis) - 12} weitere Aufsätze</summary><ul>{"".join(lis[12:])}</ul></details>'
    if page:
        lis = "".join(f'<li>{entry(art[p])} <span class="meta">{places(rs, 3)}</span></li>' for p, rs in order(page))
        n = len(page)
        body += (f'<details><summary>{n} {"Aufsatz führt" if n == 1 else "Aufsätze führen"} eine Druckseite an, auf der auch dieses Stück steht</summary>'
                 f'<p class="meta">Ob dieses Stück gemeint ist, lässt sich aus der Seitenzahl allein nicht sagen.</p><ul>{lis}</ul></details>')
    return ('<aside class="rueck" id="zeitschriften" aria-labelledby="zs-titel">'            # the frame of site_extra.cited_section
            '<p class="rueck-kopf"><b>Nachträglicher Hinweis</b> – nicht Teil der gedruckten Abschiede</p>'
            '<h2 id="zs-titel">In Zeitschriften (e-periodica)</h2>'
            f'<p class="meta">Für diese Website ergänzt, maschinell aus den Zitaten gelesen; <a href="../../../s/zeitschriften.html">mehr dazu</a>.</p>{body}</aside>')


def build(out: Path, page, write) -> dict:
    d = data()
    if not d["rows"]:
        return {}
    art, by = d["art"], defaultdict(list)
    for r in d["rows"]:
        by[r["pid"]].append(r)
    lv = Counter(r["level"] for r in d["rows"])

    def target(r: dict) -> str:
        tip = e(r["raw"])
        if r["level"] == "stueck":
            return f'<a href="{e(piece_href(r["piece"] + ("#" + r["anchor"] if r.get("anchor") else ""), "../"))}" title="{tip}">{e(piece_label(r["piece"]))}</a>'
        if r["level"] == "seite":
            return f'<a href="../v/{e(r["volume"])}/p.html#{r["page_index"]}" title="{tip}">{e(vol_label(r["volume"]))} S. {e(r["page"])}</a>'
        if r["level"] == "band" and r.get("volume"):
            return f'<a href="../v/{e(r["volume"])}/index.html" title="{tip}">{e(vol_label(r["volume"]))}</a>'
        return f'<span class="meta">{tip} (unklar)</span>'

    files = []
    rows = ""
    for pid, rs in sorted(by.items(), key=lambda x: (-len(x[1]), x[0])):
        tgt = list(dict.fromkeys(target(r) for r in sorted(rs, key=lambda r: r["at"])))
        if len(tgt) > 150:                                 # the long lists on a page of their own
            name = "zeitschrift-" + "".join(c if c.isalnum() else "-" for c in pid) + ".html"
            a = art[pid]
            write(out / "s" / name, page((a.get("title") or pid)[:80], f'<h1>{e(a.get("title"))}</h1><p class="intro">{entry(a)}</p>'
                  f'<p class="meta">{len(rs)} Zitate der Abschiede in der Reihenfolge des Aufsatzes; gleiche Ziele einmal.</p><p>{" · ".join(tgt)}</p>', 1,
                  [("Zeitschriften", "s/zeitschriften.html"), (people(a) or "Aufsatz", "")]))
            files.append(name)
            cell = f'<a href="{name}">{len(tgt)} Ziele</a>'
        else:
            cell = f'<details><summary>{len(tgt)} {"Ziel" if len(tgt) == 1 else "Ziele"}</summary>{" · ".join(tgt)}</details>' if len(tgt) > 3 else " · ".join(tgt)
        rows += f'<tr><td>{entry(art[pid])}</td><td>{len(rs)}</td><td>{cell}</td></tr>'
    per = Counter(r["pid"].split(":")[0] for r in d["rows"])
    arts = Counter(p.split(":")[0] for p in by)
    back = [(p, x, b) for p, g in d["apparat"].items() for x, bs in g.items() for b in bs]
    jrows = "".join(f'<tr><td>{e(names()[j][0])}</td><td>{arts[j]}</td><td>{n}</td></tr>' for j, n in per.most_common())
    brows = "".join(f'<tr><td><a href="{e(piece_href(p, "../"))}">{e(piece_label(p))}</a></td><td>{e(b["raw"])}</td><td>{entry(art[x])}</td></tr>'
                    for p, x, b in sorted(back, key=lambda t: t[0]))
    body = (
        '<h1>Zeitschriften</h1><p class="intro">Aufsätze in Schweizer Geschichtszeitschriften auf <a href="https://www.e-periodica.ch">e-periodica</a> '
        '(ETH-Bibliothek Zürich), die die Abschiede anführen, und umgekehrt die Zeitschriften, die der Apparat der Abschiede nennt. '
        'Ebene: <b>Stück</b> = auf den Abschied bestimmt, <b>Seite</b> = auf der Druckseite stehen mehrere Stücke, oder das Stück ist sehr lang, <b>Band</b> = ohne Seite und Nummer, '
        '<b>unklar</b> = die Angaben passen nicht zu den Bänden.</p>'
        f'<p class="meta">{len(d["rows"])} Zitate in {len(by)} Aufsätzen · ' + " · ".join(f"{LEVEL[k]}: {lv.get(k, 0)}" for k in LEVEL) +
        ' · Die Links führen auf den Anfang des Aufsatzes, die Seite steht daneben.</p>'
        '<p class="meta">Durchsucht wurden 70 484 Beiträge aus 36 Zeitschriften (1843–2026) in maschinell gelesenem Text. Lesefehler, '
        'ungewöhnliche Schreibungen und Zeitschriften ausserhalb dieser Auswahl fehlen. Die Aufsätze sind urheberrechtlich geschützt; gezeigt '
        'werden nur die bibliographischen Angaben und das Zitat.</p>'
        f'<h2>Nach Zeitschrift</h2><table class="pieces"><thead><tr><th>Zeitschrift</th><th>Aufsätze</th><th>Zitate</th></tr></thead><tbody>{jrows}</tbody></table>'
        '<h2>Aufsätze, die die Abschiede anführen</h2><input class="filter" data-target="ztab" placeholder="filtern: Name, Titel, Zeitschrift, Jahr …">'
        f'<table class="pieces" id="ztab"><thead><tr><th>Aufsatz</th><th>Zitate</th><th>Ziel in den Abschieden</th></tr></thead><tbody>{rows}</tbody></table>'
        f'<h2>Zeitschriften im Apparat der Abschiede</h2><p class="meta">{len(back)} Angaben mit Band und Seite (Geschichtsfreund, Archiv und Anzeiger '
        'für schweizerische Geschichte, Argovia).</p><table class="pieces"><thead><tr><th>Stück</th><th>Angabe</th><th>Aufsatz</th></tr></thead>'
        f'<tbody>{brows}</tbody></table>')
    write(out / "s" / "zeitschriften.html", page("Zeitschriften", body, 1, [("Zeitschriften", "")]))
    return {"articles": len(by), "citations": len(d["rows"]), "pages": len(files)}
