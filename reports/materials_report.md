# Materials report: palette applied to the 1989 Volvo 240 DL blockout

Status: partial. Every object has a material; colours come from specs/materials.json ids only. verify_dimensions 46/46 pass after materials (shell geometry untouched; only a per-face material index was added).
Run: `/root/venv-bpy42/bin/python tools/bpy_run.py build/car.blend scripts/apply_materials.py --assign --force [--paint a|b|alt] [--stripe]` then `scripts/render_look.py --nosave -- --view hero|side|interior`.
Renders (git-ignored, CPU, 1280x720, 64 spp, Nishita sky, exposure -0.6): build/renders/materials_hero.png, materials_side.png, materials_interior.png.
Node groups (source, rebuilt on each run): shaders/volvo_nodegroups.py: VOLVO_CarPaint, VOLVO_PlaidUV, VOLVO_PlaidTri, VOLVO_BoxEdge (`write_library()` also writes a .blend, git-ignored).

## What was done
- Paint: user swatch paint_vernon_dark_green_142_user #2C4636 is now the source for `--paint a`. Before this stage the token fallback silently picked the PaintScratch id (#234B25); fixed with exact ids. `--paint alt` = PaintScratch #234B25 (comparison), `--paint b` = BRG. Layers: pigment base, Voronoi metallic flake (12% metallic, micro-normal), clear coat (coat IOR 1.5 from clearcoat_ior) with orange-peel normal on the coat.
- Bumpers: were tagged "trim" and took the brown interior trim material. Now mat_role "bumper" (build_body_blockout.py) / name override -> MAT_Bumper, black_rubber_trim #1A1A1A, satin roughness 0.45, IOR 1.46 from the spec.
- Tires: MAT_Rubber. Wheels: discs use MAT_Wheel (wire_wheel_finish #C9CCCE, roughness 0.12; build_wheels tags rims "wheel"). Plain disc only.
- Glass: Principled transmission, IOR 1.52 (glass_ior spec param), tint glass_tint #DCE8E0. Root cause of "dark and opaque": the stage-3 glass sits in a 12 mm pocket in a closed solid shell over a dark backing plate, so nothing existed behind it to see. Fix without moving vertices: BODY_SHELL got a second slot MAT_Aperture (transparent) on 478 pocket-floor faces (face centre within 15 mm of a glass panel, normal within ~35 deg), and GLASS_BACKING (role "aperture") uses it. Pocket side walls stay painted and read as the glass seal frame.
- Interior: seats and rear bench MAT_Seat = wool plaid panels (wool_plaid green + canvas cream, triplanar so no UVs needed) inside brown leather edging (interior_trim_brown) with a cream piping line, edge bands from Generated coords; headliner cream canvas; dash, binnacle, toeboard, door cards brown trim; console wood-faced (wood_console); steering wheel and shifter brown leather; carpet new spec entry carpet_dark_brown #2F1410 (derived: brown x 0.55; replaces a factor hard-coded in the script); floor/tunnel/parcel shelf carpet.
- Colour lookup bug fixed: role "brown" matched carpet_dark_brown alphabetically; exact id interior_trim_brown now first. plaid_green now resolves wool_plaid instead of the hard-coded fallback.

## Where it agrees
- All 66 non-reference meshes carry a material; hex values trace to spec ids (logs/apply_materials_*.txt lists each id and confidence).
- Interior is visible through the side glass and windshield in the exterior renders; cutaway shows plaid panels, edging, piping, wood console, brown dash/cards, carpet.
- verify_dimensions 46/46; validate_specs passes (one existing warn: clearcoat_ior has one source).

## Where it does not (critique of the renders, as CG)
- Hero: the bonnet and boot read blown-out white (clear coat reflecting a large bright sky on flat faceted planes); the paint on lit side faces reads olive/grey rather than deep green because the AgX view transform desaturates and the pale ground bounces into the vertical panels. The real swatch is darker and more saturated than the render suggests; judge hue from the shaded fender.
- Geometry dominates the CG feel: flat faceted panels with hard creases give a low-poly look no shader fixes; no rounded edges, so no highlight roll-off; bumpers are plain slabs; wheels are flat discs whose chrome reflects a blob of sky with a pinched centre.
- Glass reads as tinted clear and the cabin is visible, but the glass is a 3 mm flat slab with no reflections of anything but sky, so it looks like cellophane; no window frames, no seals, no wipers, shut-lines are single black lines.
- Studio ground is a featureless pale plane that blows out in the sky exposure, so shadows float and the car lacks contact darkening and a believable environment (no HDRI available here).
- Interior: AgX plus warm sun pushes #55251D toward a salmon terracotta in direct light (reads pink on the dash top); true colour is only seen in shade. Plaid reads as a grid with cream bands rather than a woven tartan (two bands plus a pin-stripe, no thread-level twill or colour crossing); piping and edging are uniform-width on box edges, no stitching. Box seats and a flat slab dash mean the materials sit on wrong shapes. Console wood grain is a wavy Wave-texture, too regular.
- Paint flake is not visible at this resolution; the clear coat shows only as reflection, no orange peel visible.

## What this does not prove
- No colour-accuracy proof: colours are the spec hex values, which are estimates; renders are filtered by Nishita sky, AgX and a CPU preview exposure; no calibrated comparison against the photos.
- IOR/roughness/flake/sheen/grain parameters are modeller estimates beyond the two published IOR figures.
- Glass tint and light transmission are a placeholder (gap: no source for 1989 glass).
- Renders were not compared with the reference photos in a side-by-side.

## Provisional inputs
paint_vernon_dark_green_142_user (approx. swatch, not a chip), paint_vernon_dark_green_142_paintscratch (vendor approximation), glass_tint, black_rubber_trim, wire_wheel_finish (also used as plain disc finish), wool_plaid, canvas_seat_cream, interior_trim_brown, wood_console, carpet_dark_brown (new, derived), chrome_trim; all PBR roughness/flake/sheen values; render exposure -0.6 and sky strength 0.3 (look-dev only).
