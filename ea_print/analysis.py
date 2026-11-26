"""Data for the analysis tab «Auswertung» (as ssrq_print.analysis, #17 there): static shards the browser combines.

Text parts of the EA (from out/split): referat (the editors' account: items, Herrschaft articles), wortlaut (quoted
source text and Aktenstücke), heading (head, kind, place, date), envoys (envoy lists), notes. One document per piece
(a Herrschaft section is one document, its year the median of its articles). «canton» in the shared format is the
Band (1–8), «coll» the kind of part (abschiede | herrschaft).

  meta.json, docs.json, ix/<k>.json, tf/<k>.json, top/<vol>.json, top/_<band>_<coll>.json   (see ssrq_print.analysis)

  python -m ea_print.analysis [--out DIR]"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Iterator

from . import config

PARTS = ["referat", "wortlaut", "heading", "envoys", "notes"]
PART_DE = {"referat": "Bericht der Bearbeiter", "wortlaut": "Wortlaut der Quelle", "heading": "Kopf",
           "envoys": "Gesandte", "notes": "Anmerkungen"}
LETTERS = "A-Za-zÀ-ÖØ-öø-ÿĀ-žſƀ-ɏ"
TOKEN = re.compile(rf"[{LETTERS}]+(?:['’][{LETTERS}]+)?")
BREAK = re.compile(rf"([{LETTERS}])[-‑¬]\s*\n\s*(?=[a-zäöüſß])")         # «erbe-\nren»
BREAK_INLINE = re.compile(rf"([{LETTERS}])[‑­](?=[a-zäöüſß])")       # «Wind‑mis», soft hyphen
KEEP = re.compile(r"^(?:und|oder|u|bzw|resp|sowie|et|ou|e|o)\b", re.IGNORECASE)


def clean(text: str) -> str:
    t = (text or "").replace("­\n", "").replace("\r", "")
    t = BREAK.sub(lambda m: m.group(1), t)
    t = BREAK_INLINE.sub(lambda m: m.group(1), t)
    t = re.sub(r"\s*\|\s*", " ", t)                      # column / line marks of the re-OCR
    t = re.sub(r"⟦\d+⟧|\^\{[^}]*\}", " ", t)             # margin line numbers, superscript marks
    return re.sub(r"\s+", " ", t).strip()


def tokens(text: str) -> list[str]:
    return [m.group(0) for m in TOKEN.finditer(text)]


def form(tok: str) -> str:
    return tok.replace("ſ", "s").lower()


_norm_cache: dict[str, str] = {}
NORM_RULES = [(r"[àáâ]", "a"), (r"[èéê]", "e"), (r"[ìíî]", "i"), (r"[òóô]", "o"), (r"[ùúûůʋ]", "u"), (r"^i(?=[aeouäöü])", "j"), (r"[æ]", "ae"),
              (r"[œ]", "oe"), (r"ÿ", "y"), (r"(?<=[aeiouäöü])h(?=[^aeiouäöü]|$)", ""), (r"^v(?=[^aeiouäöüy])", "u"),
              (r"(?<=[^aeiouäöü])v(?=[^aeiouäöüy]|$)", "u"), (r"(?<=[aeiouäöü])u(?=[aeiouäöü])", "v"), (r"y", "i"),
              (r"^j(?=[^aeiouäöü])", "i"), (r"(?<=[^aeiouäöü])j(?=[^aeiouäöü]|$)", "i"), (r"th", "t"), (r"dt$", "t"),
              (r"([bdfgklmnprtsz])\1+", r"\1"), (r"ů|uo", "u")]
_NORM = [(re.compile(a), b) for a, b in NORM_RULES]


def norm(f: str) -> str:
    """A gentle normalised spelling for the analysis (switchable): u/v and i/j/y by position, accents, ů/uo/ʋ,
    doubled consonants, th, silent h after a vowel («vnnd» -> und, «ſtatt» -> stat, «iar» -> jar). Keeps words readable;
    OCR errors (f for ſ) are not its business, lemmas are #18, and lexkeys.fold2 (register matching) is far coarser."""
    n = _norm_cache.get(f)
    if n is None:
        n = f
        for rx, rep in _NORM:
            n = rx.sub(rep, n)
        _norm_cache[f] = n
    return n




QUOTE = re.compile(r"„([^“]{20,})“")


def vol_label(v: str) -> str:
    if v.endswith("~h"):
        return vol_label(v[:-2]) + " · Herrschaft"
    t = v.split("_")[1:]
    if t and t[-1] in ("I", "II"):
        return "EA " + "/".join(t[:-1]) + " " + t[-1]
    return "EA " + "/".join(t)


def pieces() -> Iterator[dict]:
    """Every piece with its text parts, volume by volume (one volume and part kind after the other: the analysis
    streams per volume, so each volume is listed twice at most, as abschiede and as herrschaft)."""
    for f in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        recs = [json.loads(x) for x in f.open()]
        band = f.stem.split("_")[1]
        for coll in ("abschiede", "herrschaft"):
            for r in recs:
                h = r["part"] in ("herrschaft", "schirmort")
                if (coll == "herrschaft") != h:
                    continue
                parts = defaultdict(list)
                if h:
                    for a in r.get("articles") or []:
                        parts["referat"].append(a["text"])
                    parts["referat"] += [i["text"] for i in r.get("intro") or []]
                    years = [a["year"] for a in r.get("articles") or [] if a.get("year")]
                    year = int(median(years)) if years else None
                else:
                    for i in r.get("items") or []:
                        (parts["wortlaut"] if i.get("kind") == "quelle" else parts["referat"]).append(i["text"])
                    parts["wortlaut"] += [x["text"] for x in r.get("source") or []]
                    year = r.get("year")
                parts["wortlaut"] += [m.group(1) for t in parts["referat"] for m in QUOTE.finditer(t)]
                parts["heading"] += [" ".join(r.get("heading") or []), r.get("kind") or "", r.get("place") or ""]
                parts["envoys"] += [f'{e.get("ort") or ""} {e.get("name") or ""} {e.get("amt") or ""}' for e in r.get("envoys") or []]
                parts["notes"] += r.get("notes") or []
                yield {"id": r["id"], "volume": f"{r['volume']}" if coll == "abschiede" else f"{r['volume']}~h",
                       "canton": band, "coll": coll, "year": year,
                       "parts": {k: clean(" ".join(v)) for k, v in parts.items() if any(v)}}

OUT = config.OUT_DIR / "analysis"
MIN_IX = 2
MIN_TF = 50
MAX_POST = 3000  # very frequent words: an even sample of their pieces (the KWIC view loads a few hundred anyway)
TOP_N = {"referat": 2000}
TOP_OTHER = 400
DEC0, DEC1 = 1000, 1900  # decades 1000 … 1890; pieces outside or without a year count as «ohne Jahr» (index -1)


def key(word: str) -> str:
    k = re.sub(r"[^a-z0-9]", "_", word[:2].lower())
    return k if len(k) == 2 else (k + "_")


def dec(year) -> int:
    if not year or not DEC0 <= int(year) < DEC1 + 10:
        return -1
    return (int(year) - DEC0) // 10


def page_path(p: dict) -> str:
    no = p["id"].split("-", 1)[1] if "-" in p["id"] else p["id"]
    return f'v/{p["id"].split("-", 1)[0]}/d/{re.sub(r"[^A-Za-z0-9._-]+", "_", no).strip("_") or "x"}.html'


def build(out: Path = OUT) -> dict:
    """Streams volume by volume (tei has 4 GB): per volume the counts word × part × decade go to temporary files per
    shard and the volume's top lists are written; afterwards each shard is aggregated on its own."""
    if out.exists():
        shutil.rmtree(out)
    for sub in ("ix", "tf", "top", "_tmp"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    w_json = lambda path, obj: path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
    ndec = (DEC1 - DEC0) // 10 + 1
    vols, vidx, docs = [], {}, []
    tok: list = []
    nd = Counter()
    freq = Counter()
    forms = defaultdict(Counter)
    post = defaultdict(list)
    local = Counter()          # (word, part, decade) -> count, current volume
    cur = None

    def flush(v):
        if v is None:
            return
        by_shard = defaultdict(list)
        per_part = defaultdict(Counter)
        decs = defaultdict(list)
        for (w, pi, d), c in local.items():
            by_shard[key(w)].append(f"{w}\t{v}\t{pi}\t{d}\t{c}\n")
            per_part[pi][w] += c
            decs[(w, pi)].append([d, c])
        for k, lines in by_shard.items():
            with (out / "_tmp" / f"{k}.tsv").open("a") as fh:
                fh.writelines(lines)
        w_json(out / "top" / f"{vols[v][0]}.json",
               {PARTS[pi]: [[w, decs[(w, pi)]] for w, _ in cnt.most_common(TOP_N.get(PARTS[pi], TOP_OTHER))]
                for pi, cnt in per_part.items()})
        local.clear()

    for p in pieces():
        if p["volume"] not in vidx:
            flush(cur)
            vidx[p["volume"]] = len(vols)
            vols.append([p["volume"], vol_label(p["volume"]), p["canton"], p["coll"], 0])
            tok.append([[0] * (ndec + 1) for _ in PARTS])  # last slot: «ohne Jahr»
        v = cur = vidx[p["volume"]]
        vols[v][4] += 1
        i, d = len(docs), dec(p["year"])
        docs.append([v, int(p["year"] or 0), page_path(p)])
        nd[d] += 1
        seen = set()
        for part, txt in p["parts"].items():
            pi = PARTS.index(part)
            toks = tokens(txt)
            tok[v][pi][d] += len(toks)
            for f, n in Counter(form(t) for t in toks).items():
                w = norm(f)
                freq[w] += n
                forms[w][f] += n
                local[(w, pi, d)] += n
                if w not in seen:
                    seen.add(w)
                    post[w].append(i)
    flush(cur)
    w_json(out / "meta.json", {"parts": PARTS, "part_de": PART_DE, "dec0": DEC0, "ndec": ndec, "vols": vols,
                                "tokens": tok, "pieces_per_dec": [nd.get(k, 0) for k in range(ndec)] + [nd.get(-1, 0)],
                                "min_ix": MIN_IX, "min_tf": MIN_TF})
    w_json(out / "docs.json", docs)
    shards_ix = defaultdict(dict)
    for w, n in freq.items():
        if n < MIN_IX:
            continue
        ps = post[w]
        if len(ps) > MAX_POST:
            ps = [ps[round(j * (len(ps) - 1) / (MAX_POST - 1))] for j in range(MAX_POST)]
        prev, delta = 0, []
        for x in ps:
            delta.append(x - prev)
            prev = x
        shards_ix[key(w)][w] = {"f": dict(forms[w].most_common(12)), "n": len(post[w]), "p": delta}
    for k, obj in shards_ix.items():
        w_json(out / "ix" / f"{k}.json", obj)
    n_ix = sum(len(x) for x in shards_ix.values())
    shards_ix.clear()
    post.clear()
    forms.clear()
    n_tf = 0
    for t in sorted((out / "_tmp").glob("*.tsv")):
        cells = defaultdict(list)
        with t.open() as fh:
            for line in fh:
                w, v, pi, d, c = line.rstrip("\n").split("\t")
                if freq[w] >= MIN_TF:
                    cells[w].append([int(v), int(pi), int(d), int(c)])
        if cells:
            w_json(out / "tf" / f"{t.stem}.json", cells)
            n_tf += len(cells)
    shutil.rmtree(out / "_tmp")
    aggregate(out, vols)
    size = {sub: round(sum(f.stat().st_size for f in (out / sub).glob("*.json")) / 1e6, 1) for sub in ("ix", "tf", "top")}
    size.update({f: round((out / f).stat().st_size / 1e6, 2) for f in ("meta.json", "docs.json")})
    size["largest_ix_shard_mb"] = round(max(f.stat().st_size for f in (out / "ix").glob("*.json")) / 1e6, 2)
    size["largest_tf_shard_mb"] = round(max(f.stat().st_size for f in (out / "tf").glob("*.json")) / 1e6, 2)
    return {"pieces": len(docs), "volumes": len(vols), "words": len(freq), "indexed": n_ix, "with_tf": n_tf, "mb": size}


def aggregate(out: Path, vols: list) -> None:
    """top/_<canton>_<collection>.json: the volumes' top lists summed, so «all volumes of Bern» is one file."""
    groups = defaultdict(list)
    for vol, _lab, canton, coll, _n in vols:
        groups[f"_{canton}_{coll}"].append(vol)
    for g, vs in groups.items():
        acc = defaultdict(lambda: defaultdict(Counter))  # part -> word -> decade -> count
        for vol in vs:
            f = out / "top" / f"{vol}.json"
            if not f.exists():
                continue
            for part, rows in json.loads(f.read_text()).items():
                for w, decs in rows:
                    for d, c in decs:
                        acc[part][w][d] += c
        obj = {}
        for part, words in acc.items():
            ranked = sorted(words.items(), key=lambda x: -sum(x[1].values()))[:TOP_N.get(part, TOP_OTHER)]
            obj[part] = [[w, sorted(decs.items())] for w, decs in ranked]
        (out / "top" / f"{g}.json").write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    print(f"analysis: {build(a.out)} -> {a.out}")


if __name__ == "__main__":
    main()
