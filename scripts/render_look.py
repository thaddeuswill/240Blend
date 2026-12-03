"""render_look.py - material look-dev renders (hero 3/4, side, interior cutaway) on top of setup_render.py.

    /root/venv-bpy42/bin/python tools/bpy_run.py build/car.blend scripts/render_look.py --nosave -- \
        --view hero|side|interior [--out PATH] [--samples N] [--res 1280x720] [--azimuth DEG] [--hdri PATH]

Always run with --nosave: the interior view builds a temporary cut-away copy of BODY_SHELL and hides objects in memory only.
Lighting/world/Cycles settings come from setup_render.py (Nishita sky when no HDRI; CPU fallback here).
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


ORIG = list(sys.argv)


def arg(flag, default=None, cast=str):
    a = ORIG[ORIG.index("--") + 1:] if "--" in ORIG else []
    return cast(a[a.index(flag) + 1]) if flag in a else default


def look_at(cam, target):
    for c in list(cam.constraints):
        cam.constraints.remove(c)
    t = cam.constraints.new("TRACK_TO")
    t.target, t.track_axis, t.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"


def cutaway():
    """Temporary shell copy: roof/glass band removed and the driver-side body skin opened up."""
    shell = bpy.data.objects["BODY_SHELL"]
    cp = shell.copy()
    cp.data = shell.data.copy()
    cp.name = "TMP_SHELL_CUT"
    bpy.context.scene.collection.objects.link(cp)
    bm = bmesh.new()
    bm.from_mesh(cp.data)
    kill = [f for f in bm.faces if f.calc_center_median().z > 0.80 or
            (f.calc_center_median().x < -0.45 and f.calc_center_median().z > 0.38)]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(cp.data)
    bm.free()
    shell.hide_render = True
    for o in bpy.data.objects:
        if o.name.startswith(("GLASS_", "SHUTLINE_")) or o.name in ("INT_HEADLINER", "DOORCARD_FL", "DOORCARD_RL"):
            o.hide_render = True


def main():
    view = arg("--view", "hero")
    out = arg("--out", os.path.join(HERE, "..", "build", "renders", "look_%s.png" % view))
    samples = arg("--samples", 40, int)
    res = arg("--res", "1280x720")
    az = arg("--azimuth", -35.0, float)
    extra = ["--hdri", arg("--hdri")] if arg("--hdri") else []
    sys.argv = ["blender", "--", "--preset", "preview", "--samples", str(samples), "--azimuth", str(az), "--rig-strength", str(arg("--rig", 0.12, float))] + extra
    import setup_render as sr
    sr.main()
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = [int(v) for v in res.split("x")]
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.exposure = arg("--exposure", -0.6, float)
    for n in bpy.data.worlds["VolvoWorld"].node_tree.nodes:
        if n.type == "BACKGROUND":
            n.inputs["Strength"].default_value = arg("--sky", 0.3, float)
    tgt = bpy.data.objects["CAM_TARGET"]
    cam = bpy.data.objects["CAM_Hero"]
    if view == "side":
        cam.location = (-9.5, 0.0, 0.7)
        cam.data.lens = 60
        tgt.location = (0, 0, 0.62)
        cam.data.dof.use_dof = False
    elif view == "interior":
        cutaway()
        cam.location = (-2.9, -2.6, 2.3)
        cam.data.lens = 40
        tgt.location = (0.05, -0.1, 0.65)
        cam.data.dof.use_dof = False
    if arg("--cam"):   # x,y,z,tx,ty,tz,lens (metres, mm)
        v = [float(t) for t in arg("--cam").split(",")]
        cam.location, tgt.location, cam.data.lens = v[0:3], v[3:6], v[6]
    scene.camera = cam
    scene.render.filepath = os.path.normpath(out)
    os.makedirs(os.path.dirname(scene.render.filepath), exist_ok=True)
    bpy.ops.render.render(write_still=True)
    print("[render_look] wrote", scene.render.filepath, "samples", samples, "device", scene.cycles.device)


main()
