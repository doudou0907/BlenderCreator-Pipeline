#!/usr/bin/env python3
"""Render StylizedAnim/_registry/review_board.md and stylized_review.html from review_state.json."""

from __future__ import annotations

import html
import json
import os
import pathlib
from datetime import datetime, timezone, timedelta
from typing import Any

import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from src.config.paths import get_workspace_root

WORKSPACE_ROOT = get_workspace_root()
STYLIZED_ROOT = WORKSPACE_ROOT / "StylizedAnim"
REGISTRY_DIR = STYLIZED_ROOT / "_registry"
STATE_FILE = REGISTRY_DIR / "review_state.json"
BOARD_MD = REGISTRY_DIR / "review_board.md"
BOARD_HTML = REGISTRY_DIR / "stylized_review.html"
TZ_CN = timezone(timedelta(hours=8))


def now_str() -> str:
    return datetime.now(TZ_CN).strftime("%Y-%m-%d %H:%M:%S +08:00")


def _atomic_write_text(path: pathlib.Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def _fmt_score(val: Any) -> str:
    if isinstance(val, (int, float)):
        return f"{val:.2f}"
    return "-"


def _file_rel_with_bust(scene_id: str, filename: str) -> str | None:
    for rel_sub in (filename, f"previews/{filename}"):
        p = STYLIZED_ROOT / scene_id / rel_sub
        if p.is_file():
            mtime = int(p.stat().st_mtime)
            return f"../{scene_id}/{rel_sub}?v={mtime}"
    return None


def _state_badge_class(state: str) -> str:
    s = (state or "").upper()
    if s in ("DELIVERED", "FINAL_PASS"):
        return "badge-delivered"
    if s in ("STAGE_PASS",):
        return "badge-pass"
    if s in ("STAGE_READY", "CAMS_READY"):
        return "badge-ready"
    if "REWORK" in s:
        return "badge-rework"
    if s == "NEEDS_HUMAN":
        return "badge-human"
    return "badge-wip"


def render_markdown(state: dict[str, Any]) -> str:
    scenes: dict[str, dict[str, Any]] = state.get("scenes", {})
    meta = state.get("meta", {})

    counts = {
        "total": len(scenes),
        "delivered": 0,
        "stage_pass": 0,
        "pending_qa": 0,
        "rework": 0,
        "needs_human": 0,
        "wip": 0,
    }
    for sc in scenes.values():
        st = str(sc.get("state", "UNKNOWN")).upper()
        if st in ("DELIVERED", "FINAL_PASS"):
            counts["delivered"] += 1
        elif st == "STAGE_PASS":
            counts["stage_pass"] += 1
        elif st in ("STAGE_READY", "CAMS_READY"):
            counts["pending_qa"] += 1
        elif "REWORK" in st:
            counts["rework"] += 1
        elif st == "NEEDS_HUMAN":
            counts["needs_human"] += 1
        else:
            counts["wip"] += 1

    lines: list[str] = [
        "# StylizedAnim 窗口 S5 品控与交付总览表 (`review_board.md`)",
        "",
        f"- **更新时间**: `{now_str()}`",
        f"- **守护状态**: `{meta.get('daemon_status', 'RUNNING')}` | **C 盘剩余**: `{meta.get('disk_free_gb', '-')}` GB (停机阈值 50 GB)",
        f"- **防撞号高水位**: 当前最大已占编号 `{meta.get('highwater_id', '-')}` → 下一可用 5 位号 `{meta.get('next_safe_id', '-')}`",
        f"- **进度统计**: 总场景 `{counts['total']}` | 已交付 `{counts['delivered']}` | 一审通过 `{counts['stage_pass']}` | 待审 `{counts['pending_qa']}` | 返修中 `{counts['rework']}` | 需人工介入 `{counts['needs_human']}` | 规划/制作中 `{counts['wip']}`",
        "",
    ]

    if meta.get("alert"):
        lines.extend([
            f"> **⚠️ 系统告警**: {meta['alert']}",
            "",
        ])

    lines.extend([
        "| 场景 ID | 中文标题 | 当前状态 | 舞台一审分 | 终审 (角色/剧情/机位) | 返修轮次 (S2/S3/S4) | 交付编号 | 卡点责任方 / 备注 | 更新时间 |",
        "|---|---|---|---:|---|---|---:|---|---|",
    ])

    for sid in sorted(scenes.keys()):
        sc = scenes[sid]
        title = sc.get("title_zh") or "-"
        st = sc.get("state") or "UNKNOWN"
        s_rev = sc.get("stage_review") or {}
        f_rev = sc.get("final_review") or {}
        s_score = _fmt_score(s_rev.get("overall_score"))
        if s_rev.get("borderline"):
            s_score += " ⚠️边界"

        if f_rev:
            f_scores = f"{_fmt_score(f_rev.get('character_style_score'))} / {_fmt_score(f_rev.get('story_motion_score'))} / {_fmt_score(f_rev.get('camera_composition_score'))}"
            if f_rev.get("borderline"):
                f_scores += " ⚠️边界"
        else:
            f_scores = "-"

        rw = sc.get("rework_counts") or {}
        rw_str = f"{rw.get('S2', 0)} / {rw.get('S3', 0)} / {rw.get('S4', 0)}"
        deliv = sc.get("delivered_id") or "-"
        owner = sc.get("last_owner") or "-"
        note = sc.get("last_summary") or "-"
        note_clean = str(note).replace("|", "/").replace("\n", " ")[:72]
        if owner not in ("-", "NONE", ""):
            remark = f"[{owner}] {note_clean}"
        else:
            remark = note_clean
        upd = sc.get("updated_at") or "-"
        lines.append(
            f"| `{sid}` | {title} | `{st}` | {s_score} | {f_scores} | {rw_str} | `{deliv}` | {remark} | {upd} |"
        )

    if not scenes:
        lines.append("| *(暂无场景)* | - | - | - | - | - | - | 等待 S1 写入场景 | - |")

    # Needs human section
    human_items = [sc for sc in scenes.values() if str(sc.get("state", "")).upper() == "NEEDS_HUMAN"]
    if human_items:
        lines.extend(["", "## 🚨 需要人工介入 (`NEEDS_HUMAN`)", ""])
        for sc in human_items:
            lines.append(f"### `{sc['scene_id']}` — {sc.get('title_zh', '')}")
            lines.append(f"- **原因**: {sc.get('human_escalation_reason', '连续打回超过 3 次')}")
            for iss in sc.get("last_issues", []):
                lines.append(f"  - {iss}")
            lines.append("")

    return "\n".join(lines) + "\n"


def render_html(state: dict[str, Any]) -> str:
    scenes: dict[str, dict[str, Any]] = state.get("scenes", {})
    meta = state.get("meta", {})

    total = len(scenes)
    delivered = sum(1 for sc in scenes.values() if str(sc.get("state", "")).upper() in ("DELIVERED", "FINAL_PASS"))
    stage_pass = sum(1 for sc in scenes.values() if str(sc.get("state", "")).upper() == "STAGE_PASS")
    rework = sum(1 for sc in scenes.values() if "REWORK" in str(sc.get("state", "")).upper())
    human = sum(1 for sc in scenes.values() if str(sc.get("state", "")).upper() == "NEEDS_HUMAN")

    cards_html: list[str] = []
    for sid in sorted(scenes.keys()):
        sc = scenes[sid]
        st = str(sc.get("state", "UNKNOWN")).upper()
        badge_cls = _state_badge_class(st)
        title = html.escape(str(sc.get("title_zh") or sid))
        biome = html.escape(str(sc.get("biome") or ""))
        hero = html.escape(str(sc.get("hero") or ""))
        deliv_id = sc.get("delivered_id")
        s_rev = sc.get("stage_review") or {}
        f_rev = sc.get("final_review") or {}
        rw = sc.get("rework_counts") or {}
        issues = sc.get("last_issues") or []
        fixes = sc.get("last_fix_suggestions") or []
        summary = html.escape(str(sc.get("last_summary") or "等待进入品控门禁"))
        owner = html.escape(str(sc.get("last_owner") or "NONE"))
        upd = html.escape(str(sc.get("updated_at") or "-"))

        stage_img = _file_rel_with_bust(sid, "Stage_Preview.png")
        anim_strip = _file_rel_with_bust(sid, "Anim_Keyframe_Strip.png")
        timeline_img = _file_rel_with_bust(sid, "Timeline_2x2_6beats.jpg")
        video_mp4 = _file_rel_with_bust(sid, "Preview_2x2.mp4")

        filter_group = "wip"
        if st in ("DELIVERED", "FINAL_PASS"):
            filter_group = "delivered"
        elif st == "NEEDS_HUMAN":
            filter_group = "human"
        elif "REWORK" in st:
            filter_group = "rework"
        elif st in ("STAGE_READY", "CAMS_READY"):
            filter_group = "ready"
        elif st == "STAGE_PASS":
            filter_group = "pass"

        deliv_pill = (
            f'<span class="pill pill-deliv">交付号 {html.escape(str(deliv_id))}</span>'
            if deliv_id
            else ""
        )
        borderline_pill = (
            '<span class="pill pill-warn">边界复核</span>'
            if (s_rev.get("borderline") or f_rev.get("borderline"))
            else ""
        )

        media_blocks: list[str] = []
        if stage_img:
            media_blocks.append(
                f'<div class="media-box">'
                f'<div class="media-label">S2 · 舞台图 (`Stage_Preview.png`)</div>'
                f'<img src="{html.escape(stage_img)}" loading="lazy" onclick="openLightbox(this.src, \'{html.escape(sid)} Stage Preview\')" />'
                f'</div>'
            )
        else:
            media_blocks.append('<div class="media-box media-empty">舞台图尚未生成</div>')

        if anim_strip:
            media_blocks.append(
                f'<div class="media-box">'
                f'<div class="media-label">S3 · 主角与 6 拍剧情图 (`Anim_Keyframe_Strip.png`)</div>'
                f'<img src="{html.escape(anim_strip)}" loading="lazy" onclick="openLightbox(this.src, \'{html.escape(sid)} Hero & 6-Beat Anim Strip\')" />'
                f'</div>'
            )
        else:
            media_blocks.append('<div class="media-box media-empty">主角与 6 拍剧情图尚未生成</div>')

        if timeline_img:
            media_blocks.append(
                f'<div class="media-box">'
                f'<div class="media-label">S4 · 6 拍 2×2 四机位拼图 (`Timeline_2x2_6beats.jpg`)</div>'
                f'<img src="{html.escape(timeline_img)}" loading="lazy" onclick="openLightbox(this.src, \'{html.escape(sid)} Timeline 6 Beats\')" />'
                f'</div>'
            )
        else:
            media_blocks.append('<div class="media-box media-empty">6 拍 2×2 拼图尚未生成</div>')

        if video_mp4:
            media_blocks.append(
                f'<div class="media-box">'
                f'<div class="media-label">门禁 2 · 动态 2×2 视频 (`Preview_2x2.mp4`)</div>'
                f'<video src="{html.escape(video_mp4)}" controls loop muted playsinline preload="metadata"></video>'
                f'</div>'
            )
        else:
            media_blocks.append('<div class="media-box media-empty">2×2 动态视频尚未生成</div>')

        issues_html = ""
        if issues or fixes:
            iss_li = "".join(f"<li>{html.escape(str(x))}</li>" for x in issues[:6])
            fix_li = "".join(f"<li>{html.escape(str(x))}</li>" for x in fixes[:6])
            issues_html = (
                f'<div class="qa-details">'
                f'<div><strong>责任方:</strong> <code>{owner}</code> · <strong>摘要:</strong> {summary}</div>'
                + (f'<div><strong>问题清单:</strong><ul>{iss_li}</ul></div>' if iss_li else "")
                + (f'<div><strong>返修建议:</strong><ul>{fix_li}</ul></div>' if fix_li else "")
                + '</div>'
            )
        else:
            issues_html = f'<div class="qa-details"><strong>最新记录:</strong> {summary}</div>'

        cards_html.append(f"""
        <section class="card" data-group="{filter_group}">
          <div class="card-head">
            <div>
              <div class="scene-id">{html.escape(sid)} <span class="scene-title">{title}</span></div>
              <div class="scene-sub">{biome}{(' · ' + hero) if hero else ''}</div>
            </div>
            <div class="badges">
              {deliv_pill}
              {borderline_pill}
              <span class="badge {badge_cls}">{html.escape(st)}</span>
            </div>
          </div>
          <div class="metrics">
            <div class="metric"><span>舞台综合分 (≥8.4)</span><b>{_fmt_score(s_rev.get('overall_score'))}</b></div>
            <div class="metric"><span>角色与风格 (≥8.5)</span><b>{_fmt_score(f_rev.get('character_style_score'))}</b></div>
            <div class="metric"><span>剧情与动效 (≥8.5)</span><b>{_fmt_score(f_rev.get('story_motion_score'))}</b></div>
            <div class="metric"><span>4机位构图 (≥8.5)</span><b>{_fmt_score(f_rev.get('camera_composition_score'))}</b></div>
            <div class="metric"><span>返修轮次 S2/S3/S4</span><b>{rw.get('S2',0)} / {rw.get('S3',0)} / {rw.get('S4',0)}</b></div>
            <div class="metric"><span>更新时间</span><b class="small">{upd}</b></div>
          </div>
          <div class="media-grid">
            {''.join(media_blocks)}
          </div>
          {issues_html}
        </section>
        """)

    alert_banner = ""
    if meta.get("alert"):
        alert_banner = f'<div class="alert-banner">⚠️ 系统告警：{html.escape(str(meta["alert"]))}</div>'

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>StylizedAnim S5 动态品控与交付审片展板</title>
  <style>
    :root {{
      --bg: #0f131a;
      --panel: #171d28;
      --border: #273244;
      --text: #e8eef8;
      --muted: #8ea0ba;
      --accent: #56cfe1;
      --green: #38d39f;
      --amber: #f5b942;
      --red: #ff6b7a;
      --purple: #a78bfa;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 24px;
      background: var(--bg); color: var(--text);
      font-family: "Segoe UI", "Microsoft YaHei", system-ui, sans-serif;
    }}
    header {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      gap: 16px; margin-bottom: 18px; padding-bottom: 16px; border-bottom: 1px solid var(--border);
    }}
    h1 {{ margin: 0; font-size: 22px; letter-spacing: 0.3px; }}
    .submeta {{ color: var(--muted); font-size: 13px; margin-top: 6px; }}
    .kpis {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .kpi {{
      background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
      padding: 8px 14px; min-width: 105px; text-align: center;
    }}
    .kpi span {{ display: block; font-size: 11px; color: var(--muted); }}
    .kpi b {{ font-size: 18px; color: var(--text); }}
    .alert-banner {{
      background: #471c24; border: 1px solid var(--red); color: #ffd6db;
      padding: 12px 16px; border-radius: 10px; margin-bottom: 16px; font-weight: 600;
    }}
    .filters {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }}
    .filters button {{
      background: var(--panel); color: var(--text); border: 1px solid var(--border);
      padding: 6px 14px; border-radius: 20px; cursor: pointer; font-size: 13px;
    }}
    .filters button.active {{ background: var(--accent); color: #08121a; border-color: var(--accent); font-weight: 700; }}
    .card {{
      background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
      padding: 16px; margin-bottom: 18px;
    }}
    .card-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }}
    .scene-id {{ font-size: 16px; font-weight: 700; color: var(--accent); }}
    .scene-title {{ color: var(--text); font-weight: 600; margin-left: 8px; }}
    .scene-sub {{ font-size: 13px; color: var(--muted); margin-top: 4px; }}
    .badges {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
    .badge, .pill {{
      padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700;
    }}
    .badge-delivered {{ background: rgba(56,211,159,0.18); color: var(--green); border: 1px solid var(--green); }}
    .badge-pass {{ background: rgba(86,207,225,0.18); color: var(--accent); border: 1px solid var(--accent); }}
    .badge-ready {{ background: rgba(167,139,250,0.18); color: var(--purple); border: 1px solid var(--purple); }}
    .badge-rework {{ background: rgba(245,185,66,0.18); color: var(--amber); border: 1px solid var(--amber); }}
    .badge-human {{ background: rgba(255,107,122,0.22); color: var(--red); border: 1px solid var(--red); }}
    .badge-wip {{ background: rgba(142,160,186,0.15); color: var(--muted); border: 1px solid var(--border); }}
    .pill-deliv {{ background: #13382e; color: #7af0c4; border: 1px solid #2b8a6b; }}
    .pill-warn {{ background: #3b2d12; color: #ffd479; border: 1px solid var(--amber); }}
    .metrics {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 8px; margin: 12px 0;
    }}
    .metric {{
      background: #111620; border: 1px solid #222c3c; border-radius: 8px; padding: 8px 10px;
    }}
    .metric span {{ display: block; font-size: 11px; color: var(--muted); }}
    .metric b {{ font-size: 15px; color: var(--text); }}
    .metric b.small {{ font-size: 12px; font-weight: 500; }}
    .media-grid {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 12px; margin-top: 10px;
    }}
    .media-box {{
      background: #0d1118; border: 1px solid #242f40; border-radius: 10px; overflow: hidden;
      display: flex; flex-direction: column;
    }}
    .media-label {{ font-size: 12px; color: var(--muted); padding: 7px 10px; border-bottom: 1px solid #1d2635; }}
    .media-box img, .media-box video {{
      width: 100%; max-height: 280px; object-fit: contain; background: #07090d; cursor: zoom-in;
    }}
    .media-empty {{
      min-height: 120px; align-items: center; justify-content: center; color: #5c6c84; font-size: 13px;
    }}
    .qa-details {{
      margin-top: 12px; padding: 10px 12px; background: #111620; border-radius: 8px;
      border: 1px solid #222c3c; font-size: 13px; line-height: 1.5;
    }}
    .qa-details ul {{ margin: 4px 0 6px 20px; padding: 0; }}
    #lightbox {{
      display: none; position: fixed; inset: 0; background: rgba(5,8,13,0.92);
      z-index: 9999; align-items: center; justify-content: center; flex-direction: column; padding: 20px;
    }}
    #lightbox img {{ max-width: 95vw; max-height: 86vh; border-radius: 8px; border: 1px solid var(--border); }}
    #lightbox-cap {{ color: var(--text); margin-top: 10px; font-size: 14px; }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>StylizedAnim 窗口 S5 · 风格化动态品控与交付审片展板</h1>
      <div class="submeta">
        更新: {html.escape(now_str())} · C 盘剩余: <b>{html.escape(str(meta.get('disk_free_gb', '-')))} GB</b> ·
        下一防撞交付号: <b>{html.escape(str(meta.get('next_safe_id', '-')))}</b> ·
        状态: <b>{html.escape(str(meta.get('daemon_status', 'RUNNING')))}</b>
      </div>
    </div>
    <div class="kpis">
      <div class="kpi"><span>总场景</span><b>{total}</b></div>
      <div class="kpi"><span>已交付</span><b style="color:var(--green)">{delivered}</b></div>
      <div class="kpi"><span>舞台通过</span><b style="color:var(--accent)">{stage_pass}</b></div>
      <div class="kpi"><span>返修中</span><b style="color:var(--amber)">{rework}</b></div>
      <div class="kpi"><span>需人工</span><b style="color:var(--red)">{human}</b></div>
    </div>
  </header>
  {alert_banner}
  <div class="filters">
    <button class="active" onclick="filterCards('all', this)">全部 ({total})</button>
    <button onclick="filterCards('delivered', this)">已交付 ({delivered})</button>
    <button onclick="filterCards('pass', this)">一审通过 ({stage_pass})</button>
    <button onclick="filterCards('rework', this)">返修中 ({rework})</button>
    <button onclick="filterCards('human', this)">需人工 ({human})</button>
    <button onclick="filterCards('wip', this)">制作中</button>
  </div>
  <main id="cards">
    {''.join(cards_html) if cards_html else '<div class="card">暂无场景，等待 S1~S4 产出...</div>'}
  </main>
  <div id="lightbox" onclick="this.style.display='none'">
    <img id="lightbox-img" src="" />
    <div id="lightbox-cap"></div>
  </div>
  <script>
    function openLightbox(src, cap) {{
      document.getElementById('lightbox-img').src = src;
      document.getElementById('lightbox-cap').textContent = cap;
      document.getElementById('lightbox').style.display = 'flex';
    }}
    function filterCards(group, btn) {{
      document.querySelectorAll('.filters button').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('.card').forEach(c => {{
        c.style.display = (group === 'all' || c.dataset.group === group) ? '' : 'none';
      }});
    }}
  </script>
</body>
</html>
"""


def rebuild_boards(state: dict[str, Any] | None = None) -> None:
    if state is None:
        if STATE_FILE.is_file():
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        else:
            state = {"meta": {}, "scenes": {}}
    _atomic_write_text(BOARD_MD, render_markdown(state))
    _atomic_write_text(BOARD_HTML, render_html(state))


if __name__ == "__main__":
    rebuild_boards()
    print(f"Rebuilt {BOARD_MD} and {BOARD_HTML}")
