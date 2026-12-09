"""Gazetteer: coordinates for the register's places and the meeting places of the Abschiede (after ssrq_print.places).

For every place cluster of the super-register (out/superindex/places.jsonl; monasteries and castles among the
organisations too), in this order:
  1. HLS     the cluster's own HLS link (links["hls"], status match): coordinates from the HLS title catalogue
             (data/hls_catalogue.jsonl), or — the HLS MCP gives 0/0 for many — from Wikidata via the HLS number
  2. KF      Königsfelden's place register (cached MCP answers in data/links.db): its loc-id, canton and HLS
             number; coordinates through the HLS number in Wikidata
  3. Wikidata a local gazetteer of places in Switzerland (municipalities, former municipalities, villages,
             hamlets, settlements, castles, monasteries) plus municipalities and towns of the border regions,
             with labels de/fr/it, canton and HLS number; fetched once (four small SPARQL queries — one big
             query times out) and cached in data/wikidata_places.json

Names are compared normalised (ssrq_print.superindex.norm), with qualifiers stripped ("Dorf", "Stadt", "Bez.") and
"jetzt X" in a description taken as the modern name. Candidates are disambiguated by the canton the description
names ("im Kt. Bern", "Bezirk Zofingen" → AG) and, weaker, by the canton of the volumes the place comes from.

  sicher          exact name, and the canton named in the description agrees (or an HLS/KF match)
  wahrscheinlich  exact name, clearly ahead of all others, canton only from the volume or not at all
  möglich         fuzzy name (old spelling), clearly ahead
  unresolved      several equally good candidates (kept in "candidates"), or nothing

Output: out/places/places.jsonl
  {cluster, kind, label, lat, lon, source, qid, hls_id, kf_id, canton, confidence, candidates}

EA has no HLS or Königsfelden links for places (yet): only the Wikidata gazetteer and config/place_fix.tsv. The
meeting places of the pieces (their «place») go through config/tagungsorte.tsv (old spelling -> name in the
gazetteer, or coordinates by hand for places beyond it: Paris, Wien, Turin …), else through the gazetteer.

Output: out/places/places.jsonl (register places) and out/places/tagungsorte.jsonl
  {place, n, name, lat, lon, qid, canton, confidence, cluster}

  python -m ea_print.places [--refresh-wikidata]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sqlite3
import time
from collections import Counter, defaultdict

import httpx
from rapidfuzz import fuzz, process

from . import config
from .superindex import norm

SPARQL = "https://query.wikidata.org/sparql"
UA = {"User-Agent": "ea-print-research/0.1 (register linking; batch, cached)", "Accept": "application/sparql-results+json"}
GAZ_PATH = config.ROOT / "data" / "wikidata_places.json"

# class -> (short name, preference when several places share a name)
CLASSES = {
    "Q70208": ("municipality", 6), "Q515": ("city", 6), "Q685309": ("former municipality", 4),
    "Q532": ("village", 3), "Q486972": ("settlement", 2), "Q5084": ("hamlet", 1), "Q3957": ("town", 5),
    "Q23413": ("castle", 2), "Q751708": ("castle", 2), "Q44613": ("monastery", 2), "Q160742": ("abbey", 2),
    "Q1549591": ("city", 5), "Q15078955": ("locality", 1), "Q39816": ("valley", 2), "Q82794": ("region", 1),
    # border regions
    "Q262166": ("municipality", 5), "Q667509": ("municipality", 5), "Q484170": ("municipality", 5),
    "Q747074": ("municipality", 5), "Q42744322": ("city", 5), "Q1187811": ("college town", 3),
    "WIDE": ("town abroad", 3),  # Q_WIDE: larger towns beyond the border box
    "Q253019": ("Ortsteil", 2), "Q116457956": ("village in Germany", 2),   # issue #9: small places across the border
}
COUNTRY = {"Q39": "CH", "Q183": "DE", "Q40": "AT", "Q142": "FR", "Q38": "IT", "Q347": "LI", "Q29": "ES", "Q55": "NL",
           "Q31": "BE", "Q145": "GB", "Q213": "CZ", "Q36": "PL", "Q28": "HU", "Q32": "LU"}

Q_CH = """SELECT ?item ?coord ?hls ?class ?nm WHERE {
  VALUES ?class { %s }
  ?item wdt:P31 ?class ; wdt:P17 wd:Q39 ; wdt:P625 ?coord .
  OPTIONAL { ?item wdt:P902 ?hls }
  ?item rdfs:label ?nm . FILTER(LANG(?nm) IN ("de","fr","it"))
}"""
Q_CANTON_OF = """SELECT ?item ?canton WHERE {
  ?canton wdt:P31 wd:Q23058 .
  { ?item wdt:P131 ?canton } UNION { ?item wdt:P131 ?d . ?d wdt:P131 ?canton }
  UNION { ?item wdt:P131 ?d . ?d wdt:P131 ?e . ?e wdt:P131 ?canton }
  ?item wdt:P17 wd:Q39 ; wdt:P625 [] .
}"""
Q_CANTONS = "SELECT ?canton ?iso WHERE { ?canton wdt:P31 wd:Q23058 ; wdt:P300 ?iso . }"
Q_BORDER = """SELECT ?item ?coord ?country ?class ?nm WHERE {
  VALUES ?class { wd:Q262166 wd:Q667509 wd:Q484170 wd:Q747074 wd:Q515 wd:Q532 wd:Q1549591 wd:Q42744322 wd:Q253019 wd:Q116457956 }
  VALUES ?country { wd:Q183 wd:Q40 wd:Q142 wd:Q38 wd:Q347 }
  ?item wdt:P31 ?class ; wdt:P17 ?country ; p:P625/psv:P625 [ wikibase:geoLatitude ?lat ; wikibase:geoLongitude ?lon ] ;
        wdt:P625 ?coord .
  FILTER(?lat > 45.4 && ?lat < 48.7 && ?lon > 5.4 && ?lon < 11.0)
  ?item rdfs:label ?nm . FILTER(LANG(?nm) IN ("de","fr","it"))
}"""

# the larger towns of Europe beyond the border box (imperial cities, courts, fairs): with their German names
Q_WIDE = """SELECT ?item ?coord ?country ?nm WHERE {
  VALUES ?class { wd:Q515 wd:Q1549591 wd:Q42744322 wd:Q22865 wd:Q747074 wd:Q484170 wd:Q262166 wd:Q667509 wd:Q200250 }
  VALUES ?country { wd:COUNTRY }
  ?item wdt:P17 ?country ; wdt:P31 ?class ; wdt:P1082 ?pop ;
        p:P625/psv:P625 [ wikibase:geoLatitude ?lat ; wikibase:geoLongitude ?lon ] ; wdt:P625 ?coord .
  FILTER(?pop > 15000 && ?lat > 36 && ?lat < 56 && ?lon > -10 && ?lon < 25)
  { ?item rdfs:label ?nm } UNION { ?item skos:altLabel ?nm }
  FILTER(LANG(?nm) = "de")
}"""

WIDE_COUNTRIES = ("Q183", "Q142", "Q38", "Q40", "Q29", "Q55", "Q31", "Q145", "Q213", "Q36", "Q28", "Q32")

# German (and Latin) names of the border places, which Wikidata often keeps only as aliases (Schlettstadt = Sélestat)
Q_BORDER_ALIAS = """SELECT ?item ?nm WHERE {
  VALUES ?class { wd:Q262166 wd:Q667509 wd:Q484170 wd:Q747074 wd:Q515 wd:Q1549591 wd:Q42744322 }
  VALUES ?country { wd:Q183 wd:Q40 wd:Q142 wd:Q38 wd:Q347 }
  ?item wdt:P31 ?class ; wdt:P17 ?country ; p:P625/psv:P625 [ wikibase:geoLatitude ?lat ; wikibase:geoLongitude ?lon ] .
  FILTER(?lat > 45.4 && ?lat < 48.7 && ?lon > 5.4 && ?lon < 11.0)
  ?item skos:altLabel ?nm . FILTER(LANG(?nm) IN ("de","la"))
}"""

CANTON_NAMES = {
    "AG": ["aargau", "argau"], "AI": ["appenzell innerrhoden"], "AR": ["appenzell ausserrhoden", "appenzell"],
    "BE": ["bern", "berne"], "BL": ["basel-land", "baselland", "basel-landschaft"], "BS": ["basel-stadt", "basel"],
    "FR": ["freiburg", "fribourg"], "GE": ["genf", "geneve", "genève"], "GL": ["glarus"],
    "GR": ["graubünden", "graubunden", "grisons", "bünden"], "JU": ["jura"], "LU": ["luzern", "lucerne"],
    "NE": ["neuenburg", "neuchâtel", "neuchatel"], "NW": ["nidwalden"], "OW": ["obwalden"],
    "SG": ["st. gallen", "s. gallen", "st.gallen", "sankt gallen", "st gallen"], "SH": ["schaffhausen"],
    "SO": ["solothurn", "soloturn"], "SZ": ["schwyz"], "TG": ["thurgau"], "TI": ["tessin", "ticino"],
    "UR": ["uri"], "VD": ["waadt", "vaud"], "VS": ["wallis", "valais"], "ZG": ["zug"], "ZH": ["zürich", "zurich"],
}
CANTON_RE = re.compile(r"\b(?:Kt\.?|Kanton|Kantons|canton|cant\.)\s+((?:St\.|S\.|Sankt)\s*[A-ZÄÖÜ][\wäöü-]+|[A-ZÄÖÜ][\wäöüè-]+)")
DISTRICT_RE = re.compile(r"\b(?:Bez\.?|Bezirk|Amt|Amtsbezirk|district|distr\.|Gemeinde|Gde\.?|Kirchgemeinde|"
                         r"Pfarrei|Kirchspiel|bei|nahe|près de|near)\s+([A-ZÄÖÜ][\wäöü-]+)")
NOW_RE = re.compile(r"\b(?:jetzt|heute|today|aujourd'hui|auj\.)\s+([A-ZÄÖÜ][\wäöüé-]+(?:\s+[A-ZÄÖÜ][\wäöü-]+)?)")
ABBR_RE = re.compile(r"\b(AG|AI|AR|BE|BL|BS|FR|GE|GL|GR|JU|LU|NE|NW|OW|SG|SH|SO|SZ|TG|TI|UR|VD|VS|ZG|ZH)\b")
QUAL = re.compile(r"\b(bad|dorf|stadt|städtchen|stadtchen|weiler|hof|bez|bezirk|kt|kanton|gde|gemeinde|amt|herrschaft|"
                  r"schloss|burg|kloster|stift|pfarrei|kirchspiel|das|die|der|den|dem|des|zu|ze|im|in|bei|ob|"
                  r"obere|untere|ober|unter|nieder|alt|neu)\b")
# not a point on the map: waters, field names, mountains — and cantons/regions that share a stem with a town
NOT_A_POINT = re.compile(r"\b(Fluß|Fluss|Bach|See|Flurname|Flur|Berg|Alp|Wald|Grenzlokalität|Strasse|Straße|Gasse|"
                         r"Landschaft|Gegend|Gebiet|rivière|ruisseau|lac|fiume|lago)\b", re.IGNORECASE)
REGION_RAW = ("Aargau", "Argau", "Thurgau", "Wallis", "Waadt", "Graubünden", "Tessin",
                                      "Ergöw", "Ärgew", "Elsass", "Elsaß", "Sundgau", "Breisgau", "Schwaben",
                                      "Burgund", "Savoyen", "Lombardei", "Eidgenossenschaft", "Toggenburg")
ORG_PLACE = re.compile(r"kloster|stift|abtei|propstei|schloss|burg|kartause|komturei|johanniter|deutschorden",
                       re.IGNORECASE)


# ---------------------------------------------------------------- Wikidata gazetteer

RAW_DIR = config.ROOT / "data" / "wikidata_raw"


def _sparql(name: str, q: str) -> list[dict]:
    """One query, cached under data/wikidata_raw/<name>.json. The public endpoint at times allows one request a
    minute (429) or cuts a large answer off: wait and retry."""
    cache = RAW_DIR / f"{name}.json"
    if cache.exists():
        try:
            return json.loads(cache.read_text())["results"]["bindings"]
        except (ValueError, KeyError):
            cache.unlink()
    for attempt in range(3):
        try:
            r = httpx.get(SPARQL, params={"query": q}, headers=UA, timeout=180)
        except httpx.TransportError:  # connection dropped mid-answer
            time.sleep(65 * (attempt + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(65 * (attempt + 1))
            continue
        r.raise_for_status()
        try:
            data = r.json()
        except ValueError:  # truncated answer
            time.sleep(65 * (attempt + 1))
            continue
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(r.text)
        time.sleep(15)  # stay well under the rate limit for the next query
        return data["results"]["bindings"]
    raise RuntimeError(f"Wikidata query {name} failed after 3 attempts")


def _qid(uri: str) -> str:
    return uri.rsplit("/", 1)[1]


def _point(wkt: str) -> tuple[float, float]:
    lon, lat = re.findall(r"-?\d+(?:\.\d+)?", wkt)[:2]
    return float(lat), float(lon)


def fetch_gazetteer() -> list[dict]:
    """Five small queries (one combined query times out on the public endpoint)."""
    iso = {_qid(b["canton"]["value"]): b["iso"]["value"].split("-")[1] for b in _sparql("cantons", Q_CANTONS)}
    canton_of: dict[str, set[str]] = defaultdict(set)
    for b in _sparql("canton_of", Q_CANTON_OF):
        c = iso.get(_qid(b["canton"]["value"]))
        if c:
            canton_of[_qid(b["item"]["value"])].add(c)
    items: dict[str, dict] = {}
    ch_classes = " ".join(f"wd:{q}" for q in CLASSES if q not in
                          ("Q262166", "Q667509", "Q484170", "Q747074", "Q42744322", "Q1187811", "WIDE"))
    # one query per class (all at once times out on the public endpoint), the border regions per country
    def _try(name: str, q: str) -> list[dict]:
        try:
            return _sparql(name, q)
        except RuntimeError as ex:               # one class too large for the endpoint (hamlets): without it
            print(f"gazetteer: {ex}; skipped", flush=True)
            return []
    ch_rows = [b for q in ch_classes.split() for b in _try(f"ch_{q[3:]}", Q_CH % q)]
    border_rows = [b for c in ("Q183", "Q40", "Q142", "Q38", "Q347")
                   for b in _try(f"border_{c}", Q_BORDER.replace("VALUES ?country { wd:Q183 wd:Q40 wd:Q142 wd:Q38 wd:Q347 }",
                                                                    f"VALUES ?country {{ wd:{c} }}"))]
    wide_rows = [{**b, "class": {"value": "x/WIDE"}} for c in WIDE_COUNTRIES
                 for b in _try(f"wide_{c}", Q_WIDE.replace("COUNTRY", c))]
    for b in ch_rows + border_rows + wide_rows:
        q = _qid(b["item"]["value"])
        it = items.setdefault(q, {"qid": q, "names": [], "classes": [], "hls": None,
                                  "country": COUNTRY.get(_qid(b["country"]["value"]), "?") if "country" in b else "CH"})
        it["lat"], it["lon"] = _point(b["coord"]["value"])
        nm = b["nm"]["value"]
        if nm not in it["names"]:
            it["names"].append(nm)
        cls = _qid(b["class"]["value"]) if "class" in b else "Q262166"
        if cls not in it["classes"]:
            it["classes"].append(cls)
        if b.get("hls"):
            it["hls"] = b["hls"]["value"]
    for b in [x for c in ("Q183", "Q40", "Q142", "Q38", "Q347") for x in _try(
            f"border_alias_{c}", Q_BORDER_ALIAS.replace("VALUES ?country { wd:Q183 wd:Q40 wd:Q142 wd:Q38 wd:Q347 }",
                                                         f"VALUES ?country {{ wd:{c} }}"))]:
        it = items.get(_qid(b["item"]["value"]))
        if it is not None and b["nm"]["value"] not in it["names"]:
            it["names"].append(b["nm"]["value"])
    for q, it in items.items():
        cs = sorted(canton_of.get(q, []))
        it["canton"] = cs[0] if len(cs) == 1 else (None if not cs else "/".join(cs))
    out = list(items.values())
    GAZ_PATH.parent.mkdir(parents=True, exist_ok=True)
    GAZ_PATH.write_text(json.dumps(out, ensure_ascii=False))
    return out


def load_gazetteer(refresh: bool = False) -> list[dict]:
    if refresh:
        for f in RAW_DIR.glob("*.json") if RAW_DIR.exists() else []:
            f.unlink()
    if refresh or not GAZ_PATH.exists():
        return fetch_gazetteer()
    return json.loads(GAZ_PATH.read_text())


def name_key(s: str) -> str:
    """Normalised name without qualifiers and without the canton suffix Wikidata adds ("Buchs AG")."""
    s = re.sub(r"\((?:[A-Z]{2}|[^)]*\b(?:Kanton|canton)\b[^)]*)\)", " ", s)
    s = re.sub(r"\s+(AG|AI|AR|BE|BL|BS|FR|GE|GL|GR|JU|LU|NE|NW|OW|SG|SH|SO|SZ|TG|TI|UR|VD|VS|ZG|ZH)$", "", s.strip())
    n = norm(s)
    return re.sub(r"\s+", " ", QUAL.sub(" ", n)).strip() or n


class Gazetteer:
    def __init__(self, items: list[dict]):
        self.items = {it["qid"]: it for it in items}
        self.by_key: dict[str, list[str]] = defaultdict(list)
        self.by_hls: dict[str, str] = {}
        self.base: dict[str, list[str]] = defaultdict(list)  # "wangen" for "Wangen an der Aare"
        for it in items:
            for nm in it["names"]:
                k = name_key(nm)
                for kk in {k, k.replace(" ", "")}:
                    if kk and it["qid"] not in self.by_key[kk]:
                        self.by_key[kk].append(it["qid"])
                b = re.split(r"\s(?:an|am|bei|ob|im|in|sur|sous|près|pres|presso|sul|sulla)\s", nm, maxsplit=1)[0]
                bk = name_key(b)
                if bk and bk != k and it["qid"] not in self.base[bk]:
                    self.base[bk].append(it["qid"])
            if it.get("hls"):
                self.by_hls[str(it["hls"]).lstrip("0")] = it["qid"]
        self.keys = list(self.by_key)
        pts = defaultdict(list)  # canton -> its places: the centroid stands for the canton
        for it in items:
            if it.get("canton") and it.get("lat") is not None:
                pts[it["canton"]].append(it)
        self.centroid = {c: {"lat": sum(i["lat"] for i in xs) / len(xs), "lon": sum(i["lon"] for i in xs) / len(xs)}
                         for c, xs in pts.items()}

    def lookup(self, key: str, fuzzy: bool) -> list[tuple[str, float]]:
        """(qid, name score) for one normalised name."""
        hits = [(q, 100.0) for q in self.by_key.get(key, [])] or [(q, 100.0) for q in self.by_key.get(key.replace(" ", ""), [])]
        hits += [(q, 97.0) for q in self.base.get(key, []) if all(q != h for h, _ in hits)]
        if hits:
            return hits
        if not fuzzy or len(key) < 5:
            return []
        out = []
        for k, sc, _ in process.extract(key, self.keys, scorer=fuzz.ratio, limit=5, score_cutoff=86):
            out += [(q, float(sc)) for q in self.by_key[k]]
        return out

    def canton_of_name(self, name: str) -> str | None:
        """Canton of a municipality/town of that name, if unambiguous (for "Bezirk Zofingen")."""
        cs = {self.items[q].get("canton") for q in self.by_key.get(name_key(name), [])
              if self.items[q].get("canton") and set(self.items[q]["classes"]) & {"Q70208", "Q515", "Q1549591"}}
        return cs.pop() if len(cs) == 1 else None


# ---------------------------------------------------------------- hints from the register

def canton_hints(descriptions: list[str], gaz: Gazetteer) -> set[str]:
    out = set()
    text = " ".join(descriptions)
    for m in CANTON_RE.finditer(text):
        w = m.group(1).lower().replace("sankt", "st.").replace("s. gallen", "st. gallen")
        for code, names in CANTON_NAMES.items():
            if any(w.startswith(n) or n.startswith(w) for n in names if len(w) >= 3):
                out.add(code)
    for m in ABBR_RE.finditer(text):
        out.add(m.group(1))
    for m in DISTRICT_RE.finditer(text):
        c = gaz.canton_of_name(m.group(1))
        if c:
            out.add(c)
    return out


def candidate_names(cluster: dict) -> list[tuple[str, bool]]:
    """(normalised name, strong) — label and variants, the parts in brackets, "jetzt X" from the descriptions."""
    names: list[tuple[str, bool]] = []
    for d in cluster.get("descriptions") or []:
        for m in NOW_RE.finditer(d):
            names.append((name_key(m.group(1)), True))
    for raw in [cluster["label"], *cluster.get("variants", [])]:
        head = raw.split(",")[0]
        parts = [re.sub(r"\(.*?\)", " ", head), *re.findall(r"\(([^)]*)\)", head)]
        parts += [x for p in list(parts) for x in re.split(r"\s+(?:oder|od\.|ou|o)\s+", p)[1:]]
        parts = [re.split(r"\s+(?:oder|od\.|ou)\s+", p)[0] for p in parts[:1]] + parts[1:]
        for part in parts:
            k = name_key(part)
            if k and len(k) >= 3:
                names.append((k, False))
    seen, out = set(), []
    for k, strong in names:
        if k not in seen:
            seen.add(k)
            out.append((k, strong))
    return out


# ---------------------------------------------------------------- resolve

def kf_rows(cache: sqlite3.Connection | None, label: str) -> list[dict]:
    if cache is None:
        return []
    row = cache.execute("SELECT result FROM calls WHERE server='kf' AND tool='search_places' AND query=?",
                        (label,)).fetchone()
    return json.loads(row[0]) if row else []


def resolve(cluster: dict, gaz: Gazetteer, hls_cat: dict, kf_cache, vol_canton: dict) -> dict:
    out = {"cluster": cluster["id"], "kind": cluster.get("type", "place"), "label": cluster["label"],
           "lat": None, "lon": None, "source": None, "qid": None, "hls_id": None, "kf_id": None, "canton": None,
           "confidence": "unresolved", "candidates": []}
    hints = canton_hints(cluster.get("descriptions") or [], gaz)
    vcantons = {vol_canton.get(v) for v in cluster.get("volumes", []) if vol_canton.get(v)}
    links = cluster.get("links") or {}

    if cluster.get("xref"):  # «… s. Münze»: a reference to another headword, not a place (#27)
        out["note"] = "Verweis auf " + ", ".join(cluster["xref"])
        return out
    # 0. a field name (FN, Flurname): only within its commune, never through HLS/KF (their articles are villages)
    fn = field_name(cluster.get("descriptions") or [])
    if fn is not None:
        out["fieldname"] = True
        out["communes"] = fn
        if len(fn) != 1:
            out["note"] = ("Flurname ohne Gemeinde" if not fn else f"Flurname in mehreren Gemeinden ({', '.join(fn)})") \
                          + ": nicht verortet"
            return out
        hit = fieldname_point(cluster, fn[0], gaz)
        if hit:
            it = gaz.items[hit]
            out.update(lat=it["lat"], lon=it["lon"], source="wikidata", qid=hit, hls_id=it.get("hls"),
                       canton=it.get("canton"), confidence="wahrscheinlich")
        else:
            out["note"] = f"Flurname (Gde {fn[0]}): im Ortsverzeichnis nicht in dieser Gemeinde gefunden"
        return out

    def place_from_hls(num: str) -> dict | None:
        num = str(num).lstrip("0")
        q = gaz.by_hls.get(num)
        if q:
            it = gaz.items[q]
            return {"lat": it["lat"], "lon": it["lon"], "qid": q, "canton": it.get("canton")}
        art = hls_cat.get(num)
        if art and art.get("lat") and art.get("lon"):
            return {"lat": art["lat"], "lon": art["lon"], "qid": None, "canton": None}
        return None

    # 1. HLS link of the cluster: the link is fuzzy (old spellings), the coordinates must not be: an exact name is
    #    «sicher»; a near name only «wahrscheinlich», never a foreign state or region («Gamya» is not Gambia,
    #    «Burgund» not Burundi), and only near the volumes' cantons
    h = links.get("hls") or {}
    if h.get("status") == "match":
        hid = str(h["best"]["id"])
        p = place_from_hls(hid)
        verdict = hls_fit(cluster, hls_cat.get(hid.lstrip("0")) or h["best"], p, vcantons, gaz) if p else None
        if verdict == "sicher":
            out.update(p, source="hls", hls_id=hid.zfill(6), confidence=verdict)
            return out
        if verdict:  # a near name: the other sources by the register's own name first, the HLS article last
            rest = resolve({**cluster, "links": {k: v for k, v in links.items() if k != "hls"}}, gaz, hls_cat,
                           kf_cache, vol_canton)
            if rest["lat"] is not None:
                return rest
            out.update(p, source="hls", hls_id=hid.zfill(6), confidence="möglich")
            return out
        if p:
            out["note"] = f"HLS-Verknüpfung {hid.zfill(6)} ({h['best'].get('label') or h['best'].get('title')}) nicht verortet: Name weicht ab"
    # 2. Königsfelden (its own link, or the cached search for the label)
    k = links.get("kf") or {}
    kf_cands = [k["best"]] if k.get("status") == "match" else []
    rows = kf_rows(kf_cache, cluster["label"])
    exact = [r for r in rows if name_key(r.get("name_de") or "") == name_key(cluster["label"].split(",")[0])]
    if not kf_cands and exact:
        with_hls = [r for r in exact if r.get("hls_id")]
        if len(with_hls) == 1:  # KF lists a place twice at times (with and without HLS number): take the one with
            kf_cands = with_hls
    for r in kf_cands:
        kid = r.get("id")
        full = next((x for x in rows if x.get("id") == kid), r)
        if full.get("hls_id"):
            p = place_from_hls(full["hls_id"])
            if p:
                out.update(p, source="kf", kf_id=kid, hls_id=str(full["hls_id"]).zfill(6),
                           canton=p["canton"] or (full.get("region") or "").replace("CH-", "") or None,
                           confidence="sicher" if k.get("status") == "match" else "wahrscheinlich")
                return out
    # 3. Wikidata gazetteer
    if NOT_A_POINT.search(" ".join(cluster.get("descriptions") or [])) or \
            {k for k, _ in candidate_names(cluster)} & {name_key(n) for n in REGION_RAW}:
        out["confidence"] = "unresolved"
        out["note"] = "Gewässer, Flur, Gebiet oder Region"
        return out
    scored: dict[str, float] = {}
    for key, strong in candidate_names(cluster):
        for fuzzy in (False, True):
            hits = gaz.lookup(key, fuzzy)
            if hits:
                for q, sc in hits:
                    scored[q] = max(scored.get(q, 0), sc + (5 if strong else 0))
                break
    if not scored:
        out["confidence"] = "unresolved"
        return out
    ranked = []
    for q, name_sc in scored.items():
        it = gaz.items[q]
        cs = set((it.get("canton") or "").split("/")) - {""}
        s = name_sc
        if hints:
            s += 20 if cs & hints else -20
        elif vcantons:
            s += 12 if cs & vcantons else 0
        s += max((CLASSES.get(c, ("", 0))[1] for c in it["classes"]), default=0)
        if it.get("country") != "CH" and not hints:
            s -= 4
        ranked.append((s, name_sc, q, bool(cs & hints)))
    ranked.sort(reverse=True)
    merged = []  # candidates within 3 km of a better one are the same place (municipality and its castle)
    for r in ranked:
        it = gaz.items[r[2]]
        if not any(_km(it, gaz.items[m[2]]) < 3 for m in merged):
            merged.append(r)
    ranked = merged
    best_s, best_name, best_q, by_hint = ranked[0]

    def cls(q: str) -> int:
        return max((CLASSES.get(c, ("", 0))[1] for c in gaz.items[q]["classes"]), default=0)
    # a hamlet or locality of the same name (Pfyn TG has one, so have Maienfeld, Wartau, Thal) does not compete with
    # a municipality or town: the register names the place everyone knows (issue #9)
    rivals = [r for r in ranked[1:] if not (cls(best_q) >= 4 and cls(r[2]) <= 1)]
    lead = best_s - rivals[0][0] if rivals else 99
    out["candidates"] = [{"qid": q, "names": gaz.items[q]["names"][:3], "canton": gaz.items[q].get("canton"),
                          "score": round(s, 1)} for s, _, q, _ in ranked[:5]]
    if lead < 6 or best_s < 95:
        return out
    # the class bonus must not be what decides between two places of the same name in the same canton
    same = [r for r in rivals if r[1] >= best_name and gaz.items[r[2]].get("canton") == gaz.items[best_q].get("canton")]
    if same and lead < 10:
        return out
    it = gaz.items[best_q]
    # small entries (settlements, hamlets, localities, valleys, regions) share names with ordinary words and with
    # each other: only with a canton that agrees with the description or the volume
    minor = max((CLASSES.get(c, ("", 0))[1] for c in it["classes"]), default=0) <= 2
    ccs = set((it.get("canton") or "").split("/")) - {""}
    if minor and not (ccs & (hints or vcantons)):
        return out
    conf = "möglich" if best_name < 100 else ("sicher" if by_hint else "wahrscheinlich")
    out.update(lat=it["lat"], lon=it["lon"], source="wikidata", qid=best_q,
               hls_id=it.get("hls"), canton=it.get("canton"), confidence=conf, candidates=out["candidates"][1:3])
    return out


FN = re.compile(r"\bFN\b|Flurname", re.IGNORECASE)
FN_COMMUNE = re.compile(r"\b(?:Gden?|Gem|Gemeinde|Stadt|Bez|Bezirk)\.?\s+((?:[A-ZÄÖÜ][\wäöüéèà'-]+)(?:[ -](?:[a-zäöü]{1,3}[ -])?[A-ZÄÖÜ][\wäöüéèà'-]+)?"
                        r"(?:(?:\s+[A-Z]{2})?\s*(?:/|\bund\b|\bu\.)\s*[A-ZÄÖÜ][\wäöüéèà'-]+)*)")
FN_DIRECT = re.compile(r"\bFN\s*\(?\s*([A-ZÄÖÜ][\wäöüéèà'-]{2,})(?![\wäöü])")
CANTON_CODE = re.compile(r"\s+(?:AG|AI|AR|BE|BL|BS|FR|GE|GL|GR|JU|LU|NE|NW|OW|SG|SH|SO|SZ|TG|TI|UR|VD|VS|ZG|ZH)$")
FN_NOT_COMMUNE = {"Gde", "Gden", "Gemeinde", "Stadt", "Bez", "Bezirk", "Grenze", "Flurname"}
FN_RADIUS_KM = 5


def field_name(descriptions: list[str]) -> list[str] | None:
    """None if the entry is not (only) a field name; else the communes its descriptions name (FN Gde Vrin; FN (Gde
    Kesswil TG); FN Burgdorf; FN Gden Laax/Sevgein -> two)."""
    ds = [d for d in descriptions if d and d.strip()]
    if not ds or not all(FN.search(d) for d in ds):
        return None
    out = []
    for d in ds:
        found = [n for m in FN_COMMUNE.finditer(d) for n in re.split(r"(?:\s+[A-Z]{2})?\s*(?:/|\bund\b|\bu\.)\s*", m.group(1))]
        if not found:
            found = [m.group(1) for m in FN_DIRECT.finditer(d)]
        for n in found:
            n = CANTON_CODE.sub("", n.strip(" .,;()[]"))
            if n and n not in FN_NOT_COMMUNE and not re.fullmatch(r"[A-Z]{2}", n) and n not in out:  # «[Gde TG]»
                out.append(n)
    return out


def fieldname_point(cluster: dict, commune: str, gaz: "Gazetteer") -> str | None:
    """The gazetteer place of the field name's own name within FN_RADIUS_KM of its commune (one only), else None."""
    towns = [gaz.items[q] for q, sc in gaz.lookup(name_key(commune), fuzzy=False) if sc >= 100]
    if not towns:
        return None
    hits = set()
    for k, _strong in candidate_names(cluster):
        for q, sc in gaz.lookup(k, fuzzy=False):
            it = gaz.items[q]
            if sc >= 97 and any(_km(it, t) <= FN_RADIUS_KM for t in towns):
                hits.add(q)
    return hits.pop() if len(hits) == 1 else None


FAR_CLASS = re.compile(r"Staat \(Ausland\)|Kontinent|Gebiet \(Ausland\)")
FIX_TSV = config.CONFIG_DIR / "place_fix.tsv"
NEAR_KM = 350  # a place of a Swiss volume named only approximately: within this distance of the volume's canton


def hls_fit(cluster: dict, art: dict, p: dict, vcantons: set, gaz: "Gazetteer") -> str | None:
    """How far the HLS article's coordinates may be trusted for this cluster: «sicher» (same name), «wahrscheinlich»
    (near name, a place near the volumes' cantons), None (not used)."""
    title = re.sub(r",.*$", "", str(art.get("title") or art.get("label") or ""))
    tk = name_key(title)
    keys = [k for k, _ in candidate_names(cluster)]
    if FAR_CLASS.search(" ".join(art.get("lexical_class") or [])):
        # a foreign state or region: the headword itself must name it (a variant «Mäly» of Zurmühle is not Mali)
        keys = [name_key(re.split(r"[,(]", cluster["label"])[0])]
    keys += [re.sub(r"\s[adfi]$", "", k) for k in keys if re.search(r"\s[adfi]$", k)]  # «Florenz I», «Feldkirch A»
    if tk and any(k == tk or k.replace(" ", "") == tk.replace(" ", "") for k in keys):
        return "sicher"
    if FAR_CLASS.search(" ".join(art.get("lexical_class") or [])):
        return None
    if max((fuzz.ratio(k, tk) for k in keys), default=0) < 88:
        return None                      # «Heiti» -> «Bonstetten Vogtei»: the link came from elsewhere
    cents = [gaz.centroid[c] for c in vcantons if c in gaz.centroid]
    if cents and min(_km(p, c) for c in cents) > NEAR_KM:
        return None
    return "wahrscheinlich"


def load_fixes() -> dict[str, list[dict]]:
    """config/place_fix.tsv: label · lat · lon · qid · hls · note · volume — set by hand («-» for lat: no point on the
    map); with a volume, only for the clusters with lines from that volume («Ror» in AG I/1 is Rohr AG)."""
    if not FIX_TSV.exists():
        return {}
    out: dict[str, list[dict]] = {}
    with FIX_TSV.open() as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r.get("label"):
                out.setdefault(r["label"], []).append(r)
    return out


def fix_for(label: str, volumes: list[str], fixes: dict) -> dict | None:
    for f in fixes.get(label, []):
        if not (f.get("volume") or "").strip() or f["volume"].strip() in volumes:
            return f
    return None


def apply_fix(r: dict, fix: dict) -> None:
    if (fix.get("lat") or "").strip() in ("", "-"):
        r.update(lat=None, lon=None, confidence="unresolved")
    else:
        r.update(lat=float(fix["lat"]), lon=float(fix["lon"]), confidence="sicher")
    r.update(source="manuell", qid=fix.get("qid") or None, hls_id=fix.get("hls") or None, note=fix.get("note") or None)


def _km(a: dict, b: dict) -> float:
    dlat = (a["lat"] - b["lat"]) * 111.0
    dlon = (a["lon"] - b["lon"]) * 111.0 * math.cos(math.radians((a["lat"] + b["lat"]) / 2))
    return math.hypot(dlat, dlon)


# ---------------------------------------------------------------- meeting places of the pieces

TAGUNGSORTE_TSV = config.CONFIG_DIR / "tagungsorte.tsv"
HEAD_PLACE = re.compile(r"^\s*(?:\d+[a-z]?\.\s*)?(.+?)\.?\s*,?\s*1[2-8]\d\d\b")


def meeting_place(piece: dict) -> str:
    """The place of a piece; one cut short at «St.» ('St', 'Kloster St') completed from the heading ('St. Gallen.
    1452, …')."""
    p = (piece.get("place") or "").strip(" .")
    h = piece.get("heading") or []
    if p:
        for line in h[1:4]:
            m = HEAD_PLACE.match(line)
            if m and m.group(1).startswith(p + ".") and len(m.group(1)) < 40:
                return m.group(1).strip(" .")
    return p


def clean_place(p: str) -> str:
    """'Greyerz (?)' -> 'Greyerz', 'Zürich (zu den Predigern)' -> 'Zürich', 'Bern und Freiburg' -> 'Bern'"""
    p = re.sub(r"\([^)]*\)?", " ", p).strip(" .?")
    p = re.split(r"\s+(?:und|u\.|oder|an)\s+|,\s*", p)[0].strip(" .?")
    return re.sub(r"\s+", " ", p)


def load_tagungsorte() -> dict[str, dict]:
    if not TAGUNGSORTE_TSV.exists():
        return {}
    with TAGUNGSORTE_TSV.open() as fh:
        return {r["schreibung"]: r for r in csv.DictReader(fh, delimiter="\t") if r.get("schreibung")}


def best_point(name: str, gaz: "Gazetteer", fuzzy: bool = True) -> tuple[str | None, str]:
    """(qid, confidence) of a town of that name: exact before fuzzy, Swiss before foreign, larger before smaller"""
    k = name_key(name)
    for fz in (False, True) if fuzzy else (False,):
        hits = gaz.lookup(k, fz)
        if not hits:
            continue
        ranked = sorted(((sc + max((CLASSES.get(c, ("", 0))[1] for c in gaz.items[q]["classes"]), default=0)
                          + (3 if gaz.items[q].get("country") == "CH" else 0), sc, q) for q, sc in hits), reverse=True)
        best = ranked[0]
        rivals = [r for r in ranked[1:] if r[0] >= best[0] - 2 and _km(gaz.items[r[2]], gaz.items[best[2]]) > 5]
        conf = "möglich" if best[1] < 100 or rivals else "wahrscheinlich"
        return best[2], conf
    return None, "unresolved"


def resolve_tagungsorte(gaz: "Gazetteer") -> list[dict]:
    fix = load_tagungsorte()
    count: Counter = Counter()
    years: dict[str, list[int]] = defaultdict(list)
    for f in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for line in f.open():
            r = json.loads(line)
            p = meeting_place(r)
            if p:
                count[p] += 1
                if r.get("year"):
                    years[p].append(int(r["year"]))
    out = []
    for p, n in count.most_common():
        c = clean_place(p)
        row = {"place": p, "n": n, "name": c, "lat": None, "lon": None, "qid": None, "canton": None,
               "confidence": "unresolved", "years": [min(years[p]), max(years[p])] if years[p] else []}
        fx = fix.get(p) or fix.get(c)
        if fx and not (fx.get("lat") or "").strip() and (fix.get(fx["name"]) or {}).get("lat"):
            fx = {**fix[fx["name"]], "note": fx.get("note") or fix[fx["name"]].get("note")}
        if fx and fx["name"] == "-":
            row["note"] = fx.get("note") or "kein Ort"
        elif fx and (fx.get("lat") or "").strip():
            row.update(name=fx["name"], lat=float(fx["lat"]), lon=float(fx["lon"]), confidence="sicher",
                       source="manuell", note=fx.get("note") or None)
        else:
            q, conf = best_point(fx["name"] if fx else c, gaz)
            if q:
                it = gaz.items[q]
                row.update(name=fx["name"] if fx else c, lat=it["lat"], lon=it["lon"], qid=q, canton=it.get("canton"),
                           source="wikidata", confidence="sicher" if fx and conf == "wahrscheinlich" else conf)
        out.append(row)
    return out


# ---------------------------------------------------------------- EA: what the Abschiede themselves say

# subheadings of the register that ended up as place entries («Verhältnisse zu», «Zollsachen», «an Zürich»)
TOPIC = re.compile(r"^[\d(]|^[a-zäöü]|Verhältni|Angelegenheit|Bündni|Beziehung|Stellung|Verschiedenes|Kirchlich|"
                   r"sachen\b|Zusammenkunft|Verhandlung|Betheiligung|Partei|Einfluß|Mannschaft|Streit|Schiedspr|"
                   r"Briefe\b|Geistliche|Bischöfe|Reformation|Krieg|Contingent|Gesandt|Boten\b|Burgrecht|Erbeinung|"
                   r"Unruhen|Vermittl|Klagen|Märkte|Stifte und|^Orte$|Schirm|Besatzung|Disputation|Grundlasten|"
                   r"Sold|^Gebiet|Landesfagung|Bundesverh|Vertheidigung|überhaupt|Thätigkeit")
# states, lands and valleys: no point on the map
LANDS = {name_key(x) for x in (
    "Frankreich", "Oesterreich", "Österreich", "England", "Spanien", "Piemont", "Veltlin", "Livinen", "Eschenthal",
    "Savoyen", "Burgund", "Elsass", "Elsaß", "Schwaben", "Lombardei", "Italien", "Deutschland", "Reich",
    "Venedig, Republik", "Polen", "Ungarn", "Böhmen", "Holland", "Niederlande", "Portugal", "Schweden", "Dänemark",
    "Lothringen", "Tirol", "Bayern", "Württemberg", "Pfalz", "Sundgau", "Breisgau", "Hegau", "Klettgau", "Thurgau",
    "Aargau", "Rheinthal", "Toggenburg", "Gaster", "Wallis", "Graubünden", "Bünden", "Engadin", "Prätigau",
    "Freie Ämter", "Freiämter", "Sarganserland", "Maggiathal", "Mendrisio, Landvogtei", "Bleniothal", "Waldstätte",
    "Bodensee", "Rhein", "Linth", "Churpfalz", "Misox", "Großpolen", "Polnisch Preußen", "Preußen")}
# the Orte (Stände) by their chief town
STAND = {"uri": "Altdorf", "unterwalden": "Sarnen", "schwyz": "Schwyz", "glarus": "Glarus", "appenzell": "Appenzell",
         "zug": "Zug", "lucern": "Luzern", "luzern": "Luzern"}


def ea_head(label: str) -> str:
    """'Gallen, St., Stadt' -> 'St. Gallen'; 'Freiburg, Stand' -> 'Freiburg'; 'Lauis, Schloß und Herrschaft' -> 'Lauis'"""
    parts = [x.strip() for x in re.sub(r"\s*\([^)]*\)", "", label).split(",")]
    if len(parts) > 1 and re.fullmatch(r"(St|S|Sankt)\.?", parts[1]):
        return f"St. {parts[0]}"
    return re.sub(r"\s+(?:in|im|am|an der|bei)\s.*$", "", parts[0]) if parts[0] not in ("Freiburg in Uechtland",) else "Freiburg"


def ea_known(tag: list[dict]) -> dict[str, dict]:
    """name key -> point, from config/tagungsorte.tsv and the meeting places resolved from it or from Wikidata."""
    known: dict[str, dict] = {}
    for k, f in load_tagungsorte().items():  # the table itself: also places that are no meeting place (Vivis)
        if (f.get("lat") or "").strip():
            pt = {"name": f["name"], "lat": float(f["lat"]), "lon": float(f["lon"]), "qid": None, "canton": None}
            known[name_key(k)] = known[name_key(f["name"])] = pt
    for t in tag:  # a meeting place named often is good evidence even where the gazetteer hesitated (Brunnen)
        if t["lat"] is None or (t["confidence"] not in ("sicher", "wahrscheinlich") and t["n"] < 10):
            continue
        for nm in (t["place"], clean_place(t["place"]), t["name"]):
            known.setdefault(name_key(nm), t)
    for k, town in STAND.items():
        if name_key(town) in known:
            known[name_key(k)] = known[name_key(town)]
    return known


def ea_refine(rows: list[dict], known: dict[str, dict], gaz: "Gazetteer") -> Counter:
    """Places the gazetteer left open or put on a namesake: the Abschiede's own meeting places decide (Rapperswil SG,
    Biel BE, Freiburg i. Ü.); register subheadings and lands are marked, not placed."""
    n: Counter = Counter()
    for r in rows:
        if r.get("source") == "manuell" or r["confidence"] == "sicher":
            continue
        head = ea_head(r["label"])
        k = name_key(head)
        if r["lat"] is None and (TOPIC.search(r["label"]) or len(r["label"].split()) > 5):
            r["note"] = "Sachstichwort, kein Ort"
            n["topic"] += 1
            continue
        if k in LANDS or name_key(r["label"]) in LANDS:
            r.update(lat=None, lon=None, qid=None, confidence="unresolved", note="Land, Landschaft oder Tal")
            n["land"] += 1
            continue
        t = known.get(k)
        if not t:
            continue
        if r["lat"] is not None and _km(r, t) < 10:
            continue
        r.update(lat=t["lat"], lon=t["lon"], qid=t.get("qid"), canton=t.get("canton"), source="tagungsort",
                 confidence="wahrscheinlich", note=f"nach den Tagungsorten: {t['name']}")
        n["prior"] += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-wikidata", action="store_true")
    a = ap.parse_args()
    gaz = Gazetteer(load_gazetteer(a.refresh_wikidata))
    clusters = []
    for fname in ("places", "orgs"):
        f = config.OUT_DIR / "superindex" / f"{fname}.jsonl"
        if f.exists():
            for line in f.open():
                c = json.loads(line)
                if fname == "places" or ORG_PLACE.search(c["label"] + " " + " ".join(c.get("descriptions") or [])):
                    clusters.append(c)
    rows = [resolve(c, gaz, {}, None, {}) for c in clusters]
    tag = resolve_tagungsorte(gaz)
    print("ea_refine:", dict(ea_refine(rows, ea_known(tag), gaz)))
    fixes = load_fixes()
    for r, c in zip(rows, clusters):
        f = fix_for(r["label"], c.get("volumes") or [], fixes)
        if f:
            apply_fix(r, f)
    dst = config.OUT_DIR / "places"
    dst.mkdir(parents=True, exist_ok=True)
    with (dst / "places.jsonl").open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    st = Counter(r["confidence"] for r in rows)
    located = sum(1 for r in rows if r["lat"] is not None)
    print(f"places: {len(rows)} clusters, {located} with coordinates ({located / max(len(rows), 1):.0%}); "
          + ", ".join(f"{c} {n}" for c, n in sorted(st.items())))
    # meeting places, linked to the register place at the same point (the largest one)
    by_qid: dict[str, tuple[int, str]] = {}
    size = {c["id"]: len(c.get("refs") or []) for c in clusters}
    for r in rows:
        if r.get("qid") and r["confidence"] in ("sicher", "wahrscheinlich"):
            if size.get(r["cluster"], 0) > by_qid.get(r["qid"], (-1, ""))[0]:
                by_qid[r["qid"]] = (size.get(r["cluster"], 0), r["cluster"])
    for t in tag:
        if t.get("qid") in by_qid:
            t["cluster"] = by_qid[t["qid"]][1]
    with (dst / "tagungsorte.jsonl").open("w") as fh:
        for t in tag:
            fh.write(json.dumps(t, ensure_ascii=False) + "\n")
    pieces = sum(t["n"] for t in tag)
    onmap = sum(t["n"] for t in tag if t["lat"] is not None)
    print(f"tagungsorte: {len(tag)} spellings, {sum(1 for t in tag if t['lat'] is not None)} located; "
          f"pieces {onmap}/{pieces} ({onmap / max(pieces, 1):.0%}); "
          + ", ".join(f"{c} {n}" for c, n in sorted(Counter(t["confidence"] for t in tag).items())))


if __name__ == "__main__":
    main()
