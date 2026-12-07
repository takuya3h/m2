"""VLM（Qwen3.8-27B, vLLM）にフレームごとの選択肢の番号を答えさせる。

段:
  format   追加の動画 17〜21 の 30 枚で出力の形を確かめる（送らない）
  freeze   形の指示の版を決め、プロンプトの hash を固定する
  generate Fold A の val、次に train を動画ごとに生成し、動画ごとの答えのファイルを書く
  repeat   val の 50 枚を同じ入力でもう一度生成する（一回目は generate の答え）

画像、答え、出力の原文は STORE（repo の外、同期の対象外）にだけ書く。
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import io
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (KEYS, MODEL, QUESTIONS, REVISION, STORE, TASK, VAL, TRAIN, build_prompt,  # noqa: E402
                    check_videos, equidistant, extra_frames, sha256_text, target_frames, validate,
                    video_of)
from send import try_send_video  # noqa: E402

MAX_TOKENS = 256
FROZEN = STORE / "frozen_prompt.json"


def settings(batch_size: int, prompt_sha: str, format_rev: int) -> dict:
    from importlib.metadata import version
    return {"task_id": TASK, "model": "Qwen/Qwen3.8-27B", "revision": REVISION, "dtype": "bfloat16",
            "tensor_parallel_size": 2, "seed": 42, "temperature": 0, "max_tokens": MAX_TOKENS,
            "enable_thinking": False, "max_model_len": 8192, "gpu_memory_utilization": 0.85,
            "enforce_eager": True, "batch_size": batch_size, "prompt_sha256": prompt_sha,
            "format_rev": format_rev, "vllm": version("vllm"), "transformers": version("transformers"),
            "guided_decoding": False}


class Engine:
    def __init__(self, prompt: str, batch_size: int):
        from transformers import AutoProcessor
        from vllm import LLM, SamplingParams
        self.processor = AutoProcessor.from_pretrained(MODEL, local_files_only=True)
        messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
        self.formatted = self.processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        self.llm = LLM(model=str(MODEL), dtype="bfloat16", tensor_parallel_size=2, seed=42,
                       max_model_len=8192, max_num_seqs=batch_size, gpu_memory_utilization=0.85,
                       limit_mm_per_prompt={"image": 1, "video": 0}, enforce_eager=True,
                       disable_log_stats=True,
                       # ilya では GPU 間の直接転送を使う独自の all-reduce が止まった（2026-12-07）。そこでだけ 1 にする
                       disable_custom_all_reduce=os.environ.get("VLM_CHOICE_NO_CUSTOM_AR") == "1")
        self.sampling = SamplingParams(temperature=0, max_tokens=MAX_TOKENS, seed=42)
        self.grids = {}

    def run(self, batch):
        from PIL import Image
        images = []
        for _, path in batch:
            with Image.open(path) as im:
                rgb = im.convert("RGB")
            images.append(rgb)
            if rgb.size not in self.grids:
                ip = self.processor.image_processor
                t, h, w = ip(images=rgb, return_tensors="pt")["image_grid_thw"][0].tolist()
                self.grids[rgb.size] = {"original_wh": list(rgb.size), "grid_thw": [t, h, w],
                                        "image_tokens": t * h * w // ip.merge_size ** 2}
        tick = time.monotonic()
        results = self.llm.generate([{"prompt": self.formatted, "multi_modal_data": {"image": im}}
                                     for im in images], self.sampling, use_tqdm=False)
        elapsed = time.monotonic() - tick
        rows = []
        for (frame, path), im, res in zip(batch, images, results, strict=True):
            out = res.outputs[0]
            parsed, issue = validate(out.text)
            rows.append({"frame": frame, "video": video_of(frame), "raw": out.text, "parsed": parsed,
                         "parse_error": issue,
                         "key_order_as_asked": parsed is not None and list(parsed) == KEYS,
                         "finish": out.finish_reason,
                         "output_tokens": len(out.token_ids), "vision": self.grids[im.size],
                         "batch_seconds": elapsed, "batch_size": len(batch)})
            im.close()
        return rows


def run_batches(engine_factory, samples, directory: Path, digest: str, batch_size: int, tag: str):
    """part ファイルで再開できるように回す。返すのは全行。"""
    directory.mkdir(parents=True, exist_ok=True)
    engine = None
    rows_all = []
    for offset in range(0, len(samples), batch_size):
        batch = samples[offset:offset + batch_size]
        part = directory / f"part-{offset:06d}.jsonl"
        if part.exists():
            rows = [json.loads(x) for x in part.read_text().splitlines()]
        else:
            if engine is None:
                engine = engine_factory()
            rows = engine.run(batch)
            for r in rows:
                r["prompt_sha256"] = digest
            tmp = part.with_suffix(".partial")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            tmp.replace(part)
        if [r["frame"] for r in rows] != [f for f, _ in batch] or any(r["prompt_sha256"] != digest for r in rows):
            raise ValueError(f"保存済みの part が入力と合わない: {part}")
        rows_all.extend(rows)
        fails = sum(bool(r["parse_error"]) for r in rows_all)
        print(f"{tag} {len(rows_all)}/{len(samples)} parse_failures={fails}", flush=True)
    return rows_all, engine


def write_answers(video: str, rows, digest: str):
    """動画ごとの答えのファイル。各行: フレームの識別子、質問ごとの番号、解析の失敗の印。"""
    ans = STORE / "answers"
    ans.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["frame", *KEYS, "parse_failed"])
    for r in sorted(rows, key=lambda r: r["frame"]):
        if r["parse_error"]:
            w.writerow([r["frame"], *([""] * len(KEYS)), 1])
        else:
            w.writerow([r["frame"], *[r["parsed"][k] for k in KEYS], 0])
    tmp = ans / f".{video}.csv.partial"
    tmp.write_text(buf.getvalue())
    tmp.replace(ans / f"{video}.csv")


def write_definition(digest: str, format_rev: int):
    ans = STORE / "answers"
    ans.mkdir(parents=True, exist_ok=True)
    definition = {
        "task_id": TASK, "prompt_sha256": digest, "format_rev": format_rev,
        "file_per_video": "<video>.csv", "columns": ["frame", *KEYS, "parse_failed"],
        "missing_value": "", "parse_failed": "1 は解析の失敗（その行の番号は空）。0 は成功",
        "option_numbering": "1 始まり。表の並びの順。最後の番号は「見えない、判断できない」",
        "questions": [{k: q[k] for k in ("id", "question_ja", "question_en", "n_options",
                                         "unknown_option", "options_ja", "options_en")} for q in QUESTIONS],
    }
    (ans / "questions.json").write_text(json.dumps(definition, ensure_ascii=False, indent=2) + "\n")


def frozen():
    data = json.loads(FROZEN.read_text())
    prompt = build_prompt(data["format_rev"])
    if sha256_text(prompt) != data["prompt_sha256"]:
        raise ValueError("固定したプロンプトと hash が合わない")
    return prompt, data["prompt_sha256"], data["format_rev"]


def main():
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "VLLM_NO_USAGE_STATS", "DO_NOT_TRACK"):
        os.environ[key] = "1"
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=("format", "freeze", "generate", "repeat"))
    ap.add_argument("--format-rev", type=int, default=0)
    ap.add_argument("--batch-size", type=int, default=32)
    # 二台で分けて回すときに、generate で回す動画とその順を指定する（利用者の指示 2026-12-07「ilya の GPU も使って並行して」）
    ap.add_argument("--videos", nargs="+")
    args = ap.parse_args()
    STORE.mkdir(parents=True, exist_ok=True)

    if args.stage == "freeze":
        prompt = build_prompt(args.format_rev)
        digest = sha256_text(prompt)
        FROZEN.write_text(json.dumps({"format_rev": args.format_rev, "prompt_sha256": digest}) + "\n")
        print(digest)
        return

    if args.stage == "format":
        prompt = build_prompt(args.format_rev)
        digest, rev = sha256_text(prompt), args.format_rev
        samples = extra_frames(30)
        groups = [("format", samples)]
    else:
        prompt, digest, rev = frozen()
        target = target_frames()
        if args.stage == "generate":
            groups = [(v, [s for s in target[split] if video_of(s[0]) == v])
                      for split, vids in (("val", VAL), ("train", TRAIN)) for v in vids]
            if args.videos:
                by_video = dict(groups)
                groups = [(v, by_video[v]) for v in args.videos]
        else:
            groups = [("repeat", equidistant(target["val"], 50))]
    bad = check_videos({video_of(f) for _, s in groups for f, _ in s})
    if bad:
        raise ValueError(f"許された範囲の外の動画: {bad}")

    base = STORE / "raw" / f"{args.stage}-{digest[:16]}"
    base.mkdir(parents=True, exist_ok=True)
    conf = settings(args.batch_size, digest, rev)
    cpath = base / "generation.json"
    if cpath.exists() and json.loads(cpath.read_text()) != conf:
        raise ValueError("既存の出力と生成の設定が違う")
    cpath.write_text(json.dumps(conf, indent=2) + "\n")
    (base / "prompt.txt").write_text(prompt)
    if args.stage == "generate":
        write_definition(digest, rev)

    holder = {}

    def factory():
        if "engine" not in holder:
            holder["engine"] = Engine(prompt, args.batch_size)
        return holder["engine"]

    with (base / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        start = time.monotonic()
        summary = {"stage": args.stage, "prompt_sha256": digest, "groups": {}}
        for name, samples in groups:
            t0 = time.monotonic()
            rows, _ = run_batches(factory, samples, base / name, digest, args.batch_size, name)
            summary["groups"][name] = {"frames": len(rows),
                                       "parse_failures": sum(bool(r["parse_error"]) for r in rows),
                                       "wall_seconds_this_invocation": time.monotonic() - t0}
            if args.stage == "generate":
                write_answers(name, rows, digest)
                with (STORE / "answers" / "videos_done.txt").open("a") as fh:
                    fh.write(name + "\n")
                try_send_video(name)
        summary["wall_seconds_this_invocation"] = time.monotonic() - start
        (base / f"summary-{int(time.time())}.json").write_text(json.dumps(summary, indent=2) + "\n")
        print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
