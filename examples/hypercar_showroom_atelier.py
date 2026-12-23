"""Scene 03: Film-Grade 2.85M-Vertex Ferrari 296 GTB in Maranello Motorsport & Design Museum Gallery (HDRI + High-Poly Props).

Demonstrates BlenderCreator's film-grade multi-asset assembly, Poly Haven CC0 HDRI + negative-fill
automotive lookdev, exact 4-wheel pitch-leveled grounding (0 clips), and curated exhibition staging:
- Film-Grade Automotive Lookdev on 2.57M-vertex Ferrari 296 GTB:
  * Deep 3-layer Ferrari Rosso Fiorano metallic lacquer (low diffuse blood-ruby core + liquid-cherry
    grazing flop + glass-smooth Coat IOR 1.62) lit by real Poly Haven studio HDRI (`ferndale_studio_01`)
    streaming through an open architectural skylight aperture + black negative-fill flags (zero plastic wash!).
  * Polarized Fresnel automotive windshield & side glass revealing the sculpted tan-leather cabin inside.
  * CNC-machined satin gunmetal-titanium 5-spoke forged rims + Giallo Modena racing-yellow Brembo calipers.
  * Exact 4-tire pitch leveling & flush seating at world_min_z = -0.0010m (0 hover, 0 BVH clipping).
- Rich Multi-Asset High-Poly Motorsport & Design Exhibition (all Royalty-Free BlenderKit .blend assets):
  * 139K-face GT3 Racing Helmet + twin machined gold endurance trophies inside illuminated glass vitrine.
  * 52K-face Motorsport Paddock Wheel & Tire Rack displaying spare racing slicks & forged wheels.
  * Twin 45K-face Cinema Studio Spotlights on tripod stands framing the showcase stage.
  * Twin 72K-face Photorealistic Architectural Fiddle Leaf Fig Trees on ground courtyard & glass mezzanine.
  * Center-back 2K illuminated Pit-Wall CFD & Circuit Telemetry Display + smoked walnut slats + twin
    framed heritage lightboxes + swan-neck carbon GT rear wing + cantilevered 2nd-floor VIP glass mezzanine.

Usage:
    blender -b --factory-startup -P examples/hypercar_showroom_atelier.py -- --output ./renders/hypercar --samples 256
"""
import argparse
import json
import os
import sys
import urllib.request
import uuid
from math import atan2, cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

BLENDERKIT_ASSETS = {
    "ferrari_296_gtb.blend": "https://www.blenderkit.com/api/v1/downloads/24d06365-4b5d-4b17-92d4-f99add4c1cef/",
    "gt3_helmet.blend": "https://www.blenderkit.com/api/v1/downloads/a1cf0b29-4699-4775-80e4-eb2529dedc8e/",
    "studio_spotlight.blend": "https://www.blenderkit.com/api/v1/downloads/56fc1894-9b47-4161-9b31-8bb9e8976c00/",
    "fiddle_fig.blend": "https://www.blenderkit.com/api/v1/downloads/ca674703-354b-41ff-8892-16c48ee73f57/",
    "wheel_rack.blend": "https://www.blenderkit.com/api/v1/downloads/55bbf9dd-51c1-44b3-935b-4db3a0b058a5/",
}
POLYHAVEN_HDRI_API = "https://api.polyhaven.com/files/ferndale_studio_01"


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="./renders/hypercar_showroom")
    p.add_argument("--asset-dir", default=os.environ.get("BLENDERCREATOR_ASSET_DIR", ""))
    p.add_argument("--samples", type=int, default=256)
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--height", type=int, default=1200)
    p.add_argument("--yaw", type=float, default=-33.0, help="Car yaw in degrees (-33=Front 3/4, 147=Rear 3/4)")
    p.add_argument("--preview-name", default="Preview.png")
    p.add_argument("--no-render", action="store_true")
    return p.parse_args(argv)


ARGS = parse_args()
OUT_DIR = Path(ARGS.output).resolve()
OUT_DIR.mkdir(parents=True, exist_ok=True)
ASSET_DIR = Path(ARGS.asset_dir).resolve() if ARGS.asset_dir else (OUT_DIR / "assets")
ASSET_DIR.mkdir(parents=True, exist_ok=True)
BLEND_PATH = OUT_DIR / "HYPERCAR_SHOWROOM.blend"
PREVIEW_PATH = OUT_DIR / ARGS.preview_name


def ensure_bk_asset(filename: str) -> Path:
    dst = ASSET_DIR / filename
    if dst.is_file() and dst.stat().st_size > 100_000:
        return dst
    api = BLENDERKIT_ASSETS[filename]
    req = urllib.request.Request(f"{api}?scene_uuid={uuid.uuid4()}", headers={"User-Agent": "BlenderKit/3.12"})
    with urllib.request.urlopen(req, timeout=25) as r:
        info = json.loads(r.read().decode())
    with urllib.request.urlopen(urllib.request.Request(info["filePath"], headers={"User-Agent": "BlenderKit/3.12"}), timeout=180) as r2:
        dst.write_bytes(r2.read())
    return dst


def ensure_hdri() -> Path:
    dst = ASSET_DIR / "ferndale_studio_01_2k.hdr"
    if dst.is_file() and dst.stat().st_size > 100_000:
        return dst
    req = urllib.request.Request(POLYHAVEN_HDRI_API, headers={"User-Agent": "BlenderCreator/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        info = json.loads(r.read().decode())
    hurl = info["hdri"]["2k"]["hdr"]["url"]
    with urllib.request.urlopen(urllib.request.Request(hurl, headers={"User-Agent": "BlenderCreator/1.0"}), timeout=90) as r2:
        dst.write_bytes(r2.read())
    return dst


FERRARI_PATH = ensure_bk_asset("ferrari_296_gtb.blend")
HELMET_PATH = ensure_bk_asset("gt3_helmet.blend")
SPOTLIGHT_PATH = ensure_bk_asset("studio_spotlight.blend")
FIG_PATH = ensure_bk_asset("fiddle_fig.blend")
WHEELRACK_PATH = ensure_bk_asset("wheel_rack.blend")
HDRI_PATH = ensure_hdri()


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
S.cycles.adaptive_threshold = 0.008
S.cycles.use_denoising = True
S.cycles.max_bounces = 12
S.cycles.diffuse_bounces = 4
S.cycles.glossy_bounces = 8
S.cycles.transmission_bounces = 10
S.cycles.transparent_max_bounces = 12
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
    S.view_settings.look = "AgX - High Contrast"
except Exception:
    S.view_settings.look = "AgX - Punchy"
S.view_settings.exposure = -0.05


# ---------------------------------------------------------------------------
# Procedural 2K Motorsport Telemetry Wall & Heritage Art Generators
# ---------------------------------------------------------------------------
def _seg(mask, x0, y0, x1, y1, r, xx, yy):
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy + 1e-8
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / l2, 0.0, 1.0)
    px, py = x0 + t * dx, y0 + t * dy
    mask |= ((xx - px) ** 2 + (yy - py) ** 2) <= (r * r)


MINI_FONT = {
    "0": [((-0.3, 0.4), (0.3, 0.4)), ((0.3, 0.4), (0.3, -0.4)), ((0.3, -0.4), (-0.3, -0.4)), ((-0.3, -0.4), (-0.3, 0.4))],
    "1": [((0.0, 0.4), (0.0, -0.4))],
    "2": [((-0.3, 0.4), (0.3, 0.4)), ((0.3, 0.4), (0.3, 0.0)), ((0.3, 0.0), (-0.3, 0.0)), ((-0.3, 0.0), (-0.3, -0.4)), ((-0.3, -0.4), (0.3, -0.4))],
    "3": [((-0.3, 0.4), (0.3, 0.4)), ((0.3, 0.4), (0.3, -0.4)), ((-0.3, 0.0), (0.3, 0.0)), ((-0.3, -0.4), (0.3, -0.4))],
    "6": [((0.3, 0.4), (-0.3, 0.4)), ((-0.3, 0.4), (-0.3, -0.4)), ((-0.3, -0.4), (0.3, -0.4)), ((0.3, -0.4), (0.3, 0.0)), ((0.3, 0.0), (-0.3, 0.0))],
    "8": [((-0.3, 0.4), (0.3, 0.4)), ((0.3, 0.4), (0.3, -0.4)), ((0.3, -0.4), (-0.3, -0.4)), ((-0.3, -0.4), (-0.3, 0.4)), ((-0.3, 0.0), (0.3, 0.0))],
    "9": [((-0.3, -0.4), (0.3, -0.4)), ((0.3, -0.4), (0.3, 0.4)), ((0.3, 0.4), (-0.3, 0.4)), ((-0.3, 0.4), (-0.3, 0.0)), ((-0.3, 0.0), (0.3, 0.0))],
    "B": [((-0.3, -0.4), (-0.3, 0.4)), ((-0.3, 0.4), (0.2, 0.4)), ((0.2, 0.4), (0.3, 0.2)), ((0.3, 0.2), (0.2, 0.0)), ((-0.3, 0.0), (0.2, 0.0)), ((0.2, 0.0), (0.3, -0.2)), ((0.3, -0.2), (0.2, -0.4)), ((-0.3, -0.4), (0.2, -0.4))],
    "C": [((0.3, 0.4), (-0.3, 0.4)), ((-0.3, 0.4), (-0.3, -0.4)), ((-0.3, -0.4), (0.3, -0.4))],
    "G": [((0.3, 0.4), (-0.3, 0.4)), ((-0.3, 0.4), (-0.3, -0.4)), ((-0.3, -0.4), (0.3, -0.4)), ((0.3, -0.4), (0.3, 0.0)), ((0.0, 0.0), (0.3, 0.0))],
    "H": [((-0.3, -0.4), (-0.3, 0.4)), ((0.3, -0.4), (0.3, 0.4)), ((-0.3, 0.0), (0.3, 0.0))],
    "K": [((-0.3, -0.4), (-0.3, 0.4)), ((-0.3, 0.0), (0.3, 0.4)), ((-0.3, 0.0), (0.3, -0.4))],
    "M": [((-0.35, -0.4), (-0.35, 0.4)), ((-0.35, 0.4), (0.0, -0.05)), ((0.0, -0.05), (0.35, 0.4)), ((0.35, 0.4), (0.35, -0.4))],
    "T": [((-0.35, 0.4), (0.35, 0.4)), ((0.0, 0.4), (0.0, -0.4))],
    "V": [((-0.3, 0.4), (0.0, -0.4)), ((0.3, 0.4), (0.0, -0.4))],
    " ": [],
}


def draw_txt(mask, text, cx, cy, cw, ch, tr, sr, xx, yy):
    step = cw * tr
    sx = cx - (len(text) - 1) * step * 0.5
    for i, c in enumerate(text):
        ox = sx + i * step
        for (u0, v0), (u1, v1) in MINI_FONT.get(c, []):
            _seg(mask, ox + u0 * cw, cy + v0 * ch, ox + u1 * cw, cy + v1 * ch, sr, xx, yy)


def build_motorsport_telemetry_wall(w=1800, h=960):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[..., :3] = (0.012, 0.015, 0.020)
    img[..., 3] = 1.0

    grid = (np.abs((u * 30.0) % 1.0 - 0.5) < 0.014) | (np.abs((v * 16.0) % 1.0 - 0.5) < 0.014)
    img[grid, :3] = (0.030, 0.038, 0.052)
    div = (np.abs(u - 0.30) < 0.002) | (np.abs(v - 0.18) < 0.003) | (np.abs(v - 0.86) < 0.003)
    img[div, :3] = (0.20, 0.24, 0.30)

    in_cfd = (u > 0.32) & (u < 0.96) & (v > 0.20) & (v < 0.84)
    for k in range(11):
        base_v = 0.26 + k * 0.048
        bump = (0.17 * np.exp(-((u - 0.65) / 0.14) ** 2) + 0.06 * np.exp(-((u - 0.50) / 0.09) ** 2)) * (1.15 - k * 0.08)
        dist = np.abs(v - (base_v + bump))
        line = in_cfd & (dist < (0.0030 if k in (1, 4, 8) else 0.0016))
        glow = np.where(in_cfd, np.exp(-dist * 155.0) * 0.22, 0.0)
        if k in (0, 1, 2):
            img[line, :3] = (0.98, 0.24, 0.10)
            img[..., 0] = np.clip(img[..., 0] + glow * 0.78, 0, 1)
            img[..., 1] = np.clip(img[..., 1] + glow * 0.18, 0, 1)
        else:
            img[line, :3] = (0.64, 0.78, 0.94)
            img[..., 0] = np.clip(img[..., 0] + glow * 0.28, 0, 1)
            img[..., 1] = np.clip(img[..., 1] + glow * 0.40, 0, 1)
            img[..., 2] = np.clip(img[..., 2] + glow * 0.54, 0, 1)

    trk_mask = np.zeros((h, w), dtype=bool)
    trk_pts = [
        (0.08, 0.50), (0.24, 0.50), (0.26, 0.54), (0.25, 0.66), (0.21, 0.75),
        (0.16, 0.77), (0.12, 0.72), (0.15, 0.65), (0.10, 0.62), (0.07, 0.56), (0.08, 0.50)
    ]
    for i in range(len(trk_pts) - 1):
        p0, p1 = trk_pts[i], trk_pts[i + 1]
        _seg(trk_mask, p0[0] * w, p0[1] * h, p1[0] * w, p1[1] * h, 5.2, xx, yy)
    img[trk_mask, :3] = (0.98, 0.20, 0.10)

    for bi, bh in enumerate([0.78, 0.92, 0.64, 0.96, 0.85, 0.72, 0.88, 0.94]):
        bx0 = 0.055 + bi * 0.027
        bar = (u > bx0) & (u < bx0 + 0.017) & (v > 0.22) & (v < 0.22 + bh * 0.14)
        img[bar, :3] = (0.94, 0.66, 0.22) if bi in (3, 7) else (0.34, 0.60, 0.86)

    txt_mask = np.zeros((h, w), dtype=bool)
    draw_txt(txt_mask, "296 GTB", w * 0.16, h * 0.92, w * 0.021, h * 0.052, 1.45, 4.0, xx, yy)
    draw_txt(txt_mask, "830 CV", w * 0.48, h * 0.92, w * 0.019, h * 0.048, 1.45, 3.6, xx, yy)
    draw_txt(txt_mask, "330 KMH", w * 0.82, h * 0.92, w * 0.019, h * 0.048, 1.45, 3.6, xx, yy)
    img[txt_mask, :3] = (0.94, 0.90, 0.80)

    border = (np.abs(u - 0.015) < 0.002) | (np.abs(u - 0.985) < 0.002) | (np.abs(v - 0.025) < 0.003) | (np.abs(v - 0.975) < 0.003)
    img[border, :3] = (0.80, 0.62, 0.32)

    bl_img = bpy.data.images.new("MotorsportTelemetryWall", width=w, height=h, alpha=True)
    bl_img.pixels.foreach_set(img.ravel())
    bl_img.pack()
    return bl_img


def build_heritage_poster(name, variant=0, w=800, h=1100):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[..., :3] = (0.020, 0.022, 0.028)
    img[..., 3] = 1.0
    if variant == 0:
        img[(u > 0.18) & (u < 0.82) & (v > 0.44) & (v < 0.62), :3] = (0.62, 0.025, 0.02)
        img[np.abs(np.hypot((u - 0.5) * 1.1, (v - 0.53) * 1.5) - 0.36) < 0.012, :3] = (0.86, 0.68, 0.32)
        tm = np.zeros((h, w), dtype=bool)
        draw_txt(tm, "296", w * 0.5, h * 0.25, w * 0.09, h * 0.08, 1.45, 6.5, xx, yy)
        img[tm, :3] = (0.94, 0.92, 0.88)
    elif variant == 1:
        img[(u > 0.20) & (u < 0.36) & (v > 0.25) & (v < 0.82), :3] = (0.03, 0.32, 0.14)
        img[(u > 0.36) & (u < 0.64) & (v > 0.25) & (v < 0.82), :3] = (0.86, 0.86, 0.84)
        img[(u > 0.64) & (u < 0.80) & (v > 0.25) & (v < 0.82), :3] = (0.68, 0.03, 0.02)
        img[(v > 0.45) & (v < 0.60) & (u > 0.14) & (u < 0.86), :3] = (0.018, 0.018, 0.022)
        tm = np.zeros((h, w), dtype=bool)
        draw_txt(tm, "GTB", w * 0.5, h * 0.525, w * 0.09, h * 0.075, 1.45, 6.0, xx, yy)
        img[tm, :3] = (0.90, 0.72, 0.36)
    else:
        for k in range(5):
            cv = 0.38 + k * 0.045 + 0.18 * np.exp(-((u - 0.52) / 0.24) ** 2)
            ln = (u > 0.10) & (u < 0.90) & (np.abs(v - cv) < 0.008)
            img[ln, :3] = (0.90, 0.22, 0.10) if k == 0 else (0.84, 0.70, 0.44)
    border = (np.abs(u - 0.05) < 0.006) | (np.abs(u - 0.95) < 0.006) | (np.abs(v - 0.04) < 0.005) | (np.abs(v - 0.96) < 0.005)
    img[border, :3] = (0.76, 0.60, 0.32)
    bl_img = bpy.data.images.new(name, width=w, height=h, alpha=True)
    bl_img.pixels.foreach_set(img.ravel())
    bl_img.pack()
    return bl_img


# ---------------------------------------------------------------------------
# FILM-GRADE AUTOMOTIVE & ARCHITECTURAL SHADERS (Zero Plastic Look!)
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


def make_emissive_img_mat(name, bl_img, emit_str=1.8):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.08
    b.inputs["Coat Weight"].default_value = 0.85
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image = bl_img
    nt.links.new(tx.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tx.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = emit_str
    return m


def make_film_rosso_fiorano_paint():
    """TRUE Film-Grade 3-Layer Ferrari Rosso Fiorano Metallic Lacquer:
    - Deep blood-ruby metallic base (NOT washed-out bright orange!)
    - Dramatic near-black liquid-cherry angle flop (`LayerWeight Facing`)
    - Ultra-sharp glass-mirror optical Clearcoat (`Coat IOR = 1.62`, `Coat Roughness = 0.004`)
    """
    m = bpy.data.materials.new("M_Ferrari_Rosso_Fiorano_Film")
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Metallic"].default_value = 0.92
    bsdf.inputs["Roughness"].default_value = 0.21
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.004
    bsdf.inputs["Coat IOR"].default_value = 1.62
    bsdf.inputs["Specular IOR Level"].default_value = 0.65

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.48
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (0.44, 0.005, 0.005, 1.0)    # deep saturated Italian ruby-crimson metallic
    mix.inputs["B"].default_value = (0.040, 0.0006, 0.0006, 1.0) # liquid-black cherry shadow edge flop!
    nt.links.new(lw.outputs["Facing"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    return m


def make_polarized_auto_glass():
    """Crisp Architectural Polarized Smoked Automotive Glass:
    Zero milky grey wash! Transparent at direct angles (shows tan leather Ferrari interior!)
    and razor-sharp obsidian mirror reflections at grazing angles!
    """
    m = bpy.data.materials.new("M_Polarized_Ferrari_Glass")
    nt = m.node_tree
    out = nt.nodes["Material Output"]
    nt.nodes.remove(nt.nodes["Principled BSDF"])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.inputs["Color"].default_value = (0.28, 0.31, 0.35, 1.0)
    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (0.94, 0.97, 1.0, 1.0)
    glossy.inputs["Roughness"].default_value = 0.003

    fr = nt.nodes.new("ShaderNodeFresnel")
    fr.inputs["IOR"].default_value = 1.48

    mix_fg = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fr.outputs["Fac"], mix_fg.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_fg.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix_fg.inputs[2])

    # Let interior cockpit lights pass cleanly through the windshield shadow rays!
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_sh.inputs["Fac"])
    nt.links.new(mix_fg.outputs["Shader"], mix_sh.inputs[1])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return m


def make_honed_basalt_gallery_floor():
    """Wet-Honed Architectural Dark Basalt Stone Slabs:
    Crisp movie-grade reflections of the deep ruby car & gallery lighting + pitch-black tire grounding!
    """
    m = bpy.data.materials.new("M_Honed_Basalt_Gallery_Floor")
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Coat Weight"].default_value = 0.42
    bsdf.inputs["Coat Roughness"].default_value = 0.085
    bsdf.inputs["Specular IOR Level"].default_value = 0.48

    tc = nt.nodes.new("ShaderNodeTexCoord")
    ns_m = nt.nodes.new("ShaderNodeTexNoise")
    ns_m.inputs["Scale"].default_value = 0.72
    ns_m.inputs["Detail"].default_value = 10.0
    ns_m.inputs["Roughness"].default_value = 0.65
    ns_g = nt.nodes.new("ShaderNodeTexNoise")
    ns_g.inputs["Scale"].default_value = 36.0
    ns_g.inputs["Detail"].default_value = 8.0

    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.offset = 0.5
    brk.inputs["Scale"].default_value = 0.55
    brk.inputs["Mortar Size"].default_value = 0.0045
    brk.inputs["Mortar Smooth"].default_value = 0.25
    brk.inputs["Brick Width"].default_value = 1.2
    brk.inputs["Row Height"].default_value = 0.8
    brk.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brk.inputs["Color2"].default_value = (0.88, 0.88, 0.90, 1.0)
    brk.inputs["Mortar"].default_value = (0.20, 0.22, 0.24, 1.0)

    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.inputs["A"].default_value = (0.018, 0.020, 0.024, 1.0)
    mix_c.inputs["B"].default_value = (0.040, 0.044, 0.050, 1.0)
    mult = nt.nodes.new("ShaderNodeMix")
    mult.data_type = "RGBA"
    mult.blend_type = "MULTIPLY"
    mult.inputs["Factor"].default_value = 0.82

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.24
    mr.inputs["From Max"].default_value = 0.76
    mr.inputs["To Min"].default_value = 0.14
    mr.inputs["To Max"].default_value = 0.30
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.07
    bp.inputs["Distance"].default_value = 0.0025

    nt.links.new(tc.outputs["Object"], ns_m.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], ns_g.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], brk.inputs["Vector"])
    nt.links.new(ns_m.outputs["Fac"], mix_c.inputs["Factor"])
    nt.links.new(mix_c.outputs["Result"], mult.inputs["A"])
    nt.links.new(brk.outputs["Color"], mult.inputs["B"])
    nt.links.new(mult.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(ns_m.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(ns_g.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_board_concrete(name="M_Brutalist_Concrete", col_a=(0.072, 0.075, 0.080), col_b=(0.130, 0.134, 0.142)):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.76
    bsdf.inputs["Specular IOR Level"].default_value = 0.20
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 1.4
    ns.inputs["Detail"].default_value = 10.0
    ns.inputs["Roughness"].default_value = 0.70
    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 0.55
    brk.inputs["Mortar Size"].default_value = 0.005
    brk.inputs["Mortar Smooth"].default_value = 0.20
    brk.inputs["Brick Width"].default_value = 1.4
    brk.inputs["Row Height"].default_value = 0.75
    brk.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brk.inputs["Color2"].default_value = (0.93, 0.93, 0.94, 1.0)
    brk.inputs["Mortar"].default_value = (0.45, 0.45, 0.46, 1.0)
    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.inputs["A"].default_value = (*col_a, 1.0)
    mix_c.inputs["B"].default_value = (*col_b, 1.0)
    mult = nt.nodes.new("ShaderNodeMix")
    mult.data_type = "RGBA"
    mult.blend_type = "MULTIPLY"
    mult.inputs["Factor"].default_value = 0.65
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.18
    bp.inputs["Distance"].default_value = 0.008
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], brk.inputs["Vector"])
    nt.links.new(ns.outputs["Fac"], mix_c.inputs["Factor"])
    nt.links.new(mix_c.outputs["Result"], mult.inputs["A"])
    nt.links.new(brk.outputs["Color"], mult.inputs["B"])
    nt.links.new(mult.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_smoked_walnut():
    m = bpy.data.materials.new("M_Architectural_Smoked_Walnut")
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.42
    bsdf.inputs["Coat Weight"].default_value = 0.22
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 0.18)
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.inputs["Scale"].default_value = 4.5
    wv.inputs["Distortion"].default_value = 6.0
    wv.inputs["Detail"].default_value = 8.0
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (0.040, 0.018, 0.009, 1.0)
    mix.inputs["B"].default_value = (0.13, 0.065, 0.032, 1.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], wv.inputs["Vector"])
    nt.links.new(wv.outputs["Fac"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    return m


def make_gradient_softbox_mat(name, strength=12.0, col_hi=(1.0, 0.98, 0.95), col_lo=(0.02, 0.025, 0.035), axis="Y", flip=False):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    out = nt.nodes["Material Output"]
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.interpolation = "B_SPLINE"
    if not flip:
        cr.color_ramp.elements[0].position = 0.04
        cr.color_ramp.elements[0].color = (*col_hi, 1.0)
        e_mid = cr.color_ramp.elements.new(0.42)
        e_mid.color = (col_hi[0] * 0.30, col_hi[1] * 0.31, col_hi[2] * 0.34, 1.0)
        cr.color_ramp.elements[2].position = 0.94
        cr.color_ramp.elements[2].color = (*col_lo, 1.0)
    else:
        cr.color_ramp.elements[0].position = 0.04
        cr.color_ramp.elements[0].color = (*col_lo, 1.0)
        e_mid = cr.color_ramp.elements.new(0.58)
        e_mid.color = (col_hi[0] * 0.30, col_hi[1] * 0.31, col_hi[2] * 0.34, 1.0)
        cr.color_ramp.elements[2].position = 0.94
        cr.color_ramp.elements[2].color = (*col_hi, 1.0)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs[axis], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


mat_floor = make_honed_basalt_gallery_floor()
mat_concrete_main = make_board_concrete("M_Concrete_Architectural", (0.072, 0.075, 0.080), (0.128, 0.132, 0.140))
mat_concrete_dark = make_board_concrete("M_Concrete_Dark_Feature", (0.026, 0.028, 0.032), (0.054, 0.058, 0.064))
mat_walnut = make_smoked_walnut()
mat_black_steel = make_pbr("M_Matte_Black_Steel", (0.014, 0.016, 0.020), rough=0.34, metal=0.90)
mat_brushed_bronze = make_pbr("M_Brushed_Arch_Bronze", (0.48, 0.36, 0.22), rough=0.22, metal=0.96)
mat_trophy_gold = make_pbr("M_Championship_Trophy_Gold", (0.95, 0.77, 0.34), rough=0.10, metal=1.0, coat=0.35)
mat_carbon_prop = make_pbr("M_Display_Gloss_Carbon", (0.016, 0.018, 0.022), rough=0.15, metal=0.25, coat=1.0, coat_rough=0.02, bump=(120.0, 4.0, 0.08, 0.001))
mat_cognac_leather = make_pbr("M_Italian_Cognac_Leather", (0.28, 0.11, 0.045), rough=0.46, coat=0.12, bump=(90.0, 6.0, 0.05, 0.002))
mat_balustrade_glass = make_pbr("M_Smoked_Gallery_Glass", (0.76, 0.82, 0.88), rough=0.02, transmission=0.90, ior=1.52, coat=0.6)
mat_vitrine_glass = make_pbr("M_Museum_Vitrine_Glass", (0.94, 0.97, 0.99), rough=0.01, transmission=0.96, ior=1.50)
mat_planter_stone = make_pbr("M_Dark_Pedestal_Basalt", (0.030, 0.032, 0.036), rough=0.64)
mat_neg_velvet = make_pbr("M_Black_Negative_Flag", (0.001, 0.001, 0.001), rough=0.98, spec=0.0)

mat_warm_cove = make_pbr("M_Warm_Arch_Cove_LED", (1.0, 0.78, 0.48), rough=0.2, emit=(1.0, 0.74, 0.42), emit_str=11.0)
mat_floor_halo = make_pbr("M_Floor_Podium_Warm_Ring", (1.0, 0.76, 0.42), rough=0.2, emit=(1.0, 0.72, 0.36), emit_str=2.0)
mat_downlight = make_pbr("M_Museum_Downlight_LED", (1.0, 0.88, 0.72), rough=0.1, emit=(1.0, 0.86, 0.68), emit_str=18.0)
mat_twilight_sky = make_gradient_softbox_mat("M_Twilight_Courtyard_Sky", strength=5.5, col_hi=(0.30, 0.54, 0.92), col_lo=(0.03, 0.06, 0.14), axis="Z", flip=True)

mat_aero_screen = make_emissive_img_mat("M_Aero_Telemetry_Display", build_motorsport_telemetry_wall(), emit_str=1.9)
mat_poster_1 = make_emissive_img_mat("M_Heritage_Poster_1", build_heritage_poster("Poster_296", 0), emit_str=1.35)
mat_poster_2 = make_emissive_img_mat("M_Heritage_Poster_2", build_heritage_poster("Poster_GTB", 1), emit_str=1.35)
mat_mezz_art = make_emissive_img_mat("M_Mezzanine_Sketch_Art", build_heritage_poster("Mezz_Sketch", 2, 1200, 650), emit_str=1.65)

# FILM-GRADE CAR SHADERS (Deep Rosso Fiorano + Polarized Glass + Machined Gunmetal Rims + Giallo Calipers!)
mat_rosso_film = make_film_rosso_fiorano_paint()
mat_glass_polarized = make_polarized_auto_glass()
mat_glass_headlight_clear = make_pbr("M_Crystal_Headlight_Cover", (0.98, 0.99, 1.0), rough=0.004, transmission=0.98, ior=1.52, coat=1.0, coat_rough=0.004)
mat_rim_gunmetal = make_pbr("M_Machined_Gunmetal_Rim", (0.24, 0.26, 0.30), rough=0.14, metal=0.96, coat=0.65, coat_rough=0.04)
mat_caliper_giallo = make_pbr("M_Giallo_Modena_Caliper", (0.96, 0.68, 0.015), rough=0.14, metal=0.35, coat=1.0, coat_rough=0.02)
mat_headlight_led = make_pbr("M_Ferrari_DRL_Crisp", (0.98, 0.99, 1.0), rough=0.06, emit=(0.96, 0.98, 1.0), emit_str=28.0)

# Cinema Look 1 (Teal & Amber): Crisp overhead cool-white cinema blade + dramatic ice-teal right rim!
mat_softbox_overhead = make_gradient_softbox_mat("M_Skylight_Gradient_Canopy", strength=11.5, col_hi=(0.94, 0.98, 1.0), col_lo=(0.01, 0.015, 0.025), axis="Y", flip=False)
mat_softbox_rim_r = make_gradient_softbox_mat("M_Twilight_Rim_Strip_R", strength=9.5, col_hi=(0.36, 0.72, 1.0), col_lo=(0.01, 0.015, 0.025), axis="Z", flip=True)


# ---------------------------------------------------------------------------
# Geometry & High-Poly External Asset Append Helpers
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
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=(bevel > 0.0))


def make_lathe(name, prof, segs, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None, smooth=True):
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
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=smooth)


def make_uv_quad_wall(name, w, h, mat, pos=(0, 0, 0), rot=(0, 0, 0), parent=None):
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    vs = [
        bm.verts.new((-w * 0.5, 0.0, -h * 0.5)),
        bm.verts.new(( w * 0.5, 0.0, -h * 0.5)),
        bm.verts.new(( w * 0.5, 0.0,  h * 0.5)),
        bm.verts.new((-w * 0.5, 0.0,  h * 0.5)),
    ]
    f = bm.faces.new(vs)
    for lp, uv in zip(f.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        lp[uv_l].uv = uv
    return finish_mesh(name, bm, mat, pos=pos, rot=rot, parent=parent, smooth=False)


def make_studio_panel(name, w, h, mat, pos=(0, 0, 0), target=(0, 0, 0), parent=None, cam_vis=False):
    bm = bmesh.new()
    v = [
        bm.verts.new((-w * 0.5, -h * 0.5, 0.0)),
        bm.verts.new(( w * 0.5, -h * 0.5, 0.0)),
        bm.verts.new(( w * 0.5,  h * 0.5, 0.0)),
        bm.verts.new((-w * 0.5,  h * 0.5, 0.0)),
    ]
    bm.faces.new(v)
    ob = finish_mesh(name, bm, mat, pos=pos, parent=parent, smooth=False)
    ob.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    ob.visible_camera = cam_vis
    return ob


def append_highpoly_prop(blend_path: Path, root_name: str, target_pos, rot_deg=(0, 0, 0), scale=1.0, parent=None, target_z=0.0):
    """Appends a high-poly BlenderKit .blend prop cleanly under a single parent empty, seated cleanly at target_z!"""
    root = link(root_name, pos=target_pos, rot=tuple(radians(a) for a in rot_deg), parent=parent)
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
            for c in ev.bound_box:
                zs.append((ev.matrix_world @ Vector(c)).z)
    if zs:
        root.location.z += (target_z - min(zs) + 0.002)
        bpy.context.view_layer.update()
    return root, objs


# ---------------------------------------------------------------------------
# 01 / ENVIRONMENT: Enriched Maranello Motorsport & Design Museum Gallery
# ---------------------------------------------------------------------------
group("01_Environment")
gal_root = link("E01_Brutalist_Design_Gallery", pos=(0.0, 0.0, 0.0))

# 1) Thick 40cm Wet-Honed Basalt Gallery Floor + Flush Bronze & Warm Halo Turntable Ring
make_box("E01a_Basalt_Gallery_Floor", 28.0, 34.0, -0.40, 0.0, mat_floor, pos=(0.0, 3.0, 0.0), parent=gal_root)

bm_ring, bm_halo = bmesh.new(), bmesh.new()
for i in range(128):
    a0, a1 = tau * i / 128, tau * (i + 1) / 128
    bm_ring.faces.new((
        bm_ring.verts.new((3.10 * cos(a0), 0.25 + 3.10 * sin(a0), 0.0012)),
        bm_ring.verts.new((3.22 * cos(a0), 0.25 + 3.22 * sin(a0), 0.0012)),
        bm_ring.verts.new((3.22 * cos(a1), 0.25 + 3.22 * sin(a1), 0.0012)),
        bm_ring.verts.new((3.10 * cos(a1), 0.25 + 3.10 * sin(a1), 0.0012)),
    ))
    bm_halo.faces.new((
        bm_halo.verts.new((3.04 * cos(a0), 0.25 + 3.04 * sin(a0), 0.0014)),
        bm_halo.verts.new((3.08 * cos(a0), 0.25 + 3.08 * sin(a0), 0.0014)),
        bm_halo.verts.new((3.08 * cos(a1), 0.25 + 3.08 * sin(a1), 0.0014)),
        bm_halo.verts.new((3.04 * cos(a1), 0.25 + 3.04 * sin(a1), 0.0014)),
    ))
finish_mesh("E01b_Bronze_Turntable_Ring", bm_ring, mat_brushed_bronze, parent=gal_root)
finish_mesh("E01c_Warm_Podium_Light_Thread", bm_halo, mat_floor_halo, parent=gal_root)

# 2) Outer Concrete Envelope (generous width/height guarantees 100% set_coverage margin across all Cam01..Cam04!)
make_box("E02a_Back_Concrete_Gallery_Wall", 42.0, 0.8, -2.0, 14.0, mat_concrete_dark, pos=(0.0, 14.8, 0.0), parent=gal_root)
make_box("E02b_Left_Concrete_Gallery_Wall", 0.8, 42.0, -2.0, 14.0, mat_concrete_dark, pos=(-7.6, 1.5, 0.0), parent=gal_root)
make_box("E02c_Front_Concrete_Wall", 42.0, 0.8, -2.0, 14.0, mat_concrete_dark, pos=(0.0, -12.5, 0.0), parent=gal_root)
roof_ob = make_box("E02d_Gallery_Roof_Ceiling", 42.0, 42.0, 5.65, 6.2, mat_concrete_dark, pos=(0.0, 1.5, 0.0), parent=gal_root)
roof_ob.visible_glossy = False
roof_ob.visible_transmission = False

# 3) MONUMENTAL CONCRETE BUTTRESS COLONNADE + WARM VERTICAL COVES
for idx_c, cy in enumerate((-2.2, 2.6, 7.4, 12.0)):
    make_box(f"E03a_Left_Concrete_Pier_{idx_c}", 0.90, 1.05, 0.0, 5.65, mat_concrete_main, pos=(-5.85, cy, 0.0), parent=gal_root, bevel=0.025)
    make_box(f"E03b_Left_Pier_CoveLED_{idx_c}", 0.06, 0.14, 0.15, 5.45, mat_warm_cove, pos=(-6.34, cy, 0.0), parent=gal_root)
    make_box(f"E03c_Right_Concrete_Pier_{idx_c}", 0.78, 0.95, 0.0, 5.65, mat_concrete_main, pos=(5.85, cy, 0.0), parent=gal_root, bevel=0.025)

# 4) CENTER-BACK MOTORSPORT TELEMETRY WALL + SMOKED WALNUT SLATS + TWIN HERITAGE LIGHTBOX POSTERS
bm_slats = bmesh.new()
for sx_i in range(48):
    sx = -5.6 + sx_i * 0.24
    if -2.80 < sx < 2.80:
        continue
    bmesh.ops.create_cube(bm_slats, size=1.0, matrix=Matrix.Translation((sx, 14.28, 1.52)) @ Matrix.Diagonal((0.08, 0.14, 2.95, 1.0)))
for sy_i in range(36):
    sy = -1.2 + sy_i * 0.36
    bmesh.ops.create_cube(bm_slats, size=1.0, matrix=Matrix.Translation((-7.05, sy, 2.45)) @ Matrix.Diagonal((0.14, 0.09, 4.70, 1.0)))
finish_mesh("E04a_Smoked_Walnut_Timber_Slats", bm_slats, mat_walnut, parent=gal_root)

make_box("E04b_Telemetry_Steel_Frame", 5.42, 0.22, 0.56, 2.74, mat_black_steel, pos=(0.0, 14.24, 0.0), parent=gal_root, bevel=0.015)
make_uv_quad_wall("E04c_Aero_Telemetry_Screen", 5.20, 1.98, mat_aero_screen, pos=(0.0, 14.12, 1.65), parent=gal_root)

for px, pmat, tag in [(-3.82, mat_poster_1, "L"), (3.82, mat_poster_2, "R")]:
    make_box(f"E04d_Poster_Frame_{tag}", 1.18, 0.12, 0.88, 2.48, mat_brushed_bronze, pos=(px, 14.15, 0.0), parent=gal_root, bevel=0.01)
    make_uv_quad_wall(f"E04e_Poster_Art_{tag}", 1.08, 1.48, pmat, pos=(px, 14.08, 1.68), parent=gal_root)

# 5) RIGHT FLOOR-TO-CEILING BLACK-STEEL MULLION GLASS CURTAIN WALL + COOL TWILIGHT COURTYARD
for my in range(-4, 15, 2):
    make_box(f"E05a_Window_Mullion_V_{my}", 0.08, 0.09, 0.0, 5.65, mat_black_steel, pos=(6.35, float(my), 0.0), parent=gal_root)
for mz in (0.08, 2.85, 5.55):
    make_box(f"E05b_Window_Transom_H_{int(mz*10)}", 0.10, 24.0, mz - 0.04, mz + 0.04, mat_black_steel, pos=(6.35, 4.5, 0.0), parent=gal_root)
make_box("E05c_Courtyard_Low_Concrete_Wall", 0.6, 26.0, 0.0, 1.45, mat_concrete_main, pos=(10.2, 5.0, 0.0), parent=gal_root, bevel=0.02)
make_studio_panel("E05d_Twilight_Sky_Backdrop", 26.0, 7.0, mat_twilight_sky, pos=(11.6, 5.0, 3.8), target=(0.0, 5.0, 3.8), parent=gal_root, cam_vis=True)

# 6) SECOND-FLOOR CANTILEVERED GLASS MEZZANINE VIP LOUNGE (with 3 Illuminated Art Frames + Real High-Poly Fig Tree!)
make_box("E06a_Mezzanine_Concrete_Deck", 15.2, 5.8, 3.05, 3.42, mat_concrete_main, pos=(-0.2, 11.9, 0.0), parent=gal_root, bevel=0.025)
make_box("E06b_Mezzanine_Underside_WarmCove", 13.8, 0.08, 3.00, 3.05, mat_warm_cove, pos=(-0.2, 9.12, 0.0), parent=gal_root)
make_box("E06c_Mezzanine_Glass_Balustrade", 13.6, 0.03, 3.43, 4.42, mat_balustrade_glass, pos=(-0.2, 9.06, 0.0), parent=gal_root)
make_box("E06d_Mezzanine_Bronze_Handrail", 13.8, 0.07, 4.42, 4.49, mat_brushed_bronze, pos=(-0.2, 9.06, 0.0), parent=gal_root, bevel=0.01)
for bx in (-4.8, -2.85, 2.85, 4.8):
    make_box(f"E06e_Back_Wall_Fin_{int(bx*10)}", 0.26, 0.50, 0.0, 5.65, mat_concrete_main, pos=(bx, 14.15, 0.0), parent=gal_root, bevel=0.015)
for bx_d in (-4.4, -2.2, 0.0, 2.2, 4.4):
    make_box(f"E06f_Upper_Gallery_Downlight_{int(bx_d*10)}", 0.36, 0.36, 5.58, 5.64, mat_downlight, pos=(bx_d, 11.8, 0.0), parent=gal_root)
    make_box(f"E06g_Under_Mezz_Downlight_{int(bx_d*10)}", 0.28, 0.28, 3.01, 3.05, mat_downlight, pos=(bx_d, 11.8, 0.0), parent=gal_root)

for mx_a in (-3.6, 0.0, 3.6):
    make_box(f"E06h_Mezz_ArtFrame_{int(mx_a*10)}", 2.30, 0.10, 3.82, 5.10, mat_brushed_bronze, pos=(mx_a, 14.28, 0.0), parent=gal_root, bevel=0.01)
    make_uv_quad_wall(f"E06i_Mezz_Art_{int(mx_a*10)}", 2.16, 1.14, mat_mezz_art, pos=(mx_a, 14.22, 4.46), parent=gal_root)
for cx_ch, r_ch in [(-2.6, radians(22)), (-1.0, radians(-22))]:
    ch_root = link(f"E06j_Mezz_Armchair_{int(cx_ch*10)}", pos=(cx_ch, 10.6, 3.43), rot=(0, 0, r_ch), parent=gal_root)
    make_box("Seat", 0.78, 0.74, 0.24, 0.44, mat_cognac_leather, parent=ch_root, bevel=0.04)
    make_box("Back", 0.78, 0.18, 0.40, 0.88, mat_cognac_leather, pos=(0, 0.28, 0), parent=ch_root, bevel=0.04)
    for dx_a in (-0.36, 0.36):
        make_box(f"Arm_{int(dx_a*10)}", 0.10, 0.70, 0.24, 0.62, mat_cognac_leather, pos=(dx_a, 0, 0), parent=ch_root, bevel=0.02)
        make_box(f"Leg_{int(dx_a*10)}", 0.05, 0.66, 0.0, 0.24, mat_brushed_bronze, pos=(dx_a, 0, 0), parent=ch_root)
make_box("E06k_Mezz_Coffee_Console", 1.15, 0.65, 3.43, 3.82, mat_planter_stone, pos=(0.35, 10.45, 0.0), parent=gal_root, bevel=0.02)
make_box("E06l_Mezz_Design_Credenza", 2.60, 0.72, 3.43, 4.24, mat_walnut, pos=(2.75, 11.2, 0.0), parent=gal_root, bevel=0.015)
make_box("E06m_Mezz_Pendant_Bar", 2.20, 0.08, 5.02, 5.08, mat_warm_cove, pos=(2.75, 11.2, 0.0), parent=gal_root)

# 7) OVERHEAD COFFERED CONCRETE ARCHITECTURAL SKYLIGHT BEAMS
for ky in (-4.2, -1.6, 1.0, 3.6, 6.2, 8.8):
    make_box(f"E07a_Ceiling_Concrete_Beam_{int(ky*10)}", 13.6, 0.34, 4.85, 5.65, mat_concrete_main, pos=(0.1, ky, 0.0), parent=gal_root, bevel=0.02)
for kx in (-5.0, 5.2):
    make_box(f"E07b_Ceiling_Long_Beam_{int(kx*10)}", 0.38, 22.0, 4.85, 5.65, mat_concrete_main, pos=(kx, 2.5, 0.0), parent=gal_root, bevel=0.02)

# ---------------------------------------------------------------------------
# 8) REAL FILM-GRADE HIGH-POLY BLENDERKIT EXHIBITION & STUDIO PROPS!
# ---------------------------------------------------------------------------
# === EXHIBIT A (BACK-LEFT): Glass Vitrine holding 139K-Face Real GT3 Racing Helmet + Twin Gold Trophies! ===
vit_root = link("E08_Motorsport_Trophy_Vitrine", pos=(-4.15, 6.85, 0.0), rot=(0, 0, radians(-22.0)), parent=gal_root)
make_box("E08a_Vitrine_Stone_Base", 1.62, 0.74, 0.0, 0.96, mat_planter_stone, parent=vit_root, bevel=0.015)
make_box("E08b_Vitrine_Bronze_Trim", 1.65, 0.77, 0.92, 0.97, mat_brushed_bronze, parent=vit_root, bevel=0.005)
make_box("E08c_Vitrine_Glass_Front", 1.54, 0.014, 0.97, 2.04, mat_vitrine_glass, pos=(0.0, -0.34, 0.0), parent=vit_root)
make_box("E08d_Vitrine_Glass_Back", 1.54, 0.014, 0.97, 2.04, mat_vitrine_glass, pos=(0.0, 0.34, 0.0), parent=vit_root)
make_box("E08e_Vitrine_Glass_L", 0.014, 0.66, 0.97, 2.04, mat_vitrine_glass, pos=(-0.76, 0.0, 0.0), parent=vit_root)
make_box("E08f_Vitrine_Glass_R", 0.014, 0.66, 0.97, 2.04, mat_vitrine_glass, pos=(0.76, 0.0, 0.0), parent=vit_root)
make_box("E08g_Vitrine_Top_Canopy", 1.60, 0.72, 2.04, 2.14, mat_black_steel, parent=vit_root, bevel=0.01)
make_box("E08h_Vitrine_Internal_LED", 1.38, 0.14, 2.01, 2.04, mat_downlight, parent=vit_root)

# Append 139,244-face REAL GT3 Racing Helmet right inside the museum glass vitrine!
append_highpoly_prop(HELMET_PATH, "E08i_Real_GT3_Racing_Helmet", (-0.36, 0.0, 0.98), rot_deg=(0, 0, -28), scale=1.08, parent=vit_root, target_z=0.975)

# Twin Machined Champagne-Gold Endurance Championship Trophies beside the GT3 Helmet
for tx_tr, sc_tr, tag_tr in [(0.18, 1.05, "Main"), (0.52, 0.78, "Sub")]:
    prof_tr = [
        (0.0, 0.97), (0.085 * sc_tr, 0.97), (0.085 * sc_tr, 1.05), (0.055 * sc_tr, 1.09),
        (0.026 * sc_tr, 1.16), (0.022 * sc_tr, 1.28 * sc_tr + 0.05), (0.068 * sc_tr, 1.34 * sc_tr + 0.08),
        (0.105 * sc_tr, 1.54 * sc_tr + 0.10), (0.118 * sc_tr, 1.62 * sc_tr + 0.10), (0.095 * sc_tr, 1.62 * sc_tr + 0.10),
        (0.065 * sc_tr, 1.40 * sc_tr + 0.08), (0.0, 1.36 * sc_tr + 0.08)
    ]
    make_lathe(f"E08l_Gold_Trophy_{tag_tr}", prof_tr, 48, mat_trophy_gold, pos=(tx_tr, 0.0, 0.0), parent=vit_root)

# === EXHIBIT B (LEFT PADDOCK WALL): 52K-Face Real Motorsport Wheel & Tire Rack (angled cleanly into left midground!) ===
append_highpoly_prop(WHEELRACK_PATH, "E09_Motorsport_Wheel_Rack", (-4.75, 2.35, 0.0), rot_deg=(0, 0, -68), scale=0.92, parent=gal_root, target_z=0.002)

# === EXHIBIT C (BACK-RIGHT): Sculpted Carbon GT Rear Aero Wing + 72K-Face Real Photorealistic Fiddle Leaf Fig Tree! ===
wing_root = link("E10_Carbon_Aero_Wing_Exhibit", pos=(4.25, 6.65, 0.0), rot=(0, 0, radians(24.0)), parent=gal_root)
make_box("E10a_Wing_Basalt_Plinth", 1.35, 0.62, 0.0, 0.92, mat_planter_stone, parent=wing_root, bevel=0.015)
make_box("E10b_Wing_Bronze_Trim", 1.38, 0.65, 0.88, 0.93, mat_brushed_bronze, parent=wing_root, bevel=0.005)
for dx_p in (-0.32, 0.32):
    make_box(f"E10c_Wing_Pylon_{int(dx_p*100)}", 0.032, 0.18, 0.93, 1.48, mat_black_steel, pos=(dx_p, 0.02, 0.0), parent=wing_root, bevel=0.005)
make_box("E10d_Carbon_Main_Airfoil", 1.56, 0.34, 1.42, 1.47, mat_carbon_prop, pos=(0.0, 0.0, 0.0), rot=(radians(12.0), 0, 0), parent=wing_root, bevel=0.012)
for dx_e in (-0.79, 0.79):
    make_box(f"E10e_Carbon_Endplate_{int(dx_e*100)}", 0.022, 0.42, 1.28, 1.60, mat_carbon_prop, pos=(dx_e, 0.0, 0.0), parent=wing_root, bevel=0.004)

# Real 72K-Face Photorealistic Architectural Fiddle Leaf Fig Trees (Ground Right-Back + Upper Mezzanine Left!)
append_highpoly_prop(FIG_PATH, "E11a_Architectural_Fig_Tree_Ground", (4.85, 9.85, 0.0), rot_deg=(0, 0, 25), scale=3.1, parent=gal_root, target_z=0.002)
append_highpoly_prop(FIG_PATH, "E11b_Architectural_Fig_Tree_Mezz", (-4.15, 10.65, 3.43), rot_deg=(0, 0, -40), scale=2.6, parent=gal_root, target_z=3.432)

# === EXHIBIT D (MID-LEFT & MID-RIGHT): Twin 45K-Face Real Cinema Studio Spotlights on Tripod Stands! ===
append_highpoly_prop(SPOTLIGHT_PATH, "E12a_Cinema_Spotlight_L", (-4.25, -1.65, 0.0), rot_deg=(0, 0, -52), scale=1.42, parent=gal_root, target_z=0.002)
append_highpoly_prop(SPOTLIGHT_PATH, "E12b_Cinema_Spotlight_R", (4.45, 3.85, 0.0), rot_deg=(0, 0, 140), scale=1.42, parent=gal_root, target_z=0.002)


# ---------------------------------------------------------------------------
# 02 / HERO: 2.57M-Vertex Ferrari 296 GTB — Film-Grade Rosso Fiorano + Polarized Glass + Gunmetal Rims!
# ---------------------------------------------------------------------------
hero_col = group("02_Hero_Hypercar")
car_root = link("H00_Supercar_Root", pos=(0.0, 0.25, 0.0), rot=(0.0, 0.0, radians(ARGS.yaw)))
car_inner = link("H00_Supercar_AutoCenter", pos=(0.0, 0.0, 0.0), parent=car_root)

with bpy.data.libraries.load(str(FERRARI_PATH), link=False) as (data_from, data_to):
    data_to.objects = list(data_from.objects)

new_objs = []
for o in data_to.objects:
    if o is None or o.type in ("CAMERA", "LIGHT"):
        continue
    on = o.name.lower()
    if any(skip in on for skip in ("roundcube", "licence", "license")):
        continue
    hero_col.objects.link(o)
    new_objs.append(o)

for o in new_objs:
    if o.parent is None or o.parent not in new_objs:
        o.parent = car_inner

for o in new_objs:
    if o.type != "MESH" or not o.data:
        continue
    on = o.name.lower()
    if "tire" in on:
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
        sub = o.modifiers.new("Tire_Smooth_Subsurf", "SUBSURF")
        sub.levels = 1
        sub.render_levels = 1

    for si, mat in enumerate(o.data.materials):
        if mat is None:
            continue
        ml = mat.name.lower()
        if ("car paint" in ml or "body_color" in ml) and not any(k in ml for k in ("black", "caliper", "mirror_glass")):
            o.data.materials[si] = mat_rosso_film
        elif ml in ("glass side windows", "glass side windows tinted", "glass rear window"):
            o.data.materials[si] = mat_glass_polarized
        elif "wheel paint" in ml:
            o.data.materials[si] = mat_rim_gunmetal
        elif ml == "calipers":
            o.data.materials[si] = mat_caliper_giallo

# EXACT 4-TIRE PITCH LEVELING & FLUSH GROUNDING
bpy.context.view_layer.update()
dg_init = bpy.context.evaluated_depsgraph_get()
inv_root = car_root.matrix_world.inverted()
front_tires, rear_tires = [], []
local_xs, local_ys = [], []

for o in new_objs:
    if o.type != "MESH" or not o.data or o.hide_render or o.hide_viewport:
        continue
    ev = o.evaluated_get(dg_init)
    m_loc = inv_root @ ev.matrix_world
    if "tire" in o.name.lower():
        pts = [m_loc @ v.co for v in ev.data.vertices]
        if pts:
            min_z = min(p.z for p in pts)
            avg_y = sum(p.y for p in pts) / len(pts)
            (front_tires if avg_y < 0.0 else rear_tires).append((min_z, avg_y))
    for c in ev.bound_box:
        p = m_loc @ Vector(c)
        local_xs.append(p.x)
        local_ys.append(p.y)

if front_tires and rear_tires:
    z_f = min(t[0] for t in front_tires)
    y_f = sum(t[1] for t in front_tires) / len(front_tires)
    z_r = min(t[0] for t in rear_tires)
    y_r = sum(t[1] for t in rear_tires) / len(rear_tires)
    car_inner.rotation_euler.x = -atan2(z_r - z_f, y_r - y_f)
    bpy.context.view_layer.update()

dg_lvl = bpy.context.evaluated_depsgraph_get()
all_tire_world_z = []
for o in new_objs:
    if o.type == "MESH" and o.data and not o.hide_render and not o.hide_viewport and "tire" in o.name.lower():
        ev = o.evaluated_get(dg_lvl)
        for v in ev.data.vertices:
            all_tire_world_z.append((ev.matrix_world @ v.co).z)

if all_tire_world_z:
    min_tz = min(all_tire_world_z)
    cx = 0.5 * (min(local_xs) + max(local_xs))
    cy = 0.5 * (min(local_ys) + max(local_ys))
    car_inner.location += Vector((-cx, -cy, -min_tz - 0.0010))
    bpy.context.view_layer.update()
    dg_chk = bpy.context.evaluated_depsgraph_get()
    for o in new_objs:
        if o.type == "MESH" and "tire" in o.name.lower():
            ev = o.evaluated_get(dg_chk)
            mz = min((ev.matrix_world @ v.co).z for v in ev.data.vertices)
            print(f"GROUNDED_TIRE_AUDIT: {o.name} -> world_min_z={mz:.4f}m")


# ---------------------------------------------------------------------------
# 03 / REAL 2K POLYHAVEN STUDIO HDRI + NEGATIVE-FILL HIGH-CONTRAST AUTOMOTIVE LIGHTING!
# ---------------------------------------------------------------------------
group("03_Lighting_and_Camera")

# Real 2K Poly Haven CC0 Photography Studio HDRI World (streams through invisible-to-glossy roof directly onto car clearcoat!)
W = bpy.data.worlds.new("Ferndale_Studio_HDRI_World")
S.world = W
wnt = W.node_tree
wnt.nodes.clear()
w_out = wnt.nodes.new("ShaderNodeOutputWorld")
w_tc = wnt.nodes.new("ShaderNodeTexCoord")
w_mp = wnt.nodes.new("ShaderNodeMapping")
w_mp.inputs["Rotation"].default_value = (0.0, 0.0, radians(72.0))
w_env = wnt.nodes.new("ShaderNodeTexEnvironment")
w_env.image = bpy.data.images.load(str(HDRI_PATH))
w_env.image.pack()
w_bg_dif = wnt.nodes.new("ShaderNodeBackground")
w_bg_dif.inputs["Strength"].default_value = 0.28
w_bg_glo = wnt.nodes.new("ShaderNodeBackground")
w_bg_glo.inputs["Strength"].default_value = 1.45  # Crisp rich real studio HDRI micro-reflections on ruby lacquer & chrome!
w_lp = wnt.nodes.new("ShaderNodeLightPath")
w_mix = wnt.nodes.new("ShaderNodeMixShader")
wnt.links.new(w_tc.outputs["Generated"], w_mp.inputs["Vector"])
wnt.links.new(w_mp.outputs["Vector"], w_env.inputs["Vector"])
wnt.links.new(w_env.outputs["Color"], w_bg_dif.inputs["Color"])
wnt.links.new(w_env.outputs["Color"], w_bg_glo.inputs["Color"])
wnt.links.new(w_lp.outputs["Is Glossy Ray"], w_mix.inputs["Fac"])
wnt.links.new(w_bg_dif.outputs["Background"], w_mix.inputs[1])
wnt.links.new(w_bg_glo.outputs["Background"], w_mix.inputs[2])
wnt.links.new(w_mix.outputs["Shader"], w_out.inputs["Surface"])


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    return ob


def arch_area(name, pos, target, energy, w, h, color=(0.98, 0.99, 1.0), spread_deg=76, glossy=False):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = w, h
    ld.energy, ld.color = energy, color
    ld.spread = radians(spread_deg)
    ob = aim(link(name, ld, pos=pos), target)
    if not glossy:
        ob.visible_glossy = False
    return ob


def museum_spot(name, pos, target, energy, spot_deg=32, color=(1.0, 0.88, 0.68)):
    ld = bpy.data.lights.new(name, "SPOT")
    ld.energy = energy
    ld.color = color
    ld.spot_size = radians(spot_deg)
    ld.spot_blend = 0.45
    ld.shadow_soft_size = 0.16
    ob = aim(link(name, ld, pos=pos), target)
    ob.visible_glossy = False
    return ob


# 1) CINEMA LOOK 1 (HOLLYWOOD TEAL & AMBER): Narrow Cool Overhead Blade + Ice-Teal Rim + Warm Amber Flank Key!
make_studio_panel("L01_Overhead_Cinema_Blade", 9.2, 2.4, mat_softbox_overhead, pos=(-0.5, -0.4, 4.72), target=(0.1, 0.5, 0.45), cam_vis=False)
make_studio_panel("L02_Teal_Rim_Strip_R", 8.5, 1.6, mat_softbox_rim_r, pos=(6.1, 1.6, 2.10), target=(-0.3, 0.2, 0.65), cam_vis=False)
arch_area("L03_Amber_Flank_Key_L", (-5.4, -2.0, 2.0), (0.0, 0.2, 0.55), 520, 4.2, 1.8, (1.0, 0.72, 0.40), 58, glossy=True)

# 2) ARCHITECTURAL GALLERY, MEZZANINE & TEAL COURTYARD SPILL
arch_area("L04_Mezzanine_Warm_Glow", (0.0, 11.4, 2.85), (0.0, 13.8, 1.2), 1150, 9.5, 1.6, (1.0, 0.74, 0.42), 70, glossy=False)
arch_area("L05_Upper_Lounge_Wash", (0.0, 10.5, 5.42), (0.0, 11.5, 3.8), 950, 10.0, 2.0, (1.0, 0.78, 0.48), 72, glossy=False)
arch_area("L06_Twilight_Courtyard_Teal_Spill", (6.5, 2.2, 2.5), (-1.5, 1.8, 0.6), 1350, 7.5, 3.8, (0.30, 0.65, 1.0), 75, glossy=False)

# 3) MUSEUM EXHIBIT PIN-SPOTS + TIGHT CINEMA FRESNEL SPOTS ON CARBON NOSE & GUNMETAL WHEEL/CALIPER!
museum_spot("L07_Spot_Trophy_Vitrine", (-3.8, 5.0, 4.4), (-4.15, 6.85, 1.35), 420, 32)
museum_spot("L08_Spot_Carbon_Wing", (4.0, 5.0, 4.4), (4.25, 6.65, 1.35), 360, 32, (0.75, 0.88, 1.0))
museum_spot("L09_Spot_Wheel_Rack", (-3.2, 1.8, 4.3), (-4.75, 2.35, 0.85), 420, 38)

pl_cab = bpy.data.lights.new("L10_Cockpit_Interior_Dome", "POINT")
pl_cab.energy = 24.0
pl_cab.color = (1.0, 0.86, 0.66)
pl_cab.shadow_soft_size = 0.18
pl_cab_ob = link("L10_Cockpit_Interior_Dome", pl_cab, pos=(0.0, 0.35, 1.02))
pl_cab_ob.visible_glossy = False
pl_cab_ob.visible_transmission = False
pl_cab_ob.visible_camera = False

# Tight cinema Fresnel spots strictly sculpting carbon front splitter/grille & gunmetal rims/calipers!
museum_spot("L11_Spot_Carbon_Nose", (-2.2, -4.8, 0.85), (-0.5, -1.35, 0.30), 420, 34, (1.0, 0.90, 0.78))
museum_spot("L12_Spot_Front_Wheel", (2.6, -4.6, 0.78), (0.35, -0.55, 0.34), 380, 32, (0.76, 0.90, 1.0))

# 38mm Film-Grade Architectural Automotive Hero Camera
cam_data = bpy.data.cameras.new("Hero_Camera")
cam_data.lens = 38.0
cam_data.clip_start = 0.05
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 6.65
cam_data.dof.aperture_fstop = 4.5
cam = link("Hero_Camera", cam_data, pos=(0.15, -6.65, 1.15))
aim(cam, (0.0, 0.75, 0.96))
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
