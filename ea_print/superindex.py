"""Stage 5b — merge the volume registers into one super-register, resolve page references to pieces, and build
the Gesandtenregister from the piece descriptions.

1. Coverage: the register printed in a volume covers that volume; in the second parts (EA_x_y_II) it covers both
   parts, whose pagination runs on (EA_6_2_I 2–1704, EA_6_2_II 1708–2628). EA_1_REG covers EA_1.
2. References: a printed page (or range, "f." = and the next page) resolves to the volume page (pb xml:id) and to
   every piece that spans it (out/split); in a Herrschaft piece also to the articles on that page (#art-N).
3. Clusters, per type: persons and envoys are clusters of full names (the family heading of the register is kept
   as "family"); for subjects, places and families the main entry is the cluster and the sub-entries are kept
   inside it ("subs", with their own references). Labels are compared normalised (ſ/s, v/u, i/j/y, ae/ä, case);
   rapidfuzz token_sort_ratio ≥ THRESH within the first three letters. Persons are not merged across more than
   60 years (years from the entry, else the period of the volume).
4. Gesandtenregister: every envoy of every piece (segment: envoys [{ort, name, amt}]) by normalised name + Ort;
   a gap of more than 30 years between two appearances starts a new person.

Output: out/superindex/{persons,families,places,orgs,subjects}.jsonl
          {"id", "type", "label", "variants", "descriptions", "family", "volumes", "years",
           "refs": [{"volume", "page", "pb", "pieces", "arts", "count", "indirect", "role", "year", "ort_no", "ort", "from"}],
           "subs": [{"label", "refs"}], "see": [...], "members": [register entry ids], "links": {}}
        out/superindex/envoys.jsonl
          {"id", "label", "ort", "variants", "aemter", "years", "appearances": [{"piece", "volume", "year", "date", "amt", "place"}]}
        out/superindex/documents.jsonl   every piece with the register clusters that cite it
        out/superindex/report.json       counts and the share of references resolved to a piece

  python -m ea_print.superindex [--thresh 92]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from rapidfuzz import fuzz

from . import config
from .register import ORT_LEGEND

TYPES = {"person": "persons", "family": "families", "place": "places", "org": "orgs", "subject": "subjects"}
YEAR = re.compile(r"\b(1[0-8]\d\d)\b")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").replace("ſ", "s").replace("ß", "ss")).lower()
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("v", "u").replace("j", "i").replace("y", "i").replace("w", "u")
    s = re.sub(r"(ae|oe|ue)", lambda m: m.group(0)[0], s)
    s = s.replace("th", "t").replace("ck", "k")
    s = re.sub(r"[^a-z ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def clean(label: str) -> str:
    return re.sub(r"\s+", " ", (label or "").replace("ſ", "s")).strip().rstrip(".,;:").strip()


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.open()] if path.exists() else []


def covers(volume: str) -> list[str]:
    if volume == "EA_1_REG":
        return ["EA_1"]
    if volume.endswith("_II"):
        return [volume[:-1], volume]
    return [volume]


def periods() -> dict[str, tuple[int, int]]:
    out = {}
    for r in csv.DictReader(config.VOLUMES_TSV.open(), delimiter="\t"):
        a, b = (int(x) for x in r["period"].split("-"))
        out[r["volume"]] = (a, b)
    return out


class Resolver:
    """printed page of a register's volume -> volume page and pieces."""

    def __init__(self, volume: str):
        self.pages: dict[str, list[dict]] = defaultdict(list)
        for vol in covers(volume):
            sp = config.STRUCTURE_DIR / f"{vol}.json"
            if not sp.exists():
                continue
            pm = json.loads(sp.read_text())["page_map"]
            by_idx = {}
            for p in pm:
                if p.get("printed") and p["kind"] not in ("front", "cover", "register", "corrigenda"):
                    by_idx[p["pdf"]] = p["printed"]
                    self.pages[p["printed"]].append({"volume": vol, "pb": f"{vol}_p{p['pdf'] + 1:04d}",
                                                      "pieces": [], "arts": []})
            for r in jsonl(config.OUT_DIR / "split" / f"{vol}.jsonl"):
                for idx in r["pages"]:
                    n = by_idx.get(idx)
                    for slot in self.pages.get(n, []):
                        if slot["volume"] == vol and r["id"] not in slot["pieces"]:
                            slot["pieces"].append(r["id"])
                for a in r.get("articles") or []:
                    try:
                        n = by_idx.get(int(a["pb"].rsplit("_p", 1)[1]) - 1)
                    except (KeyError, ValueError, AttributeError, IndexError):
                        continue
                    for slot in self.pages.get(n, []):
                        if slot["volume"] == vol:
                            slot["arts"].append(f"{r['id']}#art-{a['no']}")

    def resolve(self, ref: dict) -> dict:
        page = int(ref["page"])
        last = int(ref["to"]) if ref.get("to") else page + (1 if ref.get("f") == "f" else 2 if ref.get("f") == "ff" else 0)
        last = min(last, page + 30)
        vol = pb = None
        pieces, arts = [], []
        for n in range(page, last + 1):
            for slot in self.pages.get(str(n), []):
                vol, pb = (vol, pb) if vol else (slot["volume"], slot["pb"])
                pieces += [p for p in slot["pieces"] if p not in pieces]
                if n == page:
                    arts += slot["arts"]
        out = {"volume": vol, "pb": pb, "pieces": pieces, "arts": arts[:5]}
        for k in ("page", "to", "f", "count", "indirect", "role", "year", "ort_no"):
            if ref.get(k):
                out[k] = ref[k]
        if ref.get("ort_no") in ORT_LEGEND:
            out["ort"] = ORT_LEGEND[ref["ort_no"]]
        return out


def ref_years(e: dict) -> list[int]:
    ys = [int(y) for d in e.get("dates") or [] for y in YEAR.findall(str(d))]
    ys += [int(r["year"]) for r in e.get("refs") or [] if r.get("year")]
    return ys or [int(y) for y in YEAR.findall(e.get("description") or "")]


def cid(typ: str, key: str) -> str:
    return typ[:3] + "-" + hashlib.sha1(f"{typ}|{key}".encode()).hexdigest()[:10]


def build_clusters(entries: list[dict], per: dict, thresh: int) -> dict[str, list[dict]]:
    """entries carry resolved refs; returns {type: [cluster]}."""
    groups: dict[tuple, dict] = {}
    order: list[tuple] = []
    for e in entries:
        typ = e["type"]
        if typ == "envoy":
            typ = "person"
        if typ not in TYPES:
            typ = "subject"
        lab = clean(e["lemma"])
        if not lab or re.fullmatch(r"[A-ZÄÖÜ]", lab):
            continue
        if typ == "person":
            root, sub = lab, None
            # the family heading of the person register; under a place ("Thurgau > Landvögte") it is not a family
            fam = clean((e.get("parent") or "").split(" > ")[0]) or None if "Person" in (e.get("section") or "") else None
        else:
            chain = [clean(x) for x in (e.get("parent") or "").split(" > ") if clean(x)]
            root = chain[0] if chain else lab
            sub = " › ".join(chain[1:] + [lab]) if chain else None
            fam = None
        ys = ref_years(e)
        a, b = per.get(e["volume"].replace("_REG", ""), (0, 9999))
        span = (min(ys), max(ys)) if ys else (a, b)
        key = (typ, norm(root), e["volume"])
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"type": typ, "label": root, "variants": {root}, "descriptions": [], "family": fam,
                               "volumes": {e["volume"]}, "span": list(span), "refs": [], "subs": {}, "see": [],
                               "members": []}
            order.append(key)
        g["members"].append(e["id"])
        g["see"] += [s for s in e.get("see") or [] if s and s not in g["see"]]
        if sub:
            g["subs"].setdefault(sub, []).extend(e["refs"])
        else:
            g["refs"] += e["refs"]
            if e.get("description") and e["description"] not in g["descriptions"]:
                g["descriptions"].append(e["description"])
        g["span"] = [min(g["span"][0], span[0]), max(g["span"][1], span[1])]

    # merge the per-volume groups across volumes
    out: dict[str, list[dict]] = defaultdict(list)
    blocks: dict[tuple, list[dict]] = defaultdict(list)
    for key in order:
        g = groups[key]
        n = norm(g["label"])
        hit = None
        for c in blocks[(g["type"], n[:3])]:
            if c["_n"] == n or fuzz.token_sort_ratio(c["_n"], n) >= thresh:
                if g["type"] == "person" and (g["span"][0] - c["span"][1] > 60 or c["span"][0] - g["span"][1] > 60):
                    continue
                hit = c
                break
        if hit is None:
            hit = dict(g, _n=n, variants=set(g["variants"]), volumes=set(g["volumes"]),
                       subs={k: list(v) for k, v in g["subs"].items()})
            hit["id"] = cid(g["type"], f"{n}|{g['span'][0]}" if g["type"] == "person" else n)
            blocks[(g["type"], n[:3])].append(hit)
            out[g["type"]].append(hit)
            continue
        hit["variants"] |= g["variants"]
        hit["volumes"] |= g["volumes"]
        hit["refs"] += g["refs"]
        hit["members"] += g["members"]
        hit["descriptions"] += [d for d in g["descriptions"] if d not in hit["descriptions"]]
        hit["see"] += [s for s in g["see"] if s not in hit["see"]]
        hit["span"] = [min(hit["span"][0], g["span"][0]), max(hit["span"][1], g["span"][1])]
        for k, v in g["subs"].items():
            hit["subs"].setdefault(k, []).extend(v)
    for typ, cl in out.items():
        for c in cl:
            c.pop("_n", None)
            c["variants"] = sorted(c["variants"])
            c["volumes"] = sorted(c["volumes"])
            c["years"] = c.pop("span")
            c["subs"] = [{"label": k, "refs": v} for k, v in c["subs"].items()]
            c["links"] = {}
        cl.sort(key=lambda c: norm(c["label"]))
    return out


PARTICLES = {"von", "vom", "zum", "zur", "zu", "de", "di", "della", "am", "im", "auf", "an", "uf"}


def inverted(name: str) -> str:
    """'Ludwig Thaddäus Weber' -> 'Weber, Ludwig Thaddäus'; 'Hans Rudolf von Erlach' -> 'Erlach, Hans Rudolf von'.
    The piece descriptions give envoys as forenames + family name; the register sorts by family name."""
    t = name.split()
    if len(t) < 2 or "," in name:
        return name
    for i in range(1, len(t) - 1):
        if t[i].lower() in PARTICLES:
            return f"{' '.join(t[i + 1:])}, {' '.join(t[:i])} {' '.join(t[i:i + 1])}".strip()
    return f"{t[-1]}, {' '.join(t[:-1])}"


def envoy_register(per: dict) -> list[dict]:
    rows = defaultdict(list)
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for r in jsonl(path):
            for i, en in enumerate(r.get("envoys") or []):
                name = clean(en.get("name") or "")
                if not name or len(name) < 3:
                    continue
                ort = clean(en.get("ort") or "") or None
                y = r.get("year") or per.get(r["volume"], (None,))[0]
                rows[(norm(name), norm(ort or ""))].append(
                    {"piece": r["id"], "volume": r["volume"], "year": y, "date": r.get("date_text"),
                     "amt": en.get("amt"), "place": r.get("place"), "i": i, "_name": name, "_ort": ort})
    out = []
    for (n, o), apps in rows.items():
        apps.sort(key=lambda a: (a["year"] or 0, a["piece"]))
        runs, cur = [], [apps[0]]
        for a in apps[1:]:
            if a["year"] and cur[-1]["year"] and a["year"] - cur[-1]["year"] > 30:
                runs.append(cur)
                cur = [a]
            else:
                cur.append(a)
        runs.append(cur)
        for run in runs:
            names = Counter(a["_name"] for a in run)
            ys = [a["year"] for a in run if a["year"]]
            out.append({"id": cid("envoy", f"{n}|{o}|{ys[0] if ys else ''}"),
                        "label": inverted(names.most_common(1)[0][0]),
                        "ort": run[0]["_ort"], "variants": sorted(names), "years": [min(ys), max(ys)] if ys else None,
                        "aemter": sorted({a["amt"] for a in run if a.get("amt")}),
                        "appearances": [{k: v for k, v in a.items() if not k.startswith("_")} for a in run]})
    out.sort(key=lambda c: (norm(c["label"]), c["years"] or [0]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--thresh", type=int, default=92)
    a = ap.parse_args()
    per = periods()
    dst = config.OUT_DIR / "superindex"
    dst.mkdir(parents=True, exist_ok=True)
    entries, stats = [], defaultdict(Counter)
    for path in sorted((config.OUT_DIR / "index").glob("*.jsonl")):
        res = Resolver(path.stem)
        for e in jsonl(path):
            rr = []
            for r in e.get("refs") or []:
                x = res.resolve(r)
                rr.append(x)
                stats[path.stem]["refs"] += 1
                stats[path.stem]["page"] += bool(x["volume"])
                stats[path.stem]["piece"] += bool(x["pieces"])
            entries.append(dict(e, refs=rr))
            stats[path.stem]["entries"] += 1
    clusters = build_clusters(entries, per, a.thresh)

    cited = defaultdict(lambda: defaultdict(list))
    for typ, cl in clusters.items():
        for c in cl:
            for r in c["refs"] + [r for s in c["subs"] for r in s["refs"]]:
                for p in r.get("pieces") or []:
                    if c["id"] not in cited[p][typ]:
                        cited[p][typ].append(c["id"])
        with (dst / f"{TYPES[typ]}.jsonl").open("w") as fh:
            for c in cl:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    for typ, fname in TYPES.items():
        if typ not in clusters:
            (dst / f"{fname}.jsonl").write_text("")

    envoys = envoy_register(per)
    by_piece_env: dict[str, dict[int, str]] = defaultdict(dict)
    with (dst / "envoys.jsonl").open("w") as fh:
        for c in envoys:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
            for ap_ in c["appearances"]:
                by_piece_env[ap_["piece"]][ap_["i"]] = c["id"]

    ndocs = 0
    with (dst / "documents.jsonl").open("w") as fh:
        for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
            for r in jsonl(path):
                title = r.get("kind") or (r.get("section") if r["part"] in ("herrschaft", "schirmort") else None) \
                    or " ".join(r.get("heading") or [])[:160]
                fh.write(json.dumps({"id": r["id"], "volume": r["volume"], "part": r["part"], "no": r["no"],
                                     "sub": r.get("sub"), "year": r.get("year"), "date": r.get("date_text"),
                                     "place": r.get("place"), "title": title, "printed": (r.get("printed") or [None])[0],
                                     "register": cited.get(r["id"], {}),
                                     "envoys": [by_piece_env[r["id"]].get(i) for i in range(len(r.get("envoys") or []))]},
                                    ensure_ascii=False) + "\n")
                ndocs += 1

    rep = {"volumes": {v: dict(s, piece_share=round(s["piece"] / s["refs"], 3) if s["refs"] else None)
                       for v, s in stats.items()},
           "clusters": {TYPES[t]: len(c) for t, c in clusters.items()},
           "envoys": len(envoys), "envoy_appearances": sum(len(c["appearances"]) for c in envoys), "documents": ndocs}
    (dst / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
