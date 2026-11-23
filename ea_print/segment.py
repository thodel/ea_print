"""Stage 3 — split each volume into its pieces (Abschiede, Beilagen, Herrschafts-Artikel) and every piece into
Stückbeschreibung (metadata) and Text, the EA counterpart of ssrq_print's edition/paratext split.

Input:  out/tei/<vol>.xml (from ea_print.tei)
Output: out/split/<vol>.jsonl   one record per piece:
          id ("EA_4_1b-0034"), part (edition | beilagen | anhang), no, kind ("Jahrrechnungs-Tagsatzung"),
          place, date_text, date_from, date_to (ISO, partial allowed: "1618-07"), year,
          archives [str], envoys [{ort, name, amt, sub}], items [{sig, kind (referat|quelle), text, pb}],
          source (full documents, Beilagen), notes [str], pages [pdf idx], printed [n], heading (raw lines)
        out/split/<vol>.xml     TEI: <div type="document" n xml:id> with <div type="metadata"> (head, archives,
                                listPerson of envoys), <div type="text"> (items as <div type="item" n>, quotes as
                                <quote>), <div type="notes">; every page break copied into the stream it interrupts.
        out/split/<vol>.report.json  anchors found, number gaps, unparsed headings, unknown envoy places

Anchors: a HEADING block whose first line is a number ("34.") opens a piece, if the number continues the sequence
of its part (+1, or a gap of up to MAX_GAP for pages not yet read); numbering restarts in every part. Item letters
(a. b. … z. aa.) are accepted only in sequence, so "m. g. Herren" or "u. s. w." do not split an item.

  python -m ea_print.segment [--volume EA_4_1b]
"""
from __future__ import annotations

import argparse
import csv
import json
import re

from lxml import etree

from . import config

T = "{http://www.tei-c.org/ns/1.0}"
NS = {"t": "http://www.tei-c.org/ns/1.0"}
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
MAX_GAP = 25
PIECE_PARTS = ("edition", "beilagen", "anhang")
NUM = re.compile(r"^\s*(?:Nr\.\s*|Nro\.\s*|Beilage\s+)?(\d{1,4})\s*([a-z])?\.\s*(.*)$")
MONTHS = {"jan": 1, "jän": 1, "jenner": 1, "feb": 2, "hornung": 2, "märz": 3, "mär": 3, "merz": 3, "apr": 4,
          "mai": 5, "may": 5, "jun": 6, "brachm": 6, "jul": 7, "heum": 7, "aug": 8, "sep": 9, "herbstm": 9,
          "oct": 10, "okt": 10, "weinm": 10, "nov": 11, "winterm": 11, "dec": 12, "dez": 12, "christm": 12}
YEAR = re.compile(r"\b(1[2-8]\d\d)\b")
KIND = re.compile(r"(Tag(?:satzung|leistung)?|Conferenz|Konferenz|Versammlung|Jahrrechnung|Bundes(?:schwur|erneuerung)"
                  r"|Zusammenkunft|Gesandtschaft|Vertrag|Bund|Abschied|Sitzung|Session|Synode|Tagung)", re.IGNORECASE)
PLACEDATE = re.compile(r"^(?P<place>[A-ZÄÖÜ][^\d]{1,60}?)[.,]\s*(?P<date>(?:1[2-8]\d\d).*)$")
# "Baden, 9. bis 16. April 1780." (Bd. 7–8: day, month, year last)
PLACEDATE2 = re.compile(r"^(?P<place>[A-ZÄÖÜ][^\d]{1,60}?)[.,]\s*(?P<date>\d{1,2}\..*\b1[2-8]\d\d\b.*)$")
PLACE_PREFIX = re.compile(r"^(?P<place>[A-ZÄÖÜ][^\d,.]{1,40}?(?:\s(?:am|an|im|bei|in)\s[A-ZÄÖÜ][^\d,.]{1,25})?)[.,]\s+(?P<date>.*\d.*)$")
NOT_PLACE = re.compile(r"^(?:Im|Am|Um|Vor|Nach|Ende|Anfang|Mitte|Während|Zwischen|Gegen|Ohne|Den|Der|Die|Das|Zu)\b")
DATEONLY = re.compile(r"^(?P<date>1[2-8]\d\d\b.*)$")
ARCHIVE_SPLIT = re.compile(r"(?<=[.;])\s+(?=(?:Staats|Kantons|Stadt|Landes|Stifts|Kloster|Kirchen|Haus|Gemeinde|Bundes|"
                           r"Familien|Bürger|Archiv|Bibliothek|Universitäts|Ministerial|Hof|Reichs|Landschafts)\w*)")
ENVOY_PLACES = [
    "Zürich", "Bern", "Lucern", "Luzern", "Uri", "Ury", "Schwyz", "Unterwalden", "Obwalden", "Nidwalden", "Zug",
    "Glarus", "Basel", "Freiburg", "Solothurn", "Schaffhausen", "Appenzell", "Appenzell I. Rh.", "Appenzell A. Rh.",
    "Appenzell Inner-Rhoden", "Appenzell Ausser-Rhoden", "Appenzell Innerrhoden", "Appenzell Ausserrhoden",
    "Abt von St. Gallen", "Abt St. Gallen", "Stadt St. Gallen", "St. Gallen", "Biel", "Wallis", "Graubünden", "Bünden",
    "Drei Bünde", "Mülhausen", "Rotweil", "Rottweil", "Genf", "Neuenburg", "Constanz", "Konstanz", "Savoyen",
    "Frankreich", "Oesterreich", "Mailand", "Venedig", "Spanien", "Burgund", "Strassburg", "Straßburg", "Basel-Stadt",
    "Baden", "Thurgau", "Rapperswil", "Rapperschwyl", "Engelberg", "Einsiedeln", "Gersau", "Neuenstadt",
]
_PL = "|".join(re.escape(p) for p in sorted(ENVOY_PLACES, key=len, reverse=True))
ENVOY_PLACE = re.compile(rf"(?:(?<=^)|(?<=[.;:]\s))({_PL})\.\s+")
GENERIC_PLACE = re.compile(r"(?:(?<=^)|(?<=[.;:]\s))([A-ZÄÖÜ][a-zäöüß]+(?:[ -][A-ZÄÖÜ]?[a-zäöüß.]+){0,2})\.\s+(?=[A-ZÄÖÜ])")
# Anhang regests (Bd. 1): "1250, Verbindung der rheinischen Städte …" / "1291, 1. August. …" -> date from the text
_MON = r"(?:Jan|Jän|Jenner|Feb|Hornung|März|Merz|Apr|Mai|May|Jun|Brachm|Jul|Heum|Aug|Sep|Herbstm|Oct|Okt|Weinm|Nov|Winterm|Dec|Dez|Christm)[a-zäöü]*"
LEAD_DATE = re.compile(rf"^(1[2-8]\d\d(?:\s*[-—–]\s*1[2-8]\d\d)?(?:,\s*(?:\d{{1,2}}\.\s*(?:(?:bis|und|—|-)\s*\d{{1,2}}\.\s*)?)?{_MON}\.?)?"
                       r"(?:\s*\([^)]{0,80}\))?)[,.]\s+")
# Bd. 4: "Tag der V Orte. — (Der Abschied fehlt.) …": the kind opens the text when the heading has place and date only
LEAD_KIND = re.compile(r"^((?:Tag|Conferenz|Konferenz|Jahrrechnung|Gemeine?r?\s+(?:eidg|Tag|Jahr)|Tagleistung|Session|Versammlung|"
                       r"Zusammenkunft|Sitzung)[^.]{0,100}?)\.(?:\s*[—–-])?\s+")
# cross-references printed with the envoys: "Man sehe Vogtei Uznach Art. 6 bis 13." / "Landvögte Art. 158; …"
REF_TAIL = re.compile(r"[.;,]?\s*((?:Man\s+sehe|Siehe|Vgl\.)\s.*)$")
ART_REF = re.compile(r"^Art\.\s*\d")
ITEM = re.compile(r"(?:(?<=^)|(?<=[\s(]))(\*\*)?([a-z]{1,2}|\d{1,3})\.(\*\*)?\s+(?=[A-ZÄÖÜ„»(\"]|\(S\.|[a-z]\.)")


def letters_after(sig: str | None) -> list[str]:
    """The item signs that may follow `sig`: the next letter (a→b, z→aa, aa→bb), the next number, or a small skip
    (two letters on unread pages); None → a., 1. or a later start (piece continued from a page not read)."""
    seq = [chr(c) for c in range(ord("a"), ord("z") + 1)] + [chr(c) * 2 for c in range(ord("a"), ord("z") + 1)]
    if sig is None:
        return ["a", "b", "1", "2"]
    if sig.isdigit():
        return [str(int(sig) + k) for k in (1, 2, 3)]
    if sig in seq:
        i = seq.index(sig)
        return seq[i + 1:i + 4]
    return []


def dehyphen(lines: list[str]) -> str:
    out = ""
    for s in lines:
        s = s.strip()
        if out.endswith("-") and s[:1].islower():
            out = out[:-1] + s
        elif out.endswith("-"):
            out += s
        else:
            out += (" " if out else "") + s
    return out


def parse_date(text: str) -> tuple[str | None, str | None, int | None]:
    """"1618, 1. bis 20. Juli." / "17. bis 31. August 1779" -> ("1618-07-01", "1618-07-20", 1618).
    Month or year alone gives a partial date. Dates stay as printed (old style before 1700 not converted)."""
    m = YEAR.search(text)
    if not m:
        return None, None, None
    year = int(m.group(1))
    rest = text[:m.start()] + " " + text[m.end():]
    rest = re.sub(r"\([^)]*\)", " ", rest)          # "(an dem nechsten Montag …)": the printed source date
    pairs, pend = [], []
    for tok in re.finditer(r"(\d{1,2})\.|([A-ZÄÖÜa-zäöü]{3,})", rest):
        if tok.group(1):
            pend.append(int(tok.group(1)))
            continue
        key = tok.group(2).lower()
        mon = next((v for k, v in MONTHS.items() if key.startswith(k)), None)
        if mon:
            if pend:
                pairs += [(d, mon) for d in pend]
            else:
                pairs.append((None, mon))
            pend = []
    if not pairs:
        return f"{year}", f"{year}", year
    fmt = lambda d, mo: f"{year}-{mo:02d}" + (f"-{d:02d}" if d and 1 <= d <= 31 else "")
    return fmt(*pairs[0]), fmt(*pairs[-1]), year


def parse_heading(lines: list[str]) -> dict:
    r = {"no": None, "sub": None, "kind": None, "place": None, "date_text": None, "heading": lines}
    rest = []
    for i, s in enumerate(lines):
        s = s.strip().replace("**", "")
        m = NUM.match(s) if i == 0 else None
        if m:
            r["no"], r["sub"] = int(m.group(1)), m.group(2)
            if m.group(3):
                rest.append(m.group(3))
            continue
        rest.append(s)
    for s in rest:
        s = s.strip()
        if r["date_text"] is None and YEAR.search(s):
            m = PLACE_PREFIX.match(s)
            if m and not KIND.search(m.group("place")) and not NOT_PLACE.match(m.group("place")):
                r["place"], r["date_text"] = m.group("place").strip(), m.group("date").strip().rstrip(".")
            else:
                r["date_text"] = s.rstrip(".")
            continue
        if r["date_text"] is None:   # the kind line, also when it runs over two lines
            r["kind"] = (r["kind"] + " " + s if r["kind"] else s).rstrip(".")
    r["date_from"], r["date_to"], r["year"] = parse_date(r["date_text"] or "")
    return r


def parse_envoys(text: str) -> tuple[list[dict], list[str], list[str]]:
    """"Gesandte: Uri. Heinrich Trösch, Landammann; Melchior Megnet, Alt-Landammann. Schwyz. …" -> persons."""
    t = re.sub(r"^\s*Gesandte\s*:?\s*", "", text.replace("**", ""))
    refs = []
    m = REF_TAIL.search(t)
    if m:
        refs.append(m.group(1).strip().rstrip("."))
        t = t[:m.start()]
    cuts = [(m.start(), m.end(), m.group(1)) for m in ENVOY_PLACE.finditer(t)]
    unknown = []
    if not cuts:
        cuts = [(m.start(), m.end(), m.group(1)) for m in GENERIC_PLACE.finditer(t)]
        unknown = [c[2] for c in cuts]
    out = []
    for i, (a, b, place) in enumerate(cuts):
        seg = t[b:cuts[i + 1][0] if i + 1 < len(cuts) else len(t)].strip().rstrip(".")
        for person in re.split(r";\s*", seg):
            person = person.strip()
            if not person:
                continue
            sub = None
            ms = re.search(r",\s*von\s+([A-ZÄÖÜ][\wäöü. -]+)$", person)
            if ms:
                sub, person = ms.group(1).strip(), person[:ms.start()]
            if ":" in person:   # "Namens des Bischofs und des Domstifts: Johannes Schindrig, Domherr"
                pre, _, person = person.partition(":")
                sub = sub or pre.strip()
            name, _, amt = person.partition(",")
            names = [name]
            if not amt and " und " in name:   # "Antonio Antelmi und Pietro Vico"
                a_, b_ = name.split(" und ", 1)
                if all(len(x.split()) >= 2 and x.strip()[:1].isupper() for x in (a_, b_)):
                    names = [a_, b_]
            for nm in names:
                out.append({"ort": place, "name": nm.strip(), "amt": amt.strip() or None, "sub": sub})
    if out and sum(bool(ART_REF.match(e["name"])) for e in out) * 2 >= len(out):
        # not envoys but a list of cross-references into the Herrschaft part ("Landvögte Art. 158; …")
        return [], [], refs + [text.replace("**", "").strip()]
    return out, unknown, refs


def split_items(text: str, last: str | None) -> tuple[list[tuple[str | None, str]], str | None]:
    """Running text -> [(sig, text)]; sig None for text before the first item (continued from the previous one)."""
    parts, pos, cur, sig = [], 0, None, last
    for m in ITEM.finditer(text):
        cand = m.group(2)
        if cand not in letters_after(sig):
            continue
        if m.start() > pos or cur is not None:
            parts.append((cur, text[pos:m.start()].strip()))
        cur, sig, pos = cand, cand, m.end()
    parts.append((cur, text[pos:].strip()))
    return [(s, x) for s, x in parts if x or s], sig


class Piece:
    def __init__(self, volume: str, part: str, no: int | None, sub: str | None, seq: int):
        self.volume, self.part, self.no, self.sub = volume, part, no, sub
        sfx = f"{no:04d}{sub or ''}" if no is not None else f"x{seq:04d}"
        self.id = f"{volume}-{'' if part == 'edition' else part[0].upper()}{sfx}"
        self.head_lines: list[str] = []
        self.archives: list[str] = []
        self.envoys_text: list[str] = []
        self.flow: list[tuple[str, list[str], str]] = []   # (label, lines, pb id)
        self.notes: list[tuple[str, str]] = []
        self.pages: list[int] = []
        self.printed: list[str] = []
        self.els: list = []
        self.section: str | None = None


def collect(tree, volume: str):
    """Walk the volume TEI, cut it into pieces at numbered HEADINGs (in sequence per part)."""
    pieces, last_no, cur, seq = [], {}, None, 0
    unread, seen_ids, sec_no = {}, set(), {}   # unread pages since the last anchor of each part: each may hide a few numbers
    pb, part, section = None, None, None
    report = {"anchors": 0, "rejected_numbers": [], "unread_pages": 0}
    for el in tree.find(".//t:body/t:div", NS):
        tag = etree.QName(el).localname
        if tag == "pb":
            pb, part, section = el, el.get("type"), el.get("subtype")
            if el.get("ana"):
                report["unread_pages"] += 1
                unread[(part, section)] = unread.get((part, section), 0) + 1
            if cur is not None and part not in PIECE_PARTS:
                cur = None
            if cur is not None:
                cur.els.append(el)
                idx = int(el.get("facs").rsplit("=", 1)[1]) - 1
                cur.pages.append(idx)
                if el.get("n"):
                    cur.printed.append(el.get("n"))
            continue
        if part not in PIECE_PARTS or tag != "ab":
            continue
        lines = [x for x in "".join(el.itertext()).split("\n") if x.strip()]
        lab = el.get("type")
        if lab == "HEADING":
            m = NUM.match(lines[0].replace("**", "")) if lines else None
            if m:
                n = int(m.group(1))
                key = (part, section)
                prev = last_no.get(key)
                gap = min(MAX_GAP + 4 * unread.get(key, 0), 400)
                year_like = 1200 <= n <= 1850 and (prev is None or n - prev > gap)
                ok = not year_like and (prev is None or 0 <= n - prev <= gap and not (n == prev and not m.group(2)))
                if ok:
                    seq += 1
                    cur = Piece(volume, part, n, m.group(2), seq)
                    if cur.id in seen_ids:   # numbering restarts in every Herrschaft: prefix the section ordinal
                        sec_no.setdefault(section, len(sec_no) + 1)
                        cur.id = f"{volume}-S{sec_no[section]:02d}-{n:04d}{m.group(2) or ''}"
                    seen_ids.add(cur.id)
                    pieces.append(cur)
                    last_no[key] = n
                    unread[key] = 0
                    cur.section = section
                    report["anchors"] += 1
                    idx = int(pb.get("facs").rsplit("=", 1)[1]) - 1
                    cur.pages.append(idx)
                    cur.printed.append(pb.get("n") or "")
                    cur.els.append(pb)
                    cur.head_lines.extend(lines)
                    cur.els.append(el)
                    continue
                report["rejected_numbers"].append([pb.get(XML_ID), n, prev])
        if cur is None:
            continue
        cur.els.append(el)
        pbid = pb.get(XML_ID)
        if lab == "HEADING" and not cur.flow and not cur.archives:
            cur.head_lines.extend(lines)
        elif lab == "ARCHIVE":
            cur.archives.append(dehyphen(lines))
        elif lab == "ENVOYS":
            cur.envoys_text.extend(lines)
        elif lab == "NOTES":
            cur.notes.append((dehyphen(lines), pbid))
        else:
            cur.flow.append((lab, lines, pbid))
    return pieces, report


def record(p: Piece, report: dict) -> dict:
    h = parse_heading(p.head_lines)
    archives = [a.strip() for blk in p.archives for a in ARCHIVE_SPLIT.split(blk) if a.strip()]
    envoys, unknown, refs = parse_envoys(dehyphen(p.envoys_text)) if p.envoys_text else ([], [], [])
    report.setdefault("unknown_envoy_places", []).extend(unknown)
    items, last, source = [], None, []
    for lab, lines, pbid in p.flow:
        text = dehyphen(lines)
        if lab == "SOURCE":
            source.append({"text": text, "pb": pbid})
            continue
        kind = "quelle" if lab == "QUOTE" else "referat" if lab == "TEXT" else lab.lower()
        parts, last = split_items(text, last)
        for sig, x in parts:
            if sig is None and items:
                items[-1]["text"] += " " + x       # continues the previous item (new paragraph or page)
                if kind == "quelle":
                    items[-1]["kind"] = "referat+quelle" if items[-1]["kind"] == "referat" else items[-1]["kind"]
            else:
                items.append({"sig": sig, "kind": kind, "text": x, "pb": pbid})
    if items and items[0]["sig"] is None:
        first = items[0]
        if h["date_text"] is None and (m := LEAD_DATE.match(first["text"])):
            h["date_text"] = m.group(1).strip()
            h["date_from"], h["date_to"], h["year"] = parse_date(h["date_text"])
        if h["kind"] is None and (m := LEAD_KIND.match(first["text"])):
            h["kind"] = m.group(1).strip()
    if h["no"] is None or not (h["date_text"] or h["kind"]):
        report.setdefault("unparsed_headings", []).append([p.id, p.head_lines[:4]])
    return {"id": p.id, "volume": p.volume, "part": p.part, "no": p.no, "sub": p.sub, "kind": h["kind"],
            "place": h["place"], "date_text": h["date_text"], "date_from": h["date_from"], "date_to": h["date_to"],
            "year": h["year"], "archives": archives, "envoys": envoys, "items": items, "source": source,
            "notes": [n for n, _ in p.notes], "refs": refs, "section": p.section, "pages": sorted(set(p.pages)), "printed": [x for x in p.printed if x],
            "heading": p.head_lines}


def split_tei(vol: dict, pieces: list[Piece], recs: list[dict]) -> etree._ElementTree:
    E = lambda tag, **kw: etree.Element(T + tag, **kw)
    SE = lambda par, tag, **kw: etree.SubElement(par, T + tag, **kw)
    tei = E("TEI", nsmap={None: NS["t"]})
    SE(SE(SE(SE(tei, "teiHeader"), "fileDesc"), "titleStmt"), "title").text = (
        f"Eidgenössische Abschiede Bd. {vol['band']} ({vol['period']}): Stücke, Stückbeschreibung und Text")
    body = SE(SE(tei, "text"), "body")
    for p, r in zip(pieces, recs):
        d = SE(body, "div", type="document", n=f"{r['no']}{r['sub'] or ''}" if r["no"] is not None else "")
        d.set(XML_ID, r["id"])
        d.set("subtype", r["part"])
        md = SE(d, "div", type="metadata")
        head = SE(md, "head")
        head.text = " ".join(r["heading"])
        if r["date_from"]:
            dt = SE(md, "date", type="session")
            dt.set("from" if r["date_from"] != r["date_to"] else "when", r["date_from"])
            if r["date_from"] != r["date_to"]:
                dt.set("to", r["date_to"])
            dt.text = r["date_text"]
        if r["place"]:
            SE(md, "placeName", type="session").text = r["place"]
        if r["kind"]:
            SE(md, "term", type="assembly").text = r["kind"]
        for a in r["archives"]:
            SE(SE(md, "msIdentifier"), "idno").text = a
        if r["envoys"]:
            lp = SE(md, "listPerson", type="envoys")
            for e in r["envoys"]:
                per = SE(lp, "person", role="envoy")
                SE(per, "persName").text = e["name"]
                if e["amt"]:
                    SE(per, "roleName").text = e["amt"]
                aff = SE(per, "affiliation")
                aff.text = e["ort"] + (f" ({e['sub']})" if e["sub"] else "")
        tx = SE(d, "div", type="text")
        for it in r["items"]:
            idv = SE(tx, "div", type="item", ana=it["kind"])
            if it["sig"]:
                idv.set("n", it["sig"])
                SE(idv, "label").text = f"{it['sig']}."
            SE(idv, "p", corresp=f"#{it['pb']}").text = it["text"]
        for s in r["source"]:
            SE(SE(tx, "div", type="source"), "p", corresp=f"#{s['pb']}").text = s["text"]
        if r["notes"]:
            nd = SE(d, "div", type="notes")
            for n_ in r["notes"]:
                SE(nd, "note").text = n_
    return etree.ElementTree(tei)


def run_volume(vol: dict) -> dict | None:
    src = config.OUT_DIR / "tei" / f"{vol['volume']}.xml"
    if not src.exists():
        return None
    tree = etree.parse(str(src))
    pieces, report = collect(tree, vol["volume"])
    recs = [record(p, report) for p in pieces]
    out = config.OUT_DIR / "split"
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"{vol['volume']}.jsonl").open("w") as fh:
        for r in recs:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    split_tei(vol, pieces, recs).write(str(out / f"{vol['volume']}.xml"), xml_declaration=True, encoding="utf-8",
                                       pretty_print=True)
    report["pieces"] = len(recs)
    report["with_date"] = sum(1 for r in recs if r["date_from"])
    report["with_envoys"] = sum(1 for r in recs if r["envoys"])
    report["items"] = sum(len(r["items"]) for r in recs)
    (out / f"{vol['volume']}.report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume")
    a = ap.parse_args()
    want = set(a.volume.split(",")) if a.volume else None
    with config.VOLUMES_TSV.open() as fh:
        vols = [v for v in csv.DictReader(fh, delimiter="\t") if not want or v["volume"] in want]
    for v in vols:
        rep = run_volume(v)
        if rep:
            print(v["volume"], {k: rep[k] for k in ("pieces", "anchors", "with_date", "with_envoys", "items",
                                                    "unread_pages")},
                  "rejected", len(rep["rejected_numbers"]), "unparsed", len(rep.get("unparsed_headings", [])),
                  flush=True)


if __name__ == "__main__":
    main()
