"""Measure the document comparison before setting weights (issue #1, step 2).

Known pairs: a Herrschaft article and the Abschied it comes from (explicit references «Abschied Nr. …» and the
Sammelverweise pointing at an article, out/verweise/intern.jsonl). From the article, every other unit is ranked;
the share of articles whose own Abschied is among the first 10 is reported for

  referat     cosine of the summary embeddings (referat.npy), as piecelinks uses it
  zeit        exp(-|years| / 5)  (trivially high: the pair is from the same meeting)
  default     the default weights of config/piecelinks.toml (referat rescaled per unit, as piecelinks does)
  punkt       the Abschied scored by its best point (punkt.npy) instead of its summary; Abschiede without
              points keep the summary

Articles carry no register or envoys of their own, so those signals cannot be tested this way; the hand-rated
pairs (linkeval pairs) set them. Also reported: the share of the 10 nearest neighbours from the same volume
(the editor's style, plan «Risiken»).

  python -m ea_print.linkeval            # -> out/linkeval/auto.json
  python -m ea_print.linkeval fit        # ratings.json -> fit.json (weights, threshold, check-pair scores)
  python -m ea_print.linkeval pairs      # -> out/linkeval/pairs.json (120 pairs to rate, signals hidden from the page)
"""
from __future__ import annotations

import json
import math
import random
from collections import defaultdict

import numpy as np

from . import config
from .piecelinks import settings

OUT = config.OUT_DIR / "linkeval"


def _jsonl(p):
    with open(p) as fh:
        for line in fh:
            yield json.loads(line)


def known_pairs(ids: set[str]) -> dict[str, str]:
    """article id -> the Abschied it comes from."""
    pair = {}
    for v in _jsonl(config.OUT_DIR / "verweise" / "intern.jsonl"):
        a, b = v.get("from"), v.get("to")
        if not a or not b:
            continue
        if v.get("anchor") and f"{b}#{v['anchor']}" in ids and "#" not in a:      # Sammelverweis piece -> article
            pair.setdefault(f"{b}#{v['anchor']}", a)
        elif "#" in a and b in ids and "#" not in b:                              # article -> «Abschied Nr. …»
            pair.setdefault(a, b)
    return {a: b for a, b in pair.items() if a in ids and b in ids}


def _norm(x):
    x = x.astype(np.float32)
    return x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-9)


def _rank(scores: np.ndarray, j: int) -> float:
    """1-based rank of column j, ties counted half."""
    s = scores[j]
    return 1 + float((scores > s).sum()) + 0.5 * float((scores == s).sum() - 1)


def _one(a, pos, pairs, cos, pc, year, owner, has_pts, w, k, hits):
    i, t = pos[a], pos[pairs[a]]
    cos = cos.copy()
    cos[i] = -9
    z = np.where(year > 0, np.exp(-np.abs(year - year[i]) / 5), 0.0)
    z[i] = -9
    top = np.sort(cos)[::-1]
    c1, ck = top[0], top[k - 1]
    e = np.clip((cos - ck) / max(c1 - ck, 1e-3), 0, 1)
    default = w.get("referat", 0) * e + w.get("zeit", 0) * z
    default[i] = -9
    # punkt: a piece with points is scored by its best point
    best = np.full(len(cos), -9.0, dtype=np.float32)
    np.maximum.at(best, owner[owner >= 0], pc[owner >= 0])
    pk = np.where(has_pts, best, cos)
    pk[i] = -9
    for name, s in (("referat", cos), ("zeit", z), ("default", default), ("punkt", pk)):
        hits[name].append(_rank(s, t))
    hits["_multi"].append(bool(has_pts[t]))



def auto(sample: int = 3000, seed: int = 1) -> dict:
    meta = json.loads((config.OUT_DIR / "embed" / "referat.json").read_text())
    ids = [m["id"] for m in meta]
    pos = {u: i for i, u in enumerate(ids)}
    X = _norm(np.load(config.OUT_DIR / "embed" / "referat.npy"))
    year = np.array([m.get("year") or -9999 for m in meta], dtype=np.float32)
    vol = [m.get("volume") for m in meta]

    pm = json.loads((config.OUT_DIR / "embed" / "punkt.json").read_text())
    P = _norm(np.load(config.OUT_DIR / "embed" / "punkt.npy"))
    rows_of = defaultdict(list)
    for i, p in enumerate(pm):
        if p["piece"] in pos:
            rows_of[pos[p["piece"]]].append(i)

    pairs = known_pairs(set(ids))
    arts = sorted(pairs)
    random.Random(seed).shuffle(arts)
    arts = arts[:sample]
    w = settings().get("weights", {})
    k = settings().get("limits", {}).get("neighbours", 40)

    # point -> piece index, for the max over a piece's points
    owner = np.full(len(pm), -1)
    for j, rs in rows_of.items():
        owner[rs] = j
    has_pts = np.zeros(len(ids), bool)
    has_pts[list(rows_of)] = True

    hits = defaultdict(list)
    for b0 in range(0, len(arts), 256):
        block = arts[b0:b0 + 256]
        qi = [pos[a] for a in block]
        COS = X[qi] @ X.T
        PC = X[qi] @ P.T
        for q, a in enumerate(block):
            _one(a, pos, pairs, COS[q], PC[q], year, owner, has_pts, w, k, hits)

    res = {"articles": len(arts), "known_pairs": len(pairs), "target_has_points": float(np.mean(hits["_multi"]))}
    multi = np.array(hits["_multi"])
    for name in ("referat", "zeit", "default", "punkt"):
        r = np.array(hits[name])
        res[name] = {"hit@10": round(float((r <= 10).mean()), 3), "hit@1": round(float((r <= 1).mean()), 3),
                     "median_rank": float(np.median(r)),
                     "hit@10_multi": round(float((r[multi] <= 10).mean()), 3) if multi.any() else None}

    # same-volume share among the 10 nearest neighbours
    rng = np.random.default_rng(seed)
    def same_vol(V, vols, n=2000):
        s = rng.choice(len(V), min(n, len(V)), replace=False)
        S = V[s] @ V.T
        S[np.arange(len(s)), s] = -9
        nn = np.argpartition(-S, 10, axis=1)[:, :10]
        return round(float(np.mean([[vols[j] == vols[q] for j in row] for q, row in zip(s, nn)])), 3)
    pvol = [vol[pos[p["piece"]]] if p["piece"] in pos else None for p in pm]
    res["same_volume@10"] = {"referat": same_vol(X, vol), "punkt": same_vol(P, pvol)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "auto.json").write_text(json.dumps(res, indent=1))
    return res




# ---------------------------------------------------------------- hand-rated pairs (plan step 2, «Von Hand»)
SITE = "https://thodel.github.io/ea_print_pages/"
STRATA = (("top", 1, 3, 40), ("mid", 4, 15, 30), ("low", 16, 40, 25), ("register", None, None, 25))


def _units():
    """The units of step 3: every point, every Herrschaft article, and the Abschiede without points (their summary)."""
    from .embed import point_units, units
    meta = json.loads((config.OUT_DIR / "embed" / "referat.json").read_text())
    X = _norm(np.load(config.OUT_DIR / "embed" / "referat.npy"))
    pm = json.loads((config.OUT_DIR / "embed" / "punkt.json").read_text())
    P = _norm(np.load(config.OUT_DIR / "embed" / "punkt.npy"))
    with_pts = {p["piece"] for p in pm}
    keep = [i for i, m in enumerate(meta) if m["id"] not in with_pts]
    text = {u["id"]: u["text"] for u in units()}
    text.update({u["id"]: " ".join(u["parts"]) for u in point_units()})
    ids = [meta[i]["id"] for i in keep] + [p["id"] for p in pm]
    year = [meta[i].get("year") for i in keep] + [p.get("year") for p in pm]
    V = np.vstack([X[keep], P])
    return ids, year, V, text


def _piece_signals():
    """register (IDF cosine), envoys and meeting place per Abschied, as in piecelinks."""
    from .site_map import piece_place
    docs = {d["id"]: d for d in _jsonl(config.OUT_DIR / "superindex" / "documents.jsonl")}
    reg = {pid: {c for cs in (d.get("register") or {}).values() for c in cs} for pid, d in docs.items()}
    from collections import Counter
    df = Counter(c for s in reg.values() for c in s)
    n = max(len(reg), 1)
    idf = {c: math.log(n / f) for c, f in df.items()}
    norm = {pid: math.sqrt(sum(idf[c] ** 2 for c in s)) or 1 for pid, s in reg.items()}
    env = {pid: set(d.get("envoys") or []) for pid, d in docs.items()}
    return docs, reg, df, idf, norm, env, piece_place()


def pairs(n_anchor: int = 500, seed: int = 7) -> list[dict]:
    rnd = random.Random(seed)
    ids, year, V, text = _units()
    piece = [u.split("#")[0] for u in ids]
    docs, reg, df, idf, norm, env, place = _piece_signals()
    df_max = settings().get("limits", {}).get("register_df", 150)
    by_entry = defaultdict(list)
    for pid, s in reg.items():
        for c in s:
            if df[c] <= df_max:
                by_entry[c].append(pid)
    rows_of = defaultdict(list)
    for j, p in enumerate(piece):
        rows_of[p].append(j)

    def sig(a, b, cos, c1, ck, rank):
        pa, pb = piece[a], piece[b]
        ra, rb = reg.get(pa, set()), reg.get(pb, set())
        sh = ra & rb
        r = sum(idf[c] ** 2 for c in sh) / (norm.get(pa, 1) * norm.get(pb, 1)) if sh else 0.0
        ea, eb = env.get(pa, set()), env.get(pb, set())
        g = len(ea & eb) / math.sqrt(len(ea) * len(eb)) if ea and eb else 0.0
        ya, yb = year[a], year[b]
        z = math.exp(-abs(int(ya) - int(yb)) / 5) if ya and yb else 0.0
        o = 1.0 if place.get(pa) and place.get(pa) == place.get(pb) else 0.0
        e = min(1.0, max(0.0, (cos - ck) / max(c1 - ck, 1e-3)))
        return {"cos": round(float(cos), 4), "rank": rank, "referat": round(e, 3), "register": round(r, 3),
                "gesandte": round(g, 3), "zeit": round(z, 3), "ort": o, "years": abs(int(ya) - int(yb)) if ya and yb else None,
                "same_volume": pa.rsplit("-", 1)[0] == pb.rsplit("-", 1)[0]}

    want = {s: m for s, _, _, m in STRATA}
    got = defaultdict(list)
    seen = set()
    anchors = rnd.sample(range(len(ids)), n_anchor)
    for b0 in range(0, len(anchors), 128):
        blk = anchors[b0:b0 + 128]
        S = V[blk] @ V.T
        for q, a in enumerate(blk):
            if all(len(got[s]) >= want[s] for s in want):
                break
            if len(text.get(ids[a], "")) < 80:
                continue
            s = S[q].copy()
            s[rows_of[piece[a]]] = -9                         # other points of the same Abschied do not count
            top = np.argpartition(-s, 40)[:40]
            top = top[np.argsort(-s[top])]
            c1, ck = float(s[top[0]]), float(s[top[-1]])
            order = [name for name, *_ in STRATA]
            rnd.shuffle(order)
            for name in order:
                if len(got[name]) >= want[name]:
                    continue
                if name == "register":
                    sc = defaultdict(float)
                    for c in reg.get(piece[a], ()):
                        if df[c] <= df_max:
                            for p in by_entry[c]:
                                if p != piece[a]:
                                    sc[p] += idf[c] ** 2
                    near = {piece[j] for j in top}
                    cands = [p for p, _ in sorted(sc.items(), key=lambda x: -x[1])[:30] if p not in near and rows_of.get(p)]
                    if not cands:
                        continue
                    p = rnd.choice(cands)
                    b = max(rows_of[p], key=lambda j: s[j])
                    rank = int((s > s[b]).sum()) + 1
                else:
                    lo, hi = next((l, h) for nm, l, h, _ in STRATA if nm == name)
                    r0 = rnd.randint(lo, hi)
                    b, rank = int(top[r0 - 1]), r0
                key = tuple(sorted((ids[a], ids[b])))
                if key in seen or len(text.get(ids[b], "")) < 80:
                    continue
                seen.add(key)
                got[name].append({"a": ids[a], "b": ids[b], "stratum": name, **sig(a, b, float(s[b]), c1, ck, rank)})
                break
    out = [p for name in want for p in got[name][:want[name]]]
    rnd.shuffle(out)
    for i, p in enumerate(out):
        p["pid"] = f"q{i + 1:03d}"
        p["set"] = "fit" if i < 80 else "check"
    return out, text, docs


def _label(u: str, docs: dict) -> str:
    p = u.split("#")[0]
    d = docs.get(p, {})
    vol = (d.get("volume") or p.rsplit("-", 1)[0]).replace("EA_", "EA ").replace("_", "/")
    bits = [vol, f"Nr. {d['no']}{d.get('sub') or ''}" if d.get("no") is not None else p.rsplit("-", 1)[-1],
            d.get("place"), d.get("date") or (str(d["year"]) if d.get("year") else None)]
    if "#" in u:
        bits.append(u.split("#")[1].replace("art-", "Art. ").replace("p-", "Punkt "))
    return ", ".join(str(x) for x in bits if x)


def write_pairs():
    ps, text, docs = pairs()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pairs.json").write_text(json.dumps(ps, ensure_ascii=False, indent=0))
    from .site import piece_file
    def side(u):
        pid, _, anc = u.partition("#")
        url = f"{SITE}v/{pid.split('-', 1)[0]}/{piece_file(pid)}" + (f"#{anc}" if anc else "")
        return {"id": u, "label": _label(u, docs), "text": text[u][:1500], "url": url}
    page = [{"pid": p["pid"], "a": side(p["a"]), "b": side(p["b"])} for p in ps]
    (OUT / "pairs_page.json").write_text(json.dumps(page, ensure_ascii=False))
    from collections import Counter
    print(len(ps), "pairs", Counter(p["stratum"] for p in ps), "different volume",
          sum(not p["same_volume"] for p in ps), "years>10", sum((p["years"] or 0) > 10 for p in ps))


# ---------------------------------------------------------------- weights from the rated pairs
FIT_SIGNALS = ("referat", "register", "gesandte", "zeit", "ort")


def fit(ratings: dict[str, str]) -> dict:
    """Non-negative logistic fit of «related» (same business or related topic) on the 80 fit pairs; weights scaled to
    sum to 1 (verweis stays as it is); the threshold maximises F1 on the fit pairs and is checked
    on the 40 check pairs. `ratings`: pid -> same | topic | none."""
    from scipy.optimize import minimize
    ps = [p for p in json.loads((OUT / "pairs.json").read_text()) if p["pid"] in ratings]
    X = {k: np.array([[p[s] for s in FIT_SIGNALS] for p in ps if p["set"] == k], float) for k in ("fit", "check")}
    y = {k: np.array([ratings[p["pid"]] != "none" for p in ps if p["set"] == k], float) for k in ("fit", "check")}
    same = {k: np.array([ratings[p["pid"]] == "same" for p in ps if p["set"] == k], float) for k in ("fit", "check")}

    def loss(v):
        z = X["fit"] @ v[:-1] + v[-1]
        return float(np.sum(np.logaddexp(0, z) - y["fit"] * z)) + 0.01 * float(v[:-1] @ v[:-1])
    n = len(FIT_SIGNALS)
    r = minimize(loss, np.r_[np.full(n, 0.5), -1.0], bounds=[(0, None)] * n + [(None, None)], method="L-BFGS-B")
    w = r.x[:-1]
    w = w / w.sum() if w.sum() > 0 else w
    def prf(k, t):
        pred = X[k] @ w >= t
        tp = float((pred & (y[k] > 0)).sum())
        prec = tp / max(pred.sum(), 1)
        rec = tp / max((y[k] > 0).sum(), 1)
        return prec, rec, 2 * prec * rec / max(prec + rec, 1e-9)
    cands = sorted(set(np.round(X["fit"] @ w, 3)))
    t = max(cands, key=lambda c: prf("fit", c)[2]) if cands else 0.0
    res = {"weights": {s: round(float(x), 3) for s, x in zip(FIT_SIGNALS, w)}, "threshold": round(float(t), 3),
           "n": {k: int(len(y[k])) for k in y}, "related_share": {k: round(float(y[k].mean()), 2) for k in y if len(y[k])},
           "same_share": {k: round(float(same[k].mean()), 2) for k in y if len(y[k])}}
    for k in ("fit", "check"):
        if len(y[k]):
            pr, rc, f = prf(k, t)
            res[k] = {"precision": round(pr, 2), "recall": round(rc, 2), "f1": round(f, 2)}
    by = defaultdict(list)
    for p in ps:
        by[p["stratum"]].append(ratings[p["pid"]])
    res["by_stratum"] = {k: {v: vs.count(v) for v in ("same", "topic", "none")} for k, vs in by.items()}
    (OUT / "fit.json").write_text(json.dumps(res, indent=1))
    return res


def main():
    import sys
    if sys.argv[1:] == ["pairs"]:
        write_pairs()
    elif sys.argv[1:] == ["fit"]:                     # out/linkeval/ratings.json: {pid: same|topic|none}
        print(json.dumps(fit(json.loads((OUT / "ratings.json").read_text())), indent=1))
    else:
        print(json.dumps(auto(), indent=1))


if __name__ == "__main__":
    main()
