"""Citations of the Abschiede in the SSRQ print volumes: read them in the text of a page, and find the piece they mean.

The volumes cite in many forms, several places often follow one siglum:

  Eidg. Absch. IV Abt. 1 c 224 Nr 116 t            page, number, letter
  EA 3/1, Abschn. 333 d, 303; Abschn. 670 n, r, 651   number, letter, page; the next place in the same volume
  Eidg. Abschiede III 1 24 h, 42 w, 44 d            page and letter, again and again
  E. A. VI Abt. 2. 2312 Beilage 6; 1281 Nr. 595     Beilage
  EA 7/2, 884 f., Art. 56                          article of a Herrschaft part
  EA 4/1d, 266, Art. 134w                          «Art.» for the number of the Abschied
  (Abschn. 697t, Art. 35, S. 1406)                 without a volume: the one named last

A place has up to five parts (page, Nr., letter, Art., Beil.), and they check each other:

  stueck   the piece is certain: its number (or the article) and the page agree, or the page holds one piece only, or
           number and letter exist and no page contradicts
  seite    only the page is certain; `pieces` lists what stands on it
  band     only the volume is known
  unklar   the parts contradict each other, or the volume is not determined
"""
from __future__ import annotations

import html
import re
from collections import defaultdict

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}
# ---- the text of a page

BLOCK = re.compile(r"<(?=(?:span class=\"?l\"?[ >]|p[ >]|div|section|h\d|li|br|dd|dt|tr|td))")


def text_of(page: str) -> str:
    """Running text of a built SSRQ page: line numbers and page marks out, broken words closed, ſ as s."""
    t = re.sub(r"<(script|style|footer|nav|header)\b.*?</\1>", " ", page, flags=re.S)
    t = re.sub(r'<p class="legend">.*?</p>', " ", t, flags=re.S)
    t = re.sub(r'<span class="?(?:ln|pb)"?[^>]*>.*?</span>', " ", t, flags=re.S)
    t = re.sub(r"</sup>(?=\d)", " ", t)                                     # «V<sup>1</sup>1009 d»
    t = html.unescape(re.sub(r"<[^>]+>", "", BLOCK.sub("\n<", t))).replace("ſ", "s")
    t = re.sub(r"-[ \t]*\n\s*(?=[a-zäöü])", "", t)
    return re.sub(r"\s+", " ", t)


# ---- reading

# SSRQ volumes that give the number of the Abschied without «Nr.» («EA 3.1, 443a»). Measured 17.12.2026 on the letters and years beside
# the citations: Sargans 88 of 97 letters fit the number, 60 the page; Gaster (SG II/2/1) 10 of 15 years the number, none the page.
NUMBERED = ("Sargans", "SG_II_2_1")

HEAD = re.compile(r"(?<![\w./])(?<!Allg\. )(?<!eidg\. )(?<!StLU )(?<!StZH )(?<!StASZ )(?<!Zürcher )(?<!Tagssitzungs-)(?:(?:Eidg(?:en(?:ö|oe|o)?(?:s{1,2}ische[rn]?)?)?\.?|Amtl(?:iche)?\.?(?:\s*Samml(?:ung|\.))?(?:\s*der)?"
                  r"(?:\s*(?:ä|ae)lteren)?)\s*)?(?:Abschiede[n]?|Abschied\.?|Absch[ln]?\.?|E\.\s?A\.|E[Aa]\.?)(?![\w])\s*,?\s*(?:Bd\.?|Band)?\s*")
# the number of the volume and its division: «IV Abt. 1 c», «IV^{1} d», «VI/2b», «7.2.1», «III 2. Abt.», «III2 (1869)», «I^2», «I (2. Aufl.)»
VOL = re.compile(r"(?P<band>VIII|VII|VI|V|IV|III|II|I|[1-8](?!\d))(?![A-Zf-z])(?P<rest>.*)", re.S)
DIV = re.compile(r"\s*(?:,\s*)?(?:(?:/|\.|\^\{?)\s*)?(?:(?:Abt(?:h(?:eilung)?|eilung)?\.?|T(?:eil|\.))\s*)?(?P<abt>[12]|II|I)(?![A-Za-z]{2}|\d|\s*\.?\s*Aug)(?:\})?"
                 r"(?:\s*\.?\s*Abt\.?)?(?:\s*\(18\d\d\))?(?:[\s./]*(?P<sub>[a-eA-E])(?![\w]|\s*(?:,|u\.|und)\s*[a-z]\b))?")
PART = re.compile(r"[./]\s?[1-4](?=\s*[,;)])|,\s?[12](?=\s+S\.)")                              # «7.2.1», «6.1.3, Sargans, 9», «6/1/1, S. 145»
ONE_2 = re.compile(r"\s*(?:\^?\{?2\}?|²|\(2\.?(?:\s*Aufl\.?)?\))(?=[\s,.:]+(?:S\.|\d|N|Beil))[\s,.]*|\s*/\s*2(?=[\s,])")     # Bd. I in its second edition
SKIP = re.compile(r"(?:[\s,.:\[\]]|\((?![^()]*\b(?:EA|Absch))[^()]{0,60}\)|(?:und|u\.|sowie|bzw\.|vgl\.|auch|siehe|s\.|Regesten|zu|–|-)\s)*")
ONE = "(?:" + "|".join(c + "{1,3}" for c in "abcdefghijklmnopqrstuvwxyz") + r")(?!\w)"                # a, bb, not «zu», «und»
LET = rf"(?:(?:zu\s+)?(?P<let>{ONE}(?:\s*(?:,|und|u\.|[–-])\s*{ONE})*))"
TOK = [("nr", re.compile(rf"(?:Abschied|Absch[ln]?|N(?:ummer|rn?|o)?|n\s?(?:°|o|\^\{{?o\}}?)|no)\s*\.?\s*(?P<n>\d{{1,4}})(?!\d)(?P<anh>\s?B\b)?(?:\s*ff?\.(?=\s*[,;)]))?\s*(?:lit\.\s*)?{LET}?")),
       ("beil", re.compile(r"Beil(?:age)?n?\.?\s*(?:N(?:r|o)\.?\s*)?(?P<n>\d{1,3})(?!\d)\s*(?P<let>[a-zA-Z](?!\w))?")),
       ("art", re.compile(rf"(?:Artikel|Art)\.?\s*(?P<n>\d{{1,4}})(?!\d)(?:\s*[–—-]\s*\d{{1,4}}(?!\d)|/\d)?(?:\s*ff?\.)?\s*{LET}?(?:\s*zu\s+Abschied\s+N(?:r|o)\.?\s*(?P<zu>\d+)\s?(?P<zulet>[a-z]{{0,2}})(?!\w))?")),
       ("page", re.compile(rf"(?:S\.|Seite|p\.|pag\.)?\s*(?P<n>\d{{1,4}})(?!\d|\.\s*(?:Jan|Feb|M[äa]r|Apr|Mai|Jun|Jul|Aug|Sep|Okt|Nov|Dez|Jh))"
                           rf"(?:\s*[–—/-]\s*(?P<to>\d{{1,4}})(?!\d))?\s*(?:ff?(?![\w])\.?)?\s*(?:lit\.\s*)?{LET}?"))]
PLACE = re.compile(r"(?:(?:Landgrafschaft|Grafschaft|Freie|Herrschaft)\s+)?(?P<h>Sargans|Thurgau|Rhein(?:t|th)al|Baden|Freiamt|Freiämter|Ämter|Uznach|Gaster|"
                   r"Gams|Rapperswil|Engelberg|Lugano|Locarno|Mendrisio|Bellenz|Bollenz|Riviera|Murten|Grandson|Echallens|Orbe|Schwarzenburg)\s*,?"
                   r"(?:\s*\d{1,2}\s?\.?\s?[a-z]?\s?\d?\.?\s*,(?=\s*Art))?"                   # the chapter: «Thurgau 5., Art. 173»
                   r"(?:(?:\s*\d{1,2}\.\s)?(?![^;()]{0,60}[Vv]gl)[^;()\d]{0,60}?(?=(?:Art|Nr)\.\s*\d))?")                # «21. Abzug, M. Herrschaft Zihlschlacht, Art. 263»
NEXT_VOL = re.compile(r"(?:[1-8]\s?/\s?[12I]|(?:VIII|VII|VI|IV|V|III)(?:\s?/\s?|\s+(?:Abt\.?\s*)?)[12I])(?!\d)")        # «… 1172 und 5/1b, Art. 250»


def volumes(band: int, abt: str | None, sub: str | None) -> list[str]:
    """The volumes a citation can mean."""
    a = {"I": "1", "II": "2"}.get(abt or "", abt)
    s = (sub or "").lower()
    if band in (1, 2, 8):
        return [f"EA_{band}"]
    if band in (3, 7):
        return [f"EA_{band}_{a}"] if a else [f"EA_{band}_1", f"EA_{band}_2"]
    if band == 4:
        first = [f"EA_4_1{s}"] if s else [f"EA_4_1{x}" for x in "abcde"]
        second = ["EA_4_2_I", "EA_4_2_II"]
        return first if a == "1" else second if a == "2" else (first if s else first + second)
    return [f"EA_{band}_{x}_{p}" for x in ([a] if a else "12") for p in ("I", "II")]     # part a/b: the pages run on, they decide


def volume_at(t: str, pos: int) -> tuple[list[str], int, str] | None:
    """The volume named at pos: (candidates, end, label)."""
    m = VOL.match(t, pos, pos + 60)
    if not m:
        return None
    band, end = ROMAN.get(m["band"]) or int(m["band"]), m.end("band")
    abt = sub = None
    if band == 1 and (x := ONE_2.match(t, end)):
        end = x.end()
    elif band == 2 and (x := re.compile(r"(?:\s*/\s*|\s*Abt\.?\s*|\s+)1(?!\d)(?=\s*[.,]?\s*(?:N|S\.|\d))[\s.,]*").match(t, end)):
        end = x.end()                                   # Bd. II has one division only
    elif band not in (1, 2, 8) and (x := DIV.match(t, end)):
        abt, sub, end = x["abt"], x["sub"], x.end()
        if (y := PART.match(t, end)):
            end = y.end()
    elif band == 4 and (x := re.compile(r"[\s,]*([a-e])(?!\w)").match(t, end)):
        abt, sub, end = "1", x[1], x.end()               # «IV, d 41»
    return volumes(band, abt, sub), end, f"{m['band']}{'/' + abt + (sub or '') if abt else ''}"


def places_at(t: str, pos: int, bare: bool = False, numbers: bool = False) -> tuple[list[dict], int]:
    """The places that follow the volume: [{page, to, nr, let, art, beil, herr}]. bare: there is no volume («Abschn. 697t, S. 1406»)."""
    out: list[dict] = []
    cur: dict = {}
    herr, end, semi, begin, done = None, pos, False, pos, pos      # begin, done: the words of the place being read

    def close():
        nonlocal cur, begin
        if cur:
            out.append({**cur, **({"herr": herr} if herr else {}), "words": t[begin:done]})
        cur, begin = {}, None

    while True:
        s = SKIP.match(t, end).end()
        if t[s:s + 1] in (";", "/") and (cur or out):
            semi, s = True, SKIP.match(t, s + 1).end()
        if (h := PLACE.match(t, s)) and not semi:
            herr, end = h["h"], h.end()
            continue
        if (cur or out) and NEXT_VOL.match(t, s):
            break
        for kind, rx in TOK:
            if (m := rx.match(t, s)):
                break
        else:
            break
        if t[s:s + 1].isdigit() and (cur or out) and not semi and re.search(r"\.\s+$", t[end:s]) and not m["let"] \
                and (numbers or (cur and not re.match(r"\s*,?\s*(?:zu\s+)?(?:Nr?|No|n°|Art|Beil)\b", t[m.end():]))):
            break                                                       # «Nr. 204. 17 Nr. 50», «Sargans, 105. 2 Vgl. Nr. 194»: the next footnote
        if kind == "page" and t[s:s + 1].isdigit():
            before = cur or (out[-1] if out else {})
            if numbers:
                kind = "art" if herr else "nr"
            elif "page" in before and next(iter(before)) == "nr" and m["let"] and "art" not in before:       # «Absch. 156 e, 255 und 336 b, 467»
                kind = "nr"
        n, sep = int(m["n"]), t[end:s]
        begin = s if begin is None and not cur else begin
        if kind == "page" and t[s:s + 1].isdigit() and cur and not semi:
            prev = next((k for k in reversed(cur) if k in ("nr", "art", "beil")), None)
            if prev and list(cur)[-1] in (prev, "let") and re.search(r"\b(?:und|u\.)", sep) and not re.match(r"\s*(?:Nr|N)\b", t[m.end():]):     # «Nr. 5 und 6», «Beilagen 8 und 8a»
                old = {k: v for k, v in cur.items() if k not in (prev, "let")}
                close()
                cur = {**old, prev: n, **({"let": re.match(r"[a-z]+", m["let"])[0]} if m["let"] else {})}
                begin, end = s, m.end()
                done = end
                continue
            if re.search(r"\.\s+$", sep) and not m["let"]:              # «Nr. 204. 17 Nr. 50»: the next footnote
                break
        plain = kind == "page" and t[s:s + 1].isdigit()
        if kind == "page":
            if plain and (semi or cur.get("page")) and not m["let"]:      # «; 1655 Juni 3.»: a year, a date, the next note …
                nxt = re.compile(r"\s*,?\s*(?:zu\s+)?(?:Nr?|No|n°|Art|Beil)\b").match(t, m.end())
                if not nxt:
                    break
            if plain and re.compile(r"\s*\.?\s*(?:Jan|Feb|Mär|Apr|Mai|Jun|Jul|Aug|Sep|Okt|Nov|Dez|Jh)").match(t, m.end()) or n > 2800 or not n:
                break
            if plain and t[s - 1] == "[" and 1200 < n < 1800:        # «179f [1543]»: the year
                break
        if kind == "page" and not plain and "art" in cur and "page" in cur and not semi:
            # «Abschn. 1098 gg, 25, Art. 8, S. 1617»: first the page of the Abschied, then that of the article
            cur["page0"] = cur.pop("page")
        if semi or kind in cur or kind == "nr" and "beil" in cur:
            # «101 Nr 46 t und 103 Nr 47 n», «Abschn. 333 d, 303, Abschn. 340»
            close()
            semi, begin = False, s
        cur[kind] = n
        if kind == "page" and m["to"]:
            to = int(m["to"])
            cur["to"] = to if to > n else n // 10 ** len(m["to"]) * 10 ** len(m["to"]) + to
        if kind == "nr" and m.groupdict().get("anh"):
            cur["beil"] = cur.pop("nr")
        if m.groupdict().get("zu"):                                  # «Art. 158 zu Abschied Nr 218 vv»
            cur["zu"] = (int(m["zu"]), m["zulet"] or None)
        if m["let"] and not (kind == "page" and m["let"][0] == "f" and len(m["let"]) < 3):
            cur["let"] = re.match(r"[a-zA-Z]+", m["let"])[0]
        end = done = m.end()
        if bare and len(out) > 30:
            break
    close()
    return out, end


def citations(t: str, numbers: bool = False) -> list[dict]:
    """Every place cited in the text: {raw, at, vols, label, bare, page …}. numbers: this SSRQ volume gives the number of
    the Abschied without «Nr.» («EA 3.1, 443a»), with a Herrschaft the number of the article («EA 6.1.3, Sargans, 9»)."""
    out, last, pos = [], None, 0
    while (m := HEAD.search(t, pos)):
        pos = m.end()
        # «Abschn. 697t»: no volume; «Absch. IV 1b», «EA 4/1c»: a volume, in Arabic figures only after EA
        word = m.group(0).strip()
        arabic = t[pos:pos + 1].isdigit()
        is_ea = bool(re.search(r"E\.?\s?[Aa]\.?", word)) or "Bd" in word or "Band" in word
        if arabic and not is_ea and not re.match(r"Eidg", word):
            if not last:
                continue
            got, end = places_at("Nr. " + t[pos:pos + 400], 0, bare=True)
            end = pos + max(end - 4, 1)
            vols, label, bare = *last, True
        else:
            v = volume_at(t, pos)
            if not v or (arabic and word in ("Ea", "ea")):
                continue
            vols, end, label = v
            got, e2 = places_at(t, end, numbers=numbers)
            end, bare, last = max(end, e2 if got else end), False, (v[0], v[2])
            while (n := NEXT_VOL.match(t, SKIP.match(t, end).end())) and got and (v := volume_at(t, n.start())):
                more, e2 = places_at(t, v[1], numbers=numbers)
                if not more:
                    break
                got, end, last = got + [{**x, "vols": v[0], "label": v[2]} for x in more], e2, (v[0], v[2])
        raw = re.sub(r"\s+", " ", t[m.start():end]).strip(" ,;.")
        pos = end
        if not got and re.search(r"[1-8]", label[:1]) and "/" not in label:      # «fehlt in E. A. 4 darunder»
            continue
        for p in got or [{}]:
            after = re.match(r"\s*f?f?\.?\s*[\[(](1[2-7]\d\d)[\])]", t[end:end + 20]) if len(got) == 1 else None
            if after:
                p = {**p, "year": int(after[1])}
            out.append({"raw": raw, "at": m.start(), "vols": vols, "label": label, "bare": bare, **p})
            if len(got) > 1:                             # one of several: the siglum and its own words
                siglum = re.sub(r"\s+", " ", t[m.start():m.end()]).strip() + " " + p.get("label", label) if not bare else "Absch."
                out[-1]["raw"] = raw if re.sub(r"\W", "", p["words"]) in ("", re.sub(r"\W", "", raw)) else f"{siglum}, {re.sub(chr(92) + 's+', ' ', p['words']).strip(' ,;.')}"
            out[-1].pop("words", None)
    return out


# ---- finding the piece

def one_digit_off(n: int) -> set[int]:
    s = str(n)
    return {int(s[:i] + d + s[i + 1:]) for i in range(len(s)) for d in "0123456789"} - {n}


class Finder:
    """Pieces of the EA by volume: number, printed pages, letters, articles."""
    HERR = {"Rheintal": "Rhein", "Rheinthal": "Rhein", "Freiämter": "Frei", "Freiamt": "Frei", "Ämter": "Frei"}

    def __init__(self, pieces: list[dict], printed: dict[str, dict[int, str]]):
        """pieces: the records of out/split; printed: per volume printed page of a page index (structure/<vol>.json)."""
        self.no: dict = defaultdict(list)          # (volume, kind, number) -> ids
        self.on: dict = defaultdict(list)          # (volume, printed page) -> ids
        self.span: dict = {}
        self.letters: dict = {}
        self.art: dict = defaultdict(list)         # (volume, article) -> [(piece, printed page)]
        self.idx: dict = {}
        self.absch: dict = {}                      # (piece, article) -> {number: the Abschied it was negotiated at}
        self.year: dict = {r["id"]: (int(str(r["date_from"])[:4]), int(str(r["date_to"] or r["date_from"])[:4])) for r in pieces if r.get("date_from")}
        self.name: dict = {}                       # Herrschaft part -> its name
        for v, pages in printed.items():
            for i, n in pages.items():
                self.idx.setdefault((v, n), i)
        for r in pieces:
            v = r["volume"]
            pr = [int(x) for x in r["printed"] if str(x).isdigit()]
            self.span[r["id"]] = set(pr)
            for n in dict.fromkeys(pr):
                self.on[v, n].append(r["id"])
            if r["no"] is not None:
                self.no[v, "beil" if r["part"] == "beilagen" else "anhang" if r["part"] == "anhang" else "nr", r["no"]].append(r["id"])
            self.letters[r["id"]] = {str(i["sig"]): i.get("pid") for i in r.get("items") or [] if i.get("sig")}
            self.name[r["id"]] = r.get("section") or "" if r.get("articles") else ""
            for a in r.get("articles") or []:
                self.absch[r["id"], f"art-{a['no']}"] = {x["no"]: x["piece"] for x in a.get("absch") or [] if x.get("piece")}
                i = int(a["pb"].rsplit("_p", 1)[1]) - 1 if a.get("pb") else None
                for n in range(a["no"], (a.get("to") or a["no"]) + 1):
                    self.art[v, n].append((r["id"], printed.get(v, {}).get(i), a["no"]))

    def near(self, pid: str, page: int) -> bool:
        return bool(self.span[pid] & {page - 1, page, page + 1})

    def anchor(self, pid: str, let: str | None) -> str | None:
        return self.letters[pid].get(let) if let else None

    def find(self, c: dict) -> dict:
        got = self._find(c)
        y = self.year.get(got["piece"])
        if c.get("year") and y and not y[0] - 1 <= c["year"] <= y[1] + 1:         # «179f [1543]», but Nr. 179 is of 1534
            return {**got, "piece": None, "pieces": [got["piece"]], "anchor": None, "level": "unklar", "why": "Jahr passt nicht"}
        return got

    def also(self, c: dict, x: dict) -> dict | None:
        """The citation names the article and the Abschied («Absch. 649a, Art. 122, S. 1236», «Art. 158 zu Abschied Nr 218 vv»):
        the Abschied as well, if the article itself refers to it."""
        nr, let = c.get("zu") or (c.get("nr") if c.get("art") else None, c.get("let"))
        pid = self.absch.get((x["piece"], x["anchor"]), {}).get(nr) if nr else None
        return {**x, "volume": pid.split("-")[0], "piece": pid, "anchor": self.anchor(pid, let), "page_index": None,
                "why": "Abschied des Artikels"} if pid and pid in self.letters else None

    def _find(self, c: dict) -> dict:
        vols, page, nr, let, art, beil = c["vols"], c.get("page"), c.get("nr"), c.get("let"), c.get("art"), c.get("beil")
        out = {"volume": vols[0] if len(vols) == 1 or vols[0][:-2] == vols[1][:-3] and len(vols) == 2 else None,
               "piece": None, "pieces": [], "anchor": None, "page_index": None, "level": "band", "why": ""}

        def sure(pid, why, anchor=None):
            v = pid.split("-")[0]
            return {**out, "volume": v, "piece": pid, "anchor": anchor, "level": "stueck", "why": why,
                    "page_index": self.idx.get((v, page)) if page else None}

        def unique(hits, why):
            ids = dict.fromkeys(h[0] for h in hits)
            return sure(hits[0][0], why, hits[0][1]) if len(ids) == 1 else None

        numbered = [(p, self.anchor(p, let)) for k, n in (("nr", nr), ("beil", beil), ("anhang", nr)) if n
                    for v in vols for p in self.no[v, k, n]]
        if nr and page:                                                 # «Nr.» for a Beilage: only with its page
            numbered += [(p, None) for v in vols for p in self.no[v, "beil", nr]]
        if art and not nr and not beil:                                 # «EA 4/1d, 266, Art. 134w»
            numbered += [(p, self.anchor(p, let)) for v in vols for p in self.no[v, "nr", art] if not self.art.get((v, art))]
        if let and (own := [h for h in numbered if re.search(rf"\d{let}$", h[0])]):      # «Beilage 19 a» is a piece of its own
            numbered, let = [(p, None) for p, _ in own], None
        if page:
            near = [h for h in numbered if self.near(h[0], page)]
            if len({h[0] for h in near}) > 1:                           # Abschied and Beilage of one number
                near = [h for h in near if h[1]] or near
            if (hit := unique(near, "Nummer und Seite")):
                return hit
            n_art = art or nr                          # «V Abt. 1 B 1319 Nr 95 zu Abschied Nr 625»: an article, too
            if n_art and (hit := unique([(p, f"art-{a}") for v in vols for p, q, a in self.art.get((v, n_art), ()) if q and abs(q - page) <= 1],
                                      "Artikel und Seite")):
                return hit
            if (p0 := c.get("page0")) and (hit := unique([h for h in numbered if self.near(h[0], p0)], "Nummer und Seite")):
                return hit
            here = [(v, p) for v in vols for p in self.on[v, page]]
            known = [v for v in vols if (v, page) in self.idx]
            if not known:
                return {**out, "level": "unklar", "why": "Seite gibt es im Band nicht"}
            if len(known) > 1:
                return {**out, "level": "unklar", "why": "Band nicht bestimmt"}
            # one wrong digit in the number («124 h, 228» is 134 h), the page and the letter fit
            if nr and let and (hit := unique([(p, self.anchor(p, let)) for v, p in here if self.anchor(p, let) and any(
                    p in self.no[v, "nr", x] for x in one_digit_off(nr))], "Seite und Buchstabe, Nummer verdruckt")):
                return hit
            if c.get("bare") and (nr or art or beil):
                return {**out, "level": "unklar", "why": "ohne Bandangabe, Nummer und Seite passen nicht"}
            if let and not nr and not beil and not art and not any(let in self.letters[p] for _, p in here):
                if (hit := unique([(p, self.anchor(p, let)) for v in vols for p in self.no[v, "nr", page] if self.anchor(p, let)], "Nummer und Buchstabe")):
                    return hit
            if len(here) == 1 and not nr and not beil:
                return sure(here[0][1], "einziges Stück der Seite", self.anchor(here[0][1], let))
            if let and not nr and not beil:
                withl = [p for _, p in here if let in self.letters[p]]
                if len(withl) == 1 and len(let) == 1 and let != "f":
                    return sure(withl[0], "Seite und Buchstabe", self.anchor(withl[0], let))
            return {**out, "volume": known[0], "pieces": [p for _, p in here], "page_index": self.idx[known[0], page], "level": "seite",
                    "why": "Nummer passt nicht zur Seite" if nr or beil else "mehrere Stücke auf der Seite"}
        if art and c.get("herr") and not c.get("bare"):
            name = self.HERR.get(c["herr"], c["herr"])
            if (hit := unique([(p, f"art-{a}") for v in vols for p, _, a in self.art.get((v, art), ()) if name in self.name[p]], "Herrschaft und Artikel")):
                return hit
        if (nr or beil) and not c.get("bare"):
            if (hit := unique([h for h in numbered if (not let or h[1]) and "-A" not in h[0]], "Nummer und Buchstabe" if let else "Nummer")):
                return hit
            return {**out, "level": "band" if out["volume"] else "unklar", "why": "Nummer nicht eindeutig"}
        return {**out, "level": "unklar" if c.get("bare") or not out["volume"] else "band", "why": "ohne Seite und Nummer"}
