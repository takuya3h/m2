"""REPORT.md を記録から作る（Task D）。フレームごとの答えと出力の原文は載せない。手転記しない。"""
from __future__ import annotations

import csv
import hashlib
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (HERE, KEYS, N_OPTIONS, QUESTIONS, REVISION, RUNTIME, STORE, TASK, TRAIN, VAL,  # noqa: E402
                    sha256_file)

ANS = STORE / "answers"


def load(videos):
    rows = []
    for v in videos:
        with open(ANS / f"{v}.csv", newline="") as fh:
            rows += list(csv.DictReader(fh))
    return rows


def raw_rows(stage):
    out = []
    for part in sorted((STORE / "raw").glob(f"{stage}-*/*/part-*.jsonl")):
        out += [json.loads(x) for x in part.read_text().splitlines()]
    return out


def host_map():
    """動画ごとに生成した台。pull_parts.sh が取り込んだ動画はその台、ほかは bengio。

    取り込んだ時の part の要約（sha256sum の出力の sha256）と、いまの bengio の part の要約が一致することも確かめる
    （取り込みの後に bengio が書き換えていないこと）。
    """
    hosts = {v: "bengio" for v in (*VAL, *TRAIN)}
    for log in sorted((STORE / "logs").glob("pull_*.log")):
        host = log.stem.removeprefix("pull_")
        for line in log.read_text().splitlines():
            f = line.split()
            if len(f) > 2 and f[1] == "pulled":
                fields = dict(x.split("=", 1) for x in f[3:] if "=" in x)
                d = next((STORE / "raw").glob("generate-*")) / f[2]
                now = hashlib.sha256("".join(f"{sha256_file(q)}  {q.name}\n"
                                             for q in sorted(d.glob("part-*.jsonl"))).encode()).hexdigest()
                if fields.get("match") != "yes" or now != fields["parts_digest"]:
                    raise ValueError(f"取り込んだ part の要約が合わない: {line}")
                hosts[f[2]] = host
    return hosts


def gpu_peak(prefix, directory=STORE / "logs"):
    peak = {}
    for f in directory.glob(f"{prefix}-*.gpu_mem.csv"):
        for row in csv.reader(open(f)):
            if len(row) < 3:
                continue
            idx, mem = row[1].strip(), int(row[2].strip().split()[0])
            peak[idx] = max(peak.get(idx, 0), mem)
    return peak


def fmt(x, nd=4):
    return f"{x:.{nd}f}"


def main():
    split_rows = {"train": load(TRAIN), "val": load(VAL)}
    agg = {"task_id": TASK, "splits": {}}
    lines = [f"# VLM の選択肢の答え — {TASK}", "",
             "記録（repo の外 `/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers/`）から "
             "`tools/aggregate.py` が作る。フレームごとの答えと VLM の出力の原文は載せない。", ""]
    # 1・2 選択肢の割合、「見えない、判断できない」の割合、解析の失敗
    gen = raw_rows("generate")
    fail_reason = Counter(r["parse_error"] for r in gen if r["parse_error"])
    for split, rows in split_rows.items():
        ok = [r for r in rows if r["parse_failed"] == "0"]
        dist = {}
        for q in QUESTIONS:
            c = Counter(int(r[q["id"]]) for r in ok)
            dist[q["id"]] = {str(i): c.get(i, 0) / len(ok) for i in range(1, q["n_options"] + 1)}
        agg["splits"][split] = {"frames": len(rows), "parsed": len(ok),
                                "parse_failed": len(rows) - len(ok), "distribution": dist}
    lines += ["## 1. 質問ごとの選択肢の割合", "",
              "分母は解析に成功したフレーム。番号は 1 始まり、最後の番号は「見えない、判断できない」。", ""]
    for split in ("train", "val"):
        s = agg["splits"][split]
        lines += [f"### {split}（{s['frames']} 枚、解析の成功 {s['parsed']}、失敗 {s['parse_failed']}）", "",
                  "| 記号 | 質問 | " + " | ".join(str(i) for i in range(1, 10)) + " |",
                  "|---|---|" + "---:|" * 9]
        for q in QUESTIONS:
            cells = [fmt(s["distribution"][q["id"]][str(i)], 3) if i <= q["n_options"] else ""
                     for i in range(1, 10)]
            lines.append(f"| {q['id']} | {q['question_ja']} | " + " | ".join(cells) + " |")
        lines.append("")
    lines += ["## 2. 「見えない、判断できない」の割合と解析の失敗", "",
              "| 記号 | 見えない（train） | 見えない（val） | 範囲の外・型の失敗の件数（全体） |", "|---|---:|---:|---:|"]
    for q in QUESTIONS:
        u = str(q["unknown_option"])
        per_q = sum(v for k, v in fail_reason.items() if k.endswith(":" + q["id"]))
        lines.append(f"| {q['id']} | {fmt(agg['splits']['train']['distribution'][q['id']][u], 3)} | "
                     f"{fmt(agg['splits']['val']['distribution'][q['id']][u], 3)} | {per_q} |")
    frame_wide = {k: v for k, v in fail_reason.items() if ":" not in k}
    lines += ["", f"解析の失敗はフレーム単位で数える。全体 {sum(fail_reason.values())} 件（理由別 "
              f"{dict(sorted(fail_reason.items()))}）。質問に帰せない失敗（JSON でない・鍵の集合の違い）は "
              f"{sum(frame_wide.values())} 件。鍵の順序が問いの順と違った成功は "
              f"{sum(1 for r in gen if r['parsed'] is not None and not r.get('key_order_as_asked', True))} 件。", ""]
    agg["parse_errors"] = dict(fail_reason)
    # 3 繰り返しの一致
    checks_c = json.loads((HERE / "results/checks_c.json").read_text())["c"] \
        if (HERE / "results/checks_c.json").exists() else None
    lines += ["## 3. 繰り返しの一致", ""]
    if checks_c:
        lines += [f"val の等間隔の {checks_c['frames']} 枚を同じ入力で二回生成（一回目は本番の答え）。"
                  f"一致の割合の分母は {checks_c['frames']} 枚（どちらかが解析の失敗なら不一致）。"
                  f"両方の成功 {checks_c['both_parsed']}、一回目の失敗 {checks_c['first_failed']}、"
                  f"二回目の失敗 {checks_c['second_failed']}。", "",
                  "| 記号 | 一致の割合（分母 50） | 両方の成功の中での一致（参考） |", "|---|---:|---:|"]
        # 失敗は不一致に数えるので、一致の件数は両方の成功の中の一致の件数に等しい
        cond = {k: round(checks_c["agreement"][k] * checks_c["frames"]) / checks_c["both_parsed"] for k in KEYS}
        lines += [f"| {k} | {fmt(checks_c['agreement'][k], 2)} | "
                  f"{round(checks_c['agreement'][k] * checks_c['frames'])}/{checks_c['both_parsed']} "
                  f"（{fmt(cond[k], 3)}） |" for k in KEYS]
        agg["repeat_agreement"] = checks_c["agreement"]
        agg["repeat_agreement_both_parsed"] = cond
    else:
        lines.append("未測定（UNKNOWN）")
    lines.append("")
    # 4 所要と記憶量
    per_frame = [r["batch_seconds"] / r["batch_size"] for r in gen]
    batches = {}
    for r in gen:
        batches[(r["batch_seconds"], r["batch_size"], r["frame"][:4])] = r["batch_seconds"]
    total_gen = sum(r["batch_seconds"] / r["batch_size"] for r in gen)
    runs = (STORE / "logs/runs.txt").read_text().splitlines() if (STORE / "logs/runs.txt").exists() else []
    hosts = host_map()
    per_host = {}
    for r in gen:
        d = per_host.setdefault(hosts[r["video"]], {"videos": [], "frames": 0, "seconds": 0.0})
        d["frames"] += 1
        d["seconds"] += r["batch_seconds"] / r["batch_size"]
        if r["video"] not in d["videos"]:
            d["videos"].append(r["video"])
    remote_runs = {h: (STORE / "logs" / h / "runs.txt").read_text().splitlines()
                   for h in per_host if (STORE / "logs" / h / "runs.txt").exists()}
    agg["hosts"] = hosts
    agg["timing"] = {"frames": len(gen), "generate_seconds_sum": total_gen,
                     "seconds_per_frame_mean": total_gen / len(gen) if gen else None,
                     "seconds_per_frame_median": statistics.median(per_frame) if per_frame else None,
                     "per_host": per_host, "runs": runs, "remote_runs": remote_runs,
                     "gpu_peak_mib": {"format": gpu_peak("format"), "generate": gpu_peak("generate"),
                                      "repeat": gpu_peak("repeat"),
                                      **{f"generate@{h}": gpu_peak("generate", STORE / "logs" / h)
                                         for h in per_host if h != "bengio"}}}
    lines += ["## 4. 所要と GPU の記憶量", "",
              f"- 生成の時間の和（バッチの生成時間の和、画像の読み込みを除く）: {fmt(total_gen / 3600, 3)} 時間、"
              f"{len(gen)} 枚、一枚あたり {fmt(agg['timing']['seconds_per_frame_mean'], 3)} 秒",
              "- 台ごと（生成した動画、枚数、一枚あたりの秒）:"]
    lines += [f"  - {h}: 動画 {'・'.join(sorted(d['videos']))}、{d['frames']} 枚、"
              f"{fmt(d['seconds'] / d['frames'], 3)} 秒" for h, d in sorted(per_host.items())]
    lines += ["- 段ごとの起動と終了（UTC、bengio の `logs/runs.txt`）:"]
    lines += [f"  - `{x}`" for x in runs]
    for h, rr in sorted(remote_runs.items()):
        lines += [f"- {h} の起動と終了（UTC、`logs/{h}/runs.txt`）:"] + [f"  - `{x}`" for x in rr]
    lines += [f"- GPU の記憶量の最大（nvidia-smi、2 秒ごと、MiB）: {agg['timing']['gpu_peak_mib']}", ""]
    # 5 プロンプトと重み
    frozen = json.loads((STORE / "frozen_prompt.json").read_text())
    prompt_path = HERE / "prompt.txt"
    manifest = RUNTIME / "logs/ilya_Qwen3.8-27B-manifest.json"
    m = json.loads(manifest.read_text())
    lines += ["## 5. プロンプトとモデル", "",
              f"- プロンプトの sha256: `{frozen['prompt_sha256']}`（形の指示の版 {frozen['format_rev']}）。"
              f"全文は `prompt.txt`（sha256 `{sha256_file(prompt_path)}`）",
              f"- モデル: `{m['source']}` revision `{REVISION}`、license `{m['license']}`。"
              f"{len(m['files'])} ファイル、{sum(v['bytes'] for v in m['files'].values())} バイト。"
              f"目録の sha256 `{sha256_file(manifest)}`（ilya の目録を写したもの。全ファイルの sha256 が一致）",
              "- 生成: vLLM 0.34.0、BF16、テンソル並列 2、seed 42、temperature 0、max_tokens 256、"
              "思考の出力は無効、guided decoding なし。台は bengio と andrew が RTX A6000 × 2、ilya が RTX 6000 Ada × 2"
              "（ilya だけ GPU 間の直接転送と独自の all-reduce を切った: `NCCL_P2P_DISABLE=1`、"
              "`VLM_CHOICE_NO_CUSTOM_AR=1`）。実行環境（vlm-venv）は bengio の写し、重みは三台とも目録と sha256 が一致",
              f"- 動画ごとの生成の台: {', '.join(f'{v} {h}' for v, h in hosts.items())}", ""]
    # 6 送り出し
    checks_e = json.loads((HERE / "results/checks_e.json").read_text())["e"] \
        if (HERE / "results/checks_e.json").exists() else None
    lines += ["## 6. 送り出し", ""]
    if checks_e:
        sent = sum(r["status"] == "sent" for r in checks_e["files"].values())
        lines += [f"- 照合が通ったファイル {sent}/{len(checks_e['files'])}、全体の判定 "
                  f"{'一致' if checks_e['pass'] else '不一致または未送'}、保留の記録 {checks_e['hold_events']} 件",
                  "", "| ファイル | 状態 | 行数（送り元 / andrew） | sha256 の一致 |", "|---|---|---|---|"]
        for n, r in checks_e["files"].items():
            same = r["local_sha256_now"] is not None and r["local_sha256_now"] == r["sent_sha256"] == r["remote_sha256"]
            lines.append(f"| {n} | {r['status']} | {r['lines_local']} / {r['lines_remote']} | {same} |")
    else:
        lines.append("未測定（UNKNOWN）")
    lines.append("")
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results/aggregate.json").write_text(json.dumps(agg, indent=2, ensure_ascii=False) + "\n")
    (HERE / "REPORT.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
