"""Blender subprocess for update_review_html.py eevee. Never save the source .blend."""

import sys
from pathlib import Path

import bpy


def render_preview(output: Path):
    scene = bpy.context.scene
    render = scene.render
    if render.engine not in {"BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"}:
        raise RuntimeError(f"Expected an upgraded EEVEE project, got {render.engine}")

    # The first shot is usually the establishing shot. Never sample across a cut.
    start = scene.frame_start
    next_cut = min(
        (m.frame for m in scene.timeline_markers if m.camera and start < m.frame <= scene.frame_end),
        default=scene.frame_end + 1,
    )
    frame = (start + next_cut - 1) // 2
    scene.frame_set(frame)
    if scene.camera is None:
        raise RuntimeError(f"No active camera at frame {frame}")

    # Keep the production look (including light tracing and compositing), but
    # prevent compositor File Output nodes from writing to production locations.
    tree = getattr(scene, "compositing_node_group", None) or getattr(scene, "node_tree", None)
    for group in [tree, *bpy.data.node_groups]:
        if group and group.type == "COMPOSITING":
            for node in group.nodes:
                if node.type == "OUTPUT_FILE":
                    node.mute = True
    scale = min(1.0, 480 / max(render.resolution_x, render.resolution_y))
    render.resolution_x = max(4, round(render.resolution_x * scale))
    render.resolution_y = max(4, round(render.resolution_y * scale))
    render.resolution_percentage = 100
    scene.eevee.taa_render_samples = 8
    render.image_settings.file_format = "JPEG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.quality = 72
    render.use_multiview = False
    render.filepath = str(output)
    if "FINISHED" not in bpy.ops.render.render(write_still=True):
        raise RuntimeError("EEVEE preview render cancelled")
    print(f"EEVEE_PREVIEW Cam01 frame={frame} size={render.resolution_x}x{render.resolution_y}")


if __name__ == "__main__":
    render_preview(Path(sys.argv[sys.argv.index("--") + 1]))
