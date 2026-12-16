"""Suchvergleich (docs/PLAN_suche.md, Schritt 3): Fragenkatalog gegen lexikalische, semantische und kombinierte
Suche, je Abschied zusammengefasst (beste Stelle zählt).

  lex          BM25 (k1 1.5, b 0.75) über `superindex.norm`-Wörter aller Einheiten
  sem:<m>      Kosinus mit den Vektoren aus Schritt 2 (e5s, gemma, qwen06) und qwen4b (punkt.npy + referat.npy,
               ohne Aktenstücke) als Referenz
  kombi:<m>    RRF über Einheiten: 1/(60 + Rang lex) + 1/(60 + Rang sem), je Liste die ersten 1 000

Kennzahlen: Vollständig@3 und @5 je Frage (`suchfragen.vollstaendig`), Mittel je Art und Sprache, dazu der Rang
jedes erwarteten Abschieds (bis 100). Bericht: out/suche/vergleich.json.

  python -m ea_print.suchvergleich
"""
from __future__ import annotations

import gzip
import json
import math
import re
import sys
from collections import Counter, defaultdict

import numpy as np
from scipy import sparse

from . import config, suchfragen
from .superindex import norm

D = config.OUT_DIR / "suche"
V = D / "vec"
SETS = ("punkt", "einheit", "akten")
MODELS = ("e5s", "gemma", "qwen06", "qwen4b", "seite")
# «seite»: what s/volltext.html computes — embeddinggemma documents cut to 256 dims, int8 per row
# (site_fulltext.quantise), questions from the q4 ONNX model the browser loads (gemma_onnxq4_frage.npy)
LABELS = {"lex": "wörtlich (BM25)", "e5s": "multilingual-e5-small", "gemma": "embeddinggemma-300m",
          "qwen06": "Qwen3-Embedding-0.6B", "qwen4b": "Qwen3-Embedding-4B (Referenz)",
          "seite": "Freie Suche, wie auf der Seite (embeddinggemma, 256 Dim., q4)"}
TOP, RRF_K, DEPTH = 1000, 60, 100
STOP = set(norm("der die das den dem des ein eine einer eines und oder in im an am auf aus bei mit von vom zu zum "
                "zur fur uber wie was wer wem warum wurde wurden ist sind war sollte sollten sich nicht als dass "
                "le la les de du des et en pour par un une qui que pourquoi il ils ont a au aux dans "
                "il lo la le i gli di del della dei delle e per nel nei che").split())


def doc(uid: str) -> str:
    """Abschied (oder Herrschaftsartikel) einer Einheit."""
    return re.split(r"#(?:p-|akt-)", uid)[0]


def tokens(s: str) -> list[str]:
    return [w for w in norm(s).split() if len(w) > 1 and w not in STOP]


class BM25:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        vocab: dict[str, int] = {}
        rows, cols, vals, lens = [], [], [], []
        for i, t in enumerate(texts):
            c = Counter(tokens(t))
            lens.append(sum(c.values()))
            for w, n in c.items():
                rows.append(i)
                cols.append(vocab.setdefault(w, len(vocab)))
                vals.append(n)
        tf = sparse.csr_matrix((vals, (rows, cols)), shape=(len(texts), len(vocab)), dtype=np.float32)
        dl = np.asarray(lens, np.float32)
        df = np.bincount(tf.indices, minlength=len(vocab))
        self.idf = np.log(1 + (len(texts) - df + 0.5) / (df + 0.5)).astype(np.float32)
        tf = tf.tocoo()
        denom = tf.data + k1 * (1 - b + b * dl[tf.row] / dl.mean())
        self.W = sparse.csc_matrix((tf.data * (k1 + 1) / denom, (tf.row, tf.col)), shape=tf.shape)
        self.vocab = vocab

    def scores(self, q: str) -> np.ndarray:
        ix = [self.vocab[w] for w in set(tokens(q)) if w in self.vocab]
        if not ix:
            return np.zeros(self.W.shape[0], np.float32)
        return np.asarray(self.W[:, ix] @ self.idf[ix]).ravel()


def ranked(s: np.ndarray, n: int = TOP) -> np.ndarray:
    top = np.argpartition(-s, min(n, len(s) - 1))[:n]
    return top[np.argsort(-s[top])]


def docs_of(units: np.ndarray, uids: list[str], n: int = DEPTH) -> list[str]:
    out: list[str] = []
    for j in units:
        d = doc(uids[j])
        if d not in out:
            out.append(d)
            if len(out) >= n:
                break
    return out


def rrf(*lists: np.ndarray) -> np.ndarray:
    sc: dict[int, float] = defaultdict(float)
    for L in lists:
        for r, j in enumerate(L):
            sc[int(j)] += 1 / (RRF_K + r + 1)
    return np.asarray(sorted(sc, key=lambda j: -sc[j]))


def load():
    rows = [json.loads(x) for x in gzip.open(D / "texte.jsonl.gz", "rt", encoding="utf-8")]
    texts = {r["id"]: " ".join(r["parts"]) for r in rows if r["set"] in SETS}
    ids = {s: json.loads((V / f"{s}_ids.json").read_text()) for s in (*SETS, "frage")}
    return texts, ids


def run() -> dict:
    texts, ids = load()
    uids = [u for s in SETS for u in ids[s]]
    fr = {f["id"]: f for f in suchfragen.load()}
    qids = ids["frage"]
    print(f"BM25 über {len(uids)} Einheiten …", file=sys.stderr)
    bm = BM25([texts[u] for u in uids])
    lex = {q: ranked(bm.scores(fr[q]["text"])) for q in qids}
    modes: dict[str, dict[str, list[str]]] = {"lex": {q: docs_of(lex[q], uids) for q in qids}}
    for m in MODELS:
        if m == "qwen4b":     # Referenz: GPUStack-Vektoren ohne Aktenstücke
            E = config.OUT_DIR / "embed"
            mu = [r["id"] for f in ("punkt.json", "referat.json") for r in json.loads((E / f).read_text())]
            X = np.vstack([np.load(E / f) for f in ("punkt.npy", "referat.npy")]).astype(np.float32)
            X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-12
            pos = {u: i for i, u in enumerate(uids)}
            known = [i for i, u in enumerate(mu) if u in pos]      # articles embedded later are not in the comparison
            X, remap = X[known], np.asarray([pos[mu[i]] for i in known])
        elif m == "seite":
            from .site_fulltext import DIMS, quantise
            q8, sc = quantise(np.vstack([np.load(V / f"gemma_{s}.npy") for s in SETS]))
            X = q8.astype(np.float32) * sc[:, None]
            remap = np.arange(len(uids))
        else:
            X = np.vstack([np.load(V / f"{m}_{s}.npy") for s in SETS]).astype(np.float32)
            remap = np.arange(len(uids))
        Q = np.load(V / ("gemma_onnxq4_frage.npy" if m == "seite" else f"{m}_frage.npy")).astype(np.float32)
        if m == "seite":
            Q = Q[:, :DIMS] / np.linalg.norm(Q[:, :DIMS], axis=1, keepdims=True)
        S = Q @ X.T
        del X
        sem = {q: remap[ranked(S[i])] for i, q in enumerate(qids)}
        modes[f"sem:{m}"] = {q: docs_of(sem[q], uids) for q in qids}
        modes[f"kombi:{m}"] = {q: docs_of(rrf(lex[q], sem[q]), uids) for q in qids}
        print(f"  {m} fertig", file=sys.stderr)
    report = {"fragen": [], "modi": {}}
    for q in qids:
        f = fr[q]
        e = {"id": q, "art": f["art"], "sprache": f["sprache"], "text": f["text"], "erwartet": f["erwartet"],
             "modi": {}}
        for mode, res in modes.items():
            hits = res[q]
            e["modi"][mode] = {"v3": suchfragen.vollstaendig(f["erwartet"], hits, 3),
                               "v5": suchfragen.vollstaendig(f["erwartet"], hits, 5),
                               "raenge": [hits.index(x) + 1 if x in hits else None for x in f["erwartet"]],
                               "treffer": hits[:10]}
        report["fragen"].append(e)
    for mode in modes:
        by: dict[str, list] = defaultdict(list)
        for e in report["fragen"]:
            r = e["modi"][mode]
            for key in ("alle", e["art"] if e["sprache"] == "de" else None, f"sprache:{e['sprache']}"):
                if key:
                    by[key].append((r["v3"], r["v5"]))
        report["modi"][mode] = {k: {"n": len(v), "v3": round(sum(a for a, _ in v) / len(v), 3),
                                    "v5": round(sum(b for _, b in v) / len(v), 3)} for k, v in by.items()}
    (D / "vergleich.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    return report


def table(report: dict) -> str:
    keys = ["alle", "gezielt", "umschrieben", "erklaerend", "mehrere", "sprache:fr", "sprache:it"]
    head = "| Modus | " + " | ".join(k.replace("sprache:", "") for k in keys) + " |"
    out = [head, "|" + "---|" * (len(keys) + 1)]
    for mode, agg in report["modi"].items():
        out.append(f"| {mode} | " + " | ".join(f"{agg[k]['v5']:.2f}" if k in agg else "–" for k in keys) + " |")
    return "\n".join(out)


if __name__ == "__main__":
    print(table(run()))
