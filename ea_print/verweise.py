"""References: inside the EA, and from the SSRQ print volumes to the EA.

Inside the EA (from out/split, ea_print.segment.link_all):
  verweis   an Abschied points to the Herrschaft part ("Man sehe das Verhandelte im Abschnitte Herrschaftsangelegenheiten",
            "(S. u. Baden.)", item kind "verweis", target) or names it in its envoy list (xrefs)
  absch     a Herrschaft article names the Abschied it was negotiated at ("Absch. Nr. 10 qq")
SSRQ -> EA: every citation of the Abschiede on the published SSRQ piece pages (~/Repos/ssrq_print_pages,
  EA_SSRQ_PAGES), e.g. "Eidg. Absch. IV Abt. 1 c 224 Nr 116 t", "EA VI/1a, Nr. 85q, S. 138", "Absch. III 1 S. 758",
  resolved to the volume (Band + Abtheilung; for the parts with running pagination the page decides), the page and,
  where possible, the piece (Nr., Art., Beil.). Level: stueck | seite | band.

Output: out/verweise/{intern,ssrq}.jsonl, out/verweise/by_piece.json (EA piece -> SSRQ pages citing it)

  python -m ea_print.verweise
"""
from __future__ import annotations

import html
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import config
from .superindex import Resolver, jsonl

SSRQ_PAGES = Path(os.environ.get("EA_SSRQ_PAGES", "~/Repos/ssrq_print_pages")).expanduser()
SSRQ_URL = "https://thodel.github.io/ssrq_print_pages/"
OUT = config.OUT_DIR / "verweise"

CITE = re.compile(r"(?:Eidg(?:en(?:ö|oe)ss)?\.?\s*Absch(?:iede)?\.?|(?<![\w.])Absch\.|(?<![\w.])EA)\s+"
                  r"(?P<band>VIII|VII|VI|V|IV|III|II|I)(?![\w])\.?(?P<rest>[^<\n]{0,70})")
ABT = re.compile(r"^\s*(?:,\s*)?(?:Abt(?:h(?:eilung)?)?\.?\s*|/\s*)?(?P<abt>[12]|II|I)(?![\d])\s*\.?\s*(?P<sub>[a-eA-B])?(?![\w])")
PAGE = re.compile(r"(?:S\.\s*|^[\s,.]*|\.\s?)(?P<p>\d{1,4})(?:\s*(?:f\.|ff\.))?")
NR = re.compile(r"\bN(?:r|o|°)?\.?\s*(?P<n>\d{1,4})\s*(?P<l>[a-z]{1,2}\b)?")
ART = re.compile(r"\bArt\.\s*(?P<a>\d{1,4})")
BEIL = re.compile(r"\bBeil(?:age)?\.?\s*(?:Nr\.?\s*)?(?P<b>\d{1,3})")
NO_ABT = re.compile(r"^\s*,?\s*(?:Abt(?:h(?:eilung)?)?\.?\s*|/\s*)?(?:1|I)\s*[.,]?(?=\s*(?:N(?:r|o|°)\.?\s*\d|S\.|[.,]\s*\d))")
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}


def target_volumes(band: int, abt: str | None, sub: str | None) -> list[str] | None:
    """The volume ids a citation can mean; the page decides between the parts of a running pagination."""
    a = {"I": "1", "II": "2"}.get(abt or "", abt)
    if band in (1, 2):
        return [f"EA_{band}"]
    if band == 8:
        return ["EA_8"]
    if band == 3:
        return [f"EA_3_{a}"] if a else ["EA_3_1", "EA_3_2"]
    if band == 4:
        if a == "1":
            return [f"EA_4_1{sub.lower()}"] if sub and sub.lower() in "abcde" else None
        return ["EA_4_2_I", "EA_4_2_II"] if a == "2" else None
    if band in (5, 6):
        if not a:
            return None
        return [f"EA_{band}_{a}_I", f"EA_{band}_{a}_II"]
    if band == 7:
        return [f"EA_7_{a}"] if a else None
    return None


class Volumes:
    """Per citable volume group: printed page -> slots (ea_print.superindex.Resolver), piece number -> piece id."""

    def __init__(self):
        self.res: dict[str, Resolver] = {}
        self.byno: dict[str, dict[tuple, str]] = defaultdict(dict)
        self.arts: dict[str, set] = defaultdict(set)
        self.no_of: dict[str, int] = {}
        for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
            for r in jsonl(path):
                if r["no"] is not None:
                    self.no_of[r["id"]] = r["no"]
                    self.byno[r["volume"]].setdefault((r["part"], r["no"]), r["id"])
                for a in r.get("articles") or []:
                    self.arts[r["id"]].update(range(a["no"], a.get("to", a["no"]) + 1))

    def resolver(self, vols: list[str]) -> Resolver:
        key = vols[-1]
        if key not in self.res:
            self.res[key] = Resolver(key)   # an _II id covers both parts
        return self.res[key]

    def resolve(self, vols: list[str], page: int | None, nr: int | None, art: int | None, beil: int | None) -> dict:
        out = {"volume": vols[0], "piece": None, "anchor": None, "pb": None, "level": "band"}
        if page:
            slots = self.resolver(vols).pages.get(str(page), [])
            slots = [s for s in slots if s["volume"] in vols]
            if slots:
                s = slots[0]
                out.update(volume=s["volume"], pb=s["pb"], level="seite")
                cands = s["pieces"]
                pick = None
                if nr:   # the number of the piece on that page, in whatever part (Bd. 1: Anhang regests)
                    pick = next((p for p in cands if self.no_of.get(p) == nr and "-B" not in p), None)
                if beil and not pick:
                    pick = next((p for p in cands if self.byno[s["volume"]].get(("beilagen", beil)) == p), None)
                if art and not pick:
                    pick = next((p for p in cands if art in self.arts.get(p, ())), None)
                    if pick:
                        out["anchor"] = f"art-{art}"
                if not pick and len(cands) == 1:
                    pick = cands[0]
                if pick:
                    out.update(piece=pick, level="stueck")
                return out
        for v in vols:   # no page or page unknown: the number alone
            pid = self.byno[v].get(("beilagen", beil)) if beil else self.byno[v].get(("edition", nr)) if nr else None
            if pid:
                out.update(volume=v, piece=pid, level="stueck")
                return out
        return out


def parse(raw_band: str, rest: str) -> dict:
    band = ROMAN[raw_band]
    abt = sub = None
    r = re.split(r"[;()–—]", rest)[0]   # one citation: up to the next separator
    if band in (3, 4, 5, 6, 7):
        m = ABT.match(r)
        if m:
            abt, sub, r = m["abt"], m["sub"], r[m.end():]
    elif (m := NO_ABT.match(r)):
        r = r[m.end():]   # Bd. I, II, VIII have no Abtheilung: "II 1 Nr 2", "II Abt. 1 . 539" — the 1 is no page
    page = None
    m = PAGE.search(r)
    nrm = NR.search(r)
    if m and not (nrm and nrm.start() < m.start() and "S." not in r[:nrm.start()] and m.start() > nrm.end() and "S." not in r):
        page = int(m["p"])
    if m and nrm and m.start() >= nrm.start() and "S." not in r:
        page = None   # "II 1 Nr 2": 1 is the page only when it comes before Nr
        mm = re.match(r"^[\s,.]*(\d{1,4})", r)
        page = int(mm.group(1)) if mm else None
    if (ms := re.search(r"\bS\.\s*(\d{1,4})", r)):
        page = int(ms.group(1))   # an explicit "S. 1402" wins over a leading part number ("EA V 2, 1 S. 1402")
    art = ART.search(r)
    beil = BEIL.search(r)
    return {"band": band, "abt": abt, "sub": sub, "page": page, "nr": int(nrm["n"]) if nrm else None,
            "nr_letter": nrm["l"] if nrm else None, "art": int(art["a"]) if art else None,
            "beil": int(beil["b"]) if beil else None}


TITLE = re.compile(r"<title>(.*?)</title>", re.S)
H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)


def ssrq_citations(V: Volumes) -> list[dict]:
    out = []
    if not (SSRQ_PAGES / "v").exists():
        return out
    for f in sorted((SSRQ_PAGES / "v").glob("*/d/*.html")):
        txt = f.read_text(errors="ignore")
        if "Absch" not in txt and "EA " not in txt:
            continue
        body = re.sub(r"<script.*?</script>|<[^>]+ (?:data-[a-z]+)=\"[^\"]*\"", " ", txt, flags=re.S)
        plain = html.unescape(re.sub(r"<[^>]+>", " ", body))
        plain = re.sub(r"[ \t]+", " ", plain)
        plain = re.sub(r"(Absch(?:iede)?\.?|EA)\s+I\s?V\b", r"\1 IV", plain)   # OCR «I V» for IV
        title = html.unescape(re.sub(r"<[^>]+>", "", (H1.search(txt) or TITLE.search(txt)).group(1))).strip()
        seen = set()
        for m in CITE.finditer(plain):
            raw = (m.group(0)).strip()
            raw = re.split(r"(?<=\d)[).;]\s|\s[–—]\s", raw)[0].strip(" ,;")
            if raw in seen:
                continue
            seen.add(raw)
            p = parse(m["band"], m["rest"])
            vols = target_volumes(p["band"], p["abt"], p["sub"])
            res = V.resolve(vols, p["page"], p["nr"], p["art"], p["beil"]) if vols else \
                {"volume": None, "piece": None, "anchor": None, "pb": None, "level": "unklar"}
            vol = f.parent.parent.name
            out.append({"ssrq_volume": vol, "ssrq_page": f"v/{vol}/d/{f.name}", "ssrq_title": title[:200], "raw": raw,
                        **{k: p[k] for k in ("band", "abt", "sub", "page", "nr", "art", "beil")}, **res})
    return out


def internal() -> list[dict]:
    out = []
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for r in jsonl(path):
            for i in r.get("items") or []:
                tg = i.get("target")
                if tg:
                    out.append({"kind": "verweis", "from": r["id"], "from_volume": r["volume"], "to": tg.get("piece"),
                                "to_volume": tg.get("volume"), "anchor": f"art-{tg['art']}" if tg.get("art") and not tg.get("no_article") else None,
                                "label": f"{i.get('sig') or ''} {tg.get('herrschaft') or ''}".strip()})
            for tg in r.get("xrefs") or []:
                out.append({"kind": "verweis", "from": r["id"], "from_volume": r["volume"], "to": tg.get("piece"),
                            "to_volume": tg.get("volume"), "anchor": f"art-{tg['art']}" if tg.get("art") and not tg.get("no_article") else None,
                            "label": tg.get("herrschaft") or ""})
            for a in r.get("articles") or []:
                for x in a.get("absch") or []:
                    out.append({"kind": "absch", "from": f"{r['id']}#art-{a['no']}", "from_volume": r["volume"],
                                "to": x.get("piece"), "to_volume": (x.get("piece") or "").split("-")[0] or None,
                                "anchor": None, "label": f"Abschied Nr. {x['no']}{' ' + x['sig'] if x.get('sig') else ''}"})
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    V = Volumes()
    inn = internal()
    ss = ssrq_citations(V)
    for name, rows in (("intern", inn), ("ssrq", ss)):
        with (OUT / f"{name}.jsonl").open("w") as fh:
            for x in rows:
                fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    by_piece = defaultdict(list)
    for x in ss:
        if x["piece"]:
            by_piece[x["piece"]].append([x["ssrq_page"], x["ssrq_title"], x["raw"], x["anchor"]])
    (OUT / "by_piece.json").write_text(json.dumps(by_piece, ensure_ascii=False))
    lv = Counter(x["level"] for x in ss)
    print(f"verweise: intern {len(inn)} ({sum(1 for x in inn if x['to'])} aufgelöst); SSRQ -> EA {len(ss)} {dict(lv)}")


if __name__ == "__main__":
    main()
