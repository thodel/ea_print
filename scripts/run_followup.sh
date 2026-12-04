#!/usr/bin/env bash
# After the Gemini full run (Tobias, 26.11.2026): build and publish in stages, the first volumes as soon as they
# are through.
#   A  TEI (Gemini first, qwen where Gemini gave nothing), segmentation, super-index, site -> publish
#   B  qwen re-reads on tei the pages Gemini refused (RECITATION) or left broken; embeddings + map -> publish
#   C  registers on tei (gpt-oss, gives way to SSRQ & co.), volume by volume; after each: super-index, site -> publish
#   scripts/run_followup.sh [A|B|C ...]   (default: A B C)
set -uo pipefail
cd "$(dirname "$0")/.."
LOG=data/followup.log
STEPS="${*:-A B C}"
[ -f scripts/local.sh ] && . scripts/local.sh   # EA_TEI=user@host, not in the repository
TEI="${EA_TEI:?set EA_TEI=user@host (scripts/local.sh)}"
log() { echo "[$(date '+%d.%m. %H:%M:%S')] $*" | tee -a $LOG; }

publish() {
  ( cd ~/Repos/ea_print_pages && git add -A && { git diff --cached --quiet && { echo "nothing to publish"; return 0; }; } ;
    git commit -q -m "$1

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && git push -q && git log --oneline -1 ) >> $LOG 2>&1
  log "published: $1"
}

if [[ " $STEPS " == *" A "* ]]; then
  log "A: TEI, Segmentierung, Super-Index, Site (alle Bände)"
  scripts/run_downstream.sh >> $LOG 2>&1 || { log "A failed"; exit 1; }
  publish "Alle Bände: Volltext (Gemini 3.8 Flash), Abschiede, Gesandte, Herrschaftsartikel"
fi

if [[ " $STEPS " == *" B "* ]]; then
  log "B: qwen für die von Gemini verweigerten Seiten"
  .venv/bin/python - > data/qwen_todo.tsv <<'EOF'
import sqlite3
from collections import defaultdict
c = sqlite3.connect("data/gemini38/pages.db")
by = defaultdict(list)
for v, p in c.execute("SELECT volume, page FROM pages WHERE status IN ('empty','truncated','error') ORDER BY 1,2"):
    by[v].append(str(p))
for v, ps in by.items():
    print(f"{v}\t{','.join(ps)}")
EOF
  rsync -a --delete --exclude __pycache__ ea_print/ $TEI:/home/dh/ea_print/ea_print/ >> $LOG 2>&1
  while IFS=$'\t' read -r vol pages; do
    log "  qwen $vol: $pages"
    ssh -n -o BatchMode=yes $TEI "cd /home/dh/ea_print && . scripts/env_tei.sh && \
      .venv/bin/python -m ea_print.ocr run --volume $vol --pages $pages --workers 3 && \
      .venv/bin/python -m ea_print.ocr run --retry --volume $vol --pages $pages --workers 2" >> $LOG 2>&1 || log "  qwen $vol failed"
  done < data/qwen_todo.tsv
  scripts/run_downstream.sh >> $LOG 2>&1 || log "B downstream failed"
  log "B: Einbettungen und Karte"
  scripts/run_embed.sh >> $LOG 2>&1 && .venv/bin/python -m ea_print.site >> $LOG 2>&1 || log "B embed failed"
  publish "Seiten aus qwen ergänzt; Karte der Ähnlichkeit (2D/3D) aller Bände"
fi

if [[ " $STEPS " == *" C "* ]]; then
  log "C: Register, Band für Band"
  for vol in $(.venv/bin/python -c "
import json, glob
for f in sorted(glob.glob('config/structure/*.json')):
    s = json.load(open(f))
    if any(p['kind'] == 'register' for p in s['parts']): print(f.split('/')[-1][:-5])"); do
    log "  Register $vol"
    scripts/run_register.sh $vol >> $LOG 2>&1 || { log "  Register $vol failed"; continue; }
    .venv/bin/python -m ea_print.superindex >> $LOG 2>&1 && .venv/bin/python -m ea_print.site >> $LOG 2>&1 \
      && publish "Register $vol"
  done
fi
log "fertig: $STEPS"
osascript -e 'display notification "EA Folgeschritte fertig" with title "ea_print"' 2>/dev/null || true
