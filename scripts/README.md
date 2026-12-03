# 240Blend scripts

Blender 4.2 LTS, Cycles + Metal (Apple M3 Air), OIDN. All scripts read `../specs/*.json` (mm) and work in metres.
Contract: `specs/SCHEMA.md`. Script order: cage -> (modelling) -> materials -> verify -> render setup.

```sh
B=/Applications/Blender.app/Contents/MacOS/Blender
cd /path/to/240Blend

# spec sanity check (plain python, no Blender needed)
python3 scripts/load_spec.py [--strict]

# 1. reference cage (ground, axles, wheel centres, ortho planes; locked)
$B --background car.blend --python scripts/build_reference_cage.py -- --image side=refs/side.png
# 2. materials (--paint a = Vernon Dark Green, b = BRG; --assign by name/'mat_role' property)
$B --background car.blend --python scripts/apply_materials.py -- --paint a --assign
# 3. verify dims (exit code 1 on any fail)
$B --background car.blend --python scripts/verify_dimensions.py -- [--allow-missing] [--exclude-name mirror]
# 4. render setup / render
$B --background car.blend --python scripts/setup_render.py -- --preset hero --hdri assets/hdri/studio.hdr --render --out renders/hero
$B --background car.blend --python scripts/setup_render.py -- --preset orbit --render
```

The scripts do not save the .blend. To keep results, append
`--python-expr "import bpy; bpy.ops.wm.save_mainfile()"` after the script, or run from the Text Editor
(set env var `VOLVO_SCRIPTS_DIR` and `VOLVO_SPEC_DIR` if the .blend is not next to `scripts/` and `specs/`).

## Notes
- `load_spec.py` refuses entries without `confidence`/`sources` (listed in stderr, dropped), warns on `estimated`. `--strict` turns refusals into errors.
- Cage ids required: overall_length, overall_width_excl_mirrors, overall_height_unladen, wheelbase, track_front, track_rear, wheel_diameter_stock (+ front/rear_overhang for placement).
- Cage empties for `check` entries: `AXLE_FRONT`, `AXLE_REAR`, `WC_FL/FR/RL/RR`, `CAR_ORIGIN`; e.g. `"measure": "dist:AXLE_FRONT:AXLE_REAR"`.
- Materials look up hex by exact id or id substrings (`vernon`, `british`, `stripe`, `cream`, `brown`, `glass`, `chrome`, `rubber`, `brass`, `wood`, `plaid`...); the matched id is printed, and USER_BRIEF hex fallbacks are flagged WARNING.
- HDRI: `--hdri`, `$VOLVO_HDRI`, or first file in `assets/hdri/`; otherwise Nishita procedural sky.
- Thermals (fanless): keep presets; use `--samples` / `--time-limit 60` to cap; render orbit in chunks via `--frame-start` equivalents in Blender (`-s 1 -e 30 -a`).
