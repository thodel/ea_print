"""Faceted search over the register of all volumes (s/suche.html), as in ssrq_print, built for the browser:

  s/search/meta.json        number of records, labels of the facet values
  s/search/rec-<n>.json     records in chunks of 2,000: i id, t type, l label, v variants, d description, b volumes,
                            k Stände, y [first, last year of the citing pieces], a authority {source: "match"}, n
                            citing pieces, u link into the register page
  s/search/ix-<xy>.json     inverted index: normalised word -> record numbers, by the word's first two letters
  s/search/f/<facet>.json   facet value -> record numbers (delta-coded): t type, k Stand, b volume, a Normdaten,
                            e "Gesandter" (register person linked to the envoy lists)
  s/search/f/dec.json, n.json, y.json, alpha.json   decades, citing pieces, first year, alphabetical rank

Searched: label, variants, descriptions, Stand, and the names in HLS and Wikidata. The Gesandtenregister is searched
alongside (type "envoys"), with its Ort and years.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .site_register import TYPE_DE, data, letter
from .superindex import STAND_GROUPS, _tail, norm, stand_of

CHUNK = 2000


def _delta(ids) -> list[int]:
    out, prev = [], 0
    for x in sorted(ids):
        out.append(x - prev)
        prev = x
    return out


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)


def _stand_names() -> dict[str, str]:
    """Stand key -> display name (Luzern for 'lucern', Bünde for 'bunde')."""
    names = {k: forms[0] for k, forms in STAND_GROUPS}
    names.update(lucern="Luzern", bunde="Drei Bünde", mulhausen="Mülhausen")
    return names


def build_search(out: Path, page, write) -> int:
    d = data()
    clusters, envoys, docs = d["clusters"], d["envoys"], d["docs"]
    doc_year = {k: x.get("year") for k, x in docs.items() if x.get("year")}
    recs, words = [], defaultdict(lambda: defaultdict(set))
    dec = defaultdict(dict)

    def add(rec: dict, text: str, pieces: set[str]):
        i = len(recs)
        ys = sorted(doc_year[p] for p in pieces if p in doc_year)
        rec["y"] = [ys[0], ys[-1]] if ys else []
        rec["n"] = len(pieces)
        recs.append(rec)
        for w in set(norm(text).split()):
            if len(w) >= 2:
                words[w[:2]][w].add(i)
        per = Counter((y - 1000) // 10 for y in ys if 1000 <= y < 1910)
        for dd, n in per.items():
            dec[dd][i] = n

    for cid, c in clusters.items():
        pieces = {p.split("#")[0] for r in c.get("refs") or [] for p in r.get("pieces") or []}
        for s in c.get("subs") or []:
            pieces |= {p.split("#")[0] for r in s.get("refs") or [] for p in r.get("pieces") or []}
        st = {stand_of(r.get("ort") or "") for r in c.get("refs") or [] if r.get("ort")}
        if c["_f"] == "persons":
            st |= {stand_of((envoys.get(x["id"]) or {}).get("ort") or "") for x in c.get("envoys") or []}
            st.add(stand_of(_tail(c["label"])))
        st -= {None}
        a = c.get("authority") or {}
        auth = {k: "match" for k in ("hls", "ssrq", "kf", "gnd") if a.get(k)}
        if a.get("wikidata"):
            auth["wikidata"] = "match"
        names = [x.get("title") or "" for x in (a.get("hls"), a.get("wd")) if x]
        rec = {"i": cid, "t": c["_f"], "l": c["label"],
               "v": [x for x in c.get("variants") or [] if x != c["label"]][:8],
               "d": "; ".join(c.get("descriptions") or [])[:300], "b": sorted(c.get("volumes") or []),
               "k": sorted(st), "a": auth, "u": f'../r/{c["_f"]}/{letter(c["label"])}.html#{cid}'}
        if c.get("envoys"):
            rec["e"] = 1
        text = " ".join([c["label"], *(c.get("variants") or []), *(c.get("descriptions") or []),
                         *(s.get("label") or "" for s in c.get("subs") or []), *names])
        add(rec, text, pieces)
    for eid, en in envoys.items():
        pieces = {x["piece"] for x in en.get("appearances") or []}
        st = stand_of(en.get("ort") or "")
        rec = {"i": eid, "t": "envoys", "l": en["label"], "v": [x for x in en.get("variants") or [] if x != en["label"]][:4],
               "d": en.get("ort") or "", "b": sorted({x["volume"] for x in en.get("appearances") or []}),
               "k": [st] if st else [], "a": {}, "e": 1, "u": f'../r/gesandte/{letter(en["label"])}.html#{eid}'}
        add(rec, " ".join([en["label"], *(en.get("variants") or []), en.get("ort") or ""]), pieces)

    # records numbered by citing pieces (most first): a search without a word, sorted by citations, then lies in
    # the first record file; f/alpha.json keeps the alphabetical rank
    order = sorted(range(len(recs)), key=lambda i: (-recs[i]["n"], recs[i]["i"]))
    new = {old: k for k, old in enumerate(order)}
    recs = [recs[i] for i in order]
    words = {k: {w: {new[i] for i in ix} for w, ix in ws.items()} for k, ws in words.items()}
    dec = {k: {new[i]: n for i, n in v.items()} for k, v in dec.items()}

    sdir = out / "s" / "search"
    fac = {f: defaultdict(set) for f in "tkbae"}
    for i, r in enumerate(recs):
        fac["t"][r["t"]].add(i)
        for k in r["k"]:
            fac["k"][k].add(i)
        for b in r["b"]:
            fac["b"][b].add(i)
        for src in r["a"]:
            fac["a"][src].add(i)
        if r["t"] == "persons" and not r["a"]:
            fac["a"]["none"].add(i)
        if r.get("e"):
            fac["e"]["1"].add(i)
    for f, vals in fac.items():
        write(sdir / "f" / f"{f}.json", json.dumps({v: _delta(ix) for v, ix in vals.items() if ix},
                                                   ensure_ascii=False, separators=(",", ":")))
    write(sdir / "f" / "dec.json", json.dumps({str(k): [_delta(v), [v[i] for i in sorted(v)]] for k, v in dec.items()},
                                              separators=(",", ":")))
    write(sdir / "f" / "n.json", json.dumps([r["n"] for r in recs], separators=(",", ":")))
    write(sdir / "f" / "y.json", json.dumps([r["y"][0] if r["y"] else 0 for r in recs], separators=(",", ":")))
    rank = {i: k for k, i in enumerate(sorted(range(len(recs)), key=lambda i: (norm(recs[i]["l"]), recs[i]["t"])))}
    write(sdir / "f" / "alpha.json", json.dumps([rank[i] for i in range(len(recs))], separators=(",", ":")))
    for k in range(0, len(recs), CHUNK):
        write(sdir / f"rec-{k // CHUNK}.json", json.dumps(recs[k:k + CHUNK], ensure_ascii=False, separators=(",", ":")))
    for key, ws in words.items():
        write(sdir / f"ix-{_slug(key)}.json", json.dumps({w: sorted(ix) for w, ix in ws.items()}, separators=(",", ":")))
    spans = [r["y"] for r in recs if r["y"]]
    meta = {"n": len(recs), "chunk": CHUNK, "types": TYPE_DE, "cantons": _stand_names(),
            "years": [min(x[0] for x in spans), max(x[1] for x in spans)] if spans else [1245, 1798]}
    write(sdir / "meta.json", json.dumps(meta, ensure_ascii=False))
    write(out / "s" / "suche.html", page("Suche", (
        '<h1>Suche im Register</h1><p class="intro">Durchsucht werden die Register aller Bände (Personen, Familien, '
        'Orte, Körperschaften, Sachen) und das Gesandtenregister: Lemma, Schreibvarianten, Erläuterungen, Untereinträge '
        'und die Namen in HLS und Wikidata. Mehrere Wörter: alle müssen vorkommen; Wortanfänge genügen, alte '
        'Schreibungen werden angeglichen (ſ/s, v/u, y/i, w/u, th/t, Umlaute). Ohne Suchwort zeigen die Facetten das '
        'ganze Register; der Zeitraum gilt für die Jahre der Abschiede, in denen ein Eintrag vorkommt.</p>'
        '<form class="searchbar" id="sform"><input class="q" id="sq" type="search" name="q" '
        'placeholder="z. B. Erlach, Landfriede, Baden"><button type="submit">Suchen</button></form>'
        '<div class="facets" id="facets"></div><p class="hitcount" id="scount"></p><ul class="reg" id="shits"></ul>'
        '<p class="pages" id="spages"></p>'), 1, [("Suche", "")]))
    return len(recs)
