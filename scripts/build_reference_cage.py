"""build_reference_cage.py - reference empties + planes at exact spec dimensions.

Run inside Blender:
    blender --background car.blend --python scripts/build_reference_cage.py -- [--strict] [--spec-dir DIR] [--image side=PATH ...] [--keep-unlocked]

Creates collection REFERENCE_CAGE (locked: hide_select + transform locks) containing
    REF_GROUND            ground plane at Z=0 (larger than the car)
    AXLE_FRONT/AXLE_REAR  empties on the centreline at y=+/- wheelbase/2, z = wheel radius
    WC_FL/FR/RL/RR        wheel-centre empties at x=+/- track/2
    REF_FRONT/REAR/SIDE/TOP  wire planes sized to overall width/length/height
    REF_BBOX              wire box of the overall envelope
Origin = ground, midway between axles, on centreline. +Y forward, +X right.

Required spec ids: overall_length, overall_width_excl_mirrors, overall_height_unladen,
wheelbase, track_front, track_rear, wheel_diameter_stock.
Optional: front_overhang / rear_overhang (else envelope is placed using whichever exists,
else centred on the wheelbase midpoint with a warning).
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                else os.environ.get("VOLVO_SCRIPTS_DIR", os.path.dirname(bpy.data.filepath)))
import load_spec as ls  # noqa: E402
import quiet_log as ql  # noqa: E402
ql.init("build_reference_cage")

COLL = "REFERENCE_CAGE"


def _args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {"strict": "--strict" in a, "lock": "--keep-unlocked" not in a, "images": {}, "spec_dir": None}
    for i, t in enumerate(a):
        if t == "--spec-dir":
            opts["spec_dir"] = a[i + 1]
        if t == "--image":
            k, _, v = a[i + 1].partition("=")
            opts["images"][k] = v
    return opts


def _collection():
    if COLL in bpy.data.collections:
        c = bpy.data.collections[COLL]
        for o in list(c.objects):          # rebuild cleanly
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        c = bpy.data.collections.new(COLL)
    if c.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    return c


def _empty(coll, name, loc, kind="PLAIN_AXES", size=0.1):
    o = bpy.data.objects.new(name, None)
    o.empty_display_type = kind
    o.empty_display_size = size
    o.location = loc
    coll.objects.link(o)
    return o


def _quad(coll, name, corners, image=None):
    """corners: 4 (x,y,z) in metres, in order."""
    me = bpy.data.meshes.new(name)
    me.from_pydata(corners, [], [(0, 1, 2, 3)])
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    for loop, uv in zip(me.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        uvl.data[loop.index].uv = uv
    o = bpy.data.objects.new(name, me)
    o.display_type = "WIRE"
    o.show_in_front = False
    o.hide_render = True
    coll.objects.link(o)
    if image and os.path.isfile(image):
        mat = bpy.data.materials.new(name + "_MAT")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(image, check_existing=True)
        em = nt.nodes.new("ShaderNodeEmission")
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(tex.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        me.materials.append(mat)
        o.display_type = "TEXTURED"
        o.color[3] = 0.6
    elif image:
        ql.warn("[cage] WARNING: image not found: %s" % image)
    return o


def _box(coll, name, x0, x1, y0, y1, z0, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    me.update()
    o = bpy.data.objects.new(name, me)
    o.display_type = "WIRE"
    o.hide_render = True
    coll.objects.link(o)
    return o


def _lock(o):
    o.hide_select = True
    o.lock_location = o.lock_rotation = o.lock_scale = (True, True, True)


def build(specs, images=None, lock=True):
    images = images or {}
    ids = ("overall_length", "overall_width_excl_mirrors", "overall_height_unladen",
           "wheelbase", "track_front", "track_rear", "wheel_diameter_stock")
    ls.require(specs, *ids)
    L = ls.value_m(specs, "overall_length")
    W = ls.value_m(specs, "overall_width_excl_mirrors")
    H = ls.value_m(specs, "overall_height_unladen")
    WB = ls.value_m(specs, "wheelbase")
    TF = ls.value_m(specs, "track_front")
    TR = ls.value_m(specs, "track_rear")
    # Wheel-centre height = OVERALL tire radius (rim + 2 sidewalls), not the rim radius.
    # wheel_diameter_stock in body.json is the RIM diameter (355.6 mm for 14 in).
    if "tire_stock" in specs and "dims" in specs["tire_stock"]:
        t = specs["tire_stock"]["dims"]
        rim_mm = t["rim_in"] * 25.4
        overall_mm = rim_mm + 2 * t["section"] * t["aspect"] / 100.0
        R = overall_mm / 2000.0
        ql.info(f"[cage] tire overall dia {overall_mm:.1f} mm -> wheel centre height {R*1000:.1f} mm")
    else:
        R = ls.value_m(specs, "wheel_diameter_stock") / 2.0
        ql.warn("[cage] WARNING: no tire_stock; using rim radius for wheel-centre height")

    if "front_overhang" in specs:
        y_front = WB / 2 + ls.value_m(specs, "front_overhang")
        y_rear = y_front - L
    elif "rear_overhang" in specs:
        y_rear = -WB / 2 - ls.value_m(specs, "rear_overhang")
        y_front = y_rear + L
    else:
        ql.warn("[cage] WARNING: no overhang entries; centring envelope on wheelbase midpoint")
        y_front, y_rear = L / 2, -L / 2

    coll = _collection()
    created = []

    # ground
    g = 1.5
    created.append(_quad(coll, "REF_GROUND", [(-W / 2 - g, y_rear - g, 0), (W / 2 + g, y_rear - g, 0),
                                              (W / 2 + g, y_front + g, 0), (-W / 2 - g, y_front + g, 0)]))
    created[-1].display_type = "SOLID"
    created[-1].hide_render = True

    # axles + wheel centres
    created.append(_empty(coll, "AXLE_FRONT", (0, WB / 2, R), "ARROWS", 0.15))
    created.append(_empty(coll, "AXLE_REAR", (0, -WB / 2, R), "ARROWS", 0.15))
    for nm, x, y in (("WC_FL", -TF / 2, WB / 2), ("WC_FR", TF / 2, WB / 2),
                     ("WC_RL", -TR / 2, -WB / 2), ("WC_RR", TR / 2, -WB / 2)):
        created.append(_empty(coll, nm, (x, y, R), "SPHERE", 0.05))
    created.append(_empty(coll, "CAR_ORIGIN", (0, 0, 0), "ARROWS", 0.3))

    # orthographic reference planes
    created.append(_quad(coll, "REF_FRONT", [(-W / 2, y_front, 0), (W / 2, y_front, 0),
                                             (W / 2, y_front, H), (-W / 2, y_front, H)], images.get("front")))
    created.append(_quad(coll, "REF_REAR", [(W / 2, y_rear, 0), (-W / 2, y_rear, 0),
                                            (-W / 2, y_rear, H), (W / 2, y_rear, H)], images.get("rear")))
    # side plane on centreline, image faces +X (car's right side, front to the right)
    created.append(_quad(coll, "REF_SIDE", [(0, y_rear, 0), (0, y_front, 0),
                                            (0, y_front, H), (0, y_rear, H)], images.get("side")))
    created.append(_quad(coll, "REF_TOP", [(-W / 2, y_rear, H), (W / 2, y_rear, H),
                                           (W / 2, y_front, H), (-W / 2, y_front, H)], images.get("top")))
    created.append(_box(coll, "REF_BBOX", -W / 2, W / 2, y_rear, y_front, 0, H))

    # store spec numbers on the collection for other scripts
    coll["spec_length_m"], coll["spec_width_m"], coll["spec_height_m"] = L, W, H
    coll["spec_y_front_m"], coll["spec_y_rear_m"] = y_front, y_rear

    if lock:
        for o in created:
            _lock(o)
    ql.summary("[cage] built %d objects in %s  L=%.3f W=%.3f H=%.3f WB=%.3f R=%.3f (m)"
          % (len(created), COLL, L, W, H, WB, R))
    return coll


def main():
    o = _args()
    specs = ls.load_specs(o["spec_dir"], strict=o["strict"])
    try:
        build(specs, o["images"], o["lock"])
    except ls.SpecError as ex:
        ql.error("[cage] ERROR: %s" % ex)
        sys.exit(2)


if __name__ == "__main__":
    main()
