"""Fragenkatalog für den Suchvergleich (docs/PLAN_suche.md, Schritt 1)."""
from __future__ import annotations

import tomllib
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "config" / "suchfragen.toml"
ARTEN = ("gezielt", "umschrieben", "erklaerend", "mehrere")
SPRACHEN = ("de", "fr", "it")


def load(path: Path = PATH) -> list[dict]:
    """Fragen mit Vorgaben: sprache='de', note=''."""
    out = []
    for f in tomllib.loads(path.read_text())["frage"]:
        f = {"sprache": "de", "note": "", **f}
        if f["art"] not in ARTEN or f["sprache"] not in SPRACHEN or not f["erwartet"]:
            raise ValueError(f"Frage {f.get('id')}: art/sprache/erwartet ungültig")
        out.append(f)
    if len({f["id"] for f in out}) != len(out):
        raise ValueError("doppelte Frage-ids")
    return out


def vollstaendig(erwartet: list[str], treffer: list[str], k: int) -> float:
    """Anteil der erwarteten ids unter den ersten k Treffern."""
    top = set(treffer[:k])
    return sum(e in top for e in erwartet) / len(erwartet)
