#!/usr/bin/env bash
# Register parsing (gpt-oss-120b on GPUStack) runs on tei, where the key is: the code and the volume TEI go there,
# out/index/<vol>.jsonl comes back. Slots are shared with ssrq_print (data/llm_slots), EA gives way to priority jobs.
#   scripts/run_register.sh [EA_6_2_II,EA_8]
set -euo pipefail
cd "$(dirname "$0")/.."
VOLS="${1:-}"
TEI=dh@130.92.252.85
R=/home/dh/ea_print_data/register
rsync -a --delete --exclude __pycache__ ea_print/ $TEI:/home/dh/ea_print/ea_print/
rsync -a config/ $TEI:/home/dh/ea_print/config/
ssh -o BatchMode=yes $TEI "mkdir -p $R/tei $R/index"
rsync -a out/tei/ $TEI:$R/tei/
ssh -o BatchMode=yes $TEI "cd /home/dh/ea_print && . scripts/env_tei.sh && export EA_OUT_DIR=$R && \
  .venv/bin/python -m ea_print.register ${VOLS:+--volume $VOLS}"
mkdir -p out/index
rsync -a $TEI:$R/index/ out/index/
