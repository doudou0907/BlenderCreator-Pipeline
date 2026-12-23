"""Package only the local camera tools. Run with Python 3.11+."""
from pathlib import Path
import tomllib
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "extension/blender_manifest.toml", "extension/__init__.py",
    "extension/jobs.py", "LICENSE", "examples/horology_workbench_atelier.py",
    "src/qa/check_clipping.py", "src/qa/verify_delivery.py",
    "src/pipeline/auto_plan_scene.py", "src/pipeline/build_cam_variants.py",
    "src/pipeline/render_cycles_multicam.py",
)


def build(directory):
    manifest = tomllib.loads((ROOT / FILES[0]).read_text(encoding="utf-8"))
    target = directory / f"{manifest['id']}-{manifest['version']}.zip"
    directory.mkdir(parents=True, exist_ok=True)
    with ZipFile(target, "w") as archive:
        for path in FILES:
            name = path.removeprefix("extension/")
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            data = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    return target


if __name__ == "__main__":
    print(build(ROOT / "workspace" / "dist"))
