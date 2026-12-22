#!/usr/bin/env python3
"""Strict anti-collision atomic delivery module for StylizedAnim (Window S5).

Delivers verified Cam01~04.blend into <DELIVER_DIR>/<FID5>/
so existing Window 6 (`batch_upload_and_clean.py`) picks it up seamlessly.

Anti-collision iron law:
  Next ID = max(
      tools/uploader_state/max_allocated_id.txt,
      max numeric folder in <DELIVER_DIR>/,
      46,
      (extra safety: uploaded_sets.jsonl & StylizedAnim/_registry/delivered_map.csv)
  ) + 1

Atomic reservation & staging:
  1. Verify C: free space >= 50 GB.
  2. Copy Cam01~04.blend to temp staging dir on C:, verify each >= 100 KB and valid .blend magic.
  3. Reserve <DELIVER_DIR>/<FID5> via mkdir(exist_ok=False) (retrying +1 on collision).
  4. Atomically os.replace() each verified file into <FID5>, verify final sizes.
  5. Update max_allocated_id.txt, StylizedAnim/_registry/delivered_map.csv, and 文件夹对照表.csv
     (without modifying any existing delivered rows).
"""

from __future__ import annotations

import csv
import json
import os
import pathlib
import shutil
import sys
import time
from datetime import datetime, timezone, timedelta
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from src.config.paths import get_workspace_root, get_deliver_root, get_disk_free_gb

WORKSPACE_ROOT = get_workspace_root()
STYLIZED_ROOT = WORKSPACE_ROOT / "StylizedAnim"
REGISTRY_DIR = STYLIZED_ROOT / "_registry"
STAGING_ROOT = STYLIZED_ROOT / "_staging"

DELIVER_ROOT = get_deliver_root()
HIGHWATER_FILE = WORKSPACE_ROOT / "tools" / "uploader_state" / "max_allocated_id.txt"
UPLOADED_LOG = WORKSPACE_ROOT / "tools" / "uploader_state" / "uploaded_sets.jsonl"
FOLDER_MAP_CSV = WORKSPACE_ROOT / "文件夹对照表.csv"
DELIVERED_MAP_CSV = REGISTRY_DIR / "delivered_map.csv"

PROTECTED_FLOOR = 46
MIN_FREE_GB = 50.0
MIN_CAM_BYTES = 100_000
REQUIRED_CAMS = ("Cam01.blend", "Cam02.blend", "Cam03.blend", "Cam04.blend")
BLEND_MAGICS = (b"BLENDER", b"\x1f\x8b", b"\x28\xb5\x2f\xfd")
TZ_CN = timezone(timedelta(hours=8))


class DiskSpaceLowError(RuntimeError):
    pass


def now_iso() -> str:
    return datetime.now(TZ_CN).isoformat(timespec="seconds")


def get_free_gb(drive: str | None = None) -> float:
    return get_disk_free_gb(drive)


def compute_current_max_id() -> tuple[int, dict[str, int]]:
    """Return (global_max, breakdown_dict) across all required high-water sources."""
    sources = {
        "protected_floor": PROTECTED_FLOOR,
        "max_allocated_id_txt": 0,
        "deliver_max_dir": 0,
        "uploaded_sets_jsonl": 0,
        "delivered_map_csv": 0,
    }

    if HIGHWATER_FILE.is_file():
        try:
            txt = HIGHWATER_FILE.read_text(encoding="utf-8").strip()
            if txt.isdigit():
                sources["max_allocated_id_txt"] = int(txt)
        except Exception:
            pass

    if DELIVER_ROOT.is_dir():
        try:
            for p in DELIVER_ROOT.iterdir():
                if p.is_dir() and p.name.isdigit():
                    sources["deliver_max_dir"] = max(sources["deliver_max_dir"], int(p.name))
        except Exception:
            pass

    if UPLOADED_LOG.is_file():
        try:
            for line in UPLOADED_LOG.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                sid_s = str(rec.get("set_id", "")).strip()
                if sid_s.isdigit():
                    sources["uploaded_sets_jsonl"] = max(sources["uploaded_sets_jsonl"], int(sid_s))
        except Exception:
            pass

    if DELIVERED_MAP_CSV.is_file():
        try:
            with DELIVERED_MAP_CSV.open("r", encoding="utf-8-sig", newline="") as f:
                for row in csv.reader(f):
                    if row and row[0].strip().isdigit():
                        sources["delivered_map_csv"] = max(sources["delivered_map_csv"], int(row[0].strip()))
        except Exception:
            pass

    return max(sources.values()), sources


def _bump_highwater_file(allocated_int: int) -> None:
    HIGHWATER_FILE.parent.mkdir(parents=True, exist_ok=True)
    cur = PROTECTED_FLOOR
    if HIGHWATER_FILE.is_file():
        try:
            raw = HIGHWATER_FILE.read_text(encoding="utf-8").strip()
            if raw.isdigit():
                cur = max(cur, int(raw))
        except Exception:
            pass
    new_val = max(cur, allocated_int)
    tmp = HIGHWATER_FILE.with_name(f"max_allocated_id.s5.{os.getpid()}.tmp")
    tmp.write_text(f"{new_val}\n", encoding="utf-8")
    os.replace(tmp, HIGHWATER_FILE)


def _append_delivered_map_csv(fid5: str, scene_id: str, dest_dir: pathlib.Path, total_bytes: int) -> None:
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    write_header = not DELIVERED_MAP_CSV.is_file() or DELIVERED_MAP_CSV.stat().st_size == 0
    with DELIVERED_MAP_CSV.open("a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL)
        if write_header:
            w.writerow(["编号", "来源", "场景ID", "交付时间", "目标目录", "总字节数"])
        w.writerow([fid5, "StylizedAnim", scene_id, now_iso(), str(dest_dir), str(total_bytes)])
        f.flush()
        os.fsync(f.fileno())


def _append_workspace_folder_csv(fid5: str, scene_id: str) -> None:
    """Safely add [fid5, 'StylizedAnim', scene_id] to 文件夹对照表.csv without altering any existing row."""
    if int(fid5) <= PROTECTED_FLOOR:
        raise ValueError(f"Refusing to touch protected ID <= {PROTECTED_FLOOR}: {fid5}")

    for attempt in range(5):
        try:
            header = ["编号", "来源压缩包", "原文件夹名"]
            rows: list[list[str]] = []
            existing_ids: set[str] = set()
            if FOLDER_MAP_CSV.is_file():
                with FOLDER_MAP_CSV.open("r", encoding="utf-8-sig", newline="") as f:
                    reader = list(csv.reader(f))
                    if reader:
                        header = reader[0]
                        rows = reader[1:]
                        for r in rows:
                            if r:
                                existing_ids.add(r[0].strip())

            if fid5 in existing_ids:
                # Never overwrite an existing row!
                return

            rows.append([fid5, "StylizedAnim", scene_id])
            tmp = FOLDER_MAP_CSV.with_name(f"文件夹对照表.s5.{os.getpid()}.tmp")
            with tmp.open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, quoting=csv.QUOTE_ALL)
                w.writerow(header)
                w.writerows(rows)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, FOLDER_MAP_CSV)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.4 * (attempt + 1))


def _resolve_source_cam(scene_dir: pathlib.Path, cam_name: str) -> pathlib.Path:
    for cand in (
        scene_dir / cam_name,
        scene_dir / "cams" / cam_name,
        scene_dir / "delivery" / cam_name,
    ):
        if cand.is_file():
            return cand
    raise FileNotFoundError(f"Missing {cam_name} in {scene_dir}")


def atomic_deliver_scene(scene_dir: pathlib.Path) -> dict[str, Any]:
    scene_dir = scene_dir.resolve()
    scene_id = scene_dir.name

    free_gb = get_free_gb()
    if free_gb < MIN_FREE_GB:
        raise DiskSpaceLowError(f"C: free space {free_gb:.2f} GB < {MIN_FREE_GB:.1f} GB! Aborting delivery.")

    DELIVER_ROOT.mkdir(parents=True, exist_ok=True)
    STAGING_ROOT.mkdir(parents=True, exist_ok=True)

    # Step 1: Copy all 4 Cam01~04.blend to temp staging dir & verify >= 100 KB + valid header
    staging_dir = STAGING_ROOT / f"_tmp_{scene_id}_{os.getpid()}_{int(time.time()*1000)}"
    staging_dir.mkdir(parents=True, exist_ok=False)

    staged_sizes: dict[str, int] = {}
    dest_dir: pathlib.Path | None = None
    allocated_id_int: int = 0

    try:
        for cname in REQUIRED_CAMS:
            src = _resolve_source_cam(scene_dir, cname)
            dst_stage = staging_dir / cname
            shutil.copy2(src, dst_stage)
            sz = dst_stage.stat().st_size
            if sz < MIN_CAM_BYTES:
                raise ValueError(f"Staged {cname} too small: {sz} B < {MIN_CAM_BYTES} B")
            with dst_stage.open("rb") as f:
                head = f.read(12)
            if not any(head.startswith(m) for m in BLEND_MAGICS):
                raise ValueError(f"Staged {cname} has invalid Blender header: {head[:8]!r}")
            staged_sizes[cname] = sz

        # Step 2: Compute safe next ID and atomically reserve folder with mkdir(exist_ok=False)
        cur_max, breakdown = compute_current_max_id()
        cand = max(cur_max + 1, PROTECTED_FLOOR + 1)
        while True:
            if cand <= PROTECTED_FLOOR:
                cand = PROTECTED_FLOOR + 1
            fid5 = f"{cand:05d}"
            target = DELIVER_ROOT / fid5
            try:
                target.mkdir(exist_ok=False)
                dest_dir = target
                allocated_id_int = cand
                break
            except FileExistsError:
                cand += 1

        # Step 3: Atomically move staged files into reserved 5-digit target directory
        final_sizes: dict[str, int] = {}
        for cname in REQUIRED_CAMS:
            src_stage = staging_dir / cname
            dst_final = dest_dir / cname
            os.replace(src_stage, dst_final)
            fsz = dst_final.stat().st_size
            if fsz != staged_sizes[cname] or fsz < MIN_CAM_BYTES:
                raise RuntimeError(f"Size verification failed after move for {dst_final}: {fsz} vs {staged_sizes[cname]}")
            final_sizes[cname] = fsz

        total_bytes = sum(final_sizes.values())
        fid5 = f"{allocated_id_int:05d}"

        # Step 4: Update highwater & CSV maps (non-destructive)
        _bump_highwater_file(allocated_id_int)
        _append_delivered_map_csv(fid5, scene_id, dest_dir, total_bytes)
        try:
            _append_workspace_folder_csv(fid5, scene_id)
            workspace_csv_updated = True
        except Exception as exc:
            # Independent delivered_map.csv is already safely written
            workspace_csv_updated = False
            sys.stderr.write(f"[WARN] Failed to update 文件夹对照表.csv (delivered_map.csv OK): {exc}\n")

        return {
            "ok": True,
            "scene_id": scene_id,
            "delivered_id": fid5,
            "delivered_path": str(dest_dir),
            "files": final_sizes,
            "total_bytes": total_bytes,
            "highwater_before": breakdown,
            "workspace_csv_updated": workspace_csv_updated,
            "delivered_at": now_iso(),
            "free_gb_after": round(get_free_gb(), 2),
        }
    except Exception:
        # Clean up empty reserved dir if move never completed
        if dest_dir is not None and dest_dir.exists():
            try:
                if not any(dest_dir.iterdir()):
                    dest_dir.rmdir()
            except Exception:
                pass
        raise
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print("Usage: python atomic_deliver.py <scene_dir>")
        return 2
    receipt = atomic_deliver_scene(pathlib.Path(sys.argv[1]))
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
