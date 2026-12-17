"""Register persons -> HLS, Wikidata, GND and SSRQ.

Sources, read locally:
  EA_HLS_CSV        HLS biographies with Wikidata QID and GND (eos_persons/hls_bios_wikidata.csv; HLS CC BY-SA 4.0,
                    only ids, names and dates are used)
  EA_SSRQ_PERSONS   SSRQ persons as normalised by vernetzte-vormoderne (data/norm/ssrq/persons.jsonl): name, document
                    years, edition canton, own ids (official SSRQ `per…`, HLS)

A name never merges anything here; it gives a link with its confidence (as in vernetzte-vormoderne):
  HLS    same surname and the same forenames in order (more or fewer only for a rare surname), the EA activity
         inside the life (envoy years within birth + 15 … death + 2; a volume period must hold at least 5 years of
         adult life), no Stand contradicting the HLS short description (adjective, town, canton code), no cleric
         against a secular office, a frequent surname only with envoy years and the same Stand, and exactly one
         such HLS person. 'sicher' with envoy years and identical forenames, else 'wahrscheinlich'.
         Wikidata and GND come with the HLS article. The canton of the place of birth (from Wikidata) may stand in
         for the Stand of a frequent surname, but never rejects (born in Zürich, Stadtschreiber of Bern).
  Wikidata  for persons without an HLS link: the same rules against the Wikidata pool (ea_print.wikidata: died
         1300–1830, Swiss citizenship, place of birth or HLS id), canton of birth as above;
         a HLS id on the Wikidata item is taken over ('via': 'wikidata').
  SSRQ   'sicher' when the SSRQ person carries the same HLS id; otherwise identical forenames, document years
         within the activity (± 10), not a frequent surname, and exactly one candidate: 'wahrscheinlich'.
         The SSRQ canton is that of the edition, not of the person, and is not used to reject.
  KF     Königsfelden (EA_KF_PERSONS, vernetzte-vormoderne data/norm/kf/persons.jsonl, ids = SSRQ per…): through
         the SSRQ person found above (its confidence), else as SSRQ by name; life dates where known must hold the
         activity, a document span over 60 years (several people under one name) is not used.
         By name a surname frequent in the EA register needs KF life dates, and a KF person found for two EA
         persons is given to neither.
"""
from __future__ import annotations

import csv
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

import re

from .superindex import _forenames_agree, _name_parts, _tail, norm, stand_of

HLS_CSV = Path(os.environ.get("EA_HLS_CSV", "~/Repos/eos_persons/hls_bios_wikidata.csv")).expanduser()
SSRQ_PERSONS = Path(os.environ.get("EA_SSRQ_PERSONS",
                                   "~/Repos/vernetzte-vormoderne/data/norm/ssrq/persons.jsonl")).expanduser()
KF_PERSONS = Path(os.environ.get("EA_KF_PERSONS",
                                 "~/Repos/vernetzte-vormoderne/data/norm/kf/persons.jsonl")).expanduser()
KF_URL = "https://koenigsfelden.sources-online.org/detail.html?ref={}"
HLS_URL = "https://hls-dhs-dss.ch/de/articles/{}/"
WD_URL = "https://www.wikidata.org/wiki/{}"
GND_URL = "https://d-nb.info/gnd/{}"


# Stand of an HLS person from its short description: adjective, capital town, canton code, "von <Stand>"
DEMONYM = {"zurcher": "zurich", "zuricher": "zurich", "berner": "bern", "luzerner": "lucern", "urner": "uri",
           "schwizer": "schwyz", "unterualdner": "unterwalden", "nidualdner": "unterwalden", "obualdner": "unterwalden",
           "zuger": "zug", "glarner": "glarus", "basler": "basel", "freiburger": "freiburg", "solothurner": "solothurn",
           "schaffhauser": "schaffhausen", "appenzeller": "appenzell", "st galler": "st gallen", "ualliser": "wallis",
           "genfer": "genf", "neuenburger": "neuenburg", "bundner": "bunde", "graubundner": "bunde", "bieler": "biel",
           "stans": "unterwalden", "sarnen": "unterwalden", "altdorf": "uri", "baar": "zug", "herisau": "appenzell",
           "trogen": "appenzell", "sitten": "wallis", "sion": "wallis", "chur": "bunde", "nafels": "glarus"}
CODES = {"zh": "zurich", "be": "bern", "lu": "lucern", "ur": "uri", "sz": "schwyz", "nw": "unterwalden",
         "ow": "unterwalden", "zg": "zug", "gl": "glarus", "bs": "basel", "bl": "basel", "fr": "freiburg",
         "so": "solothurn", "sh": "schaffhausen", "ai": "appenzell", "ar": "appenzell", "sg": "st gallen",
         "vs": "wallis", "ge": "genf", "ne": "neuenburg", "gr": "bunde"}


def hls_stand(desc: str) -> str | None:
    """'Schaffhauser Ratsherr' -> schaffhausen; '… Altdorf (UR) …' -> uri; '…, von Bern.' -> bern."""
    d = desc or ""
    m = re.search(r"\b(?:von|Landmann von)\s+([A-ZÄÖÜ][\w.]+(?:\s[A-Z][\w.]+)?)", d)
    if m and (st := stand_of(m.group(1))):
        return st
    t = f" {norm(d)} "
    for k, v in DEMONYM.items():
        if f" {k} " in t or f" {k}in " in t:
            return v
    if (c := re.search(r"\(([A-Z]{2})\)", d)) and c.group(1).lower() in CODES:
        return CODES[c.group(1).lower()]
    return stand_of(d)


def _strict(a: list[str], b: list[str]) -> bool:
    """Same number of forenames, each matching in turn (abbreviations by prefix): 'Joh. Ludwig' = 'Johann Ludwig'."""
    m = lambda x, y: x == y or (len(x) >= 3 and len(y) >= 3 and (x.startswith(y) or y.startswith(x)))  # noqa: E731
    return len(a) == len(b) and all(m(x, y) for x, y in zip(a, b))


CLERIC = re.compile(r"(?i)\b(abt|äbtissin|bischof|kardinal|cardinal|decan|dekan|pfarrer|prädikant|chorherr|propst|"
                    r"probst|benediktiner|kapuziner|jesuit|mönch|nuntius|priester|domherr|kaplan|prior)")
SECULAR = re.compile(r"(?i)\b(landammann|schultheiss|schultheiß|bürgermeister|landvogt|landeshauptmann|hauptmann|"
                     r"offizier|oberst|politiker|kaufmann|ratsherr|seckelmeister|venner|stadtschreiber|landschreiber|"
                     r"söldner|kupferstecher|bildhauer|maler|arzt|mediziner)")


def _roles_clash(label: str, desc: str, envoy: bool) -> bool:
    """A cleric on one side, a secular office on the other ('Högger, Sebastian, Decan' / 'Schweizer Offizier')."""
    ea_cl, h_cl = bool(CLERIC.search(label)), bool(CLERIC.search(desc))
    ea_sec, h_sec = bool(SECULAR.search(label)) or envoy, bool(SECULAR.search(desc))
    return (ea_cl and h_sec and not h_cl) or (h_cl and ea_sec and not ea_cl)


def _in_order(a: list[str], b: list[str]) -> bool:
    """The shorter forename list matches the start of the longer, in order: 'Peter Joseph' / 'Peter Joseph Felix'."""
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return _strict(short, long_[:len(short)])


def _year(s: str | None) -> int | None:
    s = (s or "").strip()
    return int(s[:4]) if s[:4].isdigit() else None


def _surnames(family: str) -> list[str]:
    """'von Buol-Schauenstein' -> ['buol schauenstein', 'buol', 'schauenstein'] (double names under each part)."""
    base, _ = _name_parts(family + ", x")
    parts = [p for p in base.split() if p]
    return list(dict.fromkeys([base] + (parts if len(parts) > 1 else [])))


def load_hls(path: Path = HLS_CSV, before: int = 1820) -> dict[str, list[dict]]:
    by_sur = defaultdict(list)
    if not path.exists():
        return by_sur
    for r in csv.DictReader(path.open()):
        b, d = _year(r.get("bio.birth_date")), _year(r.get("bio.death_date"))
        if not ((b and b < before - 30) or (d and d < before)):
            continue
        fn = _name_parts("x, " + (r.get("bio.first_name") or ""))[1] or \
            _name_parts("x, " + re.sub(r"\(.*?\)|\b(?:de|von)\b.*", "", r.get("title") or "").rsplit(" ", 1)[0])[1]
        rec = {"id": r["id"], "title": r.get("title"), "birth": b, "death": d, "fn": fn, "qid": r.get("wikidata_qid") or None,
               "gnd": r.get("gnd") or None, "stand": hls_stand(r.get("description") or ""),
               "desc": r.get("description") or ""}
        for s in _surnames(r.get("bio.family_name") or ""):
            by_sur[s].append(rec)
    return by_sur


def load_ssrq(path: Path = SSRQ_PERSONS) -> tuple[dict[str, list[dict]], dict[str, list[dict]]]:
    by_sur, by_hls = defaultdict(list), defaultdict(list)
    if not path.exists():
        return by_sur, by_hls
    for line in path.open():
        s = json.loads(line)
        rec = {"id": s["local_id"], "per": (s.get("ids") or {}).get("ssrq"), "url": s.get("url"), "name": s["name"],
               "years": s.get("years"), "hls": (s.get("ids") or {}).get("hls"),
               "fn": _name_parts(s["name"])[1] if "," in s["name"] else [],
               "stand": hls_stand(f'{_tail(s["name"]) if "," in s["name"] else ""} {s.get("note") or ""}')}
        if rec["hls"]:
            by_hls[rec["hls"]].append(rec)
        if "," in s["name"]:
            sur, fn = _name_parts(s["name"])
            if sur and fn:
                by_sur[sur].append(rec)
    return by_sur, by_hls


def load_kf(path: Path = KF_PERSONS) -> tuple[dict[str, list[dict]], dict[str, dict]]:
    """Königsfelden persons (vernetzte-vormoderne norm): 'Rudolf von Aarburg' -> by surname 'aarburg'; their ids are
    the SSRQ person ids (per…), by which an SSRQ person found for the EA leads straight to KF."""
    from .superindex import inverted
    by_sur, by_per = defaultdict(list), {}
    if not path.exists():
        return by_sur, by_per
    for line in path.open():
        k = json.loads(line)
        per = (k.get("ids") or {}).get("ssrq") or k["local_id"]
        sur, fn = _name_parts(inverted(k["name"]))
        rec = {"id": per, "name": k["name"], "years": k.get("years"), "fn": fn,
               "birth": _year((k.get("birth") or "")[-4:]), "death": _year((k.get("death") or "")[-4:])}
        by_per[per] = rec
        if sur and fn:
            by_sur[sur].append(rec)
    return by_sur, by_per


def _active(p: dict, envoys: dict) -> tuple[list[int] | None, bool]:
    """Years the person is seen: from the envoy lists (exact) if linked 'sicher', else the volumes' period."""
    ys = [y for x in p.get("envoys") or [] if x["conf"] == "sicher" and (envoys.get(x["id"]) or {}).get("years")
          for y in envoys[x["id"]]["years"]]
    if ys:
        return [min(ys), max(ys)], True
    return p.get("years"), False


def _stand(p: dict, envoys: dict) -> set:
    st = {stand_of(envoys[x["id"]].get("ort") or "") for x in p.get("envoys") or [] if x["id"] in envoys}
    st |= {stand_of(r["ort"]) for r in p.get("refs") or [] if r.get("ort")}
    st.add(stand_of(_tail(p["label"])))
    return st - {None}


def _lived(p: dict, h: dict) -> bool:
    """The years of the pieces that name the person (if known) reach into the adult life of the candidate."""
    c = p.get("cited")
    return not c or not (h["birth"] and c[1] < h["birth"] + 15 or h["death"] and c[0] > h["death"] + 2)


def _one_of(persons: list[dict], n: Counter) -> None:
    """One HLS article for persons with different forenames: it stays with those whose forenames are all the same as in
    the article («Rämi, Simeon Tobias», not «Rämi, Johann Anton», for Tobie de Raemy); else with none of them."""
    groups = defaultdict(list)
    for p in persons:
        if (h := (p.get("authority") or {}).get("hls")):
            groups[h["id"]].append(p)
    for ps in groups.values():
        names = [_name_parts(p["label"])[1] for p in ps]
        if all(_in_order(a, b) for a in names for b in names):
            continue                                       # «Johann», «Johann Heinrich»: may be one man
        title = norm(ps[0]["authority"]["hls"]["title"] or "").replace("c", "k").split()
        john = {"hans": "iohann", "iohannes": "iohann", "ioh": "iohann"}
        title = [john.get(x, x) for x in title]
        said = lambda f: sum(1 for x in (john.get(x, x.replace("c", "k")) for x in f) if any(x == y or len(x) > 2 and len(y) > 2 and (x[:4] == y[:4]) for y in title))  # noqa: E731
        best = max(said(f) for f in names)
        for p, f in zip(ps, names):
            if best == 0 or said(f) < best:
                del p["authority"]
                n["shared_dropped"] += 1


def _match(label: str, fn: list[str], act, exact: bool, st: set, is_envoy: bool, pool: list[dict],
           common: int) -> list[dict]:
    """Candidates of one name pool (HLS or Wikidata records: id, fn, birth, death, stand, desc) for a register person."""
    size = len({x["id"] for x in pool})
    out = []
    for h in pool:
        if not h["fn"]:
            continue                                       # an article without a forename fits everybody of the name
        if fn[1:] and fn[1] != "st" and not stand_of(fn[1]) and h["fn"][0] in ("iohann", "iohannes", "hans") and not h["fn"][1:]:
            continue                                       # «Johannes» is not «Johann Caspar» nor «Johann Jakob»
        if not (_strict(fn, h["fn"]) or (size <= 3 and _in_order(fn, h["fn"]))):
            continue                                       # same forenames; more or fewer only for a rare surname
        if size > common and not (exact and ({h["stand"], h.get("born")} & st)):
            continue                                       # frequent surname: envoy years and the same Stand
                                                           # (the canton of birth counts here, but never rejects)
        if _roles_clash(label, h["desc"], is_envoy):
            continue
        if h["stand"] and st and h["stand"] not in st:
            continue
        lo = h["birth"] + 15 if h["birth"] else (h["death"] - 60 if h["death"] else None)
        hi = h["death"] + 2 if h["death"] else (h["birth"] + 90 if h["birth"] else None)
        if not act or not lo or not hi:
            continue
        if exact and not (lo <= act[0] and act[1] <= hi):
            continue
        if not exact and min(act[1], hi) - max(act[0], lo + 5) < 5:
            continue                                       # a volume period: at least 5 years of adult life in it
        out.append(h)
    return out


def load_wd(path: Path | None = None) -> dict[str, list[dict]]:
    """Wikidata pool (ea_print.wikidata cache) by surname: label and aliases inverted ('Franz Ludwig von Erlach' ->
    'Erlach, Franz Ludwig von'), double names also under each part; Stand from the canton of the place of birth."""
    from . import wikidata
    from .superindex import inverted
    by_sur = defaultdict(list)
    for w in wikidata.load(path or wikidata.CACHE):
        if not (w.get("birth") or w.get("death")):
            continue
        rec = {"id": w["qid"], "title": w.get("label") or w["qid"], "birth": w.get("birth"), "death": w.get("death"),
               "gnd": w.get("gnd"), "hls": w.get("hls"), "desc": w.get("desc") or "",
               "stand": hls_stand(w.get("desc") or ""), "born": stand_of(w.get("canton") or "")}
        fams = {norm(f) for f in w.get("family") or []}
        seen = set()
        for name in [w.get("label")] + list(w.get("aliases") or []):
            if not name or len(name.split()) < 2 or "," in name:
                continue
            sur, fn = _name_parts(inverted(name))
            if not sur or not fn or (fams and not any(f.replace("-", " ") in sur or sur in f for f in fams)):
                continue                                   # the label's last word is not the family name
            for s_ in _surnames(sur):
                if (s_, tuple(fn)) not in seen:
                    seen.add((s_, tuple(fn)))
                    by_sur[s_].append(dict(rec, fn=fn, title=w.get("label") or name))
    return by_sur


def link(persons: list[dict], envoys: list[dict], hls: dict | None = None, ssrq: tuple | None = None,
         common: int = 8, wd: dict | None = None, kf: tuple | None = None) -> Counter:
    """Sets person["authority"] = {"hls": {id, conf, title, birth, death}, "wikidata", "gnd",
    "ssrq": [{id, per, url, conf}]} where found. Returns counts."""
    hls = load_hls() if hls is None else hls
    s_sur, s_hls = load_ssrq() if ssrq is None else ssrq
    wd = load_wd() if wd is None else wd
    k_sur, k_per = load_kf() if kf is None else kf
    k_variety = Counter(s for s, f in {(s, tuple(r["fn"])) for s, rs in k_sur.items() for r in rs})
    ea_sur = Counter(_name_parts(p["label"])[0] for p in persons if "," in p["label"])
    kf_by_name = defaultdict(list)                        # KF id -> EA persons it was found for by name
    envs = {e["id"]: e for e in envoys}
    wd_born = {w["hls"].lstrip("0"): w["born"] for ws in wd.values() for w in ws if w.get("hls") and w["born"]}
    wd_qborn = {w["id"]: w["born"] for ws in wd.values() for w in ws if w["born"]}
    for hs in hls.values():                               # the canton of birth, from Wikidata
        for h in hs:
            h["born"] = wd_born.get(str(h["id"]).lstrip("0")) or wd_qborn.get(h.get("qid"))
    variety = Counter(s for s, f in {(s, tuple(r["fn"])) for s, rs in s_sur.items() for r in rs})
    n = Counter()
    forenames = {str(h["id"]): h["fn"] for hs in hls.values() for h in hs}

    def forename(sur: str, w: dict) -> bool:
        """An alias of Wikidata made a forename the surname: «Martir, Peter», Bellenz, is not Petrus Martyr Vermigli."""
        return sur in forenames.get(str(w.get("hls") or ""), [])

    for p in persons:
        if "," not in p["label"]:
            continue
        sur, fn = _name_parts(p["label"])
        if not sur or not fn:
            continue
        act, exact = _active(p, envs)
        st = _stand(p, envs)
        auth = {}
        # HLS
        is_envoy = bool(p.get("envoys"))
        cands = _match(p["label"], fn, act, exact, st, is_envoy, hls.get(sur, []), common)
        if len({h["id"] for h in cands}) == 1 and _lived(p, cands[0]):
            h = cands[0]
            conf = "sicher" if exact and _strict(fn, h["fn"]) else "wahrscheinlich"
            auth["hls"] = {"id": h["id"], "conf": conf, "title": h["title"], "birth": h["birth"], "death": h["death"]}
            if h["qid"]:
                auth["wikidata"] = h["qid"]
            if h["gnd"]:
                auth["gnd"] = h["gnd"]
            n["hls_" + conf] += 1
        # Wikidata without an HLS article
        dead = len({h["id"] for h in cands}) == 1 and not auth       # the one article of the name is of another time
        if not auth.get("hls") and not dead and wd:
            wc = _match(p["label"], fn, act, exact, st, is_envoy, wd.get(sur, []), common)
            if len({w["id"] for w in wc}) == 1 and _lived(p, wc[0]) and not forename(sur, wc[0]):
                w = wc[0]
                conf = "sicher" if exact and _strict(fn, w["fn"]) else "wahrscheinlich"
                auth["wd"] = {"id": w["id"], "conf": conf, "title": w["title"], "birth": w["birth"], "death": w["death"]}
                auth["wikidata"] = w["id"]
                if w.get("gnd"):
                    auth["gnd"] = w["gnd"]
                if w.get("hls"):                           # Wikidata knows an HLS article our rules missed
                    auth["hls"] = {"id": w["hls"], "conf": conf, "title": w["title"], "birth": w["birth"],
                                   "death": w["death"], "via": "wikidata"}
                n["wd_" + conf] += 1
        # SSRQ
        found = []
        def fits(s_: dict, slack: int) -> bool:
            return (not (s_["stand"] and st and s_["stand"] not in st)
                    and (not s_["years"] or not act or (s_["years"][0] >= act[0] - slack and s_["years"][1] <= act[1] + slack)))

        if auth.get("hls"):                                # the SSRQ register's own HLS id
            found = [dict(id=s_["id"], per=s_["per"], url=s_["url"], conf=auth["hls"]["conf"])
                     for s_ in s_hls.get(auth["hls"]["id"], [])
                     if fits(s_, 30) and _forenames_agree(fn, s_["fn"]) is not False
                     and f" {sur} " in f' {norm(s_["name"])} ']
        if not found and act and variety[sur] < 20:
            sc = [s_ for s_ in s_sur.get(sur, []) if _strict(fn, s_["fn"]) and s_["years"] and fits(s_, 10)]
            if len({s_["id"] for s_ in sc}) == 1:
                found = [{"id": sc[0]["id"], "per": sc[0]["per"], "url": sc[0]["url"], "conf": "wahrscheinlich"}]
        if found:
            auth["ssrq"] = found
            n["ssrq_" + found[0]["conf"]] += 1
        # Königsfelden: the SSRQ person id, else the name
        def kf_fits(k: dict, slack: int) -> bool:
            if k["death"] and act and act[0] > k["death"] + 2 or k["birth"] and act and act[1] < k["birth"] + 15:
                return False
            return not k["years"] or not act or (k["years"][0] >= act[0] - slack and k["years"][1] <= act[1] + slack)

        kfs = [dict(id=k["id"], url=KF_URL.format(k["id"]), conf=x["conf"]) for x in found
               if (k := k_per.get(x.get("per") or "")) and kf_fits(k, 30)]
        if not kfs and act and k_variety[sur] < 20:
            kc = [k for k in k_sur.get(sur, []) if _strict(fn, k["fn"]) and k["years"] and kf_fits(k, 10)
                  and k["years"][1] - k["years"][0] <= 60             # a span longer than a life: several people
                  and (ea_sur[sur] < common or k["birth"] or k["death"])]   # frequent in the EA: life dates
            if len({k["id"] for k in kc}) == 1:
                kfs = [{"id": kc[0]["id"], "url": KF_URL.format(kc[0]["id"]), "conf": "wahrscheinlich"}]
                kf_by_name[kc[0]["id"]].append(p)
        if kfs:
            auth["kf"] = kfs
            n["kf_" + kfs[0]["conf"]] += 1
        if auth:
            p["authority"] = auth
    _one_of(persons, n)
    for ps_ in kf_by_name.values():                       # one KF person for two EA persons: neither
        if len(ps_) > 1:
            for p in ps_:
                if "kf" not in p.get("authority", {}):
                    continue
                del p["authority"]["kf"]
                n["kf_wahrscheinlich"] -= 1
                if not p["authority"]:
                    del p["authority"]
    n["persons"] = sum(1 for p in persons if p.get("authority"))
    return n
