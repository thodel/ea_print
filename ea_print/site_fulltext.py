"""Index der freien Suche für den Browser (docs/PLAN_suche.md, Schritt 4): s/volltext/

Einheiten (Punkte, Abschiede ohne Punkte/Beilagen/Anhang/Herrschaftsartikel, Aktenstück-Abschnitte) sind nach Band
geordnet; Einheit k hat in allen Dateien die Nummer k.

  meta.json           n, dims, model, prompt, vols [[Band, erste Einheit, Anzahl]], N, avgdl, k1, b, stop (Wörter,
                      die die Lexik übergeht: Stoppliste und df > 20 %)
  vec-<Band>.bin      embeddinggemma-300m, auf 256 Dim. gekürzt und neu normiert, int8 je Zeile: zuerst Anzahl ×
                      float32 Skala, dann Anzahl × 256 int8. Kosinus = Skala · (q · v).
  units.bin           je Einheit uint16 Länge (Wörter, für BM25), dann je Einheit int16 Jahr (0 = ohne)
  sprachen.bin        je Einheit uint8: Bit 0 Latein, 1 Französisch, 2 Italienisch (ea_print.lang)
  staende.bin         je Einheit uint32: Bit i = meta.staende[i] war mit Gesandten vertreten (0 = keine Liste)
  ix/<xy>.json        Wort -> [Byte-Anfang, Länge, df] in ix/<xy>.bin, nach den ersten zwei Buchstaben
  ix/<xy>.bin         je Wort: Folge von (varint Abstand zur vorigen Einheit, uint8 Häufigkeit ≤ 255)
  txt-<Band>.json     {"d": {Abschied: [Bezeichnung, Jahr, Link]}, "u": [[Abschied, Anker, Ausschnitt], …]}

Wörter wie `superindex.norm`, Stoppliste wie `suchvergleich.STOP`. Fragen im Browser: «task: search result |
query: » + Text, Vektor auf 256 kürzen und normieren.
"""
from __future__ import annotations

import gzip
import json
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import cache
from itertools import groupby
from pathlib import Path

import numpy as np

from . import config
from .lang import LANG_DE, LANGS, MIN_WORDS, languages
from .ocr import fs_fix
from .segment import date_fixes
from .suchvergleich import SETS, STOP, doc, tokens

SRC = config.OUT_DIR / "suche"
DIMS, MODEL = 256, "gemma"
EXCERPT = 240
DF_MAX = 0.2
K1, B = 1.5, 0.75
PROMPT = "task: search result | query: "
HF_MODEL = "onnx-community/embeddinggemma-300m-ONNX"


def vol(uid: str) -> str:
    return uid.split("-", 1)[0]


def _varint(n: int, out: bytearray) -> None:
    while n >= 0x80:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)


def quantise(X: np.ndarray, dims: int = DIMS) -> tuple[np.ndarray, np.ndarray]:
    X = X[:, :dims].astype(np.float32)
    X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-12
    sc = (np.abs(X).max(1) / 127).astype(np.float32)
    sc[sc == 0] = 1
    return np.round(X / sc[:, None]).astype(np.int8), sc


QW_DIMS = 384


def qwen_vectors(ids: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """«Mehr davon» (step 6): the qwen-4b vectors of #1 (punkt.npy + referat.npy), projected without centring onto
    QW_DIMS dimensions, int8, in the order of `ids`; units without a qwen vector (Aktenstücke) get zeros, scale 0."""
    from .embed import reduce
    E = config.OUT_DIR / "embed"
    qids = [r["id"] for f in ("punkt.json", "referat.json") for r in json.loads((E / f).read_text())]
    X = np.vstack([np.load(E / "punkt.npy"), np.load(E / "referat.npy")]).astype(np.float32)
    X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-12
    Y = reduce(X, QW_DIMS, center=False)
    q8, sc = quantise(Y, QW_DIMS)
    pos = {u: i for i, u in enumerate(qids)}
    QQ = np.zeros((len(ids), QW_DIMS), np.int8)
    QS = np.zeros(len(ids), np.float32)
    for k, u in enumerate(ids):
        if (i := pos.get(u)) is not None:
            QQ[k], QS[k] = q8[i], sc[i]
    return QQ, QS


def piece_meta() -> dict[str, tuple[str, int | None, str]]:
    """Abschied -> (Bezeichnung, Jahr, Link relativ zu s/)."""
    from .site import piece_file
    out = {}
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for line in path.open():
            r = json.loads(line)
            lab = ", ".join(x for x in (r.get("place"), r.get("date_text")) if x) or \
                (r.get("kind") or " ".join(r.get("heading") or []))
            out[r["id"]] = (lab[:120], r.get("year"), f"../v/{r['volume']}/{piece_file(r['id'])}")
    return out


def art_label(section: str, topic: str | None, sub: str | None, no: int) -> str:
    """«Abtei und Thal Engelberg · Thalvögte der III Schirmorte, Art. 228»: Herrschaft, Thema, Unterthema, Nummer.
    Fussnotenzeichen und Klammerzusätze fallen weg, ebenso ein Thema, das nur die Herrschaft wiederholt
    (auch in einer Lesevariante: «Palese»/«Balese»)."""
    def clean(x: str | None) -> str:
        x = re.sub(r"\s*[(\[][^)\]]*([)\]]|$)", "", x or "")
        return re.sub(r"\s+", " ", x).strip(" .*:;,)]")
    parts: list[str] = []
    for x in map(clean, (section, topic, sub)):
        if x and not any(x.lower() in y.lower() or SequenceMatcher(None, x.lower(), y.lower()).ratio() > 0.85
                         for y in parts):
            parts.append(x)
    lab = " · ".join(parts)
    if len(lab) > 130:
        lab = lab[:130].rsplit(" ", 1)[0].rstrip(" ,;·") + " …"
    return f"{lab}, Art. {no}" if lab else f"Art. {no}"


@cache
def article_units() -> dict[str, tuple[dict, bool]]:
    """Herrschaftsartikel, wie sie heute in out/split stehen -> (Einheit, Vektor gültig). Der Export mit den Vektoren
    (texte.jsonl.gz) ist älter als die Zerlegung der Herrschaftsteile vom 2026-12-16; was seither neu oder anders ist, steht
    in artikel.jsonl.gz (suchembed artikel) und geht vor. Ein Vektor gilt, wenn der Artikel gleich beginnt; die übrigen
    findet die Suche nur wörtlich, bis sie eingebettet sind."""
    from .embed import units
    key = lambda t: re.sub(r"\W", "", fs_fix(re.split(r"Art\. \d+", t, maxsplit=1)[-1]).lower())[:60]
    old = {}
    names = ["texte.jsonl.gz"] + ["artikel.jsonl.gz"] * (SRC / "vec" / f"{MODEL}_artikel.npy").exists()
    for name in names:
        if not (SRC / name).exists():
            continue
        for line in gzip.open(SRC / name, "rt", encoding="utf-8"):
            if "#art-" in line[:200]:
                r = json.loads(line)
                old[r["id"]] = key(r["parts"][0])
    out = {}
    for u in units():
        if "#art-" in u["id"]:
            row = {"set": "einheit", "id": u["id"], "piece": u["id"].split("#")[0], "year": u["year"], "parts": [u["text"]]}
            out[u["id"]] = (row, old.get(u["id"]) == key(u["text"]))
    return out


def art_meta() -> dict[str, tuple[str, int | None]]:
    """Herrschaftsartikel «<Stück>#art-<n>» -> (Bezeichnung, Jahr des Artikels, None wenn nicht datiert)."""
    out = {}
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for line in path.open():
            r = json.loads(line)
            for a in r.get("articles") or []:
                out[f"{r['id']}#art-{a['no']}"] = (
                    art_label(r.get("section") or "", a.get("topic"), a.get("sub"), a["no"]), a.get("year"))
    return out


# Filter «Stand»: die XIII Orte (Ob- und Nidwalden als Unterwalden), dann Zugewandte; höchstens 32 (uint32)
ORTE13 = ("Zürich", "Bern", "Luzern", "Uri", "Schwyz", "Unterwalden", "Zug", "Glarus", "Basel", "Freiburg", "Solothurn",
          "Schaffhausen", "Appenzell")
STAENDE = ORTE13 + ("Abt von St. Gallen", "Stadt St. Gallen", "Biel", "Wallis", "Graubünden", "Genf", "Neuenburg",
                    "Rottweil", "Mülhausen")
_ORT = {"St. Gallen": "Stadt St. Gallen",       # ohne Zusatz fast immer Burgermeister und Räte der Stadt
        "Rotweil": "Rottweil", "Mühlhausen": "Mülhausen", "Gotteshausbund": "Graubünden",
        "Appenzell Innerrhoden": "Appenzell", "Glarus evangelischer Religion": "Glarus"}


def stand(ort: str | None) -> str | None:
    """Ort eines Gesandten -> Name in STAENDE, sonst None (fremde Mächte, Lesefehler)."""
    from .site_extra import ORT_NORM
    o = re.sub(r"^(?:(?:Gesandte|Anwälte|Sätze) von|Von|Für) ", "", (ort or "").strip())
    o = ORT_NORM.get(o, o)
    o = _ORT.get(o, o)
    return o if o in STAENDE else None


def stand_bits() -> dict[str, int]:
    """Stück und «<Stück>#art-<n>» -> Bitmaske der vertretenen Stände. Ein Herrschaftsartikel erbt die Stände der
    Abschiede, in denen er verhandelt wurde. Ohne Gesandtenliste kein Eintrag."""
    out: dict[str, int] = {}
    arts: dict[str, set[str]] = {}
    for path in sorted((config.OUT_DIR / "split").glob("*.jsonl")):
        for line in path.open():
            r = json.loads(line)
            for x in r.get("envoys") or []:
                if o := stand(x.get("ort")):
                    out[r["id"]] = out.get(r["id"], 0) | 1 << STAENDE.index(o)
            for a in r.get("articles") or []:
                arts[f"{r['id']}#art-{a['no']}"] = {x["piece"] for x in [*a.get("absch", []), *a.get("from", [])]
                                                    if x.get("piece")}
    for u, pieces in arts.items():
        b = 0
        for q in pieces:
            b |= out.get(q, 0)
        if b:
            out[u] = b
    return out


def vol_labels() -> dict[str, str]:
    import csv
    from .site import vl
    return {v["volume"]: vl(v) for v in csv.DictReader(config.VOLUMES_TSV.open(), delimiter="\t")}


PAGE = (
    '<h1>Freie Suche in den Abschieden</h1><p class="intro">Durchsucht werden alle Punkte der Abschiede, die Abschiede '
    'ohne Punkte, Beilagen und Anhänge, die Artikel zu den gemeinen Herrschaften und der Wortlaut der Aktenstücke. '
    '<b>Kombiniert</b> verbindet die wörtliche Suche (alte Schreibungen werden angeglichen: ſ/s, v/u, y/i, w/u, th/t, '
    'Umlaute) mit einer Suche nach Bedeutung, die auch andere Formulierungen findet: «Asylrecht in Kirchen» trifft '
    '«Kirchenimmunität». Dafür lädt beim ersten Besuch ein Sprachmodell (rund 200 MB, danach im Browser gespeichert); '
    'bis es da ist, zeigt die Seite die wörtlichen Treffer. Fragen auf Deutsch finden am meisten, französische gehen, '
    'italienische kaum (gemessen im <a href="suchvergleich.html">Suchvergleich</a>). «Mehr davon» an einem Treffer '
    'zeigt inhaltlich nahe Stellen. Der Filter <b>Stand</b> beschränkt auf Abschiede, an denen der Stand laut '
    'Gesandtenliste vertreten war (Ob- und Nidwalden als Unterwalden); Herrschaftsartikel zählen nach den Abschieden, '
    'in denen sie verhandelt wurden. Der Filter <b>Sprache</b> zeigt nur Stellen mit mindestens '
    f'{MIN_WORDS} Wörtern Latein, Französisch oder Italienisch (maschinell bestimmt). '
    '<b>Älteste</b> oder <b>jüngste zuerst</b> ordnet die gefundenen Treffer nach Jahr; welche Treffer gezeigt '
    'werden, bestimmt weiterhin die Relevanz. '
    'Personen, Orte und Sachen findet die <a href="suche.html">Registersuche</a>.</p>'
    '<form class="searchbar vform" id="vform" role="search"><input class="q" id="vq" type="search" name="q" '
    'placeholder="z. B. Bettler auf die Galeeren, Münzwert der Plapparte, Schifffahrt auf der Linth">'
    '<button type="submit">Suchen</button>'
    '<span class="vopts"><select id="vmode" aria-label="Suchart"><option value="kombi">kombiniert</option>'
    '<option value="sem">nach Bedeutung</option><option value="lex">wörtlich</option></select>'
    '<select id="vsort" aria-label="Sortierung"><option value="">nach Relevanz</option>'
    '<option value="alt">älteste zuerst</option><option value="neu">jüngste zuerst</option></select>'
    '<select id="vband" aria-label="Band"></select>'
    '<select id="vstand" aria-label="Stand, der mit Gesandten vertreten war"></select>'
    '<select id="vsprache" aria-label="Sprache des Wortlauts"></select>'
    '<input id="vy0" type="number" min="1200" max="1800" placeholder="von" aria-label="von Jahr">'
    '<input id="vy1" type="number" min="1200" max="1800" placeholder="bis" aria-label="bis Jahr"></span></form>'
    '<p id="vwie" class="vwie"></p><p id="vstatus" class="meta"></p><p class="hitcount" id="vcount"></p><p class="meta" id="vsnote"></p><ul class="reg" id="vhits"></ul>'
    '<p><button id="vmore" type="button" hidden>Weitere Treffer</button></p>')


def build_page(out: Path, write) -> None:
    from .site import BUILD, page
    write(out / "s" / "volltext.html", page("Freie Suche", PAGE, 1, [("Freie Suche", "")],
          head=f'<script type="module" src="../assets/volltext.js?v={BUILD}"></script>'))


def build_fulltext(out: Path, write) -> int:
    if not (SRC / "vec" / f"{MODEL}_punkt.npy").exists():
        print("site_fulltext: out/suche/vec fehlt, übersprungen")
        return 0
    rows = {}
    for line in gzip.open(SRC / "texte.jsonl.gz", "rt", encoding="utf-8"):
        r = json.loads(line)
        if r["set"] in SETS:
            # the export is older than some readings corrected since (config/fs_fix.tsv); the vectors stay valid
            r["parts"] = [fs_fix(x) for x in r["parts"]]
            rows[r["id"]] = r
    pm, am = piece_meta(), art_meta()
    fixes = date_fixes()                                        # and than the years corrected in config/date_fix.tsv
    for r in rows.values():
        if "#art-" not in r["id"] and (m := pm.get(p := r["piece"])):
            r["year"] = m[1]
            if f := fixes.get(p):
                r["parts"] = [re.sub(rf"^{f[0]}\b", f[1], r["parts"][0]), *r["parts"][1:]]
    ids = [u for s in SETS for u in json.loads((SRC / "vec" / f"{s}_ids.json").read_text())]
    X = np.vstack([np.load(SRC / "vec" / f"{MODEL}_{s}.npy") for s in SETS])
    # the articles as they are today: vectors where the text is the same, else none (zeros)
    if (SRC / "vec" / f"{MODEL}_artikel.npy").exists():        # articles embedded later go first (suchembed artikel)
        late = json.loads((SRC / "vec" / "artikel_ids.json").read_text())
        gone = set(late)
        keep = [i for i, u in enumerate(ids) if u not in gone]
        ids, X = [ids[i] for i in keep] + late, np.vstack([X[keep], np.load(SRC / "vec" / f"{MODEL}_artikel.npy")])
    arts, pos = article_units(), {u: i for i, u in enumerate(ids)}
    rows = {u: r for u, r in rows.items() if "#art-" not in u} | {u: r for u, (r, _) in arts.items()}
    keep = [i for i, u in enumerate(ids) if "#art-" not in u]
    new = list(arts)
    A = np.zeros((len(new), X.shape[1]), X.dtype)
    for j, u in enumerate(new):
        if arts[u][1]:
            A[j] = X[pos[u]]
    ids, X = [ids[i] for i in keep] + new, np.vstack([X[keep], A])
    stale = {u for u, (_, same) in arts.items() if not same}
    order = sorted(range(len(ids)), key=lambda i: (vol(ids[i]), i))    # stable: set order inside a volume
    ids = [ids[i] for i in order]
    Q8, SC = quantise(X[order])
    QQ, QS = qwen_vectors(ids)
    for k, u in enumerate(ids):
        if u in stale:
            SC[k], QS[k] = 0, 0
    d = out / "s" / "volltext"
    d.mkdir(parents=True, exist_ok=True)

    vols, a = [], 0
    for v, grp in groupby(ids, key=vol):
        n = len(list(grp))
        vols.append([v, a, n])
        (d / f"vec-{v}.bin").write_bytes(SC[a:a + n].tobytes() + Q8[a:a + n].tobytes())
        (d / f"qw-{v}.bin").write_bytes(QS[a:a + n].tobytes() + QQ[a:a + n].tobytes())
        docs, units = {}, []
        for u in ids[a:a + n]:
            p = doc(u)
            r = rows[u]
            lab, year, link = pm.get(p.split("#")[0], (p, r.get("year"), ""))
            if p in am:
                lab, year = am[p]
            docs[p] = [lab, year, link]
            anchor = u.split("#", 1)[1] if "#" in u else ""
            if anchor.startswith("akt-"):
                anchor = "akt"
            text = re.sub(r"\s+", " ", " ".join(r["parts"]))[:EXCERPT]
            units.append([p, anchor, text] + ([1] if u in stale else []))       # 1: no vector, no «Mehr davon»
        write(d / f"txt-{v}.json", json.dumps({"d": docs, "u": units}, ensure_ascii=False, separators=(",", ":")))
        a += n

    toks = [Counter(tokens(" ".join(rows[u]["parts"]))) for u in ids]
    df = Counter(w for c in toks for w in c)
    stop = sorted(STOP | {w for w, n in df.items() if n > DF_MAX * len(ids)})
    sset = set(stop)
    post = defaultdict(list)
    for k, c in enumerate(toks):
        for w, n in c.items():
            if w not in sset:
                post[w].append((k, min(n, 255)))
    dl = np.asarray([sum(c.values()) for c in toks], np.float64)
    buckets = defaultdict(dict)
    for w in sorted(post):
        buckets[w[:2]][w] = post[w]
    nbytes = 0
    for xy, ws in buckets.items():
        blob, dirs = bytearray(), {}
        for w, ps in ws.items():
            start, prev = len(blob), -1
            for k, n in ps:
                _varint(k - prev - 1, blob)
                blob.append(n)
                prev = k
            dirs[w] = [start, len(blob) - start, len(ps)]
        (d / "ix").mkdir(exist_ok=True)
        (d / "ix" / f"{xy}.bin").write_bytes(bytes(blob))
        write(d / "ix" / f"{xy}.json", json.dumps(dirs, ensure_ascii=False, separators=(",", ":")))
        nbytes += len(blob)
    years = np.asarray([rows[u].get("year") or 0 for u in ids], np.int16)
    (d / "units.bin").write_bytes(np.minimum(dl, 65535).astype(np.uint16).tobytes() + years.tobytes())
    sb = stand_bits()
    bits = np.asarray([sb.get(doc(u), 0) for u in ids], np.uint32)
    (d / "staende.bin").write_bytes(bits.tobytes())
    lb = np.asarray([sum(1 << LANGS.index(k) for k in languages(rows[u]["parts"])) for u in ids], np.uint8)
    (d / "sprachen.bin").write_bytes(lb.tobytes())
    meta = {"n": len(ids), "staende": STAENDE, "orte13": len(ORTE13), "sprachen": [[k, LANG_DE[k]] for k in LANGS], "dims": DIMS, "qw_dims": QW_DIMS, "model": HF_MODEL, "prompt": PROMPT, "vols": vols, "N": len(ids),
            "avgdl": round(float(dl.mean()), 3), "k1": K1, "b": B, "stop": stop, "labels": vol_labels()}
    write(d / "meta.json", json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    build_page(out, write)
    size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
    print(f"site_fulltext: {len(ids)} Einheiten, {len(vols)} Bände, Lexik {nbytes / 1e6:.1f} MB, "
          f"zusammen {size / 1e6:.1f} MB")
    return len(ids)


class Reader:
    """Liest s/volltext/ so, wie es die Seite tut (Vorlage für app.js und Prüfung des Formats)."""

    def __init__(self, d: Path):
        self.d = d
        self.meta = m = json.loads((d / "meta.json").read_text())
        n, self.stop = m["n"], set(m["stop"])
        raw = (d / "units.bin").read_bytes()
        self.dl = np.frombuffer(raw[:2 * n], np.uint16).astype(np.float32)
        self.year = np.frombuffer(raw[2 * n:], np.int16)
        self.staende = np.frombuffer((d / "staende.bin").read_bytes(), np.uint32)
        sc, q8 = [], []
        for v, a, k in m["vols"]:
            b = (d / f"vec-{v}.bin").read_bytes()
            sc.append(np.frombuffer(b[:4 * k], np.float32))
            q8.append(np.frombuffer(b[4 * k:], np.int8).reshape(k, m["dims"]))
        self.sc, self.q8 = np.concatenate(sc), np.vstack(q8)
        self._ix: dict[str, tuple[dict, bytes]] = {}

    def postings(self, w: str) -> list[tuple[int, int]]:
        xy = w[:2]
        if xy not in self._ix:
            f = self.d / "ix" / f"{xy}.json"
            self._ix[xy] = (json.loads(f.read_text()), (self.d / "ix" / f"{xy}.bin").read_bytes()) \
                if f.exists() else ({}, b"")
        dirs, blob = self._ix[xy]
        if w not in dirs:
            return []
        start, ln, _ = dirs[w]
        out, i, prev = [], start, -1
        while i < start + ln:
            gap = shift = 0
            while True:
                byte = blob[i]
                i += 1
                gap |= (byte & 0x7F) << shift
                shift += 7
                if byte < 0x80:
                    break
            prev += gap + 1
            out.append((prev, blob[i]))
            i += 1
        return out

    def lex(self, q: str) -> np.ndarray:
        m, s = self.meta, np.zeros(self.meta["n"], np.float32)
        for w in set(tokens(q)) - self.stop:
            ps = self.postings(w)
            if not ps:
                continue
            idf = np.log(1 + (m["N"] - len(ps) + 0.5) / (len(ps) + 0.5))
            k = np.fromiter((p for p, _ in ps), np.int64)
            tf = np.fromiter((t for _, t in ps), np.float32)
            s[k] += idf * tf * (m["k1"] + 1) / (tf + m["k1"] * (1 - m["b"] + m["b"] * self.dl[k] / m["avgdl"]))
        return s

    def sem(self, qvec: np.ndarray) -> np.ndarray:
        q = qvec[:self.meta["dims"]].astype(np.float32)
        q /= np.linalg.norm(q) + 1e-12
        return self.sc * (self.q8.astype(np.float32) @ q)

    def near(self, k: int) -> np.ndarray:
        """«Mehr davon»: Kosinus der Einheit k zu allen mit qwen-Vektor (wie app: ohne k, -inf ohne Vektor)."""
        if not hasattr(self, "qs"):
            m, sc, q8 = self.meta, [], []
            for v, a, n in m["vols"]:
                b = (self.d / f"qw-{v}.bin").read_bytes()
                sc.append(np.frombuffer(b[:4 * n], np.float32))
                q8.append(np.frombuffer(b[4 * n:], np.int8).reshape(n, m["qw_dims"]))
            self.qs, self.qq = np.concatenate(sc), np.vstack(q8).astype(np.float32)
        s = self.qs * self.qs[k] * (self.qq @ self.qq[k])
        s[self.qs == 0] = -np.inf
        s[k] = -np.inf
        return s
