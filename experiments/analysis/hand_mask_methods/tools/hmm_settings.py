"""候補ごとの設定の表（SPEC §8 の c）。学習の前に records/settings.json へ書く。本体の .venv。

道具の定数（lr、batch、epoch の数など）は、道具のファイルから読む。重みの sha256 は、その場で計算する。"""
from __future__ import annotations

import ast
import datetime as dt
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

T = Path(__file__).resolve().parent
W = C.P / "weights"
OLD = C.S / "hand_detector_prep"
SAM = C.S / "hand_box_sam3_probe/inputs"


def consts(name):
    """道具のファイルの一番上の、値がそのまま書いてある定数。"""
    out = {}
    for n in ast.parse((T / name).read_text()).body:
        if isinstance(n, ast.Assign):
            try:
                v = ast.literal_eval(n.value)
            except ValueError:
                continue
            t = n.targets[0]
            if isinstance(t, ast.Tuple):
                out.update(zip([x.id for x in t.elts], v))
            else:
                out[t.id] = v
    return out


def weight(p, src, lic):
    return {"file": str(p), "bytes": p.stat().st_size, "sha256": C.sha256(p), "source": src, "license": lic}


def rev(p):
    return subprocess.run(["git", "-C", str(p), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()


def main():
    sys.path.insert(0, str(C.PROJ / "experiments/analysis/grasp_hand_towers_tool15/tools"))
    import ght15_tower as G
    det, sam = consts("hmm_det.py"), consts("hmm_sam.py")
    swin = Path(G.ARCHS["swinl"]["weight"])
    base = {"学習の設定": "今の手の塔と同じ", "batch": 8, "1 度に通す枚数": 2, "optimizer": "AdamW lr 1e-4、backbone ×0.1、weight decay 0.05、clip 0.01", "augmentation": f"左右反転（左右の label を入れ替え）、LSJ {G.LSJ}、色の揺らし", "評価の入力": "短辺 800・長辺 1333",
            "収束の規則": "val の mask の AP の最良が 4 epoch 更新されなければ止める。上限 36 epoch", "精度": "bfloat16", "正解": "HTS の mask"}
    coco = weight(swin, "mmdet の配布（Mask2Former Swin-L、COCO panoptic）", "Apache-2.0")
    md = next(W.glob("**/maskdino*.pth"))
    vd = next(p for p in W.glob("**/*.pkl") if p.stat().st_size and C.sha256(p).startswith("c4dd4e1f"))
    cands = {
        "C-1": {**base, "環境": ".venv", "構成": "Mask2Former Swin-L", "重み": [coco], "違い": "学習のフレームに extra を足しただけ"},
        "C-2": {**base, "環境": ".venv", "構成": "Mask2Former ＋ DINOv3 ConvNeXt-L（4 段の出力に LayerNorm を足す。drop path 0.3 は今の塔と同じ）",
                "重み": [weight(W / "dinov3-convnext-large-pretrain-lvd1689m/model.safetensors", "Hugging Face facebook/dinov3-convnext-large-pretrain-lvd1689m", "DINOv3 License"), {**coco, "使う部分": "head のうち形の合う所だけ"}], "違い": "backbone だけ"},
        "C-3": {**base, "環境": ".venv-d2", "構成": "Mask DINO Swin-L", "code": f"IDEA-Research/MaskDINO {rev(C.P / 'src/MaskDINO')}（Apache-2.0）、detectron2 {rev(C.P / 'src/detectron2')}（Apache-2.0）", "1 度に通す枚数": 1,
                "重み": [weight(md, "MaskDINO の公式の配布（COCO instance、Swin-L）", "Apache-2.0")],
                "違い": "box の学習の目標は人の bounding box（mask と組めない 84 個の mask は、この候補の学習からだけ除く）。loss の重みと query 300 は公式。クラスの層は COCO の person の行を写して始める。変形注意は fp32（公式のコードが自動混合精度を切る）、行列積は TF32"},
        "C-4": {**base, "環境": ".venv-d2", "構成": "Mask R-CNN ＋ ViTDet ViT-L（1 段の head）", "code": f"detectron2 {rev(C.P / 'src/detectron2')}（Apache-2.0）", "評価の入力": "長辺 1024（公式の設定）",
                "重み": [weight(vd, "detectron2 の公式の配布（ViTDet、Mask R-CNN ViT-L、COCO）", "Apache-2.0")],
                "違い": "box の学習の目標は C-3 と同じ。head の学習率は今の塔と同じ 1e-4、backbone ×0.1。最大の backbone の ViT-H は、試走で 1 更新 5.89 秒、1 epoch 約 2.7 時間（24 時間で 9 epoch に届かない）なので、ViT-L にした"},
        "C-5": {**base, "環境": ".venv", "構成": "Mask2Former ＋ DINOv3 ViT-L ＋ 公式の多段の部品 DINOv3_Adapter（層 5・12・18・24 の出力）", "code": f"facebookresearch/dinov3 {rev(C.P / 'src/dinov3')}（DINOv3 License）",
                "重み": [weight(W / "dinov3-vitl16-pretrain-lvd1689m/model.safetensors", "Hugging Face facebook/dinov3-vitl16-pretrain-lvd1689m", "DINOv3 License"), {**coco, "使う部分": "head のうち形の合う所だけ"}],
                "違い": "backbone と多段の部品。部品の公式のコードから変えたのは 3 点: 変形注意を mmcv の拡張で計算、backbone も学習（×0.1）、BatchNorm を GroupNorm に替える（1 度に通すのが 2 枚で統計が取れないため）"},
        "検出 RF-DETR L": {"環境": ".venv-rfdetr", "code": f"roboflow/rf-detr {rev(OLD / 'src/rf-detr')}（Apache-2.0）", "重み": [weight(OLD / "weights/rf-detr-large-2026.pth", "RF-DETR の公式の配布（COCO）", "Apache-2.0")],
                          "batch": det["BATCH"]["rfdetr"], "上限の epoch": det["EPOCHS"]["rfdetr"], "設定": "入っている版の既定（TrainConfig）: lr 1e-4、encoder 1.5e-4、層ごとの減衰 0.8、weight decay 1e-4、EMA 0.993、多尺度、反転と切り取り。4 クラスだけ、反転で左右の label を入れ替える",
                          "収束の規則": f"続く {det['SPAN']} epoch の val の bounding box の AP の伸びが {det['GAIN']} より小さくなった最初の epoch で止める。重みは val で最も良い epoch（EMA を含む公式の選び方）", "本数": "4 クラスと 1 クラス"},
        "検出 D-FINE X": {"環境": ".venv-dfine", "code": f"Peterande/D-FINE {rev(OLD / 'src/D-FINE')}（Apache-2.0）", "重み": [weight(OLD / "weights/dfine_x_coco.pth", "D-FINE の公式の配布（COCO）", "Apache-2.0")],
                         "batch": det["BATCH"]["dfine"], "上限の epoch": det["EPOCHS"]["dfine"], "入力": "640×640（学習は多尺度）", "設定": "公式の custom の設定（dfine_hgnetv2_x_custom.yml）に COCO の重みを -t で渡す。公式の batch 32（GPU 4 枚）は 1 枚に載らないので 8 にし、公式の README の線形の換算で lr 6.25e-5、backbone 6.25e-7、EMA 0.999975、warmup ×4。4 クラスだけ、反転で左右の label を入れ替える",
                         "収束の規則": "RF-DETR と同じ", "本数": "4 クラスと 1 クラス"},
        "クラスを決める部分": {"環境": ".venv", "P1": "embedding（256 次元。検出の分類の head の入力）＋位置と大きさ 6 → MLP 3 層", "P2": "同じ入力を 1 フレームの bounding box すべて → transformer encoder 2 層（256 次元、4 head）", "学習": "AdamW lr 1e-3、weight decay 1e-2、cosine、30 epoch、batch 32 フレーム。score 0.05 以上の予測のうち IoU 0.5 以上で対応したもの",
                        "epoch の選び方": "val の 4 クラスの bounding box の AP"},
        "D-1": {"環境": ".venv-sam3", "重み": [weight(SAM / "sam3_weights/sam3.pt", "Hugging Face facebook/sam3", "SAM License")], "code": f"facebookresearch/sam3 {rev(SAM / 'sam3_code')}（SAM License）", "渡し方": "前の契約の hbs_sam.py をそのまま。score 0.05 以上を 1 個ずつ", "学習": "無し"},
        "D-2": {"環境": ".venv-sam3", "重み": "D-1 と同じ重みから", "学習する部分": "prompt encoder と mask decoder（画像の encoder と neck は固定）", "optimizer": f"AdamW lr {sam['LR']}、weight decay {sam['WD']}、clip {sam['CLIP']}、warmup {sam['WARM']}、cosine", "epoch": sam["EPOCHS"], "batch": f"{sam['MICRO']} フレーム",
                "loss": f"focal {sam['FOCAL']}、dice {sam['DICE']}、IoU の L1 {sam['IOU']}", "augmentation": "左右反転、bounding box の揺らし（標準偏差 0.1 × 辺、上限 20 画素）", "epoch の選び方": "val の人の bounding box を渡したときの平均 IoU",
                "違い": "SAM 3 の公式のコードに、bounding box を渡す側の fine-tune の設定は無い。学習率・weight decay・clip・揺らしは公式の検出側の fine-tune の設定、loss は SAM 2 の公式の学習の設定から取った。epoch の数と cosine は実行者が置いた"},
        "S-1": {"環境": ".venv-sam3tr", "重み": "D-1 と同じ重みから", "code": f"同じ版の写しに 1 行の直し（tools/sam3_train.patch。推論専用の計算が学習で止まるため） {rev(C.P / 'src/sam3')}", "設定": "公式の fine-tune の設定（roboflow_v100_full_ft_100_images.yaml）に、同じファイルのコメントに在る mask の loss（focal 200、dice 10、semantic seg）を入れる",
                "batch": 1, "epoch": 2, "optimizer": "公式の値: transformer 8e-5、画像の encoder 2.5e-5（層ごとの減衰 0.9）、文の encoder 5e-6、weight decay 0.1、clip 0.1", "prompt": "HTS の 4 クラスの名前", "augmentation": "公式の大きさの揺らし。反転なし",
                "epoch の選び方": "val の mask の AP", "違い": "公式は 100 枚 × 20 epoch、GPU 2 枚。学習率の timescale・warmup・cooldown（各 20）を更新の数に比例させた"},
    }
    d = C.load(C.REC / "data.json")
    out = {"task_id": C.TASK, "written_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"), "seed": C.SEED, "train_frames": len(C.load(C.ANN / "H4_train.json")["images"]), "data_record": {k: d[k] for k in d if "sha" in k or "stems" in k}, "candidates": cands}
    C.write_json(C.REC / "settings.json", out)
    print(out["written_at"], list(cands))


if __name__ == "__main__":
    main()
