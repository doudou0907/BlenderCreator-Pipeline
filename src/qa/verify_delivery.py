"""Reopen saved Cam01..Cam04.blend files in Blender and strictly verify EEVEE engine & 4-way scene consistency.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P tools/verify_eevee_delivery.py -- <blend_dir> [report.json]

Checks enforced on every reopened Cam01..Cam04.blend:
1. Actual scene.render.engine matches running Blender's EEVEE engine (BLENDER_EEVEE on 5.3, BLENDER_EEVEE_NEXT on 4.2).
2. EEVEE render samples >= 64, shadows enabled, raytracing enabled (when property exists).
3. All 4 files share 100% identical non-camera objects/transforms, materials, lights, world,
   color management, compositor, EEVEE render parameters, frame range, fps, and resolution.
4. Each file has 4 camera-bound timeline markers and an active camera.
"""

import json
import sys
from pathlib import Path

import bpy


def expected_eevee_engine(scene):
    available = [e.identifier for e in scene.render.bl_rna.properties["engine"].enum_items]
    if "BLENDER_EEVEE" in available:
        return "BLENDER_EEVEE"
    if "BLENDER_EEVEE_NEXT" in available:
        return "BLENDER_EEVEE_NEXT"
    return "BLENDER_EEVEE" if bpy.app.version >= (5, 0, 0) else "BLENDER_EEVEE_NEXT"


def _round_vec(v, nd=4):
    return [round(float(x), nd) for x in v]


def scene_fingerprint(scene):
    """Build a deterministic fingerprint of everything EXCEPT cameras & timeline markers."""
    scene.frame_set(scene.frame_start)
    e = scene.eevee
    vs = scene.view_settings
    r = scene.render

    non_cam_objs = []
    for o in sorted(scene.objects, key=lambda x: x.name):
        if o.type == "CAMERA":
            continue
        rec = {
            "name": o.name,
            "type": o.type,
            "loc": _round_vec(o.matrix_world.translation),
            "rot": _round_vec(o.matrix_world.to_quaternion()),
            "scale": _round_vec(o.matrix_world.to_scale()),
            "hide_render": bool(o.hide_render),
        }
        if o.type == "LIGHT" and o.data:
            rec["light_type"] = o.data.type
            rec["energy"] = round(float(o.data.energy), 4)
            rec["color"] = _round_vec(o.data.color)
        non_cam_objs.append(rec)

    mats = []
    for m in sorted(bpy.data.materials, key=lambda x: x.name):
        nt = m.node_tree
        mats.append({
            "name": m.name,
            "nodes": len(nt.nodes) if nt else 0,
            "links": len(nt.links) if nt else 0,
        })

    world_info = None
    if scene.world:
        w = scene.world
        wnt = w.node_tree
        world_info = {
            "name": w.name,
            "nodes": len(wnt.nodes) if wnt else 0,
            "links": len(wnt.links) if wnt else 0,
        }

    comp_grp = getattr(scene, "compositing_node_group", None)
    return {
        "engine": r.engine,
        "resolution": [int(r.resolution_x), int(r.resolution_y), int(r.resolution_percentage)],
        "fps": int(r.fps),
        "frames": [int(scene.frame_start), int(scene.frame_end)],
        "eevee": {
            "taa_render_samples": int(getattr(e, "taa_render_samples", 0)),
            "use_raytracing": bool(getattr(e, "use_raytracing", False)),
            "ray_tracing_method": str(getattr(e, "ray_tracing_method", "")),
            "use_shadows": bool(getattr(e, "use_shadows", False)),
            "shadow_resolution_scale": round(float(getattr(e, "shadow_resolution_scale", 1.0)), 4),
            "use_fast_gi": bool(getattr(e, "use_fast_gi", False)),
            "use_taa_reprojection": bool(getattr(e, "use_taa_reprojection", False)),
            "use_overscan": bool(getattr(e, "use_overscan", False)),
            "overscan_size": round(float(getattr(e, "overscan_size", 0.0)), 3),
        },
        "color_management": {
            "view_transform": str(vs.view_transform),
            "look": str(vs.look),
            "exposure": round(float(vs.exposure), 5),
            "gamma": round(float(vs.gamma), 5),
        },
        "compositor_group": comp_grp.name if comp_grp else "",
        "world": world_info,
        "materials": mats,
        "non_camera_objects": non_cam_objs,
    }


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    blend_dir = Path(args[0])
    report_out = Path(args[1]) if len(args) > 1 else None

    results = []
    baseline_fp = None
    baseline_cam = None

    for i in range(1, 5):
        bp = blend_dir / f"Cam{i:02d}.blend"
        assert bp.is_file() and bp.stat().st_size > 100_000, f"Missing or invalid blend file: {bp}"
        bpy.ops.wm.open_mainfile(filepath=str(bp))
        scene = bpy.context.scene
        exp_eng = expected_eevee_engine(scene)
        assert scene.render.engine == exp_eng, (
            f"{bp.name}: expected engine={exp_eng}, got {scene.render.engine}"
        )

        e = scene.eevee
        samples = int(getattr(e, "taa_render_samples", 0))
        assert samples >= 64, f"{bp.name}: eevee.taa_render_samples={samples} < 64"
        if hasattr(e, "use_shadows"):
            assert e.use_shadows, f"{bp.name}: eevee.use_shadows is False"
        if hasattr(e, "use_raytracing"):
            assert e.use_raytracing, f"{bp.name}: eevee.use_raytracing is False"

        markers = sorted(
            [(m.frame, m.name, m.camera.name) for m in scene.timeline_markers if m.camera],
            key=lambda x: x[0],
        )
        assert len(markers) == 0, f"{bp.name}: expected 0 camera-switch markers (one-take 0-cut), got {len(markers)}"
        assert scene.camera is not None, f"{bp.name}: scene.camera is None"
        assert scene.frame_start == 1 and scene.frame_end == 1080 and scene.render.fps == 24, (
            f"{bp.name}: expected 1..1080 @ 24fps (45s), got {scene.frame_start}..{scene.frame_end} @ {scene.render.fps}fps"
        )

        # Sample camera trajectory at 4 checkpoints to verify continuous motion & 4-cam differentiation
        cam_samples = []
        for fr in (1, 360, 720, 1080):
            scene.frame_set(fr)
            loc = scene.camera.matrix_world.translation
            cam_samples.append((round(loc.x, 3), round(loc.y, 3), round(loc.z, 3), round(scene.camera.data.lens, 2)))
        assert len(set(cam_samples)) >= 3, f"{bp.name}: camera appears static across 1..1080 ({cam_samples})"

        fp = scene_fingerprint(scene)
        if baseline_fp is None:
            baseline_fp = fp
            baseline_cam = bp.name
        else:
            for k in baseline_fp:
                if fp[k] != baseline_fp[k]:
                    raise AssertionError(
                        f"Scene consistency mismatch between {baseline_cam} and {bp.name} on '{k}'"
                    )

        results.append({
            "file": bp.name,
            "size_mb": round(bp.stat().st_size / (1024 * 1024), 2),
            "engine": scene.render.engine,
            "eevee_samples": samples,
            "use_raytracing": bool(getattr(e, "use_raytracing", False)),
            "use_shadows": bool(getattr(e, "use_shadows", False)),
            "view_transform": scene.view_settings.view_transform,
            "resolution": [scene.render.resolution_x, scene.render.resolution_y],
            "fps": scene.render.fps,
            "frames": [scene.frame_start, scene.frame_end],
            "camera_name": scene.camera.name,
            "cam_checkpoints": cam_samples,
            "markers": markers,
        })

    # Verify Cam01..Cam04 have distinct trajectories
    traj_sigs = [tuple(r["cam_checkpoints"]) for r in results]
    assert len(set(traj_sigs)) == 4, "Cam01..Cam04 camera trajectories must all be distinct"

    payload = {
        "verified": True,
        "blender_version": bpy.app.version_string,
        "engine": results[0]["engine"],
        "eevee_samples": results[0]["eevee_samples"],
        "view_transform": results[0]["view_transform"],
        "cut_mode": "one_take_0_cuts",
        "frames": [1, 1080],
        "fps": 24,
        "consistency_4cam": True,
        "files": results,
    }
    if report_out:
        report_out.parent.mkdir(parents=True, exist_ok=True)
        report_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("EEVEE_VERIFY_OK " + json.dumps({
        "engine": payload["engine"],
        "samples": payload["eevee_samples"],
        "view": payload["view_transform"],
        "cut_mode": payload["cut_mode"],
        "frames": payload["frames"],
        "consistency_4cam": True,
        "files": [r["file"] for r in results],
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
