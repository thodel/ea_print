"""The first edition of Bd. 1 (Kopp, Lucern 1839, EA_1_1839) and its register (Lucern 1864, EA_1_REG) against Bd. 1
of 1874 (EA_1), whose pieces the site shows.

The 1864 register cites PAGES of the 1839 edition: Arabic numerals the text (pp. 1–112, 195 numbered Abschiede),
Roman numerals the Beilagen (pp. III–LXVI, 32 Urkunden). The concordance runs page -> the 1839 items on that page
(those beginning on it, and the one continued from the page before) -> their date -> the piece of EA_1 with that day:
an Abschied among the Abschiede and the Anhang of 1874, a Beilage among the Beilagen (else the Abschiede).

  python -m ea_print.edition1839       # writes out/index/EA_1_1839_concordance.json and prints the counts
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from functools import cache
from pathlib import Path

from . import config

QWEN_DB = Path("data/qwen_tei.db")
TEXT_PDF = range(12, 124)          # printed page = pdf - 11
BEIL_PDF = range(126, 190)         # printed Roman page = pdf - 123
LIST_PDF = (190, 191)              # Verzeichniß der Beilagen

# the OCR reads the long s as f and H as S, J or F: "Auguftmonat", "Sornung", "Feumonat", "Chriftmonat"
MONTHS = [(r"j[äa]n|jenner", 1), (r"[hsjf]ornung|horn", 2), (r"m[äa]rz", 3), (r"april", 4), (r"mai|mey", 5),
          (r"brach", 6), (r"[hjf]eu", 7), (r"aug", 8), (r"herb", 9), (r"wein|weimm|weinm", 10), (r"winter", 11),
          (r"chri[sf]t", 12)]
MONTH = re.compile(r"(?i)\b(J[äa]nner|Jenner|[HSJF]ornung|M[äa]rz|April|Mai|Mey|Brach\w*|[HJF]eu\w*|Aug\w*|Herb\w*|"
                   r"Wein\w*|Weimm\w*|Winter\w*|Chri[sf]t\w*)\.?\s*(\d{1,2})\b")
HEAD = re.compile(r"^\s*(?:\[[A-Z]+\]\s*)?(\d{1,3})\.\s*(?:(1[2-4]\d\d)\.?)?(.*)$")
YEAR = re.compile(r"^\s*(?:\[[A-Z]+\]\s*)?(1[2-4]\d\d)\.?\s*$")


def month_no(word: str) -> int | None:
    w = word.lower()
    return next((n for rx, n in MONTHS if re.match(rx, w)), None)


def roman(n: int) -> str:
    out = ""
    for v, s in ((50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out, n = out + s, n - v
    return out


def _texts(db: Path) -> dict[int, str]:
    con = sqlite3.connect(db)
    return {p: t or "" for p, t in con.execute("SELECT page, text FROM pages WHERE volume='EA_1_1839'")}


def abschiede(texts: dict[int, str]) -> list[dict]:
    """The numbered Abschiede of the text part, in order: {no, date (YYYY-MM-DD), page}. A number counts only as the
    next one or two (A/B parts share a number; misreadings skip one); its month and day follow on the line or the
    next two lines; the year is the last year seen."""
    out, last, year = [], 0, None
    for pdf in TEXT_PDF:
        lines = texts.get(pdf, "").splitlines()
        for i, ln in enumerate(lines):
            if (y := YEAR.match(ln)):
                year = int(y.group(1))
                continue
            m = HEAD.match(ln)
            if not m or not (last < int(m.group(1)) <= last + 3):
                continue
            if m.group(2):
                year = int(m.group(2))
            look = " ".join([m.group(3)] + lines[i + 1:i + 3])
            mm = MONTH.search(look)
            if not mm or not year or not month_no(mm.group(1)):
                continue
            last = int(m.group(1))
            out.append({"no": last, "date": f"{year:04d}-{month_no(mm.group(1)):02d}-{int(mm.group(2)):02d}",
                        "page": str(pdf - 11)})
    return out


def beilagen(texts: dict[int, str]) -> list[dict]:
    """From the Verzeichniß der Beilagen: '15. 1351, 12 Weinm. Spruch … XX.' -> {no, date, page 'R:XX'}."""
    out = []
    txt = "\n".join(texts.get(p, "") for p in LIST_PDF)
    for m in re.finditer(r"(?m)^\s*(\d{1,2})\.\s*(1[2-4]\d\d),\s*(\d{1,2})\s+(\w+)\.?[^\n]*?(?:\n(?!\s*\d{1,2}\.\s*1)[^\n]*)?"
                         r"…\s*([IVXL]+)\.", txt):
        mo = month_no(m.group(4))
        if mo and not any(x["no"] == int(m.group(1)) for x in out):
            out.append({"no": int(m.group(1)), "date": f"{m.group(2)}-{mo:02d}-{int(m.group(3)):02d}",
                        "page": "R:" + m.group(5)})
    return out


def _value(r: str) -> int:
    vals = {"I": 1, "V": 5, "X": 10, "L": 50}
    return sum(-vals[a] if vals.get(b, 0) > vals[a] else vals[a] for a, b in zip(r, r[1:] + " "))


def concordance(db: Path | None = None) -> dict:
    """{"items": [...], "pages": {printed page ('17' or 'R:XX') -> [EA_1 piece ids]}}"""
    texts = _texts(db or QWEN_DB)
    ab, be = abschiede(texts), beilagen(texts)
    pieces = [json.loads(x) for x in (config.OUT_DIR / "split" / "EA_1.jsonl").open()]
    by_day = defaultdict(lambda: defaultdict(list))
    for p in pieces:
        if p.get("date_from") and len(p["date_from"]) == 10:
            by_day[p["part"]][p["date_from"]].append(p["id"])
    from datetime import date as _d
    days = lambda a, b: abs((_d.fromisoformat(a) - _d.fromisoformat(b)).days)  # noqa: E731

    def near(x: dict, parts: tuple, within: int = 7) -> list[str]:
        """1874 redated some Abschiede by a few days: the one piece of the Abschiede within a week, if unique"""
        try:
            c = [(days(d, x["date"]), pid) for part in parts for d, ids in by_day[part].items()
                 if d[:4] == x["date"][:4] and days(d, x["date"]) <= within for pid in ids]
        except ValueError:
            return []
        return [c[0][1]] if len(c) == 1 else []

    for x in ab:
        x["kind"] = "abschied"
        x["pieces"] = by_day["edition"].get(x["date"]) or by_day["anhang"].get(x["date"]) or \
            by_day["beilagen"].get(x["date"]) or near(x, ("edition",))
        x["exact"] = bool(by_day["edition"].get(x["date"]) or by_day["anhang"].get(x["date"])
                          or by_day["beilagen"].get(x["date"]))
    for x in be:
        x["kind"] = "beilage"
        x["pieces"] = by_day["beilagen"].get(x["date"]) or by_day["edition"].get(x["date"]) or []
    pages = defaultdict(list)
    for items, first, last, key in ((ab, 1, 112, str), (be, 3, 66, lambda n: "R:" + roman(n))):
        starts = sorted(items, key=lambda x: (_value(x["page"][2:]) if x["page"].startswith("R:") else int(x["page"])))
        num = lambda x: _value(x["page"][2:]) if x["page"].startswith("R:") else int(x["page"])  # noqa: E731
        for n in range(first, last + 1):
            on = [x for x in starts if num(x) == n]
            before = [x for x in starts if num(x) < n]
            cur = on + ([before[-1]] if before else [])
            pages[key(n)] = list(dict.fromkeys(p for x in cur for p in x["pieces"]))
    return {"items": ab + be, "pages": pages}


SUBLINE = re.compile(r"^(?:[a-zäöü(„\"]|(?:Verhältni(?:ß|ss)e?|Besondere|Anwesenheit|Stellung|Antheil|Streitigkeiten|Anspruch|"
                     r"Bund mit|Landrecht mit|Burgrecht mit)\b)")


def fix_entries(entries: list[dict]) -> list[dict]:
    """The register of 1864 as read: (1) a superscript count read into the page ('62²' -> '622'): the text has
    112 pages, so a larger Arabic page whose leading digits are a page is that page with the last digit as count;
    (2) a sub-line the model left without its main entry ('italienische Züge', 'Verhältniß zum Reich') goes under
    the main entry before it."""
    head = None
    out = []
    for e in entries:
        refs = []
        for r in e.get("refs") or []:
            pg = r.get("page", "")
            if pg.isdigit() and int(pg) > 112 and len(pg) >= 3 and 0 < int(pg[:-1]) <= 112 and pg[-1] in "23456789":
                r = dict(r, page=pg[:-1], count=int(pg[-1]))
            refs.append(r)
        e = dict(e, refs=refs)
        if not e.get("parent"):
            if SUBLINE.match(e["lemma"]) and head and head["section"] == e["section"]:
                e["parent"] = head["lemma"]
            else:
                head = e
        out.append(e)
    return out


@cache
def load() -> dict:
    p = config.OUT_DIR / "index" / "EA_1_1839_concordance.json"
    return json.loads(p.read_text()) if p.exists() else {"items": [], "pages": {}}


def main():
    c = concordance()
    p = config.OUT_DIR / "index" / "EA_1_1839_concordance.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(c, ensure_ascii=False))
    ab = [x for x in c["items"] if x["kind"] == "abschied"]
    be = [x for x in c["items"] if x["kind"] == "beilage"]
    print(f"1839: {len(ab)} Abschiede ({sum(1 for x in ab if x['pieces'])} in EA_1), {len(be)} Beilagen "
          f"({sum(1 for x in be if x['pieces'])} in EA_1); pages with pieces "
          f"{sum(1 for v in c['pages'].values() if v)}/{len(c['pages'])}")


if __name__ == "__main__":
    main()
