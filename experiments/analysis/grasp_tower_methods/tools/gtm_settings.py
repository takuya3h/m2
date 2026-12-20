"""条件ごとの設定の表と、base との差（SPEC 5.2・5.5 節、完了判定 c・i）。本体の .venv、CPU だけ。
    gtm_settings.py write              表を records/settings.json に書く（学習の前）。2 点を変えた写しで、差が 2 つ出ることも見る
    gtm_settings.py runs <run> ...     学習が実際に使った設定（config.json と condition.json）を base の run と比べる"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402
import gtm_conds as K  # noqa: E402

WHAT = {
    "G0": "base。手の 2 channel を入力に足す（足した分の重みは 0 から）", "G1": "手の情報を渡さない", "G2": "渡す手の mask を正解にする（学習も評価も）", "G3": "extra を足さない",
    "G4": "手の channel を別の conv に通して backbone の最初の層の出力に足す（入力の channel の代わり）", "G5": "手の mask を縮めて特徴に掛け、元の特徴に足す（入力の channel の代わり）",
    "G6": "手の mask の下の特徴をまとめたものを decoder の query に足す（入力の channel の代わり）", "G7": "手の特徴を query にした cross attention を足す", "G8": "手の塔の query embedding と bounding box を decoder が参照する",
    "G9": "境界の予測の下の特徴から query の最初の値を作る", "G10": "手の近くの crop を拡大したものも把持塔に通す", "G11": "フレーム全体を 1080×1920 で通す（学習の LSJ は 1472）", "G12": "手が無い側の持たれた術具を罰する loss を足す",
}


def flat(d, pre=""):
    out = {}
    for k, v in d.items():
        out.update(flat(v, f"{pre}{k}.") if isinstance(v, dict) else {pre + k: v})
    return out


def table(cond):
    import gtm_tower as T
    fixed = C.load(T.Z.OUT)
    g = T.G
    return {"条件": dict(cond), "学習": dict(T.SETTINGS), "optimizer": {"種類": "AdamW", "lr": 1e-4, "weight_decay": 0.05, "backbone の lr の倍率": 0.1, "足した部品の lr の倍率": 1.0, "clip": 0.01, "学習率を下げる": "しない"},
            "LSJ": {k: (list(v) if isinstance(v, tuple) else v) for k, v in g.LSJ.items()}, "評価の入力": {"短辺": g.T.SHORT, "長辺": g.T.LONG}, "drop_path": 0.3, "教師": {"規則": "gtm_teacher.py（今の把持塔と同じ規則）", "境界の半径": 4},
            "部品の値": {"crop の広げ方": fixed["crop"]["factor"], "手が無いの閾値": fixed["threshold"]["tau"], "crop の端": T.EDGE, "重なりの IoU": T.NMS_IOU, "重なりの、小さい側の面積に対する割合": T.NMS_IOS},
            "重み": {"backbone": "DINOv3 ConvNeXt-L " + T.M.B.WEIGHT_SHA["cnxl"], "head": "COCO の Mask2Former Swin-L " + g.ARCHS["swinl"]["sha256"]}}


def write():
    import gtm_tower as T
    base = table(K.resolve("G0"))
    rows = {}
    for c in K.CONDS:
        d = K.diff(flat(base), flat(table(K.resolve(c))))
        rows[c] = {"変える点": WHAT[c], "seed": [42, 43, 44] if c == "G0" else [42], "base との差": d, "差の数": len(d)}
    two = {**K.resolve("G0"), "hand": "none", "coco": True}
    ctl = K.diff(flat(base), flat(table(two)))
    old = C.load(C.PROJ / "experiments/phase1/ght15_G3x_all_seed42/config.json")
    res = {"task_id": C.TASK, "written_at": C.now(), "base": base, "conditions": rows, "control_two_changes": {"差": ctl, "差の数": len(ctl)},
           "derived": "表の外で、変える点から決まって動くもの: G-1 は入力が 3 channel、G-2 は信号のファイル、G-3 は注釈のファイルと 1 epoch の更新の数、G-10 は 1 更新に通す画像（全体 8 枚 ＋ crop 8 枚）と評価の予測の集め方、G-11 は学習の LSJ（1024 → 1472）と評価の大きさ",
           "parts": T.M.__doc__, "crop_and_merge": T.__doc__,
           "base_vs_current_tower": {"同じ": {k: old[k] for k in ("tower", "aug", "batch", "micro_batch", "amp", "max_epochs", "patience", "input_eval", "seed", "val_frames")},
                                     "違う": {"backbone": ["Swin-L（COCO の Mask2Former の重み）", "DINOv3 ConvNeXt-L（手の塔 C-2 と同じ。4 段の出力に LayerNorm）"], "渡す手の信号": ["今の手の塔 H4x（交差適合）", "新しい手の塔 C-2 の構成（交差適合）"], "学習のフレーム": [old["train_frames"], 11848],
                                            "backbone の学習率の倍率の書き方": ["Swin の層の名前ごと（×0.1、norm は減衰 0）", "C-2 と同じ（×0.1、norm と層の倍率は減衰 0、足した LayerNorm は ×1.0）"]}},
           "hand_towers": {"H-1": {"seed": [43, 44], "videos": "all", "台": "andrew", "C-2 との差": ["seed"]}, "H-2": {"seed": [42], "videos": ["H1", "H2"], "C-2 との差": ["学習の動画"]},
                           "共通": "前の契約の C-2 と同じ道具（hmm_tower.py）・同じ引数（--tower H4 --arch cnxl --aug lsj --micro 2 --workers 8）・同じ注釈（H4_train.json・H4_val.json）"}}
    C.write_json(C.REC / "settings.json", res)
    for c, r in rows.items():
        print(c, r["差の数"], r["base との差"])
    print("対照", len(ctl), ctl)


SKIP = {"run", "host", "cuda_visible_devices", "git_commit", "init", "code_sha256", "wandb_mode"}


def runs(names):
    def cfg(n):
        c = C.load(C.RUNS / n / "config.json")
        return {**{k: v for k, v in c.items() if k not in SKIP}, "condition": c["init"]["gtm_condition"], "values": c["init"]["gtm_values"], "gtm_code": c["init"]["gtm_code_sha256"]["gtm_model.py"], "gtm_tower": c["init"]["gtm_code_sha256"]["gtm_tower.py"]}
    base = cfg(names[0])
    return {n: K.diff(flat(base), flat(cfg(n))) for n in names[1:]}


if __name__ == "__main__":
    if sys.argv[1] == "write":
        write()
    else:
        for n, d in runs(sys.argv[2:]).items():
            print(n, len(d), {k: [str(x)[:80] for x in v] for k, v in d.items()})
