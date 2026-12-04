#!/usr/bin/env bash
# Embeddings (qwen3-embedding-4b on GPUStack) run on tei, where the key is: code and out/split go there,
# out/embed comes back; the map (UMAP) is computed here.   scripts/run_embed.sh
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f scripts/local.sh ] && . scripts/local.sh   # EA_TEI=user@host, not in the repository
TEI="${EA_TEI:?set EA_TEI=user@host (scripts/local.sh)}"
R=/home/dh/ea_print_data/embed
rsync -a --delete --exclude __pycache__ ea_print/ $TEI:/home/dh/ea_print/ea_print/
rsync -a config/ $TEI:/home/dh/ea_print/config/
ssh -o BatchMode=yes $TEI "mkdir -p $R/split $R/embed"
rsync -a --delete out/split/ $TEI:$R/split/
ssh -o BatchMode=yes $TEI "cd /home/dh/ea_print && . scripts/env_tei.sh && export EA_OUT_DIR=$R && .venv/bin/python -m ea_print.embed"
mkdir -p out/embed
rsync -a $TEI:$R/embed/ out/embed/
.venv/bin/python -m ea_print.embmap
