"""最良の epoch と最後の epoch の重みを平均する（SWA の最も簡単な形）。使い方: avg_ckpt.py <ckpt の場所> <出力>"""
import sys

import torch

src, out = sys.argv[1:3]
a, b = (torch.load(f"{src}/{n}.pth", map_location="cpu") for n in ("best", "last"))
s = a["state_dict"]
for k, v in s.items():
    if v.is_floating_point():
        s[k] = (v.double() + b["state_dict"][k].double()).div(2).to(v.dtype)
a["epoch"] = f"mean({a.get('epoch')},{b.get('epoch')})"
torch.save(a, out)
print(out, a["epoch"])
