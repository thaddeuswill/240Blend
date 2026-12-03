"""Stage 2: wheel arches cut into BODY_SHELL + WHEEL_FL/FR/RL/RR (tire + plain rim disc) (Blender 4.2).

Run (from repo root):
  /root/venv-bpy42/bin/python tools/bpy_run.py build/car.blend scripts/build_wheels.py       # in the cloud container
  blender --background build/car.blend --python scripts/build_wheels.py -- --save           # on the Mac

Needs the stage-1 scene (build_reference_cage.py + build_body_blockout.py): cage empties WC_FL/FR/RL/RR and BODY_SHELL.
Spec ids used: tire_stock (dims section/aspect/rim_in/overall_diameter), wheel_arch_front_dims, wheel_arch_rear_dims
(dims width, height_above_hub), body_bottom_height. Track comes from the WC_* empties (track_front/rear spec via the cage).

Arches: per wheel an elliptical cutter (Y semi-axis = width/2, Z semi-axis = height_above_hub, centred on the WC empty,
extruded along X from just inboard of the tire out through the side) is boolean-subtracted (EXACT) from BODY_SHELL and
applied. Re-running cuts the same volume again, so it is idempotent; rebuild the body first to change arch sizes.
Wheels: tire = surface of revolution about the X axis with a rounded sidewall profile; centre plane at the WC x, bottom
at Z=0 (centre height = overall radius, which is what the cage already uses). Rim = plain disc near the outboard bead.
wheel_offset_stock (ET22, provisional) is not used by this stage's geometry.
Rerunnable: existing WHEEL_* objects are replaced.
"""
import math
import os
import sys

import bpy
import bmesh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                else os.environ.get("VOLVO_SCRIPTS_DIR", "."))
import load_spec as ls  # noqa: E402
import quiet_log as ql  # noqa: E402
ql.init("build_wheels")

IDS = ("tire_stock", "wheel_arch_front_dims", "wheel_arch_rear_dims", "body_bottom_height")
SEG = 64          # segments around the tire
ARCH_SEG = 64     # segments of the arch ellipse
INBOARD_CLEAR = 30.0  # mm of cutter inboard of the tire inner face


def _replace(name):
    ob = bpy.data.objects.get(name)
    if ob:
        bpy.data.objects.remove(ob, do_unlink=True)
    me = bpy.data.meshes.get(name)
    if me:
        bpy.data.meshes.remove(me)


def _collection(name):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def _object(name, verts, faces, coll, smooth=True):
    _replace(name)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def _revolve(profile, cx, cy, cz, name, coll, close=True):
    """Revolve [(r, w)] (radius, axial offset mm) about the X axis through (cx, cy, cz) (metres, centre in m)."""
    verts, faces, n = [], [], len(profile)
    for k in range(SEG):
        a = 2 * math.pi * k / SEG
        ca, sa = math.cos(a), math.sin(a)
        for r, w in profile:
            verts.append((cx + w / 1000.0, cy + r / 1000.0 * ca, cz + r / 1000.0 * sa))
    for k in range(SEG):
        k2 = (k + 1) % SEG
        for i in range(n if close else n - 1):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, k2 * n + j, k2 * n + i))
    return _object(name, verts, faces, coll)


def tire_profile(rim_r, outer_r, half_w):
    """(radius, axial) closed loop, bead -> sidewall bulge -> shoulder -> tread -> mirrored."""
    sw = outer_r - rim_r
    bead_w = 0.72 * half_w
    half = [(rim_r, bead_w), (rim_r + 0.08 * sw, 0.88 * half_w), (rim_r + 0.30 * sw, 0.985 * half_w),
            (rim_r + 0.50 * sw, half_w), (rim_r + 0.72 * sw, 0.97 * half_w), (rim_r + 0.90 * sw, 0.84 * half_w),
            (outer_r - 0.015 * sw, 0.62 * half_w), (outer_r, 0.40 * half_w)]
    return half + [(r, -w) for r, w in reversed(half)]


def cut_arch(shell, cx, cy, cz, a_mm, b_mm, side, tire_half_w, name):
    """Subtract an elliptical cutter centred (cy, cz) from the shell; extruded from tire inner side outwards."""
    sign = 1.0 if side > 0 else -1.0
    x_in = cx - sign * (tire_half_w + INBOARD_CLEAR) / 1000.0
    x_out = sign * 2.0
    verts, faces = [], []
    for k in range(ARCH_SEG):
        t = 2 * math.pi * k / ARCH_SEG
        y, z = cy + a_mm / 1000.0 * math.cos(t), cz + b_mm / 1000.0 * math.sin(t)
        verts += [(x_in, y, z), (x_out, y, z)]
    for k in range(ARCH_SEG):
        k2 = (k + 1) % ARCH_SEG
        faces.append((2 * k, 2 * k + 1, 2 * k2 + 1, 2 * k2))
    faces.append(tuple(2 * k for k in range(ARCH_SEG)))
    faces.append(tuple(2 * k + 1 for k in reversed(range(ARCH_SEG))))
    cut = _object(name, verts, faces, _collection("BODY"), smooth=False)
    md = shell.modifiers.new(name + "_bool", "BOOLEAN")
    md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", cut
    dg = bpy.context.evaluated_depsgraph_get()
    new_me = bpy.data.meshes.new_from_object(shell.evaluated_get(dg))
    old = shell.data
    shell.modifiers.remove(md)
    shell.data = new_me
    new_me.name = shell.name
    if old.users == 0:
        bpy.data.meshes.remove(old)
    bpy.data.objects.remove(cut, do_unlink=True)
    if bpy.data.meshes.get(name):
        bpy.data.meshes.remove(bpy.data.meshes[name])


def build(specs):
    ls.require(specs, *IDS)
    t = specs["tire_stock"]["dims"]
    rim_r = t["rim_in"] * 25.4 / 2.0
    sidewall = t["section"] * t["aspect"] / 100.0
    outer_r = rim_r + sidewall
    half_w = t["section"] / 2.0
    ql.info("[wheels] tire %s/%sR%s overall dia %.1f mm" % (t["section"], t["aspect"], t["rim_in"], 2 * outer_r))

    shell = bpy.data.objects.get("BODY_SHELL")
    if shell is None:
        raise ls.SpecError("BODY_SHELL missing: run build_body_blockout.py first")
    wcs = {}
    for nm in ("WC_FL", "WC_FR", "WC_RL", "WC_RR"):
        e = bpy.data.objects.get(nm)
        if e is None:
            raise ls.SpecError("cage empty %s missing: run build_reference_cage.py first" % nm)
        wcs[nm] = e.matrix_world.translation.copy()

    arches = {"F": specs["wheel_arch_front_dims"]["dims"], "R": specs["wheel_arch_rear_dims"]["dims"]}
    coll = _collection("WHEELS")
    for nm, c in wcs.items():
        pos = nm[3]          # F or R
        side = -1 if nm[4] == "L" else 1
        d = arches[pos]
        cut_arch(shell, c.x, c.y, c.z, d["width"] / 2.0, d["height_above_hub"], side, half_w,
                 "ARCHCUT_" + nm[3:])
        ql.info("[wheels] arch %s: width %.1f, height above hub %.1f" % (nm[3:], d["width"], d["height_above_hub"]))

        wn = "WHEEL_" + nm[3:]
        tire = _revolve(tire_profile(rim_r, outer_r, half_w), 0.0, 0.0, 0.0, wn, coll)
        tire["mat_role"] = "rubber"
        tire.location = c  # origin at the wheel centre (hub), so bbox/dist checks use the hub
        rn = "WHEEL_%s_RIM" % nm[3:]
        outboard = side * 50.0
        rim = _revolve([(1.0, -10.0), (rim_r - 3.0, -10.0), (rim_r - 3.0, 10.0), (1.0, 10.0)],
                       0.0, 0.0, 0.0, rn, coll, close=True)
        rim["mat_role"] = "chrome"
        rim.parent = tire
        rim.location = (outboard / 1000.0, 0.0, 0.0)
    shell["arches_cut"] = True
    ql.summary("[wheels] 4 arches cut, 4 wheels: tire dia %.1f mm, section %.0f mm" % (2 * outer_r, 2 * half_w))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        specs = ls.load_specs(None, strict=False)
        build(specs)
    except ls.SpecError as ex:
        ql.error("[wheels] ERROR: %s" % ex)
        sys.exit(2)
    if "--save" in argv:
        bpy.ops.wm.save_mainfile()


if __name__ == "__main__":
    main()
