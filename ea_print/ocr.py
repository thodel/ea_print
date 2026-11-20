"""Stage 1 — page OCR with qwen3.8-27b on GPUStack (fork of ssrq_print.ocr, EA prompt, image variants).

Resumable: every page is a row in pages.db; a re-run only does pages that are not `ok`.
Trials (P1, image-source comparison) go to the table `trials`, keyed by variant, and never touch `pages`.

Traps carried over from ssrq_print (each was paid for there):
- qwen3.8 is a reasoning model: without enable_thinking=false it thinks the budget away and returns 0 chars.
- a page that hits max_tokens is a normal 200 that stops mid-sentence or loops: finish_reason + loop check → truncated.
- no timeout = a VPN drop leaves a worker alive and silent for days.
- blank pages: the model describes the image; the prompt asks for [BLANK].

Usage:
  python -m ea_print.ocr init
  python -m ea_print.ocr trial --variant x2 --sample config/p1_sample.tsv
  python -m ea_print.ocr run [--volume EA_4_1b] [--per-volume 50] [--retry]
  python -m ea_print.ocr status
"""
from __future__ import annotations

import argparse
import base64
import csv
import io
import re
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx
import pymupdf

from . import config

PROMPT_VERSION = "ea-v1"
PROMPT = """You are transcribing one printed page of the "Amtliche Sammlung der ältern Eidgenössischen Abschiede" (1839–1886), the edition of the records of the Swiss Diet (Tagsatzung), 1245–1798. It is set in Fraktur (blackletter); Latin, French and Italian passages may be in roman type. The editors' text is 19th-century German; quoted sources are in Early New High German, Latin, French or Italian.

Transcribe EXACTLY what is printed. Do not modernise, normalise, translate, correct or complete anything.
- Keep the printed line breaks: one printed line = one output line. Write a line-end hyphen (- or ⸗) as "-".
- Long s (ſ) and round s are both written s. Never output ſ. Fraktur ligatures (ch, ck, tz, ß) are plain letters; keep ß.
- Umlauts printed as a small e above the vowel are written ä, ö, ü. Superscript letters over a vowel (o over u: uͦ) are written as combining letters (uͦ).
- Keep the printed spelling of the old texts (vnd, jn, thun, Rhat, Lucern, Zürich) and every quotation mark („ “ » «) as printed.
- Marginal notes and marginal references: at the start of their line as ⟦m:…⟧.
- Footnote signs and superscripts: ^{1}, ^{*}, ^{a}.
- Letter-spaced (gesperrt) and bold text: plain text. Roman-type words inside Fraktur: plain text.
- Two-column pages (registers, lists): transcribe the left column completely, then the right column.
- Dot leaders (". . . . .") are written as a single " … ".
- A page without any printed text: output exactly [BLANK] and nothing else.

Split the page into blocks separated by one empty line. Start every block with exactly one label line:
[HEADER]   running head (month and year, section) and page number
[HEADING]  number and title of a Diet record (e.g. "24." / "Jahrrechnungs-Tagsatzung." / "Baden. 1618, 1. bis 20. Juli.") or a section heading
[ARCHIVE]  archive references of a record (Staatsarchiv Lucern: Abschiede Bd. …, Kantonsarchiv …, Stadtarchiv …)
[ENVOYS]   the list of envoys ("Gesandte:" followed by place and names with offices)
[TEXT]     the editor's account of the proceedings, usually items lettered a, b, c … or numbered 1, 2, 3 …
[QUOTE]    a paragraph that is (mostly) a verbatim quotation of the old source, in old spelling, often in „…“
[SOURCE]   a full document printed in its original wording (in the Beilagen and Anhang)
[NOTES]    footnotes at the foot of the page (smaller type, keyed by * or numbers)
[INDEX]    register entries (one entry per line, keep page and item references as printed)
[OTHER]    title pages, prefaces, tables of contents and lists of Diets, anything else
If a paragraph mixes the editor's account with short quotations, label it [TEXT].

Transcribe every printed line exactly once, top to bottom. Stop at the last printed line of the page:
never repeat a block, never add text that is not printed. Output only the labelled transcription."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
  volume TEXT NOT NULL, page INTEGER NOT NULL,          -- page = 0-based PDF page index
  status TEXT NOT NULL DEFAULT 'pending',               -- pending | ok | truncated | empty | error | skip | hold
  text TEXT, model TEXT, prompt TEXT, variant TEXT, finish TEXT,
  prompt_tokens INTEGER, completion_tokens INTEGER, seconds REAL,
  error TEXT, attempts INTEGER NOT NULL DEFAULT 0, updated TEXT,
  PRIMARY KEY (volume, page)
);
CREATE INDEX IF NOT EXISTS pages_status ON pages(status);
CREATE TABLE IF NOT EXISTS trials (
  volume TEXT NOT NULL, page INTEGER NOT NULL, variant TEXT NOT NULL, model TEXT NOT NULL,
  status TEXT, text TEXT, prompt TEXT, finish TEXT, img_w INTEGER, img_h INTEGER,
  prompt_tokens INTEGER, completion_tokens INTEGER, seconds REAL, error TEXT, updated TEXT,
  PRIMARY KEY (volume, page, variant, model)
);
"""

_lock = threading.Lock()
_docs: dict[str, pymupdf.Document] = {}


def connect(path: Path = config.DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, check_same_thread=False, timeout=60)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    return con


def volumes() -> list[dict]:
    with config.VOLUMES_TSV.open() as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def _doc(volume: str) -> pymupdf.Document:
    with _lock:
        if volume not in _docs:
            _docs[volume] = pymupdf.open(config.PDF_DIR / f"{volume}.pdf")
        return _docs[volume]


def page_image(volume: str, page: int, variant: str = config.IMAGE_VARIANT) -> tuple[bytes, str, int, int]:
    """The page as image bytes. native/xN: the embedded ULB JPEG (1000 px), Lanczos-upscaled by N, greyscale.
    ext: data/images/<vol>/<page:04d>.(jpg|png), e.g. BSB scans from archive.org mapped to our page index."""
    from PIL import Image
    if variant == "ext":
        for ext in ("jpg", "png", "jp2"):
            f = config.IMAGE_DIR / volume / f"{page:04d}.{ext}"
            if f.exists():
                im = Image.open(f)
                break
        else:
            raise FileNotFoundError(f"no external image for {volume}:{page}")
    else:
        doc = _doc(volume)
        with _lock:
            imgs = doc[page].get_images()
            raw = doc.extract_image(imgs[0][0])["image"] if imgs else doc[page].get_pixmap(dpi=150).tobytes("png")
        im = Image.open(io.BytesIO(raw))
        factor = 1.0 if variant == "native" else float(variant.lstrip("x"))
        if factor != 1.0:
            im = im.resize((int(im.width * factor), int(im.height * factor)), Image.LANCZOS)
    im = im.convert("L")
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=False)
    return buf.getvalue(), "image/png", im.width, im.height


_LEADERS = re.compile(r"(?:\.\s*){5,}")
_REPEAT = re.compile(r"(.{1,12}?)(?:\s*\1){25,}", re.DOTALL)
ECHO = ("one entry per line", "running head (month and year", "Transcribe EXACTLY", "If a paragraph mixes",
        "the editor's account of the proceedings")


def looks_looped(text: str) -> bool:
    return bool(_REPEAT.search(_LEADERS.sub(" … ", text)[-2000:]))


def classify(text: str, finish: str | None) -> tuple[str, str]:
    text = text.strip().replace("ſ", "s")
    if text == "[BLANK]":
        return "", "ok"
    if not text:
        return text, "empty"
    if finish == "length" or looks_looped(text) or any(x in text for x in ECHO):
        return text, "truncated"
    return text, "ok"


def ocr_image(client: httpx.Client, img: bytes, mime: str, model: str = config.OCR_MODEL, attempt: int = 0) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(img).decode()}"}},
            {"type": "text", "text": PROMPT},
        ]}],
        "max_tokens": config.OCR_MAX_TOKENS,
        "temperature": 0.3 if attempt else 0,   # a retry at 0 reproduces the same loop
        "chat_template_kwargs": {"enable_thinking": False},
    }
    t0 = time.time()
    r = client.post("/chat/completions", json=body)
    r.raise_for_status()
    d = r.json()
    ch = d["choices"][0]
    text, status = classify(ch["message"].get("content") or "", ch.get("finish_reason"))
    u = d.get("usage") or {}
    return {"status": status, "text": text, "finish": ch.get("finish_reason"), "seconds": round(time.time() - t0, 1),
            "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens")}


def client() -> httpx.Client:
    if not config.GPUSTACK_API_KEY:
        sys.exit("GPUSTACK_API_KEY not set (. scripts/env_tei.sh)")
    return httpx.Client(base_url=config.GPUSTACK_BASE_URL, timeout=config.HTTP_TIMEOUT,
                        headers={"Authorization": f"Bearer {config.GPUSTACK_API_KEY}"})


def cmd_init(con):
    rules = {}
    ex = config.CONFIG_DIR / "exclude.tsv"
    if ex.exists():
        with ex.open() as fh:
            rules = {r["volume"]: r["action"] for r in csv.DictReader(fh, delimiter="\t")}
    n = 0
    for v in volumes():
        st = rules.get(v["volume"], "pending")
        st = st if st in ("skip", "hold") else "pending"
        con.executemany("INSERT OR IGNORE INTO pages(volume, page, status) VALUES (?,?,?)",
                        [(v["volume"], p, st) for p in range(int(v["pages"]))])
        con.execute("UPDATE pages SET status=? WHERE volume=? AND status IN ('pending','skip','hold')", (st, v["volume"]))
        n += int(v["pages"])
    con.commit()
    print(f"registered {n} pages")


def _run(jobs, workers, label):
    done, t0 = 0, time.time()
    with ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(j) for j in jobs]
        for fut in as_completed(futs):
            err = fut.result()
            done += 1
            if err or done % 25 == 0 or done == len(futs):
                rate = done / max(time.time() - t0, 1) * 3600
                print(f"[{time.strftime('%H:%M:%S')}] {label} {done}/{len(futs)} {rate:.0f} p/h"
                      + (f"  ERROR {err}" if err else ""), flush=True)


def cmd_trial(con, sample: Path, variant: str, model: str, workers: int, redo: bool):
    with sample.open() as fh:
        todo = [(r["volume"], int(r["page"])) for r in csv.DictReader(fh, delimiter="\t")]
    if not redo:
        have = {(v, p) for v, p in con.execute("SELECT volume, page FROM trials WHERE variant=? AND model=? "
                                               "AND status='ok'", (variant, model))}
        todo = [x for x in todo if x not in have]
    print(f"trial {variant} / {model}: {len(todo)} pages", flush=True)
    c = client()

    def job(v, p):
        def run():
            try:
                img, mime, w, h = page_image(v, p, variant)
                res = ocr_image(c, img, mime, model)
                err = None
            except Exception as e:  # noqa: BLE001
                res, w, h, err = {}, None, None, f"{type(e).__name__}: {e}"
            with _lock:
                con.execute("INSERT OR REPLACE INTO trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'))",
                            (v, p, variant, model, res.get("status", "error"), res.get("text"), PROMPT_VERSION,
                             res.get("finish"), w, h, res.get("prompt_tokens"), res.get("completion_tokens"),
                             res.get("seconds"), err))
                con.commit()
            return f"{v}:{p} {err}" if err else None
        return run

    _run([job(v, p) for v, p in todo], workers, f"trial {variant}")


def cmd_run(con, volume=None, limit=None, workers=config.WORKERS, retry=False, per_volume=None, max_attempts=3):
    states = ("error", "truncated", "empty") if retry else ("pending",)
    q = f"SELECT volume, page, attempts FROM pages WHERE status IN ({','.join('?' * len(states))}) AND attempts < ?"
    args: list = [*states, max_attempts]
    if volume:
        vols = volume.split(",")
        q += f" AND volume IN ({','.join('?' * len(vols))})"
        args += vols
    q += " ORDER BY volume, page"
    if per_volume:
        q = (f"SELECT volume, page, attempts FROM (SELECT volume, page, attempts, ROW_NUMBER() OVER (PARTITION BY volume "
             f"ORDER BY (page * 7919) % 1000) AS rn FROM ({q})) WHERE rn <= {int(per_volume)} ORDER BY volume, page")
    if limit:
        q += f" LIMIT {int(limit)}"
    todo = con.execute(q, args).fetchall()
    print(f"{len(todo)} pages, {workers} workers, {config.OCR_MODEL}, image {config.IMAGE_VARIANT}", flush=True)
    c = client()

    def job(v, p, attempts):
        def run():
            try:
                img, mime, _, _ = page_image(v, p)
                res = ocr_image(c, img, mime, attempt=attempts)
                with _lock:
                    con.execute("UPDATE pages SET status=?, text=?, finish=?, seconds=?, prompt_tokens=?, "
                                "completion_tokens=?, model=?, prompt=?, variant=?, error=NULL, attempts=attempts+1, "
                                "updated=datetime('now') WHERE volume=? AND page=?",
                                (res["status"], res["text"], res["finish"], res["seconds"], res["prompt_tokens"],
                                 res["completion_tokens"], config.OCR_MODEL, PROMPT_VERSION, config.IMAGE_VARIANT, v, p))
                    con.commit()
                return None
            except Exception as e:  # noqa: BLE001
                with _lock:
                    con.execute("UPDATE pages SET status='error', error=?, attempts=attempts+1, updated=datetime('now') "
                                "WHERE volume=? AND page=?", (f"{type(e).__name__}: {e}"[:500], v, p))
                    con.commit()
                return f"{v}:{p} {e}"
        return run

    _run([job(*x) for x in todo], workers, "ocr")


def cmd_status(con):
    for row in con.execute("SELECT status, COUNT(*), ROUND(AVG(seconds),1), SUM(completion_tokens) FROM pages GROUP BY status"):
        print(*row, sep="\t")
    for row in con.execute("SELECT variant, model, status, COUNT(*), ROUND(AVG(seconds),1), ROUND(AVG(completion_tokens)) "
                           "FROM trials GROUP BY 1,2,3"):
        print("trial", *row, sep="\t")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("status")
    t = sub.add_parser("trial")
    t.add_argument("--sample", type=Path, default=config.CONFIG_DIR / "p1_sample.tsv")
    t.add_argument("--variant", default="x2")
    t.add_argument("--model", default=config.OCR_MODEL)
    t.add_argument("--workers", type=int, default=2)
    t.add_argument("--redo", action="store_true")
    r = sub.add_parser("run")
    r.add_argument("--volume")
    r.add_argument("--per-volume", type=int)
    r.add_argument("--limit", type=int)
    r.add_argument("--workers", type=int, default=config.WORKERS)
    r.add_argument("--retry", action="store_true")
    a = ap.parse_args()
    con = connect()
    if a.cmd == "init":
        cmd_init(con)
    elif a.cmd == "status":
        cmd_status(con)
    elif a.cmd == "trial":
        cmd_trial(con, a.sample, a.variant, a.model, a.workers, a.redo)
    else:
        cmd_run(con, a.volume, a.limit, a.workers, a.retry, a.per_volume)


if __name__ == "__main__":
    main()
