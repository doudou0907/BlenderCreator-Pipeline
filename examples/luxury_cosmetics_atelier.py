"""Scene 02: Haute-Parfumerie Luxury Cosmetics Editorial — Jewel-Cut Caviar Serum, Deep Emerald Frosted Jar & Sunlit Mediterranean Terracotta Colonnade (v5).

Demonstrates BlenderCreator's commercial luxury still-life pipeline with refined visual rhythm,
tonal contrast, and macro-level hero craft:
- Asymmetric Golden-Ratio Visual Rhythm:
  * Center Hero: 24-facet diamond-cut crystal caviar-serum flacon (micro-beveled prism ridges,
    48 suspended golden caviar pearls, curved meniscus, graduated internal crystal pipette with
    suspended serum drop, 72-tooth micro-knurled champagne-gold collar, 3D gold-framed embossed
    cotton-paper plaque) elevated on a two-tier honed travertine + dark Nero-Marquina marble plinth.
  * Left Mid-High Anchor: Deep botanical-emerald frosted glass cream jar with heavy beveled
    champagne-gold lid & knurled waist ring on a fluted travertine column (breaks monochrome beige!).
  * Right Low Foreground Accent: Sculpted curved brushed-gold cosmetic spatula resting on a honed
    travertine tasting dish, forming a clean ascending-descending diagonal rhythm with open breathing room.
- Sunlit Mediterranean Architecture: Matte porous Roman travertine stone stage (zero distracting
  floor mirror glare), warm burnt-terracotta limewash inner arch alcoves for foreground-background
  tonal depth, fluted columns, stoneware amphorae, organic multi-branch olive foliage, and dappled
  botanical sunlight shadows.

Usage:
    blender -b --factory-startup -P examples/luxury_cosmetics_atelier.py -- --output ./renders/cosmetics --samples 224
"""
import argparse
import sys
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="./renders/luxury_cosmetics")
    p.add_argument("--samples", type=int, default=224)
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--height", type=int, default=1200)
    p.add_argument("--no-render", action="store_true")
    return p.parse_args(argv)


ARGS = parse_args()
OUT_DIR = Path(ARGS.output).resolve()
OUT_DIR.mkdir(parents=True, exist_ok=True)
BLEND_PATH = OUT_DIR / "LUXURY_COSMETICS.blend"
PREVIEW_PATH = OUT_DIR / "Preview.png"


# ---------------------------------------------------------------------------
# Reset & Cycles OptiX Engine Setup (cm scale = 0.01)
# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.unit_settings.system = "METRIC"
S.unit_settings.scale_length = 0.01
S.render.engine = "CYCLES"
S.cycles.samples = ARGS.samples
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = 0.010
S.cycles.use_denoising = True
S.cycles.max_bounces = 12
S.cycles.diffuse_bounces = 4
S.cycles.glossy_bounces = 8
S.cycles.transmission_bounces = 12
S.cycles.transparent_max_bounces = 12
S.cycles.caustics_reflective = False
S.cycles.caustics_refractive = False
S.cycles.sample_clamp_indirect = 10.0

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
    S.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    S.view_settings.look = "None"
S.view_settings.exposure = 0.02


# ---------------------------------------------------------------------------
# Procedural Vector-Stroke 2K Luxury Label Generator (Original Brand: AURELIA)
# ---------------------------------------------------------------------------
def _seg(mask, x0, y0, x1, y1, r, xx, yy):
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy + 1e-8
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / l2, 0.0, 1.0)
    px, py = x0 + t * dx, y0 + t * dy
    mask |= ((xx - px) ** 2 + (yy - py) ** 2) <= (r * r)


FONT_STROKES = {
    "A": [((-0.42, -0.5), (0.0, 0.5)), ((0.42, -0.5), (0.0, 0.5)), ((-0.24, -0.10), (0.24, -0.10))],
    "C": [((0.36, 0.34), (0.05, 0.5)), ((0.05, 0.5), (-0.34, 0.28)), ((-0.34, 0.28), (-0.34, -0.28)), ((-0.34, -0.28), (0.05, -0.5)), ((0.05, -0.5), (0.36, -0.34))],
    "E": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.34, 0.5)), ((-0.34, 0.02), (0.22, 0.02)), ((-0.34, -0.5), (0.34, -0.5))],
    "I": [((0.0, -0.5), (0.0, 0.5)), ((-0.16, 0.5), (0.16, 0.5)), ((-0.16, -0.5), (0.16, -0.5))],
    "L": [((-0.32, 0.5), (-0.32, -0.5)), ((-0.32, -0.5), (0.34, -0.5))],
    "M": [((-0.42, -0.5), (-0.42, 0.5)), ((-0.42, 0.5), (0.0, -0.10)), ((0.0, -0.10), (0.42, 0.5)), ((0.42, 0.5), (0.42, -0.5))],
    "N": [((-0.36, -0.5), (-0.36, 0.5)), ((-0.36, 0.5), (0.36, -0.5)), ((0.36, -0.5), (0.36, 0.5))],
    "O": [((-0.36, 0.28), (-0.10, 0.5)), ((-0.10, 0.5), (0.10, 0.5)), ((0.10, 0.5), (0.36, 0.28)), ((0.36, 0.28), (0.36, -0.28)), ((0.36, -0.28), (0.10, -0.5)), ((0.10, -0.5), (-0.10, -0.5)), ((-0.10, -0.5), (-0.36, -0.28)), ((-0.36, -0.28), (-0.36, 0.28))],
    "P": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.20, 0.5)), ((0.20, 0.5), (0.36, 0.28)), ((0.36, 0.28), (0.20, 0.02)), ((-0.34, 0.02), (0.20, 0.02))],
    "R": [((-0.35, -0.5), (-0.35, 0.5)), ((-0.35, 0.5), (0.20, 0.5)), ((0.20, 0.5), (0.35, 0.28)), ((0.35, 0.28), (0.20, 0.02)), ((-0.35, 0.02), (0.20, 0.02)), ((0.06, 0.02), (0.38, -0.5))],
    "S": [((0.34, 0.34), (0.05, 0.5)), ((0.05, 0.5), (-0.32, 0.32)), ((-0.32, 0.32), (-0.28, 0.08)), ((-0.28, 0.08), (0.28, -0.08)), ((0.28, -0.08), (0.32, -0.32)), ((0.32, -0.32), (-0.05, -0.5)), ((-0.05, -0.5), (-0.34, -0.34))],
    "U": [((-0.34, 0.5), (-0.34, -0.28)), ((-0.34, -0.28), (-0.10, -0.5)), ((-0.10, -0.5), (0.10, -0.5)), ((0.10, -0.5), (0.34, -0.28)), ((0.34, -0.28), (0.34, 0.5))],
    "X": [((-0.36, 0.5), (0.36, -0.5)), ((0.36, 0.5), (-0.36, -0.5))],
    "0": [((-0.32, 0.32), (0.0, 0.5)), ((0.0, 0.5), (0.32, 0.32)), ((0.32, 0.32), (0.32, -0.32)), ((0.32, -0.32), (0.0, -0.5)), ((0.0, -0.5), (-0.32, -0.32)), ((-0.32, -0.32), (-0.32, 0.32))],
    "5": [((0.32, 0.5), (-0.32, 0.5)), ((-0.32, 0.5), (-0.32, 0.06)), ((-0.32, 0.06), (0.20, 0.06)), ((0.20, 0.06), (0.34, -0.22)), ((0.34, -0.22), (0.14, -0.5)), ((0.14, -0.5), (-0.32, -0.44))],
    "7": [((-0.34, 0.5), (0.34, 0.5)), ((0.34, 0.5), (-0.12, -0.5))],
    " ": [],
}


def draw_word(mask, text, cx, cy, ch_w, ch_h, tracking, stroke_r, xx, yy):
    step = ch_w * tracking
    start_x = cx - (len(text) - 1) * step * 0.5
    for idx, ch in enumerate(text):
        ox = start_x + idx * step
        for (u0, v0), (u1, v1) in FONT_STROKES.get(ch, []):
            _seg(mask, ox + u0 * ch_w, cy + v0 * ch_h, ox + u1 * ch_w, cy + v1 * ch_h, stroke_r, xx, yy)


def build_label_image(title: str, subtitle: str, footer: str, dark_mode: bool = False, w: int = 1200, h: int = 1500) -> bpy.types.Image:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    img = np.zeros((h, w, 4), dtype=np.float32)
    grain = 0.012 * np.sin(xx * 0.72) * np.cos(yy * 0.72)
    if dark_mode:
        img[..., 0] = np.clip(0.032 + grain * 0.4, 0.0, 1.0)
        img[..., 1] = np.clip(0.088 + grain * 0.4, 0.0, 1.0)
        img[..., 2] = np.clip(0.064 + grain * 0.4, 0.0, 1.0)
    else:
        img[..., 0] = np.clip(0.958 + grain, 0.0, 1.0)
        img[..., 1] = np.clip(0.935 + grain, 0.0, 1.0)
        img[..., 2] = np.clip(0.892 + grain, 0.0, 1.0)
    img[..., 3] = 1.0

    ink = np.zeros((h, w), dtype=bool)
    gold = np.zeros((h, w), dtype=bool)

    for inset, thick in [(0.055, 0.0055), (0.082, 0.0024)]:
        on_x = ((np.abs(u - inset) < thick) | (np.abs(u - (1.0 - inset)) < thick)) & (v > inset) & (v < 1.0 - inset)
        on_y = ((np.abs(v - inset) < thick * (w / h)) | (np.abs(v - (1.0 - inset)) < thick * (w / h))) & (u > inset) & (u < 1.0 - inset)
        gold |= on_x | on_y

    cx_e, cy_e = w * 0.5, h * 0.78
    for k in range(12):
        ang = tau * k / 12.0
        r_len = w * (0.062 if k % 2 == 0 else 0.036)
        _seg(gold, cx_e + cos(ang) * w * 0.014, cy_e + sin(ang) * w * 0.014,
             cx_e + cos(ang) * r_len, cy_e + sin(ang) * r_len, 3.2, xx, yy)
    ring_d = np.sqrt((xx - cx_e) ** 2 + (yy - cy_e) ** 2)
    gold |= np.abs(ring_d - w * 0.014) < 3.2

    draw_word(ink, title, w * 0.5, h * 0.58, w * 0.072, h * 0.068, 1.50, 6.4, xx, yy)
    gold |= (np.abs(v - 0.475) < 0.0024) & (u > 0.22) & (u < 0.78)
    draw_word(ink, subtitle, w * 0.5, h * 0.37, w * 0.035, h * 0.031, 1.48, 3.6, xx, yy)
    draw_word(ink, footer, w * 0.5, h * 0.21, w * 0.028, h * 0.025, 1.42, 3.2, xx, yy)

    if dark_mode:
        img[ink, :3] = (0.94, 0.84, 0.62)
        img[gold, :3] = (0.88, 0.68, 0.30)
    else:
        img[ink, :3] = (0.055, 0.048, 0.044)
        img[gold, :3] = (0.78, 0.58, 0.22)

    bl_img = bpy.data.images.new(f"Label_{title}_{footer}_{int(dark_mode)}", width=w, height=h, alpha=True)
    bl_img.pixels.foreach_set(img.ravel())
    bl_img.pack()
    return bl_img


# ---------------------------------------------------------------------------
# PBR Material Library — Rich Tonal & Tactile Material Contrast
# ---------------------------------------------------------------------------
def make_pbr(name, rgb, rough=0.25, metal=0.0, coat=0.0, coat_rough=0.08, spec=0.5,
             transmission=0.0, ior=1.45, bump=None, rough_var=0.0, sss=0.0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = coat_rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    if transmission > 0:
        bsdf.inputs["Transmission Weight"].default_value = transmission
        bsdf.inputs["IOR"].default_value = ior
    if sss > 0 and "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = sss
        bsdf.inputs["Subsurface Scale"].default_value = 0.05
    if bump or rough_var > 0:
        scale, detail, strength, dist, stretch = bump or (25.0, 6.0, 0.0, 0.002, (1.0, 1.0, 1.0))
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = stretch
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = scale
        ns.inputs["Detail"].default_value = detail
        ns.inputs["Roughness"].default_value = 0.62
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


def make_travertine_mat(name, base_a=(0.86, 0.80, 0.70), base_b=(0.74, 0.65, 0.54), rough=0.72, spec=0.18, pore_str=0.26):
    """Honed Matte Porous Roman Travertine Stone — tactile limestone pores, zero glossy floor glare."""
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Specular IOR Level"].default_value = spec
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.11, 0.11, 0.85)
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "Z"
    wv.inputs["Scale"].default_value = 3.2
    wv.inputs["Distortion"].default_value = 7.0
    wv.inputs["Detail"].default_value = 9.0
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 40.0
    ns.inputs["Detail"].default_value = 10.0
    ns.inputs["Roughness"].default_value = 0.72

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = (*base_a, 1.0)
    mix_col.inputs["B"].default_value = (*base_b, 1.0)

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.2
    mr.inputs["From Max"].default_value = 0.8
    mr.inputs["To Min"].default_value = max(0.45, rough - 0.10)
    mr.inputs["To Max"].default_value = min(0.96, rough + 0.14)

    mp_pore = nt.nodes.new("ShaderNodeMapping")
    mp_pore.inputs["Scale"].default_value = (1.6, 1.6, 5.5)
    ns_pore = nt.nodes.new("ShaderNodeTexNoise")
    ns_pore.inputs["Scale"].default_value = 14.0
    ns_pore.inputs["Detail"].default_value = 6.0
    cr_pore = nt.nodes.new("ShaderNodeValToRGB")
    cr_pore.color_ramp.elements[0].position = 0.34
    cr_pore.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr_pore.color_ramp.elements[1].position = 0.44
    cr_pore.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = pore_str
    bp.inputs["Distance"].default_value = 0.018

    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], wv.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    nt.links.new(wv.outputs["Fac"], mix_col.inputs["Factor"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(tc.outputs["Object"], mp_pore.inputs["Vector"])
    nt.links.new(mp_pore.outputs["Vector"], ns_pore.inputs["Vector"])
    nt.links.new(ns_pore.outputs["Fac"], cr_pore.inputs["Fac"])
    nt.links.new(cr_pore.outputs["Color"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_dark_marble_mat(name="M_Dark_Verde_Marble"):
    """Honed Deep Verde-Alpi Veined Marble (cm scale) for Hero Plinth Crown — dramatic jewel contrast!"""
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.28
    bsdf.inputs["Coat Weight"].default_value = 0.30
    bsdf.inputs["Coat Roughness"].default_value = 0.14
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.08, 0.08, 0.08)
    mp.inputs["Rotation"].default_value = (0.0, 0.0, radians(32.0))
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.inputs["Scale"].default_value = 1.6
    wv.inputs["Distortion"].default_value = 6.5
    wv.inputs["Detail"].default_value = 5.0
    wv.inputs["Detail Scale"].default_value = 1.5
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.25
    cr.color_ramp.elements[0].color = (0.018, 0.044, 0.032, 1.0)  # sumptuous deep Verde-Alpi dark marble
    e_mid = cr.color_ramp.elements.new(0.80)
    e_mid.color = (0.048, 0.086, 0.062, 1.0)
    cr.color_ramp.elements[2].position = 0.94
    cr.color_ramp.elements[2].color = (0.64, 0.56, 0.42, 1.0)     # delicate painterly ivory-gold marble veins
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], wv.inputs["Vector"])
    nt.links.new(wv.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    return m


def make_label_mat(name, bl_img):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.56
    bsdf.inputs["Coat Weight"].default_value = 0.08
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image = bl_img
    nt.links.new(tx.outputs["Color"], bsdf.inputs["Base Color"])
    return m


# Architectural & Tonal Contrast Materials
mat_travertine = make_travertine_mat("M_Travertine_Plinth", (0.88, 0.82, 0.72), (0.76, 0.67, 0.56), rough=0.72, spec=0.18)
mat_travertine_wall = make_travertine_mat("M_Travertine_Facade", (0.90, 0.84, 0.75), (0.80, 0.72, 0.62), rough=0.78, spec=0.14)
mat_terracotta_niche = make_travertine_mat("M_Terracotta_Limewash", (0.64, 0.42, 0.29), (0.52, 0.32, 0.21), rough=0.84, spec=0.10, pore_str=0.22)
mat_limestone_floor = make_travertine_mat("M_Matte_Limestone_Floor", (0.76, 0.70, 0.61), (0.64, 0.57, 0.48), rough=0.88, spec=0.08)
mat_dark_marble = make_dark_marble_mat()
mat_vase_terracotta = make_pbr("M_Burnt_Terracotta_Amphora", (0.48, 0.25, 0.15), rough=0.76, spec=0.14, bump=(38.0, 9.0, 0.22, 0.006, (1.0, 1.0, 9.0)))
mat_vase_sand = make_pbr("M_Stoneware_Cream_Vessel", (0.80, 0.74, 0.64), rough=0.64, spec=0.20, bump=(70.0, 8.0, 0.16, 0.003, (1.0, 1.0, 8.0)))
mat_olive_stem = make_pbr("M_Olive_Wood_Stem", (0.20, 0.17, 0.11), rough=0.72, spec=0.15)
mat_olive_leaf = make_pbr("M_Mediterranean_Olive_Leaf", (0.16, 0.28, 0.13), rough=0.46, spec=0.24, sss=0.32)

# Haute-Parfumerie Hero Materials
mat_crystal_glass = make_pbr("M_Jewel_Crystal", (0.992, 0.996, 1.0), rough=0.002, transmission=0.99, ior=1.56, spec=0.68)
mat_amber_serum = make_pbr("M_Golden_Elixir", (0.96, 0.54, 0.06), rough=0.008, transmission=0.95, ior=1.47, spec=0.60)
mat_caviar_pearl = make_pbr("M_Golden_Caviar_Pearl", (0.98, 0.74, 0.18), rough=0.05, metal=0.68, coat=1.0, coat_rough=0.015, spec=0.82)
mat_champagne_gold = make_pbr("M_Champagne_Gold", (0.92, 0.76, 0.44), rough=0.12, metal=1.0, coat=0.25, bump=(180.0, 4.0, 0.014, 0.0005, (1.0, 1.0, 18.0)))
mat_brushed_gold = make_pbr("M_Brushed_Gold", (0.85, 0.67, 0.34), rough=0.20, metal=1.0, bump=(240.0, 5.0, 0.026, 0.0008, (24.0, 24.0, 1.0)))
mat_ivory_bulb = make_pbr("M_Ivory_Dropper_Bulb", (0.96, 0.93, 0.87), rough=0.36, coat=0.10, sss=0.28)

# Deep Botanical-Emerald Frosted Glass for Companion Jar (rich luxury color anchor!)
mat_emerald_frosted = make_pbr("M_Emerald_Frosted_Glass", (0.07, 0.28, 0.18), rough=0.20, transmission=0.68, ior=1.52, coat=0.35, coat_rough=0.10)
mat_inner_cream = make_pbr("M_Pearl_Cream", (0.94, 0.90, 0.82), rough=0.26, coat=0.40, sss=0.35)

mat_serum_label = make_label_mat("M_Serum_Label", build_label_image("AURELIA", "ELIXIR N07", "PARIS 50ML", dark_mode=False))
mat_jar_label = make_label_mat("M_Jar_Label_Emerald", build_label_image("AURELIA", "CREME LUMIERE", "PARIS", dark_mode=True))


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
    me.materials.append(mat)
    return link(name, me, pos=pos, rot=rot, parent=parent)


def make_box(name, w, d, z0, z1, bevel, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, segs=3):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    h = z1 - z0
    for v in bm.verts:
        v.co.x *= w
        v.co.y *= d
        v.co.z = (v.co.z + 0.5) * h + z0
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent)


def make_lathe(name, profile, segs, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, smooth=True, close_ends=True, bevel_edges=0.0):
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
    if bevel_edges > 0.0:
        sharp = [e for e in bm.edges if e.calc_face_angle(0.0) > radians(10.0)]
        if sharp:
            bmesh.ops.bevel(bm, geom=sharp, offset=bevel_edges, segments=2, affect="EDGES", clamp_overlap=True)
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=smooth)


def make_fluted_cylinder(name, r_outer, z0, z1, flutes, depth, mat, pos=(0, 0, 0), parent=None):
    segs = flutes * 6
    bm = bmesh.new()
    z_steps = [z0, z0 + 0.16, z0 + 0.55, z1 - 0.55, z1 - 0.16, z1]
    r_facs = [0.96, 1.0, 1.0, 1.0, 1.0, 0.96]
    flute_facs = [0.0, 0.0, 1.0, 1.0, 0.0, 0.0]
    rings = []
    for z, rf, ff in zip(z_steps, r_facs, flute_facs):
        ring = []
        for i in range(segs):
            ang = tau * i / segs
            fl = max(0.0, sin(ang * flutes))
            rad = r_outer * rf - ff * depth * (fl ** 1.6)
            ring.append(bm.verts.new((rad * cos(ang), rad * sin(ang), z)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    return finish_mesh(name, bm, mat, pos=pos, parent=parent, smooth=True)


def make_curved_uv_label(name, radius, z0, z1, arc_deg, segs, mat, pos=(0, 0, 0), parent=None):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    arc = radians(arc_deg)
    a_start = -pi * 0.5 - arc * 0.5
    vb, vt = [], []
    for i in range(segs + 1):
        u = i / segs
        a = a_start + u * arc
        vb.append(bm.verts.new((radius * cos(a), radius * sin(a), z0)))
        vt.append(bm.verts.new((radius * cos(a), radius * sin(a), z1)))
    for i in range(segs):
        f = bm.faces.new((vb[i], vb[i + 1], vt[i + 1], vt[i]))
        u0, u1 = i / segs, (i + 1) / segs
        for lp, uv in zip(f.loops, [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]):
            lp[uv_layer].uv = uv
    return finish_mesh(name, bm, mat, pos=pos, parent=parent, smooth=True)


def make_arch_wall(name, wall_w, wall_h, depth, arches, mat, pos=(0, 0, 0), parent=None):
    bm = bmesh.new()
    y0, y1 = -depth * 0.5, depth * 0.5
    x_left, x_right = -wall_w * 0.5, wall_w * 0.5
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, 0.6)) @ Matrix.Diagonal((wall_w, depth, 1.2, 1.0)))
    max_arch_top = max(az + ar for _, az, ar in arches)
    top_h = wall_h - max_arch_top
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, max_arch_top + top_h * 0.5)) @ Matrix.Diagonal((wall_w, depth, top_h, 1.0)))
    cur_x = x_left
    for ax, az, ar in sorted(arches, key=lambda t: t[0]):
        pier_end = ax - ar
        if pier_end > cur_x + 0.1:
            pw = pier_end - cur_x
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((cur_x + pw * 0.5, 0, max_arch_top * 0.5)) @ Matrix.Diagonal((pw, depth, max_arch_top, 1.0)))
        n_arc = 32
        for i in range(n_arc):
            t0 = pi * (1.0 - i / n_arc)
            t1 = pi * (1.0 - (i + 1) / n_arc)
            xa, za = ax + ar * cos(t0), az + ar * sin(t0)
            xb, zb = ax + ar * cos(t1), az + ar * sin(t1)
            zt = max_arch_top + 0.05
            v_f = [bm.verts.new((xa, y0, za)), bm.verts.new((xb, y0, zb)), bm.verts.new((xb, y0, zt)), bm.verts.new((xa, y0, zt))]
            v_b = [bm.verts.new((xa, y1, za)), bm.verts.new((xb, y1, zb)), bm.verts.new((xb, y1, zt)), bm.verts.new((xa, y1, zt))]
            bm.faces.new(v_f)
            bm.faces.new(list(reversed(v_b)))
            bm.faces.new((v_f[0], v_b[0], v_b[1], v_f[1]))
            bm.faces.new((v_f[2], v_b[2], v_b[3], v_f[3]))
        cur_x = ax + ar
    if x_right > cur_x + 0.1:
        pw = x_right - cur_x
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((cur_x + pw * 0.5, 0, max_arch_top * 0.5)) @ Matrix.Diagonal((pw, depth, max_arch_top, 1.0)))
    return finish_mesh(name, bm, mat, pos=pos, parent=parent, smooth=False)


# ---------------------------------------------------------------------------
# 01 / ENVIRONMENT: Matte Limestone Stage, Contrasting Plinth Rhythm & Terracotta Arch Colonnade
# ---------------------------------------------------------------------------
group("01_Environment")
stage_root = link("E01_Travertine_Stage_Architecture", pos=(0.0, 0.0, 0.0))

# Completely Matte Honed Limestone Tabletop (ZERO glossy reflection!)
make_box("E01a_Limestone_Floor_Slab", 220.0, 134.0, -4.0, 0.0, 0.06, mat_limestone_floor, pos=(0.0, -13.0, 0.0), parent=stage_root, segs=2)
# Subtle architectural raised stone back dado ledge
make_box("E01c_Stone_Back_Ledge", 220.0, 8.0, -1.0, 2.2, 0.20, mat_travertine, pos=(0.0, 50.5, 0.0), parent=stage_root, segs=3)

# === VISUAL RHYTHM PLINTH 1 (CENTER HERO): Two-Tier Travertine Base + Deep Verde-Alpi Marble Crown ===
HERO_POS = (0.6, -0.8)
MAIN_TOP_Z = 3.55
make_lathe("E02a_Main_Plinth_Travertine", [
    (0.0, 0.0), (11.4, 0.0), (11.4, 1.55), (11.15, 1.80), (0.0, 1.80)
], 96, mat_travertine, pos=(HERO_POS[0], HERO_POS[1], 0.0), parent=stage_root)
# Dark Verde-Alpi honed marble upper tier gives unmistakable jewel-box contrast beneath the amber crystal bottle!
make_lathe("E02b_Main_Plinth_DarkMarble", [
    (0.0, 1.78), (7.9, 1.78), (7.9, MAIN_TOP_Z - 0.22), (7.68, MAIN_TOP_Z), (0.0, MAIN_TOP_Z)
], 96, mat_dark_marble, pos=(HERO_POS[0], HERO_POS[1], 0.0), parent=stage_root)
make_lathe("E02c_Plinth_Gold_Inlay", [
    (7.88, MAIN_TOP_Z - 0.62), (7.98, MAIN_TOP_Z - 0.62), (7.98, MAIN_TOP_Z - 0.44), (7.88, MAIN_TOP_Z - 0.44)
], 96, mat_champagne_gold, pos=(HERO_POS[0], HERO_POS[1], 0.0), parent=stage_root, close_ends=False)

# === VISUAL RHYTHM PLINTH 2 (LEFT MID-HIGH): Fluted Travertine Column for Deep-Emerald Cream Jar ===
LEFT_POS = (-13.4, 4.8)
LEFT_TOP_Z = 5.4
make_fluted_cylinder("E02d_Left_Fluted_Plinth", 5.8, 0.0, LEFT_TOP_Z - 0.35, 24, 0.26, mat_travertine, pos=(LEFT_POS[0], LEFT_POS[1], 0.0), parent=stage_root)
make_lathe("E02e_Left_Plinth_Cap", [
    (0.0, LEFT_TOP_Z - 0.36), (5.92, LEFT_TOP_Z - 0.36), (5.92, LEFT_TOP_Z - 0.12), (5.76, LEFT_TOP_Z), (0.0, LEFT_TOP_Z)
], 72, mat_travertine, pos=(LEFT_POS[0], LEFT_POS[1], 0.0), parent=stage_root)

# === VISUAL RHYTHM PLINTH 3 (RIGHT LOW FOREGROUND): Cleanly Separated Honed Travertine Slab ===
RIGHT_POS = (15.6, -5.8)
RIGHT_TOP_Z = 1.65
make_box("E02f_Right_Low_Stone_Slab", 9.4, 7.2, 0.0, RIGHT_TOP_Z, 0.18, mat_travertine,
         pos=(RIGHT_POS[0], RIGHT_POS[1], 0.0), rot=(0.0, 0.0, radians(-12.0)), parent=stage_root, segs=3)

# === BACKGROUND ARCHITECTURE: Sunlit Travertine Arch Facade + Warm Terracotta Inner Niche ===
arch_root = link("E04_Sunlit_Arch_Colonnade", pos=(0.0, 58.0, 0.0))
make_arch_wall("E04a_Roman_Arch_Facade", 184.0, 74.0, 5.4,
               [(-34.0, 21.0, 11.5), (0.0, 23.0, 14.0), (34.0, 21.0, 11.5)],
               mat_travertine_wall, pos=(0.0, 0.0, 0.0), parent=arch_root)
# Warm Mediterranean Terracotta-Ochre limewash back wall creates luminous depth behind the pale stone arches!
make_box("E04b_Terracotta_Alcove_Wall", 190.0, 3.0, 0.0, 80.0, 0.05, mat_terracotta_niche, pos=(0.0, 18.0, 0.0), parent=arch_root, segs=2)
make_box("E04d_Alcove_Terrace_Floor", 190.0, 24.0, 0.0, 2.2, 0.05, mat_travertine, pos=(0.0, 8.6, 0.0), parent=arch_root, segs=1)
make_box("E04c_Arch_Cornice", 186.0, 7.6, 39.2, 42.2, 0.35, mat_travertine, pos=(0.0, -1.0, 0.0), parent=arch_root, segs=3)
for cx_col in (-18.0, 18.0):
    make_fluted_cylinder(f"E05_Column_{int(cx_col)}", 2.45, 2.25, 39.2, 16, 0.16, mat_travertine, pos=(cx_col, -2.5, 0.0), parent=arch_root)

# Sculptural Burnt-Terracotta Amphora inside RIGHT Roman arch (echoes terracotta niche with sculptural silhouette!)
amphora_prof = [(0.0, 2.22)]
for k in range(25):
    t = k / 24.0
    z_a = 2.22 + t * 20.5
    if t < 0.72:
        u = t / 0.72
        rad = 3.1 + 3.3 * (sin(u * pi * 0.92) ** 0.85)
    else:
        u = (t - 0.72) / 0.28
        rad = 2.0 + 0.95 * (u ** 1.6)
    amphora_prof.append((rad, z_a))
amphora_prof.extend([(2.7, 22.85), (2.1, 22.75), (1.8, 20.5), (0.0, 20.0)])
make_lathe("E06_Alcove_Terracotta_Amphora_R", amphora_prof, 72, mat_vase_terracotta, pos=(33.5, 50.5, 0.0), parent=stage_root)

# Grounded Cream Stoneware Vessel + Lush Multi-Branch Olive Foliage inside LEFT Roman arch
vase_l_prof = [(0.0, 2.22)]
for k in range(21):
    t = k / 20.0
    z_v = 2.22 + t * 14.2
    rad = 3.5 + 2.3 * sin(t * pi * 0.88) - 1.4 * (t ** 2.2)
    vase_l_prof.append((max(1.5, rad), z_v))
vase_l_prof.extend([(1.95, 16.5), (1.55, 16.4), (1.42, 14.2), (0.0, 14.0)])
make_lathe("E06b_Alcove_Vessel_L", vase_l_prof, 72, mat_vase_sand, pos=(-32.5, 50.5, 0.0), parent=stage_root)

olive_root = link("E07_Olive_Foliage_L", pos=(-32.5, 50.5, 14.5), parent=stage_root)
for b_idx, (bx_e, by_e, bz_e) in enumerate([
    (6.2, -2.0, 15.5), (-3.8, -1.2, 12.6), (10.5, -2.8, 11.4), (2.2, -1.8, 16.8), (-6.2, -0.8, 9.5)
]):
    cu_b = bpy.data.curves.new(f"E07_Stem_{b_idx}", "CURVE")
    cu_b.dimensions = "3D"
    cu_b.bevel_depth = 0.13
    cu_b.bevel_resolution = 5
    sp_b = cu_b.splines.new("POLY")
    pts_b = [(0.0, 0.0, 0.0), (bx_e * 0.35, by_e * 0.3, bz_e * 0.48), (bx_e * 0.72, by_e * 0.7, bz_e * 0.82), (bx_e, by_e, bz_e)]
    sp_b.points.add(len(pts_b) - 1)
    for pi_b, pt_b in enumerate(pts_b):
        sp_b.points[pi_b].co = (*pt_b, 1.0)
    cu_b.materials.append(mat_olive_stem)
    link(f"E07_Stem_{b_idx}", cu_b, parent=olive_root)
    for lf in range(6):
        lt = 0.28 + lf * 0.13
        lx, ly, lz = bx_e * lt, by_e * lt, bz_e * (lt ** 0.86)
        for sgn_l in (-1, 1):
            bm_l = bmesh.new()
            bmesh.ops.create_icosphere(bm_l, subdivisions=2, radius=1.0)
            for v in bm_l.verts:
                v.co.x *= 1.55
                v.co.y *= 0.13
                v.co.z *= 0.42
                v.co.x += 1.35
            finish_mesh(f"E07_Leaf_{b_idx}_{lf}_{sgn_l}", bm_l, mat_olive_leaf,
                        pos=(lx, ly, lz), rot=(radians(22 * sgn_l), radians(-20 - lf * 5), radians(sgn_l * 46)), parent=olive_root)

# Off-camera sculpted botanical palm-frond sunlight gobo casting crisp dappled Mediterranean light rhythm!
gobo_root = link("E08_Botanical_Sun_Gobo", pos=(-32.0, 8.0, 31.0), rot=(radians(10), radians(-34), radians(-14)))
for gi in range(7):
    ob_g = make_box(f"E08_Gobo_Frond_{gi}", 52.0, 2.4 + (gi % 2) * 1.1, gi * 0.02, 0.36, 0.05, mat_travertine,
                    pos=(0.0, (gi - 3.0) * 6.8, 0.0), rot=(0, 0, radians((gi - 3.0) * 6.5)), parent=gobo_root, segs=1)
    ob_g.visible_camera = False
    ob_g.visible_glossy = False


# ---------------------------------------------------------------------------
# 02 / HERO COSMETICS: Elevated Rhythm Trio (Hero Crystal Serum + Emerald Cream Jar + Gold Spatula Accent)
# ---------------------------------------------------------------------------
group("02_Hero_Cosmetics")

# === HERO 1 (CENTER STAR): 24-Facet Micro-Beveled Jewel-Cut Crystal Caviar-Serum Flacon ===
serum_root = link("H01_Crystal_Serum_Flacon", pos=(HERO_POS[0], HERO_POS[1], MAIN_TOP_Z + 0.01), rot=(0.0, 0.0, radians(-5.0)))

bottle_prof = [
    (0.0, 0.0), (3.45, 0.0), (3.90, 0.22), (4.28, 0.68), (4.46, 1.38), (4.38, 1.88),
    (4.38, 11.55), (4.46, 11.95), (4.18, 12.55), (3.64, 13.05), (2.76, 13.48),
    (2.06, 13.72), (1.72, 13.95), (1.72, 14.95), (1.36, 14.95), (1.36, 13.20),
    (3.54, 11.95), (3.62, 2.78), (3.26, 2.38), (0.0, 2.30)
]
make_lathe("H01a_Jewel_Crystal_Bottle", bottle_prof, 24, mat_crystal_glass, parent=serum_root, smooth=False, bevel_edges=0.035)

# Precision chamfered champagne-gold architectural bezel cradling the crystal prism base
make_lathe("H01b_Gold_Base_Bezel", [
    (3.88, 0.04), (4.10, 0.04), (4.20, 0.25), (4.06, 0.45), (3.88, 0.45)
], 24, mat_champagne_gold, parent=serum_root, smooth=False, close_ends=False, bevel_edges=0.015)

# Luminous Golden Botanical Elixir Liquid with concave capillary meniscus
liquid_prof = [
    (0.0, 2.38), (3.18, 2.42), (3.50, 2.82), (3.50, 11.18), (3.40, 11.34), (3.10, 11.16), (0.0, 11.12)
]
make_lathe("H01c_Amber_Serum_Liquid", liquid_prof, 64, mat_amber_serum, parent=serum_root, smooth=True)

# 48 Suspended Luminous Golden Caviar Micro-Pearls rising organically inside the elixir!
rng = np.random.default_rng(2028)
bm_pearls = bmesh.new()
for bi in range(48):
    ba = float(rng.uniform(0, tau))
    br = float(rng.uniform(0.65, 2.95))
    bz = float(rng.uniform(2.75, 10.65))
    brad = float(rng.uniform(0.13, 0.28))
    bmesh.ops.create_icosphere(bm_pearls, subdivisions=3, radius=brad, matrix=Matrix.Translation((br * cos(ba), br * sin(ba), bz)))
finish_mesh("H01d_Caviar_Pearls", bm_pearls, mat_caviar_pearl, parent=serum_root)

# Precision Internal Graduated Crystal Pipette with tiny suspended amber elixir droplet at tip!
make_lathe("H01e_Glass_Pipette_Tube", [
    (0.13, 2.80), (0.28, 3.42), (0.37, 3.72), (0.37, 14.40), (0.24, 14.40), (0.24, 3.72), (0.09, 2.84)
], 36, mat_crystal_glass, parent=serum_root, close_ends=False)
for gz in (4.6, 5.9, 7.2, 8.5, 9.8):
    make_lathe(f"H01e_Grad_{int(gz*10)}", [(0.365, gz), (0.395, gz), (0.395, gz + 0.055), (0.365, gz + 0.055)],
               36, mat_champagne_gold, parent=serum_root, close_ends=False)

# Embossed Cotton-Paper Front Label + Complete 3D Raised Champagne-Gold Frame Rails!
make_curved_uv_label("H01f_Serum_Paper_Label", 4.41, 3.45, 9.95, 76.0, 28, mat_serum_label, parent=serum_root)
for tz in (3.42, 9.98):
    make_curved_uv_label(f"H01g_Label_GoldBar_{int(tz*10)}", 4.44, tz - 0.08, tz + 0.08, 77.5, 28, mat_champagne_gold, parent=serum_root)

# Haute-Horlogerie Stepped Champagne-Gold Collar + 72 Micro-Knurl Flutes + Sculpted Ivory Dropper Bulb
collar_prof = [
    (1.60, 13.88), (2.18, 13.94), (2.30, 14.18), (2.30, 14.42),
    (2.16, 14.52), (2.20, 14.64), (2.20, 16.18), (2.04, 16.46),
    (1.54, 16.62), (1.40, 16.96), (1.12, 17.06), (0.0, 17.06)
]
make_lathe("H01h_Gold_Collar", collar_prof, 72, mat_champagne_gold, parent=serum_root)
bm_knurl = bmesh.new()
for ki in range(72):
    ka = tau * ki / 72.0
    m_k = Matrix.Translation((2.20 * cos(ka), 2.20 * sin(ka), 15.40)) @ Matrix.Rotation(ka, 4, "Z") @ Matrix.Diagonal((0.036, 0.068, 1.42, 1.0))
    bmesh.ops.create_cube(bm_knurl, size=1.0, matrix=m_k)
finish_mesh("H01i_Collar_MicroKnurl", bm_knurl, mat_brushed_gold, parent=serum_root, smooth=False)

bulb_prof = [
    (0.0, 17.02), (1.08, 17.02), (1.16, 17.60), (1.24, 18.58),
    (1.18, 19.52), (0.92, 20.18), (0.48, 20.48), (0.0, 20.56)
]
make_lathe("H01j_Ivory_Bulb", bulb_prof, 64, mat_ivory_bulb, parent=serum_root)

# === HERO 2 (LEFT MID-HIGH COLOR ANCHOR): Deep Botanical-Emerald Frosted Glass Cream Jar ===
jar_root = link("H02_Emerald_Cream_Jar", pos=(LEFT_POS[0], LEFT_POS[1], LEFT_TOP_Z + 0.01), rot=(0.0, 0.0, radians(16.0)))
make_lathe("H02a_Jar_Emerald_Outer", [
    (0.0, 0.0), (3.85, 0.0), (4.24, 0.24), (4.38, 0.62),
    (4.38, 5.15), (4.18, 5.50), (3.58, 5.58), (3.46, 5.15),
    (3.46, 1.18), (3.12, 0.96), (0.0, 0.92)
], 84, mat_emerald_frosted, parent=jar_root)
make_lathe("H02b_Jar_Inner_Cream", [
    (0.0, 0.98), (3.04, 1.02), (3.38, 1.24), (3.38, 5.08), (0.0, 5.08)
], 64, mat_inner_cream, parent=jar_root)
make_lathe("H02c_Jar_Gold_Waist", [
    (4.00, 5.42), (4.18, 5.42), (4.18, 5.70), (4.00, 5.70)
], 84, mat_brushed_gold, parent=jar_root, close_ends=False)
make_lathe("H02d_Jar_Gold_Lid", [
    (0.0, 5.68), (4.28, 5.68), (4.38, 5.86), (4.38, 7.22),
    (4.22, 7.44), (3.86, 7.50), (3.70, 7.38), (0.0, 7.38)
], 84, mat_champagne_gold, parent=jar_root)
# Micro-beveled emerald-and-gold dark label wrapping the jar front!
make_curved_uv_label("H02e_Jar_Label", 4.41, 1.38, 4.35, 76.0, 28, mat_jar_label, parent=jar_root)
for tz_j in (1.35, 4.38):
    make_curved_uv_label(f"H02f_Jar_GoldBar_{int(tz_j*10)}", 4.43, tz_j - 0.06, tz_j + 0.06, 77.0, 28, mat_champagne_gold, parent=jar_root)

# === HERO 3 (RIGHT LOW FOREGROUND RHYTHM ACCENT): Carved Stone Dish + Curved Brushed-Gold Spatula & Amber Elixir Drop ===
accent_root = link("H03_Gold_Spatula_Accent", pos=(RIGHT_POS[0] - 0.2, RIGHT_POS[1] + 0.1, RIGHT_TOP_Z + 0.01), rot=(0.0, 0.0, radians(-24.0)))
# Shallow carved travertine saucer dish resting cleanly on right slab (grouped with spatula & drop as 1 zero-clip assembly!)
make_lathe("H03c_Right_Stone_Dish", [
    (0.0, 0.0), (2.5, 0.0), (3.1, 0.25), (3.35, 0.65), (3.15, 0.72), (2.75, 0.38), (1.8, 0.24), (0.0, 0.22)
], 72, mat_travertine, pos=(0.0, 0.0, 0.0), parent=accent_root)
# Sculpted ergonomic brushed-gold cosmetic spatula resting cleanly atop the dish rim!
bm_sp = bmesh.new()
n_sp = 24
rings_sp = []
for i in range(n_sp + 1):
    t = i / n_sp
    x_s = -3.8 + t * 7.6
    w_s = 0.72 * np.exp(-((t - 0.12) / 0.16) ** 2) + 0.22 + 0.24 * (t ** 1.8)
    th_s = 0.10 + 0.12 * (t ** 1.5)
    z_s = 0.76 + 0.32 * (max(0.0, t - 0.55) ** 1.4) + 0.10 * (max(0.0, 0.22 - t) ** 1.6)
    rings_sp.append([
        bm_sp.verts.new((x_s, -w_s, z_s + th_s * 0.4)),
        bm_sp.verts.new((x_s, 0.0, z_s + th_s)),
        bm_sp.verts.new((x_s,  w_s, z_s + th_s * 0.4)),
        bm_sp.verts.new((x_s,  w_s * 0.75, z_s - th_s * 0.4)),
        bm_sp.verts.new((x_s, 0.0, z_s - th_s * 0.6)),
        bm_sp.verts.new((x_s, -w_s * 0.75, z_s - th_s * 0.4)),
    ])
for i in range(n_sp):
    r0, r1 = rings_sp[i], rings_sp[i + 1]
    for j in range(6):
        nj = (j + 1) % 6
        bm_sp.faces.new((r0[j], r0[nj], r1[nj], r1[j]))
bm_sp.faces.new(list(reversed(rings_sp[0])))
bm_sp.faces.new(rings_sp[-1])
finish_mesh("H03a_Gold_Cosmetic_Spatula", bm_sp, mat_champagne_gold, parent=accent_root)

# Luminous golden-amber elixir drop resting cleanly inside the carved travertine dish beside the spatula!
make_lathe("H03b_Golden_Elixir_Drop", [
    (0.0, 0.24), (0.72, 0.26), (0.98, 0.40), (0.92, 0.58), (0.62, 0.70), (0.0, 0.74)
], 48, mat_amber_serum, pos=(-0.4, -1.25, 0.0), parent=accent_root)


# ---------------------------------------------------------------------------
# 03 / WARM GOLDEN-HOUR MEDITERRANEAN LIGHTING & 56mm EDITORIAL RHYTHM CAMERA
# ---------------------------------------------------------------------------
group("03_Lighting_and_Camera")

S.world = bpy.data.worlds.new("Editorial_Daylight_World")
w_bg = S.world.node_tree.nodes["Background"]
w_bg.inputs[0].default_value = (0.92, 0.88, 0.82, 1.0)
w_bg.inputs[1].default_value = 0.24


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    return ob


def softbox(name, pos, target, energy, w, h, color=(1.0, 0.97, 0.92), spread_deg=62, glossy=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = w, h
    ld.energy, ld.color = energy, color
    ld.spread = radians(spread_deg)
    ob = aim(link(name, ld, pos=pos), target)
    if not glossy:
        ob.visible_glossy = False
    return ob


# Crisp golden late-afternoon Mediterranean sun casting dappled olive-leaf shadows & architectural depth!
sun_d = bpy.data.lights.new("L01_Mediterranean_Sun", "SUN")
sun_d.energy = 9.2
sun_d.angle = radians(1.1)
sun_d.color = (1.0, 0.86, 0.64)
aim(link("L01_Mediterranean_Sun", sun_d, pos=(-66.0, -20.0, 40.0)), (0.0, 14.0, 4.0))

# Sculpted crystal rim strips & warm internal elixir backlight (makes 48 gold caviar pearls shine!)
softbox("L02_Crystal_Rim_Strip_L", (-32.0, -10.0, 18.0), (0.6, -0.8, 11.5), 5200, 5.5, 28.0, (1.0, 0.95, 0.86), 52)
softbox("L03_Crystal_Rim_Strip_R", (34.0, 6.0, 16.0), (0.6, -0.8, 11.5), 3600, 6.5, 26.0, (0.92, 0.95, 1.0), 55)
softbox("L04_Elixir_Backlight", (0.6, 20.0, 12.5), (0.6, -0.8, 10.5), 4200, 9.0, 14.0, (1.0, 0.86, 0.52), 45)
softbox("L05_Editorial_Fill", (2.0, -54.0, 20.0), (0.0, 0.0, 9.5), 820, 38.0, 22.0, (0.98, 0.96, 0.92), 88, glossy=False)

# Focused 55mm Editorial Beauty Hero Camera with graceful headroom above dropper crown + full triangle rhythm!
cam_data = bpy.data.cameras.new("Hero_Camera")
cam_data.lens = 55.0
cam_data.clip_start = 0.1
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 62.5
cam_data.dof.aperture_fstop = 4.0
cam = link("Hero_Camera", cam_data, pos=(0.4, -62.5, 15.2))
aim(cam, (0.2, 2.0, 11.4))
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
