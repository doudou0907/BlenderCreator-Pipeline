"""Render 4 canonical key frames per Cam01..Cam04 .blend in Blender Cycles."""
import argparse
import sys
from pathlib import Path
import bpy


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--scene-dir", required=True)
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--width", type=int, default=640)
    p.add_argument("--height", type=int, default=480)
    return p.parse_args(argv)


def activate_gpu(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 10
    scene.cycles.transmission_bounces = 10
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
                    scene.cycles.device = "GPU"
                    return
            except Exception:
                continue
    except Exception:
        pass


def main():
    args = parse_args()
    sdir = Path(args.scene_dir).resolve()
    prev_root = sdir / "preview_cycles"
    frames = [
        (12,   "S01_01s_f0012.png"),
        (314,  "S01_13s_f0314.png"),
        (616,  "S01_26s_f0616.png"),
        (1069, "S01_44s_f1069.png"),
    ]
    for ci in range(1, 5):
        cam_blends = sorted(sdir.glob(f"*Cam{ci:02d}.blend"))
        if len(cam_blends) > 1:
            raise ValueError(f"Ambiguous camera files: {cam_blends}")
        if not cam_blends:
            raise FileNotFoundError(f"Missing Cam{ci:02d}.blend in {sdir}")
        bpy.ops.wm.open_mainfile(filepath=str(cam_blends[0]))
        S = bpy.context.scene
        activate_gpu(S)
        S.cycles.samples = args.samples
        S.render.resolution_x = args.width
        S.render.resolution_y = args.height
        S.render.resolution_percentage = 100
        S.render.image_settings.file_format = "PNG"

        cam_out = prev_root / f"Cam{ci:02d}"
        cam_out.mkdir(parents=True, exist_ok=True)
        for fr, fname in frames:
            S.frame_set(fr)
            S.render.filepath = str(cam_out / fname)
            bpy.ops.render.render(write_still=True)
        print(f"RENDERED CYCLES 4-FRAME STRIP: {cam_blends[0].name} -> {cam_out}")


if __name__ == "__main__":
    main()
