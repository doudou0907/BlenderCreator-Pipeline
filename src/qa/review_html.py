"""Stitch Cam01..Cam04 sheets and rebuild the review board.

After verifying a migrated group and before clearing staging, run:
    python tools/update_review_html.py eevee 00047 <converted_group_directory>
This publishes only a thumbnail and HTML, without touching the delivery ledger.
"""

import csv
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.config.paths import get_workspace_root, get_blender_exe

ROOT = get_workspace_root()
STATE_JSON = ROOT / "tools" / "cam_pipeline_state.json"
AESTHETIC_JSON = ROOT / "BlenderCreator" / "AESTHETIC_REVIEW_STATE.json"
CSV_PATH = ROOT / "文件夹对照表.csv"
HTML_PATH = ROOT / "review_index.html"
PREVIEW_ROOT = ROOT / "_cam_previews"
EEVEE_ROOT = ROOT / "_eevee_previews"
BLENDER = get_blender_exe()


def get_font(size=16):
    for cand in [
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ]:
        if os.path.exists(cand):
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                pass
    return ImageFont.load_default()


def make_contact_sheets(folder_id: str, scene_name: str):
    """Build per-Cam 4x3 contact sheets (4 shots x start/mid/end) and a master 4x4 overview sheet."""
    pdir = PREVIEW_ROOT / folder_id
    summary_file = pdir / "build_summary.json"
    if not summary_file.exists():
        return {}
    summary = json.loads(summary_file.read_text(encoding="utf-8"))
    font_hdr = get_font(18)
    font_lbl = get_font(13)

    sheets = {}
    master_tiles = []  # 4 rows (Cam01..04) x 4 cols (Shot1..4 mid frame)

    def _resolve_frame(raw_path: str) -> Path:
        fp = Path(raw_path)
        if fp.exists():
            return fp
        rel = pdir / fp.parent.name / fp.name
        return rel if rel.exists() else fp

    for v in summary["variants"]:
        cam_name = v["cam"]
        rows = v.get("rendered", [])
        if not rows:
            continue
        sample_img = Image.open(_resolve_frame(rows[0]["frames"][0]["path"]))
        tw, th = sample_img.size
        sample_img.close()

        pad = 10
        hdr_h = 36
        lbl_h = 24
        is_one_take = (len(rows) == 1 and len(rows[0].get("frames", [])) >= 4)

        if is_one_take:
            row = rows[0]
            frames = row["frames"]
            cols = 4
            n_rows = (len(frames) + cols - 1) // cols
            grid_w = pad + cols * (tw + pad)
            grid_h = hdr_h + lbl_h + n_rows * (th + pad) + pad
            canvas = Image.new("RGB", (grid_w, grid_h), (18, 20, 26))
            draw = ImageDraw.Draw(canvas)
            cuts_str = f"0-Cut One-Take f{row['start']}–f{row['stop']}"
            draw.text(
                (pad, 8),
                f"{folder_id}  |  {scene_name}  |  {cam_name}  ({cuts_str})",
                fill=(235, 240, 250),
                font=font_hdr,
            )
            shot_title = f"One-Take: {row['shot']}  [f{row['start']}–f{row['stop']}]"
            draw.text((pad, hdr_h + 3), shot_title, fill=(170, 205, 255), font=font_lbl)

            cam_mids = []
            pick_idxs = [0, len(frames) // 3, (2 * len(frames)) // 3, len(frames) - 1]
            for idx_f, fr in enumerate(frames):
                r_i, c_i = divmod(idx_f, cols)
                x0 = pad + c_i * (tw + pad)
                y0 = hdr_h + lbl_h + r_i * (th + pad)
                im = Image.open(_resolve_frame(fr["path"])).convert("RGB")
                if im.size != (tw, th):
                    im = im.resize((tw, th), Image.Resampling.LANCZOS)
                canvas.paste(im, (x0, y0))
                tag_txt = f"{fr['tag'].upper()} f{fr['frame']}"
                draw.rectangle([x0 + 6, y0 + 6, x0 + 110, y0 + 26], fill=(10, 12, 18))
                draw.text((x0 + 12, y0 + 8), tag_txt, fill=(245, 225, 140), font=font_lbl)
                if idx_f in pick_idxs:
                    cam_mids.append((f"{fr['tag'].upper()} f{fr['frame']} · {row['shot']}", fr["frame"], im.copy()))
                im.close()
        else:
            grid_w = pad + 3 * (tw + pad)
            grid_h = hdr_h + 4 * (lbl_h + th + pad) + pad
            canvas = Image.new("RGB", (grid_w, grid_h), (18, 20, 26))
            draw = ImageDraw.Draw(canvas)
            cuts_str = " / ".join(str(c) for c in v["cuts"][:-1])
            draw.text(
                (pad, 8),
                f"{folder_id}  |  {scene_name}  |  {cam_name}  (3 Cuts @ frames: {cuts_str})",
                fill=(235, 240, 250),
                font=font_hdr,
            )

            cam_mids = []
            for r_idx, row in enumerate(rows):
                y0 = hdr_h + r_idx * (lbl_h + th + pad)
                shot_title = f"Shot {r_idx+1}: {row['shot']}  [f{row['start']}–f{row['stop']}]"
                draw.text((pad, y0 + 3), shot_title, fill=(170, 205, 255), font=font_lbl)
                for c_idx, fr in enumerate(row["frames"]):
                    x0 = pad + c_idx * (tw + pad)
                    im = Image.open(_resolve_frame(fr["path"])).convert("RGB")
                    if im.size != (tw, th):
                        im = im.resize((tw, th), Image.Resampling.LANCZOS)
                    canvas.paste(im, (x0, y0 + lbl_h))
                    tag_txt = f"{fr['tag'].upper()} f{fr['frame']}"
                    draw.rectangle([x0 + 6, y0 + lbl_h + 6, x0 + 96, y0 + lbl_h + 26], fill=(10, 12, 18))
                    draw.text((x0 + 12, y0 + lbl_h + 8), tag_txt, fill=(245, 225, 140), font=font_lbl)
                    if fr["tag"] == "mid":
                        cam_mids.append((shot_title, fr["frame"], im.copy()))
                    im.close()
        out_sheet = pdir / f"{cam_name}_sheet.jpg"
        canvas.save(out_sheet, quality=90)
        sheets[cam_name] = str(out_sheet.relative_to(ROOT)).replace("\\", "/")
        master_tiles.append((cam_name, cuts_str, cam_mids))

    # Build 4x4 overview comparing Cam01..Cam04 (rows) x Shot 1..4 mid frames (cols)
    if len(master_tiles) == 4 and all(len(m[2]) == 4 for m in master_tiles):
        tw, th = master_tiles[0][2][0][2].size
        pad = 10
        hdr_h = 40
        lbl_h = 26
        grid_w = pad + 4 * (tw + pad)
        grid_h = hdr_h + 4 * (lbl_h + th + pad) + pad
        canvas = Image.new("RGB", (grid_w, grid_h), (15, 17, 22))
        draw = ImageDraw.Draw(canvas)
        draw.text(
            (pad, 10),
            f"{folder_id}  |  {scene_name}  —  Cam01–Cam04 Four-Variant Overview (Mid Frame of Each Shot)",
            fill=(245, 248, 255),
            font=font_hdr,
        )
        for r_idx, (cam_name, cuts_str, mids) in enumerate(master_tiles):
            y0 = hdr_h + r_idx * (lbl_h + th + pad)
            draw.text((pad, y0 + 4), f"{cam_name}  (cuts: {cuts_str})", fill=(130, 235, 195), font=font_lbl)
            for c_idx, (shot_title, fr, im) in enumerate(mids):
                x0 = pad + c_idx * (tw + pad)
                canvas.paste(im, (x0, y0 + lbl_h))
                draw.rectangle([x0 + 4, y0 + lbl_h + th - 26, x0 + tw - 4, y0 + lbl_h + th - 4], fill=(12, 14, 20))
                short_title = shot_title if len(shot_title) <= 46 else shot_title[:43] + "..."
                draw.text((x0 + 8, y0 + lbl_h + th - 23), short_title, fill=(235, 238, 245), font=font_lbl)
                im.close()
        out_overview = pdir / "Overview_4x4.jpg"
        canvas.save(out_overview, quality=91)
        sheets["overview"] = str(out_overview.relative_to(ROOT)).replace("\\", "/")

    return sheets


def update_csv(entries):
    """Append or update rows in the delivery index CSV without overwriting existing entries."""
    rows = []
    header = ["编号", "来源压缩包", "原文件夹名"]
    if CSV_PATH.exists():
        with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
            reader = list(csv.reader(f))
            if reader:
                header = reader[0]
                rows = reader[1:]

    by_id = {r[0]: r for r in rows if r}
    for folder_id, item in sorted(entries.items()):
        by_id[folder_id] = [folder_id, "BlenderCreator", item["scene"]]

    ordered = [by_id[k] for k in sorted(by_id.keys())]
    with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(header)
        writer.writerows(ordered)


def rel_url(path_str: str) -> str:
    if not path_str:
        return ""
    p = Path(path_str)
    if p.is_absolute():
        try:
            p = p.relative_to(ROOT)
        except ValueError:
            return "file:///" + str(p).replace("\\", "/")
    return str(p).replace("\\", "/")


def publish_eevee_preview(folder_id: str, group: Path):
    """Render once per completed migration, outside both the upload and cleanup trees."""
    if not re.fullmatch(r"[0-9]{5}", folder_id):
        raise ValueError("Expected a five-digit delivery ID")
    if group.name.isdigit() and group.name != folder_id:
        raise ValueError("Delivery ID does not match the numbered directory")
    for i in range(1, 5):
        if not (group / f"Cam{i:02d}.blend").is_file():
            raise FileNotFoundError(f"Incomplete group {folder_id}: Cam{i:02d}.blend missing")
    EEVEE_ROOT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=EEVEE_ROOT) as tmp:
        output = Path(tmp) / "preview.jpg"
        subprocess.run([
            str(BLENDER), "-b", "--factory-startup", "--disable-autoexec",
            str((group / "Cam01.blend").resolve()), "--python-exit-code", "1",
            "-P", str(Path(__file__).with_name("render_eevee_preview.py")), "--", str(output),
        ], check=True, timeout=300)
        with Image.open(output) as image:
            image.load()
            if image.format != "JPEG" or max(image.size) > 480:
                raise ValueError("Invalid EEVEE thumbnail")
        os.replace(output, EEVEE_ROOT / f"{folder_id}.jpg")


def eevee_gallery(entries):
    # A migration can have no Atelier entry at all (e.g. a BlenderKit set).
    pictures = {p.stem: p for p in EEVEE_ROOT.glob("*.jpg")
                if re.fullmatch(r"[0-9]{5}", p.stem) and p.is_file()}
    for fid, item in entries.items():
        if fid in pictures or not item.get("eevee_verified") or item.get("status") != "DONE":
            continue
        # Reuse the actual small EEVEE frame already rendered during Cam delivery.
        folder = PREVIEW_ROOT / fid
        try:
            report = json.loads((folder / "build_summary.json").read_text(encoding="utf-8"))
            if report.get("render_engine") not in {"BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"}:
                continue
            if not report.get("eevee", {}).get("inherit_mode", "").startswith("migrated_from_"):
                continue
            cam = next(v for v in report["variants"] if v["cam"] == "Cam01")
            mid = next(f for f in cam["rendered"][0]["frames"] if f["tag"] == "mid")
            path = folder / "Cam01" / Path(mid["path"]).name
            if path.is_file():
                pictures[fid] = path
        except (OSError, ValueError, KeyError, IndexError, StopIteration, TypeError):
            continue

    tiles = []
    for fid, path in sorted(pictures.items(), key=lambda pair: pair[1].stat().st_mtime_ns, reverse=True):
        name = html.escape(entries.get(fid, {}).get("scene", "").removesuffix("_Atelier"))
        src = html.escape(rel_url(str(path)))
        tiles.append(f"""
          <button type="button" class="eevee-tile" data-id="{fid}" data-scene="{name}"
                  onclick="const im=this.querySelector('img'); openLightbox(im.src, im.alt)">
            <img src="{src}" alt="{fid} · {name or 'EEVEE'} · Cam01" loading="lazy" />
            <span><b>{fid}</b> {name or 'Cam01'}</span>
          </button>""")
    return f"""
  <details id="eevee-previews" open>
    <summary>EEVEE 修改后预览 · <span id="eevee-count">{len(tiles)}</span> 组
      <small>每组一张 · Cam01 首镜中帧 · 最新在前</small>
    </summary>
    <div class="eevee-grid">{''.join(tiles)}</div>
    <div id="eevee-empty" class="subtitle" {('hidden' if tiles else '')}>暂无匹配的 EEVEE 预览</div>
  </details>"""


def generate_html():
    state = {"entries": {}}
    if STATE_JSON.exists():
        state = json.loads(STATE_JSON.read_text(encoding="utf-8"))
    entries = state.get("entries", {})

    aesthetic = {"scenes": {}, "policy": "", "updated_at": ""}
    if AESTHETIC_JSON.exists():
        aesthetic = json.loads(AESTHETIC_JSON.read_text(encoding="utf-8"))

    # Build cards HTML for completed numbered folders
    cards_html = []
    for folder_id in sorted(entries.keys()):
        item = entries[folder_id]
        scene = item["scene"]
        aes = aesthetic.get("scenes", {}).get(scene, {})
        preview_rel = rel_url(item.get("source_preview") or aes.get("preview_path", ""))
        sheets = item.get("sheets", {})
        overview_rel = sheets.get("overview", "")
        hero_s = item.get("hero_score", aes.get("hero_score", "-"))
        env_s = item.get("env_score", aes.get("env_score", "-"))
        total_s = item.get("score", aes.get("score", "-"))
        qa_note = item.get("vision_qa", "")
        notes = item.get("notes", aes.get("notes", ""))
        status = item.get("status", "DONE")
        updated = item.get("updated_at", "")
        res = item.get("resolution", "")

        is_one_take = (item.get("cut_mode") == "one_take_0_cuts")
        cam_tabs = []
        for c_i in range(1, 5):
            cname = f"Cam{c_i:02d}"
            s_rel = sheets.get(cname, "")
            if s_rel:
                sheet_lbl = f"{cname}（45s 一镜到底 × 8 节点帧）" if is_one_take else f"{cname}（4 镜头 × 首/中/尾）"
                cam_tabs.append(
                    f'<div class="sheet-card">'
                    f'<div class="sheet-title">{sheet_lbl}</div>'
                    f'<img src="{html.escape(s_rel)}" loading="lazy" onclick="openLightbox(this.src, \'{folder_id} {scene} {cname}\')" />'
                    f'</div>'
                )

        shots_rows = []
        for v in item.get("variants_meta", []):
            cuts_list = v.get("cuts", [])
            cuts_str = f"f{cuts_list[0]}–f{cuts_list[-1]-1} (0切镜)" if len(cuts_list) == 2 else " → ".join(f"f{c}" for c in cuts_list[:-1])
            s_list = " · ".join(f"<b>S{i+1}</b> {html.escape(s)}" for i, s in enumerate(v.get("shot_names", [])))
            shots_rows.append(
                f"<tr><td><code>{html.escape(v['cam'])}.blend</code></td>"
                f"<td><code>{cuts_str}</code></td>"
                f"<td>{s_list}</td></tr>"
            )

        status_cls = "badge-pass" if status == "DONE" else "badge-warn"
        render_eng = item.get("render_engine", "Cycles GPU")
        f_end = item.get("frame_end", 1080 if is_one_take else 480)
        fps_v = item.get("fps", 24)
        dur_s = int(round(f_end / max(1, fps_v)))
        cut_spec = "一镜到底(0切镜)" if is_one_take else "3切镜(4镜头)"
        overview_img_html = (
            f'<img src="{html.escape(overview_rel)}" loading="lazy" '
            f'onclick="openLightbox(this.src, \'{folder_id} {scene} Cam01-04总览\')" />'
            if overview_rel
            else '<div class="placeholder">暂无总览图</div>'
        )
        cards_html.append(f"""
        <section class="scene-card" id="folder-{folder_id}" data-id="{folder_id}" data-scene="{html.escape(scene)}">
          <div class="card-header">
            <div class="id-group">
              <span class="folder-num">{folder_id}</span>
              <div>
                <h2>{html.escape(scene)}</h2>
                <div class="meta-line">
                  目录: <code>{folder_id}/Cam01.blend ~ Cam04.blend</code> · 规格: <code>{fps_v}fps · {f_end}f ({dur_s}s) · {cut_spec} · {html.escape(str(res))} · {html.escape(str(render_eng))}</code> · 更新: {html.escape(updated)}
                </div>
              </div>
            </div>
            <div class="score-group">
              <span class="badge {status_cls}">{html.escape(status)}</span>
              <span class="score-pill">主体 <b>{hero_s}</b></span>
              <span class="score-pill">环境 <b>{env_s}</b></span>
              <span class="score-pill total">综合 <b>{total_s}</b></span>
            </div>
          </div>

          <div class="notes-box">
            <div><b>审美审批意见：</b>{html.escape(notes)}</div>
            {f'<div class="qa-line"><b>运镜抽帧 QA：</b>{html.escape(qa_note)}</div>' if qa_note else ''}
          </div>

          <div class="hero-grid">
            <div class="hero-box">
              <div class="box-label">审批母版原图（{html.escape(scene)}）</div>
              <img src="{html.escape(preview_rel)}" loading="lazy" onclick="openLightbox(this.src, '{folder_id} {scene} 审批原图')" />
            </div>
            <div class="hero-box wide">
              <div class="box-label">Cam01–Cam04 四版运镜总览（4×4 各镜头中帧对比）</div>
              {overview_img_html}
            </div>
          </div>

          <details class="details-block">
            <summary>展开查看 Cam01 ~ Cam04 逐镜首/中/尾拼图 & 切镜明细（共 16 段镜头）</summary>
            <table class="shot-table">
              <thead><tr><th>文件</th><th>切镜起点</th><th>四段镜头构成</th></tr></thead>
              <tbody>{''.join(shots_rows)}</tbody>
            </table>
            <div class="sheets-grid">
              {''.join(cam_tabs)}
            </div>
          </details>
        </section>
        """)

    # Build queue section from AESTHETIC_REVIEW_STATE.json
    done_scenes = {v["scene"] for v in entries.values()}
    queue_rows = []
    for s_name, s_info in aesthetic.get("scenes", {}).items():
        if s_info.get("project") != "BlenderCreator":
            continue
        verdict = s_info.get("verdict", "")
        in_done = s_name in done_scenes
        badge = "已生成编号" if in_done else ("待生成" if verdict == "PASS" else verdict)
        b_cls = "badge-pass" if in_done else ("badge-ready" if verdict == "PASS" else "badge-wait")
        p_rel = rel_url(s_info.get("preview_path", ""))
        queue_rows.append(
            f"<tr>"
            f"<td><img class='mini-thumb' src='{html.escape(p_rel)}' onclick=\"openLightbox(this.src, '{html.escape(s_name)}')\" /></td>"
            f"<td><b>{html.escape(s_name)}</b></td>"
            f"<td>{s_info.get('hero_score','-')} / {s_info.get('env_score','-')} / <b>{s_info.get('score','-')}</b></td>"
            f"<td><span class='badge {b_cls}'>{html.escape(badge)}</span></td>"
            f"<td class='note-col'>{html.escape(s_info.get('notes',''))}</td>"
            f"</tr>"
        )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>BlenderCreator 运镜交付审查看板（v1+）</title>
<style>
  :root {{
    --bg: #0f1117;
    --panel: #171a23;
    --panel-2: #1e2330;
    --border: #2c3345;
    --text: #e8edf7;
    --muted: #98a3b8;
    --accent: #6aa9ff;
    --green: #38c98a;
    --amber: #f3b54a;
    --red: #ef6b73;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 24px 28px 64px;
    background: var(--bg); color: var(--text);
    font-family: "Microsoft YaHei", "Segoe UI", system-ui, sans-serif;
    line-height: 1.5;
  }}
  header {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end;
    gap: 16px; border-bottom: 1px solid var(--border); padding-bottom: 16px; margin-bottom: 22px;
  }}
  h1 {{ margin: 0; font-size: 24px; letter-spacing: 0.3px; }}
  .subtitle {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
  .toolbar {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
  .toolbar input {{
    background: var(--panel); border: 1px solid var(--border); color: var(--text);
    padding: 8px 12px; border-radius: 8px; width: 260px; font-size: 13px;
  }}
  .stat-pill {{
    background: var(--panel-2); border: 1px solid var(--border); padding: 6px 12px;
    border-radius: 999px; font-size: 13px; color: var(--text);
  }}
  #eevee-previews {{
    margin-bottom: 22px; padding: 14px; background: var(--panel);
    border: 1px solid var(--border); border-radius: 12px;
  }}
  #eevee-previews summary {{ cursor: pointer; color: var(--green); font-weight: 600; }}
  #eevee-previews small {{ color: var(--muted); font-weight: 400; margin-left: 10px; }}
  .eevee-grid {{
    display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 190px), 1fr));
    gap: 12px; margin-top: 12px; max-height: min(46vh, 430px); overflow-y: auto;
  }}
  .eevee-tile {{
    cursor: zoom-in; padding: 0; min-width: 0; overflow: hidden; text-align: left;
    border-radius: 8px; border: 1px solid var(--border); background: #10131a; color: var(--muted);
  }}
  .eevee-tile:hover, .eevee-tile:focus-visible {{ border-color: var(--accent); }}
  .eevee-tile img {{ display: block; width: 100%; height: 148px; object-fit: contain; }}
  .eevee-tile span {{
    display: block; padding: 8px; font-size: 12px; white-space: nowrap;
    text-overflow: ellipsis; overflow: hidden;
  }}
  .eevee-tile b {{ color: var(--text); font: bold 14px Consolas, monospace; margin-right: 4px; }}
  .quick-nav {{
    display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 22px;
  }}
  .quick-nav a {{
    text-decoration: none; color: var(--accent); background: var(--panel);
    border: 1px solid var(--border); padding: 5px 11px; border-radius: 7px; font-size: 12px;
  }}
  .quick-nav a:hover {{ background: var(--panel-2); border-color: var(--accent); }}
  .scene-card {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
    padding: 18px 20px; margin-bottom: 24px; box-shadow: 0 8px 24px rgba(0,0,0,0.28);
  }}
  .card-header {{
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
    margin-bottom: 12px;
  }}
  .id-group {{ display: flex; align-items: center; gap: 14px; }}
  .folder-num {{
    font-family: Consolas, monospace; font-size: 22px; font-weight: 700;
    background: linear-gradient(135deg, #254b8a, #1d3560); color: #dceaff;
    padding: 6px 14px; border-radius: 10px; border: 1px solid #3c69b5;
  }}
  .card-header h2 {{ margin: 0; font-size: 18px; }}
  .meta-line {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
  code {{
    background: #10131a; padding: 2px 6px; border-radius: 4px; font-family: Consolas, monospace;
    font-size: 12px; color: #b9d4ff;
  }}
  .score-group {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  .score-pill {{
    background: var(--panel-2); border: 1px solid var(--border); padding: 4px 10px;
    border-radius: 8px; font-size: 12px; color: var(--muted);
  }}
  .score-pill b {{ color: var(--text); font-size: 13px; }}
  .score-pill.total b {{ color: var(--green); }}
  .badge {{
    padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
  }}
  .badge-pass {{ background: rgba(56,201,138,0.16); color: var(--green); border: 1px solid rgba(56,201,138,0.35); }}
  .badge-ready {{ background: rgba(106,169,255,0.16); color: var(--accent); border: 1px solid rgba(106,169,255,0.35); }}
  .badge-warn {{ background: rgba(243,181,74,0.16); color: var(--amber); border: 1px solid rgba(243,181,74,0.35); }}
  .badge-wait {{ background: rgba(239,107,115,0.14); color: var(--red); border: 1px solid rgba(239,107,115,0.3); }}
  .notes-box {{
    background: #12151e; border-left: 3px solid var(--accent); padding: 10px 14px;
    border-radius: 6px; font-size: 13px; color: #cfd7e6; margin-bottom: 14px;
  }}
  .qa-line {{ margin-top: 6px; color: #9ee5c3; }}
  .hero-grid {{
    display: grid; grid-template-columns: 1fr 1.65fr; gap: 14px; align-items: start;
  }}
  @media (max-width: 980px) {{ .hero-grid {{ grid-template-columns: 1fr; }} }}
  .hero-box {{
    background: #10131a; border: 1px solid var(--border); border-radius: 10px; padding: 10px;
  }}
  .box-label {{ font-size: 12px; color: var(--muted); margin-bottom: 8px; font-weight: 600; }}
  .hero-box img, .sheet-card img {{
    width: 100%; height: auto; display: block; border-radius: 6px; cursor: zoom-in;
    transition: transform 0.15s ease;
  }}
  .hero-box img:hover, .sheet-card img:hover {{ filter: brightness(1.06); }}
  .details-block {{
    margin-top: 14px; background: #12151e; border: 1px solid var(--border); border-radius: 10px; padding: 10px 14px;
  }}
  .details-block summary {{
    cursor: pointer; font-size: 13px; font-weight: 600; color: var(--accent); user-select: none;
  }}
  .shot-table, .queue-table {{
    width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 12.5px;
  }}
  .shot-table th, .shot-table td, .queue-table th, .queue-table td {{
    border: 1px solid var(--border); padding: 7px 10px; text-align: left; vertical-align: middle;
  }}
  .shot-table th, .queue-table th {{ background: var(--panel-2); color: var(--muted); }}
  .sheets-grid {{
    display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-top: 14px;
  }}
  @media (max-width: 1080px) {{ .sheets-grid {{ grid-template-columns: 1fr; }} }}
  .sheet-card {{
    background: #0e1017; border: 1px solid var(--border); border-radius: 8px; padding: 8px;
  }}
  .sheet-title {{ font-size: 12px; color: var(--muted); margin-bottom: 6px; }}
  .mini-thumb {{ width: 92px; height: 68px; object-fit: cover; border-radius: 5px; cursor: zoom-in; }}
  .note-col {{ max-width: 560px; color: #c8d1e0; }}
  .queue-section {{
    margin-top: 36px; background: var(--panel); border: 1px solid var(--border);
    border-radius: 14px; padding: 18px 20px;
  }}
  .lightbox {{
    position: fixed; inset: 0; background: rgba(6, 8, 12, 0.92); display: none;
    align-items: center; justify-content: center; flex-direction: column; z-index: 9999; padding: 20px;
  }}
  .lightbox.open {{ display: flex; }}
  .lightbox img {{ max-width: 96vw; max-height: 88vh; border-radius: 8px; box-shadow: 0 12px 48px rgba(0,0,0,0.7); }}
  .lightbox-caption {{ color: #dfe7f5; margin-top: 10px; font-size: 14px; }}
</style>
</head>
<body>
  <header>
    <div>
      <h1>BlenderCreator 运镜交付审查看板</h1>
      <div class="subtitle">
        上游审批策略：<code>{html.escape(aesthetic.get('policy', 'STRICT_DOUBLE_GATE'))}</code> · 看板刷新：{now_str} · 点击任意图片可放大细审，点名编号即可原地返工
      </div>
    </div>
    <div class="toolbar">
      <span class="stat-pill">已交付编号：<b>{len(entries)}</b> 套（×4 机位 = <b>{len(entries)*4}</b> 个 .blend）</span>
      <input id="filterBox" type="text" placeholder="按编号或场景名筛选，如 000047 / DRONE..." oninput="filterCards()" />
    </div>
  </header>

  {eevee_gallery(entries)}

  <nav class="quick-nav">
    {''.join(f'<a href="#folder-{fid}">{fid} · {html.escape(entries[fid]["scene"].replace("_Atelier",""))}</a>' for fid in sorted(entries.keys()))}
    <a href="#upstream-queue">上游审美排队总览</a>
  </nav>

  <main id="cardsRoot">
    {''.join(cards_html) if cards_html else '<div class="scene-card">正在生成首批编号运镜，完成后自动刷新...</div>'}
  </main>

  <section class="queue-section" id="upstream-queue">
    <h2 style="margin-top:0;">上游审美审批同步表（BlenderCreator）</h2>
    <div class="subtitle" style="margin-bottom:10px;">仅严格双高精 PASS 的场景会分配 v1+ 编号并生成 Cam01–Cam04；其余待审美 Agent 复审通过后自动接力。</div>
    <table class="queue-table">
      <thead><tr><th>预览</th><th>场景</th><th>主体 / 环境 / 综合</th><th>状态</th><th>审美意见</th></tr></thead>
      <tbody>{''.join(queue_rows)}</tbody>
    </table>
  </section>

  <div class="lightbox" id="lightbox" onclick="closeLightbox()">
    <img id="lbImg" src="" />
    <div class="lightbox-caption" id="lbCap"></div>
  </div>

<script>
function openLightbox(src, cap) {{
  document.getElementById('lbImg').src = src;
  document.getElementById('lbCap').textContent = cap + '  （点击任意处或按 Esc 关闭）';
  document.getElementById('lightbox').classList.add('open');
}}
function closeLightbox() {{
  document.getElementById('lightbox').classList.remove('open');
}}
document.addEventListener('keydown', e => {{ if (e.key === 'Escape') closeLightbox(); }});
function filterCards() {{
  const q = document.getElementById('filterBox').value.trim().toLowerCase();
  document.querySelectorAll('.scene-card, .eevee-tile').forEach(el => {{
    const txt = (el.dataset.id + ' ' + el.dataset.scene).toLowerCase();
    el.style.display = (!q || txt.includes(q)) ? '' : 'none';
  }});
  const count = Array.from(document.querySelectorAll('.eevee-tile')).filter(el => !el.style.display).length;
  document.getElementById('eevee-count').textContent = count;
  document.getElementById('eevee-empty').hidden = count > 0;
}}
</script>
</body>
</html>
"""
    # Both the delivery worker and the migration worker can publish the board.
    tmp = HTML_PATH.with_suffix(f".{os.getpid()}.tmp")
    replaced = False
    try:
        tmp.write_text(page, encoding="utf-8")
        for _attempt in range(5):
            try:
                os.replace(tmp, HTML_PATH)
                replaced = True
                break
            except PermissionError:
                time.sleep(0.15)
        if not replaced:
            # Windows denies rename-over-open-file (WinError 5) when a browser/sync tool holds FILE_SHARE_READ|WRITE;
            # writing directly in place succeeds cleanly.
            HTML_PATH.write_text(page, encoding="utf-8")
    finally:
        tmp.unlink(missing_ok=True)
    print(f"Updated {HTML_PATH} ({len(entries)} delivered scenes)")


if __name__ == "__main__":
    if sys.argv[1:2] == ["eevee"]:
        if len(sys.argv) != 4:
            sys.exit("Usage: python tools/update_review_html.py eevee <5-digit-id> <converted-group-dir>")
        publish_eevee_preview(sys.argv[2], Path(sys.argv[3]))
        generate_html()
    elif len(sys.argv) >= 3 and sys.argv[1] == "sheets":
        fid, sname = sys.argv[2], sys.argv[3]
        sh = make_contact_sheets(fid, sname)
        print(json.dumps(sh, ensure_ascii=False))
    else:
        if STATE_JSON.exists():
            st = json.loads(STATE_JSON.read_text(encoding="utf-8"))
            update_csv(st.get("entries", {}))
        generate_html()
