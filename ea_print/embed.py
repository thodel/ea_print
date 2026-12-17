"""Embeddings of the Abschiede and of the Herrschaft articles (issue #1; as ssrq_print.embed, ssrq #37/#45).

Model: qwen3-embedding-4b on GPUStack (2560 dimensions, multilingual), one request at a time, 32 texts per request;
each vector is cached by model, instruction and text (data/embed.sqlite), so a rebuild only sends new texts. EA has no
priority on GPUStack: while an SSRQ / phone-book / Vernetzte-Schweiz job runs (config/priority.tsv), a pause of
EA_EMBED_YIELD seconds (5) follows every request.

One set, `referat` (the editor's summary, which is most of the EA text). One point per unit:
  Abschied (edition, Beilage, Anhang)   kind of meeting + place + date, then the negotiated points, up to 4,000 chars
  Herrschaft article (#art-N)           section, topic, sub-topic, year, article text

  python -m ea_print.embed            # -> out/embed/referat.npy + referat.json  (runs on tei: scripts/run_embed.sh)
"""
from __future__ import annotations

import argparse
import hashlib
import re
import json
import os
import sqlite3
import time
from collections import Counter
from pathlib import Path

import numpy as np

from . import config

MODEL = "qwen3-embedding-4b"
DIM = 2560
BATCH = 32
INSTRUCT = {"referat": "Instruct: Given the summary of the negotiations of a Swiss federal diet (Tagsatzung) or of an "
                       "article on a common lordship, find texts on the same matter\nQuery: "}
INSTRUCT["punkt"] = INSTRUCT["referat"]   # one space with the Abschiede and articles (issue #1, step 1)
CHUNK = 1500
OUT = config.OUT_DIR / "embed"
CACHE = config.DATA_DIR / "embed.sqlite"
LIMIT = 4000


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.open()] if path.exists() else []


def units() -> list[dict]:
    """{id, volume, part, year, no, title, text} per Abschied and per Herrschaft article."""
    out = []
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for r in jsonl(path):
            if r["part"] in ("herrschaft", "schirmort"):
                sec = (r.get("section") or "").rstrip(". *)")
                for a in r.get("articles") or []:
                    head = " · ".join(x for x in (sec, a.get("topic"), a.get("sub")) if x)
                    t = f"{head}. Art. {a['no']}" + (f" ({a['year']})" if a.get("year") else "") + f". {a['text']}"
                    if len(a["text"]) >= 40:
                        out.append({"id": f"{r['id']}#art-{a['no']}", "volume": r["volume"], "part": r["part"],
                                    "year": a.get("year"), "no": f"Art. {a['no']}", "title": f"{sec}, {a.get('topic') or ''}".strip(", ")[:160],
                                    "text": t[:LIMIT]})
                continue
            head = ", ".join(x for x in (r.get("kind"), r.get("place"), r.get("date_text")) if x)
            body = " ".join(f"{i['sig'] + '. ' if i.get('sig') else ''}{i['text']}" for i in r.get("items") or [])
            if not body:
                body = " ".join(x.get("text", "") for x in r.get("source") or [])
            t = (head + ". " + body).strip(". ")
            if len(t) >= 40:
                out.append({"id": r["id"], "volume": r["volume"], "part": r["part"], "year": r.get("year"),
                            "no": f"{r['no']}{r.get('sub') or ''}" if r["no"] is not None else "",
                            "title": (r.get("kind") or " ".join(r.get("heading") or []))[:160], "text": t[:LIMIT]})
    return out


NOTE_REF = re.compile(r"\b(?:siehe|s\.)\s+Note\)?\.?", re.I)


def point_units(head: bool = False) -> list[dict]:
    """One unit per negotiated point (issue #1, step 1): {id «piece#p-c», piece, year, text}. With `head` the text
    starts with kind, place and year of the Abschied; off by default, since the 2026-12-10 probe showed that the
    head makes points cluster by meeting (56 % of top-5 neighbours from the same piece, 19 % without); points of a piece with a single
    point and pure cross-references are left out (the piece vector serves). Long points come in chunks of CHUNK
    characters (`parts`), averaged after embedding."""
    out = []
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for r in jsonl(path):
            its = [i for i in r.get("items") or [] if i.get("kind") != "verweis" and len(i.get("text") or "") >= 40]
            if len(its) < 2 or r.get("part") in ("herrschaft", "schirmort"):
                continue
            h = ", ".join(x for x in (r.get("kind"), r.get("place"), str(r.get("year") or "")) if x)
            for i in its:
                t = i["text"]
                if m := NOTE_REF.search(t):        # «…; siehe Note.» ends the point: what follows is the editor's note
                    t = t[:m.end()]
                parts = [t[k:k + CHUNK] for k in range(0, min(len(t), 4 * CHUNK), CHUNK)]
                out.append({"id": f'{r["id"]}#{i.get("pid") or "p-" + str(i.get("sig") or 0)}', "piece": r["id"],
                            "year": r.get("year"), "parts": [(h + ". " if head and h else "") + x for x in parts]})
    return out


def embed_texts(kind: str, texts: list[str], client) -> dict[str, np.ndarray]:
    """Vectors for texts, through the cache; new ones from GPUStack (giving way like `embed`)."""
    from .llm_slots import priority_busy
    db = _db()
    keys = {t: _key(kind, t) for t in texts}
    have = {}
    ks = list(set(keys.values()))
    for i in range(0, len(ks), 900):
        q = ks[i:i + 900]
        have.update(db.execute(f"SELECT key, vec FROM emb WHERE key IN ({','.join('?' * len(q))})", q))
    todo = [t for t in dict.fromkeys(texts) if keys[t] not in have]
    pause = float(os.environ.get("EA_EMBED_YIELD", "5"))
    for i in range(0, len(todo), BATCH):
        b = todo[i:i + BATCH]
        vecs = _request([INSTRUCT[kind] + t for t in b], client)
        rows = [(keys[t], np.asarray(v, dtype=np.float16).tobytes()) for t, v in zip(b, vecs)]
        db.executemany("INSERT OR REPLACE INTO emb VALUES (?, ?)", rows)
        db.commit()
        have.update(rows)
        while priority_busy():                 # a priority job runs: wait, do not just slow down
            time.sleep(pause * 6)
    return {t: np.frombuffer(have[keys[t]], dtype=np.float16).astype(np.float32) for t in texts}


def _db() -> sqlite3.Connection:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(CACHE)
    db.execute("CREATE TABLE IF NOT EXISTS emb (key TEXT PRIMARY KEY, vec BLOB)")
    return db


def _key(kind: str, text: str) -> str:
    return hashlib.sha1(f"{MODEL}\n{INSTRUCT[kind]}\n{text}".encode()).hexdigest()


def _request(texts: list[str], client) -> list[list[float]]:
    import httpx
    for attempt in range(6):
        try:
            r = client.post(f"{config.GPUSTACK_BASE_URL}/embeddings", json={"model": MODEL, "input": texts},
                            headers={"Authorization": f"Bearer {config.GPUSTACK_API_KEY}"}, timeout=300)
            r.raise_for_status()
            return [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
        except (httpx.HTTPError, KeyError, ValueError):
            if attempt == 5:
                raise
            time.sleep(10 * (attempt + 1))
    return []


def embed(kind: str = "referat") -> None:
    import httpx
    from .llm_slots import priority_busy
    rows = units()
    db = _db()
    keys = [_key(kind, r["text"]) for r in rows]
    have = set()
    for i in range(0, len(keys), 900):
        q = keys[i:i + 900]
        have.update(k for (k,) in db.execute(f"SELECT key FROM emb WHERE key IN ({','.join('?' * len(q))})", q))
    todo = list(dict((k, r["text"]) for k, r in zip(keys, rows) if k not in have).items())
    print(f"{kind}: {len(rows)} texts, {len(rows) - len(todo)} cached, {len(todo)} to embed", flush=True)
    t0, pause = time.time(), float(os.environ.get("EA_EMBED_YIELD", "5"))
    with httpx.Client() as client:
        for i in range(0, len(todo), BATCH):
            b = todo[i:i + BATCH]
            vecs = _request([INSTRUCT[kind] + t for _, t in b], client)
            db.executemany("INSERT OR REPLACE INTO emb VALUES (?, ?)",
                           [(k, np.asarray(v, dtype=np.float16).tobytes()) for (k, _), v in zip(b, vecs)])
            db.commit()
            if (i // BATCH) % 50 == 0:
                print(f"  {i + len(b)}/{len(todo)} ({time.time() - t0:.0f}s)", flush=True)
            if priority_busy():
                time.sleep(pause)
    OUT.mkdir(parents=True, exist_ok=True)
    X = np.lib.format.open_memmap(OUT / f"{kind}.npy", mode="w+", dtype=np.float16, shape=(len(rows), DIM))
    for i in range(0, len(keys), 900):
        q = keys[i:i + 900]
        got = dict(db.execute(f"SELECT key, vec FROM emb WHERE key IN ({','.join('?' * len(q))})", q))
        for j, k in enumerate(q):
            X[i + j] = np.frombuffer(got[k], dtype=np.float16)
    X.flush()
    meta = [{k: r[k] for k in ("id", "volume", "part", "year", "no", "title")} for r in rows]
    (OUT / f"{kind}.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    print(f"{kind}: {len(rows)} vectors -> {OUT / (kind + '.npy')} ({time.time() - t0:.0f}s)", flush=True)


def embed_points(block: int = 2000) -> None:
    """Set `punkt` (issue #1, step 1): one vector per point, the mean of its chunks -> out/embed/punkt.npy + .json."""
    import httpx
    units = point_units()
    print(f"punkt: {len(units)} points, {sum(len(u['parts']) for u in units)} texts", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    X = np.lib.format.open_memmap(OUT / "punkt.npy", mode="w+", dtype=np.float16, shape=(len(units), DIM))
    t0 = time.time()
    with httpx.Client() as client:
        for i in range(0, len(units), block):
            us = units[i:i + block]
            vec = embed_texts("punkt", [t for u in us for t in u["parts"]], client)
            for j, u in enumerate(us):
                X[i + j] = np.mean([vec[t] for t in u["parts"]], axis=0)
            print(f"  {i + len(us)}/{len(units)} ({time.time() - t0:.0f}s)", flush=True)
    X.flush()
    meta = [{k: u[k] for k in ("id", "piece", "year")} for u in units]
    (OUT / "punkt.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    print(f"punkt: {len(units)} vectors -> {OUT / 'punkt.npy'} ({time.time() - t0:.0f}s)", flush=True)


def reduce(X: np.ndarray, dims: int, block: int = 4096, center: bool = True) -> np.ndarray:
    """PCA to `dims` dimensions in blocks, rows normalised (as ssrq_print.embed.reduce). With center=False the
    projection is onto the top eigenvectors of XᵀX, which keeps the cosine neighbours of the qwen vectors far better
    (they share a large common direction: centring alone drops the top-10 overlap to 0.70; docs/PLAN_suche.md step 6)."""
    n = X.shape[0]
    mean = np.zeros(X.shape[1])
    if center:
        for i in range(0, n, block):
            mean += X[i:i + block].astype(np.float64).sum(0)
        mean /= n
    cov = np.zeros((X.shape[1], X.shape[1]))
    for i in range(0, n, block):
        b = X[i:i + block].astype(np.float64) - mean
        cov += b.T @ b
    w, v = np.linalg.eigh(cov)
    P = v[:, np.argsort(w)[::-1][:dims]].astype(np.float32)
    Y = np.empty((n, dims), dtype=np.float32)
    for i in range(0, n, block):
        Y[i:i + block] = (X[i:i + block].astype(np.float32) - mean.astype(np.float32)) @ P
    Y /= np.linalg.norm(Y, axis=1, keepdims=True) + 1e-9
    return Y


def refresh_meta() -> None:
    """Year, number and title beside the vectors (referat.json, punkt.json, map_referat.json) after corrections in
    out/split. The vectors stay: three digits of a date do not move them; texts that changed more need run_embed.sh."""
    now = {u["id"]: u for u in units()}
    n = Counter()
    for name, rows in ((f, json.loads((OUT / f).read_text())) for f in ("referat.json", "punkt.json") if (OUT / f).exists()):
        for r in rows:
            u = now.get(r["id"] if name == "referat.json" else r["piece"])
            for k in ("year", "no", "title"):
                if u and k in r and r[k] != u[k] and not (name == "punkt.json" and "#art-" in r["id"]):
                    r[k] = u[k]
                    n[f"{name} {k}"] += 1
        (OUT / name).write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
    if (f := OUT / "map_referat.json").exists():
        m = json.loads(f.read_text())
        at = {k: m["fields"].index(k) for k in ("year", "no", "title")}
        for r in m["rows"]:
            for k, i in at.items():
                if (u := now.get(r[0])) and r[i] != u[k]:
                    r[i] = u[k]
                    n[f"{f.name} {k}"] += 1
        f.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")))
    print("embed: meta refreshed", dict(n) or "(nothing changed)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", nargs="?", default="referat", choices=[*INSTRUCT, "meta"],
                    help="meta: no vectors, only year, number and title after corrections in out/split")
    kind = ap.parse_args().kind
    refresh_meta() if kind == "meta" else embed_points() if kind == "punkt" else embed(kind)


if __name__ == "__main__":
    main()
