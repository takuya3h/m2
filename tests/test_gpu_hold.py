"""scripts/gpu_hold.py の GPU の判定・待ち・常駐の道具と、preflight の P11（完了判定 d・e・f）。

**本物の GPU を使わない。** nvidia-smi は差し替え（`M2_NVIDIA_SMI`）、常駐の本体は torch を使わずに眠る
（`M2_GPU_HOLD_FAKE`）。記録は一時ディレクトリ（`M2_GPU_HOLD_STATE_DIR`）。止める対象に入りうるのは、
この試験が起こしたプロセスだけである（終わりに、起こしたものだけを PID で片付ける）。

差し替えの nvidia-smi は、状態ファイルの `phases` を判定の回数に応じて進め、`alive_only` なら生きている PID だけを
計算のプロセスとして出し、終わった PID の使用量を `memory.used` から引く（止めた後に解放されたことを表す）。
問い合わせた欄だけを出す（使用率を問えば使用率も出す）。

出所: T-2026-12-08-task-start-defaults-gpu-hold（Task C・D）
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL = REPO_ROOT / "scripts" / "gpu_hold.py"
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "tools"))
import gpu_hold  # noqa: E402
from preflight_task import check_gpu_free  # noqa: E402

U0 = "GPU-00000000-0000-0000-0000-000000000000"
U1 = "GPU-11111111-1111-1111-1111-111111111111"

FAKE_SMI = r'''
import json, os, sys
state = json.load(open(os.environ["FAKE_SMI_STATE"]))
counter = os.environ["FAKE_SMI_STATE"] + ".count"
if state.get("fail"):
    print("fake failure", file=sys.stderr); sys.exit(9)
args = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
if "--query-gpu" in args:
    n = int(open(counter).read()) + 1 if os.path.exists(counter) else 1
    open(counter, "w").write(str(n))
else:
    n = int(open(counter).read()) if os.path.exists(counter) else 1
phase = state["phases"][min(n, len(state["phases"])) - 1]
freed = {}
if state.get("alive_only"):
    for a in phase["apps"]:
        if not os.path.exists(f"/proc/{a['pid']}"):
            freed[a["uuid"]] = freed.get(a["uuid"], 0) + a["used"]
if "--query-gpu" in args:
    for g in phase["gpus"]:
        g = {**g, "memory.used": g["memory.used"] - freed.get(g["uuid"], 0)}
        print(", ".join(str(g[k]) for k in args["--query-gpu"].split(",")))
else:
    for a in phase["apps"]:
        if state.get("alive_only") and not os.path.exists(f"/proc/{a['pid']}"):
            continue
        print(f"{a['uuid']}, {a['pid']}, {a['used']}")
'''


def _gpu(index: int, uuid: str, used: int, util: int = 0) -> dict:
    return {"index": index, "uuid": uuid, "memory.used": used, "memory.total": 49140, "utilization.gpu": util}


def _app(uuid: str, pid: int, used: int) -> dict:
    return {"uuid": uuid, "pid": pid, "used": used}


class Field:
    """差し替えの nvidia-smi・記録・ホスト名をまとめた隔離した場。起こしたプロセスを覚え、終わりに片付ける。"""

    def __init__(self, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp = tmp
        self.state = tmp / "smi.json"
        smi = tmp / "nvidia-smi"
        smi.write_text(f"#!{sys.executable}\n{FAKE_SMI}", encoding="utf-8")
        smi.chmod(0o755)
        self.env = {**os.environ, "M2_NVIDIA_SMI": str(smi), "FAKE_SMI_STATE": str(self.state),
                    "M2_GPU_HOLD_STATE_DIR": str(tmp / "state"), "M2_GPU_HOLD_FAKE": "1", "SERVERNAME": "andrew"}
        for key in ("M2_NVIDIA_SMI", "FAKE_SMI_STATE", "M2_GPU_HOLD_STATE_DIR", "M2_GPU_HOLD_FAKE", "SERVERNAME"):
            monkeypatch.setenv(key, self.env[key])
        self.spawned: dict[int, subprocess.Popen] = {}
        self.holds: set[int] = set()   # この試験の道具が起動した常駐（記録を書き換えても見失わない）
        self.set([{"gpus": [_gpu(0, U0, 16), _gpu(1, U1, 16)], "apps": []}])

    def set(self, phases: list[dict], alive_only: bool = True, fail: bool = False) -> None:
        self.state.write_text(json.dumps({"phases": phases, "alive_only": alive_only, "fail": fail}), encoding="utf-8")
        counter = Path(str(self.state) + ".count")
        if counter.exists():
            counter.unlink()

    def sleeper(self) -> int:
        """記録の無い「他人の」プロセスの代わり。"""
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
        self.spawned[proc.pid] = proc
        return proc.pid

    def kill(self, pid: int) -> None:
        """この試験が起こしたプロセスを止めて回収する（回収しないと /proc に残る）。"""
        proc = self.spawned[pid]
        proc.kill()
        proc.wait()

    def tool(self, *args: str, timeout: float = 60, **env: str) -> subprocess.CompletedProcess:
        proc = subprocess.run([sys.executable, str(TOOL), *args], env={**self.env, **env},
                              capture_output=True, text=True, timeout=timeout)
        if args and args[0] == "start":
            self.holds |= {int(r["pid"]) for r in self.records()}
        return proc

    def records(self, host: str = "andrew") -> list[dict]:
        path = self.tmp / "state" / f"{host}.json"
        return json.loads(path.read_text(encoding="utf-8"))["holds"] if path.exists() else []

    def write_records(self, records: list[dict], host: str = "andrew") -> None:
        (self.tmp / "state" / f"{host}.json").write_text(json.dumps({"host": host, "holds": records}), encoding="utf-8")

    def cleanup(self) -> None:
        for proc in self.spawned.values():
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        for pid in self.holds:
            ident = gpu_hold.identity(pid)
            if ident and ident["argv"][1:3] == [str(TOOL), "_hold"]:
                os.kill(pid, 9)


@pytest.fixture
def field(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    f = Field(tmp_path, monkeypatch)
    yield f
    f.cleanup()


def _alive(pid: int) -> bool:
    return gpu_hold.identity(pid) is not None


def _states(field: Field, own: set[int] | None = None) -> dict[int, str]:
    return {s.gpu.index: s.state for s in gpu_hold.snapshot("andrew", own or set(), gpu_hold.load_config())}


# --- 判定（完了判定 d） -----------------------------------------------------------------------

def test_other_compute_process_is_busy_and_idle_is_free(field: Field) -> None:
    pid = field.sleeper()
    field.set([{"gpus": [_gpu(0, U0, 516), _gpu(1, U1, 16)], "apps": [_app(U0, pid, 500)]}])
    assert _states(field) == {0: "busy", 1: "free"}


def test_outside_container_use_is_busy(field: Field) -> None:
    """計算のプロセスが見えないのにメモリが使われている（dlsta の 99〜813 MiB）。境界は outside_use_mib。"""
    limit = gpu_hold.load_config()["outside_use_mib"]   # 説明できない使用（空きの値を含む）の上限
    field.set([{"gpus": [_gpu(0, U0, 813), _gpu(1, U1, limit)], "apps": []}])
    assert _states(field) == {0: "busy", 1: "free"}
    field.set([{"gpus": [_gpu(0, U0, 99), _gpu(1, U1, limit + 1)], "apps": []}])
    assert _states(field) == {0: "busy", 1: "busy"}


def test_own_process_only_is_free_and_counts_without_own_pid(field: Field) -> None:
    pid = field.sleeper()
    field.set([{"gpus": [_gpu(0, U0, 516), _gpu(1, U1, 16)], "apps": [_app(U0, pid, 500)]}])
    assert _states(field, own={pid})[0] == "free"
    assert _states(field)[0] == "busy"   # 対照: 明示しなければ本契約のものでも埋まり


def test_utilization_alone_does_not_change_judgment(field: Field) -> None:
    pid = field.sleeper()
    results = []
    for util in (0, 100):
        field.set([{"gpus": [_gpu(0, U0, 516, util), _gpu(1, U1, 16, util)], "apps": [_app(U0, pid, 500)]}])
        results.append(_states(field))
    assert results[0] == results[1] == {0: "busy", 1: "free"}


def test_contract_need() -> None:
    assert gpu_hold.contract_need({"plan": {"resources": {"gpu": 1}}}) == (True, 1)
    assert gpu_hold.contract_need({"plan": {"env": {"preflight": ["gpu_free"]}}}) == (True, None)
    assert gpu_hold.contract_need({"plan": {"phases": [{"id": "A", "gpu": True}]}}) == (True, None)
    assert gpu_hold.contract_need({"plan": {"phases": [{"id": "A", "gpu": False}], "resources": {"gpu": 0}}}) == (False, None)


def test_p11_uses_declared_count(field: Field) -> None:
    pid = field.sleeper()
    field.set([{"gpus": [_gpu(0, U0, 516), _gpu(1, U1, 16)], "apps": [_app(U0, pid, 500)]}])
    one = {"plan": {"resources": {"gpu": 1}, "env": {"preflight": ["gpu_free"]}}}
    two = {"plan": {"resources": {"gpu": 2}, "env": {"preflight": ["gpu_free"]}}}
    undeclared = {"plan": {"env": {"preflight": ["gpu_free"]}}}
    assert check_gpu_free(one).status == "PASS"
    for spec in (two, undeclared):
        check = check_gpu_free(spec)
        assert check.status == "FAIL" and check.detail.startswith("GPU の埋まり") and f"pid {pid}" in check.detail


def test_p11_held_gpu_is_not_passed_until_stopped(field: Field) -> None:
    """常駐は埋まりに数えないが、残っていれば契約が使えないので P11 は通さない。"""
    assert field.tool("start", "--gpu-ids", "0").returncode == 0
    hold = field.records()[0]["pid"]
    field.set([{"gpus": [_gpu(0, U0, 40016), _gpu(1, U1, 16)], "apps": [_app(U0, hold, 40000)]}])
    assert _states(field) == {0: "held", 1: "free"}
    assert check_gpu_free({"plan": {"resources": {"gpu": 1}}}).status == "PASS"   # GPU1 が空いている
    check = check_gpu_free({"plan": {"resources": {"gpu": 2}}})
    assert check.status == "FAIL" and "常駐あり GPU0" in check.detail


def test_p11_smi_failures_keep_old_messages(field: Field, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = {"plan": {"env": {"preflight": ["gpu_free"]}}}
    monkeypatch.setenv("M2_NVIDIA_SMI", str(field.tmp / "no-such-nvidia-smi"))
    assert check_gpu_free(spec).detail == "nvidia-smi が無く GPU の空きを観測できない"
    monkeypatch.setenv("M2_NVIDIA_SMI", field.env["M2_NVIDIA_SMI"])
    field.set([{"gpus": [], "apps": []}], fail=True)
    check = check_gpu_free(spec)
    assert check.status == "FAIL" and check.detail == "nvidia-smi が失敗: fake failure"


# --- 待ち（完了判定 e） ------------------------------------------------------------------------

def test_acquire_waits_without_asking_then_proceeds(field: Field) -> None:
    pid = field.sleeper()
    busy = {"gpus": [_gpu(0, U0, 516)], "apps": [_app(U0, pid, 500)]}
    field.set([busy, busy, busy, {"gpus": [_gpu(0, U0, 16)], "apps": []}], alive_only=False)
    audit = field.tmp / "audit.md"
    proc = field.tool("acquire", "--need", "1", "--interval", "0.05", "--audit", str(audit))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    waits = [ln for ln in proc.stdout.splitlines() if ln.startswith("[gpu-acquire] 待ち ")]
    assert len(waits) == 3
    assert "結果: 使う GPU 0（必要 1 枚）" in proc.stdout and "判定 4 回" in proc.stdout
    assert f"埋めていたもの: GPU0 pid {pid} " in proc.stdout
    assert "FAIL" not in proc.stdout and "？" not in proc.stdout
    text = audit.read_text(encoding="utf-8")
    assert "### gpu-acquire" in text and f"GPU0 pid {pid}" in text


def test_acquire_keeps_waiting_when_never_free(field: Field) -> None:
    """空かない入力では試験の時間内に待ち続ける。FAIL にも問いにもならず、終わらない。"""
    pid = field.sleeper()
    field.set([{"gpus": [_gpu(0, U0, 516)], "apps": [_app(U0, pid, 500)]}])
    with pytest.raises(subprocess.TimeoutExpired) as exc:
        field.tool("acquire", "--need", "1", "--interval", "0.1", timeout=3)
    out = exc.value.stdout or b""
    out = out.decode() if isinstance(out, bytes) else out
    assert out.count("[gpu-acquire] 待ち ") >= 5
    assert "結果:" not in out and "FAIL" not in out and "？" not in out


def test_acquire_stops_holds_only_after_others_leave(field: Field) -> None:
    """待つ間は常駐を止めない。他人が去った後に、選んだ GPU の常駐だけを止める。"""
    assert field.tool("start", "--gpu-ids", "0").returncode == 0
    hold = int(field.records()[0]["pid"])
    other = field.sleeper()
    field.set([{"gpus": [_gpu(0, U0, 40516)], "apps": [_app(U0, hold, 40000), _app(U0, other, 500)]}])
    acq = subprocess.Popen([sys.executable, str(TOOL), "acquire", "--need", "1", "--gpu-ids", "0", "--interval", "0.1"],
                           env=field.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        time.sleep(1.5)
        assert acq.poll() is None                    # 待っている
        assert gpu_hold.verify(field.records()[0])[0]  # 常駐は止められていない
        field.kill(other)                            # 他人が去る（本試験が起こしたもの）
        out, _ = acq.communicate(timeout=60)
    finally:
        if acq.poll() is None:
            acq.kill()
    assert acq.returncode == 0, out
    assert f"常駐を止めた: GPU0 pid {hold}" in out and "解放を確かめた" in out
    assert not _alive(hold) and field.records() == []


def test_acquire_too_many_needed_stops_instead_of_waiting(field: Field) -> None:
    proc = field.tool("acquire", "--need", "3", "--interval", "0.05")
    assert proc.returncode == 3 and "待っても揃わない" in proc.stdout


# --- 常駐の道具（完了判定 f） --------------------------------------------------------------------

def test_start_records_identity_detached_and_status(field: Field) -> None:
    proc = field.tool("start")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    records = field.records()
    assert [r["gpu_index"] for r in records] == [0, 1]
    for r in records:
        assert {"pid", "exe", "argv", "starttime", "boot_id", "gpu_uuid", "started_at"} <= set(r)
        assert r["argv"][1:3] == [str(TOOL), "_hold"]
        assert os.getsid(r["pid"]) == r["pid"]     # 新しいセッション（切り離し）
        assert gpu_hold.verify(r) == (True, "")
    status = field.tool("status").stdout
    assert status.count("記録と実体が一致") == 2


def test_start_does_not_stack(field: Field) -> None:
    assert field.tool("start").returncode == 0
    before = [r["pid"] for r in field.records()]
    hold0 = before[0]
    field.set([{"gpus": [_gpu(0, U0, 40016), _gpu(1, U1, 40016)],
                "apps": [_app(U0, hold0, 40000), _app(U1, before[1], 40000)]}])
    proc = field.tool("start")
    assert proc.stdout.count("重ねて起動しない") == 2
    assert [r["pid"] for r in field.records()] == before


def test_start_does_not_contend_with_others(field: Field) -> None:
    pid = field.sleeper()
    field.set([{"gpus": [_gpu(0, U0, 516), _gpu(1, U1, 900)], "apps": [_app(U0, pid, 500)]}])
    proc = field.tool("start")
    assert proc.stdout.count("起動しない（争わない）") == 2   # 他人のプロセス、容器の外の使用
    assert field.records() == []


def test_non_target_host_does_nothing(field: Field) -> None:
    proc = field.tool("start", SERVERNAME="lecun")
    assert proc.returncode == 0 and "対象でないホスト（lecun、SERVERNAME から）。何もしない" in proc.stdout
    assert not (field.tmp / "state").exists()


def test_stop_stops_recorded_and_confirms_release(field: Field) -> None:
    assert field.tool("start").returncode == 0
    pids = [int(r["pid"]) for r in field.records()]
    field.set([{"gpus": [_gpu(0, U0, 40016), _gpu(1, U1, 40016)],
                "apps": [_app(U0, pids[0], 40000), _app(U1, pids[1], 40000)]}])
    proc = field.tool("stop")
    assert proc.stdout.count("解放を確かめた") == 2, proc.stdout
    assert not any(_alive(p) for p in pids) and field.records() == []


def test_stop_refuses_forged_start_time(field: Field) -> None:
    assert field.tool("start", "--gpu-ids", "0").returncode == 0
    original = field.records()
    forged = [{**original[0], "starttime": original[0]["starttime"] + 1}]
    field.write_records(forged)
    proc = field.tool("stop")
    assert "記録と実体が一致しないので止めない" in proc.stdout and "起動時刻が記録と違う" in proc.stdout
    assert _alive(original[0]["pid"]) and field.records() == forged
    field.write_records(original)                    # 対照: 元の記録なら止まる
    assert "止めた pid" in field.tool("stop").stdout
    assert not _alive(original[0]["pid"])


def test_stop_refuses_pid_pointing_to_another_process(field: Field) -> None:
    assert field.tool("start", "--gpu-ids", "0").returncode == 0
    record = field.records()[0]
    other = field.sleeper()
    field.write_records([{**record, "pid": other}])   # PID の使い回しを模す
    proc = field.tool("stop")
    assert "一致しないので止めない" in proc.stdout
    assert _alive(other) and _alive(record["pid"])


def test_stop_never_touches_unrecorded_process(field: Field) -> None:
    other = field.sleeper()
    assert field.tool("start", "--gpu-ids", "1").returncode == 0
    hold = int(field.records()[0]["pid"])
    field.set([{"gpus": [_gpu(0, U0, 516), _gpu(1, U1, 40016)], "apps": [_app(U0, other, 500), _app(U1, hold, 40000)]}])
    proc = field.tool("stop")
    assert "止めた pid" in proc.stdout
    assert _alive(other) and not _alive(hold)
