"""Stage 3: glass pockets, glass panels, door shut-lines and trunk lid line on BODY_SHELL (Blender 4.2).

Run (from repo root):
  /root/venv-bpy42/bin/python tools/bpy_run.py build/car.blend scripts/build_glass.py       # in the cloud container
  blender --background build/car.blend --python scripts/build_glass.py -- --save           # on the Mac

Needs stages 1-2 (build_reference_cage.py, build_body_blockout.py, build_wheels.py).
Spec ids: windshield_dims, backlight_dims (dims width_bottom, width_top, height; placement.profile_segment),
side_glass_front_dims / side_glass_rear_dims (outline_yz_mm trapezoid, Y/Z mm), door_aperture_front / door_aperture_rear
(outline_yz_mm polygon), trunk_aperture_dims (width_rear, length_y, placement front_y_mm/rear_y_mm),
side_profile_upper (shell slope segments for the windshield and backlight).
windshield_dims, backlight_dims and trunk_aperture_dims are estimated/PROVISIONAL (see the spec notes).

Method: every feature is projected onto the BODY_SHELL surface by ray casting (side features along X, windshield, backlight and
trunk line along the slope normal / straight down), so the shell's own blockout surface defines where things sit.
  - Glass: a 12 mm deep pocket is cut into the shell (one EXACT boolean, applied); a 3 mm glass panel sits 5 mm below the
    surface inside it, over a thin backing plate (GLASS_BACKING, aperture role: transparent in materials so the cabin shows through).
  - Shut-lines: 5 mm wide, 5 mm deep grooves along the door outlines (4 doors) and the trunk lid outline, with a dark ribbon at
    the groove floor (SHUTLINE_DOOR_FL/FR/RL/RR, SHUTLINE_TRUNK) which the verify checks measure.
Rays that miss the shell (e.g. door sill corners over the wheel arches) just drop those samples.
Rerunnable: the pre-glass shell mesh is kept (BODY_SHELL_preglass) and restored before each run; GLASS_*/SHUTLINE_* are replaced.
"""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                else os.environ.get("VOLVO_SCRIPTS_DIR", "."))
import load_spec as ls  # noqa: E402
import quiet_log as ql  # noqa: E402
ql.init("build_glass")

IDS = ("windshield_dims", "backlight_dims", "trunk_aperture_dims", "side_glass_front_dims", "side_glass_rear_dims",
       "door_aperture_front", "door_aperture_rear", "side_profile_upper")
M = 0.001
POCKET_DEPTH = 12.0   # mm below the shell surface
GLASS_INSET = 5.0     # glass top below the surface
GLASS_THICK = 3.0
BACK_INSET = 9.0      # backing plate top below the surface (floor is at POCKET_DEPTH)
GROOVE_W, GROOVE_D = 5.0, 5.0
SAMPLE = 40.0         # mm between samples along grooves
GRID_U, GRID_V = 9, 7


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


def _object(name, verts, faces, coll, role=None):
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
    if role:
        ob["mat_role"] = role
    return ob


class Mesh:
    """Accumulates verts/faces so many prisms can become one object."""
    def __init__(self):
        self.v, self.f = [], []

    def add(self, verts, faces):
        o = len(self.v)
        self.v += [tuple(p) for p in verts]
        self.f += [tuple(i + o for i in f) for f in faces]

    def empty(self):
        return not self.f


def cast(shell, origin_mm, dir_vec):
    """Ray cast onto the shell; origin in mm, returns (loc_mm Vector, normal Vector) or None."""
    ok, loc, nrm, _ = shell.ray_cast(Vector(origin_mm) * M, Vector(dir_vec).normalized())
    if not ok:
        return None
    return loc / M, nrm.normalized()


def grid_prism(hits, up, down, m, with_caps=True):
    """hits[i][j] = (loc_mm, n). Prism between surfaces loc+n*up and loc-n*down. Adds to Mesh m."""
    ni, nj = len(hits), len(hits[0])
    top = [[hits[i][j][0] + hits[i][j][1] * up for j in range(nj)] for i in range(ni)]
    bot = [[hits[i][j][0] - hits[i][j][1] * down for j in range(nj)] for i in range(ni)]
    verts = [p * M for r in top for p in r] + [p * M for r in bot for p in r]
    off = ni * nj
    idx = lambda i, j: i * nj + j
    faces = []
    for i in range(ni - 1):
        for j in range(nj - 1):
            faces.append((idx(i, j), idx(i + 1, j), idx(i + 1, j + 1), idx(i, j + 1)))
            faces.append((off + idx(i, j), off + idx(i, j + 1), off + idx(i + 1, j + 1), off + idx(i + 1, j)))
    for i in range(ni - 1):
        faces.append((idx(i, 0), off + idx(i, 0), off + idx(i + 1, 0), idx(i + 1, 0)))
        faces.append((idx(i, nj - 1), idx(i + 1, nj - 1), off + idx(i + 1, nj - 1), off + idx(i, nj - 1)))
    for j in range(nj - 1):
        faces.append((idx(0, j), idx(0, j + 1), off + idx(0, j + 1), off + idx(0, j)))
        faces.append((idx(ni - 1, j), off + idx(ni - 1, j), off + idx(ni - 1, j + 1), idx(ni - 1, j + 1)))
    m.add(verts, faces)


def side_grid(shell, corners_yz, sign):
    """Trapezoid [bottom-front, bottom-rear, top-rear, top-front] in (Y, Z) mm projected along X onto the shell side."""
    bf, br, tr, tf = [Vector(c) for c in corners_yz]
    hits = []
    for i in range(GRID_V):
        v = i / (GRID_V - 1)
        a, b = bf.lerp(tf, v), br.lerp(tr, v)
        row = []
        for j in range(GRID_U):
            p = a.lerp(b, j / (GRID_U - 1))
            h = cast(shell, (sign * 2500.0, p.x, p.y), (-sign, 0, 0))
            if h is None:
                raise ls.SpecError("side glass ray missed the shell at Y=%.0f Z=%.0f" % (p.x, p.y))
            row.append(h)
        hits.append(row)
    return hits


def slope_grid(shell, p_top, p_bot, normal, s0, s1, w_top, w_bot, name):
    """Glass on a planar shell slope: points from p_top (ridge) to p_bot (cowl), (Y,Z) mm; s0..s1 = distance along the slope."""
    d = (p_bot - p_top)
    L = d.length
    d.normalize()
    hits = []
    for i in range(GRID_V):
        v = i / (GRID_V - 1)
        s = s0 + (s1 - s0) * v
        w = w_top + (w_bot - w_top) * (s - s0) / max(s1 - s0, 1e-6)
        q = p_top + d * s
        row = []
        for j in range(GRID_U):
            x = -w / 2 + w * j / (GRID_U - 1)
            h = cast(shell, (x, q.x + normal.x * 200.0, q.y + normal.y * 200.0), (0, -normal.x, -normal.y))
            if h is None:
                raise ls.SpecError("%s ray missed the shell at x=%.0f Y=%.0f" % (name, x, q.x))
            row.append(h)
        hits.append(row)
    return hits


def slope_normal(p_top, p_bot):
    d = (p_bot - p_top).normalized()
    n = Vector((-d.y, d.x))
    return n if n.y > 0 else -n


def panel_object(name, hits, coll, role, inset=GLASS_INSET, thick=GLASS_THICK):
    m = Mesh()
    grid_prism(hits, -inset, inset + thick, m)  # top = surface - inset, bottom = surface - inset - thick
    return _object(name, m.v, m.f, coll, role)


def ribbon_loft(points, normals, m_cut, m_rib, closed=False):
    """Loft a groove along samples (loc_mm, n). Adds a cutter prism to m_cut and a floor ribbon to m_rib."""
    n = len(points)
    if n < 2:
        return
    secs_cut, secs_rib = [], []
    for k in range(n):
        a = points[max(k - 1, 0)]
        b = points[min(k + 1, n - 1)]
        t = (b - a).normalized()
        nn = normals[k]
        s = t.cross(nn).normalized() * (GROOVE_W / 2.0)
        p = points[k]
        top = p + nn * 8.0
        bot = p - nn * GROOVE_D
        secs_cut.append([top - s, top + s, bot + s, bot - s])
        fl = p - nn * (GROOVE_D - 0.8)
        secs_rib.append([fl - s, fl + s])
    verts, faces = [], []
    for sec in secs_cut:
        verts += [q * M for q in sec]
    for k in range(n - 1):
        for c in range(4):
            c2 = (c + 1) % 4
            faces.append((4 * k + c, 4 * k + c2, 4 * (k + 1) + c2, 4 * (k + 1) + c))
    faces.append((0, 1, 2, 3))
    last = 4 * (n - 1)
    faces.append((last + 3, last + 2, last + 1, last))
    m_cut.add(verts, faces)
    rv, rf = [], []
    for sec in secs_rib:
        rv += [q * M for q in sec]
    for k in range(n - 1):
        rf.append((2 * k, 2 * k + 1, 2 * (k + 1) + 1, 2 * (k + 1)))
    m_rib.add(rv, rf)


def sample_polyline(shell, pts, project):
    """pts = list of mm points defining the polyline edges; returns runs of (points, normals); misses split runs."""
    runs = []
    for a, b in zip(pts[:-1], pts[1:]):
        length = (b - a).length
        n = max(2, int(length / SAMPLE) + 1)
        cur_p, cur_n = [], []
        for k in range(n):
            q = a.lerp(b, k / (n - 1))
            h = project(q)
            if h is None:
                if len(cur_p) >= 2:
                    runs.append((cur_p, cur_n))
                cur_p, cur_n = [], []
                continue
            cur_p.append(h[0])
            cur_n.append(h[1])
        if len(cur_p) >= 2:
            runs.append((cur_p, cur_n))
    return runs


def build(specs):
    ls.require(specs, *IDS)
    shell = bpy.data.objects.get("BODY_SHELL")
    if shell is None:
        raise ls.SpecError("BODY_SHELL missing: run build_body_blockout.py first")
    if not shell.get("arches_cut"):
        ql.warn("[glass] BODY_SHELL has no arches_cut flag: stage 2 (build_wheels.py) not run?")
    # restore the pre-glass shell so reruns cast onto the original surface
    pre = bpy.data.meshes.get("BODY_SHELL_preglass")
    if shell.get("glass_cut") and pre is not None:
        old = shell.data
        shell.data = pre.copy()
        shell.data.name = "BODY_SHELL"
        if old.users == 0:
            bpy.data.meshes.remove(old)
    else:
        if pre is not None:
            bpy.data.meshes.remove(pre)
        pre = shell.data.copy()
        pre.name = "BODY_SHELL_preglass"
        pre.use_fake_user = True
    bpy.context.view_layer.update()
    for nm in [o.name for o in bpy.data.objects if o.name.startswith(("GLASS_", "SHUTLINE_"))]:
        _replace(nm)
    coll = _collection("GLASS")
    pts = specs["side_profile_upper"]["points_mm"]
    pockets = Mesh()
    backing = Mesh()
    panels = []   # (name, hits)

    # ---- windshield and backlight (on the shell slope segments)
    for nm, sid in (("GLASS_WINDSHIELD", "windshield_dims"), ("GLASS_BACKLIGHT", "backlight_dims")):
        e = specs[sid]
        d = e["dims"]
        i0, i1 = e["placement"]["profile_segment"]
        ra, rb = Vector(pts[i0]), Vector(pts[i1])
        # p_top = the higher point (ridge), p_bot = the lower point
        p_top, p_bot = (ra, rb) if ra.y > rb.y else (rb, ra)
        L = (p_bot - p_top).length
        margin = 12.0
        s1 = min(margin + d["height"], L - margin)
        if s1 - margin < d["height"] - 1.0:
            ql.warn("[glass] %s height clamped %.0f -> %.0f mm to fit the shell slope (%.0f mm long)" % (nm, d["height"], s1 - margin, L))
        n = slope_normal(p_top, p_bot)
        hits = slope_grid(shell, p_top, p_bot, n, margin, s1, d["width_top"], d["width_bottom"], nm)
        panels.append((nm, hits))
        grid_prism(hits, 20.0, POCKET_DEPTH, pockets)
        grid_prism(hits, -BACK_INSET, 1.0, backing)

    # ---- side glass (4 panes) and door shut-lines
    cut_g, rib = Mesh(), {}
    for pos, gid, did in (("F", "side_glass_front_dims", "door_aperture_front"), ("R", "side_glass_rear_dims", "door_aperture_rear")):
        for side, sign in (("L", -1), ("R", 1)):
            # mirror the photo-derived (left side) outlines: Y/Z are identical on both sides, only the ray side changes
            g = specs[gid]["outline_yz_mm"]
            hits = side_grid(shell, g, sign)
            nm = "GLASS_DOOR_%s%s" % (pos, side)
            panels.append((nm, hits))
            grid_prism(hits, 20.0, POCKET_DEPTH, pockets)
            grid_prism(hits, -BACK_INSET, 1.0, backing)
            poly = [Vector(p) for p in specs[did]["outline_yz_mm"]]
            poly.append(poly[0].copy())
            proj = lambda q, sg=sign: cast(shell, (sg * 2500.0, q.x, q.y), (-sg, 0, 0))
            mc, mr = Mesh(), Mesh()
            runs = sample_polyline(shell, poly, proj)
            for rp, rn in runs:
                ribbon_loft(rp, rn, mc, mr)
            cut_g.add(mc.v, mc.f)
            rib["SHUTLINE_DOOR_%s%s" % (pos, side)] = mr
            ql.info("[glass] %s: %d groove runs" % (nm, len(runs)))

    # ---- trunk lid outline on the deck
    tr = specs["trunk_aperture_dims"]
    y_f = tr["placement"]["front_y_mm"] - 20.0
    y_r = tr["placement"]["rear_y_mm"] + 10.0
    wr = tr["dims"]["width_rear"]

    def edge_x(y):
        h = cast(shell, (0.0, y, 2500.0), (0, 0, -1))
        if h is None:
            raise ls.SpecError("trunk line: no deck at Y=%.0f" % y)
        z = h[0].z - 8.0
        e = cast(shell, (2500.0, y, z), (-1, 0, 0))
        if e is None:
            raise ls.SpecError("trunk line: no shell edge at Y=%.0f" % y)
        return e[0].x
    margin_x = edge_x(y_r) - wr / 2.0
    ql.info("[glass] trunk lid margin from shell edge %.1f mm (shell %.1f wide at the rear line, spec lid %.1f)" % (margin_x, 2 * edge_x(y_r), wr))
    ys = [y_f + (y_r - y_f) * k / 20.0 for k in range(21)]
    left = [Vector((-(edge_x(y) - margin_x), y, 0.0)) for y in ys]
    right = [Vector(((edge_x(y) - margin_x), y, 0.0)) for y in ys]
    path = [left[0]] + left[1:] + [right[-1]] + right[::-1][1:] + [left[0]]
    proj_z = lambda q: cast(shell, (q.x, q.y, 2500.0), (0, 0, -1))
    mc, mr = Mesh(), Mesh()
    runs = sample_polyline(shell, path, proj_z)
    for rp, rn in runs:
        ribbon_loft(rp, rn, mc, mr)
    cut_g.add(mc.v, mc.f)
    rib["SHUTLINE_TRUNK"] = mr

    # ---- cut: pockets first, then grooves (two booleans, both applied)
    for label, m in (("pockets", pockets), ("grooves", cut_g)):
        cutter = _object("CUT_" + label, m.v, m.f, coll)
        md = shell.modifiers.new("glass_" + label, "BOOLEAN")
        md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", cutter
        md.use_self = True
        dg = bpy.context.evaluated_depsgraph_get()
        new_me = bpy.data.meshes.new_from_object(shell.evaluated_get(dg))
        old = shell.data
        shell.modifiers.remove(md)
        shell.data = new_me
        new_me.name = "BODY_SHELL"
        if old.users == 0:
            bpy.data.meshes.remove(old)
        bpy.data.objects.remove(cutter, do_unlink=True)
        if bpy.data.meshes.get("CUT_" + label):
            bpy.data.meshes.remove(bpy.data.meshes["CUT_" + label])
        bpy.context.view_layer.update()
    shell["glass_cut"] = True

    # ---- objects
    for nm, hits in panels:
        panel_object(nm, hits, coll, "glass")
    _object("GLASS_BACKING", backing.v, backing.f, coll, "aperture")
    for nm, mr in rib.items():
        _object(nm, mr.v, mr.f, coll, "rubber")
    ql.summary("[glass] %d glass panels + backing, %d shut-line ribbons; pockets %d mm, grooves %.0fx%.0f mm" % (
        len(panels), len(rib), POCKET_DEPTH, GROOVE_W, GROOVE_D))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        specs = ls.load_specs(None, strict=False)
        build(specs)
    except ls.SpecError as ex:
        ql.error("[glass] ERROR: %s" % ex)
        sys.exit(2)
    if "--save" in argv:
        bpy.ops.wm.save_mainfile()


if __name__ == "__main__":
    main()
