#!/usr/bin/env bash
# 2 台の様子を 1 度に出す（andrew で動かす）。30 分ごとの見回りで使う
R=T-2027-01-01-external-detectors-fold-a
read -r -d '' X <<'Q'
echo "== $(hostname) $(date -u +%FT%TZ) load $(cut -d' ' -f1-3 /proc/loadavg) mem_avail $(awk '/MemAvail/{printf "%.0fG",$2/1048576}' /proc/meminfo) disk $(df -h --output=avail "$S" | tail -1)"
nvidia-smi --query-gpu=index,memory.used,utilization.gpu,power.draw,temperature.gpu --format=csv,noheader
for p in $(nvidia-smi --query-compute-apps=pid --format=csv,noheader); do tr '\0' ' ' < /proc/$p/cmdline | grep -oE 'edf_(det|tower|time|hold).py .*' || echo "FOREIGN $p $(cut -c1-80 /proc/$p/comm)"; done
tail -qn2 $S/queue/log_gpu*.txt; tail -qn1 $S/queue/guard_gpu*.txt 2>/dev/null
python3 - "$S" <<'P'
import json,sys,time,calendar
from pathlib import Path
N={"rfdetr":100,"dfine":36,"dfinecoco":36,"tinyformer":68}
for d in sorted(Path(sys.argv[1],"runs").glob("*_s*")):
    if "fail" in d.name or "trial" in d.name: continue
    h=json.loads((d/"history.json").read_text()) if (d/"history.json").exists() else []
    if not h: print(d.name,"まだ 0 epoch"); continue
    m=d.name.split("_")[0]; b=max(h,key=lambda r:r["trainer_mAP"]); s=sum(r["seconds_with_eval"] for r in h[-5:])/len(h[-5:]); left=N[m]-1-h[-1]["epoch"]
    age=time.time()-calendar.timegm(time.strptime(h[-1]["utc"],"%Y-%m-%dT%H:%M:%SZ"))
    print(f"{d.name} ep {h[-1]['epoch']} mAP {h[-1]['trainer_mAP']:.4f} best {b['trainer_mAP']:.4f}@{b['epoch']} loss {h[-1]['loss']:.3f} {s:.0f}s/ep 残り {left*s/3600:.1f}h 最後の記録 {age:.0f}s 前"+(" DONE" if (d/"done.json").exists() else ""))
P
Q
S=/home/ubuntu/slocal2/stage2pilot_store/$R bash -c "$X"
ssh -o BatchMode=yes -o ConnectTimeout=15 lecun "export PYTHONUTF8=1 S=/home/ubuntu/slocal/edf_T-2027-01-01-external-detectors-fold-a/store/$R; bash -s" <<< "$X" || echo "lecun の照会が失敗"
