"""Karte (k/karte.html), after ssrq_print's map and the St. Gallen Missiven (issue #3).

  k/tagungsorte.json   meeting places of the pieces, one point per place: [name, lat, lon, n, [y0, y1], conf,
                       [spellings], register link, {decade: n}]
  k/places.json        places of the registers with coordinates: [id, label, lat, lon, n pieces, [volumes], conf,
                       [y0, y1], register link]

Coordinates from ea_print.places (out/places/*.jsonl): the Wikidata gazetteer, config/tagungsorte.tsv and
config/place_fix.tsv. Without that output the page stays a placeholder.
"""
from __future__ import annotations

import json
import urllib.parse
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

from . import config
from .site_register import data, letter

LEAFLET = ('<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">'
           '<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>')


def _jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open()] if p.exists() else []


def build(out: Path, page, write) -> dict:
    from .site import e, num
    src = config.OUT_DIR / "places"
    tag, reg = _jsonl(src / "tagungsorte.jsonl"), _jsonl(src / "places.jsonl")
    if not tag and not reg:
        return {}
    d = data()
    clusters, docs = d["clusters"], d["docs"]
    doc_year = {k: x.get("year") for k, x in docs.items() if x.get("year")}

    def link(cid: str | None) -> str:
        c = clusters.get(cid or "")
        return f'r/{c["_f"]}/{letter(c["label"])}.html#{cid}' if c else ""

    # meeting places: spellings at the same point become one place
    years_of: dict[str, list[int]] = defaultdict(list)
    from .places import meeting_place
    for f in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for line in f.open():
            r = json.loads(line)
            p = meeting_place(r)
            if p and r.get("year"):
                years_of[p].append(int(r["year"]))
    pts: dict[tuple, dict] = {}
    unplaced = []
    for t in tag:
        if t["lat"] is None:
            unplaced.append(t)
            continue
        k = (round(t["lat"], 3), round(t["lon"], 3))
        g = pts.setdefault(k, {"name": t["name"], "lat": t["lat"], "lon": t["lon"], "n": 0, "spell": Counter(),
                               "conf": t["confidence"], "cluster": t.get("cluster"), "dec": Counter(), "ys": []})
        g["n"] += t["n"]
        g["spell"][t["place"]] += t["n"]
        g["cluster"] = g["cluster"] or t.get("cluster")
        if ["sicher", "wahrscheinlich", "möglich"].index(t["confidence"]) < ["sicher", "wahrscheinlich", "möglich"].index(g["conf"]):
            g["conf"] = t["confidence"]
        for y in years_of.get(t["place"], []):
            g["dec"][str(y // 10 * 10)] += 1
            g["ys"].append(y)
    tpts = sorted(pts.values(), key=lambda g: -g["n"])
    write(out / "k" / "tagungsorte.json", json.dumps(
        [[g["name"], round(g["lat"], 5), round(g["lon"], 5), g["n"], [min(g["ys"]), max(g["ys"])] if g["ys"] else [],
          g["conf"], [s for s, _ in g["spell"].most_common()], link(g["cluster"]), dict(g["dec"])] for g in tpts],
        ensure_ascii=False, separators=(",", ":")))

    # register places
    rpts = []
    for r in reg:
        if r["lat"] is None or r["confidence"] == "unresolved":
            continue
        c = clusters.get(r["cluster"])
        if not c:
            continue
        pcs = {p.split("#")[0] for x in c.get("refs") or [] for p in x.get("pieces") or []}
        for s in c.get("subs") or []:
            pcs |= {p.split("#")[0] for x in s.get("refs") or [] for p in x.get("pieces") or []}
        ys = sorted(doc_year[p] for p in pcs if p in doc_year)
        rpts.append([r["cluster"], c["label"], round(r["lat"], 5), round(r["lon"], 5), len(pcs), sorted(c.get("volumes") or []),
                     r["confidence"], [ys[0], ys[-1]] if ys else [], link(r["cluster"])])
    rpts.sort(key=lambda x: -x[4])
    write(out / "k" / "places.json", json.dumps(rpts, ensure_ascii=False, separators=(",", ":")))

    # common lordships as areas (ea_print.areas), with links into the register
    ar = src / "areas.geojson"
    areas = json.loads(ar.read_text()) if ar.exists() else {"type": "FeatureCollection", "features": []}
    for f in areas["features"]:
        f["properties"]["links"] = [link(c) for c in f["properties"]["clusters"]]
    write(out / "k" / "areas.geojson", json.dumps(areas, ensure_ascii=False, separators=(",", ":")))
    # lands and regions without a point: listed beside the map
    lands = []
    for r in reg:
        c = clusters.get(r["cluster"])
        if c and r["lat"] is None and (r.get("note") or "").startswith(("Land", "Gewässer")):
            nref = len(c.get("refs") or []) + sum(len(s.get("refs") or []) for s in c.get("subs") or [])
            lands.append((nref, c["label"], link(r["cluster"])))
    lands.sort(key=lambda x: -x[0])
    land_li = "".join(f'<li><a href="../{e(h)}">{e(lab)}</a> <span class="meta">{n}</span></li>' for n, lab, h in lands[:80] if h)

    nreg = sum(1 for r in reg if r.get("note") != "Sachstichwort, kein Ort")
    tn = sum(t["n"] for t in tag)
    tl = sum(g["n"] for g in tpts)
    chips = "".join(f'<li>{e(t["place"])} <span class="meta">{t["n"]}</span></li>'
                    for t in sorted(unplaced, key=lambda t: -t["n"]) if t["n"] >= 2)
    write(out / "k" / "karte.html", page("Karte", (
        '<h1>Karte</h1><p class="intro">Wo die Eidgenossen tagten und welche Orte die Register nennen. '
        '<b>Tagungsorte</b> sind die Orte der Abschiede (aus den Stückbeschreibungen; alte Schreibungen wie Lucern, '
        'Lauis, Luggarus oder Bellenz auf heutige Orte gebracht), die Kreisfläche zeigt die Zahl der Abschiede im '
        'gewählten Zeitraum. <b>Registerorte</b> sind die Orte der Register aller Bände, soweit sie sich über ein '
        'Ortsverzeichnis aus Wikidata identifizieren liessen; die Grösse zeigt die Zahl der zitierenden Stücke, blasse '
        'Kreise sind unsichere Zuordnungen. Ein Klick zeigt den Ort mit Link ins Register.</p>'
        '<div class="maptools"><label><input type="checkbox" id="mt-tag" checked> Tagungsorte</label> '
        '<label><input type="checkbox" id="mt-reg"> Registerorte</label> '
        '<label><input type="checkbox" id="mt-area" checked> Gemeine Herrschaften</label></div>'
        '<div class="ctl wide" id="myears"></div><div class="map" id="bigmap"></div>'
        f'<p class="meta">Tagungsorte: {len(tpts)} Orte mit {num(tl)} von {num(tn)} Abschieden mit Ortsangabe '
        f'({100 * tl / max(tn, 1):.0f} %); Registerorte: {num(len(rpts))} von {num(nreg)} Ortseinträgen verortet '
        f'(ohne {num(len(reg) - nreg)} Sachstichworte; Länder, Landschaften und Gewässer bleiben ohne Punkt). '
        'Wo das Ortsverzeichnis zwischen gleichnamigen Orten schwankt, entscheiden die Tagungsorte (Rapperswil SG, '
        'Biel BE, Freiburg i. Ü.); die Orte (Stände) stehen bei ihrem Hauptort. '
        'Grundlage: Wikidata (CC0), Karte © OpenStreetMap.</p>'
        + (f'<p class="meta"><b>Gemeine Herrschaften</b> ({len(areas["features"])}): gestrichelt, mit Herrschaft, regierenden '
           'Orten und Zeitraum. Ihre damaligen Grenzen gibt es nicht als freie Daten; die Flächen sind heutige Bezirke, die '
           'den Kern der Herrschaft decken (Umrisse © OpenStreetMap), eine Näherung zur Orientierung, nicht die historische '
           'Grenze.</p>' if areas["features"] else "")
        + (f'<h2>Länder, Landschaften und Gewässer</h2><p class="meta">Ohne Punkt auf der Karte; nach Zahl der '
           f'Registerverweise.</p><ul class="chips">{land_li}</ul>' if land_li else "")
        + (f'<h2>Tagungsorte ohne Koordinaten</h2><p class="meta">Gebiete (Wallis, Gaster, Rheinthal …), unklare und '
           f'selten genannte Orte; mindestens zwei Abschiede.</p><ul class="chips">{chips}</ul>' if chips else "")), 1,
        [("Karte", "")], head=LEAFLET))
    return {"tagungsorte": len(tpts), "tag_pieces": tl, "tag_all": tn, "registerorte": len(rpts), "register_all": nreg}


# ---------------------------------------------------------------- Orte (k/orte.html, issue #5)

ART = [("Tagsatzung", r"tagsatzung|gemein-?eidg"), ("Jahrrechnung", r"jahrrechnung|rechnungs"),
       ("Conferenz", r"conferenz|zusammenkunft|verhandlung"), ("Rechtstag", r"rechtstag|appellation|schied|richtung"),
       ("Vertrag", r"vertrag|bund\b|bündni|friede|vergleich|verkommni")]


def art_of(r: dict) -> str:
    """Kind of meeting from the piece's 'kind' or its heading: Tagsatzung, Jahrrechnung, Conferenz, Rechtstag,
    Vertrag; 'Tag' where the print names only place and date (Bd. 1–3)."""
    import re
    t = " ".join([r.get("kind") or ""] + (r.get("heading") or [])[1:3]).lower()
    return next((a for a, rx in ART if re.search(rx, t)), "Tag")


@cache
def place_groups() -> dict[str, dict]:
    """Spelling of a meeting place -> its place: spellings at the same point are one place (Lucern, Lucern (?),
    Lucern und Gersau); unplaced ones by their cleaned name. The place is named after its most frequent spelling's
    modern name."""
    from .places import clean_place
    tag = _jsonl(config.OUT_DIR / "places" / "tagungsorte.jsonl")
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for t in tag:
        k = (round(t["lat"], 3), round(t["lon"], 3)) if t["lat"] is not None else ("-", clean_place(t["place"]))
        groups[k].append(t)
    out = {}
    for k, ts in groups.items():
        best = max(ts, key=lambda t: t["n"])
        g = {"name": best["name"] if best["lat"] is not None else clean_place(best["place"]),
             "located": best["lat"] is not None, "conf": best["confidence"],
             "cluster": next((t.get("cluster") for t in sorted(ts, key=lambda t: -t["n"]) if t.get("cluster")), None),
             "note": best.get("note")}
        for t in ts:
            out[t["place"]] = g
    return out


@cache
def piece_place() -> dict[str, str]:
    """piece id -> the name of its meeting place (for the Stückverzeichnis facet)."""
    from .places import meeting_place
    groups = place_groups()
    res = {}
    for f in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for line in f.open():
            r = json.loads(line)
            p = meeting_place(r)
            if p and p in groups:
                res[r["id"]] = groups[p]["name"]
    return res


def _spark(dec: Counter, lo: int = 1240, hi: int = 1800, w: int = 168, h: int = 22) -> str:
    """Pieces per decade as a bar sparkline (inline SVG, colours from the page)."""
    n = (hi - lo) // 10
    bw = w / n
    top = max(dec.values()) if dec else 1
    bars = "".join(f'<rect x="{(d - lo) / 10 * bw:.1f}" y="{h - max(1, v / top * h):.1f}" width="{max(bw - .4, .8):.1f}" '
                   f'height="{max(1, v / top * h):.1f}"><title>{d}er: {v}</title></rect>'
                   for d, v in sorted(dec.items()) if lo <= d < hi)
    return f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Abschiede je Jahrzehnt">{bars}</svg>'


def build_orte(out: Path, page, write) -> dict:
    from .places import meeting_place
    from .site import e, num
    from .site_register import vol_label
    groups = place_groups()
    if not groups:
        return {}
    d = data()
    clusters = d["clusters"]

    def link(cid):
        c = clusters.get(cid or "")
        return f'../r/{c["_f"]}/{letter(c["label"])}.html#{cid}' if c else ""

    per: dict[str, dict] = {}
    vol_all, vol_none = Counter(), Counter()
    for f in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for line in f.open():
            r = json.loads(line)
            if r.get("part") not in ("edition", "beilagen", "anhang"):
                continue
            vol_all[f.stem] += 1
            p = meeting_place(r)
            if not p or p not in groups:
                vol_none[f.stem] += 1
                continue
            g = groups[p]
            x = per.setdefault(g["name"], {"g": g, "n": 0, "ys": [], "dec": Counter(), "art": Counter(),
                                           "spell": Counter(), "vols": Counter()})
            x["n"] += 1
            x["spell"][p] += 1
            x["art"][art_of(r)] += 1
            x["vols"][f.stem] += 1
            if r.get("year"):
                y = int(r["year"])
                x["ys"].append(y)
                x["dec"][y // 10 * 10] += 1
    rows = sorted(per.items(), key=lambda kv: -kv[1]["n"])
    total = sum(x["n"] for _, x in rows)

    def row(name, x):
        g = x["g"]
        ys = x["ys"]
        span = f"{min(ys)}–{max(ys)}" if ys else ""
        arts = ", ".join(f"{a} {n}" for a, n in x["art"].most_common(3))
        sp = [s for s, _ in x["spell"].most_common(6) if s != name]
        reg = link(g["cluster"])
        name_html = (f'<a href="{reg}">{e(name)}</a>' if reg else e(name)) + ("" if g["located"] else ' <span class="meta">(ohne Koordinaten)</span>')
        q = urllib.parse.quote(name)
        return (f'<tr><td data-v="{e(name)}">{name_html}</td><td class="num" data-v="{x["n"]}">'
                f'<a href="../s/documents.html#ort={q}">{num(x["n"])}</a></td>'
                f'<td data-v="{min(ys) if ys else 9999}">{span}</td><td>{_spark(x["dec"])}</td>'
                f'<td class="meta">{e(arts)}</td><td class="meta">{e(", ".join(sp))}</td></tr>')

    # heatmap: the 20 most frequent places by decade
    top = [kv for kv in rows if kv[1]["ys"]][:20]
    decs = list(range(1290, 1800, 10))
    peak = max((x["dec"][dd] for _, x in top for dd in decs), default=1)
    heat = ('<table class="heat"><thead><tr><th></th>' +
            "".join(f'<th>{dd if dd % 50 == 0 else ""}</th>' for dd in decs) + '</tr></thead><tbody>' +
            "".join(f'<tr><th>{e(n)}</th>' + "".join(
                f'<td style="--v:{(x["dec"][dd] / peak) ** .5:.3f}" title="{e(n)}, {dd}er: {x["dec"][dd]}"></td>' for dd in decs)
                + '</tr>' for n, x in top) + '</tbody></table>')

    nvol = "".join(f'<tr><td>{e(vol_label(v))}</td><td class="num">{num(vol_all[v])}</td><td class="num">{num(vol_none[v])}</td>'
                   f'<td class="num">{100 * vol_none[v] / max(vol_all[v], 1):.0f} %</td></tr>' for v in sorted(vol_all))
    body = (
        '<h1>Tagungsorte</h1><p class="intro">Wo die Eidgenossen zusammenkamen, wie oft und wann: die Orte der Abschiede aus '
        'den Stückbeschreibungen, alte Schreibungen (Lucern, Lauis, Luggarus, Bellenz) auf einen Ort gebracht. Die Zahl '
        'führt ins Stückverzeichnis, der Name ins Ortsregister; die Spalte Jahrzehnte zeigt die Abschiede je Jahrzehnt '
        '(1240–1800). Spaltenköpfe sortieren.</p>'
        f'<p class="links"><a href="karte.html">Karte</a><a href="#zeit">Zeitverlauf</a><a href="#ohne">Ohne Ort</a>'
        f'<a href="orte_pruefung.html">Prüfliste der Schreibungen</a></p>'
        f'<p class="meta">{len(rows)} Orte, {num(total)} Abschiede mit Ortsangabe.</p>'
        '<p><input class="filter" data-target="otab" placeholder="Filter: Ort, Schreibung, Art …"></p>'
        '<table class="pieces sortable" id="otab"><thead><tr><th>Ort</th><th>Abschiede</th><th>Zeitraum</th>'
        '<th>Jahrzehnte</th><th>Art der Versammlung</th><th>Schreibungen</th></tr></thead><tbody>'
        + "".join(row(n, x) for n, x in rows) + '</tbody></table>'
        '<h2 id="zeit">Zeitverlauf</h2><p class="meta">Die 20 häufigsten Tagungsorte, Abschiede je Jahrzehnt '
        '(je dunkler, desto mehr). Sichtbar wird die Wanderung der Tagsatzung: Lucern im 15. und 16., Baden vom 15. bis '
        'ins 18., Frauenfeld im 18. Jahrhundert; die ennetbirgischen Jahrrechnungen in Lugano (Lauis) und Locarno (Luggarus).</p>'
        f'<div class="heatwrap">{heat}</div>'
        '<h2 id="ohne">Ohne Ort</h2><p class="meta">Stücke (Abschiede, Beilagen, Anhang), deren Beschreibung keinen '
        'Tagungsort nennt oder deren Ort nicht bestimmt ist, je Band.</p>'
        '<table class="pieces"><thead><tr><th>Band</th><th>Stücke</th><th>ohne Ort</th><th>Anteil</th></tr></thead>'
        f'<tbody>{nvol}</tbody></table>')
    write(out / "k" / "orte.html", page("Tagungsorte", body, 1, [("Orte", "")]))

    # Prüfliste: every spelling with its place, uncertain ones first
    tag = _jsonl(config.OUT_DIR / "places" / "tagungsorte.jsonl")
    order = {"unresolved": 0, "möglich": 1, "wahrscheinlich": 2, "sicher": 3}
    tag.sort(key=lambda t: (order.get(t["confidence"], 0), -t["n"], t["place"]))
    prow = "".join(
        f'<tr><td>{e(t["place"])}</td><td class="num">{t["n"]}</td><td>{e(groups[t["place"]]["name"])}</td>'
        f'<td>{e(t["confidence"])}</td><td class="meta">{e(t.get("source") or "")} {e(t.get("note") or "")}</td></tr>'
        for t in tag)
    write(out / "k" / "orte_pruefung.html", page("Prüfliste der Tagungsorte", (
        '<h1>Prüfliste der Tagungsorte</h1><p class="intro">Alle Schreibungen der Tagungsorte mit dem Ort, dem sie '
        'zugeordnet sind, die unsicheren zuerst. Korrekturen in <code>config/tagungsorte.tsv</code> (Schreibung → Ort, '
        'Koordinaten; «-» für Gebiete).</p>'
        '<p><input class="filter" data-target="ptab2" placeholder="Filter …"></p>'
        '<table class="pieces sortable" id="ptab2"><thead><tr><th>Schreibung</th><th>Stücke</th><th>Ort</th>'
        f'<th>Sicherheit</th><th>Quelle</th></tr></thead><tbody>{prow}</tbody></table>'), 1,
        [("Orte", "k/orte.html"), ("Prüfliste", "")]))
    return {"orte": len(rows), "orte_pieces": total}
