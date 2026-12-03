"""Stage 1 blockout: BODY_SHELL + BUMPER_FRONT + BUMPER_REAR from the spec (Blender 4.2).

Run (from repo root):
  /root/venv-bpy42/bin/python tools/bpy_run.py build/car.blend scripts/build_body_blockout.py       # in the cloud container
  blender --background build/car.blend --python scripts/build_body_blockout.py -- --save           # on the Mac

Geometry: a loft of octagonal cross-sections placed at each point of the measured side silhouette
(side_profile_upper, Y/Z in mm, origin mid-wheelbase on the ground, +Y forward). Each section has
  belly (body_bottom_height between the axles, rising to rocker_line_height at the fascias, tucked in by underbody_chamfer_mm),
  side face from rocker_line_height up to the beltline (beltline_height (beltline_height, never above the section top), top (silhouette Z),
  half-width W/2 * plan-taper (blockout_params), roof narrowed by roof_width_ratio above the beltline.
Bumpers are boxes from the bumper_*_dims heights at the published overhang faces.
Nothing here is invented: every number comes from specs/body.json. The four ratios in blockout_params are
'estimated' shape parameters; verify_dimensions.py does not test them.
Rerunnable: existing BODY_* objects are replaced.
"""
import os
import sys

import bpy
import bmesh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                else os.environ.get("VOLVO_SCRIPTS_DIR", "."))
import load_spec as ls  # noqa: E402
import quiet_log as ql  # noqa: E402
ql.init("build_body_blockout")

IDS = ("wheelbase", "overall_width_excl_mirrors", "overall_height_unladen", "front_overhang", "rear_overhang",
       "beltline_height", "body_bottom_height", "rocker_line_height", "side_profile_upper", "bumper_front_dims", "bumper_rear_dims",
       "blockout_params")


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


def _finish(name, verts, faces, coll):
    _replace(name)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def build(specs):
    ls.require(specs, *IDS)
    m = lambda mm: mm / 1000.0
    WB = specs["wheelbase"]["value_mm"]
    W = specs["overall_width_excl_mirrors"]["value_mm"]
    H = specs["overall_height_unladen"]["value_mm"]
    FO, RO = specs["front_overhang"]["value_mm"], specs["rear_overhang"]["value_mm"]
    ZB = specs["beltline_height"]["value_mm"]
    Z0 = specs["body_bottom_height"]["value_mm"]       # belly / floor pan underside between the axles
    ZR = specs["rocker_line_height"]["value_mm"]       # visible lower edge of the side face (sill line)
    pts = specs["side_profile_upper"]["points_mm"]
    P = specs["blockout_params"]["params"]
    y_front, y_rear = WB / 2 + FO, -(WB / 2 + RO)

    def taper(y):
        if abs(y) <= WB / 2:
            return 1.0
        if y > 0:
            r, span = P["taper_front_ratio"], (y_front - WB / 2)
            return 1.0 - (1.0 - r) * min(1.0, (y - WB / 2) / (pts[0][0] - WB / 2))
        r = P["taper_rear_ratio"]
        return 1.0 - (1.0 - r) * min(1.0, (-y - WB / 2) / (-pts[-1][0] - WB / 2))

    CH = P["underbody_chamfer_mm"]
    HUB = WB / 2

    def belly(y):
        """Underside Z: Z0 between the axles, rising linearly to the rocker line at the fascia ends."""
        if abs(y) <= HUB:
            return Z0
        end = (y_front if y > 0 else -y_rear) - HUB
        return Z0 + (ZR - Z0) * min(1.0, (abs(y) - HUB) / end)

    verts, faces, n = [], [], 8
    for y, zt in pts:
        zt = min(zt, H)
        hw = W / 2 * taper(y)
        zb = min(ZB, zt - 1.0)
        zl = belly(y)
        zr = min(ZR, zb - 1.0)
        hf = hw - CH * (zr - zl) / max(zr - Z0, 1.0)
        hi = hw * (1.0 - (1.0 - P["roof_width_ratio"]) * max(0.0, (zt - zb) / max(H - zb, 1.0)))
        for x, z in ((-hf, zl), (hf, zl), (hw, zr), (hw, zb), (hi, zt), (-hi, zt), (-hw, zb), (-hw, zr)):
            verts.append((m(x), m(y), m(z)))
    for k in range(len(pts) - 1):
        for i in range(n):
            a, b = k * n + i, k * n + (i + 1) % n
            faces.append((a, b, b + n, a + n))
    faces.append(tuple(range(n)))
    faces.append(tuple(reversed(range((len(pts) - 1) * n, len(pts) * n))))

    coll = _collection("BODY")
    shell = _finish("BODY_SHELL", verts, faces, coll)
    shell["mat_role"] = "paint"

    bw = W * P["bumper_width_ratio"] / 2
    d = P["bumper_depth_mm"]
    for nm, face, sign, dims in (("BUMPER_FRONT", y_front, -1, specs["bumper_front_dims"]["dims"]),
                                 ("BUMPER_REAR", y_rear, 1, specs["bumper_rear_dims"]["dims"])):
        y0, y1 = face, face + sign * d
        zb, zt = dims["bottom_height"], dims["top_height"]
        v = [(m(x), m(y), m(z)) for z in (zb, zt) for y in (y0, y1) for x in (-bw, bw)]
        f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1), (2, 3, 7, 6)]
        ob = _finish(nm, v, f, coll)
        ob["mat_role"] = "bumper"
    ql.summary("[blockout] BODY_SHELL (%d sections) + 2 bumpers: L=%.0f W=%.0f H=%.0f mm" % (
        len(pts), y_front - y_rear, W, H))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        specs = ls.load_specs(None, strict=False)
        build(specs)
    except ls.SpecError as ex:
        ql.error("[blockout] ERROR: %s" % ex)
        sys.exit(2)
    if "--save" in argv:
        bpy.ops.wm.save_mainfile()


if __name__ == "__main__":
    main()
