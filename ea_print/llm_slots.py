"""Share the machine-wide gpt-oss cap of ssrq_print (its data/llm_slots on tei), and give way to it.

ssrq_print allows at most 2 parallel gpt-oss-120b calls by day and 4 from 23:00 (lock files <i>.lock, fcntl.flock,
released by the OS if a process dies; waiters queue in queue/). EA takes part in the same queue, so the cap holds
across both projects. EA has no priority (Tobias, 20.11.2026): while an SSRQ / phone-book / Vernetzte-Schweiz job runs
(config/priority.tsv), an EA call only takes a slot when it is first in line and slot 0 is free, i.e. never more than
one EA call and never ahead of a waiting SSRQ call.

  EA_LLM_SLOTS_DIR (default ~/ssrq_print/data/llm_slots if it exists, else data/llm_slots)
"""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import fcntl
import os
import subprocess
import threading
import time
from pathlib import Path

from . import config

_ssrq = Path("~/ssrq_print/data/llm_slots").expanduser()
DIR = Path(os.environ.get("EA_LLM_SLOTS_DIR") or (_ssrq if _ssrq.exists() else config.DATA_DIR / "llm_slots"))


def limit(now: dt.datetime | None = None) -> int:
    day = int(os.environ.get("SSRQ_LLM_SLOTS_DAY", "2"))
    night = int(os.environ.get("SSRQ_LLM_SLOTS_NIGHT", "4"))
    start, end = (int(x) for x in os.environ.get("SSRQ_LLM_NIGHT", "23-7").split("-"))
    h = (now or dt.datetime.now()).hour
    in_night = (start <= h or h < end) if start > end else (start <= h < end)
    return night if in_night else day


_busy_at, _busy = 0.0, False


def priority_busy() -> bool:
    """Is a job of a priority project running on this machine? (re-checked at most every 60 s)"""
    global _busy_at, _busy
    if time.time() - _busy_at < 60:
        return _busy
    pf = config.CONFIG_DIR / "priority.tsv"
    pats = [r["pattern"] for r in csv.DictReader(pf.open(), delimiter="\t")] if pf.exists() else []
    hit = False
    for p in pats:
        out = subprocess.run(["pgrep", "-f", p], check=False, capture_output=True, text=True).stdout.split()
        if [x for x in out if int(x) != os.getpid()]:
            hit = True
            break
    _busy_at, _busy = time.time(), hit
    return hit


def _alive(name: str) -> bool:
    try:
        os.kill(int(name.split("-")[1]), 0)
    except (ProcessLookupError, ValueError, IndexError):
        return False
    except PermissionError:
        return True
    return True


def _ahead(q: Path, me: str, n: int) -> bool:
    line = []
    for f in sorted(os.listdir(q)):
        if f == me or _alive(f):
            line.append(f)
        else:
            with contextlib.suppress(OSError):
                os.remove(q / f)
        if len(line) >= n:
            break
    return me in line


@contextlib.contextmanager
def slot():
    q = DIR / "queue"
    q.mkdir(parents=True, exist_ok=True)
    me = f"{time.time_ns():020d}-{os.getpid()}-{threading.get_ident()}"
    (q / me).touch()
    try:
        while True:
            n = 1 if priority_busy() else limit()
            if _ahead(q, me, n):
                for i in range(n):
                    fh = open(DIR / f"{i}.lock", "w")  # noqa: SIM115 — held across the yield
                    try:
                        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        fh.close()
                        continue
                    with contextlib.suppress(OSError):
                        os.remove(q / me)
                    try:
                        yield
                    finally:
                        fcntl.flock(fh, fcntl.LOCK_UN)
                        fh.close()
                    return
            time.sleep(0.5)
    finally:
        with contextlib.suppress(OSError):
            os.remove(q / me)
