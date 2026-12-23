"""Build isolated, sequential background Blender jobs. No network or shell."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def steps(binary, job, source, mode, render):
    prefix = [binary, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1"]

    def run(script, *args, scene=None):
        return [*prefix, *([str(scene)] if scene else []),
                "-P", str(ROOT / script), "--", *map(str, args)]

    if mode == "DEMO":
        source = job / "HOROLOGY_WORKBENCH.blend"
        yield "Build watch", run("examples/horology_workbench_atelier.py",
                                 "--output", job, "--no-render")
    if mode == "CHECK":
        yield "Check meshes", run("src/qa/check_clipping.py", "--json",
                                  job / "clip_report.json", scene=source)
        return
    plan = job / "plan.json"
    yield "Plan paths", run("src/pipeline/auto_plan_scene.py", "000001",
                            source.stem, plan, scene=source)
    yield "Build cameras", run("src/pipeline/build_cam_variants.py", plan, job,
                               job / "preview", "--skip-render", scene=source)
    yield "Verify files", run("src/qa/verify_delivery.py", job, job / "verify_report.json")
    if render:
        yield "Render 16 frames", run("src/pipeline/render_cycles_multicam.py",
                                      "--scene-dir", job, "--samples", "32")


class Job:
    def __init__(self, binary, root, source, mode, render):
        root.mkdir(parents=True, exist_ok=True)
        self.folder = Path(tempfile.mkdtemp(prefix=mode.lower() + "-", dir=root))
        self.queue = list(steps(binary, self.folder, source, mode, render))
        self.total = len(self.queue)
        self.proc = None
        self.status = "Ready"
        self.cancelled = False

    def advance(self):
        if self.proc is not None:
            code = self.proc.poll()
            if code is None:
                return True
            self.proc = None
            if self.cancelled:
                self.status = "Cancelled"
                return False
            if code:
                self.status = ("Intersections found" if code == 2 and
                               (self.folder / "clip_report.json").exists()
                               else f"Failed ({code}) - see job.log")
                return False
        if not self.queue:
            self.status = "Complete"
            return False
        name, cmd = self.queue.pop(0)
        self.status = f"{self.total - len(self.queue)}/{self.total}  {name}"
        with (self.folder / "job.log").open("ab") as log:
            log.write(("\n--- " + name + " ---\n").encode())
            log.flush()
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log,
                                         stderr=subprocess.STDOUT,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.cancelled = True
            self.proc.terminate()
