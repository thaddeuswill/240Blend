"""Stage 4: interior VOLUMES (blockout) inside BODY_SHELL, collection INTERIOR (Blender 4.2).

Run (from repo root):
  /root/venv-bpy42/bin/python tools/bpy_run.py build/car.blend scripts/build_interior.py       # in the cloud container
  blender --background build/car.blend --python scripts/build_interior.py -- --save           # on the Mac

Spec ids (all stage-4 entries are estimated/PROVISIONAL, see specs/interior.json and tools/photo_interior.py):
  floor_height, floor_pan_dims, tunnel_dims, headliner_height, seat_front_cushion_height, seat_front_dims, seat_front_hpoint,
  seat_rear_dims, seat_rear_hpoint, steering_wheel_position, steering_wheel_diameter, dash_top_height, dash_depth,
  instrument_cluster_dims, console_dims, pedal_box_dims, toe_board_dims, door_card_dims_front, door_card_dims_rear,
  shifter_position, parcel_shelf_dims, hip_room_front (door card inner face = hip_room / 2).
Objects (mat_role in brackets): INT_FLOOR_PAN, INT_TUNNEL (carpet); FRONT_SEAT_L/R and REAR_BENCH (empties) with
*_CUSHION / *_BACK boxes (seat); INT_DASH, INT_BINNACLE, INT_CONSOLE, INT_TOEBOARD (dash); INT_PEDAL_BOX (rubber);
DOORCARD_FL/FR/RL/RR (doorcard); INT_HEADLINER (headliner); INT_PARCEL_SHELF (carpet); STEERING_WHEEL, INT_SHIFTER (leather).
Not modelled (no spec): trunk volume (gap trunk_volume_info), vents (spec'd as reference only), headrests, pedals as arms.
Rerunnable: every object of the INTERIOR collection is removed and rebuilt.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                else os.environ.get("VOLVO_SCRIPTS_DIR", "."))
import load_spec as ls  # noqa: E402
import quiet_log as ql  # noqa: E402
ql.init("build_interior")

IDS = ("floor_height", "floor_pan_dims", "tunnel_dims", "headliner_height", "seat_front_cushion_height", "seat_front_dims",
       "seat_front_hpoint", "seat_rear_dims", "seat_rear_hpoint", "steering_wheel_position", "steering_wheel_diameter",
       "dash_top_height", "dash_depth", "instrument_cluster_dims", "console_dims", "pedal_box_dims", "toe_board_dims",
       "door_card_dims_front", "door_card_dims_rear", "shifter_position", "parcel_shelf_dims", "hip_room_front", "hip_room_rear")
M = 0.001
COLL = "INTERIOR"
HEADLINER_T = 6.0
BACK_Y_OFFSET = 130.0   # cushion rear edge sits this far behind the H-point (cushion depth 480 -> front edge H + 350)


class Mesh:
    def __init__(self):
        self.v, self.f = [], []

    def box(self, x0, x1, y0, y1, z0, z1):
        o = len(self.v)
        for z in (z0, z1):
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                self.v.append((x * M, y * M, z * M))
        self.f += [tuple(i + o for i in f) for f in
                   ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]


def coll():
    c = bpy.data.collections.get(COLL)
    if c is None:
        c = bpy.data.collections.new(COLL)
        bpy.context.scene.collection.children.link(c)
    for o in list(c.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for me in [m for m in bpy.data.meshes if m.name.startswith(("INT_", "FRONT_SEAT", "REAR_BENCH", "DOORCARD_", "STEERING_WHEEL")) and m.users == 0]:
        bpy.data.meshes.remove(me)
    return c


def obj(name, m, c, role, parent=None):
    me = bpy.data.meshes.get(name)
    if me:
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(name)
    me.from_pydata(m.v, [], m.f)
    me.update()
    ob = bpy.data.objects.new(name, me)
    c.objects.link(ob)
    ob["mat_role"] = role
    if parent is not None:
        ob.parent = parent
    return ob


def empty(name, c):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"
    e.empty_display_size = 0.1
    c.objects.link(e)
    return e


def wheel_mesh(cx, cy, cz, diameter, rake_deg, minor=15.0, nu=48, nv=12):
    """Torus ring: outer diameter exactly `diameter`; plane spans X and u=(0,sin a,cos a) (top leans forward by the rake)."""
    a = math.radians(rake_deg)
    u = Vector((0, math.sin(a), math.cos(a)))
    ex = Vector((1, 0, 0))
    nrm = ex.cross(u)
    major = diameter / 2.0 - minor
    m = Mesh()
    for i in range(nu):
        t = 2 * math.pi * i / nu
        radial = ex * math.cos(t) + u * math.sin(t)
        for j in range(nv):
            s = 2 * math.pi * j / nv
            p = radial * (major + minor * math.cos(s)) + nrm * (minor * math.sin(s))
            m.v.append(((cx + p.x) * M, (cy + p.y) * M, (cz + p.z) * M))
    for i in range(nu):
        for j in range(nv):
            a0, a1 = i * nv + j, i * nv + (j + 1) % nv
            b0, b1 = ((i + 1) % nu) * nv + j, ((i + 1) % nu) * nv + (j + 1) % nv
            m.f.append((a0, b0, b1, a1))
    return m


def build(specs):
    ls.require(specs, *IDS)
    v = lambda i, k=None: ls.value_mm(specs, i, k)
    c = coll()
    fl, head, ct = v("floor_height"), v("headliner_height"), v("seat_front_cushion_height")
    n = 0

    # ---- floor pan, tunnel
    fp = specs["floor_pan_dims"]["dims"]
    m = Mesh()
    m.box(-fp["width"] / 2, fp["width"] / 2, fp["y_rear"], fp["y_front"], fl - fp["thickness"], fl)
    m.box(-fp["rear_width"] / 2, fp["rear_width"] / 2, fp["rear_y_end"], fp["y_rear"], fl - fp["thickness"], fl)
    obj("INT_FLOOR_PAN", m, c, "carpet")
    t = specs["tunnel_dims"]["dims"]
    m = Mesh()
    m.box(-t["width"] / 2, t["width"] / 2, t["y_rear"], t["y_front"], fl, fl + t["height"])
    obj("INT_TUNNEL", m, c, "carpet")

    # ---- front seats (empty parent + cushion + back, mirrored about X=0)
    sd, hp = specs["seat_front_dims"]["dims"], specs["seat_front_hpoint"]["values_mm"]
    y0 = hp["y"] - BACK_Y_OFFSET
    for side, sx in (("L", -1), ("R", 1)):
        cx = sx * abs(hp["x"])
        par = empty("FRONT_SEAT_" + side, c)
        m = Mesh()
        m.box(cx - sd["width"] / 2, cx + sd["width"] / 2, y0, y0 + sd["depth"], fl, ct)
        obj("FRONT_SEAT_%s_CUSHION" % side, m, c, "seat", par)
        m = Mesh()
        m.box(cx - sd["width"] / 2, cx + sd["width"] / 2, y0 - sd["back_thickness"], y0, ct, ct + sd["back_height"])
        obj("FRONT_SEAT_%s_BACK" % side, m, c, "seat", par)

    # ---- rear bench
    rd, rh = specs["seat_rear_dims"]["dims"], specs["seat_rear_hpoint"]["values_mm"]
    ry0 = rh["y"] - BACK_Y_OFFSET
    par = empty("REAR_BENCH", c)
    m = Mesh()
    m.box(-rd["width"] / 2, rd["width"] / 2, ry0, ry0 + rd["depth"], fl, rh["z"])
    obj("REAR_BENCH_CUSHION", m, c, "seat", par)
    m = Mesh()
    m.box(-rd["back_width"] / 2, rd["back_width"] / 2, ry0 - rd["back_thickness"], ry0, rh["z"], rh["z"] + rd["back_height"])
    obj("REAR_BENCH_BACK", m, c, "seat", par)

    # ---- dash, binnacle, console, toe board, pedal box
    dd, top = specs["dash_depth"]["dims"], v("dash_top_height")
    m = Mesh()
    m.box(-dd["width"] / 2, dd["width"] / 2, dd["y_rear"], dd["y_front"], top - dd["height"], top)
    obj("INT_DASH", m, c, "dash")
    sw = specs["steering_wheel_position"]["values_mm"]
    cl = specs["instrument_cluster_dims"]["dims"]
    m = Mesh()
    m.box(sw["x"] - cl["width"] / 2, sw["x"] + cl["width"] / 2, dd["y_rear"] - cl["depth"], dd["y_rear"], top - cl["height"], top)
    obj("INT_BINNACLE", m, c, "dash")
    cs = specs["console_dims"]["dims"]
    m = Mesh()
    m.box(-cs["width"] / 2, cs["width"] / 2, cs["y_rear"], cs["y_rear"] + cs["length"], fl, fl + cs["height"])
    obj("INT_CONSOLE", m, c, "dash")
    tb = specs["toe_board_dims"]["dims"]
    m = Mesh()
    m.box(-tb["width"] / 2, tb["width"] / 2, tb["y_rear"], tb["y_front"], fl, tb["z_top"])
    obj("INT_TOEBOARD", m, c, "dash")
    pb = specs["pedal_box_dims"]["dims"]
    m = Mesh()
    m.box(pb["x_centre"] - pb["width"] / 2, pb["x_centre"] + pb["width"] / 2, pb["y_rear"], pb["y_rear"] + pb["depth"], fl, fl + pb["height"])
    obj("INT_PEDAL_BOX", m, c, "rubber")

    # ---- steering wheel ring, shifter
    obj("STEERING_WHEEL", wheel_mesh(sw["x"], sw["y"], sw["z"], v("steering_wheel_diameter"), sw["rake_deg"]), c, "leather")
    sh = specs["shifter_position"]["values_mm"]
    m = Mesh()
    m.box(sh["x"] - 15, sh["x"] + 15, sh["y"] - 15, sh["y"] + 15, sh["z"], sh["top_z"])
    obj("INT_SHIFTER", m, c, "leather")

    # ---- door cards (inner face at hip_room / 2)
    for pos, sid, hid in (("F", "door_card_dims_front", "hip_room_front"), ("R", "door_card_dims_rear", "hip_room_rear")):
        d = specs[sid]["dims"]
        xi = v(hid) / 2.0
        ya, yb = (d["y_rear"], d["y_rear"] + d["length"]) if pos == "F" else (d["y_front"] - d["length"], d["y_front"])
        for side, sx in (("L", -1), ("R", 1)):
            m = Mesh()
            xa, xb = sorted((sx * xi, sx * (xi + d["thickness"])))
            m.box(xa, xb, ya, yb, d["z_bottom"], d["z_bottom"] + d["height"])
            obj("DOORCARD_%s%s" % (pos, side), m, c, "doorcard")

    # ---- headliner and parcel shelf
    m = Mesh()
    m.box(-600.0, 600.0, -900.0, 150.0, head, head + HEADLINER_T)
    obj("INT_HEADLINER", m, c, "headliner")
    ps = specs["parcel_shelf_dims"]["dims"]
    m = Mesh()
    m.box(-ps["width"] / 2, ps["width"] / 2, ps["y_rear"], ps["y_front"], ps["z_top"] - ps["thickness"], ps["z_top"])
    obj("INT_PARCEL_SHELF", m, c, "carpet")
    ql.summary("[interior] %d objects in %s (floor %.0f, headliner %.0f, cushion %.0f)" % (len(c.objects), COLL, fl, head, ct))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        specs = ls.load_specs(None, strict=False)
        build(specs)
    except ls.SpecError as ex:
        ql.error("[interior] ERROR: %s" % ex)
        sys.exit(2)
    if "--save" in argv:
        bpy.ops.wm.save_mainfile()


if __name__ == "__main__":
    main()
