"""Stage 5a — parse the printed registers of each volume into entries.

From Bd. 4/1b on, each register has three parts, named in the PDF bookmarks (pb/@subtype in the TEI):
Materien-Register (subjects), Orts-Register (places), Personen-Register (persons); Bd. 6/2 adds a
"Verzeichnis der Gesandten". Older registers (Bd. 1–3) are one combined register (type decided per entry).
References are PRINTED PAGES of the volume (for the _II parts: of both parts, the pagination runs on):
  "39. 90. 92 (2). 357 f. 450 ff. 567—569. (372). 228 u. 692."
  (2) = twice on that page; f./ff. = and following; (372) in parentheses = mentioned indirectly / in a note.

The hanging indents of sub-entries are lost in the OCR, so the structure (main entry, sub-entry, see-references)
comes from the text model (gpt-oss-120b on GPUStack, shared slots with ssrq_print, giving way to priority jobs).
The references are NOT taken from the model: it copies the reference text, which is parsed here (parse_refs)
and kept only where every number occurs in the chunk.

Output: out/index/<vol>.jsonl, one entry per line:
  {"id", "volume", "section", "type", "lemma", "parent", "description", "dates", "see", "refs_raw",
   "refs": [{"page", "to", "count", "f", "indirect", "raw"}], "index_page"}

  python -m ea_print.register [--volume EA_6_2_II] [--chunk 60] [--workers 2]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

from lxml import etree

from . import config, llm_slots

T = "{http://www.tei-c.org/ns/1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"

SECTION_TYPE = [(re.compile(r"Materien|Sach"), "subject"), (re.compile(r"Orts"), "place"),
                (re.compile(r"Gesandten"), "envoy"), (re.compile(r"Personen"), "person")]
TYPES = ("person", "family", "place", "org", "subject", "envoy")


def section_type(section: str | None) -> str:
    for rx, t in SECTION_TYPE:
        if section and rx.search(section):
            return t
    return "mixed"


PROMPT = """You receive consecutive lines from the printed register of a volume of the "Amtliche Sammlung der ältern
Eidgenössischen Abschiede" (Swiss diets 1245–1798, printed 1839–1886). Register part: {section} — {hint}
Lines are OCR of a two-column page. The hanging indents were lost: sub-entries now look like main entries, and an
entry may run over several lines. A heading ending in ":" (e.g. "Abschiede:") is followed by its sub-entries
("Abfassung, captieuse. 575." …) until the next main entry, which sorts alphabetically after it in the register
("Abschiede von Bellenz.", "Abzug, Begriff."). Sub-entries can be nested ("Ausfertigung:" under "Abschiede").
Lines starting with a number or "(" continue the previous entry. A ditto mark (" or „) at the start of a line
repeats the family name (or the main entry) of the line above: write the full lemma ("Keller Jakob, v. Obermühlheim"). A single capital letter ("A.", "N.") is a
letter heading, not an entry. The first line may continue an entry from the previous chunk: then that entry has
"continued": true and its "lemma" is the text before the first number.
Numbers are printed PAGES: "92 (2)" twice on p. 92, "357 f." and following, "567—569" a range, "(372)" indirect.

Return JSON only: {{"entries": [ ... ]}}, one object per entry, in order:
{{"lemma": the headword exactly as printed (old spelling kept; for sub-entries the sub-entry text before its pages),
 "parent": for a sub-entry the chain of its main entries joined by " > " (e.g. "Abschiede > Ausfertigung"), else null,
 "type": "person" | "family" | "place" | "org" | "subject",
 "description": the explanation in the entry (office, "Landvogt zu Baden", "Dorf im Thurgau", "Herr von …"), or null,
 "dates": years given for a person or office, as strings,
 "see": headwords this entry refers to with "s.", "s. auch", "vgl.", "M. s. auch" (without those words),
 "refs": the page references of THIS entry copied exactly as printed (e.g. "39. 90. 92 (2). 357 f. (372)"), "" if none;
   in person registers keep the codes before and between the pages too ("17 G. [1786] 112. 120. M. [1781] 41. L. 554."),
 "continued": false}}
Copy the page references, never invent or reorder them."""

HINT = {"subject": "subjects (Sachen, Materien); type is \"subject\" unless clearly a person or place",
        "place": "places (Orte, Herrschaften, Klöster as places); type is \"place\"; persons listed under a place are sub-entries",
        "person": "persons and families; a family name heading with forenames below: the family is \"family\", the forenames are sub-entries of type \"person\"",
        "envoy": "list of envoys (Gesandte) by Ort; the Ort headings are \"place\" entries with the envoys as \"person\" sub-entries",
        "mixed": "one combined register of persons, places and subjects: decide the type per entry"}


# ---------------------------------------------------------------- references

REF_TOKEN = (r"(?P<open>\()?\s*(?P<page>\d{1,4})(?:\s*[—–-]\s*(?P<to>\d{1,4}))?\s*(?P<close>\))?"
             r"(?:\s*\((?P<count>\d{1,2})\))?\s*(?P<f>ff?\.)?")
# Bd. 7–8 Personenregister: "17 G. [1786] 112. 120. [1787] 122. M. [1781] 41. L. 554." — the number before the first
# role letter is the Ort (number in the volume's list of Orte), G./M./L. the role (legend on the first register page),
# [1786] the year of the following pages.
ORT_NO = re.compile(r"^\s*(\d{1,2})\s+(?=[A-Z]\.\s)")
# "[1786]", also "[1795.]", "[1797/8]", "[1796—1798]": the first year counts, never a page
REF_SCAN = re.compile(r"\[(?P<year>1[0-8]\d\d)[^\]\d]{0,3}(?:\d{1,4})?\.?\]|\b(?P<role>[A-Z])\.(?=\s|$)|" + REF_TOKEN)


def parse_refs(raw: str) -> list[dict]:
    """'39. 92 (2). 357 f. 567—569. (372). 228 u. 692' -> page references (see module docstring)."""
    out = []
    raw = (raw or "").replace("ꝛc.", " ").replace("∥", " ")
    raw = re.sub(r"\(?\^\{?\(?(\d{1,2})\)?\}?\)?", r" (\1)", raw)     # superscript count: "35^{2}", "61(^{2})" -> "35 (2)"
    ort = None
    m0 = ORT_NO.match(raw)
    if m0:
        ort, raw = m0.group(1), raw[m0.end():]
    year = role = None
    for m in REF_SCAN.finditer(raw):
        if m["year"]:
            year = m["year"]
            continue
        if m["role"]:
            role, year = m["role"], None
            continue
        indirect = bool(m["open"] and m["close"])
        if m["open"] and not m["close"] and not m["to"]:
            continue  # "(1408. 1410)": years in parentheses, handled by split_years
        page, to = int(m["page"]), int(m["to"]) if m["to"] else None
        if to is not None and to < page:  # "1464—67": shortened upper bound
            to = int(str(page)[:len(str(page)) - len(m["to"])] + m["to"]) if len(m["to"]) < len(str(page)) else None
        r = {"page": str(page), "to": str(to) if to else None, "count": int(m["count"]) if m["count"] else 1,
             "f": (m["f"] or "").rstrip(".") or None, "indirect": indirect, "raw": m.group(0).strip()}
        if role:
            r["role"] = role
        if year:
            r["year"] = year
        if ort:
            r["ort_no"] = ort
        out.append(r)
    return out


# Bd. 8, Register, "Bemerkungen" 5: the small number after a forename names the Stand or Ort the envoy belonged to.
# Only Bd. 8 prints it; Bd. 7 has the same register without the numbers.
ORT_LEGEND = {"1": "Zürich", "2": "Bern", "3": "Lucern", "4": "Uri", "5": "Schwyz", "6": "Obwalden", "7": "Nidwalden",
              "8": "Zug", "9": "Glarus", "10": "Basel", "11": "Freiburg", "12": "Solothurn", "13": "Schaffhausen",
              "14": "Innerrhoden", "15": "Außerrhoden", "16": "Abt von St. Gallen", "17": "Stadt St. Gallen", "18": "Biel",
              "19": "Mühlhausen", "20": "Wallis"}


YEARS_IN_PARENS = re.compile(r"\((1[0-8]\d\d)(?:[.,]\s*1[0-8]\d\d)*\)")


# Register zu Bd. 1 (1864, for the first edition of 1839): Roman numerals are pages of the Beilagen ("XXV. LIV.");
# kept as page "R:XXV" (resolved through ea_print.edition1839), only for the volumes in ROMAN_VOLUMES
ROMAN_VOLUMES = {"EA_1_REG"}
ROMAN_REFS = False
ROMAN_TOKEN = re.compile(r"(?<![\w.])(?P<r>[IVXL]{1,7})(?:\s*\(?\^?\{?\(?(?P<count>\d)\)?\}?\)?)?\.(?=\s|$|;|,)")


def roman_value(r: str) -> int | None:
    vals, total = {"I": 1, "V": 5, "X": 10, "L": 50}, 0
    for a, b in zip(r, r[1:] + " "):
        v = vals[a]
        total += -v if b != " " and vals.get(b, 0) > v else v
    return total if 1 <= total <= 80 else None


def roman_refs(raw: str) -> tuple[str, list[dict]]:
    """'13. V. XXV(^{2}). 40' -> ('13.    40', [{"page": "R:V"}, {"page": "R:XXV", "count": 2}])"""
    out = []
    for m in ROMAN_TOKEN.finditer(raw or ""):
        if roman_value(m["r"]):
            out.append({"page": "R:" + m["r"], "to": None, "count": int(m["count"] or 1), "f": None,
                        "indirect": False, "raw": m.group(0).strip()})
    return ROMAN_TOKEN.sub(" ", raw or ""), out


def split_years(raw: str) -> tuple[str, list[str]]:
    """'(1373). 438.' -> refs '438.', years ['1373']: EA_1 gives the year of a treaty before its page."""
    years = [y for m in YEARS_IN_PARENS.finditer(raw or "") for y in re.findall(r"1[0-8]\d\d", m.group(0))]
    return YEARS_IN_PARENS.sub(" ", raw or ""), years


# ---------------------------------------------------------------- register lines from the TEI

def register_runs(tree) -> list[dict]:
    """Contiguous stretches of read register pages, per register part: {"section", "lines": [(pb id, line)]}.
    An unread page ends a run (the model must not join entries across it)."""
    runs, cur, page, section = [], None, None, None
    body = tree.find(f".//{T}body/{T}div")
    for el in body:
        tag = etree.QName(el).localname
        if tag == "pb":
            if el.get("type") != "register":
                page = None
                cur = None
                continue
            page = el.get(XML_ID)
            sec = el.get("subtype") or ""
            pending = "pending" in (el.get("ana") or "")
            if pending or sec != section or cur is None:
                cur = None
            section = sec
            if not pending:
                if cur is None:
                    cur = {"section": sec, "lines": []}
                    runs.append(cur)
        elif tag == "ab" and page and cur is not None:
            for ln in "".join(el.itertext()).splitlines():
                ln = ln.strip()
                if ln and not re.fullmatch(r"[—–-]?\s*\d{1,4}\s*[—–-]?", ln) and not ln.startswith("Register zu Band"):
                    cur["lines"].append((page, ln))
    return [r for r in runs if r["lines"]]


# ---------------------------------------------------------------- model

_lock = threading.Lock()
CACHE = None


def _cache():
    con = sqlite3.connect(config.DATA_DIR / "register_cache.db", check_same_thread=False, timeout=120)
    con.execute("CREATE TABLE IF NOT EXISTS chunks (key TEXT PRIMARY KEY, entries TEXT)")
    return con


def parse_chunk(section: str, lines: list[tuple[str, str]], depth: int = 0) -> list[dict]:
    """One model call per chunk (cached by content); a truncated or broken answer splits the chunk in two."""
    global CACHE
    import httpx
    typ = section_type(section)
    prompt = PROMPT.format(section=section or "Register", hint=HINT[typ])
    if ROMAN_REFS:
        prompt += ('\nIn this register Roman numerals ("V. XXV. LIV.") are pages of the Beilagen: copy them into "refs" '
                   'like the Arabic pages. "G." before pages marks the person as envoy (Gesandter): keep it in "refs".')
    payload = "\n".join(ln for _, ln in lines)
    key = hashlib.sha1((config.TEXT_MODEL + prompt + payload).encode()).hexdigest()
    with _lock:
        CACHE = CACHE or _cache()
        row = CACHE.execute("SELECT entries FROM chunks WHERE key=?", (key,)).fetchone()
    if row:
        entries = json.loads(row[0])
    else:
        try:
            entries = _call(prompt, payload)
        except (ValueError, KeyError, httpx.HTTPError) as ex:
            if len(lines) <= 8 or depth >= 4:
                print(f"  chunk of {len(lines)} lines failed ({type(ex).__name__}); skipped: {lines[0][1][:40]}", flush=True)
                return []
            mid = len(lines) // 2
            return parse_chunk(section, lines[:mid], depth + 1) + parse_chunk(section, lines[mid:], depth + 1)
        entries = [x for x in entries if isinstance(x, dict)]
        with _lock:
            CACHE.execute("INSERT OR REPLACE INTO chunks VALUES (?,?)", (key, json.dumps(entries, ensure_ascii=False)))
            CACHE.commit()
    return finish(entries, section, lines)


def _call(prompt: str, payload: str) -> list[dict]:
    import httpx
    with llm_slots.slot():
        r = httpx.post(f"{config.GPUSTACK_BASE_URL}/chat/completions", timeout=config.HTTP_TIMEOUT,
                       headers={"Authorization": f"Bearer {config.GPUSTACK_API_KEY}"},
                       json={"model": config.TEXT_MODEL, "temperature": 0, "max_tokens": 16000,
                             "response_format": {"type": "json_object"},
                             "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": payload}]})
    r.raise_for_status()
    ch = r.json()["choices"][0]
    if ch.get("finish_reason") == "length":
        raise ValueError("answer truncated")
    return json.loads(ch["message"]["content"]).get("entries", [])


NUM = re.compile(r"\d{1,4}")


def finish(entries: list[dict], section: str, lines: list[tuple[str, str]]) -> list[dict]:
    """Deterministic part: parse the copied references, drop numbers the chunk does not contain, set the type
    from the register part, attach the source page."""
    present = set(NUM.findall("\n".join(ln for _, ln in lines)))
    typ = section_type(section)
    out = []
    for x in entries:
        raw, years = split_years(str(x.get("refs") or ""))
        rom = []
        if ROMAN_REFS:
            raw, rom = roman_refs(raw)
            text = "\n".join(ln for _, ln in lines)
            rom = [r for r in rom if re.search(rf"(?<![\w.]){r['page'][2:]}\b", text)]
        refs = [r for r in parse_refs(raw) if r["page"] in present] + rom
        t = x.get("type") if x.get("type") in TYPES else "subject"
        if typ in ("subject", "place") and t not in ("person", "family", "org"):
            t = typ
        if typ == "envoy":
            t = "envoy" if x.get("parent") else "place"
        dates = [str(d) for d in (x.get("dates") or []) if d] if isinstance(x.get("dates"), list) else \
            ([str(x["dates"])] if x.get("dates") else [])
        see = x.get("see") or []
        lem = str(x.get("lemma") or "").strip().rstrip(":").strip()
        out.append({"section": section, "type": t, "lemma": lem, "parent": x.get("parent") or None,
                    "description": x.get("description") or None, "dates": dates + years,
                    "see": see if isinstance(see, list) else [see], "refs_raw": str(x.get("refs") or ""),
                    "refs": refs, "continued": bool(x.get("continued")),
                    "index_page": next((p for p, ln in lines if lem[:12] and lem[:12] in ln), lines[0][0])})
    return out


def merge_continued(entries: list[dict]) -> list[dict]:
    out = []
    for x in entries:
        if x.get("continued") and out:
            out[-1]["refs"] += x["refs"]
            out[-1]["refs_raw"] += " " + x["refs_raw"]
            out[-1]["see"] += x["see"]
        else:
            out.append(x)
        x.pop("continued", None)
    return out


def chunks_of(run: dict, size: int) -> list[list[tuple[str, str]]]:
    """Cut at a line that starts a new entry (not a number, not "(") so an entry is rarely split."""
    lines, out, i = run["lines"], [], 0
    while i < len(lines):
        j = min(i + size, len(lines))
        k = j
        while j < len(lines) and k > i + size // 2 and re.match(r"[\d(]", lines[k][1]):
            k -= 1
        j = k if j < len(lines) else j
        out.append(lines[i:j])
        i = j
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", help="comma-separated volume ids")
    ap.add_argument("--chunk", type=int, default=60)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--dry", action="store_true", help="only count lines and chunks, no model calls")
    a = ap.parse_args()
    want = set(a.volume.split(",")) if a.volume else None
    dst = config.OUT_DIR / "index"
    dst.mkdir(parents=True, exist_ok=True)
    for path in sorted((config.OUT_DIR / "tei").glob("*.xml")):
        vol = path.stem
        if want and vol not in want:
            continue
        global ROMAN_REFS
        ROMAN_REFS = vol in ROMAN_VOLUMES
        runs = register_runs(etree.parse(str(path)))
        jobs = [(r["section"], c) for r in runs for c in chunks_of(r, a.chunk)]
        if not jobs:
            continue
        if a.dry:
            print(f"{vol}: {sum(len(r['lines']) for r in runs)} register lines in {len(runs)} runs -> {len(jobs)} chunks")
            continue
        with ThreadPoolExecutor(a.workers) as ex:
            parts = list(ex.map(lambda j: parse_chunk(*j), jobs))
        entries = merge_continued([x for p in parts for x in p])
        with (dst / f"{vol}.jsonl").open("w") as fh:
            for i, x in enumerate(entries):
                fh.write(json.dumps({"id": f"{vol}_ix{i + 1:05d}", "volume": vol, **x}, ensure_ascii=False) + "\n")
        types: dict[str, int] = {}
        for x in entries:
            types[x["type"]] = types.get(x["type"], 0) + 1
        nref = sum(len(x["refs"]) for x in entries)
        print(f"{vol}: {len(jobs)} chunks -> {len(entries)} entries, {nref} page refs {types}", flush=True)


if __name__ == "__main__":
    main()
