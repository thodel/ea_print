"""References between the Abschiede and the journals on e-periodica (https://www.e-periodica.ch), both ways.

e-periodica -> EA   articles that cite the Abschiede («Eidg. Absch. III, 2, S. 866f.», «E. A. IV 1b, 123 c»)
EA -> e-periodica   journals the apparatus of the Abschiede cites («Abgedruckt im Geschichtsfreund XV. 110.»)

The texts come from the e-periodica MCP (70 484 articles of 36 journals, read by a vision model). They are in copyright:
`fetch` reads each article once and keeps the places that look like a citation (some 300 characters each, in data/,
never published); the site shows author, title, journal, page and the citation itself.

  EPERIODICA_MCP=http://172.17.0.1:8008/mcp python -m ea_print.eperiodica fetch DIR   on tei (standard library only)
        -> DIR/articles.jsonl  every article: pid, journal, year, volume, title, authors, pages, url
           DIR/cites.jsonl     the articles that name the Abschiede, with the places
  python -m ea_print.eperiodica          -> out/verweise/eperiodica.jsonl, eperiodica_apparat.jsonl

Reading and finding: ea_print.ssrq_zitate (the same reader as for the SSRQ volumes); here only what is peculiar to the
journals: French forms, superscripts, rows of pages, dates beside the citation, the first edition of Bd. I.
"""
from __future__ import annotations

import concurrent.futures as cf
import csv
import json
import os
import re
import sys
import threading
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

# ---------------------------------------------------------------- fetch: MCP

MCP_URL = os.environ.get("EPERIODICA_MCP", "http://172.17.0.1:8008/mcp")
CAP = 500                     # the search returns at most 500 articles: a query with more is split by a further word
SPLIT = ("bern iii zürich iv luzern et basel 1 schwyz ii ebenda s freiburg vii uri 1531 solothurn 2 glarus papst aargau krieg "
         "thurgau v 1712 rat vi st tagsatzung").split()
QUERIES = ["abschiede OR abſchiede", "abschieden OR abſchieden OR abscheide OR abschyde", "absch OR abſch", '"e a"', "ea",
           '"recès fédéraux" OR "recès de la diète" OR "recès" AND "diète"', '"eidg abschied" OR "eidgenössische abschied"',
           '"amtliche sammlung" AND (eidgenössischen OR eidg OR ältern OR älteren)']
PLACE = re.compile(r"(?:Ab[sſ]ch(?:ied\w*|eid\w*|yd\w*)?|\bE\.?\s?A\.?|\bEAA?|Rec[èe]s\b[^\n]{0,40}|Samml\w*\.?)\s*[.,:;)«»\"“”]*"
                   r"[^\n]{0,45}?(?:\d|\b[IVX]{1,4}\b)", re.S)
PAGE_NO = re.compile(r"(?m)^[^\S\n]*(?:[—–\-\[(]\s*)?(\d{1,4})(?:\s*[—–\-\])])?[^\S\n]*$|^(\d{1,4})\s+\S[^\n]{3,80}$|^\S[^\n]{3,80}\s(\d{1,4})$")
FIELDS = ("pid", "journal", "year", "volume", "issue", "title", "kind", "authors", "doi", "n_pages", "page_first", "page_last", "url")


class MCP:
    """Streamable-HTTP client with nothing but the standard library."""

    def __init__(self, url: str = MCP_URL):
        self.url, self.n = url, 0
        self.start()

    def post(self, body: dict):
        head = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.sid:
            head["Mcp-Session-Id"] = self.sid
        with urllib.request.urlopen(urllib.request.Request(self.url, json.dumps(body).encode(), head), timeout=180) as r:
            self.sid = r.headers.get("Mcp-Session-Id") or self.sid
            t = r.read().decode()
        if t.startswith("{"):
            return json.loads(t)
        data = [x[5:].strip() for x in t.splitlines() if x.startswith("data:")]
        return json.loads(data[-1]) if data else None

    def start(self):
        self.sid = None
        self.post({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "ea-print-research", "version": "0.1"}}})
        self.post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def call(self, tool: str, **args):
        for i in range(6):
            self.n += 1
            try:
                r = self.post({"jsonrpc": "2.0", "id": self.n, "method": "tools/call", "params": {"name": tool, "arguments": args}})
            except OSError:
                if i == 5:
                    raise
                time.sleep(5 * (i + 1))
                try:
                    self.start()
                except OSError:
                    pass
                continue
            if "error" in r:
                raise RuntimeError(r["error"])
            got = r["result"].get("structuredContent")
            if got is None:
                return json.loads(r["result"]["content"][0]["text"])
            return got.get("result", got)


_local = threading.local()


def mcp() -> MCP:
    if not hasattr(_local, "m"):
        _local.m = MCP()
    return _local.m


def enumerate_hits(query: str, words: list[str], found: set[str]) -> None:
    hits = mcp().call("search_articles", query=query, limit=CAP)
    if hits and "error" in hits[0]:
        raise RuntimeError((query, hits[0]))
    if len(hits) >= CAP and words:
        enumerate_hits(f"({query}) AND {words[0]}", words[1:], found)
        enumerate_hits(f"({query}) NOT {words[0]}", words[1:], found)
        return
    if len(hits) >= CAP:
        print("cut off:", query)
    found.update(h["pid"] for h in hits)


def places_of(pid: str) -> dict:
    """One article: its data, the places that look like a citation, the printed page numbers found in the text."""
    a = mcp().call("get_article", pid=pid, with_text=True, with_mentions=False)
    t = a.pop("text") or ""
    cites, last = [], -1
    for m in PLACE.finditer(t):
        if m.start() >= last:
            cites.append([m.start(), t[max(0, m.start() - 70):m.start()], t[m.start():m.start() + 260]])
            last = m.start() + 3
    lo, hi, marks = a.get("page_first"), a.get("page_last"), []
    if lo and hi:
        for m in PAGE_NO.finditer(t):
            n = int(m[1] or m[2] or m[3])
            if lo <= n <= hi:
                marks.append([m.start(), n, 1 if m[1] else 0])
    return {**{k: a.get(k) for k in FIELDS}, "len": len(t), "marks": marks, "cites": cites}


def fetch(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "articles.jsonl").open("w") as fh:
        for year in range(1843, time.localtime().tm_year + 1):          # by year: a large offset is slow
            offset = 0
            while True:
                rows = mcp().call("list_articles", year_from=year, year_to=year, limit=CAP, offset=offset)
                fh.writelines(json.dumps(a, ensure_ascii=False) + "\n" for a in rows)
                offset += len(rows)
                if len(rows) < CAP:
                    break
    found: set[str] = set()
    for q in QUERIES:
        enumerate_hits(q, SPLIT, found)
        print(len(found), q[:60], flush=True)
    with (folder / "cites.jsonl").open("w") as fh, cf.ThreadPoolExecutor(3) as pool:
        for r in pool.map(places_of, sorted(found)):
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- e-periodica -> EA

SMALL = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉", "01234567890123456789")
NOTE = re.compile(r"\n\s*(?:[¹²³⁴⁵⁶⁷⁸⁹⁰]+|\$|\d{1,3}\s*\)|\(\d{1,3}\)|\d{1,3}\s+(?=[A-ZÄÖÜ«\"„])|\*\))")     # the next footnote
HEADS = re.compile(r"^(?P<h>Abschiede?n?|Abscheide?n?|Absch|E\.\s?A|EA|E\s?A)(?![\w])[.,:;»«\"”“)\s]*"
                   r"(?:(?:aus dem Zeitraum\w*|Amtliche Sammlung|Serie|Abteilung)[^IV\d]{0,30})?"
                   r"(?:(?:tomes?|tom|t|vol|Bde?|Bände|Band)(?![\w])\.?\s*)?(?=(?:VIII|VII|VI|V|IV|III|II|I|[1-8])(?![\dA-Zf-z]))")
BAND = r"(?P<b>VIII|VII|VI|V|IV|III|II|I|[1-8])"
ABT = re.compile(rf"^(?P<h>\w+\.?) {BAND}(?:\s*[.,/]+\s*|\s+|(?=\())\(?\s*(?:Abt\w*\.?\s*|Teil\s*|Partie\s*|part\.?\s*)?(?P<a>[12]|II|I)(?![\dA-Za-z])"
                 r"\s*[.,]?\s*(?:Abt\w*\.?\s*|Teil\s*|Th\.\s*|Bd\.\s*)?(?:(?P<s>[a-eA-E])(?![\w]|\s*(?:und|u\.|et)\s))?\s*\)?"
                 r"(?:\s*[.,/]\s*(?P<p>[12]|II|I)(?=\s*[.,]\s*(?:S\.|p\.|\d|Art|Nr)))?")
ROW = re.compile(r"(?<=S\. )(\d{1,4}\s?(?:[a-z]{1,2}(?!\w))?(?:\s*[–—-]\s*\d{1,4})?(?:\s?ff?\.?)?)((?:\s*(?:,|\.(?=\s*\d)|u\.|und|et)\s*\d{1,4}\s?(?:[a-z]{1,2}(?!\w))?"
                 r"(?:\s*[–—-]\s*\d{1,4})?(?:\s?ff?\.?)?(?![\d)]|\s*(?:\.\s*)?(?:Jan|Feb|M[äa]r|Apr|Ma[iy]|Jun|Jul|Aug|Sep|O[kc]t|Nov|De[zc])))+)")


def row(m: re.Match) -> str:
    """«474, 476. 484. 1694. Joh.» -> «474; S. 476; S. 484»: the pages of a row go up, the years and running numbers of a
    list do not belong to it."""
    out, last = m[1], int(re.match(r"\d+", m[1])[0])
    for x in re.finditer(r"\s*(,|\.|u\.|und|et)\s*((\d{1,4}).*?)(?=\s*(?:,|\.(?=\s*\d)|u\.|und|et)\s*\d|$)", m[2]):
        n = int(x[3])
        if n <= last or x[1] == "." and (n - last > 400 or 1290 < n < 1800):
            return out + " | "                                # the reader stops here
        out, last = f"{out}; S. {x[2]}", n
    return out


def normal(t: str) -> str:
    """The words of a citation in the form the reader knows: «Abschiede. VI. 2, 474» -> «EA VI/2, S. 474»."""
    t = t.replace("ſ", "s").replace("*", "").replace("\u00ad", "").replace("\u0410", "A")       # soft hyphen; a Cyrillic A
    t = re.split(r"\n\s*\n", t)[0]                         # the end of the page
    t = NOTE.split(t)[0]
    t = re.sub(r"(?<=[IV1-8])\s?([¹²₁₂])\s?(?=[\s,.:a-e])", lambda m: "/" + m[1].translate(SMALL) + " ", t)
    t = re.sub(r"(?<=[IV3-7])\s?ª", "/1 a", t)
    t = re.sub(r"[¹²³⁴⁵⁶⁷⁸⁹⁰]+\)?", "", t)
    t = re.sub(r"-\s*\n\s*(?=[a-zäöü])", "", t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"^Rec[èe]s\b[^\dIVX]{0,40}", "Absch. ", t)
    t = re.sub(r"^Samml\w*\.?\s*(?:d\w{0,2}\.?\s*)?(?:[äa]lte\w*\.?\s*)?(?:Eidg\w*\.?\s*)?Abs?ch\w*", "Absch", t, flags=re.I)
    m = HEADS.match(t)
    if not m:
        return t
    t = ("EA " if len(m["h"]) < 5 and "b" not in m["h"] else "Eidg. Absch. Bd. ") + t[m.end():]
    n = re.match(r"(?:EA|Eidg\. Absch\. Bd\.) ", t).end()
    head, rest = t[:n], "x " + re.sub(r"^([IV]+)(?:\s*[.,]\s*|\s+)l\s?([a-e])\b", r"\1 1 \2", t[n:])
    if re.match(r"x (?:IV|4)\b\W*1\W*Abt\W*2\b", rest):           # «Absch. 4, 1. Abt. 2, S. 412»: which of the five parts?
        return head + "IV 1"
    if (a := ABT.match(rest)) and a["b"] in ("III", "IV", "V", "VI", "VII", "3", "4", "5", "6", "7"):
        tail = re.sub(r"^\s*[.,:;)]*\s*(?:Bd\.\s*)?(?=\d)", "S. ", rest[a.end():])
        rest = f"x {a['b']}/{ {'I': '1', 'II': '2'}.get(a['a'], a['a'])}{(a['s'] or '').lower() if a['b'] in ('IV', '4') else ''}, {tail.lstrip(' .,:;')}"
    elif (a := re.match(rf"x {BAND}\s*[.,:]*\s*(?=\d)", rest)) and a["b"] in ("I", "II", "VIII", "1", "2", "8"):
        if not re.match(r"(?:1|2)(?:\s*[.,]\s*|\s+)(?:S\.|p\.|Nr|N[o°]|\d)", rest[a.end():]):        # «Absch. I 2, S. 12»: the edition
            rest = f"x {a['b']}, S. {rest[a.end():]}"
    rest = re.sub(r"\b(?:pp?|pag|page|Seiten?|S)\s?\.?\s?(?=\d)", "S. ", rest)
    rest = re.sub(r"\b(?:litt?(?:era)?|lit|lettre)\.?\s", "", rest)
    rest = re.sub(r"(?<=S\. )(\d{1,4})\s?,\s?([a-z]{1,2})(?=[\s.,;)]|$)(?!\.\s?\w\.)", r"\1 \2", rest)           # «S. 1230, l.»
    rest = re.sub(r"(?<=\d)\s?ss?\b\.?(?=\s*(?:[;,.)]|$))", " ff.", rest) if re.search(r"\d ?ss\b", rest) else rest
    rest = re.sub(r"(?<=\d) u\.? (?=\d)", " und ", rest)          # «87 u. 221» is no letter u
    return head + ROW.sub(row, rest[2:])


MONTHS = ("jan|jän|jen", "feb|hornung|fév", "mär|mar|mertz", "apr|avr", "mai|may|mei", "jun|juin|brach", "jul|juil|heum", "aug|août|aou",
          "sep|herbst", "okt|oct|wein", "nov|winter", "dez|dec|déc|christ")
DATE = re.compile(r"(\d{1,2})\s?\.?\s?/?\s?(?:\d{1,2}\.?\s+)?(" + "|".join(MONTHS) + r"|[IVX]{1,4}(?=\.\s?\d{4}))\w*\.?,?\s+(1[2-7]\d\d)(?!\d)"
                  r"|(1[2-7]\d\d),?\s+(\d{1,2})\s?\.?\s+(" + "|".join(MONTHS) + r")\w*", re.I)
ROMAN = {r: i + 1 for i, r in enumerate("I II III IV V VI VII VIII IX X XI XII".split())}


def dates(t: str) -> list[str]:
    out = []
    for m in DATE.finditer(t):
        d, mon, y = (m[1], m[2], m[3]) if m[3] else (m[5], m[6], m[4])
        n = ROMAN.get(mon) or next((i + 1 for i, rx in enumerate(MONTHS) if re.match(rx, mon.lower())), None)
        if n and 0 < int(d) < 32:
            out.append(f"{y}-{n:02d}-{int(d):02d}")
    return out


# the year each volume came out: an article cannot cite it earlier
PRINTED = {"EA_1": 1874, "EA_2": 1863, "EA_3_1": 1858, "EA_3_2": 1869, "EA_4_1a": 1873, "EA_4_1b": 1876, "EA_4_1c": 1878, "EA_4_1d": 1882,
           "EA_4_1e": 1886, "EA_4_2": 1861, "EA_5_1": 1872, "EA_5_2": 1875, "EA_6_1": 1867, "EA_6_2": 1882, "EA_7_1": 1860, "EA_7_2": 1867, "EA_8": 1856}


def out_by(volume: str, year: int) -> bool:
    return year >= PRINTED.get(re.sub(r"_I{1,2}$", "", volume), 0) - 1


LONG = 60        # printed pages: of the Toggenburg files in 6/2 (S. 2392–2624) the page says more than the piece


class Locator:
    """The shared Finder, and what the words around a citation add: a date chooses among the pieces of a page, an
    article older than Bd. I of 1874 cites the edition of 1839."""

    def __init__(self, pieces: list[dict], printed: dict, first_edition: dict[str, list[str]]):
        from .ssrq_zitate import Finder
        self.f, self.first = Finder(pieces, printed), first_edition
        self.span = {r["id"]: (r["date_from"], r["date_to"] or r["date_from"]) for r in pieces if r.get("date_from") and "-" in str(r["date_from"])}

    def by_date(self, pids: list[str], when: list[str]) -> str | None:
        hits = {p for p in pids for d in when if p in self.span and self.span[p][0] <= d <= self.span[p][1]}
        return hits.pop() if len(hits) == 1 else None

    def find(self, c: dict, year: int, near: str) -> dict:
        vols = [v for v in c["vols"] if out_by(v, year)]
        none = {"volume": None, "piece": None, "pieces": [], "anchor": None, "page_index": None}
        if not vols and c["vols"] == ["EA_1"]:
            ids = self.first.get(str(c.get("page") or ""), [])
            pid = ids[0] if len(ids) == 1 else self.by_date(ids, dates(near))
            if pid:
                return {**none, "volume": "EA_1", "piece": pid, "level": "stueck", "why": "erste Auflage von 1839, Seite"}
            return {**none, "volume": "EA_1", "pieces": ids, "level": "band", "why": "erste Auflage von 1839"}
        if not vols:
            return {**none, "level": "unklar", "why": "Band war noch nicht erschienen"}
        got = self.f.find({**c, "vols": vols})
        if c.get("said_page") and got["why"] == "Nummer und Buchstabe" and not c.get("nr"):       # «S. 224 b» is not Nr. 224 b
            got = self.f.find({**c, "vols": vols, "let": None})
        when = dates(near)
        if got["level"] != "stueck" and when:
            page = c.get("page")
            ids = got["pieces"] or [p for v in vols for p in self.f.on.get((v, page), [])] if page else []
            if (pid := self.by_date(ids, when)):
                v = pid.split("-")[0]
                return {**got, "volume": v, "piece": pid, "anchor": self.f.anchor(pid, c.get("let")), "level": "stueck", "why": "Seite und Datum",
                        "page_index": self.f.idx.get((v, page))}
        if got["why"] == "einziges Stück der Seite" and len(self.f.span[got["piece"]]) > LONG:
            return {**got, "piece": None, "pieces": [got["piece"]], "level": "seite", "why": "sehr langes Stück"}
        return got


def page_of(a: dict, at: int) -> int | None:
    """The printed page of the article a character of its text stands on: from the page numbers in the text (at the head
    or the foot of the page), if they agree with the share of the text."""
    lo, hi, n = a.get("page_first"), a.get("page_last"), a.get("n_pages")
    if not lo or not hi or hi < lo or not a.get("len"):
        return None
    if hi == lo:
        return lo
    chain: list[tuple[int, int]] = []
    share = a["len"] / (hi - lo + 1)
    for pos, no, _ in sorted(a["marks"]):
        if abs(pos / share - (no - lo)) <= 1.6 + (hi - lo) * .06 and (not chain or no == chain[-1][1] + 1 or chain[-1][1] < no <= chain[-1][1] + 3):
            chain.append((pos, no))
    if len(chain) < 2:
        return None
    # at the head: the number comes before the text of its page
    head = sum(p - (no - lo) * share for p, no in chain) / len(chain) < share / 2
    before = [no for p, no in chain if p <= at]
    after = [no for p, no in chain if p > at]
    if head:
        got = before[-1] if before else lo
        ok = not after or after[0] - got == 1
    else:
        got = after[0] if after else (before[-1] + 1 if before else hi)
        ok = not before or got - before[-1] == 1
    return got if ok and lo <= got <= hi else None


def to_ea(cites: list[dict], loc: Locator) -> list[dict]:
    from .ssrq_zitate import citations
    out = []
    for a in cites:
        rows, sure = [], False
        for at, before, after in a["cites"]:
            t = normal(after)
            if not re.match(r"EA|Eidg\. Absch", t):
                continue
            for c in (c for c in citations(t) if c["at"] < 2):
                c.pop("at")
                said = c.pop("year", None)
                got = loc.find({**c, "said_page": bool(re.search(r"\b(?:S|p|pp|pag|Seite)\b\.?\s*\d", after)), **({"year": said} if said else {})}, a["year"], before[-45:] + " " + t[:len(c["raw"]) + 60])
                roman = bool(re.match(r"[IV]", c["label"]))
                sure |= "bsch" in after[:8] or roman and "/" in c["label"]
                shown = re.sub(r"\s+", " ", after.replace("ſ", "s").replace("*", "").split("\n\n")[0])
                rows.append({"pid": a["pid"], "at": at, "page_article": page_of(a, at), "raw": c["raw"].replace("Eidg. Absch. Bd. ", "Absch. "),
                             "words": shown[:90], "when": dates(before[-45:] + " " + t[:len(c["raw"]) + 60]),
                             **{k: c.get(k) for k in ("label", "page", "nr", "let", "art", "beil")}, **got})
        if sure:                                     # «EA 1, 32» alone may be the Einsiedler Anzeiger
            seen = set()
            for r in rows:
                k = (r["at"], r["page"], r["nr"], r["let"], r["art"], r["beil"])
                if k not in seen:
                    seen.add(k)
                    out.append(r)
    return out


# ---------------------------------------------------------------- EA -> e-periodica

JOURNAL = [("gfr-001", r"Ge[sſ]chicht[sſ]freund\w*|Ge[sſ]chicht[sſ]fr\."),
           ("szg-001", r"Archiv\w*\s+(?:f\w*\.?|für|der|des)\s+(?:die\s+)?[sſ]chw\w*\.?\s+(?:ge[sſ]chicht\w*\s+Ge[sſ]ell[sſ]chaft|Ge[sſ]chicht\w*|Ge[sſ]ch\.|G\.)"),
           ("szg-003", r"Anzeiger\w*\s+(?:f\w*\.?|für)\s+[sſ]chw\w*\.?\s+Ge[sſ]ch\w*"),
           ("arg-001", r"Argovia")]
WHERE = re.compile(r"[\s,.“”\"»)]*(?:(?:Bd\.?|Band|Jahrg\w*\.?|Jahrgang)\s*)?(?:(?P<y>18\d\d)(?:\s*(?:und|u\.|/)\s*(?:18)?\d\d(?!\d))?|(?P<r>[XVI]{1,6})(?![a-z])|(?P<v>\d{1,2})(?!\d))"
                   r"[\s.,:]*(?:(?:S\.|Seite|pag\.|p\.)\s*)?(?P<p>\d{1,3})(?!\d)")


def roman(s: str) -> int:
    n, val = 0, {"I": 1, "V": 5, "X": 10}
    for i, c in enumerate(s):
        n += -val[c] if i + 1 < len(s) and val[s[i + 1]] > val[c] else val[c]
    return n


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            if k not in ("id", "pid", "pb"):
                yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def from_ea(pieces: list[dict], articles: list[dict]) -> list[dict]:
    """The journals named in the apparatus with volume and page -> the article that holds the page."""
    shelf = defaultdict(list)
    for a in articles:
        if a["journal"] in dict(JOURNAL) and a.get("page_first") and a.get("page_last"):
            shelf[a["journal"]].append(a)
    out = []
    for r in pieces:
        seen = set()
        fields = [(k, None, s) for k in ("archives", "notes", "items", "source", "intro") for s in strings(r.get(k))] + \
                 [("articles", a["no"], s) for a in r.get("articles") or [] for s in strings(a)]
        for field, art, s in fields:
            for journal, rx in JOURNAL:
                for m in re.finditer(rf"(?:{rx})", s):
                    if not (w := WHERE.match(s, m.end())):
                        continue
                    page, year = int(w["p"]), int(w["y"]) if w["y"] else None
                    vol = None if year else roman(w["r"]) if w["r"] else int(w["v"])
                    raw = re.sub(r"\s+", " ", s[m.start():w.end()]).replace("ſ", "s")
                    if (raw, art) in seen:
                        continue
                    seen.add((raw, art))
                    if year and journal == "arg-001":                  # «Argovia, Jahrgang 1862 und 63»: Bd. 3 of 1862/63
                        near = [a for a in shelf[journal] if a["year"] in (year, year - 1)]
                        vols = {a["volume"] for a in near if a["year"] == year} or {a["volume"] for a in near}
                    elif year:
                        vols = None
                    hits = [a for a in shelf[journal] if (a["volume"] in vols if year and journal == "arg-001" else a["year"] <= year <= a["year"] + 5 if year
                            else a["volume"] == vol) and a["page_first"] <= page <= a["page_last"]]
                    near = s[max(0, m.start() - 90):w.end() + 40].lower().replace("ſ", "s")
                    named = lambda a: any(len(n) > 2 and n.split()[-1].lower() in near for n in re.split(r";", (a["authors"] or "").replace(",", ";"))[:1])
                    hits.sort(key=lambda a: (not named(a), a["page_last"] - a["page_first"], a["pid"]))
                    if len(hits) > 1 and named(hits[0]) and not named(hits[1]):      # two paginations in one volume: the author decides
                        hits = hits[:1]
                    out.append({"piece": r["id"], "volume": r["volume"], "art": art, "field": field, "journal": journal, "raw": raw, "page": page,
                                "pid": hits[0]["pid"] if hits else None, "others": [a["pid"] for a in hits[1:]]})
    return out


# ---------------------------------------------------------------- main

def load_pieces() -> tuple[list[dict], dict, dict]:
    from . import config, edition1839
    from .superindex import jsonl
    pieces = [r for p in sorted((config.OUT_DIR / "split").glob("*.jsonl")) for r in jsonl(p)]
    printed = {}
    for p in sorted(config.STRUCTURE_DIR.glob("*.json")):
        printed[p.stem] = {x["pdf"]: int(x["printed"]) for x in json.loads(p.read_text())["page_map"]
                           if str(x.get("printed") or "").isdigit() and x["kind"] not in ("front", "cover", "register", "corrigenda")}
    return pieces, printed, edition1839.load()["pages"]


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "fetch":
        return fetch(Path(sys.argv[2]))
    from . import config
    from .superindex import jsonl
    src = Path(os.environ.get("EA_EPERIODICA", "data/eperiodica"))
    articles, cites = jsonl(src / "articles.jsonl"), jsonl(src / "cites.jsonl")
    pieces, printed, first = load_pieces()
    used = {}
    rows = to_ea(cites, Locator(pieces, printed, first))
    back = from_ea(pieces, articles)
    fix = {(x["piece"], x["raw"]): x for x in csv.DictReader((config.CONFIG_DIR / "zeitschriften_fix.tsv").open(encoding="utf-8"), delimiter="\t")}
    for b in back:
        if (f := fix.pop((b["piece"], b["raw"]), None)):
            b.update(pid=f["pid"] or None, others=[], page=int(f["seite"] or b["page"]), note=f["notiz"])
    if fix:
        print("zeitschriften_fix.tsv, without effect:", list(fix))
    meta = {a["pid"]: {k: a.get(k) for k in FIELDS} for a in articles}
    for r in rows + back:
        for pid in [r["pid"], *r.get("others", [])]:
            if pid in meta:
                used[pid] = meta[pid]
    out = config.OUT_DIR / "verweise"
    out.mkdir(parents=True, exist_ok=True)
    for name, data in (("eperiodica", rows), ("eperiodica_apparat", back), ("eperiodica_artikel", used.values())):
        with (out / f"{name}.jsonl").open("w") as fh:
            fh.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in data)
    print(f"e-periodica -> EA: {len(rows)} citations in {len({r['pid'] for r in rows})} articles {dict(Counter(r['level'] for r in rows))}, "
          f"{len({r['piece'] for r in rows if r['piece']})} pieces; EA -> e-periodica: {len(back)}, {sum(1 for b in back if b['pid'])} found")
    print(Counter((r["level"], r["why"]) for r in rows).most_common())


if __name__ == "__main__":
    main()
