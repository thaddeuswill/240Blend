# Stage 3 report: glass and door apertures (1989 Volvo 240 DL sedan)

Status: done, 15/15 verify_dimensions checks pass (stage 1 + 2 checks unchanged; new: windshield, backlight, side glass front/rear, door aperture front/rear, trunk).
Build: `build/car.blend`; rebuild = build_reference_cage, build_body_blockout, build_wheels, then scripts/build_glass.py (CONTRIBUTING.md run line). Rerunnable (pre-glass shell mesh kept as BODY_SHELL_preglass).

## Spec work (done before geometry)
- Gaps filled by new tool tools/photo_glass.py (job specs/photo_jobs/glass_ratio.json), all `estimated`, PROVISIONAL in notes:
  - windshield_dims: width_bottom 1420, width_top 1135, height 575 (slope length), tol 150.
  - backlight_dims: width_bottom 1463, width_top 1183, height 523, tol 200.
  - trunk_aperture_dims: width_rear 1335, length_y 965, tol 150.
- Ratio method: width = (glass px / body px at the same plane, same photo) x body width at that station from the blockout (published 1710 x plan-taper x roof-narrowing; those blockout factors are themselves estimated). Heights from the side-photo glass lines with the existing ks/kz mapping. Trunk width = lid rear-edge px x the rear plate-bracket scale already used for rear_panel_width.
- side_glass_front/rear_dims gained width_top (read from photo 11, x0_top/x1_top added to side_profile.json); door and side-glass entries gained outline_yz_mm (polygons in Y/Z mm from the same pixels) so the build needs no pixel data. tools/photo_profile.py extended; other entries unchanged.
- `check` fields added to 7 entries (bbox of GLASS_WINDSHIELD, GLASS_BACKLIGHT, GLASS_DOOR_FL/RL, SHUTLINE_DOOR_FL/RL, SHUTLINE_TRUNK). trunk_floor_height gap remains (not needed for the lid line).

## Where it agrees
- Silhouette overlay on photo 11: roof, windshield and backlight slopes, hood, deck, bumpers and tires unchanged from stage 2 (glass and grooves are inset, so the outline is untouched); roof/deck within ~15-25 mm by eye as before.
- Preview render (CPU, paint A, --assign): glass panels sit in the right places: windshield, two door windows per side, backlight; door and trunk shut-lines show as thin dark lines at the door positions seen in the photo.

## Where it does not
- The shell has no cowl step or A-pillar: windshield and backlight are flat panels on the stage-1 slope; there are no quarter windows (the small fixed rear-quarter glass behind the rear door is not modelled; no spec entry), no door frames, no mirrors.
- Windshield glass base is at the profile cowl corner, but the photo's A-pillar line starts about 100 mm lower and further forward at the sill-side: the glass lies on the shell's single hood-to-roof slope (48.8 deg from vertical), not the photo's 38.5 deg line. Spec height 575 vs slope available ~605, so the glass nearly fills the slope.
- Backlight height was clamped to the shell slope (524 -> 500 mm; warning in the log).
- Side glass top width is read from a snapshot where the A-pillar edge is hard to read (+/-5 px).
- Door shut-lines stop where they cross the wheel-arch void (rear door lower rear corner), and run on the blockout side face, not a real door skin.
- In the render the glass reads as dark tinted glass (dark backing + transmission), but it is opaque-looking: no interior is visible and there are few reflections, so it reads as "dark window", not clearly transparent glass. Trunk line is only a lid outline on the deck, no opening depth.

## What this does not prove
- The windshield/backlight widths are a ratio estimate against an estimated blockout width (roof_width_ratio, taper ratios): the number is only as good as those estimates. The rear body edge at the backlight plane was barely visible (+/-10 px). No independent scale exists at those planes; the verify checks compare the model to the same estimate it was built from (they prove consistency, not accuracy).
- The silhouette overlay is a filled outline: it does not test window or door positions. Door and glass positions are the same photo readings used to build them (circular).
- Right-side parts are mirrored from the left photo; the right side was not checked against photo 14.

## Provisional inputs (user approved)
windshield_dims, backlight_dims, trunk_aperture_dims (estimated, tolerances 150/200/150); side-glass width_top readings; lid front edge assumed at the glass base; frame/moulding width 8 px per side assumed; plate-bracket scale (7 in assumed) reused for the trunk width; stage 1-2 provisional items carried over (track, ET22, rear arch width, blockout ratios).

## Tooling
New: scripts/build_glass.py, tools/photo_glass.py, specs/photo_jobs/glass_ratio.json. Updated: tools/photo_profile.py, specs/photo_jobs/side_profile.json, specs/body.json, specs/REVIEW.md (stage 3 now PARTIAL, no BLOCKED).
Objects: GLASS_WINDSHIELD, GLASS_BACKLIGHT, GLASS_DOOR_FL/FR/RL/RR (mat_role glass), GLASS_BACKING (rubber), SHUTLINE_DOOR_FL/FR/RL/RR, SHUTLINE_TRUNK (rubber ribbons in the grooves).
