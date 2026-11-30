"""Wikidata persons of the Confederation before 1830, for register persons without an HLS article.

  python -m ea_print.wikidata fetch      # once: SPARQL -> data/wikidata_persons.jsonl (cache, a few minutes)

Pool: humans who died 1300–1830 with citizenship Switzerland / Old Swiss Confederacy / Republic of Geneva, or a
place of birth in today's Switzerland, or an HLS id. Per person: label and aliases (de, fr, it, en), family name,
birth and death year, place of birth and its canton, HLS id, GND. Only ids, names and dates are kept (CC0).
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import httpx

from . import config

ENDPOINT = "https://query.wikidata.org/sparql"
UA = "ea-print-research/0.1 (register linking; batch, cached)"
CACHE = config.DATA_DIR / "wikidata_persons.jsonl"

QUERY = """
SELECT ?p ?label ?family ?birth ?death ?pobLabel ?cantonLabel ?hls ?gnd ?desc
       (GROUP_CONCAT(DISTINCT ?alias; separator="|") AS ?aliases) WHERE {
  { SELECT DISTINCT ?p WHERE {
      ?p wdt:P31 wd:Q5; wdt:P570 ?d .
      FILTER(YEAR(?d) >= %(lo)d && YEAR(?d) < %(hi)d)
      { VALUES ?c { wd:Q39 wd:Q435583 wd:Q23366230 } ?p wdt:P27 ?c }
      UNION { ?p wdt:P19/wdt:P17 wd:Q39 }
      UNION { ?p wdt:P902 [] }
  } }
  OPTIONAL { ?p rdfs:label ?label FILTER(LANG(?label) = "de") }
  OPTIONAL { ?p skos:altLabel ?alias FILTER(LANG(?alias) IN ("de", "fr", "it", "en")) }
  OPTIONAL { ?p wdt:P734/rdfs:label ?family FILTER(LANG(?family) IN ("de", "mul", "en")) }
  OPTIONAL { ?p wdt:P569 ?birth }
  OPTIONAL { ?p wdt:P570 ?death }
  OPTIONAL { ?p wdt:P19 ?pob . ?pob rdfs:label ?pobLabel FILTER(LANG(?pobLabel) = "de")
             OPTIONAL { ?pob wdt:P131* ?canton . ?canton wdt:P31 wd:Q23058 .
                        ?canton rdfs:label ?cantonLabel FILTER(LANG(?cantonLabel) = "de") } }
  OPTIONAL { ?p wdt:P902 ?hls }
  OPTIONAL { ?p wdt:P227 ?gnd }
  OPTIONAL { ?p schema:description ?desc FILTER(LANG(?desc) = "de") }
}
GROUP BY ?p ?label ?family ?birth ?death ?pobLabel ?cantonLabel ?hls ?gnd ?desc
"""


def _y(v: str | None) -> int | None:
    v = (v or "").lstrip("+")
    return int(v[:4]) if v[:4].isdigit() else None


def _block(cl: httpx.Client, lo: int, hi: int, pause: int) -> list[dict]:
    for attempt in range(8):
        try:
            r = cl.get(ENDPOINT, params={"query": QUERY % {"lo": lo, "hi": hi}})
        except httpx.TransportError:              # network gone for a moment: wait and retry
            time.sleep(pause * (attempt + 1))
            continue
        if r.status_code == 200:
            return r.json()["results"]["bindings"]
        if r.status_code not in (429, 503) and attempt >= 1:
            break                                 # a timeout (500/504) will not pass on retry
        time.sleep(int(r.headers.get("retry-after") or 0) or pause * (attempt + 1))
    raise RuntimeError(f"WDQS {lo}-{hi}: no answer")


def fetch(out: Path = CACHE, step: int = 100, pause: int = 65) -> int:
    """One query per `step` years of death, `pause` seconds apart (WDQS limits bulk clients, at times to 1/min).
    Each block is kept in out.parent/wikidata_blocks/ so that an interrupted fetch resumes."""
    rows: dict[str, dict] = {}
    parts = out.parent / "wikidata_blocks"
    parts.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=300, headers={"User-Agent": UA, "Accept": "application/sparql-results+json"}) as cl:
        for lo in range(1300, 1830, step):
            f = parts / f"{lo}.json"
            if f.exists():
                bindings = json.loads(f.read_text())
            else:
                hi = min(lo + step, 1830)
                try:
                    bindings = _block(cl, lo, hi, pause)
                except RuntimeError:              # too large for the timeout: in tens of years
                    bindings = []
                    for a in range(lo, hi, 10):
                        bindings += _block(cl, a, min(a + 10, hi), pause)
                        time.sleep(pause)
                f.write_text(json.dumps(bindings))
                time.sleep(pause)
            for b in bindings:
                g = lambda k: b.get(k, {}).get("value")  # noqa: E731
                qid = g("p").rsplit("/", 1)[1]
                x = rows.setdefault(qid, {"qid": qid, "label": g("label"), "aliases": set(), "family": set(),
                                          "birth": _y(g("birth")), "death": _y(g("death")), "pob": g("pobLabel"),
                                          "canton": g("cantonLabel"), "hls": g("hls"), "gnd": g("gnd"),
                                          "desc": g("desc")})
                x["aliases"] |= set(filter(None, (g("aliases") or "").split("|")))
                if g("family"):
                    x["family"].add(g("family"))
                for k in ("canton", "hls", "gnd", "pob", "desc"):
                    x[k] = x[k] or g(k if k in ("hls", "gnd", "desc") else k + "Label")
            print(f"{lo}-{lo + step}: {len(rows)}", flush=True)
    with out.open("w") as fh:
        for x in rows.values():
            fh.write(json.dumps(dict(x, aliases=sorted(x["aliases"]), family=sorted(x["family"])), ensure_ascii=False) + "\n")
    return len(rows)


def load(path: Path = CACHE) -> list[dict]:
    return [json.loads(line) for line in path.open()] if path.exists() else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch"])
    ap.parse_args()
    print(fetch())


if __name__ == "__main__":
    main()
