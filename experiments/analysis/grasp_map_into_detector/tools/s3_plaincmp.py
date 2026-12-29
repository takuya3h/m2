"""段階 3 の対照。地図も interface も入れずに s3_signals.py で作った信号が、今の信号（前の契約の D0・D0-RT）と全フレームで同じ値か。"""
import numpy as np
from pathlib import Path
S=Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-28-grasp-map-into-detector");F=S.parent/"T-2026-10-18-stage2-pilot-folda/signals/final"
for part,n in(("val",1515),("train",9657)):
    z=[np.load(p) for p in sorted((S/"phase/raw").glob(f"plain_{part}_*.npz"))]
    ids=[str(x) for q in z for x in q["frame_ids"]]; assert len(ids)==len(set(ids))==n,(part,len(ids))
    o={x:i for i,x in enumerate(ids)}
    for k,f,sig in(("d0","D0","vec"),("rt","D0-RT","rt")):
        r=np.load(F/f"{f}_{part}.npz"); w=np.load(S/f"phase/signals/NOW-{sig}_{part}.npz")
        x=np.concatenate([q[k] for q in z])[[o[str(i)] for i in r["frame_ids"]]]
        print(part,f,"max|plain-final|",float(np.abs(x-r["x"]).max()),"NOW==final",np.array_equal(w["x"],r["x"]) and [*map(str,w["frame_ids"])]==[*map(str,r["frame_ids"])])
