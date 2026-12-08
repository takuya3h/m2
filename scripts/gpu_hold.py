#!/usr/bin/env python3
"""gpu_hold.py — 排他確保の常駐（GPU のメモリだけを確保して眠るプロセス）と、契約の開始の GPU の待ち。

    make gpu-hold-start   [GPUS=0,1]    # 常駐を起動する（対象のホストだけ。記録した常駐が生きていれば重ねない）
    make gpu-hold-stop    [GPUS=0,1]    # 記録と実体が一致する常駐だけを止め、メモリの解放を確かめる
    make gpu-hold-status                # GPU ごとの判定と、記録した常駐の照合の結果
    make gpu-acquire TASK=<task_id> [GPUS=0,1]   # 契約が使う枚数が空くまで聞かずに待ち、その分の常駐を止める

出所: 利用者の決定 2026-12-08（T-2026-12-08-task-start-defaults-gpu-hold §2.1・§2.2、Task C・D）。

**GPU の判定（埋まり）。** GPU ごとに、次のどちらかなら埋まり。**使用率は取得もしない**（評価中は下がり、誤る。lessons G1・G2）。

- 計算のプロセスのうち、記録と実体が一致する常駐と、明示した本契約のプロセス（`--own-pid`）を除いたものが一件でもある
- `memory.used` − 見えている計算のプロセスの使用量の和 が `outside_use_mib` を超える（容器の外の使用。プロセスが見えない）

埋まりでなく、記録した常駐が居る GPU は「常駐あり」、どちらも無い GPU は「空き」。

**待ち（acquire）。** 契約が使う枚数（`plan.resources.gpu`。宣言が無ければ対象のすべての GPU）の
「埋まりでない GPU」が揃うまで、`poll_sec` ごとに判定し直して一行の状態表示を出す。**上限は置かない。
問わない。ほかのプロセスを止めない。GPU を初期化しない。** 揃ったら、選んだ GPU の常駐だけを止め、
待った時間と埋めていたプロセスを出力し、`--audit` のファイルへ追記する。待つ間は常駐を止めない（確保を保つ）。

**常駐。** GPU ごとに 1 プロセス。`reserve_mib` を残して確保し、眠るだけ（計算しない）。セッションが終わっても
残るように新しいセッションで起動する。記録は repo と同期の外（`~/.cache/m2-gpu-hold/<論理名>.json`。
`M2_GPU_HOLD_STATE_DIR` で差し替え）。**止めるのは記録と実体（実体の経路・引数・起動時刻・boot_id）が
一致するものだけ。** 名前や引数の部分一致では探さない。PID は使い回されるため、止める直前にも照合する。

試験のために `M2_NVIDIA_SMI`（nvidia-smi の差し替え）、`M2_GPU_HOLD_STATE_DIR`、`M2_GPU_HOLD_FAKE`
（常駐が torch を使わずに眠る）を読む。設定しなければ実物を使う。
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "configs" / "gpu_hold.yaml"
JST = timezone(timedelta(hours=9))
MIB = 1024 * 1024
NVIDIA_SMI_TIMEOUT_SEC = 30
READY_TIMEOUT_SEC = 120
STOP_TIMEOUT_SEC = 30
RELEASE_TIMEOUT_SEC = 30
HOLD = "[gpu-hold]"
ACQ = "[gpu-acquire]"


class SmiError(RuntimeError):
    """nvidia-smi で観測できない。文言は preflight の P11 の FAIL と同じ。"""


# --- 設定・ホスト・記録 -----------------------------------------------------------------------

def load_config() -> dict:
    import yaml

    cfg = {"hosts": [], "reserve_mib": 1024, "outside_use_mib": 64, "poll_sec": 60}
    cfg.update(yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {})
    return cfg


def resolve_host() -> tuple[str, str]:
    """論理名と出所。`scripts/sync/m2-sync.sh` と同じ順（SERVERNAME → $M2DIR/.servername → hostname）。"""
    name = os.environ.get("SERVERNAME", "").strip()
    if name:
        return name, "SERVERNAME"
    marker = REPO_ROOT / ".servername"
    if marker.is_file():
        lines = marker.read_text(encoding="utf-8").splitlines()
        if lines and lines[0].strip():
            return lines[0].strip(), ".servername"
    return socket.gethostname(), "hostname"


def state_dir() -> Path:
    override = os.environ.get("M2_GPU_HOLD_STATE_DIR")
    return Path(override) if override else Path.home() / ".cache" / "m2-gpu-hold"


def records_path(host: str) -> Path:
    return state_dir() / f"{host}.json"


def load_records(host: str) -> list[dict]:
    path = records_path(host)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8") or "{}")
    return list(data.get("holds") or [])


def save_records(host: str, records: list[dict]) -> None:
    path = records_path(host)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"host": host, "holds": records}, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)


def now_jst() -> str:
    return datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S JST")


# --- プロセスの実体 -----------------------------------------------------------------------------

def boot_id() -> str:
    return Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()


def identity(pid: int) -> dict | None:
    """実体の経路・引数・起動時刻（/proc/PID/stat の starttime）・boot_id。読めなければ None。"""
    try:
        exe = os.readlink(f"/proc/{pid}/exe")
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    argv = [a.decode("utf-8", "surrogateescape") for a in raw.split(b"\0")[:-1]]
    starttime = int(stat.rsplit(")", 1)[1].split()[19])  # 22 番目の欄（comm の後ろから数えて 20 番目）
    return {"exe": exe, "argv": argv, "starttime": starttime, "boot_id": boot_id()}


def verify(record: dict) -> tuple[bool, str]:
    """記録と実体が一致するか。一致しない理由を返す。"""
    if not os.path.exists(f"/proc/{record['pid']}"):
        return False, "プロセスが無い"
    ident = identity(int(record["pid"]))
    if ident is None:
        return False, "実体を読めない（別の利用者のプロセスの可能性）"
    for key, why in (("boot_id", "記録の後に再起動があった"), ("starttime", "起動時刻が記録と違う（PID の使い回し）"),
                     ("exe", "実体の経路が記録と違う"), ("argv", "引数が記録と違う")):
        if ident[key] != record.get(key):
            return False, why
    return True, ""


def exe_of(pid: int) -> str:
    try:
        return os.readlink(f"/proc/{pid}/exe")
    except OSError:
        return "（実体を読めない）"


# --- nvidia-smi と判定 ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Gpu:
    index: int
    uuid: str
    used: int
    total: int


@dataclass(frozen=True)
class App:
    gpu_uuid: str
    pid: int
    used: int | None


def _smi(*args: str) -> str:
    cmd = [os.environ.get("M2_NVIDIA_SMI", "nvidia-smi"), *args]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=NVIDIA_SMI_TIMEOUT_SEC)
    except FileNotFoundError as exc:
        raise SmiError("nvidia-smi が無く GPU の空きを観測できない") from exc
    except subprocess.TimeoutExpired as exc:
        raise SmiError(f"nvidia-smi が {NVIDIA_SMI_TIMEOUT_SEC}s でタイムアウト") from exc
    if proc.returncode != 0:
        reason = (proc.stderr or "").strip().splitlines()
        raise SmiError(f"nvidia-smi が失敗: {reason[-1] if reason else proc.returncode}")
    return proc.stdout


def _rows(text: str) -> list[list[str]]:
    return [[c.strip() for c in line.split(",")] for line in text.splitlines() if line.strip()]


def _int_or_none(text: str) -> int | None:
    try:
        return int(text)
    except ValueError:
        return None


def query() -> tuple[list[Gpu], list[App]]:
    """GPU と計算のプロセス。**使用率は問い合わせない。**"""
    gpus = [Gpu(int(r[0]), r[1], int(r[2]), int(r[3]))
            for r in _rows(_smi("--query-gpu=index,uuid,memory.used,memory.total", "--format=csv,noheader,nounits"))]
    apps = [App(r[0], int(r[1]), _int_or_none(r[2]))
            for r in _rows(_smi("--query-compute-apps=gpu_uuid,pid,used_memory", "--format=csv,noheader,nounits"))]
    return gpus, apps


@dataclass
class GpuState:
    gpu: Gpu
    others: list[tuple[int, str, int | None]] = field(default_factory=list)  # (PID, 実体, MiB)
    holds: list[int] = field(default_factory=list)
    own: list[int] = field(default_factory=list)
    unexplained: int | None = None   # memory.used − 見えているプロセスの和。N/A を含めば測れない（None）
    outside: bool = False

    @property
    def state(self) -> str:
        if self.others or self.outside:
            return "busy"
        return "held" if self.holds else "free"

    def describe(self) -> str:
        parts = [f"pid {pid} {exe} {mib if mib is not None else 'N/A'} MiB" for pid, exe, mib in self.others]
        if self.outside:
            parts.append(f"容器の外の使用 {self.unexplained} MiB")
        return f"GPU{self.gpu.index}: " + ("; ".join(parts) if parts else "なし")


def assess(gpus: list[Gpu], apps: list[App], hold_pairs: set[tuple[int, str]], own_pids: set[int],
           outside_use_mib: int) -> list[GpuState]:
    """GPU ごとの判定。`hold_pairs` は記録と実体が一致した常駐の (PID, GPU の UUID)。純関数（実体の経路の読み取りを除く）。"""
    states = []
    for gpu in gpus:
        mine = [a for a in apps if a.gpu_uuid == gpu.uuid]
        st = GpuState(gpu)
        for app in mine:
            if (app.pid, gpu.uuid) in hold_pairs:
                st.holds.append(app.pid)
            elif app.pid in own_pids:
                st.own.append(app.pid)
            else:
                st.others.append((app.pid, exe_of(app.pid), app.used))
        if all(a.used is not None for a in mine):
            st.unexplained = gpu.used - sum(a.used or 0 for a in mine)
            st.outside = st.unexplained > outside_use_mib
        states.append(st)
    return states


def verified_holds(host: str) -> list[dict]:
    return [r for r in load_records(host) if verify(r)[0]]


def snapshot(host: str, own_pids: set[int], cfg: dict) -> list[GpuState]:
    gpus, apps = query()
    pairs = {(int(r["pid"]), r["gpu_uuid"]) for r in verified_holds(host)}
    return assess(gpus, apps, pairs, own_pids, int(cfg["outside_use_mib"]))


def contract_need(spec: dict) -> tuple[bool, int | None]:
    """(GPU を使う契約か, 宣言した枚数)。宣言が無ければ枚数は None（対象のすべての GPU）。"""
    plan = spec.get("plan") or {}
    res = (plan.get("resources") or {}).get("gpu")
    declared = res if isinstance(res, int) and not isinstance(res, bool) and res >= 1 else None
    preflight = (plan.get("env") or {}).get("preflight") or []
    phases = [p for p in (plan.get("phases") or []) if isinstance(p, dict)]
    uses = declared is not None or "gpu_free" in preflight or any(p.get("gpu") is True for p in phases)
    return uses, declared


# --- 常駐の起動・停止 ------------------------------------------------------------------------------

def launch(gpu: Gpu, host: str, reserve_mib: int) -> tuple[dict | None, str]:
    """GPU に常駐を一つ起動し、確保を確かめてから記録を返す。"""
    log = state_dir() / f"{host}-gpu{gpu.index}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    argv = [sys.executable, str(Path(__file__).resolve()), "_hold", "--reserve-mib", str(reserve_mib)]
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": gpu.uuid}
    with open(log, "w", encoding="utf-8") as out:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                start_new_session=True, close_fds=True, cwd="/", env=env)
    deadline = time.monotonic() + READY_TIMEOUT_SEC
    while True:
        text = log.read_text(encoding="utf-8", errors="replace")
        ready = [ln for ln in text.splitlines() if ln.startswith("ready ")]
        if ready:
            break
        if proc.poll() is not None:
            tail = text.strip().splitlines()[-1:] or [f"exit {proc.returncode}"]
            return None, f"常駐が確保の前に終わった: {tail[0]}"
        if time.monotonic() > deadline:
            proc.terminate()  # この呼び出しが今起こしたものだけ
            return None, f"{READY_TIMEOUT_SEC}s で確保を確かめられない（起こした常駐は止めた）"
        time.sleep(0.2)
    ident = identity(proc.pid)
    if ident is None:
        return None, "起動した常駐の実体を読めない"
    record = {"host": host, "gpu_index": gpu.index, "gpu_uuid": gpu.uuid, "pid": proc.pid, **ident,
              "held_mib": int(ready[0].split()[1]), "reserve_mib": reserve_mib, "started_at": now_jst(),
              "log": str(log)}
    return record, ""


def stop_one(record: dict) -> tuple[bool, str]:
    """記録と実体が一致するときだけ止め、メモリの解放を確かめる。"""
    ok, why = verify(record)
    if not ok:
        return False, why
    pid = int(record["pid"])
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + STOP_TIMEOUT_SEC
    while identity(pid) is not None and time.monotonic() < deadline:
        time.sleep(0.2)
    if identity(pid) is not None:
        ok, why = verify(record)   # 強く止める直前にもう一度照合する
        if not ok:
            return False, f"SIGTERM の後に照合が崩れた（{why}）"
        os.kill(pid, signal.SIGKILL)
        time.sleep(1)
    deadline = time.monotonic() + RELEASE_TIMEOUT_SEC
    while True:
        gpus, apps = query()
        if not any(a.pid == pid and a.gpu_uuid == record["gpu_uuid"] for a in apps):
            used = next((g.used for g in gpus if g.uuid == record["gpu_uuid"]), None)
            return True, f"解放を確かめた（GPU{record['gpu_index']} の memory.used {used} MiB）"
        if time.monotonic() > deadline:
            return True, f"プロセスは終わったが {RELEASE_TIMEOUT_SEC}s で解放を確かめられない"
        time.sleep(0.5)


def _gpu_filter(arg: str | None) -> set[int] | None:
    return None if not arg else {int(x) for x in arg.split(",") if x.strip()}


def cmd_start(args: argparse.Namespace) -> int:
    cfg = load_config()
    host, src = resolve_host()
    if host not in cfg["hosts"]:
        print(f"{HOLD} 対象でないホスト（{host}、{src} から）。何もしない（対象: {', '.join(cfg['hosts'])}）")
        return 0
    wanted = _gpu_filter(args.gpu_ids)
    records = [r for r in load_records(host) if os.path.exists(f"/proc/{r['pid']}")]  # 無いプロセスの記録は除く
    held = {r["gpu_uuid"]: r for r in records if verify(r)[0]}
    states = snapshot(host, set(), cfg)
    rc = 0
    for st in states:
        if wanted is not None and st.gpu.index not in wanted:
            continue
        if st.gpu.uuid in held:
            print(f"{HOLD} GPU{st.gpu.index}: 記録した常駐が生きている（pid {held[st.gpu.uuid]['pid']}）。重ねて起動しない")
            continue
        if st.state == "busy":
            print(f"{HOLD} GPU{st.gpu.index}: 埋まっている（{st.describe()}）。起動しない（争わない）")
            continue
        record, why = launch(st.gpu, host, int(cfg["reserve_mib"]))
        if record is None:
            print(f"{HOLD} GPU{st.gpu.index}: 起動できなかった: {why}")
            rc = 1
            continue
        records.append(record)
        save_records(host, records)
        print(f"{HOLD} GPU{st.gpu.index}: 起動した pid {record['pid']}（{record['held_mib']} MiB を確保、"
              f"予備 {record['reserve_mib']} MiB、記録 {records_path(host)}）")
    save_records(host, records)
    return rc


def cmd_stop(args: argparse.Namespace) -> int:
    host, _ = resolve_host()
    wanted = _gpu_filter(args.gpu_ids)
    records = load_records(host)
    keep = []
    for record in records:
        if wanted is not None and int(record["gpu_index"]) not in wanted:
            keep.append(record)
            continue
        if not os.path.exists(f"/proc/{record['pid']}"):
            print(f"{HOLD} GPU{record['gpu_index']}: 記録の常駐 pid {record['pid']} は既に無い。記録を除く")
            continue
        ok, msg = stop_one(record)
        if ok:
            print(f"{HOLD} GPU{record['gpu_index']}: 止めた pid {record['pid']}（{msg}）")
        else:
            print(f"{HOLD} GPU{record['gpu_index']}: 記録と実体が一致しないので止めない pid {record['pid']}（{msg}）")
            keep.append(record)
    save_records(host, keep)
    if not records:
        print(f"{HOLD} 記録した常駐は無い（{records_path(host)}）")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    cfg = load_config()
    host, src = resolve_host()
    target = "対象" if host in cfg["hosts"] else "対象でない"
    print(f"{HOLD} ホスト {host}（{src} から、{target}）。記録 {records_path(host)}")
    names = {"free": "空き", "held": "常駐あり", "busy": "埋まり"}
    try:
        for st in snapshot(host, set(), cfg):
            print(f"{HOLD}   GPU{st.gpu.index} {names[st.state]}: memory.used {st.gpu.used}/{st.gpu.total} MiB、"
                  f"常駐 {st.holds or 'なし'}、埋まり {st.describe().split(': ', 1)[1]}")
    except SmiError as exc:
        print(f"{HOLD} {exc}")
        return 2
    for record in load_records(host):
        ok, why = verify(record)
        print(f"{HOLD}   記録 GPU{record['gpu_index']} pid {record['pid']}（{record['started_at']}）: "
              + ("記録と実体が一致" if ok else f"一致しない（{why}）"))
    return 0


# --- 待ち ------------------------------------------------------------------------------------------

def _elapsed(sec: float) -> str:
    s = int(sec)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def cmd_acquire(args: argparse.Namespace) -> int:
    cfg = load_config()
    if args.task:
        import yaml

        spec = yaml.safe_load((REPO_ROOT / "tasks" / args.task / "spec.yaml").read_text(encoding="utf-8")) or {}
        uses, declared = contract_need(spec)
    else:
        uses, declared = True, args.need
    if not uses:
        print(f"{ACQ} GPU を使わない契約。待たない・常駐を止めない")
        return 0
    host, _ = resolve_host()
    wanted = _gpu_filter(args.gpu_ids)
    own = set(args.own_pid or [])
    interval = float(args.interval if args.interval is not None else cfg["poll_sec"])
    t0, started = time.monotonic(), now_jst()
    blockers: dict[str, str] = {}
    stopped: list[str] = []
    polls = 0
    while True:
        polls += 1
        try:
            states = snapshot(host, own, cfg)
        except SmiError as exc:
            print(f"{ACQ} {exc}")
            return 2
        cands = [s for s in states if wanted is None or s.gpu.index in wanted]
        need = declared or len(cands)
        if need > len(cands):
            print(f"{ACQ} 必要な枚数 {need} がこのホストの対象の GPU {len(cands)} 枚より多い。待っても揃わない")
            return 3
        avail = sorted((s for s in cands if s.state != "busy"), key=lambda s: (s.state != "free", s.gpu.index))
        if len(avail) >= need:
            chosen = avail[:need]
            if not any(s.holds for s in chosen):
                break
            # 揃ってから、選んだ GPU の常駐だけを止める。止めた後は判定し直す（止められなかった常駐は
            # 照合が崩れているので埋まりに数えられ、待ちへ戻る）
            records = load_records(host)
            any_stopped = False
            for st in chosen:
                for record in [r for r in records if r["gpu_uuid"] == st.gpu.uuid and int(r["pid"]) in st.holds]:
                    ok, msg = stop_one(record)
                    line = f"GPU{st.gpu.index} pid {record['pid']}（{msg}）"
                    print(f"{ACQ} 常駐を止めた: {line}" if ok else f"{ACQ} 常駐を止めない（記録と実体が一致しない）: {line}",
                          flush=True)
                    if ok:
                        stopped.append(line)
                        any_stopped = True
                        records = [r for r in records if r is not record]
            save_records(host, records)
            if any_stopped:
                continue
        else:
            for st in cands:
                for pid, exe, mib in st.others:
                    blockers[f"{st.gpu.index}:{pid}"] = f"GPU{st.gpu.index} pid {pid} {exe} {mib} MiB"
                if st.outside:
                    blockers[f"{st.gpu.index}:outside"] = f"GPU{st.gpu.index} 容器の外の使用 {st.unexplained} MiB"
            print(f"{ACQ} 待ち {_elapsed(time.monotonic() - t0)}（開始 {started}）。必要 {need} 枚・空き {len(avail)} 枚。"
                  f"埋まり: {'; '.join(s.describe() for s in cands if s.state == 'busy')}", flush=True)
        time.sleep(interval)
    waited = time.monotonic() - t0
    lines = [
        f"{ACQ} 結果: 使う GPU {','.join(str(s.gpu.index) for s in chosen)}（必要 {need} 枚）。"
        f"待ち {_elapsed(waited)}（{int(waited)} 秒、{started} 〜 {now_jst()}、判定 {polls} 回）",
        f"{ACQ} 埋めていたもの: {' / '.join(blockers.values()) if blockers else 'なし'}",
        f"{ACQ} 止めた常駐: {' / '.join(stopped) if stopped else 'なし'}",
    ]
    for line in lines:
        print(line, flush=True)
    if args.audit:
        with open(args.audit, "a", encoding="utf-8") as f:
            f.write(f"\n### gpu-acquire（{now_jst()}、道具が追記）\n\n```\n" + "\n".join(lines) + "\n```\n")
    return 0


# --- 常駐の本体 -----------------------------------------------------------------------------------

def cmd_hold(args: argparse.Namespace) -> int:
    """GPU のメモリだけを確保して眠る。計算はしない。"""
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    if os.environ.get("M2_GPU_HOLD_FAKE"):
        print("ready 0", flush=True)
    else:
        import torch

        free, _ = torch.cuda.mem_get_info(0)
        size = free - args.reserve_mib * MIB
        if size <= 0:
            print(f"error 空き {free // MIB} MiB が予備 {args.reserve_mib} MiB より少ない", flush=True)
            return 1
        block = torch.empty(size, dtype=torch.uint8, device="cuda:0")  # noqa: F841  確保を保つ
        torch.cuda.synchronize()
        print(f"ready {size // MIB}", flush=True)
    while True:
        signal.pause()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="排他確保の常駐と、契約の開始の GPU の待ち")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("start", "stop"):
        p = sub.add_parser(name)
        p.add_argument("--gpu-ids", help="対象の GPU の番号（カンマ区切り）。省略はすべて")
    sub.add_parser("status")
    p = sub.add_parser("acquire")
    p.add_argument("--task", help="契約の識別子（plan.resources.gpu から枚数を取る）")
    p.add_argument("--need", type=int, help="--task が無いときの枚数（省略は対象のすべて）")
    p.add_argument("--gpu-ids", help="候補の GPU の番号（カンマ区切り）。省略はすべて")
    p.add_argument("--own-pid", type=int, action="append", help="埋まりに数えない本契約のプロセス")
    p.add_argument("--interval", type=float, help="判定の間隔（秒）。省略は設定の poll_sec")
    p.add_argument("--audit", help="結果を追記するファイル（tasks/<task_id>/audit.md）")
    p = sub.add_parser("_hold")
    p.add_argument("--reserve-mib", type=int, required=True)
    args = parser.parse_args(argv)
    return {"start": cmd_start, "stop": cmd_stop, "status": cmd_status, "acquire": cmd_acquire,
            "_hold": cmd_hold}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
