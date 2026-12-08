"""八次元の信号を受ける界面つき検出塔のモデル設定を作る（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task B-1）。

過去の測定の設定 configs/stage2pilot/pd_{clsbias_lin,film}_d9.py を写し、``signal_dim=9`` を ``signal_dim=8`` に替える
（ほかは一字も変えない。差の行数を確かめる）。出力は本契約の出力先の tools/configs/（configs/stage2pilot は変えない）。

    .venv/bin/python experiments/analysis/dia_p2t_offline_test/tools/make_configs.py
"""
from __future__ import annotations

import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

DIM = 8
OUT = C.TOOLS / "configs"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rec = {}
    for iface in ("clsbias_lin", "film"):
        src = C.ROOT / f"configs/stage2pilot/pd_{iface}_d9.py"
        text = src.read_text()
        old = f'    interface="{iface}", signal_dim=9,\n'
        assert text.count(old) == 1, (src, text.count(old))
        body = text.replace(old, f'    interface="{iface}", signal_dim={DIM},\n')
        head = (f"# 自動生成（{C.TOOLS.relative_to(C.ROOT)}/make_configs.py）。非公式 {C.TASK_ID}。\n"
                f"# 元: configs/stage2pilot/pd_{iface}_d9.py（sha256 {C.sha256(src)}）。差は signal_dim=9 を {DIM} にした一行だけ\n")
        dst = OUT / f"pd_{iface}_d{DIM}.py"
        dst.write_text(head + body)
        diff = [d for d in difflib.unified_diff(text.splitlines(), body.splitlines(), lineterm="", n=0)
                if d[:1] in "+-" and not d.startswith(("+++", "---"))]
        assert len(diff) == 2, diff
        rec[iface] = {"src": str(src.relative_to(C.ROOT)), "src_sha256": C.sha256(src),
                      "dst": str(dst.relative_to(C.ROOT)), "dst_sha256": C.sha256(dst), "changed_lines": diff}
        print(dst.relative_to(C.ROOT), diff)
    C.write_json(C.DEST / "b_configs.json", rec)


if __name__ == "__main__":
    main()
