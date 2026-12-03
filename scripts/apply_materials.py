"""apply_materials.py - build shader node trees from hex values in the specs.

    blender --background car.blend --python scripts/apply_materials.py -- [--paint a|b] [--stripe]
        [--assign] [--force] [--strict] [--spec-dir DIR]

Creates (or rebuilds) these materials:
    MAT_Paint          multi-layer metallic paint: coloured base + metallic flake (noise-driven
                       metallic/normal) under a Principled clear coat (Coat Weight 1, IOR 1.5)
    MAT_Stripe         solid gloss paint for the optional white stripe
    MAT_Glass          Principled transmission, IOR from spec glass_ior (1.52), hex tint; MAT_Aperture is the
                       transparent slot on the shell pocket floors / backing plate so the cabin shows through
    MAT_Bumper, MAT_Wheel, MAT_Seat (plaid + leather edging + cream piping), MAT_Trim, MAT_Carpet
    MAT_Leather        brown leather with Voronoi grain bump + sheen
    MAT_Wool_Plaid     green + cream procedural plaid (UV based), fuzzy sheen, fibre bump
    MAT_Canvas         cream canvas with woven bump
    MAT_Chrome, MAT_Rubber, MAT_Brass, MAT_Wood
Colour lookup: each material role searches the spec entries that carry a "hex" for an exact
id, then for ids containing all tokens of a pattern (see ROLES). The matched id is printed.
If nothing matches, the USER_BRIEF hex is used with a loud warning (error with --strict).
--paint a = Vernon Dark Green user swatch #2C4636 (default), b = British Racing Green,
        alt = PaintScratch Vernon #234B25 (comparison). Node groups live in shaders/volvo_nodegroups.py.
--assign: apply by object custom property 'mat_role' (e.g. "leather") or by name token
          (see ASSIGN_TOKENS); only to objects with no material unless --force.
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                else os.environ.get("VOLVO_SCRIPTS_DIR", os.path.dirname(bpy.data.filepath)))
import load_spec as ls  # noqa: E402
_SH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shaders") if "__file__" in globals() else None
sys.path.insert(0, os.path.normpath(_SH or os.path.join(os.path.dirname(bpy.data.filepath), "..", "shaders")))
import volvo_nodegroups as ng  # noqa: E402
import quiet_log as ql  # noqa: E402
ql.init("apply_materials")

# role -> (exact ids, token patterns [all tokens must be in id], fallback hex from USER_BRIEF / typical)
ROLES = {
    # paint_a is the USER swatch (specs/USER_BRIEF.md Option A); the PaintScratch value is the comparison alternative (--paint alt)
    "paint_a": (["paint_vernon_dark_green_142_user"], [], None),
    "paint_alt": (["paint_vernon_dark_green_142_paintscratch"], [], None),
    "paint_b": (["paint_british_racing_green"], [], None),
    "stripe": (["stripe_white", "paint_stripe"], [["stripe"]], "#F4F1EA"),
    "cream": (["canvas_cream", "seat_canvas_cream", "cream"], [["canvas", "cream"], ["cream"], ["canvas"]], "#EAE0CC"),
    "brown": (["interior_trim_brown", "leather_brown", "interior_brown", "brown"], [["leather", "brown"], ["brown"]], "#55251D"),
    "plaid_green": (["plaid_green", "wool_green", "wool_plaid"], [["plaid", "green"], ["wool", "green"]], "#2C4636"),
    "plaid_cream": (["plaid_cream", "wool_cream"], [["plaid", "cream"], ["wool", "cream"]], None),
    "glass_tint": (["glass_tint", "glass_tint_side"], [["glass", "tint"], ["glass"]], "#D6E2DD"),
    "chrome": (["chrome", "chrome_trim"], [["chrome"]], "#E6E7E9"),
    "rubber": (["rubber", "tire_rubber"], [["rubber"], ["tire"]], "#141414"),
    "brass": (["brass", "brass_bezel"], [["brass"]], "#B5A642"),
    "wood": (["wood", "wood_veneer"], [["wood"]], "#6B4A2B"),
    "wheel": (["wire_wheel_finish"], [], None),
    "carpet": (["carpet_dark_brown"], [], None),
}

# name overrides beat mat_role (the blockout scripts tag bumpers "trim" = brown interior trim, which is wrong for them)
NAME_OVERRIDES = [
    (("glass_backing",), "MAT_Aperture"),
    (("bumper",), "MAT_Bumper"),
    (("_rim",), "MAT_Wheel"),
    (("int_console",), "MAT_Wood"),
]
ASSIGN_TOKENS = [  # first match wins; lowercase substring of object name
    (("windshield", "backlight", "glass", "window"), "MAT_Glass"),
    (("doorcard", "int_dash", "int_binnacle", "int_console", "int_toeboard"), "MAT_Trim"),
    (("int_floor", "int_tunnel", "int_parcel"), "MAT_Carpet"),
    (("int_headliner",), "MAT_Canvas"),
    (("tire", "tyre", "rubber", "shutline"), "MAT_Rubber"),
    (("bumper",), "MAT_Bumper"),
    (("chrome", "hubcap", "spoke", "rim"), "MAT_Chrome"),
    (("brass",), "MAT_Brass"),
    (("wood", "veneer"), "MAT_Wood"),
    (("stripe",), "MAT_Stripe"),
    (("leather", "steering", "shift_knob"), "MAT_Leather"),
    (("plaid", "seat", "wool", "bench"), "MAT_Seat"),
    (("canvas", "trunk_liner", "headliner"), "MAT_Canvas"),
    (("body", "hood", "fender", "door", "roof", "trunk_lid", "quarter", "paint"), "MAT_Paint"),
]
ROLE_TO_MAT = {"paint": "MAT_Paint", "stripe": "MAT_Stripe", "glass": "MAT_Glass", "leather": "MAT_Leather",
               "wool": "MAT_Wool_Plaid", "plaid": "MAT_Wool_Plaid", "canvas": "MAT_Canvas", "chrome": "MAT_Chrome",
               "rubber": "MAT_Rubber", "brass": "MAT_Brass", "wood": "MAT_Wood",
               "bumper": "MAT_Bumper", "wheel": "MAT_Wheel", "aperture": "MAT_Aperture",
               # interior roles (build_interior.py): seats = wool plaid panels with leather edging + cream piping,
               # headliner cream canvas, dash/door cards brown trim, console wood-faced, carpet dark brown
               "seat": "MAT_Seat", "headliner": "MAT_Canvas", "dash": "MAT_Trim", "doorcard": "MAT_Trim",
               "console": "MAT_Wood", "trim": "MAT_Trim", "carpet": "MAT_Carpet"}


# ------------------------------------------------------------ colour resolution
class Colors:
    def __init__(self, specs, strict):
        self.specs, self.strict = specs, strict
        self.resolved = {}

    def hex(self, role):
        if role in self.resolved:
            return self.resolved[role]
        ids, patterns, fb = ROLES[role]
        h = None
        for i in ids:
            e = self.specs.get(i)
            if e and "hex" in e:
                h, why = e["hex"], i
                break
        if h is None:
            for toks in patterns:
                for i, e in sorted(self.specs.items()):
                    if "hex" in e and all(t in i.lower() for t in toks):
                        h, why = e["hex"], i
                        break
                if h:
                    break
        if h is None:
            if self.strict or fb is None:
                if fb is None and not self.strict:
                    other = "cream" if role == "plaid_cream" else None
                    if other:
                        return self.hex(other)
                raise ls.SpecError("No spec colour for role %r. Looked for ids %s or ids containing %s."
                                   % (role, ids, patterns))
            ql.warn("[materials] WARNING: role %-12s not in specs -> fallback %s (USER_BRIEF/typical)" % (role, fb))
            h, why = fb, "FALLBACK"
        else:
            conf = self.specs[why]["confidence"] if why in self.specs else "?"
            ql.info("[materials] role %-12s <- %-34s %s (%s)" % (role, why, h, conf))
        self.resolved[role] = h
        return h

    def param(self, eid, key, default):
        """Numeric parameter from an entry's params block (e.g. glass_ior.ior), with a loud note if absent."""
        v = (self.specs.get(eid) or {}).get("params", {}).get(key)
        if v is None:
            ql.warn("[materials] WARNING: %s.params.%s missing -> default %s" % (eid, key, default))
            return default
        ql.info("[materials] param %s.%s = %s (%s)" % (eid, key, v, self.specs[eid]["confidence"]))
        return v

    def rgba(self, role):
        r, g, b = ls.hex_to_linear_rgb(self.hex(role))
        return (r, g, b, 1.0)


# ------------------------------------------------------------ node helpers
def new_material(name):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    return m, nt


def node(nt, type_, x=0, y=0, **props):
    n = nt.nodes.new(type_)
    n.location = (x, y)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def sock(n, *names):
    """Find the first existing input socket by name (handles Blender version renames)."""
    for nm in names:
        if nm in n.inputs:
            return n.inputs[nm]
    raise KeyError("none of %s on %s" % (names, n.name))


def setv(n, name_or_names, value):
    names = (name_or_names,) if isinstance(name_or_names, str) else name_or_names
    try:
        sock(n, *names).default_value = value
    except KeyError:
        ql.warn("[materials] note: socket %s missing on Principled (Blender version?)" % (names,))


def principled(nt, out_x=300):
    p = node(nt, "ShaderNodeBsdfPrincipled", 0, 0)
    out = node(nt, "ShaderNodeOutputMaterial", out_x + 300, 0)
    nt.links.new(p.outputs["BSDF"], out.inputs["Surface"])
    return p, out


def link(nt, a, b):
    nt.links.new(a, b)


def bump_from(nt, height_socket, strength, distance, p, x=-200, y=-400):
    b = node(nt, "ShaderNodeBump", x, y)
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = distance
    link(nt, height_socket, b.inputs["Height"])
    link(nt, b.outputs["Normal"], p.inputs["Normal"])
    return b


def texcoord(nt, x=-1200, y=0):
    return node(nt, "ShaderNodeTexCoord", x, y)


def mapping(nt, scale, x=-1000, y=0, vec_type="POINT"):
    m = node(nt, "ShaderNodeMapping", x, y, vector_type=vec_type)
    m.inputs["Scale"].default_value = (scale, scale, scale)
    return m


# ------------------------------------------------------------ materials
def mat_paint(name, base_rgba, coat_ior=1.5):
    """Layer stack: pigment base -> metallic flake -> clear coat, as the reusable VOLVO_CarPaint group."""
    m, nt = new_material(name)
    g = node(nt, "ShaderNodeGroup", 0, 0)
    g.node_tree = ng.car_paint()
    out = node(nt, "ShaderNodeOutputMaterial", 300, 0)
    g.inputs["Base Color"].default_value = base_rgba
    g.inputs["Coat IOR"].default_value = coat_ior
    link(nt, g.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_solid_gloss(name, rgba, rough=0.3):
    m, nt = new_material(name)
    p, _ = principled(nt)
    p.inputs["Base Color"].default_value = rgba
    setv(p, "Roughness", rough)
    setv(p, "Coat Weight", 1.0)
    setv(p, "Coat Roughness", 0.02)
    return m


def mat_glass(name, rgba, ior):
    """Principled transmission glass: IOR from spec glass_ior, tint = spec glass_tint, smooth, no culling."""
    m, nt = new_material(name)
    p, _ = principled(nt)
    p.inputs["Base Color"].default_value = rgba   # tint (transmission is multiplied by base colour)
    setv(p, "Metallic", 0.0)
    setv(p, "Roughness", 0.0)
    setv(p, "IOR", ior)
    setv(p, ("Transmission Weight", "Transmission"), 1.0)
    setv(p, ("Specular IOR Level", "Specular"), 0.5)
    m.use_backface_culling = False
    m.pass_index = 2
    return m


def mat_aperture(name):
    """Invisible 'window opening': the shell pocket floor and backing plate behind the glass, so the cabin shows through."""
    m, nt = new_material(name)
    t = node(nt, "ShaderNodeBsdfTransparent", 0, 0)
    out = node(nt, "ShaderNodeOutputMaterial", 300, 0)
    link(nt, t.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_bumper(name, rgba, rough=0.45, ior=1.46):
    """Black moulded bumper plastic / trim: satin, slight grain, dielectric."""
    m, nt = new_material(name)
    p, _ = principled(nt)
    p.inputs["Base Color"].default_value = rgba
    setv(p, "Roughness", rough)
    setv(p, "IOR", ior)
    tc = texcoord(nt)
    noise = node(nt, "ShaderNodeTexNoise", -600, -300)
    noise.inputs["Scale"].default_value = 400.0
    link(nt, tc.outputs["Object"], noise.inputs["Vector"])
    bump_from(nt, noise.outputs["Fac"], 0.1, 0.0003, p)
    return m


def mat_seat(name, green, cream, brown):
    """Seat upholstery on box meshes: wool plaid panels, brown leather edging, cream piping line between them.
    Edge bands come from VOLVO_BoxEdge (Generated coords, so no UVs are needed)."""
    m, nt = new_material(name)
    p, _ = principled(nt)
    setv(p, "Roughness", 0.95)
    setv(p, ("Sheen Weight",), 0.25)
    setv(p, ("Sheen Roughness",), 0.4)
    setv(p, ("Sheen Tint",), cream)
    tri = node(nt, "ShaderNodeGroup", -700, 250)
    tri.node_tree = ng.plaid_tri()
    tri.inputs["Green"].default_value = green
    tri.inputs["Cream"].default_value = cream
    tri.inputs["Repeat"].default_value = 0.16
    edge = node(nt, "ShaderNodeGroup", -700, -150)
    edge.node_tree = ng.box_edge()
    # edging (leather) where Edge < 1, piping (cream) where 1 <= Edge < 1.3
    lea = node(nt, "ShaderNodeMath", -450, -50, operation="LESS_THAN")
    lea.inputs[1].default_value = 1.0
    link(nt, edge.outputs["Edge"], lea.inputs[0])
    pip = node(nt, "ShaderNodeMath", -450, -250, operation="LESS_THAN")
    pip.inputs[1].default_value = 1.3
    link(nt, edge.outputs["Edge"], pip.inputs[0])
    c1 = node(nt, "ShaderNodeMixRGB", -200, 100)          # plaid -> cream piping
    c1.inputs["Color2"].default_value = cream
    link(nt, pip.outputs["Value"], c1.inputs["Fac"])
    link(nt, tri.outputs["Color"], c1.inputs["Color1"])
    c2 = node(nt, "ShaderNodeMixRGB", 0, 100)             # -> brown leather edging
    c2.inputs["Color2"].default_value = brown
    link(nt, lea.outputs["Value"], c2.inputs["Fac"])
    link(nt, c1.outputs["Color"], c2.inputs["Color1"])
    link(nt, c2.outputs["Color"], p.inputs["Base Color"])
    # roughness: leather edging is smoother than wool
    rr = node(nt, "ShaderNodeMath", 0, -150, operation="MULTIPLY_ADD")
    rr.inputs[1].default_value = -0.45
    rr.inputs[2].default_value = 0.95
    link(nt, lea.outputs["Value"], rr.inputs[0])
    link(nt, rr.outputs["Value"], p.inputs["Roughness"])
    # fibre weave bump (wool) fading out on the leather
    wv = node(nt, "ShaderNodeMath", -450, 300, operation="MULTIPLY")
    wv.inputs[1].default_value = 0.5
    link(nt, tri.outputs["Weave"], wv.inputs[0])
    nz = node(nt, "ShaderNodeTexNoise", -700, -450)
    nz.inputs["Scale"].default_value = 1500.0
    nz.inputs["Detail"].default_value = 6.0
    tc = texcoord(nt, -950, -450)
    link(nt, tc.outputs["Object"], nz.inputs["Vector"])
    add = node(nt, "ShaderNodeMath", -250, 250, operation="ADD")
    link(nt, wv.outputs["Value"], add.inputs[0])
    link(nt, nz.outputs["Fac"], add.inputs[1])
    bump_from(nt, add.outputs["Value"], 0.35, 0.0008, p, y=-450)
    return m


def mat_leather(name, rgba):
    m, nt = new_material(name)
    p, _ = principled(nt)
    p.inputs["Base Color"].default_value = rgba
    setv(p, "Roughness", 0.48)
    setv(p, "IOR", 1.45)
    setv(p, ("Sheen Weight",), 0.15)
    setv(p, ("Sheen Roughness",), 0.5)
    setv(p, ("Coat Weight",), 0.08)
    setv(p, ("Coat Roughness",), 0.3)
    tc = texcoord(nt)
    mp = mapping(nt, 220.0)
    link(nt, tc.outputs["Object"], mp.inputs["Vector"])
    vor = node(nt, "ShaderNodeTexVoronoi", -800, -300, feature="DISTANCE_TO_EDGE")
    link(nt, mp.outputs["Vector"], vor.inputs["Vector"])
    noise = node(nt, "ShaderNodeTexNoise", -800, -550)
    noise.inputs["Scale"].default_value = 40.0
    link(nt, mp.outputs["Vector"], noise.inputs["Vector"])
    mix = node(nt, "ShaderNodeMath", -600, -400, operation="ADD")
    link(nt, vor.outputs["Distance"], mix.inputs[0])
    nm = node(nt, "ShaderNodeMath", -700, -600, operation="MULTIPLY")
    nm.inputs[1].default_value = 0.25
    link(nt, noise.outputs["Fac"], nm.inputs[0])
    link(nt, nm.outputs["Value"], mix.inputs[1])
    bump_from(nt, mix.outputs["Value"], 0.35, 0.0006, p)
    return m


def mat_wool_plaid(name, green, cream):
    """Generic wool plaid (triplanar in object space; the blockout meshes have no UVs)."""
    m, nt = new_material(name)
    p, _ = principled(nt)
    setv(p, "Roughness", 0.95)
    setv(p, ("Sheen Weight",), 0.25)
    setv(p, ("Sheen Roughness",), 0.35)
    setv(p, ("Sheen Tint",), cream)
    tri = node(nt, "ShaderNodeGroup", -500, 0)
    tri.node_tree = ng.plaid_tri()
    tri.inputs["Green"].default_value = green
    tri.inputs["Cream"].default_value = cream
    link(nt, tri.outputs["Color"], p.inputs["Base Color"])
    bump_from(nt, tri.outputs["Weave"], 0.3, 0.0008, p)
    return m


def mat_canvas(name, rgba):
    m, nt = new_material(name)
    p, _ = principled(nt)
    p.inputs["Base Color"].default_value = rgba
    setv(p, "Roughness", 0.9)
    setv(p, ("Sheen Weight",), 0.3)
    tc = texcoord(nt)
    mp = mapping(nt, 1.0)
    link(nt, tc.outputs["Object"], mp.inputs["Vector"])
    w1 = node(nt, "ShaderNodeTexWave", -800, 100, bands_direction="X")
    w2 = node(nt, "ShaderNodeTexWave", -800, -150, bands_direction="Y")
    for w in (w1, w2):
        w.inputs["Scale"].default_value = 700.0
        w.inputs["Distortion"].default_value = 0.8
        w.inputs["Detail"].default_value = 1.0
        link(nt, mp.outputs["Vector"], w.inputs["Vector"])
    add = node(nt, "ShaderNodeMath", -550, 0, operation="ADD")
    link(nt, w1.outputs["Fac"], add.inputs[0])
    link(nt, w2.outputs["Fac"], add.inputs[1])
    bump_from(nt, add.outputs["Value"], 0.5, 0.0008, p)
    return m


def mat_metal(name, rgba, rough, aniso=0.0):
    m, nt = new_material(name)
    p, _ = principled(nt)
    p.inputs["Base Color"].default_value = rgba
    setv(p, "Metallic", 1.0)
    setv(p, "Roughness", rough)
    if aniso:
        setv(p, "Anisotropic", aniso)
    return m


def mat_rubber(name, rgba):
    m, nt = new_material(name)
    p, _ = principled(nt)
    p.inputs["Base Color"].default_value = rgba
    setv(p, "Roughness", 0.85)
    setv(p, "Specular IOR Level", 0.25)
    tc = texcoord(nt)
    noise = node(nt, "ShaderNodeTexNoise", -600, -300)
    noise.inputs["Scale"].default_value = 250.0
    link(nt, tc.outputs["Object"], noise.inputs["Vector"])
    bump_from(nt, noise.outputs["Fac"], 0.15, 0.0004, p)
    return m


def mat_matte(name, rgba, rough, scale=1.0):
    """Plain interior plastic / carpet: colour (optionally darkened) + roughness."""
    m, nt = new_material(name)
    p, _ = principled(nt)
    r, g, b, a = rgba
    p.inputs["Base Color"].default_value = (r * scale, g * scale, b * scale, a)
    setv(p, "Roughness", rough)
    return m


def mat_wood(name, rgba):
    m, nt = new_material(name)
    p, _ = principled(nt)
    setv(p, "Roughness", 0.35)
    setv(p, ("Coat Weight",), 0.6)
    setv(p, ("Coat Roughness",), 0.08)
    tc = texcoord(nt)
    mp = node(nt, "ShaderNodeMapping", -1000, 0)
    mp.inputs["Scale"].default_value = (4.0, 40.0, 4.0)       # long grain along local Y
    link(nt, tc.outputs["Object"], mp.inputs["Vector"])
    wave = node(nt, "ShaderNodeTexWave", -800, 0, wave_type="BANDS", bands_direction="X")
    wave.inputs["Scale"].default_value = 6.0
    wave.inputs["Distortion"].default_value = 6.0
    wave.inputs["Detail"].default_value = 3.0
    link(nt, mp.outputs["Vector"], wave.inputs["Vector"])
    ramp = node(nt, "ShaderNodeValToRGB", -550, 0)
    r, g, b, _ = rgba
    ramp.color_ramp.elements[0].color = (r * 0.55, g * 0.55, b * 0.55, 1)
    ramp.color_ramp.elements[1].color = (min(r * 1.25, 1), min(g * 1.25, 1), min(b * 1.25, 1), 1)
    link(nt, wave.outputs["Fac"], ramp.inputs["Fac"])
    link(nt, ramp.outputs["Color"], p.inputs["Base Color"])
    return m


# ------------------------------------------------------------ assignment
def assign(force=False):
    n = 0
    for o in bpy.context.scene.objects:
        if o.type not in {"MESH", "CURVE", "SURFACE", "FONT"} or o.name.startswith("REF_"):
            continue
        if o.data.materials and not force and any(o.data.materials):
            continue
        matname = None
        role = str(o.get("mat_role", "")).lower()
        low0 = o.name.lower()
        ov = next((mn for toks, mn in NAME_OVERRIDES if any(t in low0 for t in toks)), None)
        if ov:
            matname = ov
        elif role:
            matname = ROLE_TO_MAT.get(role)
            if not matname:
                ql.warn("[materials] WARNING: %s has unknown mat_role %r (known: %s)" % (o.name, role, sorted(ROLE_TO_MAT)))
        else:
            low = o.name.lower()
            for toks, mn in ASSIGN_TOKENS:
                if any(t in low for t in toks):
                    matname = mn
                    break
        mat = bpy.data.materials.get(matname) if matname else None
        if mat is None:
            continue
        o.data.materials.clear()
        o.data.materials.append(mat)
        n += 1
    ql.info("[materials] assigned materials to %d object(s)" % n)
    open_apertures()


def open_apertures():
    """Give BODY_SHELL a second material slot (MAT_Aperture, transparent) on the glass-pocket floor faces.
    Only a per-face material index changes; no vertex moves, so verify_dimensions is unaffected.
    A shell face is a pocket floor when its centre is within 15 mm of a GLASS_* panel and its normal is within
    ~35 degrees of that panel's local normal (pocket side walls are perpendicular and stay painted)."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    shell, ap = bpy.data.objects.get("BODY_SHELL"), bpy.data.materials.get("MAT_Aperture")
    if shell is None or ap is None:
        return
    me = shell.data
    while len(me.materials) < 2:
        me.materials.append(None)
    me.materials[1] = ap
    trees = []
    for o in bpy.data.objects:
        if o.name.startswith("GLASS_") and o.name != "GLASS_BACKING" and o.type == "MESH":
            depsgraph = bpy.context.evaluated_depsgraph_get()
            mw = o.matrix_world
            verts = [mw @ v.co for v in o.data.vertices]
            polys = [tuple(p.vertices) for p in o.data.polygons]
            trees.append((BVHTree.FromPolygons(verts, polys), mw.to_3x3()))
    mws = shell.matrix_world
    nmat = mws.to_3x3()
    n = 0
    for poly in me.polygons:
        c = mws @ poly.center
        nrm = (nmat @ poly.normal).normalized()
        hit = False
        for t, _m in trees:
            loc, gn, idx, d = t.find_nearest(c, 0.015)
            if loc is not None and abs(nrm.dot(gn)) > 0.82:
                hit = True
                break
        poly.material_index = 1 if hit else 0
        n += hit
    me.update()
    ql.info("[materials] BODY_SHELL: %d pocket-floor face(s) set to MAT_Aperture" % n)


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    paint = a[a.index("--paint") + 1].lower() if "--paint" in a else "a"
    if paint not in ("a", "b", "alt"):
        ql.error("[materials] ERROR: --paint must be a (user #2C4636), b (BRG) or alt (PaintScratch #234B25)")
        sys.exit(2)
    sd = a[a.index("--spec-dir") + 1] if "--spec-dir" in a else None
    try:
        ng.ensure_all()
        specs = ls.load_specs(sd, strict="--strict" in a)
        c = Colors(specs, strict="--strict" in a)
        mat_paint("MAT_Paint", c.rgba("paint_" + ("alt" if paint == "alt" else paint)),
                  coat_ior=c.param("clearcoat_ior", "coat_ior", 1.5))
        mat_solid_gloss("MAT_Stripe", c.rgba("stripe"))
        mat_glass("MAT_Glass", c.rgba("glass_tint"), c.param("glass_ior", "ior", 1.52))
        mat_aperture("MAT_Aperture")
        mat_bumper("MAT_Bumper", c.rgba("rubber"), ior=c.param("black_rubber_trim", "ior", 1.46))
        mat_seat("MAT_Seat", c.rgba("plaid_green"), c.rgba("plaid_cream"), c.rgba("brown"))
        mat_leather("MAT_Leather", c.rgba("brown"))
        mat_wool_plaid("MAT_Wool_Plaid", c.rgba("plaid_green"), c.rgba("plaid_cream"))
        mat_canvas("MAT_Canvas", c.rgba("cream"))
        mat_metal("MAT_Chrome", c.rgba("chrome"), 0.03)
        mat_metal("MAT_Wheel", c.rgba("wheel"), 0.12)
        mat_rubber("MAT_Rubber", c.rgba("rubber"))
        mat_metal("MAT_Brass", c.rgba("brass"), 0.28, 0.2)
        mat_wood("MAT_Wood", c.rgba("wood"))
        mat_matte("MAT_Trim", c.rgba("brown"), 0.6)
        mat_matte("MAT_Carpet", c.rgba("carpet"), 0.95)
    except ls.SpecError as ex:
        ql.error("[materials] ERROR: %s" % ex)
        sys.exit(2)
    for m in bpy.data.materials:
        if m.name.startswith("MAT_"):
            m.use_fake_user = True
    if "--assign" in a:
        assign("--force" in a)
    ql.summary("[materials] done (paint option %s)" % paint.upper())


if __name__ == "__main__":
    main()
