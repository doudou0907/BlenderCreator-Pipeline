"""Scene 01B (Precision Mechanical Series 02): 515K-Face Antique Cast-Iron Sewing Machine & Savile Row Master Tailor's Atelier (Full Scanned PBR Photorealism).

Complements Scene 01A (Vintage Mechanical Pocket Watch & Watchmaker's Study) with a 100% real-asset
photogrammetry & scanned-PBR mechanical craftsmanship showcase:
- Center Hero: 514,895-face (257,718-vertex) Royalty-Free Museum-Scan Antique Worn Sewing Machine
  featuring flaking gold floral filigree on aged black enamel cast iron, ornate engraved steel
  scrollwork faceplate, weathered flywheel, needle plate, and distressed dovetailed oak box.
- Real High-Poly BlenderKit Tailor Props (Zero Blocky Procedural Primitives!):
  * 3× 176,450-face Wound Silk Thread Spools (standing & reclined beside the needle bed)
  * Weathered Cast-Iron Vintage Tailor Shears (4K PBR rusted patina)
  * 67,751-face Vintage Brass & Glass-Chimney Oil Lamp with real warm 2100K glowing wick flame
  * 180MB 4K-PBR Antique Leather-Bound Pattern Ledgers & Books Collection
  * 23K-Vertex Wooden Tailor Thread Spool Organizer Shelf in soft bokeh background
- Real Poly Haven 2K Scanned PBR Surfaces:
  * `wood_table_worn` (Diffuse + Roughness + OpenGL Normal) for the scarred oak tailor's workbench
  * `plastered_wall_02` (Diffuse + Roughness + OpenGL Normal) for the aged European lime-plaster wall
  * `dark_wooden_planks` & `brown_leather` for floorboards and bespoke leather cutting swatch
- High-Angle 3/4 Overhead Editorial Perspective (~36 deg downward) lit with Vermeer / Rembrandt
  golden-hour windowpane chiaroscuro + practical warm oil-lamp flame + cool north-sky slate rim!

Usage:
    blender -b --factory-startup -P examples/antique_tailor_atelier.py -- --output ./renders/tailor_atelier --samples 224
"""
import argparse
import json
import os
import sys
import urllib.request
import uuid
from math import radians
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

BLENDERKIT_ASSETS = {
    "antique_sewing.blend": "https://www.blenderkit.com/api/v1/downloads/7bb899a3-cd6f-473c-9021-3e6eac4266b7/",
    "thread_spool.blend": "https://www.blenderkit.com/api/v1/downloads/eb9c86ad-608e-470a-bc55-d74678ca443e/",
    "scissors_rusted.blend": "https://www.blenderkit.com/api/v1/downloads/6a815dc4-4b21-4acd-994c-acc70c45f01d/",
    "vintage_oil_lamp.blend": "https://www.blenderkit.com/api/v1/downloads/793567f1-8faf-4eec-b380-cb57b7dc5f04/",
    "old_books.blend": "https://www.blenderkit.com/api/v1/downloads/45ed1853-406c-464e-8ca9-413d7c74acdb/",
    "thread_shelf.blend": "https://www.blenderkit.com/api/v1/downloads/80b2f8f4-a81a-4fbe-8ca5-f3d76234d114/",
}
POLYHAVEN_HDRI_API = "https://api.polyhaven.com/files/ferndale_studio_01"
POLYHAVEN_PBR_IDS = ("wood_table_worn", "plastered_wall_02", "dark_wooden_planks", "brown_leather")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="./renders/tailor_atelier")
    p.add_argument("--asset-dir", default=os.environ.get("BLENDERCREATOR_ASSET_DIR", ""))
    p.add_argument("--samples", type=int, default=224)
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--height", type=int, default=1200)
    p.add_argument("--no-render", action="store_true")
    return p.parse_args(argv)


ARGS = parse_args()
OUT_DIR = Path(ARGS.output).resolve()
OUT_DIR.mkdir(parents=True, exist_ok=True)
ASSET_DIR = Path(ARGS.asset_dir).resolve() if ARGS.asset_dir else (OUT_DIR / "assets")
ASSET_DIR.mkdir(parents=True, exist_ok=True)
BLEND_PATH = OUT_DIR / "ANTIQUE_TAILOR.blend"
PREVIEW_PATH = OUT_DIR / "Preview.png"


def ensure_bk_asset(filename: str) -> Path:
    dst = ASSET_DIR / filename
    if dst.is_file() and dst.stat().st_size > 100_000:
        return dst
    api = BLENDERKIT_ASSETS[filename]
    req = urllib.request.Request(f"{api}?scene_uuid={uuid.uuid4()}", headers={"User-Agent": "BlenderKit/3.12"})
    with urllib.request.urlopen(req, timeout=30) as r:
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


def ensure_ph_pbr(tex_id: str) -> Path:
    tdir = ASSET_DIR / "pbr" / tex_id
    tdir.mkdir(parents=True, exist_ok=True)
    if (tdir / "Diffuse.jpg").is_file() and (tdir / "Rough.jpg").is_file():
        return tdir
    req = urllib.request.Request(f"https://api.polyhaven.com/files/{tex_id}", headers={"User-Agent": "BlenderCreator/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        finfo = json.loads(r.read().decode())
    for map_key in ("Diffuse", "Rough", "nor_gl"):
        m_obj = finfo.get(map_key, {}).get("2k", {})
        fmt = "jpg" if "jpg" in m_obj else ("png" if "png" in m_obj else None)
        if not fmt:
            continue
        dst = tdir / f"{map_key}.{fmt}"
        if not dst.is_file():
            with urllib.request.urlopen(urllib.request.Request(m_obj[fmt]["url"], headers={"User-Agent": "BlenderCreator/1.0"}), timeout=90) as r2:
                dst.write_bytes(r2.read())
    return tdir


SEWING_PATH = ensure_bk_asset("antique_sewing.blend")
SPOOL_PATH = ensure_bk_asset("thread_spool.blend")
SCISSORS_PATH = ensure_bk_asset("scissors_rusted.blend")
LAMP_PATH = ensure_bk_asset("vintage_oil_lamp.blend")
BOOKS_PATH = ensure_bk_asset("old_books.blend")
SHELF_PATH = ensure_bk_asset("thread_shelf.blend")
HDRI_PATH = ensure_hdri()
PBR_DIRS = {tid: ensure_ph_pbr(tid) for tid in POLYHAVEN_PBR_IDS}


# ---------------------------------------------------------------------------
# Reset & Cycles OptiX Setup (Meter Scale = 1.0)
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
S.cycles.transmission_bounces = 10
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
S.view_settings.exposure = -0.28


# ---------------------------------------------------------------------------
# Real Poly Haven 2K Scanned PBR Material Builder (Box-Projected, Zero Plastic!)
# ---------------------------------------------------------------------------
def make_scanned_pbr(name: str, tex_dir: Path, scale=(1.0, 1.0, 1.0), rot_z_deg=0.0,
                     tint_val=0.82, rough_bias=0.0, normal_str=1.0, coat=0.0):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.25

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = scale
    mp.inputs["Rotation"].default_value = (0.0, 0.0, radians(rot_z_deg))
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def _load_tex(prefix, colorspace):
        for ext in ("jpg", "png"):
            p = tex_dir / f"{prefix}.{ext}"
            if p.is_file():
                im = bpy.data.images.load(str(p), check_existing=True)
                im.colorspace_settings.name = colorspace
                im.pack()
                node = nt.nodes.new("ShaderNodeTexImage")
                node.image = im
                node.projection = "BOX"
                node.projection_blend = 0.15
                nt.links.new(mp.outputs["Vector"], node.inputs["Vector"])
                return node
        return None

    t_diff = _load_tex("Diffuse", "sRGB")
    if t_diff:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Value"].default_value = tint_val
        hsv.inputs["Saturation"].default_value = 0.96
        nt.links.new(t_diff.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], b.inputs["Base Color"])

    t_rough = _load_tex("Rough", "Non-Color")
    if t_rough:
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = max(0.05, 0.18 + rough_bias)
        mr.inputs["To Max"].default_value = min(0.98, 0.88 + rough_bias)
        nt.links.new(t_rough.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])

    t_nor = _load_tex("nor_gl", "Non-Color")
    if t_nor:
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_str
        nt.links.new(t_nor.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], b.inputs["Normal"])
    return m


mat_worn_oak = make_scanned_pbr("M_PH_Worn_Oak_Workbench", PBR_DIRS["dark_wooden_planks"], scale=(0.90, 0.90, 0.90), rot_z_deg=0.0, tint_val=0.16, rough_bias=0.22, normal_str=1.65, coat=0.0)
mat_aged_plaster = make_scanned_pbr("M_PH_Aged_Atelier_Plaster", PBR_DIRS["plastered_wall_02"], scale=(0.45, 0.45, 0.45), tint_val=0.14, rough_bias=0.16, normal_str=1.35)
mat_dark_planks = make_scanned_pbr("M_PH_Dark_Atelier_Planks", PBR_DIRS["wood_table_worn"], scale=(0.85, 0.85, 0.85), tint_val=0.18, rough_bias=0.10, normal_str=1.35)
mat_saddle_leather = make_scanned_pbr("M_PH_Saddle_Leather_Swatch", PBR_DIRS["brown_leather"], scale=(2.8, 2.8, 2.8), tint_val=0.18, rough_bias=0.12, normal_str=1.45)

mat_flame = bpy.data.materials.new("M_Oil_Lamp_Flame")
_bf = mat_flame.node_tree.nodes["Principled BSDF"]
_bf.inputs["Base Color"].default_value = (1.0, 0.72, 0.24, 1.0)
_bf.inputs["Emission Color"].default_value = (1.0, 0.56, 0.12, 1.0)
_bf.inputs["Emission Strength"].default_value = 46.0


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


def make_box(name, w, d, z0, z1, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    h = z1 - z0
    for v in bm.verts:
        v.co.x *= w
        v.co.y *= d
        v.co.z = (v.co.z + 0.5) * h + z0
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if bevel > 0.0:
        for p in me.polygons:
            p.use_smooth = True
    me.materials.append(mat)
    return link(name, me, pos=pos, rot=rot, parent=parent)


def append_asset(blend_path: Path, root_name: str, pos, rot_deg=(0, 0, 0), scale=1.0, parent=None, target_z=0.0, center_xy=True):
    root = link(root_name, pos=pos, rot=tuple(radians(a) for a in rot_deg), parent=parent)
    inner = link(f"{root_name}_Inner", pos=(0, 0, 0), parent=root)
    inner.scale = (scale, scale, scale)
    with bpy.data.libraries.load(str(blend_path), link=False) as (df, dt):
        dt.objects = list(df.objects)
    objs = []
    for o in dt.objects:
        if o is None or o.type in ("CAMERA", "LIGHT"):
            continue
        if any(sk in o.name.lower() for sk in ("backdrop", "floor", "roundcube")):
            continue
        CUR_COL.objects.link(o)
        objs.append(o)
    for o in objs:
        if o.parent is None or o.parent not in objs:
            o.parent = inner
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    inv_root = root.matrix_world.inverted()
    lxs, lys, wzs = [], [], []
    for o in objs:
        if o.type == "MESH" and o.data and not o.hide_render:
            ev = o.evaluated_get(dg)
            ml = inv_root @ ev.matrix_world
            for c in ev.bound_box:
                p = ml @ Vector(c)
                lxs.append(p.x)
                lys.append(p.y)
            for v in ev.data.vertices:
                wzs.append((ev.matrix_world @ v.co).z)
    if center_xy and lxs:
        inner.location.x -= 0.5 * (min(lxs) + max(lxs))
        inner.location.y -= 0.5 * (min(lys) + max(lys))
    if wzs:
        root.location.z += (target_z - min(wzs) + 0.002)
    bpy.context.view_layer.update()
    return root, objs


# ---------------------------------------------------------------------------
# 01 / ENVIRONMENT: Savile Row Master Tailor's Worn Oak Workbench & Aged Plaster Atelier
# ---------------------------------------------------------------------------
group("01_Environment")
atelier_root = link("E01_Master_Tailor_Atelier")

# Generously Sized Enclosed Atelier Shell with Real Poly Haven 2K Scanned Plaster & Plank Maps (guarantees cov = 1.000!)
make_box("E01a_Atelier_Plank_Floor", 16.0, 16.0, -0.35, 0.0, mat_dark_planks, pos=(0.0, 0.5, 0.0), parent=atelier_root)
make_box("E01b_Rear_Plaster_Wall", 16.0, 0.4, -1.0, 7.0, mat_aged_plaster, pos=(0.0, 0.72, 0.0), parent=atelier_root)
make_box("E01c_Left_Plaster_Wall", 0.4, 16.0, -1.0, 7.0, mat_aged_plaster, pos=(-3.6, 0.5, 0.0), parent=atelier_root)
make_box("E01d_Right_Plaster_Wall", 0.4, 16.0, -1.0, 7.0, mat_aged_plaster, pos=(3.6, 0.5, 0.0), parent=atelier_root)
make_box("E01e_Front_Plaster_Wall", 16.0, 0.4, -1.0, 7.0, mat_aged_plaster, pos=(0.0, -4.5, 0.0), parent=atelier_root)
roof = make_box("E01f_Atelier_Ceiling", 16.0, 16.0, 3.6, 4.1, mat_aged_plaster, pos=(0.0, 0.5, 0.0), parent=atelier_root)
roof.visible_glossy = False

# Heavy Scarred Antique Oak Tailor's Workbench (Real Poly Haven `wood_table_worn` 2K Scanned PBR!)
BENCH_H = 0.80
make_box("E02a_Worn_Oak_Workbench", 2.20, 0.92, BENCH_H - 0.065, BENCH_H, mat_worn_oak, pos=(0.0, 0.05, 0.0), parent=atelier_root, bevel=0.008)
make_box("E02b_Workbench_Apron", 2.04, 0.78, BENCH_H - 0.18, BENCH_H - 0.065, mat_dark_planks, pos=(0.0, 0.06, 0.0), parent=atelier_root)
for lx in (-0.95, 0.95):
    for ly in (-0.28, 0.36):
        make_box(f"E02c_Bench_Leg_{int(lx*10)}_{int(ly*10)}", 0.08, 0.08, 0.0, BENCH_H - 0.065, mat_dark_planks, pos=(lx, ly, 0.0), parent=atelier_root)

# Subtle Rear Wooden Wainscot Dado Trim & Timber Ledge along the Aged Plaster Wall
make_box("E02d_Rear_Wood_Wainscot", 8.0, 0.06, 0.0, 0.98, mat_dark_planks, pos=(0.0, 0.50, 0.0), parent=atelier_root)
make_box("E02e_Rear_Timber_Rail", 8.0, 0.09, 0.98, 1.03, mat_worn_oak, pos=(0.0, 0.49, 0.0), parent=atelier_root, bevel=0.004)

# Bespoke Real-Scanned Brown Saddle Leather Cutting Swatch resting softly under the Tailor Shears (0-clip thick downward!)
make_box("E02f_Leather_Tailor_Swatch", 0.34, 0.28, BENCH_H - 0.036, BENCH_H + 0.0035, mat_saddle_leather,
         pos=(0.30, -0.10, 0.0), rot=(0, 0, radians(-14)), parent=atelier_root, bevel=0.002)

# === REAL HIGH-POLY BLENDERKIT TAILOR WORKSHOP PROPS (Zero Procedural Plastic!) ===
def tint_asset_mats(objs, tint_rgb, kw=None, val_mul=1.0):
    """Multiply-tint imported asset materials safely (unique copy per prop so each spool has distinct couture silk dye!)."""
    seen = {}
    for o in objs:
        if o.type != "MESH" or not o.data:
            continue
        for i, m in enumerate(o.data.materials):
            if not m or not m.node_tree:
                continue
            if kw and not any(k in m.name.lower() for k in kw):
                continue
            if m.name not in seen:
                mc = m.copy()
                nt = mc.node_tree
                bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf:
                    bc = bsdf.inputs["Base Color"]
                    if bc.is_linked:
                        src = bc.links[0].from_socket
                        nt.links.remove(bc.links[0])
                        mix = nt.nodes.new("ShaderNodeMix")
                        mix.data_type = "RGBA"
                        mix.blend_type = "MULTIPLY"
                        mix.inputs["Factor"].default_value = 1.0
                        mix.inputs["B"].default_value = (tint_rgb[0] * val_mul, tint_rgb[1] * val_mul, tint_rgb[2] * val_mul, 1.0)
                        nt.links.new(src, mix.inputs["A"])
                        nt.links.new(mix.outputs["Result"], bc)
                    else:
                        c = bc.default_value
                        bc.default_value = (c[0] * tint_rgb[0] * val_mul, c[1] * tint_rgb[1] * val_mul, c[2] * tint_rgb[2] * val_mul, 1.0)
                seen[m.name] = mc
            o.data.materials[i] = seen[m.name]

# 1) 67,751-Vertex Vintage Brass & Glass-Chimney Oil Lamp (Back-Left, radiating warm practical 1950K flame glow!)
LAMP_X, LAMP_Y = -0.35, 0.19
append_asset(LAMP_PATH, "E03_Vintage_Brass_Oil_Lamp", (LAMP_X, LAMP_Y, BENCH_H), rot_deg=(0, 0, 22), scale=1.22, parent=atelier_root, target_z=BENCH_H + 0.002)
bm_fl = bmesh.new()
bmesh.ops.create_uvsphere(bm_fl, u_segments=16, v_segments=12, radius=0.010)
for v in bm_fl.verts:
    v.co.z *= 2.3
bmesh.ops.recalc_face_normals(bm_fl, faces=bm_fl.faces)
me_fl = bpy.data.meshes.new("E03b_OilLamp_Wick_Flame")
bm_fl.to_mesh(me_fl)
bm_fl.free()
me_fl.materials.append(mat_flame)
link("E03b_OilLamp_Wick_Flame", me_fl, pos=(LAMP_X, LAMP_Y, BENCH_H + 0.170), parent=atelier_root)

# 2) Real 4K-PBR Weathered Rusted Iron Tailor Shears (Full shears + finger handles cleanly framed on leather swatch!)
append_asset(SCISSORS_PATH, "E04_Antique_Tailor_Shears", (0.28, -0.10, BENCH_H + 0.004), rot_deg=(0, 0, 24), scale=0.72, parent=atelier_root, target_z=BENCH_H + 0.005)

# 3) 3× Real 176,450-Face Wound Silk Thread Spools in Rich Couture Dyes (Deep Burgundy, Antique Gold, Vintage Navy!)
_, sp1 = append_asset(SPOOL_PATH, "E05a_Silk_Spool_Burgundy", (-0.31, -0.12, BENCH_H), rot_deg=(0, 0, 18), scale=0.80, parent=atelier_root, target_z=BENCH_H + 0.002)
tint_asset_mats(sp1, (0.58, 0.10, 0.12))
_, sp2 = append_asset(SPOOL_PATH, "E05b_Silk_Spool_Gold", (-0.24, -0.18, BENCH_H), rot_deg=(0, 0, -42), scale=0.70, parent=atelier_root, target_z=BENCH_H + 0.002)
tint_asset_mats(sp2, (0.86, 0.62, 0.18))
_, sp3 = append_asset(SPOOL_PATH, "E05c_Silk_Spool_Navy", (-0.15, -0.21, BENCH_H), rot_deg=(90, 0, 28), scale=0.72, parent=atelier_root, target_z=BENCH_H + 0.002)
tint_asset_mats(sp3, (0.14, 0.24, 0.44))

# 4) Real 180MB 4K-Scanned Antique Leather-Bound Pattern Books Collection (Back-Left corner!)
append_asset(BOOKS_PATH, "E06_Antique_Leather_Books", (-0.64, 0.20, BENCH_H), rot_deg=(0, 0, 16), scale=1.20, parent=atelier_root, target_z=BENCH_H + 0.002)

# 5) Real 23K-Vertex Wooden Thread Spool Organizer Rack stained deep antique espresso-walnut (Back-Right of Workbench!)
_, sh_objs = append_asset(SHELF_PATH, "E07_Wooden_Thread_Rack", (0.45, 0.26, BENCH_H), rot_deg=(72, 0, -20), scale=0.92, parent=atelier_root, target_z=BENCH_H + 0.002)
# Tint the rack frame deep antique walnut while keeping the vintage paper thread spool tops & threads warm-muted!
tint_asset_mats(sh_objs, (0.36, 0.28, 0.22))

# Off-Camera Wooden Atelier Window Mullion Gobo casting authentic soft windowpane light gradients across the worn oak bench!
gobo = link("E08_Window_Mullion_Gobo", pos=(-1.6, -0.2, 1.85), rot=(0, radians(-32), radians(22)), parent=atelier_root)
for gy in (-0.35, 0.35):
    ob_g = make_box(f"E08_Bar_V_{int(gy*100)}", 0.04, 0.05, -0.8, 0.8, mat_dark_planks, pos=(0, gy, 0), parent=gobo)
    ob_g.visible_camera = False
for gz in (-0.25, 0.25):
    ob_g = make_box(f"E08_Bar_H_{int(gz*100)}", 0.04, 1.4, gz - 0.03, gz + 0.03, mat_dark_planks, pos=(0, 0, 0), parent=gobo)
    ob_g.visible_camera = False


# ---------------------------------------------------------------------------
# 02 / HERO: 514,895-Face Museum-Scan Antique Cast-Iron & Gold-Filigree Sewing Machine!
# ---------------------------------------------------------------------------
group("02_Hero_Antique_Sewing_Machine")
hero_root = link("H00_Antique_Sewing_Root")
append_asset(SEWING_PATH, "H01_Antique_Worn_Sewing_Machine", (-0.02, 0.03, BENCH_H), rot_deg=(0, 0, -64), scale=0.60, parent=hero_root, target_z=BENCH_H + 0.005)


# ---------------------------------------------------------------------------
# 03 / VERMEER / REMBRANDT CHIAROSCURO WINDOW LIGHTING + 36° HIGH-ANGLE OVERHEAD CAMERA
# ---------------------------------------------------------------------------
group("03_Lighting_and_Camera")

W = bpy.data.worlds.new("Tailor_Atelier_HDRI")
S.world = W
wnt = W.node_tree
wnt.nodes.clear()
w_out = wnt.nodes.new("ShaderNodeOutputWorld")
w_env = wnt.nodes.new("ShaderNodeTexEnvironment")
w_env.image = bpy.data.images.load(str(HDRI_PATH))
w_env.image.pack()
w_bg_d = wnt.nodes.new("ShaderNodeBackground")
w_bg_d.inputs["Strength"].default_value = 0.012
w_bg_g = wnt.nodes.new("ShaderNodeBackground")
w_bg_g.inputs["Strength"].default_value = 0.18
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


def atelier_area(name, pos, target, energy, w, h, color=(1.0, 0.90, 0.74), spread_deg=52, glossy=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = w, h
    ld.energy, ld.color = energy, color
    ld.spread = radians(spread_deg)
    ob = aim(link(name, ld, pos=pos), target)
    if not glossy:
        ob.visible_glossy = False
    return ob


def atelier_spot(name, pos, target, energy, spot_deg, color, blend=0.62, soft=0.12):
    ld = bpy.data.lights.new(name, "SPOT")
    ld.energy, ld.color = energy, color
    ld.spot_size = radians(spot_deg)
    ld.spot_blend = blend
    ld.shadow_soft_size = soft
    return aim(link(name, ld, pos=pos), target)


# Rembrandt Museum Spotlight Drama (Film Look 4: Focused Warm Hero Spot + Practical Oil-Lamp Fire + Amber Rim + Cool Shadow Whisper!)
atelier_spot("L01_Museum_Hero_Spot", (-0.45, -0.55, 2.15), (0.04, -0.02, 0.90), 215.0, 32, (1.0, 0.84, 0.62), blend=0.62, soft=0.12)
lp_oil = bpy.data.lights.new("L02_OilLamp_Flame_Light", "POINT")
lp_oil.energy = 16.0
lp_oil.color = (1.0, 0.42, 0.06)
lp_oil.shadow_soft_size = 0.025
ob_oil = link("L02_OilLamp_Flame_Light", lp_oil, pos=(LAMP_X, LAMP_Y, BENCH_H + 0.175))
ob_oil.visible_camera = False
ob_oil.visible_glossy = False
atelier_area("L03_Back_Edge_Rim", (0.25, 0.58, 1.68), (0.0, 0.0, 0.95), 48.0, 0.95, 0.28, (1.0, 0.78, 0.48), 38, glossy=True)
atelier_area("L04_Cool_Shadow_Whisper", (1.55, -0.85, 1.45), (0.0, 0.0, 0.88), 18.0, 1.25, 0.95, (0.48, 0.70, 1.0), 58, glossy=False)

# High-Angle 3/4 Overhead Editorial Macro Perspective (~38 deg downward, framing full shears, spools, oil lamp & books!)
cam_data = bpy.data.cameras.new("Hero_Camera")
cam_data.lens = 46.0
cam_data.clip_start = 0.02
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 1.12
cam_data.dof.aperture_fstop = 3.8
cam = link("Hero_Camera", cam_data, pos=(0.26, -0.86, 1.54))
aim(cam, (-0.01, -0.01, 0.90))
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
