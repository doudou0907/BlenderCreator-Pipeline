#!/usr/bin/env python3
"""Hard technical verification gate for StylizedAnim pipeline (Window S5).

Supports:
  - Stage gate (`--gate stage <scene_dir>`): checks world_stage.blend & Stage_Preview.png
  - Final gate (`--gate final <scene_dir>`): checks Cam01~04.blend (>=100KB),
    cam_validation.json (camera_issues == 0), Timeline_2x2_6beats.jpg,
    Preview_2x2.mp4 metadata (ffprobe) & non-zero frame-to-frame motion across all 4 quadrants.

Outputs structured JSON to stdout. Exit code 0 on pass, 1 on fail.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
from typing import Any

from PIL import Image, ImageChops, ImageStat

MIN_CAM_BLEND_BYTES = 100_000
MIN_STAGE_BLEND_BYTES = 700_000
REQUIRED_CAMS = ("Cam01.blend", "Cam02.blend", "Cam03.blend", "Cam04.blend")
BLEND_MAGICS = (
    b"BLENDER",        # uncompressed .blend
    b"\x1f\x8b",       # gzip compressed .blend
    b"\x28\xb5\x2f\xfd",  # zstd compressed .blend (Blender 3.0+)
)


def _check_blend_file(path: pathlib.Path, min_bytes: int) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(path),
        "exists": path.is_file(),
        "size_bytes": 0,
        "valid_header": False,
        "ok": False,
        "error": None,
    }
    if not path.is_file():
        info["error"] = f"文件缺失: {path.name}"
        return info
    size = path.stat().st_size
    info["size_bytes"] = size
    if size < min_bytes:
        info["error"] = f"文件过小 ({size} B < {min_bytes} B): {path.name}"
        return info
    try:
        with path.open("rb") as f:
            head = f.read(12)
        valid_magic = any(head.startswith(m) for m in BLEND_MAGICS)
        info["valid_header"] = valid_magic
        if not valid_magic:
            info["error"] = f"非有效 Blender 文件头 ({head[:8]!r}): {path.name}"
            return info
    except OSError as exc:
        info["error"] = f"读取失败 {path.name}: {exc}"
        return info
    info["ok"] = True
    return info


def _check_image_file(path: pathlib.Path, min_w: int = 512, min_h: int = 288) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(path),
        "exists": path.is_file(),
        "size_bytes": 0,
        "width": 0,
        "height": 0,
        "mean_std": 0.0,
        "ok": False,
        "error": None,
    }
    if not path.is_file():
        info["error"] = f"图片缺失: {path.name}"
        return info
    size = path.stat().st_size
    info["size_bytes"] = size
    if size < 4_096:
        info["error"] = f"图片过小 ({size} B): {path.name}"
        return info
    try:
        with Image.open(path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            info["width"] = w
            info["height"] = h
            stat = ImageStat.Stat(rgb)
            mean_std = sum(stat.stddev) / max(len(stat.stddev), 1)
            info["mean_std"] = round(mean_std, 3)
            if w < min_w or h < min_h:
                info["error"] = f"分辨率过低 ({w}x{h} < {min_w}x{min_h}): {path.name}"
                return info
            if mean_std < 3.5:
                info["error"] = f"画面近似纯色/黑屏 (stddev={mean_std:.2f}): {path.name}"
                return info
    except Exception as exc:
        info["error"] = f"图片损坏或无法解码 {path.name}: {exc}"
        return info
    info["ok"] = True
    return info


def _resolve_cam_blend(scene_dir: pathlib.Path, cam_name: str) -> pathlib.Path:
    for cand in (
        scene_dir / cam_name,
        scene_dir / "cams" / cam_name,
        scene_dir / "delivery" / cam_name,
    ):
        if cand.is_file():
            return cand
    return scene_dir / "cams" / cam_name


def resolve_scene_asset(scene_dir: pathlib.Path, filename: str) -> pathlib.Path:
    for cand in (
        scene_dir / filename,
        scene_dir / "previews" / filename,
        scene_dir / "cams" / filename,
    ):
        if cand.is_file():
            return cand
    return scene_dir / filename


def _parse_fps(rate_str: str | None) -> float:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return float(num) / d if d > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return float(rate_str)
    except ValueError:
        return 0.0


def _check_video_and_motion(video_path: pathlib.Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(video_path),
        "exists": video_path.is_file(),
        "size_bytes": 0,
        "width": 0,
        "height": 0,
        "duration_sec": 0.0,
        "fps": 0.0,
        "nb_frames": 0,
        "sampled_frames": 0,
        "global_mean_diff": 0.0,
        "global_min_diff": 0.0,
        "global_max_diff": 0.0,
        "moving_pairs_ratio": 0.0,
        "quadrant_diffs": {},
        "frozen_quadrants": [],
        "ok": False,
        "error": None,
    }
    if not video_path.is_file():
        info["error"] = f"视频缺失: {video_path.name}"
        return info
    size = video_path.stat().st_size
    info["size_bytes"] = size
    if size < 20_000:
        info["error"] = f"视频文件过小 ({size} B): {video_path.name}"
        return info

    # 1) ffprobe metadata
    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-select_streams", "v:0",
                "-count_packets",
                "-show_entries", "stream=width,height,r_frame_rate,avg_frame_rate,nb_frames,nb_read_packets,duration",
                "-show_entries", "format=duration",
                "-of", "json",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            info["error"] = f"ffprobe 失败: {proc.stderr.strip()[:200]}"
            return info
        meta = json.loads(proc.stdout)
        streams = meta.get("streams") or []
        if not streams:
            info["error"] = "视频无有效视频轨"
            return info
        st = streams[0]
        w = int(st.get("width") or 0)
        h = int(st.get("height") or 0)
        fps = _parse_fps(st.get("avg_frame_rate")) or _parse_fps(st.get("r_frame_rate"))
        dur_raw = st.get("duration") or meta.get("format", {}).get("duration") or 0
        dur = float(dur_raw) if dur_raw not in (None, "N/A", "") else 0.0
        nb_raw = st.get("nb_frames") or st.get("nb_read_packets") or 0
        nb_frames = int(nb_raw) if str(nb_raw).isdigit() else int(round(dur * fps))
        info.update({
            "width": w,
            "height": h,
            "fps": round(fps, 3),
            "duration_sec": round(dur, 3),
            "nb_frames": nb_frames,
        })
        if w < 320 or h < 180:
            info["error"] = f"视频分辨率过低 ({w}x{h})"
            return info
        if dur < 1.0 or nb_frames < 8:
            info["error"] = f"视频时长或帧数异常 (duration={dur:.2f}s, frames={nb_frames})"
            return info
    except Exception as exc:
        info["error"] = f"ffprobe 异常: {exc}"
        return info

    # 2) Extract evenly spaced frames via ffmpeg and measure inter-frame differences
    tmp_dir = pathlib.Path(tempfile.mkdtemp(prefix="s5_mp4_chk_"))
    try:
        target_samples = min(16, max(6, nb_frames))
        sample_fps = max(0.5, target_samples / max(dur, 0.5))
        out_pat = str(tmp_dir / "f_%03d.png")
        proc = subprocess.run(
            [
                "ffmpeg",
                "-v", "error",
                "-i", str(video_path),
                "-vf", f"fps={sample_fps:.4f},scale=480:-2",
                "-frames:v", str(target_samples),
                out_pat,
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            info["error"] = f"ffmpeg 抽帧失败: {proc.stderr.strip()[:200]}"
            return info
        frame_files = sorted(tmp_dir.glob("f_*.png"))
        info["sampled_frames"] = len(frame_files)
        if len(frame_files) < 3:
            info["error"] = f"有效抽帧不足 ({len(frame_files)} 帧)"
            return info

        frames = []
        for fp in frame_files:
            with Image.open(fp) as im:
                frames.append(im.convert("RGB").copy())

        fw, fh = frames[0].size
        mx, my = fw // 2, fh // 2
        quad_boxes = {
            "TL_Cam01": (0, 0, mx, my),
            "TR_Cam02": (mx, 0, fw, my),
            "BL_Cam03": (0, my, mx, fh),
            "BR_Cam04": (mx, my, fw, fh),
        }
        global_diffs: list[float] = []
        quad_series: dict[str, list[float]] = {k: [] for k in quad_boxes}

        for i in range(len(frames) - 1):
            diff_im = ImageChops.difference(frames[i], frames[i + 1])
            g_mean = sum(ImageStat.Stat(diff_im).mean) / 3.0
            global_diffs.append(g_mean)
            for qname, box in quad_boxes.items():
                q_diff = diff_im.crop(box)
                q_mean = sum(ImageStat.Stat(q_diff).mean) / 3.0
                quad_series[qname].append(q_mean)

        moving_pairs = sum(1 for d in global_diffs if d > 0.25)
        moving_ratio = moving_pairs / max(len(global_diffs), 1)
        g_avg = sum(global_diffs) / max(len(global_diffs), 1)
        g_min = min(global_diffs) if global_diffs else 0.0
        g_max = max(global_diffs) if global_diffs else 0.0

        quad_summary: dict[str, dict[str, float]] = {}
        frozen_quads: list[str] = []
        for qname, vals in quad_series.items():
            q_avg = sum(vals) / max(len(vals), 1)
            q_max = max(vals) if vals else 0.0
            q_moving = sum(1 for v in vals if v > 0.20) / max(len(vals), 1)
            quad_summary[qname] = {
                "mean_diff": round(q_avg, 3),
                "max_diff": round(q_max, 3),
                "moving_ratio": round(q_moving, 3),
            }
            if q_max < 0.25 or q_avg < 0.12:
                frozen_quads.append(qname)

        info.update({
            "global_mean_diff": round(g_avg, 3),
            "global_min_diff": round(g_min, 3),
            "global_max_diff": round(g_max, 3),
            "moving_pairs_ratio": round(moving_ratio, 3),
            "quadrant_diffs": quad_summary,
            "frozen_quadrants": frozen_quads,
        })

        if g_max < 0.30 or g_avg < 0.18 or moving_ratio < 0.50:
            info["error"] = (
                f"Preview_2x2.mp4 疑似冻结/死帧 "
                f"(global_mean_diff={g_avg:.3f}, max={g_max:.3f}, moving_ratio={moving_ratio:.2f})"
            )
            return info
        if frozen_quads:
            info["error"] = f"存在冻结机位画面: {', '.join(frozen_quads)}"
            return info
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    info["ok"] = True
    return info


def _check_cam_validation(val_path: pathlib.Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(val_path),
        "exists": val_path.is_file(),
        "camera_issues": None,
        "ok": False,
        "error": None,
        "raw_summary": {},
    }
    if not val_path.is_file():
        info["error"] = "缺少 cam_validation.json"
        return info
    try:
        data = json.loads(val_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        info["error"] = f"cam_validation.json 解析失败: {exc}"
        return info

    ci = data.get("camera_issues")
    if ci is None and isinstance(data.get("summary"), dict):
        ci = data["summary"].get("camera_issues")

    if isinstance(ci, list):
        issue_count = len(ci)
    elif isinstance(ci, (int, float)):
        issue_count = int(ci)
    else:
        info["error"] = f"cam_validation.json 缺少有效的 camera_issues 字段 (got {ci!r})"
        return info

    info["camera_issues"] = issue_count
    info["raw_summary"] = {
        k: data[k]
        for k in ("camera_issues", "status", "passed", "total_frames", "fps", "duration_sec")
        if k in data
    }
    if issue_count != 0:
        info["error"] = f"cam_validation.json 报告 camera_issues={issue_count} (必须为 0)"
        return info

    info["ok"] = True
    return info


def check_stage_gate(scene_dir: pathlib.Path) -> dict[str, Any]:
    scene_dir = scene_dir.resolve()
    stage_blend = _check_blend_file(scene_dir / "world_stage.blend", MIN_STAGE_BLEND_BYTES)
    stage_preview = _check_image_file(scene_dir / "Stage_Preview.png", min_w=512, min_h=288)
    bible_path = scene_dir / "scene_bible.json"
    bible_ok = False
    bible_err = None
    if bible_path.is_file():
        try:
            json.loads(bible_path.read_text(encoding="utf-8-sig"))
            bible_ok = True
        except Exception as exc:
            bible_err = f"scene_bible.json 解析失败: {exc}"
    else:
        bible_err = "缺少 scene_bible.json"

    issues: list[str] = []
    if not stage_blend["ok"]:
        issues.append(stage_blend["error"])
    if not stage_preview["ok"]:
        issues.append(stage_preview["error"])
    if not bible_ok and bible_err:
        issues.append(bible_err)

    return {
        "gate": "stage",
        "scene_id": scene_dir.name,
        "scene_dir": str(scene_dir),
        "passed": len(issues) == 0,
        "suggested_owner": "NONE" if not issues else "S2",
        "issues": issues,
        "checks": {
            "world_stage_blend": stage_blend,
            "stage_preview": stage_preview,
            "scene_bible": {"path": str(bible_path), "ok": bible_ok, "error": bible_err},
        },
    }


def check_final_gate(scene_dir: pathlib.Path) -> dict[str, Any]:
    scene_dir = scene_dir.resolve()
    cam_checks: dict[str, Any] = {}
    cam_paths: dict[str, str] = {}
    issues: list[str] = []

    for cname in REQUIRED_CAMS:
        cpath = _resolve_cam_blend(scene_dir, cname)
        res = _check_blend_file(cpath, MIN_CAM_BLEND_BYTES)
        cam_checks[cname] = res
        cam_paths[cname] = str(cpath)
        if not res["ok"]:
            issues.append(res["error"])

    cam_val = _check_cam_validation(scene_dir / "cam_validation.json")
    if not cam_val["ok"]:
        issues.append(cam_val["error"])

    timeline_img = _check_image_file(resolve_scene_asset(scene_dir, "Timeline_2x2_6beats.jpg"), min_w=640, min_h=360)
    if not timeline_img["ok"]:
        issues.append(timeline_img["error"])

    preview_vid = _check_video_and_motion(resolve_scene_asset(scene_dir, "Preview_2x2.mp4"))
    if not preview_vid["ok"]:
        issues.append(preview_vid["error"])

    suggested_owner = "NONE"
    if issues:
        # All 4 quadrants frozen might be S3 (animation never moved) or S4 (camera/render static).
        # Single-quadrant freeze, cam_validation fail, missing Cam blends, or missing preview -> S4.
        if (
            preview_vid["exists"]
            and not preview_vid["ok"]
            and len(preview_vid.get("frozen_quadrants") or []) == 4
            and cam_val["ok"]
            and all(c["ok"] for c in cam_checks.values())
        ):
            suggested_owner = "S4"
        else:
            suggested_owner = "S4"

    return {
        "gate": "final",
        "scene_id": scene_dir.name,
        "scene_dir": str(scene_dir),
        "passed": len(issues) == 0,
        "suggested_owner": suggested_owner,
        "issues": issues,
        "cam_paths": cam_paths,
        "checks": {
            "cams": cam_checks,
            "cam_validation": cam_val,
            "timeline_image": timeline_img,
            "preview_video": preview_vid,
        },
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="StylizedAnim S5 hard technical verification tool")
    parser.add_argument("scene_dir", help="Path to StylizedAnim/<SCENE_ID>")
    parser.add_argument("--gate", choices=["stage", "final"], default="final")
    args = parser.parse_args()

    sdir = pathlib.Path(args.scene_dir)
    if args.gate == "stage":
        result = check_stage_gate(sdir)
    else:
        result = check_final_gate(sdir)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
