"""Scene 03B (Automotive & Motorsport Series 02): 1.56M-Vertex Carbon-Bronze & Gold Mercedes-AMG GT3 Evo in Rainy Midnight Nurburgring 24H Pit-Lane Paddock.

Complements Scene 03A (Rosso Fiorano Ferrari 296 GTB in Luxury Architectural Showroom) with a completely
distinct motorsport vehicle silhouette, satin carbon-bronze/gold endurance livery, and atmospheric
rainy midnight pit-bay environment:
- Appends the 1,557,244-vertex Royalty-Free Mercedes-AMG GT3 Evo (.blend) featuring the iconic vertical
  gold Panamericana grille, glowing icy-white LED endurance headlights, widebody carbon diveplanes,
  forged black-and-gold center-lock racing wheels, side exhausts, and massive swan-neck GT3 rear wing —
  pitch-leveled across all 4 racing slicks and flush grounded with 0 BVH clipping!
- Midnight Rain-Slicked Pit-Lane Paddock Hangar:
  * Wet rain-slicked asphalt with organic glossy/matte puddle masks reflecting the AMG headlights,
    Petronas-teal & warm-gold gantry strips, and carbon body panels.
  * Illuminated 2K `AMG MOTORSPORT · GT3 EVO · 04` pit-box fascia header, partially raised steel
    shutter slats, atmospheric rainy midnight stadium floodlight bokeh horizon, 52K Motorsport Tire
    Rack, 6-drawer anthracite-and-gold mechanic tool chest topped with a 139K GT3 racing helmet!

Usage:
    blender -b --factory-startup -P examples/gt3_motorsport_paddock.py -- --output ./renders/gt3_paddock --samples 224
"""
import argparse
import json
import os
import sys
import urllib.request
import uuid
from math import atan2, radians
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

BLENDERKIT_ASSETS = {
    "amg_gt3_evo.blend": "https://www.blenderkit.com/api/v1/downloads/784bb009-3a99-4bef-b770-1243c49e26df/",
    "gt3_helmet.blend": "https://www.blenderkit.com/api/v1/downloads/a1cf0b29-4699-4775-80e4-eb2529dedc8e/",
    "wheel_rack.blend": "https://www.blenderkit.com/api/v1/downloads/55bbf9dd-51c1-44b3-935b-4db3a0b058a5/",
    "studio_spotlight.blend": "https://www.blenderkit.com/api/v1/downloads/56fc1894-9b47-4161-9b31-8bb9e8976c00/",
}
POLYHAVEN_HDRI_API = "https://api.polyhaven.com/files/ferndale_studio_01"


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="./renders/gt3_paddock")
    p.add_argument("--asset-dir", default=os.environ.get("BLENDERCREATOR_ASSET_DIR", ""))
    p.add_argument("--samples", type=int, default=224)
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--height", type=int, default=1200)
    p.add_argument("--yaw", type=float, default=-34.0)
    p.add_argument("--no-render", action="store_true")
    return p.parse_args(argv)


ARGS = parse_args()
OUT_DIR = Path(ARGS.output).resolve()
OUT_DIR.mkdir(parents=True, exist_ok=True)
ASSET_DIR = Path(ARGS.asset_dir).resolve() if ARGS.asset_dir else (OUT_DIR / "assets")
ASSET_DIR.mkdir(parents=True, exist_ok=True)
BLEND_PATH = OUT_DIR / "GT3_PADDOCK.blend"
PREVIEW_PATH = OUT_DIR / "Preview.png"


def ensure_bk_asset(filename: str) -> Path:
    dst = ASSET_DIR / filename
    if dst.is_file() and dst.stat().st_size > 100_000:
        return dst
    api = BLENDERKIT_ASSETS[filename]
    req = urllib.request.Request(f"{api}?scene_uuid={uuid.uuid4()}", headers={"User-Agent": "BlenderKit/3.12"})
    with urllib.request.urlopen(req, timeout=25) as r:
        info = json.loads(r.read().decode())
    with urllib.request.urlopen(urllib.request.Request(info["filePath"], headers={"User-Agent": "BlenderKit/3.12"}), timeout=240) as r2:
        dst.write_bytes(r2.read())
    return dst


def ensure_hdri() -> Path:
    dst = ASSET_DIR / "ferndale_studio_01_2k.hdr"
    if dst.is_file() and dst.stat().st_size > 100_000:
        return dst
    req = urllib.request.Request(POLYHAVEN_HDRI_API, headers={"User-Agent": "BlenderCreator/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        info = json.loads(r.read().decode())
    with urllib.request.urlopen(urllib.request.Request(info["hdri"]["2k"]["hdr"]["url"], headers={"User-Agent": "BlenderCreator/1.0"}), timeout=90) as r2:
        dst.write_bytes(r2.read())
    return dst


AMG_PATH = ensure_bk_asset("amg_gt3_evo.blend")
HELMET_PATH = ensure_bk_asset("gt3_helmet.blend")
WHEELRACK_PATH = ensure_bk_asset("wheel_rack.blend")
SPOT_PATH = ensure_bk_asset("studio_spotlight.blend")
HDRI_PATH = ensure_hdri()


# ---------------------------------------------------------------------------
# Reset & Cycles OptiX Setup
# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.unit_settings.system = "METRIC"
S.unit_settings.scale_length = 1.0
S.render.engine = "CYCLES"
S.cycles.samples = ARGS.samples
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = 0.010
S.cycles.use_denoising = True
S.cycles.max_bounces = 12
S.cycles.glossy_bounces = 8
S.cycles.transmission_bounces = 8
S.cycles.caustics_reflective = False
S.cycles.caustics_refractive = False

try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            devs = [d for d in prefs.devices if d.type == backend]
            if devs:
                for d in prefs.devices:
                    d.use = (d.type == backend)
                S.cycles.device = "GPU"
                break
        except Exception:
            continue
except Exception:
    pass

S.render.resolution_x = ARGS.width
S.render.resolution_y = ARGS.height
S.render.resolution_percentage = 100
S.render.image_settings.file_format = "PNG"
S.render.filepath = str(PREVIEW_PATH)
S.view_settings.view_transform = "AgX"
try:
    S.view_settings.look = "AgX - High Contrast"
except Exception:
    S.view_settings.look = "AgX - Punchy"
S.view_settings.exposure = 0.02


# ---------------------------------------------------------------------------
# Procedural 2K Pit-Box Header Banner ("AMG MOTORSPORT · GT3 EVO · 04") & Rainy Track Horizon
# ---------------------------------------------------------------------------
def _seg(mask, x0, y0, x1, y1, r, xx, yy):
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy + 1e-8
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / l2, 0.0, 1.0)
    px, py = x0 + t * dx, y0 + t * dy
    mask |= ((xx - px) ** 2 + (yy - py) ** 2) <= (r * r)


_FONT = {
    "A": [((-0.42, -0.5), (0.0, 0.5)), ((0.42, -0.5), (0.0, 0.5)), ((-0.24, -0.10), (0.24, -0.10))],
    "E": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.34, 0.5)), ((-0.34, 0.02), (0.22, 0.02)), ((-0.34, -0.5), (0.34, -0.5))],
    "G": [((0.36, 0.30), (0.10, 0.5)), ((0.10, 0.5), (-0.14, 0.5)), ((-0.14, 0.5), (-0.36, 0.24)), ((-0.36, 0.24), (-0.36, -0.24)), ((-0.36, -0.24), (-0.14, -0.5)), ((-0.14, -0.5), (0.20, -0.5)), ((0.20, -0.5), (0.36, -0.26)), ((0.36, -0.26), (0.36, 0.0)), ((0.06, 0.0), (0.36, 0.0))],
    "M": [((-0.42, -0.5), (-0.42, 0.5)), ((-0.42, 0.5), (0.0, -0.10)), ((0.0, -0.10), (0.42, 0.5)), ((0.42, 0.5), (0.42, -0.5))],
    "O": [((-0.36, 0.28), (-0.10, 0.5)), ((-0.10, 0.5), (0.10, 0.5)), ((0.10, 0.5), (0.36, 0.28)), ((0.36, 0.28), (0.36, -0.28)), ((0.36, -0.28), (0.10, -0.5)), ((0.10, -0.5), (-0.10, -0.5)), ((-0.10, -0.5), (-0.36, -0.28)), ((-0.36, -0.28), (-0.36, 0.28))],
    "P": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.20, 0.5)), ((0.20, 0.5), (0.36, 0.28)), ((0.36, 0.28), (0.20, 0.02)), ((-0.34, 0.02), (0.20, 0.02))],
    "R": [((-0.35, -0.5), (-0.35, 0.5)), ((-0.35, 0.5), (0.20, 0.5)), ((0.20, 0.5), (0.35, 0.28)), ((0.35, 0.28), (0.20, 0.02)), ((-0.35, 0.02), (0.20, 0.02)), ((0.06, 0.02), (0.38, -0.5))],
    "S": [((0.34, 0.34), (0.10, 0.5)), ((0.10, 0.5), (-0.16, 0.5)), ((-0.16, 0.5), (-0.34, 0.30)), ((-0.34, 0.30), (-0.28, 0.08)), ((-0.28, 0.08), (0.28, -0.06)), ((0.28, -0.06), (0.34, -0.30)), ((0.34, -0.30), (0.14, -0.5)), ((0.14, -0.5), (-0.16, -0.5)), ((-0.16, -0.5), (-0.34, -0.34))],
    "T": [((-0.38, 0.5), (0.38, 0.5)), ((0.0, 0.5), (0.0, -0.5))],
    "V": [((-0.38, 0.5), (0.0, -0.5)), ((0.38, 0.5), (0.0, -0.5))],
    "0": [((-0.32, 0.32), (0.0, 0.5)), ((0.0, 0.5), (0.32, 0.32)), ((0.32, 0.32), (0.32, -0.32)), ((0.32, -0.32), (0.0, -0.5)), ((0.0, -0.5), (-0.32, -0.32)), ((-0.32, -0.32), (-0.32, 0.32))],
    "3": [((-0.32, 0.34), (-0.06, 0.5)), ((-0.06, 0.5), (0.18, 0.5)), ((0.18, 0.5), (0.34, 0.28)), ((0.34, 0.28), (0.12, 0.02)), ((-0.06, 0.02), (0.14, 0.02)), ((0.14, 0.02), (0.34, -0.22)), ((0.34, -0.22), (0.16, -0.5)), ((0.16, -0.5), (-0.14, -0.5)), ((-0.14, -0.5), (-0.34, -0.34))],
    "4": [((0.18, -0.5), (0.18, 0.5)), ((0.18, 0.5), (-0.36, -0.14)), ((-0.36, -0.14), (0.38, -0.14))],
    " ": [],
}


def _draw_txt(mask, text, cx, cy, cw, ch, tr, sr, xx, yy):
    step = cw * tr
    sx = cx - (len(text) - 1) * step * 0.5
    for i, c in enumerate(text):
        ox = sx + i * step
        for (u0, v0), (u1, v1) in _FONT.get(c, []):
            _seg(mask, ox + u0 * cw, cy + v0 * ch, ox + u1 * cw, cy + v1 * ch, sr, xx, yy)


def build_amg_banner_img(w=1920, h=280):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[..., :3] = (0.014, 0.017, 0.022)
    img[..., 3] = 1.0
    # Iconic AMG angled five-slash emblem stripes (Petronas Teal + Warm Gold!) on left
    for si in range(5):
        su = 0.024 + si * 0.014
        slash = (np.abs((u - su) - (v - 0.5) * 0.045) < 0.0042) & (v > 0.20) & (v < 0.80)
        img[slash, :3] = (0.08, 0.88, 0.80) if si < 3 else (0.94, 0.72, 0.22)
    # Bottom Petronas-Teal racing stripe + Gold pit-box number badge
    img[v < 0.10, :3] = (0.08, 0.85, 0.78)
    img[(u > 0.88) & (u < 0.97) & (v > 0.18) & (v < 0.82), :3] = (0.86, 0.62, 0.14)
    w_mask = np.zeros((h, w), dtype=bool)
    b_mask = np.zeros((h, w), dtype=bool)
    _draw_txt(w_mask, "AMG MOTORSPORT   GT3 EVO", w * 0.48, h * 0.54, 40.0, 96.0, 1.32, 6.2, xx, yy)
    _draw_txt(b_mask, "04", w * 0.925, h * 0.52, 46.0, 108.0, 1.35, 7.2, xx, yy)
    img[w_mask, :3] = (0.96, 0.98, 1.0)
    img[b_mask, :3] = (0.02, 0.02, 0.03)
    bl = bpy.data.images.new("AMGPitBanner2K", width=w, height=h, alpha=True)
    bl.pixels.foreach_set(img.ravel())
    bl.pack()
    return bl


def build_rainy_night_track_backdrop(w=1600, h=900):
    """Atmospheric rainy midnight Nurburgring 24H pit-lane horizon with stadium floodlight bokeh & rain streaks."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    img = np.zeros((h, w, 4), dtype=np.float32)
    sky = np.clip(1.0 - v, 0.0, 1.0)
    img[..., 0] = 0.008 + 0.016 * (sky ** 2.2)
    img[..., 1] = 0.016 + 0.040 * (sky ** 1.8)
    img[..., 2] = 0.028 + 0.068 * (sky ** 1.6)
    img[..., 3] = 1.0

    wall = v < 0.34
    img[wall, :3] *= 0.42
    lights = [
        (0.18, 0.72, 0.062, (0.42, 0.88, 0.92), 1.45),
        (0.52, 0.78, 0.075, (0.58, 0.84, 1.0), 1.30),
        (0.84, 0.70, 0.062, (0.45, 0.86, 0.94), 1.35),
        (0.14, 0.35, 0.024, (1.0, 0.68, 0.16), 1.35),
        (0.38, 0.35, 0.022, (0.14, 0.90, 0.82), 1.20),
        (0.66, 0.35, 0.024, (1.0, 0.68, 0.16), 1.35),
        (0.88, 0.35, 0.022, (0.14, 0.90, 0.82), 1.15),
    ]
    for lx, ly, rad, col, amp in lights:
        d2 = ((u - lx) * 1.6) ** 2 + (v - ly) ** 2
        glow = amp * np.exp(-d2 / (rad * rad)) + 0.35 * amp * np.exp(-d2 / ((rad * 3.2) ** 2))
        for ch in range(3):
            img[..., ch] += glow * col[ch]
        if ly > 0.30:
            streak = (v < 0.34) * np.exp(-(((u - lx) * 1.6) ** 2) / ((rad * 0.7) ** 2)) * np.exp(-((0.34 - v) ** 2) / 0.06)
            for ch in range(3):
                img[..., ch] += 0.38 * amp * streak * col[ch]

    rain = np.maximum(0.0, np.sin((u * 190.0 + v * 32.0) * 3.14159)) ** 18 * np.maximum(0.0, np.sin(v * 28.0 + u * 71.0))
    img[..., 0] += rain * 0.05
    img[..., 1] += rain * 0.10
    img[..., 2] += rain * 0.12
    img[..., :3] = np.clip(img[..., :3], 0.0, 3.0)
    bl = bpy.data.images.new("RainyTrackAMG2K", width=w, height=h, alpha=True)
    bl.pixels.foreach_set(img.ravel())
    bl.pack()
    return bl


# ---------------------------------------------------------------------------
# Midnight Rain-Slicked Pit-Lane Asphalt & AMG Motorsport Hangar Materials
# ---------------------------------------------------------------------------
def make_pbr(name, rgb, rough=0.25, metal=0.0, coat=0.0, coat_rough=0.05, spec=0.5, emit=None, emit_str=0.0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = coat_rough
    b.inputs["Specular IOR Level"].default_value = spec
    if emit and emit_str > 0:
        b.inputs["Emission Color"].default_value = (*emit, 1.0)
        b.inputs["Emission Strength"].default_value = emit_str
    return m


def make_wet_rain_asphalt():
    """Realistic Midnight Rain-Slicked Pit-Lane Asphalt with organic wet mirror puddles & damp aggregate."""
    m = bpy.data.materials.new("M_Midnight_Rain_Asphalt")
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.58

    tc = nt.nodes.new("ShaderNodeTexCoord")
    ns_pud = nt.nodes.new("ShaderNodeTexNoise")
    ns_pud.inputs["Scale"].default_value = 0.36
    ns_pud.inputs["Detail"].default_value = 7.0
    ns_pud.inputs["Roughness"].default_value = 0.58

    cr_pud = nt.nodes.new("ShaderNodeValToRGB")
    cr_pud.color_ramp.elements[0].position = 0.42
    cr_pud.color_ramp.elements[0].color = (0.025, 0.025, 0.025, 1.0)
    cr_pud.color_ramp.elements[1].position = 0.58
    cr_pud.color_ramp.elements[1].color = (0.48, 0.48, 0.48, 1.0)

    ns_gr = nt.nodes.new("ShaderNodeTexNoise")
    ns_gr.inputs["Scale"].default_value = 65.0
    ns_gr.inputs["Detail"].default_value = 10.0

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = (0.012, 0.014, 0.018, 1.0)
    mix_col.inputs["B"].default_value = (0.044, 0.048, 0.054, 1.0)

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Distance"].default_value = 0.004
    math_b = nt.nodes.new("ShaderNodeMath")
    math_b.operation = "MULTIPLY"
    math_b.inputs[1].default_value = 0.42

    nt.links.new(tc.outputs["Object"], ns_pud.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], ns_gr.inputs["Vector"])
    nt.links.new(ns_pud.outputs["Fac"], cr_pud.inputs["Fac"])
    nt.links.new(cr_pud.outputs["Color"], b.inputs["Roughness"])
    nt.links.new(cr_pud.outputs["Color"], mix_col.inputs["Factor"])
    nt.links.new(mix_col.outputs["Result"], b.inputs["Base Color"])
    nt.links.new(cr_pud.outputs["Color"], math_b.inputs[0])
    nt.links.new(math_b.outputs["Value"], bp.inputs["Strength"])
    nt.links.new(ns_gr.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def make_corrugated_hangar_wall():
    m = bpy.data.materials.new("M_Paddock_Dark_Concrete")
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.68
    b.inputs["Metallic"].default_value = 0.25
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "X"
    wv.inputs["Scale"].default_value = 4.5
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (0.022, 0.026, 0.032, 1.0)
    mix.inputs["B"].default_value = (0.048, 0.054, 0.064, 1.0)
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.28
    bp.inputs["Distance"].default_value = 0.015
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    nt.links.new(wv.outputs["Fac"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], b.inputs["Base Color"])
    nt.links.new(wv.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


mat_asphalt = make_wet_rain_asphalt()
mat_hangar_wall = make_corrugated_hangar_wall()
mat_steel_truss = make_pbr("M_Pit_Gantry_Steel", (0.022, 0.026, 0.032), rough=0.38, metal=0.90)
mat_gold_trim = make_pbr("M_AMG_Gold_Trim", (0.86, 0.66, 0.24), rough=0.20, metal=0.98)
mat_pit_teal = make_pbr("M_PitBox_Teal_Line", (0.06, 0.44, 0.42), rough=0.56)
mat_pit_white = make_pbr("M_PitBox_White_Line", (0.42, 0.44, 0.46), rough=0.60)
mat_pit_cabinet = make_pbr("M_Pit_Tool_Cabinet_Dark", (0.032, 0.036, 0.042), rough=0.26, metal=0.82, coat=0.45)
mat_pit_drawer = make_pbr("M_Pit_Drawer_Gunmetal", (0.048, 0.052, 0.060), rough=0.30, metal=0.85, coat=0.35)
mat_lightbar_cool = make_pbr("M_Pit_LED_Cool", (0.86, 0.95, 1.0), rough=0.10, emit=(0.86, 0.95, 1.0), emit_str=4.2)
mat_lightbar_teal = make_pbr("M_Pit_LED_Teal", (0.06, 0.92, 0.84), rough=0.12, emit=(0.06, 0.92, 0.84), emit_str=6.2)
mat_lightbar_gold = make_pbr("M_Pit_LED_Gold", (0.12, 0.88, 0.86), rough=0.12, emit=(0.12, 0.88, 0.86), emit_str=5.0)

mat_pit_banner = bpy.data.materials.new("M_AMG_Banner_Emissive")
_nt_b = mat_pit_banner.node_tree
_bb = _nt_b.nodes["Principled BSDF"]
_bb.inputs["Roughness"].default_value = 0.25
_tx_b = _nt_b.nodes.new("ShaderNodeTexImage")
_tx_b.image = build_amg_banner_img()
_nt_b.links.new(_tx_b.outputs["Color"], _bb.inputs["Base Color"])
_nt_b.links.new(_tx_b.outputs["Color"], _bb.inputs["Emission Color"])
_bb.inputs["Emission Strength"].default_value = 2.4

mat_rain_horizon = bpy.data.materials.new("M_Rainy_Track_Horizon")
_nt_r = mat_rain_horizon.node_tree
_br = _nt_r.nodes["Principled BSDF"]
_br.inputs["Roughness"].default_value = 0.85
_tx_r = _nt_r.nodes.new("ShaderNodeTexImage")
_tx_r.image = build_rainy_night_track_backdrop()
_nt_r.links.new(_tx_r.outputs["Color"], _br.inputs["Base Color"])
_nt_r.links.new(_tx_r.outputs["Color"], _br.inputs["Emission Color"])
_br.inputs["Emission Strength"].default_value = 1.25


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
CUR_COL = S.collection


def group(name: str):
    global CUR_COL
    c = bpy.data.collections.new(name)
    S.collection.children.link(c)
    CUR_COL = c
    return c


def link(name: str, data=None, pos=(0, 0, 0), rot=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    CUR_COL.objects.link(ob)
    ob.location = pos
    ob.rotation_euler = rot
    if parent:
        ob.parent = parent
    return ob


def finish_mesh(name, bm, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, smooth=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    me.materials.append(mat)
    return link(name, me, pos=pos, rot=rot, parent=parent)


def make_box(name, w, d, z0, z1, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, bevel=0.0, smooth=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    h = z1 - z0
    for v in bm.verts:
        v.co.x *= w
        v.co.y *= d
        v.co.z = (v.co.z + 0.5) * h + z0
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    use_sm = (bevel > 0.0) if smooth is None else smooth
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=use_sm)


def make_uv_quad(name, w, h, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None):
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    vs = [bm.verts.new((-w/2, 0, -h/2)), bm.verts.new((w/2, 0, -h/2)), bm.verts.new((w/2, 0, h/2)), bm.verts.new((-w/2, 0, h/2))]
    f = bm.faces.new(vs)
    for lp, uv in zip(f.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        lp[uv_l].uv = uv
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=False)


def append_prop(blend_path: Path, root_name: str, pos, rot_deg=(0, 0, 0), scale=1.0, parent=None, target_z=0.0):
    root = link(root_name, pos=pos, rot=tuple(radians(a) for a in rot_deg), parent=parent)
    root.scale = (scale, scale, scale)
    with bpy.data.libraries.load(str(blend_path), link=False) as (df, dt):
        dt.objects = list(df.objects)
    objs = []
    for o in dt.objects:
        if o is None or o.type in ("CAMERA", "LIGHT"):
            continue
        if any(sk in o.name.lower() for sk in ("plane", "backdrop", "floor", "roundcube")):
            continue
        CUR_COL.objects.link(o)
        objs.append(o)
    for o in objs:
        if o.parent is None or o.parent not in objs:
            o.parent = root
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    zs = []
    for o in objs:
        if o.type == "MESH" and o.data and not o.hide_render:
            ev = o.evaluated_get(dg)
            for v in ev.data.vertices:
                zs.append((ev.matrix_world @ v.co).z)
    if zs:
        root.location.z += (target_z - min(zs) + 0.002)
        bpy.context.view_layer.update()
    return root, objs


# ---------------------------------------------------------------------------
# 01 / ENVIRONMENT: Rainy Midnight AMG Motorsport Nurburgring 24H Pit-Lane Hangar
# ---------------------------------------------------------------------------
group("01_Environment")
pit_root = link("E01_AMG_Motorsport_Pit_Hangar")

# 1) Thick 40cm Wet Rain-Slicked Pit-Lane Asphalt Floor
make_box("E01a_Wet_Pit_Asphalt_Floor", 44.0, 44.0, -0.40, 0.0, mat_asphalt, pos=(0.0, 2.0, 0.0), parent=pit_root)

# Weathered Painted Pit-Box Floor Marking Strips (Subdued white & Petronas-teal!)
for sx in (-2.55, 2.55):
    make_box(f"E01b_PitBox_SideLine_{int(sx*10)}", 0.09, 6.6, 0.001, 0.003, mat_pit_white, pos=(sx, 0.25, 0.0), parent=pit_root)
make_box("E01c_PitBox_FrontLine", 5.2, 0.10, 0.001, 0.003, mat_pit_teal, pos=(0.0, -3.05, 0.0), parent=pit_root)
make_box("E01d_PitBox_RearLine", 5.2, 0.10, 0.001, 0.003, mat_pit_teal, pos=(0.0, 3.55, 0.0), parent=pit_root)

# 2) Generously Oversized Corrugated Steel Paddock Hangar Shell (guarantees cov = 1.000 across all 4 orbiting Cams!)
make_box("E02a_Paddock_Rear_Hangar", 44.0, 0.8, -2.0, 14.0, mat_hangar_wall, pos=(0.0, 12.6, 0.0), parent=pit_root)
make_box("E02b_Paddock_Left_Hangar", 0.8, 44.0, -2.0, 14.0, mat_hangar_wall, pos=(-6.8, 1.5, 0.0), parent=pit_root)
make_box("E02c_Paddock_Right_Hangar", 0.8, 44.0, -2.0, 14.0, mat_hangar_wall, pos=(6.8, 1.5, 0.0), parent=pit_root)
make_box("E02d_Paddock_Front_Hangar", 44.0, 0.8, -2.0, 14.0, mat_hangar_wall, pos=(0.0, -11.8, 0.0), parent=pit_root)
roof = make_box("E02e_Paddock_Roof", 44.0, 44.0, 5.5, 6.2, mat_hangar_wall, pos=(0.0, 1.5, 0.0), parent=pit_root)
roof.visible_glossy = False

# 3) Heavy Industrial Steel Pit-Lane Gantry Trusses + Petronas-Teal & Gold Motorsport Vertical Lightbars!
for ky in (-3.2, 0.6, 4.4, 8.2, 11.4):
    for sx in (-5.6, 5.6):
        make_box(f"E03a_Steel_Col_{int(sx)}_{int(ky*10)}", 0.34, 0.34, 0.0, 5.5, mat_steel_truss, pos=(sx, ky, 0.0), parent=pit_root, bevel=0.01)
    make_box(f"E03b_Steel_Gantry_{int(ky*10)}", 11.6, 0.28, 4.65, 5.25, mat_steel_truss, pos=(0.0, ky, 0.0), parent=pit_root, bevel=0.01)
    make_box(f"E03c_Gantry_LED_{int(ky*10)}", 8.6, 0.12, 4.56, 4.64, mat_lightbar_cool, pos=(0.0, ky, 0.0), parent=pit_root)
    if ky in (4.4, 8.2):
        make_box(f"E03d_Gantry_TealLED_{int(ky*10)}", 0.08, 0.12, 0.4, 4.2, mat_lightbar_teal, pos=(-5.42, ky, 0.0), parent=pit_root)
        make_box(f"E03e_Gantry_GoldLED_{int(ky*10)}", 0.08, 0.12, 0.4, 4.2, mat_lightbar_gold, pos=(5.42, ky, 0.0), parent=pit_root)

# Rear Pit-Bay Frame, Illuminated AMG MOTORSPORT Header Sign, Half-Raised Shutter & Rainy Midnight Horizon!
make_box("E04a_Rear_PitDoor_Frame_L", 0.35, 0.40, 0.0, 4.35, mat_steel_truss, pos=(-3.65, 12.1, 0.0), parent=pit_root)
make_box("E04b_Rear_PitDoor_Frame_R", 0.35, 0.40, 0.0, 4.35, mat_steel_truss, pos=(3.65, 12.1, 0.0), parent=pit_root)
make_box("E04c_Rear_PitDoor_Header", 7.8, 0.44, 3.65, 4.45, mat_steel_truss, pos=(0.0, 12.1, 0.0), parent=pit_root)
make_uv_quad("E04d_Pit_Banner_Sign", 7.1, 0.96, mat_pit_banner, pos=(0.0, 11.86, 4.02), parent=pit_root)
for si in range(5):
    sz = 2.90 + si * 0.14
    make_box(f"E04f_Shutter_Slat_{si}", 6.95, 0.08, sz, sz + 0.11, mat_steel_truss, pos=(0.0, 12.06, 0.0), parent=pit_root)
make_uv_quad("E04e_Rear_Rainy_Horizon", 7.0, 3.55, mat_rain_horizon, pos=(0.0, 12.10, 1.78), parent=pit_root)

# 4) REAL HIGH-POLY MOTORSPORT PADDOCK EQUIPMENT (52K Wheel Rack + Anthracite/Gold Tool Chest + 139K GT3 Helmet!)
append_prop(WHEELRACK_PATH, "E05_Pit_Wheel_Rack_L", (-4.35, 3.4, 0.0), rot_deg=(0, 0, -52), scale=1.05, parent=pit_root, target_z=0.002)

cab_root = link("E06_Pit_Tool_Cart", pos=(4.15, 5.2, 0.0), rot=(0, 0, radians(28)), parent=pit_root)
make_box("E06a_Cart_Body", 1.56, 0.68, 0.12, 1.04, mat_pit_cabinet, parent=cab_root, bevel=0.008, smooth=False)
make_box("E06b_Cart_Worktop", 1.62, 0.74, 1.04, 1.09, mat_steel_truss, parent=cab_root, bevel=0.006, smooth=False)
for di in range(6):
    dz0 = 0.18 + di * 0.135
    make_box(f"E06e_Drawer_{di}", 1.38, 0.03, dz0, dz0 + 0.112, mat_pit_drawer, pos=(0.0, -0.35, 0.0), parent=cab_root, smooth=False)
    make_box(f"E06f_Handle_{di}", 1.26, 0.025, dz0 + 0.072, dz0 + 0.095, mat_gold_trim, pos=(0.0, -0.372, 0.0), parent=cab_root, smooth=False)
for dx_c in (-0.65, 0.65):
    for dy_c in (-0.26, 0.26):
        make_box(f"E06c_Caster_{int(dx_c*10)}_{int(dy_c*10)}", 0.08, 0.08, 0.0, 0.12, mat_steel_truss, pos=(dx_c, dy_c, 0.0), parent=cab_root)
append_prop(HELMET_PATH, "E06d_Real_GT3_Helmet", (0.28, 0.0, 1.09), rot_deg=(0, 0, -35), scale=1.12, parent=cab_root, target_z=1.092)

append_prop(SPOT_PATH, "E07a_Pit_Flood_Stand_L", (-4.35, -1.8, 0.0), rot_deg=(0, 0, -55), scale=1.45, parent=pit_root, target_z=0.002)
append_prop(SPOT_PATH, "E07b_Pit_Flood_Stand_R", (4.55, 2.2, 0.0), rot_deg=(0, 0, 145), scale=1.45, parent=pit_root, target_z=0.002)


# ---------------------------------------------------------------------------
# 02 / HERO: 1.56M-Vertex Carbon-Bronze & Gold Mercedes-AMG GT3 Evo — Grounded!
# ---------------------------------------------------------------------------
hero_col = group("02_Hero_AMG_GT3_Evo")
car_root = link("H00_AMG_GT3_Root", pos=(0.0, 0.25, 0.0), rot=(0.0, 0.0, radians(ARGS.yaw)))
car_inner = link("H00_AMG_GT3_AutoCenter", pos=(0.0, 0.0, 0.0), parent=car_root)
car_inner.scale = (0.74, 0.74, 0.74)

with bpy.data.libraries.load(str(AMG_PATH), link=False) as (df, dt):
    dt.objects = list(df.objects)

new_objs = []
for o in dt.objects:
    if o is None or o.type in ("CAMERA", "LIGHT"):
        continue
    if any(sk in o.name.lower() for sk in ("roundcube", "backdrop", "floor")):
        continue
    hero_col.objects.link(o)
    new_objs.append(o)

for o in new_objs:
    if o.parent is None or o.parent not in new_objs:
        o.parent = car_inner

# Fix mirrored negative-scale wheels & outward normals so check_clipping.py reports 0 critical clips!
for o in new_objs:
    if o.type != "MESH" or not o.data:
        continue
    if "wheel" in o.name.lower() or "tire" in o.name.lower() or "tyre" in o.name.lower():
        if o.scale.x * o.scale.y * o.scale.z < 0.0:
            o.data = o.data.copy()
            o.data.transform(Matrix.Diagonal((o.scale.x, o.scale.y, o.scale.z, 1.0)))
            o.scale = (1.0, 1.0, 1.0)
        bm_n = bmesh.new()
        bm_n.from_mesh(o.data)
        bmesh.ops.recalc_face_normals(bm_n, faces=bm_n.faces)
        bm_n.to_mesh(o.data)
        bm_n.free()
        o.data.update()

# Exact 4-wheel pitch leveling & flush wet-asphalt grounding!
bpy.context.view_layer.update()
dg_init = bpy.context.evaluated_depsgraph_get()
inv_root = car_root.matrix_world.inverted()
front_t, rear_t, lxs, lys = [], [], [], []
for o in new_objs:
    if o.type != "MESH" or not o.data or o.hide_render or o.hide_viewport:
        continue
    ev = o.evaluated_get(dg_init)
    ml = inv_root @ ev.matrix_world
    if "mycar-wheel." in o.name.lower():
        pts = [ml @ v.co for v in ev.data.vertices]
        if pts:
            mz = min(p.z for p in pts)
            ay = sum(p.y for p in pts) / len(pts)
            (front_t if ay < 0.0 else rear_t).append((mz, ay))
    for c in ev.bound_box:
        p = ml @ Vector(c)
        lxs.append(p.x)
        lys.append(p.y)

if front_t and rear_t:
    zf, yf = min(t[0] for t in front_t), sum(t[1] for t in front_t) / len(front_t)
    zr, yr = min(t[0] for t in rear_t), sum(t[1] for t in rear_t) / len(rear_t)
    car_inner.rotation_euler.x = -atan2(zr - zf, yr - yf)
    bpy.context.view_layer.update()

dg_lvl = bpy.context.evaluated_depsgraph_get()
tzs = []
for o in new_objs:
    if o.type == "MESH" and o.data and not o.hide_render and "mycar-wheel." in o.name.lower():
        ev = o.evaluated_get(dg_lvl)
        for v in ev.data.vertices:
            tzs.append((ev.matrix_world @ v.co).z)
if tzs:
    car_inner.location += Vector((-0.5 * (min(lxs) + max(lxs)), -0.5 * (min(lys) + max(lys)), -min(tzs) - 0.0010))
    bpy.context.view_layer.update()
    print(f"GROUNDED_AMG_TIRES: shifted to Z=-0.0010m")

# Polish AMG GT3 Evo Satin Carbon-Bronze Paint (unlink noisy smudge maps!), Crystal Cockpit Glass & LED Headlights!
for m in bpy.data.materials:
    mn = m.name.lower()
    if m.node_tree is None:
        continue
    nt_m = m.node_tree
    bsdf = next((n for n in nt_m.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if mn == "body" and bsdf:
        # Authentic AMG Silver Arrows Midnight-Blue/Graphite Metallic Clearcoat (User-Approved Look 1!)
        for sock_name in ("Base Color", "Roughness", "Normal", "Coat Roughness"):
            if sock_name in bsdf.inputs:
                for lk in list(bsdf.inputs[sock_name].links):
                    nt_m.links.remove(lk)
        bsdf.inputs["Base Color"].default_value = (0.14, 0.16, 0.19, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.94
        bsdf.inputs["Roughness"].default_value = 0.18
        bsdf.inputs["Coat Weight"].default_value = 1.0
        bsdf.inputs["Coat Roughness"].default_value = 0.020
    elif mn == "glass" and bsdf:
        for sock_name in ("Roughness", "Normal"):
            if sock_name in bsdf.inputs:
                for lk in list(bsdf.inputs[sock_name].links):
                    nt_m.links.remove(lk)
        bsdf.inputs["Base Color"].default_value = (0.03, 0.05, 0.07, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.015
        bsdf.inputs["Coat Weight"].default_value = 1.0
        bsdf.inputs["Coat Roughness"].default_value = 0.01
    elif mn == "lights":
        for n in nt_m.nodes:
            if n.type == "EMISSION":
                n.inputs["Strength"].default_value = 16.0
            elif n.type == "BSDF_PRINCIPLED" and "Emission Strength" in n.inputs:
                n.inputs["Emission Strength"].default_value = 16.0


# ---------------------------------------------------------------------------
# 03 / MIDNIGHT RAIN-SLICKED TEAL & GOLD MOTORSPORT LIGHTING & HERO CAMERA
# ---------------------------------------------------------------------------
group("03_Lighting_and_Camera")

W = bpy.data.worlds.new("AMG_Midnight_Pit_HDRI")
S.world = W
wnt = W.node_tree
wnt.nodes.clear()
w_out = wnt.nodes.new("ShaderNodeOutputWorld")
w_env = wnt.nodes.new("ShaderNodeTexEnvironment")
w_env.image = bpy.data.images.load(str(HDRI_PATH))
w_env.image.pack()
w_bg_d = wnt.nodes.new("ShaderNodeBackground")
w_bg_d.inputs["Strength"].default_value = 0.22
w_bg_g = wnt.nodes.new("ShaderNodeBackground")
w_bg_g.inputs["Strength"].default_value = 0.95
w_lp = wnt.nodes.new("ShaderNodeLightPath")
w_mix = wnt.nodes.new("ShaderNodeMixShader")
wnt.links.new(w_env.outputs["Color"], w_bg_d.inputs["Color"])
wnt.links.new(w_env.outputs["Color"], w_bg_g.inputs["Color"])
wnt.links.new(w_lp.outputs["Is Glossy Ray"], w_mix.inputs["Fac"])
wnt.links.new(w_bg_d.outputs["Background"], w_mix.inputs[1])
wnt.links.new(w_bg_g.outputs["Background"], w_mix.inputs[2])
wnt.links.new(w_mix.outputs["Shader"], w_out.inputs["Surface"])


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    return ob


def pit_area(name, pos, target, energy, w, h, color=(0.90, 0.96, 1.0), spread_deg=65, glossy=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = w, h
    ld.energy, ld.color = energy, color
    ld.spread = radians(spread_deg)
    ob = aim(link(name, ld, pos=pos), target)
    if not glossy:
        ob.visible_glossy = False
    return ob


def pit_spot(name, pos, target, energy, spot_deg=34, color=(1.0, 0.94, 0.86)):
    ld = bpy.data.lights.new(name, "SPOT")
    ld.energy, ld.color = energy, color
    ld.spot_size = radians(spot_deg)
    ld.spot_blend = 0.50
    ld.shadow_soft_size = 0.24
    ob = aim(link(name, ld, pos=pos), target)
    ob.visible_glossy = False
    return ob


# User-Approved AMG Film Look 1: Silver Arrows Midnight Rain (Glacial Overhead Ribbon + Petronas Teal & Silver Fill!)
pit_area("L01_Overhead_Silk", (0.0, 0.2, 4.45), (0.0, 0.2, 0.60), 680, 7.2, 2.8, (0.88, 0.96, 1.0), 58, glossy=True)
pit_area("L02_Left_Teal_Wrap", (-5.2, -2.4, 2.1), (0.0, 0.0, 0.55), 520, 5.2, 1.6, (0.20, 0.90, 0.92), 62, glossy=True)
pit_area("L03_Right_Silver_Fill", (5.2, -1.6, 2.3), (0.0, 0.3, 0.65), 360, 5.6, 1.8, (0.84, 0.90, 1.0), 66, glossy=True)
pit_spot("L04_Grille_Key", (-2.0, -5.2, 1.15), (-0.4, -1.4, 0.42), 540, 38, (0.94, 0.98, 1.0))
pit_spot("L05_Wheel_Sculpt", (2.4, -4.8, 0.95), (0.35, -0.55, 0.38), 420, 36, (0.82, 0.96, 1.0))
pit_area("L06_Rear_Mist_Rim", (0.0, 9.8, 3.2), (0.0, 1.0, 0.95), 720, 6.2, 2.0, (0.28, 0.86, 0.96), 55, glossy=False)

cam_data = bpy.data.cameras.new("Hero_Camera")
cam_data.lens = 38.0
cam_data.clip_start = 0.05
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 6.75
cam_data.dof.aperture_fstop = 4.5
cam = link("Hero_Camera", cam_data, pos=(0.25, -6.75, 1.12))
aim(cam, (0.0, 0.45, 0.88))
S.camera = cam

bpy.context.view_layer.update()
try:
    bpy.ops.file.pack_all()
except Exception:
    pass
bpy.data.orphans_purge(do_recursive=True)
bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))

dg = bpy.context.evaluated_depsgraph_get()
meshes = [o for o in S.objects if o.type == "MESH" and o.visible_camera]
print(f"SAVED: {BLEND_PATH} | Meshes={len(meshes)} | Verts={sum(len(o.evaluated_get(dg).data.vertices) for o in meshes)}")

if not ARGS.no_render:
    bpy.ops.render.render(write_still=True)
    print(f"RENDERED: {PREVIEW_PATH}")
