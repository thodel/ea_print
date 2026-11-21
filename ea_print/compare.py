"""P1 — compare the trial readings of the same pages across image variants / models.

There is no ground truth: the numbers are disagreement between readings, never quality (a model that hallucinates
fluently disagrees as much as one that reads badly). Read the page ENDS and the flagged diffs, not only the table.

  python -m ea_print.compare [--a x2 --b ext] [--show 3]
"""
from __future__ import annotations

import argparse
import collections
import re

from rapidfuzz.distance import Levenshtein

from .ocr import connect

LABEL = re.compile(r"^\[([A-Z]+)\]\s*$", re.MULTILINE)


def body(t: str) -> str:
    return re.sub(r"\s+", " ", LABEL.sub("", t or "")).strip()


def labels(t: str) -> str:
    return " ".join(LABEL.findall(t or ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a")
    ap.add_argument("--b")
    ap.add_argument("--show", type=int, default=0, help="print the N most divergent pages side by side (ends)")
    a = ap.parse_args()
    con = connect()
    rows = con.execute("SELECT volume, page, variant, model, status, text, seconds, completion_tokens, img_w FROM trials").fetchall()
    by = collections.defaultdict(dict)
    stats = collections.defaultdict(lambda: collections.Counter())
    for v, p, var, model, st, text, sec, ctok, w in rows:
        key = var if model.startswith("qwen") else f"{var}/{model}"
        by[(v, p)][key] = text or ""
        s = stats[key]
        s["pages"] += 1
        s[st] += 1
        s["sec"] += sec or 0
        s["tok"] += ctok or 0
        s["chars"] += len(body(text))
        s["w"] = w or s["w"]
    print("variant\tpages\tok\ttrunc\terr\ts/page\ttok/page\tchars/page")
    for k, s in sorted(stats.items()):
        n = max(s["pages"], 1)
        print(f"{k}\t{s['pages']}\t{s['ok']}\t{s['truncated']}\t{s['error']}\t{s['sec']/n:.0f}\t{s['tok']/n:.0f}\t{s['chars']/n:.0f}")
    keys = sorted(stats)
    pairs = [(a.a, a.b)] if a.a and a.b else [(x, y) for i, x in enumerate(keys) for y in keys[i + 1:]]
    for x, y in pairs:
        d = []
        for (v, p), r in sorted(by.items()):
            if x in r and y in r and r[x] and r[y]:
                d.append((Levenshtein.normalized_distance(body(r[x]), body(r[y])), v, p, labels(r[x]) == labels(r[y])))
        if not d:
            continue
        d.sort(reverse=True)
        print(f"\n{x} vs {y}: {len(d)} pages, mean disagreement {sum(z[0] for z in d)/len(d):.3f}, "
              f"same label sequence {sum(z[3] for z in d)}/{len(d)}")
        for dist, v, p, same in d[:max(a.show, 5)]:
            print(f"  {v}:{p}  {dist:.3f}  labels {'=' if same else '≠'}")
        for dist, v, p, _ in d[:a.show]:
            print(f"\n===== {v}:{p} ({dist:.3f})")
            for k in (x, y):
                print(f"--- {k} (end)\n{by[(v, p)][k][-700:]}")


if __name__ == "__main__":
    main()
