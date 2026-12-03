"""verify_dimensions.py - measure the model against the specs; exit nonzero on failure.

    blender --background car.blend --python scripts/verify_dimensions.py -- [--strict] [--allow-missing]
        [--spec-dir DIR] [--skip-overall] [--exclude-name mirror,antenna] [--exclude-collection NAME,..]

Checks
  1. Every spec entry with a "check" field:
        "check": {"object": "Body", "measure": "bbox_x|bbox_y|bbox_z|dist:<empty_a>:<empty_b>",
                  "key": "optional dims/values_mm key to compare against"}
     "check" may also be a LIST of such dicts (one row each, optional "label"). Extra measures (stage 4):
        max:<x|y|z> / min:<x|y|z> / mid:<x|y|z>   world max / min / centre of the object (+ children) on that axis, mm
        outside_shell:<SHELL_OBJECT>              "object" is a COLLECTION name; value = number of its mesh vertices that lack a
                                                  shell surface hit along +X, -X, +Z or -Z (containment; spec value 0)
     bbox_* is the world-space extent of the object plus all its children (mesh evaluated, modifiers applied).
  2. Overall envelope of all visible meshes (excluding REFERENCE_CAGE, objects whose name contains
     an --exclude-name token [default: mirror,studio_ground], and excluded collections) against
     overall_width_excl_mirrors (X), overall_length (Y), overall_height_unladen (Z).

Exit code: 0 all pass, 1 any FAIL (or MISSING object unless --allow-missing), 2 spec load error.
"""
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                else os.environ.get("VOLVO_SCRIPTS_DIR", os.path.dirname(bpy.data.filepath)))
import load_spec as ls  # noqa: E402
import quiet_log as ql  # noqa: E402
ql.init("verify_dimensions")

CAGE = "REFERENCE_CAGE"


def _args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

    def val(flag, default=None):
        return a[a.index(flag) + 1] if flag in a else default
    return {
        "strict": "--strict" in a,
        "allow_missing": "--allow-missing" in a,
        "skip_overall": "--skip-overall" in a,
        "spec_dir": val("--spec-dir"),
        "exclude_names": [s.lower() for s in val("--exclude-name", "mirror,studio_ground").split(",") if s],
        "exclude_colls": [s for s in val("--exclude-collection", "").split(",") if s],
    }


def _in_collection(obj, name):
    c = bpy.data.collections.get(name)
    if c is None:
        return False
    return obj.name in c.all_objects


def _world_points(obj, depsgraph):
    """World-space vertices of a mesh object with modifiers evaluated."""
    ev = obj.evaluated_get(depsgraph)
    try:
        me = ev.to_mesh()
    except RuntimeError:
        return []
    mw = ev.matrix_world
    pts = [mw @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return pts


def _walk(obj):
    yield obj
    for c in obj.children:
        yield from _walk(c)


def extent_of(obj, depsgraph):
    pts = []
    for o in _walk(obj):
        if o.type in {"MESH", "CURVE", "SURFACE", "FONT"}:
            pts += _world_points(o, depsgraph)
    if not pts:
        return None
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def _outside_shell(shell_name, coll_name, depsgraph):
    from mathutils.bvhtree import BVHTree
    shell = bpy.data.objects.get(shell_name)
    coll = bpy.data.collections.get(coll_name)
    if shell is None or coll is None:
        return None, "MISSING %s" % (shell_name if shell is None else "collection " + coll_name)
    bvh = BVHTree.FromObject(shell, depsgraph)
    dirs = [Vector(d) for d in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1))]
    bad, n = 0, 0
    for o in coll.all_objects:
        if o.type != "MESH":
            continue
        for p in _world_points(o, depsgraph):
            n += 1
            if any(bvh.ray_cast(p, d)[0] is None for d in dirs):
                bad += 1
    if n == 0:
        return None, "no geometry in collection %s" % coll_name
    return float(bad), None


def measure(measure_str, depsgraph, obj_name):
    """Return (actual_mm, err) ."""
    if measure_str.startswith("outside_shell:"):
        return _outside_shell(measure_str.split(":", 1)[1], obj_name, depsgraph)
    if measure_str.split(":")[0] in ("max", "min", "mid"):
        kind, ax = measure_str.split(":")[:2]
        axis = {"x": 0, "y": 1, "z": 2}.get(ax)
        obj = bpy.data.objects.get(obj_name)
        if axis is None:
            return None, "bad measure %r" % measure_str
        if obj is None:
            return None, "MISSING object %r" % obj_name
        ext = extent_of(obj, depsgraph)
        if ext is None:
            return None, "object %r has no geometry" % obj_name
        lo, hi = ext
        v = hi[axis] if kind == "max" else lo[axis] if kind == "min" else (hi[axis] + lo[axis]) / 2.0
        return v * 1000.0, None
    if measure_str.startswith("dist:"):
        parts = measure_str.split(":")
        if len(parts) != 3:
            return None, "bad measure %r (want dist:<a>:<b>)" % measure_str
        a, b = bpy.data.objects.get(parts[1]), bpy.data.objects.get(parts[2])
        if a is None or b is None:
            return None, "MISSING object(s): %s" % ", ".join(n for n, o in ((parts[1], a), (parts[2], b)) if o is None)
        return (a.matrix_world.translation - b.matrix_world.translation).length * 1000.0, None
    axis = {"bbox_x": 0, "bbox_y": 1, "bbox_z": 2}.get(measure_str)
    if axis is None:
        return None, "unknown measure %r" % measure_str
    obj = bpy.data.objects.get(obj_name)
    if obj is None:
        return None, "MISSING object %r" % obj_name
    ext = extent_of(obj, depsgraph)
    if ext is None:
        return None, "object %r has no geometry" % obj_name
    lo, hi = ext
    return (hi[axis] - lo[axis]) * 1000.0, None


def overall(depsgraph, opts):
    pts_lo = Vector((1e9, 1e9, 1e9))
    pts_hi = Vector((-1e9, -1e9, -1e9))
    n = 0
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.hide_viewport or o.hide_render:
            continue
        if _in_collection(o, CAGE) or o.name.startswith("REF_"):
            continue
        low = o.name.lower()
        if any(t in low for t in opts["exclude_names"]):
            continue
        if any(_in_collection(o, c) for c in opts["exclude_colls"]):
            continue
        pts = _world_points(o, depsgraph)
        for p in pts:
            for i in range(3):
                pts_lo[i] = min(pts_lo[i], p[i])
                pts_hi[i] = max(pts_hi[i], p[i])
        n += bool(pts)
    if n == 0:
        return None
    # Height is measured from the ground plane (Z=0), not from the lowest geometry: the lowest part
    # is not the ground until the wheels exist. Width and length stay extents.
    ext = pts_hi - pts_lo
    ext[2] = pts_hi[2]
    return ext, n


def _row(spec, actual, dev, tol, status, label):
    f = lambda v: "-" if v is None else ("%.1f" % v)
    return (label[:46], f(spec), f(actual), f(dev), f(tol), status)


def main():
    opts = _args()
    try:
        specs = ls.load_specs(opts["spec_dir"], strict=opts["strict"])
    except ls.SpecError as ex:
        ql.error("[verify] ERROR: %s" % ex)
        sys.exit(2)

    dg = bpy.context.evaluated_depsgraph_get()
    rows, fails, missing = [], 0, 0

    def judge(label, spec_mm, actual, err, tol):
        nonlocal fails, missing
        if err:
            if err.startswith("MISSING") or "no geometry" in err:
                missing += 1
                status = "SKIP" if opts["allow_missing"] else "MISSING"
                if not opts["allow_missing"]:
                    fails += 1
            else:
                fails += 1
                status = "ERROR"
            rows.append(_row(spec_mm, None, None, tol, status, label + "  [" + err + "]"))
            return
        dev = actual - spec_mm
        ok = abs(dev) <= tol
        if not ok:
            fails += 1
        rows.append(_row(spec_mm, actual, dev, tol, "PASS" if ok else "FAIL", label))

    # 1. entries with check
    for eid, e in sorted(specs.items()):
        chks = e.get("check")
        if not chks:
            continue
        for chk in (chks if isinstance(chks, list) else [chks]):
            label = "%s (%s%s)" % (eid, chk.get("measure"), " " + chk["key"] if chk.get("key") and isinstance(chks, list) else "")
            try:
                spec_mm = ls.value_mm(specs, eid, chk.get("key"))
                tol = ls.tolerance_mm(specs, eid)
            except ls.SpecError as ex:
                fails += 1
                rows.append(_row(None, None, None, None, "ERROR", label + "  [" + str(ex)[:60] + "]"))
                continue
            actual, err = measure(str(chk.get("measure", "")), dg, chk.get("object", ""))
            judge(label, spec_mm, actual, err, tol)

    # 2. overall envelope
    if not opts["skip_overall"]:
        res = overall(dg, opts)
        for eid, axis, nm in (("overall_width_excl_mirrors", 0, "X width"),
                              ("overall_length", 1, "Y length"),
                              ("overall_height_unladen", 2, "Z top above ground")):
            label = "%s (bbox %s)" % (eid, nm)
            if eid not in specs:
                fails += 1
                rows.append(_row(None, None, None, None, "ERROR", label + "  [spec id missing]"))
                continue
            try:
                spec_mm, tol = ls.value_mm(specs, eid), ls.tolerance_mm(specs, eid)
            except ls.SpecError as ex:
                fails += 1
                rows.append(_row(None, None, None, None, "ERROR", label + "  [" + str(ex)[:60] + "]"))
                continue
            if res is None:
                judge(label, spec_mm, None, "MISSING: no visible meshes", tol)
            else:
                judge(label, spec_mm, res[0][axis] * 1000.0, None, tol)

    hdr = ("check", "spec mm", "actual mm", "dev mm", "tol mm", "result")
    w = [max(len(str(r[i])) for r in rows + [hdr]) for i in range(6)] if rows else [10] * 6
    line = lambda r: "  ".join(str(c).ljust(w[i]) if i == 0 else str(c).rjust(w[i]) for i, c in enumerate(r))
    # Full table -> log file only. Console gets deviations over tolerance + one summary line.
    ql.info(line(hdr))
    ql.info("  ".join("-" * x for x in w))
    for r in rows:
        ql.info(line(r))
        if r[5] not in ("PASS", "SKIP"):
            print(line(r))
    npass = sum(1 for r in rows if r[5] == "PASS")
    if not rows:
        ql.error("[verify] nothing was checked - failing")
        sys.exit(1)
    ql.summary("[verify] %d checks: %d pass, %d fail/missing/error" % (len(rows), npass, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
