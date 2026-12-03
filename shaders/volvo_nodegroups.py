"""volvo_nodegroups.py - reusable Blender 4.2 shader node groups for the 240 build.

Groups (all built procedurally, no image textures, no hard-coded project colours: colours are inputs):
    VOLVO_CarPaint    BSDF  <- Base Color, Flake Amount, Flake Scale, Coat IOR, Coat Roughness, Peel
                       layers: pigment base -> metallic flake (Voronoi, drives Metallic + micro normal)
                       -> clear coat (Principled coat, low-frequency orange-peel normal on the coat)
    VOLVO_PlaidUV     Color <- U, V (metres), Green, Cream, Repeat (m per tartan repeat)
    VOLVO_PlaidTri    Color <- Green, Cream, Repeat; triplanar in object space (no UVs needed)
    VOLVO_BoxEdge     Value <- median border distance on a box, in units of the border width
                       (< 1 = the edge band where two faces meet; used for piping / edging)

    import volvo_nodegroups as ng; ng.ensure_all(); ng.write_library("shaders/volvo_nodegroups.blend")
The .blend library is a build artefact (git-ignored); this file is the source.
"""
import os

import bpy


def _n(nt, type_, x=0, y=0, **props):
    n = nt.nodes.new(type_)
    n.location = (x, y)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def _iface(g, name, in_out, kind, default=None, lo=None, hi=None):
    s = g.interface.new_socket(name=name, in_out=in_out, socket_type=kind)
    if default is not None:
        s.default_value = default
    if lo is not None:
        s.min_value = lo
    if hi is not None:
        s.max_value = hi
    return s


def _fresh(name):
    old = bpy.data.node_groups.get(name)
    if old:
        bpy.data.node_groups.remove(old)
    g = bpy.data.node_groups.new(name, "ShaderNodeTree")
    g.use_fake_user = True
    return g


def _mix(g, x, y, rgba):
    """Mix node + (factor, A, B, result) sockets; names are ambiguous on ShaderNodeMix so use indices."""
    m = _n(g, "ShaderNodeMix", x, y, data_type="RGBA" if rgba else "FLOAT")
    i = m.inputs
    return (i[0], i[6], i[7], m.outputs[2]) if rgba else (i[0], i[2], i[3], m.outputs[0])


def _L(g, a, b):
    g.links.new(a, b)


# ------------------------------------------------------------------ car paint
def _build_car_paint():
    g = _fresh("VOLVO_CarPaint")
    _iface(g, "BSDF", "OUTPUT", "NodeSocketShader")
    _iface(g, "Base Color", "INPUT", "NodeSocketColor", (0.02, 0.06, 0.03, 1))
    _iface(g, "Flake Amount", "INPUT", "NodeSocketFloat", 0.12, 0, 1)
    _iface(g, "Flake Scale", "INPUT", "NodeSocketFloat", 900.0, 1, 5000)
    _iface(g, "Base Roughness", "INPUT", "NodeSocketFloat", 0.4, 0, 1)
    _iface(g, "Coat IOR", "INPUT", "NodeSocketFloat", 1.5, 1, 3)
    _iface(g, "Coat Roughness", "INPUT", "NodeSocketFloat", 0.03, 0, 1)
    _iface(g, "Peel", "INPUT", "NodeSocketFloat", 0.04, 0, 1)
    gi = _n(g, "NodeGroupInput", -1400, 0)
    go = _n(g, "NodeGroupOutput", 700, 0)
    p = _n(g, "ShaderNodeBsdfPrincipled", 400, 0)
    _L(g, p.outputs["BSDF"], go.inputs["BSDF"])
    tc = _n(g, "ShaderNodeTexCoord", -1400, -400)
    mp = _n(g, "ShaderNodeMapping", -1200, -400)
    _L(g, tc.outputs["Object"], mp.inputs["Vector"])
    # Flake scale input drives the mapping scale (all three axes)
    comb = _n(g, "ShaderNodeCombineXYZ", -1350, -250)
    for i in range(3):
        _L(g, gi.outputs["Flake Scale"], comb.inputs[i])
    _L(g, comb.outputs["Vector"], mp.inputs["Scale"])
    vor = _n(g, "ShaderNodeTexVoronoi", -1000, -300, feature="F1")
    _L(g, mp.outputs["Vector"], vor.inputs["Vector"])
    ramp = _n(g, "ShaderNodeValToRGB", -800, -300)
    ramp.color_ramp.elements[0].position = 0.25      # large flake faces only
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp.color_ramp.elements[1].position = 0.7
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    _L(g, vor.outputs["Distance"], ramp.inputs["Fac"])
    flake = _n(g, "ShaderNodeMath", -550, -300, operation="MULTIPLY")
    _L(g, ramp.outputs["Color"], flake.inputs[0])
    _L(g, gi.outputs["Flake Amount"], flake.inputs[1])
    _L(g, flake.outputs["Value"], p.inputs["Metallic"])
    _L(g, gi.outputs["Base Color"], p.inputs["Base Color"])
    _L(g, gi.outputs["Base Roughness"], p.inputs["Roughness"])
    p.inputs["IOR"].default_value = 1.45
    fb = _n(g, "ShaderNodeBump", -300, -450)
    fb.inputs["Strength"].default_value = 0.08
    fb.inputs["Distance"].default_value = 0.0004
    _L(g, vor.outputs["Distance"], fb.inputs["Height"])
    _L(g, fb.outputs["Normal"], p.inputs["Normal"])
    # clear coat + orange peel on the coat normal
    p.inputs["Coat Weight"].default_value = 1.0
    _L(g, gi.outputs["Coat IOR"], p.inputs["Coat IOR"])
    _L(g, gi.outputs["Coat Roughness"], p.inputs["Coat Roughness"])
    noise = _n(g, "ShaderNodeTexNoise", -1000, -650)
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 2.0
    _L(g, tc.outputs["Object"], noise.inputs["Vector"])
    peel = _n(g, "ShaderNodeBump", -300, -700)
    peel.inputs["Distance"].default_value = 0.0006
    _L(g, gi.outputs["Peel"], peel.inputs["Strength"])
    _L(g, noise.outputs["Fac"], peel.inputs["Height"])
    _L(g, peel.outputs["Normal"], p.inputs["Coat Normal"])
    return g


# ------------------------------------------------------------------ plaid
def _band(g, coord, x, y, centre, width, peak=1.0):
    fr = _n(g, "ShaderNodeMath", x, y, operation="FRACT")
    _L(g, coord, fr.inputs[0])
    ramp = _n(g, "ShaderNodeValToRGB", x + 180, y)
    ramp.color_ramp.interpolation = "LINEAR"
    e = ramp.color_ramp.elements
    # soft-edged band (woven, not printed): 0 .. centre-w/2 .. centre+w/2 .. 0
    e[0].position, e[0].color = centre - width / 2 - 0.02, (0, 0, 0, 1)
    e[1].position, e[1].color = centre - width / 2 + 0.02, (peak, peak, peak, 1)
    e2 = e.new(centre + width / 2 - 0.02)
    e2.color = (peak, peak, peak, 1)
    e3 = e.new(centre + width / 2 + 0.02)
    e3.color = (0, 0, 0, 1)
    _L(g, fr.outputs["Value"], ramp.inputs["Fac"])
    return ramp.outputs["Color"]


def _build_plaid_uv():
    g = _fresh("VOLVO_PlaidUV")
    _iface(g, "Color", "OUTPUT", "NodeSocketColor")
    _iface(g, "Weave", "OUTPUT", "NodeSocketFloat")
    _iface(g, "U", "INPUT", "NodeSocketFloat", 0.0)
    _iface(g, "V", "INPUT", "NodeSocketFloat", 0.0)
    _iface(g, "Green", "INPUT", "NodeSocketColor", (0.02, 0.06, 0.03, 1))
    _iface(g, "Cream", "INPUT", "NodeSocketColor", (0.8, 0.75, 0.6, 1))
    _iface(g, "Repeat", "INPUT", "NodeSocketFloat", 0.12, 0.005, 2)
    gi = _n(g, "NodeGroupInput", -1400, 0)
    go = _n(g, "NodeGroupOutput", 900, 0)
    uu = _n(g, "ShaderNodeMath", -1200, 150, operation="DIVIDE")
    vv = _n(g, "ShaderNodeMath", -1200, -150, operation="DIVIDE")
    _L(g, gi.outputs["U"], uu.inputs[0])
    _L(g, gi.outputs["Repeat"], uu.inputs[1])
    _L(g, gi.outputs["V"], vv.inputs[0])
    _L(g, gi.outputs["Repeat"], vv.inputs[1])
    bu = _band(g, uu.outputs[0], -1000, 350, 0.5, 0.10, 0.7)     # wide cream band (70% cream: woven, not printed)
    bv = _band(g, vv.outputs[0], -1000, 100, 0.5, 0.10, 0.7)
    pu = _band(g, uu.outputs[0], -1000, -200, 0.12, 0.025, 0.9)   # thin pin-stripes
    pv = _band(g, vv.outputs[0], -1000, -450, 0.12, 0.025, 0.9)
    wide = _n(g, "ShaderNodeMath", -600, 250, operation="MAXIMUM")
    _L(g, bu, wide.inputs[0])
    _L(g, bv, wide.inputs[1])
    pin = _n(g, "ShaderNodeMath", -600, -300, operation="MAXIMUM")
    _L(g, pu, pin.inputs[0])
    _L(g, pv, pin.inputs[1])
    pin_s = _n(g, "ShaderNodeMath", -400, -300, operation="MULTIPLY")
    pin_s.inputs[1].default_value = 0.7
    _L(g, pin.outputs[0], pin_s.inputs[0])
    # overlap of the two wide bands is darker/denser (twill crossing): lerp toward a 50% mix
    cross = _n(g, "ShaderNodeMath", -600, 50, operation="MINIMUM")
    _L(g, bu, cross.inputs[0])
    _L(g, bv, cross.inputs[1])
    cross_s = _n(g, "ShaderNodeMath", -400, 50, operation="MULTIPLY")
    cross_s.inputs[1].default_value = 0.0
    _L(g, cross.outputs[0], cross_s.inputs[0])
    fac1 = _n(g, "ShaderNodeMath", -200, 200, operation="SUBTRACT")
    _L(g, wide.outputs[0], fac1.inputs[0])
    _L(g, cross_s.outputs[0], fac1.inputs[1])
    f1, a1, b1, r1 = _mix(g, 0, 150, True)
    _L(g, fac1.outputs[0], f1)
    _L(g, gi.outputs["Green"], a1)
    _L(g, gi.outputs["Cream"], b1)
    f2, a2, b2, r2 = _mix(g, 250, 100, True)
    _L(g, pin_s.outputs[0], f2)
    _L(g, r1, a2)
    _L(g, gi.outputs["Cream"], b2)
    _L(g, r2, go.inputs["Color"])
    # 'Weave' = twill/thread pattern for bump (fine diagonal)
    sm = _n(g, "ShaderNodeMath", 0, -500, operation="ADD")
    _L(g, uu.outputs[0], sm.inputs[0])
    _L(g, vv.outputs[0], sm.inputs[1])
    tw = _n(g, "ShaderNodeMath", 200, -500, operation="MULTIPLY")
    tw.inputs[1].default_value = 40.0
    _L(g, sm.outputs[0], tw.inputs[0])
    sine = _n(g, "ShaderNodeMath", 400, -500, operation="SINE")
    _L(g, tw.outputs[0], sine.inputs[0])
    _L(g, sine.outputs[0], go.inputs["Weave"])
    return g


def _build_plaid_tri():
    """Triplanar plaid in object space: dominant object-space normal axis picks the projection plane."""
    pu = bpy.data.node_groups.get("VOLVO_PlaidUV") or _build_plaid_uv()
    g = _fresh("VOLVO_PlaidTri")
    _iface(g, "Color", "OUTPUT", "NodeSocketColor")
    _iface(g, "Weave", "OUTPUT", "NodeSocketFloat")
    _iface(g, "Green", "INPUT", "NodeSocketColor", (0.02, 0.06, 0.03, 1))
    _iface(g, "Cream", "INPUT", "NodeSocketColor", (0.8, 0.75, 0.6, 1))
    _iface(g, "Repeat", "INPUT", "NodeSocketFloat", 0.12, 0.005, 2)
    gi = _n(g, "NodeGroupInput", -1200, 0)
    go = _n(g, "NodeGroupOutput", 900, 0)
    tc = _n(g, "ShaderNodeTexCoord", -1200, 300)
    sep = _n(g, "ShaderNodeSeparateXYZ", -1000, 300)
    _L(g, tc.outputs["Object"], sep.inputs[0])
    nsep = _n(g, "ShaderNodeSeparateXYZ", -1000, 100)
    _L(g, tc.outputs["Normal"], nsep.inputs[0])
    ab = []
    for i, ax in enumerate("XYZ"):
        a = _n(g, "ShaderNodeMath", -800, 200 - 120 * i, operation="ABSOLUTE")
        _L(g, nsep.outputs[ax], a.inputs[0])
        ab.append(a)
    # pairs (u, v) per projection: normal X -> (Y, Z); normal Y -> (X, Z); normal Z -> (X, Y)
    pairs = [("Y", "Z"), ("X", "Z"), ("X", "Y")]
    groups = []
    for i, (u, v) in enumerate(pairs):
        gn = _n(g, "ShaderNodeGroup", -400, 300 - 300 * i)
        gn.node_tree = pu
        _L(g, sep.outputs[u], gn.inputs["U"])
        _L(g, sep.outputs[v], gn.inputs["V"])
        for k in ("Green", "Cream", "Repeat"):
            _L(g, gi.outputs[k], gn.inputs[k])
        groups.append(gn)
    # x-dominant mask = |nx| >= |ny| and |nx| >= |nz|
    def dom(a, b, c, x, y):
        m1 = _n(g, "ShaderNodeMath", x, y, operation="GREATER_THAN")
        _L(g, a.outputs[0], m1.inputs[0]); _L(g, b.outputs[0], m1.inputs[1])
        m2 = _n(g, "ShaderNodeMath", x, y - 100, operation="GREATER_THAN")
        _L(g, a.outputs[0], m2.inputs[0]); _L(g, c.outputs[0], m2.inputs[1])
        m = _n(g, "ShaderNodeMath", x + 160, y - 50, operation="MULTIPLY")
        _L(g, m1.outputs[0], m.inputs[0]); _L(g, m2.outputs[0], m.inputs[1])
        return m
    mx = dom(ab[0], ab[1], ab[2], -600, 500)
    my = dom(ab[1], ab[0], ab[2], -600, 300)
    # Y-dominant unless X-dominant (ties resolved toward X); otherwise Z
    inv = _n(g, "ShaderNodeMath", -300, 450, operation="SUBTRACT")
    inv.inputs[0].default_value = 1.0
    _L(g, mx.outputs[0], inv.inputs[1])
    my2 = _n(g, "ShaderNodeMath", -150, 400, operation="MULTIPLY")
    _L(g, my.outputs[0], my2.inputs[0]); _L(g, inv.outputs[0], my2.inputs[1])
    for out_name, rgba in (("Color", True), ("Weave", False)):
        yy = 0 if rgba else -400
        fa, aa, ba, ra = _mix(g, 300, yy, rgba)
        fb, ab_, bb, rb = _mix(g, 500, yy, rgba)
        # a: Z projection -> Y projection by my2 ; b: result -> X projection by mx
        _L(g, my2.outputs[0], fa)
        _L(g, groups[2].outputs[out_name], aa); _L(g, groups[1].outputs[out_name], ba)
        _L(g, mx.outputs[0], fb)
        _L(g, ra, ab_); _L(g, groups[0].outputs[out_name], bb)
        _L(g, rb, go.inputs[out_name])
    return g


# ------------------------------------------------------------------ box edge
def _build_box_edge():
    g = _fresh("VOLVO_BoxEdge")
    _iface(g, "Edge", "OUTPUT", "NodeSocketFloat")
    _iface(g, "Border X", "INPUT", "NodeSocketFloat", 0.07, 0.001, 0.5)
    _iface(g, "Border Y", "INPUT", "NodeSocketFloat", 0.07, 0.001, 0.5)
    _iface(g, "Border Z", "INPUT", "NodeSocketFloat", 0.12, 0.001, 0.5)
    gi = _n(g, "NodeGroupInput", -1000, 0)
    go = _n(g, "NodeGroupOutput", 700, 0)
    tc = _n(g, "ShaderNodeTexCoord", -1000, 300)
    sep = _n(g, "ShaderNodeSeparateXYZ", -800, 300)
    _L(g, tc.outputs["Generated"], sep.inputs[0])
    ds = []
    for i, ax in enumerate("XYZ"):
        inv = _n(g, "ShaderNodeMath", -600, 300 - 200 * i, operation="SUBTRACT")
        inv.inputs[0].default_value = 1.0
        _L(g, sep.outputs[ax], inv.inputs[1])
        mn = _n(g, "ShaderNodeMath", -440, 300 - 200 * i, operation="MINIMUM")
        _L(g, sep.outputs[ax], mn.inputs[0]); _L(g, inv.outputs[0], mn.inputs[1])
        dv = _n(g, "ShaderNodeMath", -280, 300 - 200 * i, operation="DIVIDE")
        _L(g, mn.outputs[0], dv.inputs[0]); _L(g, gi.outputs["Border " + ax], dv.inputs[1])
        ds.append(dv)
    # median(a, b, c) = max(min(a, b), min(max(a, b), c))
    mn_ab = _n(g, "ShaderNodeMath", -100, 200, operation="MINIMUM")
    _L(g, ds[0].outputs[0], mn_ab.inputs[0]); _L(g, ds[1].outputs[0], mn_ab.inputs[1])
    mx_ab = _n(g, "ShaderNodeMath", -100, 0, operation="MAXIMUM")
    _L(g, ds[0].outputs[0], mx_ab.inputs[0]); _L(g, ds[1].outputs[0], mx_ab.inputs[1])
    mn_c = _n(g, "ShaderNodeMath", 100, 0, operation="MINIMUM")
    _L(g, mx_ab.outputs[0], mn_c.inputs[0]); _L(g, ds[2].outputs[0], mn_c.inputs[1])
    med = _n(g, "ShaderNodeMath", 300, 100, operation="MAXIMUM")
    _L(g, mn_ab.outputs[0], med.inputs[0]); _L(g, mn_c.outputs[0], med.inputs[1])
    _L(g, med.outputs[0], go.inputs["Edge"])
    return g


def _get(name, builder):
    return bpy.data.node_groups.get(name) or builder()


def car_paint():
    return _get("VOLVO_CarPaint", _build_car_paint)


def plaid_uv():
    return _get("VOLVO_PlaidUV", _build_plaid_uv)


def plaid_tri():
    return _get("VOLVO_PlaidTri", _build_plaid_tri)


def box_edge():
    return _get("VOLVO_BoxEdge", _build_box_edge)


def ensure_all(rebuild=True):
    """Build every group. rebuild=True replaces existing ones (call once, before materials reference them);
    the public car_paint()/plaid_tri()/... accessors return the existing group so materials share one copy."""
    if rebuild:
        for n in ("VOLVO_PlaidTri", "VOLVO_PlaidUV", "VOLVO_CarPaint", "VOLVO_BoxEdge"):
            old = bpy.data.node_groups.get(n)
            if old:
                bpy.data.node_groups.remove(old)
    return {"VOLVO_CarPaint": car_paint(), "VOLVO_PlaidTri": plaid_tri(), "VOLVO_BoxEdge": box_edge(),
            "VOLVO_PlaidUV": plaid_uv()}


def write_library(path):
    groups = ensure_all()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.data.libraries.write(path, set(groups.values()), fake_user=True)
    return path
