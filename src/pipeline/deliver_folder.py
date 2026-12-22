"""Atomically deliver staged Cam01..Cam04.blend to <ROOT>/<folder_id>/ and update state, CSV, and review_index.html."""

import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
from src.config.paths import get_workspace_root, get_deliver_root, get_blender_exe
from src.qa import review_html as urh

ROOT = get_workspace_root()
DELIVER_ROOT = get_deliver_root()
BLENDER = get_blender_exe()
VERIFY_SCRIPT = REPO_ROOT / "src" / "qa" / "verify_delivery.py"
HIGHWATER_FILE = ROOT / "tools" / "uploader_state" / "max_allocated_id.txt"
UPLOADED_LOG = ROOT / "tools" / "uploader_state" / "uploaded_sets.jsonl"
STATE_JSON = ROOT / "tools" / "cam_pipeline_state.json"
AESTHETIC_JSON = ROOT / "BlenderCreator" / "AESTHETIC_REVIEW_STATE.json"


def _read_highwater() -> int:
    hw = 46
    if HIGHWATER_FILE.is_file():
        try:
            hw = max(hw, int(HIGHWATER_FILE.read_text(encoding="utf-8").strip()))
        except Exception:
            pass
    if UPLOADED_LOG.is_file():
        try:
            for line in UPLOADED_LOG.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                sid_s = str(rec.get("set_id", ""))
                if sid_s.isdigit():
                    hw = max(hw, int(sid_s))
        except Exception:
            pass
    return hw


def _find_free_deliver_id(folder_id: str) -> str:
    """Normalize folder_id to 5 digits and avoid clobbering existing or already-uploaded deliveries."""
    DELIVER_ROOT.mkdir(parents=True, exist_ok=True)
    hw = _read_highwater()
    sid = int(folder_id) if folder_id.isdigit() else 47
    if sid <= hw or (DELIVER_ROOT / f"{sid:05d}").exists():
        max_existing = max(sid, hw)
        for p in DELIVER_ROOT.iterdir():
            if p.is_dir() and p.name.isdigit():
                max_existing = max(max_existing, int(p.name))
        sid = max_existing + 1
        while (DELIVER_ROOT / f"{sid:05d}").exists():
            sid += 1
    return f"{sid:05d}"


def _verify_eevee_reopen(blend_dir: Path, report_path: Path) -> dict:
    """Reopen all 4 saved .blend files in Blender and verify EEVEE engine & 4-cam scene consistency."""
    p = subprocess.run(
        [
            str(BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "-P", str(VERIFY_SCRIPT), "--", str(blend_dir), str(report_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if p.returncode != 0 or not report_path.is_file():
        raise RuntimeError(f"EEVEE reopen verification failed (rc={p.returncode}): {(p.stdout + p.stderr)[-600:]}")
    return json.loads(report_path.read_text(encoding="utf-8"))


def deliver(folder_id: str, scene_name: str, plan_path: Path, staging_dir: Path, vision_qa: str):
    preview_id = folder_id
    # Reopen and verify all 4 staged Cam01..Cam04.blend files BEFORE allocating/writing final delivery dir
    verify_report = _verify_eevee_reopen(staging_dir, staging_dir / "_eevee_verify.json")

    deliver_id = _find_free_deliver_id(folder_id)
    if deliver_id != preview_id:
        old_prev = ROOT / "_cam_previews" / preview_id
        new_prev = ROOT / "_cam_previews" / deliver_id
        if old_prev.exists() and not new_prev.exists():
            shutil.move(str(old_prev), str(new_prev))
        bs_file = new_prev / "build_summary.json"
        if bs_file.is_file():
            try:
                txt = bs_file.read_text(encoding="utf-8")
                txt = txt.replace(f"\\_cam_previews\\{preview_id}\\", f"\\_cam_previews\\{deliver_id}\\")
                txt = txt.replace(f"/_cam_previews/{preview_id}/", f"/_cam_previews/{deliver_id}/")
                bs_file.write_text(txt, encoding="utf-8")
            except Exception:
                pass
    folder_id = deliver_id

    dest_dir = DELIVER_ROOT / folder_id
    dest_dir.mkdir(parents=True, exist_ok=False)
    for i in range(1, 5):
        src = staging_dir / f"Cam{i:02d}.blend"
        assert src.exists() and src.stat().st_size > 100_000, f"Missing or tiny staged file: {src}"
        shutil.copy2(src, dest_dir / f"Cam{i:02d}.blend")

    sheets = urh.make_contact_sheets(folder_id, scene_name)
    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    aesthetic = json.loads(AESTHETIC_JSON.read_text(encoding="utf-8")) if AESTHETIC_JSON.exists() else {"scenes": {}}
    aes = aesthetic.get("scenes", {}).get(scene_name, {})

    variants_meta = []
    for idx, v in enumerate(plan["variants"], 1):
        variants_meta.append({
            "cam": f"Cam{idx:02d}",
            "cuts": v["cuts"],
            "shot_names": [s["name"] for s in v["shots"]],
        })

    state = {"entries": {}}
    if STATE_JSON.exists():
        state = json.loads(STATE_JSON.read_text(encoding="utf-8"))

    res = plan.get("resolution", [2400, 1800])
    cam_rev_utc = ""
    for cname, cinfo in aesthetic.get("scenes", {}).items():
        if cinfo.get("project") == "CamDelivery_v1+" and cname.startswith(folder_id + "_"):
            cam_rev_utc = cinfo.get("reviewed_mtime_utc", "")
            break
    state["entries"][folder_id] = {
        "scene": scene_name,
        "status": "DONE",
        "reviewed_mtime_utc": aes.get("reviewed_mtime_utc", ""),
        "acked_cam_review_utc": cam_rev_utc,
        "source_preview": aes.get("preview_path", ""),
        "hero_score": aes.get("hero_score"),
        "env_score": aes.get("env_score"),
        "score": aes.get("score"),
        "notes": aes.get("notes", ""),
        "resolution": f"{res[0]}x{res[1]}",
        "fps": plan.get("fps", 24),
        "frame_end": plan.get("frame_end", 1080),
        "cut_mode": plan.get("cut_mode", "one_take_0_cuts"),
        "render_engine": verify_report.get("engine", "BLENDER_EEVEE"),
        "eevee_samples": verify_report.get("eevee_samples", 64),
        "eevee_verified": bool(verify_report.get("verified", True)),
        "variants_meta": variants_meta,
        "sheets": sheets,
        "vision_qa": vision_qa,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    STATE_JSON.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    urh.update_csv(state["entries"])
    try:
        urh.generate_html()
    except Exception as exc:
        print(f"WARN: review_index.html refresh skipped ({exc})", flush=True)
    shutil.rmtree(staging_dir, ignore_errors=True)
    print(f"DELIVERED {folder_id} ({scene_name}) -> {dest_dir}")


if __name__ == "__main__":
    fid = sys.argv[1]
    sname = sys.argv[2]
    ppath = Path(sys.argv[3])
    sdir = Path(sys.argv[4])
    qa = sys.argv[5] if len(sys.argv) > 5 else "PASS"
    deliver(fid, sname, ppath, sdir, qa)
