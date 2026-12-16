"""Vergleichsseite der Suche (docs/PLAN_suche.md, Schritt 7): s/suchvergleich.html + s/suchvergleich.json.

Liest den gespeicherten Bericht out/suche/vergleich.json (`python -m ea_print.suchvergleich`), ohne Modell. Oben
stehen Aussagen, die nur aus den Zahlen des Berichts gebildet werden (`statements`); tests/test_suchvergleich_page.py
rechnet sie aus den Werten je Frage nach. Darunter die Zusammenfassung je Art und Modus, die Tabelle der Fragen mit
den Rängen der erwarteten Abschiede und, für eine gewählte Frage, die drei Trefferlisten nebeneinander
(site_assets/suchvergleich.js).
"""
from __future__ import annotations

import json
from html import escape as e
from pathlib import Path

from . import config
from .suchvergleich import LABELS, MODELS

SRC = config.OUT_DIR / "suche" / "vergleich.json"
KEYS = [("alle", "alle"), ("gezielt", "gezielt"), ("umschrieben", "umschrieben"), ("erklaerend", "erklärend"),
        ("mehrere", "mehrere"), ("sprache:fr", "französisch"), ("sprache:it", "italienisch")]
ART_DE = {"gezielt": "gezielte Suche", "umschrieben": "andere Formulierung", "erklaerend": "erklärende Frage",
          "mehrere": "mehrere Quellen"}
TOP = 5


def f2(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def v5(rep: dict, mode: str, key: str = "alle") -> float:
    return rep["modi"][mode][key]["v5"]


def statements(rep: dict) -> list[str]:
    """Aussagen nur aus den Zahlen (Vollständig@5)."""
    modes = list(rep["modi"])
    best = max(modes, key=lambda m: v5(rep, m))
    small = [m for m in modes if m != "lex" and not m.endswith(":qwen4b")]
    best_small = max(small, key=lambda m: v5(rep, m))
    it_best = max(modes, key=lambda m: v5(rep, m, "sprache:it"))
    out = [
        f"Am besten schneidet {mode_de(best)} ab: Vollständig@5 {f2(v5(rep, best))} über alle "
        f"{rep['modi'][best]['alle']['n']} Fragen.",
        f"Unter den kleinen Modellen, die im Browser laufen können, liegt {mode_de(best_small)} vorn "
        f"({f2(v5(rep, best_small))}); die wörtliche Suche allein erreicht {f2(v5(rep, 'lex'))}.",
        f"Die freie Suche der Website (kombiniert) erreicht {f2(v5(rep, 'kombi:seite'))}, nach Bedeutung allein "
        f"{f2(v5(rep, 'sem:seite'))}.",
        f"multilingual-e5-small, das Modell des Basler Vorbilds, kommt allein auf {f2(v5(rep, 'sem:e5s'))} und "
        f"bleibt damit {'unter' if v5(rep, 'sem:e5s') < v5(rep, 'lex') else 'über'} der wörtlichen Suche.",
        f"Italienische Fragen finden kaum etwas: Der beste Modus ({mode_de(it_best)}) erreicht "
        f"{f2(v5(rep, it_best, 'sprache:it'))} bei {rep['modi'][it_best]['sprache:it']['n']} Fragen.",
    ]
    for art in ("gezielt", "umschrieben"):
        b = max(("lex", "sem:seite", "kombi:seite"), key=lambda m: v5(rep, m, art))
        out.append(f"Bei Fragen der Art «{ART_DE[art]}» ist auf der Website {mode_de(b)} am besten "
                   f"({f2(v5(rep, b, art))}).")
    return out


def mode_de(m: str) -> str:
    if m == "lex":
        return "die wörtliche Suche"
    if m.endswith(":seite"):
        return "die " + ("kombinierte Suche" if m.startswith("kombi") else "Suche nach Bedeutung") + " der Website"
    kind, model = m.split(":")
    return f"{LABELS[model]}, {'kombiniert' if kind == 'kombi' else 'nach Bedeutung'}"


def doc_labels(ids: set[str]) -> dict[str, list]:
    from .site_fulltext import art_meta, piece_meta
    pm, am = piece_meta(), art_meta()
    out = {}
    for d in ids:
        piece, _, art = d.partition("#art-")
        lab, year, link = pm.get(piece, (piece, None, ""))
        if art:
            lab, year = am.get(d, (f"{lab}, Art. {art}", year))
            link = f"{link}#art-{art}"
        out[d] = [lab, year, link]
    return out


def page_data(rep: dict) -> dict:
    ids: set[str] = set()
    fr = []
    for q in rep["fragen"]:
        m = {k: [r["v3"], r["v5"], r["raenge"], r["treffer"][:TOP]] for k, r in q["modi"].items()}
        ids |= set(q["erwartet"]) | {d for r in m.values() for d in r[3]}
        fr.append({"id": q["id"], "art": q["art"], "sprache": q["sprache"], "text": q["text"],
                   "erwartet": q["erwartet"], "m": m})
    return {"modi": rep["modi"], "labels": LABELS, "models": [m for m in MODELS], "fragen": fr,
            "docs": doc_labels(ids)}


def summary_table(rep: dict) -> str:
    head = "".join(f"<th>{e(lab)}</th>" for _, lab in KEYS)
    rows = []
    for m in ("lex", *(f"{k}:{x}" for x in MODELS for k in ("sem", "kombi"))):
        if m not in rep["modi"]:
            continue
        a = rep["modi"][m]
        name = LABELS["lex"] if m == "lex" else f"{LABELS[m.split(':')[1]]} · " \
            f"{'kombiniert' if m.startswith('kombi') else 'nach Bedeutung'}"
        cls = ' class="seite"' if m.endswith(":seite") else ""
        cells = "".join(f'<td title="Vollständig@3 {f2(a[k]["v3"])}, {a[k]["n"]} Fragen">{f2(a[k]["v5"])}</td>'
                        if k in a else "<td>–</td>" for k, _ in KEYS)
        rows.append(f"<tr{cls}><th scope=row>{e(name)}</th>{cells}</tr>")
    return (f'<table class="pieces sv-sum"><thead><tr><th>Modus</th>{head}</tr></thead><tbody>{"".join(rows)}'
            "</tbody></table>")


def build(out: Path, write) -> int:
    if not SRC.exists():
        print("site_suchvergleich: out/suche/vergleich.json fehlt, übersprungen")
        return 0
    from .site import BUILD, page
    rep = json.loads(SRC.read_text())
    write(out / "s" / "suchvergleich.json", json.dumps(page_data(rep), ensure_ascii=False, separators=(",", ":")))
    n = len(rep["fragen"])
    body = (
        '<h1>Suchvergleich</h1><p class="intro">Wie gut findet die <a href="volltext.html">freie Suche</a> die '
        f'richtigen Abschiede? Gemessen an einem Katalog von {n} Fragen auf Deutsch, Französisch und Italienisch in vier '
        'Arten: gezielte Suche nach einem Namen oder Stichwort, andere Formulierung (heutige Wörter für etwas, das der '
        'Text anders sagt), erklärende Fragen (Warum, Wie) und Fragen, deren Antwort über mehrere Abschiede verteilt '
        'ist. Zu jeder Frage stehen die erwarteten Abschiede, Beilagen oder Herrschaftsartikel fest, im Text '
        'nachgeprüft. <b>Vollständig@5</b> ist der Anteil der erwarteten, die unter den ersten fünf Treffern stehen '
        '(gezählt je Abschied, die beste Stelle zählt), gemittelt über die Fragen. Fragen mit mehr als fünf '
        'Erwartungen können 1 nicht erreichen. Nach dem Vorbild des Basler '
        '<a href="https://dokumentation.stadtgeschichtebasel.ch/frag-mich-was/vergleich.html">«Frag mich was»</a>. '
        'Die Seite zeigt einen gespeicherten Bericht und lädt kein Modell.</p>'
        '<section class="sv-findings"><h2>Ergebnisse</h2><ul>'
        + "".join(f"<li>{e(s)}</li>" for s in statements(rep))
        + '</ul><p class="meta">Wenige Fragen je Spalte (6 bis 19): Unterschiede unter etwa 0,05 sind Zufall.</p></section>'
        '<section><h2>Zusammenfassung</h2><p class="meta">Vollständig@5 je Art (deutsche Fragen) und Sprache; '
        'Vollständig@3 im Tooltip. «Kombiniert» verbindet die wörtliche Suche mit der nach Bedeutung (Reciprocal Rank '
        'Fusion, k = 60). Qwen3-Embedding-4B ist für den Browser zu gross und dient als Referenz (ohne Aktenstücke).</p>'
        + summary_table(rep) + '</section>'
        '<section><h2>Fragen</h2><p class="sv-pick"><label>Modell <select id="svmodel"></select></label></p>'
        '<p class="meta">Ränge der erwarteten Abschiede unter den ersten 100 (– = nicht darunter). Eine Frage anklicken '
        'zeigt die ersten fünf Treffer der drei Modi nebeneinander.</p>'
        '<div id="svdetail" class="sv-detail"></div>'
        '<table class="pieces sv-q"><thead><tr><th>Frage</th><th>Art</th><th>wörtlich</th><th>nach Bedeutung</th>'
        '<th>kombiniert</th></tr></thead><tbody id="svrows"></tbody></table></section>')
    write(out / "s" / "suchvergleich.html", page("Suchvergleich", body, 1, [("Freie Suche", "s/volltext.html"),
                                                                          ("Suchvergleich", "")],
          head=f'<script defer src="../assets/suchvergleich.js?v={BUILD}"></script>'))
    return n
