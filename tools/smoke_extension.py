"""Run inside Blender with --python-exit-code 1 after building the ZIP."""
from pathlib import Path
import json
import sys
import tempfile
import time
import zipfile

import bpy

root = Path(__file__).resolve().parents[1]
temp = Path(tempfile.mkdtemp(prefix="bc-smoke-", dir=root / "workspace"))
print("Test output:", temp, flush=True)
archive, = (root / "workspace/dist").glob("blendercreator_pipeline-*.zip")
with zipfile.ZipFile(archive) as package:
    package.extractall(temp / "blendercreator_pipeline")
sys.path.insert(0, str(temp))
import blendercreator_pipeline as addon

addon.register()
try:
    bpy.context.window_manager.bc_output = str(temp / "test output")
    assert bpy.ops.blendercreator.run(mode="DEMO") == {'FINISHED'}
    bpy.app.timers.unregister(addon._poll)
    while addon._poll():
        time.sleep(0.5)
    job = addon._job
    assert job.status == "Complete", (job.status, job.folder)
    report = json.loads((job.folder / "verify_report.json").read_text(encoding="utf8"))
    assert report["verified"] and report["consistency_4cam"]
    print("PASS: four camera projects verified", flush=True)
finally:
    addon.unregister()
