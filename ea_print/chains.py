"""Chains (issue #1, stage 2): matters that come back over the years, as groups of Abschiede on a timeline.

From the document comparison (ea_print.piecelinks): a graph of the strong mutual links (each of the two among the
other's `k` best, default score at least `min_score`), split into communities (Louvain; a community larger than
`max_size` is split again at a finer resolution), loose members pruned (a member needs two links inside its chain, or
one of at least `firm`). A chain needs `min_size` members over at least `min_years` distinct years. Its label: the
register entries most typical of it (frequent inside, rare outside), else the title of its central piece.

Settings in config/piecelinks.toml, section [chains].

  python -m ea_print.chains      # -> out/superindex/chains.jsonl
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from functools import cache

import networkx as nx

from . import config
from .piecelinks import SIGNALS, _jsonl, settings

DEFAULTS = {"k": 10, "min_score": 0.45, "resolution": 6.0, "max_size": 80, "firm": 0.6, "min_size": 3,
            "min_years": 2, "seed": 1, "gap": 20, "bridge": 2}


def chain_settings() -> dict:
    return {**DEFAULTS, **settings().get("chains", {})}


def graph(links: dict[str, list], w: dict, k: int, min_score: float) -> nx.Graph:
    def score(s):
        return sum(w.get(n, 0) * s[i] for i, n in enumerate(SIGNALS))
    top = {a: {b: score(s) for b, *s in v[:k]} for a, v in links.items()}
    g = nx.Graph()
    for a, d in top.items():
        for b, s in d.items():
            if a < b and a in top.get(b, {}) and s >= min_score:
                g.add_edge(a, b, weight=s)
    return g


def communities(g: nx.Graph, resolution: float, max_size: int, seed: int) -> list[set[str]]:
    # numbers instead of ids: a set of strings has another order in every run of Python, and louvain follows it
    ids = sorted(g)
    no = {x: i for i, x in enumerate(ids)}
    edges = sorted((*sorted((no[a], no[b])), d["weight"]) for a, b, d in g.edges(data=True))
    out, todo = [], [(set(range(len(ids))), resolution)]
    while todo:
        nodes, r = todo.pop()
        sub = nx.Graph()
        sub.add_nodes_from(sorted(nodes))
        sub.add_weighted_edges_from(e for e in edges if e[0] in nodes and e[1] in nodes)
        parts = nx.community.louvain_communities(sub, weight="weight", resolution=r, seed=seed)
        for c in parts:
            if len(c) > max_size and len(parts) > 1 and r < resolution * 64:
                todo.append((c, r * 2))
            else:
                out.append({ids[i] for i in c})
    return out


def prune(g: nx.Graph, c: set[str], firm: float) -> set[str]:
    c = set(c)
    while True:
        drop = {x for x in c if (inner := [g[x][y]["weight"] for y in g[x] if y in c]) and
                len(inner) < 2 and max(inner) < firm or not inner}
        if not drop:
            return c
        c -= drop


def label(members: list[str], reg: dict[str, set], df: Counter, n: int, names: dict[str, str],
          fallback: str) -> tuple[str, list]:
    """The register entries typical of the chain: in at least a third of the members (and two), scored by
    count × idf; subjects and places before persons."""
    cnt = Counter(c for m in members for c in reg.get(m.split("#")[0], ()))
    need = max(2, math.ceil(len(members) / 4))
    kind_w = {"sub": 1.0, "pla": 0.9, "org": 0.9, "fam": 0.7, "per": 0.6}
    cand = sorted(((v * math.log(n / df[c]) * kind_w.get(c[:3], .5), c) for c, v in cnt.items()
                   if v >= need and df[c] < n / 40 and c in names and nameable(names[c])), reverse=True)
    terms = [[c, names[c]] for _, c in cand[:4]]
    return (" · ".join(short(t) for _, t in terms[:3]) if terms else fallback), terms


def nameable(t: str) -> bool:
    """A register label that can name a chain: not a sub-heading cut from its entry («zu Freiburg», «von Venedig»,
    «2) Neue Bündnisse», «läumdungen», «(Bern, Forts.)»)."""
    return bool(re.match(r"[A-ZÄÖÜ]\w\w", t)) and "Forts." not in t


def split_gaps(g: nx.Graph, c: set[str], year: dict, gap: int, bridge: int) -> list[set[str]]:
    """Cut a chain where `gap` or more years pass without a piece, unless at least `bridge` links cross the gap:
    a matter that rests for decades and comes back keeps its links over the pause, a stray neighbour does not."""
    ms = sorted((x for x in c if year.get(x)), key=lambda x: (year[x], x))
    parts, cur = [], []
    for i, x in enumerate(ms):
        if cur and year[x] - year[cur[-1]] >= gap:
            before, after = set(cur), set(ms[i:])
            if sum(1 for a in before for b in g[a] if b in after) < bridge:
                parts.append(set(cur))
                cur = []
        cur.append(x)
    parts.append(set(cur))
    return [p for p in parts if p]


STOP = {"Abschied", "Abschieden", "Abschiede", "Ständen", "Stände", "Stücke", "Klosters", "Orten", "Herren",
        "Landvogt", "Landvogts", "Landvögten", "Sache", "Sachen", "Schreiben", "Begehren", "Antwort", "Bericht",
        # the date of the yearly account or a word of every account, not of the matter (issue #10)
        "Michaelis", "Martini", "Johanni", "Abnahme", "Rechnung", "Rechnungen", "Jahrrechnung", "Nidwalden", "Obwalden",
        "Unterwalden", "Schwyz", "Glarus", "Lucern", "Zürich", "Bern", "Freiburg", "Solothurn", "Basel",
        "Bezüglich", "Wiederholung", "Beschlusses", "Beschluß", "Verschiedenen", "Einnahme", "Ausgabe", "Ville",
        "Grand", "Städten", "Betreffend", "Ansehung"}


@cache
def article_words() -> tuple[dict[str, tuple], Counter]:
    """Herrschaft articles: id -> (sub-topic, set of nouns of the text), and the document frequency of the nouns."""
    out, df = {}, Counter()
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for r in _jsonl(path):
            for a in r.get("articles") or []:
                words = set(re.findall(r"\b[A-ZÄÖÜ][a-zäöüß]{4,}\b", a.get("text") or ""))
                out[f'{r["id"]}#art-{a["no"]}'] = (a.get("sub"), words)
                df.update(words)
    return out, df


def article_label(members: list[str], base: str) -> str:
    """A chain of Herrschaft articles: the heading of its central article, then its own sub-topic or the two nouns
    most typical of its texts («Grandson, Amtsrechnung · Bodenzinse · Mühle»)."""
    arts, df = article_words()
    n = max(len(arts), 1)
    got = [arts[m] for m in members if m in arts]
    sub = Counter(s for s, _ in got if s).most_common(1)
    if sub and sub[0][1] * 3 >= len(got):
        return f"{base} · {short(sub[0][0], 40)}"
    cnt = Counter(w for _, ws in got for w in ws)
    need = max(2, math.ceil(len(got) * .4))
    low = base.lower()
    kw = sorted(((v * math.log(n / df[w]), w) for w, v in cnt.items()
                 if v >= need and df[w] < n / 60 and w.lower() not in low and w not in STOP), reverse=True)
    return " · ".join([base] + [w for _, w in kw[:2]])


def short(t: str, n: int = 60) -> str:
    """A register label or heading cut before its explanation: «Neutralität der Eidgenossenschaft …»."""
    for sep in (" [", " (", ";", ": "):
        if sep in t[3:]:
            t = t[:t.index(sep, 3)]
    t = re.sub(r"\s*\*\)|\s*ϑ\.", "", t).strip(" .,;:„“")
    seg = [x for x in t.split(", ") if not re.fullmatch(r"1[2-8]\d\d", x)]   # «…, 1792» (a year as rubric)
    t = ", ".join(x for i, x in enumerate(seg) if x not in seg[:i])  # «Orbe …, Orbe …» from heading and title
    return t if len(t) <= n else t[:n - 2].rsplit(" ", 1)[0] + " …"


def centre_title(pid: str, titles: dict, docs: dict) -> str:
    """The chain's central piece by its own title: an article's heading, else the piece title (without number)."""
    if "#" in pid:
        t = titles.get(pid, (pid,))[0]
        t = t.rsplit(" (", 1)[0] if t.endswith(")") else t
    else:
        t = (docs.get(pid) or {}).get("title") or pid
    return short(t, 90)


def chain_id(ch: dict) -> str:
    """A stable name for the page k/kette/<id>.html: from the central piece, not from the place in the list."""
    import hashlib
    return "k-" + hashlib.sha1(ch["centre"].encode()).hexdigest()[:8]


@cache
def article_rubric() -> dict[str, tuple]:
    """Herrschaft article -> (section, topic, sub): the rubric it is printed under."""
    out = {}
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for r in _jsonl(path):
            for a in r.get("articles") or []:
                out[f'{r["id"]}#art-{a["no"]}'] = ((r.get("section") or "").rstrip(". *)"), a.get("topic"), a.get("sub"))
    return out


def same_names(chains: list[dict]) -> tuple[list[dict], int, int]:
    """Chains with the same name (issue #10). Of the same rubric and with a specific name (a sub-topic or typical
    words: «Grandson, Amtsrechnung», «Orbe …, Amtsrechnung», «… · Banditen»), they are one matter cut by a pause:
    merged. Others («Bellenz …, Riviera»: only the lordship) get a word of their own, else their years."""
    rub = article_rubric()
    arts, _ = article_words()
    groups = defaultdict(list)
    for ch in chains:
        groups[ch["label"]].append(ch)
    out, merged, named = [], 0, 0
    for lab, chs in groups.items():
        if len(chs) == 1:
            out += chs
            continue
        by_rubric = defaultdict(list)
        for ch in chs:
            keys = Counter(rub.get(m) for m, _ in ch["members"] if m in rub)
            key = keys.most_common(1)[0][0] if keys else None
            specific = key is not None and (" · " in lab or key[2])
            by_rubric[key if specific else id(ch)].append(ch)
        rest = []
        for grp in by_rubric.values():
            if len(grp) == 1:
                rest += grp
                continue
            big = max(grp, key=lambda c: len(c["members"]))
            members = sorted({tuple(m) for c in grp for m in c["members"]}, key=lambda m: (m[1] or 0, m[0]))
            yrs = [y for _, y in members if y]
            rest.append({**big, "years": [min(yrs), max(yrs)], "members": [list(m) for m in members]})
            merged += len(grp) - 1
        if len(rest) > 1:
            for ch in rest:
                own = Counter(w for m, _ in ch["members"] for w in (arts.get(m) or (None, set()))[1])
                other = {w for c in rest if c is not ch for m, _ in c["members"] for w in (arts.get(m) or (None, set()))[1]}
                low = lab.lower()
                cand = [w for w, k in sorted(own.items(), key=lambda t: (-t[1], t[0])) if w not in other and w not in STOP and w.lower() not in low
                        and k * 2 >= len(ch["members"])]
                ch["label"] = f"{lab} · {cand[0]}" if cand else f'{lab} ({ch["years"][0]}–{ch["years"][1]})'
                named += 1
        out += rest
    return out, merged, named


def main():
    cs = chain_settings()
    w = settings().get("weights", {})
    p = config.OUT_DIR / "superindex" / "piecelinks.jsonl"
    links = {x["id"]: x["links"] for x in map(json.loads, p.open())}
    g = graph(links, w, cs["k"], cs["min_score"])
    from .piecelinks import _titles
    titles = _titles()
    docs = {d["id"]: d for d in _jsonl(config.OUT_DIR / "superindex" / "documents.jsonl")}
    reg = {pid: {c for cs_ in (d.get("register") or {}).values() for c in cs_} for pid, d in docs.items()}
    df = Counter(c for s in reg.values() for c in s)
    names = {}
    for t in ("subjects", "places", "orgs", "families", "persons"):
        for x in _jsonl(config.OUT_DIR / "superindex" / f"{t}.jsonl"):
            names[x["id"]] = x["label"]
    chains = []
    year = {x: v[1] for x, v in titles.items()}
    parts = [p for c in communities(g, cs["resolution"], cs["max_size"], cs["seed"])
             for p in split_gaps(g, prune(g, c, cs["firm"]), year, cs["gap"], cs["bridge"])]
    for c in parts:
        c = prune(g, c, cs["firm"])
        yrs = {titles.get(x, ("", None))[1] for x in c} - {None}
        if len(c) < cs["min_size"] or len(yrs) < cs["min_years"]:
            continue
        sub = g.subgraph(c)
        centre = max(sorted(c), key=lambda x: round(sum(sorted(d["weight"] for d in sub[x].values())), 9))
        members = sorted(c, key=lambda x: (titles.get(x, ("", 0))[1] or 0, x))
        lab, terms = label(members, reg, df, len(docs), names, centre_title(centre, titles, docs))
        if sum("#" in x for x in members) * 2 > len(members):  # Herrschaft articles: the register is the section's
            lab = article_label(members, centre_title(centre, titles, docs))
        chains.append({"label": lab, "terms": terms, "centre": centre, "years": [min(yrs), max(yrs)],
                       "members": [[x, titles.get(x, ("", None))[1]] for x in members]})
    chains, merged, named = same_names(chains)
    chains.sort(key=lambda x: (x["years"][0], x["years"][1], x["label"]))
    out = config.OUT_DIR / "superindex" / "chains.jsonl"
    with out.open("w") as fh:
        for ch in chains:
            fh.write(json.dumps({"id": chain_id(ch), **ch}, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"chains: same name: {merged} merged into a longer chain, {named} told apart")
    span = Counter(min((c["years"][1] - c["years"][0]) // 10 * 10, 100) for c in chains)
    print(f"chains: {len(chains)} chains, {sum(len(c['members']) for c in chains)} pieces "
          f"(graph {g.number_of_nodes()} nodes, {g.number_of_edges()} edges); span in years {sorted(span.items())}")


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------- site: k/ketten.html, k/kette/<id>.html, piece pages

@cache
def _chains() -> list[dict]:
    p = config.OUT_DIR / "superindex" / "chains.jsonl"
    return [json.loads(x) for x in p.open()] if p.exists() else []


@cache
def _by_piece() -> dict[str, list[dict]]:
    out = defaultdict(list)
    for ch in _chains():
        for m, _ in ch["members"]:
            if ch not in out[m.split("#")[0]]:
                out[m.split("#")[0]].append(ch)
    return out


def timeline(ch: dict, up: str, mark: str | None = None, w: int = 760, small: bool = False) -> str:
    """The members on a time axis, one dot each (stacked within a year), linked to their pages; `mark` (a piece id)
    is drawn in the accent colour."""
    from html import escape as e
    from .piecelinks import _titles
    from .site_register import piece_href
    titles = _titles()
    lo, hi = ch["years"]
    if hi - lo < 4:
        lo, hi = lo - 2, hi + 2
    pad, r = 14, (3.5 if small else 5)
    x = lambda y: pad + (y - lo) / max(hi - lo, 1) * (w - 2 * pad)
    stack = Counter()
    dots, top = [], 0
    for m, y in ch["members"]:
        if y is None:
            continue
        stack[y] += 1
        k = stack[y]
        top = max(top, k)
        on = mark and m.split("#")[0] == mark
        lab = titles.get(m, (m,))[0]
        dots.append((x(y), k, on, f'<a href="{e(piece_href(m, up))}"><title>{y}: {e(lab[:160])}</title>'))
    step = 2 * r + 1.5
    base = 10 + min(top, 12 if small else 40) * step
    h = base + 18
    out = []
    for cx, k, on, a in dots:
        cy = base - (min(k, 40) - .5) * step
        out.append(f'{a}<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}"{' class="on"' if on else ""}/></a>')
    span = hi - lo
    tick = next(t for t in (1, 2, 5, 10, 25, 50, 100) if span / t <= 10)
    ticks = "".join(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{base}" y2="{base + 4}"/>'
                    f'<text x="{x(t):.1f}" y="{base + 15}">{t}</text>'
                    for t in range((lo + tick - 1) // tick * tick, hi + 1, tick))
    return (f'<svg class="timeline{" small" if small else ""}" viewBox="0 0 {w} {h:.0f}" role="img" '
            f'aria-label="Zeitlinie der Kette {e(ch["label"])}"><line class="axis" x1="{pad}" x2="{w - pad}" '
            f'y1="{base}" y2="{base}"/>{ticks}{"".join(out)}</svg>')


def chain_section(pid: str) -> str:
    """On a piece page (depth 3): the chains the piece belongs to, with their timeline and the neighbours in time."""
    from html import escape as e
    from .piecelinks import _titles
    from .site_register import piece_href
    chs = _by_piece().get(pid)
    if not chs:
        return ""
    titles = _titles()
    parts = []
    for ch in chs[:3]:
        ms = [m for m, _ in ch["members"]]
        i = next(j for j, m in enumerate(ms) if m.split("#")[0] == pid)
        j = max(k for k, m in enumerate(ms) if m.split("#")[0] == pid)
        def nb(m, word):
            lab, y = titles.get(m, (m, None))
            return f'{word}: <a href="{e(piece_href(m, "../../../"))}">{e(lab[:90])}</a>{f" ({y})" if y else ""}'
        nav = " · ".join(x for x in (nb(ms[i - 1], "früher") if i > 0 else "",
                                     nb(ms[j + 1], "später") if j + 1 < len(ms) else "") if x)
        parts.append(f'<p><a href="../../../k/kette/{ch["id"]}.html"><b>{e(ch["label"])}</b></a> '
                     f'<span class="meta">{ch["years"][0]}–{ch["years"][1]} · {len(ms)} Stücke</span></p>'
                     f'{timeline(ch, "../../../", pid, small=True)}<p class="meta">{nav}</p>')
    return (f'<section class="related chain"><h2>Kette{"n" if len(chs) > 1 else ""}</h2>{"".join(parts)}'
            f'<p class="meta"><a href="../../../k/ketten.html">Alle Ketten</a></p></section>')


def build(out, page, write) -> dict:
    from html import escape as e
    from .piecelinks import _titles
    from .site_map import _spark
    from .site_register import piece_href
    chs = _chains()
    if not chs:
        return {}
    titles = _titles()
    rows = []
    for ch in chs:
        ms = ch["members"]
        n_y = len({y for _, y in ms if y})
        dec = Counter(y // 10 * 10 for _, y in ms if y)
        rows.append(f'<tr><td><a href="kette/{ch["id"]}.html">{e(ch["label"])}</a></td>'
                    f'<td data-v="{ch["years"][0]}">{ch["years"][0]}–{ch["years"][1]}</td>'
                    f'<td class="num">{ch["years"][1] - ch["years"][0]}</td><td class="num">{n_y}</td>'
                    f'<td class="num">{len(ms)}</td><td>{_spark(dec)}</td></tr>')
        items, last = [], None
        for m, y in ms:
            lab, _ = titles.get(m, (m, None))
            if y != last:
                items.append(f'</ul><h3>{y or "ohne Jahr"}</h3><ul class="chain">')
                last = y
            items.append(f'<li><a href="{e(piece_href(m, "../../"))}">{e(lab[:200])}</a></li>')
        terms = "".join(f'<li>{e(t)}</li>' for _, t in ch["terms"])
        body = (f'<h1>{e(ch["label"])}</h1><p class="meta">{ch["years"][0]}–{ch["years"][1]} · {len(ms)} Stücke in '
                f'{n_y} Jahren</p>{timeline(ch, "../../", ch["centre"].split("#")[0])}'
                f'<p class="meta">Der rote Punkt ist das zentrale Stück der Kette. Jeder Punkt führt zum Stück.</p>'
                + (f'<p>Typische Registereinträge:</p><ul class="terms">{terms}</ul>' if terms else "")
                + "".join(items)[len("</ul>"):] + "</ul>")
        write(out / "k" / "kette" / f'{ch["id"]}.html',
              page(ch["label"], body, 2, [("Ketten", "k/ketten.html"), (ch["label"][:60], "")]))
    n_pieces = len({m.split("#")[0] for ch in chs for m, _ in ch["members"]})
    body = (f'<h1>Ketten</h1><p>{len(chs)} Gegenstände, die über mehrere Jahre wiederkehren, mit '
            f'{sum(len(c["members"]) for c in chs)} Abschieden und Herrschaftsartikeln (auf {n_pieces} Stückseiten). Eine Kette fasst Abschiede und Herrschaftsartikel zusammen, die einander gegenseitig '
            f'zu den nächsten Verwandten zählen (Referat, Register, Gesandte, Zeit, Ort und Verweise, siehe «Verwandte '
            f'Abschiede» auf den Stückseiten). Benannt ist sie nach den Registereinträgen, die in ihr häufig und sonst '
            f'selten sind, bei Herrschaftsartikeln nach dem Artikel in ihrer Mitte. Maschinell gebildet: Ketten können '
            f'zusammengehörige Stücke trennen oder fremde aufnehmen.</p>'
            f'<p class="meta">Die Spalten lassen sich durch Klick sortieren.</p>'
            f'<table class="sortable" id="ktab"><thead><tr><th>Kette</th><th>Zeitraum</th><th>Spanne (Jahre)</th>'
            f'<th>Jahrgänge</th><th>Stücke</th><th>je Jahrzehnt</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')
    write(out / "k" / "ketten.html", page("Ketten", body, 1, [("Ketten", "")]))
    return {"chains": len(chs), "pieces": n_pieces}
