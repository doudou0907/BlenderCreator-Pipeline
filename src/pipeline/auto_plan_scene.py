"""Geometry-aware, live ray-cast-validated 4-variant 45s single-take (0-cut) cinematography auto-planner for Blender scenes.

Runs inside Blender:
    blender -b scene.blend -P tools/auto_plan_scene.py -- <folder_id> <scene_name> <plan_out.json>

Design principles:
- Works in the original HeroCamera's natural basis (horizontal right/forward + world up) and scales
  automatically to cm-scale or meter-scale scenes.
- 45 seconds (1..1080 frames @ 24fps), strictly SINGLE-TAKE / ZERO CUTS per variant (Cam01..Cam04).
- Generates 4 deeply differentiated 45s continuous camera choreographies (each 7 smooth Hermite beats):
    * Cam01: Classic wide establishing -> push-in craftsmanship macro sweep -> low regal hero pullback
    * Cam02: High right-wing architectural crane -> upper hero macro -> telephoto Vertigo dolly-zoom finale
    * Cam03: Low heroic facade orbit -> rising high-angle overhead inspection -> high right crane descent
    * Cam04: Far-left chiaroscuro establishing -> crown-to-base descending macro -> dramatic high-to-low orbit
- Live in-Blender ray-cast solver verifies & auto-refines every beat AND adjacent midpoints for:
  * 100% set coverage (or >= min_set_coverage)
  * Clearance >= min_clearance from all meshes
  * Clean hero framing on establishing/ending beats & unobstructed line-of-sight on close beats
"""

import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Quaternion, Vector


_CLEARANCE_DIRS = [
    Vector((1, 0, 0)), Vector((-1, 0, 0)),
    Vector((0, 1, 0)), Vector((0, -1, 0)),
    Vector((0, 0, 1)), Vector((0, 0, -1)),
    Vector((1, 1, 1)).normalized(), Vector((-1, 1, 1)).normalized(),
    Vector((1, -1, 1)).normalized(), Vector((-1, -1, 1)).normalized(),
    Vector((1, 1, -1)).normalized(), Vector((-1, 1, -1)).normalized(),
    Vector((1, -1, -1)).normalized(), Vector((-1, -1, -1)).normalized(),
]

_BG_KEYWORDS = (
    "wall", "wainscot", "dado", "bench", "slab", "desk", "table", "floor",
    "ceiling", "backdrop", "plaster", "molding", "panel", "parlor", "counter",
    "baseboard", "skirting", "room", "ground", "curtain", "window", "beam",
    "plank", "tile", "bricks", "brick", "slate", "limestone", "studio",
)


def world_bbox(obj, depsgraph):
    ev = obj.evaluated_get(depsgraph)
    pts = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    bmin = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    bmax = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return bmin, bmax, (bmin + bmax) * 0.5, bmax - bmin


def merge_bboxes(items):
    bmin = Vector((min(x[0].x for x in items), min(x[0].y for x in items), min(x[0].z for x in items)))
    bmax = Vector((max(x[1].x for x in items), max(x[1].y for x in items), max(x[1].z for x in items)))
    return bmin, bmax, (bmin + bmax) * 0.5, bmax - bmin


def is_visible_mesh(obj):
    if obj.type != "MESH" or obj.hide_render or obj.hide_viewport:
        return False
    if len(obj.data.vertices) == 0:
        return False
    return True


def is_bg_name(name):
    low = name.lower()
    if any(k in low for k in ("poster", "frame", "rack", "board", "plaque", "shelf", "shade", "lamp", "light", "clock", "mirror")):
        return False
    return any(k in low for k in _BG_KEYWORDS)


def sanitize_name(s, max_len=24):
    clean = re.sub(r"[^A-Za-z0-9]+", "", s)
    return (clean or "Prop")[:max_len]


def _check_ray_stage(hit_loc, hit_normal, ray_dir, hit_obj, stage_guard):
    """Return True iff a ray hit is strictly inside the valid visible interior set (no void, no exposed rim, no wall backface)."""
    if hit_obj is None:
        return False
    if not stage_guard:
        return True

    hname = hit_obj.name
    rh = stage_guard.get("_right_h")
    fh = stage_guard.get("_fwd_h")
    bench_name = stage_guard.get("bench_name")
    w_info = stage_guard.get("wall_spans", {}).get(hname)

    # Reject backface hits on architectural walls/enclosures (camera behind a wall looking through its back)
    if (w_info is not None or hname == bench_name) and ray_dir.dot(hit_normal) > 0.15:
        return False

    # 1) Bench/tabletop rim guard: never show exposed vertical slab sides/front or outer 3% table rim
    if stage_guard.get("bench_rim_check") and bench_name and hname == bench_name:
        if hit_normal.z < 0.45:
            return False
        b_rmin, b_rmax = stage_guard["bench_r_span"]
        b_fmin, b_fmax = stage_guard["bench_f_span"]
        r_margin = (b_rmax - b_rmin) * 0.03
        f_margin = (b_fmax - b_fmin) * 0.035
        hr = hit_loc.dot(rh)
        hf = hit_loc.dot(fh)
        if hr < b_rmin + r_margin or hr > b_rmax - r_margin or hf < b_fmin + f_margin:
            return False

    # 2) Backdrop wall rim guard: never show under-table backwall or outer 3% left/right/top wall edges
    if stage_guard.get("wall_rim_check") and w_info:
        bench_top_z = stage_guard.get("bench_top_z")
        if bench_top_z is not None and hit_loc.z < bench_top_z - 0.5:
            return False
        w_rmin, w_rmax = w_info["r_span"]
        w_zmin, w_zmax = w_info["z_span"]
        r_margin = (w_rmax - w_rmin) * 0.03
        z_margin = (w_zmax - w_zmin) * 0.03
        hr = hit_loc.dot(rh)
        if hr < w_rmin + r_margin or hr > w_rmax - r_margin or hit_loc.z > w_zmax - z_margin:
            return False

    return True


def eval_cam_pose(scene, cam_obj, depsgraph, loc, tgt, lens, product_objs, hero_names, min_clr, stage_guard=None):
    look = tgt - loc
    if look.length < 1e-4:
        return {"cov": 0.0, "stage_cov": 0.0, "clr": 0.0, "prod_hits": 0, "med_ok": False, "med_oob": 9.9, "los_ratio": 0.0, "los_obj": None}
    cam_obj.location = loc
    cam_obj.rotation_quaternion = look.to_track_quat("-Z", "Y")
    cam_obj.data.lens = lens
    depsgraph.update()

    # Clearance
    best_clr = 999.0
    max_d = max(min_clr * 2.5, 0.01)
    for d in _CLEARANCE_DIRS:
        hit, hloc, _, _, _, _ = scene.ray_cast(depsgraph, loc, d, distance=max_d)
        if hit:
            dist = (hloc - loc).length
            if dist < best_clr:
                best_clr = dist

    # 13x13 overscanned grid (105% frustum: -2.5% .. +102.5%) so zero corner or rim pixels peek outside set
    corners = cam_obj.data.view_frame(scene=scene)
    left, right = min(p.x for p in corners), max(p.x for p in corners)
    bottom, top = min(p.y for p in corners), max(p.y for p in corners)
    cam_rot = cam_obj.matrix_world.to_3x3()
    hits = stage_hits = prod_hits = 0
    grid_n = 13
    overscan = 0.025
    total_rays = grid_n * grid_n
    for row in range(grid_n):
        v = -overscan + (1.0 + 2.0 * overscan) * row / (grid_n - 1)
        for col in range(grid_n):
            u = -overscan + (1.0 + 2.0 * overscan) * col / (grid_n - 1)
            ray = Vector((
                left + (right - left) * u,
                bottom + (top - bottom) * v,
                corners[0].z,
            ))
            direction = (cam_rot @ ray).normalized()
            hit, hloc, hnorm, _, hobj, _ = scene.ray_cast(depsgraph, loc, direction)
            if hit:
                hits += 1
                if _check_ray_stage(hloc, hnorm, direction, hobj, stage_guard):
                    stage_hits += 1
                if hobj and hobj.name in hero_names and 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0:
                    prod_hits += 1
    cov = hits / float(total_rays)
    stage_cov = stage_hits / float(total_rays)

    # Medium framing check
    med_oob = 0.0
    min_u, max_u, min_v, max_v = 9.0, -9.0, 9.0, -9.0
    for p in product_objs:
        ev = p.evaluated_get(depsgraph)
        for pt in ev.bound_box:
            uv = world_to_camera_view(scene, cam_obj, ev.matrix_world @ Vector(pt))
            if uv.z <= 0:
                med_oob = max(med_oob, 1.0)
            else:
                min_u = min(min_u, uv.x)
                max_u = max(max_u, uv.x)
                min_v = min(min_v, uv.y)
                max_v = max(max_v, uv.y)
    margin = 0.045
    med_oob = max(med_oob, margin - min_u, max_u - (1.0 - margin), margin - min_v, max_v - (1.0 - margin))
    med_ok = (med_oob <= 0.0)

    # Center line-of-sight check
    dir_c = look.normalized()
    hit_c, hloc_c, _, _, hobj_c, _ = scene.ray_cast(depsgraph, loc, dir_c)
    los_dist = (hloc_c - loc).length if hit_c else 9999.0
    los_ratio = los_dist / max(look.length, 1e-4)

    return {
        "cov": cov,
        "stage_cov": stage_cov,
        "clr": best_clr,
        "prod_hits": prod_hits,
        "med_ok": med_ok,
        "med_oob": med_oob,
        "u_span": (min_u, max_u),
        "v_span": (min_v, max_v),
        "los_ratio": los_ratio,
        "los_obj": hobj_c.name if (hit_c and hobj_c) else None,
    }


def refine_medium_beats(scene, cam_obj, depsgraph, beats, cam0_loc, cam0_tgt, cam0_lens, hero_ctr, prod_objs, hero_names, min_cov, min_clr):
    """Ensure every beat in a medium shot has cov >= min_cov, clr >= min_clr, and strict hero margin."""
    refined = []
    for t, pos, tgt, lens, fstop in beats:
        loc = Vector(pos)
        target = Vector(tgt)
        cur_lens = float(lens)

        for step in range(48):
            st = eval_cam_pose(scene, cam_obj, depsgraph, loc, target, cur_lens, prod_objs, hero_names, min_clr)
            if st["cov"] >= min_cov and st["clr"] >= min_clr and st["med_ok"] and st["prod_hits"] >= 2:
                break
            if st["clr"] < min_clr:
                loc = loc.lerp(cam0_loc, 0.22)
                continue
            if st["cov"] < min_cov:
                # Pull smoothly toward guaranteed-safe cam0 envelope
                loc = loc.lerp(cam0_loc, 0.22)
                target = target.lerp(cam0_tgt, 0.22)
                if cur_lens < cam0_lens:
                    cur_lens = cur_lens * 0.75 + cam0_lens * 0.25
                elif st["med_ok"] and st["med_oob"] < -0.05:
                    cur_lens = min(68.0, cur_lens * 1.04)
                else:
                    cur_lens = cur_lens * 0.80 + cam0_lens * 0.20
                continue
            if not st["med_ok"]:
                target = target.lerp(hero_ctr, 0.30)
                if cur_lens > cam0_lens * 0.92:
                    cur_lens = max(cam0_lens * 0.88, cur_lens * 0.94)
                else:
                    loc = loc.lerp(cam0_loc, 0.22)
                    cur_lens = max(24.0, cur_lens * 0.96)
                continue
            if st["prod_hits"] < 2:
                target = target.lerp(hero_ctr, 0.35)
                cur_lens = min(68.0, cur_lens * 1.05)

        refined.append([
            round(t, 3),
            [round(loc.x, 2), round(loc.y, 2), round(loc.z, 2)],
            [round(target.x, 2), round(target.y, 2), round(target.z, 2)],
            round(cur_lens, 1),
            round(fstop, 1),
        ])
    return refined


def refine_detail_beats(scene, cam_obj, depsgraph, beats, cam0_loc, cam0_tgt, up_vec, fwd_vec, target_names, hero_names, min_cov, min_clr, req_prod_hits):
    """Ensure every beat in a detail shot has cov >= min_cov, clr >= min_clr, clear LOS, and good framing."""
    refined = []
    for t, pos, tgt, lens, fstop in beats:
        loc = Vector(pos)
        target = Vector(tgt)
        cur_lens = float(lens)

        for step in range(42):
            st = eval_cam_pose(scene, cam_obj, depsgraph, loc, target, cur_lens, [], hero_names, min_clr)
            los_blocked = (
                st["los_ratio"] < 0.72
                and st["los_obj"] is not None
                and st["los_obj"] not in target_names
                and (req_prod_hits == 0 or st["los_obj"] not in hero_names)
            )
            if st["cov"] >= min_cov and st["clr"] >= min_clr and st["prod_hits"] >= req_prod_hits and not los_blocked:
                break
            if st["clr"] < min_clr:
                away = (loc - target).normalized()
                loc = loc + away * (min_clr * 0.6) + up_vec * (min_clr * 0.3)
                continue
            if st["cov"] < min_cov:
                cur_lens = min(96.0, cur_lens * 1.06)
                loc = loc.lerp(cam0_loc, 0.16)
                if step > 18:
                    target = target.lerp(cam0_tgt, 0.15)
                continue
            if los_blocked:
                if step % 2 == 0:
                    loc = loc + up_vec * max(min_clr * 1.6, (target - loc).length * 0.08)
                else:
                    loc = loc.lerp(target, 0.16)
                    cur_lens = max(32.0, cur_lens * 0.90)
                continue
            if st["prod_hits"] < req_prod_hits:
                cur_lens = min(96.0, cur_lens * 1.07)
                loc = loc.lerp(cam0_loc, 0.12)
                if step > 15:
                    target = target.lerp(cam0_tgt, 0.20)

        refined.append([
            round(t, 3),
            [round(loc.x, 2), round(loc.y, 2), round(loc.z, 2)],
            [round(target.x, 2), round(target.y, 2), round(target.z, 2)],
            round(cur_lens, 1),
            round(fstop, 1),
        ])
    return refined


def detect_scene_structure(scene, depsgraph, cam0):
    cam0_loc = cam0.matrix_world.translation.copy()
    cam0_mat = cam0.matrix_world.to_3x3()
    cam0_fwd = (cam0_mat @ Vector((0, 0, -1))).normalized()
    cam0_right = (cam0_mat @ Vector((1, 0, 0))).normalized()
    # Horizontalized basis (world Z up)
    up_vec = Vector((0, 0, 1))
    fwd_h = Vector((cam0_fwd.x, cam0_fwd.y, 0.0))
    if fwd_h.length < 1e-4:
        fwd_h = Vector((0, 1, 0))
    else:
        fwd_h.normalize()
    right_h = fwd_h.cross(up_vec).normalized()
    if right_h.dot(cam0_right) < 0:
        right_h = -right_h

    meshes = [o for o in scene.objects if is_visible_mesh(o)]
    mesh_info = {}
    for o in meshes:
        bmin, bmax, ctr, sz = world_bbox(o, depsgraph)
        vol = max(sz.x, 1e-4) * max(sz.y, 1e-4) * max(sz.z, 1e-4)
        cols = [c.name for c in o.users_collection]
        mesh_info[o.name] = {
            "obj": o, "min": bmin, "max": bmax, "ctr": ctr, "size": sz, "vol": vol, "cols": cols,
            "verts": len(o.data.vertices),
        }

    # 1) Identify Hero collection(s)
    hero_colls = []
    for c in bpy.data.collections:
        cname = c.name.upper()
        if any(k in cname for k in ("LIGHT", "STUDIO", "CAM", "ENV", "BENCH", "ROOM", "WALL")):
            continue
        if "HERO" in cname or cname.startswith("01"):
            c_meshes = [o for o in c.all_objects if is_visible_mesh(o)]
            if c_meshes:
                hero_colls.append(c.name)

    hero_objs = []
    _NON_HERO_PROP_KW = (
        "poster", "dossier", "frame", "lamp", "sideprop", "wall", "workbench",
        "baseboard", "dado", "plaque", "cabinet", "shelf", "curtain", "floor", "ceiling",
        "vanity", "mirror", "globe", "leg", "window", "door", "rug", "chair", "stool",
    )
    def _is_env_prop(name):
        low = name.lower()
        return is_bg_name(name) or any(k in low for k in _NON_HERO_PROP_KW)

    if hero_colls:
        for cname in hero_colls:
            for o in bpy.data.collections[cname].all_objects:
                if is_visible_mesh(o) and o not in hero_objs:
                    hero_objs.append(o)
    else:
        # Fallback 1: explicit H01/M01/Hero* meshes EXCLUDING HeroPoster/frames/lamps/sideprops
        h_pref = [o for o in meshes if re.match(r"^(H0\d|M0\d|Hero)", o.name, re.I) and not _is_env_prop(o.name)]
        if h_pref:
            hero_objs = h_pref
        else:
            # Fallback 2: all non-bg, non-env-prop meshes (captures actual centerpiece models cleanly)
            cand_hero = [o for o in meshes if not _is_env_prop(o.name)]
            if cand_hero:
                hero_objs = cand_hero
            else:
                non_bg = [o for o in meshes if not is_bg_name(o.name)]
                non_bg.sort(key=lambda o: (mesh_info[o.name]["ctr"] - cam0_loc).cross(cam0_fwd).length)
                hero_objs = non_bg[: max(3, len(non_bg) // 3)]

    # Exclude any accidental huge wall/bench inside hero
    all_vols = sorted([m["vol"] for m in mesh_info.values()], reverse=True)
    huge_thresh = all_vols[0] * 0.45 if all_vols else 1e9
    filtered_hero = [o for o in hero_objs if not (is_bg_name(o.name) and mesh_info[o.name]["vol"] >= huge_thresh)]
    if filtered_hero:
        hero_objs = filtered_hero

    hero_names = {o.name for o in hero_objs}
    h_min, h_max, h_ctr, h_sz = merge_bboxes([(mesh_info[o.name]["min"], mesh_info[o.name]["max"]) for o in hero_objs])

    # Representative products list (up to 7 key hero meshes covering bbox extremes + top volumes)
    hero_sorted = sorted(hero_objs, key=lambda o: mesh_info[o.name]["vol"], reverse=True)
    products = list(hero_sorted[:5])
    # Also include highest-Z and lowest-Z and leftmost/rightmost hero mesh so strict_medium covers full hero!
    for key_fn in (
        lambda o: mesh_info[o.name]["max"].z,
        lambda o: -mesh_info[o.name]["min"].z,
        lambda o: -mesh_info[o.name]["min"].dot(right_h),
        lambda o: mesh_info[o.name]["max"].dot(right_h),
    ):
        cand = max(hero_objs, key=key_fn)
        if cand not in products:
            products.append(cand)
    products = products[:8]

    # 2) Identify Background walls & bench slab vs Environment Prop clusters
    env_meshes = [o for o in meshes if o.name not in hero_names]
    # Find bench/wall by large horizontal/vertical extent
    hero_dist = (h_ctr - cam0_loc).length
    bg_names = set()
    for o in env_meshes:
        sz = mesh_info[o.name]["size"]
        max_dim = max(sz.x, sz.y, sz.z)
        if is_bg_name(o.name) and max_dim > hero_dist * 0.55:
            bg_names.add(o.name)
        elif max_dim > hero_dist * 0.95:
            bg_names.add(o.name)

    prop_meshes = [o for o in env_meshes if o.name not in bg_names]

    # Group props by prefix (E03, E04, E05...) AND split E02 wall props by Left/Right X!
    raw_groups = defaultdict(list)
    for o in prop_meshes:
        m = re.match(r"^([A-Za-z]\d{2})\b", o.name)
        pref = m.group(1).upper() if m else "PROP"
        ctr = mesh_info[o.name]["ctr"]
        rel_r = (ctr - h_ctr).dot(right_h)
        rel_f = (ctr - h_ctr).dot(fwd_h)
        if pref in ("E02", "PROP"):
            # Split wall/generic props into spatial quadrants (wall-left, wall-right, bench-left, bench-right)
            side = "L" if rel_r < 0 else "R"
            zone = "Wall" if rel_f > max(h_sz.length * 0.45, hero_dist * 0.18) else "Bench"
            gkey = f"{pref}_{zone}_{side}"
        else:
            gkey = pref
        raw_groups[gkey].append(o)

    # Also split any overly wide group (> 0.65 * hero_dist wide) into L/R
    groups = {}
    for gkey, objs in raw_groups.items():
        gmin, gmax, gctr, gsz = merge_bboxes([(mesh_info[o.name]["min"], mesh_info[o.name]["max"]) for o in objs])
        if gsz.dot(Vector((abs(right_h.x), abs(right_h.y), 0))) > hero_dist * 0.55 and len(objs) >= 2:
            lefts = [o for o in objs if (mesh_info[o.name]["ctr"] - h_ctr).dot(right_h) < 0]
            rights = [o for o in objs if (mesh_info[o.name]["ctr"] - h_ctr).dot(right_h) >= 0]
            if lefts:
                groups[gkey + "_L"] = lefts
            if rights:
                groups[gkey + "_R"] = rights
        else:
            groups[gkey] = objs

    prop_clusters = []
    for gkey, objs in groups.items():
        # Filter tiny stray screws if group has larger parts
        gmin, gmax, gctr, gsz = merge_bboxes([(mesh_info[o.name]["min"], mesh_info[o.name]["max"]) for o in objs])
        max_dim = max(gsz.x, gsz.y, gsz.z)
        if max_dim < hero_dist * 0.04 or max_dim > hero_dist * 0.70:
            continue
        # Label from most prominent mesh name
        lead = max(objs, key=lambda o: (1 if ("2k" in o.name.lower() or "1k" in o.name.lower() or "poster" in o.name.lower()) else 0, mesh_info[o.name]["vol"]))
        rel_r = (gctr - h_ctr).dot(right_h)
        rel_f = (gctr - h_ctr).dot(fwd_h)
        rel_u = (gctr - h_ctr).dot(up_vec)
        is_wall = (rel_f > hero_dist * 0.18) and (gctr.z > h_min.z + h_sz.z * 0.45)
        has_tex_art = any(k in o.name.lower() for o in objs for k in ("2k", "1k", "poster", "manual", "ledger", "pad", "mat", "plaque", "book", "chart", "map", "board", "rack", "dome", "lamp"))
        score = len(objs) * 1.5 + (6.0 if has_tex_art else 0.0) + min(10.0, max_dim / max(hero_dist * 0.04, 1e-4))
        prop_clusters.append({
            "key": gkey,
            "label": sanitize_name(re.sub(r"^[A-Za-z]\d{2}\s+", "", lead.name), 22),
            "objs": objs,
            "names": {o.name for o in objs},
            "min": gmin, "max": gmax, "ctr": gctr, "size": gsz,
            "rel_r": rel_r, "rel_f": rel_f, "rel_u": rel_u,
            "is_wall": is_wall,
            "score": score,
        })

    prop_clusters.sort(key=lambda c: c["score"], reverse=True)

    # 3) Detect primary bench/tabletop and backdrop wall bounds for strict zero-outside-set guard
    bench_obj = None
    bench_area = 0.0
    wall_objs = []
    for o in env_meshes:
        mi = mesh_info[o.name]
        low = o.name.lower()
        sz = mi["size"]
        r_ext = abs(sz.x * right_h.x) + abs(sz.y * right_h.y)
        f_ext = abs(sz.x * fwd_h.x) + abs(sz.y * fwd_h.y)
        if any(k in low for k in ("workbench", "bench", "table", "slab", "counter", "desk")) and not any(k in low for k in ("leg", "foot")):
            if sz.z < max(r_ext, f_ext) * 0.25 and r_ext * f_ext > bench_area:
                bench_area = r_ext * f_ext
                bench_obj = o
        if any(k in low for k in ("backwall", "back wall", "backdrop", "wainscot", "wall")) and not any(k in low for k in ("baseboard", "dado", "poster", "frame", "lamp")):
            if sz.z > hero_dist * 0.45 and r_ext > hero_dist * 0.70:
                wall_objs.append(o)

    def _proj_span(obj, axis):
        ev = obj.evaluated_get(depsgraph)
        vals = [(ev.matrix_world @ Vector(c)).dot(axis) for c in ev.bound_box]
        return [round(min(vals), 3), round(max(vals), 3)]

    stage_guard = {
        "right_h": [round(right_h.x, 6), round(right_h.y, 6), round(right_h.z, 6)],
        "fwd_h": [round(fwd_h.x, 6), round(fwd_h.y, 6), round(fwd_h.z, 6)],
        "_right_h": right_h,
        "_fwd_h": fwd_h,
        "bench_name": bench_obj.name if bench_obj else None,
        "bench_top_z": round(mesh_info[bench_obj.name]["max"].z, 3) if bench_obj else None,
        "bench_r_span": _proj_span(bench_obj, right_h) if bench_obj else None,
        "bench_f_span": _proj_span(bench_obj, fwd_h) if bench_obj else None,
        "wall_spans": {
            wo.name: {
                "r_span": _proj_span(wo, right_h),
                "z_span": [round(mesh_info[wo.name]["min"].z, 3), round(mesh_info[wo.name]["max"].z, 3)],
            }
            for wo in wall_objs
        },
        "bench_rim_check": bool(bench_obj),
        "wall_rim_check": bool(wall_objs),
    }

    return {
        "cam0_loc": cam0_loc,
        "cam0_fwd": cam0_fwd,
        "cam0_lens": float(cam0.data.lens),
        "cam0_sensor": float(cam0.data.sensor_width),
        "right_h": right_h,
        "fwd_h": fwd_h,
        "up_vec": up_vec,
        "hero_colls": hero_colls,
        "hero_objs": hero_objs,
        "hero_names": hero_names,
        "products": products,
        "h_min": h_min, "h_max": h_max, "h_ctr": h_ctr, "h_sz": h_sz,
        "hero_dist": hero_dist,
        "prop_clusters": prop_clusters,
        "stage_guard": stage_guard,
    }


def make_prop_shot_beats(cluster, S, variant_dir=1.0):
    """Build 3-beat camera trajectory framing a prop cluster cleanly with generous margin."""
    right_h = S["right_h"]
    fwd_h = S["fwd_h"]
    up_vec = S["up_vec"]
    ctr = cluster["ctr"]
    sz = cluster["size"]
    hero_dist = S["hero_dist"]
    sensor_w = S["cam0_sensor"]
    sensor_h = sensor_w * 0.75  # 4:3

    w_span = max(abs(sz.dot(right_h)), hero_dist * 0.10)
    h_span = max(sz.z, abs(sz.dot(fwd_h)) * 0.65, hero_dist * 0.08)

    if cluster["is_wall"]:
        # Straight-on gallery study with gentle lateral slide
        lens = 42.0
        dist_w = (w_span * 1.75) * lens / sensor_w
        dist_h = (h_span * 1.65) * lens / sensor_h
        dist = max(dist_w, dist_h, hero_dist * 0.42)
        dist = min(dist, hero_dist * 0.72)
        slide = min(w_span * 0.28, hero_dist * 0.07) * variant_dir
        elev = max(sz.z * 0.12, hero_dist * 0.03)
        p0 = ctr - fwd_h * dist - right_h * slide + up_vec * elev
        p1 = ctr - fwd_h * (dist * 1.03) + up_vec * (elev * 0.85)
        p2 = ctr - fwd_h * dist + right_h * slide + up_vec * (elev * 0.70)
        t0 = ctr + up_vec * (sz.z * 0.04)
        t1 = ctr + up_vec * (sz.z * 0.02)
        t2 = ctr
        return [
            (0.0, p0, t0, lens, 5.2),
            (0.5, p1, t1, lens + 1.0, 5.2),
            (1.0, p2, t2, lens, 5.2),
        ]
    else:
        # Tabletop prop study: elevated ~32-44 deg downward angle; keep flat mats/books steeper so no front void!
        is_flat = (sz.z < max(w_span, abs(sz.dot(fwd_h))) * 0.35)
        lens = 48.0 if is_flat else 52.0
        diag_h = max(sz.z * 1.55, abs(sz.dot(fwd_h)) * 1.15)
        dist_w = (w_span * 1.55) * lens / sensor_w
        dist_h = (diag_h * 1.55) * lens / sensor_h
        dist = max(dist_w, dist_h, hero_dist * 0.32)
        dist = min(dist, hero_dist * 0.62)
        pitch_rad = math.radians(42.0 if is_flat else 28.0)
        horiz_d = dist * math.cos(pitch_rad)
        vert_d = dist * math.sin(pitch_rad)
        # Bias slightly away from hero X so hero isn't awkwardly sliced at frame edge
        away_sign = -1.0 if cluster["rel_r"] < 0 else 1.0
        lat_bias = away_sign * min(hero_dist * 0.04, w_span * 0.15)
        slide = min(w_span * 0.35, hero_dist * 0.08) * variant_dir
        base_tgt = ctr + up_vec * (sz.z * 0.05)
        p0 = base_tgt - fwd_h * horiz_d + right_h * (lat_bias - slide) + up_vec * (vert_d * 1.03)
        p1 = base_tgt - fwd_h * (horiz_d * 1.03) + right_h * lat_bias + up_vec * vert_d
        p2 = base_tgt - fwd_h * horiz_d + right_h * (lat_bias + slide) + up_vec * (vert_d * 0.97)
        return [
            (0.0, p0, base_tgt, lens, 3.8),
            (0.5, p1, base_tgt, lens + 1.5, 3.8),
            (1.0, p2, base_tgt, lens, 3.8),
        ]


def _hermite_sample_beats(beats_vecs, t):
    """Evaluate the exact same monotone cubic Hermite spline used by build_cam_variants.py."""
    pts = [(b[0], (b[1].x, b[1].y, b[1].z, b[2].x, b[2].y, b[2].z, b[3])) for b in beats_vecs]
    def _slope(a, b):
        return [(y - x) / (b[0] - a[0]) for x, y in zip(a[1], b[1])]
    dirs = []
    for i in range(len(pts)):
        if i == 0 or i == len(pts) - 1:
            dirs.append([0.0] * 7)
        else:
            bf = _slope(pts[i - 1], pts[i])
            af = _slope(pts[i], pts[i + 1])
            dirs.append([2.0 * a * b / (a + b) if a * b > 0 else 0.0 for a, b in zip(bf, af)])
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        if t <= b[0] + 1e-9:
            span = b[0] - a[0]
            u = max(0.0, min(1.0, (t - a[0]) / span))
            vals = [
                p * (2 * u**3 - 3 * u**2 + 1)
                + m * span * (u**3 - 2 * u**2 + u)
                + q * (-2 * u**3 + 3 * u**2)
                + n * span * (u**3 - u**2)
                for p, q, m, n in zip(a[1], b[1], dirs[i], dirs[i + 1])
            ]
            return Vector(vals[:3]), Vector(vals[3:6]), vals[6], i
    return beats_vecs[-1][1], beats_vecs[-1][2], beats_vecs[-1][3], len(beats_vecs) - 2


def refine_oneshot_beats(
    scene, cam_obj, depsgraph, beats, cam0_loc, cam0_tgt, cam0_lens,
    up_vec, hero_ctr, prod_objs, hero_names, min_cov, min_clr, stage_guard=None,
):
    """Refine a 45s multi-beat continuous single-take trajectory (beats + dense Hermite spline verification)."""
    refined_vecs = []
    safe_lens = max(cam0_lens * 1.04, 38.0)

    for t, pos, tgt, lens, fstop, is_med, req_hits in beats:
        loc = Vector(pos)
        target = Vector(tgt)
        cur_lens = float(lens)

        for step in range(56):
            st = eval_cam_pose(
                scene, cam_obj, depsgraph, loc, target, cur_lens,
                prod_objs if is_med else [], hero_names, min_clr, stage_guard=stage_guard,
            )
            los_blocked = (
                (not is_med)
                and st["los_ratio"] < 0.72
                and st["los_obj"] is not None
                and st["los_obj"] not in hero_names
            )
            med_pass = (st["med_ok"] if is_med else True)
            in_set_ok = (st["cov"] >= min_cov and st["stage_cov"] >= min_cov)
            if in_set_ok and st["clr"] >= min_clr and med_pass and st["prod_hits"] >= req_hits and not los_blocked:
                break
            if st["clr"] < min_clr:
                loc = loc.lerp(cam0_loc, 0.22)
                continue
            if not in_set_ok:
                # Pull inward toward guaranteed-safe master camera cone & gently tighten focal length
                loc = loc.lerp(cam0_loc, 0.22)
                target = target.lerp(cam0_tgt, 0.22)
                if cur_lens < safe_lens:
                    cur_lens = cur_lens * 0.70 + safe_lens * 0.30
                elif is_med:
                    cur_lens = min(68.0, cur_lens * 1.035)
                else:
                    cur_lens = min(84.0, cur_lens * 1.045)
                continue
            if is_med and not st["med_ok"]:
                target = target.lerp(hero_ctr, 0.30)
                if cur_lens > cam0_lens * 1.04:
                    cur_lens = max(cam0_lens * 1.02, cur_lens * 0.96)
                else:
                    loc = loc.lerp(cam0_loc, 0.20)
                continue
            if los_blocked:
                if step % 2 == 0:
                    loc = loc + up_vec * max(min_clr * 1.5, (target - loc).length * 0.08)
                else:
                    loc = loc.lerp(cam0_loc, 0.18)
                continue
            if st["prod_hits"] < req_hits:
                target = target.lerp(hero_ctr, 0.32)
                cur_lens = min(84.0, cur_lens * 1.05)

        refined_vecs.append([t, loc, target, cur_lens, float(fstop), is_med, req_hits])

    # Dense Hermite spline safety pass: check 73 actual curve samples across 0..1 so zero intermediate frames peek outside set
    for _pass in range(24):
        any_fixed = False
        n_chk = 72
        for k in range(n_chk + 1):
            tk = k / float(n_chk)
            mloc, mtgt, mlens, seg_i = _hermite_sample_beats(refined_vecs, tk)
            st = eval_cam_pose(scene, cam_obj, depsgraph, mloc, mtgt, mlens, [], hero_names, min_clr, stage_guard=stage_guard)
            if st["cov"] < min_cov or st["stage_cov"] < min_cov or st["clr"] < min_clr or st["prod_hits"] < 1:
                any_fixed = True
                a = refined_vecs[seg_i]
                b = refined_vecs[min(seg_i + 1, len(refined_vecs) - 1)]
                a[1] = a[1].lerp(cam0_loc, 0.16)
                b[1] = b[1].lerp(cam0_loc, 0.16)
                a[2] = a[2].lerp(cam0_tgt, 0.18)
                b[2] = b[2].lerp(cam0_tgt, 0.18)
                a[3] = min(82.0, max(a[3] * 1.03, safe_lens))
                b[3] = min(82.0, max(b[3] * 1.03, safe_lens))
        if not any_fixed:
            break

    return [
        [
            round(t, 4),
            [round(loc.x, 2), round(loc.y, 2), round(loc.z, 2)],
            [round(tgt.x, 2), round(tgt.y, 2), round(tgt.z, 2)],
            round(cur_lens, 1),
            round(fstop, 1),
        ]
        for t, loc, tgt, cur_lens, fstop, _, _ in refined_vecs
    ]


def build_plan(scene, folder_id, scene_name):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    cam0 = scene.camera
    assert cam0 is not None, "No active camera in scene"

    S = detect_scene_structure(scene, depsgraph, cam0)
    cam0_loc = S["cam0_loc"]
    cam0_lens = S["cam0_lens"]
    right_h = S["right_h"]
    fwd_h = S["fwd_h"]
    up_vec = S["up_vec"]
    h_min, h_max, h_ctr, h_sz = S["h_min"], S["h_max"], S["h_ctr"], S["h_sz"]
    hero_dist = S["hero_dist"]
    hero_names = S["hero_names"]
    prod_objs = S["products"]

    # Scale-aware min_clearance (keep 2.5 for cm-scale scenes, proportional for meter-scale)
    min_clr = 2.5 if hero_dist >= 55.0 else round(max(0.04, hero_dist * 0.022), 3)

    # Create temporary validation camera
    tmp_data = cam0.data.copy()
    tmp_cam = bpy.data.objects.new("_AUTO_PLAN_TMP_CAM", tmp_data)
    scene.collection.objects.link(tmp_cam)
    tmp_cam.rotation_mode = "QUATERNION"

    # Set target 4:3 render aspect temporarily so world_to_camera_view matches final 2400x1800
    old_rx, old_ry = scene.render.resolution_x, scene.render.resolution_y
    scene.render.resolution_x = 2400
    scene.render.resolution_y = 1800

    cam0_tgt = cam0_loc + S["cam0_fwd"] * hero_dist
    stage_guard = S["stage_guard"]

    # Calibrate stage_guard against the master HeroCamera itself
    orig_st = eval_cam_pose(
        scene, tmp_cam, depsgraph,
        cam0_loc, cam0_tgt, cam0_lens, prod_objs, hero_names, min_clr, stage_guard=stage_guard,
    )
    # If master HeroCamera itself intentionally shows a freestanding furniture edge (full-room scene),
    # disable only bench_rim_check while still enforcing strict 100% set coverage (zero void/outside)
    if orig_st["cov"] >= 0.995 and orig_st["stage_cov"] < 0.96:
        stage_guard["bench_rim_check"] = False
        orig_st = eval_cam_pose(
            scene, tmp_cam, depsgraph,
            cam0_loc, cam0_tgt, cam0_lens, prod_objs, hero_names, min_clr, stage_guard=stage_guard,
        )
    if orig_st["cov"] >= 0.995 and orig_st["stage_cov"] < 0.96:
        stage_guard["wall_rim_check"] = False
        orig_st = eval_cam_pose(
            scene, tmp_cam, depsgraph,
            cam0_loc, cam0_tgt, cam0_lens, prod_objs, hero_names, min_clr, stage_guard=stage_guard,
        )

    # Strictly 1.000 (zero outside-set rays) whenever master camera is enclosed
    target_cov = 1.0 if orig_st["cov"] >= 0.995 else round(orig_st["cov"], 3)

    # Helper for camera position relative to hero center
    base_d = max((h_ctr - cam0_loc).dot(fwd_h), hero_dist * 0.65)
    base_z = cam0_loc.z
    hero_w = max(abs(h_sz.dot(right_h)), hero_dist * 0.14)
    hero_h = max(h_sz.z, hero_dist * 0.14)
    hero_depth = max(abs(h_sz.dot(fwd_h)), hero_dist * 0.10)

    # Pick up to 5 distinct prop clusters
    props = S["prop_clusters"]
    wall_props = [p for p in props if p["is_wall"]]
    bench_props = [p for p in props if not p["is_wall"]]

    chosen_props = []
    used_keys = set()
    for pool in (bench_props, wall_props, bench_props, wall_props, bench_props, props):
        for p in pool:
            if p["key"] not in used_keys:
                chosen_props.append(p)
                used_keys.add(p["key"])
                break
        if len(chosen_props) >= 5:
            break

    # Hero sub-targets for rich continuous 45s one-take choreography (strictly inside safe studio cone)
    macro_d = max(hero_w * 0.90, hero_h * 0.90, hero_depth * 1.18, hero_dist * 0.30)
    macro_d = min(macro_d, hero_dist * 0.52)
    portrait_d = max(hero_w * 1.40, hero_h * 1.55, hero_dist * 0.48)
    portrait_d = min(portrait_d, hero_dist * 0.66)
    hero_core = h_ctr
    hero_upper = Vector((h_ctr.x, h_ctr.y, h_min.z + h_sz.z * 0.72))
    hero_lower = Vector((h_ctr.x, h_ctr.y, h_min.z + h_sz.z * 0.30))
    hero_left = h_ctr - right_h * (hero_w * 0.22)
    hero_right = h_ctr + right_h * (hero_w * 0.22)
    low_z0 = max(h_min.z + hero_h * 0.55, base_z * 0.52)
    low_z2 = max(h_min.z + hero_h * 0.72, base_z * 0.66)

    def _one(beats):
        return refine_oneshot_beats(
            scene, tmp_cam, depsgraph, beats,
            cam0_loc, cam0_tgt, cam0_lens, up_vec, h_ctr, prod_objs, hero_names, target_cov, min_clr,
            stage_guard=stage_guard,
        )

    # ===== CAM 01 (45s 1-Take): Left Establishing -> Center Push -> Hero Macro Sweep -> Low Regal Finale =====
    c1_beats = _one([
        (0.00, h_ctr - fwd_h * (base_d * 0.94) - right_h * (base_d * 0.14) + up_vec * (base_z * 0.96 - h_ctr.z), h_ctr, cam0_lens * 1.06, 7.1, True, 3),
        (0.16, h_ctr - fwd_h * (base_d * 0.78) - right_h * (base_d * 0.08) + up_vec * (base_z * 0.80 - h_ctr.z), hero_left, cam0_lens * 1.22, 5.2, False, 5),
        (0.34, hero_left - fwd_h * (macro_d * 1.02) - right_h * (hero_w * 0.14) + up_vec * (hero_h * 0.38), hero_left, 62.0, 3.4, False, 8),
        (0.52, hero_core - fwd_h * (macro_d * 1.00) + right_h * (hero_w * 0.10) + up_vec * (hero_h * 0.34), hero_core, 64.0, 3.4, False, 8),
        (0.70, hero_right - fwd_h * (macro_d * 1.18) + right_h * (hero_w * 0.22) + up_vec * (hero_h * 0.44), hero_core, 56.0, 4.4, False, 5),
        (0.86, h_ctr - fwd_h * (base_d * 0.84) + right_h * (base_d * 0.06) + up_vec * (low_z0 - h_ctr.z), h_ctr, cam0_lens * 1.18, 6.3, True, 3),
        (1.00, h_ctr - fwd_h * (base_d * 0.76) - right_h * (base_d * 0.03) + up_vec * (low_z2 - h_ctr.z), h_ctr, cam0_lens * 1.24, 6.3, True, 3),
    ])

    # ===== CAM 02 (45s 1-Take): High Right Crane -> Upper Hero Macro -> Left Arc -> Telephoto Vertigo Finale =====
    c2_beats = _one([
        (0.00, h_ctr - fwd_h * (base_d * 0.88) + right_h * (base_d * 0.18) + up_vec * (base_z * 1.14 - h_ctr.z), h_ctr, cam0_lens * 1.10, 7.1, True, 3),
        (0.16, hero_right - fwd_h * (portrait_d * 0.90) + right_h * (portrait_d * 0.18) + up_vec * (hero_h * 0.58), hero_upper, 58.0, 4.2, False, 6),
        (0.34, hero_upper - fwd_h * (macro_d * 1.02) + right_h * (hero_w * 0.12) + up_vec * (hero_h * 0.44), hero_upper, 66.0, 3.2, False, 8),
        (0.52, hero_core - fwd_h * (macro_d * 1.12) - right_h * (hero_w * 0.18) + up_vec * (hero_h * 0.36), hero_core, 58.0, 3.8, False, 6),
        (0.70, h_ctr - fwd_h * (base_d * 0.70) + right_h * (base_d * 0.06) + up_vec * (base_z * 0.84 - h_ctr.z), h_ctr, cam0_lens * 1.08, 6.5, True, 3),
        (0.86, h_ctr - fwd_h * (base_d * 0.82) + right_h * (base_d * 0.10) + up_vec * (base_z * 0.94 - h_ctr.z), h_ctr, cam0_lens * 1.28, 7.1, True, 3),
        (1.00, h_ctr - fwd_h * (base_d * 0.94) + right_h * (base_d * 0.12) + up_vec * (base_z * 1.02 - h_ctr.z), h_ctr, cam0_lens * 1.48, 7.4, True, 3),
    ])

    # ===== CAM 03 (45s 1-Take): Low Heroic Facade Orbit -> High Overhead Inspection -> High Right Crane Descent =====
    c3_beats = _one([
        (0.00, h_ctr - fwd_h * (portrait_d * 0.98) - right_h * (portrait_d * 0.18) + up_vec * (hero_h * 0.16), h_ctr, max(cam0_lens * 1.08, 46.0), 4.4, False, 5),
        (0.16, h_ctr - fwd_h * (portrait_d * 0.92) + up_vec * (hero_h * 0.22), h_ctr, max(cam0_lens * 1.12, 48.0), 4.2, False, 6),
        (0.34, hero_left - fwd_h * (macro_d * 1.02) - right_h * (hero_w * 0.22) + up_vec * (hero_h * 0.88), hero_core, 54.0, 4.0, False, 8),
        (0.52, hero_core - fwd_h * (macro_d * 1.04) + right_h * (hero_w * 0.16) + up_vec * (hero_h * 0.94), hero_core, 56.0, 4.0, False, 8),
        (0.70, h_ctr - fwd_h * (base_d * 0.82) + right_h * (base_d * 0.19) + up_vec * (base_z * 1.18 - h_ctr.z), h_ctr, cam0_lens * 1.14, 7.4, True, 3),
        (0.86, h_ctr - fwd_h * (base_d * 0.88) + right_h * (base_d * 0.15) + up_vec * (base_z * 1.06 - h_ctr.z), h_ctr, cam0_lens * 1.18, 7.4, True, 3),
        (1.00, h_ctr - fwd_h * (base_d * 0.92) + right_h * (base_d * 0.11) + up_vec * (base_z * 0.96 - h_ctr.z), h_ctr, cam0_lens * 1.22, 7.4, True, 3),
    ])

    # ===== CAM 04 (45s 1-Take): Far-Left Establishing -> Crown-to-Base Descending Macro -> Chiaroscuro High-to-Low Orbit =====
    c4_beats = _one([
        (0.00, h_ctr - fwd_h * (base_d * 0.88) - right_h * (base_d * 0.18) + up_vec * (base_z * 0.90 - h_ctr.z), h_ctr - right_h * (hero_w * 0.03), cam0_lens * 1.10, 7.1, True, 3),
        (0.16, hero_upper - fwd_h * (macro_d * 1.24) + right_h * (hero_w * 0.12) + up_vec * (hero_h * 0.32), hero_upper, 54.0, 4.0, False, 6),
        (0.34, hero_upper - fwd_h * (macro_d * 1.10) + right_h * (hero_w * 0.18) + up_vec * (hero_h * 0.24), hero_upper, 60.0, 3.4, False, 8),
        (0.52, hero_lower - fwd_h * (macro_d * 1.04) - right_h * (hero_w * 0.10) + up_vec * (hero_h * 0.20), hero_lower, 64.0, 3.4, False, 8),
        (0.70, h_ctr - fwd_h * (base_d * 0.78) - right_h * (base_d * 0.19) + up_vec * (base_z * 1.08 - h_ctr.z), h_ctr - right_h * (hero_w * 0.03), cam0_lens * 1.22, 6.8, True, 3),
        (0.86, h_ctr - fwd_h * (base_d * 0.82) - right_h * (base_d * 0.15) + up_vec * (base_z * 0.84 - h_ctr.z), h_ctr, cam0_lens * 1.28, 6.8, True, 3),
        (1.00, h_ctr - fwd_h * (base_d * 0.86) - right_h * (base_d * 0.11) + up_vec * (base_z * 0.64 - h_ctr.z), h_ctr + right_h * (hero_w * 0.02), cam0_lens * 1.34, 6.8, True, 3),
    ])

    # Clean up temp camera & restore render res
    scene.render.resolution_x, scene.render.resolution_y = old_rx, old_ry
    bpy.data.objects.remove(tmp_cam, do_unlink=True)
    bpy.data.cameras.remove(tmp_data)

    # Strictly 1 single-take continuous camera per variant (0 cuts, 1..1080f = 45s @ 24fps)
    all_variants = [
        {
            "cuts": [1, 1081],
            "shots": [
                {
                    "name": "01_GrandEstablishing_PushMacro_RegalPullback_45s",
                    "size": "oneshot",
                    "min_product_hits": 1,
                    "roll_degrees": [0.0, -0.4, -0.7, 0.0, 0.6, 0.2, 0.0],
                    "beats": c1_beats,
                },
            ],
        },
        {
            "cuts": [1, 1081],
            "shots": [
                {
                    "name": "02_HighRightCrane_UpperMacro_VertigoDollyZoom_45s",
                    "size": "oneshot",
                    "min_product_hits": 1,
                    "roll_degrees": [0.0, 0.5, 0.7, 0.0, -0.4, -0.2, 0.0],
                    "beats": c2_beats,
                },
            ],
        },
        {
            "cuts": [1, 1081],
            "shots": [
                {
                    "name": "03_LowHeroicOrbit_HighInspection_RightCrane_45s",
                    "size": "oneshot",
                    "min_product_hits": 1,
                    "roll_degrees": [0.0, -0.3, 0.4, 0.6, 0.2, 0.0, 0.0],
                    "beats": c3_beats,
                },
            ],
        },
        {
            "cuts": [1, 1081],
            "shots": [
                {
                    "name": "04_FarLeftChiaroscuro_CrownToBase_SpiralOrbit_45s",
                    "size": "oneshot",
                    "min_product_hits": 1,
                    "roll_degrees": [0.0, 0.4, 0.6, -0.5, -0.3, 0.0, 0.0],
                    "beats": c4_beats,
                },
            ],
        },
    ]

    seen = set()
    for vi, v in enumerate(all_variants, 1):
        for si, sh in enumerate(v["shots"], 1):
            nm = sh["name"]
            if nm in seen:
                nm = f"{nm}_C{vi}S{si}"
                sh["name"] = nm
            seen.add(nm)

    plan = {
        "folder_id": folder_id,
        "scene": scene_name,
        "origin": [0.0, 0.0, 0.0],
        "hero_collections": S["hero_colls"],
        "hero_names": sorted(S["hero_names"]),
        "products": [o.name for o in prod_objs],
        "frame_start": 1,
        "frame_end": 1080,
        "fps": 24,
        "cut_mode": "one_take_0_cuts",
        "resolution": [2400, 1800],
        "resolution_percentage": 100,
        "min_set_coverage": target_cov,
        "min_clearance": min_clr,
        "strict_medium": True,
        "stage_guard": {k: v for k, v in stage_guard.items() if not k.startswith("_")},
        "render_engine": "EEVEE",
        "eevee": {
            "inherit_master": True,
            "min_render_samples": 64,
            "fallback_render_samples": 64,
        },
        "preview": {
            "width": 480,
            "samples": 32,
        },
        "variants": all_variants,
    }
    return plan, chosen_props


def detect_shared_showroom_template(scene):
    """Detect the shared studio showroom shell (same big 190x96 workbench + twin fixed frames + 3 pilasters + same lamp)."""
    objs = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
    names = {o.name for o in objs}
    low_names = [o.name.lower() for o in objs]

    # Fingerprint A: factory showroom object names
    if ("HeroPosterBack" in names and "DossierFrameBack" in names) or (
        "LampShade" in names and "SidePropLeft" in names
    ):
        return True, "blend_tpl_A_factory_names"

    # Fingerprint B: 190x96 workbench + 230x3x140 back wall + twin fixed frames + 3 pilasters / same right lamp
    has_big_bench = False
    has_std_wall = False
    pilaster_cnt = 0
    frame_xs = []
    has_right_lamp = False
    for o in objs:
        ln = o.name.lower()
        dims = o.dimensions
        loc = o.matrix_world.translation
        if "pilaster" in ln:
            pilaster_cnt += 1
        if 175.0 <= dims.x <= 205.0 and 85.0 <= dims.y <= 108.0 and dims.z <= 12.0:
            has_big_bench = True
        if 210.0 <= dims.x <= 250.0 and dims.y <= 8.0 and dims.z >= 115.0:
            has_std_wall = True
        if ("frame" in ln or "poster" in ln or "art 2k" in ln) and abs(abs(loc.x) - 39.5) < 4.5 and loc.y > 40.0:
            frame_xs.append(loc.x)
        if "lamp" in ln and (loc.x > 36.0 and 4.0 <= loc.y <= 18.0):
            has_right_lamp = True

    if has_big_bench and has_std_wall and (
        (any(x < -30 for x in frame_xs) and any(x > 30 for x in frame_xs))
        or (pilaster_cnt >= 3 and any("lamp" in n for n in low_names))
        or has_right_lamp
    ):
        return True, f"blend_tpl_B_showroom(bench={has_big_bench},wall={has_std_wall},pil={pilaster_cnt},frames={len(frame_xs)},lamp={has_right_lamp})"

    return False, "clean"


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    folder_id, scene_name, out_json = args[0], args[1], Path(args[2])
    out_json.parent.mkdir(parents=True, exist_ok=True)
    is_tpl, tpl_reason = detect_shared_showroom_template(bpy.context.scene)
    if is_tpl:
        print(f"AUTO_PLAN_SKIP_TEMPLATE_SHELL {folder_id} ({scene_name}) | reason={tpl_reason}", flush=True)
        sys.exit(42)
    plan, props = build_plan(bpy.context.scene, folder_id, scene_name)
    out_json.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"AUTO_PLAN_OK {folder_id} ({scene_name}) -> {out_json} | hero_colls={plan['hero_collections']} "
        f"| products={len(plan['products'])} | min_cov={plan['min_set_coverage']} min_clr={plan['min_clearance']} "
        f"| props={[p['label'] for p in props]}",
        flush=True,
    )


if __name__ == "__main__":
    main()
