# Source on tei:  . scripts/env_tei.sh
export EA_PDF_DIR=/mnt/wbkolleg_dh_1/tei/ea_print/pdfs
export EA_OUT_DIR=/mnt/wbkolleg_dh_1/tei/ea_print/out
export EA_IMAGE_DIR=/mnt/wbkolleg_dh_1/tei/ea_print/images
export EA_DATA_DIR=/home/dh/ea_print/data
export EA_WORKERS="${EA_WORKERS:-3}"
# GPUStack key from agentic_historian (only the two GPUSTACK lines: the file has lines bash cannot parse)
eval "$(grep -E '^GPUSTACK_(API_KEY|BASE_URL)=' /home/dh/agentic_historian/.env.gpustack | sed 's/^/export /')"
[ -n "${GPUSTACK_API_KEY:-}" ] || echo "WARNING: GPUSTACK_API_KEY not found" >&2
true
