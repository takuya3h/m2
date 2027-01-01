import sys, argparse; sys.path.insert(0,"/home/ubuntu/slocal2/m2/experiments/analysis/external_detectors_fold_a/tools")
import edf_common as C, edf_det as D, torch
from pathlib import Path
m=sys.argv[1]; key={"dfine":"dfine_l_obj2coco","rfdetr":"rfdetr_l","tinyformer":"tinyformer_l_pbm"}[m]
good=C.WEIGHT[key]
if m!="rfdetr":
    ref=torch.load(good,map_location="cpu",weights_only=False); ref=ref["ema"]["module"] if "ema" in ref else ref["model"]
    D.enter(m); import importlib, os; os.chdir(C.SRC[m]); torch.manual_seed(1)
    cfg=importlib.import_module(D.PKG[m]+".core").YAMLConfig(str(C.S/"runs/trial_dfine/config.yml") if m=="dfine" else str(C.SRC[m]/D.YML[m]))
    if "HGNetv2" in cfg.yaml_cfg: cfg.yaml_cfg["HGNetv2"]["pretrained"]=False
    net=cfg.model
else:
    ref=torch.load(good,map_location="cpu",weights_only=False)["model"]
    from rfdetr import RFDETRLarge
    net=RFDETRLarge(pretrain_weights=None,num_classes=15,device="cpu").model.model
r=D.compare_weights(net.state_dict(),ref); print("CTL",m,"読み込まないモデル pass =",r["pass"],"equal",r["equal"],"外れ",len(r["outside_classification_not_loaded"]))
C.WEIGHT[key]=Path("/nonexistent/none.pth")
run=C.S/"logs/ctl_run"/m; run.mkdir(parents=True,exist_ok=True)
a=argparse.Namespace(method=m,name="ctl",weight=key,mult=1.0,seed=42,micro=16,stop_after=1,resume=False)
try:
    (D.train_rfdetr(run,a,None) if m=="rfdetr" else D.train_ds(m,run,a,None)); print("CTL",m,"落ちなかった")
except FileNotFoundError as e: print("CTL",m,"在りもしない重み → FileNotFoundError")
