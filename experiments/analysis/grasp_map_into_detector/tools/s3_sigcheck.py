"""段階 3 の信号の照合。s3_sigcheck.py <run>: 全フレームが 1 回ずつ在ること、今の信号との相関、信号を作った推論の val の mAP が学習の記録と同じこと。"""
import sys,json,numpy as np,contextlib,io
from pathlib import Path
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval as CE
M=Path("/home/ubuntu/slocal2/m2");S=Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-28-grasp-map-into-detector");r=sys.argv[1]
F=S.parent/"T-2026-10-18-stage2-pilot-folda/signals/final"
for part in ("val","train"):
    ps=sorted((S/"phase/raw").glob(f"{r}_{part}_*of*.npz")); z=[np.load(p) for p in ps]
    ids=[str(x) for q in z for x in q["frame_ids"]]
    n=np.load(F/f"D0_{part}.npz"); nr=np.load(F/f"D0-RT_{part}.npz"); o={x:i for i,x in enumerate(ids)}
    ix=[o[str(x)] for x in n["frame_ids"]]
    d=np.concatenate([q["d0"] for q in z])[ix]; t=np.concatenate([q["rt"] for q in z])[ix]
    bad=[x for x in ids if x[:2] in("04","05","07")]
    print(r,part,len(ids),len(set(ids)),d.shape,t.shape,"finite",np.isfinite(d).all() and np.isfinite(t).all(),"test",len(bad),"D0 mean|diff|",float(np.abs(d-n["x"]).mean()),"corr",float(np.corrcoef(d.ravel(),n["x"].ravel())[0,1]),"RT corr",float(np.corrcoef(t.ravel(),nr["x"].ravel())[0,1]))
with contextlib.redirect_stdout(io.StringIO()):
    g=COCO(str(M/"data/annotations/egosurgery_tool_folds/A/instances_val.json"));p=json.load(open(next((S/"phase/raw").glob(f"{r}_val_*_preds.json"))))
    e=CE(g,g.loadRes(p),"bbox");e.evaluate();e.accumulate();e.summarize()
f=json.load(open(S/f"runs/{r}/t1b_result.json"))["final_mAP"]
print(r,"val mAP from signals pass",e.stats[0],"recorded",f,"diff",e.stats[0]-f)
