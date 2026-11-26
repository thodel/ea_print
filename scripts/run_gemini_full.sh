#!/usr/bin/env bash
# Full page OCR of the EA with gemini-3.8-flash, from this Mac (the Gemini key lives here, not on tei).
# Started by launchd on 1.12.2026 (scripts/ch.unibe.dh.ea-gemini.plist): Gemini costs may only fall in December
# (Tobias, 21.11.2026), the 3.8-flash introductory price holds until 31.12.2026. Resumable: rerun = continue.
#   Tobias, 26.11.2026: start now (costs from 26.11. accepted)
#   guard: only 26.11.–31.12.2026, only once (data/gemini38/DONE), budget 250 $ (expected ~150 $)
set -uo pipefail
cd "$(dirname "$0")/.."
D=data/gemini38
mkdir -p $D
# access probe (macOS protects ~/Documents from launchd jobs): logged on every start
if head -c 4 /Users/TH_1/Repos/ea_print/data/pdfs/EA_1.pdf >/dev/null 2>&1; then echo "$(date) PDF access ok" >> $D/full.log
else echo "$(date) NO ACCESS to data/pdfs" >> $D/full.log; fi
if .venv/bin/python -c "from ea_print.ocr import gemini_key; gemini_key()" >/dev/null 2>&1; then echo "$(date) Gemini key ok" >> $D/full.log
else echo "$(date) NO Gemini key readable" >> $D/full.log; fi
today=$(date +%Y%m%d)
if [ "$today" -lt 20261126 ] || [ "$today" -gt 20261231 ]; then echo "$(date) not in December 2026, nothing to do" >> $D/full.log; exit 0; fi
[ -f $D/DONE ] && { echo "$(date) already done" >> $D/full.log; exit 0; }
pgrep -f "python -m ea_print[.]ocr run" >/dev/null && { echo "$(date) a run is active" >> $D/full.log; exit 0; }
export EA_DATA_DIR=$PWD/$D EA_OCR_MODEL=gemini-3.8-flash EA_PDF_DIR=/Users/TH_1/Repos/ea_print/data/pdfs EA_IMAGE_VARIANT=x2
echo "$(date) START" >> $D/full.log
caffeinate -i .venv/bin/python -m ea_print.ocr run --workers 6 --budget 250 >> $D/full.log 2>&1
caffeinate -i .venv/bin/python -m ea_print.ocr run --retry --workers 4 --budget 250 >> $D/full.log 2>&1
.venv/bin/python -m ea_print.ocr status >> $D/full.log 2>&1
pending=$(.venv/bin/python -c "import sqlite3; print(sqlite3.connect('$D/pages.db').execute(\"select count(*) from pages where status='pending'\").fetchone()[0])")
if [ "$pending" = "0" ]; then date > $D/DONE; fi
echo "$(date) END, pending $pending" >> $D/full.log
osascript -e "display notification \"EA Gemini-Lauf beendet, offen: $pending\" with title \"ea_print\"" 2>/dev/null || true
