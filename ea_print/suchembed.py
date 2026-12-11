"""Kleine Einbettungen für die freie Suche (docs/PLAN_suche.md, Schritt 2).

`export` schreibt alle Einheiten der Suche mit ihren Teilen nach out/suche/texte.jsonl.gz:
  punkt  – Punkte aus `embed.point_units` (ids wie punkt.json)
  einheit – Abschiede ohne Punkte, Beilagen, Anhang, Herrschaftsartikel aus `embed.units` (ids wie referat.json)
  akten  – Wortlaut der Aktenstücke (`source`) in Abschnitten zu CHUNK Zeichen, id «Stück#akt-k»
und die Fragen aus config/suchfragen.toml. Gerechnet wird auf asteraix mit scripts/suche_embed_remote.py, das
nur diese Datei braucht; zurück kommen je Modell und Satz ein .npy (float16, normiert, Mittel der Teile) und die
ids in derselben Reihenfolge.

  python -m ea_print.suchembed            # export
"""
from __future__ import annotations

import gzip
import json
import sys

from . import config, embed, suchfragen

OUT = config.OUT_DIR / "suche"


def akten_units() -> list[dict]:
    out = []
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for r in embed.jsonl(path):
            t = " ".join((x.get("text") or "").strip() for x in r.get("source") or []).strip()
            for k in range(0, len(t), embed.CHUNK):
                part = t[k:k + embed.CHUNK]
                if len(part) >= 200 or k == 0 and len(part) >= 40:
                    out.append({"id": f"{r['id']}#akt-{k // embed.CHUNK}", "piece": r["id"], "year": r.get("year"),
                                "parts": [part]})
    return out


def export() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    n = {}
    with gzip.open(OUT / "texte.jsonl.gz", "wt", encoding="utf-8") as f:
        def put(s, u):
            n[s] = n.get(s, 0) + 1
            f.write(json.dumps({"set": s, **u}, ensure_ascii=False) + "\n")
        for u in embed.point_units():
            put("punkt", {"id": u["id"], "piece": u["piece"], "year": u["year"], "parts": u["parts"]})
        for u in embed.units():
            t = u["text"]
            put("einheit", {"id": u["id"], "piece": u["id"].split("#")[0], "year": u["year"],
                            "parts": [t[k:k + embed.CHUNK] for k in range(0, len(t), embed.CHUNK)]})
        for u in akten_units():
            put("akten", u)
        for q in suchfragen.load():
            put("frage", {"id": q["id"], "piece": "", "year": None, "parts": [q["text"]]})
    print(n, OUT / "texte.jsonl.gz", file=sys.stderr)


if __name__ == "__main__":
    export()
