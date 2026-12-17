#!/usr/bin/env bash
# After the page OCR: TEI per volume -> segmentation -> website (into ~/Repos/ea_print_pages; publishing is a
# separate, manual step: cd ~/Repos/ea_print_pages && git add -A && git commit && git push).
# Readings: Gemini first (data/gemini38/pages.db, from this Mac), then qwen (copy of tei's pages.db), so pages
# that Gemini left empty (RECITATION) are filled by qwen.
#   scripts/run_downstream.sh [EA_4_1b,EA_5_2_I]      (EA_REGISTER=1: parse the registers on tei first;
#                                                     EA_EMBED=1: embeddings and map after changed pieces)
set -euo pipefail
cd "$(dirname "$0")/.."
VOLS="${1:-}"
export EA_OUT_DIR="${EA_OUT_DIR:-$PWD/out}"
QWEN=data/qwen_tei.db
[ -f scripts/local.sh ] && . scripts/local.sh   # EA_TEI=user@host, not in the repository
TEI="${EA_TEI:?set EA_TEI=user@host (scripts/local.sh)}"
ssh -o BatchMode=yes "$TEI" 'cd /home/dh/ea_print/data && /home/dh/ea_print/.venv/bin/python -c "import sqlite3; sqlite3.connect(\"pages.db\").backup(sqlite3.connect(\"/tmp/ea_pages_copy.db\"))"' \
  && scp -q "$TEI":/tmp/ea_pages_copy.db $QWEN || echo "tei not reachable: using the last copy of the qwen readings"
.venv/bin/python -m ea_print.tei ${VOLS:+--volume $VOLS} --db data/gemini38/pages.db --db $QWEN
.venv/bin/python -m ea_print.segment ${VOLS:+--volume $VOLS}
# registers: the model step runs on tei (scripts/run_register.sh); here only the merge of what is in out/index
[ -n "${EA_REGISTER:-}" ] && scripts/run_register.sh "$VOLS"
.venv/bin/python -m ea_print.superindex
.venv/bin/python -m ea_print.places
.venv/bin/python -m ea_print.superindex      # again: the register places now know their coordinates
.venv/bin/python -m ea_print.areas         # common lordships as areas (OSM outlines, cached)
.venv/bin/python -m ea_print.verweise
.venv/bin/python -m ea_print.analysis
[ -n "${EA_EMBED:-}" ] && scripts/run_embed.sh   # only changed texts are sent (cache on tei)
.venv/bin/python -m ea_print.embed meta          # years and titles beside the vectors as they are now
.venv/bin/python -m ea_print.piecelinks
.venv/bin/python -m ea_print.chains
EA_DATA_DIR=$PWD/data/gemini38 .venv/bin/python -m ea_print.site   # the prefaces are read from that pages.db; without it 14 of 19 are missing
