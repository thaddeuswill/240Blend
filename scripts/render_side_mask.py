"""Render an orthographic SIDE silhouette of the car meshes (alpha mask) for photo overlay checks.
Run: /root/venv-bpy42/bin/python tools/bpy_run.py build/car.blend scripts/render_side_mask.py --nosave [-- --out build/side_mask.png]
Writes OUT.png (RGBA, white where geometry) and OUT.json (pixel<->mm mapping).
Camera sits at -X looking +X: front (+Y) is on the LEFT, like the user's left-side photo.
Excluded: REFERENCE_CAGE objects, STUDIO_GROUND, lights, cameras. Mapping: Y = cy + (W/2 - u)/ppm, Z = cz + (H/2 - v)/ppm (mm).
"""
import json, os, sys
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else ".")
import quiet_log as ql  # noqa: E402
ql.init("render_side_mask")

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = argv[argv.index("--out") + 1] if "--out" in argv else "build/side_mask.png"
W, H, SCALE_MM, CY, CZ = 1800, 800, 5400.0, -100.0, 1200.0
ppm = W / SCALE_MM

sc = bpy.context.scene
cage = bpy.data.collections.get("REFERENCE_CAGE")
for o in sc.objects:
    hide = o.type != "MESH" or o.name == "STUDIO_GROUND" or (cage and o.name in cage.all_objects)
    o.hide_render = hide
cam_data = bpy.data.cameras.new("CAM_SIDE_MASK"); cam_data.type = "ORTHO"; cam_data.ortho_scale = SCALE_MM / 1000.0
cam = bpy.data.objects.new("CAM_SIDE_MASK", cam_data); sc.collection.objects.link(cam)
cam.location = (-20.0, CY / 1000.0, CZ / 1000.0); cam.rotation_euler = (1.5707963, 0.0, -1.5707963)
sc.camera = cam
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 4; sc.cycles.use_denoising = False
mat = bpy.data.materials.new("MASK_WHITE"); mat.use_nodes = True
nt = mat.node_tree; nt.nodes.clear()
em = nt.nodes.new("ShaderNodeEmission"); outn = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(em.outputs[0], outn.inputs[0])
bpy.context.view_layer.material_override = mat
sc.render.film_transparent = True
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "Standard"
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
sc.render.filepath = os.path.abspath(out)
bpy.ops.render.render(write_still=True)
json.dump({"W": W, "H": H, "ppm": ppm, "cy": CY, "cz": CZ}, open(out.replace(".png", ".json"), "w"))
ql.summary("[side_mask] wrote %s (%dx%d, %.3f px/mm)" % (out, W, H, ppm))
