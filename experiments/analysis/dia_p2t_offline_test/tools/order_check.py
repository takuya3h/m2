"""test の採点の順序の検査（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、完了判定 i・j）。

i: 選定の記録の commit が、最初の test の採点より前（commit の時刻 < 採点の時刻、かつ commit が採点の時の HEAD の祖先）。
   test の採点は構成と seed ごとに一度（scores/test の一つの名前に一つ、test_preds の数と一致）
j: w の記録の commit が、予測の腕の test の採点より前（同じ二つの条件）
i・j は主の run（C.primary_name）の採点で確かめる。契約の修正（2026-12-09）の前に採点した 4 epoch の値は not_primary に並べる。

    .venv/bin/python .../order_check.py            # 実物の記録を検査して order_check.json を書く
    .venv/bin/python .../order_check.py --controls # 作り物の記録で、順序を逆にすると落ちることを示す
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def t(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s)


def is_ancestor(commit: str, head: str) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", commit, head], cwd=C.ROOT).returncode == 0


def check(scores: list[dict], ancestor=is_ancestor) -> dict:
    """scores: 採点の記録（score.py の出力）の list。各記録の selection・w_record（予測の腕）・scored_at・head を使う。"""
    rows, names = [], [s["name"] for s in scores]
    for s in scores:
        sel = s.get("selection") or {}
        r = {"name": s["name"], "scored_at": s["scored_at"],
             "selection_commit": sel.get("commit"), "selection_commit_time": sel.get("commit_time")}
        r["i_ok"] = bool(sel.get("commit") and sel.get("pushed") and t(sel["commit_time"]) < t(s["started_at"])
                         and ancestor(sel["commit"], s["head"]))
        # 契約の修正 4: W2 は w を空の腕から取るので、空以外の三つの腕（予測・入れ替え・正解）が w の記録の後
        is_pred = "_pred_" in s["name"] or ("_w2_dlr" in s["name"] and "_empty_" not in s["name"])
        if is_pred:
            w = s.get("w_record") or {}
            r.update(w_commit=w.get("commit"), w_commit_time=w.get("commit_time"), w_path=w.get("path"))
            r["j_ok"] = bool(w.get("commit") and w.get("pushed") and t(w["commit_time"]) < t(s["started_at"])
                             and ancestor(w["commit"], s["head"]))
        rows.append(r)
    once = len(names) == len(set(names))
    return {"rows": rows, "each_once": once, "i_ok": once and all(r["i_ok"] for r in rows),
            "j_ok": all(r.get("j_ok", True) for r in rows), "n_scores": len(rows),
            "first_test_scored_at": min((r["scored_at"] for r in rows), default=None)}


def controls() -> dict:
    def rec(name, start, sel_time, w_time=None):
        s = {"name": name, "started_at": start, "scored_at": start, "head": "H",
             "selection": {"commit": "S", "pushed": True, "commit_time": sel_time}}
        if w_time:
            s["w_record"] = {"commit": "W", "pushed": True, "commit_time": w_time}
        return s
    anc = lambda c, h: True  # noqa: E731  作り物では祖先の関係は満たす（時刻の順だけを入れ替える）
    good = [rec("plain", "2026-12-10T10:00:00+09:00", "2026-12-10T09:00:00+09:00"),
            rec("dia_P2L_pred_noCF_seed42", "2026-12-10T12:00:00+09:00", "2026-12-10T09:00:00+09:00", "2026-12-10T11:00:00+09:00")]
    sel_after = [rec("plain", "2026-12-10T10:00:00+09:00", "2026-12-10T10:30:00+09:00")]
    w_after = [good[0], rec("dia_P2L_pred_noCF_seed42", "2026-12-10T12:00:00+09:00", "2026-12-10T09:00:00+09:00",
                            "2026-12-10T12:30:00+09:00")]
    twice = [good[0], good[0]]
    no_sel = [{**good[0], "selection": {}}]
    # 契約の修正 4: W2 の入れ替えの腕は w の記録の後（W1 の入れ替えは w の腕なので問わない）
    w2_after = [good[0], rec("dia_P1_shuffle_seed123_ep8_w2_dlrd30", "2026-12-10T12:00:00+09:00", "2026-12-10T09:00:00+09:00",
                             "2026-12-10T12:30:00+09:00")]
    out = {"good": check(good, anc), "selection_after_test": check(sel_after, anc), "w_after_pred": check(w_after, anc),
           "scored_twice": check(twice, anc), "no_selection": check(no_sel, anc),
           "not_ancestor": check(good, lambda c, h: False), "w2_w_after_shuffle": check(w2_after, anc)}
    out["pass"] = (out["good"]["i_ok"] and out["good"]["j_ok"] and not out["w2_w_after_shuffle"]["j_ok"]
                   and not out["selection_after_test"]["i_ok"]
                   and not out["w_after_pred"]["j_ok"] and not out["scored_twice"]["i_ok"] and not out["no_selection"]["i_ok"]
                   and not out["not_ancestor"]["i_ok"] and not out["not_ancestor"]["j_ok"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--controls", action="store_true")
    ap.add_argument("--dest", default=str(C.DEST))
    ap.add_argument("--store", default=str(C.STORE))
    a = ap.parse_args()
    if a.controls:
        out = controls()
        C.write_json(Path(a.dest) / "b_order_controls.json", out)
        print({k: (v if isinstance(v, bool) else (v["i_ok"], v["j_ok"])) for k, v in out.items()})
        return
    dest = Path(a.dest)
    scores = [C.read_json(p) for p in sorted((dest / "scores/test").glob("*.json"))]
    primary = {"plain"} | {C.primary_name(typ, x, s, dest) for typ in C.TYPES for x in C.ARMS for s in C.SEEDS} \
        | ({C.w2_primary_name(x, s, dest) for x in C.W2_ARMS for s in C.SEEDS} - {None})
    main_scores = [s for s in scores if s["name"] in primary]
    out = check(main_scores)
    out["not_primary"] = [{"name": s["name"], "started_at": s["started_at"], "scored_at": s["scored_at"],
                           "order_override": s.get("order_override"), "selection_commit": (s.get("selection") or {}).get("commit"),
                           "note": "主ではない採点（契約の修正 2026-12-09 の前に採点した 4 epoch の値）"}
                          for s in scores if s["name"] not in primary]
    preds = sorted(p.name for p in (Path(a.store) / "test_preds").glob("*.json.gz"))
    out["test_preds_files"] = len(preds)
    out["test_preds_match_scores"] = sorted(f"{s['name']}.json.gz" for s in scores) == preds
    C.write_json(Path(a.dest) / "order_check.json", out)
    print({k: out[k] for k in ("n_scores", "each_once", "i_ok", "j_ok", "test_preds_match_scores", "first_test_scored_at")},
          "not_primary", len(out["not_primary"]))


if __name__ == "__main__":
    main()
