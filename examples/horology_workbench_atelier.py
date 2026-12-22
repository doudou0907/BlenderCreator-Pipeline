"""HOROLOGY_WORKBENCH Atelier — Museum-Grade Skeleton Mechanical Pocket Watch & Watchmaker's Studio.

Standalone headless Blender Python (bpy/bmesh) procedural scene generator.
Coordinates in cm (unit scale 0.01). Renders with Cycles GPU (OptiX/CUDA) or CPU + AgX.

Usage:
    blender -b --factory-startup --python examples/horology_workbench_atelier.py -- --output ./workspace/horology
"""
from __future__ import annotations

import argparse
import sys
from math import atan2, cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(Path(__file__).resolve().parent / "output" / "horology_workbench"))
    ap.add_argument("--samples", type=int, default=192)
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--height", type=int, default=1200)
    ap.add_argument("--no-render", action="store_true")
    return ap.parse_args(argv)


ARGS = parse_args()
OUT_DIR = Path(ARGS.output).resolve()
OUT_DIR.mkdir(parents=True, exist_ok=True)
BLEND_PATH = OUT_DIR / "HOROLOGY_WORKBENCH.blend"
PREVIEW_PATH = OUT_DIR / "Preview.png"

# ---------------------------------------------------------------------------
# Scene Reset & Cycles OptiX + AgX Configuration
# ---------------------------------------------------------------------------
S = bpy.context.scene
for ob in list(S.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
for col in list(S.collection.children):
    bpy.data.collections.remove(col)
bpy.data.orphans_purge(do_recursive=True)

S.name = "HOROLOGY_WORKBENCH"
S.unit_settings.system = "METRIC"
S.unit_settings.scale_length = 0.01
S.unit_settings.length_unit = "MILLIMETERS"

S.render.engine = "CYCLES"
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            usable = [d for d in prefs.devices if d.type == backend]
            if usable:
                for d in prefs.devices:
                    d.use = d.type == backend
                S.cycles.device = "GPU"
                break
        except Exception:
            continue
except Exception:
    S.cycles.device = "CPU"

S.render.resolution_x = ARGS.width
S.render.resolution_y = ARGS.height
S.render.resolution_percentage = 100
S.render.image_settings.file_format = "PNG"
S.render.image_settings.color_mode = "RGB"
S.render.image_settings.color_depth = "8"
S.render.filepath = str(PREVIEW_PATH)

S.cycles.samples = ARGS.samples
S.cycles.use_denoising = True
S.cycles.adaptive_threshold = 0.008
S.cycles.max_bounces = 12
S.cycles.transmission_bounces = 10
S.cycles.glossy_bounces = 8
S.cycles.sample_clamp_indirect = 8.0
S.view_settings.view_transform = "AgX"
try:
    S.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass
S.view_settings.exposure = 0.20


# ---------------------------------------------------------------------------
# Pure-NumPy 2K Enamel Roman-Style Chapter Ring & Horology Blueprint Textures
# ---------------------------------------------------------------------------
def _draw_segment(mask: np.ndarray, x0: float, y0: float, x1: float, y1: float, thick: float, xx: np.ndarray, yy: np.ndarray):
    vx, vy = x1 - x0, y1 - y0
    l2 = vx * vx + vy * vy + 1e-9
    t = np.clip(((xx - x0) * vx + (yy - y0) * vy) / l2, 0.0, 1.0)
    px, py = x0 + t * vx, y0 + t * vy
    d2 = (xx - px) ** 2 + (yy - py) ** 2
    mask |= d2 <= (thick * thick)


def build_dial_image(size: int = 1536) -> bpy.types.Image:
    """Create crisp porcelain-ivory enamel chapter ring with true Roman numerals XII..XI & minute track."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    cx = cy = size * 0.5
    dx = (xx - cx) / (size * 0.5)
    dy = (yy - cy) / (size * 0.5)
    r = np.sqrt(dx * dx + dy * dy)
    ang = (np.arctan2(dy, dx) + pi) % tau

    img = np.zeros((size, size, 4), dtype=np.float32)
    img[..., 0], img[..., 1], img[..., 2], img[..., 3] = 0.91, 0.86, 0.74, 1.0
    vig = np.clip(1.0 - 0.14 * ((r - 0.80) ** 2) * 7.0, 0.82, 1.0)
    img[..., :3] *= vig[..., None]

    ink = np.zeros((size, size), dtype=bool)
    gold = np.zeros((size, size), dtype=bool)

    # Outer railroad minute track + gilded inner ring
    ink |= (np.abs(r - 0.960) < 0.0055) | (np.abs(r - 0.895) < 0.0045)
    gold |= (np.abs(r - 0.678) < 0.009) | (np.abs(r - 0.978) < 0.007)

    sec_step = tau / 60.0
    ang_mod_min = np.abs(((ang + sec_step * 0.5) % sec_step) - sec_step * 0.5)
    ink |= (r >= 0.895) & (r <= 0.960) & (ang_mod_min < 0.009)

    hr_step = tau / 12.0
    ang_mod_hr = np.abs(((ang + hr_step * 0.5) % hr_step) - hr_step * 0.5)
    ink |= (r >= 0.880) & (r <= 0.965) & (ang_mod_hr < 0.018)

    # Vector stroke Roman numerals (XII, I, II, III, IV, V, VI, VII, VIII, IX, X, XI) radially oriented!
    GLYPHS = {
        "I": [((0.0, -0.48), (0.0, 0.48)), ((-0.16, 0.48), (0.16, 0.48)), ((-0.16, -0.48), (0.16, -0.48))],
        "V": [((-0.30, 0.48), (0.0, -0.48)), ((0.30, 0.48), (0.0, -0.48)), ((-0.40, 0.48), (-0.18, 0.48)), ((0.18, 0.48), (0.40, 0.48))],
        "X": [((-0.30, 0.48), (0.30, -0.48)), ((0.30, 0.48), (-0.30, -0.48)), ((-0.38, 0.48), (-0.16, 0.48)), ((0.16, 0.48), (0.38, 0.48)), ((-0.38, -0.48), (-0.16, -0.48)), ((0.16, -0.48), (0.38, -0.48))],
    }
    NUMERALS = ["XII", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI"]
    R_NUM = 0.785 * (size * 0.5)
    ch_h = 0.145 * (size * 0.5)
    ch_sp = 0.072 * (size * 0.5)
    stroke_px = 0.0125 * (size * 0.5)

    for idx, num in enumerate(NUMERALS):
        # 12 o'clock is +Y (angle = pi/2), going clockwise
        theta = pi * 0.5 - idx * (tau / 12.0)
        # Local basis: radial outward = (cos, sin), tangent right = (sin, -cos)
        rx_v, ry_v = cos(theta), sin(theta)
        tx_v, ty_v = sin(theta), -cos(theta)
        # Flip bottom numerals (IV, V, VI, VII, VIII) upright so every numeral reads cleanly to the eye!
        if idx in (4, 5, 6, 7, 8):
            rx_v, ry_v = -rx_v, -ry_v
            tx_v, ty_v = -tx_v, -ty_v
        bx = cx + R_NUM * cos(theta)
        by = cy + R_NUM * sin(theta)
        n_chars = len(num)
        for ci, ch in enumerate(num):
            off_t = (ci - (n_chars - 1) * 0.5) * ch_sp
            for (u0, v0), (u1, v1) in GLYPHS[ch]:
                p0x = bx + (off_t + u0 * ch_sp * 1.15) * tx_v + (v0 * ch_h) * rx_v
                p0y = by + (off_t + u0 * ch_sp * 1.15) * ty_v + (v0 * ch_h) * ry_v
                p1x = bx + (off_t + u1 * ch_sp * 1.15) * tx_v + (v1 * ch_h) * rx_v
                p1y = by + (off_t + u1 * ch_sp * 1.15) * ty_v + (v1 * ch_h) * ry_v
                _draw_segment(ink, p0x, p0y, p1x, p1y, stroke_px, xx, yy)

    img[ink, :3] = (0.04, 0.038, 0.035)
    img[gold, :3] = (0.78, 0.58, 0.20)

    bl_img = bpy.data.images.new("DialRoman2K", width=size, height=size, alpha=True)
    bl_img.pixels.foreach_set(img.ravel())
    bl_img.pack()
    return bl_img


def build_blueprint_image(w: int = 1024, h: int = 768) -> bpy.types.Image:
    """Vintage Swiss escapement technical patent drawing for wall frame & desk book."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[..., 0], img[..., 1], img[..., 2], img[..., 3] = 0.84, 0.77, 0.63, 1.0
    ink = np.zeros((h, w), dtype=bool)
    # Border & crosshairs
    ink |= ((np.abs(u - 0.06) < 0.004) | (np.abs(u - 0.94) < 0.004)) & (v > 0.06) & (v < 0.94)
    ink |= ((np.abs(v - 0.06) < 0.005) | (np.abs(v - 0.94) < 0.005)) & (u > 0.06) & (u < 0.94)
    for cx_f, cy_f, rad in [(0.36, 0.52, 0.22), (0.68, 0.56, 0.14), (0.64, 0.30, 0.10)]:
        dx = (u - cx_f) * (w / h)
        dy = v - cy_f
        rr = np.sqrt(dx * dx + dy * dy)
        ang = np.arctan2(dy, dx)
        ink |= (np.abs(rr - rad) < 0.004) | (np.abs(rr - rad * 0.72) < 0.003) | (np.abs(rr - rad * 0.20) < 0.003)
        ink |= (rr < rad * 1.06) & (rr > rad * 0.94) & (np.sin(ang * 24.0) > 0.5)
        ink |= ((np.abs(dx) < 0.002) | (np.abs(dy) < 0.002)) & (rr < rad * 1.15)
    img[ink, :3] = (0.18, 0.13, 0.09)
    bl_img = bpy.data.images.new("HorologyBlueprint", width=w, height=h, alpha=True)
    bl_img.pixels.foreach_set(img.ravel())
    bl_img.pack()
    return bl_img


# ---------------------------------------------------------------------------
# PBR Material Library
# ---------------------------------------------------------------------------
def make_pbr(
    name, rgb, rough=0.25, metal=0.0, coat=0.0, coat_rough=0.12, aniso=0.0,
    sheen=0.0, spec=0.5, bump=None, rough_var=0.0, transmission=0.0, ior=1.45,
):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = coat_rough
    bsdf.inputs["Anisotropic"].default_value = aniso
    bsdf.inputs["Specular IOR Level"].default_value = spec
    if sheen > 0:
        bsdf.inputs["Sheen Weight"].default_value = sheen
        bsdf.inputs["Sheen Roughness"].default_value = 0.60
        if "Sheen Tint" in bsdf.inputs:
            bsdf.inputs["Sheen Tint"].default_value = (min(1.0, rgb[0] * 5.0), min(1.0, rgb[1] * 3.0), min(1.0, rgb[2] * 3.5), 1.0)
    if transmission > 0:
        bsdf.inputs["Transmission Weight"].default_value = transmission
        bsdf.inputs["IOR"].default_value = ior
    if bump or rough_var > 0:
        scale, detail, strength, dist, stretch = bump or (80.0, 6.0, 0.0, 0.001, (1.0, 1.0, 1.0))
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = stretch
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = scale
        ns.inputs["Detail"].default_value = detail
        ns.inputs["Roughness"].default_value = 0.60
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])
        if strength > 0:
            bp = nt.nodes.new("ShaderNodeBump")
            bp.inputs["Strength"].default_value = strength
            bp.inputs["Distance"].default_value = dist
            nt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
            nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
        if rough_var > 0:
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["From Min"].default_value = 0.25
            mr.inputs["From Max"].default_value = 0.75
            mr.inputs["To Min"].default_value = max(0.02, rough - rough_var)
            mr.inputs["To Max"].default_value = min(0.95, rough + rough_var)
            nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    return m


def make_leather_mat(name, rgb=(0.014, 0.040, 0.026)):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Specular IOR Level"].default_value = 0.26
    bsdf.inputs["Coat Weight"].default_value = 0.06
    bsdf.inputs["Coat Roughness"].default_value = 0.48
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 145.0
    vor.feature = "SMOOTH_F1"
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 18.0
    ns.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.25
    bp.inputs["Distance"].default_value = 0.0025
    nt.links.new(vor.outputs["Distance"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.25
    mr.inputs["From Max"].default_value = 0.75
    mr.inputs["To Min"].default_value = 0.44
    mr.inputs["To Max"].default_value = 0.68
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    return m


def make_guilloche_gold_mat(name):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.87, 0.66, 0.24, 1.0)
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 0.21
    bsdf.inputs["Anisotropic"].default_value = 0.55
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "RINGS"
    wv.rings_direction = "Z"
    wv.inputs["Scale"].default_value = 30.0
    wv.inputs["Distortion"].default_value = 2.0
    wv.inputs["Detail"].default_value = 3.0
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.16
    bp.inputs["Distance"].default_value = 0.0012
    nt.links.new(wv.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_walnut_mat(name, dark=(0.044, 0.022, 0.011), mid=(0.112, 0.058, 0.027), light=(0.195, 0.106, 0.052)):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Coat Weight"].default_value = 0.22
    bsdf.inputs["Coat Roughness"].default_value = 0.24
    bsdf.inputs["Specular IOR Level"].default_value = 0.44
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.08, 0.90, 0.45)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 4.2
    ns.inputs["Detail"].default_value = 11.0
    ns.inputs["Roughness"].default_value = 0.62
    ns.inputs["Distortion"].default_value = 1.4
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.24
    ramp.color_ramp.elements[0].color = (*dark, 1.0)
    e1 = ramp.color_ramp.elements.new(0.54)
    e1.color = (*mid, 1.0)
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = (*light, 1.0)
    nt.links.new(ns.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.2
    mr.inputs["From Max"].default_value = 0.8
    mr.inputs["To Min"].default_value = 0.25
    mr.inputs["To Max"].default_value = 0.43
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.09
    bp.inputs["Distance"].default_value = 0.0025
    nt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_img_mat(name, img, rough=0.20, coat=0.50):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.08
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return m


# Materials
mat_gold_case = make_pbr("M_Gold_Polished", (0.88, 0.67, 0.25), rough=0.13, metal=1.0, aniso=0.25,
                         bump=(120.0, 5.0, 0.015, 0.0005, (1.0, 1.0, 1.0)), rough_var=0.04)
mat_guilloche = make_guilloche_gold_mat("M_Gold_Guilloche")
mat_brass_gear = make_pbr("M_Brass_Gear", (0.92, 0.68, 0.24), rough=0.17, metal=1.0, aniso=0.40,
                          bump=(180.0, 6.0, 0.018, 0.0004, (1.0, 1.0, 1.0)), rough_var=0.04)
mat_rose_gold = make_pbr("M_Rose_Gold", (0.92, 0.56, 0.36), rough=0.16, metal=1.0, aniso=0.35, rough_var=0.04)
mat_brass_dark = make_pbr("M_Brass_Antique", (0.46, 0.33, 0.12), rough=0.29, metal=1.0, aniso=0.25,
                          bump=(90.0, 8.0, 0.04, 0.0008, (1.0, 1.0, 1.0)), rough_var=0.06)
mat_steel_bright = make_pbr("M_Steel_Polished", (0.85, 0.87, 0.90), rough=0.11, metal=1.0, aniso=0.35, rough_var=0.03)
mat_steel_plate = make_pbr("M_Rhodium_Plate", (0.025, 0.028, 0.036), rough=0.32, metal=1.0, aniso=0.45,
                           bump=(260.0, 6.0, 0.055, 0.0005, (1.0, 1.0, 1.0)), rough_var=0.05)
mat_blued_steel = make_pbr("M_Blued_Steel", (0.008, 0.065, 0.36), rough=0.07, metal=0.98, coat=0.55, coat_rough=0.02)
mat_ruby = make_pbr("M_Ruby_Jewel", (0.90, 0.015, 0.06), rough=0.015, transmission=0.92, ior=1.77, coat=0.50, coat_rough=0.015)

# Haute-Horlogerie Double-Sided Anti-Reflective (AR) Sapphire Crystal Shader:
# 94% razor-clear optical transparency in center + crisp subtle sapphire edge-Fresnel glint so EVERY gear & hand reads tack-sharp!
mat_crystal = bpy.data.materials.new("M_AR_Sapphire_Crystal")
_nt_c = mat_crystal.node_tree
_nt_c.nodes.clear()
_out_c = _nt_c.nodes.new("ShaderNodeOutputMaterial")
_mix_c = _nt_c.nodes.new("ShaderNodeMixShader")
_trans_c = _nt_c.nodes.new("ShaderNodeBsdfTransparent")
_trans_c.inputs["Color"].default_value = (0.992, 0.996, 1.0, 1.0)
_gloss_c = _nt_c.nodes.new("ShaderNodeBsdfGlossy")
_gloss_c.inputs["Color"].default_value = (0.86, 0.93, 1.0, 1.0)
_gloss_c.inputs["Roughness"].default_value = 0.018
_lw_c = _nt_c.nodes.new("ShaderNodeLayerWeight")
_lw_c.inputs["Blend"].default_value = 0.14
_math_c = _nt_c.nodes.new("ShaderNodeMath")
_math_c.operation = "MULTIPLY"
_math_c.inputs[1].default_value = 0.22
_nt_c.links.new(_lw_c.outputs["Fresnel"], _math_c.inputs[0])
_nt_c.links.new(_math_c.outputs["Value"], _mix_c.inputs["Fac"])
_nt_c.links.new(_trans_c.outputs["BSDF"], _mix_c.inputs[1])
_nt_c.links.new(_gloss_c.outputs["BSDF"], _mix_c.inputs[2])
_nt_c.links.new(_mix_c.outputs["Shader"], _out_c.inputs["Surface"])

mat_ebony = make_pbr("M_Ebony_Loupe", (0.010, 0.009, 0.009), rough=0.20, coat=0.32, coat_rough=0.14,
                     bump=(140.0, 5.0, 0.025, 0.0005, (1.0, 1.0, 1.0)), rough_var=0.04)
mat_matte_black_lamp = make_pbr("M_Lamp_Obsidian_Enamel", (0.016, 0.018, 0.020), rough=0.28, metal=0.25, coat=0.45, coat_rough=0.16)
# Ultra-clear hand-blown museum cloche glass (crisp edge Fresnel reflections, crystal-clear interior view of brass escapement!)
mat_cloche_glass = bpy.data.materials.new("M_Cloche_Glass")
_nt_cl = mat_cloche_glass.node_tree
_nt_cl.nodes.clear()
_out_cl = _nt_cl.nodes.new("ShaderNodeOutputMaterial")
_mix_cl = _nt_cl.nodes.new("ShaderNodeMixShader")
_tr_cl = _nt_cl.nodes.new("ShaderNodeBsdfTransparent")
_tr_cl.inputs["Color"].default_value = (0.985, 0.99, 0.995, 1.0)
_gl_cl = _nt_cl.nodes.new("ShaderNodeBsdfGlossy")
_gl_cl.inputs["Color"].default_value = (0.96, 0.98, 1.0, 1.0)
_gl_cl.inputs["Roughness"].default_value = 0.025
_lw_cl = _nt_cl.nodes.new("ShaderNodeLayerWeight")
_lw_cl.inputs["Blend"].default_value = 0.28
_mt_cl = _nt_cl.nodes.new("ShaderNodeMath")
_mt_cl.operation = "MULTIPLY"
_mt_cl.inputs[1].default_value = 0.48
_nt_cl.links.new(_lw_cl.outputs["Fresnel"], _mt_cl.inputs[0])
_nt_cl.links.new(_mt_cl.outputs["Value"], _mix_cl.inputs["Fac"])
_nt_cl.links.new(_tr_cl.outputs["BSDF"], _mix_cl.inputs[1])
_nt_cl.links.new(_gl_cl.outputs["BSDF"], _mix_cl.inputs[2])
_nt_cl.links.new(_mix_cl.outputs["Shader"], _out_cl.inputs["Surface"])
mat_leather_mat = make_leather_mat("M_Leather_BenchMat")
mat_velvet = make_pbr("M_Velvet_Cradle", (0.032, 0.003, 0.006), rough=0.94, sheen=0.22, spec=0.05,
                      bump=(360.0, 10.0, 0.16, 0.0012, (1.0, 1.0, 1.0)), rough_var=0.04)
mat_walnut = make_walnut_mat("M_Walnut_Bench")
mat_cabinet = make_walnut_mat("M_Cabinet_Mahogany", dark=(0.055, 0.018, 0.010), mid=(0.135, 0.044, 0.022), light=(0.22, 0.075, 0.036))
mat_wainscot = make_walnut_mat("M_Walnut_Wall", dark=(0.036, 0.020, 0.010), mid=(0.088, 0.048, 0.024), light=(0.148, 0.084, 0.042))
mat_stitch = make_pbr("M_Linen_Stitch", (0.76, 0.66, 0.46), rough=0.72)
mat_ivory_label = make_pbr("M_Ivory_Label", (0.86, 0.80, 0.66), rough=0.68)
mat_book_navy = make_pbr("M_Book_Navy", (0.025, 0.045, 0.095), rough=0.62, bump=(120.0, 8.0, 0.08, 0.0015, (1.0, 1.0, 1.0)))
mat_book_burg = make_pbr("M_Book_Burgundy", (0.14, 0.022, 0.025), rough=0.60, bump=(120.0, 8.0, 0.08, 0.0015, (1.0, 1.0, 1.0)))
mat_pages = make_pbr("M_Book_Pages", (0.82, 0.76, 0.62), rough=0.78, bump=(200.0, 6.0, 0.12, 0.002, (1.0, 1.0, 16.0)))
mat_dial = make_img_mat("M_Dial_Enamel", build_dial_image(1536), rough=0.16, coat=0.55)
mat_blueprint = make_img_mat("M_Blueprint_Art", build_blueprint_image(), rough=0.74, coat=0.05)

# Rich Victorian cased emerald-glass banker's shade (deep jewel emerald, realistic warm inner glow!)
mat_lamp_shade = bpy.data.materials.new("M_Lamp_Emerald")
_b_sh = mat_lamp_shade.node_tree.nodes["Principled BSDF"]
_b_sh.inputs["Base Color"].default_value = (0.005, 0.14, 0.042, 1.0)
_b_sh.inputs["Roughness"].default_value = 0.06
_b_sh.inputs["Coat Weight"].default_value = 1.0
_b_sh.inputs["Coat Roughness"].default_value = 0.03
_b_sh.inputs["Transmission Weight"].default_value = 0.35
_b_sh.inputs["IOR"].default_value = 1.52
_b_sh.inputs["Emission Color"].default_value = (0.015, 0.22, 0.065, 1.0)
_b_sh.inputs["Emission Strength"].default_value = 0.42

mat_bulb_glow = bpy.data.materials.new("M_Tungsten_Glow")
_bsdf_g = mat_bulb_glow.node_tree.nodes["Principled BSDF"]
_bsdf_g.inputs["Base Color"].default_value = (1.0, 0.82, 0.46, 1.0)
_bsdf_g.inputs["Emission Color"].default_value = (1.0, 0.78, 0.40, 1.0)
_bsdf_g.inputs["Emission Strength"].default_value = 28.0


# ---------------------------------------------------------------------------
# Geometry Helpers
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


def finish_mesh(name, bm, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    if mat:
        me.materials.append(mat)
    return link(name, me, pos=pos, rot=rot, parent=parent)


def make_box(name, sx, sy, z0, z1, bevel, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, segs=3):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z = z0 if v.co.z < 0 else z1
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent)


def make_uv_plane_box(name, sx, sy, z0, z1, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None):
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z = z0 if v.co.z < 0 else z1
    for f in bm.faces:
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x / sx + 0.5, lp.vert.co.y / sy + 0.5)
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=False)


def make_lathe(name, profile, segs, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, close_ends=True):
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r <= 1e-5:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            rings.append([bm.verts.new((r * cos(tau * i / segs), r * sin(tau * i / segs), z)) for i in range(segs)])
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        if len(r0) == 1 and len(r1) == segs:
            for i in range(segs):
                bm.faces.new((r0[0], r1[(i + 1) % segs], r1[i]))
        elif len(r0) == segs and len(r1) == 1:
            for i in range(segs):
                bm.faces.new((r0[i], r0[(i + 1) % segs], r1[0]))
        elif len(r0) == segs and len(r1) == segs:
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
    if close_ends:
        if len(rings[0]) == segs:
            bm.faces.new(list(reversed(rings[0])))
        if len(rings[-1]) == segs:
            bm.faces.new(rings[-1])
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent)


def make_gear(name, r_pitch, teeth, thickness, rim_width, hub_r, spokes, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None):
    bm = bmesh.new()
    addendum = (tau * r_pitch / teeth) * 0.28
    dedendum = addendum * 1.15
    r_out = r_pitch + addendum
    r_root = max(hub_r + 0.05, r_pitch - dedendum)
    r_inner = max(hub_r + 0.04, r_root - rim_width)

    outer_pts = []
    for i in range(teeth):
        a0 = tau * i / teeth
        da = tau / teeth
        outer_pts.append((r_root * cos(a0), r_root * sin(a0)))
        outer_pts.append((r_out * cos(a0 + da * 0.18), r_out * sin(a0 + da * 0.18)))
        outer_pts.append((r_out * cos(a0 + da * 0.46), r_out * sin(a0 + da * 0.46)))
        outer_pts.append((r_root * cos(a0 + da * 0.64), r_root * sin(a0 + da * 0.64)))

    n_out = len(outer_pts)
    z0, z1 = -thickness * 0.5, thickness * 0.5
    v_ob = [bm.verts.new((x, y, z0)) for x, y in outer_pts]
    v_ot = [bm.verts.new((x, y, z1)) for x, y in outer_pts]
    v_ib, v_it = [], []
    for i in range(n_out):
        a = atan2(outer_pts[i][1], outer_pts[i][0])
        v_ib.append(bm.verts.new((r_inner * cos(a), r_inner * sin(a), z0)))
        v_it.append(bm.verts.new((r_inner * cos(a), r_inner * sin(a), z1)))
    for i in range(n_out):
        ni = (i + 1) % n_out
        bm.faces.new((v_ob[i], v_ob[ni], v_ot[ni], v_ot[i]))
        bm.faces.new((v_it[i], v_it[ni], v_ib[ni], v_ib[i]))
        bm.faces.new((v_ot[i], v_ot[ni], v_it[ni], v_it[i]))
        bm.faces.new((v_ib[i], v_ib[ni], v_ob[ni], v_ob[i]))
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=28, radius1=hub_r, radius2=hub_r, depth=thickness * 1.35)
    spoke_len = r_inner - hub_r * 0.65
    spoke_w = max(0.05, r_pitch * 0.088)
    for si in range(spokes):
        sa = tau * si / spokes
        mat_s = Matrix.Translation((cos(sa) * (hub_r * 0.65 + spoke_len * 0.5), sin(sa) * (hub_r * 0.65 + spoke_len * 0.5), 0.0))
        mat_r = Matrix.Rotation(sa, 4, "Z")
        mat_sc = Matrix.Diagonal((spoke_len + 0.04, spoke_w, thickness * 0.78, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=mat_s @ mat_r @ mat_sc)
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=False)


def make_ring_uv_disc(name, r_in, r_out, z0, z1, segs, mat, pos=(0, 0, 0), parent=None):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    v_ib = [bm.verts.new((r_in * cos(tau * i / segs), r_in * sin(tau * i / segs), z0)) for i in range(segs)]
    v_ob = [bm.verts.new((r_out * cos(tau * i / segs), r_out * sin(tau * i / segs), z0)) for i in range(segs)]
    v_it = [bm.verts.new((r_in * cos(tau * i / segs), r_in * sin(tau * i / segs), z1)) for i in range(segs)]
    v_ot = [bm.verts.new((r_out * cos(tau * i / segs), r_out * sin(tau * i / segs), z1)) for i in range(segs)]
    for i in range(segs):
        ni = (i + 1) % segs
        f_top = bm.faces.new((v_it[i], v_ot[i], v_ot[ni], v_it[ni]))
        for lp in f_top.loops:
            co = lp.vert.co
            lp[uv_layer].uv = (0.5 + co.x / (2.0 * r_out), 0.5 + co.y / (2.0 * r_out))
        bm.faces.new((v_ob[i], v_ib[i], v_ib[ni], v_ob[ni]))
        bm.faces.new((v_ob[i], v_ob[ni], v_ot[ni], v_ot[i]))
        bm.faces.new((v_it[i], v_it[ni], v_ib[ni], v_ib[i]))
    return finish_mesh(name, bm, mat, pos=pos, parent=parent, smooth=True)


def make_curve_tube(name, pts, radius, mat, parent=None, bevel_res=6):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = bevel_res
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for idx, (x, y, z) in enumerate(pts):
        sp.points[idx].co = (x, y, z, 1.0)
    cu.materials.append(mat)
    return link(name, cu, parent=parent)


# ---------------------------------------------------------------------------
# 01 / RICH HOROLOGIST STUDIO ENVIRONMENT (Bench, Mat, Apothecary Cabinet, Lamp, Books, Framed Blueprint!)
# ---------------------------------------------------------------------------
group("01_Environment")
MAT_Z = 0.28

make_box("E01_Walnut_Workbench", 120.0, 62.0, -3.6, 0.0, 0.20, mat_walnut, pos=(0.0, 6.0, 0.0), segs=4)
make_box("E02_Brass_Bench_Trim", 119.2, 61.2, -3.95, -3.62, 0.04, mat_brass_dark, pos=(0.0, 6.0, 0.0), segs=2)

# Stitched deep racing-green leather mat (Y = -13.5 .. +7.5)
mat_root = link("E03_Leather_Mat_Root", pos=(0.0, -3.0, 0.0))
mw, md = 36.0, 21.0
make_box("E03a_Leather_Mat", mw, md, 0.0, MAT_Z, 0.10, mat_leather_mat, parent=mat_root, segs=4)
for sx_i in range(-25, 26):
    sx = sx_i * 0.67
    for sy_e in (-md * 0.5 + 0.65, md * 0.5 - 0.65):
        make_box(f"E03s_h_{sx_i}_{int(sy_e)}", 0.34, 0.065, MAT_Z - 0.01, MAT_Z + 0.03, 0.014, mat_stitch,
                 pos=(sx, sy_e, 0.0), parent=mat_root, segs=2)
for sy_i in range(-14, 15):
    sy = sy_i * 0.67
    for sx_e in (-mw * 0.5 + 0.65, mw * 0.5 - 0.65):
        make_box(f"E03s_v_{sy_i}_{int(sx_e)}", 0.065, 0.34, MAT_Z - 0.01, MAT_Z + 0.03, 0.014, mat_stitch,
                 pos=(sx_e, sy, 0.0), parent=mat_root, segs=2)

# Paneled Study Wainscot Wall (Y = 38.5 -> cleanly behind bench back at Y=37.0!)
wall_root = link("E04_Study_Wall", pos=(0.0, 38.5, 0.0))
make_box("E04a_Wall_Back", 140.0, 2.0, -5.0, 64.0, 0.05, mat_wainscot, parent=wall_root, segs=2)
make_box("E04b_Chair_Rail", 138.0, 2.8, 17.0, 19.4, 0.18, mat_walnut, pos=(0.0, -1.4, 0.0), parent=wall_root, segs=3)
make_box("E04c_Brass_Bead", 138.0, 0.6, 19.3, 19.8, 0.05, mat_gold_case, pos=(0.0, -2.6, 0.0), parent=wall_root, segs=2)
for wi in range(-2, 3):
    wx = wi * 22.0
    make_box(f"E04d_Stile_{wi}", 3.0, 1.8, 0.0, 58.0, 0.12, mat_wainscot, pos=(wx - 11.0, -1.2, 0.0), parent=wall_root, segs=3)
    make_box(f"E04e_Panel_{wi}", 16.0, 1.1, 2.2, 15.5, 0.22, mat_wainscot, pos=(wx, -1.1, 0.0), parent=wall_root, segs=3)

# Framed Vintage Escapement Patent Blueprint hanging cleanly on back wall (100% framed with all 4 corners visible!)
bp_frame = link("E04f_Framed_Blueprint", pos=(-1.2, -1.8, 7.6), rot=(radians(90), 0.0, 0.0), parent=wall_root)
make_box("E04g_Frame_Outer", 13.6, 9.2, -0.65, 0.2, 0.14, mat_walnut, parent=bp_frame, segs=3)
make_box("E04h_Frame_Gold",  12.3, 8.0, -0.25, 0.30, 0.05, mat_gold_case, parent=bp_frame, segs=2)
make_uv_plane_box("E04i_Blueprint_Print", 11.4, 7.1, 0.15, 0.36, mat_blueprint, parent=bp_frame)

# E05: Refined Vintage Brass & Matte-Obsidian Architect Watchmaker Desk Lamp (swings gracefully inward into upper-left!)
lamp_root = link("E05_Atelier_Desk_Lamp", pos=(-18.2, 16.5, 0.005), rot=(0.0, 0.0, radians(36)))
make_lathe("E05a_Lamp_Base", [
    (0.0, 0.0), (3.8, 0.0), (3.8, 0.35), (3.35, 0.72), (2.65, 0.95),
    (1.40, 1.25), (0.82, 1.75), (0.55, 2.2), (0.40, 8.6), (0.58, 9.0), (0.0, 9.2)
], 64, mat_brass_dark, parent=lamp_root)
# Articulated brass gooseneck curving cleanly into upper-left frame
arm_pts = [(0.0, 0.0, 8.6), (0.0, -1.8, 10.2), (0.0, -4.0, 10.4), (0.0, -5.0, 9.5)]
make_curve_tube("E05b_Lamp_Gooseneck", arm_pts, 0.22, mat_brass_dark, parent=lamp_root, bevel_res=8)
# Sleek spun-metal matte-obsidian conical shade with brushed-gold inner reflector lip!
shade_root = link("E05c_Lamp_Shade_Pivot", pos=(0.0, -5.0, 9.3), rot=(radians(28), 0.0, 0.0), parent=lamp_root)
make_lathe("E05d_Cone_Shade_Outer", [
    (0.0, 2.0), (0.70, 1.95), (1.08, 1.40), (2.10, 0.48), (3.40, -0.78), (3.55, -0.96),
    (3.40, -1.04), (1.96, 0.36), (0.95, 1.30), (0.0, 1.68)
], 64, mat_matte_black_lamp, parent=shade_root)
make_lathe("E05e_Shade_Gold_Rim", [
    (3.38, -1.00), (3.58, -1.00), (3.58, -0.84), (3.38, -0.84)
], 64, mat_gold_case, parent=shade_root, close_ends=False)
make_lathe("E05f_Warm_Bulb", [(0.0, -0.32), (0.68, 0.04), (0.72, 0.70), (0.38, 1.18), (0.0, 1.28)], 28, mat_bulb_glow, parent=shade_root)

# E06: Horologist's Museum Glass Bell Cloche with Antique Brass Escapement Sculpture (replaces cheap blocky drawer cabinet!)
cloche_root = link("E06_Horology_Bell_Cloche", pos=(16.5, 16.2, 0.005), rot=(0.0, 0.0, radians(-18.0)))
# Stepped turned dark-walnut & brass-inlaid circular display base
make_lathe("E06a_Cloche_Walnut_Base", [
    (0.0, 0.0), (5.6, 0.0), (5.6, 0.48), (5.2, 0.72), (5.05, 1.35), (4.72, 1.62), (0.0, 1.62)
], 72, mat_wainscot, parent=cloche_root)
make_lathe("E06b_Cloche_Brass_Ring", [
    (4.68, 1.58), (4.86, 1.58), (4.86, 1.76), (4.68, 1.76)
], 72, mat_gold_case, parent=cloche_root, close_ends=False)
# Miniature brass vertical table-regulator movement mounted inside the bell cloche!
make_lathe("E06c_Sculpture_Pillar_L", [(0.0, 1.62), (0.34, 1.62), (0.24, 2.2), (0.20, 7.6), (0.32, 8.0), (0.0, 8.1)], 24, mat_brass_dark, pos=(-1.6, 0.0, 0.0), parent=cloche_root)
make_lathe("E06d_Sculpture_Pillar_R", [(0.0, 1.62), (0.34, 1.62), (0.24, 2.2), (0.20, 7.6), (0.32, 8.0), (0.0, 8.1)], 24, mat_brass_dark, pos=(1.6, 0.0, 0.0), parent=cloche_root)
make_box("E06e_Sculpture_Arch", 4.1, 0.9, 7.8, 8.35, 0.08, mat_gold_case, parent=cloche_root, segs=2)
make_gear("E06f_Cloche_Gear_1", 1.75, 32, 0.24, 0.26, 0.36, 5, mat_gold_case, pos=(0.0, 0.0, 5.2), rot=(radians(90), 0, 0), parent=cloche_root)
make_gear("E06g_Cloche_Gear_2", 1.15, 22, 0.22, 0.20, 0.26, 4, mat_rose_gold, pos=(1.35, -0.32, 3.4), rot=(radians(90), 0, 0), parent=cloche_root)
make_gear("E06h_Cloche_Gear_3", 0.92, 18, 0.20, 0.16, 0.22, 4, mat_steel_bright, pos=(-1.25, 0.30, 6.4), rot=(radians(90), 0, 0), parent=cloche_root)
# Hand-blown crystal bell dome enclosing the brass escapement
dome_prof = []
for di in range(18):
    t = di / 17.0
    if t < 0.62:
        r_d = 4.52
        z_d = 1.64 + (t / 0.62) * 8.2
    else:
        a_d = (t - 0.62) / 0.38 * (pi * 0.5)
        r_d = 4.52 * cos(a_d)
        z_d = 9.84 + 4.35 * sin(a_d)
    dome_prof.append((r_d, z_d))
for di in range(17, -1, -1):
    t = di / 17.0
    if t < 0.62:
        r_d = 4.38
        z_d = 1.64 + (t / 0.62) * 8.2
    else:
        a_d = (t - 0.62) / 0.38 * (pi * 0.5)
        r_d = 4.38 * cos(a_d)
        z_d = 9.84 + 4.20 * sin(a_d)
    dome_prof.append((r_d, z_d))
make_lathe("E06i_Glass_Bell_Dome", dome_prof, 64, mat_cloche_glass, parent=cloche_root, close_ends=False)
make_lathe("E06j_Dome_Finial", [(0.0, 14.15), (0.36, 14.22), (0.58, 14.72), (0.42, 15.18), (0.0, 15.32)], 28, mat_gold_case, parent=cloche_root)

# E07: Slim Vintage Horology Ledger resting quietly at back-left (zero crowding, generous space around watch!)
bk_root = link("E07_Horology_Ledger", pos=(-5.2, 23.5, 0.005), rot=(0.0, 0.0, radians(10.0)))
make_box("E07a_Ledger_Cover", 12.2, 8.8, 0.0, 1.55, 0.12, mat_book_navy, parent=bk_root, segs=3)
make_box("E07b_Ledger_Pages", 11.5, 8.1, 0.18, 1.38, 0.03, mat_pages, pos=(0.35, -0.25, 0.0), parent=bk_root, segs=2)
for sp_x in (-3.6, -1.2, 1.2, 3.6):
    make_box(f"E07g_Rib_{int(sp_x * 10)}", 0.22, 0.14, 0.12, 1.44, 0.03, mat_gold_case, pos=(sp_x, -4.42, 0.0), parent=bk_root, segs=2)


# ---------------------------------------------------------------------------
# 02 / HERO: Antique Skeleton Mechanical Pocket Watch (Tilted 34 deg for Razor-Sharp Macro Detail!)
# ---------------------------------------------------------------------------
group("02_Hero_Pocket_Watch")

cradle_root = link("H00_Display_Cradle", pos=(-0.4, -2.5, MAT_Z + 0.005), rot=(0.0, 0.0, radians(5)))
make_box("H00a_Cradle_Brass_Plinth", 9.8, 8.6, 0.0, 0.44, 0.09, mat_brass_dark, parent=cradle_root, segs=3)

# Steeper 34-degree oxblood velvet easel wedge so watch face faces camera directly!
bm_wed = bmesh.new()
bmesh.ops.create_cube(bm_wed, size=1.0)
for v in bm_wed.verts:
    v.co.x *= 8.8
    v.co.y *= 7.6
    if v.co.z < 0:
        v.co.z = 0.42
    else:
        v.co.z = 1.15 if v.co.y < 0 else 6.15
bmesh.ops.bevel(bm_wed, geom=list(bm_wed.edges), offset=0.22, segments=4, affect="EDGES", clamp_overlap=True)
finish_mesh("H00b_Velvet_Wedge", bm_wed, mat_velvet, parent=cradle_root)

# Sculpted brass front cradle stop bar
make_box("H00c_Cradle_Stop_Lip", 4.6, 0.44, 0.98, 1.78, 0.08, mat_gold_case, pos=(0.0, -3.35, 0.0), parent=cradle_root, segs=3)

# Watch Root angled cleanly at 33.5 deg on velvet wedge!
WATCH_R = 3.65
watch_root = link(
    "H01_Pocket_Watch_Root",
    pos=(0.0, -0.05, 3.72),
    rot=(radians(33.5), 0.0, radians(-4.0)),
    parent=cradle_root,
)

# 1. Stepped 18K Gold Case (R = 3.65 cm)
case_profile = [
    (0.0, 0.0), (2.70, 0.0), (3.24, 0.10), (3.58, 0.28), (3.68, 0.50),
    (3.68, 0.90), (3.56, 1.08), (3.60, 1.16), (3.48, 1.30), (3.20, 1.34),
    (3.12, 1.28), (3.12, 0.30), (0.0, 0.22),
]
make_lathe("H01a_Gold_Watch_Case", case_profile, 96, mat_gold_case, parent=watch_root)

for fi in range(72):
    fa = tau * fi / 72
    make_box(f"H01b_Flute_{fi}", 0.055, 0.09, 0.48, 0.90, 0.015, mat_gold_case,
             pos=(3.67 * cos(fa), 3.67 * sin(fa), 0.0), rot=(0.0, 0.0, fa), parent=watch_root, segs=2)

# Winding Crown, Pendant Neck & Bow Ring
stem_root = link("H01c_Crown_Stem", pos=(0.0, WATCH_R + 0.05, 0.68), rot=(radians(-90), 0.0, 0.0), parent=watch_root)
make_lathe("H01d_Pendant_Neck", [
    (0.48, 0.0), (0.52, 0.22), (0.35, 0.44), (0.44, 0.62), (0.29, 0.78),
    (0.60, 0.92), (0.66, 1.20), (0.56, 1.40), (0.22, 1.50), (0.0, 1.52)
], 48, mat_gold_case, parent=stem_root)
for ki in range(24):
    ka = tau * ki / 24
    make_box(f"H01e_Crown_Knurl_{ki}", 0.05, 0.07, 0.96, 1.36, 0.012, mat_gold_case,
             pos=(0.64 * cos(ka), 0.64 * sin(ka), 0.0), rot=(0.0, 0.0, ka), parent=stem_root, segs=2)

bow_pts = []
for bi in range(33):
    ba = radians(-135) + radians(270) * (bi / 32.0)
    bow_pts.append((1.22 * sin(ba), WATCH_R + 1.08 + 0.96 * cos(ba), 0.68))
make_curve_tube("H01f_Watch_Bow", bow_pts, 0.115, mat_gold_case, parent=watch_root, bevel_res=8)

# 2. Dark Gunmetal Mainplate & Multi-Layer Skeleton Movement (8 Gears + Hairspring + Escapement + 7 Rubies!)
make_lathe("H01g_Dark_Mainplate", [(0.0, 0.23), (3.06, 0.23), (3.06, 0.34), (0.0, 0.34)], 72, mat_steel_plate, parent=watch_root)

gear_specs = [
    ("H02a_Barrel_Wheel",   (-0.88,  0.90, 0.44), 1.00, 38, 0.13, 0.18, 0.28, 6, mat_brass_gear),
    ("H02b_Center_Wheel",   ( 0.00,  0.00, 0.58), 1.08, 42, 0.12, 0.18, 0.30, 5, mat_rose_gold),
    ("H02c_Third_Wheel",    ( 1.16,  0.66, 0.46), 0.74, 28, 0.11, 0.14, 0.22, 5, mat_steel_bright),
    ("H02d_Fourth_Wheel",   ( 0.00, -1.32, 0.46), 0.70, 28, 0.11, 0.13, 0.20, 5, mat_brass_gear),
    ("H02e_Escape_Wheel",   (-1.22, -0.60, 0.58), 0.62, 20, 0.10, 0.11, 0.18, 4, mat_steel_bright),
    ("H02f_Ratchet_Wheel",  ( 1.00, -0.96, 0.58), 0.66, 24, 0.11, 0.13, 0.20, 5, mat_gold_case),
    ("H02g_Balance_Wheel",  (-0.10,  1.24, 0.72), 0.90, 24, 0.09, 0.12, 0.20, 3, mat_gold_case),
    ("H02k_Crown_Wheel",    ( 1.05,  1.45, 0.46), 0.48, 22, 0.10, 0.10, 0.15, 4, mat_steel_bright),
]
for gname, gpos, rp, nteeth, th, rw, hr, nsp, gmat in gear_specs:
    make_gear(gname, rp, nteeth, th, rw, hr, nsp, gmat, pos=gpos, parent=watch_root)

# Blued Balance Hairspring (3D Archimedes spiral)
coil_pts = []
for ci in range(130):
    t = ci / 129.0
    ang = t * tau * 4.8
    rad = 0.14 + t * 0.48
    coil_pts.append((-0.10 + rad * cos(ang), 1.24 + rad * sin(ang), 0.79))
make_curve_tube("H02h_Blued_Hairspring", coil_pts, 0.020, mat_blued_steel, parent=watch_root, bevel_res=4)

# Openwork Movement Bridges + Sub-Seconds Ring at 6 o'clock
make_box("H02i_Main_Bridge", 3.65, 0.46, 0.79, 0.88, 0.04, mat_gold_case, pos=(0.15, 0.0, 0.0), rot=(0, 0, radians(14)), parent=watch_root, segs=3)
make_box("H02j_Balance_Cock", 1.76, 0.42, 0.82, 0.91, 0.04, mat_rose_gold, pos=(-0.70, 1.24, 0.0), rot=(0, 0, radians(-8)), parent=watch_root, segs=3)
make_lathe("H02m_SubSec_Ring", [(0.62, 0.84), (0.72, 0.84), (0.72, 0.92), (0.62, 0.92)], 48, mat_gold_case, pos=(0.0, -1.32, 0.0), parent=watch_root, close_ends=False)

# 7 Glowing Synthetic Ruby Jewel Bearings in Gold Chatons + Blued Steel Screws
ruby_locs = [
    (0.00, 0.00, 0.89, 0.18),
    (-0.10, 1.24, 0.92, 0.17),
    (-0.88, 0.90, 0.53, 0.15),
    (1.16, 0.66, 0.54, 0.14),
    (0.00, -1.32, 0.54, 0.14),
    (-1.22, -0.60, 0.64, 0.13),
    (1.00, -0.96, 0.64, 0.13),
]
for ri, (rx, ry, rz, rr) in enumerate(ruby_locs):
    make_lathe(f"H02r_Chaton_{ri}", [(rr * 0.85, rz - 0.04), (rr * 1.42, rz - 0.04), (rr * 1.42, rz + 0.03), (rr * 0.85, rz + 0.03)],
               28, mat_gold_case, pos=(rx, ry, 0.0), parent=watch_root, close_ends=False)
    make_lathe(f"H02r_Ruby_{ri}", [(0.0, rz - 0.02), (rr, rz - 0.01), (rr, rz + 0.055), (rr * 0.55, rz + 0.085), (0.0, rz + 0.09)],
               28, mat_ruby, pos=(rx, ry, 0.0), parent=watch_root)

screw_locs = [(-1.38, -0.30, 0.88), (1.62, 0.36, 0.88), (-1.42, 1.32, 0.91), (1.44, -1.40, 0.36), (-1.54, -1.34, 0.36)]
for si, (sx, sy, sz) in enumerate(screw_locs):
    make_lathe(f"H02s_Screw_{si}", [(0.0, sz), (0.13, sz), (0.13, sz + 0.055), (0.08, sz + 0.07), (0.0, sz + 0.07)],
               20, mat_blued_steel, pos=(sx, sy, 0.0), parent=watch_root)

# 3. Outer Ivory Enamel Roman-Numeral Chapter Ring + Inner Gold Bezel
make_ring_uv_disc("H03a_Enamel_Chapter_Ring", 2.12, 3.10, 0.90, 0.97, 96, mat_dial, parent=watch_root)
make_lathe("H03b_Inner_Chapter_Bezel", [(2.08, 0.88), (2.16, 0.88), (2.16, 0.995), (2.08, 0.995)], 96, mat_gold_case, parent=watch_root, close_ends=False)

# 4. Heat-Blued Breguet Open-Moon Hands (10:10) + Sub-Seconds Hand!
def make_breguet_hand(name, length, width, z_lvl, angle_deg, mat, origin=(0.0, 0.0)):
    bm = bmesh.new()
    pts = [
        (-length * 0.22, -width * 0.42),
        (length * 0.16, -width * 0.72),
        (length, 0.0),
        (length * 0.16, width * 0.72),
        (-length * 0.22, width * 0.42),
    ]
    z0, z1 = z_lvl, z_lvl + 0.052
    vb = [bm.verts.new((x, y, z0)) for x, y in pts]
    vt = [bm.verts.new((x, y, z1)) for x, y in pts]
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)
    for i in range(len(pts)):
        ni = (i + 1) % len(pts)
        bm.faces.new((vb[i], vb[ni], vt[ni], vt[i]))
    ob = finish_mesh(name, bm, mat, pos=(origin[0], origin[1], 0.0), rot=(0, 0, radians(angle_deg)), parent=watch_root, smooth=False)
    # Iconic Breguet open-moon ring near tip
    if length > 1.2:
        moon_r = width * 1.45
        make_lathe(f"{name}_Moon", [(moon_r * 0.58, z0), (moon_r, z0), (moon_r, z1), (moon_r * 0.58, z1)],
                   28, mat, pos=(length * 0.68, 0.0, 0.0), parent=ob, close_ends=False)
    return ob

make_breguet_hand("H04a_Hour_Hand",   1.92, 0.14, 1.02, 150.0, mat_blued_steel)
make_breguet_hand("H04b_Minute_Hand", 2.78, 0.10, 1.11,  30.0, mat_blued_steel)
make_breguet_hand("H04d_SubSec_Hand", 0.56, 0.05, 0.94, -55.0, mat_blued_steel, origin=(0.0, -1.32))
make_lathe("H04c_Center_Pinion_Cap", [(0.0, 0.98), (0.22, 0.98), (0.22, 1.19), (0.14, 1.23), (0.0, 1.23)], 28, mat_gold_case, parent=watch_root)

# 5. Ultra-Clean Thin Watch Crystal Dome
crystal_prof = []
steps_c = 16
for i in range(steps_c + 1):
    t = i / steps_c
    r = 3.14 * sin(t * pi * 0.5)
    z = 1.25 + 0.30 * cos(t * pi * 0.5)
    crystal_prof.append((r, z))
for i in range(steps_c, -1, -1):
    t = i / steps_c
    r = 3.09 * sin(t * pi * 0.5)
    z = 1.22 + 0.28 * cos(t * pi * 0.5)
    crystal_prof.append((r, z))
make_lathe("H05_Watch_Crystal_Dome", crystal_prof, 72, mat_crystal, parent=watch_root, close_ends=False)

# 6. Hinged Open Hunter Cover with Engine-Turned Guilloche Gold Inner Surface
lid_hinge = link("H06_Hunter_Lid_Hinge", pos=(-3.64, 0.0, 1.10), rot=(0.0, radians(-118.0), 0.0), parent=watch_root)
lid_prof = [
    (0.0, 0.0), (2.45, 0.03), (3.32, 0.14), (3.62, 0.28), (3.62, 0.42),
    (3.48, 0.44), (3.42, 0.26), (2.40, 0.14), (0.0, 0.10)
]
make_lathe("H06a_Hunter_Lid_Shell", lid_prof, 72, mat_guilloche, pos=(3.64, 0.0, 0.0), parent=lid_hinge)


# ---------------------------------------------------------------------------
# 03 / HOROLOGIST FOREGROUND PROPS (0 Critical Clips!)
# ---------------------------------------------------------------------------
group("03_Horologist_Props")

# P01: Watchmaker's 10x Brass & Ebony Eye Loupe
loupe_root = link("P01_Watchmaker_Loupe", pos=(-9.6, -5.2, MAT_Z + 0.008), rot=(0.0, 0.0, radians(18)))
make_lathe("P01a_Loupe_Ebony_Body", [
    (2.25, 0.0), (2.32, 0.22), (2.02, 0.45), (1.66, 1.60),
    (1.44, 2.55), (1.54, 2.75), (1.30, 2.75), (1.30, 2.38),
    (1.48, 1.45), (1.85, 0.35), (2.06, 0.0)
], 64, mat_ebony, parent=loupe_root, close_ends=False)
make_lathe("P01b_Loupe_Brass_Bezel", [
    (1.32, 2.64), (1.58, 2.64), (1.62, 3.10), (1.38, 3.16), (1.24, 3.08), (1.24, 2.72)
], 64, mat_gold_case, parent=loupe_root, close_ends=False)
make_lathe("P01c_Loupe_Glass_Lens", [(0.0, 2.76), (1.22, 2.86), (1.22, 2.96), (0.0, 3.10)], 48, mat_crystal, parent=loupe_root)

# P02: Precision Horology Screwdrivers
sd_root = link("P02_Screwdrivers_Root", pos=(9.8, -5.6, MAT_Z + 0.008), rot=(0.0, 0.0, radians(-20)))
make_box("P02a_Tool_Rest_Back", 6.2, 0.65, 0.0, 0.56, 0.07, mat_brass_dark, pos=(0.0, 1.6, 0.0), parent=sd_root, segs=3)
make_box("P02a_Tool_Rest_Front", 6.2, 0.55, 0.0, 0.34, 0.06, mat_brass_dark, pos=(0.0, -2.6, 0.0), parent=sd_root, segs=3)
sd_colors = [
    ("Red",  make_pbr("M_SD_Band_Red", (0.58, 0.04, 0.05), rough=0.30, metal=0.2)),
    ("Blue", mat_blued_steel),
    ("Gold", mat_gold_case),
]
for idx, (cname, cmat) in enumerate(sd_colors):
    sx = (idx - 1) * 1.75
    sd_len = 8.4 + idx * 0.35
    s_ob = link(f"P02b_SD_{cname}", pos=(sx, 2.8, 0.90), rot=(radians(92.8), 0.0, 0.0), parent=sd_root)
    make_lathe(f"P02b_Shaft_{cname}", [
        (0.0, 0.0), (0.31, 0.0), (0.35, 0.42), (0.26, 0.60),
        (0.26, 4.8), (0.20, 5.2), (0.10, 5.4), (0.10, sd_len - 0.50), (0.02, sd_len)
    ], 24, mat_steel_bright, parent=s_ob)
    make_lathe(f"P02b_Swivel_{cname}", [(0.0, -0.18), (0.44, -0.18), (0.44, 0.14), (0.31, 0.22), (0.0, 0.22)], 6, mat_gold_case, parent=s_ob)
    make_lathe(f"P02b_Band_{cname}", [(0.275, 1.2), (0.275, 1.75), (0.255, 1.75), (0.255, 1.2)], 24, cmat, parent=s_ob, close_ends=False)

# P03: Turned Brass Parts Tray with Spare Gears & Loose Ruby Jewels
tray_root = link("P03_Parts_Tray", pos=(10.6, 3.2, MAT_Z + 0.008))
make_lathe("P03a_Brass_Tray_Dish", [
    (0.0, 0.0), (3.3, 0.0), (3.65, 0.22), (3.80, 0.72), (3.68, 0.80),
    (3.52, 0.74), (3.30, 0.26), (0.0, 0.22)
], 64, mat_brass_dark, parent=tray_root)
make_gear("P03b_Spare_Gear_1", 1.05, 32, 0.12, 0.18, 0.26, 5, mat_brass_gear, pos=(-0.95, -0.45, 0.30), parent=tray_root)
make_gear("P03c_Spare_Gear_2", 0.82, 24, 0.11, 0.15, 0.20, 4, mat_steel_bright, pos=(1.05, 0.60, 0.30), parent=tray_root)
make_gear("P03d_Spare_Gear_3", 0.68, 20, 0.10, 0.13, 0.18, 5, mat_rose_gold, pos=(0.85, -1.15, 0.30), parent=tray_root)
for j_i, (jx, jy) in enumerate([(-1.25, 1.05), (-0.45, 1.35), (1.65, -0.55)]):
    make_lathe(f"P03e_Loose_Ruby_{j_i}", [(0.0, 0.23), (0.22, 0.26), (0.22, 0.34), (0.12, 0.39), (0.0, 0.39)],
               24, mat_ruby, pos=(jx, jy, 0.0), parent=tray_root)

# P04: Gold Curb Watch Chain smoothly framing the cradle (0 clip!)
chain_root = link("P04_Gold_Watch_Chain", pos=(0.0, 0.0, MAT_Z + 0.02))
chain_pts = [
    (0.95, 1.65, 6.20), (3.00, 3.20, 3.80), (4.80, 3.40, 1.20), (5.70, 2.00, 0.22),
    (5.90, -0.20, 0.20), (5.65, -3.00, 0.20), (5.40, -5.80, 0.20), (3.65, -7.85, 0.20),
    (0.80, -8.35, 0.20), (-2.80, -8.40, 0.20), (-5.80, -7.50, 0.20),
]


def catmull(pts, n_samples):
    out = []
    for k in range(n_samples):
        u = k / (n_samples - 1) * (len(pts) - 1)
        i = min(int(u), len(pts) - 2)
        t = u - i
        p0 = Vector(pts[max(0, i - 1)])
        p1 = Vector(pts[i])
        p2 = Vector(pts[i + 1])
        p3 = Vector(pts[min(len(pts) - 1, i + 2)])
        p = 0.5 * (
            (2 * p1) + (-p0 + p2) * t
            + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
            + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t
        )
        p.z = max(0.16, p.z)
        out.append(p)
    return out


c_pts = catmull(chain_pts, 56)
bm_ch = bmesh.new()
for i in range(len(c_pts) - 1):
    p_a, p_b = c_pts[i], c_pts[i + 1]
    mid = (p_a + p_b) * 0.5
    dvec = (p_b - p_a).normalized()
    quat = dvec.to_track_quat("X", "Z")
    roll = radians(25 if i % 2 == 0 else -25)
    m_xform = Matrix.Translation(mid) @ quat.to_matrix().to_4x4() @ Matrix.Rotation(roll, 4, "X")
    segs_l = 12
    rx_l, ry_l, r_t = 0.28, 0.15, 0.055
    for si in range(segs_l):
        a0, a1 = tau * si / segs_l, tau * (si + 1) / segs_l
        c0 = Vector((rx_l * cos(a0), ry_l * sin(a0), 0.0))
        c1 = Vector((rx_l * cos(a1), ry_l * sin(a1), 0.0))
        seg_q = (c1 - c0).normalized().to_track_quat("Z", "X")
        seg_m = m_xform @ Matrix.Translation((c0 + c1) * 0.5) @ seg_q.to_matrix().to_4x4()
        bmesh.ops.create_cone(bm_ch, cap_ends=True, segments=8, radius1=r_t, radius2=r_t, depth=(c1 - c0).length * 1.15, matrix=seg_m)
finish_mesh("P04a_Gold_Curb_Chain", bm_ch, mat_gold_case, parent=chain_root, smooth=True)


# ---------------------------------------------------------------------------
# 04 / RICH WARM STUDIO LIGHTING & 62mm HERO WATCH ANGLE
# ---------------------------------------------------------------------------
group("04_Lighting_and_Camera")

S.world = bpy.data.worlds.new("Horology_World")
S.world.node_tree.nodes["Background"].inputs[0].default_value = (0.045, 0.038, 0.030, 1.0)
S.world.node_tree.nodes["Background"].inputs[1].default_value = 0.24


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    return ob


def softbox(name, pos, target, energy, w, h, color=(1.0, 0.94, 0.84), spread_deg=66, glossy=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = w, h
    ld.energy, ld.color = energy, color
    ld.spread = radians(spread_deg)
    ob = aim(link(name, ld, pos=pos), target)
    if not glossy:
        ob.visible_glossy = False
    return ob


hero_tgt = (-0.3, -2.0, 3.8)
softbox("L01_Key_Warm", (-28.0, -16.0, 22.0), hero_tgt, 4800, 14.0, 18.0, (1.0, 0.91, 0.78), 60)
softbox("L02_Rim_Cool", (28.0, 4.0, 18.0), (1.0, -2.0, 3.2), 3400, 11.0, 16.0, (0.85, 0.93, 1.0), 58)
softbox("L03_Gear_Lift_Diffuse", (0.0, -4.0, 22.0), hero_tgt, 1950, 12.0, 12.0, (1.0, 0.96, 0.88), 55, glossy=True)
softbox("L04_Front_Fill", (6.0, -30.0, 14.0), hero_tgt, 750, 22.0, 14.0, (0.98, 0.94, 0.88), 85, glossy=False)
# Warm rich light illuminating the antique cabinet, framed blueprint & wainscot (glossy=False so zero wash on crystal!)
softbox("L05_Studio_Backdrop", (-4.0, 8.0, 26.0), (4.0, 26.0, 10.0), 7200, 28.0, 16.0, (1.0, 0.85, 0.60), 78, glossy=False)
pt = bpy.data.lights.new("L06_Lamp_Practical", "POINT")
pt.energy = 1900
pt.shadow_soft_size = 1.5
pt.color = (1.0, 0.78, 0.40)
link("L06_Lamp_Practical", pt, pos=(-16.8, 15.2, 8.6))

# 52mm Balanced Hero Watch Framing — razor-sharp pocket watch centerpiece + full emerald lamp + mahogany cabinet + all 3 screwdrivers!
cam_data = bpy.data.cameras.new("Hero_Camera")
cam_data.lens = 52.0
cam_data.clip_start = 0.1
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 39.2
cam_data.dof.aperture_fstop = 4.8
cam = link("Hero_Camera", cam_data, pos=(0.3, -38.8, 19.2))
aim(cam, (0.0, 0.5, 4.8))
S.camera = cam

bpy.context.view_layer.update()
bpy.ops.file.pack_all()
bpy.data.orphans_purge(do_recursive=True)
bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))

dg = bpy.context.evaluated_depsgraph_get()
meshes = [o for o in S.objects if o.type == "MESH" and o.visible_camera]
print(f"SAVED: {BLEND_PATH} | Meshes={len(meshes)} | Verts={sum(len(o.evaluated_get(dg).data.vertices) for o in meshes)}")

if not ARGS.no_render:
    bpy.ops.render.render(write_still=True)
    print(f"RENDERED: {PREVIEW_PATH}")
