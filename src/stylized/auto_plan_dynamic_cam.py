"""Auto-plan 4 differentiated, 0-hard-cut, smooth dynamic cameras for stylized animated scenes.

Runs inside Blender 4.x/5.x:
    blender -b animated_master.blend --python-exit-code 1 -P StylizedAnim/_tools/auto_plan_dynamic_cam.py -- <scene_dir> [--qa-report <path>] [--override-json <path>]

Outputs into <scene_dir>:
    - cam_plan.json
    - cam_validation.json  (must achieve camera_issues == 0 for delivery)
"""

import json
import math
import re
import sys
import time
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector


_CLEARANCE_DIRS = [
    Vector((1, 0, 0)), Vector((-1, 0, 0)),
    Vector((0, 1, 0)), Vector((0, -1, 0)),
    Vector((0, 0, 1)), Vector((0, 0, -1)),
    Vector((1, 1, 1)).normalized(), Vector((-1, 1, 1)).normalized(),
    Vector((1, -1, 1)).normalized(), Vector((-1, -1, 1)).normalized(),
    Vector((1, 1, -1)).normalized(), Vector((-1, 1, -1)).normalized(),
    Vector((1, -1, -1)).normalized(), Vector((-1, -1, -1)).normalized(),
]

_ATMOS_IGNORE_KEYWORDS = (
    "godray", "god_ray", "lightshaft", "light_shaft", "sunbeam", "beam",
    "fog", "volume", "vol_", "_vol", "mist", "skydome", "sky_dome", "skybox",
    "backdrop_sphere", "caustic", "water_surface", "sea_surface", "surface_plane",
    "light_cone", "rainbow", "halo", "aura", "glow_ring", "ripple",
)

_PARTICLE_IGNORE_KEYWORDS = (
    "bubble", "sparkle", "particle", "stardust", "star_dust", "dust",
    "snowflake", "snow_flake", "confetti", "petal", "firefly", "mote", "wisp",
    "pollen", "ember", "spores",
)

_FX_IGNORE_KEYWORDS = _ATMOS_IGNORE_KEYWORDS + _PARTICLE_IGNORE_KEYWORDS

_HERO_KEYWORDS = (
    "hero", "char", "character", "protagonist", "actor", "creature",
    "octopus", "bobo", "fox", "whale", "frog", "penguin", "cat", "dog",
    "bunny", "rabbit", "bear", "duck", "owl", "spirit", "robot", "girl", "boy",
)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def find_target_object(scene, exact_name, fallback_keywords=()):
    if exact_name in scene.objects:
        return scene.objects[exact_name]
    low_exact = exact_name.lower()
    for obj in scene.objects:
        if obj.name.lower() == low_exact:
            return obj
    for kw in fallback_keywords:
        kl = kw.lower()
        for obj in scene.objects:
            if kl in obj.name.lower():
                return obj
    return None


def obj_in_collection_matching(obj, keywords):
    for coll in obj.users_collection:
        cl = coll.name.lower()
        if any(k in cl for k in keywords):
            return True
    return False


def is_translucent_or_volume_only(obj):
    if obj.type != "MESH" or not obj.data or len(obj.data.materials) == 0:
        return False
    all_translucent = True
    for mat in obj.data.materials:
        if mat is None or not mat.use_nodes or not mat.node_tree:
            all_translucent = False
            continue
        out_node = None
        for n in mat.node_tree.nodes:
            if n.type == "OUTPUT_MATERIAL" and n.is_active_output:
                out_node = n
                break
        if out_node is None:
            all_translucent = False
            continue
        surf_in = out_node.inputs.get("Surface")
        vol_in = out_node.inputs.get("Volume")
        if (not surf_in or not surf_in.is_linked) and (vol_in and vol_in.is_linked):
            continue
        # Check Principled BSDF low alpha
        if surf_in and surf_in.is_linked:
            src = surf_in.links[0].from_node
            if src.type == "BSDF_TRANSPARENT":
                continue
            if src.type == "BSDF_PRINCIPLED":
                alpha_in = src.inputs.get("Alpha")
                if alpha_in and not alpha_in.is_linked and alpha_in.default_value < 0.35:
                    continue
        all_translucent = False
    return all_translucent


def classify_scene_objects(scene, depsgraph, hero_root_obj):
    hero_names = set()
    terrain_names = set()
    fx_ignore_names = set()

    # Collect hierarchy under hero_root_obj
    hero_ancestors = set()
    if hero_root_obj is not None:
        hero_ancestors.add(hero_root_obj.name)
        if hero_root_obj.parent:
            hero_ancestors.add(hero_root_obj.parent.name)

    def is_descendant_of_hero(obj):
        if obj_in_collection_matching(obj, ("hero_props", "fx_story", "stage_")):
            return False
        if obj_in_collection_matching(obj, ("hero_char",)):
            return True
        cur = obj
        depth = 0
        while cur is not None and depth < 12:
            if cur.name in hero_ancestors:
                return True
            if obj_in_collection_matching(cur, ("hero_char", "char", "actor", "protagonist")):
                return True
            cur = cur.parent
            depth += 1
        return False

    has_hero_char_coll = ("HERO_CHAR" in bpy.data.collections) and any(
        o.type == "MESH" for o in bpy.data.collections["HERO_CHAR"].all_objects
    )

    for obj in scene.objects:
        if obj.type != "MESH":
            continue
        low = obj.name.lower()

        if obj.hide_render or obj.hide_viewport or not obj.visible_camera or obj.display_type in ("WIRE", "BOUNDS"):
            fx_ignore_names.add(obj.name)
            continue

        if obj_in_collection_matching(obj, ("stage_terrain", "terrain")):
            terrain_names.add(obj.name)

        if is_descendant_of_hero(obj):
            hero_names.add(obj.name)
            continue

        if obj_in_collection_matching(obj, ("stage_fx", "fx_ambient", "fx_story", "stage_lighting", "vfx")):
            # Only ignore translucent/atmospheric/tiny particles; keep large solid opaque props (e.g. lanterns) as real occluders!
            ev = obj.evaluated_get(depsgraph)
            max_dim = max(ev.dimensions) if ev.dimensions else 0.0
            if (
                max_dim < 0.32
                or is_translucent_or_volume_only(obj)
                or any(kw in low for kw in _FX_IGNORE_KEYWORDS)
            ):
                fx_ignore_names.add(obj.name)
                continue

        if any(kw in low for kw in _ATMOS_IGNORE_KEYWORDS) or is_translucent_or_volume_only(obj):
            fx_ignore_names.add(obj.name)
            continue

        if any(kw in low for kw in _PARTICLE_IGNORE_KEYWORDS):
            ev = obj.evaluated_get(depsgraph)
            if (max(ev.dimensions) if ev.dimensions else 0.0) < 0.45:
                fx_ignore_names.add(obj.name)
                continue

        # Secondary hero detection ONLY if no explicit HERO_CHAR collection exists
        if not has_hero_char_coll and not low.startswith("stage_") and not obj_in_collection_matching(obj, ("hero_props", "props")):
            if any(kw in low for kw in _HERO_KEYWORDS):
                if not any(pk in low for pk in ("prop_", "interact", "shell", "pearl", "jellyfish", "lantern")):
                    hero_names.add(obj.name)

    # Fallback: if no hero meshes found, pick meshes closest to hero_root_obj
    if not hero_names and hero_root_obj is not None:
        rpos = hero_root_obj.matrix_world.translation
        for obj in scene.objects:
            if obj.type != "MESH" or obj.name in fx_ignore_names or obj.name in terrain_names:
                continue
            if obj.name.lower().startswith("stage_"):
                continue
            ev = obj.evaluated_get(depsgraph)
            pts = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
            ctr = sum(pts, Vector((0, 0, 0))) / 8.0
            rad = max((p - ctr).length for p in pts)
            if (ctr - rpos).length < max(2.5, rad * 1.5) and rad < 6.0:
                hero_names.add(obj.name)

    # Detect huge enclosing sky spheres/boxes (> 60m radius) to ignore in raycasts
    for obj in scene.objects:
        if obj.type != "MESH" or obj.name in fx_ignore_names or obj.name in terrain_names:
            continue
        ev = obj.evaluated_get(depsgraph)
        pts = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
        bmin = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        bmax = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        dims = bmax - bmin
        if dims.x > 65.0 and dims.y > 65.0 and dims.z > 40.0:
            fx_ignore_names.add(obj.name)

    return hero_names, terrain_names, fx_ignore_names


def eval_hero_bbox(scene, depsgraph, hero_names, hero_root_pos, default_height=1.2):
    all_pts = []
    for name in hero_names:
        obj = scene.objects.get(name)
        if obj is None or obj.type != "MESH" or obj.hide_render:
            continue
        ev = obj.evaluated_get(depsgraph)
        if not ev.data or len(ev.data.vertices) == 0:
            continue
        for c in ev.bound_box:
            all_pts.append(ev.matrix_world @ Vector(c))
    if not all_pts:
        r = default_height * 0.45
        bmin = hero_root_pos + Vector((-r, -r, -r * 0.5))
        bmax = hero_root_pos + Vector((r, r, default_height * 0.85))
        return bmin, bmax
    bmin = Vector((min(p.x for p in all_pts), min(p.y for p in all_pts), min(p.z for p in all_pts)))
    bmax = Vector((max(p.x for p in all_pts), max(p.y for p in all_pts), max(p.z for p in all_pts)))
    # Guard against runaway stray vertex / giant mesh wrongly tagged as hero
    span = (bmax - bmin).length
    if span > max(12.0, default_height * 8.0):
        r = default_height * 0.5
        bmin = hero_root_pos + Vector((-r, -r, -r * 0.4))
        bmax = hero_root_pos + Vector((r, r, default_height * 0.9))
    return bmin, bmax


def bbox_corners(bmin, bmax):
    return [
        Vector((x, y, z))
        for x in (bmin.x, bmax.x)
        for y in (bmin.y, bmax.y)
        for z in (bmin.z, bmax.z)
    ]


def raycast_filtered(scene, depsgraph, origin, direction, max_dist, ignore_names, max_steps=14):
    """Raycast skipping ignored objects (FX/volumes/sky or hero)."""
    d = direction.normalized()
    traveled = 0.0
    cur = origin.copy()
    eps = 0.006
    for _ in range(max_steps):
        rem = max_dist - traveled
        if rem <= eps:
            return False, None, None, None, None
        hit, loc, norm, _, obj, _ = scene.ray_cast(depsgraph, cur, d, distance=rem)
        if not hit:
            return False, None, None, None, None
        step_dist = (loc - cur).length
        traveled += step_dist
        if obj is None or obj.name not in ignore_names:
            return True, loc, norm, traveled, obj
        cur = loc + d * eps
        traveled += eps
    return False, None, None, None, None


def smooth_vec_series(vecs, radius=3, passes=2):
    """Gaussian-weighted temporal smoothing preserving endpoints gracefully."""
    n = len(vecs)
    if n <= 2 or radius <= 0:
        return [v.copy() for v in vecs]
    cur = [v.copy() for v in vecs]
    sigma = max(1.0, radius * 0.55)
    weights = [math.exp(-0.5 * (k / sigma) ** 2) for k in range(-radius, radius + 1)]
    for _ in range(passes):
        nxt = []
        for i in range(n):
            acc = Vector((0.0, 0.0, 0.0))
            wsum = 0.0
            for k, w in zip(range(-radius, radius + 1), weights):
                j = clamp(i + k, 0, n - 1)
                acc += cur[j] * w
                wsum += w
            nxt.append(acc / wsum)
        cur = nxt
    return cur


def smooth_scalar_series(vals, radius=3, passes=2):
    n = len(vals)
    if n <= 2 or radius <= 0:
        return list(vals)
    cur = list(vals)
    sigma = max(1.0, radius * 0.55)
    weights = [math.exp(-0.5 * (k / sigma) ** 2) for k in range(-radius, radius + 1)]
    for _ in range(passes):
        nxt = []
        for i in range(n):
            acc = 0.0
            wsum = 0.0
            for k, w in zip(range(-radius, radius + 1), weights):
                j = clamp(i + k, 0, n - 1)
                acc += cur[j] * w
                wsum += w
            nxt.append(acc / wsum)
        cur = nxt
    return cur


def smooth_dir_series(dirs, radius=4, passes=3):
    vecs = smooth_vec_series(dirs, radius=radius, passes=passes)
    out = []
    last = Vector((0.0, -1.0, 0.0))
    for v in vecs:
        h = Vector((v.x, v.y, 0.0))
        if h.length > 1e-4:
            last = h.normalized()
        out.append(last.copy())
    return out


def parse_qa_rework_hints(qa_report_path: Path):
    """Parse qa_report.json for per-camera rework directives if present."""
    hints = {f"Cam0{i}": {"az_shift_deg": 0.0, "elev_shift_deg": 0.0, "dist_scale": 1.0, "lens_scale": 1.0, "flip_side": False, "notes": []} for i in range(1, 5)}
    if not qa_report_path or not qa_report_path.is_file():
        return hints
    try:
        qa = json.loads(qa_report_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return hints

    # Direct structured overrides if provided
    if isinstance(qa.get("cam_overrides"), dict):
        for cname, cfg in qa["cam_overrides"].items():
            if cname in hints and isinstance(cfg, dict):
                hints[cname].update(cfg)

    # Extract textual feedback per camera (compatible with S5 qa_report.json schema)
    rework_round = max(1, int(qa.get("rework_round", 1) or 1))
    text_blobs = []
    for key in ("summary", "issues", "fix_suggestions", "cam_issues", "camera_feedback", "feedback", "reject_reasons", "comments", "notes"):
        val = qa.get(key)
        if isinstance(val, str):
            text_blobs.append(val)
        elif isinstance(val, list):
            for item in val:
                text_blobs.append(json.dumps(item, ensure_ascii=False) if isinstance(item, dict) else str(item))
        elif isinstance(val, dict):
            for k, v in val.items():
                text_blobs.append(f"{k}: {v}")

    for blob in text_blobs:
        matched_cams = re.findall(r"Cam0[1-4]", blob, flags=re.IGNORECASE)
        targets = [f"Cam0{c[-1]}" for c in matched_cams] if matched_cams else []
        low = blob.lower()
        for cname in set(targets):
            h = hints[cname]
            h["notes"].append(blob[:200])
            if any(k in low for k in ("遮挡", "挡住", "occlud", "block", "穿模", "穿地", "clip")):
                h["flip_side"] = (rework_round % 2 == 1)
                h["elev_shift_deg"] += 6.0 * rework_round
                h["az_shift_deg"] += (18.0 * rework_round if int(cname[-1]) % 2 == 0 else -18.0 * rework_round)
            if any(k in low for k in ("太远", "太小", "too far", "too small", "像素点")):
                h["dist_scale"] *= (0.82 ** rework_round)
            if any(k in low for k in ("太近", "裁剪", "裁切", "出框", "飞出", "too close", "crop", "cut off")):
                h["dist_scale"] *= (1.22 ** rework_round)
            if any(k in low for k in ("太高", "too high")):
                h["elev_shift_deg"] -= 8.0 * rework_round
            if any(k in low for k in ("太低", "too low", "贴地过近")):
                h["elev_shift_deg"] += 8.0 * rework_round
            if any(k in low for k in ("雷同", "相似", "similar", "same angle")):
                idx = int(cname[-1])
                h["az_shift_deg"] += (24.0 * rework_round if idx % 2 == 0 else -24.0 * rework_round)
            if any(k in low for k in ("背影", "看不到脸", "正脸", "back of head", "face")):
                h["az_shift_deg"] *= 0.4
                h["flip_side"] = not h["flip_side"]
    return hints


def probe_best_open_azimuth(scene, depsgraph, center, radius, z_offset, prefer_az, ignore_names):
    """Probe 16 azimuths around stage center to find unobstructed observation direction."""
    best_az = prefer_az
    best_score = -1e9
    for k in range(16):
        az = -math.pi + (2.0 * math.pi * k / 16.0)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        cam_p = center + d * radius + Vector((0.0, 0.0, z_offset))
        to_c = center - cam_p
        hit_los, _, _, dist_los, _ = raycast_filtered(scene, depsgraph, cam_p, to_c, to_c.length, ignore_names)
        los_clear = (not hit_los) or (dist_los > to_c.length * 0.85)
        # Check clearance at cam_p
        min_clr = 999.0
        for cd in _CLEARANCE_DIRS[:6]:
            h, _, _, dist_c, _ = raycast_filtered(scene, depsgraph, cam_p, cd, 2.0, ignore_names)
            if h and dist_c < min_clr:
                min_clr = dist_c
        # Angular alignment with preferred direction
        ang_diff = abs(math.atan2(math.sin(az - prefer_az), math.cos(az - prefer_az)))
        score = (10.0 if los_clear else -10.0) + min(min_clr, 2.0) * 2.0 - ang_diff * 1.8
        if score > best_score:
            best_score = score
            best_az = az
    return best_az


def compute_terrain_floor_z(scene, depsgraph, x, y, ref_z, terrain_names, fx_ignore_names, default_z=0.0):
    """Find terrain surface Z directly below (x, y, ref_z + 1.5)."""
    # Cast downward from slightly above current camera height to find floor beneath it (avoids arches far above)
    all_non_terrain = {o.name for o in scene.objects if o.type == "MESH" and o.name not in terrain_names}
    ignore = fx_ignore_names | (all_non_terrain if terrain_names else set())
    probe_top = max(ref_z + 2.0, default_z + 6.0)
    hit, loc, norm, _, _ = raycast_filtered(
        scene, depsgraph, Vector((x, y, probe_top)), Vector((0, 0, -1)), 60.0, ignore
    )
    if hit and loc is not None:
        return loc.z
    # Also probe from very high in case camera started buried deep underground
    hit2, loc2, norm2, _, _ = raycast_filtered(
        scene, depsgraph, Vector((x, y, default_z + 40.0)), Vector((0, 0, -1)), 100.0, ignore
    )
    if hit2 and loc2 is not None and loc2.z > ref_z:
        return loc2.z
    return default_z


def evaluate_camera_frame(
    scene, depsgraph, eval_cam,
    loc, tgt, lens,
    sample_data,
    cam_spec,
    min_clearance,
    hero_names, terrain_names, fx_ignore_names,
    ground_z_default,
):
    look = tgt - loc
    if look.length < 0.05:
        return {
            "ok": False, "clr_ok": False, "los_ok": False, "frame_ok": False,
            "min_clr": 0.0, "clr_dir": Vector((0, 0, 1)), "clr_obj": "ZERO_DIST",
            "los_obj": "ZERO_DIST", "head_uv": (0.5, 0.5, -1.0),
            "h_frac": 0.0, "w_frac": 0.0, "size_frac": 0.0,
            "under_terrain": True, "floor_z": ground_z_default,
        }

    eval_cam.location = loc
    eval_cam.rotation_quaternion = look.to_track_quat("-Z", "Y")
    eval_cam.data.lens = lens
    depsgraph.update()

    # 1. Clearance check (14 rays against all solid meshes)
    min_clr = 999.0
    worst_dir = Vector((0, 0, -1))
    worst_obj = None
    push_vec = Vector((0, 0, 0))
    probe_d = max(min_clearance * 2.5, 0.5)
    for d in _CLEARANCE_DIRS:
        hit, hloc, _, dist, hobj = raycast_filtered(scene, depsgraph, loc, d, probe_d, fx_ignore_names)
        if hit and dist < min_clr:
            min_clr = dist
            worst_dir = d
            worst_obj = hobj.name if hobj else "Mesh"
        if hit and dist < min_clearance:
            push_vec -= d * (min_clearance - dist)

    # Check under-terrain condition
    floor_z = compute_terrain_floor_z(scene, depsgraph, loc.x, loc.y, loc.z, terrain_names, fx_ignore_names, ground_z_default)
    under_terrain = loc.z < (floor_z + min_clearance * 0.85)
    if under_terrain:
        min_clr = min(min_clr, max(0.0, loc.z - floor_z))
        worst_obj = worst_obj or "STAGE_TERRAIN_FLOOR"

    clr_ok = (min_clr >= min_clearance) and (not under_terrain)

    # 2. Line-of-Sight check to Target_Hero_Head (center ray + 4 tight face offsets)
    head = sample_data["head"]
    hero_r = sample_data["hero_radius"]
    to_head = head - loc
    head_dist = to_head.length
    los_ignore = fx_ignore_names | hero_names
    max_los_dist = max(0.05, head_dist - max(0.15, hero_r * 0.55))

    los_ok = True
    los_obj = None
    if head_dist > 0.1:
        hit_c, _, _, dist_c, obj_c = raycast_filtered(scene, depsgraph, loc, to_head, max_los_dist, los_ignore)
        if hit_c:
            los_ok = False
            los_obj = obj_c.name if obj_c else "Occluder"
        else:
            # Check 4 small points around hero head (eyes/cheeks) so face isn't half-blocked
            right_v = to_head.cross(Vector((0, 0, 1)))
            if right_v.length < 1e-4:
                right_v = Vector((1, 0, 0))
            right_v.normalize()
            up_v = right_v.cross(to_head).normalized()
            off = hero_r * (0.30 if cam_spec["name"] == "Cam02" else 0.24)
            blocked_side = 0
            for dx, dy in ((off, 0), (-off, 0), (0, off), (0, -off)):
                pt = head + right_v * dx + up_v * dy
                ray_d = pt - loc
                h_s, _, _, _, o_s = raycast_filtered(scene, depsgraph, loc, ray_d, max(0.05, ray_d.length - hero_r * 0.45), los_ignore)
                if h_s:
                    blocked_side += 1
                    if los_obj is None:
                        los_obj = o_s.name if o_s else "Occluder"
            # Cam02 (face close-up) requires ALL 5 inner face rays clear; other cams allow at most 1 edge graze
            max_allowed_blocked = 0 if cam_spec["name"] == "Cam02" else 1
            if blocked_side > max_allowed_blocked:
                los_ok = False
            # Also check Hero_Root LOS for Cam02 so foreground prop doesn't cover lower face/chest
            if los_ok and cam_spec["name"] == "Cam02":
                to_root = sample_data["root"] - loc
                if to_root.length > 0.2:
                    h_r, _, _, _, o_r = raycast_filtered(scene, depsgraph, loc, to_root, max(0.05, to_root.length - hero_r * 0.55), los_ignore)
                    if h_r:
                        los_ok = False
                        los_obj = o_r.name if o_r else "Occluder"

    # 3. Framing & coverage check via world_to_camera_view
    head_uv = world_to_camera_view(scene, eval_cam, head)
    root_uv = world_to_camera_view(scene, eval_cam, sample_data["root"])
    corners = bbox_corners(sample_data["bmin"], sample_data["bmax"])
    us, vs = [], []
    any_behind = False
    for pt in corners:
        uv = world_to_camera_view(scene, eval_cam, pt)
        if uv.z <= 0.01:
            any_behind = True
        else:
            us.append(uv.x)
            vs.append(uv.y)
    if us and vs:
        min_u, max_u = min(us), max(us)
        min_v, max_v = min(vs), max(vs)
        w_frac = max_u - min_u
        h_frac = max_v - min_v
    else:
        min_u, max_u, min_v, max_v = -1.0, 2.0, -1.0, 2.0
        w_frac, h_frac = 0.0, 0.0

    size_frac = max(h_frac, w_frac * 0.85)
    m_u = cam_spec["head_margin_u"]
    m_v = cam_spec["head_margin_v"]
    head_in_frame = (
        head_uv.z > 0.05
        and m_u <= head_uv.x <= (1.0 - m_u)
        and m_v <= head_uv.y <= (1.0 - m_v)
    )
    root_in_frame = (
        root_uv.z > 0.05
        and 0.04 <= root_uv.x <= 0.96
        and 0.04 <= root_uv.y <= 0.96
    )
    size_ok = (cam_spec["size_min"] <= size_frac <= cam_spec["size_max"])
    not_cropped = (not any_behind) and (min_u >= -0.04 and max_u <= 1.04 and min_v >= -0.04 and max_v <= 1.04)
    if cam_spec["name"] == "Cam02":
        # Close-up allows lower feet/tentacle tips slightly near bottom edge as long as head is strictly framed
        not_cropped = (not any_behind) and (min_u >= -0.06 and max_u <= 1.06 and max_v <= 0.98)

    frame_ok = head_in_frame and root_in_frame and size_ok and not_cropped

    return {
        "ok": clr_ok and los_ok and frame_ok,
        "clr_ok": clr_ok,
        "los_ok": los_ok,
        "frame_ok": frame_ok,
        "head_in_frame": head_in_frame,
        "root_in_frame": root_in_frame,
        "size_ok": size_ok,
        "not_cropped": not_cropped,
        "min_clr": min_clr,
        "push_vec": push_vec,
        "clr_obj": worst_obj,
        "los_obj": los_obj,
        "head_uv": (head_uv.x, head_uv.y, head_uv.z),
        "root_uv": (root_uv.x, root_uv.y, root_uv.z),
        "h_frac": h_frac,
        "w_frac": w_frac,
        "size_frac": size_frac,
        "under_terrain": under_terrain,
        "floor_z": floor_z,
    }


def solve_single_frame_fix(
    scene, depsgraph, eval_cam,
    loc, tgt, lens,
    sample_data, cam_spec,
    min_clearance, hero_names, terrain_names, fx_ignore_names, ground_z_default,
    prev_loc=None,
    ceiling_z=None,
):
    """Find minimal displacement fix for a frame failing clearance, LOS, or framing."""
    cur_loc = loc.copy()
    cur_tgt = tgt.copy()
    cur_lens = float(lens)
    head = sample_data["head"]
    root = sample_data["root"]
    hero_ctr = (sample_data["bmin"] + sample_data["bmax"]) * 0.5

    st = evaluate_camera_frame(
        scene, depsgraph, eval_cam, cur_loc, cur_tgt, cur_lens,
        sample_data, cam_spec, min_clearance, hero_names, terrain_names, fx_ignore_names, ground_z_default
    )
    if st["ok"]:
        return cur_loc, cur_tgt, cur_lens, st

    # Step A: Immediate under-terrain / clearance push
    for _ in range(8):
        if st["clr_ok"]:
            break
        if st["under_terrain"]:
            cur_loc.z = max(cur_loc.z + 0.4, st["floor_z"] + min_clearance * 1.45)
        elif st["push_vec"].length > 1e-4:
            cur_loc += st["push_vec"].normalized() * (min_clearance * 0.85)
            cur_loc.z += min_clearance * 0.25
        else:
            cur_loc.z += min_clearance * 0.6
        st = evaluate_camera_frame(
            scene, depsgraph, eval_cam, cur_loc, cur_tgt, cur_lens,
            sample_data, cam_spec, min_clearance, hero_names, terrain_names, fx_ignore_names, ground_z_default
        )

    # Step B: Framing fix (target centering + distance/lens adjustment)
    for _ in range(14):
        if st["frame_ok"] and st["clr_ok"]:
            break
        if not st["head_in_frame"] or not st["root_in_frame"]:
            aim_pt = head.lerp(hero_ctr, 0.35 if cam_spec["name"] == "Cam02" else 0.5)
            cur_tgt = cur_tgt.lerp(aim_pt, 0.45)
        if not st["size_ok"] or not st["not_cropped"]:
            vec = cur_loc - cur_tgt
            dist = max(0.3, vec.length)
            vdir = vec.normalized()
            mid_size = 0.5 * (cam_spec["size_min"] + cam_spec["size_max"])
            if st["size_frac"] < cam_spec["size_min"] and st["size_frac"] > 0.005:
                ratio = clamp(st["size_frac"] / mid_size, 0.62, 0.92)
                new_dist = max(cam_spec["dist_min"], dist * ratio)
                cur_loc = cur_tgt + vdir * new_dist
                if cur_lens < cam_spec["lens_max"]:
                    cur_lens = min(cam_spec["lens_max"], cur_lens * 1.06)
            elif st["size_frac"] > cam_spec["size_max"] or not st["not_cropped"]:
                ratio = clamp(st["size_frac"] / mid_size, 1.10, 1.55) if st["size_frac"] > 0.05 else 1.25
                new_dist = min(cam_spec["dist_max"], dist * ratio)
                cur_loc = cur_tgt + vdir * new_dist
                if cur_lens > cam_spec["lens_min"]:
                    cur_lens = max(cam_spec["lens_min"], cur_lens * 0.94)
        # Keep above floor
        fl_z = compute_terrain_floor_z(scene, depsgraph, cur_loc.x, cur_loc.y, cur_loc.z, terrain_names, fx_ignore_names, ground_z_default)
        if cur_loc.z < fl_z + min_clearance * 1.2:
            cur_loc.z = fl_z + min_clearance * 1.2
        st = evaluate_camera_frame(
            scene, depsgraph, eval_cam, cur_loc, cur_tgt, cur_lens,
            sample_data, cam_spec, min_clearance, hero_names, terrain_names, fx_ignore_names, ground_z_default
        )

    # Step C: LOS obstacle avoidance via candidate ring search preserving camera role
    if not st["ok"]:
        vec0 = cur_loc - cur_tgt
        dist0 = max(0.5, vec0.length)
        horiz0 = Vector((vec0.x, vec0.y, 0.0))
        az0 = math.atan2(horiz0.y, horiz0.x) if horiz0.length > 1e-3 else 0.0
        elev0 = math.atan2(vec0.z, max(1e-3, horiz0.length))

        # Candidate deltas ordered by smallest perturbation first
        elev_lo = math.radians(cam_spec["elev_min_deg"])
        elev_hi = math.radians(cam_spec["elev_max_deg"])
        az_offsets = [0, 10, -10, 20, -20, 32, -32, 48, -48, 65, -65, 90, -90]
        elev_offsets = [0, 8, -5, 16, 24, -10] if cam_spec["name"] != "Cam04" else [0, 6, 12, -4, 18]
        dist_mults = [1.0, 0.85, 1.15, 0.72, 1.32]

        best_cand = (cur_loc, cur_tgt, cur_lens, st)
        best_cost = 1e9

        for dm in dist_mults:
            cand_dist = clamp(dist0 * dm, cam_spec["dist_min"], cam_spec["dist_max"])
            for de_deg in elev_offsets:
                cand_elev = clamp(elev0 + math.radians(de_deg), elev_lo, elev_hi)
                for da_deg in az_offsets:
                    cand_az = az0 + math.radians(da_deg)
                    # Build candidate position
                    ch = math.cos(cand_elev) * cand_dist
                    cz = math.sin(cand_elev) * cand_dist
                    cloc = cur_tgt + Vector((math.cos(cand_az) * ch, math.sin(cand_az) * ch, cz))
                    fl_z = compute_terrain_floor_z(scene, depsgraph, cloc.x, cloc.y, cloc.z, terrain_names, fx_ignore_names, ground_z_default)
                    if cloc.z < fl_z + min_clearance * 1.25:
                        cloc.z = fl_z + min_clearance * 1.25
                    if ceiling_z is not None and cloc.z > ceiling_z:
                        cloc.z = ceiling_z

                    # Aim slightly closer to hero if needed
                    ctgt = cur_tgt.lerp(head.lerp(hero_ctr, 0.4), 0.35)
                    cst = evaluate_camera_frame(
                        scene, depsgraph, eval_cam, cloc, ctgt, cur_lens,
                        sample_data, cam_spec, min_clearance, hero_names, terrain_names, fx_ignore_names, ground_z_default
                    )
                    # Reject candidates whose interpolated segment from prev_loc cuts through an obstacle!
                    mid_pen = 0.0
                    if cst["ok"] and prev_loc is not None and (cloc - prev_loc).length > 0.6:
                        mid_loc = prev_loc.lerp(cloc, 0.5)
                        to_h_mid = head - mid_loc
                        if to_h_mid.length > 0.2:
                            hm, _, _, _, _ = raycast_filtered(
                                scene, depsgraph, mid_loc, to_h_mid,
                                max(0.05, to_h_mid.length - sample_data["hero_radius"] * 0.5),
                                fx_ignore_names | hero_names,
                            )
                            if hm:
                                mid_pen = 25.0
                        # Also check straight path from prev_loc to cloc
                        seg = cloc - prev_loc
                        hs, _, _, _, _ = raycast_filtered(scene, depsgraph, prev_loc, seg, seg.length, fx_ignore_names)
                        if hs:
                            mid_pen += 30.0

                    cont_pen = (1.6 * (cloc - prev_loc).length) if prev_loc is not None else 0.0
                    cost = (cloc - loc).length + cont_pen + mid_pen + abs(da_deg) * 0.04 + abs(de_deg) * 0.05
                    if cst["ok"]:
                        if cost < best_cost:
                            best_cost = cost
                            best_cand = (cloc, ctgt, cur_lens, cst)
                        # Early exit on clean small move with unobstructed segment
                        if mid_pen == 0.0 and abs(da_deg) <= 15 and abs(de_deg) <= 8 and abs(dm - 1.0) <= 0.16 and cont_pen < 1.2:
                            return best_cand
            if best_cand[3]["ok"]:
                return best_cand

        # If still not ok (e.g. tight lens), try widening/tightening lens with best LOS candidate
        if not best_cand[3]["ok"]:
            for test_lens in (cam_spec["lens_min"], 0.5 * (cam_spec["lens_min"] + cam_spec["lens_max"]), cam_spec["lens_max"]):
                for da_deg in (0, 20, -20, 45, -45, 75, -75, 110, -110, 145, -145):
                    for cand_elev_deg in (
                        cam_spec["elev_pref_deg"],
                        min(cam_spec["elev_max_deg"], cam_spec["elev_pref_deg"] + 15.0),
                        max(cam_spec["elev_min_deg"], cam_spec["elev_pref_deg"] - 8.0),
                    ):
                        cand_elev = math.radians(cand_elev_deg)
                        cand_az = az0 + math.radians(da_deg)
                        # Analytical ideal distance for target size fraction
                        hero_h = max(0.3, sample_data["hero_height"])
                        target_frac = 0.5 * (cam_spec["size_min"] + cam_spec["size_max"])
                        sensor_h = 36.0 * (scene.render.resolution_y / max(1, scene.render.resolution_x))
                        ideal_d = (hero_h * test_lens) / max(1e-3, sensor_h * target_frac)
                        cand_dist = clamp(ideal_d, cam_spec["dist_min"], cam_spec["dist_max"])
                        ctgt = head.lerp(hero_ctr, 0.35 if cam_spec["name"] == "Cam02" else 0.5)
                        ch = math.cos(cand_elev) * cand_dist
                        cz = math.sin(cand_elev) * cand_dist
                        cloc = ctgt + Vector((math.cos(cand_az) * ch, math.sin(cand_az) * ch, cz))
                        fl_z = compute_terrain_floor_z(scene, depsgraph, cloc.x, cloc.y, cloc.z, terrain_names, fx_ignore_names, ground_z_default)
                        if cloc.z < fl_z + min_clearance * 1.3:
                            cloc.z = fl_z + min_clearance * 1.3
                        cst = evaluate_camera_frame(
                            scene, depsgraph, eval_cam, cloc, ctgt, test_lens,
                            sample_data, cam_spec, min_clearance, hero_names, terrain_names, fx_ignore_names, ground_z_default
                        )
                        if cst["ok"]:
                            return cloc, ctgt, test_lens, cst
        return best_cand

    return cur_loc, cur_tgt, cur_lens, st


def main():
    t_start = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if not argv:
        raise SystemExit("Usage: blender -b animated_master.blend -P auto_plan_dynamic_cam.py -- <scene_dir> [--qa-report <path>] [--override-json <path>]")

    scene_dir = Path(argv[0]).resolve()
    qa_report_path = None
    override_path = None
    i = 1
    while i < len(argv):
        if argv[i] == "--qa-report" and i + 1 < len(argv):
            qa_report_path = Path(argv[i + 1])
            i += 2
        elif argv[i] == "--override-json" and i + 1 < len(argv):
            override_path = Path(argv[i + 1])
            i += 2
        else:
            i += 1
    if qa_report_path is None and (scene_dir / "qa_report.json").is_file():
        qa_report_path = scene_dir / "qa_report.json"

    scene = bpy.context.scene
    scene_id = scene_dir.name

    # Read optional scene_bible.json & stage_meta.json for extra context
    bible = {}
    bible_path = scene_dir / "scene_bible.json"
    if bible_path.is_file():
        try:
            bible = json.loads(bible_path.read_text(encoding="utf-8-sig"))
        except Exception:
            bible = {}

    stage_meta = {}
    meta_path = scene_dir / "stage_meta.json"
    if meta_path.is_file():
        try:
            stage_meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
        except Exception:
            stage_meta = {}
    ceiling_z = None
    if isinstance(stage_meta.get("overhead_water_z"), (int, float)):
        ceiling_z = float(stage_meta["overhead_water_z"]) - 1.5
    elif bible.get("stage_bounds", {}).get("camera_corridor", {}).get("clear_height_range_m"):
        rng = bible["stage_bounds"]["camera_corridor"]["clear_height_range_m"]
        if isinstance(rng, list) and len(rng) == 2:
            ceiling_z = float(rng[1])

    frame_start = int(scene.frame_start)
    frame_end = int(scene.frame_end)
    fps = int(scene.render.fps) if scene.render.fps > 0 else 60
    if bible.get("timeline"):
        frame_start = int(bible["timeline"].get("frame_start", frame_start))
        frame_end = int(bible["timeline"].get("frame_end", frame_end))
        fps = int(bible["timeline"].get("fps", fps))

    # Normalize to standard 16:9 HD delivery resolution (1280x720 or 1920x1080)
    res_x = int(scene.render.resolution_x)
    res_y = int(scene.render.resolution_y)
    if (res_x, res_y) not in ((1280, 720), (1920, 1080)):
        res_x, res_y = (1920, 1080) if res_x >= 1600 else (1280, 720)
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100

    # Discover target Empties
    obj_hero_root = find_target_object(scene, "Target_Hero_Root", ("hero_root", "hero_anchor"))
    obj_hero_head = find_target_object(scene, "Target_Hero_Head", ("hero_head", "head_target"))
    obj_hero_look = find_target_object(scene, "Target_Hero_LookDir", ("hero_lookdir", "look_dir", "lookdir"))
    obj_interact = find_target_object(scene, "Target_Interact", ("interact", "prop_target"))
    obj_climax = find_target_object(scene, "Target_Climax", ("climax", "fx_target"))

    targets_found = {
        "Target_Hero_Root": obj_hero_root.name if obj_hero_root else None,
        "Target_Hero_Head": obj_hero_head.name if obj_hero_head else None,
        "Target_Hero_LookDir": obj_hero_look.name if obj_hero_look else None,
        "Target_Interact": obj_interact.name if obj_interact else None,
        "Target_Climax": obj_climax.name if obj_climax else None,
    }
    print(f"[PLAN] Scene={scene_id} Frames={frame_start}..{frame_end} @{fps}fps Res={res_x}x{res_y}", flush=True)
    print(f"[PLAN] Targets found: {targets_found}", flush=True)

    # Check existing camera direction as preference hint
    orig_cam_dir = None
    if scene.camera is not None:
        scene.frame_set(frame_start)
        cam_p = scene.camera.matrix_world.translation
        ref_p = obj_hero_root.matrix_world.translation if obj_hero_root else Vector((0, 0, 0))
        d0 = Vector((cam_p.x - ref_p.x, cam_p.y - ref_p.y, 0.0))
        if d0.length > 0.5:
            orig_cam_dir = d0.normalized()

    # Classify scene geometry
    scene.frame_set(frame_start)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hero_names, terrain_names, fx_ignore_names = classify_scene_objects(scene, depsgraph, obj_hero_root)
    print(f"[PLAN] Classified: hero_meshes={len(hero_names)}, terrain_meshes={len(terrain_names)}, fx_ignored={len(fx_ignore_names)}", flush=True)

    bible_hero_h = float(bible.get("hero_spec", {}).get("proportions", {}).get("total_height_m", 1.2))
    ground_z_default = float(bible.get("stage_bounds", {}).get("performance_zone", {}).get("ground_z", 0.0))

    # Build sample frame list (every 15 frames + start + end + all 6 S5 beat frames!)
    sample_step = 15
    span = max(1, frame_end - frame_start)
    if span < 60:
        sample_step = max(2, span // 12)
    six_beat_frames = {
        int(clamp(round(frame_start + 0.5 * fps), frame_start, frame_end)),
        int(clamp(round(frame_start + 0.20 * span), frame_start, frame_end)),
        int(clamp(round(frame_start + 0.40 * span), frame_start, frame_end)),
        int(clamp(round(frame_start + 0.60 * span), frame_start, frame_end)),
        int(clamp(round(frame_start + 0.80 * span), frame_start, frame_end)),
        int(clamp(round(frame_end - 0.8 * fps), frame_start, frame_end)),
    }
    sample_frames = sorted(set(range(frame_start, frame_end + 1, sample_step)) | {frame_start, frame_end} | six_beat_frames)
    n_samples = len(sample_frames)

    # Sample targets & hero bounding box across entire timeline
    samples = []
    for f in sample_frames:
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()

        if obj_hero_root is not None:
            rpos = obj_hero_root.evaluated_get(dg).matrix_world.translation.copy()
        else:
            rpos = Vector((0.0, 0.0, ground_z_default + bible_hero_h * 0.5))

        bmin, bmax = eval_hero_bbox(scene, dg, hero_names, rpos, default_height=bible_hero_h)
        h_dims = bmax - bmin
        hero_h = clamp(h_dims.z, 0.35, 6.0)
        hero_r = clamp(h_dims.length * 0.5, 0.25, 4.5)

        if obj_hero_head is not None:
            hpos = obj_hero_head.evaluated_get(dg).matrix_world.translation.copy()
        else:
            hpos = Vector(((bmin.x + bmax.x) * 0.5, (bmin.y + bmax.y) * 0.5, bmin.z + hero_h * 0.72))

        # LookDir detection (handles both offset Empty and rotated co-located Empty)
        if obj_hero_look is not None:
            ev_look = obj_hero_look.evaluated_get(dg)
            lpos = ev_look.matrix_world.translation.copy()
            diff = lpos - hpos
            if diff.length > 0.08:
                ldir = Vector((diff.x, diff.y, 0.0))
            else:
                # Rotated empty: Blender front is usually -Y or +Y; test -Y first
                ldir_raw = ev_look.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))
                ldir = Vector((ldir_raw.x, ldir_raw.y, 0.0))
            if ldir.length > 1e-4:
                ldir.normalize()
            else:
                ldir = Vector((0.0, -1.0, 0.0))
        else:
            ldir = Vector((0.0, -1.0, 0.0))

        if obj_interact is not None:
            ipos = obj_interact.evaluated_get(dg).matrix_world.translation.copy()
        else:
            ipos = rpos.copy()

        if obj_climax is not None:
            cpos = obj_climax.evaluated_get(dg).matrix_world.translation.copy()
        else:
            cpos = rpos.lerp(ipos, 0.5)

        samples.append({
            "frame": f,
            "t": (f - frame_start) / float(span),
            "root": rpos,
            "head": hpos,
            "look_dir": ldir,
            "interact": ipos,
            "climax": cpos,
            "bmin": bmin,
            "bmax": bmax,
            "hero_height": hero_h,
            "hero_radius": hero_r,
        })

    # If no explicit LookDir Empty existed, infer smooth heading from velocity / interact
    if obj_hero_look is None:
        inferred = []
        for idx, s in enumerate(samples):
            j0 = max(0, idx - 1)
            j1 = min(n_samples - 1, idx + 1)
            vel = samples[j1]["root"] - samples[j0]["root"]
            vh = Vector((vel.x, vel.y, 0.0))
            if vh.length > 0.15:
                inferred.append(vh.normalized())
            else:
                to_int = samples[idx]["interact"] - samples[idx]["root"]
                th = Vector((to_int.x, to_int.y, 0.0))
                inferred.append(th.normalized() if th.length > 0.15 else Vector((0.0, -1.0, 0.0)))
        for s, d in zip(samples, inferred):
            s["look_dir"] = d

    # Smooth target trajectories for cinematic damping
    raw_roots = [s["root"] for s in samples]
    raw_heads = [s["head"] for s in samples]
    raw_looks = [s["look_dir"] for s in samples]
    raw_interacts = [s["interact"] for s in samples]
    raw_climaxes = [s["climax"] for s in samples]

    smooth_roots = smooth_vec_series(raw_roots, radius=4, passes=2)
    smooth_heads = smooth_vec_series(raw_heads, radius=1, passes=1)
    smooth_looks = smooth_dir_series(raw_looks, radius=3, passes=2)
    smooth_interacts = smooth_vec_series(raw_interacts, radius=4, passes=2)
    smooth_climaxes = smooth_vec_series(raw_climaxes, radius=5, passes=2)

    avg_hero_h = sum(s["hero_height"] for s in samples) / n_samples
    avg_hero_r = sum(s["hero_radius"] for s in samples) / n_samples
    all_pts = raw_roots + raw_interacts + raw_climaxes
    stage_min = Vector((min(p.x for p in all_pts), min(p.y for p in all_pts), min(p.z for p in all_pts)))
    stage_max = Vector((max(p.x for p in all_pts), max(p.y for p in all_pts), max(p.z for p in all_pts)))
    stage_center = (stage_min + stage_max) * 0.5
    action_span = max((stage_max - stage_min).length, avg_hero_h * 3.5)

    # Safety clearance scaled to scene
    min_clearance = clamp(avg_hero_r * 0.38, 0.25, 0.60)
    print(f"[PLAN] avg_hero_h={avg_hero_h:.2f}m avg_hero_r={avg_hero_r:.2f}m action_span={action_span:.2f}m min_clearance={min_clearance:.2f}m", flush=True)

    # Determine dominant open observation azimuth
    avg_look = sum(smooth_looks, Vector((0, 0, 0)))
    if avg_look.length > 1e-3:
        prefer_dir = Vector((avg_look.x, avg_look.y, 0.0)).normalized()
    elif orig_cam_dir is not None:
        prefer_dir = orig_cam_dir
    else:
        prefer_dir = Vector((0.0, -1.0, 0.0))
    prefer_az = math.atan2(prefer_dir.y, prefer_dir.x)

    mid_frame = sample_frames[n_samples // 2]
    scene.frame_set(mid_frame)
    dg_mid = bpy.context.evaluated_depsgraph_get()
    base_az = probe_best_open_azimuth(
        scene, dg_mid, samples[n_samples // 2]["head"],
        radius=clamp(avg_hero_h * 5.0, 4.5, 11.0),
        z_offset=avg_hero_h * 1.2,
        prefer_az=prefer_az,
        ignore_names=fx_ignore_names | hero_names,
    )
    print(f"[PLAN] Dominant open observation azimuth={math.degrees(base_az):.1f} deg (preferred={math.degrees(prefer_az):.1f} deg)", flush=True)

    # Parse QA rework hints + optional explicit override file
    qa_hints = parse_qa_rework_hints(qa_report_path)
    if override_path and override_path.is_file():
        try:
            ov = json.loads(override_path.read_text(encoding="utf-8-sig"))
            for cname, cfg in ov.items():
                if cname in qa_hints and isinstance(cfg, dict):
                    qa_hints[cname].update(cfg)
        except Exception as e:
            print(f"[PLAN] Warning: failed to read override JSON: {e}", flush=True)

    # Analytical distance helper: dist = hero_h * lens / (sensor_h * desired_frac)
    sensor_h = 36.0 * (res_y / float(res_x))

    def ideal_dist_for(hero_h, lens, frac):
        return (hero_h * lens) / max(1e-3, sensor_h * frac)

    # Define 4 strictly differentiated camera specifications
    cam_specs = [
        {
            "name": "Cam01",
            "role": "Master Narrative Medium-Wide (Top-Left)",
            "lens_min": 35.0, "lens_max": 50.0, "lens_start": 40.0, "lens_end": 44.0,
            "elev_min_deg": 10.0, "elev_max_deg": 30.0, "elev_pref_deg": 20.0,
            "size_min": 0.16, "size_max": 0.60, "size_target": 0.32,
            "head_margin_u": 0.10, "head_margin_v": 0.12,
            "dist_min": max(2.2, avg_hero_h * 2.0), "dist_max": max(15.0, action_span * 1.6),
            "use_dof": True, "fstop": 5.0,
        },
        {
            "name": "Cam02",
            "role": "Front-Face Emotional Close-Up (Top-Right)",
            "lens_min": 65.0, "lens_max": 88.0, "lens_start": 66.0, "lens_end": 72.0,
            "elev_min_deg": -2.0, "elev_max_deg": 18.0, "elev_pref_deg": 6.0,
            "size_min": 0.28, "size_max": 0.66, "size_target": 0.48,
            "head_margin_u": 0.20, "head_margin_v": 0.20,
            "dist_min": max(1.5, avg_hero_h * 1.5), "dist_max": max(9.5, ideal_dist_for(max(avg_hero_h, avg_hero_r * 1.25), 76.0, 0.34)),
            "use_dof": True, "fstop": 2.2,
        },
        {
            "name": "Cam03",
            "role": "High Bird-Eye Global Overview (Bottom-Left)",
            "lens_min": 24.0, "lens_max": 35.0, "lens_start": 32.0, "lens_end": 28.0,
            "elev_min_deg": 45.0, "elev_max_deg": 75.0, "elev_pref_deg": 58.0,
            "size_min": 0.14, "size_max": 0.50, "size_target": 0.24,
            "head_margin_u": 0.10, "head_margin_v": 0.10,
            "dist_min": max(3.5, avg_hero_h * 3.0), "dist_max": max(18.0, action_span * 1.9, ideal_dist_for(max(avg_hero_h, avg_hero_r * 1.3), 32.0, 0.16)),
            "use_dof": True, "fstop": 8.0,
        },
        {
            "name": "Cam04",
            "role": "Low-Angle Immersive Heroic Follow (Bottom-Right)",
            "lens_min": 28.0, "lens_max": 42.0, "lens_start": 32.0, "lens_end": 29.0,
            "elev_min_deg": -26.0, "elev_max_deg": 12.0, "elev_pref_deg": -6.0,
            "size_min": 0.18, "size_max": 0.65, "size_target": 0.40,
            "head_margin_u": 0.12, "head_margin_v": 0.14,
            "dist_min": max(1.6, avg_hero_h * 1.5), "dist_max": max(10.0, ideal_dist_for(max(avg_hero_h, avg_hero_r * 1.3), 36.0, 0.22)),
            "use_dof": True, "fstop": 2.8,
        },
    ]

    # Create temporary evaluation camera
    eval_cam_data = bpy.data.cameras.new("_TempEvalCam")
    eval_cam_data.sensor_width = 36.0
    eval_cam_data.clip_start = 0.05
    eval_cam_data.clip_end = 500.0
    eval_cam = bpy.data.objects.new("_TempEvalCam", eval_cam_data)
    scene.collection.objects.link(eval_cam)
    eval_cam.rotation_mode = "QUATERNION"

    # Build initial nominal trajectories for each camera
    cam_trajs = {}
    for spec in cam_specs:
        cname = spec["name"]
        hint = qa_hints[cname]
        az_shift = math.radians(hint.get("az_shift_deg", 0.0))
        elev_shift = math.radians(hint.get("elev_shift_deg", 0.0))
        dist_scale = float(hint.get("dist_scale", 1.0))
        lens_scale = float(hint.get("lens_scale", 1.0))
        flip_sign = -1.0 if hint.get("flip_side", False) else 1.0

        locs, tgts, lenses = [], [], []
        for idx, s in enumerate(samples):
            t = s["t"]
            # Gentle smoothstep for beat progression
            climax_w = clamp((t - 0.55) / 0.35, 0.0, 1.0)
            climax_w = climax_w * climax_w * (3.0 - 2.0 * climax_w)

            sr = smooth_roots[idx]
            sh = smooth_heads[idx]
            si = smooth_interacts[idx]
            sc = smooth_climaxes[idx]
            ld = smooth_looks[idx]
            look_az = math.atan2(ld.y, ld.x)

            lens_val = clamp((spec["lens_start"] * (1.0 - t) + spec["lens_end"] * t) * lens_scale, spec["lens_min"], spec["lens_max"])
            base_d = ideal_dist_for(s["hero_height"], lens_val, spec["size_target"]) * dist_scale
            base_d = clamp(base_d, spec["dist_min"], spec["dist_max"])

            if cname == "Cam01":
                # Main narrative side: smooth elevated arc from -24 deg to +18 deg around base_az
                tgt = sr.lerp(si, 0.25).lerp(sc, 0.18 * climax_w)
                hero_mid = sr.lerp(sh, 0.45)
                if (tgt - hero_mid).length > base_d * 0.20:
                    tgt = hero_mid + (tgt - hero_mid).normalized() * (base_d * 0.20)
                az = base_az + flip_sign * math.radians(-24.0 + 42.0 * t) + az_shift
                elev = clamp(math.radians(18.0 + 6.0 * climax_w) + elev_shift, math.radians(spec["elev_min_deg"]), math.radians(spec["elev_max_deg"]))
                d = base_d
            elif cname == "Cam02":
                # Front-face close-up: tight 18-28 deg offset from Hero_LookDir inside clear performance zone
                tgt = sh.lerp(sr, 0.08)
                face_off = flip_sign * math.radians(20.0 + 6.0 * math.sin(t * math.pi))
                az = look_az + face_off + az_shift
                elev = clamp(math.radians(5.0 + 3.0 * math.sin(t * math.pi)) + elev_shift, math.radians(spec["elev_min_deg"]), math.radians(spec["elev_max_deg"]))
                d = base_d
            elif cname == "Cam03":
                # High Bird's-Eye 45-75 deg downward pitch, hero clearly readable + macro stage
                tgt = sr.lerp(si, 0.18).lerp(sc, 0.25 * climax_w)
                hero_mid = sr.lerp(sh, 0.3)
                if (tgt - hero_mid).length > base_d * 0.22:
                    tgt = hero_mid + (tgt - hero_mid).normalized() * (base_d * 0.22)
                az = base_az + flip_sign * math.radians(52.0 - 86.0 * t) + az_shift
                elev = clamp(math.radians(56.0 + 7.0 * climax_w) + elev_shift, math.radians(spec["elev_min_deg"]), math.radians(spec["elev_max_deg"]))
                d = base_d
            else:  # Cam04
                # Low-angle heroic front-3/4 opposite flank (anchored to look_az so hero's face is always visible!)
                tgt = sh.lerp(sr, 0.30) + Vector((0.0, 0.0, s["hero_height"] * (0.04 + 0.10 * climax_w)))
                az = look_az - flip_sign * math.radians(56.0 - 18.0 * t) + az_shift
                elev = clamp(math.radians(-8.0 + 4.0 * (1.0 - climax_w)) + elev_shift, math.radians(spec["elev_min_deg"]), math.radians(spec["elev_max_deg"]))
                d = base_d

            ch = math.cos(elev) * d
            cz = math.sin(elev) * d
            loc = tgt + Vector((math.cos(az) * ch, math.sin(az) * ch, cz))
            if ceiling_z is not None and loc.z > ceiling_z:
                loc.z = ceiling_z
            locs.append(loc)
            tgts.append(tgt)
            lenses.append(lens_val)

        # Initial temporal smooth
        locs = smooth_vec_series(locs, radius=4, passes=2)
        tgts = smooth_vec_series(tgts, radius=3, passes=2)
        lenses = smooth_scalar_series(lenses, radius=4, passes=2)
        cam_trajs[cname] = {"spec": spec, "locs": locs, "tgts": tgts, "lenses": lenses}

    # Iterative Full-Timeline Validation + Local Avoidance + Temporal Smoothing
    max_rounds = 6
    final_evals = {}
    for spec in cam_specs:
        cname = spec["name"]
        locs = cam_trajs[cname]["locs"]
        tgts = cam_trajs[cname]["tgts"]
        lenses = cam_trajs[cname]["lenses"]

        for rd in range(max_rounds):
            fail_count = 0
            round_evals = []
            deltas = [Vector((0.0, 0.0, 0.0)) for _ in range(n_samples)]
            for idx, s in enumerate(samples):
                scene.frame_set(s["frame"])
                dg = bpy.context.evaluated_depsgraph_get()
                prev_l = locs[idx - 1] if idx > 0 else None
                old_l = locs[idx].copy()
                nl, nt, nlen, st = solve_single_frame_fix(
                    scene, dg, eval_cam,
                    locs[idx], tgts[idx], lenses[idx],
                    s, spec,
                    min_clearance, hero_names, terrain_names, fx_ignore_names, ground_z_default,
                    prev_loc=prev_l,
                    ceiling_z=ceiling_z,
                )
                deltas[idx] = nl - old_l
                locs[idx] = nl
                tgts[idx] = nt
                lenses[idx] = nlen
                round_evals.append(st)
                if not st["ok"]:
                    fail_count += 1

            # Propagate obstacle-avoidance offsets smoothly to neighboring frames before smoothing
            if rd < max_rounds - 2:
                prop = [Vector((0.0, 0.0, 0.0)) for _ in range(n_samples)]
                for idx in range(n_samples):
                    if deltas[idx].length > 0.25:
                        for k in (-3, -2, -1, 1, 2, 3):
                            j = idx + k
                            if 0 <= j < n_samples and deltas[j].length < 0.05:
                                w = 0.55 * math.exp(-0.5 * (k / 1.8) ** 2)
                                prop[j] += deltas[idx] * w
                for j in range(n_samples):
                    if prop[j].length > 1e-4:
                        locs[j] = locs[j] + prop[j]

            # Apply progressively gentler smoothing so fixes stay valid & motion stays silky smooth
            if rd < max_rounds - 1:
                sm_rad = max(1, 3 - rd // 2)
                sm_locs = smooth_vec_series(locs, radius=sm_rad, passes=1)
                sm_tgts = smooth_vec_series(tgts, radius=sm_rad, passes=1)
                sm_lenses = smooth_scalar_series(lenses, radius=sm_rad, passes=1)
                # Re-verify smoothed trajectory; only accept smoothed point if valid or if we'll fix next round
                all_ok_after_smooth = True
                verified_evals = []
                for idx, s in enumerate(samples):
                    scene.frame_set(s["frame"])
                    dg = bpy.context.evaluated_depsgraph_get()
                    st_sm = evaluate_camera_frame(
                        scene, dg, eval_cam,
                        sm_locs[idx], sm_tgts[idx], sm_lenses[idx],
                        s, spec,
                        min_clearance, hero_names, terrain_names, fx_ignore_names, ground_z_default,
                    )
                    if st_sm["ok"]:
                        locs[idx] = sm_locs[idx]
                        tgts[idx] = sm_tgts[idx]
                        lenses[idx] = sm_lenses[idx]
                        verified_evals.append(st_sm)
                    else:
                        all_ok_after_smooth = False
                        # Keep pre-smooth if pre-smooth was ok, else adopt partial blend to converge
                        if round_evals[idx]["ok"]:
                            verified_evals.append(round_evals[idx])
                        else:
                            locs[idx] = locs[idx].lerp(sm_locs[idx], 0.35)
                            tgts[idx] = tgts[idx].lerp(sm_tgts[idx], 0.35)
                            lenses[idx] = lenses[idx] * 0.65 + sm_lenses[idx] * 0.35
                            verified_evals.append(st_sm)
                final_evals[cname] = verified_evals
                if all_ok_after_smooth:
                    print(f"[PLAN] {cname}: converged cleanly on round {rd + 1} (0 issues)", flush=True)
                    break
            else:
                final_evals[cname] = round_evals
                print(f"[PLAN] {cname}: final round {rd + 1} remaining fails={fail_count}", flush=True)

        cam_trajs[cname]["locs"] = locs
        cam_trajs[cname]["tgts"] = tgts
        cam_trajs[cname]["lenses"] = lenses

    # Final strict validation pass across all 4 cameras & all sample frames
    issues = []
    summary = {}
    for spec in cam_specs:
        cname = spec["name"]
        locs = cam_trajs[cname]["locs"]
        tgts = cam_trajs[cname]["tgts"]
        lenses = cam_trajs[cname]["lenses"]

        worst_clr = 999.0
        los_ok_n = 0
        frame_ok_n = 0
        h_min, h_max = 9.0, 0.0
        elev_min, elev_max = 90.0, -90.0
        max_jump = 0.0

        for idx, s in enumerate(samples):
            scene.frame_set(s["frame"])
            dg = bpy.context.evaluated_depsgraph_get()
            st = evaluate_camera_frame(
                scene, dg, eval_cam,
                locs[idx], tgts[idx], lenses[idx],
                s, spec,
                min_clearance, hero_names, terrain_names, fx_ignore_names, ground_z_default,
            )
            worst_clr = min(worst_clr, st["min_clr"])
            if st["los_ok"]:
                los_ok_n += 1
            if st["frame_ok"]:
                frame_ok_n += 1
            h_min = min(h_min, st["size_frac"])
            h_max = max(h_max, st["size_frac"])

            v = locs[idx] - tgts[idx]
            el_deg = math.degrees(math.atan2(v.z, max(1e-4, math.hypot(v.x, v.y))))
            elev_min = min(elev_min, el_deg)
            elev_max = max(elev_max, el_deg)
            if idx > 0:
                jump = (locs[idx] - locs[idx - 1]).length
                max_jump = max(max_jump, jump)

            if not st["clr_ok"]:
                issues.append({
                    "cam": cname, "frame": s["frame"], "type": "clearance",
                    "detail": f"min_clr={st['min_clr']:.3f}m < {min_clearance:.3f}m near {st['clr_obj']} (under_terrain={st['under_terrain']})",
                })
            if not st["los_ok"]:
                issues.append({
                    "cam": cname, "frame": s["frame"], "type": "los_occlusion",
                    "detail": f"Hero head occluded by {st['los_obj']}",
                })
            if not st["frame_ok"]:
                issues.append({
                    "cam": cname, "frame": s["frame"], "type": "framing",
                    "detail": f"head_uv=({st['head_uv'][0]:.2f},{st['head_uv'][1]:.2f}) size={st['size_frac']:.2f} allowed=[{spec['size_min']},{spec['size_max']}] cropped={not st['not_cropped']}",
                })

        summary[cname] = {
            "role": spec["role"],
            "min_clearance_m": round(worst_clr, 3),
            "los_pass_rate": round(los_ok_n / n_samples, 4),
            "framing_pass_rate": round(frame_ok_n / n_samples, 4),
            "hero_size_range": [round(h_min, 3), round(h_max, 3)],
            "lens_range_mm": [round(min(lenses), 1), round(max(lenses), 1)],
            "elevation_range_deg": [round(elev_min, 1), round(elev_max, 1)],
            "max_step_move_m": round(max_jump, 3),
        }

    # Check pairwise camera differentiation (confirm 4 cameras are distinctly separated)
    diff_report = {}
    cam_names = [s["name"] for s in cam_specs]
    for i in range(4):
        for j in range(i + 1, 4):
            ci, cj = cam_names[i], cam_names[j]
            ang_sum = 0.0
            for idx in range(n_samples):
                vi = (cam_trajs[ci]["locs"][idx] - cam_trajs[ci]["tgts"][idx]).normalized()
                vj = (cam_trajs[cj]["locs"][idx] - cam_trajs[cj]["tgts"][idx]).normalized()
                ang = math.degrees(math.acos(clamp(vi.dot(vj), -1.0, 1.0)))
                ang_sum += ang
            avg_ang = ang_sum / n_samples
            diff_report[f"{ci}_vs_{cj}_avg_angle_deg"] = round(avg_ang, 1)

    # Remove temporary eval camera
    bpy.data.objects.remove(eval_cam, do_unlink=True)
    bpy.data.cameras.remove(eval_cam_data)

    # Build cam_plan.json
    plan_cameras = []
    for spec in cam_specs:
        cname = spec["name"]
        locs = cam_trajs[cname]["locs"]
        tgts = cam_trajs[cname]["tgts"]
        lenses = cam_trajs[cname]["lenses"]
        kfs = []
        for idx, s in enumerate(samples):
            focus_pt = s["head"] if cname == "Cam02" else tgts[idx]
            focus_d = max(0.2, (focus_pt - locs[idx]).length)
            kfs.append({
                "frame": int(s["frame"]),
                "location": [round(locs[idx].x, 4), round(locs[idx].y, 4), round(locs[idx].z, 4)],
                "target": [round(tgts[idx].x, 4), round(tgts[idx].y, 4), round(tgts[idx].z, 4)],
                "lens": round(float(lenses[idx]), 2),
                "focus_distance": round(float(focus_d), 4),
                "fstop": round(float(spec["fstop"]), 2),
                "roll_deg": 0.0,
            })
        plan_cameras.append({
            "name": cname,
            "role": spec["role"],
            "use_dof": bool(spec["use_dof"]),
            "fstop": float(spec["fstop"]),
            "keyframes": kfs,
        })

    cam_plan = {
        "scene_id": scene_id,
        "frame_start": frame_start,
        "frame_end": frame_end,
        "fps": fps,
        "resolution": [res_x, res_y],
        "sample_step": sample_step,
        "min_clearance_m": round(min_clearance, 3),
        "targets_found": targets_found,
        "cameras": plan_cameras,
    }
    plan_out = scene_dir / "cam_plan.json"
    plan_out.write_text(json.dumps(cam_plan, ensure_ascii=False, indent=2), encoding="utf-8")

    cam_validation = {
        "scene_id": scene_id,
        "frame_start": frame_start,
        "frame_end": frame_end,
        "sample_step": sample_step,
        "checked_frames": n_samples,
        "min_clearance_m": round(min_clearance, 3),
        "camera_issues": len(issues),
        "issues": issues,
        "summary": summary,
        "differentiation_check": diff_report,
        "elapsed_sec": round(time.time() - t_start, 2),
    }
    val_out = scene_dir / "cam_validation.json"
    val_out.write_text(json.dumps(cam_validation, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[PLAN] Done in {time.time() - t_start:.1f}s | camera_issues={len(issues)} -> {plan_out}", flush=True)
    for cname, st in summary.items():
        print(f"  {cname}: clr>={st['min_clearance_m']}m los={st['los_pass_rate']*100:.0f}% frame={st['framing_pass_rate']*100:.0f}% size={st['hero_size_range']} lens={st['lens_range_mm']} elev={st['elevation_range_deg']}", flush=True)
    if issues:
        print(f"[PLAN] Sample issues (first 5): {issues[:5]}", flush=True)
        sys.exit(2)


if __name__ == "__main__":
    main()
