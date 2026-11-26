"""Map of the Abschiede and Herrschaft articles by similarity, in 2D and 3D (issue #1; as ssrq_print.embmap, ssrq #50).

From out/embed/referat.npy (ea_print.embed): PCA to 50 dimensions, then UMAP (cosine, 30 neighbours, fixed seed) in
2 and 3 dimensions; HDBSCAN groups the 2D map, each group named by the words it has far more often than the whole
corpus (TF-IDF over titles and the start of the text). Runs on the Mac (umap-learn), only the coordinates are kept.

  python -m ea_print.embmap        # -> out/embed/map_referat.json
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import Counter

import numpy as np

from .embed import OUT, reduce

STOP = set("der die das und oder von zu zum zur im in an auf für mit dem den des ein eine einer eines ist sind wird "
           "werden nach bei aus über wegen sowie auch als so dass daß sich nicht es er sie man wie was wo hat haben "
           "art abschied orte ort stände stand tag gesandten herren".split())


def stems(t: str) -> list[str]:
    return [w[:7] for w in re.findall(r"[a-zäöüß]{4,}", (t or "").lower()) if w not in STOP]


def names(groups: np.ndarray, texts: list[str], top: int = 3) -> dict[int, str]:
    st = [stems(t) for t in texts]
    full = {}
    for t in texts:
        for w in re.findall(r"[A-Za-zÄÖÜäöüß]{4,}", t or ""):
            full.setdefault(w.lower()[:7], Counter())[w] += 1
    df = Counter(s for x in st for s in set(x))
    n = len(st)
    out = {}
    for g in sorted(set(groups.tolist()) - {-1}):
        idx = np.where(groups == g)[0]
        tf = Counter(s for i in idx for s in set(st[i]))
        score = {s: (c / len(idx)) * math.log(n / df[s]) for s, c in tf.items() if c >= 3}
        best = sorted(score.items(), key=lambda x: -x[1])[:top]
        out[g] = ", ".join(full[s].most_common(1)[0][0] if s in full else s for s, _ in best)
    return out


def build(kind: str = "referat") -> None:
    import umap
    from sklearn.cluster import HDBSCAN
    t0 = time.time()
    X = np.load(OUT / f"{kind}.npy", mmap_mode="r")
    meta = json.loads((OUT / f"{kind}.json").read_text())
    Y = reduce(X, dims=min(50, X.shape[0] - 1))
    nn = min(30, max(5, X.shape[0] // 20))
    xy = umap.UMAP(n_components=2, n_neighbors=nn, min_dist=0.1, metric="cosine", random_state=42).fit_transform(Y)
    xyz = umap.UMAP(n_components=3, n_neighbors=nn, min_dist=0.1, metric="cosine", random_state=42).fit_transform(Y)
    mcs = max(8, X.shape[0] // 250)
    groups = HDBSCAN(min_cluster_size=mcs, min_samples=min(10, mcs)).fit_predict(xy)
    texts = [m["title"] for m in meta]
    gname = names(groups, texts)
    lim = lambda a: (a - a.min(0)) / (a.max(0) - a.min(0) + 1e-9)  # noqa: E731
    PART = {"edition": "Abschied", "beilagen": "Beilage", "anhang": "Anhang", "herrschaft": "Herrschaftsartikel",
            "schirmort": "Schirmortsartikel"}
    rows = [[m["id"], m["volume"], m["volume"].split("_")[1] if "_" in m["volume"] else m["volume"], m["year"],
             m["no"], m["title"], PART.get(m["part"], m["part"]), "v"] for m in meta]
    out = {"set": kind, "fields": ["id", "volume", "band", "year", "no", "title", "part", "coll"], "rows": rows,
           "xy": np.round(lim(xy), 4).tolist(), "xyz": np.round(lim(xyz), 4).tolist(), "group": groups.tolist(),
           "groups": {str(g): n for g, n in gname.items()}}
    dst = OUT / f"map_{kind}.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(f"{kind}: {len(rows)} points, {len(gname)} groups ({int((groups == -1).sum())} without) -> {dst} "
          f"({time.time() - t0:.0f}s)", flush=True)


if __name__ == "__main__":
    build()
