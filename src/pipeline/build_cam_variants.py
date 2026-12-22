"""Build, validate, and render preview contact sheets for Cam01..Cam04 Blender variants.

Usage:
    blender -b source.blend --python-exit-code 1 --python tools/build_cam_variants.py -- plan.json staging_dir preview_dir [--skip-render]
"""

import json
import math
import sys
import time
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Quaternion, Vector


def flatten(beat):
    t, pos, tgt, lens, *aperture = beat
    return t, (*pos, *tgt, lens, *aperture)


def slope(a, b):
    return [(y - x) / (b[0] - a[0]) for x, y in zip(a[1], b[1])]


def tangent(points, i):
    if i == 0 or i == len(points) - 1:
        return [0.0] * len(points[i][1])
    left, mid, right = points[i - 1 : i + 2]
    before, after = slope(left, mid), slope(mid, right)
    return [
        2.0 * a * b / (a + b) if a * b > 0 else 0.0
        for a, b in zip(before, after)
    ]


def sample(points, directions, t):
    for i, (a, b) in enumerate(zip(points, points[1:])):
        if t <= b[0] + 1e-9:
            span = b[0] - a[0]
            u = max(0.0, min(1.0, (t - a[0]) / span))
            return [
                p * (2 * u**3 - 3 * u**2 + 1)
                + m * span * (u**3 - 2 * u**2 + u)
                + q * (-2 * u**3 + 3 * u**2)
                + n * span * (u**3 - u**2)
                for p, q, m, n in zip(a[1], b[1], directions[i], directions[i + 1])
            ]
    raise ValueError(f"Sample t out of range: {t}")


def linear_keys(block):
    if not block.animation_data or not block.animation_data.action:
        return
    action = block.animation_data.action
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        for key in curve.keyframe_points:
                            key.interpolation = "LINEAR"
    elif hasattr(action, "fcurves"):
        for curve in action.fcurves:
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"


def make_shot(scene, original, origin, shot, start, stop, bind_marker=False):
    points = [flatten(beat) for beat in shot["beats"]]
    roll = shot.get("roll_degrees", [0.0] * len(points))
    assert len(roll) == len(points), f"{shot['name']}: roll_degrees length mismatch"
    points = [(t, (*vals, deg)) for (t, vals), deg in zip(points, roll)]
    times = [p[0] for p in points]
    assert abs(times[0]) < 1e-6 and abs(times[-1] - 1.0) < 1e-6, f"{shot['name']}: beats must span 0..1"
    assert times == sorted(set(times)), f"{shot['name']}: beat times must be strictly increasing"
    assert stop > start, f"{shot['name']}: invalid frame range {start}..{stop}"

    directions = [tangent(points, i) for i in range(len(points))]
    cam_data = original.data.copy()
    cam_data.name = shot["name"]
    cam_data.animation_data_clear()
    camera = bpy.data.objects.new(shot["name"], cam_data)
    target_coll = original.users_collection[0] if original.users_collection else scene.collection
    target_coll.objects.link(camera)
    camera.rotation_mode = "QUATERNION"

    use_dof = len(shot["beats"][0]) == 5
    camera.data.dof.use_dof = use_dof
    if use_dof:
        camera.data.dof.focus_object = None

    if bind_marker:
        marker = scene.timeline_markers.new(shot["name"], frame=start)
        marker.camera = camera

    previous = None
    kf_step = 4 if (stop - start) > 600 else 2
    sample_frames = sorted(set(range(start, stop, kf_step)) | {stop})
    for frame in sample_frames:
        pose = sample(points, directions, (frame - start) / (stop - start))
        loc = origin + Vector(pose[:3])
        tgt = origin + Vector(pose[3:6])
        look = tgt - loc
        assert look.length > 1e-4, f"{shot['name']} frame {frame}: camera overlaps target"
        camera.location = loc
        rot = look.to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), math.radians(pose[-1]))
        if previous is not None:
            rot.make_compatible(previous)
        camera.rotation_quaternion = previous = rot
        camera.data.lens = pose[6]
        camera.keyframe_insert("location", frame=frame)
        camera.keyframe_insert("rotation_quaternion", frame=frame)
        camera.data.keyframe_insert("lens", frame=frame)
        if use_dof:
            camera.data.dof.focus_distance = look.length
            camera.data.dof.aperture_fstop = pose[7]
            camera.data.keyframe_insert("dof.focus_distance", frame=frame)
            camera.data.keyframe_insert("dof.aperture_fstop", frame=frame)

    linear_keys(camera)
    linear_keys(camera.data)
    return camera


def _check_ray_stage(hit_loc, hit_normal, ray_dir, hit_obj, stage_guard):
    if hit_obj is None:
        return False
    if not stage_guard:
        return True
    hname = hit_obj.name
    rh = stage_guard["_right_h"]
    fh = stage_guard["_fwd_h"]
    bench_name = stage_guard.get("bench_name")
    w_info = stage_guard.get("wall_spans", {}).get(hname)
    if (w_info is not None or hname == bench_name) and ray_dir.dot(hit_normal) > 0.15:
        return False
    if stage_guard.get("bench_rim_check") and bench_name and hname == bench_name:
        if hit_normal.z < 0.45:
            return False
        b_rmin, b_rmax = stage_guard["bench_r_span"]
        b_fmin, b_fmax = stage_guard["bench_f_span"]
        r_margin = (b_rmax - b_rmin) * 0.025
        f_margin = (b_fmax - b_fmin) * 0.03
        hr = hit_loc.dot(rh)
        hf = hit_loc.dot(fh)
        if hr < b_rmin + r_margin or hr > b_rmax - r_margin or hf < b_fmin + f_margin:
            return False
    if stage_guard.get("wall_rim_check") and w_info:
        bench_top_z = stage_guard.get("bench_top_z")
        if bench_top_z is not None and hit_loc.z < bench_top_z - 0.5:
            return False
        w_rmin, w_rmax = w_info["r_span"]
        w_zmin, w_zmax = w_info["z_span"]
        r_margin = (w_rmax - w_rmin) * 0.025
        z_margin = (w_zmax - w_zmin) * 0.025
        hr = hit_loc.dot(rh)
        if hr < w_rmin + r_margin or hr > w_rmax - r_margin or hit_loc.z > w_zmax - z_margin:
            return False
    return True


def set_coverage(scene, camera, depsgraph, product_names, stage_guard=None):
    corners = camera.data.view_frame(scene=scene)
    left, right = min(p.x for p in corners), max(p.x for p in corners)
    bottom, top = min(p.y for p in corners), max(p.y for p in corners)
    hits = stage_hits = product_hits = 0
    edge_misses = []
    cam_pos = camera.matrix_world.translation
    cam_rot = camera.matrix_world.to_3x3()
    grid_n = 13
    overscan = 0.02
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
            hit, hloc, hnorm, _, obj, _ = scene.ray_cast(depsgraph, cam_pos, direction)
            if hit:
                hits += 1
                if _check_ray_stage(hloc, hnorm, direction, obj, stage_guard):
                    stage_hits += 1
                else:
                    edge_misses.append((row, col, obj.name if obj else None))
                if obj and obj.name in product_names and 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0:
                    product_hits += 1
            else:
                edge_misses.append((row, col, "VOID"))
    return stage_hits / float(total_rays), product_hits, edge_misses


_CLEARANCE_DIRS = [
    Vector((1, 0, 0)), Vector((-1, 0, 0)),
    Vector((0, 1, 0)), Vector((0, -1, 0)),
    Vector((0, 0, 1)), Vector((0, 0, -1)),
    Vector((1, 1, 1)).normalized(), Vector((-1, 1, 1)).normalized(),
    Vector((1, -1, 1)).normalized(), Vector((-1, -1, 1)).normalized(),
    Vector((1, 1, -1)).normalized(), Vector((-1, 1, -1)).normalized(),
    Vector((1, -1, -1)).normalized(), Vector((-1, -1, -1)).normalized(),
]


def check_clearance(scene, depsgraph, cam_pos, min_clearance):
    if min_clearance <= 0:
        return True, 999.0, None
    best_dist = 999.0
    best_obj = None
    max_d = min_clearance * 2.5
    for d in _CLEARANCE_DIRS:
        hit, loc, _, _, obj, _ = scene.ray_cast(depsgraph, cam_pos, d, distance=max_d)
        if hit:
            dist = (loc - cam_pos).length
            if dist < best_dist:
                best_dist = dist
                best_obj = obj.name if obj else None
    return best_dist >= min_clearance, best_dist, best_obj


def validate_shot(scene, camera, products, hero_vis_names, shot, start, stop, transforms, min_cov, min_clearance, strict_medium=True, stage_guard=None):
    tracked = [obj for obj in scene.objects if obj.name in transforms[start]]
    product_names = hero_vis_names
    worst_cov = 1.0
    worst_clearance = 999.0
    worst_clearance_obj = None
    min_prod_hits = 999

    # Dense check frames across the shot (every 6th frame for 45s one-take, every 4th for short shots)
    chk_step = 6 if (stop - start) > 600 else 4
    check_frames = sorted(set(range(start, stop + 1, chk_step)) | {start, stop})
    for frame in check_frames:
        scene.frame_set(frame)
        assert scene.camera == camera, f"{shot['name']} f{frame}: camera binding mismatch ({scene.camera})"
        if frame in transforms:
            for obj in tracked:
                if obj.matrix_world != transforms[frame][obj.name]:
                    raise AssertionError(f"{shot['name']} f{frame}: non-camera object mutated: {obj.name}")
        depsgraph = bpy.context.evaluated_depsgraph_get()

        cam_pos = camera.matrix_world.translation
        ok_clr, dist, clr_obj = check_clearance(scene, depsgraph, cam_pos, min_clearance)
        if dist < worst_clearance:
            worst_clearance = dist
            worst_clearance_obj = clr_obj
        if not ok_clr:
            raise AssertionError(
                f"{shot['name']} f{frame}: camera clearance violation ({dist:.4f}m < {min_clearance}m) near {clr_obj}"
            )

        if shot["size"] == "medium" and strict_medium:
            margin = shot.get("medium_margin", 0.025)
            for product in products:
                ev = product.evaluated_get(depsgraph)
                for pt in ev.bound_box:
                    uv = world_to_camera_view(scene, camera, ev.matrix_world @ Vector(pt))
                    if not (uv.z > 0 and margin < uv.x < 1.0 - margin and margin < uv.y < 1.0 - margin):
                        raise AssertionError(
                            f"{shot['name']} f{frame}: medium framing out of margin for {product.name}: uv=({uv.x:.3f}, {uv.y:.3f}, z={uv.z:.3f})"
                        )

        ratio, prod_hits, misses = set_coverage(scene, camera, depsgraph, product_names, stage_guard=stage_guard)
        worst_cov = min(worst_cov, ratio)
        min_prod_hits = min(min_prod_hits, prod_hits)
        shot_cov = shot.get("min_set_coverage", min_cov)
        if ratio < shot_cov:
            raise AssertionError(
                f"{shot['name']} f{frame}: set coverage {ratio:.3f} < {shot_cov:.3f} (misses={misses[:5]})"
            )
        min_hits_req = shot.get("min_product_hits", 2 if shot["size"] != "transition" else 0)
        if prod_hits < min_hits_req:
            raise AssertionError(
                f"{shot['name']} f{frame}: product visibility hits {prod_hits} < {min_hits_req}"
            )

    print(
        f"  [OK] {shot['name']} ({start}-{stop}) cov>={worst_cov:.3f} clr>={worst_clearance:.3f}m({worst_clearance_obj}) prod_hits>={min_prod_hits}",
        flush=True,
    )
    return {
        "name": shot["name"],
        "start": start,
        "stop": stop,
        "size": shot["size"],
        "min_set_coverage": round(worst_cov, 4),
        "min_clearance_m": round(worst_clearance, 4),
        "min_product_hits": min_prod_hits,
    }


def resolve_eevee_engine(scene):
    """Return the EEVEE engine identifier for the running Blender version (5.3: BLENDER_EEVEE, 4.2: BLENDER_EEVEE_NEXT)."""
    available = [e.identifier for e in scene.render.bl_rna.properties["engine"].enum_items]
    if "BLENDER_EEVEE" in available:
        return "BLENDER_EEVEE"
    if "BLENDER_EEVEE_NEXT" in available:
        return "BLENDER_EEVEE_NEXT"
    return "BLENDER_EEVEE" if bpy.app.version >= (5, 0, 0) else "BLENDER_EEVEE_NEXT"


def snapshot_eevee_settings(scene):
    """Capture a concise, serializable snapshot of EEVEE, color management, and compositor settings."""
    e = scene.eevee
    vs = scene.view_settings
    comp_grp = getattr(scene, "compositing_node_group", None)
    return {
        "engine": scene.render.engine,
        "taa_render_samples": int(getattr(e, "taa_render_samples", 64)),
        "use_raytracing": bool(getattr(e, "use_raytracing", False)),
        "ray_tracing_method": str(getattr(e, "ray_tracing_method", "")),
        "use_shadows": bool(getattr(e, "use_shadows", False)),
        "shadow_resolution_scale": round(float(getattr(e, "shadow_resolution_scale", 1.0)), 4),
        "use_fast_gi": bool(getattr(e, "use_fast_gi", False)),
        "use_taa_reprojection": bool(getattr(e, "use_taa_reprojection", False)),
        "use_overscan": bool(getattr(e, "use_overscan", False)),
        "overscan_size": round(float(getattr(e, "overscan_size", 0.0)), 3),
        "view_transform": str(vs.view_transform),
        "look": str(vs.look),
        "exposure": round(float(vs.exposure), 5),
        "gamma": round(float(vs.gamma), 5),
        "compositor_group": comp_grp.name if comp_grp else "",
    }


def configure_eevee_inherit_master(scene, eevee_cfg):
    """Switch/ensure EEVEE while strictly inheriting master materials, lights, color management, world, and EEVEE params.

    - If the master .blend is already configured for EEVEE, preserve all tuned EEVEE, lighting,
      color management, and compositor settings (only lifting taa_render_samples to >= min_render_samples if below).
    - If the master .blend came from legacy Cycles, switch to EEVEE without resetting materials,
      lights, world, compositor, or color management, and turn on essential EEVEE raytracing/shadows/GI defaults.
    """
    cfg = eevee_cfg or {}
    target_engine = resolve_eevee_engine(scene)
    orig_engine = scene.render.engine
    master_was_eevee = orig_engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
    scene.render.engine = target_engine

    e = scene.eevee
    min_samples = max(64, int(cfg.get("min_render_samples", 64)))
    fallback_samples = max(min_samples, int(cfg.get("fallback_render_samples", 64)))

    if master_was_eevee:
        # Strictly inherit master's tuned EEVEE settings; only guard minimum required flags & formal samples
        if hasattr(e, "use_raytracing") and not e.use_raytracing:
            e.use_raytracing = True
        if hasattr(e, "use_shadows") and not e.use_shadows:
            e.use_shadows = True
        if hasattr(e, "taa_render_samples") and int(e.taa_render_samples) < min_samples:
            e.taa_render_samples = min_samples
        mode = "inherited_master_eevee"
    else:
        # Legacy Cycles master -> enable EEVEE quality features without re-initializing lights/materials/world/compositor
        if hasattr(e, "use_raytracing"):
            e.use_raytracing = True
        if hasattr(e, "use_shadows"):
            e.use_shadows = True
        if hasattr(e, "use_fast_gi"):
            e.use_fast_gi = True
        if hasattr(e, "use_taa_reprojection"):
            e.use_taa_reprojection = True
        if hasattr(e, "use_overscan"):
            e.use_overscan = True
        if hasattr(e, "overscan_size") and float(e.overscan_size) < 5.0:
            e.overscan_size = 5.0
        if hasattr(e, "taa_render_samples"):
            e.taa_render_samples = max(int(e.taa_render_samples), fallback_samples)
        # Preserve master AgX / exposure / look; only upgrade bare Standard if unconfigured
        if scene.view_settings.view_transform in ("", "Standard"):
            try:
                scene.view_settings.view_transform = "AgX"
            except Exception:
                pass
        mode = f"migrated_from_{orig_engine}"

    snap = snapshot_eevee_settings(scene)
    snap["inherit_mode"] = mode
    snap["orig_engine"] = orig_engine
    print(
        f"  [EEVEE] engine={snap['engine']} mode={mode} samples={snap['taa_render_samples']} "
        f"rt={snap['use_raytracing']}({snap['ray_tracing_method']}) shadows={snap['use_shadows']} "
        f"view={snap['view_transform']}/{snap['look']} exp={snap['exposure']}",
        flush=True,
    )
    return snap


def render_variant_previews(scene, variant_idx, variant, preview_dir, preview_cfg):
    """Render start/mid/end frames of each shot with actual EEVEE (in-memory only).

    Preserves raytracing, shadows, color management, lighting, and compositor identically to final delivery;
    only temporarily adjusts preview resolution and EEVEE TAA render samples (>= 32).
    """
    cam_dir = preview_dir / f"Cam{variant_idx:02d}"
    cam_dir.mkdir(parents=True, exist_ok=True)

    r = scene.render
    e = scene.eevee
    old = {
        "res_x": r.resolution_x,
        "res_y": r.resolution_y,
        "res_pct": r.resolution_percentage,
        "taa_render_samples": int(getattr(e, "taa_render_samples", 64)),
        "filepath": r.filepath,
        "file_format": r.image_settings.file_format,
        "color_mode": r.image_settings.color_mode,
    }

    try:
        aspect = old["res_x"] / max(1, old["res_y"])
        pw = int(preview_cfg.get("width", 480))
        ph = max(16, int(round(pw / aspect / 2) * 2))
        r.resolution_x = pw
        r.resolution_y = ph
        r.resolution_percentage = 100
        # Spec: approval preview starts at >= 32 samples while keeping identical RT/shadows/compositor
        preview_samples = max(32, int(preview_cfg.get("samples", 32)))
        if hasattr(e, "taa_render_samples"):
            e.taa_render_samples = min(old["taa_render_samples"], preview_samples) if old["taa_render_samples"] >= 32 else preview_samples
        r.image_settings.file_format = "PNG"
        r.image_settings.color_mode = "RGB"

        cuts = variant["cuts"]
        rendered = []
        is_one_take = (len(variant["shots"]) == 1)
        for s_idx, (shot, start, next_start) in enumerate(zip(variant["shots"], cuts, cuts[1:]), 1):
            stop = next_start - 1
            if is_one_take:
                # 8 evenly spaced timeline checkpoints across 45s (includes tag="mid" for gallery compatibility)
                span = max(1, stop - start)
                fracs = [
                    ("01s", 0.01), ("07s", 0.15), ("13s", 0.29), ("mid", 0.43),
                    ("26s", 0.57), ("32s", 0.71), ("38s", 0.85), ("44s", 0.99),
                ]
                frames = [(tag, int(round(start + span * f))) for tag, f in fracs]
            else:
                frames = [
                    ("start", start + min(3, (stop - start) // 6)),
                    ("mid", (start + stop) // 2),
                    ("end", stop - min(3, (stop - start) // 6)),
                ]
            shot_imgs = []
            for tag, fr in frames:
                out_png = cam_dir / f"S{s_idx:02d}_{tag}_f{fr:04d}.png"
                scene.frame_set(fr)
                r.filepath = str(out_png)
                bpy.ops.render.render(write_still=True)
                shot_imgs.append({"tag": tag, "frame": fr, "path": str(out_png)})
            rendered.append({"shot": shot["name"], "start": start, "stop": stop, "frames": shot_imgs})
        return rendered
    finally:
        r.resolution_x = old["res_x"]
        r.resolution_y = old["res_y"]
        r.resolution_percentage = old["res_pct"]
        if hasattr(e, "taa_render_samples"):
            e.taa_render_samples = old["taa_render_samples"]
        r.filepath = old["filepath"]
        r.image_settings.file_format = old["file_format"]
        r.image_settings.color_mode = old["color_mode"]


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    skip_render = "--skip-render" in args
    pos_args = [a for a in args if not a.startswith("--")]
    plan_file = Path(pos_args[0])
    output_dir = Path(pos_args[1])
    preview_dir = Path(pos_args[2]) if len(pos_args) > 2 else None

    output_dir.mkdir(parents=True, exist_ok=True)
    if preview_dir:
        preview_dir.mkdir(parents=True, exist_ok=True)

    plan = json.loads(plan_file.read_text(encoding="utf-8-sig"))
    scene = bpy.context.scene
    original = scene.camera
    assert original is not None, "Scene has no active camera"

    products = [scene.objects[name] for name in plan["products"] if name in scene.objects]
    assert products, "No valid products found in plan"
    hero_vis_names = {obj.name for obj in products}
    for hname in plan.get("hero_names", []):
        if hname in scene.objects:
            hero_vis_names.add(hname)
    for cname in plan.get("hero_collections", []):
        if cname in bpy.data.collections:
            for obj in bpy.data.collections[cname].all_objects:
                if obj.type == "MESH":
                    hero_vis_names.add(obj.name)

    scene.frame_start = plan.get("frame_start", 1)
    scene.frame_end = plan.get("frame_end", 1080)
    scene.render.fps = plan.get("fps", 24)
    if "resolution" in plan:
        scene.render.resolution_x = plan["resolution"][0]
        scene.render.resolution_y = plan["resolution"][1]
        scene.render.resolution_percentage = plan.get("resolution_percentage", 100)

    origin = Vector(plan["origin"])
    variants = plan["variants"]
    assert len(variants) == 4, "Plan must define exactly 4 variants (Cam01..Cam04)"
    names = [shot["name"] for v in variants for shot in v["shots"]]
    assert len(names) == len(set(names)), "Plan shot names must be unique across Cam01..Cam04"

    # Record non-camera transforms across frame range to guarantee zero scene mutation
    tracked = [obj for obj in scene.objects if obj.type != "CAMERA"]
    has_non_cam_anim = any(obj.animation_data and obj.animation_data.action for obj in tracked)
    transforms = {}
    if has_non_cam_anim:
        t_step = 6 if (scene.frame_end - scene.frame_start) > 600 else 4
        t_frames = sorted(set(range(scene.frame_start, scene.frame_end + 1, t_step)) | {scene.frame_start, scene.frame_end})
        for fr in t_frames:
            scene.frame_set(fr)
            transforms[fr] = {obj.name: obj.matrix_world.copy() for obj in tracked}
    else:
        scene.frame_set(scene.frame_start)
        base_tf = {obj.name: obj.matrix_world.copy() for obj in tracked}
        for fr in range(scene.frame_start, scene.frame_end + 1):
            transforms[fr] = base_tf

    eevee_snap = configure_eevee_inherit_master(scene, plan.get("eevee", {}))

    # Pack all external images so delivered .blend files are 100% standalone
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print(f"  [WARN] pack_all warning: {e}", flush=True)

    # Clear existing camera-bound markers
    for marker in list(scene.timeline_markers):
        if marker.camera:
            scene.timeline_markers.remove(marker)

    bpy.context.preferences.filepaths.save_version = 0

    min_cov = plan.get("min_set_coverage", 1.0)
    min_clearance = plan.get("min_clearance", 0.04)
    strict_medium = plan.get("strict_medium", True)
    stage_guard = plan.get("stage_guard")
    if stage_guard:
        stage_guard = dict(stage_guard)
        stage_guard["_right_h"] = Vector(stage_guard["right_h"]).normalized()
        stage_guard["_fwd_h"] = Vector(stage_guard["fwd_h"]).normalized()

    summary = {
        "plan": str(plan_file),
        "render_engine": eevee_snap["engine"],
        "eevee": eevee_snap,
        "variants": [],
    }
    for idx, variant in enumerate(variants, 1):
        t0 = time.time()
        dest = output_dir / f"Cam{idx:02d}.blend"
        cuts = variant["cuts"]
        n_shots = len(variant["shots"])
        assert cuts == sorted(set(cuts)) and len(cuts) == n_shots + 1, f"Cam{idx:02d}: cuts length must equal shots + 1"
        assert cuts[0] == scene.frame_start and cuts[-1] == scene.frame_end + 1, f"Cam{idx:02d}: cuts must span {scene.frame_start}..{scene.frame_end+1}"
        if n_shots > 1:
            assert {"medium", "detail"} <= {s["size"] for s in variant["shots"]}, f"Cam{idx:02d}: multi-shot must include both medium and detail shots"

        print(f"=== Building Cam{idx:02d}.blend (shots={n_shots}, cuts={cuts}) ===", flush=True)
        cameras = []
        shot_reports = []
        bind_marker = (n_shots > 1)
        for shot, start, next_start in zip(variant["shots"], cuts, cuts[1:]):
            cam = make_shot(scene, original, origin, shot, start, next_start - 1, bind_marker=bind_marker)
            cameras.append(cam)
            if not bind_marker:
                scene.camera = cam
            rep = validate_shot(
                scene, cam, products, hero_vis_names, shot, start, next_start - 1,
                transforms, min_cov, min_clearance, strict_medium=strict_medium, stage_guard=stage_guard,
            )
            shot_reports.append(rep)

        scene.camera = cameras[0]
        scene.frame_set(scene.frame_start)
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type == "VIEW_3D" and area.spaces.active.region_3d.view_perspective == "CAMERA":
                    area.spaces.active.camera = scene.camera

        bpy.ops.wm.save_as_mainfile(filepath=str(dest), relative_remap=False, copy=True)
        print(f"  [SAVED] {dest} ({dest.stat().st_size / (1024*1024):.1f} MB) in {time.time() - t0:.1f}s", flush=True)

        rendered = []
        if preview_dir and not skip_render:
            t_r = time.time()
            rendered = render_variant_previews(scene, idx, variant, preview_dir, plan.get("preview", {}))
            n_frames = sum(len(x["frames"]) for x in rendered)
            print(f"  [RENDERED] Cam{idx:02d} {n_frames} preview frames in {time.time() - t_r:.1f}s", flush=True)

        summary["variants"].append({
            "cam": f"Cam{idx:02d}",
            "blend": str(dest),
            "cuts": cuts,
            "shots": shot_reports,
            "rendered": rendered,
        })

        # Clean up this variant's cameras & markers before next variant
        for marker in list(scene.timeline_markers):
            if marker.camera in cameras:
                scene.timeline_markers.remove(marker)
        for cam in cameras:
            data = cam.data
            actions = set()
            if cam.animation_data and cam.animation_data.action:
                actions.add(cam.animation_data.action)
            if data.animation_data and data.animation_data.action:
                actions.add(data.animation_data.action)
            bpy.data.objects.remove(cam, do_unlink=True)
            bpy.data.cameras.remove(data)
            for act in actions:
                if act and not act.users:
                    bpy.data.actions.remove(act)

    if preview_dir:
        (preview_dir / "build_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print("ALL_VARIANTS_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
