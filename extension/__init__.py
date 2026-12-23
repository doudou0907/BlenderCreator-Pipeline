"""BlenderCreator sidebar. Tasks run in background Blender processes."""
import atexit
from pathlib import Path

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from .jobs import Job

_job = None


def _refresh():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _poll():
    try:
        running = _job.advance()
    except OSError as exc:
        _job.status = f"Launch failed: {exc}"
        running = False
    _refresh()
    return 0.6 if running else None


def _stop():
    if _job:
        _job.stop()


class BC_OT_run(bpy.types.Operator):
    bl_idname = "blendercreator.run"
    bl_label = "BlenderCreator"
    bl_description = "Run in a separate Blender process and save to a new output folder"

    mode: EnumProperty(items=[("DEMO", "Watch", ""), ("CAM", "Cameras", ""),
                              ("CHECK", "Mesh check", "")])

    def execute(self, context):
        global _job
        if bpy.app.timers.is_registered(_poll):
            self.report({'WARNING'}, "Another task is running")
            return {'CANCELLED'}
        wm = context.window_manager
        source = Path(bpy.data.filepath)
        if self.mode != "DEMO":
            if not source.is_file() or bpy.data.is_dirty:
                self.report({'ERROR'}, "Save your .blend before running")
                return {'CANCELLED'}
            if self.mode == "CAM" and not context.scene.camera:
                self.report({'ERROR'}, "Set an active scene camera first")
                return {'CANCELLED'}
        if not wm.bc_output.strip() or (wm.bc_output.startswith("//") and not bpy.data.filepath):
            self.report({'ERROR'}, "Choose an absolute output directory")
            return {'CANCELLED'}
        try:
            root = Path(bpy.path.abspath(wm.bc_output)).expanduser().resolve()
            _job = Job(bpy.app.binary_path, root, source, self.mode, wm.bc_frames)
            _job.advance()
        except OSError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        bpy.app.timers.register(_poll, first_interval=0.5, persistent=True)
        return {'FINISHED'}


class BC_OT_cancel(bpy.types.Operator):
    bl_idname = "blendercreator.cancel"
    bl_label = "Cancel job"
    bl_description = "Stop this background task and keep partial outputs"

    def execute(self, context):
        _stop()
        return {'FINISHED'}


class BC_PT_pipeline(bpy.types.Panel):
    bl_label = "BlenderCreator"
    bl_idname = "BC_PT_pipeline"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "BlenderCreator"

    def draw(self, context):
        layout = self.layout
        running = bpy.app.timers.is_registered(_poll)
        col = layout.column()
        col.enabled = not running
        col.prop(context.window_manager, "bc_output", text="Output")
        col.prop(context.window_manager, "bc_frames")
        col.operator("blendercreator.run", text="Try Watch Demo", icon='PLAY').mode = 'DEMO'
        col.separator()
        col.label(text="Saved scene")
        col.operator("blendercreator.run", text="Check Intersections", icon='VIEWZOOM').mode = 'CHECK'
        col.operator("blendercreator.run", text="Build 4 Cameras", icon='CAMERA_DATA').mode = 'CAM'
        if _job:
            box = layout.box()
            box.label(text=_job.status)
            if running:
                box.operator("blendercreator.cancel", icon='CANCEL')
            box.operator("wm.path_open", text="Open Output", icon='FILE_FOLDER').filepath = str(_job.folder)


classes = (BC_OT_run, BC_OT_cancel, BC_PT_pipeline)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.bc_output = StringProperty(
        subtype='DIR_PATH', default=str(Path.home() / 'BlenderCreator'))
    bpy.types.WindowManager.bc_frames = BoolProperty(name="Render 16 Cycles frames", default=False)
    atexit.register(_stop)


def unregister():
    atexit.unregister(_stop)
    _stop()
    if bpy.app.timers.is_registered(_poll):
        bpy.app.timers.unregister(_poll)
    del bpy.types.WindowManager.bc_output
    del bpy.types.WindowManager.bc_frames
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
