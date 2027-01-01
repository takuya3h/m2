"""GPU の記憶だけを確保して眠る（計算はしない）。利用者の指示（2027-01-01）で lecun の GPU 1 に置く。
    edf_hold.py <残す空き GiB> edf_det.py      2 つ目の引数は、順番待ち edf_slot.sh が「本契約の過程」と見分けるための印
止めるときは kill <pid>（pid は保存先の queue/hold.pid）。"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402
import torch  # noqa: E402

free, total = torch.cuda.mem_get_info()
n = int(free / 2**30 - float(sys.argv[1]))
keep = [torch.empty(2**30, dtype=torch.uint8, device="cuda") for _ in range(n)]
(C.S / "queue/hold.pid").write_text(f"{__import__('os').getpid()}\n")
print(f"確保 {len(keep)} GiB、残り {torch.cuda.mem_get_info()[0] / 2**30:.1f} GiB", flush=True)
while True:
    time.sleep(3600)
