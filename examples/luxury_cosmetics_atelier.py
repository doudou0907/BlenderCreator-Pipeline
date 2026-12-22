"""Scene 02: Luxury Black-Gold Floating Crystal Flacon & Sculpted Molten-Gold Splash Atelier.

Demonstrates BlenderCreator's high-contrast commercial product staging, procedural engraved Art-Deco
typography, sculpted Metaball-to-Mesh dynamic fluid geometry, and multi-cam ready studio enclosure:
- Heavy smoked bevel crystal flacon tilted dynamically on an obsidian cyclorama studio chamber
- Procedural NumPy high-res alpha-masked Art-Deco diagonal champagne-gold filigree & wordmark engraving
- Sculpted dynamic molten-gold liquid plume erupting directly out of the open crystal neck (converted
  from high-res Metaballs to clean production MESH) + 90 suspended glistening liquid-gold micro-droplets
- Detached floating heavy crystal & brushed-gold inner-sleeve cap magnetically aligned opposite the neck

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
S.cycles.max_bounces = 14
S.cycles.glossy_bounces = 10
S.cycles.transmission_bounces = 14
S.cycles.transparent_max_bounces = 14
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
    S.view_settings.look = "AgX - Punchy"
except Exception:
    S.view_settings.look = "None"
S.view_settings.exposure = 0.22


# ---------------------------------------------------------------------------
# Procedural High-Resolution Art-Deco Engraved Gold Filigree Texture
# ---------------------------------------------------------------------------
def _seg(mask, x0, y0, x1, y1, r, xx, yy):
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy + 1e-8
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / l2, 0.0, 1.0)
    px, py = x0 + t * dx, y0 + t * dy
    mask |= ((xx - px) ** 2 + (yy - py) ** 2) <= (r * r)


FONT = {
    "A": [((-0.42, -0.5), (0.0, 0.5)), ((0.42, -0.5), (0.0, 0.5)), ((-0.24, -0.10), (0.24, -0.10))],
    "E": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.34, 0.5)), ((-0.34, 0.02), (0.22, 0.02)), ((-0.34, -0.5), (0.34, -0.5))],
    "F": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.34, 0.5)), ((-0.34, 0.04), (0.22, 0.04))],
    "I": [((0.0, -0.5), (0.0, 0.5)), ((-0.16, 0.5), (0.16, 0.5)), ((-0.16, -0.5), (0.16, -0.5))],
    "L": [((-0.32, 0.5), (-0.32, -0.5)), ((-0.32, -0.5), (0.34, -0.5))],
    "M": [((-0.42, -0.5), (-0.42, 0.5)), ((-0.42, 0.5), (0.0, -0.10)), ((0.0, -0.10), (0.42, 0.5)), ((0.42, 0.5), (0.42, -0.5))],
    "N": [((-0.36, -0.5), (-0.36, 0.5)), ((-0.36, 0.5), (0.36, -0.5)), ((0.36, -0.5), (0.36, 0.5))],
    "O": [((-0.36, 0.28), (-0.10, 0.5)), ((-0.10, 0.5), (0.10, 0.5)), ((0.10, 0.5), (0.36, 0.28)), ((0.36, 0.28), (0.36, -0.28)), ((0.36, -0.28), (0.10, -0.5)), ((0.10, -0.5), (-0.10, -0.5)), ((-0.10, -0.5), (-0.36, -0.28)), ((-0.36, -0.28), (-0.36, 0.28))],
    "P": [((-0.34, -0.5), (-0.34, 0.5)), ((-0.34, 0.5), (0.20, 0.5)), ((0.20, 0.5), (0.36, 0.28)), ((0.36, 0.28), (0.20, 0.02)), ((-0.34, 0.02), (0.20, 0.02))],
    "R": [((-0.35, -0.5), (-0.35, 0.5)), ((-0.35, 0.5), (0.20, 0.5)), ((0.20, 0.5), (0.35, 0.28)), ((0.35, 0.28), (0.20, 0.02)), ((-0.35, 0.02), (0.20, 0.02)), ((0.06, 0.02), (0.38, -0.5))],
    "S": [((0.34, 0.34), (0.05, 0.5)), ((0.05, 0.5), (-0.32, 0.32)), ((-0.32, 0.32), (-0.28, 0.08)), ((-0.28, 0.08), (0.28, -0.08)), ((0.28, -0.08), (0.32, -0.32)), ((0.32, -0.32), (-0.05, -0.5)), ((-0.05, -0.5), (-0.34, -0.34))],
    "U": [((-0.34, 0.5), (-0.34, -0.28)), ((-0.34, -0.28), (-0.10, -0.5)), ((-0.10, -0.5), (0.10, -0.5)), ((0.10, -0.5), (0.34, -0.28)), ((0.34, -0.28), (0.34, 0.5))],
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


def build_artdeco_gold_alpha(w=1200, h=1400):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    gold = np.zeros((h, w), dtype=bool)

    for inset, th in [(0.05, 0.009), (0.16, 0.005)]:
        on_x = ((np.abs(u - inset) < th) | (np.abs(u - (1.0 - inset)) < th)) & (v > inset) & (v < 1.0 - inset)
        on_y = ((np.abs(v - inset) < th * (w / h)) | (np.abs(v - (1.0 - inset)) < th * (w / h))) & (u > inset) & (u < 1.0 - inset)
        gold |= on_x | on_y

    in_band = (u > 0.05) & (u < 0.95) & (v > 0.05) & (v < 0.95) & ~((u > 0.16) & (u < 0.84) & (v > 0.16) & (v < 0.84))
    diag = np.abs(((u * 8.0 + v * 9.0) % 1.0) - 0.5) < 0.08
    gold |= in_band & diag

    draw_word(gold, "AURELIA", w * 0.5, h * 0.62, w * 0.056, h * 0.068, 1.48, 6.5, xx, yy)
    gold |= (np.abs(v - 0.51) < 0.003) & (u > 0.36) & (u < 0.64)
    draw_word(gold, "PARFUM", w * 0.5, h * 0.38, w * 0.036, h * 0.038, 1.46, 4.4, xx, yy)
    draw_word(gold, "100ML", w * 0.5, h * 0.28, w * 0.032, h * 0.032, 1.46, 4.0, xx, yy)

    img = np.zeros((h, w, 4), dtype=np.float32)
    img[gold, 0], img[gold, 1], img[gold, 2], img[gold, 3] = 0.96, 0.80, 0.42, 1.0
    bl_img = bpy.data.images.new("ArtDecoGoldPlaque", width=w, height=h, alpha=True)
    bl_img.pixels.foreach_set(img.ravel())
    bl_img.pack()
    return bl_img


# ---------------------------------------------------------------------------
# Cycles AgX Luxury Material Library
# ---------------------------------------------------------------------------
def make_pbr(name, rgb, rough=0.20, metal=0.0, coat=0.0, coat_rough=0.04, trans=0.0, ior=1.52, bump=None):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = coat_rough
    if trans > 0:
        b.inputs["Transmission Weight"].default_value = trans
        b.inputs["IOR"].default_value = ior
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


mat_crystal_smoke = make_pbr("M_Smoked_Heavy_Crystal", (0.94, 0.88, 0.74), rough=0.005, trans=0.985, ior=1.56, coat=0.85, coat_rough=0.008)
mat_liquid_gold = make_pbr(
    "M_Liquid_Gold_Splash", (0.98, 0.70, 0.16), rough=0.015, metal=0.14, trans=0.96, ior=1.48,
    coat=1.0, coat_rough=0.008, bump=(2.8, 5.0, 0.09, 0.08)
)
mat_brushed_gold = make_pbr("M_Satin_Champagne_Gold", (0.94, 0.75, 0.38), rough=0.16, metal=1.0, coat=0.25)
mat_obsidian_inner = make_pbr("M_Noir_Elixir_Core", (0.015, 0.010, 0.004), rough=0.06, trans=0.22, ior=1.48)
mat_black_bg = make_pbr("M_Obsidian_Studio_Void", (0.002, 0.002, 0.003), rough=0.95)

mat_gold_decal = bpy.data.materials.new("M_ArtDeco_Gold_Engraving")
_nt_g = mat_gold_decal.node_tree
_bg = _nt_g.nodes["Principled BSDF"]
_bg.inputs["Metallic"].default_value = 1.0
_bg.inputs["Roughness"].default_value = 0.12
_bg.inputs["Emission Color"].default_value = (1.0, 0.84, 0.44, 1.0)
_bg.inputs["Emission Strength"].default_value = 0.42
_tx_g = _nt_g.nodes.new("ShaderNodeTexImage")
_tx_g.image = build_artdeco_gold_alpha()
_nt_g.links.new(_tx_g.outputs["Color"], _bg.inputs["Base Color"])
_nt_g.links.new(_tx_g.outputs["Alpha"], _bg.inputs["Alpha"])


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


def make_bevel_box(name, w, d, h, bevel, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, segs=4):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= w
        v.co.y *= d
        v.co.z *= h
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=(bevel > 0.0))


def make_lathe(name, prof, segs, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None):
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
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=True)


# ---------------------------------------------------------------------------
# 01 / ENVIRONMENT: Enclosed Matte-Obsidian Commercial Studio Chamber
# (Guarantees 100% camera frustum backdrop coverage across all 4 orbiting Cam variants!)
# ---------------------------------------------------------------------------
group("01_Environment")
env_root = link("E01_Obsidian_Studio_Chamber")
make_bevel_box("E01a_Studio_Back_Wall", 150.0, 4.0, 120.0, 0.0, mat_black_bg, pos=(0.0, 44.0, 5.0), parent=env_root)
make_bevel_box("E01b_Studio_Front_Wall", 150.0, 4.0, 120.0, 0.0, mat_black_bg, pos=(0.0, -64.0, 5.0), parent=env_root)
make_bevel_box("E01c_Studio_Left_Wall", 4.0, 112.0, 120.0, 0.0, mat_black_bg, pos=(-73.0, -10.0, 5.0), parent=env_root)
make_bevel_box("E01d_Studio_Right_Wall", 4.0, 112.0, 120.0, 0.0, mat_black_bg, pos=(73.0, -10.0, 5.0), parent=env_root)
make_bevel_box("E01e_Studio_Floor", 150.0, 112.0, 4.0, 0.0, mat_black_bg, pos=(0.0, -10.0, -42.0), parent=env_root)
make_bevel_box("E01f_Studio_Ceiling", 150.0, 112.0, 4.0, 0.0, mat_black_bg, pos=(0.0, -10.0, 56.0), parent=env_root)


# ---------------------------------------------------------------------------
# 02 / HERO: Unified Black-Gold Crystal Flacon + Molten-Gold Splash + Floating Cap
# ---------------------------------------------------------------------------
hero_col = group("02_Hero_Cosmetics")
hero_root = link("H00_BlackGold_Flacon_Assembly", pos=(0.0, 0.0, 0.0))

# Tilted heavy beveled crystal bottle (lower-left pointing diagonally up-right at +54 deg!)
bt_root = link("H01_BlackGold_Flacon", pos=(-6.8, 0.0, -2.0), rot=(radians(8.0), radians(54.0), radians(8.0)), parent=hero_root)
make_bevel_box("H01a_Heavy_Crystal_Flacon", 9.6, 5.2, 11.4, 0.42, mat_crystal_smoke, parent=bt_root, segs=5)
make_bevel_box("H01b_Inner_Noir_Elixir", 7.4, 3.4, 8.6, 0.22, mat_obsidian_inner, pos=(0.0, 0.0, 0.4), parent=bt_root, segs=3)

# Engraved champagne-gold Art-Deco filigree plaque on the front crystal face
bm_p = bmesh.new()
uv_l = bm_p.loops.layers.uv.new("UVMap")
pw, ph = 8.4, 10.0
vs = [
    bm_p.verts.new((-pw / 2, -2.63, -ph / 2)),
    bm_p.verts.new((pw / 2, -2.63, -ph / 2)),
    bm_p.verts.new((pw / 2, -2.63, ph / 2)),
    bm_p.verts.new((-pw / 2, -2.63, ph / 2)),
]
f = bm_p.faces.new(vs)
for lp, uv in zip(f.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
    lp[uv_l].uv = uv
finish_mesh("H01c_ArtDeco_Gold_Plaque", bm_p, mat_gold_decal, parent=bt_root, smooth=False)

# Sculpted crystal glass bottle neck & open brushed-gold collar ring
make_lathe("H01d_Crystal_Neck", [
    (1.25, 5.65), (1.75, 5.70), (1.75, 6.85), (1.92, 7.05), (1.92, 7.45), (1.40, 7.45), (1.40, 5.65)
], 64, mat_crystal_smoke, parent=bt_root)
make_lathe("H01e_Gold_Neck_Collar", [
    (1.74, 5.68), (1.98, 5.68), (1.98, 6.32), (1.74, 6.32)
], 64, mat_brushed_gold, parent=bt_root)

# Detached Floating Heavy Crystal & Brushed-Gold Cap magnetically aligned opposite the neck
cap_root = link("H02_Floating_Crystal_Cap", pos=(6.2, -0.3, 2.0), rot=(radians(14.0), radians(74.0), radians(-18.0)), parent=hero_root)
make_bevel_box("H02a_Cap_Crystal_Block", 4.8, 4.8, 4.6, 0.34, mat_crystal_smoke, pos=(0.0, 0.0, 2.4), parent=cap_root, segs=4)
make_lathe("H02b_Cap_Gold_InnerSleeve", [
    (1.62, -1.15), (2.10, -1.15), (2.10, 0.55), (1.92, 0.55), (1.92, 3.85), (0.0, 3.85), (0.0, 3.35), (1.62, 3.35)
], 64, mat_brushed_gold, parent=cap_root)

bpy.context.view_layer.update()
mouth_pos = bt_root.matrix_world @ Vector((0.0, 0.0, 7.05))
neck_axis = (bt_root.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()

# ERUPTING SCULPTED 3D LIQUID-GOLD SPLASH WAVE (Metaballs -> baked cleanly into production MESH!)
mb_g = bpy.data.metaballs.new("H03_Liquid_Gold_Splash")
mb_g.resolution = 0.095
mb_g.render_resolution = 0.095
mb_g.threshold = 0.44
mb_g.materials.append(mat_liquid_gold)
mb_ob = link("H03_Liquid_Gold_Splash", mb_g, parent=hero_root)

rng = np.random.default_rng(779)
for t in np.linspace(0.0, 1.0, 56):
    p_base = mouth_pos + neck_axis * (t * 5.4)
    curl_x = 1.45 * sin(t * pi * 1.8) + 1.8 * (t ** 1.6)
    curl_y = 0.85 * cos(t * pi * 2.4)
    curl_z = 8.4 * (t ** 1.35) + 0.65 * sin(t * pi * 2.5)
    pos_t = Vector((p_base.x + curl_x, p_base.y + curl_y, p_base.z + curl_z))
    rad = 0.58 + 0.78 * sin(t * pi * 0.82) + 0.24 * sin(t * 16.0)
    el = mb_g.elements.new()
    el.type = "BALL"
    el.co = pos_t
    el.radius = max(0.32, rad)

    if t > 0.12:
        ang = t * tau * 2.8
        off_r = 0.62 + 0.72 * sin(t * pi)
        el2 = mb_g.elements.new()
        el2.type = "BALL"
        el2.co = (pos_t.x + off_r * cos(ang), pos_t.y + off_r * sin(ang) * 0.65, pos_t.z + 0.48 * sin(ang))
        el2.radius = max(0.24, rad * 0.62)
    if t > 0.28 and int(t * 56) % 2 == 0:
        ang2 = -t * tau * 2.1 + 1.4
        off_r2 = 0.95 * sin(t * pi)
        el3 = mb_g.elements.new()
        el3.type = "BALL"
        el3.co = (pos_t.x + off_r2 * cos(ang2), pos_t.y + 0.4 * sin(ang2), pos_t.z + 0.55 * cos(ang2))
        el3.radius = max(0.22, rad * 0.50)

# Bake Metaball fluid directly to a smooth polygon MESH so downstream clipping & camera planners see exact geometry!
bpy.context.view_layer.update()
bpy.ops.object.select_all(action="DESELECT")
mb_ob.select_set(True)
bpy.context.view_layer.objects.active = mb_ob
bpy.ops.object.convert(target="MESH")
splash_mesh_ob = bpy.context.active_object
splash_mesh_ob.parent = hero_root
for p in splash_mesh_ob.data.polygons:
    p.use_smooth = True

# 90 Suspended Glistening Liquid-Gold Micro-Droplets
bm_gd = bmesh.new()
for i in range(90):
    t = float(rng.uniform(0.08, 1.08))
    p_base = mouth_pos + neck_axis * (t * 5.4)
    bx = p_base.x + 1.45 * sin(t * pi * 1.8) + 1.8 * (t ** 1.6) + float(rng.uniform(-2.6, 2.4))
    by = p_base.y + float(rng.uniform(-2.0, 2.0))
    bz = p_base.z + 8.4 * (t ** 1.35) + float(rng.uniform(-2.0, 2.2))
    if (bx - 6.2) ** 2 + (bz - 2.0) ** 2 < 14.5:
        bx -= 3.6
    r = float(rng.uniform(0.06, 0.26))
    m_d = Matrix.Translation((bx, by, bz)) @ Matrix.Diagonal((r, r, r * float(rng.uniform(1.0, 1.38)), 1.0))
    bmesh.ops.create_icosphere(bm_gd, subdivisions=2, radius=1.0, matrix=m_d)
finish_mesh("H03b_Liquid_Gold_Droplets", bm_gd, mat_liquid_gold, parent=hero_root)


# ---------------------------------------------------------------------------
# 03 / LIGHTING & HERO COMMERCIAL CAMERA
# ---------------------------------------------------------------------------
group("03_Lighting_and_Camera")
S.world = bpy.data.worlds.new("Obsidian_Black_World")
S.world.node_tree.nodes["Background"].inputs[0].default_value = (0.002, 0.002, 0.002, 1.0)
S.world.node_tree.nodes["Background"].inputs[1].default_value = 0.04


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    return ob


def strip_light(name, pos, target, energy, w, h, color=(1.0, 0.90, 0.68), spread_deg=46, glossy=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = w, h
    ld.energy, ld.color = energy, color
    ld.spread = radians(spread_deg)
    ob = aim(link(name, ld, pos=pos), target)
    if not glossy:
        ob.visible_glossy = False
    return ob


strip_light("L01_Gold_Rim_TopLeft", (-18.0, -5.0, 19.0), (-4.0, 0.0, 0.0), 7600, 3.6, 24.0, (1.0, 0.90, 0.66), 42, glossy=True)
strip_light("L02_Splash_Backlight", (3.5, 16.0, 11.0), (1.5, 0.0, 5.5), 11500, 14.0, 18.0, (1.0, 0.84, 0.46), 54, glossy=True)
strip_light("L03_Cap_Rim_Right", (22.0, -3.0, 9.0), (6.2, 0.0, 2.0), 6200, 3.5, 18.0, (1.0, 0.92, 0.72), 42, glossy=True)
strip_light("L04_Bottle_Bottom_Rim", (-14.0, 10.0, -16.0), (-6.8, 0.0, -2.5), 3400, 14.0, 12.0, (1.0, 0.84, 0.50), 58, glossy=False)
strip_light("L05_Front_Engraving_Kiss", (-9.0, -24.0, 2.0), (-6.2, -1.0, -1.5), 1800, 10.0, 10.0, (1.0, 0.92, 0.74), 60, glossy=False)

cam_data = bpy.data.cameras.new("Hero_Camera")
cam_data.lens = 62.0
cam_data.clip_start = 0.1
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 39.5
cam_data.dof.aperture_fstop = 4.5
cam = link("Hero_Camera", cam_data, pos=(0.4, -39.5, 1.8))
aim(cam, (0.4, 0.0, 1.8))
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
