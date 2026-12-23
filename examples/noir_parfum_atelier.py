"""Scene 02B (Luxury Cosmetics Series 02): AURELIA NOIR AMBRE — Nero-Marquina Marble Architectural Staircase, Backlit Alabaster Screen & Couture Parfum/Lipstick Editorial.

Complements Scene 02A (Sunlit Mediterranean Travertine) with a contrasting dark-luxury architectural
chiaroscuro aesthetic while maintaining grounded zero-clip geometry and golden-ratio visual rhythm:
- Center Hero: Heavy beveled architectural octagon crystal perfume flacon (`AURELIA NOIR AMBRE · EXTRAIT`)
  filled with backlit cognac-amber elixir, sculpted 3D gold-framed matte-obsidian plaque, precision
  knurled champagne-gold neck collar, and heavy beveled black-onyx & gold crown cap.
- Left Mid-Low Anchor: Sculpted couture satin-crimson lipstick (`ROUGE VELOURS`) in a fluted matte-black
  & champagne-gold square case with its matching detached cap resting cleanly on the stepped marble ledge.
- Right Low Foreground Accent: Ribbed brushed-gold travel parfum atomizer + dark marble stepped block
  forming a balanced asymmetric diagonal visual rhythm with generous negative space.
- Architectural Stage: Multi-tiered honed Nero-Marquina black-and-gold veined marble steps, fluted
  dark-bronze columns, and a warm backlit translucent honey-alabaster monolithic light wall.

Usage:
    blender -b --factory-startup -P examples/noir_parfum_atelier.py -- --output ./renders/noir_parfum --samples 224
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
    p.add_argument("--output", default="./renders/noir_parfum")
    p.add_argument("--samples", type=int, default=224)
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--height", type=int, default=1200)
    p.add_argument("--no-render", action="store_true")
    return p.parse_args(argv)


ARGS = parse_args()
OUT_DIR = Path(ARGS.output).resolve()
OUT_DIR.mkdir(parents=True, exist_ok=True)
BLEND_PATH = OUT_DIR / "NOIR_PARFUM.blend"
PREVIEW_PATH = OUT_DIR / "Preview.png"


# ---------------------------------------------------------------------------
# Reset & Cycles OptiX Setup (Centimeter Studio Scale = 0.01)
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
    S.view_settings.look = "AgX - Punchy"
except Exception:
    S.view_settings.look = "None"
S.view_settings.exposure = 0.08


# ---------------------------------------------------------------------------
# Procedural 2K Noir-Gold Engraved Luxury Plaque Texture
# ---------------------------------------------------------------------------
def _seg(mask, x0, y0, x1, y1, r, xx, yy):
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy + 1e-8
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / l2, 0.0, 1.0)
    px, py = x0 + t * dx, y0 + t * dy
    mask |= ((xx - px) ** 2 + (yy - py) ** 2) <= (r * r)


FONT = {
    "A": [((-0.42, -0.5), (0.0, 0.5)), ((0.42, -0.5), (0.0, 0.5)), ((-0.24, -0.10), (0.24, -0.10))],
    "B": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.20, 0.5)), ((0.20, 0.5), (0.34, 0.28)), ((0.34, 0.28), (0.18, 0.04)), ((-0.34, 0.04), (0.22, 0.04)), ((0.22, 0.04), (0.36, -0.22)), ((0.36, -0.22), (0.20, -0.5)), ((-0.34, -0.5), (0.20, -0.5))],
    "E": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.34, 0.5)), ((-0.34, 0.02), (0.22, 0.02)), ((-0.34, -0.5), (0.34, -0.5))],
    "F": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.34, 0.5)), ((-0.34, 0.04), (0.22, 0.04))],
    "I": [((0.0, -0.5), (0.0, 0.5)), ((-0.16, 0.5), (0.16, 0.5)), ((-0.16, -0.5), (0.16, -0.5))],
    "L": [((-0.32, 0.5), (-0.32, -0.5)), ((-0.32, -0.5), (0.34, -0.5))],
    "M": [((-0.42, -0.5), (-0.42, 0.5)), ((-0.42, 0.5), (0.0, -0.10)), ((0.0, -0.10), (0.42, 0.5)), ((0.42, 0.5), (0.42, -0.5))],
    "N": [((-0.36, -0.5), (-0.36, 0.5)), ((-0.36, 0.5), (0.36, -0.5)), ((0.36, -0.5), (0.36, 0.5))],
    "O": [((-0.36, 0.28), (-0.10, 0.5)), ((-0.10, 0.5), (0.10, 0.5)), ((0.10, 0.5), (0.36, 0.28)), ((0.36, 0.28), (0.36, -0.28)), ((0.36, -0.28), (0.10, -0.5)), ((0.10, -0.5), (-0.10, -0.5)), ((-0.10, -0.5), (-0.36, -0.28)), ((-0.36, -0.28), (-0.36, 0.28))],
    "P": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.20, 0.5)), ((0.20, 0.5), (0.36, 0.28)), ((0.36, 0.28), (0.20, 0.02)), ((-0.34, 0.02), (0.20, 0.02))],
    "R": [((-0.35, -0.5), (-0.35, 0.5)), ((-0.35, 0.5), (0.20, 0.5)), ((0.20, 0.5), (0.35, 0.28)), ((0.35, 0.28), (0.20, 0.02)), ((-0.35, 0.02), (0.20, 0.02)), ((0.06, 0.02), (0.38, -0.5))],
    "T": [((-0.38, 0.5), (0.38, 0.5)), ((0.0, 0.5), (0.0, -0.5))],
    "U": [((-0.34, 0.5), (-0.34, -0.28)), ((-0.34, -0.28), (-0.10, -0.5)), ((-0.10, -0.5), (0.10, -0.5)), ((0.10, -0.5), (0.34, -0.28)), ((0.34, -0.28), (0.34, 0.5))],
    "X": [((-0.36, 0.5), (0.36, -0.5)), ((0.36, 0.5), (-0.36, -0.5))],
    "0": [((-0.32, 0.32), (0.0, 0.5)), ((0.0, 0.5), (0.32, 0.32)), ((0.32, 0.32), (0.32, -0.32)), ((0.32, -0.32), (0.0, -0.5)), ((0.0, -0.5), (-0.32, -0.32)), ((-0.32, -0.32), (-0.32, 0.32))],
    "1": [((0.0, -0.5), (0.0, 0.5)), ((-0.18, 0.35), (0.0, 0.5))],
    " ": [],
}


def draw_word(mask, text, cx, cy, cw, ch, tr, sr, xx, yy):
    step = cw * tr
    sx = cx - (len(text) - 1) * step * 0.5
    for i, c in enumerate(text):
        ox = sx + i * step
        for (u0, v0), (u1, v1) in FONT.get(c, []):
            _seg(mask, ox + u0 * cw, cy + v0 * ch, ox + u1 * cw, cy + v1 * ch, sr, xx, yy)


def build_noir_plaque(w=1200, h=1500):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    img = np.zeros((h, w, 4), dtype=np.float32)
    grain = 0.006 * np.sin(xx * 0.9) * np.cos(yy * 0.9)
    img[..., 0] = np.clip(0.022 + grain, 0, 1)
    img[..., 1] = np.clip(0.020 + grain, 0, 1)
    img[..., 2] = np.clip(0.022 + grain, 0, 1)
    img[..., 3] = 1.0

    gold = np.zeros((h, w), dtype=bool)
    for inset, th in [(0.055, 0.0065), (0.095, 0.0028)]:
        on_x = ((np.abs(u - inset) < th) | (np.abs(u - (1.0 - inset)) < th)) & (v > inset) & (v < 1.0 - inset)
        on_y = ((np.abs(v - inset) < th * (w / h)) | (np.abs(v - (1.0 - inset)) < th * (w / h))) & (u > inset) & (u < 1.0 - inset)
        gold |= on_x | on_y

    # Starburst crest
    cx_e, cy_e = w * 0.5, h * 0.78
    for k in range(8):
        ang = tau * k / 8.0
        rl = w * (0.068 if k % 2 == 0 else 0.042)
        _seg(gold, cx_e, cy_e, cx_e + cos(ang) * rl, cy_e + sin(ang) * rl, 3.2, xx, yy)

    draw_word(gold, "AURELIA", w * 0.5, h * 0.58, w * 0.068, h * 0.068, 1.48, 6.6, xx, yy)
    gold |= (np.abs(v - 0.47) < 0.0025) & (u > 0.24) & (u < 0.76)
    draw_word(gold, "NOIR AMBRE", w * 0.5, h * 0.36, w * 0.036, h * 0.032, 1.45, 3.8, xx, yy)
    draw_word(gold, "EXTRAIT 100ML", w * 0.5, h * 0.21, w * 0.026, h * 0.024, 1.42, 3.0, xx, yy)

    img[gold, :3] = (0.94, 0.77, 0.42)
    bl_img = bpy.data.images.new("NoirAmbrePlaque", width=w, height=h, alpha=True)
    bl_img.pixels.foreach_set(img.ravel())
    bl_img.pack()
    return bl_img


# ---------------------------------------------------------------------------
# Dark Architectural Luxury Materials (Nero-Marquina + Backlit Alabaster + Cut Crystal)
# ---------------------------------------------------------------------------
def make_pbr(name, rgb, rough=0.25, metal=0.0, coat=0.0, coat_rough=0.05, spec=0.5,
             transmission=0.0, ior=1.45, emit=None, emit_str=0.0, bump=None, sss=0.0):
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
    if transmission > 0:
        b.inputs["Transmission Weight"].default_value = transmission
        b.inputs["IOR"].default_value = ior
    if emit and emit_str > 0:
        b.inputs["Emission Color"].default_value = (*emit, 1.0)
        b.inputs["Emission Strength"].default_value = emit_str
    if sss > 0 and "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Scale"].default_value = 0.04
    if bump:
        scale, detail, strength, dist = bump
        tc = nt.nodes.new("ShaderNodeTexCoord")
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = scale
        ns.inputs["Detail"].default_value = detail
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = strength
        bp.inputs["Distance"].default_value = dist
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        nt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def make_nero_marquina_marble(name="M_Nero_Marquina_Marble", rough=0.34, coat=0.18):
    """Authentic luxury Nero-Marquina obsidian-black marble with delicate razor-thin organic antique-gold & ivory mineral fissures."""
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.12
    b.inputs["Specular IOR Level"].default_value = 0.42
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.048, 0.048, 0.048)
    mp.inputs["Rotation"].default_value = (radians(12.0), radians(8.0), radians(34.0))

    # Fine organic distorted quartz/gold vein network (never thick zebra bands!)
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "DIAGONAL"
    wv.wave_profile = "SIN"
    wv.inputs["Scale"].default_value = 1.45
    wv.inputs["Distortion"].default_value = 13.5
    wv.inputs["Detail"].default_value = 12.0
    wv.inputs["Detail Scale"].default_value = 2.4
    wv.inputs["Detail Roughness"].default_value = 0.65

    # Secondary wispy white/gold micro-crack modulation so veins thin out and branch naturally
    ns_mask = nt.nodes.new("ShaderNodeTexNoise")
    ns_mask.inputs["Scale"].default_value = 2.2
    ns_mask.inputs["Detail"].default_value = 8.0
    ns_mask.inputs["Roughness"].default_value = 0.58

    math_mul = nt.nodes.new("ShaderNodeMath")
    math_mul.operation = "MULTIPLY"

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.0
    cr.color_ramp.elements[0].color = (0.009, 0.010, 0.012, 1.0)     # 88% velvety obsidian black
    e1 = cr.color_ramp.elements.new(0.68)
    e1.color = (0.015, 0.016, 0.019, 1.0)                             # subtle mineral depth
    e2 = cr.color_ramp.elements.new(0.80)
    e2.color = (0.14, 0.11, 0.07, 1.0)                                # thin smoky-amber halo
    cr.color_ramp.elements[3].position = 0.88
    cr.color_ramp.elements[3].color = (0.86, 0.72, 0.44, 1.0)         # razor-thin antique-gold fissure

    # Subtle stone micro-bump along mineral veins
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.045
    bp.inputs["Distance"].default_value = 0.002

    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], wv.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], ns_mask.inputs["Vector"])
    nt.links.new(wv.outputs["Fac"], math_mul.inputs[0])
    nt.links.new(ns_mask.outputs["Fac"], math_mul.inputs[1])
    nt.links.new(math_mul.outputs["Value"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(math_mul.outputs["Value"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def make_backlit_alabaster():
    """Warm backlit translucent honey-alabaster monolithic architectural screen with organic stone clouds!"""
    m = bpy.data.materials.new("M_Backlit_Honey_Alabaster")
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.42
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.025, 0.025, 0.025)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 2.4
    ns.inputs["Detail"].default_value = 8.0
    ns.inputs["Roughness"].default_value = 0.62
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.25
    cr.color_ramp.elements[0].color = (0.32, 0.16, 0.06, 1.0)
    e_mid = cr.color_ramp.elements.new(0.55)
    e_mid.color = (0.86, 0.56, 0.24, 1.0)
    cr.color_ramp.elements[2].position = 0.85
    cr.color_ramp.elements[2].color = (1.0, 0.84, 0.56, 1.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])
    nt.links.new(ns.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(cr.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 1.65
    return m


mat_marble_dark = make_nero_marquina_marble("M_Nero_Marquina_Stairs", rough=0.40, coat=0.12)
mat_marble_stage = make_nero_marquina_marble("M_Nero_Marquina_Floor", rough=0.68, coat=0.04)
mat_dark_bronze = make_pbr("M_Fluted_Dark_Bronze", (0.14, 0.10, 0.065), rough=0.30, metal=0.95)
mat_champagne_gold = make_pbr("M_Champagne_Gold", (0.94, 0.77, 0.42), rough=0.12, metal=1.0, coat=0.25)
mat_brushed_gold = make_pbr("M_Brushed_Gold", (0.86, 0.68, 0.34), rough=0.20, metal=1.0)
mat_alabaster = make_backlit_alabaster()
mat_studio_wall = make_pbr("M_Obsidian_Studio_Wall", (0.012, 0.013, 0.015), rough=0.88, spec=0.08)

mat_crystal_heavy = make_pbr("M_Heavy_Cut_Crystal", (0.99, 0.992, 0.996), rough=0.003, transmission=0.99, ior=1.56, coat=0.8)
mat_cognac_amber = make_pbr("M_Cognac_Amber_Parfum", (0.88, 0.36, 0.03), rough=0.008, transmission=0.95, ior=1.48)
mat_black_onyx = make_pbr("M_Polished_Black_Onyx", (0.012, 0.012, 0.014), rough=0.08, coat=1.0, coat_rough=0.015)
mat_crimson_velvet = make_pbr("M_Couture_Crimson_Velvet", (0.58, 0.016, 0.022), rough=0.34, coat=0.18, sss=0.22, bump=(160.0, 5.0, 0.04, 0.001))

mat_noir_plaque = bpy.data.materials.new("M_Noir_Ambre_Plaque")
_nt_p = mat_noir_plaque.node_tree
_bp = _nt_p.nodes["Principled BSDF"]
_bp.inputs["Roughness"].default_value = 0.28
_bp.inputs["Metallic"].default_value = 0.35
_tx_p = _nt_p.nodes.new("ShaderNodeTexImage")
_tx_p.image = build_noir_plaque()
_nt_p.links.new(_tx_p.outputs["Color"], _bp.inputs["Base Color"])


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
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=(bevel > 0))


def make_lathe(name, prof, segs, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, smooth=True, bevel_edges=0.0):
    bm = bmesh.new()
    rings = []
    for r, z in prof:
        rings.append([bm.verts.new((0, 0, z))] if r <= 1e-5 else [bm.verts.new((r * cos(tau * i / segs), r * sin(tau * i / segs), z)) for i in range(segs)])
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        if len(r0) == segs and len(r1) == segs:
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
        elif len(r0) == 1 and len(r1) == segs:
            for i in range(segs):
                bm.faces.new((r0[0], r1[(i + 1) % segs], r1[i]))
        elif len(r0) == segs and len(r1) == 1:
            for i in range(segs):
                bm.faces.new((r0[i], r0[(i + 1) % segs], r1[0]))
    if bevel_edges > 0.0:
        sharp = [e for e in bm.edges if e.calc_face_angle(0.0) > radians(12.0)]
        if sharp:
            bmesh.ops.bevel(bm, geom=sharp, offset=bevel_edges, segments=2, affect="EDGES", clamp_overlap=True)
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=smooth)


def make_fluted_cylinder(name, r_outer, z0, z1, flutes, depth, mat, pos=(0, 0, 0), parent=None):
    segs = flutes * 6
    bm = bmesh.new()
    z_steps = [z0, z0 + 0.15, z0 + 0.50, z1 - 0.50, z1 - 0.15, z1]
    r_facs = [0.96, 1.0, 1.0, 1.0, 1.0, 0.96]
    flute_facs = [0.0, 0.0, 1.0, 1.0, 0.0, 0.0]
    rings = []
    for z, rf, ff in zip(z_steps, r_facs, flute_facs):
        ring = []
        for i in range(segs):
            ang = tau * i / segs
            rad = r_outer * rf - ff * depth * (max(0.0, sin(ang * flutes)) ** 1.6)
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


# ---------------------------------------------------------------------------
# 01 / ENVIRONMENT: Nero-Marquina Marble Architectural Staircase & Backlit Alabaster Screen
# ---------------------------------------------------------------------------
group("01_Environment")
env_root = link("E01_Noir_Architectural_Stage", pos=(0.0, 0.0, 0.0))

# Generously Sized Enclosed Matte Studio Chamber (guarantees cov = 1.000 across all 4 orbiting Cam variants!)
make_box("E01a_Studio_Floor", 320.0, 280.0, -8.0, 0.0, 0.05, mat_marble_stage, pos=(0.0, -5.0, 0.0), parent=env_root, segs=1)
make_box("E01b_Studio_Back_Wall", 320.0, 4.0, -40.0, 160.0, 0.0, mat_studio_wall, pos=(0.0, 52.0, 0.0), parent=env_root, segs=1)
make_box("E01c_Studio_Front_Wall", 320.0, 4.0, -40.0, 160.0, 0.0, mat_studio_wall, pos=(0.0, -76.0, 0.0), parent=env_root, segs=1)
make_box("E01d_Studio_Left_Wall", 4.0, 280.0, -40.0, 160.0, 0.0, mat_studio_wall, pos=(-84.0, -10.0, 0.0), parent=env_root, segs=1)
make_box("E01e_Studio_Right_Wall", 4.0, 280.0, -40.0, 160.0, 0.0, mat_studio_wall, pos=(84.0, -10.0, 0.0), parent=env_root, segs=1)

# Stepped Nero-Marquina Architectural Marble Staircase Plinths (Asymmetric Golden-Ratio Rhythm!)
# Step 1 (Wide Low Architectural Base): Z = 0.0 .. 1.8
make_box("E02a_Marble_Step_Base", 38.0, 22.0, 0.0, 1.80, 0.16, mat_marble_dark, pos=(-1.0, 2.5, 0.0), parent=env_root)
make_box("E02a_Base_Gold_Inlay", 38.06, 22.06, 1.25, 1.42, 0.02, mat_champagne_gold, pos=(-1.0, 2.5, 0.0), parent=env_root, segs=1)

# Step 2 (Center-Main Hero Marble Pedestal): Z = 1.80 .. 4.60
HERO_X, HERO_Y, HERO_Z = 0.8, 0.4, 4.60
make_box("E02b_Hero_Marble_Block", 15.6, 12.8, 1.80, HERO_Z, 0.18, mat_marble_dark, pos=(HERO_X, HERO_Y, 0.0), parent=env_root)
make_box("E02b_Hero_Gold_Trim", 15.66, 12.86, HERO_Z - 0.55, HERO_Z - 0.36, 0.02, mat_champagne_gold, pos=(HERO_X, HERO_Y, 0.0), parent=env_root, segs=1)

# Step 3 (Left Mid-Height Marble Step for Couture Lipstick): Z = 1.80 .. 3.40
LEFT_X, LEFT_Y, LEFT_Z = -11.6, -1.6, 3.40
make_box("E02c_Left_Lipstick_Block", 10.6, 9.4, 1.80, LEFT_Z, 0.16, mat_marble_dark, pos=(LEFT_X, LEFT_Y, 0.0), parent=env_root)

# Step 4 (Right Low Foreground Accent Slab for Gold Travel Atomizer): Z = 0.0 .. 1.80 (cleanly separated forward-right!)
RIGHT_X, RIGHT_Y, RIGHT_Z = 14.4, -5.8, 1.80
make_box("E02d_Right_Accent_Plinth", 9.6, 7.6, 0.0, RIGHT_Z, 0.16, mat_marble_dark, pos=(RIGHT_X, RIGHT_Y, 0.0), rot=(0, 0, radians(-14)), parent=env_root)
make_box("E02d_Right_Gold_Trim", 9.66, 7.66, RIGHT_Z - 0.50, RIGHT_Z - 0.36, 0.02, mat_champagne_gold, pos=(RIGHT_X, RIGHT_Y, 0.0), rot=(0, 0, radians(-14)), parent=env_root, segs=1)

# Backlit Translucent Honey-Alabaster Architectural Screen + Fluted Dark-Bronze Flanking Columns (Y = 30.0)!
make_box("E03a_Backlit_Alabaster_Monolith", 36.0, 1.8, 0.0, 44.0, 0.10, mat_alabaster, pos=(0.0, 32.0, 0.0), parent=env_root, segs=1)
# Dark bronze architectural frame ribs dividing the alabaster monolith into a 3-bay luxury boutique screen!
for bx_f in (-18.5, -10.2, 10.2, 18.5):
    make_box(f"E03b_Bronze_Screen_Frame_{int(bx_f)}", 1.15, 2.8, 0.0, 45.0, 0.08, mat_dark_bronze, pos=(bx_f, 31.2, 0.0), parent=env_root)
for cx_f in (-24.5, 24.5):
    make_fluted_cylinder(f"E03c_Fluted_Bronze_Col_{int(cx_f)}", 3.2, 0.0, 46.0, 20, 0.24, mat_dark_bronze, pos=(cx_f, 26.0, 0.0), parent=env_root)
# Architectural Dark Marble Rear Dado Ledge
make_box("E03d_Rear_Marble_Dado", 120.0, 8.0, 0.0, 2.8, 0.15, mat_marble_dark, pos=(0.0, 27.5, 0.0), parent=env_root)


# ---------------------------------------------------------------------------
# 02 / HERO COSMETICS: Cut-Crystal Noir Ambre Flacon + Couture Crimson Lipstick + Gold Atomizer
# ---------------------------------------------------------------------------
group("02_Hero_Cosmetics")

# === HERO 1 (CENTER): Heavy Octagonal Beveled Crystal Perfume Flacon (AURELIA NOIR AMBRE) ===
flacon_root = link("H01_Noir_Ambre_Parfum", pos=(HERO_X, HERO_Y, HERO_Z + 0.01), rot=(0, 0, radians(-5.0)))

# Heavy beveled architectural rectangular-chamfered crystal flacon (faceted 8-sided crystal geometry!)
bm_fl = bmesh.new()
bmesh.ops.create_cube(bm_fl, size=1.0)
for v in bm_fl.verts:
    v.co.x *= 10.6
    v.co.y *= 5.6
    v.co.z = (v.co.z + 0.5) * 12.6
# Heavy vertical corner chamfers (classic Chanel/Tom Ford/MFK architectural flacon cut!)
vert_edges = [e for e in bm_fl.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 6.0]
bmesh.ops.bevel(bm_fl, geom=vert_edges, offset=1.15, segments=1, affect="EDGES", clamp_overlap=True)
# Micro-bevel all remaining crystal edges so every prism catches crisp golden specular lines!
bmesh.ops.bevel(bm_fl, geom=list(bm_fl.edges), offset=0.14, segments=3, affect="EDGES", clamp_overlap=True)
finish_mesh("H01a_Cut_Crystal_Flacon", bm_fl, mat_crystal_heavy, parent=flacon_root, smooth=True)

# Glowing Cognac-Amber Liquid Core inside the thick crystal glass base & walls!
make_box("H01b_Cognac_Amber_Elixir", 8.0, 3.6, 2.25, 10.65, 0.35, mat_cognac_amber, parent=flacon_root, segs=3)

# Recessed 3D Champagne-Gold Framed Obsidian-Black Front Plaque (AURELIA NOIR AMBRE)
make_box("H01c_Plaque_Gold_Bezel", 6.65, 0.16, 2.95, 9.65, 0.03, mat_champagne_gold, pos=(0.0, -2.84, 0.0), parent=flacon_root, segs=2)
bm_pl = bmesh.new()
uv_l = bm_pl.loops.layers.uv.new("UVMap")
pw, ph = 6.25, 6.30
vs = [
    bm_pl.verts.new((-pw / 2, -2.93, 3.15)),
    bm_pl.verts.new(( pw / 2, -2.93, 3.15)),
    bm_pl.verts.new(( pw / 2, -2.93, 3.15 + ph)),
    bm_pl.verts.new((-pw / 2, -2.93, 3.15 + ph)),
]
fp = bm_pl.faces.new(vs)
for lp, uv in zip(fp.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
    lp[uv_l].uv = uv
finish_mesh("H01d_Noir_Engraved_Plaque", bm_pl, mat_noir_plaque, parent=flacon_root, smooth=False)

# Stepped Knurled Champagne-Gold Perfume Collar + Heavy Beveled Black-Onyx & Gold Crown Cap!
make_lathe("H01e_Gold_Neck_Collar", [
    (0.0, 12.58), (2.20, 12.58), (2.32, 12.82), (2.32, 13.55), (2.05, 13.75), (2.05, 14.25), (0.0, 14.25)
], 72, mat_champagne_gold, parent=flacon_root)
# 64 Micro-Knurl Ridges on Gold Collar
bm_kn = bmesh.new()
for ki in range(64):
    ka = tau * ki / 64.0
    m_k = Matrix.Translation((2.32 * cos(ka), 2.32 * sin(ka), 13.18)) @ Matrix.Rotation(ka, 4, "Z") @ Matrix.Diagonal((0.04, 0.07, 0.68, 1.0))
    bmesh.ops.create_cube(bm_kn, size=1.0, matrix=m_k)
finish_mesh("H01f_Collar_Knurl", bm_kn, mat_brushed_gold, parent=flacon_root, smooth=False)

# Heavy Sculpted Octagonal Black-Onyx Cap with Gold Crown Waist Ring!
bm_cap = bmesh.new()
bmesh.ops.create_cube(bm_cap, size=1.0)
for v in bm_cap.verts:
    v.co.x *= 4.8
    v.co.y *= 4.2
    v.co.z = (v.co.z + 0.5) * 4.2 + 14.22
v_ec = [e for e in bm_cap.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 2.0]
bmesh.ops.bevel(bm_cap, geom=v_ec, offset=0.55, segments=1, affect="EDGES", clamp_overlap=True)
bmesh.ops.bevel(bm_cap, geom=list(bm_cap.edges), offset=0.10, segments=3, affect="EDGES", clamp_overlap=True)
finish_mesh("H01g_Black_Onyx_Crown_Cap", bm_cap, mat_black_onyx, parent=flacon_root, smooth=True)
make_box("H01h_Cap_Gold_Belt", 4.86, 4.26, 14.55, 14.88, 0.06, mat_champagne_gold, parent=flacon_root, segs=2)

# === HERO 2 (LEFT MID-LOW): Couture Sculpted Crimson-Velvet Lipstick + Matching Detached Cap! ===
lip_root = link("H02_Couture_Lipstick", pos=(LEFT_X - 1.6, LEFT_Y + 0.4, LEFT_Z + 0.01), rot=(0, 0, radians(18.0)))
# Square Fluted Obsidian-Black & Champagne-Gold Lipstick Base
make_box("H02a_Lipstick_Base_Noir", 2.55, 2.55, 0.0, 3.85, 0.10, mat_black_onyx, parent=lip_root)
make_box("H02b_Lipstick_Gold_Waist", 2.62, 2.62, 3.55, 4.05, 0.04, mat_champagne_gold, parent=lip_root, segs=2)
make_lathe("H02c_Lipstick_Gold_Sleeve", [
    (0.0, 4.02), (1.02, 4.02), (1.06, 4.18), (1.06, 6.75), (0.94, 6.85), (0.94, 4.15), (0.0, 4.15)
], 64, mat_champagne_gold, parent=lip_root)
# Sculpted Angled Couture Crimson-Velvet Lipstick Bullet (classic diagonal kiss-cut!)
bm_bul = bmesh.new()
bmesh.ops.create_cone(bm_bul, cap_ends=True, cap_tris=False, segments=64, radius1=0.84, radius2=0.76, depth=3.6)
for v in bm_bul.verts:
    v.co.z += 8.45
    # Crisp diagonal couture lip-bullet bevel slice facing front-right!
    z_cut = 9.45 + 0.85 * (v.co.x / 0.84) + 0.35 * (v.co.y / 0.84)
    if v.co.z > z_cut:
        v.co.z = z_cut
bmesh.ops.bevel(bm_bul, geom=[e for e in bm_bul.edges if e.calc_face_angle(0.0) > radians(25.0)], offset=0.06, segments=2, affect="EDGES", clamp_overlap=True)
finish_mesh("H02d_Crimson_Lipstick_Bullet", bm_bul, mat_crimson_velvet, parent=lip_root, smooth=True)

# Detached Square Obsidian & Gold Lipstick Cap standing cleanly beside the open lipstick!
cap2_root = link("H02e_Lipstick_Cap_Unit", pos=(LEFT_X + 2.6, LEFT_Y - 1.2, LEFT_Z + 0.01), rot=(0, 0, radians(-14.0)))
make_box("H02f_Lipstick_Cap_Body", 2.60, 2.60, 0.0, 5.45, 0.10, mat_black_onyx, parent=cap2_root)
make_box("H02g_Lipstick_Cap_GoldRim", 2.64, 2.64, 0.08, 0.42, 0.03, mat_champagne_gold, parent=cap2_root, segs=2)

# === HERO 3 (RIGHT LOW FOREGROUND): Ribbed Brushed-Gold Travel Parfum Atomizer resting cleanly on Marble Slab! ===
atom_root = link("H03_Gold_Travel_Atomizer", pos=(RIGHT_X + 0.1, RIGHT_Y - 0.2, RIGHT_Z + 1.12), rot=(radians(90.0), 0.0, radians(-28.0)))
make_fluted_cylinder("H03a_Atomizer_Gold_Body", 1.02, -3.6, 2.2, 24, 0.045, mat_brushed_gold, parent=atom_root)
make_lathe("H03b_Atomizer_Noir_Cap", [
    (0.0, 2.18), (1.02, 2.18), (1.02, 4.15), (0.92, 4.28), (0.0, 4.30)
], 64, mat_black_onyx, parent=atom_root)
make_lathe("H03c_Atomizer_Gold_Ring", [
    (1.01, 2.08), (1.06, 2.08), (1.06, 2.32), (1.01, 2.32)
], 64, mat_champagne_gold, parent=atom_root)


# ---------------------------------------------------------------------------
# 03 / CHIAROSCURO WARM GOLD & BACKLIT ALABASTER LIGHTING + 56mm EDITORIAL CAMERA
# ---------------------------------------------------------------------------
group("03_Lighting_and_Camera")

S.world = bpy.data.worlds.new("Noir_Atelier_World")
S.world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.011, 0.010, 1.0)
S.world.node_tree.nodes["Background"].inputs[1].default_value = 0.08


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    return ob


def softbox(name, pos, target, energy, w, h, color=(1.0, 0.92, 0.78), spread_deg=55, glossy=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = w, h
    ld.energy, ld.color = energy, color
    ld.spread = radians(spread_deg)
    ob = aim(link(name, ld, pos=pos), target)
    if not glossy:
        ob.visible_glossy = False
    return ob


# Crisp champagne-gold crystal edge strips + warm amber backlight making the cognac elixir glow like liquid gold!
softbox("L01_Gold_Rim_Left", (-32.0, -8.0, 22.0), (0.8, 0.4, 12.0), 6600, 5.5, 30.0, (1.0, 0.92, 0.74), 48)
softbox("L02_Cool_Rim_Right", (34.0, -4.0, 18.0), (0.8, 0.4, 11.5), 4500, 6.0, 28.0, (0.90, 0.94, 1.0), 50)
softbox("L03_Elixir_Amber_Backlight", (0.8, 18.0, 11.5), (0.8, 0.4, 10.5), 6200, 11.0, 14.0, (1.0, 0.74, 0.34), 45)
softbox("L04_Front_Plaque_Kiss", (-6.0, -48.0, 18.0), (0.0, 0.0, 10.0), 1250, 26.0, 18.0, (1.0, 0.94, 0.84), 76, glossy=False)
softbox("L05_Marble_Edge_Graze", (0.0, -28.0, 34.0), (0.5, -1.0, 3.5), 1400, 32.0, 6.0, (1.0, 0.92, 0.78), 55, glossy=True)

cam_data = bpy.data.cameras.new("Hero_Camera")
cam_data.lens = 55.0
cam_data.clip_start = 0.1
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 62.0
cam_data.dof.aperture_fstop = 4.5
cam = link("Hero_Camera", cam_data, pos=(0.4, -62.5, 15.6))
aim(cam, (0.4, 1.0, 11.0))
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
