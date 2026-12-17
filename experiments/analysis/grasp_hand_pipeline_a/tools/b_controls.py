"""完了判定 c〜h の対照（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio、SPEC §10、Task B）。本体の .venv。

    c  --scores orig|rescored   零で初期化した界面: 全ての群（T1〜T4、M1〜M4、S1、S2、G の段数 1・2、ALL の 16 の組）・全ての腕と、
                                二つの学習範囲（W2: 受け取り手 = --head-ckpt、無ければ確定の工程塔の時間ヘッドの重みを TO の構造で読んだ写し、
                                full: seed 42 で作った TeCNO）で、学習前の val の最終段のロジットが時間ヘッド単独と一致するか。
                                対照: 零で初期化した層（iface_last_params）を乱数（N(0, 0.05²)、固定の generator）にすると、入力のある腕で変わる
    d  --scores …               持つ手だけ入れ替え（hs_*）の点数が元のまま: HS・hs_HS の 3 つの slot の最大と SPLIT・hs_SPLIT の前後の最大が D0r と一致、
                                hs_HELD ≤ D0r、hs_s2 の先頭 275 次元が s2 と一致。対照: 恒等の並べ替えで作り直すと hs_* が元と一致（変わった割合 0）
    e                           混ぜる重み a = 0 の検出の値が検出塔の元の val の値（保存済みの上位 300 件、common.DET_RECORD）と一致。対照: a = 1 で変わる
    f  --scores …               SPLIT の前半と後半を D0 の規則（クラスごとの最大）で合わせると D0r と一致、HS のその他用の slot が SPLIT の後半と一致。
                                対照: 持つ手の状態を 1 件書き換えた写し（SPLIT の側だけ、なし → 左手）で後者が外れる。前者は状態に依らず成り立つ形なので、
                                対照は点数を 1 件 0 にした写しで示す
    g                           事前の偏りの表: 表を作った枠の動画が学習の動画に含まれる（全体・H1・H2）。対照: val の動画を 1 つ混ぜると落ちる。
                                s を 0 にした R-Hb の出力が、同じ重みの R-E の出力と一致
    h                           読んだ動画: 本契約が作った信号・写した材料・工程の run の保存した確率の動画が Fold A の train と val の和に含まれる。
                                対照: 04 を 1 つ混ぜると落ちる
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import gp_common as G
import numpy as np
import torch
from gp_common import C

NT = 15


def cmd_c(a):
    import ph_train as P
    import rc_common as R
    P.SCORES = a.scores
    G.seed_all(42)
    head_path = a.head_ckpt
    if head_path is None:
        st = torch.load(C.PT_HEAD_CKPT, map_location="cpu")
        head_path = str(G.O / "b/confirmed_head_as_TO.pth")
        Path(head_path).parent.mkdir(parents=True, exist_ok=True)
        torch.save({"model": st["model"], "arch": "TO", "note": "確定の工程塔の時間ヘッドの重みを TO の構造で読むための写し"}, head_path)
    feats = C.load_features()
    _, val_v = R.video_data("val", feats)
    from egosurgery.models.heads.tecno_head import TeCNO
    cases = [(g, arm, 1, None, None) for g in ("T1", "T2", "T3", "T4", "M1", "M2", "M3", "M4", "S1", "S2") for arm in P.ARMS[g]]
    cases += [("G", arm, L, None, None) for L in (1, 2) for arm in P.ARMS["G"]]
    cases += [("ALL", arm, 1, t, m) for t in ("T1", "T2", "T3", "T4") for m in ("M1", "M2", "M3", "M4") for arm in P.ARMS["ALL"]]
    out = {"scores": a.scores, "signals_dir": str(G.SIG / a.scores), "head_ckpt": head_path, "head_sha256": C.sha256(head_path),
           "cases": {}}
    for scope in ("W2", "full"):
        for g, arm, L, t, m in cases:
            args = argparse.Namespace(group=g, arm=arm, gr_L=L, all_t=t, all_m=m)
            if scope == "W2":
                head = P.load_head(head_path)[0]
                ref = P.load_head(head_path)[0]
            else:
                torch.manual_seed(42)
                head = TeCNO(**C.PT_ARCH, causal=False).cuda()
                ref = TeCNO(**C.PT_ARCH, causal=False).cuda()
                ref.load_state_dict(head.state_dict())
            parts = P.parts_for(args, "val")
            torch.manual_seed(0)
            model = P.build(args, head, parts).cuda()
            data = P.make_data(val_v, parts)
            d0 = P.max_diff_vs_head(model, ref, data, g)
            with torch.no_grad():
                gen = torch.Generator().manual_seed(1234)
                for p in model.iface_last_params():
                    p.copy_((torch.randn(p.shape, generator=gen) * 0.05).to(p.device))
            d1 = P.max_diff_vs_head(model, ref, data, g)
            key = f"{scope}/{g}{'-L%d' % L if g == 'G' else ''}{'-' + t + m if g == 'ALL' else ''}/{arm}"
            out["cases"][key] = {"identity_max_abs_logit_diff": d0, "perturbed_max_abs_logit_diff": d1,
                                 "signals": {k: s.record() for k, s in parts.items()}}
            print(f"{key}: identity {d0} perturbed {d1}", flush=True)
    cs = out["cases"]
    out["n_cases"] = len(cs)
    out["c_pass"] = all(v["identity_max_abs_logit_diff"] == 0.0 for v in cs.values())
    out["c_control_pass"] = all(v["perturbed_max_abs_logit_diff"] > 0 for k, v in cs.items() if not k.endswith("/empty"))
    out["empty_perturbed_changed"] = {k: v["perturbed_max_abs_logit_diff"] > 0 for k, v in cs.items() if k.endswith("/empty")}
    G.write_json(a.out, out)
    print("n", out["n_cases"], "c_pass", out["c_pass"], "control", out["c_control_pass"])


def load(scores, name, part):
    with np.load(G.SIG / scores / f"{name}_{part}.npz") as d:
        return [str(f) for f in d["frame_ids"]], d["x"]


def cmd_d(a):
    import sig_build as B
    out = {"scores": a.scores, "parts": {}}
    ok, ctrl = True, True
    for part in ("train", "val"):
        fr, d0r = load(a.scores, "D0r", part)
        r = {}
        for tag in ("", "hs_"):
            _, hs = load(a.scores, f"{tag}HS", part)
            _, sp = load(a.scores, f"{tag}SPLIT", part)
            _, held = load(a.scores, f"{tag}HELD", part)
            r[f"{tag}HS_slotmax_eq_D0r"] = bool(np.array_equal(hs.reshape(-1, 3, NT).max(1), d0r))
            r[f"{tag}SPLIT_max_eq_D0r"] = bool(np.array_equal(np.maximum(sp[:, :NT], sp[:, NT:]), d0r))
            r[f"{tag}HELD_le_D0r"] = bool((held <= d0r).all())
        _, s2 = load(a.scores, "s2", part)
        _, hs2 = load(a.scores, "hs_s2", part)
        r["hs_s2_scores_box_emb_eq_s2"] = bool(np.array_equal(s2[..., :275], hs2[..., :275]))
        r["hs_s2_holder_frac_changed"] = float((s2[..., 275:] != hs2[..., 275:]).any(-1).mean())
        for name in ("HS", "HELD", "SPLIT"):
            _, x = load(a.scores, name, part)
            _, y = load(a.scores, f"hs_{name}", part)
            r[f"hs_{name}_frac_frames_changed"] = float((x != y).any(1).mean())
        ok &= all(v for k, v in r.items() if isinstance(v, bool))
        # 対照: 恒等の並べ替え（holder をそのまま使う）で作り直すと、元の信号と一致する（変わった割合 0）
        d = B.load_rc1(part)
        final = d["tok"][..., :NT].astype(np.float64) if a.scores == "orig" else np.load(G.SIG / f"rescore/q_{part}.npz")["final"].astype(np.float64)
        rows = B.frame_rows(d, final)
        v_id = B.vectors(rows, d["holder"][np.arange(len(d["holder"]))])
        ident = {}
        for name in ("HS", "HELD", "SPLIT"):
            _, x = load(a.scores, name, part)
            ident[f"identity_{name}_frac_frames_changed"] = float((v_id[name] != x).any(1).mean())
        r["control_identity"] = ident
        ctrl &= all(v == 0.0 for v in ident.values())
        out["parts"][part] = r
        print(part, json.dumps(r, ensure_ascii=False), flush=True)
    out["d_hs_pass"], out["d_hs_control_pass"] = bool(ok), bool(ctrl)
    G.write_json(a.out, out)
    print("d_hs_pass", ok, "control", ctrl)


def cmd_e(a):
    from rc1_eval import Evaluator
    with np.load(G.SIG / "rc1/data_val.npz") as d:
        vdata = {k: d[k] for k in d.files}
    ev = Evaluator(data=vdata, procs=3)
    orig = ev.evaluate_original()
    q = np.random.default_rng(5).random(ev.orig.shape)
    r0, r1, r125 = ev.evaluate([(q, 0.0), (q, 1.0), (q, 0.125)])
    ev.close()
    out = {"original_saved_top300": orig, "a0_random_q": r0, "a1_random_q": r1, "a0.125_random_q": r125,
           "det_record_AP": C.DET_RECORD["AP"],
           "e_pass": r0["mAP"] == orig["mAP"] == C.DET_RECORD["AP"] and r0["per_class_AP"] == orig["per_class_AP"],
           "e_control_pass": r1["mAP"] != orig["mAP"]}
    G.write_json(a.out, out)
    for k in ("original_saved_top300", "a0_random_q", "a1_random_q", "a0.125_random_q"):
        r = out[k]
        print(k, r["mAP"], r["target_AP"], r["negctl_AP"], r["confusions"], r["boxes_with_teacher"])
    print("e_pass", out["e_pass"], "control", out["e_control_pass"])


def f_check(d0r, hs, sp):
    return {"SPLIT_max_eq_D0r": bool(np.array_equal(np.maximum(sp[:, :NT], sp[:, NT:]), d0r)),
            "HS_other_eq_SPLIT_back": bool(np.array_equal(hs[:, 2 * NT:], sp[:, NT:]))}


def cmd_f(a):
    import sig_build as B
    out = {"scores": a.scores, "parts": {}}
    ok, ctrl = True, True
    for part in ("train", "val"):
        _, d0r = load(a.scores, "D0r", part)
        _, hs = load(a.scores, "HS", part)
        _, sp = load(a.scores, "SPLIT", part)
        r = {"check": f_check(d0r, hs, sp)}
        d = B.load_rc1(part)
        final = d["tok"][..., :NT].astype(np.float64) if a.scores == "orig" else np.load(G.SIG / f"rescore/q_{part}.npz")["final"].astype(np.float64)
        rows = B.frame_rows(d, final)
        # 対照 1: なしの枠のうち、その他用の slot のクラスの最大を出している枠を 1 件選び、SPLIT の側だけ状態を左手に書き換える
        st = B.state_of(d["holder"])
        hold2 = d["holder"].copy()
        pick = None
        for i in range(len(rows)):
            sl, c, s, _ = rows[i]
            cand = np.flatnonzero((sl >= 0) & (st[i][np.clip(sl, 0, 9)] == B.NONE))
            if len(cand):
                j = cand[np.argmax(s[cand])]
                pick = (i, int(sl[j]))
                break
        hold2[pick[0], pick[1]] = [1.0, 0.0, 0.0]
        sp2 = B.vectors(rows, hold2)["SPLIT"]
        r["control_state_rewritten"] = {"frame": int(pick[0]), "slot": pick[1], **f_check(d0r, hs, sp2)}
        # 対照 2: 点数を 1 件 0 にした写しの SPLIT（状態は元のまま）
        sl, c, s, b = rows[pick[0]]
        k = int(np.argmax(s))
        s2 = s.copy()
        s2[k] = 0.0
        rows2 = list(rows)
        rows2[pick[0]] = (sl, c, s2, b)
        sp3 = B.vectors(rows2, d["holder"])["SPLIT"]
        r["control_score_zeroed"] = f_check(d0r, hs, sp3)
        ok &= all(r["check"].values())
        ctrl &= (not r["control_state_rewritten"]["HS_other_eq_SPLIT_back"]) and (not r["control_score_zeroed"]["SPLIT_max_eq_D0r"])
        out["parts"][part] = r
        print(part, json.dumps(r, ensure_ascii=False), flush=True)
    out["f_pass"], out["f_control_pass"] = bool(ok), bool(ctrl)
    G.write_json(a.out, out)
    print("f_pass", ok, "control", ctrl)


def cmd_g(a):
    import rc1g_train as RT
    out = {"tables": {}}
    _, x, y, v, st = RT.load_part("train", RT.ARMS["R-Hb"])
    fold_train = C.fold_a()["train"]
    for half in (None, "H1", "H2"):
        learn = np.flatnonzero(np.isin(v, G.HALVES[half])) if half else np.arange(len(y))
        allowed = G.HALVES[half] if half else fold_train
        table, cnt, used = RT.prior_table(st, y, learn, v, allowed)
        out["tables"][half or "all"] = {"videos": used, "allowed": sorted(allowed), "subset": set(used) <= set(allowed),
                                        "n_boxes_counted": int(cnt.sum()), "row_sums_of_exp": np.exp(table).sum(1).tolist()}
    # 対照: val の動画の枠を 1 つ混ぜた入力で検査が落ちる
    _, xv, yv, vv, stv = RT.load_part("val", RT.ARMS["R-Hb"])
    mix_v = np.concatenate([v, vv[:1]])
    mix_st = np.concatenate([st, stv[:1]])
    mix_y = np.concatenate([y, yv[:1]])
    try:
        RT.prior_table(mix_st, mix_y, np.arange(len(mix_y)), mix_v, fold_train)
        out["control_val_video_mixed_fails"] = False
    except SystemExit as e:
        out["control_val_video_mixed_fails"] = True
        out["control_message"] = str(e)
    # s = 0 の R-Hb と、同じ重みの R-E の出力が一致する
    torch.manual_seed(0)
    table, _, _ = RT.prior_table(st, y, np.arange(len(y)), v, fold_train)
    hb = RT.Net(x.shape[1], table)
    re = RT.Net(x.shape[1])
    re.mlp.load_state_dict(hb.mlp.state_dict())
    xt = torch.from_numpy(xv[:4096])
    stt = torch.from_numpy(stv[:4096])
    with torch.no_grad():
        o_hb, o_re = hb(xt, stt), re(xt)
        out["s0_RHb_eq_RE_max_abs_diff"] = float((o_hb - o_re).abs().max())
        hb.s.fill_(0.5)
        out["control_s0.5_max_abs_diff"] = float((hb(xt, stt) - o_re).abs().max())
    out["g_pass"] = all(t["subset"] for t in out["tables"].values()) and out["s0_RHb_eq_RE_max_abs_diff"] == 0.0
    out["g_control_pass"] = out["control_val_video_mixed_fails"] and out["control_s0.5_max_abs_diff"] > 0
    G.write_json(a.out, out)
    print(json.dumps(out, ensure_ascii=False)[:2000])


def videos_ok(videos):
    fold = C.fold_a()
    allowed = set(fold["train"]) | set(fold["val"])
    return {"videos": sorted(videos), "outside": sorted(set(videos) - allowed), "test": sorted(set(videos) & C.TEST_VIDEOS),
            "ok": set(videos) <= allowed and not (set(videos) & C.TEST_VIDEOS)}


def cmd_h(a):
    out = {"files": {}}
    paths = sorted(p for p in G.SIG.rglob("*.npz"))
    for p in paths:
        with np.load(p) as d:
            if "frame_ids" not in d.files:
                continue
            vids = {C.video_of(str(f)) for f in d["frame_ids"]}
        out["files"][str(p.relative_to(G.SIG))] = videos_ok(vids)
    for p in sorted(G.INPUTS.rglob("*.npz")):                 # 写した材料のうちフレームの一覧を持つもの
        with np.load(p) as d:
            if "frame_ids" in d.files:
                out["files"]["inputs/" + str(p.relative_to(G.INPUTS))] = videos_ok({C.video_of(str(f)) for f in d["frame_ids"]})
    runs = sorted((G.O / "runs/phase1").glob("*/predictions/val_probs_*.npz"))   # 工程の run の保存した確率（鍵が動画）
    rv = set()
    for p in runs:
        with np.load(p) as d:
            rv |= set(d.files)
    out["run_val_probs"] = {"n_files": len(runs), **videos_ok(rv)}
    out["files"]["runs/*/predictions/val_probs_*.npz"] = videos_ok(rv)
    allv = set().union(*[set(v["videos"]) for v in out["files"].values()])
    out["union"] = videos_ok(allv)
    out["control_04_mixed"] = videos_ok(allv | {"04"})
    out["h_pass"] = out["union"]["ok"] and all(v["ok"] for v in out["files"].values())
    out["h_control_pass"] = not out["control_04_mixed"]["ok"]
    G.write_json(a.out, out)
    print("files", len(out["files"]), "union", out["union"], "h_pass", out["h_pass"], "control", out["h_control_pass"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["c", "d", "e", "f", "g", "h"])
    ap.add_argument("--scores", choices=["orig", "rescored"], default="rescored")
    ap.add_argument("--head-ckpt", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    {"c": cmd_c, "d": cmd_d, "e": cmd_e, "f": cmd_f, "g": cmd_g, "h": cmd_h}[a.cmd](a)


if __name__ == "__main__":
    main()
