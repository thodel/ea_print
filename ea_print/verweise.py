"""References: inside the EA, and from the SSRQ print volumes to the EA.

Inside the EA (from out/split, ea_print.segment.link_all):
  verweis   an Abschied points to the Herrschaft part ("Man sehe das Verhandelte im Abschnitte Herrschaftsangelegenheiten",
            "(S. u. Baden.)", item kind "verweis", target) or names it in its envoy list (xrefs)
  absch     a Herrschaft article names the Abschied it was negotiated at ("Absch. Nr. 10 qq")
SSRQ -> EA: every place cited on the published SSRQ piece pages (~/Repos/ssrq_print_pages, EA_SSRQ_PAGES), read and
  resolved by ea_print.ssrq_zitate. Level: stueck | seite | band | unklar.

Output: out/verweise/{intern,ssrq}.jsonl, out/verweise/rueckverweise.json (EA piece -> the SSRQ pieces citing it, for the
        later note on the piece page: site_extra.cited_section)

  python -m ea_print.verweise
"""
from __future__ import annotations

import html
import json
import os
import re
from collections import Counter
from pathlib import Path

from . import config
from .ssrq_zitate import NUMBERED, Finder, citations, text_of
from .superindex import jsonl

SSRQ_PAGES = Path(os.environ.get("EA_SSRQ_PAGES", "~/Repos/ssrq_print_pages")).expanduser()
SSRQ_URL = "https://thodel.github.io/ssrq_print_pages/"
OUT = config.OUT_DIR / "verweise"

TITLE = re.compile(r"<title>(.*?)</title>", re.S)
H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)


CRUMBS = re.compile(r'<p class="crumbs">(.*?)</p>', re.S)
NO = re.compile(r'<span class="no">.*?</span>', re.S)
KICKER = re.compile(r'<p class="kicker">(.*?)</p>', re.S)


def words(h: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h))).strip()


def page_head(txt: str) -> tuple[str, str]:
    """(«BE I/4.1, Nr. 186n», title) of a built SSRQ page."""
    c = CRUMBS.search(txt)
    label = ", ".join(x.strip() for x in words(c.group(1)).split("›")[1:]) if c else ""
    h = (H1.search(txt) or TITLE.search(txt)).group(1)
    title = words(NO.sub("", h))
    if not title and (k := KICKER.search(txt)):              # an introduction has its number only: «Text des Herausgebers · …»
        title = words(k.group(1))
    return label, title


def printed_pages() -> dict[str, dict[int, str]]:
    """Per volume: page index (0-based, as in p.html#i) -> printed page, of the pages with edited text."""
    out = {}
    for f in sorted(config.STRUCTURE_DIR.glob("*.json")):
        out[f.stem] = {p["pdf"]: int(p["printed"]) for p in json.loads(f.read_text()).get("page_map") or []
                       if str(p.get("printed") or "").isdigit() and p["kind"] not in ("front", "cover", "register", "corrigenda")}
    return out


def ssrq_citations(finder: Finder) -> list[dict]:
    out = []
    for f in sorted((SSRQ_PAGES / "v").glob("*/d/*.html")):
        txt = f.read_text(errors="ignore")
        if not re.search(r"bsch|E\.? ?A", txt):
            continue
        vol = f.parent.parent.name
        found = citations(text_of(txt), vol.startswith(NUMBERED))
        label, title = page_head(txt) if found else ("", "")
        seen = set()
        for c in found:
            x = finder.find(c)
            for y in filter(None, (x, finder.also(c, x))):
                key = (c["raw"], y["piece"], y["anchor"])
                if key in seen:
                    continue
                seen.add(key)
                out.append({"ssrq_volume": vol, "ssrq_page": f"v/{vol}/d/{f.name}", "ssrq_label": label, "ssrq_title": title,
                            "raw": c["raw"], "band": int(c["vols"][0].split("_")[1]),
                            **{k: c.get(k) for k in ("page", "nr", "let", "art", "beil")}, **y})
    return out


def natural(s: str) -> list:
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.findall(r"\d+|\D+", s)]


def rueckverweise(rows: list[dict]) -> dict[str, dict]:
    """{piece: {"stueck": [...], "seite": [...]}}: one row per citing SSRQ piece and cited place (anchor). «seite»: the
    citation names only a page on which this piece stands, or a number that does not fit the page."""
    out: dict[str, dict] = {}
    for x in rows:
        sure = bool(x["piece"])
        for pid in [x["piece"]] if sure else x["pieces"] if x["level"] == "seite" else []:
            kind = out.setdefault(pid, {"stueck": {}, "seite": {}})["stueck" if sure else "seite"]
            r = kind.setdefault((x["ssrq_page"], x["anchor"] if sure else None),
                                {"page": x["ssrq_page"], "label": x["ssrq_label"], "title": x["ssrq_title"], "raw": [],
                                 "anchor": x["anchor"] if sure else None})
            if x["raw"] not in r["raw"]:
                r["raw"].append(x["raw"])
    for v in out.values():
        cited = {p for p, _ in v["stueck"]}
        v["seite"] = {k: r for k, r in v["seite"].items() if k[0] not in cited}      # certain elsewhere on the same SSRQ page
        for k in ("stueck", "seite"):
            v[k] = sorted(v[k].values(), key=lambda r: (natural(r["anchor"] or ""), natural(r["label"]), r["page"]))
    return {p: v for p, v in out.items() if v["stueck"] or v["seite"]}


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
    if not (SSRQ_PAGES / "v").exists():
        raise SystemExit(f"no SSRQ pages in {SSRQ_PAGES} (EA_SSRQ_PAGES): the back references would be lost")
    inn = internal()
    pieces = [r for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")) for r in jsonl(path)]
    ss = ssrq_citations(Finder(pieces, printed_pages()))
    for name, rows in (("intern", inn), ("ssrq", ss)):
        with (OUT / f"{name}.jsonl").open("w") as fh:
            for x in rows:
                fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    back = rueckverweise(ss)
    (OUT / "rueckverweise.json").write_text(json.dumps(back, ensure_ascii=False))
    lv = Counter(x["level"] for x in ss)
    print(f"verweise: intern {len(inn)} ({sum(1 for x in inn if x['to'])} aufgelöst); SSRQ -> EA {len(ss)} {dict(lv)}; "
          f"Rückverweise: {sum(1 for v in back.values() if v['stueck'])} Stücke sicher, "
          f"{sum(1 for v in back.values() if not v['stueck'])} nur über die Seite")


if __name__ == "__main__":
    main()
