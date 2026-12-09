"""The common lordships (Gemeine Herrschaften) as areas on the map (issue #9).

Their borders of the time are not freely available as data. Each lordship is drawn with today's districts that cover
its core (config/areas.tsv: Thurgau = canton, Grafschaft Baden = districts Baden and Zurzach, Lauis = district of
Lugano …), outlines from OpenStreetMap (Nominatim, simplified, cached in data/osm_areas/). The map says so: an
approximation for orientation, not the historical border.

  python -m ea_print.areas      # -> out/places/areas.geojson (after superindex)
"""
from __future__ import annotations

import csv
import json
import re
import time

import httpx

from . import config

TSV = config.CONFIG_DIR / "areas.tsv"
CACHE = config.ROOT / "data" / "osm_areas"
OUT = config.OUT_DIR / "places" / "areas.geojson"
UA = {"User-Agent": "ea-print-research/0.1 (map of the common lordships; cached)"}


def rows() -> list[dict]:
    with TSV.open() as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def outline(query: str, client: httpx.Client) -> dict | None:
    """The simplified outline of one district from Nominatim, cached; None when OSM has no area for the name."""
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / (re.sub(r"[^\w]+", "_", query).strip("_") + ".json")
    if not f.exists():
        r = client.get("https://nominatim.openstreetmap.org/search",
                       params={"q": query, "format": "jsonv2", "polygon_geojson": 1, "polygon_threshold": 0.002,
                               "limit": 3, "countrycodes": "ch"})
        r.raise_for_status()
        f.write_text(r.text)
        time.sleep(1.1)                       # Nominatim: at most one request a second
    hits = [h for h in json.loads(f.read_text())
            if (h.get("geojson") or {}).get("type") in ("Polygon", "MultiPolygon")]
    return hits[0]["geojson"] if hits else None


def polygons(geo: dict) -> list:
    return [geo["coordinates"]] if geo["type"] == "Polygon" else list(geo["coordinates"])


def main():
    sup = [json.loads(x) for x in (config.OUT_DIR / "superindex" / "places.jsonl").open()]
    feats = []
    with httpx.Client(timeout=60, headers=UA) as client:
        for r in rows():
            parts, missing = [], []
            for q in r["osm"].split("|"):
                g = outline(q, client)
                (parts.extend(polygons(g)) if g else missing.append(q))
            pat = re.compile(r["register"])
            hits = [c for c in sup if pat.search(c["label"])]
            refs = sum(len(c["refs"]) + sum(len(s["refs"]) for s in c["subs"]) for c in hits)
            if not parts:
                print(f"areas: no outline for {r['area']} ({', '.join(missing)})")
                continue
            feats.append({"type": "Feature", "geometry": {"type": "MultiPolygon", "coordinates": parts},
                          "properties": {"area": r["area"], "rulers": r["rulers"], "period": r["period"],
                                         "note": r["note"], "clusters": [c["id"] for c in sorted(hits, key=lambda c: -len(c["refs"]))][:12],
                                         "labels": [c["label"] for c in hits][:12], "refs": refs,
                                         "missing": missing}})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False,
                              separators=(",", ":")))
    print(f"areas: {len(feats)} of {len(rows())} lordships drawn, "
          f"{sum(f['properties']['refs'] for f in feats)} register references")


if __name__ == "__main__":
    main()
