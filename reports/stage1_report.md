# Stage 1 report: body-shell blockout (1989 Volvo 240 DL sedan)

Status: done, 6/6 verify_dimensions checks pass (length 4844, width 1710, height 1440, wheelbase 2649, track 1420/1350).
Build: `build/car.blend` (cage + BODY_SHELL + BUMPER_FRONT/REAR). Rebuild: run build_reference_cage.py then build_body_blockout.py (see CONTRIBUTING.md).

## Where it agrees
Silhouette overlay on the user's side photo: roof, windshield/backlight slopes, hood, deck, nose and tail follow the photo within ~15-25 mm (by eye, not measured).

## Where it does not
- Wheel arches not cut (flat underside); sill shape not modeled; bumpers are plain boxes.
- Underside height 302 mm is a derived reading.

## What this does not prove
- The profile points were read from the same photo used for the overlay: the overlay tests my reading and interpolation, not independent truth. Independent anchors are published L/H/wheelbase only.
- Nothing tests width, plan taper (taper_front_ratio 0.92, taper_rear_ratio 0.90), roof width (0.74) or bumper width/depth: all `estimated` in blockout_params.

## Provisional inputs (user approved provisional values)
track_front/rear (1975-82 values), front/rear_overhang (photo ratio x published total), all photo-derived entries (+/-8%, profile +/-60 mm).

## Tooling
tools/: sync.py, validate_specs.py, spec_report.py, fetch.py, photo_measure.py, photo_profile.py, overlay_photo.py, bpy_run.py, get_photos.py.
scripts/: load_spec, build_reference_cage, build_body_blockout, verify_dimensions, apply_materials, setup_render, render_side_mask, quiet_log.
Blender 4.2 = `/root/venv-bpy42` (pip bpy). No GPU libs: render_side_mask uses Cycles CPU.
