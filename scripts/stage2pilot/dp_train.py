"""DP（検出から工程）の界面の恒等性・学習・評価（非公式 T-2026-10-18-stage2-pilot-folda、Task D と F）。

本体の .venv で動かす。受け取り手は確定塔の時間ヘッド（凍結・eval）、入力は写した特徴。

    identity --type D2                       学習前の出力が塔単独と一致するか、界面を零でない値にすると変わるか
    train    --type D2 --arm gt --seed 42    一本の腕を学び、val で評価する（ExperimentManager の実験フォルダ）

型（SPEC §3）と腕（SPEC §4 Task F）:
    D1-L1 concat、D0 / D-GT（15）      D1-L2 concat、D0-RT（3840）     D2 film、D0 / D-GT（15）
    D3-L1 attn、D0-INST から埋め込みを除いたもの / D-GT-INST（15 + 4 + 出所の印 1）
    D3-L2 attn、D0-INST（15 + 4 + 256 + 出所の印 1）
    空 empty、予測-noCF pred_noCF、正解 gt、予測-CF pred_CF、正解予測-CF gtpred_CF（正解が先）

止め方（方向と学習範囲ごとに一つ。DP は W1 だけ）: 学習率一定、val の macro Jaccard が patience epoch
改善しなければ止める、上限 max_epochs。最良の時点は学習した epoch の val の macro Jaccard で選ぶ。

直しの契約（T-2026-10-19-stage2-pilot-fix-epoch4-shuffle）で足した引数。渡さなければ従来の経路のまま:
    --fixed-epochs N   N epoch 学習し、途中で止めず、最良の回を選ばずに N epoch 目の状態を結果にする
    --task-id / --exp-prefix   run の契約の識別子と名前の接頭辞（界面の重みは stage2pilot_store/<task-id>/dp_ckpt）
    --smoke            --fixed-epochs の短い試走の印（名前に _smoke、config に smoke: true）
    腕 shuffle         予測-noCF と同じ信号の値を、フレームとの対応だけ入れ替えたもの（stage2pilot_store/<直しの契約>/signals/shuffle）

契約 T-2026-10-19-stage2-pilot-four-new-types で足した型（SPEC §3.3〜3.5、§4）。x(t) は 32 次元
［予測の半分 16 = D0 の 15 と旗｜正解の半分 16 = D-GT の 15 と旗］で、使わない半分は旗ごと 0、空の腕はすべて 0:
    LC logit_corr、TH tool_hist（カードどおり）、TH-NG tool_hist_nogate（ゲートなし版）
ゲートを持つ型（TH）は tanh(α) を epoch ごとに logs/history.json に書く。既存の型の経路は変えない。

契約 T-2026-10-31-grasp-pilot-probe で足した型（SPEC §3.1、案 A）。x(t) は 30 次元
［予測の半分 15 = g の 14 と旗｜正解の半分 15 = g の 14 と旗］。旗は信号のファイルの flag（注釈のあるフレームで 1）:
    GA concat（D1 と同じ界面、入力 30 次元）。腕は空と正解だけ（予測の半分は二本目の契約）
    --grasp-signal-dir   g_{train,val}.npz の置き場（GA のときだけ要る。既定は無い）
    --grasp-pred-dir     G の予測の g の置き場（契約 T-2026-11-01-grasp-pilot-g で足した。GA の予測の腕のときだけ要る）
                         g_pred_noCF_{part}.npz・g_pred_CF_{part}.npz・g_shuffle_{part}.npz（frame_ids、x (N, 14)、flag）
GA は epoch ごとの界面の重みの絶対値の最大と L2 ノルムを logs/history.json に書く。

契約 T-2026-11-06-grasp-pilot-arms（SPEC §3.1）で足した引数。渡さなければ従来の経路（旗あり 30 次元）のまま:
    --grasp-no-flag   GA の x(t) を旗なしの 28 次元［予測の 14｜正解の 14］にする（train と identity）。信号のファイルの flag は読まない

契約 T-2026-11-01-stage2-w23-bengio（SPEC §3.1）で足した学習範囲。渡さなければ（既定 W1）従来の経路のまま:
    --scope W2   界面 ＋ 時間ヘッドの最後の段（refine_stages の最後の要素の全体）を学ぶ（train と identity）
    --scope W3   界面 ＋ 時間ヘッドの全体を学ぶ
                 受け取り手の学習率と重み減衰は RECEIVER（5e-4、0.01）。時間ヘッドは W1 と同じく eval（dropout なし）。
                 --fixed-epochs と組で使う。界面の重みの置き場に受け取り手の状態も書く
    scopes       学ぶパラメータの名前の集合を型と学習範囲ごとに出し、SPEC §3.1 の定義（名前の接頭辞）と比べる（学習しない）
    identity --arms   調べる腕を並べる（--arm より優先）

契約 T-2026-11-09-grasp-roitoken-transition-pilot（SPEC §3.2、案 3）で足した型。渡さなければ従来の経路のまま:
    RT roitoken（dp_model.RoiTokens）。x(t) は J 個のトークン ×［ROI の平均 C｜幾何 6｜有無 1］
    --rt-dir       材料の置き場（tok/tok_<源>_<層>_<part>.npy、b4/boxes_<源>_<part>.npz・frame_ids・shuffle_idx・has_gt）
    --rt-layer     layer4（C 2048）か layer3（C 1024）
    --rt-content   roi_geo（ROI ＋ 幾何）か roi（ROI だけ）
    --rt-k         K（注意の次元）
    腕: empty = T0（5 個とも空）、pred_CF = TG（train は pred_CF、val は確定）、geo = TGeo（ROI を 0）、union = TU（器具の和集合の
        枠 1 個、残り 4 個は空）、shuffle = TRand（目録の mapping の枠でこのフレームの特徴を切る）、gt = 参照段 正解、
        gtpred_CF = 参照段 正解 ⊕ 予測（10 個、正解が先）。参照段の 2 腕は把持の注釈のある行でだけ学び（交差エントロピー）評価する
        （平滑化の項は全行のまま）。RT は epoch ごとの界面の重みの L2 ノルムと出力射影の絶対値の最大を logs/history.json に書く

同じ契約（SPEC §3.3、案 5）で足した型。渡さなければ従来の経路のまま:
    TW transwin（dp_model.TransWindow）。x(t) は窓の k 個の時点 ×［特徴 D｜有無 1］
    --tw-dir       材料の置き場（seq/seq_<腕>_k<k>_<part>.npz、b4/has_gt_<part>.npy）
    --tw-form      a（5 チャネルの地図を 8×8 に縮めた 320 次元）か b（変化の特徴 39 次元）
    --tw-L         窓の秒（8 → k = 4、32 → k = 16）。S_0（empty）と S_1（t1）は L に依らない
    --tw-k         K（注意の次元）
    腕: empty = S_0（k = 1 の空の列）、t1 = S_1（時刻 t だけ）、pred_CF = S_W（窓の列。train は pred_CF、val は確定）、
        perm = S_W-perm、union = S_W-U、shuffle = S_W-R、gt = 参照段 正解、gtpred_CF = 参照段 正解 ⊕ 予測（各時点で正解が先）。
        参照段の扱いは RT と同じ。W2・W3 では epoch ごとに時間ヘッドの重みの変化の L2 ノルムも logs/history.json に書く

契約 T-2026-11-09-grasp-pilot-converge（SPEC §3.1）で足した学習の長さの規則。渡さなければ従来の経路のまま:
    --converge   収束規則（ConvergeRule、CONVERGE の値）。各 epoch の val の macro Jaccard を主指標にし、最良を min_delta 以上
                 上回れば改善。patience epoch 改善が無ければ全群の学習率を lr_factor 倍に一度、さらに patience epoch 改善が
                 無ければ打ち切る。上限 max_epochs。結果と界面の重み（checkpoint）は val の Jaccard が最良の epoch の状態。
                 epoch ごとに学習率と、界面の出力射影の重み（RT・TW は iface.out.weight、GA は iface.weight）の絶対値の最大と
                 L2、TW の相対時刻の埋め込みの標準偏差を logs/history.json に書く。W2・W3 でも --fixed-epochs の代わりに使える

契約 T-2026-11-20-grasp-hand-graph-pilot（SPEC §4・§5・§6）で足した型と引数。渡さなければ従来の経路のまま:
    GR graph（dp_model.ToolHandGraph）。x(t) は［術具の節 N 行｜自分の左手・右手の節 2 行］× 27（有無・特徴・辺の重み）
    --gr-dir        材料の置き場（graph/<腕>_<part>.npz: frame_ids、x (F, 32, 27)。術具の行は得点の高い順に 30 まで、手の行は 30・31）
    --gr-N          術具の節の上限 N（10 か 30。x の先頭 N 行を使う）
    --gr-L          伝播の段数 L（1 か 2）
    腕: empty = A0（節なし）、D・DG・DH・DGH・DGH-U・DGH-noCF・DGH-GT（SPEC §5 の表。材料のファイル名がそのまま腕の名前）。
        参照段の行の絞りは無い（全行で学び評価する）。epoch ごとに界面の L2 と出力射影の絶対値の最大を logs/history.json に書く
    --ckpt-dir         界面の重みの置き場（既定は従来どおり stage2pilot_store/<task-id>/dp_ckpt）
    --save-last-probs  最後の epoch の val の確率（predictions/val_probs_last.npz）と値（metrics の last）も保存する

契約 T-2026-11-21-grasp-hand-graph-t2p-match（SPEC §3.1・§5.1・§6）で足した腕と引数。渡さなければ従来の経路のまま:
    GR の腕   D・DG・DH・DGH・DGH-U の -noCF・-CF・-S（入れ替え）。材料のファイル名がそのまま腕の名前（DGH-noCF は従来の名前）
    --record-epochs E ...   --fixed-epochs と組で使う。epoch E ごとに val の確率（predictions/val_probs_ep<E>.npz）と値・界面の零初期化の
                            層の大きさ・optimizer の群ごとの学習率（metrics_ep<E>.json）を保存し、optimizer の群ごとの学習率・weight decay・
                            パラメータの名前を config の optim_groups に書く

契約 T-2026-11-21-grasp-hand-irn-hice-htt-pilot（SPEC §4・§5）で足した型。渡さなければ従来の経路のまま:
    IRN irn・HiCE hice・HTT htt（dp_model.IRNIface・HiCEIface・HTTIface）。入力・腕・引数は GR と同じ（--gr-dir・--gr-N・--gr-L、
        x(t) は GR と同じ材料の配列）。--gr-L は IRN では相互作用の注意の段数、HiCE では注意の段数、HTT では MLP の隠れ層の数

契約 T-2026-12-08-offline-redo-aux-arms-bengio（SPEC §4）で足した引数（train と identity）。渡さなければ従来の経路のまま:
    --head-ckpt PATH   受け取り手の時間ヘッドの checkpoint（stage1_ptower の best.pth、state["model"]）。既定は確定塔の時間ヘッド
    --head-offline     受け取り手の TeCNO を因果でない形（causal=False、参照を過去と未来の両側に）で組む。
                       評価の記録（eval_recipe）の推論の規約を offline と書く
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from egosurgery.metrics.phase import PhaseEvaluator  # noqa: E402
from stage2pilot import common as C  # noqa: E402
from stage2pilot.dp_model import DPReceiver  # noqa: E402

FINAL = C.STORE / "signals/final"
CF = C.STORE / "signals/cf"
SHUF = C.FIX_STORE / "signals/shuffle"
NT = 15
# 型 → (界面, 信号の種類, 予測の信号名, 正解の信号名, トークンの基底次元)
TYPES = {
    "D1-L1": ("concat", "vec", "D0", "D-GT", None),
    "D1-L2": ("concat", "vec", "D0-RT", None, None),
    "D2": ("film", "vec", "D0", "D-GT", None),
    "D3-L1": ("attn", "tok", "D0-INST", "D-GT-INST", NT + 4),
    "D3-L2": ("attn", "tok", "D0-INST", None, NT + 4 + 256),
    "LC": ("logit_corr", "x32", "D0", "D-GT", None),
    "TH": ("tool_hist", "x32", "D0", "D-GT", None),
    "TH-NG": ("tool_hist_nogate", "x32", "D0", "D-GT", None),
    "GA": ("concat", "g30", None, "GRASP-GT", None),
    "RT": ("roitoken", "rt", None, None, None),
    "TW": ("transwin", "tw", None, None, None),
    "GR": ("graph", "gr", None, None, None),
    "IRN": ("irn", "gr", None, None, None),
    "HiCE": ("hice", "gr", None, None, None),
    "HTT": ("htt", "gr", None, None, None),
}
G30_HALF = 14 + 1                                          # g の 14 と旗。予測の半分が先、正解の半分が後
GRASP_DIR = None                                           # --grasp-signal-dir（GA のときだけ）
GRASP_PRED_DIR = None                                      # --grasp-pred-dir（GA の予測の腕のときだけ）
GRASP_NO_FLAG = False                                      # --grasp-no-flag（GA を旗なしの 28 次元にする）
RT = {"dir": None, "layer": None, "content": None, "k": None}  # --rt-*（RT のときだけ）
TW = {"dir": None, "form": None, "L": None, "k": None}  # --tw-*（TW のときだけ）
GR = {"dir": None, "N": None, "L": None, "k": 64}      # --gr-*（GR のときだけ。K は SPEC §4.3 の 64）
GR_ARMS = ("D", "DG", "DH", "DGH", "DGH-U", "DGH-noCF", "DGH-GT")
# 契約 T-2026-11-21-grasp-hand-graph-t2p-match の腕（noCF・CF・入れ替え S）。DGH-noCF は GR_ARMS に在る
GR_ARMS_T2P = tuple(f"{c}-{s}" for c in ("D", "DG", "DH", "DGH", "DGH-U") for s in ("noCF", "CF", "S")
                    if f"{c}-{s}" not in GR_ARMS)
GR_ROWS = 30                                               # 材料の術具の行の数（N の上限）。手の行は 30・31
VLM_DIR = None                                             # --vlm-dir（VLM キャプション信号の置き場。既定 None で従来経路）
VLM_ARMS = ("vlm_ko", "vlm_otsu", "vlm_hei", "vlm_ko_shuf", "vlm_otsu_shuf", "vlm_hei_shuf")
X32_HALF = NT + 1                                          # 15 と旗。予測の半分が先、正解の半分が後
ARMS = ("empty", "pred_noCF", "gt", "pred_CF", "gtpred_CF", "shuffle", "geo", "union", "t1", "perm") + GR_ARMS + GR_ARMS_T2P + VLM_ARMS
# 止め方の規則（DP・W1）。最初の腕を回す前に固定する
STOP = {"lr": 5e-4, "weight_decay": 0.01, "patience": 10, "max_epochs": 100, "smoothing_weight": 0.3}
SCOPES = ("W1", "W2", "W3")
# W2・W3 の受け取り手（時間ヘッド）の学習率と重み減衰（契約 T-2026-11-01-stage2-w23-bengio、SPEC §3.1・§2）
RECEIVER = {"lr": 5e-4, "weight_decay": 0.01}
# 収束規則（契約 T-2026-11-09-grasp-pilot-converge、SPEC §3.1。結果を見て変えない）
CONVERGE = {"patience": 8, "lr_factor": 0.1, "max_epochs": 120, "min_delta": 1e-4}
# 受け取り手の差し替え（--head-ckpt・--head-offline。契約 T-2026-12-08-offline-redo-aux-arms-bengio）。既定は確定塔の時間ヘッド（因果）
HEAD = {"ckpt": None, "offline": False}


def head_ckpt_path():
    return Path(HEAD["ckpt"]) if HEAD["ckpt"] else C.PT_HEAD_CKPT


def load_receiver_head(device="cuda"):
    """受け取り手の時間ヘッド。引数を渡さなければ従来どおり C.load_ptower_head。"""
    if HEAD["ckpt"] is None and not HEAD["offline"]:
        return C.load_ptower_head(device=device)
    from egosurgery.models.heads.tecno_head import TeCNO
    model = TeCNO(**C.PT_ARCH, causal=not HEAD["offline"])
    state = torch.load(head_ckpt_path(), map_location="cpu")
    model.load_state_dict(state["model"])
    return model.to(device).eval()


class ConvergeRule:
    """SPEC §3.1 の収束規則。step(score) は (改善したか, 行動) を返す。行動は None・"drop"（学習率を落とす）・"stop"。

    学習（cmd_train）と規則の対照（人工の記録）が同じこの実装を通る。
    """

    def __init__(self, patience=CONVERGE["patience"], min_delta=CONVERGE["min_delta"]):
        self.patience, self.min_delta = patience, min_delta
        self.best, self.stale, self.dropped, self.epoch = -float("inf"), 0, None, 0

    def step(self, score):
        self.epoch += 1
        improved = score > self.best + self.min_delta
        if improved:
            self.best, self.stale = score, 0
        else:
            self.stale += 1
        action = None
        if self.stale >= self.patience:
            action = "stop" if self.dropped is not None else "drop"
            if action == "drop":
                self.dropped, self.stale = self.epoch, 0
        return improved, action


def out_weight(model):
    """界面の出力射影の重み（RT・TW は iface.out.weight、GA などの concat は iface.weight）。持たない型は None。"""
    if hasattr(model.iface, "out"):
        return model.iface.out.weight
    if isinstance(model.iface, nn.Conv1d):
        return model.iface.weight
    return None


def iface_norms(model):
    w = out_weight(model)
    out = {} if w is None else {"out_w_max_abs": float(w.detach().abs().max()), "out_w_l2": float(w.detach().norm())}
    if hasattr(model.iface, "rel"):
        out["rel_std"] = float(model.iface.rel.detach().std())
    return out


def optim_groups(model, opt):
    """optimizer の群ごとの学習率・weight decay・パラメータの名前（--record-epochs のとき config に書く）。"""
    name = {id(p): n for n, p in model.named_parameters()}
    return [{"lr": g["lr"], "weight_decay": g["weight_decay"], "n_tensors": len(g["params"]),
             "n_params": int(sum(p.numel() for p in g["params"])), "names": sorted(name[id(p)] for p in g["params"])}
            for g in opt.param_groups]


def last_norms(model):
    """界面の零初期化の層（陽性対照で乱数にする層）の大きさ。"""
    name = {id(p): n for n, p in model.named_parameters()}
    ps = [p.detach() for p in model.iface_last_params()]
    return {"last_params": [name[id(p)] for p in model.iface_last_params()],
            "last_l2": float(torch.sqrt(sum((p.float() ** 2).sum() for p in ps))),
            "last_weight_l2": float(ps[0].float().norm()), "last_weight_max_abs": float(ps[0].abs().max())}


def record_epoch(exp_dir, epoch, val, probs, model, opt):
    """--record-epochs: その epoch の val の確率と値、零初期化の層の大きさ、群ごとの学習率を保存する。"""
    (exp_dir / "predictions").mkdir(parents=True, exist_ok=True)
    np.savez(exp_dir / f"predictions/val_probs_ep{epoch}.npz", **{v: p.astype(np.float32) for v, p in probs.items()})
    C.write_json(exp_dir / f"metrics_ep{epoch}.json",
                 {"epoch": epoch, "phase_jaccard": val["phase_jaccard"], "phase_accuracy": val["phase_accuracy"],
                  "phase_macro_f1": val["phase_macro_f1"], "phase_per_class_jaccard": val["phase_per_class_jaccard"],
                  "per_video": val["per_video"], "iface_last": last_norms(model),
                  "optim_lr": [g["lr"] for g in opt.param_groups], "optim_weight_decay": [g["weight_decay"] for g in opt.param_groups]})


def inst_name(base, variant):
    return base if base != "D0-INST" or variant == "literal" else "D0-INST-UQ"


def sources(type_name, arm, part, variant):
    """腕の信号の出所の並び [(ファイル, 正解か), ...]。空の腕は []。"""
    _, kind, pred, gt, _ = TYPES[type_name]
    if kind == "g30":
        if arm == "empty":
            return []
        out = []
        if arm in ("gt", "gtpred_CF"):
            if GRASP_DIR is None:
                raise SystemExit("GA は --grasp-signal-dir を渡す")
            out.append((Path(GRASP_DIR) / f"g_{part}.npz", True))
        if arm != "gt":
            if GRASP_PRED_DIR is None:
                raise SystemExit("GA の予測の腕は --grasp-pred-dir を渡す")
            name = {"pred_noCF": "pred_noCF", "pred_CF": "pred_CF", "gtpred_CF": "pred_CF", "shuffle": "shuffle"}[arm]
            out.append((Path(GRASP_PRED_DIR) / f"g_{name}_{part}.npz", False))
        return out
    pred = inst_name(pred, variant)
    final_pred = (FINAL / f"{pred}_{part}.npz", False)
    pred_src = (CF / f"{pred}_train.npz", False) if (part == "train" and arm.endswith("_CF")) else final_pred
    if arm == "empty":
        return []
    if arm == "pred_noCF":
        return [final_pred]
    if arm == "shuffle":
        return [(SHUF / f"{pred}_{part}.npz", False)]
    if arm == "pred_CF":
        return [pred_src]
    if gt is None:
        raise ValueError(f"{type_name} に正解の腕は無い")
    gt_src = (FINAL / f"{gt}_{part}.npz", True)
    if arm == "gt":
        return [gt_src]
    return [gt_src, pred_src]                              # gtpred_CF: 正解が先


def load_npz(path):
    with np.load(path) as d:
        ids = [str(f) for f in d["frame_ids"]]
        return {f: i for i, f in enumerate(ids)}, d["x"].astype(np.float32), (d["count"] if "count" in d else None)


class Signals:
    """フレーム名 → 信号。vec は (S,)、tok は (K, D) と有効の印。"""

    def __init__(self, type_name, arm, part, variant):
        self.iface, self.kind, pred, _, self.tok_base = TYPES[type_name]
        self.is_vlm = False
        if VLM_DIR is not None:
            self._init_vlm(type_name, arm, part)
            return
        if self.kind == "rt":
            self._init_rt(arm, part)
            return
        if self.kind == "tw":
            self._init_tw(arm, part)
            return
        if self.kind == "gr":
            self._init_gr(arm, part)
            return
        self.srcs = sources(type_name, arm, part, variant)
        self.loaded = [(load_npz(p), is_gt) for p, is_gt in self.srcs]
        if self.kind == "g30":
            self.no_flag = GRASP_NO_FLAG
            self.half = 14 if self.no_flag else G30_HALF
            self.flags = [None] * len(self.srcs) if self.no_flag else [_load_flag(p) for p, _ in self.srcs]
            self.dim = 2 * self.half
            self.pred_dim = None
            return
        pred_path = FINAL / f"{inst_name(pred, variant)}_{part}.npz"
        with np.load(pred_path) as d:
            self.pred_dim = int(d["x"].shape[-1]) if self.kind == "vec" else None
        if self.kind == "x32":
            assert all(x.shape[-1] == NT for (_, x, _), _ in self.loaded)
            self.dim = 2 * X32_HALF
        else:
            self.dim = (sum(x.shape[-1] for (_, x, _), _ in self.loaded) or self.pred_dim) if self.kind == "vec" \
                else self.tok_base + 1

    def _init_rt(self, arm, part):
        """RT の腕の x(t)（N, J, C + 7）と、参照段の行の印（把持の注釈のある行）。"""
        if None in RT.values():
            raise SystemExit("RT は --rt-dir・--rt-layer・--rt-content・--rt-k を渡す")
        base, layer = Path(RT["dir"]), RT["layer"]
        if arm == "pred_noCF" and part == "train":
            raise SystemExit("RT の train の予測は pred_CF（交差適合）だけ")
        self.srcs = []

        def load(path):
            self.srcs.append((path, "gt" in path.name))
            return np.load(path)
        frames = [str(f) for f in load(base / f"b4/frame_ids_{part}.npy")]
        self.ix = {f: i for i, f in enumerate(frames)}

        def slots(src, shuffle=False, roi=True):
            tok = load(base / f"tok/tok_{'shuffle' if shuffle else src}_{layer}_{part}.npy").astype(np.float32)
            bx = load(base / f"b4/boxes_{src}_{part}.npz")
            geom, pres = bx["geom"], bx["present"].astype(np.float32)
            if shuffle:
                sidx = load(base / f"b4/shuffle_idx_{part}.npy")
                geom, pres = geom[sidx], pres[sidx]
            return np.concatenate([tok if roi else np.zeros_like(tok), geom, pres[..., None]], -1)
        n = len(frames)
        self.tok_dim = 2048 if layer == "layer4" else 1024
        self.rowmask = None
        if arm == "empty":
            x = np.zeros((n, 5, self.tok_dim + 7), np.float32)
        elif arm in ("pred_CF", "pred_noCF"):
            x = slots("pred")
        elif arm == "geo":
            x = slots("pred", roi=False)
        elif arm == "shuffle":
            x = slots("pred", shuffle=True)
        elif arm == "union":
            tok = load(base / f"tok/tok_union_{layer}_{part}.npy").astype(np.float32)
            bx = load(base / f"b4/boxes_pred_{part}.npz")
            x = np.zeros((n, 5, self.tok_dim + 7), np.float32)
            x[:, :1] = np.concatenate([tok, bx["ugeom"], bx["upresent"].astype(np.float32)[..., None]], -1)
        elif arm in ("gt", "gtpred_CF"):
            x = slots("gt")
            if arm == "gtpred_CF":
                x = np.concatenate([x, slots("pred")], 1)
            self.rowmask = load(base / f"b4/has_gt_{part}.npy").astype(bool)
        else:
            raise SystemExit(f"RT に腕 {arm} は無い")
        self.x_rt = x
        self.slots = x.shape[1]
        self.dim = self.tok_dim + 7
        self.pred_dim = None

    def _init_tw(self, arm, part):
        """TW の腕の x(t)（N, k, D + 1）と、参照段の行の印（把持の注釈のある行）。"""
        if None in (TW["dir"], TW["form"], TW["k"]) or (TW["L"] is None and arm not in ("empty", "t1")):
            raise SystemExit("TW は --tw-dir・--tw-form・--tw-k（S_0・S_1 以外は --tw-L も）を渡す")
        base = Path(TW["dir"])
        self.srcs = []
        k = {8: 4, 32: 16}.get(TW["L"])

        def load(name):
            path = base / f"seq/seq_{name}_{part}.npz"
            self.srcs.append((path, name.startswith("GT")))
            with np.load(path) as d:
                return np.concatenate([d[TW["form"]].astype(np.float32), d["flag"].astype(np.float32)[..., None]], -1)
        frames = [str(f) for f in np.load(base / f"b4/frame_ids_{part}.npy")]
        self.ix = {f: i for i, f in enumerate(frames)}
        self.rowmask = None
        if arm == "empty":
            x = np.zeros_like(load("S1_k1"))
        elif arm == "t1":
            x = load("S1_k1")
        elif arm in ("pred_CF", "perm", "union", "shuffle", "gt", "gtpred_CF"):
            name = {"pred_CF": "SW", "perm": "SWperm", "union": "SWU", "shuffle": "SWR", "gt": "GT", "gtpred_CF": "GT"}[arm]
            x = load(f"{name}_k{k}")
            if arm == "gtpred_CF":
                x = np.concatenate([x, load(f"SW_k{k}")], -1)
            if arm in ("gt", "gtpred_CF"):
                self.rowmask = np.load(base / f"b4/has_gt_{part}.npy").astype(bool)
        else:
            raise SystemExit(f"TW に腕 {arm} は無い")
        self.x_rt = x
        self.slots = x.shape[1]
        self.dim = x.shape[2]
        self.pred_dim = None

    def _init_gr(self, arm, part):
        """GR の腕の x(t)（F, N + 2, 27）。空の腕（A0）は D の材料と同じフレームで全部 0。"""
        if None in (GR["dir"], GR["N"], GR["L"]):
            raise SystemExit("GR は --gr-dir・--gr-N・--gr-L を渡す")
        if arm != "empty" and arm not in GR_ARMS + GR_ARMS_T2P:
            raise SystemExit(f"GR に腕 {arm} は無い")
        path = Path(GR["dir"]) / "graph" / f"{'D' if arm == 'empty' else arm}_{part}.npz"
        self.srcs = [] if arm == "empty" else [(path, arm == "DGH-GT")]
        with np.load(path) as d:
            frames = [str(f) for f in d["frame_ids"]]
            x = d["x"].astype(np.float32)
        assert x.shape[1] == GR_ROWS + 2 and x.shape[2] == 27, x.shape
        n = GR["N"]
        x = np.concatenate([x[:, :n], x[:, GR_ROWS:GR_ROWS + 2]], 1)
        if arm == "empty":
            x = np.zeros_like(x)
        self.ix = {f: i for i, f in enumerate(frames)}
        self.rowmask = None
        self.x_rt = x
        self.slots, self.dim, self.pred_dim = x.shape[1], x.shape[2], None

    def _init_vlm(self, type_name, arm, part):
        """VLM キャプション信号（--vlm-dir）。D1-L2/D2 は vec (N, 3128)、D3-L2 は tok (N, 4, 1024) + mask (N, 4)。"""
        if type_name not in ("D1-L2", "D2", "D3-L2"):
            raise SystemExit(f"--vlm-dir は D1-L2/D2/D3-L2 のみ対応: {type_name}")
        if arm != "empty" and arm not in VLM_ARMS:
            raise SystemExit(f"--vlm-dir に腕 {arm} は無い")
        prefix = "tok" if self.kind == "tok" else "vec"
        name_map = {
            "empty": "ko",
            "vlm_ko": "ko", "vlm_otsu": "otsu", "vlm_hei": "hei",
            "vlm_ko_shuf": "ko_shuffle", "vlm_otsu_shuf": "otsu_shuffle", "vlm_hei_shuf": "hei_shuffle",
        }
        path = Path(VLM_DIR) / f"{prefix}_{name_map[arm]}_{part}.npz"
        self.is_vlm = True
        self.vlm_empty = (arm == "empty")
        self.srcs = [] if self.vlm_empty else [(path, False)]
        with np.load(path) as d:
            ids = [str(f) for f in d["frame_ids"]]
            x = d["x"].astype(np.float32)
            mask = d["mask"].astype(bool) if "mask" in d else None
        self.vlm_ix = {f: i for i, f in enumerate(ids)}
        self.vlm_x = None if self.vlm_empty else x
        self.vlm_mask = None if self.vlm_empty else mask
        self.dim = int(x.shape[-1])
        self.pred_dim = self.dim if self.kind == "vec" else None
        self.rowmask = None

    def model_kwargs(self):
        if self.kind == "gr":
            return {"gr": {"n_tools": GR["N"], "layers": GR["L"], "k": GR["k"]}}
        if self.kind == "tw":
            return {"tw": {"slots": self.slots, "k": TW["k"]}}
        if self.kind != "rt":
            return {}
        return {"rt": {"tok_dim": self.tok_dim, "slots": self.slots, "use_geo": RT["content"] == "roi_geo", "k": RT["k"]}}

    def files(self):
        return [{"path": str(p), "sha256": C.sha256(p), "gt": g} for p, g in self.srcs]

    def layout_g30(self):
        """x(t) の 30 次元（旗なしは 28 次元）の各半分の出所（GA だけ）。旗は信号のファイルの flag。"""
        h, flag0 = self.half, ("none (no flag column)" if self.no_flag else "0")
        halves = {"pred": {"cols": [0, h], "source": None, "flag": flag0},
                  "gt": {"cols": [h, 2 * h], "source": None, "flag": flag0}}
        for p, is_gt in self.srcs:
            halves["gt" if is_gt else "pred"].update(
                source=str(p), flag=flag0 if self.no_flag else "file flag (annotated frame = 1)")
        return halves

    def layout(self):
        """x(t) の 32 次元の各半分の出所と旗（x32 の型だけ。SPEC Task C-3 の記録）。"""
        halves = {"pred": {"cols": [0, X32_HALF], "source": None, "flag": 0},
                  "gt": {"cols": [X32_HALF, 2 * X32_HALF], "source": None, "flag": 0}}
        for p, is_gt in self.srcs:
            halves["gt" if is_gt else "pred"].update(source=str(p), flag=1)
        return halves

    def for_frames(self, frames):
        if getattr(self, "is_vlm", False):
            rows = [self.vlm_ix[f] for f in frames]
            if self.vlm_empty:
                if self.kind == "vec":
                    return torch.zeros(len(frames), self.dim), None
                return torch.zeros(len(frames), 0, self.dim), torch.zeros(len(frames), 0, dtype=torch.bool)
            if self.kind == "vec":
                return torch.from_numpy(self.vlm_x[rows]), None
            return torch.from_numpy(self.vlm_x[rows]), torch.from_numpy(self.vlm_mask[rows])
        if self.kind in ("rt", "tw", "gr"):
            rows = [self.ix[f] for f in frames]
            m = None if self.rowmask is None else torch.from_numpy(self.rowmask[rows])
            return torch.from_numpy(self.x_rt[rows]), m
        if self.kind == "g30":
            out = np.zeros((len(frames), self.dim), np.float32)
            for ((ix, x, _), is_gt), flag in zip(self.loaded, self.flags):
                off = self.half if is_gt else 0
                rows = [ix[f] for f in frames]
                out[:, off:off + 14] = x[rows]
                if flag is not None:
                    out[:, off + 14] = flag[rows]
            return torch.from_numpy(out), None
        if self.kind == "x32":
            out = np.zeros((len(frames), self.dim), np.float32)
            for (ix, x, _), is_gt in self.loaded:
                off = X32_HALF if is_gt else 0
                out[:, off:off + NT] = x[[ix[f] for f in frames]]
                out[:, off + NT] = 1.0
            return torch.from_numpy(out), None
        if self.kind == "vec":
            if not self.loaded:
                return torch.zeros(len(frames), self.dim), None
            cols = []
            for (ix, x, _), _ in self.loaded:
                cols.append(x[[ix[f] for f in frames]])
            return torch.from_numpy(np.concatenate(cols, 1)), None
        toks, masks = [], []
        for (ix, x, cnt), is_gt in self.loaded:
            rows = [ix[f] for f in frames]
            t = x[rows][:, :, :self.tok_base]
            flag = np.full(t.shape[:2] + (1,), 1.0 if is_gt else 0.0, np.float32)
            toks.append(np.concatenate([t, flag], -1))
            k = t.shape[1]
            masks.append(np.arange(k)[None, :] < cnt[rows][:, None] if cnt is not None
                         else np.ones((len(rows), k), bool))
        if not toks:
            return torch.zeros(len(frames), 0, self.dim), torch.zeros(len(frames), 0, dtype=torch.bool)
        return torch.from_numpy(np.concatenate(toks, 1)), torch.from_numpy(np.concatenate(masks, 1))


def _load_flag(path):
    with np.load(path) as d:
        return d["flag"].astype(np.float32)


def build_data(videos, sig, feats, device):
    data = []
    for video, frames, labels in C.phase_sequences(videos):
        x = torch.from_numpy(np.stack([feats[f] for f in frames])).to(device)
        s, m = sig.for_frames(frames)
        data.append((video, x, s.to(device), None if m is None else m.to(device), torch.from_numpy(labels).to(device)))
    return data


@torch.no_grad()
def evaluate(model, data, names):
    model.eval()
    ev = PhaseEvaluator(num_classes=len(names), class_names=names)
    per_video, probs = {}, {}
    for video, x, s, m, y in data:
        out = model(x, s, m)[-1][0]                        # (9, T)
        pred = out.argmax(0).cpu().numpy()
        yy = y.cpu().numpy()
        if getattr(model, "iface_type", None) in ("roitoken", "transwin") and m is not None:
            keep = m.cpu().numpy()                         # RT の参照段: 把持の注釈のある行でだけ評価する
            pred, yy = pred[keep], yy[keep]
        ev.update(pred, yy, video_id=video)
        one = PhaseEvaluator(num_classes=len(names), class_names=names)
        one.update(pred, yy, video_id=video)
        r = one.compute()
        per_video[video] = {"phase_jaccard": r["phase_jaccard"], "phase_accuracy": r["phase_accuracy"]}
        probs[video] = torch.softmax(out, 0).T.cpu().numpy()
    res = ev.compute()
    res["per_video"] = per_video
    return res, probs


@torch.no_grad()
def max_logit_diff(model_a, model_b_head, data):
    d = 0.0
    for _, x, s, m, _ in data:
        a = model_a(x, s, m)[-1]
        b = model_b_head(x.T[None])[-1]
        d = max(d, float((a - b).abs().max()))
    return d


def trainable_report(model):
    """学習するパラメータ（requires_grad）の名前の集合が、界面のパラメータの名前の集合と一致するか（Task C-2）。

    陽性対照として、受け取り手のパラメータを一つ混ぜた集合では一致しないことも返す。
    """
    trainable = sorted(n for n, p in model.named_parameters() if p.requires_grad)
    iface = sorted(f"iface.{n}" for n, _ in model.iface.named_parameters())
    mixed = sorted(set(trainable) | {next(f"head.{n}" for n, _ in model.head.named_parameters())})
    return {"trainable_names": trainable, "iface_names": iface, "equal": trainable == iface,
            "equal_with_one_head_param_mixed": mixed == iface}


def apply_scope(model, scope):
    """学習範囲の受け取り手のモジュールを学ぶ（requires_grad）。W1 は何もしない。学ぶ受け取り手のパラメータを返す。"""
    if scope == "W1":
        return []
    module = model.head.refine_stages[-1] if scope == "W2" else model.head
    params = list(module.parameters())
    for p in params:
        p.requires_grad_(True)
    return params


def scope_report(model, scope):
    """学ぶパラメータの名前の集合が SPEC §3.1 の定義と一致するか（Task C-2）。

    定義は名前の接頭辞で引く（apply_scope のモジュールからの引き方とは別の経路）:
    W1 = 界面、W2 = 界面 ＋ ``head.refine_stages.<最後>.``、W3 = 界面 ＋ ``head.``。
    陽性対照として、定義の外のパラメータを一つ混ぜた集合では一致しないことも返す（W3 は外のパラメータが無いので、
    実在しない名前を一つ混ぜる）。
    """
    names = [n for n, _ in model.named_parameters()]
    trainable = sorted(n for n, p in model.named_parameters() if p.requires_grad)
    last = len(model.head.refine_stages) - 1
    prefix = {"W1": (), "W2": (f"head.refine_stages.{last}.",), "W3": ("head.",)}[scope]
    expected = sorted(n for n in names if n.startswith("iface.") or n.startswith(prefix))
    outside = [n for n in names if n not in expected]
    extra = outside[0] if outside else "head.__not_a_parameter__"
    mixed = sorted(set(trainable) | {extra})
    receiver = [n for n in trainable if n.startswith("head.")]
    return {"scope": scope, "definition_prefixes": ["iface.", *prefix], "trainable_names": trainable,
            "expected_names": expected, "equal": trainable == expected, "n_trainable": len(trainable),
            "n_receiver_trainable": len(receiver),
            "receiver_trainable_params": int(sum(p.numel() for n, p in model.named_parameters() if n in receiver)),
            "mixed_name": extra, "equal_with_one_outside_mixed": mixed == expected}


def setup_common(device="cuda"):
    import stage1_ptower as base
    base.deterministic(42)
    names = C.phase_names()
    split = C.fold_a()
    feats = C.load_features()
    head = load_receiver_head(device=device)
    return names, split, feats, head


def cmd_identity(a):
    names, split, feats, head = setup_common()
    out = {"task_id": a.task_id, "type": a.type, "inst_variant": a.inst_variant}
    arms = [a.arm] if a.arm else [arm for arm in ("pred_noCF", "gt") if not (arm == "gt" and TYPES[a.type][3] is None)]
    if TYPES[a.type][1] == "g30" and not a.arm:
        arms = ["empty", "gt"]
    if a.arms:
        arms = a.arms
    if a.scope != "W1":
        out["scope"] = a.scope
    for arm in arms:
        sig = Signals(a.type, arm, "val", a.inst_variant)
        torch.manual_seed(0)
        model = DPReceiver(head, TYPES[a.type][0], sig.dim, **sig.model_kwargs()).cuda()
        apply_scope(model, a.scope)
        data = build_data(split["val"], sig, feats, "cuda")
        base_res, _ = evaluate(model, data, names)
        diff = max_logit_diff(model, head, data)
        extra = {}
        if sig.kind == "g30":
            extra = {"x_layout": sig.layout_g30(), "trainable": trainable_report(model),
                     "perturbed_params": [n for n, p in model.named_parameters()
                                          if any(p is q for q in model.iface_last_params())]}
        if sig.kind == "rt":
            extra = {"rt": {**RT, **sig.model_kwargs()["rt"]}, "trainable": trainable_report(model),
                     "rowmask_rows": None if sig.rowmask is None else int(sig.rowmask.sum()),
                     "perturbed_params": [n for n, p in model.named_parameters()
                                          if any(p is q for q in model.iface_last_params())]}
        if sig.kind == "tw":
            extra = {"tw": {**TW, **sig.model_kwargs()["tw"], "in_dim": sig.dim}, "trainable": trainable_report(model),
                     "rowmask_rows": None if sig.rowmask is None else int(sig.rowmask.sum()),
                     "perturbed_params": [n for n, p in model.named_parameters()
                                          if any(p is q for q in model.iface_last_params())]}
        if sig.kind == "gr":
            extra = {"gr": {**GR, **sig.model_kwargs()["gr"], "in_dim": sig.dim, "slots": sig.slots},
                     "trainable": trainable_report(model),
                     "perturbed_params": [n for n, p in model.named_parameters()
                                          if any(p is q for q in model.iface_last_params())]}
        if sig.kind == "x32":
            extra = {"x_layout": sig.layout(), "trainable": trainable_report(model), "gate_init": model.gate_values(),
                     "perturbed_params": [n for n, p in model.named_parameters()
                                          if any(p is q for q in model.iface_last_params())]}
        with torch.no_grad():
            g = torch.Generator().manual_seed(1234)
            for p in model.iface_last_params():
                p.copy_((torch.randn(p.shape, generator=g) * a.perturb_scale).to(p.device))
        pert, _ = evaluate(model, data, names)
        pdiff = max_logit_diff(model, head, data)
        out[arm] = {**extra, "signal_files": sig.files(), "dim": sig.dim,
                    "iface_params": int(sum(p.numel() for p in model.iface.parameters())),
                    "identity_jaccard": base_res["phase_jaccard"], "identity_accuracy": base_res["phase_accuracy"],
                    "identity_max_abs_logit_diff": diff,
                    "jaccard_equals_taskB": base_res["phase_jaccard"] == C.PT_RECORD["phase_jaccard"],
                    "perturb_scale": a.perturb_scale, "positive_jaccard": pert["phase_jaccard"],
                    "positive_accuracy": pert["phase_accuracy"], "positive_max_abs_logit_diff": pdiff}
        if a.scope != "W1":
            out[arm]["scope_check"] = scope_report(model, a.scope)
    C.write_json(a.out, out)
    print(json.dumps(out, ensure_ascii=False)[:1500])


def class_weights(train_data, n):
    counts = np.bincount(np.concatenate([d[4].cpu().numpy() for d in train_data]), minlength=n)
    w = np.divide(1.0, counts, out=np.zeros(len(counts)), where=counts > 0)
    return w / w[w > 0].mean(), counts


def cmd_train(a):
    from omegaconf import (
        OmegaConf,  # noqa: F401  (ExperimentManager.save_config が使う)
    )

    from egosurgery.utils import tracking
    from egosurgery.utils.experiment_manager import ExperimentManager
    names, split, feats, head = setup_common()
    random.seed(a.seed)
    np.random.seed(a.seed)
    torch.manual_seed(a.seed)
    sig_tr = Signals(a.type, a.arm, "train", a.inst_variant)
    sig_va = Signals(a.type, a.arm, "val", a.inst_variant)
    assert sig_tr.dim == sig_va.dim
    tr_videos = C.assert_no_test(split["train"], "dp_train/train")
    va_videos = C.assert_no_test(split["val"], "dp_train/val")
    model = DPReceiver(head, TYPES[a.type][0], sig_tr.dim, **sig_tr.model_kwargs()).cuda()
    train_data = build_data(split["train"], sig_tr, feats, "cuda")
    val_data = build_data(split["val"], sig_va, feats, "cuda")
    weights, counts = class_weights(train_data, len(names))
    ce = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device="cuda"))
    params = [p for p in model.iface.parameters()]
    if a.scope == "W1":
        opt = torch.optim.AdamW(params, lr=STOP["lr"], weight_decay=STOP["weight_decay"])
    else:
        recv_params = apply_scope(model, a.scope)
        opt = torch.optim.AdamW([{"params": params},
                                 {"params": recv_params, "lr": RECEIVER["lr"], "weight_decay": RECEIVER["weight_decay"]}],
                                lr=STOP["lr"], weight_decay=STOP["weight_decay"])
    head_digest = C.sha256(head_ckpt_path())
    head_state0 = {k: v.clone() for k, v in model.head.state_dict().items()}
    fixed = a.fixed_epochs
    max_epochs = fixed or a.max_epochs or STOP["max_epochs"]
    stop_rule = {**STOP, "max_epochs": max_epochs, "lr_schedule": "constant",
                 "selection": "val macro Jaccard, trained epochs only"}
    if fixed:
        stop_rule = {**STOP, "patience": None, "max_epochs": fixed, "fixed_epochs": fixed, "lr_schedule": "constant",
                     "selection": f"none (state after epoch {fixed})"}
    rule = None
    if a.converge:
        max_epochs = CONVERGE["max_epochs"]
        rule = ConvergeRule()
        stop_rule = {**STOP, "patience": None, "converge": CONVERGE, "max_epochs": max_epochs,
                     "lr_schedule": f"constant, × {CONVERGE['lr_factor']} once after {CONVERGE['patience']} epochs without improvement",
                     "stop": f"{CONVERGE['patience']} more epochs without improvement after the drop, or max_epochs",
                     "selection": "best val macro Jaccard (improvement = above best + min_delta)"}
    cfg = {"task_id": a.task_id, "unofficial": f"非公式（{a.task_id}）", "direction": "DP",
           "type": a.type, "interface": TYPES[a.type][0], "arm": a.arm, "seed": a.seed, "scope": "W1",
           "inst_variant": a.inst_variant, "signal_dim": sig_tr.dim,
           "signals_train": sig_tr.files(), "signals_val": sig_va.files(),
           "receiver": {"head": str(head_ckpt_path()), "head_sha256": head_digest, "cache": str(C.PT_CACHE),
                        "cache_sha256": C.sha256(C.PT_CACHE), "mode": "frozen, eval (dropout off)"},
           "stop_rule": stop_rule, **({"result_selection": "final_epoch"} if fixed else {}),
           "class_counts": counts.tolist(), "class_weights": weights.tolist(),
           "videos": {"train": tr_videos, "val": va_videos}, "smoke": bool(a.max_epochs or a.smoke),
           "iface_params": int(sum(p.numel() for p in params))}
    if sig_tr.kind == "g30":
        cfg.update(x_layout={"train": sig_tr.layout_g30(), "val": sig_va.layout_g30()}, trainable=trainable_report(model),
                   grasp_signal_dir=str(GRASP_DIR), grasp_pred_dir=str(GRASP_PRED_DIR))
        if GRASP_NO_FLAG:
            cfg.update(grasp_no_flag=True)
    if sig_tr.kind == "x32":
        cfg.update(x_layout={"train": sig_tr.layout(), "val": sig_va.layout()}, trainable=trainable_report(model))
    if sig_tr.kind == "tw":
        cfg.update(tw={**TW, **sig_tr.model_kwargs()["tw"], "in_dim": sig_tr.dim}, trainable=trainable_report(model),
                   rowmask_rows={"train": None if sig_tr.rowmask is None else int(sig_tr.rowmask.sum()),
                                 "val": None if sig_va.rowmask is None else int(sig_va.rowmask.sum())})
    if sig_tr.kind == "gr":
        cfg.update(gr={**GR, **sig_tr.model_kwargs()["gr"], "in_dim": sig_tr.dim, "slots": sig_tr.slots},
                   trainable=trainable_report(model))
    if sig_tr.kind == "rt":
        cfg.update(rt={**RT, **sig_tr.model_kwargs()["rt"]}, trainable=trainable_report(model),
                   rowmask_rows={"train": None if sig_tr.rowmask is None else int(sig_tr.rowmask.sum()),
                                 "val": None if sig_va.rowmask is None else int(sig_va.rowmask.sum())})
    if VLM_DIR is not None:
        cfg.update(vlm_dir=str(VLM_DIR))
    if HEAD["ckpt"] is not None or HEAD["offline"]:
        cfg["receiver"].update(head_ckpt_arg=HEAD["ckpt"], head_offline=HEAD["offline"],
                               temporal="offline (non-causal TeCNO)" if HEAD["offline"] else "online causal TeCNO")
    if a.scope != "W1":
        sc = scope_report(model, a.scope)
        cfg.update(scope=a.scope, scope_check=sc, receiver_optim={**RECEIVER, "optimizer": "AdamW（界面と別の群）"},
                   receiver_trainable_params=sc["receiver_trainable_params"])
        cfg["receiver"]["mode"] = (f"trained ({a.scope}: " + ("last refine stage" if a.scope == "W2" else "whole temporal head")
                                   + "), eval (dropout off)")
        if not sc["equal"]:
            raise SystemExit(f"学ぶ集合が定義と一致しない: {a.scope}")
    if a.record_epochs:
        cfg.update(record_epochs=sorted(set(a.record_epochs)), steps_per_epoch=len(train_data),
                   optim_groups=optim_groups(model, opt), iface_last_init=last_norms(model))
    rt_desc = f"-{RT['layer']}-{RT['content']}-K{RT['k']}" if sig_tr.kind == "rt" else ""
    if sig_tr.kind == "tw":
        rt_desc = f"-{a.scope}-{TW['form']}" + ("" if a.arm in ("empty", "t1") else f"-L{TW['L']}") + f"-K{TW['k']}"
    if sig_tr.kind == "gr":
        rt_desc = f"-{a.scope}-N{GR['N']}-L{GR['L']}"
    desc =f"{a.type}{rt_desc}{'-noflag' if GRASP_NO_FLAG else ''}_{a.arm}" + (f"_ep{fixed}" if fixed else "") + ("_conv" if a.converge else "") + ("_smoke" if a.max_epochs or a.smoke else "")
    manager = ExperimentManager(C.ROOT / "experiments", "phase1", a.exp_prefix, desc, a.seed)
    manager.setup(cfg)
    run = tracking.init(manager.exp_id, config=cfg, group=a.task_id, job_type=a.exp_prefix, exp_dir=manager.exp_dir)
    if run is None:
        raise RuntimeError("W&B tracking could not start; no experiment executed")
    init_res, _ = evaluate(model, val_data, names)
    init_gate = model.gate_values()
    init_norms = iface_norms(model) if rule else None
    lr_drop_epoch = None
    best, best_score, stale, stopped, history, no_grad_steps = None, -1.0, 0, None, [], 0
    started = time.monotonic()
    ckpt = (Path(a.ckpt_dir) if a.ckpt_dir else C.STORE.parent / a.task_id / "dp_ckpt") / f"{manager.exp_id}.pth"
    ckpt.parent.mkdir(parents=True, exist_ok=True)
    for epoch in range(1, max_epochs + 1):
        model.train()
        order = list(range(len(train_data)))
        random.shuffle(order)
        total = 0.0
        for i in order:
            _, x, s, m, y = train_data[i]
            outs = model(x, s, m)
            if sig_tr.kind in ("rt", "tw") and m is not None:     # RT・TW の参照段: 把持の注釈のある行でだけ学ぶ
                loss = sum(ce(o[0].T[m], y[m]) for o in outs)
            else:
                loss = sum(ce(o[0].T, y) for o in outs)
            for o in outs:
                logp = F.log_softmax(o, dim=1)
                loss = loss + STOP["smoothing_weight"] * F.mse_loss(
                    logp[:, :, 1:], logp[:, :, :-1].detach(), reduction="none").clamp(max=16).mean()
            if not torch.isfinite(loss):
                raise RuntimeError(f"非数の損失 epoch {epoch}")
            total += float(loss)
            if not loss.requires_grad:
                # 界面に入力が届かない（D3 の空の腕はトークン 0 個で出力が特徴そのもの）。更新しない
                no_grad_steps += 1
                continue
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        val, probs = evaluate(model, val_data, names)
        score = val["phase_jaccard"]
        gate = model.gate_values()
        history.append({"epoch": epoch, "train_loss": total / len(order), "val_jaccard": score,
                        "val_accuracy": val["phase_accuracy"], **({"gate": gate} if gate else {})})
        if sig_tr.kind == "g30":
            w = model.iface.weight.detach()
            history[-1].update(iface_max_abs=float(w.abs().max()), iface_l2=float(w.norm()))
        if sig_tr.kind == "tw" and a.scope != "W1":
            now = model.head.state_dict()
            history[-1].update(head_delta_l2=float(torch.sqrt(sum(((now[k2].float() - v.float()) ** 2).sum()
                                                                    for k2, v in head_state0.items()))))
        if sig_tr.kind in ("rt", "tw", "gr"):
            history[-1].update(iface_l2=float(torch.sqrt(sum((p.detach() ** 2).sum() for p in model.iface.parameters()))),
                               iface_out_max_abs=float(model.iface.out.weight.detach().abs().max()))
        if a.record_epochs and epoch in a.record_epochs:
            record_epoch(manager.exp_dir, epoch, val, probs, model, opt)
        tracking.log({"train/loss": total / len(order), "val/jaccard": score, "val/accuracy": val["phase_accuracy"],
                      **({f"gate/{k}": v for k, v in gate.items()} if gate else {})}, step=epoch)
        if rule:
            improved, action = rule.step(score)
            history[-1].update(lr=[g["lr"] for g in opt.param_groups], improved=improved, **iface_norms(model))
        # --fixed-epochs: 最良の回を選ばず、最後の epoch の状態を結果にする（界面の重みと確率もその状態）
        if improved if rule else ((epoch == fixed) if fixed else score > best_score):
            best_score, stale = score, 0
            best = {**val, "epoch": epoch}
            best_probs = probs
            state = {"iface": model.iface.state_dict(), "epoch": epoch, "type": a.type, "arm": a.arm,
                     "seed": a.seed, "signal_dim": sig_tr.dim}
            if a.scope != "W1":
                state.update(scope=a.scope, receiver=model.head.state_dict())
            torch.save(state, ckpt)
            if rule:
                best_norms = iface_norms(model)
        else:
            stale += 1
        if rule:
            if action == "drop":
                for g in opt.param_groups:
                    g["lr"] *= CONVERGE["lr_factor"]
                lr_drop_epoch = epoch
                history[-1].update(lr_after=[g["lr"] for g in opt.param_groups])
            elif action == "stop":
                stopped = epoch
                break
        elif not fixed and stale >= STOP["patience"]:
            stopped = epoch
            break
    head_unchanged = all(torch.equal(v, model.head.state_dict()[k]) for k, v in head_state0.items())
    metrics = {"phase_jaccard": best["phase_jaccard"], "phase_accuracy": best["phase_accuracy"],
               "phase_macro_f1": best["phase_macro_f1"], "best_epoch": best["epoch"],
               **({"result_selection": "final_epoch", "result_epoch": best["epoch"]} if fixed else {}),
               "per_video": best["per_video"], "init_phase_jaccard": init_res["phase_jaccard"],
               "init_phase_accuracy": init_res["phase_accuracy"], "epochs_run": epoch, "early_stopped_epoch": stopped,
               "reached_epoch_cap": stopped is None and epoch == max_epochs,
               "elapsed_seconds": time.monotonic() - started, "receiver_unchanged": head_unchanged,
               "steps_without_grad": no_grad_steps,
               "iface_params": cfg["iface_params"], "iface_ckpt": str(ckpt), "iface_ckpt_sha256": C.sha256(ckpt)}
    if init_gate:
        metrics.update(init_gate=init_gate, gate_by_epoch={h["epoch"]: h["gate"] for h in history})
    if rule:
        metrics.update(result_selection="best_val_jaccard", result_epoch=best["epoch"], lr_drop_epoch=lr_drop_epoch,
                       converge=CONVERGE, norms={"init": init_norms, "best": best_norms, "final": iface_norms(model)})
    if a.scope != "W1":
        trained = {n[len("head."):] for n in cfg["scope_check"]["trainable_names"] if n.startswith("head.")}
        now = model.head.state_dict()
        outside = [k for k in head_state0 if k not in trained]
        metrics.update(scope=a.scope, receiver_trained_changed=any(not torch.equal(head_state0[k], now[k]) for k in trained),
                       receiver_outside_scope_unchanged=all(torch.equal(head_state0[k], now[k]) for k in outside),
                       receiver_outside_scope_n=len(outside))
    if a.arm == "empty":
        metrics["negative_control"] = negative_control(a, model, ckpt, head, split, feats, names)
    manager.log_metrics(metrics)
    manager.log_per_class_ap(best["phase_per_class_jaccard"])
    manager.log_eval_recipe({"test_cfg": {"task": "phase", "inference_protocol": "offline" if HEAD["offline"] else "online_causal",
                                          "jaccard_mode": "strict", "split": "val"}})
    C.write_json(manager.exp_dir / "logs/history.json", history)
    np.savez(manager.exp_dir / "predictions/val_probs_best.npz",
             **{v: p.astype(np.float32) for v, p in best_probs.items()})
    if a.save_last_probs:
        # 最後の epoch の状態（学習を終えた時点）の val の確率と値。metrics.json は best の値のまま、last を足す
        np.savez(manager.exp_dir / "predictions/val_probs_last.npz", **{v: p.astype(np.float32) for v, p in probs.items()})
        last = {"epoch": epoch, "phase_jaccard": val["phase_jaccard"], "phase_accuracy": val["phase_accuracy"],
                "phase_per_class_jaccard": val["phase_per_class_jaccard"], "per_video": val["per_video"]}
        C.write_json(manager.exp_dir / "metrics_last.json", last)
    how = (f"{fixed} epoch 学習し途中で止めない。結果は {fixed} epoch 目の状態（最良の回を選ばない）。" if fixed
           else "val だけで評価し選ぶ。")
    if rule:
        how = (f"収束規則（停滞 {CONVERGE['patience']} epoch で学習率 × {CONVERGE['lr_factor']} を一度、再停滞で打ち切り、上限 "
               f"{CONVERGE['max_epochs']}）。結果は val の Jaccard が最良の epoch {best['epoch']}（学習率を落とした epoch {lr_drop_epoch}）。")
    scope_text = "受け取り手は確定塔の時間ヘッド（凍結）。界面だけを学ぶ（W1）。" if a.scope == "W1" else (
        f"受け取り手は確定塔の時間ヘッド（eval、dropout なし）。界面と時間ヘッドの"
        f"{'最後の段' if a.scope == 'W2' else '全体'}を学ぶ（{a.scope}、受け取り手の学習率 {RECEIVER['lr']}）。")
    (manager.exp_dir / "notes.md").write_text(
        f"# 非公式（{a.task_id}） DP {a.type}{'（旗なし 28 次元）' if GRASP_NO_FLAG else ''} {a.arm} seed {a.seed}"
        f"{'' if a.scope == 'W1' else ' ' + a.scope}\n\n"
        f"{scope_text}{how}test は通していない。\n"
        + (f"受け取り手の時間ヘッドを差し替えた: {head_ckpt_path()}（{'offline、因果でない TeCNO' if HEAD['offline'] else '因果の TeCNO'}）。\n"
           if HEAD["ckpt"] is not None or HEAD["offline"] else "") +
        f"{'result' if fixed else 'best'} epoch {best['epoch']} / val macro Jaccard {best['phase_jaccard']} / "
        f"accuracy {best['phase_accuracy']}\n"
        f"epochs {epoch}（停止 {stopped}）、学習前 Jaccard {init_res['phase_jaccard']}\n")
    tracking.finish()
    print(f"DP_RUN_COMPLETE {manager.exp_dir} jaccard={best['phase_jaccard']:.6f} epoch={best['epoch']}", flush=True)


@torch.no_grad()
def negative_control(a, model, ckpt, head, split, feats, names):
    """空の腕で学んだ界面に、零の代わりに確定塔の予測の信号を入れても出力が変わらないか（陰性対照）。"""
    state = torch.load(ckpt, map_location="cuda")
    model.iface.load_state_dict(state["iface"])
    zero = build_data(split["val"], Signals(a.type, "empty", "val", a.inst_variant), feats, "cuda")
    other = "gt" if TYPES[a.type][1] == "g30" else "pred_noCF"           # GA は予測の腕が無いので正解を入れる
    if TYPES[a.type][1] == "tw":
        other = "t1"                                                       # TW の S_0 は k = 1 なので、同じ形の S_1 を入れる
    if TYPES[a.type][1] == "gr":
        other = "DGH"                                                      # GR の A0 は同じ形の DGH の材料を入れる
    if VLM_DIR is not None:
        other = "vlm_ko"                                                   # VLM の empty は同じ形の vlm_ko を入れる
    real = build_data(split["val"], Signals(a.type, other, "val", a.inst_variant), feats, "cuda")
    rz, _ = evaluate(model, zero, names)
    rr, _ = evaluate(model, real, names)
    d = 0.0
    for (_, x, s0, m0, _), (_, _, s1, m1, _) in zip(zero, real):
        d = max(d, float((model(x, s0, m0)[-1] - model(x, s1, m1)[-1]).abs().max()))
    return {"zero_signal_jaccard": rz["phase_jaccard"], "pred_signal_jaccard": rr["phase_jaccard"], "other_arm": other,
            "max_abs_logit_diff": d, "unchanged": d == 0.0}


def cmd_scopes(a):
    """型と学習範囲ごとの学ぶパラメータの名前の集合（Task C-2・C-4。学習しない、特徴も読まない）。"""
    head = C.load_ptower_head(device="cpu")
    out = {"task_id": a.task_id, "types": {}}
    for t in a.types or [t for t in TYPES if TYPES[t][1] not in ("rt", "tw", "gr")]:
        dim = Signals(t, "empty", "val", "uq").dim
        row = {"signal_dim": dim}
        for scope in a.scopes:
            model = DPReceiver(head, TYPES[t][0], dim)
            apply_scope(model, scope)
            rep = scope_report(model, scope)
            if scope == "W1":
                rep["equals_trainable_report"] = trainable_report(model)["equal"]
            row[scope] = rep
        out["types"][t] = row
    C.write_json(a.out, out)
    print(json.dumps({t: {s: (r[s]["equal"], r[s]["equal_with_one_outside_mixed"], r[s]["n_trainable"],
                              r[s].get("equals_trainable_report")) for s in a.scopes}
                      for t, r in out["types"].items()}, ensure_ascii=False))


def add_rt_args(p):
    p.add_argument("--rt-dir", default=None, help="RT の材料の置き場（tok/ と b4/）")
    p.add_argument("--rt-layer", choices=["layer4", "layer3"], default=None)
    p.add_argument("--rt-content", choices=["roi_geo", "roi"], default=None)
    p.add_argument("--rt-k", type=int, default=None)


def add_tw_args(p):
    p.add_argument("--tw-dir", default=None, help="TW の材料の置き場（seq/ と b4/）")
    p.add_argument("--tw-form", choices=["a", "b"], default=None)
    p.add_argument("--tw-L", type=int, choices=[8, 32], default=None)
    p.add_argument("--tw-k", type=int, default=None)


def add_gr_args(p):
    p.add_argument("--gr-dir", default=None, help="GR の材料の置き場（graph/）")
    p.add_argument("--gr-N", type=int, choices=[10, 30], default=None)
    p.add_argument("--gr-L", type=int, choices=[1, 2], default=None)


def add_head_args(p):
    p.add_argument("--head-ckpt", default=None, help="受け取り手の時間ヘッドの checkpoint（既定は確定塔の時間ヘッド）")
    p.add_argument("--head-offline", action="store_true", help="受け取り手の TeCNO を因果でない形（offline）で組む")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("identity")
    i.add_argument("--type", required=True, choices=list(TYPES))
    i.add_argument("--inst-variant", choices=["literal", "uq"], default="literal")
    i.add_argument("--perturb-scale", type=float, default=0.05)
    i.add_argument("--out", required=True)
    i.add_argument("--arm", choices=ARMS, default=None, help="一つの腕だけを調べる（既定は予測-noCF と正解）")
    i.add_argument("--task-id", default=C.TASK_ID, help="記録に書く契約の識別子")
    i.add_argument("--grasp-signal-dir", default=None, help="GA の g_{train,val}.npz の置き場")
    i.add_argument("--grasp-pred-dir", default=None, help="GA の予測の g の置き場")
    i.add_argument("--arms", nargs="+", choices=ARMS, default=None, help="調べる腕を並べる（--arm より優先）")
    i.add_argument("--scope", choices=SCOPES, default="W1", help="学習範囲（学ぶ集合を記録する。出力は変えない）")
    i.add_argument("--grasp-no-flag", action="store_true", help="GA を旗なしの 28 次元にする（既定は旗あり 30 次元）")
    add_rt_args(i)
    add_tw_args(i)
    add_gr_args(i)
    add_head_args(i)
    i.add_argument("--vlm-dir", default=None, help="VLM キャプション信号（vec_*/tok_*）の置き場")
    s = sub.add_parser("scopes")
    s.add_argument("--types", nargs="+", choices=list(TYPES), default=None)
    s.add_argument("--scopes", nargs="+", choices=SCOPES, default=list(SCOPES))
    s.add_argument("--out", required=True)
    s.add_argument("--task-id", default=C.TASK_ID, help="記録に書く契約の識別子")
    s.add_argument("--vlm-dir", default=None, help="VLM キャプション信号の置き場")
    t = sub.add_parser("train")
    t.add_argument("--type", required=True, choices=list(TYPES))
    t.add_argument("--arm", required=True, choices=ARMS)
    t.add_argument("--seed", type=int, required=True)
    t.add_argument("--inst-variant", choices=["literal", "uq"], default=None)
    t.add_argument("--max-epochs", type=int, default=None, help="短い試走だけに使う（腕の本番では渡さない）")
    t.add_argument("--fixed-epochs", type=int, default=None,
                   help="この回数だけ止めずに学習し、最後の epoch の状態を結果にする（最良の回を選ばない）")
    t.add_argument("--task-id", default=C.TASK_ID, help="run の契約の識別子（config・notes・界面の重みの置き場）")
    t.add_argument("--exp-prefix", default="stage2pilot_dp", help="実験フォルダの名前の接頭辞")
    t.add_argument("--smoke", action="store_true", help="--fixed-epochs の短い試走の印")
    t.add_argument("--grasp-signal-dir", default=None, help="GA の g_{train,val}.npz の置き場")
    t.add_argument("--grasp-pred-dir", default=None, help="GA の予測の g の置き場")
    t.add_argument("--scope", choices=SCOPES, default="W1",
                   help="学習範囲。W2 = 界面 ＋ 時間ヘッドの最後の段、W3 = 界面 ＋ 時間ヘッドの全体（既定 W1 = 界面だけ）")
    t.add_argument("--grasp-no-flag", action="store_true", help="GA を旗なしの 28 次元にする（既定は旗あり 30 次元）")
    add_rt_args(t)
    add_tw_args(t)
    t.add_argument("--converge", action="store_true",
                   help="収束規則（CONVERGE）で学ぶ。結果は val の Jaccard が最良の epoch（契約 T-2026-11-09-grasp-pilot-converge）")
    add_gr_args(t)
    t.add_argument("--ckpt-dir", default=None, help="界面の重みの置き場（既定は stage2pilot_store/<task-id>/dp_ckpt）")
    t.add_argument("--save-last-probs", action="store_true",
                   help="最後の epoch の val の確率と値も保存する（契約 T-2026-11-20-grasp-hand-graph-pilot）")
    t.add_argument("--record-epochs", type=int, nargs="+", default=None,
                   help="--fixed-epochs と組で、この epoch ごとの val の確率と値を保存する（契約 T-2026-11-21-grasp-hand-graph-t2p-match）")
    t.add_argument("--vlm-dir", default=None, help="VLM キャプション信号（vec_*/tok_*）の置き場")
    add_head_args(t)
    a = ap.parse_args()
    if a.cmd == "train" and a.record_epochs and not (a.fixed_epochs and all(1 <= e <= a.fixed_epochs for e in a.record_epochs)):
        raise SystemExit("--record-epochs は --fixed-epochs と組で、1 以上 fixed-epochs 以下の epoch を渡す")
    global GRASP_DIR, GRASP_PRED_DIR, GRASP_NO_FLAG, VLM_DIR
    GRASP_DIR = getattr(a, "grasp_signal_dir", None)
    GRASP_PRED_DIR = getattr(a, "grasp_pred_dir", None)
    GRASP_NO_FLAG = bool(getattr(a, "grasp_no_flag", False))
    VLM_DIR = getattr(a, "vlm_dir", None)
    TW.update(dir=getattr(a, "tw_dir", None), form=getattr(a, "tw_form", None), L=getattr(a, "tw_L", None),
              k=getattr(a, "tw_k", None))
    RT.update(dir=getattr(a, "rt_dir", None), layer=getattr(a, "rt_layer", None), content=getattr(a, "rt_content", None),
              k=getattr(a, "rt_k", None))
    GR.update(dir=getattr(a, "gr_dir", None), N=getattr(a, "gr_N", None), L=getattr(a, "gr_L", None))
    HEAD.update(ckpt=getattr(a, "head_ckpt", None), offline=bool(getattr(a, "head_offline", False)))
    if GRASP_NO_FLAG and TYPES[a.type][1] != "g30":
        raise SystemExit("--grasp-no-flag は GA だけに使う")
    if a.cmd == "train" and a.scope != "W1" and not (a.fixed_epochs or a.converge):
        raise SystemExit("--scope W2・W3 は --fixed-epochs と組で使う")
    if a.cmd == "train" and a.converge and (a.fixed_epochs or a.max_epochs):
        raise SystemExit("--converge は --fixed-epochs・--max-epochs と組み合わせない")
    if a.cmd == "train" and a.fixed_epochs and a.max_epochs:
        raise SystemExit("--fixed-epochs と --max-epochs は組み合わせない")
    if a.cmd == "train" and a.smoke and not a.fixed_epochs:
        raise SystemExit("--smoke は --fixed-epochs と組で使う（従来の試走は --max-epochs）")
    if a.cmd == "train" and TYPES[a.type][1] == "tok" and a.inst_variant is None and VLM_DIR is None:
        raise SystemExit("D3 の型は --inst-variant（literal か uq）を渡す")
    {"identity": cmd_identity, "train": cmd_train, "scopes": cmd_scopes}[a.cmd](a)


if __name__ == "__main__":
    main()
