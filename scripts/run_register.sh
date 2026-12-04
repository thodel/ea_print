#!/usr/bin/env bash
# Register parsing (gpt-oss-120b on GPUStack) runs on tei, where the key is: the code and the volume TEI go there,
# out/index/<vol>.jsonl comes back. Slots are shared with ssrq_print (data/llm_slots), EA gives way to priority jobs.
# The job runs detached on tei (nohup), so a dropped SSH connection does not kill it; this script polls until it ends.
#   scripts/run_register.sh [EA_6_2_II,EA_8]
set -euo pipefail
cd "$(dirname "$0")/.."
VOLS="${1:-}"
[ -f scripts/local.sh ] && . scripts/local.sh   # EA_TEI=user@host, not in the repository
TEI="${EA_TEI:?set EA_TEI=user@host (scripts/local.sh)}"
R=/home/dh/ea_print_data/register
SSH="ssh -n -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30"
TAG="${VOLS:-all}"; TAG="${TAG//,/_}"
rsync -a --delete --exclude __pycache__ ea_print/ $TEI:/home/dh/ea_print/ea_print/
rsync -a config/ $TEI:/home/dh/ea_print/config/
# a job for the same volume(s) still running on tei (an earlier try whose SSH dropped): wait for it, do not start another
RUNNING="pgrep -f 'python -m ea_print[.]register ${VOLS:+--volume $VOLS}\$' >/dev/null"
if ! $SSH $TEI "$RUNNING"; then
  $SSH $TEI "mkdir -p $R/tei $R/index $R/logs && rm -f $R/logs/$TAG.rc"
  rsync -a out/tei/ $TEI:$R/tei/
  $SSH $TEI "cd /home/dh/ea_print && . scripts/env_tei.sh && export EA_OUT_DIR=$R && \
    setsid nohup sh -c '.venv/bin/python -m ea_print.register ${VOLS:+--volume $VOLS}; echo \$? > $R/logs/$TAG.rc' \
    > $R/logs/$TAG.log 2>&1 < /dev/null &"
fi
while :; do
  rc=$($SSH $TEI "cat $R/logs/$TAG.rc 2>/dev/null || echo running" 2>/dev/null || echo unreachable)
  case "$rc" in running|unreachable) sleep 60 ;; *) break ;; esac
done
$SSH $TEI "tail -3 $R/logs/$TAG.log" || true
[ "$rc" = 0 ] || exit "$rc"
mkdir -p out/index
until rsync -a $TEI:$R/index/ out/index/; do sleep 60; done
