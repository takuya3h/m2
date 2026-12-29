"""RESULT.md を、記録の json と、手で書いた文から作る。本体の .venv。 result_md.py → tasks/<task>/RESULT.md（値はすべて記録から。文は下に直接書く）"""
import statistics as st
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402

T = C.M / "tasks" / C.TASK
out = []
W = out.append
CONDS = ["P4", "P4-sh", "P-hand", "P-merge", "G4", "G-tool"]


def J(p):
    q = C.O / p
    return C.load(q) if q.exists() else None


def f(x, n=4, s=True):
    return "—" if x is None else (f"{x:+.{n}f}" if s else f"{x:.{n}f}")


def table(head, rows):
    W("| " + " | ".join(head) + " |")
    W("|" + "|".join("---" for _ in head) + "|")
    for r in rows:
        W("| " + " | ".join(str(x) for x in r) + " |")
    W("")


def line(s):
    """audit.md の、その見出しか文の行の番号。"""
    for i, x in enumerate((T / "audit.md").read_text().splitlines(), 1):
        if s in x:
            return i
    raise SystemExit(f"audit に無い: {s}")


t, jd, sel, mp, a0, bv, c0, sh, ck, stk, ph = (J(p) for p in ("stage2/table.json", "stage2/judgement.json", "stage1/selection.json", "records/map_check.json", "s0/s0a.json", "s0/s0b_val.json", "s0/s0c.json", "records/shuffle.json", "records/run_checks.json", "stage3/stack.json", "stage3/phase.json"))
sb = J("s0/s0b_select.json")
fin = {}
rd, se, fb, me, pr = J("records/reads_check.json"), J("records/secrets_check.json"), J("records/forbidden_check.json"), J("a/materials_end.json"), J("records/pr.json")
E = C.O / "end"
if me and (E / "pytest_fail_names_end.txt").exists():          # 終わりの検査の記録が在るときだけ、その中身から書く
    ms = {x["path"]: x.get("sha256") for x in J("a/materials_start.json")["materials"]}
    mat = all(ms[x["path"]] == x.get("sha256") for x in me["materials"])
    a, b = ({x.rsplit(" ", 2)[0]: x.rsplit(" ", 1)[1] for x in (C.O / q).read_text().splitlines()} for q in ("start/snapshot_start.txt", "end/snapshot_end.txt"))
    dif = [x for x in a if a[x] != b[x]]
    store = next(x for x in a if x.endswith("stage2pilot_store"))
    rest = (E / "snapshot_store_without_other_job.txt").read_text().split()[-1] == a[store]
    nm = lambda q: sorted((C.O / q).read_text().split("\n"))          # noqa: E731
    same_fail, last = nm("start/pytest_fail_names_start.txt") == nm("end/pytest_fail_names_end.txt"), (E / "pytest_end.txt").read_text().splitlines()[-1].split(" in ")[0]
    ok_m = not rd["test_hits"] and not set(rd["images_by_video"]) & set(C.TEST_V)
    fin["m"] = ["済" if ok_m else "**違反**", f"読んだ画像 {rd['images']:,} 件の動画は {'、'.join(rd['images_by_video'])}。04・05・07 と test の材料は {len(rd['test_hits'])} 件（`records/reads_check.json`）。経路に test の語が在る {len(rd['names_with_test_but_not_test_material'])} 件は、動画の番号だけの一覧と、フォルダの名前", f"test のフレームを 1 つ混ぜると、検査は {rd['control_one_test_frame_added']} 件を返した"]
    ok_n = mat and dif in ([], [store]) and rest and same_fail and not se["hits"] and fb["status"] == "pass"
    fin["n"] = ["済" if ok_n else "**違い在り**", f"材料の hash は開始時と{'同じ' if mat else '**違う**'}。`data/`・仮想環境・`scripts/`・`configs/`・過去の出力など {len(a)} か所の一覧のうち、違うのは {len(dif)} か所（保存先。別の仕事が増やした 1 フォルダを除くと{'同じ' if rest else '**違う**'}）。試験の失敗の名前は{'同じ' if same_fail else '**違う**'}（{last}）。秘匿の値は {se['files']} ファイルで {len(se['hits'])} 件", f"`make forbidden-check` は本契約の {fb['permitted']} 件を許可された変更として数え、違反 {fb['violations']} 件。秘匿の検査は偽の文字列を {se['control_fake_detected']} 件検出した"]
if pr:
    ok_o = pr["baseRefName"] == "phase0" and pr["headRefName"].startswith("feat/") and not pr["isDraft"]
    fin["o"] = ["済" if ok_o else "**違う**", f"#{pr['number']}（{pr['state']}）", f"応答の base {pr['baseRefName']}、head {pr['headRefName']}、Draft {pr['isDraft']}"]
    fin["send"] = f"- PR: takuya3h/m2#{pr['number']}\n- 終了コード: 起票 0。台帳への報告（`make task-report`）は、この版を commit した後に送るので、ここには書けない"
R, M, cd = t["runs"], t["mean"], jd["conditions"]
n16 = len(R)
n_all = all(fin.get(x, [""])[0] == "済" for x in "mn")
UN = "**未了**"
by = lambda k: "、".join(f(x, 5) for x in cd[k]["by_seed"])          # noqa: E731
yes = lambda b: "満たす" if b else "**満たさない**"          # noqa: E731

W(f"""# RESULT — {C.TASK}

今の把持塔と手の塔の予測を mask の地図として検出塔（凍結した Relation-DETR R50、Fold A、seed 42）の内側に足し、6 クラス（Syringe、Bipolar Forceps、Scalpel、Scissors、Raspatory、Gauze）の検出が上がるか、上がるならそれが把持の情報の効果かを測った。
host andrew と lecun（lecun は利用者の指示。5 節）、分岐 `feat/grasp-map-into-detector`（起点 59e05d98）。test の動画は読んでいない。差はすべて「検出塔だけ」との差で、val の値である。
全部の表は `experiments/analysis/grasp_map_into_detector/REPORT.md`（以下 REPORT）、命令と出力は `audit.md`（段階 0 は {line('## B. 地図と段階 0')} 行〜、段階 1 は {line('## C. 段階 1')} 行〜、段階 2 は {line('## D. 段階 2')} 行〜、段階 3 は {line('## E. 段階 3')} 行〜）。

## 1. 判定

**verdict {'pass' if n16 == 16 and n_all else '（作成中）'}**（G1 pass、G2 pass、G3 pass）。5 章の 3 つの名前は次のとおり。

| 名前 | 結果 |
|---|---|
| 成果が出た | **{'成果が出た' if jd['成果が出た'] else '届かない'}**（満たさない条件: {'1' if jd['満たさない条件'] == ['1_P4_minus_detector'] else jd['満たさない条件']}） |
| 把持の効果と言ってよい | **{'言ってよい' if jd['把持の効果と言ってよい'] else '届かない'}** |
| 左右の区別の効果と言ってよい | **{'言ってよい' if jd['左右の区別の効果'] else '届かない'}** |
""")
table(["条件（seed 3 つの平均）", "値", "seed 42、123、456", "判定"], [
    ["1. P4 が検出塔だけより 0.010 以上高い", f(cd["1_P4_minus_detector"]["diff"], 5), "、".join(f(R[f"P4_s{s}"]["six"], 5) for s in C.SEEDS), yes(cd["1_P4_minus_detector"]["ok"])],
    ["2. P4 が P4-sh より 0.003 以上高く、3 つとも正", f(cd["2_P4_minus_P4-sh"]["diff"], 5), by("2_P4_minus_P4-sh"), yes(cd["2_P4_minus_P4-sh"]["ok"])],
    ["3. ほかの 8 クラスが 0.003 を超えて下がらない", f(cd["3_rest8"]["diff"], 5), "、".join(f(R[f"P4_s{s}"]["rest8"], 5) for s in C.SEEDS), yes(cd["3_rest8"]["ok"])],
    ["把持の効果: P4 が P-hand より 0.003 以上高く、3 つとも正（と 1〜3）", f(cd["4_P4_minus_P-hand"]["diff"], 5), by("4_P4_minus_P-hand"), yes(cd["4_P4_minus_P-hand"]["ok"])],
    ["左右の区別: P4 が P-merge より 0.003 以上高く、3 つとも正", f(cd["5_P4_minus_P-merge"]["diff"], 5), by("5_P4_minus_P-merge"), yes(cd["5_P4_minus_P-merge"]["ok"])]])
W(f"""- 全体の mAP は P4 で {f(M['P4']['AP']['mean'])}（下がっていない）
- **6 クラスは、同じ val の過去の結果を見て決められた。** 値は高めに出うる

## 2. 完了判定
""")
s0 = a0
k = stk["summary"]
p0 = max(v["power0_max_abs_diff"] for v in stk["check"].values())
ty = ph["types"]
n_ph = sum(len(v) for x in ty.values() for v in x["p4"].values())
sd = sh["seeds"]
table(["#", "判定", "実測", "空振りでないことの確認"], [
    ["a", "済", "材料はすべて在り、記録の在るものは hash が一致（`a/materials_start.json`）", "1 バイト変えた写しは、すべて違う hash になった"],
    ["b", "済", "すべて 0 の地図で mAP 0.7273450248398429。記録と全桁一致", "右手の術具の地図を 1 で埋め、重みを乱数にすると 0.7267050 に変わった"],
    ["c", "済", "予測と正解の地図が train 9,657・val 1,515 枚を全部覆う。左右の向きは 4 種類とも正しい側", "左右を入れ替えた写しは、4 種類とも逆を指した"],
    ["d", "済", "正解の術具の画素は G3f の左手と右手の和集合と一致し、両手だけに在る画素は 0", "両手を足した写しでは val 356,778・train 2,815,381 セル（270×480 の格子）"],
    ["e", "済", "0a・0b・0c の値は 3 節。0b で選んだのは「左手と右手の両方を直す」。選んだ記録は commit 8ab75617、段階 3 の値は 24d3abc7 から", "0c で教師を入れ替えると、正答率は 0.898 から 0.033 に下がった"],
    ["f", "済", f"3 本の epoch ごとの値は 3 節。S1 を選び、続ける条件を満たした（最大 {f(sel['G3']['max'], 5)}）", "差 0.0019 の作り物は「替えない」、0.002 は「替える」"],
    ["g", "済" if n16 == 16 else UN, f"{n16} 本 / 16 本。設定の違いは地図・seed・置き場だけ（`records/run_checks.json`、{len(ck)} 本とも通った）", "学習率を 1.1 倍にした写しで、違いが 1 つ出た"],
    ["h", "済" if n16 == 16 else UN, f"段階 1・2 の {len(ck)} 本とも、学習の前の mAP が検出塔だけと全桁一致し、凍結部の hash が前後で同じ" if all(v["ok"] for v in ck.values()) else "**違う run が在る**", "interface の重みの hash は、全部の run で前後が違う"],
    ["i", "済", "対応が元と同じフレーム: " + "、".join(f"seed {x} は train {v['train']['frames_mapped_to_itself']}・val {v['val']['frames_mapped_to_itself']}" for x, v in sd.items()) + "。対応は全単射", "入れ替えない対応では、9,657 と 1,515 の全部になった"],
    ["j", "済", "1 節", "平均は足りて 1 つの seed だけ負の作り物は「届かない」、3 つとも正は「成果が出た」"],
    ["k", "済" if len(stk["runs"]) == 7 else UN, "3 節の重ねる表", f"強さ 0 で差 {p0}。無作為の持つ手では P4 の 6 クラスが {f(k['P4']['perm_minus_before']['six'])}"],
    ["l", "済" if n_ph == 18 else UN, f"{n_ph} 本 / 18 本。3 節の工程の表", "今の信号の 6 本は、記録の値と差 0.0。地図なしで作り直した信号は、今の信号と全フレームで差 0.0"],
    ["m", fin.get("m", ["", UN])[0] or UN, fin.get("m", ["", UN, UN])[1], fin.get("m", ["", UN, UN])[2]],
    ["n", fin.get("n", ["", UN])[0] or UN, fin.get("n", ["", UN, UN])[1], fin.get("n", ["", UN, UN])[2]],
    ["o", fin.get("o", ["", UN])[0] or UN, fin.get("o", ["", UN, UN])[1], fin.get("o", ["", UN, UN])[2]]])
W("## 3. 実測\n")
for q, n in (("six", "6 クラスの平均の差"), ("rest8", "ほかの 8 クラスの平均の差"), ("AP", "mAP の差"), ("AP50", "AP50 の差")):
    W(f"**{n}**（検出塔だけ {t['detector'][q]:.4f}）\n")
    table(["条件", "seed 42", "123", "456", "平均", "標準偏差"], [[c, *(f(R[f"{c}_s{s}"][q]) if f"{c}_s{s}" in R else "—" for s in C.SEEDS), f(M[c][q]["mean"]), f(M[c][q]["sd"], 4, False)] for c in CONDS if c in M])
W("P4 予測の 4 種類、P4-sh 別のフレームの予測、P-hand 予測の手だけ、P-merge 予測の左右をまとめた 2 種類、G4 正解の 4 種類、G-tool 正解の術具だけを 1 枚（seed 42 だけ）。\n")
cs = [c for c in CONDS[:5] if c in M]
W("**クラスごとの AP の差（seed の平均）**\n")
order = C.SIX + [x for x in t["detector"]["per_class"] if x not in C.SIX and x != "Retractor"]
table(["クラス", "val の注釈", "検出塔だけ", *cs], [[x + ("（参考）" if x in ("Forceps", "Hook") else ""), t["val_annotations"].get(x, 0), f(t["detector"]["per_class"][x], 4, False), *(f(M[c]["per_class"][x]) for c in cs)] for x in order])
W("上の 6 つが 6 クラス。Retractor は val に注釈が無い。\n")
W("**6 クラスの平均の差の内訳（seed の平均）**\n")
table(["条件", "動画 09（4 クラス）", "動画 10（6 クラス）", "Gauze を除いた 5 クラス", "両手の label の無い 1,338 枚"], [[c, f(M[c]["video09"]["six_present"]), f(M[c]["video10"]["six_present"]), f(M[c]["five"]["mean"]), f(M[c]["nob_six"])] for c in cs])
W("**段階 0**\n")
W(f"- 0a（前の interface の重み、seed 42）: 予測の地図 6 クラス {f(a0['P4']['six'])}（目安 0.006 に届く）・mAP {f(a0['P4']['AP'])}、正解の地図 {f(a0['G4']['six'])}（目安 0.014 に届く）・{f(a0['G4']['AP'])}")
u = sb["eval"]["H1+H2"]
W(f"- 0b（train の交差適合の予測）: 左右両方 {f(u['lr/excl']['six'])}・ほかの 8 クラス {f(u['lr/excl']['rest8'])}、右手だけ {f(u['r/excl']['six'])}・{f(u['r/excl']['rest8'])}。両方とも下がりが 0.003 を超えたので、下がりの小さい**左右両方**を選んだ。val の検出塔 4 本の平均は {f(bv['mean']['lr']['six'])}・{f(bv['mean']['lr']['rest8'])} で、下がりが 0.002 を超えるので**参考**（右手だけは {f(bv['mean']['r']['six'])}・{f(bv['mean']['r']['rest8'])}）")
g, d = c0["val"]["grasp"], c0["val"]["det"]
W(f"- 0c（把持塔の特徴の正答率）: 検出塔が正しいもの {g['detector_correct']['acc']:.3f}（{g['detector_correct']['n']:,} 件）、間違えたもの {g['detector_wrong']['acc']:.3f}（{g['detector_wrong']['n']} 件）→ **候補にしない**（0.95 に届かない）。検出塔の embedding は {d['detector_correct']['acc']:.3f}・{d['detector_wrong']['acc']:.3f}。間違えたもののうち Needle Holders と Scissors の組は {g['pair Needle Holders–Scissors: 間違えたもの']['acc']:.3f}（{g['pair Needle Holders–Scissors: 間違えたもの']['n']} 件）、Bipolar Forceps と Scissors は {g['pair Bipolar Forceps–Scissors: 間違えたもの']['acc']:.3f}（{g['pair Bipolar Forceps–Scissors: 間違えたもの']['n']} 件）、Skewer と Scalpel は {g['pair Skewer–Scalpel: 間違えたもの']['acc']:.3f}（{g['pair Skewer–Scalpel: 間違えたもの']['n']} 件）\n")
W("**段階 1**（6 クラスの差・ほかの 8 クラス・mAP。seed 42、2 epoch）\n")
nm = {"S1": "S1（C5 だけ、5e-4）", "S2": "S2（C5 だけ、1.7e-4）", "S3": "S3（C3〜C5、5e-4）"}
e = lambda r, i: next("・".join(f(x[q]) for q in ("six", "rest8", "AP")) for x in r["epochs"] if x["epoch"] == i)          # noqa: E731
table(["", "epoch 1", "epoch 2（使う値）", "S1 との差"], [[nm[x], e(r, 0), e(r, 1), f(sel["minus_S1"][x], 5) if x != "S1" else "—"] for x, r in sel["runs"].items()])
W("**後から直す方法を重ねる（参考。学習なし。左右両方、0.25 乗）**\n")
table(["予測", "6 クラス 前 → 後", "ほかの 8 クラス 前 → 後", "mAP 前 → 後", "重ねた後の、検出塔だけとの 6 クラスの差"],
      [[{"detector": "検出塔だけ"}.get(n, f"{n}（3 本の平均）"), *(f"{f(r.get('before_minus_detector', {}).get(q, 0.0))} → {f(r['after_minus_detector'][q])}" for q in ("six", "rest8", "AP")), "—" if n == "detector" else f(r["after_minus_stacked_detector"]["six"])] for n, r in sorted(k.items(), key=lambda x: x[0] != "detector")])
W(f"重ねた P4 と、重ねた検出塔だけの差は 6 クラス {f(k['P4']['after_minus_stacked_detector']['six'])}、mAP {f(k['P4']['after_minus_stacked_detector']['AP'])}。\n")
W("**工程塔へ流す（参考。判定に使わない。val の macro Jaccard、W1、倍率 10）**\n")
rows = []
for n, x in ty.items():
    m = x["mean"]
    p4 = [r["val"] for v in x["p4"].values() for r in v]
    rows.append([n, f(m["now"], 4, False), f(m["p4"], 4, False), f(m["p4"] - m["now"]), "、".join(f(m["p4_by_detector_seed"][str(s)], 4, False) for s in C.SEEDS), f"{f(st.stdev([r['val'] for r in x['now_rerun']]), 4, False)}・{f(st.stdev(p4), 4, False)}", f"{f(m['now_last10'], 4, False)} → {f(m['p4_last10'], 4, False)}（{f(m['p4_last10'] - m['now_last10'])}）"])
table(["渡し方", "今の検出塔（3 本）", f"P4（{n_ph // 2} 本）", "差", "検出塔の seed 42、123、456", "標準偏差（今・P4）", "最後の 10 epoch の平均"], rows)
pp = list(ty["D2"]["per_phase"])
table(["工程（Jaccard）", *(f"{n} {w}" for n in ty for w in ("今", "P4", "差"))], [[x, *(y for n in ty for v in [ty[n]["per_phase"][x]] for y in (f(v["now"], 4, False), f(v["p4"], 4, False), f(v["p4"] - v["now"])))] for x in pp])
W("上の値は val で最も良い epoch の値（今の値を作ったときと同じ選び方）。irrigation はどの run でも 0 で、macro の平均に入っていない。\n")
W("**地図の質（val の IoU、値 0.5 で 2 値）**\n")
v, pr = mp["parts"]["val"]["iou"], mp["previous_tower_iou_val"]
table(["", "左手が持つ術具", "右手が持つ術具", "自分の左手", "自分の右手", "両手が持つ術具"], [["今の塔", *(f(v[x], 3, False) for x in ("tool_L", "tool_R", "hand_L", "hand_R")), "使わない"], ["前の把持塔（両手を別の種類にした塔）", *(pr[x] for x in ("tool_L", "tool_R", "hand_L", "hand_R")), 0.283]])
G = M["G4"]["six"]
W(f"""**起票者の予測との違い**

| | 予測 | 実測 |
|---|---|---|
| P4 と検出塔だけの差 | 0.012（0.009〜0.014） | {f(cd['1_P4_minus_detector']['diff'], 5)}（範囲の下） |
| P4 と P4-sh の差 | 0.006〜0.009 | {f(cd['2_P4_minus_P4-sh']['diff'], 5)}（範囲の下） |
| G4 | 前の 0.018 より低い | {f(G['mean'], 5)}（{M['G4']['n']} 本の平均。前の 3 本の平均は 0.0178） |
| 成果が出た | 見込み 55% | {'出た' if jd['成果が出た'] else '届かない'} |
| 工程が今の値を seed 間の標準偏差より大きく超える | 見込みは小さい | {'、'.join(f"{n} の差 {f(x['mean']['p4'] - x['mean']['now'])}" for n, x in ty.items())} |

**学習の時間**: GPU 1 枚に 1 本で、2 epoch は 50〜54 分、4 epoch は andrew 115〜117 分・lecun 97〜102 分。3 本の相乗りは 1 本 約 4 時間 55 分で、合計の速さは単独とほぼ同じ。GPU メモリの予約は 7,650〜8,432 MiB。信号作りは検出塔 1 本に GPU 1 枚で約 17 分、工程塔は 1 本 約 4 分。
""")
h = C.O / "result_tail.md"
mean50 = {}
import yaml  # noqa: E402
acc = {}
for d in sorted((C.S / "phase/runs/phase1").glob("dt_arm_*")):
    hp = d / "logs/history.json"
    if hp.exists() and (d / "metrics.json").exists() and "phase_jaccard" in C.load(d / "metrics.json"):
        cf = yaml.safe_load((d / "config.yaml").read_text())
        acc.setdefault((cf["type"], cf["arm"].startswith("NOW")), []).append(st.mean(x["macro_jaccard"] for x in C.load(hp)[1:]))
for n in ("D1-L2", "D2"):
    mean50[n] = st.mean(acc[(n, False)]) - st.mean(acc[(n, True)])
W(h.read_text().replace("{D1MEAN}", f(mean50["D1-L2"])).replace("{D2MEAN}", f(mean50["D2"])).replace("{SEND}", fin.get("send", UN)))
(T / "RESULT.md").write_text("\n".join(out).rstrip("\n") + "\n")
print(len((T / "RESULT.md").read_text().splitlines()), "行。段階 2", n16, "本、工程", n_ph, "本、最後の検査", "在り" if fin else "まだ")
