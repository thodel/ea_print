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
of its part (+1, or a gap of up to MAX_GAP for pages not yet read); numbering restarts in every part. In the edition
the whole sequence is weighed at once (`assign_numbers`): a misread number is corrected from its neighbours (`no_read`
keeps the reading), and a number inside a heading, after the references of the piece before, opens a piece too. Item letters
(a. b. … z. aa.) are accepted only in sequence, so "m. g. Herren" or "u. s. w." do not split an item.

  python -m ea_print.segment [--volume EA_4_1b]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict, namedtuple
from functools import cache

from lxml import etree

from . import config, titel
from .ocr import fs_fix

T = "{http://www.tei-c.org/ns/1.0}"
NS = {"t": "http://www.tei-c.org/ns/1.0"}
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
MAX_GAP = 25
FIRST_EDITION = ("EA_1_1839", "EA_1_REG")   # only their register is used (ea_print.edition1839)
OVERVIEW = re.compile(r"^(Uebersicht|Übersicht|Herrschaftsangelegenheiten|Schirmortsangelegenheiten)\b")
PIECE_PARTS = ("edition", "beilagen", "anhang", "herrschaft", "schirmort")
NOTE_HEAD = re.compile(r"^(?:Zu\s+)?(?:Abschied|Seite)\b[\s,]*(\d{1,4})")
NOTE_LIST = re.compile(r"^[A-Z]\.\s+[A-ZÄÖÜ]")
NOTE_NEW = re.compile(r"^(?:Anhang|(?:Urkundliches\s+)?Verzeichni)")
NOTE_ABSCH = re.compile(r"^(?:Zu\s+)?Abschied\b[\s,]*(\d{1,4})\s*,?\s*([a-z]{1,2})?")
NOTE_PAGES = re.compile(r"(?:^Zu\s+Seite|\(Seite)\s*([\d.,\s]+)")
NOTE_PAGE_HEAD = re.compile(r"^\s*(?:\d+\.\s*)?Zu\s+(?:S\.|Seite)\s*\d")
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
    "Drei Bünde", "III Bünde", "Mülhausen", "Rotweil", "Rottweil", "Genf", "Neuenburg", "Constanz", "Konstanz", "Savoyen",
    "Frankreich", "Oesterreich", "Mailand", "Venedig", "Spanien", "Burgund", "Strassburg", "Straßburg", "Basel-Stadt",
    "Baden", "Thurgau", "Rapperswil", "Rapperschwyl", "Engelberg", "Einsiedeln", "Gersau", "Neuenstadt",
]
_PL = "|".join(re.escape(p) for p in sorted(ENVOY_PLACES, key=len, reverse=True))
# an Ort opens after a full stop, also after "—" (Ort not represented: "Uri. — Schwyz."), ".)" and a note mark ".*)"
ENVOY_PLACE = re.compile(rf"(?:(?<=^)|(?<=[.;:)—–*]\s))({_PL})\.(?:\s+|$)")
# the source after the list: "— E. A. A. fol. 27 b. (Die eingeklammerten Namen aus andern Quellen.)"
ENVOY_SOURCE = re.compile(r"\s+[—–]\s+(?=(?:[A-ZÄÖÜ][a-zäöü]{0,12}\.\s?){1,4}.{0,40}?\b(?:fol|S|p|Bl|Nr)\.\s*\d).*$")
OFFICE = re.compile(r"^((?:alt-)?(?:Landammann|Ammann|Vogt|Landvogt|Spitalmeister|Schultheiß|Schultheiss|Burgermeister|"
                    r"Bürgermeister|Säckelmeister|Seckelmeister|Sackelmeister|Hauptmann|Venner|Benner|Pannerherr|Statthalter|"
                    r"Landschreiber|Stadtschreiber|Ritter|Junker|Meister|Herr|Doctor|Dr\.))\s+(?=[A-ZÄÖÜ(])")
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
    return fs_fix(out)          # again after joining: «zu-|fammen» is no word of the list line by line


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
    t = text.replace("**", "").replace("=", "-")
    t = re.sub(r"(\w)-\n(\w)", lambda m: m.group(1) + (m.group(2) if m.group(2).islower() else "-" + m.group(2)), t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"^\s*Gesandte\s*:?\s*", "", t)
    refs = []
    m = ENVOY_SOURCE.search(t)
    if m:
        refs.append(m.group(0).strip(" —–"))
        t = t[:m.start()]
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
        seg = re.sub(r"\s*\*\)$", "", seg).strip(" —–-.")   # "—" = no envoy for this Ort; "*)" note mark
        inbr = False   # a bracketed group may span several persons: "(Hans von Capol, …; Hans Brun, …; …)"
        for person in re.split(r";\s*", seg):
            person = person.strip()
            bracket = inbr or person.startswith("(")
            depth = person.count("(") - person.count(")")
            inbr = (inbr or person.startswith("(")) and not (person.endswith(")") and depth <= 0) if person.startswith("(") or inbr else False
            if person.startswith("(") and (")" not in person[:-1] or person.endswith(")")):
                person = person[1:]   # "(Jörg Schöni, Hofmeister zu Königsfelden.)": name from another source
            if person.endswith(")") and person.count(")") > person.count("("):
                person = person[:-1]
            person = person.strip().rstrip(".")
            if not person or person in ("—", "-"):
                continue
            sub = None
            ms = re.search(r",\s*von\s+([A-ZÄÖÜ][\wäöü. -]+)$", person)
            if ms:
                sub, person = ms.group(1).strip(), person[:ms.start()]
            if ":" in person:   # "Namens des Bischofs und des Domstifts: Johannes Schindrig, Domherr"
                pre, _, person = person.partition(":")
                sub = sub or pre.strip()
            name, _, amt = person.partition(",")
            mo = OFFICE.match(name)   # "Ammann (Niklaus) Halter", "Spitalmeister (Peter Toffis)"
            if mo and len(name[mo.end():].split()) >= 1:
                amt = ", ".join(x for x in (mo.group(1), amt.strip()) if x)
                name = name[mo.end():]
            name = re.sub(r"\(([^)]+?)\??\)", r"\1", name).strip()   # editor's supplied forename
            names = [name]
            if not amt and " und " in name:   # "Antonio Antelmi und Pietro Vico"
                a_, b_ = name.split(" und ", 1)
                if all(len(x.split()) >= 2 and x.strip()[:1].isupper() for x in (a_, b_)):
                    names = [a_, b_]
            for nm in names:
                e_ = {"ort": place, "name": nm.strip(), "amt": amt.strip() or None, "sub": sub}
                if bracket:
                    e_["bracket"] = True   # printed in parentheses: from another source than the Abschied
                out.append(e_)
    if out and sum(bool(ART_REF.match(e["name"])) for e in out) * 2 >= len(out):
        # not envoys but a list of cross-references into the Herrschaft part ("Landvögte Art. 158; …")
        return [], [], refs + [text.replace("**", "").strip()]
    return out, unknown, refs


# a day before a month name: «1. August», «20. Mai», «8. und 9. September» (issue #1, step 0)
DATE_AFTER = re.compile(r"(?:\*\*)?\s*(?:(?:und|u\.|bis|oder)\s+\d{1,2}\.\s*)?"
                        r"(?:Jan|Jän|Jenn|Feb|Horn|Mär|Merz|Apr|Mai|May|Jun|Brach|Jul|Heu|Aug|Sep|Herbst|Oct|Okt|Wein|Nov|"
                        r"Winter|Dec|Dez|Christ)[a-zäöü]*\b")


def item_ids(items: list[dict]) -> None:
    """A fixed id for each point of a piece: «p-c» after its sign, «p-0» for text before the first sign, «p-c.2» for a
    sign that comes twice; the piece page anchors them (EA_4_1b-0345#p-c)."""
    seen: Counter = Counter()
    for it in items:
        base = f'p-{it["sig"] or 0}'
        seen[base] += 1
        it["pid"] = base if seen[base] == 1 else f"{base}.{seen[base]}"


def split_items(text: str, last: str | None) -> tuple[list[tuple[str | None, str]], str | None]:
    """Running text -> [(sig, text)]; sig None for text before the first item (continued from the previous one)."""
    parts, pos, cur, sig = [], 0, None, last
    for m in ITEM.finditer(text):
        cand = m.group(2)
        if cand not in letters_after(sig):
            continue
        if cand.isdigit() and DATE_AFTER.match(text, m.end()):   # «vom 1. August 1291»: a date, not point 1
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
        self.no_read: int | None = None   # the number as read, where the sequence shows it is wrong


def herrschaft_ranges(volume: str) -> list[tuple[int, int, str]]:
    """PDF page ranges (0-based) of the parts "Herrschaftsangelegenheiten" / "Schirmortsangelegenheiten"."""
    f = config.ROOT / "config" / "structure" / f"{volume}.json"
    if not f.exists():
        return []
    out = []
    for p in json.loads(f.read_text())["parts"]:
        if p["kind"] == "edition" and (m := re.match(r"(Herrschafts|Schirmorts)angelegenheiten", p["title"])):
            out.append((p["first"], p["last"], "herrschaft" if m.group(1) == "Herrschafts" else "schirmort"))
    return out


# --- piece numbers: the edition runs 1, 2, 3 …, single numbers are misread («510.» for 410) ----------------------------
BARE_NUM = re.compile(r"^[\s*]*(\d{1,4})\s*([a-z])?\s*\.?[\s*]*$")
TAGS = re.compile(r"</?[a-z]+>")
MISSING, REJECT, REJECT_BACK, REJECT_PLAIN, MISREAD = .4, 1.5, .5, .2, 1.0


# the volumes whose Anhang is a series of Roman sections, each with acts numbered from 1 (checked in print); elsewhere
# Roman headings are sub-headings (Bd. 2: «I. Oesterreich», «II. Kärnthen» in the table of princes)
ROMAN_ANHANG = {"EA_6_1_II", "EA_6_2_II"}
ROMAN_HEAD = re.compile(r"^\s*([IVXL]{1,6})\.(?:\s+[A-ZÄÖÜ„»\"(]|\s*$)")   # «I. Actenstücke …» or «I.» over its title


def roman(r: str) -> int:
    v = {"I": 1, "V": 5, "X": 10, "L": 50}
    return sum(-v[a] if i + 1 < len(r) and v[a] < v[r[i + 1]] else v[a] for i, a in enumerate(r))


def heading_number(lines: list[str], i: int):
    """The piece number in line `i` of a heading: (number, letter) or None. In the first line it may be followed by the
    title; inside a heading (after «Man sehe auch im Abschnitte Herrschaftsangelegenheiten: …») it stands alone."""
    t = TAGS.sub("", lines[i]).replace("**", "").lstrip("* ")
    m = NUM.match(t) if i == 0 else None
    m = m or BARE_NUM.match(t)
    if i == 0 and (ab := re.match(r"^(\d{1,4}),\s*([A-Z])\.$", t.strip())):   # Bd. 3/2: Beilage «29, A.», «29, B.»
        return int(ab.group(1)), ab.group(2).lower()
    if m is None or (i > 0 and not any(YEAR.search(x) or KIND.search(x) for x in lines[i + 1:])):
        return None
    if i == 0 and not NUM.match(t) and not any(YEAR.search(x) for x in lines[1:]):   # «4» without a full stop
        return None
    return int(m.group(1)), m.group(2)


def assign_numbers(cands: list[tuple[int, str | None, bool]], gaps: list[int] | None = None) -> list[int | None]:
    """The true number of each candidate (number as read, letter, has a date) of one numbered part, in page order, None
    where it opens no piece. Cheapest path over the running number: a skipped number, a rejected heading and a
    corrected one all cost something, so «42, 48, 44, 45» becomes 42, 43, 44, 45 and a lasting jump stays a jump.
    Numbers printed out of order (Bd. 7/1: 326, 328, 329, 327) keep their number."""
    best: dict[int | None, tuple[float, tuple | None]] = {None: (0.0, None)}   # last number -> (cost, path)
    for i, (n, sub, dated) in enumerate(cands):
        limit = gaps[i] if gaps else MAX_GAP
        new: dict[int | None, tuple[float, tuple | None]] = {}

        def put(state, cost, path, new=new):
            if state not in new or cost < new[state][0]:
                new[state] = (cost, path)
        for last, (cost, path) in best.items():
            back = last is not None and 0 < last - n <= 8
            put(last, cost + (REJECT_PLAIN if not dated else REJECT_BACK if back else REJECT), (None, path))
            if last is None:
                put(n, cost, (n, path))
            elif 0 < n - last <= limit:
                put(n, cost + MISSING * (n - last - 1), (n, path))
            elif n == last and sub:
                put(n, cost, (n, path))
            if last is not None and dated and n != last + 1:
                put(last + 1, cost + MISREAD, (last + 1, path))
        low = min(c for c, _ in new.values())
        best = {k: v for k, v in new.items() if v[0] <= low + 12}
    path = min(best.values(), key=lambda v: v[0])[1] if best else None
    out: list[int | None] = []
    while path is not None:
        out.append(path[0])
        path = path[1]
    out.reverse()
    used = {x for x in out if x is not None}
    for i, (n, _, dated) in enumerate(cands):
        near = [x for x in out[max(0, i - 3):i + 4] if x is not None]
        if out[i] is None and dated and n not in used and any(abs(n - x) <= 8 for x in near):
            out[i] = n
            used.add(n)
    return out


def number_fixes(volume: str) -> dict[tuple[int, int], int]:
    """config/piece_no_fix.tsv: numbers of Beilagen and Anhang set by hand, (PDF page from 0, number read) -> number."""
    f = config.CONFIG_DIR / "piece_no_fix.tsv"
    if not f.exists():
        return {}
    with f.open() as fh:
        return {(int(r["page"]), int(r["read"])): int(r["no"]) for r in csv.DictReader(fh, delimiter="\t")
                if r["volume"] == volume}


@cache
def heading_fixes() -> dict[str, tuple[str, str]]:
    """config/heading_fix.tsv: piece id -> (as read, as printed), checked against the page image."""
    f = config.CONFIG_DIR / "heading_fix.tsv"
    if not f.exists():
        return {}
    with f.open() as fh:
        return {r["id"]: (r["read"], r["correct"]) for r in csv.DictReader(fh, delimiter="\t")}


@cache
def wortlaut_fixes() -> dict[tuple[str, str], list[tuple[str, str]]]:
    """config/wortlaut_fix.tsv: source wording the reading model labelled as the editor's account: (piece, page) ->
    [(first words, label)]. SOURCE / HEADER relabel a whole paragraph of the page (a charter that continues over the
    page break; a sheet signature), TEXT / NOTES the reverse: the editor's account or an archive note carried as source.
    quelle / referat / referat+quelle set the kind of one point and leave the division alone."""
    out: dict[tuple[str, str], list[tuple[str, str]]] = {}
    f = config.CONFIG_DIR / "wortlaut_fix.tsv"
    if f.exists():
        for r in csv.DictReader(f.open(), delimiter="\t", quoting=csv.QUOTE_NONE):
            out.setdefault((r["id"], r["pb"]), []).append((r["anfang"], r["art"]))
    return out


def relabel(pid: str, pb: str | None, text: str, label: str, block: bool) -> str:
    for start, art in wortlaut_fixes().get((pid, (pb or "").rsplit("_", 1)[-1]), []):
        if art.isupper() == block and text.startswith(start):
            return art
    return label


# "„…“ — Der Abschied fehlt.": a quotation with the editor's remark, reference or summary after its last closing mark
EDITOR = re.compile(r"\b(?:und|auf|aus|zu|nicht|ist|seien?|wird|werden|wurde|haben|der|die|das|dem|den|diese[rs]?|vo[nm]|eine?|"
                    r"fehlt|siehe|vgl|Abschied|Rathsbuch|Archiv|Protokoll|Original|Acten)\b", re.I)
OLD_SPELLING = re.compile(r"\b(?:vnn?d|vff?|uff?|uß|vß|zuo|nit|ouch|vnns?|syn?|dz|gsin|hand|üch|inen|harumb|est|cum|que|les|che|"
                          r"vnser\w*|w[öe]ll\w*|söll\w*|sölich\w*|üwer\w*)\b", re.I)


def editor_tail(text: str) -> bool:
    """A point read as source wording that opens with a quotation and goes on, after the last closing mark, in the
    editor's modern German. Where a mark is missing or the rest keeps the old spelling, the point stays as it is."""
    end = max(text.rfind("“"), text.rfind("”"))
    if not re.match(r"\W*„", text) or end < 0 or "„" in (rest := text[end + 1:]):
        return False
    new = len(EDITOR.findall(rest))
    return len(re.findall(r"[^\W\d_]{2,}", rest)) >= 4 and new >= 2 and new > 3 * len(OLD_SPELLING.findall(rest))


@cache
def date_fixes() -> dict[str, tuple[str, str, str]]:
    """config/date_fix.tsv: years misread (a bold 3 as 5) or misprinted: piece id -> (as read, year, lesung | druck)."""
    f = config.CONFIG_DIR / "date_fix.tsv"
    if not f.exists():
        return {}
    with f.open() as fh:
        return {r["id"]: (r["read"], r["year"], r["where"]) for r in csv.DictReader(fh, delimiter="\t")}


def edition_numbers(tree, hr) -> dict:
    """(element, line) of every numbered HEADING of the edition -> its number, or None if it opens no piece."""
    groups: dict[str | None, list] = {}
    part = section = None
    unread: dict[str | None, int] = {}
    for el in tree.find(".//t:body/t:div", NS):
        tag = etree.QName(el).localname
        if tag == "pb":
            idx = int(el.get("facs").rsplit("=", 1)[1]) - 1
            part = next((k for a, b, k in hr if a <= idx <= b), None) or el.get("type")
            section = el.get("subtype")
            if el.get("ana"):
                unread[section] = unread.get(section, 0) + 1
        elif tag == "ab" and part == "edition" and el.get("type") == "HEADING":
            lines = [x for x in "".join(el.itertext()).split("\n") if x.strip()]
            for i in range(len(lines)):
                if (h := heading_number(lines, i)):
                    dated = i > 0 or any(YEAR.search(x) for x in lines[i:]) or (i == 0 and len(lines) == 1 and h[0] >= 100)
                    groups.setdefault(section, []).append(
                        ((el, i), (*h, dated), min(MAX_GAP + 4 * unread.get(section, 0), 400)))
                    unread[section] = 0
    out = {}
    for rows in groups.values():
        for (key, _, _), no in zip(rows, assign_numbers([c for _, c, _ in rows], [g for *_, g in rows])):
            out[key] = no
    return out


def cut_heading(el, at: int) -> tuple:
    """A HEADING that closes one piece and opens the next: two headings, cut before line `at`."""
    lines = [x for x in "".join(el.itertext()).split("\n") if x.strip()]
    out = []
    for part in (lines[:at], lines[at:]):
        new = etree.Element(el.tag, dict(el.attrib))
        new.attrib.pop(XML_ID, None)
        new.tail = el.tail
        for k, x in enumerate(part):
            lb = etree.SubElement(new, T + "lb", n=str(k + 1))
            lb.tail = x.strip() + ("\n" if k + 1 < len(part) else "")
        out.append(new)
    return tuple(out)


def collect(tree, volume: str):
    """Walk the volume TEI, cut it into pieces at numbered HEADINGs (in sequence per part).
    In the Herrschaft parts the piece is the Herrschaft (bookmark section); its HEADINGs are topics, kept in the flow."""
    hr = herrschaft_ranges(volume)
    numbers, fixes = edition_numbers(tree, hr), number_fixes(volume)
    blocks = []
    for el in tree.find(".//t:body/t:div", NS):
        at = next((i for i in range(1, 60) if numbers.get((el, i)) is not None), None) if el.get("type") == "HEADING" else None
        if at is None:
            blocks.append(el)
        else:
            head, tail = cut_heading(el, at)
            numbers[tail, 0] = numbers[el, at]
            blocks += [head, tail]
    hsec: dict[str, int] = {}
    pieces, last_no, cur, seq = [], {}, None, 0
    follows = {}   # HEADING -> the text of the block after it
    abs_ = [x for x in blocks if etree.QName(x).localname == "ab"]   # across page breaks
    for a, b in zip(abs_, abs_[1:]):
        if a.get("type") == "HEADING":
            follows[a] = "".join(b.itertext()).strip()[:40]
    # Beilagen and Anhang: the numbered headings of each part, to see whether a 1 or 2 comes next (a collection of acts starts at 1; a «15.»
    # before them is a number inside a text, Bd. 6/1 II)
    low_ahead: dict[tuple, list] = defaultdict(list)
    _part = _sec = None
    for i, el in enumerate(blocks):
        if etree.QName(el).localname == "pb":
            _part, _sec = el.get("type"), el.get("subtype")
        elif _part in ("beilagen", "anhang") and el.get("type") == "HEADING":
            ls = [x for x in "".join(el.itertext()).split("\n") if x.strip()]
            if ls and (h := heading_number(ls, 0)):
                low_ahead[(_part, _sec)].append((i, h[0]))
    pos = {id(el): i for i, el in enumerate(blocks)}
    # an Anhang in Roman sections («I. Actenstücke …», «VIII. Vnuergrifflich project …», Bd. 6/1 II): the sections are
    # the pieces, the Arabic numbers inside them the acts of a section
    roman_keys = set()
    _cnt: Counter = Counter()
    _part = _sec = None
    for el in blocks:
        if etree.QName(el).localname == "pb":
            _part, _sec = el.get("type"), el.get("subtype")
        elif _part == "anhang" and el.get("type") == "HEADING":
            ls = [x for x in "".join(el.itertext()).split("\n") if x.strip()]
            if ls and (rh := ROMAN_HEAD.match(TAGS.sub("", ls[0]))) and (len(ls) > 1 or ls[0].strip() != rh.group(0).strip()):
                _cnt[(_part, _sec)] += 1
    roman_keys = {k for k, v in _cnt.items() if v >= 3} if volume in ROMAN_ANHANG else set()
    last_roman: dict[tuple, int] = {}
    unread, seen_ids, sec_no = {}, set(), {}   # unread pages since the last anchor of each part: each may hide a few numbers
    pb, part, section = None, None, None
    report = {"anchors": 0, "rejected_numbers": [], "unread_pages": 0}
    # Bd. 7–8: the Anhang is a run of notes ("Zu Abschied 5. (Seite 2. 3.)", "Zu Seite 562. Art. 143.") and lists
    # ("F. Großbritannien."), not numbered pieces: each note / list becomes a piece of its own (id <vol>-N001 …)
    note_style = sum(1 for el in tree.iterfind(".//t:ab[@type='HEADING']", NS)
                     if NOTE_HEAD.match("".join(el.itertext()).strip())) >= 3
    notes_no = 0
    for el in blocks:
        tag = etree.QName(el).localname
        if tag == "pb":
            pb, part, section = el, el.get("type"), el.get("subtype")
            idx = int(el.get("facs").rsplit("=", 1)[1]) - 1
            hp = next((k for a, b, k in hr if a <= idx <= b), None)
            if hp:
                part = hp
                if el.get("ana") and cur is not None and cur.part in ("herrschaft", "schirmort"):
                    cur.flow.append(("UNREAD", [], el.get(XML_ID)))
                if section and not OVERVIEW.match(section) and (cur is None or cur.section != section):
                    hsec.setdefault(section, len(hsec) + 1)
                    seq += 1
                    cur = Piece(volume, part, None, None, seq)
                    cur.id = f"{volume}-H{hsec[section]:02d}"
                    cur.section = section
                    cur.head_lines = [section.rstrip(".*) ")]
                    pieces.append(cur)
                elif section and OVERVIEW.match(section):
                    cur = None
            elif cur is not None and cur.part in ("herrschaft", "schirmort"):
                cur = None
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
        if part in ("herrschaft", "schirmort"):
            if cur is not None and lab not in ("HEADER", "OTHER", "INDEX"):
                cur.els.append(el)
                (cur.notes.append((dehyphen(lines), pb.get(XML_ID))) if lab == "NOTES"
                 else cur.flow.append((lab, lines, pb.get(XML_ID))))
            continue
        if lab == "HEADING" and part == "anhang" and note_style and lines:
            h0 = lines[0].replace("**", "").strip()
            if (NOTE_HEAD.match(h0) or NOTE_LIST.match(h0) or NOTE_NEW.match(h0)
                    or cur is None or cur.part != "anhang") and not NUM.match(h0):
                seq += 1
                notes_no += 1
                cur = Piece(volume, "anhang", None, None, seq)
                cur.id = f"{volume}-N{notes_no:03d}"
                cur.section = section
                pieces.append(cur)
                idx = int(pb.get("facs").rsplit("=", 1)[1]) - 1
                cur.pages.append(idx)
                cur.printed.append(pb.get("n") or "")
                cur.els += [pb, el]
                cur.head_lines.extend(lines)
                continue
        if lab == "HEADING" and (part, section) in roman_keys and lines:
            rm = ROMAN_HEAD.match(TAGS.sub("", lines[0]))
            if rm and rm.group(0).strip() == lines[0].strip() and len(lines) == 1:
                rm = None                                   # «I.» with nothing after it
            if rm and roman(rm.group(1)) == last_roman.get((part, section), 0) + 1:   # in sequence: «XII. Hausrath»
                n = roman(rm.group(1))                                               # under XV is a sub-heading
                last_roman[(part, section)] = n
                seq += 1
                cur = Piece(volume, part, n, None, seq)
                if cur.id in seen_ids:
                    sec_no.setdefault(section, len(sec_no) + 1)
                    cur.id = f"{volume}-S{sec_no[section]:02d}-{n:04d}"
                seen_ids.add(cur.id)
                cur.section = section
                pieces.append(cur)
                report["anchors"] += 1
                cur.pages.append(int(pb.get("facs").rsplit("=", 1)[1]) - 1)
                cur.printed.append(pb.get("n") or "")
                cur.els += [pb, el]
                cur.head_lines.extend(lines)
                continue
            lab = "TEXT"                                    # an act inside the section: its heading stays in the text
        if lab == "HEADING":
            m = heading_number(lines, 0) if lines else None
            if m:
                read, sub = m
                key = (part, section)
                n = fixes.get((int(pb.get("facs").rsplit("=", 1)[1]) - 1, read), read)
                if n == 0:   # config/piece_no_fix.tsv: a numbered part of a piece, not a piece
                    m = None
            if m:
                prev = last_no.get(key)
                gap = min(MAX_GAP + 4 * unread.get(key, 0), 400)
                dated = any(YEAR.search(x) for x in lines)
                if part in ("beilagen", "anhang") and dated:
                    gap = max(gap, 80)          # dated acts of an Anhang, many numbers only in the text (Bd. 6/2 II)
                year_like = 1200 <= n <= 1850 and (prev is None or n - prev > gap)
                ok = not year_like and (prev is None or 0 <= n - prev <= gap and not (n == prev and not sub))
                if (ok and prev is None and n > 2 and part in ("beilagen", "anhang")
                        and next((k for j, k in low_ahead.get(key, []) if j > pos[id(el)]), 99) <= 2):
                    ok = False                  # «15.» before the collection's «1.»: a number inside a text
                if part == "edition":
                    ok = numbers.get((el, 0)) is not None
                    n = numbers[el, 0] if ok else n
                elif part in ("beilagen", "anhang") and ok and cur is not None and cur.part == part:
                    # a treaty or mandate in a Beilage numbers its articles (Bd. 7/1, 5/2 II, 6/1 II): a number alone,
                    # followed by the article text; a Beilage has a title («4. Unionstractat …»), a short Anhang piece
                    # of Bd. 1 a number and then its date («6.» «1245, 2. Juli. Murten …»)
                    head = NUM.match(TAGS.sub("", lines[0]).replace("**", "").lstrip("* "))
                    titled = any(re.search(r"[A-Za-zÄÖÜäöü]{3}", x)
                                 for x in [head.group(3) if head else ""] + lines[1:])
                    if not titled and not re.match(r"\W*1[2-8]\d\d\b", follows.get(el, "")):
                        ok = False
                        report["articles_in_pieces"] = report.get("articles_in_pieces", 0) + 1
                if ok:
                    seq += 1
                    cur = Piece(volume, part, n, sub, seq)
                    if n != read:
                        cur.no_read = read
                        report.setdefault("corrected_numbers", []).append([pb.get(XML_ID), read, n])
                    if cur.id in seen_ids:   # numbering restarts in every Herrschaft: prefix the section ordinal
                        sec_no.setdefault(section, len(sec_no) + 1)
                        cur.id = f"{volume}-S{sec_no[section]:02d}-{n:04d}{sub or ''}"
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
                report["rejected_numbers"].append([pb.get(XML_ID), read, prev])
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
    if p.part in ("herrschaft", "schirmort"):
        return record_herrschaft(p)
    fix = date_fixes().get(p.id)
    lines = [x.replace(fix[0], fix[1], 1) for x in p.head_lines] if fix else p.head_lines
    if (hf := heading_fixes().get(p.id)):                 # config/heading_fix.tsv: a word misread in the heading
        lines = [x.replace(hf[0], hf[1], 1) for x in lines]
    h = parse_heading(lines)
    if fix and fix[2] == "druck":
        h["date_text"] = h["date_text"].replace(fix[1], f"{fix[1]} [im Druck {fix[0]}]", 1)
    archives = [a.strip() for blk in p.archives for a in ARCHIVE_SPLIT.split(blk) if a.strip()]
    envoys, unknown, refs = parse_envoys(dehyphen(p.envoys_text)) if p.envoys_text else ([], [], [])
    report.setdefault("unknown_envoy_places", []).extend(unknown)
    items, last, source, xref = [], None, [], False
    for lab, lines, pbid in p.flow:
        text = dehyphen(lines)
        lab = relabel(p.id, pbid, text, lab, block=True)
        if lab == "HEADER":
            continue
        if lab == "NOTES":
            p.notes.append((text, pbid))
            continue
        if xref or XREF_INTRO.search(text):
            head = XREF_INTRO.split(text, 1)[0].strip() if not xref else ""
            body = text[len(head):] if head else text
            if head:
                parts, last = split_items(expand_groups(head), last)
                items += [{"sig": sg, "kind": "referat", "text": x, "pb": pbid} for sg, x in parts]
            new = parse_xref(body)
            if new or not xref:
                xref = True
                for it in new:
                    it["pb"] = pbid
                    same = next((i for i in items if i["sig"] == it["sig"]), None)
                    if same is None:
                        items.append(it)
                    elif not (same.get("target") or {}).get("art"):   # "(S. u. Thurgau.)" + table entry: one item
                        same["target"] = it["target"]
                continue
            xref = False
        text = expand_groups(text)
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
            elif (ms := SIEHE.match(x)):
                items.append({"sig": sig, "kind": "verweis", "text": x, "pb": pbid,
                              "target": {"herrschaft": ms.group("h"), "art": None, "art_to": None, "topic": None}})
            else:
                items.append({"sig": sig, "kind": kind, "text": x, "pb": pbid})
    for it in items:
        if it["kind"] == "quelle" and editor_tail(it["text"]):
            it["kind"] = "referat+quelle"
        it["kind"] = relabel(p.id, it["pb"], it["text"], it["kind"], block=False)
    item_ids(items)
    if items and items[0]["sig"] is None:
        first = items[0]
        if fix and h["date_text"] is None:                # the Anhang of vol. 1: the year opens the text, not the heading
            first["text"] = re.sub(rf"^{fix[0]}\b", fix[1], first["text"])
        if h["date_text"] is None and (m := LEAD_DATE.match(first["text"])):
            h["date_text"] = m.group(1).strip()
            h["date_from"], h["date_to"], h["year"] = parse_date(h["date_text"])
        if h["kind"] is None and (m := LEAD_KIND.match(first["text"])):
            h["kind"] = m.group(1).strip()
    if (h["no"] is None or not (h["date_text"] or h["kind"])) and "-N" not in p.id:
        report.setdefault("unparsed_headings", []).append([p.id, p.head_lines[:4]])
    return {"id": p.id, "volume": p.volume, "part": p.part, "no": p.no, "sub": p.sub, "no_read": p.no_read, "year_read": int(fix[0]) if fix else None,
            "kind": h["kind"],
            "place": h["place"], "date_text": h["date_text"], "date_from": h["date_from"], "date_to": h["date_to"],
            "year": h["year"], "archives": archives, "envoys": envoys, "items": items, "source": source,
            "notes": [n for n, _ in p.notes], "refs": refs,
            "xrefs": [x for t in refs + [i["text"] for i in items if "Art." in i["text"] and "Abschnitt" in i["text"]]
                      for x in find_art_refs(t)], "section": p.section, "pages": list(dict.fromkeys(p.pages)), "printed": [x for x in p.printed if x],
            "heading": p.head_lines}


# --- Herrschaft parts: topics and numbered articles ------------------------------------------------------------------
# "Art. 1. (1681). Von den VIII … Absch. 92. n. — 2. (1685). …" (Bd. 4–6) / "Art. 38. Ablegung … § 1. || 39. …" (Bd. 7–8)
ART = re.compile(r"(?:(?<=^)|(?<=\s))(Art\.\s*)?(\d{1,4})\.\s+(?=[(\[A-ZÄÖÜ„»\"]|1[2-8]\d\d\b|\d{1,2}\.\s)")
ART_SEP = re.compile(r"(?:\|\||‖|[—–]|--|\s-|^)\s*$")
ART_SOFT = re.compile(r"(?:Absch\.\s*\d{1,4}\.?\s*[a-z]{0,3}\.?|§\s*\d{1,3}\.)\s*$")   # separator lost in OCR
# "(1681). …" (Bd. 4–6) / "1778. …" / "1. 1781. …" (Bd. 8: sub-article 1 of the year 1781)
ART_YEAR = re.compile(r"^(?:\((1[2-8]\d\d)(?:[^)]{0,30})\)\.?|(?:\d{1,2}\.\s+)?(1[2-8]\d\d)(?:\s*(?:u\.|und|[-–—])\s*1[2-8]\d\d)?\.)\s*")
ABSCH = re.compile(r"Absch\.\s*(\d{1,4})\s*\.?\s*([a-z]{1,3})?\b")
PARA = re.compile(r"§\s*(\d{1,3})")
# headings of the Herrschaften divided by years only: "1717. Art. 569. …", "1741. [Die XII zu Lauis regierenden Orte.]",
# "1792. (Man sehe Seite 192.)", "1778. Januar. Art. 1—5. Mai. Art. 6—13.", "1619–1623."
YEAR_PART = re.compile(r"^\s*(?P<a>1[2-8]\d\d)\.?\s*(?:(?P<b>[–—-]+\s*1[2-8]\d\d)\.?\s*$|(?P<art>Art\..*)$|(?P<rest>[\[(].*|"
                       r"(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|October|November|December)\b.*)?$)", re.S)
YEAR_LAST = re.compile(r"(?:^|\)\s*)(1[2-8]\d\d)\.")


def year_part(text: str) -> tuple[int | bool, str] | None:
    """A heading that opens a year -> (year, article text standing in the heading); False as year for a span of years."""
    if not (m := YEAR_PART.match(text)):
        return None
    if m["b"]:
        return False, ""
    last = YEAR_LAST.findall(text.strip()) if m["rest"] else []      # "1785. (Man sehe …) 1786. Januar. …"
    return int(last[-1] if last else m["a"]), m["art"] or ""


ART_IBID = re.compile(r"(?:Ibid\.?(?:\s*[a-z]{1,3}\.?)?|Ebend\w*\.?(?:\s*[a-z]{1,3}\.?)?)\s*$")
ART_CITED = re.compile(r"(?:\b(?:[Ss]iehe|[Vv]gl|[Vv]ergl?|[Ss]|[Nn]ote|[Zz]u|[Uu]nd|[Uu]|[Bb]is|[Ii]m|[Dd]en|[Dd]em|[Dd]es|[Dd]er|[Aa]m|[Vv]om)\.?|,)\s*$")
ART_MONTH = re.compile(r"(?:J[aä]n(?:uar|ner)|Februar|Hornung|M[aä]rz|April|Mai|Brachmonat|Juni|Heumonat|Juli|August|Sept(?:ember)?|Herbstmonat|"
                       r"O[ck]t(?:ober)?|Weinmonat|Nov(?:ember)?|Wintermonat|De[cz](?:ember)?|Christmonat)\b")
ART_DITTO = re.compile(r"(?:[„\"”“»]|,,)\s*(\d{1,4})\.[*†]?\)?\s+(?![a-z]{1,3}\b|[„\"”])")     # tables: "Art. 6. 60 Guld. „ 7. 36 „"
# two or more articles in one: "— 304. u. 305. (1568). …", "— 179—181. (1683). …"; or the stop lost: "— 437 (1569). …"
ART_MULTI = re.compile(r"(?:(?<=^)|(?<=\s)|(?<=[|—–]))(Art\.\s*)?(\d{1,4})(?:\s*\.?\s*(?:u\.|und|[—–-])\s*(\d{1,4})\.?|(?=\s))\s*(?=[(\[A-ZÄÖÜ„»\"])")
# the space lost: "Ibid. a.197. (1631.) S. Absch.", "Art. 8.1556. 40 Pf"
ART_TIGHT = re.compile(r"(\d{1,4})\.\s*(?=\(1[2-8]\d\d\.?\)\.?\s+[A-ZÄÖÜ„]|1[2-8]\d\d\.\s)")
# a number (with its year) from the margin, printed beside the line in which the article starts and read into the line:
# "nicht die 64.III Städte … Absch. 357. o. — Die …", "er möglichst 331. (1639.)geschont werde. Ibid. a. Den …"
ART_MARGIN = re.compile(r"(?:(?<=^)|(?<=[\s-]))(\d{1,4})\.\s*(\(1[2-8]\d\d\.?\)\.?)?(?=[A-Za-zÄÖÜäöü(„])")
ART_NEXT = re.compile(r"(?:\|\||[—–]|(?:Ibid|Ebend\w*|Absch\.\s*\d{1,4})\.(?:\s*[a-z]{1,3}\.)?)\s+(?=[(\[A-ZÄÖÜ„»])(?!Absch|Ibid)")
MAX_ART = 1400

Cand = namedtuple("Cand", "start end no to score drop year explicit")


def article_candidates(text: str) -> list[Cand]:
    """Places where an article may start: start, end of the number, number (to: last of several), score, margin number to
    drop from the text with its year, "Art." printed. The score says how much the place looks like a start;
    article_chain decides by the sequence."""
    out: list[Cand] = []
    for m in ART.finditer(text):
        n, before, after = int(m.group(2)), text[max(0, m.start() - 60):m.start()], text[m.end():m.end() + 14]
        if not 0 < n < MAX_ART:
            continue
        explicit, sep = bool(m.group(1)), bool(ART_SEP.search(before)) or m.start() == 0
        soft = bool(ART_SOFT.search(before) or ART_IBID.search(before))
        if not sep and (ART_MONTH.match(after) or not soft and ART_CITED.search(before)):
            continue
        sc = 3 if explicit and sep else 2.5 if explicit else 2 if sep else \
            1.5 if soft else .4 if re.search(r"[.“»)*\]]\s*$", before) else 0
        if sc:
            out.append(Cand(m.start(), m.end(), n, n, sc + (.3 if ART_YEAR.match(text[m.end():m.end() + 40]) else 0), None, "", explicit))
    for m in ART_MULTI.finditer(text):
        n, to, before = int(m.group(2)), int(m.group(3) or m.group(2)), text[max(0, m.start() - 12):m.start()]
        if 0 < n < MAX_ART and 0 <= to - n <= 8 and (ART_SEP.search(before) or m.start() == 0 or m.group(1) and to > n):
            out.append(Cand(m.start(), m.end(), n, to, (2.2 + to - n) if to > n else 1.4, None, "", False))
    seen = {c.end for c in out}
    for rx, sc in ((ART_DITTO, 1), (ART_TIGHT, 1.4)):
        for m in rx.finditer(text):
            if 0 < int(m.group(1)) < MAX_ART and m.end() not in seen and not text[max(0, m.start() - 1):m.start()].isdigit():
                seen.add(m.end())
                out.append(Cand(m.start(), m.end(), int(m.group(1)), int(m.group(1)), sc, None, "", False))
    for m in ART_MARGIN.finditer(text):
        n = int(m.group(1))
        if 0 < n < MAX_ART and (d := ART_NEXT.search(text, m.end(), m.end() + 150)):
            out.append(Cand(d.end(), d.end(), n, n, 1.3, m.span(), m.group(2) or "", False))
    return sorted(out, key=lambda c: (c.start, c.no))


def article_chain(cands: list[Cand]) -> list[int]:
    """Indices of the candidates that make the best sequence of article numbers over a whole Herrschaft: rising, with a
    price on every gap, so that a lost or misread number costs one article and not the rest of the section. A new start
    at "Art. 1." is possible. Candidates of numbered lists inside an article lose against the running numbers."""
    best: list[float] = []
    prev: list[int | None] = []
    size: list[int] = []
    by_no: dict[int, int] = {}          # number -> index of the best chain ending there
    top: int | None = None              # best chain so far, for a new start at 1
    for i, c in enumerate(cands):
        n, sc = c.no, c.score
        b, p = sc - (0 if n == 1 else 1), None
        for k, j in by_no.items():
            if k < n and cands[j].end <= c.start:
                v = best[j] + sc - (0 if n == k + 1 else .5 + .75 * math.log2(n - k))
                if v > b:
                    b, p = v, j
        # a new start at "Art. 1." is cheap after the few last articles of the Herrschaft before; later it is mostly a
        # treaty printed inside an article
        if n == 1 and c.explicit and top is not None and best[top] + sc - (5 if size[top] <= 12 else 40) > b:
            b, p = best[top] + sc - (5 if size[top] <= 12 else 40), top
        best.append(b)
        prev.append(p)
        size.append(1 if p is None else size[p] + 1)
        if c.to not in by_no or b > best[by_no[c.to]]:
            by_no[c.to] = i
        if top is None or b > best[top]:
            top = i
    out = []
    while top is not None:
        out.append(top)
        top = prev[top]
    return out[::-1]


def split_articles(texts: list[str]) -> list[list[tuple[tuple[int, int] | None, str]]]:
    """Blocks of one Herrschaft -> per block [((article no, last no), text)]; None for text continuing the previous article."""
    cands = [(k, c) for k, t in enumerate(texts) for c in article_candidates(t)]
    chosen: dict[int, list[Cand]] = {}
    for i in article_chain([c._replace(start=c.start + (k << 24), end=c.end + (k << 24)) for k, c in cands]):
        chosen.setdefault(cands[i][0], []).append(cands[i][1])
    out = []
    for k, text in enumerate(texts):
        drops = [c.drop for c in chosen.get(k, []) if c.drop]

        def cut(a: int, b: int) -> str:
            t, at = "", a
            for x, y in drops:
                if a <= x < b:
                    t, at = t + text[at:x], y
            return re.sub(r"\s*(?:\|\||[—–])\s*$", "", (t + text[at:b]).strip())
        parts, pos, cur, year = [], 0, None, ""
        for c in chosen.get(k, []):
            parts.append((cur, year + cut(pos, c.start)))
            cur, pos, year = (c.no, c.to), c.end, c.year + " " if c.year else ""
        parts.append((cur, year + cut(pos, len(text))))
        out.append([(n, x) for n, x in parts if x or n is not None])
    return out


PART_TITLE = re.compile(r"(?:Lauis|Mendris|Luggarus|Mainthal|Bellenz|Uznach|Gaster)(?: oder [A-Z]\w+(?: [A-Z]\w+)?)?$")


def herrschaft_titles(p: Piece) -> list[tuple]:
    """The flow of a Herrschaft with its headings resolved: (label, value, pb id); for a heading the value is
    ("year", year, rest), ("part", title), ("note", text) or ("title", depth, title, note, marker),
    with depth and marker None for a heading without one."""
    out: list[tuple] = []
    marks: list[tuple[int, str]] = []            # (index in out, marker) since the last new start
    runs = [marks]
    section = (p.section or "").rstrip(". *)")
    by_year = False             # past a year heading: the part is divided by years, not by topics
    flow = titel.inline_titles(p.flow)
    for at, (lab, lines, pbid) in enumerate(flow):
        text = dehyphen(lines).replace("**", "")
        if lab != "HEADING" or titel.ART_NO.match(text):      # "734. (1765.)" is an article
            out.append((lab if lab != "HEADING" else "TEXT", text, pbid))
            continue
        if (yp := year_part(text)) and len(text) < 200:
            out.append(("HEADING", ("year", *yp), pbid))
            by_year = True
            continue
        if by_year and re.match(r"\s*(?:\[.*\]|\d+|[a-z]{1,2}\.\s.*)\.?\s*$", text):
            continue            # "[XIII und zugewandte Orte.]", a page number, "b. In Bollenz" within an account
        if (m := re.match(r"(.{5,}?)\.\s+(1[2-8]\d\d)\.\s*$", text)) and m[1] == section:
            out.append(("HEADING", ("year", int(m[2]), ""), pbid))            # "Grafschaft Uznach und Gaster. 1713."
            by_year = True
            continue
        parts, rest = titel.heading_parts(text)
        if parts and parts[0][0] == "2" and parts[0][1].startswith("Landschreiber") and [k for _, k in marks if k.isdigit()][-1:] == ["1"] \
                and next((m[1] for lb, ls, _ in flow[at + 1:] if lb == "HEADING" and (m := re.match(r"\W*(\d+)\.\s", ls[0]))), "") == "2":
            # "Art. 1. Verzeichniß der Landvögte und Landschreiber. 1. Landvögte. … 2. Landschreiber.": a list, no article 2
            out.append(("TEXT", re.sub(r"^\W*2\.\s+", "", text), pbid))
            continue
        if any(len(t) >= (200 if k is None or titel.NOT_TITLE.search(t) else 320) for k, t, _ in parts):
            out.append(("TEXT", text, pbid))
            continue
        by_year = by_year and not parts
        for k, t, note in parts:
            if k is None:
                t = re.sub(r"(?<=\w)\.\s+Inhalt$", "", t)           # "Rheinthal. Inhalt."
            if k is None and (titel.CONTENTS.match(t) or re.fullmatch(r"[\d\s.]+", t)):
                continue
            if k is None and (t.startswith("Schirmortsangelegenheiten") or titel.same_title(t, section[:len(t) + 12], .75)):
                marks = []
                runs.append(marks)
                out.append(("HEADING", ("part", None), pbid))
            elif k is None and re.fullmatch(r"[\[(].*[\])]?", t):
                out.append(("HEADING", ("note", t.strip("[]() .")), pbid))
            else:
                if k is not None:
                    marks.append((len(out), k))
                out.append(("HEADING", ("title", None if k is None else 0, t, note, k), pbid))
        if rest:
            out.append(("TEXT", rest, pbid))
    # a heading without marker before a new "1." ("Mendris oder Mendrisio.") opens a part of its own
    heads = [i for i, x in enumerate(out) if x[0] == "HEADING" and x[1][0] in ("title", "part")]
    for n, i in enumerate(heads):
        nxt = next((out[j][1] for j in heads[n + 1:] if out[j][1][0] == "part" or out[j][1][0] == "title" and out[j][1][4] is not None), ("part",))
        if out[i][1][0] == "title" and out[i][1][4] is None and nxt[0] == "title" and nxt[4] in ("1", "I") and PART_TITLE.match(out[i][1][2]):
            out[i] = ("HEADING", ("part", out[i][1][2]), out[i][2])
            for r, run in enumerate(runs):
                if run and run[0][0] < i < run[-1][0]:
                    runs[r:r + 1] = [[x for x in run if x[0] < i], [x for x in run if x[0] > i]]
                    break
    for run in runs:
        for (i, k), depth in zip(run, titel.levels([k for _, k in run])):
            t, note = out[i][1][2:4]
            out[i] = ("HEADING", ("title", depth, t, note, k), out[i][2])
    return out


def record_herrschaft(p: Piece) -> dict:
    path: list[str] = []        # titles of the open levels
    extra = part = None         # a heading without marker below them ("Landschreiber."); a part ("Mendris oder Mendrisio.")
    topic, sub, year = None, None, None
    below = False               # the headings belong under a topic of the Herrschaft before ("b. Zurzach." at the top of the page)
    orte = ""                   # "[Acht Orte: Art. 26–59. …]" of the heading, kept with the first article under it
    arts: list[dict] = []
    intro: list[dict] = []      # lists before the first article: Landvögte, Landschreiber, …
    blocks: list[tuple] = []    # (topic, sub, year, text, pb id, orte)
    for lab, val, pbid in herrschaft_titles(p):
        if lab == "HEADING":
            kind = val[0]
            if kind == "note":
                orte = f"{orte} {val[1]}".strip()
                continue
            if kind == "year":
                # the topic before it headed a list ("Landschreiber zu Bellenz.", "Amtsrechnung."), not these articles
                year, path, extra, part = val[1], [], None, None
            elif kind == "part":
                year, path, extra, part, orte, below = None, [], None, val[1], "", False
            else:
                _, depth, t, note, mark = val
                if depth is None and path:
                    extra = t
                elif depth is None:
                    path, extra = [], t
                else:
                    path, extra = path[:depth] + [t], None
                    if depth == 0:
                        year, orte, below = None, "", not re.match(r"[\dIVX]", mark)
                orte = " ".join(x for x in (orte, note) if x)
            full = path + ([extra] if extra else [])
            topic = " · ".join(x for x in (part, full[0] if full else None) if x) or None
            sub = " · ".join(full[1:]) or None
            if kind == "year" and val[2]:
                blocks.append((topic, sub, year, val[2], pbid, "", below))
            continue
        if lab == "UNREAD":
            continue
        if lab == "ENVOYS":
            intro.append({"head": topic, "text": val, "pb": pbid})
            continue
        if topic and (m := re.match(r"\s*(\[[^\]]*\]\.?)\s*", val)) and titel.NOTE.search(m[1]):
            orte, val = m[1].strip("[]. "), val[m.end():]     # the Orte read into the text after the heading
            if not val:
                continue
        blocks.append((topic, sub, year, val, pbid, orte, below))
        orte = ""
    span, pending = False, None             # pending: the Orte of a heading whose first article comes in a later block
    for (topic, sub, year, _, pbid, orte, below), found in zip(blocks, split_articles([b[3] for b in blocks])):
        if orte:
            if pending:
                intro.append({"head": pending[0], "text": f"[{pending[1]}]", "pb": pbid})
            pending = (topic, orte)
        for n, x in found:
            if n is None:
                if arts:
                    arts[-1]["text"] += " " + x
                else:
                    intro.append({"head": topic, "text": x, "pb": pbid})
                continue
            y = year
            if (m := ART_YEAR.match(x)):
                y, x = int(m.group(1) or m.group(2)), x[m.end():]
            elif y is False:              # "1625–1630.": only a year named by an article of the same span goes on
                y = arts[-1]["year"] if arts and span else None
            elif y is None and arts and arts[-1]["topic"] == topic:
                y = arts[-1]["year"]          # the year is printed only when it changes
            span = year is False
            arts.append({"no": n[0], **({"to": n[1]} if n[1] > n[0] else {}), "topic": topic, "sub": sub, "year": y, "text": x, "pb": pbid,
                         **({"orte": pending[1]} if pending and pending[0] == topic else {}), **({"below": True} if below else {})})
            pending = None
    for a in arts:
        a["absch"] = [{"no": int(m.group(1)), "sig": m.group(2)} for m in ABSCH.finditer(a["text"])]
        a["par"] = [int(m.group(1)) for m in PARA.finditer(a["text"])]
    years = [a["year"] for a in arts if a["year"]]
    return {"id": p.id, "volume": p.volume, "part": p.part, "no": None, "sub": None, "kind": None, "place": None,
            "date_text": f"{min(years)}–{max(years)}" if years else None,
            "date_from": str(min(years)) if years else None, "date_to": str(max(years)) if years else None,
            "year": min(years) if years else None, "archives": [], "envoys": [], "items": [], "source": [],
            "articles": arts, "intro": intro, "notes": [n for n, _ in p.notes], "refs": [], "section": p.section,
            "pages": list(dict.fromkeys(p.pages)), "printed": [x for x in p.printed if x], "heading": p.head_lines}


# --- cross-references from the Abschiede into the Herrschaft part ----------------------------------------------------
# "Man sehe das Verhandelte im Abschnitte Herrschaftsangelegenheiten: Landvogtei Mainthal. a, c, d. Art. 202–204.
#  Justizsachen. b. Art. 195 Beamte." — „ is the ditto mark (same Herrschaft / "Art.")
XREF_INTRO = re.compile(r"(?:Man sehe|Das Verhandelte|Siehe)[^:]{0,80}?(?:Herrschafts|Schirmorts)angelegenheiten\s*:?\s*")
XREF_ENTRY = re.compile(r"(?:(?<=^)|(?<=[\s.„]))(?P<letters>[a-z]{1,3}(?:\s*,\s*[a-z]{1,3})*)\.\s*(?:Art\.|„)\s*"
                        r"(?P<a>\d{1,4})(?:\s*[–—-]+\s*(?P<b>\d{1,4}))?\.?\s*(?P<topic>[^.]*?)(?=\.|$)")
SIEHE = re.compile(r"^\(\s*S\.\s*u\.\s*(?P<h>[^)]+?)\.?\s*\)\.?$")
GROUP_REF = re.compile(r"(?:(?<=^)|(?<=\s))((?:[a-z]{1,2}\s*,\s*)+[a-z]{1,2})\.\s+(\(\s*S\.\s*u\.[^)]*\)\.?)")


def expand_groups(text: str) -> str:
    """"c, d. (S. u. Baden.)" -> "c. (S. u. Baden.) d. (S. u. Baden.)" so that every point is its own item."""
    return GROUP_REF.sub(lambda m: " ".join(f"{x.strip()}. {m.group(2)}" for x in m.group(1).split(",")), text)


def parse_xref(text: str) -> list[dict]:
    """Table of cross-references -> one item per letter: {sig, kind: "verweis", target: {herrschaft, art, art_to, topic}}."""
    text = XREF_INTRO.sub("", text.replace("**", ""))
    out, pos, herr = [], 0, None
    for m in XREF_ENTRY.finditer(text):
        gap = text[pos:m.start()].replace("„", " ").strip(" .,;")
        if gap and gap[:1].isupper():
            herr = gap
        pos = m.end() + 1
        letters = [x.strip() for x in m.group("letters").split(",")]
        a = int(m.group("a"))
        b = int(m.group("b")) if m.group("b") else a
        pair = b - a + 1 == len(letters) and len(letters) > 1
        for i, sig in enumerate(letters):
            out.append({"sig": sig, "kind": "verweis", "text": "", "target": {
                "herrschaft": herr, "art": a + i if pair else a, "art_to": a + i if pair else b,
                "topic": m.group("topic").strip() or None}})
    return out


# Bd. 7–8: "… ist im zweiten Abschnitte …, und zwar bei der Vogtei Uznach Art. 1 bis 5." / "Luggaruß und Mainthal Art. 489"
HART = re.compile(r"(?P<h>[A-ZÄÖÜ][\wäöüß]+(?:\s+(?:und|oder)\s+[A-ZÄÖÜ][\wäöüß]+)?)\.?,?\s+Art\.\s*(?P<a>\d{1,4})"
                  r"(?:\s*(?:bis|[-–—]+)\s*(?P<b>\d{1,4}))?")


def find_art_refs(text: str) -> list[dict]:
    return [{"herrschaft": m.group("h"), "art": int(m.group("a")), "art_to": int(m.group("b") or m.group("a")),
             "topic": None} for m in HART.finditer(text.replace("**", ""))]


def _tokens(name: str) -> set[str]:
    stop = {"landvogtei", "vogtei", "vogteien", "grafschaft", "graffschaft", "landgrafschaft", "landgraffschaft", "oder",
            "und", "die", "der", "des", "mit", "überhaupt", "überh", "betreffenden", "herrschaft", "stadt"}
    name = name.lower().replace("fch", "sch").replace("ß", "ss")
    return {w[:5] for w in re.findall(r"[a-zäöü]+", name) if w not in stop and len(w) > 2}


def resolve_herrschaft(name: str | None, sections: dict[str, str]) -> list[str]:
    """Herrschaft name as cited ("Lauis", "Freie Aemter", "Bellenz ꝛc.") -> piece ids of matching sections, best first."""
    if not name:
        return []
    t = _tokens(name.replace("Aemter", "ämter").replace("Freie", "frei"))
    scored = []
    for sec, pid in sections.items():
        st = _tokens(sec.replace("Freiämter", "frei ämter").replace("Freiamt", "frei amt"))
        sc = len(t & st) / max(len(t), 1)
        if sc >= 0.5:
            scored.append((-sc, len(sec), pid))
    return [pid for *_, pid in sorted(scored)]


def herrschaft_in(text: str, sections: dict[str, str]) -> list[str]:
    """Sections named inside a longer text ("Jahrrechnung der die Vogteien Luggaruß und Mainthal regierenden Stände")."""
    t = _tokens(text)
    hits = [(-len(st), pid) for sec, pid in sections.items() if (st := _tokens(sec)) and st <= t]
    return [pid for _, pid in sorted(hits)]


def pick(cands: list[str], art: int | None, ranges: dict[str, tuple[int, int]]) -> str | None:
    """Among matching sections prefer the one whose parsed article numbers cover the cited article."""
    for pid in cands:
        lo, hi = ranges.get(pid, (None, None))
        if art and lo is not None and lo <= art <= hi:
            return pid
    return cands[0] if cands else None


def citing(pieces: dict[str, dict], no: int | None, sig: str | None, cands: list[str], named: bool = False) -> str | None:
    """Which of the Herrschaften with the cited article number is meant: the articles name the Abschied they come from
    ("Absch. 415. f."), so the one that names this Abschied and point is certain; None if none or several do. Where only the number of the
    Abschied agrees, a Herrschaft named in the reference (`named`) is not overruled."""
    for same, sure in ((lambda x: x["no"] == no and x.get("sig") and x["sig"] == sig, True), (lambda x: x["no"] == no, False)):
        hits = [p for p, a in pieces.items() if any(same(x) for x in a.get("absch") or [])] if no is not None else []
        if len(hits) == 1 and (sure or not named or hits[0] in cands):
            return hits[0]
        if hits:
            return next((p for p in cands if p in hits), None)
    return None


def herrschaft_volume(vol: str, have: set[str]) -> str:
    """Bd. 4–6: the Herrschaft part is the second volume (EA_6_2_I -> EA_6_2_II); Bd. 7–8 have it in the same volume."""
    if vol.endswith("_I") and vol + "I" in have:
        return vol + "I"
    return vol


def link_all() -> None:
    """Resolve cross-references between the Abschiede and the Herrschaft parts in all segmented volumes (in place)."""
    out = config.OUT_DIR / "split"
    recs = {f.stem: [json.loads(x) for x in f.open()] for f in sorted(out.glob("*.jsonl"))}
    have = set(recs)
    secs = {v: {r["section"]: r["id"] for r in rs if r["part"] in ("herrschaft", "schirmort")} for v, rs in recs.items()}
    eds = {v: {(r["no"], r.get("sub")): r["id"] for r in rs if r["part"] == "edition" and r["no"] is not None}
           for v, rs in recs.items()}
    ranges = {r["id"]: (min(a["no"] for a in r["articles"]), max(a["no"] for a in r["articles"]))
              for rs in recs.values() for r in rs if r.get("articles")}
    # article number -> {piece: its article}, per volume; an article of several numbers ("137. u. 138.") stands under each
    arts: dict[str, dict[int, dict[str, dict]]] = {v: defaultdict(dict) for v in recs}
    for v, rs in recs.items():
        for r in rs:
            for a in r.get("articles", []):
                for n in range(a["no"], a.get("to", a["no"]) + 1):
                    arts[v][n].setdefault(r["id"], a)
    back: dict[str, dict[int, list]] = {}
    for v, rs in recs.items():
        hv = herrschaft_volume(v, have)
        for r in rs:
            context = herrschaft_in(r.get("kind") or "", secs.get(hv, {}))
            for it in r.get("items", []) + [{"sig": None, "target": x} for x in r.get("xrefs", [])]:
                tg = it.get("target")
                if not tg:
                    continue
                tg["volume"] = hv
                cands = resolve_herrschaft(tg["herrschaft"], secs.get(hv, {}))
                named = bool(cands)
                if cands:
                    context = cands
                elif tg.get("art"):        # "Landvögte Art. 158": a topic in the Herrschaft named before
                    cands = context
                tg["piece"] = pick(cands, tg.get("art"), ranges)
                tg.pop("no_article", None)
                if tg.get("art"):
                    with_no = arts[hv].get(tg["art"], {})
                    if cited := citing(with_no, r["no"], it.get("sig"), [p for p in cands if p in with_no], named):
                        tg["piece"] = cited
                    elif tg["piece"] not in with_no:
                        hit = next((p for p in cands if p in with_no), None)
                        tg["piece"] = hit or (tg["piece"] if named else None)
                        if not hit:
                            tg["no_article"] = True      # the number is missing there: link to the Herrschaft only
                if tg["piece"] and tg.get("art"):
                    for n in range(tg["art"], (tg.get("art_to") or tg["art"]) + 1):
                        back.setdefault(tg["piece"], {}).setdefault(n, []).append({"piece": r["id"], "sig": it["sig"]})
    for v, rs in recs.items():
        ev = v[:-1] if v.endswith("_II") and v[:-1] in have else v
        for r in rs:
            for a in r.get("articles", []):
                for x in a["absch"]:
                    x["piece"] = eds.get(ev, {}).get((x["no"], None))
                a["from"] = [x for n in range(a["no"], a.get("to", a["no"]) + 1) for x in back.get(r["id"], {}).get(n, [])]
        with (out / f"{v}.jsonl").open("w") as fh:
            for r in rs:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def split_tei(vol: dict, pieces: list[Piece], recs: list[dict]) -> etree._ElementTree:
    E = lambda tag, **kw: etree.Element(T + tag, **kw)
    SE = lambda par, tag, **kw: etree.SubElement(par, T + tag, **kw)
    tei = E("TEI", nsmap={None: NS["t"]})
    SE(SE(SE(SE(tei, "teiHeader"), "fileDesc"), "titleStmt"), "title").text = (
        f"Eidgenössische Abschiede Bd. {vol['band']} ({vol['period']}): Stücke, Stückbeschreibung und Text")
    body = SE(SE(tei, "text"), "body")
    for p, r in zip(pieces, recs):
        d = SE(body, "div", type="document" if r["part"] not in ("herrschaft", "schirmort") else r["part"],
               n=f"{r['no']}{r['sub'] or ''}" if r["no"] is not None else "")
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
            if it.get("target") and it["target"].get("herrschaft"):
                tg = it["target"]
                SE(idv, "ref", type="herrschaft", n=str(tg.get("art") or "")).text = tg["herrschaft"]
        for s in r["source"]:
            SE(SE(tx, "div", type="source"), "p", corresp=f"#{s['pb']}").text = s["text"]
        for a in r.get("articles", []):
            ad = SE(tx, "div", type="article", n=str(a["no"]))
            ad.set(XML_ID, f"{r['id']}-art{a['no']}")
            if a["topic"]:
                ad.set("ana", a["topic"] + (f" / {a['sub']}" if a["sub"] else ""))
            SE(ad, "label").text = f"Art. {a['no']}."
            if a["year"]:
                SE(ad, "date", when=str(a["year"]))
            SE(ad, "p", corresp=f"#{a['pb']}").text = a["text"]
        if r["notes"]:
            nd = SE(d, "div", type="notes")
            for n_ in r["notes"]:
                SE(nd, "note").text = n_
    return etree.ElementTree(tei)


def move_tails(recs: list[dict]) -> None:
    """A Herrschaft begins in the middle of a page: the last articles of the one before stand there first ("… 155. 156.
    157." and then "Art. 1."). They go back to the Herrschaft they continue; other leftovers become introduction."""
    prev = None
    for r in recs:
        if r["part"] not in ("herrschaft", "schirmort"):
            continue
        arts = r["articles"]
        k = next((i for i in range(1, len(arts)) if arts[i]["no"] <= arts[i - 1]["no"]), 0)
        if 0 < k <= 12 and k < len(arts) / 2:
            tail, r["articles"] = arts[:k], arts[k:]
            if prev and prev["articles"] and 0 < tail[0]["no"] - prev["articles"][-1]["no"] <= 5:
                for x in reversed(r["intro"]):             # text before the first number continues the last article
                    prev["articles"][-1]["text"] += " " + x["text"]
                r["intro"] = []
                last = prev["articles"][-1]
                for a in tail:                             # "b. Zurzach." printed on this page belongs under its "16. Locales."
                    if not a["topic"]:
                        a["topic"], a["sub"] = last["topic"], last.get("sub")
                    elif a.pop("below", None) and last["topic"]:
                        a["topic"], a["sub"] = last["topic"], " · ".join(x for x in (a["topic"], a["sub"]) if x)
                prev["articles"] += tail
            else:
                r["intro"] += [{"head": a["topic"], "text": f"{a['no']}. {a['text']}", "pb": a["pb"]} for a in tail]
        prev = r
    for r in recs:
        for a in r.get("articles") or []:
            a.pop("below", None)


def link_notes(recs: list[dict]) -> None:
    """Anhang notes of Bd. 7–8 ("Zu Abschied 228, b. (Seite 225. 227.)", "Zu Seite 562. Art. 143."): the Abschied they
    belong to, by number or else by the first printed page named, as {"about": {"piece", "sig", "pages"}}."""
    byno = {r["no"]: r["id"] for r in recs if r["part"] == "edition" and r["no"] is not None and not r.get("sub")}
    bypage = {}
    for r in recs:
        if r["part"] in ("edition", "herrschaft", "schirmort"):
            for p in r["printed"]:
                bypage.setdefault(p, r["id"])
    for r in recs:
        if r["part"] != "anhang" or "-N" not in r["id"] or not r.get("heading"):
            continue
        h = r["heading"][0].replace("**", "").strip()
        r["kind"] = h.rstrip(".")[:120]
        m, mp = NOTE_ABSCH.match(h), NOTE_PAGES.search(h)
        pages = [x for x in re.findall(r"\d{1,4}", mp.group(1))] if mp else []
        piece = byno.get(int(m.group(1))) if m else None
        if piece is None and pages:
            piece = bypage.get(pages[0])
        if m or pages:
            r["about"] = {"piece": piece, "sig": (m.group(2) if m else None), "pages": pages}
    # a note "Zu Seite 1202, Art. 57" / "Zu S. 1632. Art. 110" names a page, not a year: no date of its own; it takes
    # the date of the Abschied it belongs to
    byid = {r["id"]: r for r in recs}
    for r in recs:
        if r["part"] != "anhang" or not NOTE_PAGE_HEAD.match(" ".join(r.get("heading") or [])):
            continue
        if not r.get("about"):
            mp = NOTE_PAGES.search(re.sub(r"^\s*\d+\.\s*", "", " ".join(r["heading"])).replace("Zu S.", "Zu Seite"))
            pages = re.findall(r"\d{1,4}", mp.group(1)) if mp else []
            if pages:
                r["about"] = {"piece": bypage.get(pages[0]), "sig": None, "pages": pages}
        tgt = byid.get((r.get("about") or {}).get("piece") or "")
        if tgt and tgt["part"] != "edition":
            tgt = None                         # a Herrschaft section spans decades: no date rather than its first year
        r["date_text"] = ""
        r["date_from"], r["date_to"], r["year"] = (tgt.get("date_from"), tgt.get("date_to"), tgt.get("year")) if tgt else (None, None, None)


def fill_from_contents(tree, pieces: list[Piece], recs: list[dict]) -> int:
    """Headings that only the printed contents of a Herrschaft have. Returns the number of articles concerned."""
    pages: dict[int, list] = defaultdict(list)
    page = 0
    for el in tree.iterfind(".//t:body//*", NS):
        tag = etree.QName(el).localname
        if tag == "pb":
            page = int(el.get(XML_ID).rsplit("_p", 1)[1])
        elif tag == "ab":
            pages[page].append((el.get("type"), "".join(el.itertext()).split("\n")))
    done = 0
    for p, r in zip(pieces, recs):
        if r.get("articles") and any(a["topic"] for a in r["articles"]):
            first = min(r["pages"] or [0])
            at = int(r["articles"][0]["pb"].rsplit("_p", 1)[1])
            done += titel.fill_titles(r["articles"], titel.contents([b for n in range(first, at + 1) for b in pages[n]]))
    return done


def run_volume(vol: dict) -> dict | None:
    src = config.OUT_DIR / "tei" / f"{vol['volume']}.xml"
    if not src.exists():
        return None
    tree = etree.parse(str(src))
    pieces, report = collect(tree, vol["volume"])
    recs = [record(p, report) for p in pieces]
    report["titles_from_contents"] = fill_from_contents(tree, pieces, recs)
    link_notes(recs)
    move_tails(recs)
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
    report["articles"] = sum(len(r.get("articles", [])) for r in recs)
    report["herrschaften"] = sum(1 for r in recs if r["part"] in ("herrschaft", "schirmort"))
    report["verweise"] = sum(1 for r in recs for i in r["items"] if i["kind"] == "verweis")
    (out / f"{vol['volume']}.report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume")
    a = ap.parse_args()
    want = set(a.volume.split(",")) if a.volume else None
    with config.VOLUMES_TSV.open() as fh:
        vols = [v for v in csv.DictReader(fh, delimiter="\t") if (v["volume"] in want if want else v["volume"] not in FIRST_EDITION)]
    for v in vols:
        rep = run_volume(v)
        if rep:
            print(v["volume"], {k: rep[k] for k in ("pieces", "anchors", "with_date", "with_envoys", "items",
                                                    "herrschaften", "articles", "verweise", "unread_pages")},
                  "rejected", len(rep["rejected_numbers"]), "unparsed", len(rep.get("unparsed_headings", [])),
                  flush=True)
    link_all()


if __name__ == "__main__":
    main()
