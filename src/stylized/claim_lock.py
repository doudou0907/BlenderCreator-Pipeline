#!/usr/bin/env python3
"""Cross-process OS-atomic task claimer for concurrent S2 (Stage) and S3 (Anim) workers.

Guarantees two S2 or two S3 Cursor agent windows NEVER claim the same scene:
  - Uses os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY) per scene directory
  - Automatically recovers stale locks whose owner PID is dead or older than 45 min
  - Updates <scene>/status.json atomically to STAGE_BUILDING / ANIM_BUILDING with claimed_by

CLI usage:
  python StylizedAnim/_lib/claim_lock.py claim-s2 --worker S2-B [--wait 600]
  python StylizedAnim/_lib/claim_lock.py claim-s3 --worker S3-B [--wait 600]
  python StylizedAnim/_lib/claim_lock.py release --scene STY_003_CLOUD_WHALE
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import socket
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from src.config.paths import get_stylized_root

STYLIZED_ROOT = get_stylized_root()
TZ_CN = timezone(timedelta(hours=8))
STALE_LOCK_SEC = 45 * 60


def now_iso() -> str:
    return datetime.now(TZ_CN).isoformat(timespec="seconds")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return exit_code.value == 259  # STILL_ACTIVE
            return True
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _atomic_write_json(path: pathlib.Path, data: dict[str, Any]) -> None:
    tmp = path.with_name(f"{path.name}.claim.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: pathlib.Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def _try_acquire_lock(scene_dir: pathlib.Path, worker: str) -> bool:
    lock_path = scene_dir / ".claim.lock"
    # Clean up stale lock if present
    if lock_path.exists():
        try:
            age = time.time() - lock_path.stat().st_mtime
            meta = _read_json(lock_path) or {}
            lock_pid = int(meta.get("pid", 0))
            if age > STALE_LOCK_SEC or (lock_pid > 0 and not _pid_alive(lock_pid) and age > 10):
                lock_path.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            payload = {
                "worker": worker,
                "pid": os.getpid(),
                "host": socket.gethostname(),
                "acquired_at": now_iso(),
            }
            os.write(fd, (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        finally:
            os.close(fd)
        return True
    except FileExistsError:
        return False


def release_lock(scene_dir: pathlib.Path) -> None:
    (scene_dir / ".claim.lock").unlink(missing_ok=True)


def claim_next(
    priority_states: list[str],
    building_state: str,
    worker: str,
    root: pathlib.Path = STYLIZED_ROOT,
) -> dict[str, Any] | None:
    if not root.is_dir():
        return None

    # Gather candidate directories grouped by priority order
    candidates: list[tuple[int, str, pathlib.Path, dict[str, Any]]] = []
    for sdir in sorted(root.iterdir()):
        if not sdir.is_dir() or sdir.name.startswith("_"):
            continue
        st = _read_json(sdir / "status.json")
        if not isinstance(st, dict):
            continue
        cur = str(st.get("state", "")).upper()
        if cur in priority_states:
            prio = priority_states.index(cur)
            candidates.append((prio, sdir.name, sdir, st))

    candidates.sort(key=lambda x: (x[0], x[1]))

    for _, sid, sdir, _ in candidates:
        if not _try_acquire_lock(sdir, worker):
            continue
        try:
            # Double-check status.json under lock
            fresh = _read_json(sdir / "status.json")
            if not isinstance(fresh, dict):
                continue
            cur = str(fresh.get("state", "")).upper()
            if cur not in priority_states:
                continue
            updated = dict(fresh)
            updated["scene_id"] = sid
            updated["state"] = building_state
            updated["claimed_by"] = worker
            updated["claimed_at"] = now_iso()
            updated["updated_at"] = now_iso()
            _atomic_write_json(sdir / "status.json", updated)
            return {
                "claimed": True,
                "scene_id": sid,
                "scene_dir": str(sdir),
                "prev_state": cur,
                "new_state": building_state,
                "worker": worker,
                "data": updated,
            }
        finally:
            # Release short claim mutex once status.json is durably set to *_BUILDING
            release_lock(sdir)
    return None


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Atomic task claimer for concurrent S2 / S3 workers")
    sub = parser.add_subparsers(dest="cmd", required=True)

    for cname in ("claim-s2", "claim-s3"):
        p = sub.add_parser(cname)
        p.add_argument("--worker", required=True, help="Worker tag, e.g. S2-A, S2-B, S3-A")
        p.add_argument("--wait", type=int, default=0, help="Max seconds to wait for a task (0 = no wait)")
        p.add_argument("--interval", type=int, default=10, help="Poll interval when waiting")

    pr = sub.add_parser("release")
    pr.add_argument("--scene", required=True, help="Scene ID to force-release .claim.lock")

    args = parser.parse_args()

    if args.cmd == "release":
        release_lock(STYLIZED_ROOT / args.scene)
        print(json.dumps({"released": True, "scene_id": args.scene}, ensure_ascii=False))
        return 0

    if args.cmd == "claim-s2":
        prios, target = ["STAGE_REWORK", "PLANNED"], "STAGE_BUILDING"
    else:
        prios, target = ["ANIM_REWORK", "STAGE_PASS"], "ANIM_BUILDING"

    deadline = time.time() + max(0, args.wait)
    while True:
        res = claim_next(prios, target, args.worker)
        if res is not None:
            print(json.dumps(res, ensure_ascii=False))
            return 0
        if time.time() >= deadline:
            print(json.dumps({"claimed": False, "worker": args.worker, "waited_sec": args.wait}, ensure_ascii=False))
            return 2
        time.sleep(max(1, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
