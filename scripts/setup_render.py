"""setup_render.py - camera, world lighting, 3-point rig and Cycles (Metal) settings.

    blender --background car.blend --python scripts/setup_render.py -- --preset hero|orbit|preview
        [--hdri PATH] [--hdri-strength 1.0] [--hdri-rotation DEG] [--rig-strength F] [--no-rig]
        [--no-ground] [--azimuth DEG] [--focal MM] [--samples N] [--time-limit SEC]
        [--render] [--out PATH] [--spec-dir DIR]

Presets (conservative for a fanless M3 Air; override with --samples / --time-limit)
    preview  960x540 ,  48 spp, noise threshold 0.05
    hero    1920x1080, 256 spp, threshold 0.015, 16-bit PNG, 85 mm 3/4 front view
    orbit   1280x720 ,  96 spp, threshold 0.03, 120-frame turntable (pivot empty), 8-bit PNG

World: --hdri PATH, else $VOLVO_HDRI, else first .hdr/.exr in <repo>/assets/hdri or <blend dir>/hdri,
else a procedural Nishita sky (gradient background if that sky type is unavailable).
Car dimensions come from the specs (overall_length/width/height) when available; otherwise
defaults of 4.79 x 1.71 x 1.41 m are used for framing.
Objects created: CAM_Hero, CAM_Orbit, CAM_TARGET, ORBIT_PIVOT, LIGHT_Key/Fill/Rim, STUDIO_GROUND.
"""
import glob
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                else os.environ.get("VOLVO_SCRIPTS_DIR", os.path.dirname(bpy.data.filepath)))
import load_spec as ls  # noqa: E402
import quiet_log as ql  # noqa: E402
ql.init("setup_render")

PRESETS = {
    "preview": dict(res=(960, 540), samples=48, min_samples=16, threshold=0.05, frames=(1, 1), depth="8",
                    cam="CAM_Hero", persistent=False),
    "hero": dict(res=(1920, 1080), samples=256, min_samples=32, threshold=0.015, frames=(1, 1), depth="16",
                 cam="CAM_Hero", persistent=False),
    "orbit": dict(res=(1280, 720), samples=96, min_samples=16, threshold=0.03, frames=(1, 120), depth="8",
                  cam="CAM_Orbit", persistent=True),
}


def _args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

    def val(flag, default=None, cast=str):
        return cast(a[a.index(flag) + 1]) if flag in a else default
    o = dict(
        preset=val("--preset", "hero"), hdri=val("--hdri"), hdri_strength=val("--hdri-strength", 1.0, float),
        hdri_rot=val("--hdri-rotation", 0.0, float), rig_strength=val("--rig-strength", None, float),
        no_rig="--no-rig" in a, no_ground="--no-ground" in a, azimuth=val("--azimuth", -35.0, float),
        focal=val("--focal", None, float), samples=val("--samples", None, int),
        time_limit=val("--time-limit", 0.0, float), render="--render" in a, out=val("--out"),
        spec_dir=val("--spec-dir"))
    if o["preset"] not in PRESETS:
        ql.error("[render] ERROR: --preset must be one of %s" % sorted(PRESETS))
        sys.exit(2)
    return o


def car_dims(spec_dir):
    """(L, W, H) in metres from specs, or defaults."""
    try:
        s = ls.load_specs(spec_dir, quiet=True)
        return (ls.value_m(s, "overall_length"), ls.value_m(s, "overall_width_excl_mirrors"),
                ls.value_m(s, "overall_height_unladen"))
    except ls.SpecError as ex:
        ql.warn("[render] WARNING: using default car dimensions for framing (%s)" % str(ex).splitlines()[0])
        return 4.79, 1.71, 1.41


def _replace(name, obj):
    old = bpy.data.objects.get(name)
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    return obj


def _link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_empty(name, loc=(0, 0, 0), kind="PLAIN_AXES", size=0.2):
    _replace(name, None)
    o = bpy.data.objects.new(name, None)
    o.empty_display_type, o.empty_display_size, o.location = kind, size, loc
    return _link(o)


def track_to(obj, target):
    c = obj.constraints.new("TRACK_TO")
    c.target, c.track_axis, c.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"


def make_camera(name, loc, focal, target, parent=None):
    _replace(name, None)
    cam = bpy.data.cameras.get(name) or bpy.data.cameras.new(name)
    cam.lens, cam.sensor_width, cam.clip_start, cam.clip_end = focal, 36.0, 0.1, 100.0
    cam.dof.use_dof = True
    cam.dof.focus_object = target
    cam.dof.aperture_fstop = 8.0          # deep focus on a car; raise/lower for style
    o = bpy.data.objects.new(name, cam)
    _link(o)
    if parent:
        o.parent = parent
    o.location = loc
    track_to(o, target)
    return o


def frame_distance(dims, focal, margin=1.15):
    L, W, H = dims
    diag = math.sqrt(L * L + W * W)
    fov = 2 * math.atan(18.0 / focal)
    return margin * diag / (2 * math.tan(fov / 2))


def build_cameras(dims, o):
    L, W, H = dims
    target = make_empty("CAM_TARGET", (0, 0, H * 0.42), "SPHERE", 0.1)
    f_hero = o["focal"] or 85.0
    d = frame_distance(dims, f_hero)
    az = math.radians(o["azimuth"])               # 0 = dead ahead, negative = driver (left) side
    make_camera("CAM_Hero", (d * math.sin(az), d * math.cos(az), H * 0.62), f_hero, target)
    pivot = make_empty("ORBIT_PIVOT", (0, 0, 0), "ARROWS", 0.5)
    f_orb = o["focal"] or 50.0
    d2 = frame_distance(dims, f_orb, 1.1)
    make_camera("CAM_Orbit", (0, d2, H * 0.9), f_orb, target, parent=pivot)
    return pivot


def animate_orbit(pivot, f0, f1):
    pivot.animation_data_clear()
    pivot.rotation_mode = "XYZ"
    pivot.rotation_euler = (0, 0, 0)
    pivot.keyframe_insert("rotation_euler", index=2, frame=f0)
    # land on 360 deg at f1+1 so frame f1 is one step short of a full turn -> seamless loop
    pivot.rotation_euler = (0, 0, math.radians(360.0))
    pivot.keyframe_insert("rotation_euler", index=2, frame=f1 + 1)
    ad = pivot.animation_data
    if ad and ad.action:
        for fc in getattr(ad.action, "fcurves", []):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


# ---------------------------------------------------------------- world
def find_hdri(explicit):
    cands = [explicit, os.environ.get("VOLVO_HDRI")]
    dirs = []
    try:
        dirs.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "hdri"))
    except NameError:
        pass
    if bpy.data.filepath:
        dirs.append(os.path.join(os.path.dirname(bpy.data.filepath), "hdri"))
    for c in cands:
        if c:
            if os.path.isfile(c):
                return c
            ql.warn("[render] WARNING: HDRI not found: %s (falling back)" % c)
    for d in dirs:
        for pat in ("*.hdr", "*.exr"):
            hits = sorted(glob.glob(os.path.join(d, pat)))
            if hits:
                return os.path.normpath(hits[0])
    return None


def build_world(o):
    w = bpy.data.worlds.get("VolvoWorld") or bpy.data.worlds.new("VolvoWorld")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (600, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (400, 0)
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    path = find_hdri(o["hdri"])
    if path:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-600, 0)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-400, 0)
        mp.inputs["Rotation"].default_value[2] = math.radians(o["hdri_rot"])
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.location = (-150, 0)
        env.image = bpy.data.images.load(path, check_existing=True)
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = o["hdri_strength"]
        ql.info("[render] HDRI: %s" % path)
        return True
    ql.info("[render] No HDRI found (use --hdri / $VOLVO_HDRI / assets/hdri/*.hdr) -> procedural sky")
    try:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.location = (-150, 0)
        sky.sky_type = "NISHITA"
        sky.sun_elevation = math.radians(32)
        sky.sun_rotation = math.radians(150)
        sky.sun_size = math.radians(1.5)
        sky.sun_intensity = 0.8
        sky.air_density, sky.dust_density = 1.0, 1.5
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 1.0
    except (TypeError, RuntimeError, AttributeError) as ex:
        ql.warn("[render] Nishita sky unavailable (%s) -> gradient background" % ex)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
        ramp.color_ramp.elements[0].color = (0.55, 0.52, 0.48, 1)
        ramp.color_ramp.elements[1].color = (0.35, 0.55, 0.85, 1)
        nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    return False


# ---------------------------------------------------------------- lights
def build_rig(dims, strength):
    L, W, H = dims
    tgt = bpy.data.objects["CAM_TARGET"]
    r = max(L, W) * 1.1
    spec = [  # name, azimuth deg (0 = front), elevation, watts, size scale, colour
        ("LIGHT_Key", -50, 40, 1800, 0.9, (1.0, 0.96, 0.9)),
        ("LIGHT_Fill", 55, 20, 500, 1.3, (0.85, 0.92, 1.0)),
        ("LIGHT_Rim", 160, 35, 1100, 0.7, (1.0, 1.0, 1.0)),
    ]
    for name, azd, eld, watts, size, col in spec:
        _replace(name, None)
        ld = bpy.data.lights.get(name) or bpy.data.lights.new(name, "AREA")
        ld.type = "AREA"
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = r * size, r * size * 0.6
        ld.energy = watts * strength * (r / 5.0) ** 2
        ld.color = col
        ld.use_shadow = True
        ob = bpy.data.objects.new(name, ld)
        _link(ob)
        az, el = math.radians(azd), math.radians(eld)
        dist = r * 1.6
        ob.location = (dist * math.cos(el) * math.sin(az), dist * math.cos(el) * math.cos(az),
                       dist * math.sin(el) + 0.2)
        track_to(ob, tgt)


def build_ground(dims):
    _replace("STUDIO_GROUND", None)
    L = dims[0]
    me = bpy.data.meshes.get("STUDIO_GROUND") or bpy.data.meshes.new("STUDIO_GROUND")
    s = L * 6
    me.clear_geometry()
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    me.update()
    ob = bpy.data.objects.new("STUDIO_GROUND", me)
    _link(ob)
    mat = bpy.data.materials.get("MAT_StudioGround") or bpy.data.materials.new("MAT_StudioGround")
    mat.use_nodes = True
    p = mat.node_tree.nodes.get("Principled BSDF")
    if p:
        p.inputs["Base Color"].default_value = (0.18, 0.18, 0.18, 1)
        p.inputs["Roughness"].default_value = 0.75
    me.materials.clear()
    me.materials.append(mat)


# ---------------------------------------------------------------- cycles
def enable_metal(scene):
    cy = scene.cycles
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        used = []
        for d in prefs.devices:
            d.use = d.type != "CPU"
            if d.use:
                used.append(d.name)
        if used:
            cy.device = "GPU"
            ql.info("[render] Cycles device: Metal GPU -> %s" % ", ".join(used))
            return True
    except Exception as ex:  # noqa: BLE001 - any failure falls back to CPU
        ql.warn("[render] WARNING: Metal setup failed: %s" % ex)
    cy.device = "CPU"
    ql.warn("[render] WARNING: no Metal GPU found, using CPU (slow)")
    return False


def configure_cycles(scene, p, o):
    scene.render.engine = "CYCLES"
    cy = scene.cycles
    enable_metal(scene)
    cy.use_adaptive_sampling = True
    cy.samples = o["samples"] or p["samples"]
    cy.adaptive_threshold = p["threshold"]
    cy.adaptive_min_samples = p["min_samples"]
    cy.time_limit = o["time_limit"]
    cy.preview_samples = 32
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    for attr, v in (("denoising_input_passes", "RGB_ALBEDO_NORMAL"), ("denoising_prefilter", "ACCURATE"),
                    ("denoising_use_gpu", True)):
        try:
            setattr(cy, attr, v)
        except (TypeError, AttributeError):
            ql.warn("[render] note: %s unsupported here" % attr)
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 8, 3, 4
    cy.transmission_bounces, cy.transparent_max_bounces, cy.volume_bounces = 8, 8, 0
    cy.sample_clamp_direct, cy.sample_clamp_indirect = 0.0, 10.0
    cy.caustics_reflective = cy.caustics_refractive = False
    cy.blur_glossy = 0.5
    cy.use_auto_tile = True
    cy.tile_size = 2048
    r = scene.render
    r.resolution_x, r.resolution_y = p["res"]
    r.resolution_percentage = 100
    r.use_persistent_data = p["persistent"]
    r.film_transparent = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_depth = p["depth"]
    r.image_settings.compression = 15
    scene.frame_start, scene.frame_end = p["frames"]
    scene.render.fps = 24
    vs = scene.view_settings
    vs.view_transform = "AgX"
    try:
        vs.look = "AgX - Medium High Contrast"
    except TypeError:
        try:
            vs.look = "Medium High Contrast"
        except TypeError:
            pass
    scene.display_settings.display_device = "sRGB"
    scene.cycles.filter_width = 1.5


def main():
    o = _args()
    p = PRESETS[o["preset"]]
    scene = bpy.context.scene
    dims = car_dims(o["spec_dir"])
    pivot = build_cameras(dims, o)
    used_hdri = build_world(o)
    if not o["no_rig"]:
        build_rig(dims, o["rig_strength"] if o["rig_strength"] is not None else (0.35 if used_hdri else 1.0))
    if not o["no_ground"]:
        build_ground(dims)
    configure_cycles(scene, p, o)
    scene.camera = bpy.data.objects[p["cam"]]
    if o["preset"] == "orbit":
        animate_orbit(pivot, *p["frames"])
    out = o["out"] or os.path.join(os.path.dirname(bpy.data.filepath) if bpy.data.filepath else os.getcwd(),
                                   "renders", o["preset"] + ("_" if o["preset"] == "orbit" else ""))
    scene.render.filepath = out
    ql.summary("[render] preset=%s %dx%d spp=%d frames=%d-%d camera=%s out=%s" % (
        o["preset"], p["res"][0], p["res"][1], scene.cycles.samples, p["frames"][0], p["frames"][1],
        scene.camera.name, out))
    if o["render"]:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        bpy.ops.render.render(animation=(o["preset"] == "orbit"), write_still=(o["preset"] != "orbit"))


if __name__ == "__main__":
    main()
