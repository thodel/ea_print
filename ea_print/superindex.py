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
          {"id", "type", "label", "variants", "descriptions", "family", "volumes", "years", "cited" (persons),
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
from functools import cache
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
        if volume == "EA_1_REG":                         # the register of 1864 cites the first edition (1839)
            self._concordance()
            return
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

    def _concordance(self):
        """1839 page ('17', 'R:XX') -> the EA_1 pieces of the Abschiede and Beilagen on it (ea_print.edition1839);
        the page break given is the first page of the first piece in Bd. 1 of 1874."""
        from . import edition1839
        first = {r["id"]: r["pages"][0] for r in jsonl(config.OUT_DIR / "split" / "EA_1.jsonl") if r.get("pages")}
        for page, pieces in edition1839.load()["pages"].items():
            if pieces:
                self.pages[page].append({"volume": "EA_1", "pb": f"EA_1_p{first.get(pieces[0], 0) + 1:04d}",
                                         "pieces": list(pieces), "arts": []})

    def resolve(self, ref: dict) -> dict:
        if str(ref["page"]).startswith("R:"):           # a Roman page: the Beilagen of 1839
            slot = (self.pages.get(ref["page"]) or [{}])[0]
            out = {"volume": slot.get("volume"), "pb": slot.get("pb"), "pieces": list(slot.get("pieces") or []),
                   "arts": []}
            for k in ("page", "count", "role", "year"):
                if ref.get(k):
                    out[k] = ref[k]
            return out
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


def entry_type(e: dict) -> str:
    """The type of a register entry, where the reading model's type contradicts the register section:
    in the lists of envoys (Bd. 5/2, 6/1, 6/2: 'Verzeichnis der Gesandten', 'Verzeichniß') every name is a person
    (the model often typed them 'place' or 'envoy'), only a bare Stand heading stays a place; a top entry of the
    person register is a person, not a subject ('Karl V.', 'Karl III., Herzog von Savoyen')."""
    typ = e["type"]
    sec = (e.get("section") or "").lower()
    lab = clean(e["lemma"])
    if typ == "envoy":
        return "person"
    if "gesandt" in sec or sec.startswith("verzeichni"):
        if typ == "place" and (STAND_HEAD.fullmatch(lab) or (stand_of(lab) and "," not in lab and len(lab.split()) <= 3)):
            return "place"                                 # 'Bern.', 'St. Gallen, Abtei.', 'Abt von St. Gallen'
        return "person" if typ in ("place", "subject") else typ
    if "person" in sec and typ == "subject" and not e.get("parent") and PERSON_FORM.match(lab):
        return "person"
    return typ if typ in TYPES else "subject"


STAND_HEAD = re.compile(r"(?i)(?:abt|bischof|stadt|landschaft) (?:von|zu) [\w. ]+|[\w. ]+, (?:abtei|stadt|bischof|"
                        r"landschaft|stift|gotteshaus)\.?")
TITLES = (r"(?:Herzog|Herzoge|Herzöge|Herzogin|König|Könige|Königin|Kaiser|Kaiserin|Päpste|Papst|Graf|Grafen|Gräfin|"
          r"Markgraf|Markgrafen|Erzherzog|Erzherzoge|Fürst|Fürsten|Kurfürst|Kurfürsten|Pfalzgrafen|Freiherr|Bischof|"
          r"Bischöfe|Abt|Äbte|Aebte|Äbtissin|Aebtissin|Priore?|Pröpste|Nuntien|Dr\.)")
# a person in the person register: 'Karl V.', 'Karl III., Herzog von Savoyen', 'Constanz, Bischöfe',
# 'Reichenbach, Dr. Wilhelm'; not 'Verhältniß zu …', 'Band 7, Abth. I.', 'Meyer, Geschlecht.', 'Türken'
PERSON_FORM = re.compile(rf"(?!Krieg|Verh|Bezieh)[A-ZÄÖÜ][\wäöüß'-]+ [IVX]+\.(?:,.*)?|[A-ZÄÖÜ][\wäöüß.' -]+, (?:St\., )?{TITLES}\b.*")


def register_fixes(path: Path | None = None) -> dict[str, dict]:
    """Corrections by hand (config/register_fixes.tsv): entry id -> lemma, type, parent (empty: none). For lines
    the reading model got wrong, e.g. ditto marks ('„ „ Bern.' under 'Lombard, Hans, Basel.') taken as sub-entries."""
    path = path or config.CONFIG_DIR / "register_fixes.tsv"
    if not path.exists():
        return {}
    out = {}
    for r in csv.DictReader(path.open(), delimiter="\t"):
        fx = {k: r[k] for k in ("lemma", "type") if r.get(k)}
        fx["parent"] = r.get("parent") or None
        out[r["id"]] = fx
    return out


def register_same(path: Path | None = None) -> dict[tuple[str, str], tuple[str, str]]:
    """Register entries that are one and the same, by hand (config/register_same.tsv): (type, label) ->
    (type, label) of the entry they join, e.g. 'Werdenberg, Grafschaft' / 'Landvogtei Werdenberg' -> place
    'Werdenberg'. Their own label stays among the variants. Not a general rule: 'Baden, Grafschaft' and the town of
    Baden are different places."""
    path = path or config.CONFIG_DIR / "register_same.tsv"
    if not path.exists():
        return {}
    return {(r["type"], norm(r["label"])): (r["to_type"] or r["type"], r["to_label"])
            for r in csv.DictReader(path.open(), delimiter="\t")}


# ---- sub-lines that name a person by forename only, under a family, an office or (ditto marks) a person
NAME_STOP = {"n", "a", "abt", "ammann", "bischof", "bern", "cardinal", "del", "dgl", "graf", "herr", "herzog", "konig",
             "stadt", "landuogt", "uogt", "hauptmann", "schultheiss", "zurich", "lucern", "basel", "freiburg", "st", "de",
             "uon", "der", "die", "meister", "ritter", "junker", "doctor", "dr"}
FAMILY_HEAD = re.compile(r"^[A-ZÄÖÜ][\w'-]+(?:[- ][A-ZÄÖÜ][\w'-]+)?(?:,? (?:von|vom|de|zum|zur|am)?)?"
                         r"(?:, (?:die )?(?:Grafen|Freiherren|Herren|Edle|Ritter|Junker)(?: von| zu)?)?:?$")
OFFICE_HEAD = re.compile(rf"\b{TITLES}|Pröpste|Bischof|\bAbt\b|Äbte|Aebte|Rheingrafen", re.I)
GROUP_HEAD = re.compile(r"(?i)^(?:von |die |der )|(?:vögte|einzelne|genannte|unbenannte|räthe|boten|gesandte|könige|"
                        r"kaiser|herzoge|landvögte|schaffner|hauptleute|ammänner|schreiber)\b")


def forenames(entries: list[dict]) -> set[str]:
    """Normalised forenames of the person registers (first forename of 'Surname, Forename …', at least 8 times)."""
    fc = Counter()
    for e in entries:
        if e["type"] == "person" and "," in e["lemma"]:
            f = _name_parts(e["lemma"])[1]
            if f:
                fc[f[0]] += 1
    return {k for k, v in fc.items() if v >= 8} - NAME_STOP


def sub_person_label(e: dict, fore: set[str]) -> str | None:
    """The full name of a person sub-line that the register gives by forename only:
    'Werdenberg, Grafen von' > 'Hugo' -> 'Werdenberg, Hugo von'; 'Nägeli' > 'Sebastian' -> 'Nägeli, Sebastian';
    'Rheinau, Äbte von' > 'Bernhard' -> 'Bernhard (Rheinau, Äbte von)'; and the ditto marks of the print read as a
    sub-line: 'Lombard, Hans, Basel.' > 'Niclaus, Freiburg.' (for „ Niclaus) -> 'Lombard, Niclaus, Freiburg'."""
    if not e.get("parent"):
        return None
    lab = clean(e["lemma"])
    top = clean(e["parent"].split(" > ")[-1]).rstrip(":").strip()
    first = lambda x: (norm(x).split() or [""])[0]  # noqa: E731
    if first(lab) not in fore or re.match(r"^\d", lab):
        return None

    def own_surname(x: str) -> bool:                 # a word that is no forename, numeral or particle
        words = [w.strip(".?") for w in re.sub(r"\([^)]*\)", " ", x.split(",")[0].split(";")[0]).split()]
        return any(w[:1].isupper() and norm(w) not in fore and norm(w) not in NAME_STOP
                   and not re.fullmatch(r"[IVX]+", w) for w in words)

    noble = bool(re.search(r", (?:die )?(?:Grafen|Freiherren|Herren|Edle)\b", top))
    if (FAMILY_HEAD.match(top) and not stand_of(top) and not GROUP_HEAD.search(top)
            and (noble or not OFFICE_HEAD.search(top))
            and (noble or "," not in top or re.search(r", ?(?:von|vom|de)$", top))):
        sur = re.sub(r",.*", "", top).strip()
        if first(lab) == first(sur) or own_surname(lab):
            return None
        part = " von" if re.search(r"\bvon\b", top) and " von" not in lab else ""
        return f"{sur.replace(' von', '')}, {lab}{part}"
    if OFFICE_HEAD.search(top):
        return None if own_surname(lab) else f"{lab} ({top})"
    if ("," in top and first(top.split(",", 1)[1]) in fore) or len(top.split(",")[0].split()) > 1:
        words = top.split(",")[0].split()
        while len(words) > 1 and norm(words[-1].strip(".")) in fore:   # 'Carli (Carlino) Alexander' -> 'Carli (Carlino)'
            words.pop()
        sur = " ".join(words)
        if ("," not in top and len(words) == len(top.split())) or first(lab) == first(sur) or own_surname(lab):
            return None
        return f"{sur}, {lab}"
    return None


REGNAL = re.compile(r"^[A-ZÄÖÜ]\w+(?: \w+)? [IVX]+\.?(?:$|[ ,])")   # 'Ludwig XV', 'Karl X., Gustav': one ruler however long


def _cited(refs: list[dict], piece_year: dict[str, int]) -> list[int]:
    """[first, last] year of the pieces the refs cite, or []."""
    ys = [piece_year[q] for r in refs for p in r.get("pieces") or [] if (q := p.split("#")[0]) in piece_year]
    return [min(ys), max(ys)] if ys else []


def build_clusters(entries: list[dict], per: dict, thresh: int, piece_year: dict[str, int] | None = None,
                   life: int = 60) -> dict[str, list[dict]]:
    """entries carry resolved refs; returns {type: [cluster]}. Persons of the same name in several volumes become
    one if their volumes' periods are at most 60 years apart and, across volumes, the pieces citing them
    (`piece_year`) span at most `life` years: 'Werdenberg, Hugo' of Bd. 2 (1424–1475) and of Bd. 3/2 (1504) are two."""
    piece_year = piece_year or {}
    fore = forenames(entries)
    same = register_same()
    groups: dict[tuple, dict] = {}
    order: list[tuple] = []
    for e in entries:
        typ = entry_type(e)
        lab = clean(e["lemma"])
        if not lab or re.fullmatch(r"[A-ZÄÖÜ]", lab):
            continue
        # a sub-line under a person heading of the person register ('Papst > Wahl', 'Billanis, Jakob > Rom'):
        # a sub-entry of that person, whatever its own type
        psub = typ != "person" and bool(e.get("parent")) and "person" in (e.get("section") or "").lower()
        if psub:
            typ = "person"
        if typ == "person" and not psub:
            full = sub_person_label(e, fore)
            root, sub = full or lab, None
            # the family heading of the person register; under a place ("Thurgau > Landvögte") it is not a family
            fam = clean((e.get("parent") or "").split(" > ")[0]) or None if "Person" in (e.get("section") or "") else None
        else:
            chain = [clean(x) for x in (e.get("parent") or "").split(" > ") if clean(x)]
            root = chain[0] if chain else lab
            sub = " › ".join(chain[1:] + [lab]) if chain else None
            fam = None
        orig = root
        if to := same.get((typ, norm(root))):
            typ, root = to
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
        g["variants"].add(orig)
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
                if g["type"] == "person" and (cg := _cited(g["refs"] + [r for v in g["subs"].values() for r in v],
                                                           piece_year)) and c["_cy"] \
                        and not g["volumes"] & c["volumes"] and not REGNAL.search(g["label"]) \
                        and max(cg[1], c["_cy"][1]) - min(cg[0], c["_cy"][0]) > life:
                    continue
                hit = c
                break
        if hit is None:
            hit = dict(g, _n=n, variants=set(g["variants"]), volumes=set(g["volumes"]),
                       subs={k: list(v) for k, v in g["subs"].items()},
                       _cy=_cited(g["refs"] + [r for v in g["subs"].values() for r in v], piece_year))
            hit["id"] = cid(g["type"], f"{n}|{g['span'][0]}" if g["type"] == "person" else n)
            blocks[(g["type"], n[:3])].append(hit)
            out[g["type"]].append(hit)
            continue
        cg = _cited(g["refs"] + [r for v in g["subs"].values() for r in v], piece_year)
        if cg:
            hit["_cy"] = [min(cg[0], hit["_cy"][0]), max(cg[1], hit["_cy"][1])] if hit["_cy"] else cg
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
            c.pop("_cy", None)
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


NAME_SKIP = {norm(x) for x in PARTICLES | {"der", "die", "herr", "junker", "ritter", "major", "hauptmann", "lieutenant",
                                            "landammann", "schultheiß", "statthalter", "seckelmeister", "alt", "n"}}


# titles of the nobility, skipped among the forenames ('Werdenberg, Jörg Graf von', 'Werdenberg, Grafen von, Felix'),
# not in the surname ('Graf, Hans' is a family of Zürich)
NOBLE = {norm(x) for x in ("Graf", "Grafen", "Gräfin", "Freiherr", "Freiherren", "Freiin", "Landgraf", "Markgraf",
                           "Pfalzgraf", "Herzog", "Herzogin", "Fürst")}
NOBLE_HOUSE = re.compile(r"^(\w+(?:\s\w+)?) und \w+")


def _name_parts(label: str) -> tuple[str, list[str]]:
    """'Mülinen, von, Johann Albrecht' -> ('mulinen', ['iohann', 'albrecht']); particles, titles and N. dropped.
    A count of a double house is one of the first ('Werdenberg und Sargans, Georg Graf von' -> 'urdenberg')."""
    sur, _, rest = (label or "").partition(",")
    toks = lambda x: [t for t in norm(x).split() if t not in NAME_SKIP and t not in NOBLE]  # noqa: E731
    part = {norm(x) for x in PARTICLES} | NOBLE
    segs = [x for x in rest.split(",") if [t for t in norm(x).split() if t not in part]]   # 'N.' stays: forename unknown
    fn = toks(segs[0]) if segs else []
    s = " ".join(t for t in norm(sur).split() if t not in NAME_SKIP)
    if (m := NOBLE_HOUSE.match(s)) and NOBLE & set(norm(rest).split()):
        s = m.group(1)
    return s, fn


def _forenames_agree(a: list[str], b: list[str]) -> bool | None:
    """True if every forename of the shorter list matches one of the other (abbreviations by prefix), None if one
    side has none."""
    if not a or not b:
        return None
    m = lambda x, y: x == y or (len(x) >= 2 and len(y) >= 2 and (x.startswith(y) or y.startswith(x)))  # noqa: E731
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return all(any(m(x, y) for y in long_) for x in short)


STAND_GROUPS = [("unterwalden", ("Unterwalden", "Nidwalden", "Obwalden", "nid dem Wald", "ob dem Wald")),
                ("appenzell", ("Appenzell", "Innerrhoden", "Außerrhoden", "Ausserrhoden")),
                ("lucern", ("Lucern", "Luzern")), ("zurich", ("Zürich",)), ("bern", ("Bern",)), ("uri", ("Uri",)),
                ("schwyz", ("Schwyz",)), ("zug", ("Zug",)), ("glarus", ("Glarus",)), ("basel", ("Basel",)),
                ("freiburg", ("Freiburg", "Fribourg")), ("solothurn", ("Solothurn",)), ("schaffhausen", ("Schaffhausen",)),
                ("st gallen", ("St. Gallen", "Sanct Gallen")), ("biel", ("Biel",)), ("mulhausen", ("Mühlhausen", "Mülhausen")),
                ("wallis", ("Wallis",)), ("genf", ("Genf",)), ("neuenburg", ("Neuenburg",)), ("bunde", ("Bünde", "Bünden")),
                ("rottweil", ("Rottweil", "Rotweil"))]


def stand_of(text: str) -> str | None:
    """Canonical Stand named in a place or label tail ('aus Wallis', 'von Luzern', 'Nidwalden'), else None."""
    t = f" {norm(text)} "
    for key, forms in STAND_GROUPS:
        if any(f" {norm(f)} " in t for f in forms):
            return key
    return None


def link_envoys(persons: list[dict], envoys: list[dict], slack: int = 5) -> int:
    """Register persons <-> Gesandtenregister. Same surname and forenames that agree, Stand not contradicting
    (Bd. 8 ort numbers), and
      sicher          the register cites a page of an Abschied in which the envoy is listed;
      wahrscheinlich  same, but one side lacks the forename and there is only one such envoy; or no shared Abschied,
                      the full name agrees and exactly one envoy of that name sits within the volume's period.
    Envoy entries that fused two names ("Beat Zurlauben und Jakob Andermatt") are left out.
    Sets person["envoys"] = [{id, conf, shared}] and envoy["persons"] = [person ids]."""
    by_sur = defaultdict(list)
    for en in envoys:
        if any(re.search(r"\bu(nd|\.)\s", v) for v in en["variants"] + [en["label"]]):
            continue
        sur, fn = _name_parts(en["label"])
        if len(fn) > 5 or stand_of(" ".join(fn)) or re.search(r"[a-zäöü]{3,}\.\s+[A-ZÄÖÜ]", en["label"]):
            # several envoys read as one name ("Gyger, Heinrich Schenklin. Toggenburg. H")
            continue
        if sur:
            by_sur[sur].append((en, fn, {a["piece"] for a in en["appearances"]}))
    n = 0
    for p in persons:
        if "," not in p["label"]:          # forename or surname alone ("Ulrich")
            continue
        sur, fn = _name_parts(p["label"])
        cands = by_sur.get(sur) or []
        if not cands:
            continue
        refs = p["refs"] + [r for s in p.get("subs") or [] for r in s["refs"]]
        pieces = {x for r in refs for x in r.get("pieces") or []}
        orte = {stand_of(r["ort"]) for r in refs if r.get("ort")} - {None}
        tail = stand_of(p["label"].partition(",")[2].partition(",")[2] or "")   # 'Meyer, Anton Jakob, aus Wallis'
        py = p.get("years") or [0, 9999]
        scored = []
        for en, efn, eps in cands:
            agree = _forenames_agree(fn, efn)
            est = stand_of(en.get("ort") or "")
            ey = en.get("years")
            if agree is False or (orte and est and est not in orte):
                continue
            if ey and (ey[1] < py[0] - slack or ey[0] > py[1] + slack):    # not in the volume's period
                continue
            clash = bool(tail and est and est != tail)
            scored.append((len(pieces & eps), agree, en, clash))
        hit = [(sh, "wahrscheinlich" if cl else "sicher", en) for sh, ag, en, cl in scored if sh and ag]
        if not hit:
            weak = [(sh, en) for sh, ag, en, cl in scored if sh]
            if len(weak) == 1:
                hit = [(weak[0][0], "wahrscheinlich", weak[0][1])]
            elif not weak and fn:
                near = [en for sh, ag, en, cl in scored if ag and not cl and en.get("years")
                        and py[0] - slack <= en["years"][0] and en["years"][1] <= py[1] + slack]
                if len(near) == 1:
                    hit = [(0, "wahrscheinlich", near[0])]
        if hit:
            hit.sort(key=lambda x: -x[0])
            p["envoys"] = [{"id": en["id"], "conf": conf, "shared": sh} for sh, conf, en in hit]
            for sh, conf, en in hit:
                en.setdefault("persons", []).append(p["id"])
            n += 1
    return n


ELDER = re.compile(r"(?i)\b(der\s+)?(ä|ae)ltere?|\bj(ü|ue)ngere?|\bsohn\b|\bvater\b|\bsenior|\bjunior")


def merge_via_envoys(persons: list[dict], envoys: list[dict], gap: int = 15, career: int = 50, life: int = 70) -> tuple[list[dict], int]:
    """Register persons of different volumes (or the same volume with a differing description) that are linked
    'sicher' to the same envoy become one person: "Abegg, Joseph Franz Fidel" (Bd. 7/2) + "Abegg, Joseph Fidel"
    (Bd. 8). Two entries join only if their forenames agree; within one volume only if they are identical and neither
    is marked der Ältere/Jüngere; their volumes' periods at most `gap` years apart, and only if their envoy appearances
    together span at most `career` years (else another generation of the same name). Every pair inside a merged group is checked, so no chains through an envoy."""
    by_id = {p["id"]: p for p in persons}
    fn = {p["id"]: _name_parts(p["label"])[1] for p in persons}
    env_years = {en["id"]: en.get("years") for en in envoys}
    seen_in = {p["id"]: [y for x in p.get("envoys") or [] if x["conf"] == "sicher" and env_years.get(x["id"])
                         for y in env_years[x["id"]]] for p in persons}

    def ok(a: dict, b: dict) -> bool:
        if not fn[a["id"]] or not fn[b["id"]] or _forenames_agree(fn[a["id"]], fn[b["id"]]) is not True:
            return False
        if ELDER.search(a["label"]) or ELDER.search(b["label"]):          # der Ältere / Jüngere: father and son
            return False
        ya, yb = a.get("years"), b.get("years")
        if ya and yb and (max(ya[0], yb[0]) - min(ya[1], yb[1]) > gap or max(ya[1], yb[1]) - min(ya[0], yb[0]) > life):
            return False                                                   # another generation of the same name
        ys = seen_in[a["id"]] + seen_in[b["id"]]
        if ys and max(ys) - min(ys) > career:                              # as envoys, together longer than a career
            return False
        if set(a["volumes"]) & set(b["volumes"]):
            return fn[a["id"]] == fn[b["id"]]
        return True

    group = {p["id"]: [p["id"]] for p in persons}
    for en in envoys:
        if not en.get("years") or en["years"][1] - en["years"][0] > career:   # envoy entry chained across generations
            continue
        ps = [i for i in en.get("persons") or []
              if any(x["id"] == en["id"] and x["conf"] == "sicher" for x in by_id[i].get("envoys") or [])]
        for i in ps:
            for j in ps:
                gi, gj = group[i], group[j]
                if gi is gj or not all(ok(by_id[x], by_id[y]) for x in gi for y in gj):
                    continue
                gi.extend(gj)
                for x in gj:
                    group[x] = gi
    out, merged = _fold(persons, group, fn)
    alias = {m: c["id"] for c in out for m in c.get("merged") or []}
    for en in envoys:
        if en.get("persons"):
            en["persons"] = list(dict.fromkeys(alias.get(i, i) for i in en["persons"]))
    return out, merged


def _fold(persons: list[dict], group: dict[str, list[str]], fn: dict[str, list[str]]) -> tuple[list[dict], int]:
    """Turn groups of person ids into merged persons; the head is the entry with the fullest forenames."""
    by_id = {p["id"]: p for p in persons}
    out, merged, seen = [], 0, set()
    for p in persons:
        g = group[p["id"]]
        if id(g) in seen:
            continue
        seen.add(id(g))
        if len(g) == 1:
            out.append(p)
            continue
        ms = sorted((by_id[i] for i in g), key=lambda c: (";" in c["label"], -len(fn[c["id"]]), -len(c["refs"]), len(c["label"])))
        head = dict(ms[0])
        for k in ("variants", "descriptions", "volumes", "members", "see"):
            head[k] = list(dict.fromkeys(x for c in ms for x in c.get(k) or []))
        head["volumes"] = sorted(head["volumes"])
        head["refs"] = [r for c in ms for r in c["refs"]]
        head["subs"] = [s_ for c in ms for s_ in c.get("subs") or []]
        for k in ("years", "cited"):
            ys = [y for c in ms for y in c.get(k) or []]
            head[k] = [min(ys), max(ys)] if ys else None
        envs = {}
        for c in ms:
            for x in c.get("envoys") or []:
                if x["id"] not in envs or (x["conf"] == "sicher" and envs[x["id"]]["conf"] != "sicher"):
                    envs[x["id"]] = dict(x, shared=x["shared"] + envs.get(x["id"], {}).get("shared", 0))
        if envs:
            head["envoys"] = sorted(envs.values(), key=lambda x: (x["conf"] != "sicher", -x["shared"]))
        head["merged"] = list(dict.fromkeys(i for c in ms for i in [c["id"]] + (c.get("merged") or []) if i != head["id"]))
        out.append(head)
        merged += len(g) - 1
    return out, merged


def _tail(label: str) -> str:
    """What follows surname and forenames: 'Mülinen, von, Bat Ludwig, Burgdorf' -> 'Burgdorf'."""
    part = {norm(x) for x in PARTICLES} | NOBLE
    segs = [x for x in label.split(",")[1:] if [t for t in norm(x).split() if t not in part]]
    return ",".join(segs[1:])


def merge_same_name(persons: list[dict], sections: dict[str, tuple[str, str]], gap: int = 15, life: int = 70,
                    common: int = 20, cited_gap: int = 30, cited_life: int = 60) -> tuple[list[dict], int]:
    """General clean-up: register entries with the same surname and the same forenames that the register split only by
    the description ("Hässi, Melchior" / "Hässi, Melchior, von Glarus", "Reding, Heinrich (Landammann)") become one
    person, if
      - neither is marked der Ältere/Jüngere, and their Stand does not contradict (label tail, Bd. 8 ort numbers);
      - the years of the pieces citing them are at most `cited_gap` years apart and `cited_life` years in all (else
        another generation); without those, their volumes' periods are at most `gap` years apart;
      - a bare place after the name does not differ ("Falk, Hans, Baden" / "Falk, Hans, Freiburg");
      - in a volume both occur in, they come from different register sections (Personen- vs. Orts-/Materienregister,
        Verzeichnis): within one list the register separates them on purpose;
      - for frequent surnames (>= `common` different forenames: Meyer, Müller, Schmid …) both name the same Stand,
        unless both are of a noble house (Graf, Freiherr … in label or family heading).
    Every pair inside a group is checked."""
    by_id = {p["id"]: p for p in persons}
    fn = {p["id"]: _name_parts(p["label"])[1] for p in persons}
    sur = {p["id"]: _name_parts(p["label"])[0] for p in persons}
    variety = Counter(s_ for s_, f in {(sur[i], tuple(fn[i])) for i in by_id})

    def stands(p: dict) -> set:
        st = {stand_of(_tail(p["label"]))} | {stand_of(r["ort"]) for r in p["refs"] if r.get("ort")}
        return st - {None}

    st = {p["id"]: stands(p) for p in persons}

    def place(p: dict) -> str | None:
        """A bare place after the forenames ('Falk, Hans, Baden', ', von Freiburg', ', (Lucern)'); offices give None."""
        tail = _tail(p["label"])
        t = re.sub(r"^\s*(von|aus|v\.|zu)\s+|[()\[\].;]|\bs\.\s*Anh.*$", " ", tail).strip()
        return norm(t) if t and t[0].isupper() and len(t.split()) <= 2 else None

    pl = {p["id"]: place(p) for p in persons}
    # counts and lords ('Werdenberg, Grafen von' > 'Hugo', 'Werdenberg und Sargans, Georg Graf von'): a house, not a
    # frequent name; many forenames do not make it one of Meyer and Müller
    noble = {p["id"]: bool(NOBLE & set(norm(f"{p['label']} {' '.join(p.get('variants') or [])} {p.get('family') or ''}").split()))
             for p in persons}
    secs = {p["id"]: {sections.get(m) for m in p["members"]} - {None} for p in persons}

    def ok(a: dict, b: dict) -> bool:
        if ELDER.search(a["label"]) or ELDER.search(b["label"]):
            return False
        if st[a["id"]] and st[b["id"]] and not st[a["id"]] & st[b["id"]]:
            return False
        if variety[sur[a["id"]]] >= common and not st[a["id"]] & st[b["id"]] and not (noble[a["id"]] and noble[b["id"]]):
            return False
        if pl[a["id"]] and pl[b["id"]] and pl[a["id"]] != pl[b["id"]] and not st[a["id"]] & st[b["id"]]:
            return False                                                   # 'Falk, Hans, Baden' / '…, Freiburg'
        ca, cb = a.get("cited"), b.get("cited")
        if ca and cb:                                                      # years of the cited pieces
            if max(ca[0], cb[0]) - min(ca[1], cb[1]) > cited_gap or max(ca[1], cb[1]) - min(ca[0], cb[0]) > cited_life:
                return False
        else:
            ya, yb = a.get("years"), b.get("years")
            if ya and yb and (max(ya[0], yb[0]) - min(ya[1], yb[1]) > gap or max(ya[1], yb[1]) - min(ya[0], yb[0]) > life):
                return False
        return not secs[a["id"]] & secs[b["id"]]

    keys = defaultdict(list)
    for p in persons:
        if "," in p["label"] and sur[p["id"]] and fn[p["id"]]:
            keys[(sur[p["id"]], tuple(fn[p["id"]]))].append(p["id"])
    group = {p["id"]: [p["id"]] for p in persons}
    for ids in keys.values():
        for i in ids:
            for j in ids:
                gi, gj = group[i], group[j]
                if gi is gj or not all(ok(by_id[x], by_id[y]) for x in gi for y in gj):
                    continue
                gi.extend(gj)
                for x in gj:
                    group[x] = gi
    return _fold(persons, group, fn)


def merge_by_hand(persons: list[dict], path: Path | None = None) -> tuple[list[dict], int]:
    """Register persons that are one and the same although the rules keep them apart, by hand
    (config/register_join.tsv: label, volume -> label, volume): 'Werdenberg, Jörg Graf von' (Bd. 8, cited for the sale
    of Sargans in 1483) is 'Werdenberg und Sargans, Georg Graf von' (Bd. 2, 3/1). A person is found by its label or a
    variant and one of its volumes."""
    path = path or config.CONFIG_DIR / "register_join.tsv"
    if not path.exists():
        return persons, 0

    def find(label: str, vol: str) -> dict | None:
        n = norm(label)
        hits = [p for p in persons if vol in (p.get("volumes") or [])
                and n in {norm(x) for x in [p["label"], *(p.get("variants") or [])]}]
        return hits[0] if len(hits) == 1 else None

    group = {p["id"]: [p["id"]] for p in persons}
    for r in csv.DictReader(path.open(), delimiter="\t"):
        a, b = find(r["label"], r["volume"]), find(r["to_label"], r["to_volume"])
        if not a or not b:
            print(f"register_join: not found {r['label']} ({r['volume']}) / {r['to_label']} ({r['to_volume']})")
            continue
        ga, gb = group[a["id"]], group[b["id"]]
        if ga is not gb:
            gb.extend(ga)
            for x in ga:
                group[x] = gb
    fn = {p["id"]: _name_parts(p["label"])[1] for p in persons}
    return _fold(persons, group, fn)


BARE_TITLE = re.compile(r"\s*(?:\d+[a-z]?\.?)?\s*")
LEAD_DATE = re.compile(r"^(?:1[2-8]\d\d\b|\d{1,2}(?:/\d{1,2})?\.|bis\b|und\b|vor\b|nach\b|um\b|gegen\b|zwischen\b|im\b|"
                       r"c\.|ca\.|[IVX]+\.(?=\s)|\((?:für\s+)?[^)]{0,30}\)|[-–—:])[,.:]?\s*")
MONTHWORD = re.compile(r"^(?:J[aä]n|Feb|Hor|M[aä]r|Apr|Mai|Brach|Jun|Heu|Jul|Aug|Herb|Sep|Wein|O[ck]t|Winter|Nov|Chri|De[cz])")
LEAD_WORD = re.compile(r"^[A-ZÄÖÜ][\wäöü]+\.\s+(?=[A-ZÄÖÜ(])")


YEAR_IN = re.compile(r"\b1[2-8]\d\d\b")
NUM_ONLY = re.compile(r"\s*\d+[a-z]?\.?\*?\s*")


def piece_title(r: dict) -> str:
    """What a piece is, without its number, place and date (the list has columns for those): the descriptive lines of
    the heading ('Conferenz der V katholischen Orte', 'Abschluß des christlichen Burgrechts …'), else the start of its
    first item, else its number. Anhang notes keep their heading ('Zu Seite 562. Art. 143')."""
    if r["part"] in ("herrschaft", "schirmort") and r.get("section"):
        return r["section"]
    place = norm(r.get("place") or "")
    k = (r.get("kind") or "").strip(" .")
    if k and not YEAR_IN.search(k) and (r["part"] == "anhang" or (" " in k and norm(k) != place)):
        return k                                      # 'Conferenz der V katholischen Orte', 'Der Lucerner Bund'

    keep = []
    hs = [h.replace("**", "").strip() for h in r.get("heading") or []]
    for k, h in enumerate(hs):
        if len(h) < 4 or NUM_ONLY.fullmatch(h) or YEAR_IN.search(h):
            continue                                  # the number; the line with place and date; fragments
        nxt = hs[k + 1] if k + 1 < len(hs) else ""
        if norm(h.strip(" .()")) == place or (len(h.split()) == 1 and re.match(r"\s*\(?1[2-8]\d\d", nxt)):
            continue                                  # the place alone ('Einsiedeln.' before '1498, 22. October')
        keep.append(h)
    t = re.sub(r"(\w)- (?=[a-zäöü])", r"\1", " ".join(keep)).strip(" .")
    return t or gist(r) or (f'{r["no"]}{r.get("sub") or ""}.' if r.get("no") is not None else "")

def gist(r: dict, n: int = 110) -> str:
    """a title for a piece whose heading is only its number (Anhang of Bd. 1: '5.'): the start of its first item,
    without the date and place the list shows anyway, cut at a word"""
    texts = [i.get("text") or "" for i in r.get("items") or [] if (i.get("text") or "").strip()
             and i.get("kind") not in ("verweis", "index", "heading")]
    # an item starting in lower case is the tail of something else (an envoy list): the next one
    def bare(x: str) -> str:
        for _ in range(4):
            x = LEAD_DATE.sub("", x.strip(" .,"))
        return x
    t = next((x for x in texts if bare(x)[:1].isupper()), texts[0] if texts else "")
    t = re.sub(r"\s+", " ", t).strip()
    for _ in range(8):                       # '1244, 8. Juli. Lucern. Vergleich …' -> 'Vergleich …'
        t2 = LEAD_DATE.sub("", t)
        if t2 == t and len(t) > 30 and MONTHWORD.match(t):
            t2 = re.sub(r"^\w+\.?\s*", "", t, count=1)
        elif t2 == t and t[:1].isupper() and len(t) > 30:
            t2 = LEAD_WORD.sub("", t, count=1) if (MONTHWORD.match(t) or LEAD_WORD.match(t) and len(t.split(". ", 1)[0]) <= 14) else t
        if t2 == t:
            break
        t = t2
    t = t.strip(" ,.")
    if len(t) > n:
        t = t[:n].rsplit(" ", 1)[0] + " …"
    return t

# ---------------------------------------------------------------- orphaned sub-lines of the place registers

# a sub-line of a place heading («Verhältnisse zu Savoyen», «Zollsachen», «zu Aarberg»), not a place; French and
# Italian field names start lowercase too («en Ochetaz», «la Coudraz») and stay places
TOPIC = re.compile(
    r"^[\d(]|^(?!(?:en|es|ès|la|le|les|l'|l’|aux?|sur|sous|il|lo|al|ai|alla|dei|del|des|du|de)\b)[a-zäöü]|"
    r"Verhältni|Angelegenheit|Bündni|Beziehung|Stellung|Verschiedenes|Kirchlich|sachen\b|Zusammenkunft|"
    r"Verhandlung|Betheiligung|Partei|Einfluß|Mannschaft|Streit|Schiedspr|Briefe\b|Geistliche|Bischöfe|"
    r"Reformation|Krieg|Contingent|Gesandt|Boten\b|Burgrecht|Erbeinung|Unruhen|Vermittl|Klagen|Märkte|"
    r"Stifte und|^Orte\.?$|Schirm|Besatzung|Disputation|Grundlasten|Sold|^Gebiet|Landesfagung|Bundesverh|"
    r"Vertheidigung|überhaupt|Thätigkeit|Allgemeines|Anstände|Verkehr\b|Beitritt|Bewerbung|Theilnahme|"
    r"Feindseligkeit|Rechnungen|Verträge|Practicir|wesen\b|Schifffahrt|Schule\b|taxen\b|Hülfe|Gesuch|"
    r"Ansprache|Forderung|Beschwerde|Anschlag|Zölle|Zoll\b|Steuer|Münz|Salz|Handel\b|Frage\b")
ORT_SECTION = re.compile(r"(?i)ort|seite")


def _first(label: str) -> str:
    return re.split(r"[\s,.;]+", label.strip())[0]


PLACE_PARTICLE = {"von", "vom", "zu", "zum", "am", "im", "an", "auf", "ob", "bei", "der", "die", "das", "und", "u", "in", "en", "es", "ès", "la", "le", "les", "sur", "sous", "de", "du", "di", "del",
                  "della", "s", "st", "l", "d", "oder", "od", "resp"}
# a sub-line that is one word: «Rüstungen», «Hauptmannschaft», «Münzwesen», «Zollsachen», «Bündnisse»
TOPIC_WORD = re.compile(r"(?:ungen|ung|schaften|wesen|sachen|handel|steuern?|zölle|rechte|rechten|nisse|niß|"
                        r"ereien|ationen|ation|heiten|keiten|leute|ität|täten|ismus|zusagen|anträge|schaden|meister|"
                        r"läufer|prediger|strafen|gefahr|hülfe|hilfe|gelder|sold|bote|boten|schreiben|klöster)$")
_GAZ: set[str] | None = None


def _gazetteer_names() -> set[str]:
    """Names of the Wikidata gazetteer and of config/tagungsorte.tsv (ea_print.places), for place_like."""
    global _GAZ
    if _GAZ is None:
        from .places import GAZ_PATH, load_tagungsorte, name_key
        _GAZ = set()
        if GAZ_PATH.exists():
            _GAZ = {name_key(nm) for it in json.loads(GAZ_PATH.read_text()) for nm in it["names"]}
        _GAZ |= {name_key(k) for k in load_tagungsorte()}
    return _GAZ


def place_like(label: str) -> bool:
    """A heading of the place register: before the first comma only capitalised words and place particles
    ('Stein am Rhein', 'Rheinthal, Landvogtei der eidg. Orte', 'la Coudraz'), at most four words, no topic."""
    head = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)?", " ", label).split(",")[0]).strip()
    from .places import name_key
    if name_key(head) in _gazetteer_names():
        return True
    if TOPIC.search(label) and not re.match(r"(?:en|es|ès|la|le|les|l'|aux?|sur|sous|il|lo|al|de|du|des)\b|"
                                            r"(?:an|auf|bei|in|ob|unter|ze) (?:der|dem|den) ", label):
        return False
    words = [w for w in re.split(r"[\s\-/]+", head) if w.strip(".'’")]
    if not words or len(words) > 4:
        return False
    if TOPIC_WORD.search(words[0].lower().strip(".'’")):
        return False
    return all(w[0].isupper() or w[0].isdigit() or w.strip(".'’").lower() in PLACE_PARTICLE
               or (i == 0 and w.lower() in ("des", "dei", "degli")) for i, w in enumerate(words))  # «des Croisettes»


@cache
def not_place() -> frozenset[str]:
    """config/register_not_place.tsv: lines of the place registers that look like places but are sub-lines of a lost
    place heading («Manifeste», «Neugläubige Prediger», «Zuzug von Lausanne»), checked by hand (issue #8)."""
    f = config.CONFIG_DIR / "register_not_place.tsv"
    if not f.exists():
        return frozenset()
    with f.open() as fh:
        return frozenset(norm(r["label"]) for r in csv.DictReader(fh, delimiter="\t"))


@cache
def corpus_words() -> Counter:
    """Word counts of the edited text (out/split), read with the ſ rule: the reference for register words."""
    c: Counter = Counter()
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for r in jsonl(path):
            for x in (r.get("items") or []) + (r.get("articles") or []) + (r.get("source") or []):
                c.update(re.findall(r"[A-Za-zÄÖÜäöüß]+", x.get("text") or ""))
    return c


def fix_long_s(label: str) -> str:
    """ſ read as f in a register line: «Befondere Verhältniffe» -> «Besondere Verhältnisse». A word changes only if
    a spelling with s instead of f is at least five times as frequent in the edited text («Waffen», «Pfaffen» stay)."""
    words = corpus_words()

    def one(m: re.Match) -> str:
        w = m.group(0)
        pos = [i for i, ch in enumerate(w) if ch == "f" and (i == 0 or w[i - 1] != "p")]
        if not pos or len(pos) > 4:
            return w
        best, best_n = w, words[w]
        for mask in range(1, 1 << len(pos)):
            cand = list(w)
            for k, i in enumerate(pos):
                if mask >> k & 1:
                    cand[i] = "s"
            cand = "".join(cand)
            if words[cand] > best_n:
                best, best_n = cand, words[cand]
        return best if best != w and best_n >= 3 and best_n >= 5 * words[w] else w
    return re.sub(r"[A-Za-zÄÖÜäöüß]*f[A-Za-zÄÖÜäöüß]*", one, label)


NUMBERS_ONLY = re.compile(r"[\d\s.,;()*fF—–-]+")
LOWER_START = re.compile(r"[a-zäöü]")


def repair_lines(entries: list[dict], reach: int = 40) -> Counter:
    """Register lines the reading damaged (issue #7):
    - ſ read as f, in the line and in its parent (`fix_long_s`);
    - a line of page numbers only («107(2). 108. 109», «171*»): the references of the line above, which ran over;
    - a sub-line without its heading in the subject registers («zu Freiburg», «als Vermittler oder Schiedort»,
      «läumdungen» from «Ver-läumdungen»): it starts lowercase; it goes under the heading of the line above, as in print."""
    n: Counter = Counter()
    prev: dict[tuple, int] = {}
    drop = set()
    for i, e in enumerate(entries):
        for k in ("lemma", "parent"):
            if e.get(k) and "f" in e[k]:
                new = fix_long_s(e[k])
                if new != e[k]:
                    e[k] = new
                    n["long_s"] += k == "lemma"
        key = (e["volume"], e.get("section") or "")
        lab = clean(e["lemma"])
        j = prev.get(key)
        if NUMBERS_ONLY.fullmatch(lab) and j is not None:
            above = entries[j]
            above["refs"] = list(above.get("refs") or []) + list(e.get("refs") or [])
            for x in entries[i + 1:i + 1 + reach]:
                if x.get("parent") and clean(x["parent"]) == lab:
                    x["parent"] = above.get("parent") or above["lemma"]
            drop.add(i)
            n["numbers_only"] += 1
            continue
        if (e["type"] == "subject" and not e.get("parent") and LOWER_START.match(lab) and j is not None
                and i - j <= reach and entries[j]["type"] == "subject"):
            above = entries[j]
            e["parent"] = above.get("parent") or above["lemma"]
            e["reattached"] = True
            n["subject_sub"] += 1
        prev[key] = i
    entries[:] = [e for i, e in enumerate(entries) if i not in drop]
    return n


def reattach_orphans(entries: list[dict], reach: int = 80, keep: set | frozenset = frozenset()) -> Counter:
    """The reading model at times lost the heading of the sub-lines in the place registers (Bd. 4/1a–e, 6/2 II):
    «Verhandlungen wegen Genf» came out as a place of its own. A top line that does not look like a place goes back
    under the last place heading above it, as in print; with none within `reach` lines it becomes a subject."""
    n: Counter = Counter()
    last: dict[tuple, tuple[int, str]] = {}
    for i, e in enumerate(entries):
        key = (e["volume"], e.get("section") or "")
        if e["type"] != "place" or not ORT_SECTION.search(key[1]) or e.get("parent"):
            continue
        lab = clean(e["lemma"])
        if m := re.fullmatch(r"\(?(.+?),?\s*Forts\.?\)?", lab):   # «(Zürich, Forts.)»: the heading goes on
            last[key] = (i, m.group(1).strip(" ,"))
            continue
        if e["id"] in keep or (place_like(lab) and norm(lab) not in not_place()
                               and not re.match(r"Vgl\.|[IVX]+\.\s", lab)):   # «Vgl. Genf», «IV. Einkünfte …»
            last[key] = (i, lab)
            continue
        head = last.get(key)
        if head and i - head[0] <= reach:
            e["parent"] = head[1]
            e["reattached"] = True
            n["reattached"] += 1
        else:
            e["type"] = "subject"
            n["subject"] += 1
    return n

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--thresh", type=int, default=92)
    a = ap.parse_args()
    per = periods()
    dst = config.OUT_DIR / "superindex"
    dst.mkdir(parents=True, exist_ok=True)
    entries, stats = [], defaultdict(Counter)
    fixes = register_fixes()
    for path in sorted((config.OUT_DIR / "index").glob("*.jsonl")):
        res = Resolver(path.stem)
        rows = jsonl(path)
        if path.stem == "EA_1_REG":
            from .edition1839 import fix_entries
            rows = fix_entries(rows)
        for e in rows:
            if e["id"] in fixes:
                e = dict(e, **fixes[e["id"]])
            rr = []
            for r in e.get("refs") or []:
                x = res.resolve(r)
                if path.stem == "EA_1_REG":
                    x["ed"] = "1839"                     # a page of the first edition, not of Bd. 1 (1874)
                rr.append(x)
                stats[path.stem]["refs"] += 1
                stats[path.stem]["page"] += bool(x["volume"])
                stats[path.stem]["piece"] += bool(x["pieces"])
            entries.append(dict(e, refs=rr))
            stats[path.stem]["entries"] += 1
    print("superindex: damaged register lines", dict(repair_lines(entries)))
    print("superindex: orphaned register sub-lines", dict(reattach_orphans(entries, keep=set(fixes))))
    piece_year = {r["id"]: r["year"] for path in sorted((config.OUT_DIR / "split").glob("*.jsonl"))
                  for r in jsonl(path) if r.get("year")}
    clusters = build_clusters(entries, per, a.thresh, piece_year)
    for c in clusters.get("person", []):
        c["cited"] = _cited(c["refs"] + [r for s in c["subs"] for r in s["refs"]], piece_year) or None

    envoys = envoy_register(per)
    sections = {e["id"]: (e["volume"], e.get("section") or "") for e in entries}
    clusters["person"], same_name = merge_same_name(clusters.get("person", []), sections)
    clusters["person"], by_hand = merge_by_hand(clusters["person"])
    linked = link_envoys(clusters["person"], envoys)
    clusters["person"], merged = merge_via_envoys(clusters.get("person", []), envoys)
    from . import authority
    auth = authority.link(clusters["person"], envoys)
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
                title = piece_title(r)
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
           "envoys": len(envoys), "persons_linked_to_envoys": linked, "persons_merged_via_envoys": merged, "persons_merged_same_name": same_name, "authority": dict(auth), "envoy_appearances": sum(len(c["appearances"]) for c in envoys), "documents": ndocs}
    (dst / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
