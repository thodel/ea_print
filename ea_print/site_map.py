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
from collections import Counter, defaultdict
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
        '<label><input type="checkbox" id="mt-reg"> Registerorte</label></div>'
        '<div class="ctl wide" id="myears"></div><div class="map" id="bigmap"></div>'
        f'<p class="meta">Tagungsorte: {len(tpts)} Orte mit {num(tl)} von {num(tn)} Abschieden mit Ortsangabe '
        f'({100 * tl / max(tn, 1):.0f} %); Registerorte: {num(len(rpts))} von {num(nreg)} Ortseinträgen verortet '
        f'(ohne {num(len(reg) - nreg)} Sachstichworte; Länder, Landschaften und Gewässer bleiben ohne Punkt). '
        'Wo das Ortsverzeichnis zwischen gleichnamigen Orten schwankt, entscheiden die Tagungsorte (Rapperswil SG, '
        'Biel BE, Freiburg i. Ü.); die Orte (Stände) stehen bei ihrem Hauptort. '
        'Grundlage: Wikidata (CC0), Karte © OpenStreetMap.</p>'
        + (f'<h2>Tagungsorte ohne Koordinaten</h2><p class="meta">Gebiete (Wallis, Gaster, Rheinthal …), unklare und '
           f'selten genannte Orte; mindestens zwei Abschiede.</p><ul class="chips">{chips}</ul>' if chips else "")), 1,
        [("Karte", "")], head=LEAFLET))
    return {"tagungsorte": len(tpts), "tag_pieces": tl, "tag_all": tn, "registerorte": len(rpts), "register_all": nreg}
