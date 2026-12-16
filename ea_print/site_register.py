"""Site pages of the registers (ea_print.register, ea_print.superindex):

  r/index.html                      super-register: types with counts, Gesandtenregister, search box
  r/<type>/<L>.html                 entries by type and initial letter, references resolved to pieces
  r/gesandte/<L>.html               Gesandtenregister (from the piece descriptions) by initial letter
  v/<VOL>/register.html             the printed register of one volume, parsed, references linked
  s/documents.html (+ .json)        super-Stückverzeichnis of all volumes
and, on every piece page, the section "Im Register" (piece_section).
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from functools import cache
from html import escape
from pathlib import Path

from . import config, lang
from .superindex import TYPES, norm

TYPE_DE = {"persons": "Personen", "families": "Familien", "places": "Orte", "orgs": "Körperschaften",
           "subjects": "Sachen", "envoys": "Gesandte"}
ROLE_DE = {"G": "Gesandter", "M": "M.", "L": "L."}
PART_DE = {"edition": "Abschiede", "beilagen": "Beilagen", "anhang": "Anhang", "herrschaft": "Herrschaftsangelegenheiten",
           "schirmort": "Schirmortsangelegenheiten"}


def e(s) -> str:
    return escape(str(s or ""), quote=True)


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.open()] if path.exists() else []


def letter(label: str) -> str:
    n = norm(label)
    return n[0].upper() if n and n[0].isalpha() else "_"


@cache
def data() -> dict:
    d = config.OUT_DIR / "superindex"
    clusters = {}
    for fname in TYPES.values():
        for c in jsonl(d / f"{fname}.jsonl"):
            c["_f"] = fname
            clusters[c["id"]] = c
    envoys = {c["id"]: c for c in jsonl(d / "envoys.jsonl")}
    docs = {x["id"]: x for x in jsonl(d / "documents.jsonl")}
    return {"clusters": clusters, "envoys": envoys, "docs": docs}


def piece_href(pid: str, up: str) -> str:
    vol, rest = pid.split("-", 1)
    anchor = ""
    if "#" in rest:
        rest, anchor = rest.split("#", 1)
        anchor = "#" + anchor
    from .site import slug
    return f"{up}v/{vol}/d/{slug(rest)}.html{anchor}"


def piece_label(pid: str) -> str:
    d = data()["docs"].get(pid.split("#")[0])
    vol, rest = pid.split("-", 1)
    art = f", Art. {pid.split('#art-')[1]}" if "#art-" in pid else ""
    if d and d.get("no") is not None:
        return f"{vol_label(vol)} Nr. {d['no']}{d.get('sub') or ''}"
    if d:
        return f"{vol_label(vol)} {(d.get('title') or rest).rstrip('. *)')[:40]}{art}"
    return f"{vol_label(vol)} {rest}"


def vol_label(vol: str) -> str:
    special = {"EA_1_REG": "EA 1 (Register 1864)", "EA_1_1839": "EA 1 (1. Ausg. 1839)"}
    if vol in special:
        return special[vol]
    t = vol.split("_")[1:]
    if t and t[-1] in ("I", "II"):
        return "EA " + "/".join(t[:-1]) + " " + t[-1]
    return "EA " + "/".join(t)


def refs_html(refs: list[dict], up: str) -> str:
    """Pages as printed, each linked to the pieces it falls in (or to the page browser)."""
    out = []
    for r in refs:
        lab = r.get("page", "").removeprefix("R:") + (f"–{r['to']}" if r.get("to") else "") + (f" {r['f']}." if r.get("f") else "")
        lab = f"({lab})" if r.get("indirect") else lab
        if r.get("ed"):                                   # Register 1864: pages of the first edition (1839)
            lab = f"{r['ed']}: {lab}"
        if r.get("count", 1) > 1:
            lab += f" ({r['count']}×)"
        pre = ""
        if r.get("role") or r.get("year") or r.get("ort"):
            role = ROLE_DE.get(r.get("role"), r.get("role") or "")
            ort = f" ({r['ort']})" if r.get("ort") else ""
            pre = f'<span class="meta">{e((role + ort).strip())}{" " + e(r["year"]) if r.get("year") else ""}</span> '
        targets = (r.get("arts") or [])[:1] or r.get("pieces") or []
        if targets:
            links = " ".join(f'<a href="{e(piece_href(p, up))}" title="{e(piece_label(p))}">{e(lab) if i == 0 else "+"}</a>'
                             for i, p in enumerate(targets[:3]))
            out.append(pre + links)
        elif r.get("pb") and r.get("volume"):
            idx = int(r["pb"].rsplit("_p", 1)[1]) - 1
            out.append(pre + f'<a href="{up}v/{e(r["volume"])}/p.html#{idx}" class="pg" title="Seite (noch keinem Stück zugeordnet)">{e(lab)}</a>')
        else:
            out.append(pre + e(lab))
    return " · ".join(out)


def cluster_li(c: dict, up: str) -> str:
    var = ", ".join(x for x in c.get("variants", []) if x != c["label"])[:300]
    desc = "; ".join(c.get("descriptions") or [])[:400]
    vols = ", ".join(vol_label(v) for v in c.get("volumes") or [])
    subs = "".join(f'<li>{e(s["label"])} {refs_html(s["refs"], up)}</li>' for s in c.get("subs") or [])
    see = (' <span class="meta">→ s. ' + ", ".join(e(s) for s in c["see"]) + "</span>") if c.get("see") else ""
    fam = f' <span class="meta">(Familie {e(c["family"])})</span>' if c.get("family") and c["family"] != c["label"] else ""
    orte = list(dict.fromkeys(r["ort"] for r in c.get("refs") or [] if r.get("ort")))
    fam += f' <span class="meta">[{e(", ".join(orte))}]</span>' if orte else ""
    fam += "".join(f'<span id="{e(m)}"></span>' for m in c.get("merged") or [])   # old anchors of merged entries
    return (f'<li id="{e(c["id"])}" class="{e(c["_f"])}"><b>{e(c["label"])}</b>{fam}'
            f'{(" <span class=var>(" + e(var) + ")</span>") if var else ""}{(" — " + e(desc)) if desc else ""}{see}'
            f' <span class="ty">{e(vols)}</span>'
            f'{envoy_links(c, up)}{authority_links(c)}{quellenwerk(c)}<div class="refs">{refs_html(c.get("refs") or [], up)}</div>'
            f'{("<ul class=subs>" + subs + "</ul>") if subs else ""}</li>')


def envoy_links(c: dict, up: str) -> str:
    """Register person -> Gesandtenregister ('wahrscheinlich' marked with ?)."""
    envs = data()["envoys"]
    xs = []
    for x in c.get("envoys") or []:
        en = envs.get(x["id"])
        if not en:
            continue
        yrs = f' {en["years"][0]}' + (f'–{en["years"][1]}' if en["years"][1] != en["years"][0] else "") if en.get("years") else ""
        q = "" if x["conf"] == "sicher" else " ?"
        xs.append(f'<a href="{up}r/gesandte/{letter(en["label"])}.html#{e(en["id"])}" title="{e(x["conf"])}">'
                  f'{e(en["label"])} ({e(en.get("ort") or "")}{e(yrs)}, {len(en["appearances"])}×){q}</a>')
    return f'<div class="meta">Gesandter: {" · ".join(xs)}</div>' if xs else ""


def authority_links(c: dict) -> str:
    """HLS, Wikidata, GND, SSRQ of a register person ('?' = wahrscheinlich, by name, dates and Stand only)."""
    a = c.get("authority") or {}
    xs = []
    if h := a.get("hls"):
        q = "" if h["conf"] == "sicher" else " ?"
        life = f' ({h.get("birth") or "?"}–{h.get("death") or "?"})'
        if h.get("via") == "wikidata":
            xs.append(f'<a href="https://hls-dhs-dss.ch/de/articles/{e(h["id"])}/" title="über Wikidata">HLS{q}</a>')
        else:
            xs.append(f'<a href="https://hls-dhs-dss.ch/de/articles/{e(h["id"])}/" title="{e(h["conf"])}">HLS: '
                      f'{e(h.get("title") or h["id"])}{e(life)}{q}</a>')
    if w := a.get("wd"):                                  # Wikidata without an HLS article of our own match
        q = "" if w["conf"] == "sicher" else " ?"
        life = f' ({w.get("birth") or "?"}–{w.get("death") or "?"})'
        xs.append(f'<a href="https://www.wikidata.org/wiki/{e(w["id"])}" title="{e(w["conf"])}">Wikidata: '
                  f'{e(w.get("title") or w["id"])}{e(life)}{q}</a>')
    elif a.get("wikidata"):
        xs.append(f'<a href="https://www.wikidata.org/wiki/{e(a["wikidata"])}">Wikidata {e(a["wikidata"])}</a>')
    if a.get("gnd"):
        xs.append(f'<a href="https://d-nb.info/gnd/{e(a["gnd"])}">GND</a>')
    for x in a.get("ssrq") or []:
        q = "" if x["conf"] == "sicher" else " ?"
        xs.append(f'<a href="{e(x["url"])}" title="{e(x["conf"])}">SSRQ{(" " + e(x["per"])) if x.get("per") else ""}{q}</a>')
    for x in a.get("kf") or []:
        q = "" if x["conf"] == "sicher" else " ?"
        xs.append(f'<a href="{e(x["url"])}" title="{e(x["conf"])}">Königsfelden{q}</a>')
    return f'<div class="meta">Normdaten: {" · ".join(xs)}</div>' if xs else ""


QW_URL = "https://thodel.github.io/qw_print_pages/g/index.html#"


QW_TSV = Path(__file__).resolve().parent.parent / "config" / "qw_links.tsv"


@cache
def qw_links(path: Path = QW_TSV) -> dict[str, list[dict]]:
    """Entries of the Quellenwerk's super-register by EA entry. The table is made by qw_print.link_ea (thodel/qw_print), which
    shows the same pairs the other way; copy <reg>/ea_links.tsv here after a new run."""
    out = defaultdict(list)
    if path.exists():
        with path.open() as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                out[r["ea_id"]].append(r)
    return dict(out)


def quellenwerk(c: dict) -> str:
    """'Quellenwerk' line of a register entry ('?' = wahrscheinlich; the evidence in the title)."""
    rows = [r for i in dict.fromkeys([c["id"], *(c.get("merged") or [])]) for r in qw_links().get(i, [])]
    xs = {r["qw_id"] + r["qw_label"]: f'<a href="{QW_URL}{e(r["qw_id"])}" title="{e(r["evidence"])}">{e(r["qw_label"])}'
          f'{"" if r["status"] == "sicher" else " ?"}</a>' for r in rows}
    return f'<div class="meta">Quellenwerk: {" · ".join(xs.values())}</div>' if xs else ""


def person_links(c: dict, up: str) -> str:
    """Gesandtenregister -> register persons."""
    cl = data()["clusters"]
    xs = [f'<a href="{up}r/persons/{letter(cl[i]["label"])}.html#{e(i)}">{e(cl[i]["label"])}</a> '
          f'<span class="ty">{e(", ".join(vol_label(v) for v in cl[i].get("volumes") or []))}</span>'
          for i in c.get("persons") or [] if i in cl]
    return f'<div class="meta">Im Register: {" · ".join(xs)}</div>' if xs else ""


def envoy_li(c: dict, up: str) -> str:
    yrs = f'{c["years"][0]}–{c["years"][1]}' if c.get("years") and c["years"][0] != c["years"][1] else \
        str(c["years"][0]) if c.get("years") else ""
    apps = " · ".join(f'<a href="{e(piece_href(a["piece"], up))}">{e(a.get("year") or "")} {e(a.get("place") or "")}</a>'
                      for a in c["appearances"])
    am = "; ".join(c.get("aemter") or [])[:300]
    var = ", ".join(x for x in c["variants"] if x != c["label"])[:200]
    return (f'<li id="{e(c["id"])}" class="persons"><b>{e(c["label"])}</b> <span class="ty">{e(c.get("ort") or "")}'
            f'{" · " + yrs if yrs else ""} · {len(c["appearances"])}×</span>'
            f'{(" <span class=var>(" + e(var) + ")</span>") if var else ""}{("<div>" + e(am) + "</div>") if am else ""}'
            f'{person_links(c, up)}<div class="refs">{apps}</div></li>')


def piece_section(pid: str) -> str:
    """'Im Register' on a piece page (depth 3)."""
    d = data()
    doc = d["docs"].get(pid)
    if not doc or not doc.get("register"):
        return ""
    rows = []
    for fname in TYPES.values():
        typ = next(t for t, f in TYPES.items() if f == fname)
        cids = doc["register"].get(typ) or []
        lis = [d["clusters"][c] for c in cids if c in d["clusters"]]
        if lis:
            rows.append(f'<dt>{TYPE_DE[fname]}</dt><dd>' + " · ".join(
                f'<a href="../../../r/{fname}/{letter(c["label"])}.html#{e(c["id"])}">{e(c["label"])}</a>' for c in lis) + "</dd>")
    return f'<section class="register"><h2>Im Register</h2><dl class="sb">{"".join(rows)}</dl></section>' if rows else ""


def envoy_href(pid: str, i: int) -> str | None:
    """Link from the i-th envoy of a piece to the Gesandtenregister (depth 3)."""
    d = data()
    doc = d["docs"].get(pid)
    ids = (doc or {}).get("envoys") or []
    if i >= len(ids) or ids[i] not in d["envoys"]:
        return None
    return f"../../../r/gesandte/{letter(d['envoys'][ids[i]]['label'])}.html#{ids[i]}"


def build(out: Path, page, write) -> dict:
    d = data()
    counts = {}
    by_type = defaultdict(list)
    for c in d["clusters"].values():
        by_type[c["_f"]].append(c)
    first = {}
    for fname, cl in list(by_type.items()) + [("gesandte", list(d["envoys"].values()))]:
        by = defaultdict(list)
        for c in cl:
            by[letter(c["label"])].append(c)
        letters = sorted(by)
        if not letters:
            continue
        first[fname], counts[fname] = letters[0], len(cl)
        title = "Gesandte" if fname == "gesandte" else TYPE_DE[fname]
        nav = " ".join(f'<a href="{L}.html">{L}</a>' for L in letters)
        intro = ('<p class="meta">Aus den Gesandtenlisten der Abschiede (Stückbeschreibung), nach Name und Ort; '
                 'mehr als 30 Jahre zwischen zwei Auftritten trennen zwei Personen gleichen Namens. „Im Register“ verknüpft mit '
                 'dem Personenregister der Bände: gleicher Name und dieselbe Abschiedsseite, sonst gleicher voller Name '
                 'als einziger Gesandter der Zeit (im Personenregister mit „?“ markiert).</p>') if fname == "gesandte" else \
                ('<p class="meta">Aus den gedruckten Registern der Bände (Materien-, Orts- und Personenregister). Die Zahlen sind die '
                 'gedruckten Seiten; ein Link führt zum Abschied, in dem die Seite steht. „Normdaten“: HLS (mit Wikidata '
                 'und GND), für Personen ohne HLS-Artikel Wikidata, SSRQ und Königsfelden, maschinell über Name, Lebensdaten und Stand zugeordnet; „?“ heisst wahrscheinlich, '
                 'ohne „?“ belegt durch die Gesandtenlisten bzw. die HLS-Id im SSRQ-Register. „Quellenwerk“ führt zum '
                 '<a href="https://thodel.github.io/qw_print_pages/g/index.html">Super-Register des Quellenwerks zur Entstehung der '
                 'Schweizerischen Eidgenossenschaft</a>, maschinell abgeglichen: gleiche Kennung bei passendem Namen, Name und Stand, '
                 'bei Personen Name und Jahre der Stücke, bei Sachen gleiche Schreibung.</p>')
        for L in letters:
            lis = "".join(envoy_li(c, "../../") if fname == "gesandte" else cluster_li(c, "../../")
                          for c in sorted(by[L], key=lambda c: (norm(c["label"]), c.get("years") or [0])))
            write(out / "r" / fname / f"{L}.html",
                  page(f"{title} {L}", f'<h1>{title} — {L}</h1><p class="letters">{nav}</p>{intro}'
                       f'<input class="filter" placeholder="filtern …" data-target="rl"><ul id="rl" class="reg">{lis}</ul>', 2,
                       [("Register", "r/index.html"), (title, f"r/{fname}/{letters[0]}.html"), (L, "")]))
    rep_p = config.OUT_DIR / "superindex" / "report.json"
    rep = json.loads(rep_p.read_text()) if rep_p.exists() else {}
    vols = ", ".join((f'<a href="../v/{v}/register.html">{e(vol_label(v))}</a>' if (out / "v" / v / "register.html").exists()
                      else e(vol_label(v))) + f' ({s["entries"]} Einträge, '
                     f'{round(100 * (s.get("piece_share") or 0))} % der Seitenverweise einem Stück zugeordnet)'
                     for v, s in (rep.get("volumes") or {}).items())
    body = ('<h1>Register</h1><p>Die gedruckten Register der Bände, maschinell gegliedert und zu einem Super-Register '
            'zusammengeführt, nach Typ getrennt. Jede Seitenangabe ist mit dem Abschied verknüpft, in dem sie steht. '
            'Dazu das Gesandtenregister aus den Stückbeschreibungen: wer wann für welchen Ort an einer Tagsatzung sass.</p>'
            '<form class="searchbar" action="../s/suche.html"><input class="q" name="q" type="search" '
            'placeholder="Name, Ort, Begriff suchen …"><button type="submit">Suchen</button></form><ul class="types">'
            + "".join(f'<li><a href="{f}/{first[f]}.html">{"Gesandte" if f == "gesandte" else TYPE_DE[f]}</a> ({counts[f]})</li>'
                      for f in ["persons", "families", "places", "orgs", "subjects", "gesandte"] if f in counts) + "</ul>"
            + (f'<h2>Bandregister</h2><p>{vols}</p>' if vols else "")
            + '<p class="meta">Stand: alle Bände nach dem vollen Lesedurchgang (Gemini, November 2026) gegliedert; '
              'Zusammenführungen und Korrekturen von Hand laufend.</p>')
    write(out / "r" / "index.html", page("Register", body, 1, [("Register", "")]))

    # super-Stückverzeichnis (rows for app.js #dtab: id, volume, part, no, year, date, title, "")
    from .site_map import piece_place
    langs = {r["id"]: lang.languages(lang.piece_texts(r))
             for p in sorted((config.OUT_DIR / "split").glob("*.jsonl")) for r in jsonl(p)}
    ort = piece_place()  # the normalised meeting place, for the Ort facet (k/orte.html links here with #ort=…)
    rows = [[x["id"], x["volume"], x["part"], f'{x["no"]}{x.get("sub") or ""}' if x["no"] is not None else "",
             x.get("year"), x.get("date") or "", (x.get("title") or "") + (f' ({x["place"]})' if x.get("place") else ""), "",
             ort.get(x["id"], ""), " ".join(langs.get(x["id"], []))]
            for x in d["docs"].values()]
    rows.sort(key=lambda r: (r[4] or 9999, r[1], r[0]))
    if rows:
        write(out / "s" / "documents.json", json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
        write(out / "s" / "documents.html", page("Stückverzeichnis", (
            '<h1>Stückverzeichnis aller Bände</h1><p class="meta">Daten stehen wie im Druck und sind nicht umgerechnet: bis '
            '1583 julianischer Kalender (alter Stil), danach je nach Ort alter oder neuer Stil; die meisten reformierten '
            'Orte wechselten erst 1701. Die Sprachen sind maschinell bestimmt: Stücke mit mindestens '
            f'{lang.MIN_WORDS} Wörtern Latein, Französisch oder Italienisch, auch in Zitaten und Anmerkungen.</p><div class="filters"><input id="dq" class="filter" placeholder="Titel, Ort …">'
            '<select id="dc"><option value="">alle Teile</option>' +
            "".join(f'<option value="{k}">{e(n)}</option>' for k, n in PART_DE.items()) +
            '</select><select id="do"><option value="">alle Tagungsorte</option>' +
            "".join(f'<option>{e(o)}</option>' for o, _ in Counter(r[8] for r in rows if r[8]).most_common()) +
            '</select><select id="dl" aria-label="Sprache des Wortlauts"><option value="">alle Sprachen</option>' +
            "".join(f'<option value="{k}">mit {n} ({sum(k in r[9].split() for r in rows)})</option>'
                    for k, n in lang.LANG_DE.items()) +
            '</select><div class="ctl wide" id="dyears"></div><span id="dn"></span></div>'
            '<table class="pieces" id="dtab"><thead><tr><th>Band</th><th>Nr.</th><th>Datum</th><th>Titel</th></tr></thead>'
            '<tbody></tbody></table>'), 1, [("Stückverzeichnis", "")]))
    return {"clusters": len(d["clusters"]), "envoys": len(d["envoys"]), "documents": len(rows)}


def volume_register(out: Path, name: str, label: str, page, write) -> int:
    ix = jsonl(config.OUT_DIR / "index" / f"{name}.jsonl")
    if not ix:
        return 0
    from .superindex import Resolver
    res = Resolver(name)
    items, sec = [], None
    for x in ix:
        if x["section"] != sec:
            sec = x["section"]
            head = sec.rstrip(".") if sec and sec not in ("Seite",) and not sec.startswith("Register zu") else "Register"
            items.append(f'<li class="grp"><h3>{e(head)}</h3></li>')
        depth = len((x.get("parent") or "").split(" > ")) if x.get("parent") else 0
        refs = refs_html([res.resolve(r) for r in x.get("refs") or []], "../../")
        see = (' <span class="meta">→ s. ' + ", ".join(e(s) for s in x["see"]) + "</span>") if x.get("see") else ""
        items.append(f'<li style="margin-left:{min(depth, 3) * 1.5}em" class="{e(TYPES.get(x["type"], "persons"))}">'
                     f'<b>{e(x["lemma"])}</b>{(" — " + e(x["description"])) if x.get("description") else ""}{see} {refs}</li>')
    write(out / "v" / name / "register.html", page(f"{label} · Register", (
        f'<h1>Register {e(label)}</h1><p class="meta">{len(ix)} Einträge aus den gelesenen Registerseiten; Gliederung '
        'maschinell (Einzüge sind im OCR verloren), Seitenangaben aus dem Druck, verknüpft mit den Stücken.</p>'
        '<input class="filter" placeholder="filtern …" data-target="reglist">'
        f'<ul id="reglist" class="reg">{"".join(items)}</ul>'), 2,
        [("Bände", "index.html"), (label, f"v/{name}/index.html"), ("Register", "")]))
    return len(ix)
