"""apply_materials.py - build shader node trees from hex values in the specs.

    blender --background car.blend --python scripts/apply_materials.py -- [--paint a|b] [--stripe]
        [--assign] [--force] [--strict] [--spec-dir DIR]

Creates (or rebuilds) these materials:
    MAT_Paint          multi-layer metallic paint: coloured base + metallic flake (noise-driven
                       metallic/normal) under a Principled clear coat (Coat Weight 1, IOR 1.5)
    MAT_Stripe         solid gloss paint for the optional white stripe
    MAT_Glass          Principled transmission, IOR 1.52, hex tint
    MAT_Leather        brown leather with Voronoi grain bump + sheen
    MAT_Wool_Plaid     green + cream procedural plaid (UV based), fuzzy sheen, fibre bump
    MAT_Canvas         cream canvas with woven bump
    MAT_Chrome, MAT_Rubber, MAT_Brass, MAT_Wood
Colour lookup: each material role searches the spec entries that carry a "hex" for an exact
id, then for ids containing all tokens of a pattern (see ROLES). The matched id is printed.
If nothing matches, the USER_BRIEF hex is used with a loud warning (error with --strict).
--paint a = Vernon Dark Green (default), b = British Racing Green.
--assign: apply by object custom property 'mat_role' (e.g. "leather") or by name token
          (see ASSIGN_TOKENS); only to objects with no material unless --force.
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                else os.environ.get("VOLVO_SCRIPTS_DIR", os.path.dirname(bpy.data.filepath)))
import load_spec as ls  # noqa: E402
import quiet_log as ql  # noqa: E402
ql.init("apply_materials")

# role -> (exact ids, token patterns [all tokens must be in id], fallback hex from USER_BRIEF / typical)
ROLES = {
    "paint_a": (["paint_vernon_dark_green", "paint_option_a", "paint_a"], [["vernon"], ["142"]], "#2C4636"),
    "paint_b": (["paint_british_racing_green", "paint_option_b", "paint_b"], [["british"], ["brg"]], "#004225"),
    "stripe": (["stripe_white", "paint_stripe"], [["stripe"]], "#F4F1EA"),
    "cream": (["canvas_cream", "seat_canvas_cream", "cream"], [["canvas", "cream"], ["cream"], ["canvas"]], "#EAE0CC"),
    "brown": (["leather_brown", "interior_brown", "brown"], [["leather", "brown"], ["brown"]], "#55251D"),
    "plaid_green": (["plaid_green", "wool_green"], [["plaid", "green"], ["wool", "green"]], "#2C4636"),
    "plaid_cream": (["plaid_cream", "wool_cream"], [["plaid", "cream"], ["wool", "cream"]], None),
    "glass_tint": (["glass_tint", "glass_tint_side"], [["glass", "tint"], ["glass"]], "#D6E2DD"),
    "chrome": (["chrome", "chrome_trim"], [["chrome"]], "#E6E7E9"),
    "rubber": (["rubber", "tire_rubber"], [["rubber"], ["tire"]], "#141414"),
    "brass": (["brass", "brass_bezel"], [["brass"]], "#B5A642"),
    "wood": (["wood", "wood_veneer"], [["wood"]], "#6B4A2B"),
}

ASSIGN_TOKENS = [  # first match wins; lowercase substring of object name
    (("windshield", "backlight", "glass", "window"), "MAT_Glass"),
    (("doorcard", "int_dash", "int_binnacle", "int_console", "int_toeboard"), "MAT_Trim"),
    (("int_floor", "int_tunnel", "int_parcel"), "MAT_Carpet"),
    (("int_headliner",), "MAT_Canvas"),
    (("tire", "tyre", "rubber"), "MAT_Rubber"),
    (("chrome", "hubcap", "spoke", "rim", "bumper"), "MAT_Chrome"),
    (("brass",), "MAT_Brass"),
    (("wood", "veneer"), "MAT_Wood"),
    (("stripe",), "MAT_Stripe"),
    (("leather", "steering", "shift_knob"), "MAT_Leather"),
    (("plaid", "seat", "wool"), "MAT_Wool_Plaid"),
    (("canvas", "trunk_liner", "headliner"), "MAT_Canvas"),
    (("body", "hood", "fender", "door", "roof", "trunk_lid", "quarter", "paint"), "MAT_Paint"),
]
ROLE_TO_MAT = {"paint": "MAT_Paint", "stripe": "MAT_Stripe", "glass": "MAT_Glass", "leather": "MAT_Leather",
               "wool": "MAT_Wool_Plaid", "plaid": "MAT_Wool_Plaid", "canvas": "MAT_Canvas", "chrome": "MAT_Chrome",
               "rubber": "MAT_Rubber", "brass": "MAT_Brass", "wood": "MAT_Wood",
               # stage 4 interior roles (build_interior.py): seats/headliner cream canvas, dash/door cards/console brown trim, carpet darker brown
               "seat": "MAT_Canvas", "headliner": "MAT_Canvas", "dash": "MAT_Trim", "doorcard": "MAT_Trim",
               "console": "MAT_Trim", "trim": "MAT_Trim", "carpet": "MAT_Carpet"}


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
def mat_paint(name, base_rgba, clear=True):
    """Layer stack: base pigment -> metallic flake (noise drives Metallic + micro-normal) -> clear coat."""
    m, nt = new_material(name)
    p, out = principled(nt)
    p.inputs["Base Color"].default_value = base_rgba
    setv(p, "Roughness", 0.38)
    setv(p, "IOR", 1.45)
    tc = texcoord(nt)
    mp = mapping(nt, 900.0)                      # tiny flakes (object space, metres)
    link(nt, tc.outputs["Object"], mp.inputs["Vector"])
    vor = node(nt, "ShaderNodeTexVoronoi", -800, 0, feature="F1")
    vor.inputs["Scale"].default_value = 1.0
    link(nt, mp.outputs["Vector"], vor.inputs["Vector"])
    ramp = node(nt, "ShaderNodeValToRGB", -600, 0)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.18, 0.18, 0.18, 1)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.55, 0.55, 0.55, 1)
    link(nt, vor.outputs["Distance"], ramp.inputs["Fac"])
    flake_metal = node(nt, "ShaderNodeMath", -400, 100, operation="MULTIPLY")
    flake_metal.inputs[1].default_value = 1.0
    link(nt, ramp.outputs["Color"], flake_metal.inputs[0])
    link(nt, flake_metal.outputs["Value"], p.inputs["Metallic"])
    bump_from(nt, vor.outputs["Distance"], 0.05, 0.0005, p, y=-250)   # flake sparkle in the base layer
    if clear:
        setv(p, "Coat Weight", 1.0)
        setv(p, "Coat Roughness", 0.02)
        setv(p, "Coat IOR", 1.5)
        setv(p, "Coat Tint", (1, 1, 1, 1))
    return m


def mat_solid_gloss(name, rgba, rough=0.3):
    m, nt = new_material(name)
    p, _ = principled(nt)
    p.inputs["Base Color"].default_value = rgba
    setv(p, "Roughness", rough)
    setv(p, "Coat Weight", 1.0)
    setv(p, "Coat Roughness", 0.02)
    return m


def mat_glass(name, rgba):
    m, nt = new_material(name)
    p, _ = principled(nt)
    p.inputs["Base Color"].default_value = rgba   # tint (transmission is multiplied by base colour)
    setv(p, "Metallic", 0.0)
    setv(p, "Roughness", 0.0)
    setv(p, "IOR", 1.52)
    setv(p, ("Transmission Weight", "Transmission"), 1.0)
    setv(p, ("Specular IOR Level", "Specular"), 0.5)
    m.use_backface_culling = False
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


def _stripe_mask(nt, axis_socket, x, y, centre, width):
    """fract(coord) -> 1 inside [centre-width/2, centre+width/2]."""
    fr = node(nt, "ShaderNodeMath", x, y, operation="FRACT")
    link(nt, axis_socket, fr.inputs[0])
    ramp = node(nt, "ShaderNodeValToRGB", x + 200, y)
    ramp.color_ramp.interpolation = "CONSTANT"
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0, 0, 0, 1)
    e[1].position, e[1].color = centre - width / 2, (1, 1, 1, 1)
    e2 = e.new(centre + width / 2)
    e2.color = (0, 0, 0, 1)
    link(nt, fr.outputs["Value"], ramp.inputs["Fac"])
    return ramp


def mat_wool_plaid(name, green, cream, brown=None):
    m, nt = new_material(name)
    p, _ = principled(nt)
    setv(p, "Roughness", 0.95)
    setv(p, ("Sheen Weight",), 1.0)
    setv(p, ("Sheen Roughness",), 0.35)
    setv(p, ("Sheen Tint",), cream)
    tc = texcoord(nt)
    mp = node(nt, "ShaderNodeMapping", -1000, 0)
    mp.inputs["Scale"].default_value = (6.0, 6.0, 6.0)         # 6 plaid repeats across the UV island
    link(nt, tc.outputs["UV"], mp.inputs["Vector"])
    sep = node(nt, "ShaderNodeSeparateXYZ", -800, 0)
    link(nt, mp.outputs["Vector"], sep.inputs["Vector"])
    mx = _stripe_mask(nt, sep.outputs["X"], -600, 300, 0.5, 0.14)   # wide cream band
    my = _stripe_mask(nt, sep.outputs["Y"], -600, 0, 0.5, 0.14)
    fx = _stripe_mask(nt, sep.outputs["X"], -600, -300, 0.15, 0.04)  # thin pin-stripes
    fy = _stripe_mask(nt, sep.outputs["Y"], -600, -600, 0.15, 0.04)
    mx_ = node(nt, "ShaderNodeMath", -200, 150, operation="MAXIMUM")
    link(nt, mx.outputs["Color"], mx_.inputs[0])
    link(nt, my.outputs["Color"], mx_.inputs[1])
    fn = node(nt, "ShaderNodeMath", -200, -450, operation="MAXIMUM")
    link(nt, fx.outputs["Color"], fn.inputs[0])
    link(nt, fy.outputs["Color"], fn.inputs[1])
    base = node(nt, "ShaderNodeMixRGB", 0, 200)
    base.inputs["Color1"].default_value = green
    base.inputs["Color2"].default_value = cream
    link(nt, mx_.outputs["Value"], base.inputs["Fac"])
    pin = node(nt, "ShaderNodeMixRGB", 200, 200)
    pin.inputs["Color2"].default_value = cream
    link(nt, base.outputs["Color"], pin.inputs["Color1"])
    scaled = node(nt, "ShaderNodeMath", 0, -450, operation="MULTIPLY")
    scaled.inputs[1].default_value = 0.6
    link(nt, fn.outputs["Value"], scaled.inputs[0])
    link(nt, scaled.outputs["Value"], pin.inputs["Fac"])
    link(nt, pin.outputs["Color"], p.inputs["Base Color"])
    # fibre fuzz
    mp3 = mapping(nt, 600.0, -1000, -700)
    link(nt, tc.outputs["Object"], mp3.inputs["Vector"])
    noise = node(nt, "ShaderNodeTexNoise", -800, -800)
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 8.0
    link(nt, mp3.outputs["Vector"], noise.inputs["Vector"])
    bump_from(nt, noise.outputs["Fac"], 0.4, 0.001, p, y=-700)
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
        if role:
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


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    paint = a[a.index("--paint") + 1].lower() if "--paint" in a else "a"
    if paint not in ("a", "b"):
        ql.error("[materials] ERROR: --paint must be a or b")
        sys.exit(2)
    sd = a[a.index("--spec-dir") + 1] if "--spec-dir" in a else None
    try:
        specs = ls.load_specs(sd, strict="--strict" in a)
        c = Colors(specs, strict="--strict" in a)
        mat_paint("MAT_Paint", c.rgba("paint_" + paint))
        mat_solid_gloss("MAT_Stripe", c.rgba("stripe"))
        mat_glass("MAT_Glass", c.rgba("glass_tint"))
        mat_leather("MAT_Leather", c.rgba("brown"))
        mat_wool_plaid("MAT_Wool_Plaid", c.rgba("plaid_green"), c.rgba("plaid_cream"))
        mat_canvas("MAT_Canvas", c.rgba("cream"))
        mat_metal("MAT_Chrome", c.rgba("chrome"), 0.03)
        mat_rubber("MAT_Rubber", c.rgba("rubber"))
        mat_metal("MAT_Brass", c.rgba("brass"), 0.28, 0.2)
        mat_wood("MAT_Wood", c.rgba("wood"))
        mat_matte("MAT_Trim", c.rgba("brown"), 0.6)
        mat_matte("MAT_Carpet", c.rgba("brown"), 0.95, 0.55)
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
