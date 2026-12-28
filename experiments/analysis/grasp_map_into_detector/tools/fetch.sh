#!/usr/bin/env bash
# lecun と andrew の間の受け渡し（どちらも削除はしない）。 fetch.sh tools|maps|sha|runs
set -euo pipefail
source "$(dirname "$0")/env_det.sh"; cd $M
L=/home/ubuntu/slocal/gmd_T-2026-12-28; R=experiments/analysis/grasp_map_into_detector; RS=(rsync -a -e 'ssh -o BatchMode=yes')
case $1 in
  tools) "${RS[@]}" --exclude=__pycache__ $R/tools $R/configs lecun:$L/m2/$R/ ;;
  maps)
    mkdir -p $S/maps/lecun
    python - $S $L <<'P'
import json, sys
from pathlib import Path
S, L = Path(sys.argv[1]), sys.argv[2]
for p in sorted((S / "maps").glob("view_*.json")):
    d = json.loads(p.read_text())
    d["maps"] = f"{L}/store/maps/" + Path(d["maps"]).name
    (S / "maps/lecun" / p.name).write_text(json.dumps(d))
P
    "${RS[@]}" $S/maps/lecun/ lecun:$L/store/maps/
    shift; for f in "$@"; do "${RS[@]}" --partial $S/maps/$f lecun:$L/store/maps/ & done; wait ;;
  sha) ssh -o BatchMode=yes lecun "cd $L/store/maps && sha256sum *_train.npy *_val.npy" > $S/logs/maps_sha_lecun.txt; (cd $S/maps && sha256sum -c $S/logs/maps_sha_lecun.txt) ;;
  runs)
    mkdir -p $S/runs $S/ckpt $S/logs/reads $O/runs
    "${RS[@]}" --exclude='smoke*' --exclude='*.moved' --ignore-existing lecun:$L/store/ckpt/ $S/ckpt/
    "${RS[@]}" --exclude='smoke*' --exclude='*.moved' lecun:$L/store/runs/ $S/runs/
    "${RS[@]}" --exclude='smoke*' --exclude='*.moved' lecun:$L/m2/$R/runs/ $O/runs/
    "${RS[@]}" lecun:$L/store/logs/reads/ $S/logs/reads_lecun/ ;;
esac
