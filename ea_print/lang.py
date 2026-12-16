"""Language of the printed wording: which passages of the Abschiede are Latin, French or Italian (the rest is German).

Counts function words per stretch of some ten words, so a Latin letter inside a German report is found and a Latin
formula in a German charter («anno domini») is not. Used for the filter in the Stückverzeichnis and the free search
and for the lang attribute on the piece pages.
"""
from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache

LANGS = ("la", "fr", "it")
LANG_DE = {"la": "Latein", "fr": "Französisch", "it": "Italienisch"}
MIN_WORDS = 20        # words in a language before a piece or passage counts as containing it

_F = {
    "la": """quod quæ quae quam cum ad ac vel pro ut sed ex dei nec neque atque eorum ipsi ipsum ipsis ipsorum eius ejus
        omnibus omnium omnes nostris nostri nostrorum nostra vestra vestris nobis vobis sunt esse fuit fuerit fuerunt ab
        hoc hæc haec his hiis huius huiusmodi quibus quorum eis eisdem etiam aut autem seu siue sive inter contra sub super
        post ante anno domini domino dominus dominos dominorum presentibus presentes presentium tam tamen prout eidem
        dictis dicti dictorum dictum predictis prefatus prefati prefatis videlicet necnon nostre nostros vestre idem
        quoque igitur ita nisi sic eos illis illorum quicquid apud erga iuxta nullus aliquo aliqua erit eam eum sibi suis
        suos suorum regis rex regi et in per non qui nos est si de que a e ea id quo una""",
    "fr": """les des du le la et pour par avec auec dans que qui nous vous leur leurs sont au aux ledit ledict dudit dudict
        ladite ladicte lesdits lesdicts desdits desdicts un ung une en sur ne pas sans ce ces cette ceste tous tout toutes
        toute nos noz vos voz notre nostre vostre votre il ils ont estre être plus comme mais ou où ses sa son s'il
        seigneurs messieurs roy roi dit dits dict dicts aussi aussy soit ceux ceulx de est a si tant sera seront qu'il
        qu'ils faire fait faict quil quils lon d'icelle iceulx esté été avons auons ayant même mesme se y""",
    "it": """il di che della delle dello dei degli del con per gli li da dal dalla dalle nel nella nelle nell al alla alle
        allo ai agli si non una uno un sono essere loro ogni questo questa questi queste quello quella quelli quali quale
        sua suoi sue suo loro ha hanno sia siano come anco ancora più piu detta detto detti dette signori sig signor ed
        o ne nostri nostro tutti tutte tutto havere hauere haver senza sopra così cosi et in la le e de a""",
    "de": """und vnd vnnd unnd der die das den dem zu zuo ze von vonn mit nit nicht nüt ist vff uff auf uf vf daß dass dz
        für vor bei by sich so wir uns vns vnns üch ihr ir inen ihnen wie als auch ouch ein eine einen einem einer eines
        oder aber doch nach wird werden werde wurde soll sollen sol söllen solle haben habe hat hand han wenn wann dann sy
        sie er es man im jm am zum zur durch sein seine syn sin sei seien sind welche welcher dieser diese diser nur noch
        gegen wegen aus vß uß um vmb umb unser vnser vnsere unsere unsern herren boten eidgenossen orte ort des in kein
        wo nun lassen was vom hiemit kraft krafft bis alle allen andern gemein dessen deren ihre ihren
        je sagt schreibt seite graf bern basel zürich nr absch""",
}
WORDS = {k: frozenset(v.split()) for k, v in _F.items()}
SHARE = Counter(w for s in WORDS.values() for w in s)          # a word of two languages counts half for each
TOKEN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
CUT = re.compile(r"(?<=[.;:!?»«„“”\"()\[\]])\s+|(?=[«„])|(?<=[»“”])|\s+[—–-]\s+|\s*\|\|\s*")
CHUNK = 10


def guess(words: list[str]) -> str | None:
    """Language of one stretch, None where too little speaks for any."""
    sc = dict.fromkeys(WORDS, 0.0)
    for w in words:
        n = SHARE.get(w)
        if n:
            for k, s in WORDS.items():
                if w in s:
                    sc[k] += 1 / n
    (a, x), (_, y) = sorted(sc.items(), key=lambda t: -t[1])[:2]
    distinct = len(WORDS[a].intersection(words))        # «Marquis de la Marthe, Seigneur de …» is a name, not French
    return a if x >= 1.5 and x > 1.4 * y and x >= .1 * len(words) and (a == "de" or distinct >= 3) else None


@lru_cache(maxsize=4096)
def words_by_lang(text: str) -> dict[str, int]:
    """Number of words per language (and under "" where undecided)."""
    out: Counter = Counter()
    buf: list[str] = []

    def flush():
        if buf:
            out[guess(buf) or ""] += len(buf)
            buf.clear()
    for part in CUT.split((text or "").replace(" | ", " ")):
        ws = [w.lower() for w in TOKEN.findall(part)]
        if not ws:
            continue
        if len(ws) >= CHUNK:
            flush()
            for i in range(0, len(ws), 40):                     # no full stops in a charter: at most 40 words at once
                out[guess(ws[i:i + 40]) or ""] += len(ws[i:i + 40])
        else:
            buf += ws
            if len(buf) >= CHUNK:
                flush()
    flush()
    return dict(out)


def languages(texts) -> list[str]:
    """Foreign languages with at least MIN_WORDS words in these texts, the most frequent first."""
    c: Counter = Counter()
    for t in texts:
        c.update(words_by_lang(t))
    return [k for k, n in c.most_common() if k in LANGS and n >= MIN_WORDS]


def dominant(text: str) -> str | None:
    """The foreign language of a whole passage (for its lang attribute): at least four fifths of what was decided."""
    c = words_by_lang(text)
    known = sum(n for k, n in c.items() if k)
    best = max(LANGS, key=lambda k: c.get(k, 0))
    n = c.get(best, 0)
    return best if n >= 6 and n >= .8 * known and n >= .5 * sum(c.values()) else None


SENTENCE = re.compile(r"(?<=[.:;!?“”»)])\s+")


WINDOW = 14


def segments(text: str, atoms=()) -> list[tuple[str | None, str]]:
    """The text in order as (language, stretch): la/fr/it for stretches in that language, None for the rest (German or
    undecided). Cuts fall at sentence ends, in long sentences every WINDOW words (bilingual treaties run on without a
    stop), and never inside one of the atoms (start, end): quotations, superscripts."""
    cuts = [0]
    for end in [*(m.end() for m in SENTENCE.finditer(text)), len(text)]:
        gaps = [m.end() for m in re.finditer(r"\s+", text[cuts[-1]:end])]
        base = cuts[-1]
        cuts += [base + g for g in gaps[WINDOW - 1:-WINDOW // 2:WINDOW]]
        if end > cuts[-1]:
            cuts.append(end)
    cuts = [c for c in cuts if not any(x < c < y for x, y in atoms)]
    runs: list[list] = []
    for x, y in zip(cuts, cuts[1:]):
        k = guess([w.lower() for w in TOKEN.findall(text[x:y])])
        if runs and (k is None or k == runs[-1][0] or runs[-1][0] is None):
            runs[-1][0], runs[-1][1] = runs[-1][0] or k, runs[-1][1] + text[x:y]
        else:
            runs.append([k, text[x:y]])
    out: list[list] = []
    for k, t in runs:
        k = k if k in LANGS and dominant(t) == k else None
        if out and out[-1][0] == k:
            out[-1][1] += t
        else:
            out.append([k, t])
    return [(k, t) for k, t in out]


def piece_texts(r: dict) -> list[str]:
    return ([x["text"] for x in r.get("source") or []] + [x["text"] for x in r.get("items") or []]
            + [x["text"] for x in r.get("articles") or []] + [x["text"] for x in r.get("intro") or []]
            + list(r.get("notes") or []))
