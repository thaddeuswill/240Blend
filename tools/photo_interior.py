#!/usr/bin/env python3
"""Stage 4: derive the interior spec entries into specs/interior.json (idempotent).

Usage: python3 tools/photo_interior.py            # rewrites the stage-4 entries, drops the matching gaps
Inputs: specs/photo_jobs/interior_photos.json (pixel readings) + published/derived ids in specs/body.json, specs/interior.json.
Every number is either arithmetic on those inputs (shown in 'derivation') or an explicit estimate with its reason.
All stage-4 entries are 'estimated' (wide tolerance 15-25%, perspective in the close-ups is severe) and carry PROVISIONAL in notes
unless noted. Coordinates: X right (driver = -X), Y forward, Z up, origin at wheelbase mid-point on the ground.
"""
import json, math, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
job = json.load(open(os.path.join(ROOT, "specs/photo_jobs/interior_photos.json")))
body = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "specs/body.json")))["entries"]}
ipath = os.path.join(ROOT, "specs/interior.json")
doc = json.load(open(ipath))
iv = {e["id"]: e for e in doc["entries"]}

# ---- scale chain (photo 5)
w = job["photo5_wheel_px"]
dh, dv = w["x_right"] - w["x_left"], w["y_bottom"] - w["y_top"]
dpx = (dh + dv) / 2.0
D = iv["steering_wheel_diameter"]["value_mm"]
s_w = D / dpx                                         # mm/px at the wheel plane
f_px = 400.0 / math.tan(math.radians(job["assumed_fov_deg_h"] / 2))
d_w = D * f_px / dpx                                  # camera -> wheel plane
hub_cl = job["hub_to_cluster_face_mm"]
k = (d_w + hub_cl) / d_w
s_d = s_w * k                                         # mm/px at the dash face
CHAIN = ("scale chain (photo 5.jpg): wheel outer diameter %.0f px mean of horizontal %d and vertical %d (2%% apart = near circle) -> "
         "%.0f / %.0f = %.4f mm/px at the wheel plane; camera distance = D*f/px = %.0f*%.0f/%.0f = %.0f mm with f=%.0f px (assumed 65 deg horizontal FOV, +/-10 deg = +/-15%% on distance); "
         "dash face is hub_to_cluster_face %.0f mm further (photos 4 and 7: %d px x ~3.1 mm/px, %d px x ~1.1 mm/px) so scale there = %.4f x (%.0f+%.0f)/%.0f = %.4f mm/px"
         % (dpx, dh, dv, D, dpx, s_w, D, f_px, dpx, d_w, f_px, hub_cl, job["photo4_hub_to_cluster_face_px"],
            job["photo7_hub_to_cluster_face_px"], s_w, d_w, hub_cl, d_w, s_d))

PROV = "PROVISIONAL (user pre-approved). Close-up perspective is severe, tolerance is wide on purpose."
SRC = lambda t, f: [{"url": "user-supplied photos: interior snapshots 2-7.jpg (1989 240 DL dealer listing, not committed)", "quote": t, "figure": f}]
ents = []


def add(id_, comp, tol, deriv, notes, check=None, src=None, **val):
    e = {"id": id_, "component": comp}
    e.update(val)
    e["tolerance_mm"] = tol
    e["sources"] = src or SRC("photos 2-7 read with gridded crops; published cabin figures in interior.json; body.json ids", "see derivation")
    e["confidence"] = "estimated"
    e["derivation"] = deriv
    e["notes"] = "PROVISIONAL. " + notes
    if check:
        e["check"] = check
    ents.append(e)


# ---- vertical chain
roof = body["overall_height_unladen"]["value_mm"]
head_f, head_r = iv["headroom_front"]["value_mm"], iv["headroom_rear"]["value_mm"]
HEAD = 1395.0
GC = body["ground_clearance"]["value_mm"]           # 120 published
BELLY = body["body_bottom_height"]["value_mm"]       # 150 = GC + 30 allowance
PAN_T, TRIM_T = 20.0, 35.0                           # pan slab (floor_pan_dims) and insulation + carpet (estimated)
FLOOR = BELLY + PAN_T + TRIM_T                       # 205
SEAT_ABOVE_FLOOR = 250.0                             # target cushion height above floor (real 240 about 250; photos 4/7 cross-check)
sgrp_f, sgrp_r = HEAD - head_f, HEAD - head_r
fd = job["photo7_far_door"]
belt = body["beltline_height"]["value_mm"]
sill = body["door_aperture_front"]["outline_yz_mm"][0][1]
z_far = belt - (fd["far_cushion_top_y"] - fd["glass_bottom_y"]) / (fd["door_card_bottom_y"] - fd["glass_bottom_y"]) * (belt - sill)
CUSH = round(sgrp_f)  # 455 -> 456 kept as one number below
CUSH = 456.0

add("floor_height", "Cabin floor (carpet top) height above ground", 40,
    "Bottom-up: belly body_bottom_height %.0f (= ground_clearance %.0f published + 30 floor-pan allowance) + pan slab %.0f (floor_pan_dims thickness) + insulation and carpet %.0f (estimated) = %.0f. "
    "Top-down cross-check: cushion top (SgRP) 456 - seat cushion height above floor ~%.0f (real 240 about 250; photo 7 near seat: cushion front face plus rail gap above the floor mat about 90 px x 2.05 mm/px = ~185 at the front edge, ~240 at the H-point, by eye) = %.0f. Agree within %.0f mm."
    % (BELLY, GC, PAN_T, TRIM_T, FLOOR, SEAT_ABOVE_FLOOR, CUSH - SEAT_ABOVE_FLOOR, abs(FLOOR - (CUSH - SEAT_ABOVE_FLOOR))),
    "PROVISIONAL. Previous value 330 (lower third between the old body_bottom_height 302 and the sill top 398.6). Changed: 302 was the visible rocker-paint line, not the underside of the hull, "
    "so the floor was stacked on it and the seat cushion stood only 126 mm above the floor. The sill top (398.6) is unchanged, so the floor now sits %.0f mm below the door sill plate. " % (sill - FLOOR) + PROV,
    check=[{"object": "INT_FLOOR_PAN", "measure": "max:z", "label": "floor top"}], value_mm=FLOOR)
add("floor_pan_dims", "Floor pan slab extents (blockout)", 60,
    "Y front 690 = windshield glass base Y 689 (stage 3 GLASS_WINDSHIELD) rounded; Y rear -1010 stops at the rear tire front (tire Y min -1017 at the floor height, WHEEL_RL bbox); "
    "half width 720 < door card inner face 698.5 + sill margin; rear footwell slab narrower (1040) to stay between the rear wheel housings (shell void begins at |X| = 553 for Y < -1017, measured by ray cast).",
    "Floor slab 20 mm thick below the floor top; no seat rails, no sill detail. " + PROV,
    dims={"width": 1440.0, "y_front": 690.0, "y_rear": -1010.0, "thickness": 20.0, "rear_width": 1040.0, "rear_y_end": -1150.0})
add("headliner_height", "Headliner underside height above ground", 40,
    "roof_height_at_peak %.0f - 45 (roof sheet + headliner build-up, estimated) = %.0f. Cross-check: front SgRP = %.0f - headroom_front %.1f = %.1f; photo 7 far seat cushion top by door-card interpolation = %.0f - (%d-%d)/(%d-%d) x (%.0f-%.0f) = %.0f (agrees within %.0f mm)."
    % (roof, HEAD, HEAD, head_f, sgrp_f, belt, fd["far_cushion_top_y"], fd["glass_bottom_y"], fd["door_card_bottom_y"], fd["glass_bottom_y"], belt, sill, z_far, abs(z_far - sgrp_f)),
    "The 45 mm build-up is not sourced. " + PROV,
    check=[{"object": "INT_HEADLINER", "measure": "min:z", "label": "headliner underside"}], value_mm=HEAD)
add("seat_front_cushion_height", "Front seat cushion top (H-point) height above ground", 50,
    "SgRP z = headliner %.0f - headroom_front %.1f = %.1f; photo 7 cross-check %.0f. Taken as 456 (cushion top = SgRP; compressed-cushion offset ignored). Height above floor = 456 - %.0f = %.0f (was 126 on floor 330; value 456 unchanged, only the floor moved)."
    % (HEAD, head_f, sgrp_f, z_far, FLOOR, CUSH - FLOOR),
    "SAE headroom is measured from the seat reference point, used here as the cushion top. " + PROV,
    check=[{"object": "FRONT_SEAT_L_CUSHION", "measure": "max:z", "label": "cushion top"}], value_mm=CUSH)
add("seat_front_dims", "Front seat (each): cushion width/depth/thickness, back height above cushion top", 100,
    "width 540 = (hip_room_front 1397 - 2 x 25 door clearance - tunnel 264)/2 = %.0f (tunnel width 264 = console width 320 - 2 x 28, see tunnel_dims); depth 480 and back height 560 are typical sedan figures read against the photo-7 far seat "
    "(cushion front edge to back ~ 1.2 x cushion width; back top near the window sill line %.0f), not measured; thickness = cushion top %.0f - floor %.0f = %.0f."
    % ((1397 - 50 - 264) / 2.0, belt, CUSH, FLOOR, CUSH - FLOOR),
    "Back top = 456 + 560 = 1016, just above the beltline as in photos 4 and 7 (headrests not modelled). " + PROV,
    check=[{"object": "FRONT_SEAT_L_CUSHION", "measure": "bbox_x", "key": "width"},
           {"object": "FRONT_SEAT_L_CUSHION", "measure": "bbox_y", "key": "depth"},
           {"object": "FRONT_SEAT_L_BACK", "measure": "bbox_z", "key": "back_height"}],
    dims={"width": 540.0, "depth": 480.0, "back_height": 560.0, "cushion_thickness": CUSH - FLOOR, "back_thickness": 100.0})
add("seat_front_hpoint", "Front seat H-point (as photographed): X of driver seat centre (mirrored for the passenger), Y, Z", 100,
    "Y = -250: photos 4 and 7 show the seat back at the B-pillar line (door_aperture_front rear edge Y -295.2) with the seat mid-travel; published legroom_front %.0f with accelerator heel at Y 600 (50 mm behind the door front edge 652, estimated) puts the rearmost position at 600 - %.0f = %.0f, i.e. photographed seat %.0f mm forward of rearmost (typical track travel 150-200). "
    "X = -(tunnel 264/2 + seat 540/2) = -402; photo 5 cross-check: vent pair centre is %.0f mm right of the wheel hub (x 644 vs 266 px x %.3f) -> hub X = -%.0f."
    % (iv["legroom_front"]["value_mm"], iv["legroom_front"]["value_mm"], 600 - iv["legroom_front"]["value_mm"], -250 - (600 - iv["legroom_front"]["value_mm"]),
       (644 - 266) * s_d, s_d, (644 - 266) * s_d),
    "Seat modelled at the photographed position, not the published rearmost one. " + PROV,
    values_mm={"x": -402.0, "y": -250.0, "z": CUSH})
add("seat_rear_dims", "Rear bench: cushion width/depth/thickness, back width/height above cushion", 100,
    "cushion width 1337 = hip_room_rear 1397 - 2 x 30 (door/housing clearance); cushion top = headliner %.0f - headroom_rear %.1f = %.1f -> 480, thickness = 480 - floor %.0f = %.0f (was 150 on floor 330); "
    "depth 450 typical bench, not measured; back width 1040 (between the rear wheel housings, shell void from |X| 553 by ray cast; narrower than the cushion), back top 960 = near the rear window sill/shelf level as in photos 2 and 3, back height 480; back thickness 100."
    % (HEAD, head_r, sgrp_r, FLOOR, 480 - FLOOR),
    "Bench has no armrest or belts. " + PROV,
    check=[{"object": "REAR_BENCH_CUSHION", "measure": "bbox_x", "key": "width"},
           {"object": "REAR_BENCH_CUSHION", "measure": "bbox_y", "key": "depth"},
           {"object": "REAR_BENCH_BACK", "measure": "bbox_z", "key": "back_height"}],
    dims={"width": 1337.0, "depth": 450.0, "cushion_thickness": 480.0 - FLOOR, "back_width": 1040.0, "back_height": 480.0, "back_thickness": 100.0})
add("seat_rear_hpoint", "Rear bench H-point Y,Z", 100,
    "Y = -850: rear heel point = -850 + legroom_rear %.1f = %.0f lies under the front seat cushion front edge (-250 + 350 = +100, within %.0f mm); couple distance 600 mm. Z = cushion top 480."
    % (iv["legroom_rear"]["value_mm"], -850 + iv["legroom_rear"]["value_mm"], 100 - (-850 + iv["legroom_rear"]["value_mm"])),
    "Rear cushion rear edge -980 stays forward of the rear tire (Y -1017). " + PROV,
    values_mm={"y": -850.0, "z": 480.0})
add("tunnel_dims", "Transmission tunnel (carpeted hump) between the seats", 60,
    "width 264 = console_dims width 320 - 2 x 28 (hump narrower than the stack, photo 6), estimated; it fixes the seat centres at +/-(132+270) = +/-402; height 110 above the floor read from photo 6 (hump roughly one third of the seat cushion height above floor); runs from the console rear face Y 270 to the rear cushion front Y -530.",
    "Estimated; real tunnel is wider at the base and tapers. " + PROV,
    check=[{"object": "INT_TUNNEL", "measure": "bbox_x", "key": "width"}],
    dims={"width": 264.0, "height": 110.0, "y_front": 270.0, "y_rear": -530.0})

# ---- steering wheel and dash (scale chain)
rake = math.degrees(math.atan2(400 - 360, 235 - 120))
add("steering_wheel_position", "Steering wheel hub centre (X,Y,Z) and rake from vertical", 60,
    CHAIN + ". X: -402 (hub is on the driver seat centreline; photo 5 vent pair centre gives -%.0f). Y: front H-point Y -250 + 370 (hip-to-wheel-centre run, typical 350-400, estimated) = 120; the dash rear face is then 120 + hub-to-face %.0f = %.0f (the %.0f below is that face minus hub-to-face). "
    "Z: wheel top ~ dash top 1000 - 10 (photos 4 and 7 show the rim top within ~30 mm of the dash hood top): hub z = 1000 - 10 - D/2 %.1f x cos(rake) = %.0f. "
    "Rake %.0f deg from vertical: photo 4 shows the rim edge-on, major axis (400,120)->(360,235) px = atan(40/115) from vertical (top leans forward)."
    % ((644 - 266) * s_d, hub_cl, 330, 330 - hub_cl, D / 2, 990 - D / 2 * math.cos(math.radians(rake)), rake),
    "Hub Y depends on the dash face Y 330, itself an estimate. " + PROV,
    check=[{"object": "STEERING_WHEEL", "measure": "mid:x", "key": "x", "label": "hub x"},
           {"object": "STEERING_WHEEL", "measure": "mid:y", "key": "y", "label": "hub y"},
           {"object": "STEERING_WHEEL", "measure": "mid:z", "key": "z", "label": "hub z"}],
    values_mm={"x": -402.0, "y": 120.0, "z": 810.0, "rake_deg": round(rake)})
ents[-1]["notes"] += " rake_deg is a parameter, not checked."
iv_sw = iv["steering_wheel_diameter"]
iv_sw["check"] = {"object": "STEERING_WHEEL", "measure": "bbox_x"}
add("dash_top_height", "Dash top (instrument hood) height above ground", 70,
    "Two readings: (a) photo 5 dash top at y=%d, hub y=%d: %d px x dash scale %.3f = %.0f mm above the hub (camera axis assumed at hub height) -> hub z 810 + that = %.0f; "
    "(b) windshield glass base z 1041 (stage 3 GLASS_WINDSHIELD bbox min z) - ~60 pad/cowl allowance = 981. Mean = %.0f, taken as 1000 (within tolerance)."
    % (job["photo5_dash_top_y"], w["hub"][1], w["hub"][1] - job["photo5_dash_top_y"], s_d, (w["hub"][1] - job["photo5_dash_top_y"]) * s_d, 810 + (w["hub"][1] - job["photo5_dash_top_y"]) * s_d, (810 + (w["hub"][1] - job["photo5_dash_top_y"]) * s_d + 981) / 2),
    "Camera axis at hub height is assumed. " + PROV,
    check=[{"object": "INT_DASH", "measure": "max:z", "label": "dash top"}], value_mm=1000.0)
add("dash_depth", "Dash block: Y depth (rear face to the windshield glass base), width, height", 90,
    "depth = glass base Y 690 (GLASS_WINDSHIELD bbox max Y 689, stage 3) - rear face Y 330 = 360; rear face Y 330 = hub Y 120 + 210 hub-to-cluster-face (see steering_wheel_position); "
    "width 1400 = windshield width_bottom 1420 (windshield_dims) - 20; height 190 = photo 5 dash pad 195 px x %.3f = %.0f mm (rounded)." % (s_d, 195 * s_d),
    "The dash is a plain block; no slope, no knee bolster. " + PROV,
    check=[{"object": "INT_DASH", "measure": "bbox_y", "key": "depth"}, {"object": "INT_DASH", "measure": "bbox_x", "key": "width"}],
    dims={"depth": 360.0, "width": 1400.0, "height": 190.0, "y_rear": 330.0, "y_front": 690.0})
cw, ch = (job["photo5_binnacle_px"]["x1"] - job["photo5_binnacle_px"]["x0"]), (job["photo5_binnacle_px"]["y1"] - job["photo5_binnacle_px"]["y0"])
add("instrument_cluster_dims", "Instrument cluster binnacle (hooded box): width, height, depth proud of the dash face", 60,
    "width %d px x dash scale %.3f = %.0f mm; height %d px x %.3f = %.0f mm (photo 5, x %d->%d, y %d->%d; the left part is behind the wheel hub); depth 100 proud of the face read from photo 4 (hood overhangs the face by about a third of the width), estimated. "
    "NOT the 52 mm aux bezel entry (reference only)."
    % (cw, s_d, cw * s_d, ch, s_d, ch * s_d, job["photo5_binnacle_px"]["x0"], job["photo5_binnacle_px"]["x1"], job["photo5_binnacle_px"]["y0"], job["photo5_binnacle_px"]["y1"]),
    "Binnacle is centred on the wheel hub X. " + PROV,
    check=[{"object": "INT_BINNACLE", "measure": "bbox_x", "key": "width"}, {"object": "INT_BINNACLE", "measure": "bbox_z", "key": "height"}],
    dims={"width": 356.0, "height": 170.0, "depth": 100.0})
cx = job["photo5_console_px"]
add("console_dims", "Centre stack / console block: width, Y length, height from floor", 80,
    "width = %d px x %.3f = %.0f mm (photo 5 lower tan panel x %d->%d), rounded to 320; height: tray top at y=%d vs hub y=%d -> %.0f mm above the hub z 810 = %.0f, minus floor %.0f = %.0f above the floor (top held at 810 as read; previous height 480 on floor 330); "
    "Y length 380 = from the stack rear face Y 270 to the toe-board Y 650 (estimated from photo 6: stack proud of the dash face by ~60 mm)."
    % (cx["x1"] - cx["x0"], s_d, (cx["x1"] - cx["x0"]) * s_d, cx["x0"], cx["x1"], cx["tray_y"], w["hub"][1], (w["hub"][1] - cx["tray_y"]) * s_d, 810 + (w["hub"][1] - cx["tray_y"]) * s_d, FLOOR, 810 - FLOOR),
    "Photo 5 crops the right edge of the panel. " + PROV,
    check=[{"object": "INT_CONSOLE", "measure": "bbox_x", "key": "width"}, {"object": "INT_CONSOLE", "measure": "bbox_y", "key": "length"}, {"object": "INT_CONSOLE", "measure": "bbox_z", "key": "height"}],
    dims={"width": 320.0, "length": 380.0, "height": 810.0 - FLOOR, "y_rear": 270.0})
add("pedal_box_dims", "Pedal group envelope (automatic: brake + accelerator)", 60,
    "Heel point Y 600 (estimated, see seat_front_hpoint); group width 180 = photo 5 brake pad + accelerator span about 170 px x %.3f = %.0f mm (rounded); depth 80 (Y 570-650, up to the toe board); height 180 above the floor (pedal arms), estimated." % (s_d, 170 * s_d),
    "Real pedals are thin arms; this is an envelope volume. " + PROV,
    check=[{"object": "INT_PEDAL_BOX", "measure": "bbox_x", "key": "width"}, {"object": "INT_PEDAL_BOX", "measure": "bbox_y", "key": "depth"}],
    dims={"width": 180.0, "depth": 80.0, "height": 180.0, "y_rear": 570.0, "x_centre": -402.0})
add("toe_board_dims", "Toe board / firewall interior slab: Y thickness (Y 650-690) full width, floor to dash underside", 40,
    "Slab from the pedal box front Y 650 to the dash front Y 690 (dash_depth), floor top %.0f to dash lower edge 810." % FLOOR + "",
    "Not photographed directly; closes the volume under the dash. " + PROV,
    dims={"y_rear": 650.0, "y_front": 690.0, "z_top": 810.0, "width": 1400.0})
dcf_len = 398.0 + 265.0
add("door_card_dims_front", "Front door card slab: length along Y, height, thickness (inner face at hip-room half width)", 80,
    "inner face X = hip_room_front 1397 / 2 = 698.5; Y: rear edge = door_aperture_front rear edge -295.2 - 30 clearance = -265 (taken as the card's rear Y), front edge = aperture front edge at the beltline "
    "(A-pillar line (652,398.6)->(259,1395): Y at z 966 = 652 - (966-398.6)/(1395-398.6) x 393 = 428) - 30 = 398 -> length 663; Z 440 (bottom, estimated 40 above the sill top 398.6) to beltline_height 966 -> 526; thickness 35 (estimated).",
    "Door card only, no armrest, no pocket, no door structure between card and skin. " + PROV,
    check=[{"object": "DOORCARD_FL", "measure": "bbox_y", "key": "length"}, {"object": "DOORCARD_FL", "measure": "bbox_z", "key": "height"}],
    dims={"length": 663.0, "height": 526.0, "thickness": 35.0, "y_rear": -265.0, "z_bottom": 440.0, "x_inner": 698.5})
add("door_card_dims_rear", "Rear door card slab: length along Y, height, thickness", 80,
    "inner face X = hip_room_rear 1397 / 2 = 698.5; Y front edge = -295.2 - 30 = -325, rear edge = aperture rear edge -1131.9 + 100 (rear wheel housing, tire front at Y -1017 + 13) = -1032 -> -1030; length 705; Z 440 to beltline 966 -> 526; thickness 35 (estimated).",
    "Same simplifications as the front card. " + PROV,
    check=[{"object": "DOORCARD_RL", "measure": "bbox_y", "key": "length"}, {"object": "DOORCARD_RL", "measure": "bbox_z", "key": "height"}],
    dims={"length": 705.0, "height": 526.0, "thickness": 35.0, "y_front": -325.0, "z_bottom": 440.0, "x_inner": 698.5})
add("shifter_position", "Automatic floor shifter: base on the tunnel top (X,Y,Z), lever height", 70,
    "X = 0 (tunnel centre); Y 130: between the console rear face (270) and the front seat cushion front edge (+100), read from photo 6 where the lever is just behind the console; Z base = tunnel top = floor %.0f + 110 = %.0f (was 440 on floor 330); lever top 540 held (photo 6 knob a little above the cushion top 456), lever now %.0f above the tunnel." % (FLOOR, FLOOR + 110, 540 - FLOOR - 110),
    "Estimated; the gate/boot is not modelled. " + PROV,
    check=[{"object": "INT_SHIFTER", "measure": "mid:y", "key": "y", "label": "shifter y"}],
    values_mm={"x": 0.0, "y": 130.0, "z": FLOOR + 110.0, "top_z": 540.0})
vw = job["photo5_vents_px"]
add("vent_dims", "Dash centre vent pair: overall width and height, count 2, centre X", 40,
    "photo 5: pair x %d->%d = %d px x %.3f = %.0f mm wide, y %d->%d = %d px x %.3f = %.0f mm tall; each vent ~ half the width; pair centre %.0f mm right of the wheel hub = X %.0f (about the car centreline, supports hub X -402). Reference data only, no geometry at blockout."
    % (vw["x0"], vw["x1"], vw["x1"] - vw["x0"], s_d, (vw["x1"] - vw["x0"]) * s_d, vw["y0"], vw["y1"], vw["y1"] - vw["y0"], s_d, (vw["y1"] - vw["y0"]) * s_d,
       (644 - 266) * s_d, -402 + (644 - 266) * s_d),
    "Not modelled (stage 5 detail). " + PROV,
    dims={"width": 225.0, "height": 62.0, "count": 2.0})
add("parcel_shelf_dims", "Rear parcel shelf slab under the backlight", 60,
    "top 960 = deck line z 990 (side_profile_upper point (-1532.8, 990)) - 30 (sheet + trim, estimated); Y from the rear seat back rear face -1080 - 40 = -1120 to the backlight base Y -1521 (GLASS_BACKLIGHT bbox min Y) + 20 = -1500; half width 640 (shell hw at z 960 is 842-855 by ray cast); thickness 20.",
    "Spec added at stage 4 (it was not in the gap list). " + PROV,
    check=[{"object": "INT_PARCEL_SHELF", "measure": "max:z", "key": "z_top", "label": "shelf top"}],
    dims={"width": 1280.0, "y_front": -1120.0, "y_rear": -1500.0, "z_top": 960.0, "thickness": 20.0})
ents.append({"id": "interior_inside_shell", "component": "Containment: interior vertices outside BODY_SHELL (count)", "value_mm": 0, "tolerance_mm": 0,
             "sources": [], "confidence": "derived",
             "derivation": "Each INTERIOR vertex must have a shell surface hit along +X, -X, +Z and -Z (ray cast against BODY_SHELL). The spec value is the allowed number of vertices outside.",
             "notes": "Containment, not a dimension. A vertex between two shell surfaces passes even if it is inside a wheel-arch void; arches are avoided by the placement rules in seat_rear_dims / floor_pan_dims.",
             "check": [{"object": "INTERIOR", "measure": "outside_shell:BODY_SHELL", "label": "interior outside shell"}]})

doc["entries"] = [e for e in doc["entries"] if e["id"] not in {x["id"] for x in ents}] + ents
drop = {"seat_front_dims", "seat_front_cushion_height", "seat_rear_dims", "steering_wheel_position", "dash_depth", "dash_top_height", "instrument_cluster_dims",
        "console_dims", "pedal_box_dims", "headliner_height", "door_card_dims_front", "door_card_dims_rear", "shifter_position", "floor_height", "vent_dims"}
doc["gaps"] = [g for g in doc["gaps"] if g.get("component") not in drop]
json.dump(doc, open(ipath, "w"), indent=2)
print("wrote %d stage-4 entries; remaining gaps: %s" % (len(ents), [g["component"] for g in doc["gaps"]]))
print("s_w=%.4f k=%.3f s_d=%.4f d_w=%.0f rake=%.1f z_far=%.0f" % (s_w, k, s_d, d_w, rake, z_far))
