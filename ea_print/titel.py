"""Headings inside the Herrschaft parts (Bd. 4.2–8): "18. Judicatur- und Competenzconflicte. A. Mit dem Bischof von
Constanz. [Acht Orte: Art. 402–405. …] a. Wegen Verantwortung der Obervögte."

Three things stand between the reading and the right title of an article:
- many headings are read as a line of the running text, not as a HEADING block (inline_titles);
- several headings stand in one block, with the Orte concerned in brackets (heading_parts);
- the levels are marked by numbers, capitals, small and Greek letters, partly by the same letters on two levels
  ("b. Benedictinerkloster Rheinau. a. Aebte. b. Rechte des Abts. c. Carthäuserkloster Ittingen"), and a heading may be
  missing or misread. The level follows from the sequence of all markers of the Herrschaft (levels).
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

LETTERS = "abcdefghiklmnopqrstuvwxyz"               # the print has no j
GREEK = "αβγδεζηθικλμνξοπρστυφχψω"
ROMAN = {r: i for i, r in enumerate("I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX".split(), 1)}
DOUBLE = "|".join(x * 2 for x in LETTERS + LETTERS.upper())
MARK = rf"(?:\d{{1,2}}|{DOUBLE}|[IVX]{{1,5}}|[a-z]|[A-Z]|[α-ωϑ])"
TITLE = re.compile(rf"^\s*(?P<k>{MARK})\s?[.)]\s+(?P<t>(?=[A-ZÄÖÜ„«(\[]).+)$", re.S)
LOOSE = re.compile(r"^\s*(?P<k>[a-zA-Z]),?\s+(?P<t>(?=[A-ZÄÖÜ]).+)$", re.S)       # "b, Landvögte in Wyl.", "h Sarmenstorf."
SPLIT = re.compile(rf"(?<=[.\])])\s+(?={MARK}\.\s+[A-ZÄÖÜ„])")
ART_START = re.compile(r"^\s*(?:Art\.\s*[\[(]?\d|[„\"”“»]\s*\d{1,4}\.)")
ART_IN = re.compile(r"\s(?=Art\.\s*[\[(]?\d)")
ART_NO = re.compile(r"^\s*(?P<no>\d{1,4})\.\s*(?:\(1[2-8]\d\d)")                     # "734. (1765.)": an article, no heading
NOT_TITLE = re.compile(r"\bAbsch\.|§|\bIbid\b|\|\||\(1[2-8]\d\d\.?\)")
NOTE = re.compile(r"Orte?\b|Art\.|abschied|Abschied|Conferenz|^.(?:S\.|S\s|Siehe|Man s\.|Man sehe|Vgl|Vergl)|Zürich|Lucern|Bünden")
CONTENTS = re.compile(r"^(?:Inhalt|Inhaltsübersicht|Inhaltsverzeichni(?:ß|s)|Ueb?ersicht|Übersicht)\.?$")


def _brackets(text: str) -> list[tuple[int, int]]:
    """Spans of the outermost brackets; one left open reaches to the end."""
    out, depth, start = [], 0, 0
    for i, c in enumerate(text):
        if c in "[(":
            if depth == 0:
                start = i
            depth += 1
        elif c in "])" and depth:
            depth -= 1
            if depth == 0:
                out.append((start, i + 1))
    if depth:
        out.append((start, len(text)))
    return out


def _mask(text: str) -> str:
    """The text with everything in brackets blanked (same length), to look for "Art." and markers outside them."""
    for a, b in _brackets(text):
        text = text[:a] + "(" + "_" * (b - a - 2) + ")" * (b - a > 1) + text[b:]
    return text


def clean(title: str) -> tuple[str, str]:
    """"Landammann. [Zürich und Bern: Art. 136. 137.]" -> ("Landammann", "Zürich und Bern: Art. 136. 137.")"""
    title = re.sub(r"\s*\*+\s*\)", "", title.replace("[NOTE]", " "))         # the mark of a footnote
    notes, spans = [], _brackets(title)
    for a, b in reversed(spans):
        if a > 0 and NOTE.search(title[a:b]):
            notes.insert(0, title[a:b].strip("[]() ."))
            title = title[:a].rstrip() + " " + title[b:].lstrip()
    return re.sub(r"\s+", " ", title).strip().rstrip(". ").strip(), " ".join(notes)


def heading_parts(text: str) -> tuple[list[tuple[str | None, str, str]], str]:
    """Text of a heading -> [(marker or None, title, note on the Orte)], and the text of the article behind it."""
    masked = _mask(text)
    rest = ""
    if (m := re.search(r"(?:^|\s)Art\.\s*[\[(]?\d", masked)):
        text, rest = text[:m.start()], text[m.start():].strip()
        masked = masked[:m.start()]
    out, pos = [], 0
    for at in [m.end() for m in SPLIT.finditer(masked)] + [len(text)]:
        seg = text[pos:at].strip()
        pos = at
        if not seg:
            continue
        m = TITLE.match(seg) or (LOOSE.match(seg) if not out else None)
        if not m and re.fullmatch(r"[\[(].*[\])]\.?", seg, re.S) and not re.match(r".S\.? auch", seg) and out:
            k, t, n = out[-1]
            out[-1] = (k, t, f"{n} {seg.strip('[](). ')}".strip())
            continue
        t, note = clean(m["t"] if m else seg)
        if t:
            out.append((m["k"] if m else None, t, note))
    return out, rest


def inline_titles(flow: list[tuple]) -> list[tuple]:
    """Headings read as lines of the running text become HEADING blocks of their own. The sign is strict: a short line
    (or up to five) with a marker, after a finished sentence, and "Art. N" directly behind it, or a further heading
    for which the same holds."""
    lines = [(i, j, ln.replace("**", "").strip()) for i, (lab, ls, _) in enumerate(flow) if lab == "TEXT" for j, ln in enumerate(ls)]
    at = {(i, j): n for n, (i, j, _) in enumerate(lines)}
    found: dict[int, tuple[int, str, str]] = {}   # first line -> line after the heading, or the line it ends in, divided

    def end_of(n: int) -> tuple[int, str, str] | None:
        i, _, first = lines[n]
        if not TITLE.match(first) or ART_NO.match(first):
            return None
        text = ""
        for k in range(n, min(n + 7, len(lines))):
            if lines[k][0] != i and any(flow[x][0] != "TEXT" for x in range(i, lines[k][0])):
                return None
            ln = lines[k][2]
            if k > n and _mask(text).rstrip()[-1:] in ".)]":
                if ART_START.match(ln) or k in found:
                    return k, "", ""
            text = (text[:-1] + ln) if re.search(r"[a-zäöüß][-=]$", text) else (text + " " + ln).strip()
            masked = _mask(text)
            if len(masked.replace("_", "")) > 200 or re.search(r"\b(?:Gld|Guld|Kr|Pfd)\.|\d\.?$", masked):
                return None
            if masked.endswith("_)") and re.search(r"Orte\b", text[masked.rindex("("):]) and not NOT_TITLE.search(masked):
                return k + 1, "", ""                        # "b. Zehnörtische. [Zehn Orte: Art. 60–93. …]" before a table
            if (m := ART_IN.search(masked)) and masked[:m.start()].rstrip()[-1:] in ".)]" and not NOT_TITLE.search(masked[:m.start()]):
                tail = len(text) - m.end()                  # "f. Scharfrichter. Art. 384. (1745.) …" on one line
                return k, ln[:-tail].strip(), ln[-tail:]
            if NOT_TITLE.search(masked):
                return None
        return None

    for n, (i, j, ln) in enumerate(lines):
        # "a. Landvögte." as the first line after the HEADING "1. Beamte.", before a list without article numbers
        if j == 0 and i and flow[i - 1][0] == "HEADING" and len(ln) < 120 and re.match(r"[aAα]\.\s+[A-ZÄÖÜ].*\.$", ln) and not NOT_TITLE.search(ln) \
                and not ART_IN.search(ln) and len(flow[i][1]) > 1:
            found[n] = n + 1, "", ""
    for n in range(len(lines) - 1, -1, -1):
        if n in found:
            continue
        if n and lines[n][1] and not re.search(r"[.)\]“”*?!:]$", lines[n - 1][2]):
            continue
        if (e := end_of(n)) is not None:
            found[n] = e
    if not found:
        return flow
    out: list[tuple] = []
    skip = -1                                               # lines before this one are used up
    tail: dict[int, str] = {}
    for i, (lab, ls, pb) in enumerate(flow):
        if lab != "TEXT":
            out.append((lab, ls, pb))
            continue
        buf: list[str] = []
        for j, ln in enumerate(ls):
            n = at[(i, j)]
            if n < skip:
                continue
            if n in found:
                if buf:
                    out.append(("TEXT", buf, pb))
                    buf = []
                k, head, rest = found[n]
                out.append(("HEADING", [lines[x][2] for x in range(n, k)] + ([head] if head else []), pb))
                if rest:
                    tail[k] = rest
                skip = k
                if k > n or not rest:
                    continue
            buf.append(tail.pop(n, ln))
        if buf:
            out.append(("TEXT", buf, pb))
    return out


# --- levels -----------------------------------------------------------------------------------------------------------

def readings(mark: str, below: bool) -> list[tuple[str, int, float]]:
    """A marker as (style, number, cost): "I" is a Roman one or the letter between H and K, "1" may be a misread "l"."""
    if mark.isdigit():
        out = [("1", int(mark), 0.)]
        if mark == "1" and below:
            out.append(("a", LETTERS.index("l") + 1, .3))
            out.append(("I", 1, .4))
        return out
    if mark[0] in GREEK or mark == "ϑ":
        return [("α", GREEK.index("θ" if mark == "ϑ" else mark) + 1, 0.)]
    out = []
    if mark == "J":
        out.append(("1", 5, .6))                            # never printed: a misread "5."
    if mark in ROMAN:
        out.append(("I", ROMAN[mark], 0. if mark in ("I", "II", "III") or len(mark) > 1 else .8))
        if mark in ("I", "II"):
            out.append(("1", 1 if mark == "I" else 11, .6))     # "I. Verwaltung … 2. … 11." printed or read with I for 1
        if mark == "III":
            out.append(("A", 25 + LETTERS.index("h") + 1, .8))      # "HH."
        if mark == "II":
            out.append(("A", 25 + LETTERS.index("i") + 1, .5))
    style, low = ("A" if mark[0].isupper() else "a"), mark.lower()
    if mark != "II" and len(set(low)) == 1 and low[0] in LETTERS + "j":
        k = LETTERS.index("i" if low[0] == "j" else low[0]) + 1
        out.append((style, k + 25 * (len(low) - 1), 0.))
        if style == "a" and len(low) == 1 and k <= 6:
            out.append(("α", k, .4))                        # "α. … b. … c." for "α. … β. … γ."
    return out or [(style, 1, 3.)]


def levels(marks: list[str]) -> list[int]:
    """Markers in print order -> depth of each (0 = topic). Beam search over the stack of open levels: the next number
    of an open level costs nothing, a gap or a level begun in the middle a little, a marker taken as misread more."""
    beam: list[tuple[float, tuple, tuple]] = [(0., (), ())]        # cost, stack of (style, number), depths
    for mark in marks:
        new: dict[tuple, tuple] = {}
        for cost, stack, depths in beam:
            for style, n, c0 in readings(mark, bool(stack)):
                options = []
                for d, (s, k, _) in enumerate(stack):
                    if s == style:
                        gap = n - k
                        step = 0. if gap == 1 else .9 + .25 * min(gap, 12) if gap > 1 else 3.5 + .2 * min(-gap, 10) if gap else 2.6
                        # the small letters begun under two open levels: without a sign the lower one goes on
                        options.append((d, step + .02 * (len(stack) - 1 - d), n))
                        if gap != 1:
                            options.append((d, 2.4, k + 1))             # the marker is misread ("15. 3. 17.")
                # "I. … a. b. c. II. … d. e.": the letters run on under the next Roman number
                if stack and stack[-1][2] == (style, n - 1):
                    options.append((len(stack), .5, n))
                d = len(stack)
                first = 0. if n == 1 else .8 + .3 * min(n, 8)
                if d == 0:
                    options.append((0, first * .5 if style in "1I" else 2. + first, n))
                else:
                    for up in range(1, d + 1):              # a new level below any open one; its siblings above may be missing
                        free = style not in "1" or stack[up - 1][0] != "1"
                        if not free:
                            continue
                        same = 1.3 if style == stack[up - 1][0] else 0.
                        options.append((up, .1 + first + same * (n > 1) + .25 * (up > 1) + (.5 if up > 2 and same else 0)
                                        + (.6 if up < d else 0) + (.3 if style == "1" else 0), n))
                for d, c, no in options:
                    run_on = stack[d + 1][:2] if style == "I" and len(stack) > d + 1 and stack[d][0] == "I" else None
                    st = stack[:d] + ((style, no, run_on),)
                    v = cost + c0 + c
                    if st not in new or v < new[st][0]:
                        new[st] = (v, st, depths + (d,))
        beam = sorted(new.values(), key=lambda x: x[0])[:60]
    return list(beam[0][2])


def same_title(a: str, b: str, limit: float = .8) -> bool:
    f = lambda s: re.sub(r"[^a-zäöü]", "", s.lower())
    a, b = f(a), f(b)
    return bool(a and b) and SequenceMatcher(None, a, b, autojunk=False).ratio() >= limit


# --- the printed contents ("p. Unterganggericht der Vogtei Eggen. 692–694.") ------------------------------------------

NUMBER_TOKEN = re.compile(r"(?:\d{1,4}\s?[-–—]+\s?\d{1,4}|\d{1,4}[-–—]*|[-–—]+\d{0,4}|bis|u\.|und|Art\.?)[.,;]?$")


def _numbers(text: str) -> tuple[str, list[int]]:
    """"Hausieren. 355-369." -> ("Hausieren", [355, …, 369])"""
    words = text.split()
    i = len(words)
    while i and NUMBER_TOKEN.match(words[i - 1]):
        i -= 1
    nums: list[int] = []
    for a, b in re.findall(r"(\d{1,4})(?:\s*-\s*(\d{1,4}))?", re.sub(r"\bbis\b|[–—-]+", "-", " ".join(words[i:]))):
        a, b = int(a), int(b or a)
        nums += range(a, b + 1) if a <= b < a + 400 else [a]
    return re.sub(r"[\s.:]*(?:\bArt)?[\s.:]*$", "", " ".join(words[:i])), nums


def contents(blocks: list[tuple[str, list[str]]]) -> list[tuple[str, str, list[int]]]:
    """Blocks of the pages with the contents of a Herrschaft -> [(marker, title, article numbers)] in print order."""
    out = []
    for lab, lines in blocks:
        if lab not in ("INDEX", "TEXT", "OTHER", "SOURCE"):
            continue
        entries: list[str] = []
        for ln in (x.replace("**", "").strip() for x in lines):
            if TITLE.match(ln):
                entries.append(ln)
            elif entries and ln:
                entries[-1] = entries[-1][:-1] + ln if re.search(r"[a-zäöüß][-=]$", entries[-1]) else entries[-1] + " " + ln
        rows = []
        for x in entries:
            m = TITLE.match(x)
            t, nums = _numbers(m["t"])
            rows.append((m["k"], clean(t)[0], nums))
        if sum(1 for _, t, n in rows if n and len(t) < 200) >= (2 if lab == "INDEX" else max(4, len(rows) * .5)):
            out += [x for x in rows if len(x[1]) < 200]
    return out


def fill_titles(arts: list[dict], entries: list[tuple[str, str, list[int]]]) -> int:
    """A heading of the contents that stands nowhere over the articles (lost in the reading, or not printed there): its
    articles get it, if the number before it ends the heading before it. The headings in the text come first: an article
    under a heading that the contents know for later articles, or do not know at all, is left as it is."""
    path = lambda a: ([a["topic"]] if a["topic"] else []) + (a["sub"].split(" · ") if a["sub"] else [])
    flat = lambda s: re.sub(r"[^a-zäöü]", "", s.lower())

    def like(a: str, b: str) -> float:
        a, b = flat(a), flat(b)
        v = SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.
        return v if v >= .72 else .72 if min(len(a), len(b)) > 4 and (a in b or b in a) else 0.
    style = lambda k: "1" if k.isdigit() else "a" if k[0].islower() else "A"
    byno: dict[int, dict] = {}
    for a in arts:
        byno.setdefault(a["no"], a)
    done, before = 0, 0
    for i, (k, t, nums) in enumerate(entries):
        if not nums:
            continue
        start, gap = nums[0], nums[0] - before
        before = nums[-1]
        if not 1 <= gap <= 4 or len(t) < 4 or start not in byno or any(like(t, x) for a in arts if start - 15 <= a["no"] <= nums[-1] + 15 for x in path(a)):
            continue
        p = path(byno[start])
        if not p:
            continue
        known = [(like(x[1], p[-1]), j < i, j) for j, x in enumerate(entries)]
        score, earlier, at = max(known)
        if not score or not earlier:
            continue
        ks = style(entries[at][0])
        if style(k) == "1":
            new = [t]
        elif ks == style(k):
            new = p[:-1] + [t]
        elif ks == "1" or not entries[at][2]:
            new = p + [t]
        else:
            continue
        for n in nums:
            if n in byno and path(byno[n]) == p:
                byno[n]["topic"], byno[n]["sub"] = new[0], " · ".join(new[1:]) or None
                done += 1
    return done
