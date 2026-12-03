# Stage 4 report: interior volumes (1989 Volvo 240 DL sedan, LHD)

Status: partial. 46/46 verify_dimensions checks pass (stage 0-3 checks unchanged; 31 new rows incl. containment). Every stage-4 spec entry is estimated (wide tolerance), so the pass proves consistency with those estimates only.
Build: `build/car.blend`; rebuild = stages 0-3 scripts, then `scripts/build_interior.py` (CONTRIBUTING.md run line). Rerunnable. Spec: `python3 tools/photo_interior.py` regenerates the entries from `specs/photo_jobs/interior_photos.json` (pixel readings).

## Spec work (done before geometry)
- 15 interior gaps closed as `estimated`, PROVISIONAL in notes; 7 new entries needed by the build (floor_pan_dims, tunnel_dims, seat_front_hpoint, seat_rear_hpoint, toe_board_dims, parcel_shelf_dims, interior_inside_shell). Gap left open and NOT modelled: trunk_volume_info.
- Scale chain (photo 5): wheel outer diameter 523 px (528 horizontal, 518 vertical, 2% apart) = 381 mm -> 0.7285 mm/px at the wheel plane; camera distance 457 mm assuming a 65 deg horizontal FOV; dash face 210 mm further (hub-to-cluster-face read in photos 4 and 7) -> 1.063 mm/px at the dash. Used for binnacle 356 x 170, console width 320, vents 225 x 62, dash pad height 190, hub X -402 (vent pair centre vs hub; the seat arithmetic gives -402 as well).
- Vertical chain: headliner 1395 = roof 1440 - 45 (the 45 is unsourced); SgRP = 1395 - headroom_front 939.8 = 455; photo 7 far-seat cushion top by door-card interpolation = 454. Cushion top taken 456, rear 480 (rear headroom).
- Longitudinal chain: front H-point Y -250 (seat back at the B-pillar line in photos 4/7); published legroom 1016 with heel at Y 600 implies a rearmost H-point at -416, so the photographed seat is 166 mm forward of rearmost (plausible track travel). Rear H-point -850 so that the rear heel point (-850 + 914.4 = +64) falls under the front cushion front edge (+100).
- Door cards at hip_room/2 = 698.5 (inner face), Y ranges from the stage-3 door aperture polygons (front edge at the beltline from the A-pillar line). Steering wheel rake 19 deg from the edge-on rim in photo 4.
- Tolerances 40-100 mm (15-25%); perspective in the close-ups is severe.

## Tooling changes
- verify_dimensions.py: `check` may be a list; new measures max:/min:/mid:<axis> and `outside_shell:<SHELL>` (INTERIOR vertices lacking a shell hit along +X/-X/+Z/-Z; negative test with a displaced door card gave 8 outside, so it can fail). Tool is bbox/ray based, not a boolean intersection.
- apply_materials.py: roles seat, headliner, dash, doorcard, console, trim, carpet (new MAT_Trim, MAT_Carpet from the user brown); name-token fallbacks for INT_*/DOORCARD_*.
- spec_report.py stage 4 id list extended; REVIEW.md regenerated (stage 4 PARTIAL, no BLOCKED).

## Where it agrees
- Cutaway render (CPU, shell/glass hidden, headliner and right door cards hidden in the second angle): floor, tunnel, two front seats and rear bench, dash block with driver-side binnacle, tilted wheel ring, console stack, door cards and headliner sit where photos 4-7 put them in plan: seats side by side with the tunnel between, wheel in front of the driver seat with its top about level with the dash top, rear bench behind the front backs, console stack dropping from the dash to the floor.
- Cross-checks inside the estimates: SgRP from published headroom vs photo-7 interpolation (1 mm), hub X from the vent pair vs seat spacing (0 mm), rear heel point vs front cushion edge (36 mm), legroom-implied rearmost seat vs a real track travel.
- Everything stays inside BODY_SHELL (0 vertices outside), clear of the rear wheel housings (bench back and rear floor narrowed to 1040 for that).

## Where it does not
- (Fixed, see Floor/seat fix) seats were squat at 126 mm above the floor.
- Boxes only: no recline or bolsters, no headrests, no pedal arms, steering wheel is a bare ring (no hub/spokes/column), dash is a flat-topped block with no knee bolster, centre stack runs full height, door cards are plain slabs (no armrest, pocket, window frame), headliner is flat and ends at Y -900..150 (does not follow the roof curve), tunnel ends at the rear cushion.
- Seat back top (1016), seat depth 480, dash rear face Y 330, hub-to-wheel run 370, rake 19 deg, door card margins 30 mm and thickness 35 are estimates with no measurement behind them.
- Trunk interior and vents not modelled (trunk_volume_info gap; vent_dims is data only).

## What this does not prove
- The checks compare the model with the numbers it was built from; containment only proves the volumes are inside the stage-1 shell, which is itself a blockout (the true cabin is narrower at the roof). No independent interior scale exists beyond the 381 mm wheel, which was used as the scale itself (only circularity, 2%, was checked; the 65 deg FOV is assumed, +/-10 deg = +/-15% on the dash scale).
- Photo 5 hides the left of the binnacle behind the hub and crops the console right edge; pixel readings +/-3 px, the camera axis is assumed at hub height for the dash-top reading.
- Seat positions are one photographed mid-travel position; passenger side is mirrored from the driver side.

## Provisional inputs (user approved, all estimated)
floor_height 205 (was 330), floor_pan_dims, tunnel_dims, headliner_height 1395 (45 mm build-up), seat_front_cushion_height 456, seat_front_dims, seat_front_hpoint, seat_rear_dims, seat_rear_hpoint, steering_wheel_position (hub -402/120/810, rake 19), dash_top_height 1000, dash_depth 360, instrument_cluster_dims, console_dims, pedal_box_dims, toe_board_dims, door_card_dims_front/rear, shifter_position, vent_dims (data only), parcel_shelf_dims; plus the assumed 65 deg FOV and the stage 1-3 provisional items carried over.

## Objects
INTERIOR collection (24): INT_FLOOR_PAN, INT_TUNNEL, FRONT_SEAT_L/R (+_CUSHION/_BACK), REAR_BENCH (+_CUSHION/_BACK), INT_DASH, INT_BINNACLE, INT_CONSOLE, INT_TOEBOARD, INT_PEDAL_BOX, STEERING_WHEEL, INT_SHIFTER, DOORCARD_FL/FR/RL/RR, INT_HEADLINER, INT_PARCEL_SHELF; each mesh has mat_role.

## Floor/seat fix
Root cause: the stage-1 reading 302 (side-photo pixel row of the painted rocker edge) was stored as body_bottom_height, i.e. used as the hull underside; stage 4 then derived floor_height 330 as "lower third" above it and stacked the seats on that. floor_height itself was a faithful consequence; the wrong input was the shell underside. The seat construction was fine (cushion top 456 = headliner 1395 - headroom 939.8, unchanged).
Spec (all PROVISIONAL, estimated, previous values in each entry's notes):
- body_bottom_height 302.1 -> 150 = ground_clearance 120 (published) + 30 floor-pan allowance (estimated). 302.1 kept as new entry rocker_line_height (derived) = visible sill edge. New blockout param underbody_chamfer_mm 60.
- floor_height 330 -> 205 = 150 + 20 pan slab + 35 insulation/carpet; cross-check 456 - ~250 seat height above floor = 206.
- Seat cushion height above floor 126 -> 251 mm (cushion top 456 unchanged; front cushion thickness 251, rear 275). Knock-ons: console height 480 -> 605 (top held 810), shifter base 440 -> 315 (lever top 540 held), tunnel top 315.
- The ~250 mm target is a typical-car figure plus a by-eye photo 7 reading (~185 at the cushion front edge, ~240 at the H-point); no published 240 figure was found.
Geometry (scripts/build_body_blockout.py): octagonal section; belly flat at 150 between the axles, rising linearly to 302 at the fascias, tucked in 60 mm from the side face; the vertical side face still starts at 302. Tools photo_profile.py/photo_interior.py updated so regeneration keeps the new values. Rebuilt cage, body, wheels, glass, interior.
Checks: verify_dimensions 46/46 pass; shell min Z 150, wheels min Z 0, floor 205, containment 0 outside. Silhouette overlay (photo 11.jpg): outline top, ends and rocker side face unchanged; the orthographic silhouette now also shows the belly strip 150-302 below the rocker line between the axles, about 45 px on the overlay, which lands on the dark underbody shadow under the sill in the photo. Accepted: the photo cannot show the belly, and the painted sill edge itself did not move.
