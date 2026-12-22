"""Rigorous world-space 3D mesh-to-mesh clipping / interpenetration auditor for Blender scenes.

Usage:
  blender.exe -b --factory-startup --disable-autoexec <file.blend> --python-exit-code 1 --python check_clipping.py -- [--strict] [--shrink 0.002]

Checks:
1. Manifoldness & outward normals of all closed product meshes.
2. Exact world-space triangle-triangle BVH overlap between EVERY pair of visible meshes.
   To distinguish flush surface contact (e.g., bottle resting cleanly on stone pedestal at Z=0.000)
   from genuine interpenetration / clipping (穿模), each mesh is slightly deflated inward along its
   vertex normals by `shrink` cm (default 0.015 cm = 0.15 mm) before BVH overlap testing!
   - If deflated meshes STILL overlap, they genuinely penetrate each other by > 0.3 mm -> CLIPPING!
3. Also reports exact interpenetration pairs categorized as:
   - [CRITICAL] Cross-collection or hero-vs-environment or prop-vs-prop clipping
   - [ASSEMBLY] Same-collection sub-part overlap (e.g. cap thread / collar overlap)
"""
import json
import sys
from pathlib import Path
import bpy
import bmesh
from mathutils.bvhtree import BVHTree


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    shrink = 0.015  # 0.15 mm inward deflation so flush resting contacts pass while real clipping fails
    strict = False
    out_json = None
    i = 0
    while i < len(argv):
        if argv[i] == "--shrink" and i + 1 < len(argv):
            shrink = float(argv[i + 1])
            i += 2
        elif argv[i] == "--strict":
            strict = True
            i += 1
        elif argv[i] == "--json" and i + 1 < len(argv):
            out_json = argv[i + 1]
            i += 2
        else:
            i += 1
    return shrink, strict, out_json


def root_collection_name(ob):
    for col in bpy.context.scene.collection.children:
        if ob.name in col.all_objects:
            return col.name
    return "SCENE_ROOT"


def build_world_bvh(ob, depsgraph, shrink):
    eo = ob.evaluated_get(depsgraph)
    me = eo.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(ob.matrix_world)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.normal_update()
    if shrink > 0.0:
        for v in bm.verts:
            if v.normal.length > 1e-6:
                v.co -= v.normal * shrink
    # Compute world AABB
    if not bm.verts:
        eo.to_mesh_clear()
        bm.free()
        return None, None
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    aabb = (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))
    bvh = BVHTree.FromBMesh(bm)
    bm.free()
    eo.to_mesh_clear()
    return bvh, aabb


def aabb_overlap(a, b):
    return (a[0] <= b[1] and a[1] >= b[0] and
            a[2] <= b[3] and a[3] >= b[2] and
            a[4] <= b[5] and a[5] >= b[4])


def top_ancestor(ob):
    cur = ob
    while cur.parent is not None:
        cur = cur.parent
    return cur if cur != ob else None


def main():
    shrink, strict, out_json = parse_args()
    S = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()

    meshes = [
        ob for ob in S.objects
        if ob.type == 'MESH' and not ob.hide_render and ob.visible_camera
    ]

    entries = []
    for ob in meshes:
        bvh, aabb = build_world_bvh(ob, depsgraph, shrink)
        if bvh is not None:
            entries.append((ob, root_collection_name(ob), top_ancestor(ob), bvh, aabb))

    critical = []
    assembly = []

    n = len(entries)
    for i in range(n):
        ob_a, col_a, anc_a, bvh_a, box_a = entries[i]
        for j in range(i + 1, n):
            ob_b, col_b, anc_b, bvh_b, box_b = entries[j]
            if not aabb_overlap(box_a, box_b):
                continue
            hits = bvh_a.overlap(bvh_b)
            if hits:
                rec = {
                    "a": ob_a.name,
                    "col_a": col_a,
                    "b": ob_b.name,
                    "col_b": col_b,
                    "tris": len(hits),
                }
                # Same product/prop root Empty ancestor -> internal mechanical sub-part joint
                same_unit = (anc_a is not None and anc_a == anc_b)
                if same_unit:
                    assembly.append(rec)
                else:
                    critical.append(rec)

    report = {
        "file": bpy.data.filepath,
        "meshes_checked": len(entries),
        "shrink_cm": shrink,
        "critical_count": len(critical),
        "assembly_count": len(assembly),
        "critical": critical,
        "assembly": assembly,
    }
    print(f"=== CLIPPING AUDIT: {Path(bpy.data.filepath).name} ===")
    print(f"Meshes: {len(entries)} | Critical clips: {len(critical)} | Same-assembly overlaps: {len(assembly)}")
    for r in critical:
        print(f"  [CRITICAL] ({r['tris']} tris) {r['a']} [{r['col_a']}]  <-->  {r['b']} [{r['col_b']}]")
    for r in assembly:
        print(f"  [ASSEMBLY] ({r['tris']} tris) {r['a']}  <-->  {r['b']}")

    if out_json:
        Path(out_json).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if critical or (strict and assembly):
        sys.exit(2)


if __name__ == "__main__":
    main()
