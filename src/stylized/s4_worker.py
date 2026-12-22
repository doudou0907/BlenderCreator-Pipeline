"""Window S4 resident production worker: Stylized Dynamic 4-Camera & Packaging.

Watches StylizedAnim/*/status.json for:
  1. state == "CAM_REWORK" (highest priority)
  2. state == "ANIM_READY"

Enforces C: free disk >= 50 GB before every scene.
Runs auto_plan_dynamic_cam.py -> verifies camera_issues == 0 -> runs build_dynamic_cams.py
-> verifies Cam01..04.blend >= 100KB, Timeline_2x2_6beats.jpg, Preview_2x2.mp4
-> updates status.json to "CAMS_READY" (cam_attempt += 1).

Usage:
    python StylizedAnim/_tools/s4_worker.py --once
    python StylizedAnim/_tools/s4_worker.py --watch 20
    python StylizedAnim/_tools/s4_worker.py --scene STY_001_CORAL_OCTOPUS
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
from src.config.paths import get_blender_exe, get_stylized_root, get_disk_free_gb

BLENDER_EXE = get_blender_exe()
ROOT_DIR = get_stylized_root()
TOOLS_DIR = Path(__file__).resolve().parent
PLAN_SCRIPT = TOOLS_DIR / "auto_plan_dynamic_cam.py"
BUILD_SCRIPT = TOOLS_DIR / "build_dynamic_cams.py"
LOG_FILE = TOOLS_DIR / "s4_worker.log"
MIN_FREE_GB = 50.0
MIN_BLEND_BYTES = 100 * 1024
ERROR_COOLDOWN_SEC = 900  # 15 min backoff before retrying a scene that errored in S4
WORKER_TAG = "S4-A"

TZ_CST = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(TZ_CST).isoformat(timespec="seconds")


def log(msg: str):
    line = f"[{now_iso()}] [{WORKER_TAG}] {msg}"
    print(line, flush=True)
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def check_disk_guardrail() -> float:
    usage = shutil.disk_usage("C:\\")
    free_gb = usage.free / (1024 ** 3)
    if free_gb < MIN_FREE_GB:
        log(f"[CRITICAL DISK GUARDRAIL] C: free space {free_gb:.2f} GB < {MIN_FREE_GB:.1f} GB! Stopping S4 worker immediately.")
        raise SystemExit(10)
    return free_gb


def read_status(status_path: Path) -> dict:
    return json.loads(status_path.read_text(encoding="utf-8-sig"))


def write_status_atomic(status_path: Path, data: dict):
    data["updated_at"] = now_iso()
    tmp = status_path.with_name(f"{status_path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, status_path)


def _try_acquire_s4_lock(scene_dir: Path) -> bool:
    lock_p = scene_dir / ".s4_claim.lock"
    if lock_p.exists():
        try:
            if time.time() - lock_p.stat().st_mtime > 120:
                lock_p.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        fd = os.open(str(lock_p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(fd, f"{WORKER_TAG}:{os.getpid()}:{now_iso()}\n".encode("utf-8"))
        finally:
            os.close(fd)
        return True
    except FileExistsError:
        return False


def _release_s4_lock(scene_dir: Path):
    (scene_dir / ".s4_claim.lock").unlink(missing_ok=True)


def _in_error_cooldown(st: dict) -> bool:
    err_ts = float(st.get("last_cam_error_epoch", 0) or 0)
    if err_ts <= 0:
        return False
    return (time.time() - err_ts) < ERROR_COOLDOWN_SEC


def claim_next_scene(root_dir: Path):
    """Atomically claim the next CAM_REWORK or ANIM_READY scene (skipping errored scenes in cooldown)."""
    rework_list = []
    ready_list = []
    if not root_dir.is_dir():
        return None
    for entry in sorted(root_dir.iterdir()):
        if not entry.is_dir() or entry.name.startswith("_"):
            continue
        st_file = entry / "status.json"
        if not st_file.is_file():
            continue
        try:
            st = read_status(st_file)
        except Exception as e:
            log(f"[WARN] Could not parse {st_file}: {e}")
            continue
        state = str(st.get("state", "")).strip()
        if state not in ("CAM_REWORK", "ANIM_READY"):
            continue
        if _in_error_cooldown(st):
            continue
        has_err = 1 if st.get("last_cam_error") else 0
        updated = str(st.get("updated_at", ""))
        item = (has_err, updated, entry.name, entry, state)
        if state == "CAM_REWORK":
            rework_list.append(item)
        else:
            ready_list.append(item)

    rework_list.sort(key=lambda x: (x[0], x[1], x[2]))
    ready_list.sort(key=lambda x: (x[0], x[1], x[2]))
    ordered = rework_list + ready_list

    for _, _, sid, scene_dir, expected_state in ordered:
        if not _try_acquire_s4_lock(scene_dir):
            continue
        try:
            st_file = scene_dir / "status.json"
            fresh = read_status(st_file)
            cur = str(fresh.get("state", "")).strip()
            if cur != expected_state:
                continue
            fresh["state"] = "CAM_BUILDING"
            fresh["s4_claimed_by"] = WORKER_TAG
            if "cam_attempt" not in fresh:
                fresh["cam_attempt"] = 0
            write_status_atomic(st_file, fresh)
            return scene_dir, fresh, expected_state
        finally:
            _release_s4_lock(scene_dir)
    return None


def run_blender(blend_path: Path, script_path: Path, extra_args: list[str], log_path: Path) -> int:
    cmd = [
        str(BLENDER_EXE),
        "-b", str(blend_path),
        "--python-exit-code", "1",
        "-P", str(script_path),
        "--",
        *extra_args,
    ]
    log(f"  CMD: {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines = []
    assert proc.stdout is not None
    for line in proc.stdout:
        lines.append(line)
        s = line.rstrip()
        if any(tag in s for tag in ("[PLAN]", "[BUILD]", "[VID]", "[COMPOSE", "Error", "Traceback", "AssertionError")):
            log(f"    | {s}")
    rc = proc.wait()
    log_path.write_text("".join(lines), encoding="utf-8")
    return rc


def process_scene(scene_dir: Path, force_state_from: str = "") -> bool:
    free_gb = check_disk_guardrail()
    scene_id = scene_dir.name
    st_path = scene_dir / "status.json"
    master_blend = scene_dir / "animated_master.blend"

    if not master_blend.is_file():
        log(f"[ERROR] {scene_id}: missing {master_blend}")
        return False

    st = read_status(st_path) if st_path.is_file() else {"scene_id": scene_id, "cam_attempt": 0}
    prev_state = force_state_from or st.get("state", "ANIM_READY")
    is_rework = (prev_state == "CAM_REWORK")

    log(f"=== CLAIMING {scene_id} (prev_state={prev_state}, C: free={free_gb:.1f} GB) ===")
    st["state"] = "CAM_BUILDING"
    if "cam_attempt" not in st:
        st["cam_attempt"] = 0
    write_status_atomic(st_path, st)

    logs_dir = scene_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: Plan & Validate 4 dynamic cameras
    plan_args = [str(scene_dir)]
    qa_report = scene_dir / "qa_report.json"
    if is_rework and qa_report.is_file():
        log(f"  [REWORK] Reading {qa_report}")
        plan_args.extend(["--qa-report", str(qa_report)])

    rc_plan = run_blender(master_blend, PLAN_SCRIPT, plan_args, logs_dir / "s4_plan.log")
    val_path = scene_dir / "cam_validation.json"
    if rc_plan != 0 or not val_path.is_file():
        log(f"[FAIL] {scene_id}: auto_plan_dynamic_cam failed (rc={rc_plan}). See {logs_dir / 's4_plan.log'}")
        st["state"] = prev_state
        st["last_cam_error"] = f"plan_failed_rc_{rc_plan}"
        st["last_cam_error_epoch"] = time.time()
        write_status_atomic(st_path, st)
        return False

    val_data = json.loads(val_path.read_text(encoding="utf-8-sig"))
    cam_issues = int(val_data.get("camera_issues", 999))
    if cam_issues != 0:
        log(f"[FAIL] {scene_id}: cam_validation reports camera_issues={cam_issues} != 0!")
        st["state"] = prev_state
        st["last_cam_error"] = f"camera_issues_{cam_issues}"
        st["last_cam_error_epoch"] = time.time()
        write_status_atomic(st_path, st)
        return False
    log(f"  [OK] cam_validation passed: camera_issues=0 ({val_data.get('checked_frames')} frames checked)")

    # Step 2: Build Cam01..04.blend & render EEVEE 6-beat overview + 2x2 preview mp4
    rc_build = run_blender(master_blend, BUILD_SCRIPT, [str(scene_dir)], logs_dir / "s4_build.log")
    if rc_build != 0:
        log(f"[FAIL] {scene_id}: build_dynamic_cams failed (rc={rc_build}). See {logs_dir / 's4_build.log'}")
        st["state"] = prev_state
        st["last_cam_error"] = f"build_failed_rc_{rc_build}"
        st["last_cam_error_epoch"] = time.time()
        write_status_atomic(st_path, st)
        return False

    # Step 3: Verify all required deliverables before flipping to CAMS_READY
    cams_dir = scene_dir / "cams"
    previews_dir = scene_dir / "previews"
    missing = []
    for i in range(1, 5):
        bp = cams_dir / f"Cam0{i}.blend"
        if not bp.is_file() or bp.stat().st_size < MIN_BLEND_BYTES:
            missing.append(f"Cam0{i}.blend ({bp.stat().st_size if bp.is_file() else 0} bytes)")
    beats_jpg = previews_dir / "Timeline_2x2_6beats.jpg"
    if not beats_jpg.is_file() or beats_jpg.stat().st_size < 10_000:
        missing.append("Timeline_2x2_6beats.jpg")
    preview_mp4 = previews_dir / "Preview_2x2.mp4"
    if not preview_mp4.is_file() or preview_mp4.stat().st_size < 10_000:
        missing.append("Preview_2x2.mp4")

    if missing:
        log(f"[FAIL] {scene_id}: missing/undersized deliverables: {missing}")
        st["state"] = prev_state
        st["last_cam_error"] = f"missing_deliverables:{','.join(missing)}"
        write_status_atomic(st_path, st)
        return False

    # Step 3b: Optional pre-flight check using S5's check_dynamic_delivery.py if present
    s5_check = TOOLS_DIR / "check_dynamic_delivery.py"
    if s5_check.is_file():
        chk = subprocess.run([sys.executable, str(s5_check), "--gate", "final", str(scene_dir)], capture_output=True, text=True)
        if chk.returncode != 0:
            log(f"[WARN] {scene_id}: S5 pre-flight check_dynamic_delivery returned rc={chk.returncode}: {chk.stdout[:300]}")
        else:
            log(f"  [OK] S5 pre-flight check_dynamic_delivery (--gate final) PASSED!")

    # Step 4: Mark CAMS_READY & increment cam_attempt
    st["state"] = "CAMS_READY"
    st["cam_attempt"] = int(st.get("cam_attempt", 0)) + 1
    st.pop("last_cam_error", None)
    st.pop("last_cam_error_epoch", None)
    write_status_atomic(st_path, st)
    log(f"=== COMPLETED {scene_id} -> CAMS_READY (cam_attempt={st['cam_attempt']}) ===")
    return True


def main():
    global WORKER_TAG
    parser = argparse.ArgumentParser(description="Window S4 Dynamic 4-Camera Production Worker")
    parser.add_argument("--root", type=Path, default=ROOT_DIR)
    parser.add_argument("--once", action="store_true", help="Process at most one scene and exit")
    parser.add_argument("--watch", type=int, default=0, help="Poll interval in seconds (e.g. 10)")
    parser.add_argument("--scene", type=str, default="", help="Process a specific scene ID directly")
    parser.add_argument("--worker", type=str, default="S4-A", help="Worker tag for multi-S4 concurrency (e.g. S4-A, S4-B)")
    args = parser.parse_args()
    WORKER_TAG = args.worker

    if not BLENDER_EXE.is_file():
        raise SystemExit(f"Blender executable not found: {BLENDER_EXE}")

    if args.scene:
        ok = process_scene(args.root / args.scene)
        raise SystemExit(0 if ok else 1)

    if args.watch <= 0:
        check_disk_guardrail()
        nxt = claim_next_scene(args.root)
        if not nxt:
            log("[IDLE] No CAM_REWORK or ANIM_READY scenes found.")
            return
        scene_dir, _, state = nxt
        ok = process_scene(scene_dir, force_state_from=state)
        raise SystemExit(0 if ok else 1)

    log(f"[START] S4 Worker ({WORKER_TAG}) watching {args.root} every {args.watch}s (C: guardrail >= {MIN_FREE_GB} GB)")
    idle_ticks = 0
    while True:
        check_disk_guardrail()
        nxt = claim_next_scene(args.root)
        if nxt:
            idle_ticks = 0
            scene_dir, _, state = nxt
            try:
                process_scene(scene_dir, force_state_from=state)
            except SystemExit:
                raise
            except Exception as e:
                log(f"[EXCEPTION] Unhandled error processing {scene_dir.name}: {e}")
        else:
            idle_ticks += 1
            if idle_ticks == 1 or idle_ticks % 15 == 0:
                log(f"[POLL] No CAM_REWORK / ANIM_READY scenes yet (waiting {args.watch}s)...")
            time.sleep(args.watch)


if __name__ == "__main__":
    main()
