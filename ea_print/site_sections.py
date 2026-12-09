"""Einleitungen: front matter and registers of all volumes (s/), after ssrq_print's s/sections.html.

  s/sections.html        every Vorspann, register and Berichtigungen part of the 24 volumes, linked to its pages
  s/vorwort/<vol>.html   the Vorwort (Nachwort, Einleitung) of a volume as running text, page breaks marked
  s/vorworte.html        Vorworte in Zahlen: length against the size of the volume; persons and archives they name
  s/verzeichnisse.html   the printed lists of Tagsatzungen and Conferenzen (Bd. 4/2–6/2) against the pieces

All texts as read by the model (pages.db; the 1839 edition and its register from qwen_tei.db).
"""
from __future__ import annotations

import csv
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import cache
from pathlib import Path

from . import config
from .superindex import norm, stand_of

KIND = {"front": "Vorspann", "register": "Register", "corrigenda": "Berichtigungen"}
PREFACE = re.compile(r"(?i)^(vorwort|nachwort|einleitung|vorrede)")
LIST = re.compile(r"(?i)^verzeichni(ß|ss|s) der (tags|abschiede)")
QWEN_DB = Path("data/qwen_tei.db")
MONTH = {"jan": 1, "jän": 1, "feb": 2, "hor": 2, "mär": 3, "mar": 3, "apr": 4, "mai": 5, "may": 5, "jun": 6,
         "jul": 7, "aug": 8, "sep": 9, "oct": 10, "okt": 10, "nov": 11, "dec": 12, "dez": 12}
TITLE = (r"(?:Staatsarchivar|Stadtarchivar|Stiftsarchivar|Kantonsarchivar|Bundesarchivar|Archivar|Professor|Prof\.|"
         r"Dr\.|Hrn?\.|Herrn?|Landammann|Schultheiß|Stadtschreiber|Pfarrer|Conrector|Kantonsbibliothekar)")
NAME = re.compile(rf"{TITLE}\s+(?:{TITLE}\s+)*((?:[A-ZÄÖÜ][a-zäöüß]+\s+){{0,3}}[A-ZÄÖÜ][a-zäöüß]{{2,}})")
NOT_NAME = {"Dr", "Herr", "Herrn", "Hr", "Archivar", "Professor", "Staatsarchivar", "Bundesarchivar", "Präsidenten",
            "Collegen", "Reg", "Th", "Fr", "Prof", "Stadt", "Kanton", "Cantons", "Nachfolger", "Werk"}
ARCHIVE = re.compile(r"(?:Staats|Stadt|Stifts|Kantons|Landes|Haupt|Bundes)?[Aa]rchiv\w*\s+(?:von|zu|in|des|der)?\s*"
                     r"([A-ZÄÖÜ][a-zäöüß]+(?:\s[A-ZÄÖÜ][a-zäöüß]+)?)")
NOT_PLACE = {"Dr", "Quellen", "Rücksicht", "Material", "Arbeit", "Cantone", "Cantons", "Stadt", "St", "Kaiser",
             "Gerold", "Joseph", "Jakob", "Ludwig", "Meyer", "Strickler", "Krütli", "Gonzenbach", "Haus"}


# ---------------------------------------------------------------- data

@cache
def lexicon() -> tuple[set[str], set[str]]:
    """(forenames, places) of the super-register, normalised: a word used more as forename than as surname is no
    surname; a word that heads a place entry is a place"""
    fore, sur, places = Counter(), Counter(), set()
    si = config.OUT_DIR / "superindex"
    if (si / "persons.jsonl").exists():
        for x in (si / "persons.jsonl").open():
            lab = json.loads(x)["label"]
            a, _, b = lab.partition(",")
            sur[norm(a).split()[0] if norm(a).split() else ""] += 1
            for w in norm(b.split(",")[0]).split()[:2]:
                fore[w] += 1
    if (si / "places.jsonl").exists():
        for x in (si / "places.jsonl").open():
            w = norm(json.loads(x)["label"]).split()
            if w:
                places.add(w[0])
    return {w for w, n in fore.items() if n > 2 * sur[w]}, places - {w for w, n in sur.items() if n >= 3}


def volumes() -> list[dict]:
    return list(csv.DictReader(config.VOLUMES_TSV.open(), delimiter="\t"))


@cache
def structure(vol: str) -> dict:
    return json.loads((config.STRUCTURE_DIR / f"{vol}.json").read_text())


@cache
def _dbs() -> list[sqlite3.Connection]:
    out = []
    for p in (config.DATA_DIR / "pages.db", QWEN_DB):
        if p.exists():
            out.append(sqlite3.connect(p))
    return out


def text(vol: str, pdf: int) -> str:
    """the text of a page (0-based PDF index): the main read, else the qwen read"""
    for db in _dbs():
        r = db.execute("SELECT text FROM pages WHERE volume=? AND page=?", (vol, pdf)).fetchone()
        if r and (r[0] or "").strip():
            return r[0]
    return ""


def printed(vol: str, pdf: int) -> str:
    pm = structure(vol).get("page_map") or []
    p = next((x.get("printed") for x in ([pm[pdf]] if pdf < len(pm) else pm) if x["pdf"] == pdf), None)
    return str(p) if p else f"PDF {pdf + 1}"


def parts(vol: str) -> list[dict]:
    return [p for p in structure(vol)["parts"] if p["kind"] in KIND]


def prefaces(vol: str) -> list[dict]:
    return [p for p in structure(vol)["parts"] if PREFACE.match(p["title"].strip())]


def has_pages(vol: str) -> bool:
    return (config.OUT_DIR / "split" / f"{vol}.jsonl").exists()


def pub_year(vol: str) -> int | None:
    """year of printing, from the title pages"""
    for p in structure(vol)["parts"]:
        if p["title"].startswith("Titel"):
            ys = [int(y) for pg in range(p["first"], p["last"] + 1) for y in re.findall(r"\b(18[3-9]\d)\b", text(vol, pg))]
            if ys:
                return max(ys)
    return None


# ---------------------------------------------------------------- preface as running text

BLOCK = re.compile(r"^\[([A-Z_]+)\]\s*$")


def blocks(t: str) -> list[tuple[str, str]]:
    """[TAG] blocks of a page; a block without tag counts as text"""
    out, tag, buf = [], "TEXT", []
    for ln in t.splitlines():
        m = BLOCK.match(ln.strip())
        if m:
            if buf:
                out.append((tag, "\n".join(buf)))
            tag, buf = m.group(1), []
        else:
            buf.append(ln)
    if buf:
        out.append((tag, "\n".join(buf)))
    return [(t_, b.strip()) for t_, b in out if b.strip()]


def flow(s: str) -> list[str]:
    """print lines -> paragraphs: a blank line, or a short line ending a sentence, ends a paragraph; hyphens at line
    end joined"""
    out = []
    for chunk in re.split(r"\n\s*\n", s):
        lines = [ln.strip() for ln in chunk.splitlines() if ln.strip()]
        if not lines:
            continue
        full = sorted(len(x) for x in lines)[len(lines) * 3 // 4]
        buf = []
        for k, ln in enumerate(lines):
            buf.append(ln)
            if k < len(lines) - 1 and len(lines) > 3 and len(ln) < .7 * full and re.search(r"[.:!?»“\"]$", ln):
                out.append(buf)
                buf = []
        if buf:
            out.append(buf)
    paras = []
    for b in out:
        t = "\n".join(b)
        t = re.sub(r"(\w)[-¬]\n(?=[a-zäöüß])", r"\1", t)
        paras.append(re.sub(r"\s*\n\s*", " ", t).strip())
    return paras


def preface_html(vol: str, e) -> tuple[str, int]:
    """(html, words) of all preface parts of a volume"""
    paras: list[list] = []                      # [kind, html]
    words = 0
    link = has_pages(vol)
    for part in prefaces(vol):
        for pg in range(part["first"], part["last"] + 1):
            pb = (f'<a class="sb" href="../../v/{vol}/p.html#{pg}">[S. {e(printed(vol, pg))}]</a> ' if link
                  else f'<span class="sb">[S. {e(printed(vol, pg))}]</span> ')
            first = True
            for tag, b in blocks(text(vol, pg)):
                if tag in ("HEADER", "PAGE", "FOOTER", "PAGENUMBER"):
                    continue
                for k, p in enumerate(flow(b)):
                    words += len(p.split())
                    if tag == "HEADING":
                        paras.append(["h", (pb if first else "") + e(p)])
                    elif tag in ("NOTES", "FOOTNOTE", "NOTE"):
                        paras.append(["n", (pb if first else "") + e(p)])
                    elif first and k == 0 and paras and paras[-1][0] == "p" and p[:1].islower():
                        paras[-1][1] += " " + pb + e(p)       # paragraph runs on over the page
                    else:
                        paras.append(["p", (pb if first else "") + e(p)])
                    first = False
            if first:
                paras.append(["p", pb + '<span class="meta">(leer)</span>'])
    tag = {"h": "h2", "p": "p", "n": 'p class="note"'}
    return "".join(f"<{tag[k]}>{h}</{tag[k].split()[0]}>" for k, h in paras), words


# ---------------------------------------------------------------- lists of Tagsatzungen against the pieces

ROW = re.compile(r"^\s*(\d{1,4})\s*\{?\s*([a-z](?:/[a-z])*)?(?:\.\s*(?:\|\s*)?|\s*\|\s*)(.+)$")   # «33. |» or «33 |»
MONTHS = r"(?:J[aä]n|Feb|Hor|M[aä]r|Apr|Mai|May|Jun|Jul|Aug|Sep|O[ck]t|Nov|De[cz])[a-zäöü]*\.?"
MONTH_END = (r"(?:Januar|Jan|Februar|Febr|Feb|März|Mart|April|Apr|Mai|Juni|Juli|August|Aug|September|Sept|Sep|"
             r"October|Oct|Oktober|Okt|November|Nov|December|Dec|Dezember|Dez)")   # «… bis 13. Dec.», not «Marthalen.»
DATE = re.compile(rf"^({MONTHS}\s*[\d?]{{1,2}}\.?(?:\s*(?:[-–—]|bis|u\.|und|oder|,)\s*(?:{MONTHS}\s*)?\d{{1,2}}\.?(?:\s*{MONTH_END}\.)?)*)\s*(.*)$")

HAS_MONTH = re.compile(rf"(?i)\b{MONTHS}")


def parse_row(ln: str) -> dict | None:
    """'36. | September 18. | Aarau. | …', '1. Januar 9. | Brunnen. | …' or '132. April 10. Lucern. V katholische Orte. 3.'"""
    m = ROW.match(ln)
    if not m:
        return None
    rest = m.group(3)
    if "|" in rest:
        f = [x.strip() for x in rest.split("|")]
        if not HAS_MONTH.search(f[0]) and len(f) > 1 and HAS_MONTH.search(f[1]):
            f = f[1:]
        if not HAS_MONTH.search(f[0]):        # «? | Bellenz.», «In der Fasten. | Rapperswyl.»: no date to compare
            return ({"no": int(m.group(1)), "sub": m.group(2) or "", "date": f[0].strip(), "place": f[1].strip(" .")}
                    if len(f) > 1 and f[0] else None)
        d = DATE.match(f[0])                   # '9. August nach 10. | Luggarus.': the date is the whole field
        date, place = (d.group(1), d.group(2)) if d and d.group(2) and not HAS_MONTH.search(d.group(2)) and len(f) < 3 \
            else (f[0], f[1] if len(f) > 1 else "")
    else:
        d = DATE.match(rest)
        if d:
            date, place = d.group(1), re.split(r"\.\s", d.group(2) + " ", maxsplit=1)[0]
        else:                                  # 'nach 17. September. Altorf.', 'im Juli. Baden.', 'Juni, nach 24. Luggarus.'
            segs = re.split(r"\.\s+", rest)
            k = next((i for i, x in enumerate(segs[:3]) if HAS_MONTH.search(x)), None)
            if k is None or k + 1 >= len(segs):
                return None
            date, place = ". ".join(segs[:k + 1]), segs[k + 1]
    return {"no": int(m.group(1)), "sub": m.group(2) or "", "date": date.strip(), "place": place.strip(" .")}


def _md(s: str) -> tuple[set[int], set[int]] | None:
    """months and days named in a date of the list ('Mai 11. — 15.', 'April 16./6.', 'Mai 31.—2. Juni.')"""
    ms = {MONTH[m.lower()[:3]] for m in re.findall(r"[A-Za-zÄÖÜäöü]{3,}", s) if m.lower()[:3] in MONTH}
    ds = {int(d) for d in re.findall(r"\b(\d{1,2})\b", s)}
    return (ms, ds) if ms and ds else None


def list_rows(vol: str) -> list[dict]:
    rows = []
    for part in structure(vol)["parts"]:
        if not LIST.match(part["title"]):
            continue
        for pg in range(part["first"], part["last"] + 1):
            for ln in text(vol, pg).splitlines():
                r = parse_row(ln)
                if r:
                    rows.append(dict(r, pdf=pg))
    # a number misread between its neighbours («961» between 690 and 692): the one the sequence asks for
    for a, r, b in zip(rows, rows[1:], rows[2:]):
        if b["no"] - a["no"] == 2 and r["no"] != a["no"] + 1 and not r["sub"]:
            r["no_read"], r["no"] = r["no"], a["no"] + 1
    return rows


@cache
def checked() -> dict[str, tuple[str, str]]:
    """config/list_checked.tsv: differences between list and piece checked against the page images."""
    f = config.CONFIG_DIR / "list_checked.tsv"
    if not f.exists():
        return {}
    with f.open() as fh:
        return {r["id"]: (r["verdict"], r["note"]) for r in csv.DictReader(fh, delimiter="\t")}


PLACE_STOP = {"kloster", "gotteshaus", "in", "im", "an", "der", "d", "zu", "st", "sankt", "bad", "pfalz", "u", "und"}
GROUP = re.compile(r"(?i)\borte\b|städte|katholisch|evangel")   # the list's «Orte» column where the place is missing


def _place_words(s: str) -> list[str]:
    return [x for x in norm(re.sub(r"[(),]", " ", s or "")).split() if x not in PLACE_STOP and len(x) > 1]


def same_place(a: str, b: str) -> bool:
    """«An d. Sense» = «An der Sense», «Elgg» = «Elgau (Elgg)», «Wattwyl u. Lichtensteig» = «Lichtensteig und Wattwyl»"""
    wa, wb = _place_words(a), _place_words(b)
    if not wa or not wb or GROUP.search(a or ""):
        return True                            # 'Kloster St' (cut short), no place, or the list's group column
    return any(x[:4] == y[:4] or SequenceMatcher(None, x, y).ratio() >= .75 for x in wa for y in wb)


def compare(vol: str) -> dict:
    """the printed list against the pieces of the Abschiede, by number"""
    rows = list_rows(vol)
    if not rows:
        return {}
    pieces = [json.loads(x) for x in (config.OUT_DIR / "split" / f"{vol}.jsonl").open()]
    by_no = defaultdict(list)
    for p in pieces:
        if p.get("part") == "edition" and str(p.get("no") or "").isdigit():
            by_no[int(p["no"])].append(p)
    listed = {r["no"] for r in rows}
    out = {"rows": len(rows), "listed": len(listed), "pieces": len(by_no), "missing": [], "extra": [],
           "place": [], "date": []}
    seen = set()
    for r in rows:
        if r["no"] in seen:
            continue
        seen.add(r["no"])
        ps = by_no.get(r["no"])
        if not ps:
            out["missing"].append(r)
            continue
        p = ps[0]
        if not same_place(r["place"], p.get("place")):
            out["place"].append((r, p))
        md, d = _md(r["date"]), p.get("date_from") or ""
        if md and len(d) >= 7 and (int(d[5:7]) not in md[0] or (len(d) == 10 and int(d[8:10]) not in md[1])):
            out["date"].append((r, p))
    out["extra"] = [ps[0] for n, ps in sorted(by_no.items()) if n not in listed]
    return out


# ---------------------------------------------------------------- charts

def svg_scatter(points: list[dict], e) -> str:
    """preface words (y) against the words of the volume (x), both log; colour by year of printing"""
    W, H, L, B = 760, 420, 60, 40
    xs = [p["x"] for p in points if p["x"] and p["y"]]
    ys = [p["y"] for p in points if p["x"] and p["y"]]
    if not xs:
        return ""
    x0, x1 = math.log10(min(xs) * .8), math.log10(max(xs) * 1.2)
    y0, y1 = math.log10(min(ys) * .8), math.log10(max(ys) * 1.2)
    X = lambda v: L + (math.log10(v) - x0) / (x1 - x0) * (W - L - 20)  # noqa: E731
    Y = lambda v: H - B - (math.log10(v) - y0) / (y1 - y0) * (H - B - 16)  # noqa: E731
    yrs = [p["year"] for p in points if p.get("year")]
    lo, hi = (min(yrs), max(yrs)) if yrs else (0, 1)
    col = lambda y: f"hsl({200 - 170 * ((y - lo) / ((hi - lo) or 1)):.0f} 55% 45%)" if y else "#999"  # noqa: E731
    g = [f'<line x1="{L}" y1="{H - B}" x2="{W - 10}" y2="{H - B}" class="ax"/><line x1="{L}" y1="10" x2="{L}" y2="{H - B}" class="ax"/>']
    for k in range(int(math.floor(x0)), int(math.ceil(x1)) + 1):
        for m in (1, 2, 5):
            v = m * 10 ** k
            if x0 <= math.log10(v) <= x1:
                g.append(f'<text x="{X(v):.0f}" y="{H - B + 16}" class="tk" text-anchor="middle">{v:,}</text>'.replace(",", "'"))
    for k in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
        for m in (1, 2, 5):
            v = m * 10 ** k
            if y0 <= math.log10(v) <= y1:
                g.append(f'<text x="{L - 6}" y="{Y(v) + 4:.0f}" class="tk" text-anchor="end">{v:,}</text>'.replace(",", "'"))
    g.append(f'<text x="{(W + L) / 2:.0f}" y="{H - 4}" class="tk" text-anchor="middle">Wörter des Bandes (Abschiede, Beilagen)</text>')
    g.append(f'<text x="14" y="{(H - B) / 2:.0f}" class="tk" text-anchor="middle" transform="rotate(-90 14 {(H - B) / 2:.0f})">Wörter des Vorworts</text>')
    for p in points:
        if p["x"] and p["y"]:
            g.append(f'<a href="vorwort/{p["vol"]}.html"><circle cx="{X(p["x"]):.1f}" cy="{Y(p["y"]):.1f}" r="6" '
                     f'fill="{col(p.get("year"))}"><title>{e(p["label"])}: Vorwort {p["y"]:,} Wörter, Band {p["x"]:,} Wörter'
                     f'{", gedruckt " + str(p["year"]) if p.get("year") else ""}</title></circle>'
                     f'<text x="{X(p["x"]) + 8:.1f}" y="{Y(p["y"]) + 4:.1f}" class="lb">{e(p["band"])}</text></a>')
    legend = (f'<p class="meta">Farbe: Jahr des Drucks, <span style="color:{col(lo)}">●</span> {lo} bis '
              f'<span style="color:{col(hi)}">●</span> {hi}.</p>') if yrs else ""
    return f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-label="Vorworte in Zahlen">{"".join(g)}</svg>{legend}'


def matrix(title: str, rows: list[dict], counts: dict[str, Counter], e, top: int = 24) -> str:
    """names (columns) by volume (rows), shaded by count"""
    tot = Counter()
    for c in counts.values():
        tot.update({k: 1 for k in c})
    cols = [k for k, n in sorted(tot.items(), key=lambda x: (-x[1], x[0])) if n >= 1][:top]
    if not cols:
        return ""
    mx = max((counts[r["volume"]][k] for r in rows for k in cols), default=1) or 1
    head = "".join(f'<th class="rot"><span>{e(k)}</span></th>' for k in cols)
    body = []
    for r in rows:
        c = counts[r["volume"]]
        if not any(c[k] for k in cols):
            continue
        cells = "".join(f'<td style="background:rgba(220,135,140,{.15 + .85 * c[k] / mx:.2f})" title="{e(k)}: {c[k]}">'
                        f'{c[k]}</td>' if c[k] else "<td></td>" for k in cols)
        body.append(f'<tr><th><a href="vorwort/{r["volume"]}.html">{e(r["label"])}</a></th>{cells}</tr>')
    return (f'<h2>{e(title)}</h2><div class="mx-wrap"><table class="mx"><thead><tr><th></th>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


# ---------------------------------------------------------------- build

CSS = """<style>
.sb { font: 12px var(--font-nav); color: var(--muted); text-decoration: none; }
.vorwort p { max-width: 46em; line-height: 1.6; } .vorwort p.note { font-size: .9em; color: var(--muted); }
svg.chart { width: 100%; max-width: 760px; height: auto; background: var(--panel); }
svg.chart .ax { stroke: var(--border); } svg.chart .tk { font: 11px var(--font-nav); fill: var(--muted); }
svg.chart .lb { font: 11px var(--font-nav); fill: var(--ink); }
.mx-wrap { overflow-x: auto; } table.mx { border-collapse: collapse; font: 12px var(--font-nav); background: var(--panel); }
table.mx td { text-align: center; min-width: 22px; padding: 2px; border: 1px solid var(--border); color: var(--ink); }
table.mx tbody th { text-align: left; padding: 2px 8px; white-space: nowrap; font-weight: 400; }
table.mx th.rot { height: 120px; vertical-align: bottom; padding: 0; } table.mx th.rot span { writing-mode: vertical-rl;
  transform: rotate(180deg); white-space: nowrap; padding: 4px 2px; font-weight: 400; }
</style>"""


def build(out: Path, page, write) -> dict:
    from .site import e, num, title_of, vl
    vols = volumes()
    label = {v["volume"]: vl(v) + (" (Reg. 1864)" if v["volume"] == "EA_1_REG" else "")
             for v in vols}
    stats = {"parts": 0, "prefaces": 0, "lists": {}}

    # prefaces as text
    words, names, archives = {}, {}, {}
    for v in vols:
        vol = v["volume"]
        if not prefaces(vol):
            continue
        body, n = preface_html(vol, e)
        if not n:
            continue
        words[vol] = n
        flat = re.sub(r"<[^>]+>", " ", body)
        fore, places = lexicon()
        names[vol] = Counter(w for m in NAME.findall(flat) for w in [m.split()[-1]]
                             if w not in NOT_NAME and not re.search(TITLE, w) and norm(w) not in fore)
        archives[vol] = Counter(w for m in ARCHIVE.findall(flat) for w in [m.split()[0]]
                                if w not in NOT_PLACE and (stand_of(w) or (norm(w) in places and norm(w) not in fore)))
        titles = " · ".join(p["title"].strip(" .") for p in prefaces(vol))
        back = f'<a href="../../v/{vol}/index.html">Band</a>'
        write(out / "s" / "vorwort" / f"{vol}.html", page(f"{titles} · {label[vol]}", (
            f'{CSS}<h1>{e(titles)}</h1><p class="meta">{e(title_of(v))} · {e(label[vol])} · {num(n)} Wörter · '
            f'maschinell gelesen, Seitenwechsel als [S. …] · {back} · <a href="../sections.html">alle Einleitungen</a></p>'
            f'<div class="vorwort">{body}</div>'), 2,
            [("Einleitungen", "s/sections.html"), (label[vol], "")]))
        stats["prefaces"] += 1

    # lists of Tagsatzungen against the pieces
    lists = {v["volume"]: compare(v["volume"]) for v in vols if has_pages(v["volume"])}
    lists = {k: c for k, c in lists.items() if c}
    stats["lists"] = {k: {x: (len(c[x]) if isinstance(c[x], list) else c[x]) for x in c} for k, c in lists.items()}
    sec = []
    for vol, c in lists.items():
        def plink(p):
            from .site import piece_file
            return f'<a href="../v/{vol}/{piece_file(p["id"])}">Nr. {e(p["no"])}{e(p.get("sub") or "")}</a>'

        def rlink(r):
            return f'<a href="../v/{vol}/p.html#{r["pdf"]}">S. {e(printed(vol, r["pdf"]))}</a>'
        def verdict(p):
            v = checked().get(p["id"])
            return (f'<br><span class="meta">geprüft: {"so im Druck" if v[0] == "Druck" else e(v[0])}'
                    f'{" — " + e(v[1]) if v[1] else ""}</span>') if v else ""
        rows = []
        for r in c["missing"]:
            rows.append(f'<tr><td>{r["no"]}{e(r["sub"])}</td><td>im Verzeichnis, kein Stück</td><td>{e(r["date"])}, {e(r["place"])}</td>'
                        f'<td>–</td><td>{rlink(r)}</td></tr>')
        for p in c["extra"]:
            rows.append(f'<tr><td>{plink(p)}</td><td>Stück, nicht im Verzeichnis</td><td>–</td>'
                        f'<td>{e(p.get("date_from") or "")}, {e(p.get("place") or "")}</td><td></td></tr>')
        for r, p in c["place"]:
            rows.append(f'<tr><td>{plink(p)}</td><td>Ort verschieden{verdict(p)}</td><td>{e(r["place"])}</td><td>{e(p.get("place") or "")}</td>'
                        f'<td>{rlink(r)}</td></tr>')
        for r, p in c["date"]:
            rows.append(f'<tr><td>{plink(p)}</td><td>Datum verschieden{verdict(p)}</td><td>{e(r["date"])}</td><td>{e(p.get("date_from") or "")}</td>'
                        f'<td>{rlink(r)}</td></tr>')
        ok = c["listed"] - len(c["missing"]) - len(c["place"]) - len(c["date"])
        sec.append(f'<h2 id="{vol}">{e(label[vol])}</h2><p class="meta">Verzeichnis: {num(c["listed"])} Nummern · Stücke: '
                   f'{num(c["pieces"])} Nummern · übereinstimmend (Nummer, Ort, Tag): {num(ok)} · '
                   f'nur im Verzeichnis {len(c["missing"])} · nur Stück {len(c["extra"])} · Ort {len(c["place"])} · '
                   f'Datum {len(c["date"])}</p>' + (
                       '<table class="pieces"><thead><tr><th>Nr.</th><th>Befund</th><th>Verzeichnis</th><th>Stück</th>'
                       f'<th>Seite</th></tr></thead><tbody>{"".join(rows)}</tbody></table>' if rows else ""))
    write(out / "s" / "verzeichnisse.html", page("Verzeichnisse und Stücke", (
        '<h1>Verzeichnisse der Tagsatzungen und die Stücke</h1><p class="intro">Die Bände 4/2 bis 6/2 drucken vor dem '
        'Text ein Verzeichnis der Tagsatzungen und Conferenzen (Nummer, Datum, Ort, Teilnehmer, verglichene Archive). '
        'Hier steht es neben den maschinell gegliederten Stücken: Nummern, die nur auf einer Seite vorkommen, und '
        'Nummern, deren Ort oder Tag abweicht. Beide Seiten sind maschinell gelesen; ein Befund ist ein Hinweis zur '
        'Prüfung, kein Fehler der Edition. Der Ort wird nach seinem ersten Wort verglichen, der Tag nach dem '
        'ersten Datum.</p>' + "".join(sec)), 1, [("Einleitungen", "s/sections.html"), ("Verzeichnisse", "")]))

    # charts
    edition_words = {}
    for v in vols:
        vol = v["volume"]
        if vol not in words:
            continue
        st = structure(vol)
        edition_words[vol] = sum(len(text(vol, pg).split()) for p in st["parts"] if p["kind"] in ("edition", "beilagen", "anhang")
                                 for pg in range(p["first"], p["last"] + 1))
    rows = [{"volume": v["volume"], "label": label[v["volume"]]} for v in vols if v["volume"] in words]
    pts = [{"vol": r["volume"], "label": r["label"], "band": label[r["volume"]].replace("EA ", ""), "x": edition_words.get(r["volume"]),
            "y": words[r["volume"]], "year": pub_year(r["volume"])} for r in rows]
    years = {p["vol"]: p["year"] for p in pts}
    table = "".join(f'<tr><td><a href="vorwort/{p["vol"]}.html">{e(p["label"])}</a></td><td>{p["year"] or "–"}</td>'
                    f'<td class="num">{num(p["y"])}</td><td class="num">{num(p["x"] or 0)}</td>'
                    f'<td class="num">{(1000 * p["y"] / p["x"]):.1f}</td></tr>' if p["x"] else "" for p in pts)
    write(out / "s" / "vorworte.html", page("Vorworte in Zahlen", (
        f'{CSS}<h1>Vorworte in Zahlen</h1><p class="intro">Wie lang die Vorworte der Bände sind, gemessen am Band, und '
        'wen und welche Archive sie nennen. Grundlage: die maschinell gelesenen Vorworte (und Nachworte); die Wörter '
        'des Bandes zählen Abschiede, Beilagen und Anhang. Namen und Archive sind aus dem Text gezählt (nach Titeln wie '
        '«Staatsarchivar», «Dr.», «Hrn.» bzw. nach «Archiv»); sie können unvollständig sein. Ein Klick öffnet das '
        f'Vorwort. Zurück zu den <a href="sections.html">Einleitungen</a>.</p>'
        '<h2>Umfang des Vorworts und Umfang des Bandes</h2><p class="meta">Beide Achsen logarithmisch.</p>'
        + svg_scatter(pts, e) +
        '<table class="pieces"><thead><tr><th>Band</th><th>gedruckt</th><th>Wörter Vorwort</th><th>Wörter Band</th>'
        f'<th>‰</th></tr></thead><tbody>{table}</tbody></table>'
        + matrix("Genannte Personen (nach Titel)", rows, names, e)
        + matrix("Genannte Archive", rows, archives, e)), 1, [("Einleitungen", "s/sections.html"), ("Vorworte in Zahlen", "")]))

    # the table of all parts
    trs = []
    for v in vols:
        vol = v["volume"]
        for p in parts(vol):
            n = p["last"] - p["first"] + 1
            stats["parts"] += 1
            pages = (f'<a href="../v/{vol}/p.html#{p["first"]}">Seiten</a>' if has_pages(vol)
                     else f'<a href="../v/{vol}/index.html">Band</a>')
            extra = []
            if PREFACE.match(p["title"].strip()) and vol in words:
                extra.append(f'<a href="vorwort/{vol}.html">Text</a>')
            if LIST.match(p["title"]) and vol in lists:
                extra.append(f'<a href="verzeichnisse.html#{vol}">Abgleich</a>')
            if p["kind"] == "register":
                extra.append(f'<a href="../v/{vol}/register.html">Register</a>' if (out / "v" / vol / "register.html").exists()
                             else '<a href="../r/index.html">Register</a>')
            trs.append(f'<tr><td>{e(label[vol])}</td><td>{years.get(vol) or pub_year(vol) or "–"}</td>'
                       f'<td>{e(KIND[p["kind"]])}</td><td>{e(p["title"].strip(" ."))}</td>'
                       f'<td>{e(printed(vol, p["first"]))}</td><td class="num">{n}</td><td>{pages} {" ".join(extra)}</td></tr>')
    pv = [v for v in vols if v["volume"] in words]
    links = " · ".join(f'<a href="vorwort/{v["volume"]}.html">{e(label[v["volume"]])}</a>' for v in pv)
    write(out / "s" / "sections.html", page("Einleitungen & Register", (
        f'{CSS}<h1>Einleitungen &amp; Register</h1><p class="intro">Vorspann, Register und Berichtigungen aller Bände: '
        'Titel, Vorworte (und das Nachwort zu Bd. 5/2), die Verzeichnisse der Tagsatzungen und Conferenzen und der '
        'angeführten Druckwerke, die Register. Die Vorworte lassen sich als Text lesen; die Verzeichnisse der '
        'Tagsatzungen sind mit den Stücken abgeglichen.</p>'
        f'<p class="links"><a href="vorworte.html">Grafik: Vorworte in Zahlen</a> · '
        f'<a href="verzeichnisse.html">Verzeichnisse der Tagsatzungen und Stücke</a></p>'
        f'<h2>Vorworte als Text</h2><p>{links}</p>'
        '<h2 id="liste">Alle Vorspann- und Registerteile</h2><table class="pieces"><thead><tr><th>Band</th><th>gedruckt</th>'
        '<th>Teil</th><th>Abschnitt</th><th>ab S.</th><th>Seiten</th><th></th></tr></thead>'
        f'<tbody>{"".join(trs)}</tbody></table>'), 1, [("Einleitungen", "")]))
    return stats
