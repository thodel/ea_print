"""Runs on asteraix (venv with torch + sentence-transformers): embeds texte.jsonl.gz with the small candidate
models of docs/PLAN_suche.md step 2. Per model and set: <model>_<set>.npy (float16, L2-normalised mean of the
parts) and <set>_ids.json. Questions (set «frage») get the model's query prompt, everything else the document one.

  python suche_embed_remote.py texte.jsonl.gz outdir [model ...]
  CUDA_VISIBLE_DEVICES= nice -n 19 python …      # on the CPU while a training has the GPUs
"""
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

MODELS = {   # name: (hf id, document prefix/prompt, query prefix/prompt, max tokens)
    "e5s": ("intfloat/multilingual-e5-small", "passage: ", "query: ", 512),
    "gemma": ("google/embeddinggemma-300m", "title: none | text: ", "task: search result | query: ", 1024),
    "qwen06": ("Qwen/Qwen3-Embedding-0.6B", "",
               "Instruct: Given a question about the Swiss federal diet (Tagsatzung) and its records, "
               "retrieve the passages that answer it\nQuery: ", 1024),
}


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    names = sys.argv[3:] or list(MODELS)
    out.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(x) for x in gzip.open(src, "rt", encoding="utf-8")]
    sets = {}
    for r in rows:
        sets.setdefault(r["set"], []).append(r)
    for s, rs in sets.items():
        (out / f"{s}_ids.json").write_text(json.dumps([r["id"] for r in rs], ensure_ascii=False))
    for name in names:
        hf, doc, query, maxlen = MODELS[name]
        kw = {"model_kwargs": {"torch_dtype": torch.bfloat16}} if name != "e5s" and torch.cuda.is_available() else \
            {"model_kwargs": {"torch_dtype": torch.float32}}
        m = SentenceTransformer(hf, device="cuda" if torch.cuda.is_available() else "cpu", **kw)
        m.max_seq_length = maxlen
        for s, rs in sets.items():
            t0 = time.time()
            pre = query if s == "frage" else doc
            texts, owner = [], []
            for i, r in enumerate(rs):
                for p in r["parts"]:
                    texts.append(pre + p)
                    owner.append(i)
            order = sorted(range(len(texts)), key=lambda i: -len(texts[i]))   # length-sorted batches
            V = m.encode([texts[i] for i in order], batch_size=64, normalize_embeddings=True,
                         convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
            X = np.zeros((len(rs), V.shape[1]), np.float32)
            np.add.at(X, np.asarray(owner)[order], V)
            X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-12
            np.save(out / f"{name}_{s}.npy", X.astype(np.float16))
            print(f"{name} {s}: {len(rs)} units, {len(texts)} texts, dim {X.shape[1]}, {time.time() - t0:.0f}s",
                  flush=True)
        del m
        torch.cuda.empty_cache()
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
