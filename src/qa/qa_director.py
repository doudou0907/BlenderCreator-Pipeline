#!/usr/bin/env python3
"""Window S5 Resident QA Director Daemon for StylizedAnim Pipeline.

Polls StylizedAnim/*/status.json every 15 seconds:
  - Gate 1 (state == "STAGE_READY"): checks world_stage.blend + Stage_Preview.png via the vision model.
    Passes -> "STAGE_PASS" (unlocks S3).
    Fails  -> qa_report.json (owner: "S2") + "STAGE_REWORK" (or "NEEDS_HUMAN" if > 3 consecutive reworks).
  - Gate 2 (state == "CAMS_READY"): runs check_dynamic_delivery.py + visual review of Timeline_2x2_6beats.jpg.
    Passes -> atomic_deliver.py to <DELIVER_DIR>/<FID5>/ + "DELIVERED" + boards sync.
    Fails  -> precision attribution ("S4" -> CAM_REWORK, "S3" -> ANIM_REWORK, "S2" -> STAGE_REWORK;
              > 3 consecutive reworks in same stage -> "NEEDS_HUMAN").

Strict guardrails:
  - Never modifies upstream scene sources or existing delivered sets.
  - Halts immediately with alert if C: free space < 50 GB.
  - Visual QA uses the shared model for both initial and borderline reviews.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone, timedelta
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from src.config.paths import get_workspace_root, get_stylized_root, get_disk_free_gb
from src.stylized import atomic_deliver as adel
from src.stylized import check_dynamic_delivery as cdd
from src.qa import review_board as rrb

WORKSPACE_ROOT = get_workspace_root()
STYLIZED_ROOT = get_stylized_root()
REGISTRY_DIR = STYLIZED_ROOT / "_registry"
STATE_FILE = REGISTRY_DIR / "review_state.json"
LOG_FILE = REGISTRY_DIR / "s5_director.log"
PID_FILE = REGISTRY_DIR / "s5_director.pid"
STOP_FILE = REGISTRY_DIR / "STOP_S5"
VISION_CLI = REPO_ROOT / "src" / "qa" / "vision_client.py"

GATE1_FAST_PASSTHROUGH = False
STAGE_PASS_THRESHOLD = 8.2
FINAL_DIM_THRESHOLD = 8.5
BORDERLINE_LOW = 8.1
BORDERLINE_HIGH = 8.6
MAX_CONSECUTIVE_REWORKS = 3
GATE1_MAX_WORKERS = 4
GATE2_MAX_WORKERS = 4
MIN_FREE_GB = 50.0
TZ_CN = timezone(timedelta(hours=8))

_STATE_LOCK = threading.Lock()
_LOG_LOCK = threading.Lock()


def now_iso() -> str:
    return datetime.now(TZ_CN).isoformat(timespec="seconds")


def log(msg: str) -> None:
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    line = f"[{now_iso()}] {msg}"
    with _LOG_LOCK:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(line, flush=True)


def emit_event(event_type: str, payload: dict[str, Any]) -> None:
    data = {"event": event_type, "time": now_iso(), **payload}
    line = "S5_EVENT " + json.dumps(data, ensure_ascii=False)
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    with _LOG_LOCK:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(line, flush=True)


def atomic_write_json(path: pathlib.Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.s5.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def read_json_safe(path: pathlib.Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def load_review_state() -> dict[str, Any]:
    data = read_json_safe(STATE_FILE)
    if isinstance(data, dict) and "scenes" in data:
        data.setdefault("meta", {})
        return data
    return {
        "meta": {
            "daemon_status": "INITIALIZED",
            "started_at": now_iso(),
            "poll_interval_sec": 15,
            "disk_free_gb": round(get_disk_free_gb(), 2),
            "highwater_id": 0,
            "next_safe_id": "",
            "alert": None,
        },
        "scenes": {},
    }


def save_review_state(state: dict[str, Any]) -> None:
    max_id, breakdown = adel.compute_current_max_id()
    state["meta"]["disk_free_gb"] = round(get_disk_free_gb(), 2)
    state["meta"]["highwater_id"] = max_id
    state["meta"]["highwater_sources"] = breakdown
    state["meta"]["next_safe_id"] = f"{max(max_id + 1, adel.PROTECTED_FLOOR + 1):05d}"
    state["meta"]["updated_at"] = now_iso()
    atomic_write_json(STATE_FILE, state)
    rrb.rebuild_boards(state)


def _extract_json_from_text(text: str) -> dict[str, Any]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        m = re.search(r"\{[\s\S]*\}", raw)
        if m:
            return json.loads(m.group(0))
        raise ValueError(f"Unable to parse JSON from vision client output: {raw[:240]}")


def call_vision_model(
    prompt: str,
    image_path: pathlib.Path,
    *,
    system: str | None = None,
    recheck: bool = False,
) -> tuple[dict[str, Any], str]:
    if recheck:
        prompt = "请独立复核画面，逐项核对评分依据和容易漏掉的缺陷，沿用以下评分标准和 JSON 格式。\n" + prompt
    cmd = [
        sys.executable,
        str(VISION_CLI),
        "vision",
        prompt,
        "--image",
        str(image_path),
        "--json",
        "--meta",
    ]
    if system:
        cmd.extend(["--system", system])

    # Allow both 120-second client attempts plus backoff and startup.
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=270)
    if proc.returncode != 0:
        raise RuntimeError(f"vision_client.py vision failed (rc={proc.returncode}): {proc.stderr.strip()[:300]}")
    wrapper = json.loads(proc.stdout)
    used_model = str(wrapper.get("model", "unknown"))
    parsed = _extract_json_from_text(str(wrapper.get("content", "")))
    return parsed, used_model


def _bible_brief(bible: dict[str, Any] | None) -> str:
    if not isinstance(bible, dict):
        return "无 scene_bible.json 上下文"
    theme = bible.get("theme") or {}
    palette = bible.get("palette") or {}
    bounds = bible.get("stage_bounds") or {}
    pz = bounds.get("performance_zone") or {}
    hero = bible.get("hero_spec") or {}
    beats = bible.get("beats") or []
    beat_lines = []
    for i, b in enumerate(beats[:6], 1):
        if isinstance(b, dict):
            beat_lines.append(
                f"  Beat {i}: {b.get('name') or b.get('title') or ''} - {b.get('summary') or b.get('action') or b.get('description') or ''}"
            )
    return (
        f"场景标题: {bible.get('title_zh', '')}\n"
        f"世界观/风格: {theme.get('worldview', '')} | {theme.get('art_style', '')}\n"
        f"时段光影: {theme.get('time_of_day', '')} | 配色: {json.dumps(palette, ensure_ascii=False)}\n"
        f"表演区规则: center={pz.get('center')}, radius={pz.get('radius')}m, {pz.get('rule_for_s2', '')}\n"
        f"主角设定: {hero.get('name', '')} ({hero.get('species', '')}) - {hero.get('material_finish', '')}\n"
        f"剧情节拍:\n" + ("\n".join(beat_lines) if beat_lines else "  (按标准 4 拍剧情推进+高潮特效评估)")
    )


def _ensure_scene_entry(state: dict[str, Any], scene_dir: pathlib.Path, status_data: dict[str, Any], bible: dict[str, Any] | None) -> dict[str, Any]:
    sid = scene_dir.name
    entry = state["scenes"].setdefault(
        sid,
        {
            "scene_id": sid,
            "title_zh": "",
            "biome": "",
            "hero": "",
            "state": status_data.get("state", "UNKNOWN"),
            "stage_attempt": status_data.get("stage_attempt", 0),
            "anim_attempt": status_data.get("anim_attempt", 0),
            "cam_attempt": status_data.get("cam_attempt", 0),
            "rework_counts": {"S2": 0, "S3": 0, "S4": 0},
            "consecutive_reworks": {"S2": 0, "S3": 0, "S4": 0},
            "stage_review": None,
            "final_review": None,
            "delivered_id": status_data.get("delivered_id"),
            "delivered_path": status_data.get("delivered_path"),
            "last_owner": "NONE",
            "last_summary": "",
            "last_issues": [],
            "last_fix_suggestions": [],
            "history": [],
            "updated_at": status_data.get("updated_at") or now_iso(),
        },
    )
    if isinstance(bible, dict):
        entry["title_zh"] = bible.get("title_zh") or entry["title_zh"]
        theme = bible.get("theme") or {}
        hero = bible.get("hero_spec") or {}
        entry["biome"] = theme.get("worldview") or entry["biome"]
        entry["hero"] = hero.get("name") or hero.get("species") or entry["hero"]
    entry["state"] = status_data.get("state", entry["state"])
    entry["stage_attempt"] = status_data.get("stage_attempt", entry.get("stage_attempt", 0))
    entry["anim_attempt"] = status_data.get("anim_attempt", entry.get("anim_attempt", 0))
    entry["cam_attempt"] = status_data.get("cam_attempt", entry.get("cam_attempt", 0))
    if status_data.get("delivered_id"):
        entry["delivered_id"] = status_data["delivered_id"]
    return entry


def _update_scene_status(
    scene_dir: pathlib.Path,
    status_data: dict[str, Any],
    new_state: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    updated = dict(status_data)
    updated["scene_id"] = scene_dir.name
    updated["state"] = new_state
    updated["updated_at"] = now_iso()
    if extra:
        updated.update(extra)
    atomic_write_json(scene_dir / "status.json", updated)
    return updated


def review_gate1_stage(scene_dir: pathlib.Path, status_data: dict[str, Any], state: dict[str, Any]) -> None:
    sid = scene_dir.name
    bible = read_json_safe(scene_dir / "scene_bible.json")
    with _STATE_LOCK:
        entry = _ensure_scene_entry(state, scene_dir, status_data, bible)
    log(f"[Gate 1] Claiming STAGE_READY for {sid} (stage_attempt={status_data.get('stage_attempt')})")

    hard = cdd.check_stage_gate(scene_dir)
    if not hard["passed"]:
        with _STATE_LOCK:
            _apply_rework_decision(
                scene_dir=scene_dir,
                status_data=status_data,
                entry=entry,
                gate="GATE1_STAGE",
                owner="S2",
                target_rework_state="STAGE_REWORK",
                scores={"overall_score": 0.0},
                summary="舞台硬指标体检未通过: " + "; ".join(hard["issues"][:2]),
                issues=hard["issues"],
                fix_suggestions=["确保 world_stage.blend 含丰富高精度资产与手绘贴图 (>=700KB) 且完整导出 Stage_Preview.png，再置为 STAGE_READY"],
                hard_checks=hard,
                vision_model="hard_check_only",
                borderline=False,
            )
            save_review_state(state)
        return

    if GATE1_FAST_PASSTHROUGH:
        scores = {
            "overall_score": 8.5,
            "style_purity": 8.5,
            "composition_atmosphere": 8.5,
            "performance_zone_clear": 8.5,
            "hard_defects": [],
            "borderline": False,
            "vision_model": "fast_hard_gate",
            "reviewed_at": now_iso(),
        }
        entry["stage_review"] = scores
        entry["consecutive_reworks"]["S2"] = 0
        entry["last_owner"] = "NONE"
        summary = "舞台硬检全过，高速直通放行 S3（完整美学由含主角+4机位的终审 Gate 2 统一把关）"
        entry["last_summary"] = summary
        entry["last_issues"] = []
        entry["last_fix_suggestions"] = []
        qa_report = {
            "scene_id": sid,
            "gate": "GATE1_STAGE",
            "verdict": "STAGE_PASS",
            "owner": "NONE",
            "scores": scores,
            "summary": summary,
            "issues": [],
            "fix_suggestions": [],
            "hard_checks": hard,
            "vision_model": "fast_hard_gate",
            "borderline": False,
            "reviewed_at": now_iso(),
        }
        atomic_write_json(scene_dir / "qa_report.json", qa_report)
        new_st = _update_scene_status(scene_dir, status_data, "STAGE_PASS", {"stage_score": 8.5, "gate1_mode": "fast_hard_gate"})
        entry["state"] = new_st["state"]
        entry["updated_at"] = new_st["updated_at"]
        entry["history"].append({"time": now_iso(), "gate": "GATE1_STAGE", "verdict": "STAGE_PASS", "score": 8.5, "mode": "fast_hard_gate"})
        log(f"[Gate 1] FAST-PASS {sid} (hard checks OK) -> STAGE_PASS")
        emit_event("STAGE_PASS", {"scene_id": sid, "overall_score": 8.5, "mode": "fast_hard_gate"})
        return

    preview_path = scene_dir / "Stage_Preview.png"
    sys_prompt = (
        "你是皮克斯/吉卜力电影级 3D EEVEE 动画流水线的严苛美术总监（窗口 S5）。"
        "坚决打回‘发灰平光/对称方盒子排排坐/光秃秃地平线/稀疏假草塑料感’的玩具廉价舞台，必须有真实动画电影大片质感，只输出严格 JSON。"
    )
    user_prompt = (
        f"请依据场景设定与皮克斯/吉卜力动画电影级标准（Cinema V3），严格审核 EEVEE 舞台渲染图 `{preview_path.name}`：\n"
        f"{_bible_brief(bible)}\n\n"
        "一审 4 项电影级硬标准（满分 10 分，每项需 ≥7.8 且综合 ≥8.2，存在任一廉价硬伤直接判不通过）：\n"
        "1. style_purity（电影级造型与非对称有机构图）：必须有前-中-远三层错落景深构图与精雕有机造型（严禁左右对称一字排开的方盒子积木建筑、严禁在平地上生硬画大水泥圆盘、严禁简单球柱拼凑或粗糙脏旧）。\n"
        "2. composition_atmosphere（电影级光影对比与纵深氛围）：必须具备电影级明暗冷暖对比（低角度主光拉出柔美投影 + 冷暖轮廓光 + 暖色实景灯池/串灯 Bloom + 远景层叠山峦/天际剪影与大气透视 + 浅景深柔焦），严禁整图发灰发白/平光无影/空旷一条直线地平线！\n"
        "3. performance_zone_clear（核心表演区与高密自然地表质感）：中央表演区自然融入环境且无大件遮挡，周围铺陈致密柔美草海/圆润灌木/盛开花簇/石阶与浓郁丝绒/彩绘材质质感（严禁光秃秃纯色地板上稀疏插几根塑料刺猬草）。\n"
        "4. overall_score（电影级综合分）：通过线 ≥ 8.2。\n\n"
        "返回严格 JSON：\n"
        '{"style_purity":0-10,"composition_atmosphere":0-10,"performance_zone_clear":0-10,'
        '"overall_score":0-10,"hard_defects":["若出现发灰发白平光/对称方盒子排排坐/光秃秃直线地平线/稀疏塑料假草/简单几何体拼凑/漏底虚空/表演区堵塞必须列出，否则空数组"],'
        '"summary":"<=60字中文犀利电影美学点评","issues":["具体非电影感来源..."],"fix_suggestions":["给S2的可执行电影级升级指令（调用 Cinema V3 high_craft_stylized.py 的 build_distant_mountain_ring + populate_dense_ground_carpet + build_fairy_string_lights + setup_cinematic_eevee_lighting + f/2.4浅景深 + 非对称前中远层次构图）..."]}'
    )

    vision_result, used_model = call_vision_model(user_prompt, preview_path, system=sys_prompt)
    overall = float(vision_result.get("overall_score", 0.0))
    style_s = float(vision_result.get("style_purity", overall))
    comp_s = float(vision_result.get("composition_atmosphere", overall))
    clear_s = float(vision_result.get("performance_zone_clear", overall))
    hard_defects = [str(x) for x in (vision_result.get("hard_defects") or []) if str(x).strip()]
    issues = [str(x) for x in (vision_result.get("issues") or []) if str(x).strip()]
    fixes = [str(x) for x in (vision_result.get("fix_suggestions") or []) if str(x).strip()]
    summary = str(vision_result.get("summary") or "")
    borderline = BORDERLINE_LOW <= overall <= BORDERLINE_HIGH

    if borderline:
        log(f"[Gate 1] {sid} borderline score {overall:.2f} -> running vision model verification")
        try:
            pro_res, pro_model = call_vision_model(user_prompt, preview_path, system=sys_prompt, recheck=True)
            used_model = f"{used_model}+{pro_model}"
            overall = round((overall + float(pro_res.get("overall_score", overall))) / 2.0, 2)
            style_s = round((style_s + float(pro_res.get("style_purity", style_s))) / 2.0, 2)
            comp_s = round((comp_s + float(pro_res.get("composition_atmosphere", comp_s))) / 2.0, 2)
            clear_s = round((clear_s + float(pro_res.get("performance_zone_clear", clear_s))) / 2.0, 2)
            for hd in pro_res.get("hard_defects") or []:
                if str(hd).strip() and str(hd).strip() not in hard_defects:
                    hard_defects.append(str(hd).strip())
            if pro_res.get("summary"):
                summary = f"{summary} | 复核: {pro_res['summary']}"
            for x in pro_res.get("issues") or []:
                if str(x).strip() and str(x).strip() not in issues:
                    issues.append(str(x).strip())
            for x in pro_res.get("fix_suggestions") or []:
                if str(x).strip() and str(x).strip() not in fixes:
                    fixes.append(str(x).strip())
        except Exception as exc:
            log(f"[Gate 1] Vision model cross-check failed for {sid}: {exc}")
        emit_event("BORDERLINE_STAGE", {"scene_id": sid, "overall_score": overall, "image": str(preview_path)})

    scores = {
        "overall_score": overall,
        "style_purity": style_s,
        "composition_atmosphere": comp_s,
        "performance_zone_clear": clear_s,
        "hard_defects": hard_defects,
        "borderline": borderline,
        "vision_model": used_model,
        "reviewed_at": now_iso(),
    }

    passed = (
        overall >= STAGE_PASS_THRESHOLD
        and len(hard_defects) == 0
        and style_s >= 7.8
        and comp_s >= 7.8
        and clear_s >= 7.8
    )

    with _STATE_LOCK:
        entry["stage_review"] = scores
        if passed:
            entry["consecutive_reworks"]["S2"] = 0
            entry["last_owner"] = "NONE"
            entry["last_summary"] = f"舞台高精一审通过 ({overall:.2f})：{summary}"
            entry["last_issues"] = []
            entry["last_fix_suggestions"] = []
            qa_report = {
                "scene_id": sid,
                "gate": "GATE1_STAGE",
                "verdict": "STAGE_PASS",
                "owner": "NONE",
                "scores": scores,
                "summary": summary,
                "issues": issues,
                "fix_suggestions": fixes,
                "hard_checks": hard,
                "vision_model": used_model,
                "borderline": borderline,
                "reviewed_at": now_iso(),
            }
            atomic_write_json(scene_dir / "qa_report.json", qa_report)
            new_st = _update_scene_status(scene_dir, status_data, "STAGE_PASS", {"stage_score": overall})
            entry["state"] = new_st["state"]
            entry["updated_at"] = new_st["updated_at"]
            entry["history"].append({"time": now_iso(), "gate": "GATE1_STAGE", "verdict": "STAGE_PASS", "score": overall})
            log(f"[Gate 1] PASS {sid} (overall={overall:.2f}) -> STAGE_PASS")
            emit_event("STAGE_PASS", {"scene_id": sid, "overall_score": overall})
        else:
            all_issues = list(dict.fromkeys(hard_defects + issues)) or [f"舞台高精综合分 {overall:.2f} 未达标 (≥{STAGE_PASS_THRESHOLD})"]
            all_fixes = fixes or ["调用 high_craft_stylized.py 提升几何精度、铺设高密度草花碎石群落、生成手绘笔触贴图并增强 EEVEE 体积光束与冷暖氛围"]
            _apply_rework_decision(
                scene_dir=scene_dir,
                status_data=status_data,
                entry=entry,
                gate="GATE1_STAGE",
                owner="S2",
                target_rework_state="STAGE_REWORK",
                scores=scores,
                summary=summary or f"舞台高精一审未通过 ({overall:.2f})",
                issues=all_issues,
                fix_suggestions=all_fixes,
                hard_checks=hard,
                vision_model=used_model,
                borderline=borderline,
            )
        save_review_state(state)


def review_gate2_final(scene_dir: pathlib.Path, status_data: dict[str, Any], state: dict[str, Any]) -> None:
    sid = scene_dir.name
    bible = read_json_safe(scene_dir / "scene_bible.json")
    with _STATE_LOCK:
        entry = _ensure_scene_entry(state, scene_dir, status_data, bible)
    log(f"[Gate 2] Claiming CAMS_READY for {sid} (cam_attempt={status_data.get('cam_attempt')})")

    # Step 1: Hard metrics check
    hard = cdd.check_final_gate(scene_dir)
    if not hard["passed"]:
        owner = hard.get("suggested_owner") or "S4"
        target_state = {"S4": "CAM_REWORK", "S3": "ANIM_REWORK", "S2": "STAGE_REWORK"}.get(owner, "CAM_REWORK")
        with _STATE_LOCK:
            _apply_rework_decision(
                scene_dir=scene_dir,
                status_data=status_data,
                entry=entry,
                gate="GATE2_FINAL",
                owner=owner,
                target_rework_state=target_state,
                scores={"character_style_score": 0.0, "story_motion_score": 0.0, "camera_composition_score": 0.0},
                summary="终审硬指标体检未通过: " + "; ".join(hard["issues"][:2]),
                issues=hard["issues"],
                fix_suggestions=[
                    "补齐并校验 Cam01~04.blend (每个 ≥100KB)、cam_validation.json (camera_issues==0)、Timeline_2x2_6beats.jpg 与动态非冻结 Preview_2x2.mp4"
                ],
                hard_checks=hard,
                vision_model="hard_check_only",
                borderline=False,
            )
            save_review_state(state)
        return

    # Step 2: Visual review of Timeline_2x2_6beats.jpg
    timeline_path = cdd.resolve_scene_asset(scene_dir, "Timeline_2x2_6beats.jpg")
    sys_prompt = (
        "你是皮克斯/吉卜力电影级 3D 动态 4 机位资产的严格终审总监（窗口 S5）。"
        "必须达到动画电影大片的镜头美学、光影质感、表情表演与视觉张力，请逐项打分并精准归因，只输出严格 JSON。"
    )
    user_prompt = (
        f"请依据场景设定与动画电影级质感标准，严格终审 6 拍 2×2 四机位动态拼图 `{timeline_path.name}`：\n"
        f"{_bible_brief(bible)}\n\n"
        f"请按以下 3 项逐项打分（满分 10 分，每项必须 ≥ {FINAL_DIM_THRESHOLD} 才算通过）：\n"
        f"1. character_style_score（电影级角色工艺与材质质感，≥{FINAL_DIM_THRESHOLD}）：主角是否具有皮克斯精雕大眼（虹膜+双高光+眼睑表情）、圆润高级造型、浓郁丝绒/瓷釉/次表面质感、轮廓光清晰、贴地不穿模、不发灰塑料。\n"
        f"2. story_motion_score（电影叙事与高潮视效，≥{FINAL_DIM_THRESHOLD}）：从第 1 拍到第 6 拍是否清晰呈现 4 拍剧情推进、鲜活肢体与神态表演、璀璨光影/魔法粒子/Bloom高潮视效，绝无死板静止。\n"
        f"3. camera_composition_score（电影级 4 机位摄影与景深构图，≥{FINAL_DIM_THRESHOLD}）：四格镜头是否像真实电影摄影机（浅景深奶油虚化、黄金分割构图、明显景别机位区分、特写紧盯正脸与眼神光、全程无遮挡穿帮出画）。\n\n"
        "精准责任归因规则（切忌一刀切）：\n"
        '- 若仅镜头角度不好、遮挡、出画、4机位雷同 -> primary_owner: "S4"\n'
        '- 若角色难看、表情糊、穿地、动作无变化、高潮特效没出来 -> primary_owner: "S3"\n'
        '- 若背景严重穿帮/虚空漏底/光影极差 -> stage_background_critical_fail: true 且 primary_owner: "S2"\n'
        '- 若全部达标 -> primary_owner: "NONE"\n\n'
        "返回严格 JSON：\n"
        '{"character_style_score":0-10,"story_motion_score":0-10,"camera_composition_score":0-10,'
        '"stage_background_critical_fail":false,"primary_owner":"NONE"|"S4"|"S3"|"S2",'
        '"summary":"<=70字中文终审结论","issues":["具体问题..."],"fix_suggestions":["针对 primary_owner 的精准修复指令..."]}'
    )

    vision_result, used_model = call_vision_model(user_prompt, timeline_path, system=sys_prompt)
    char_s = float(vision_result.get("character_style_score", 0.0))
    story_s = float(vision_result.get("story_motion_score", 0.0))
    cam_s = float(vision_result.get("camera_composition_score", 0.0))
    stage_crit = bool(vision_result.get("stage_background_critical_fail", False))
    llm_owner = str(vision_result.get("primary_owner", "NONE")).upper()
    issues = [str(x) for x in (vision_result.get("issues") or []) if str(x).strip()]
    fixes = [str(x) for x in (vision_result.get("fix_suggestions") or []) if str(x).strip()]
    summary = str(vision_result.get("summary") or "")

    min_score = min(char_s, story_s, cam_s)
    borderline = BORDERLINE_LOW <= min_score <= BORDERLINE_HIGH

    if borderline:
        log(f"[Gate 2] {sid} borderline min_score={min_score:.2f} -> running vision model verification")
        try:
            pro_res, pro_model = call_vision_model(user_prompt, timeline_path, system=sys_prompt, recheck=True)
            used_model = f"{used_model}+{pro_model}"
            char_s = round((char_s + float(pro_res.get("character_style_score", char_s))) / 2.0, 2)
            story_s = round((story_s + float(pro_res.get("story_motion_score", story_s))) / 2.0, 2)
            cam_s = round((cam_s + float(pro_res.get("camera_composition_score", cam_s))) / 2.0, 2)
            stage_crit = stage_crit or bool(pro_res.get("stage_background_critical_fail", False))
            if pro_res.get("primary_owner") in ("S2", "S3", "S4"):
                llm_owner = str(pro_res["primary_owner"]).upper()
            if pro_res.get("summary"):
                summary = f"{summary} | 复核: {pro_res['summary']}"
            for x in pro_res.get("issues") or []:
                if str(x).strip() and str(x).strip() not in issues:
                    issues.append(str(x).strip())
            for x in pro_res.get("fix_suggestions") or []:
                if str(x).strip() and str(x).strip() not in fixes:
                    fixes.append(str(x).strip())
        except Exception as exc:
            log(f"[Gate 2] Vision model cross-check failed for {sid}: {exc}")
        emit_event(
            "BORDERLINE_FINAL",
            {
                "scene_id": sid,
                "scores": {"char": char_s, "story": story_s, "cam": cam_s},
                "image": str(timeline_path),
            },
        )

    scores = {
        "character_style_score": char_s,
        "story_motion_score": story_s,
        "camera_composition_score": cam_s,
        "min_score": round(min(char_s, story_s, cam_s), 2),
        "stage_background_critical_fail": stage_crit,
        "borderline": borderline,
        "vision_model": used_model,
        "reviewed_at": now_iso(),
    }

    passed = (
        char_s >= FINAL_DIM_THRESHOLD
        and story_s >= FINAL_DIM_THRESHOLD
        and cam_s >= FINAL_DIM_THRESHOLD
        and not stage_crit
    )

    with _STATE_LOCK:
        entry["final_review"] = scores
        if passed:
            log(f"[Gate 2] FINAL_PASS for {sid} ({char_s:.2f}/{story_s:.2f}/{cam_s:.2f}) -> starting atomic delivery")
            receipt = adel.atomic_deliver_scene(scene_dir)
            fid5 = receipt["delivered_id"]

            entry["consecutive_reworks"] = {"S2": 0, "S3": 0, "S4": 0}
            entry["delivered_id"] = fid5
            entry["delivered_path"] = receipt["delivered_path"]
            entry["last_owner"] = "NONE"
            entry["last_summary"] = f"终审通过并原子交付 -> {fid5} ({char_s:.2f}/{story_s:.2f}/{cam_s:.2f})：{summary}"
            entry["last_issues"] = []
            entry["last_fix_suggestions"] = []

            qa_report = {
                "scene_id": sid,
                "gate": "GATE2_FINAL",
                "verdict": "FINAL_PASS",
                "owner": "NONE",
                "scores": scores,
                "summary": summary,
                "issues": issues,
                "fix_suggestions": fixes,
                "hard_checks": hard,
                "delivery_receipt": receipt,
                "vision_model": used_model,
                "borderline": borderline,
                "reviewed_at": now_iso(),
            }
            atomic_write_json(scene_dir / "qa_report.json", qa_report)
            new_st = _update_scene_status(
                scene_dir,
                status_data,
                "DELIVERED",
                {
                    "delivered_id": fid5,
                    "delivered_path": receipt["delivered_path"],
                    "delivered_at": receipt["delivered_at"],
                    "final_scores": {
                        "character_style": char_s,
                        "story_motion": story_s,
                        "camera_composition": cam_s,
                    },
                },
            )
            entry["state"] = new_st["state"]
            entry["updated_at"] = new_st["updated_at"]
            entry["history"].append(
                {
                    "time": now_iso(),
                    "gate": "GATE2_FINAL",
                    "verdict": "DELIVERED",
                    "delivered_id": fid5,
                    "scores": [char_s, story_s, cam_s],
                }
            )
            log(f"[Gate 2] DELIVERED {sid} -> {fid5} ({receipt['delivered_path']})")
            emit_event(
                "DELIVERED",
                {
                    "scene_id": sid,
                    "delivered_id": fid5,
                    "delivered_path": receipt["delivered_path"],
                    "scores": [char_s, story_s, cam_s],
                },
            )
            save_review_state(state)
            return

        # Precision attribution (never blanket rebuild)
        if stage_crit:
            owner, target_state = "S2", "STAGE_REWORK"
        elif char_s < FINAL_DIM_THRESHOLD or story_s < FINAL_DIM_THRESHOLD:
            owner, target_state = "S3", "ANIM_REWORK"
        elif cam_s < FINAL_DIM_THRESHOLD:
            owner, target_state = "S4", "CAM_REWORK"
        elif llm_owner in ("S2", "S3", "S4"):
            owner = llm_owner
            target_state = {"S2": "STAGE_REWORK", "S3": "ANIM_REWORK", "S4": "CAM_REWORK"}[owner]
        else:
            owner, target_state = "S4", "CAM_REWORK"

        all_issues = issues or [
            f"终审未达标 (角色={char_s:.2f}, 剧情={story_s:.2f}, 机位={cam_s:.2f}, 均需≥{FINAL_DIM_THRESHOLD})"
        ]
        all_fixes = fixes or [f"请 {owner} 针对上述扣分项精准修复后重新提交"]
        _apply_rework_decision(
            scene_dir=scene_dir,
            status_data=status_data,
            entry=entry,
            gate="GATE2_FINAL",
            owner=owner,
            target_rework_state=target_state,
            scores=scores,
            summary=summary or f"终审打回 {owner} ({char_s:.2f}/{story_s:.2f}/{cam_s:.2f})",
            issues=all_issues,
            fix_suggestions=all_fixes,
            hard_checks=hard,
            vision_model=used_model,
            borderline=borderline,
        )
        save_review_state(state)


def _apply_rework_decision(
    scene_dir: pathlib.Path,
    status_data: dict[str, Any],
    entry: dict[str, Any],
    gate: str,
    owner: str,
    target_rework_state: str,
    scores: dict[str, Any],
    summary: str,
    issues: list[str],
    fix_suggestions: list[str],
    hard_checks: dict[str, Any],
    vision_model: str,
    borderline: bool,
) -> None:
    sid = scene_dir.name
    entry.setdefault("rework_counts", {"S2": 0, "S3": 0, "S4": 0})
    entry.setdefault("consecutive_reworks", {"S2": 0, "S3": 0, "S4": 0})

    entry["rework_counts"][owner] = int(entry["rework_counts"].get(owner, 0)) + 1
    entry["consecutive_reworks"][owner] = int(entry["consecutive_reworks"].get(owner, 0)) + 1
    consec = entry["consecutive_reworks"][owner]

    escalate = consec > MAX_CONSECUTIVE_REWORKS
    final_state = "NEEDS_HUMAN" if escalate else target_rework_state
    verdict = "NEEDS_HUMAN" if escalate else target_rework_state

    if escalate:
        reason = f"阶段 {gate} 责任方 {owner} 连续打回已达 {consec} 次（超过 {MAX_CONSECUTIVE_REWORKS} 次上限），停止自动循环等待人工介入。"
        entry["human_escalation_reason"] = reason
        summary = f"[需人工介入] {reason} 最新问题：{summary}"

    qa_report = {
        "scene_id": sid,
        "gate": gate,
        "verdict": verdict,
        "owner": "HUMAN" if escalate else owner,
        "original_owner": owner,
        "rework_round": consec,
        "scores": scores,
        "summary": summary,
        "issues": issues,
        "fix_suggestions": fix_suggestions,
        "hard_checks": hard_checks,
        "vision_model": vision_model,
        "borderline": borderline,
        "reviewed_at": now_iso(),
    }
    atomic_write_json(scene_dir / "qa_report.json", qa_report)
    new_st = _update_scene_status(
        scene_dir,
        status_data,
        final_state,
        {"last_qa_owner": "HUMAN" if escalate else owner, "last_rework_round": consec},
    )

    entry["state"] = new_st["state"]
    entry["updated_at"] = new_st["updated_at"]
    entry["last_owner"] = "HUMAN" if escalate else owner
    entry["last_summary"] = summary
    entry["last_issues"] = issues
    entry["last_fix_suggestions"] = fix_suggestions
    entry["history"].append(
        {
            "time": now_iso(),
            "gate": gate,
            "verdict": verdict,
            "owner": owner,
            "round": consec,
            "summary": summary[:120],
        }
    )

    if escalate:
        log(f"[{gate}] ESCALATE {sid} -> NEEDS_HUMAN (owner={owner}, consec={consec})")
        emit_event(
            "NEEDS_HUMAN",
            {"scene_id": sid, "gate": gate, "owner": owner, "round": consec, "issues": issues[:5]},
        )
    else:
        log(f"[{gate}] REWORK {sid} -> {final_state} (owner={owner}, round={consec})")
        emit_event(
            final_state,
            {"scene_id": sid, "gate": gate, "owner": owner, "round": consec, "summary": summary[:120]},
        )


def poll_once(state: dict[str, Any]) -> bool:
    """Run one scan cycle across StylizedAnim/*/status.json. Returns False if halted by disk guard."""
    free_gb = get_disk_free_gb()
    if free_gb < MIN_FREE_GB:
        alert = f"C 盘剩余空间仅 {free_gb:.2f} GB (< {MIN_FREE_GB:.0f} GB)，窗口 S5 已立即停机保护！"
        state["meta"]["daemon_status"] = "DISK_LOW_HALT"
        state["meta"]["alert"] = alert
        save_review_state(state)
        log(f"[ALERT] {alert}")
        emit_event("DISK_LOW_HALT", {"free_gb": round(free_gb, 2)})
        return False

    state["meta"]["daemon_status"] = "RUNNING"
    state["meta"]["alert"] = None

    if not STYLIZED_ROOT.is_dir():
        STYLIZED_ROOT.mkdir(parents=True, exist_ok=True)

    changed = False
    scene_dirs = sorted(
        p for p in STYLIZED_ROOT.iterdir() if p.is_dir() and not p.name.startswith("_")
    )

    gate1_jobs: list[tuple[pathlib.Path, dict[str, Any]]] = []
    gate2_jobs: list[tuple[pathlib.Path, dict[str, Any]]] = []

    for sdir in scene_dirs:
        st_path = sdir / "status.json"
        st_data = read_json_safe(st_path)
        bible = read_json_safe(sdir / "scene_bible.json")
        if st_data is None:
            # Scene folder exists (e.g. S1 writing scene_bible.json) — register placeholder for board visibility
            if sdir.name not in state["scenes"]:
                _ensure_scene_entry(state, sdir, {"state": "INIT"}, bible)
                changed = True
            continue

        prev_state = state["scenes"].get(sdir.name, {}).get("state")
        _ensure_scene_entry(state, sdir, st_data, bible)
        cur_state = str(st_data.get("state", "")).upper()
        if prev_state != cur_state:
            changed = True

        if cur_state == "STAGE_READY":
            gate1_jobs.append((sdir, st_data))

        elif cur_state == "CAMS_READY":
            gate2_jobs.append((sdir, st_data))

    if gate1_jobs:
        max_w1 = min(GATE1_MAX_WORKERS, len(gate1_jobs))
        log(f"[Gate 1] Dispatching {len(gate1_jobs)} STAGE_READY scenes concurrently (workers={max_w1}, fast={GATE1_FAST_PASSTHROUGH})")

        def _run_g1(item: tuple[pathlib.Path, dict[str, Any]]) -> None:
            sd, sdata = item
            try:
                review_gate1_stage(sd, sdata, state)
            except Exception as exc:
                log(f"[ERROR] Gate 1 exception on {sd.name}: {exc}")
                emit_event("GATE1_ERROR", {"scene_id": sd.name, "error": str(exc)})

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_w1) as pool:
            list(pool.map(_run_g1, gate1_jobs))
        changed = True

    if gate2_jobs:
        halted_disk = False
        max_w = min(GATE2_MAX_WORKERS, len(gate2_jobs))
        log(f"[Gate 2] Dispatching {len(gate2_jobs)} CAMS_READY scenes concurrently (workers={max_w})")

        def _run_g2(item: tuple[pathlib.Path, dict[str, Any]]) -> str | None:
            sd, sdata = item
            try:
                review_gate2_final(sd, sdata, state)
                return None
            except adel.DiskSpaceLowError as exc:
                return f"DISK:{exc}"
            except Exception as exc:
                log(f"[ERROR] Gate 2 exception on {sd.name}: {exc}")
                emit_event("GATE2_ERROR", {"scene_id": sd.name, "error": str(exc)})
                return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_w) as pool:
            for res in pool.map(_run_g2, gate2_jobs):
                changed = True
                if res and res.startswith("DISK:"):
                    err_msg = res[5:]
                    with _STATE_LOCK:
                        state["meta"]["daemon_status"] = "DISK_LOW_HALT"
                        state["meta"]["alert"] = err_msg
                        save_review_state(state)
                    emit_event("DISK_LOW_HALT", {"error": err_msg})
                    halted_disk = True
        if halted_disk:
            return False

    # Always refresh board on first tick or whenever state changed
    if changed or not (REGISTRY_DIR / "review_board.md").is_file() or not (REGISTRY_DIR / "stylized_review.html").is_file():
        save_review_state(state)
    else:
        # Periodically update heartbeat metadata
        state["meta"]["last_poll_at"] = now_iso()
        state["meta"]["disk_free_gb"] = round(free_gb, 2)
        atomic_write_json(STATE_FILE, state)

    return True


def main() -> int:
    global GATE1_FAST_PASSTHROUGH, FINAL_DIM_THRESHOLD, BORDERLINE_LOW, BORDERLINE_HIGH, GATE2_MAX_WORKERS
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Window S5 Resident QA Director Daemon")
    parser.add_argument("--interval", type=int, default=5, help="Polling interval in seconds (default 5)")
    parser.add_argument("--fast-stage-gate", action="store_true", help="Skip Gate 1 visual scoring (hard check only)")
    parser.add_argument("--final-threshold", type=float, default=8.5, help="Gate 2 per-dimension pass threshold (default 8.5)")
    parser.add_argument("--gate2-workers", type=int, default=4, help="Concurrent Gate 2 review threads (default 4)")
    parser.add_argument("--once", action="store_true", help="Run a single poll pass and exit")
    args = parser.parse_args()

    # Check before claiming work or changing the daemon's STOP / state files.
    sys.path.insert(0, str(REPO_ROOT))
    from blender_remote import review_config
    try:
        review_config()
    except ValueError as exc:
        parser.error(str(exc))

    GATE1_FAST_PASSTHROUGH = bool(args.fast_stage_gate)
    FINAL_DIM_THRESHOLD = args.final_threshold
    BORDERLINE_LOW = round(FINAL_DIM_THRESHOLD - 0.3, 2)
    BORDERLINE_HIGH = round(FINAL_DIM_THRESHOLD + 0.1, 2)
    GATE2_MAX_WORKERS = max(1, args.gate2_workers)

    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    if STOP_FILE.exists():
        STOP_FILE.unlink(missing_ok=True)

    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    state = load_review_state()
    state["meta"]["poll_interval_sec"] = args.interval
    state["meta"]["gate1_fast_passthrough"] = GATE1_FAST_PASSTHROUGH
    state["meta"]["final_dim_threshold"] = FINAL_DIM_THRESHOLD
    state["meta"]["gate2_max_workers"] = GATE2_MAX_WORKERS
    state["meta"]["pid"] = os.getpid()
    save_review_state(state)

    log(
        f"Window S5 QA Director started (pid={os.getpid()}, interval={args.interval}s, "
        f"gate1_fast={GATE1_FAST_PASSTHROUGH}, final_thr={FINAL_DIM_THRESHOLD}, g2_workers={GATE2_MAX_WORKERS}, "
        f"highwater={state['meta']['highwater_id']}, next_id={state['meta']['next_safe_id']})"
    )
    emit_event(
        "S5_READY",
        {
            "pid": os.getpid(),
            "interval_sec": args.interval,
            "disk_free_gb": state["meta"]["disk_free_gb"],
            "highwater_id": state["meta"]["highwater_id"],
            "next_safe_id": state["meta"]["next_safe_id"],
            "scenes_tracked": len(state["scenes"]),
        },
    )

    if args.once:
        ok = poll_once(state)
        return 0 if ok else 2

    try:
        while True:
            if STOP_FILE.exists():
                log("STOP_S5 file detected. Shutting down cleanly.")
                state["meta"]["daemon_status"] = "STOPPED"
                save_review_state(state)
                break
            ok = poll_once(state)
            if not ok:
                return 2
            time.sleep(args.interval)
    except KeyboardInterrupt:
        log("Interrupted by user. Shutting down cleanly.")
        state["meta"]["daemon_status"] = "STOPPED"
        save_review_state(state)
    finally:
        if PID_FILE.is_file() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_FILE.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
