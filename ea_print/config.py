"""Paths and settings, all overridable from the environment (EA_* variables).

Layout on tei (see docs/PLAN.md):
  PDFs + exports        -> research share  /mnt/wbkolleg_dh_1/tei/ea_print/{pdfs,out}
  live SQLite page DB   -> local disk      /home/dh/ea_print/data   (SQLite over SMB locks badly)
PDFs are stored under their volume id (EA_4_1b.pdf); config/sources.tsv maps the original file names.
"""
from __future__ import annotations

import os
from pathlib import Path


def _p(name: str, default: str) -> Path:
    return Path(os.environ.get(name, default)).expanduser()


ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = _p("EA_PDF_DIR", "~/Documents/EA/by_id")
DATA_DIR = _p("EA_DATA_DIR", str(ROOT / "data"))
OUT_DIR = _p("EA_OUT_DIR", str(ROOT / "out"))
IMAGE_DIR = _p("EA_IMAGE_DIR", str(ROOT / "data" / "images"))   # external page images (BSB/archive.org), per volume
CONFIG_DIR = ROOT / "config"
SOURCES_TSV = CONFIG_DIR / "sources.tsv"
VOLUMES_TSV = CONFIG_DIR / "volumes.tsv"
STRUCTURE_DIR = CONFIG_DIR / "structure"          # per-volume page map from the PDF bookmarks (small, in git)

GPUSTACK_BASE_URL = os.environ.get("GPUSTACK_BASE_URL", "https://gpustack.unibe.ch/v1")
GPUSTACK_API_KEY = os.environ.get("GPUSTACK_API_KEY", "")
OCR_MODEL = os.environ.get("EA_OCR_MODEL", "qwen3.8-27b")
TEXT_MODEL = os.environ.get("EA_TEXT_MODEL", "gpt-oss-120b")

# Image preparation. The ULB PDFs hold one 1000 px wide JPEG per page; it is extracted and upscaled with Lanczos
# (the phone-book runs read at --upscale 2). `variant` names: native | x2 | x1.5 | ext (IMAGE_DIR).
IMAGE_VARIANT = os.environ.get("EA_IMAGE_VARIANT", "x2")
OCR_MAX_TOKENS = int(os.environ.get("EA_MAX_TOKENS", "8192"))
HTTP_TIMEOUT = float(os.environ.get("EA_HTTP_TIMEOUT", "300"))
WORKERS = int(os.environ.get("EA_WORKERS", "3"))

DB_PATH = DATA_DIR / "pages.db"
