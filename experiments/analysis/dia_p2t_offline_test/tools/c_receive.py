"""対の契約の信号の受け取り（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task C、完了判定 g・h、関門 G3）。

    c_receive.py                     origin の対の分岐の handoff/handoff.json を読み、信号を bengio から写して確かめる
    c_receive.py --marker <file> --host ""  --sig-dir <dir> --out <json>   印をファイルから読み、手元の経路から写す（対照用）

印の項目のうち在りかが `.../s<seed>/P8*.npz` のものを信号とみなし、次の名前で <sig-dir>/seed<seed>/ に写す。
    P8_train→pred_train  P8_val→pred_val  P8_test→pred_test  P8cf_train→cf_train
    P8shuf_train→shuffle_train  P8shuf_val→shuffle_val  P8shuf_test→shuffle_test
交差適合の出所（どの半分の塔がどの動画に出したか）は、項目の provenance か、同じ在りかの record.json
（files.P8cf_train.provenance）から読む。写すのは読むだけの rsync で、SSH は known_hosts を変えない設定で使う。

確かめること（signals_check の関数をそのまま使う）: バイト数と sha256 が印と一致、フレームの集合が Fold A の split の
術具注釈のあるフレームと一致、次元が八、seed が三つ、入れ替えの多重集合が予測と一致し対応が変わった割合が正、
交差適合の信号の各動画がそれを出した塔の学んだ動画に入っていない。一つでも外れたら pass は False（関門 G3 は ask）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import signals_check as SC  # noqa: E402

PAIR_BRANCH = "origin/feat/dia-t2p-offline-test-bengio"
PAIR_MARKER = "experiments/analysis/dia_t2p_offline_test/handoff/handoff.json"
SSH = "ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=15"
NAMES = {"P8_train": "pred_train", "P8_val": "pred_val", "P8_test": "pred_test", "P8cf_train": "cf_train",
         "P8shuf_train": "shuffle_train", "P8shuf_val": "shuffle_val", "P8shuf_test": "shuffle_test"}
SPLIT = {"pred_train": "train", "pred_val": "val", "pred_test": "test", "cf_train": "train",
         "shuffle_train": "train", "shuffle_val": "val", "shuffle_test": "test"}
PAT = re.compile(r"s(\d+)/(P8\w*)\.npz$")
KNOWN_HOSTS = Path.home() / ".ssh/known_hosts"


def md5(path: Path) -> str | None:
    return hashlib.md5(path.read_bytes()).hexdigest() if path.exists() else None


def fetch(host: str, src: str, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["rsync", "-L", "-t"] + (["-e", SSH, f"{host}:{src}"] if host else [src]) + [str(dst)]
    subprocess.run(cmd, check=True)


def read_marker(a) -> tuple[dict, dict]:
    if a.marker:
        return json.loads(Path(a.marker).read_text()), {"file": a.marker, "sha256": C.sha256(a.marker)}
    tip = C.git("rev-parse", a.branch)
    text = C.git("show", f"{a.branch}:{PAIR_MARKER}")
    return json.loads(text), {"branch": a.branch, "commit": tip, "path": PAIR_MARKER,
                              "blob": C.git("rev-parse", f"{a.branch}:{PAIR_MARKER}")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--branch", default=PAIR_BRANCH)
    ap.add_argument("--marker", default=None)
    ap.add_argument("--host", default="bengio")
    ap.add_argument("--sig-dir", default=str(C.STORE / "signals"))
    ap.add_argument("--out", default=str(C.DEST / "c_signals.json"))
    a = ap.parse_args()

    marker, source = read_marker(a)
    sig_dir = Path(a.sig_dir)
    items, missing, rows = marker.get("items", []), [], []
    for it in items:
        m = PAT.search(it.get("path", ""))
        if not m or NAMES.get(m.group(2)) is None:
            continue
        seed, name = int(m.group(1)), NAMES[m.group(2)]
        if it.get("missing"):
            missing.append({"seed": seed, "name": name, "item": it.get("name")})
            continue
        rows.append({"seed": seed, "name": name, "item": it.get("name"), "src": it["path"], "host": it.get("host"),
                     "commit": it.get("commit"), "expected_bytes": it.get("bytes"), "expected_sha256": it["sha256"],
                     "provenance": it.get("provenance")})
    if not rows:
        raise SystemExit(f"[c_receive] 印に信号の項目が無い（項目 {[it.get('name') for it in items]}）。書かない")

    kh_before = md5(KNOWN_HOSTS)
    for r in rows:
        dst = sig_dir / f"seed{r['seed']}" / f"{r['name']}.npz"
        fetch(a.host, r["src"], dst)
        h = SC.hash_ok(dst, r["expected_sha256"])
        r.update({"dst": str(dst), "bytes": h["bytes"], "sha256": h["sha256"], "hash_ok": h["ok"],
                  "bytes_ok": r["expected_bytes"] is None or h["bytes"] == r["expected_bytes"]})

    seeds = sorted({r["seed"] for r in rows})
    by = {(r["seed"], r["name"]): r for r in rows}
    checks, prov_src = {}, {}
    train_videos = C.fold_a()["train"]
    for s in seeds:
        c = {"shape": {}, "shuffle": {}}
        for name, split in SPLIT.items():
            if (s, name) in by:
                c["shape"][name] = SC.shape_ok(by[(s, name)]["dst"], split, dim=8)
        for split in ("train", "val", "test"):
            sh, pr = by.get((s, f"shuffle_{split}")), by.get((s, f"pred_{split}"))
            if sh and pr:
                c["shuffle"][split] = SC.shuffle_check(sh["dst"], pr["dst"])
        cf = by.get((s, "cf_train"))
        if cf:
            prov = cf["provenance"]
            if prov is None:
                rec_src = str(Path(cf["src"]).parent / "record.json")
                rec_dst = sig_dir / f"seed{s}" / "record.json"
                fetch(a.host, rec_src, rec_dst)
                prov = json.loads(rec_dst.read_text())["files"]["P8cf_train"]["provenance"]
                exp = next((it["sha256"] for it in items if it.get("path") == rec_src), None)
                prov_src[s] = {"src": rec_src, "dst": str(rec_dst), "sha256": C.sha256(rec_dst), "expected_sha256": exp,
                               "ok": exp is None or C.sha256(rec_dst) == exp}
            else:
                prov_src[s] = {"src": "marker item"}
            producer = {v: p["tower_half"] for v, p in prov.items()}
            trained = {p["tower_half"]: p["tower_trained_videos"] for p in prov.values()}
            c["crossfit"] = SC.crossfit_ok(producer, trained, train_videos)
            c["crossfit_producers"] = {h: sorted(v for v, t in producer.items() if t == h) for h in sorted(trained)}
        checks[str(s)] = c
    kh_after = md5(KNOWN_HOSTS)

    # repo の中の項目（相対の在りか）は、印の commit の版の sha256 を印と突き合わせる（実物の印のときだけ）
    repo_items = []
    for it in items:
        p = it.get("path", "")
        if a.marker or p.startswith("/") or not it.get("commit"):
            continue
        body = subprocess.run(["git", "show", f"{it['commit']}:{p}"], cwd=C.ROOT, capture_output=True, check=True).stdout
        got = hashlib.sha256(body).hexdigest()
        repo_items.append({"name": it.get("name"), "path": p, "commit": it["commit"], "bytes": len(body), "sha256": got,
                           "expected_sha256": it.get("sha256"), "ok": got == it.get("sha256")})

    have = {s: sorted(n for (t, n) in by if t == s) for s in seeds}
    cf_complete = all("cf_train" in have[s] for s in seeds)
    ok_rows = all(r["hash_ok"] and r["bytes_ok"] for r in rows)
    ok_shape = all(v["frames_equal_fold"] and v["dim_ok"] and v["finite"] for c in checks.values() for v in c["shape"].values())
    ok_shuf = all(v["same_frames"] and v["multiset_equal"] and v["changed_fraction"] > 0
                  for c in checks.values() for v in c["shuffle"].values())
    ok_cf = all(c["crossfit"]["ok"] for c in checks.values() if "crossfit" in c)
    need = set(SPLIT) - {"cf_train"}
    ok_sets = seeds == list(C.SEEDS) and all(need <= set(have[s]) for s in seeds)
    out = {"task_id": C.TASK_ID, "marker_source": source, "pair_task_id": marker.get("task_id"), "host": a.host,
           "ssh_options": SSH if a.host else None, "known_hosts_md5": {"before": kh_before, "after": kh_after},
           "class_order": marker.get("class_order"), "files": [{k: v for k, v in r.items() if k != "provenance"} for r in rows],
           "missing_in_marker": missing, "seeds": seeds, "have": {str(s): v for s, v in have.items()},
           "cf_complete": cf_complete, "provenance_source": {str(s): v for s, v in prov_src.items()}, "checks": checks,
           "repo_items": repo_items,
           "ok": {"hash_bytes": ok_rows, "shape": ok_shape, "shuffle": ok_shuf, "crossfit": ok_cf, "seeds_and_sets": ok_sets,
                  "known_hosts_unchanged": kh_before == kh_after,
                  "record_and_repo_items": all(v.get("ok", True) for v in prov_src.values()) and all(r["ok"] for r in repo_items)},
           }
    out["pass"] = all(out["ok"].values())
    C.write_json(Path(a.out), out)
    print(json.dumps({"seeds": seeds, "have": out["have"], "missing": missing, "ok": out["ok"], "pass": out["pass"]},
                     ensure_ascii=False))
    for s, c in checks.items():
        print(s, {k: v["changed_fraction"] for k, v in c["shuffle"].items()}, c.get("crossfit"))


if __name__ == "__main__":
    main()
