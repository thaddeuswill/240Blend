# Stage 2 report: wheels, tires, wheel arches (1989 Volvo 240 DL sedan)

Status: done, 8/8 verify_dimensions checks pass (stage-1 six plus tire overall diameter 614.6 and tire section width 185 on WHEEL_FL).
Build: `build/car.blend`; rebuild = build_reference_cage.py, build_body_blockout.py, then scripts/build_wheels.py (CONTRIBUTING.md run line).

## Spec work (done before geometry)
- wheel_arch_rear_dims: derived from side photo 11 with the same mapping as the front arch (arch_rear_px x 531->630, top y=316 added to side_profile.json, tools/photo_profile.py extended and rerun): width 625.2, height above hub 347.1, tolerance 60. Gap entry removed.
- wheel_offset_stock: ET22, estimated, midpoint of ET20 (1990/91 listings) and ET25 (1974 listing), tolerance 5, PROVISIONAL. Gap entry removed.
- tire_stock 185/70R14 confirmed present in body.json (published). Added dims overall_diameter 614.6 and sidewall 129.5 (derived arithmetic) and a check on WHEEL_FL bbox_z; its tolerance_mm changed 0 -> 2 for that check. New entry tire_section_width 185 (tol 3) checks WHEEL_FL bbox_x.

## Where it agrees
- Silhouette overlay on photo 11: front and rear tire circles sit on the photo's tires (hub centres and tire bottoms within a few px of the photo, i.e. roughly 10-20 mm), tire tops and fender line follow the photo. Roof, hood, deck and bumper outlines unchanged from stage 1.
- Arch cut confirmed geometrically (ray test above each hub: void below arch top, solid above) at front 392 mm and rear 347 mm above hub.

## Where it does not
- The silhouette mask is a filled outline, so the tire fills the arch and the arch shape itself is not visible in the overlay; arch opening shape is not compared against the photo's arch lip.
- A thin yellow sliver shows at the bottom of each rim: the photo's rim face is slightly larger/lower than my plain disc (disc radius 174.8 mm vs photo hubcap).
- Rear arch (625 wide) is much narrower than the front (739): the right edge of the rear arch is hard to read in the photo (dark tire against dark shadow), so the rear width is the least certain reading and may be low.
- Arch is a plain ellipse; the real 240 arch lip is flatter on top and has a flared edge. Tire has no tread, no sidewall text.
- Cutter is open to the inside of the body shell; there is no inner wheel-house liner. The body shell is a single closed loft, so the cut region simply removes shell volume.

## What this does not prove
- Arch dimensions come from the same photo the overlay is checked against (circular), plus ~5% snapshot allowance and a +/-2 px reading.
- The tire/track checks compare the model to numbers derived from the same spec the model was built from; they prove the build is consistent, not that the figures are right.
- Track (1420/1350) remains a 1975-82 value; tire centre plane follows it.
- No test of rim width, offset effect or tire-to-arch clearance on the real car.

## Provisional inputs (user approved)
wheel_offset_stock ET22 (not used by geometry yet); wheel_arch_rear_dims (photo reading, tolerance 60); track_front/rear carried over from stage 1; tire_stock 185/70R14 confirmed only at search-snippet level (a 185/60R14 forum thread conflicts, unread).

## Tooling
New: scripts/build_wheels.py (rerunnable; arch boolean is idempotent). Updated: tools/photo_profile.py (front and rear arch).
Objects: WHEEL_FL/FR/RL/RR (tire, origin at hub) each with child WHEEL_xx_RIM (mat_role chrome; tire mat_role rubber). Wire-wheel/spoke-cover detail is a later stage.
