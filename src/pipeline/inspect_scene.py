"""Inspect a Blender scene and dump structured geometry/camera metadata as JSON."""

import json
import math
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector


def world_bbox(obj, depsgraph):
    ev = obj.evaluated_get(depsgraph)
    pts = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    mn = [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)]
    mx = [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)]
    center = [round((a + b) * 0.5, 4) for a, b in zip(mn, mx)]
    size = [round(b - a, 4) for a, b in zip(mn, mx)]
    return {"min": mn, "max": mx, "center": center, "size": size}


def ray_coverage(scene, cam, depsgraph):
    corners = cam.data.view_frame(scene=scene)
    left, right = min(p.x for p in corners), max(p.x for p in corners)
    bottom, top = min(p.y for p in corners), max(p.y for p in corners)
    hits = 0
    hit_objs = {}
    for row in range(9):
        for col in range(9):
            ray = Vector((
                left + (right - left) * col / 8,
                bottom + (top - bottom) * row / 8,
                corners[0].z,
            ))
            direction = cam.matrix_world.to_3x3() @ ray.normalized()
            hit, loc, _, _, obj, _ = scene.ray_cast(
                depsgraph, cam.matrix_world.translation, direction
            )
            if hit:
                hits += 1
                hit_objs[obj.name] = hit_objs.get(obj.name, 0) + 1
    return round(hits / 81.0, 4), sorted(hit_objs.items(), key=lambda x: -x[1])[:20]


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out_path = Path(args[0]) if args else None

    scene = bpy.context.scene
    scene.frame_set(scene.frame_start)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    cam = scene.camera

    cam_info = None
    if cam:
        mw = cam.matrix_world
        loc = mw.translation
        fwd = (mw.to_3x3() @ Vector((0, 0, -1))).normalized()
        right = (mw.to_3x3() @ Vector((1, 0, 0))).normalized()
        up = (mw.to_3x3() @ Vector((0, 1, 0))).normalized()
        hit, hit_loc, _, _, hit_obj, _ = scene.ray_cast(depsgraph, loc, fwd)
        cov, top_hits = ray_coverage(scene, cam, depsgraph)
        cam_info = {
            "name": cam.name,
            "location": [round(v, 4) for v in loc],
            "forward": [round(v, 4) for v in fwd],
            "right": [round(v, 4) for v in right],
            "up": [round(v, 4) for v in up],
            "lens": round(cam.data.lens, 3),
            "sensor_width": round(cam.data.sensor_width, 3),
            "dof_use": cam.data.dof.use_dof,
            "dof_focus_distance": round(cam.data.dof.focus_distance, 4),
            "dof_fstop": round(cam.data.dof.aperture_fstop, 3),
            "center_hit": hit,
            "center_hit_loc": [round(v, 4) for v in hit_loc] if hit else None,
            "center_hit_obj": hit_obj.name if hit and hit_obj else None,
            "center_hit_dist": round((hit_loc - loc).length, 4) if hit else None,
            "set_coverage": cov,
            "top_hit_objects": top_hits,
        }

    meshes = []
    lights = []
    animated = []
    for obj in scene.objects:
        if obj.animation_data and obj.animation_data.action:
            animated.append(obj.name)
        if obj.type == "MESH" and not obj.hide_render:
            bb = world_bbox(obj, depsgraph)
            vol = bb["size"][0] * bb["size"][1] * bb["size"][2]
            colls = [c.name for c in obj.users_collection]
            # Check center screen UV from original cam
            uv = None
            if cam:
                v = world_to_camera_view(scene, cam, Vector(bb["center"]))
                uv = [round(v.x, 3), round(v.y, 3), round(v.z, 3)]
            meshes.append({
                "name": obj.name,
                "collections": colls,
                "bbox": bb,
                "vol": round(vol, 6),
                "uv": uv,
                "verts": len(obj.data.vertices),
            })
        elif obj.type == "LIGHT" and not obj.hide_render:
            lights.append({
                "name": obj.name,
                "light_type": obj.data.type,
                "location": [round(v, 4) for v in obj.matrix_world.translation],
                "energy": round(obj.data.energy, 2),
                "size": round(getattr(obj.data, "size", 0.0), 4),
            })

    meshes.sort(key=lambda m: -m["vol"])
    images = [
        {
            "name": img.name,
            "filepath": img.filepath,
            "packed": img.packed_file is not None,
            "size": list(img.size),
        }
        for img in bpy.data.images
        if img.name not in ("Render Result", "Viewer Node")
    ]

    report = {
        "blend": bpy.data.filepath,
        "version": list(bpy.data.version),
        "render": {
            "engine": scene.render.engine,
            "res_x": scene.render.resolution_x,
            "res_y": scene.render.resolution_y,
            "res_pct": scene.render.resolution_percentage,
            "fps": scene.render.fps,
            "frame_start": scene.frame_start,
            "frame_end": scene.frame_end,
            "eevee_samples": getattr(scene.eevee, "taa_render_samples", None),
            "eevee_raytracing": getattr(scene.eevee, "use_raytracing", None),
            "eevee_shadows": getattr(scene.eevee, "use_shadows", None),
            "view_transform": scene.view_settings.view_transform,
            "cycles_device": scene.cycles.device,
            "cycles_samples": scene.cycles.samples,
            "use_denoising": scene.cycles.use_denoising,
            "use_light_tree": scene.cycles.use_light_tree,
            "clamp_indirect": scene.cycles.sample_clamp_indirect,
        },
        "camera": cam_info,
        "animated_objects": animated,
        "mesh_count": len(meshes),
        "meshes": meshes,
        "lights": lights,
        "images": images,
        "collections": [c.name for c in bpy.data.collections],
    }

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Wrote inspection to {out_path} ({len(meshes)} meshes)")
    else:
        print(text)


if __name__ == "__main__":
    main()
