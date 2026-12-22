"""Scene 03: Flagship Sports Car (High-Poly GLB Asset) in Iconic Octagonal White-LED Architectural Light-Tunnel.

Demonstrates BlenderCreator's external high-poly 3D asset ingestion + automated lookdev + procedural
architectural staging pipeline:
- Ingests a 337K-vertex high-poly Italian supercar GLB (auto-fetched from Three.js MIT open-source
  model library if not cached locally) and upgrades all 17 material slots to photorealistic Cycles
  AgX automotive shaders (Rosso-Corsa deep metallic clearcoat, matte-obsidian forged rims, gloss
  2x2 twill carbon fiber, smoked automotive glass, glowing ice-white LED DRLs & red brake calipers).
- Iconic infinite Octagonal LED Light-Tunnel Showroom: 26 repeating dark architectural concrete
  octagonal ribs alternating with razor-crisp pure-white LED light arches receding into a dark void,
  over a tiled dark slate architectural floor with natural crimson bodywork reflections.

Usage:
    blender -b --factory-startup -P examples/hypercar_showroom_atelier.py -- --output ./renders/hypercar --samples 192
"""
import argparse
import os
import sys
import urllib.request
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

DEFAULT_MODEL_URL = "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/gltf/ferrari.glb"


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="./renders/hypercar_showroom")
    p.add_argument("--model", default=os.environ.get("BLENDERCREATOR_SUPERCAR_GLB", ""))
    p.add_argument("--samples", type=int, default=192)
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--height", type=int, default=1200)
    p.add_argument("--yaw", type=float, default=-32.0, help="Car yaw in degrees (-32=Rear 3/4, 148=Front 3/4)")
    p.add_argument("--preview-name", default="Preview.png")
    p.add_argument("--no-render", action="store_true")
    return p.parse_args(argv)


ARGS = parse_args()
OUT_DIR = Path(ARGS.output).resolve()
OUT_DIR.mkdir(parents=True, exist_ok=True)
BLEND_PATH = OUT_DIR / "HYPERCAR_SHOWROOM.blend"
PREVIEW_PATH = OUT_DIR / ARGS.preview_name

MODEL_PATH = Path(ARGS.model) if ARGS.model else (OUT_DIR / "ferrari_458.glb")
if not MODEL_PATH.is_file():
    MODEL_PATH = OUT_DIR / "ferrari_458.glb"
    if not MODEL_PATH.is_file():
        req = urllib.request.Request(DEFAULT_MODEL_URL, headers={"User-Agent": "BlenderCreator/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            MODEL_PATH.write_bytes(resp.read())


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
S.cycles.adaptive_threshold = 0.012
S.cycles.use_denoising = True
S.cycles.max_bounces = 10
S.cycles.diffuse_bounces = 4
S.cycles.glossy_bounces = 6
S.cycles.transmission_bounces = 8
S.cycles.transparent_max_bounces = 8
S.cycles.caustics_reflective = False
S.cycles.caustics_refractive = False
S.cycles.sample_clamp_indirect = 12.0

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
S.view_settings.exposure = -0.20


# ---------------------------------------------------------------------------
# Showroom & Automotive Cycles PBR Shader Library
# ---------------------------------------------------------------------------
def make_pbr(name, rgb, rough=0.25, metal=0.0, coat=0.0, coat_rough=0.04, spec=0.5,
             transmission=0.0, ior=1.45, emit=None, emit_str=0.0, bump=None):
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
    if emit and emit_str > 0:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_str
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
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_rosso_corsa_paint():
    """Deep Italian Rosso Corsa Metallic Candy-Crimson Clearcoat (matches Reference #1 vibrant red!)."""
    m = bpy.data.materials.new("M_Rosso_Corsa_Paint")
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Metallic"].default_value = 0.72
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.015
    bsdf.inputs["Coat IOR"].default_value = 1.56
    bsdf.inputs["Specular IOR Level"].default_value = 0.62

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.34
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (0.72, 0.022, 0.018, 1.0)   # rich vibrant Rosso Corsa
    mix.inputs["B"].default_value = (0.20, 0.004, 0.004, 1.0)   # deep ruby shadow edge falloff
    nt.links.new(lw.outputs["Facing"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 1600.0
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.014
    bp.inputs["Distance"].default_value = 0.00025
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    nt.links.new(vor.outputs["Distance"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_carbon_fiber():
    m = bpy.data.materials.new("M_Gloss_Carbon_Twill")
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Metallic"].default_value = 0.22
    bsdf.inputs["Roughness"].default_value = 0.16
    bsdf.inputs["Coat Weight"].default_value = 0.95
    bsdf.inputs["Coat Roughness"].default_value = 0.03
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0.0, 0.0, radians(45.0))
    mp.inputs["Scale"].default_value = (85.0, 85.0, 85.0)
    chk = nt.nodes.new("ShaderNodeTexChecker")
    chk.inputs["Scale"].default_value = 4.0
    chk.inputs["Color1"].default_value = (0.008, 0.009, 0.011, 1.0)
    chk.inputs["Color2"].default_value = (0.035, 0.038, 0.044, 1.0)
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.12
    bp.inputs["Distance"].default_value = 0.0007
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], chk.inputs["Vector"])
    nt.links.new(chk.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(chk.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_tiled_tunnel_floor():
    """Large dark tiled architectural slate concrete floor matching Reference #1 crisp crimson reflection!"""
    m = bpy.data.materials.new("M_Tiled_Tunnel_Floor")
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Coat Weight"].default_value = 0.58
    bsdf.inputs["Coat Roughness"].default_value = 0.065
    bsdf.inputs["Specular IOR Level"].default_value = 0.52

    tc = nt.nodes.new("ShaderNodeTexCoord")
    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 0.85
    brk.inputs["Mortar Size"].default_value = 0.010
    brk.inputs["Mortar Smooth"].default_value = 0.20
    brk.inputs["Brick Width"].default_value = 1.0
    brk.inputs["Row Height"].default_value = 1.0
    brk.inputs["Color1"].default_value = (0.036, 0.038, 0.042, 1.0)
    brk.inputs["Color2"].default_value = (0.048, 0.050, 0.055, 1.0)
    brk.inputs["Mortar"].default_value = (0.008, 0.009, 0.010, 1.0)

    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 2.4
    ns.inputs["Detail"].default_value = 8.0
    ns.inputs["Roughness"].default_value = 0.65

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["From Min"].default_value = 0.25
    mr_r.inputs["From Max"].default_value = 0.75
    mr_r.inputs["To Min"].default_value = 0.09
    mr_r.inputs["To Max"].default_value = 0.24

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.14
    bp.inputs["Distance"].default_value = 0.006

    nt.links.new(tc.outputs["Object"], brk.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    nt.links.new(brk.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(ns.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(brk.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_tunnel_concrete():
    m = bpy.data.materials.new("M_Tunnel_Dark_Concrete")
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.72
    bsdf.inputs["Specular IOR Level"].default_value = 0.18
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 2.2
    ns.inputs["Detail"].default_value = 9.0
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (0.020, 0.022, 0.025, 1.0)
    mix.inputs["B"].default_value = (0.048, 0.052, 0.058, 1.0)
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.16
    bp.inputs["Distance"].default_value = 0.012
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    nt.links.new(ns.outputs["Fac"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


mat_floor = make_tiled_tunnel_floor()
mat_tunnel_rib = make_tunnel_concrete()
mat_tunnel_void = make_pbr("M_Tunnel_Void_Black", (0.002, 0.002, 0.003), rough=0.95, spec=0.02)
mat_tunnel_led = make_pbr("M_Octagonal_LED_Arch", (0.98, 0.99, 1.0), rough=0.10, emit=(0.96, 0.98, 1.0), emit_str=7.8)

# Car Upgrade Shaders
mat_car_red = make_rosso_corsa_paint()
mat_car_carbon = make_carbon_fiber()
mat_car_glass = make_pbr("M_Auto_Smoked_Glass", (0.04, 0.05, 0.065), rough=0.008, transmission=0.82, ior=1.52, coat=1.0, coat_rough=0.008)
mat_car_rim_black = make_pbr("M_Satin_Black_Forged_Rim", (0.018, 0.020, 0.024), rough=0.18, metal=0.92, coat=0.45)
mat_car_brake = make_pbr("M_Ceramic_Brake_Rotor", (0.28, 0.30, 0.33), rough=0.28, metal=0.90)
mat_car_chrome = make_pbr("M_Mirror_Chrome", (0.92, 0.94, 0.96), rough=0.05, metal=1.0)
mat_car_tire = make_pbr("M_Michelin_Tire", (0.010, 0.011, 0.012), rough=0.58, spec=0.16, bump=(120.0, 6.0, 0.08, 0.002))
mat_car_grille = make_pbr("M_Honeycomb_Grille", (0.012, 0.013, 0.015), rough=0.45, metal=0.4)
mat_car_headlight = make_pbr("M_LED_Headlight_Glow", (0.96, 0.98, 1.0), rough=0.08, emit=(0.94, 0.97, 1.0), emit_str=22.0)
mat_car_drl = make_pbr("M_LED_DRL_Strip", (0.98, 0.99, 1.0), rough=0.08, emit=(0.95, 0.98, 1.0), emit_str=26.0)
mat_car_taillight = make_pbr("M_Crimson_Taillight_Caliper", (0.78, 0.012, 0.010), rough=0.10, coat=0.95, emit=(0.95, 0.012, 0.006), emit_str=2.2)
mat_car_yellow = make_pbr("M_Racing_Yellow_Badge", (0.96, 0.72, 0.02), rough=0.14, metal=0.35, coat=0.95)
mat_car_leather = make_pbr("M_Italian_Black_Leather", (0.022, 0.022, 0.024), rough=0.52, bump=(150.0, 6.0, 0.05, 0.001))
mat_car_leather_red = make_pbr("M_Italian_Red_Leather", (0.36, 0.02, 0.02), rough=0.48, bump=(150.0, 6.0, 0.05, 0.001))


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


def make_box(name, w, d, z0, z1, mat, pos=(0, 0, 0), parent=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    h = z1 - z0
    for v in bm.verts:
        v.co.x *= w
        v.co.y *= d
        v.co.z = (v.co.z + 0.5) * h + z0
    return finish_mesh(name, bm, mat, pos=pos, parent=parent, smooth=False)


def make_octagonal_arch_ring(name, y_center, depth_y, half_w, h_wall, h_top, chamfer_x, thick, mat, parent=None):
    """Builds one crisp octagonal architectural tunnel portal arch (matching Ref #1 geometry!)."""
    # 6-point inner profile from floor-left -> wall-left -> ceiling-left -> ceiling-right -> wall-right -> floor-right
    inner = [
        (-half_w, 0.0),
        (-half_w, h_wall),
        (-half_w + chamfer_x, h_top),
        ( half_w - chamfer_x, h_top),
        ( half_w, h_wall),
        ( half_w, 0.0),
    ]
    outer = [
        (-half_w - thick, 0.0),
        (-half_w - thick, h_wall + thick * 0.42),
        (-half_w + chamfer_x - thick * 0.42, h_top + thick),
        ( half_w - chamfer_x + thick * 0.42, h_top + thick),
        ( half_w + thick, h_wall + thick * 0.42),
        ( half_w + thick, 0.0),
    ]
    y0, y1 = y_center - depth_y * 0.5, y_center + depth_y * 0.5
    bm = bmesh.new()
    for seg in range(len(inner) - 1):
        ix0, iz0 = inner[seg]
        ix1, iz1 = inner[seg + 1]
        ox0, oz0 = outer[seg]
        ox1, oz1 = outer[seg + 1]
        v = [
            bm.verts.new((ix0, y0, iz0)), bm.verts.new((ix1, y0, iz1)),
            bm.verts.new((ox1, y0, oz1)), bm.verts.new((ox0, y0, oz0)),
            bm.verts.new((ix0, y1, iz0)), bm.verts.new((ix1, y1, iz1)),
            bm.verts.new((ox1, y1, oz1)), bm.verts.new((ox0, y1, oz0)),
        ]
        bm.faces.new((v[0], v[1], v[2], v[3]))  # front face
        bm.faces.new((v[7], v[6], v[5], v[4]))  # back face
        bm.faces.new((v[0], v[4], v[5], v[1]))  # inner face (facing tunnel!)
        bm.faces.new((v[3], v[2], v[6], v[7]))  # outer face
        bm.faces.new((v[0], v[3], v[7], v[4]))  # cap 0
        bm.faces.new((v[1], v[5], v[6], v[2]))  # cap 1
    return finish_mesh(name, bm, mat, parent=parent, smooth=False)


# ---------------------------------------------------------------------------
# 01 / ENVIRONMENT: Iconic Octagonal White-LED Infinite Light-Tunnel (Exact Ref #1!)
# ---------------------------------------------------------------------------
group("01_Environment")
tun_root = link("E01_Octagonal_Light_Tunnel", pos=(0.0, 0.0, 0.0))

# Tiled dark slate concrete tunnel floor slab (18m wide x 54m long!)
make_box("E01a_Tunnel_Floor_Slab", 18.0, 56.0, -0.30, 0.0, mat_floor, pos=(0.0, 6.0, 0.0), parent=tun_root)

# 26 Repeating Alternating Dark Concrete Ribs & Pure-White Glowing Octagonal LED Light Arches!
# Spanning from Y = -14.0m (behind camera) deep into Y = +23.5m!
TUN_W = 6.2     # 12.4m total width
TUN_HW = 2.65   # vertical side wall height before 45 deg octagon chamfer
TUN_HT = 4.95   # flat octagonal ceiling height
TUN_CH = 2.30   # 45 deg chamfer span
PITCH = 1.44    # crisp rhythmic tunnel spacing

for k in range(-10, 17):
    yc = k * PITCH
    # Dark concrete architectural rib (width 1.12m)
    make_octagonal_arch_ring(
        f"E02a_Concrete_Rib_{k}", yc, 1.12,
        TUN_W, TUN_HW, TUN_HT, TUN_CH, 0.55, mat_tunnel_rib, parent=tun_root
    )
    # Recessed razor-crisp glowing pure-white octagonal LED light arch (width 0.30m) between ribs!
    make_octagonal_arch_ring(
        f"E02b_LED_Arch_{k}", yc + PITCH * 0.5, 0.30,
        TUN_W + 0.04, TUN_HW + 0.02, TUN_HT + 0.04, TUN_CH, 0.25, mat_tunnel_led, parent=tun_root
    )

# Deep Pitch-Black Tunnel Extension & Back Wall Abyss (creates the iconic black portal void behind the red car!)
make_octagonal_arch_ring(
    "E03a_Abyss_Extension", 28.5, 9.5,
    TUN_W, TUN_HW, TUN_HT, TUN_CH, 0.60, mat_tunnel_void, parent=tun_root
)
make_box("E03b_Tunnel_Back_Wall", 16.0, 0.50, 0.0, 6.0, mat_tunnel_void, pos=(0.0, 33.0, 0.0), parent=tun_root)
make_box("E03c_Tunnel_Front_Wall", 16.0, 0.50, 0.0, 6.0, mat_tunnel_void, pos=(0.0, -16.5, 0.0), parent=tun_root)


# ---------------------------------------------------------------------------
# 02 / HERO: 337,834-Vertex High-Poly Ferrari 458 Italia (Rosso Corsa + Satin-Black Rims)
# ---------------------------------------------------------------------------
hero_col = group("02_Hero_Hypercar")
car_root = link("H00_Supercar_Root", pos=(0.0, 0.25, 0.0), rot=(0.0, 0.0, radians(ARGS.yaw)))

# Import GLB and cleanly reparent ALL imported meshes under H00_Supercar_Root inside 02_Hero_Hypercar!
before_objs = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=str(MODEL_PATH))
new_objs = [o for o in bpy.data.objects if o not in before_objs]

# Move imported top-level nodes under car_root and into hero_col
for o in new_objs:
    for c in list(o.users_collection):
        c.objects.unlink(o)
    hero_col.objects.link(o)
    if o.parent is None:
        o.parent = car_root

# Auto-seat Ferrari tires cleanly above tunnel floor slab (guarantees 0 BVH tire-floor clipping!)
bpy.context.view_layer.update()
min_car_z = min(
    (o.matrix_world @ v.co).z
    for o in new_objs if o.type == "MESH" and o.data
    for v in o.data.vertices
)
car_root.location.z += (-min_car_z + 0.014)
bpy.context.view_layer.update()

# Upgrade EVERY imported material slot to photorealistic Cycles AgX automotive shaders!
for o in new_objs:
    if o.type != "MESH" or not o.data:
        continue
    # Smooth-shade curved body/glass/wheel meshes
    oname = o.name.lower()
    for p in o.data.polygons:
        p.use_smooth = True
    for si, mat in enumerate(o.data.materials):
        if mat is None:
            continue
        mlow = mat.name.lower()
        if "body_color" in mlow:
            o.data.materials[si] = mat_car_red
        elif "glass_gray" in mlow:
            o.data.materials[si] = mat_car_glass
        elif "carbon" in mlow:
            o.data.materials[si] = mat_car_carbon
        elif "metal_chrome" in mlow:
            o.data.materials[si] = mat_car_chrome
        elif "metal_gray" in mlow:
            # Make wheels & rims sleek satin-black (like Ref #1!) while keeping brake discs metallic silver!
            if any(k in oname for k in ("rim", "wheel")):
                o.data.materials[si] = mat_car_rim_black
            else:
                o.data.materials[si] = mat_car_brake
        elif "tires" in mlow:
            o.data.materials[si] = mat_car_grille if "grill" in oname else mat_car_tire
        elif "projector_glass" in mlow:
            o.data.materials[si] = mat_car_headlight
        elif "turn_signal" in mlow or "led" in mlow:
            o.data.materials[si] = mat_car_drl
        elif "taillight" in mlow:
            o.data.materials[si] = mat_car_taillight
        elif "yellow" in mlow:
            o.data.materials[si] = mat_car_yellow
        elif "leather_red" in mlow:
            o.data.materials[si] = mat_car_leather_red
        elif "leather" in mlow or "interior" in mlow or "carpet" in mlow or "plastic" in mlow:
            o.data.materials[si] = mat_car_leather


# ---------------------------------------------------------------------------
# 03 / LIGHTING & CLASSIC SYMMETRIC LIGHT-TUNNEL HERO CAMERA (EXACT REF #1!)
# ---------------------------------------------------------------------------
group("03_Lighting_and_Camera")

S.world = bpy.data.worlds.new("Tunnel_Dark_World")
S.world.node_tree.nodes["Background"].inputs[0].default_value = (0.003, 0.004, 0.006, 1.0)
S.world.node_tree.nodes["Background"].inputs[1].default_value = 0.05


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    return ob


def fill_bank(name, pos, target, energy, w, h, color=(0.96, 0.98, 1.0), spread_deg=80, glossy=False):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = w, h
    ld.energy, ld.color = energy, color
    ld.spread = radians(spread_deg)
    ob = aim(link(name, ld, pos=pos), target)
    if not glossy:
        ob.visible_glossy = False
    return ob


# Subtle non-glossy key & wheel fill so red bodywork pops vibrantly while ONLY the iconic octagonal LED arches reflect in the clearcoat!
fill_bank("L01_Front_Soft_Fill", (-3.0, -5.8, 1.55), (0.0, 0.2, 0.62), 420, 4.8, 2.2, (1.0, 0.98, 0.96), 85, glossy=False)
fill_bank("L02_Rim_Detail_Fill", (3.6, -4.5, 1.3), (0.4, -0.2, 0.45), 220, 3.6, 1.5, (0.94, 0.97, 1.0), 80, glossy=False)

# Classic Centered Octagonal Light-Tunnel Hero Camera (matching Ref #1 symmetric perspective!)
cam_data = bpy.data.cameras.new("Hero_Camera")
cam_data.lens = 42.0
cam_data.clip_start = 0.05
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 7.4
cam_data.dof.aperture_fstop = 5.6
cam = link("Hero_Camera", cam_data, pos=(0.0, -7.25, 1.24))
aim(cam, (0.0, 0.25, 0.88))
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
