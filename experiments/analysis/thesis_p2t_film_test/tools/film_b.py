"""B（FiLM、W2、検出側の学習率 1/10 倍、交差適合なし）の seed 42・123 を val で確かめ、test で採点する（修士論文 5.3 節、工程→術具）。

予測の経路は 12 月の score.score_test をそのまま使う（score.py・common.py・metrics.py・configs/pd_film_d8.py は bengio の分岐の
p1_tools_w2/ と p1_tools/configs/ の写しで、中身を変えていない）。12 月の道具との違いは、この包む道具に在る次の三つだけ:
  1. 受け付ける run。12 月は最後の選定で採った水準（1/30 倍）だけ。ここでは RUNS の三本（1/10 倍）だけ
  2. run の名前に水準（dlrd10）を入れる。置き場も記録も新しい場所に書く（12 月の記録には書かない）
  3. 設定（cfg）の経路。12 月の作業場所の経路は今の作業場所に無いので、sha256 が同じ写しを指す args.txt を新しい置き場に作る
選定の記録が commit・push 済みであることと、run ごとに一度だけの確かめは外していない（score の cmd_score）。

    setup                     置き場に args.txt を作る（元の args.txt は src_*/ に在る）
    valcheck --names a,b      score_test を val で走らせ、学習中に保存した val の予測と比べる（GPU、検出器の仮想環境を有効化して）
    ext                       今の環境で CUDA 拡張が読み込まれるかを書く
    select                    選定の記録（selection.json）を書く。val と 12 月の記録だけを読む
    score --run <name>        test を採点する（GPU、一本につき一度）
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
os.environ.setdefault("DIA_BODY", "/home/ubuntu/slocal2/m2")
import common as C  # noqa: E402

DEST = TOOLS.parent
STORE = Path("/home/ubuntu/slocal2/stage2pilot_store/thesis_p2t_film_test")
SIG = Path("/home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test/signals")  # sha256 は bengio の e_phase_signals.json と照合する
CFG = TOOLS / "configs/pd_film_d8.py"
CFG_SHA = "ca0fbffaa57bc54ad8d3ec86c727bc0305128a778ddb0d0010c0d43b25b1bc5c"
SEL = DEST / "selection.json"
SCORES = DEST / "scores/test"
BR_B = "origin/feat/dia-t2p-offline-test-bengio:experiments/analysis/dia_t2p_offline_test"
BR_A = "origin/feat/dia-p2t-offline-test-andrew:experiments/analysis/dia_p2t_offline_test"
JST = dt.timezone(dt.timedelta(hours=9))
RUNS = {
    "thesis_B_dlrd10_pred_noCF_seed42": {"src": "src_bengio/dia_P1W2_pred_noCF_seed42", "seed": 42, "arm": "pred_noCF", "host": "bengio"},
    "thesis_B_dlrd10_pred_noCF_seed123": {"src": "src_andrew/dia_P1_pred_noCF_seed123_ep8_w2_dlrd10", "seed": 123, "arm": "pred_noCF", "host": "andrew"},
    "thesis_B_dlrd10_shuffle_seed42": {"src": "src_bengio/dia_P1W2_shuffle_seed42", "seed": 42, "arm": "shuffle", "host": "bengio"},
}
# 依頼書 3.1（小数第 7 位まで）: epoch、overall mAP、signature class、陰性対照群
WANT = {
    "plain": (None, 0.7273450, 0.7950748, 0.6726632),
    "thesis_B_dlrd10_pred_noCF_seed42": (3, 0.7319655, 0.8143501, 0.6727131),
    "thesis_B_dlrd10_pred_noCF_seed123": (3, 0.7316184, 0.8073410, 0.6756064),
    "thesis_B_dlrd10_shuffle_seed42": (1, 0.7281230, 0.7990138, 0.6749753),
}
KEYS = ("AP", "target_AP", "control_AP")


def now() -> str:
    return dt.datetime.now(JST).isoformat(timespec="seconds")


def show(ref: str):
    """12 月の記録を git の分岐から読む。"""
    return json.loads(subprocess.run(["git", "--no-pager", "show", ref], cwd=C.ROOT, check=True, capture_output=True, text=True).stdout)


def run_record(name: str, epoch: int | None = None) -> dict:
    """val の記録だけから、選んだ epoch と重みを決める（小数第 4 位に丸めて最大、同点は早い方。学習前 = -1 を含む）。"""
    m = RUNS[name]
    d = STORE / m["src"]
    assert (d / "exit_code.txt").read_text().strip() == "0", name
    cand = [(e["epoch"], e["mAP"]) for e in C.read_json(d / "work/t1b_result.json")["per_epoch_eval"]]
    assert [e for e, _ in cand] == list(range(-1, 8)), cand
    best = max(round(v, C.ROUND) for _, v in cand)
    chosen = next(e for e, v in cand if round(v, C.ROUND) == best)
    e = chosen if epoch is None else epoch
    ck, vp = d / f"ckpt/epoch{e}.pth", d / f"work/predictions/val_inj_ep{e}.json.gz"
    return {"arm": m["arm"], "seed": m["seed"], "det_lr": 1e-5, "det_lr_multiplier": "1/10", "film_lr": 5e-4, "trainable": "W2",
            "trained_on": m["host"], "zero_ctx": False, "source_run": Path(m["src"]).name, "epoch": e, "chosen_epoch": chosen,
            "val_mAP": dict(cand)[e], "val_mAP_per_epoch": {str(k): v for k, v in cand},
            "iface_ckpt": str(ck), "iface_ckpt_sha256": C.sha256(ck), "val_preds": str(vp), "val_preds_sha256": C.sha256(vp)}


def write_args(store: Path, name: str, base: str):
    assert C.sha256(CFG) == CFG_SHA
    src = STORE / RUNS[base]["src"] / "args.txt"
    p = store / "runs" / name / "args.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(f"cfg={CFG}\n" if x.startswith("cfg=") else x for x in src.read_text().splitlines(keepends=True)))


def cmd_setup(_):
    for n in RUNS:
        write_args(STORE, n, n)
    print("args.txt", len(RUNS))


def cmd_ext(_):
    sys.path.insert(0, str(C.BODY / "scripts"))
    os.chdir(C.BODY / "third_party/Relation-DETR")
    sys.path.insert(0, os.getcwd())
    import models.bricks.ms_deform_attn as m
    print(json.dumps({"virtual_env": os.environ.get("VIRTUAL_ENV"), "ms_deform_attn_ext_loaded": m._C is not None, "at": now()}))


def cmd_valcheck(a):
    """名前だけ test の場所に val の注釈と信号を置いた作業用の置き場で score_test を回す。test は読まない。名前の末尾 @N は epoch N の重み（対照）。"""
    work = STORE / "valcheck"
    ann = work / "ann"
    ann.mkdir(parents=True, exist_ok=True)
    links = {ann / "instances_train.json": C.ANN_DIR / "instances_train.json", ann / "instances_val.json": C.ANN_DIR / "instances_val.json",
             ann / "instances_test.json": C.ANN_DIR / "instances_val.json"}
    for s in (42, 123):
        for k in ("pred", "shuffle"):
            links[work / f"sig/seed{s}/{k}_test.npz"] = SIG / f"seed{s}/{k}_val.npz"
    for p, t in links.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            p.symlink_to(t)
        except FileExistsError:
            assert p.resolve() == t.resolve(), p
    os.environ["EGO_ANN_DIR"] = str(ann)
    import metrics as MT
    import score as S
    from stage2pilot import det_metrics as M
    MT.full = lambda split, results: {"AP": None}  # 名前だけ test の val を、test の正解で評価しない
    for item in a.names.split(","):
        base, _, ep = item.partition("@")
        name = base + (f"_ctlep{ep}" if ep else "")
        info, rec = {}, None
        sel = work / f"selection_{name}.json"
        if base != "plain":
            rec = run_record(base, int(ep) if ep else None)
            write_args(work, name, base)
            C.write_json(sel, {"runs": {name: rec}})
        (work / "test_preds" / f"{name}.json.gz").unlink(missing_ok=True)
        ns = argparse.Namespace(store=str(work), selection=str(sel), sig_dir=str(work / "sig"), gt_dir=None, det_ckpt=str(C.DET_CKPT),
                                det_sha256=C.DET_SHA256, dim=8)
        started = now()
        res = S.score_test(name, ns, info)
        got = M.load_results(res["preds"])
        m = M.summary(C.ANN_DIR / "instances_val.json", got)
        out = {"what": "score.score_test を val で走らせた値（test は読まない）", "name": name, "epoch": rec["epoch"] if rec else None,
               "started_at": started, "ended_at": now(), "host": os.uname().nodename, "ms_deform_attn_ext": info["ms_deform_attn_ext"],
               "signal": info.get("signal_test"), "val": {k: m[k] for k in KEYS}, "want": dict(zip(KEYS, WANT[base][1:])),
               "matches_record_7digits": all(round(m[k], 7) == w for k, w in zip(KEYS, WANT[base][1:]))}
        if rec:
            chosen = run_record(base)
            d = M.max_output_diff(got, M.load_results(chosen["val_preds"]))
            out["vs_training_val_preds_of_chosen_epoch"] = d
            out["identical_preds"] = bool(d["comparable"] and d["max_abs_score_diff"] == 0 and d["max_abs_bbox_diff_px"] == 0 and d["label_mismatch"] == 0)
        C.write_json(DEST / f"valcheck/{name}.json", out)
        print(name, out["val"], "記録と一致", out["matches_record_7digits"], "予測が同一", out.get("identical_preds"), flush=True)


def signal_hashes() -> dict:
    """andrew に在る信号の sha256 を、bengio の分岐の e_phase_signals.json の値と比べる。"""
    rec = show(f"{BR_B}/e_phase_signals.json")["seeds"]
    out = {}
    for s in (42, 123):
        for f, k in (("pred_train", "P8_train"), ("pred_val", "P8_val"), ("pred_test", "P8_test"), ("cf_train", "P8cf_train"),
                     ("shuffle_val", "P8shuf_val"), ("shuffle_test", "P8shuf_test")):
            v = rec[str(s)]["files"][k]
            want = v.get("sha256") or v["out_sha256"]
            got = C.sha256(SIG / f"seed{s}/{f}.npz")
            out[f"seed{s}/{f}"] = {"sha256": got, "bengio_record": want, "match": got == want}
    return out


def december() -> dict:
    """12 月の test の記録（読むだけ）。水準ごと・seed ごと。"""
    b, a = f"{BR_B}/p1_w2/scores/test/dia_P1W2_", f"{BR_A}/scores/test/dia_P1_"
    return {"baseline": f"{BR_B}/p1_final/scores/test/plain.json",
            "d10_empty": {42: b + "empty_seed42.json", 123: a + "empty_seed123_ep8_w2_dlrd10.json", 456: b + "empty_seed456.json"},
            "d10_shuffle_123_same_ckpt_as_empty": a + "empty_seed123_ep8_w2_dlrd10.json",
            "d30_pred": {42: b + "pred_noCF_seed42.json", 123: a + "pred_noCF_seed123_ep8_w2_dlrd30.json", 456: b + "pred_noCF_seed456.json"},
            "d30_shuffle": {42: b + "shuffle_seed42.json", 123: a + "shuffle_seed123_ep8_w2_dlrd30.json", 456: b + "shuffle_seed456.json"}}


def sstd(v) -> float:
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def cmd_select(_):
    import metrics as MT
    ann = C.ANN_DIR / "instances_val.json"
    base = {k: v["val"][k] for v in [C.read_json(DEST / "valcheck/plain.json")] for k in KEYS}
    runs = {}
    for n in RUNS:
        rec = runs[n] = run_record(n)
        m = MT.M.summary(ann, MT.load_results(rec["val_preds"]))
        rec["val"] = {k: m[k] for k in KEYS}
        rec["val_diff_vs_baseline"] = {k: m[k] - base[k] for k in KEYS}
        assert abs(m["AP"] - rec["val_mAP"]) < 1e-12
        assert (rec["epoch"], *(round(m[k], 7) for k in KEYS)) == WANT[n], (n, rec["val"])
    checks = {p.stem: C.read_json(p) for p in sorted((DEST / "valcheck").glob("*.json"))}
    for n in WANT:
        assert checks[n]["matches_record_7digits"], n
    ctl = {k: v for k, v in checks.items() if "_ctlep" in k}
    assert ctl and not any(v["matches_record_7digits"] or v["identical_preds"] for v in ctl.values())
    sig = signal_hashes()
    assert all(v["match"] for v in sig.values()), sig
    dec = december()
    emp = {s: show(p)["metrics"] for s, p in dec["d10_empty"].items()}
    sigma = {k: sstd([emp[s][k] for s in (42, 123, 456)]) for k in KEYS}
    a_sel = show(f"{BR_A}/selection_w2_ep8.json")["runs"]
    same = a_sel["dia_P1_shuffle_seed123_ep8_w2_dlrd10"]["iface_ckpt_sha256"] == a_sel["dia_P1_empty_seed123_ep8_w2_dlrd10"]["iface_ckpt_sha256"]
    assert same
    # 1/30 倍の val（12 月の表）
    rows = show(f"{BR_B}/p1_w2/w2_table.json")["rows"]
    d30 = {r["seed"]: r["chosen"]["target_AP"] - base["target_AP"] for r in rows
           if r["level"] == "d30" and r["arm"] == "pred_noCF" and r["epochs_read"] == 8}
    d30[123] = show(f"{BR_A}/w2_table.json")["runs"]["dia_P1_pred_noCF_seed123_ep8_w2_dlrd30@8ep"]["target_AP"] - base["target_AP"]
    assert {s: round(v, 4) for s, v in d30.items()} == {42: 0.0163, 123: 0.0135, 456: 0.0141}, d30  # 依頼書 5.3 の値
    d10 = {runs[n]["seed"]: runs[n]["val_diff_vs_baseline"]["target_AP"] for n in runs if runs[n]["arm"] == "pred_noCF"}
    m2 = lambda d: (d[42] + d[123]) / 2  # noqa: E731
    out = {
        "what": "test を読む前に固定した記録（FiLM、W2、検出側の学習率 1/10 倍、交差適合なし）",
        "written_at": now(), "git_head": C.git("rev-parse", "HEAD"),
        "scope": {"user_instruction": "B の seed 42 と 123 だけやって（2026-12-28、依頼書を渡した後の指示）",
                  "scored_on_test": list(RUNS), "not_done": ["A（W1、交差適合あり）の 3 seed", "B の seed 456 の予測と入れ替え"], "training": "しない",
                  "host": "andrew。依頼書の bengio は GPU 2 枚とも別の利用者の計算で埋まっていた（各 44 GB、使用率 100%）。baseline の test は 12 月に 2 台で同じ値"},
        "runs": runs, "baseline_val": base,
        "epoch_rule": "学習前（-1）と 8 つの epoch の終わりのうち val の overall mAP が最大（小数第 4 位に丸め、同点は早い方）",
        "test_values_from_records": dec,
        "shuffle_seed123": "val で学習前が選ばれ、重みの sha256 が空の seed 123 と同じ。空の seed 123 の test の記録を使う",
        "sigma": {"definition": "W2（1/10 倍）の空の 3 seed の test の値の標本標準偏差（n-1）。12 月の記録から計算",
                  "values_by_seed": {str(s): {k: emp[s][k] for k in KEYS} for s in emp}, "sigma": sigma},
        "judgement": {
            "note": "依頼書 5.1 は 3 seed の平均で判定する規則。seed 456 を測らないので、条件はそのままで平均を seed 42・123 の 2 つで取る。2 seed の判定として報告する",
            "improved": "signature class: 予測 − baseline の平均が正で σ を超える",
            "content": "signature class: 予測 − 空 の平均と 予測 − 入れ替え の平均（同じ seed どうしの差）が、どちらも正で σ を超える",
            "biased": "signature class の差（予測 − baseline）が陰性対照群の差より、2 seed とも大きい",
            "report_only": "陰性対照群と overall mAP の差は判定を付けない"},
        "prediction_by_requester": {"signature_diff_vs_baseline": [0.004, 0.008]},
        "level_choice": {
            "rule": "依頼書 5.3: 1/10 倍と 1/30 倍のうち、val の signature class の AP の 3 seed の平均が高い方。1/30 倍の test の値を見た後に決めた規則",
            "val_signature_diff_d10": d10, "val_signature_diff_d30": d30,
            "mean_42_123": {"d10": m2(d10), "d30": m2(d30)}, "mean_3seed": {"d10": None, "d30": sum(d30.values()) / 3},
            "chosen_on_2_seeds": "1/10" if m2(d10) > m2(d30) else "1/30",
            "status": "1/10 倍の seed 456 が無いので、3 seed の規則では決まらない。seed 42・123 の平均で採る水準を暫定として書く",
            "d10_seed456_needed_to_win_3seed": sum(d30.values()) - d10[42] - d10[123]},
        "signals": sig, "valcheck": {k: {"epoch": v["epoch"], "matches": v["matches_record_7digits"], "identical_preds": v.get("identical_preds")}
                                     for k, v in checks.items()}}
    C.write_json(SEL, out)
    print(json.dumps({k: out[k] for k in ("level_choice", "sigma", "valcheck")}, ensure_ascii=False, indent=1))


def cmd_score(a):
    name = a.run
    if name not in RUNS:
        raise SystemExit(f"[film_b] 受け付けない run: {name}")
    out, preds = SCORES / f"{name}.json", STORE / f"test_preds/{name}.json.gz"
    if out.exists() or preds.exists():
        raise SystemExit(f"[film_b] {name} の test は採点済み（一本につき一度）")
    p = C.committed_and_pushed(SEL)
    if not (p["in_head"] and p["same_content"] and p["pushed"]):
        raise SystemExit(f"[film_b] 選定の記録が commit・push されていない: {p}")
    import score as S
    ns = argparse.Namespace(store=str(STORE), selection=str(SEL), sig_dir=str(SIG), gt_dir=None, det_ckpt=str(C.DET_CKPT),
                            det_sha256=C.DET_SHA256, dim=8)
    started = now()
    rec = S.score_test(name, ns, {"selection": p, "level": "1/10"})
    want = {im["id"] for im in C.read_json(C.ANN_DIR / "instances_test.json")["images"]}
    import metrics as MT
    got = {r["image_id"] for r in MT.load_results(preds)}
    rec.update({"started_at": started, "scored_at": now(), "head": C.git("rev-parse", "HEAD"), "host": os.uname().nodename,
                "frames": {"annotation": len(want), "predictions": len(got), "same_set": want == got}})
    C.write_json(out, rec)
    print("[film_b] 採点した", name, "frames", rec["frames"], flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup")
    sub.add_parser("ext")
    sub.add_parser("select")
    v = sub.add_parser("valcheck")
    v.add_argument("--names", required=True)
    s = sub.add_parser("score")
    s.add_argument("--run", required=True)
    a = ap.parse_args()
    {"setup": cmd_setup, "ext": cmd_ext, "select": cmd_select, "valcheck": cmd_valcheck, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    main()
