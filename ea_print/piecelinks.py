"""Document comparison (issue #1; after ssrq_print#37–#41): for every Abschied and Herrschaft article the related
ones, from five signals, each scaled to 0–1:

  referat    cosine of the embeddings of the editor's summary (out/embed/referat.npy), rescaled per unit: its
             nearest neighbour is 1, its 40th is 0 (the Herrschaft series lie far closer to each other than the
             Beilagen do, a corpus-wide scale would hide the second Landfriede behind them)
  register   shared entries of the super-register, IDF-weighted cosine (an entry in more than `register_df` pieces
             proposes no pairs, but still counts)
  gesandte   shared envoys: shared / sqrt(|a| · |b|)
  zeit       exp(-|year difference| / 5)
  ort        the same meeting place (ea_print.site_map.piece_place)
  verweis    an explicit reference between the two (out/verweise/intern.jsonl): always listed

Weights in config/piecelinks.toml; the site re-ranks in the browser when the reader changes them.

  python -m ea_print.piecelinks      # -> out/superindex/piecelinks.jsonl
"""
from __future__ import annotations

import json
import math
import tomllib
from collections import Counter, defaultdict
from functools import cache

import numpy as np

from . import config

SIGNALS = ("referat", "register", "gesandte", "zeit", "ort", "verweis")


def settings() -> dict:
    p = config.CONFIG_DIR / "piecelinks.toml"
    return tomllib.loads(p.read_text()) if p.exists() else {"weights": {}, "limits": {}}


def _jsonl(p):
    return [json.loads(x) for x in p.open()] if p.exists() else []


def embedding_neighbours(k: int) -> tuple[list[dict], dict[str, list[tuple[str, float]]], float, float]:
    """Top-k cosine neighbours of every unit; also the median and the 99.9th percentile of the neighbour cosines."""
    meta = json.loads((config.OUT_DIR / "embed" / "referat.json").read_text())
    x = np.load(config.OUT_DIR / "embed" / "referat.npy").astype(np.float32)
    from .site_fulltext import article_units       # articles that start otherwise today (or are gone) have no vector
    arts = article_units()
    keep = [i for i, m in enumerate(meta) if "#art-" not in m["id"] or arts.get(m["id"], (None, False))[1]]
    meta, x = [meta[i] for i in keep], x[keep]
    x /= np.linalg.norm(x, axis=1, keepdims=True) + 1e-9
    ids = [m["id"] for m in meta]
    nb: dict[str, list[tuple[str, float]]] = {}
    sims_all = []
    for s in range(0, len(x), 2048):
        sim = x[s:s + 2048] @ x.T
        for i in range(sim.shape[0]):
            sim[i, s + i] = -1
        top = np.argpartition(-sim, k, axis=1)[:, :k]
        for i, row in enumerate(top):
            vals = sim[i, row]
            order = np.argsort(-vals)
            nb[ids[s + i]] = [(ids[row[j]], float(vals[j])) for j in order]
            sims_all.append(vals[order[:10]])
    allv = np.concatenate(sims_all)
    return meta, nb, float(np.median(allv)), float(np.percentile(allv, 99.9))


def main():
    cfg = settings()
    w = cfg.get("weights", {})
    lim = cfg.get("limits", {})
    k, keep, df_max = lim.get("neighbours", 40), lim.get("keep", 24), lim.get("register_df", 150)

    meta, nb, lo, hi = embedding_neighbours(k)
    year = {m["id"]: m.get("year") for m in meta}
    docs = {d["id"]: d for d in _jsonl(config.OUT_DIR / "superindex" / "documents.jsonl")}
    for pid, d in docs.items():
        if d.get("year") and pid not in year:
            year[pid] = d["year"]
    from .site_map import piece_place
    place = piece_place()

    # register: IDF-weighted sets
    reg = {pid: {c for cs in (d.get("register") or {}).values() for c in cs} for pid, d in docs.items()}
    df = Counter(c for s in reg.values() for c in s)
    n = max(len(reg), 1)
    idf = {c: math.log(n / f) for c, f in df.items()}
    norm = {pid: math.sqrt(sum(idf[c] ** 2 for c in s)) or 1 for pid, s in reg.items()}
    by_entry = defaultdict(list)
    for pid, s in reg.items():
        for c in s:
            if df[c] <= df_max:
                by_entry[c].append(pid)
    # envoys
    env = {pid: set(d.get("envoys") or []) for pid, d in docs.items() if d.get("envoys")}
    by_env = defaultdict(list)
    for pid, s in env.items():
        for c in s:
            by_env[c].append(pid)
    # explicit references, in both directions; a reference to a Herrschaft article goes to the article
    units = set(year)
    ver: dict[str, set[str]] = defaultdict(set)
    for v in _jsonl(config.OUT_DIR / "verweise" / "intern.jsonl"):
        a, b = v.get("from"), v.get("to")
        if not a or not b:
            continue
        if v.get("anchor") and f'{b}#{v["anchor"]}' in units:
            b = f'{b}#{v["anchor"]}'
        if a != b:
            ver[a].add(b)
            ver[b].add(a)

    def signals(a: str, b: str, cos: float | None, c1: float, ck: float) -> list:
        ra, rb = reg.get(a, set()), reg.get(b, set())
        shared = ra & rb
        r = math.fsum(idf[c] ** 2 for c in shared) / (norm.get(a, 1) * norm.get(b, 1)) if shared else 0.0
        ea, eb = env.get(a, set()), env.get(b, set())
        g = len(ea & eb) / math.sqrt(len(ea) * len(eb)) if ea and eb else 0.0
        ya, yb = year.get(a), year.get(b)
        z = math.exp(-abs(int(ya) - int(yb)) / 5) if ya and yb else 0.0
        o = 1.0 if place.get(a) and place.get(a) == place.get(b.split("#")[0]) else 0.0
        e = 0.0 if cos is None else min(1.0, max(0.0, (cos - ck) / max(c1 - ck, 1e-3)))
        return [round(e, 3), round(r, 3), round(g, 3), round(z, 3), o, 1.0 if b in ver.get(a, ()) else 0.0,
                len(shared), len(ea & eb)]

    def score(s: list) -> float:
        return sum(w.get(k, 0) * s[i] for i, k in enumerate(SIGNALS))

    def best(a: str, partners: Counter, n: int = 30) -> list[tuple[str, float]]:
        """The n heaviest partners; of equal ones the nearest in time, then by id. (most_common took them in the order
        of a set, which Python changes from run to run: 2,400 lists differed without any change in the data.)"""
        ya = int(year.get(a) or 0)
        return sorted(partners.items(), key=lambda t: (-round(t[1], 6), abs(int(year.get(t[0]) or 0) - ya), t[0]))[:n]

    out = config.OUT_DIR / "superindex" / "piecelinks.jsonl"
    stats = Counter()
    with out.open("w") as fh:
        for a in sorted(units | set(docs)):
            cand: dict[str, float | None] = {b: c for b, c in nb.get(a, [])}
            # register and envoy partners (the 30 with most shared weight each)
            rs = Counter()
            for c in reg.get(a, ()):
                if df[c] <= df_max:
                    for b in by_entry[c]:
                        if b != a:
                            rs[b] += idf[c] ** 2
            for b, _ in best(a, rs):
                cand.setdefault(b, None)
            es = Counter(b for c in env.get(a, ()) for b in by_env[c] if b != a)
            for b, m in best(a, es):
                if m >= 2:
                    cand.setdefault(b, None)
            for b in ver.get(a, ()):
                cand.setdefault(b, None)
            if not cand:
                continue
            own = nb.get(a) or [("", 1.0)]
            c1, ck = own[0][1], own[-1][1]
            rows = [[b, *signals(a, b, c, c1, ck)] for b, c in cand.items()]
            rows.sort(key=lambda r: (-round(score(r[1:]), 9), r[0]))
            kept = rows[:keep] + [r for r in rows[keep:] if r[6]]
            stats["units"] += 1
            stats["links"] += len(kept)
            stats["verweis"] += sum(1 for r in kept if r[6])
            fh.write(json.dumps({"id": a, "links": kept}, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"piecelinks: {stats['units']} units, {stats['links']} links ({stats['verweis']} explicit); "
          f"referat cosine median {lo:.3f}, top {hi:.3f}")


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------- site: «Verwandte Abschiede» on a piece page

SIGNAL_DE = {"referat": "Referat", "register": "Register", "gesandte": "Gesandte", "zeit": "Zeit", "ort": "Ort",
             "verweis": "Verweis"}


@cache
def _links() -> dict[str, list]:
    p = config.OUT_DIR / "superindex" / "piecelinks.jsonl"
    return {x["id"]: x["links"] for x in map(json.loads, p.open())} if p.exists() else {}


@cache
def _titles() -> dict[str, tuple]:
    """unit id -> (label, year) for pieces and Herrschaft articles."""
    from .site_register import piece_label
    out = {}
    p = config.OUT_DIR / "embed" / "referat.json"
    for m in json.loads(p.read_text()) if p.exists() else []:
        if "#" in m["id"]:
            out[m["id"]] = (f'{m["title"]} ({m["no"]})', m.get("year"))
    for d in _jsonl(config.OUT_DIR / "superindex" / "documents.jsonl"):
        out[d["id"]] = (f'{piece_label(d["id"])} {d.get("title") or ""}'.strip(), d.get("year"))
    return out


def reason(s: list) -> str:
    """'Referat 0.84 · 4 gemeinsame Registereinträge · 3 gemeinsame Gesandte · Verweis'"""
    e, r, g, z, o, v, nr, ng = s
    parts = []
    if v:
        parts.append("Verweis")
    if e >= .05:
        parts.append(f"Referat {e:.2f}")
    if nr:
        parts.append(f"{nr} gemeinsame Registereinträge" if nr > 1 else "1 gemeinsamer Registereintrag")
    if ng:
        parts.append(f"{ng} gemeinsame Gesandte" if ng > 1 else "1 gemeinsamer Gesandter")
    if o:
        parts.append("gleicher Tagungsort")
    return " · ".join(parts)


def related_section(pid: str, show: int = 10) -> str:
    """On a piece page (depth 3): the related Abschiede and articles, ranked by the default weights; the reader can
    change the weights («Gewichte»), app.js re-ranks the rows from their data-s."""
    from html import escape as e
    from .site_register import piece_href
    links = _links().get(pid)
    if not links:
        return ""
    w = settings().get("weights", {})
    titles = _titles()
    rows = []
    for b, *s in links:
        lab, y = titles.get(b, (b, None))
        sc = sum(w.get(k, 0) * s[i] for i, k in enumerate(SIGNALS))
        rows.append((sc, f'<li data-s="{",".join(str(x) for x in s[:6])}"><a href="{e(piece_href(b, "../../../"))}">'
                         f'{e(lab[:140])}</a>{" <span class=meta>" + str(y) + "</span>" if y else ""}'
                         f'<br><span class="meta">{e(reason(s))}</span></li>'))
    rows.sort(key=lambda x: -x[0])
    sliders = "".join(f'<label>{SIGNAL_DE[k]} <input type="range" min="0" max="1" step="0.05" value="{w.get(k, 0)}" '
                      f'data-k="{i}"></label>' for i, k in enumerate(SIGNALS))
    return (f'<section class="related"><h2>Verwandte Abschiede</h2>'
            f'<p class="meta">Nach Referat (Einbettung), gemeinsamen Registereinträgen und Gesandten, Zeit, Tagungsort '
            f'und ausdrücklichen Verweisen.</p><details class="weights"><summary>Gewichte</summary>{sliders}</details>'
            f'<ol class="verwandt" data-show="{show}">{"".join(h for _, h in rows)}</ol>'
            f'{"<button class=more type=button>alle " + str(len(rows)) + " zeigen</button>" if len(rows) > show else ""}'
            '</section>')
