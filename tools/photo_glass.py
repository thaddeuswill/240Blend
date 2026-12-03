#!/usr/bin/env python3
"""Write windshield_dims, backlight_dims, trunk_aperture_dims into specs/body.json (all PROVISIONAL).
Usage: python3 tools/photo_glass.py     (reads specs/photo_jobs/glass_ratio.json + side_profile.json)
Method (documented in every entry): straight-on photos have no scale at the glass planes, so
  width = (glass px / body px at the same plane in the same photo) x body width from the blockout at that station
  (published 1710 mm x the blockout's plan-taper and roof-narrowing factors, blockout_params, which are themselves estimated).
  Height = side-photo line length (same ks/kz mapping as tools/photo_profile.py).
  Trunk width = lid rear-edge pixels x the rear plate-bracket scale used for rear_panel_width.
All three entries are confidence 'estimated', notes say PROVISIONAL. Gaps for them are removed.
"""
import json, math, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
J = json.load(open(os.path.join(ROOT, "specs/photo_jobs/glass_ratio.json")))
S = json.load(open(os.path.join(ROOT, "specs/photo_jobs/side_profile.json")))
body = json.load(open(os.path.join(ROOT, "specs/body.json")))
E = {e["id"]: e for e in body["entries"]}
WB, FO, RO, H, W = (E[k]["value_mm"] for k in ("wheelbase", "front_overhang", "rear_overhang", "overall_height_unladen", "overall_width_excl_mirrors"))
P = E["blockout_params"]["params"]
ZB, pts = E["beltline_height"]["value_mm"], E["side_profile_upper"]["points_mm"]
fx, rx = S["front_hub"][0], S["rear_hub"][0]
ks, kf, kr = WB / (rx - fx), FO / (fx - S["nose_x"]), RO / (S["tail_x"] - rx)
kz = H / (S["ground_y"] - S["roof_y"])
Y = lambda x: WB / 2 + (fx - x) * kf if x <= fx else (-WB / 2 - (x - rx) * kr if x >= rx else WB / 2 - (x - fx) * ks)
Z = lambda y: (S["ground_y"] - y) * kz

def taper(y):  # same as scripts/build_body_blockout.py
    if abs(y) <= WB / 2: return 1.0
    if y > 0: return 1.0 - (1.0 - P["taper_front_ratio"]) * min(1.0, (y - WB / 2) / (pts[0][0] - WB / 2))
    return 1.0 - (1.0 - P["taper_rear_ratio"]) * min(1.0, (-y - WB / 2) / (-pts[-1][0] - WB / 2))
def roof_factor(zt):
    zb = min(ZB, zt - 1.0)
    return 1.0 - (1.0 - P["roof_width_ratio"]) * max(0.0, (zt - zb) / max(H - zb, 1.0))

SRC = [{"url": J["source_note"], "quote": "%s; %s; %s" % (J["photo_front"], J["photo_rear"], "user photo 11 (side) for heights"),
        "figure": "pixel readings in specs/photo_jobs/glass_ratio.json and side_profile.json"}]
fr = J["frame_px"]
def span(a): return a[1] - a[0]

# windshield
w = J["windshield"]
yc, zc = pts[w["station_profile_index"]]  # profile point at the cowl (hood meets windshield)
body_cowl = W * taper(yc) * roof_factor(zc)
base_px, top_px = span(w["outer_base_x"]) - 2 * fr, span(w["outer_top_x"]) - 2 * fr
ratio_gb = base_px / span(w["body_at_cowl_x"])
wb = ratio_gb * body_cowl
wt = wb * top_px / base_px
(x0, y0), (x1, y1) = S["windshield_line_px"]
dy, dz = abs(Y(x1) - Y(x0)), abs(Z(y1) - Z(y0))
wh = math.hypot(dy, dz)
ws = {"placement": {"profile_segment": [4, 5], "note": "indices into side_profile_upper points_mm: cowl corner -> roof edge; glass lies on the shell slope between them"}, "id": "windshield_dims", "component": "Windshield glass: width at bottom/top and height along the slope (PROVISIONAL)",
      "dims": {"width_bottom": round(wb, 1), "width_top": round(wt, 1), "height": round(wh, 1), "plan_length_y": round(dy, 1), "rise_z": round(dz, 1)},
      "tolerance_mm": 150, "sources": SRC, "confidence": "estimated",
      "derivation": (f"RATIO METHOD (no scale at this plane in photo 9). Body width at the cowl = published width {W} x taper {taper(yc):.3f} x roof/narrowing factor {roof_factor(zc):.3f} at profile point Y={yc}, Z={zc} = {body_cowl:.1f} mm (blockout shape params are estimated). "
                     f"Photo 9: glass base {span(w['outer_base_x'])} px outer moulding - 2x{fr} px frame = {base_px} px; body edge to edge at the cowl {span(w['body_at_cowl_x'])} px; ratio {ratio_gb:.3f}. width_bottom = {ratio_gb:.3f} x {body_cowl:.1f} = {wb:.1f} mm. "
                     f"width_top = width_bottom x (top {span(w['outer_top_x'])}-{2*fr} = {top_px} px)/{base_px} px = {wt:.1f} mm (raw pixel ratio: perspective makes it a lower bound; blockout roof is {W*roof_factor(H)*taper(pts[5][0]):.0f} mm wide at the roof edge). "
                     f"height: side-photo windshield line {S['windshield_line_px']} -> dy {dy:.1f}, dz {dz:.1f} (ks/kz mapping of photo_profile.py), hypot = {wh:.1f} mm."),
      "notes": "PROVISIONAL (user-approved). Width is a ratio estimate against an estimated blockout width; tolerance 150 mm (~10%). Height agrees with the shell cowl-to-roof slope length within ~5%."}
# backlight
b = J["backlight"]
ybs = b["station_y_mm"]
zbs = min(ZB, 1.0 + 990.0)  # base of the backlight sits at the belt crease (profile point z=990)
body_bl = W * taper(ybs) * roof_factor(990.0)
bbase_px, btop_px = span(b["outer_base_x"]) - 2 * fr, span(b["outer_top_x"]) - 2 * fr
ratio_b = bbase_px / span(b["body_at_base_x"])
bb = ratio_b * body_bl
bt = bb * btop_px / bbase_px
(x0, y0), (x1, y1) = S["backlight_line_px"]
dy, dz = abs(Y(x1) - Y(x0)), abs(Z(y1) - Z(y0))
bh = math.hypot(dy, dz)
bl = {"placement": {"profile_segment": [8, 9], "note": "indices into side_profile_upper points_mm: roof edge -> deck; glass lies on the shell slope between them"}, "id": "backlight_dims", "component": "Backlight (rear window) glass: width at bottom/top and height along the slope (PROVISIONAL)",
      "dims": {"width_bottom": round(bb, 1), "width_top": round(bt, 1), "height": round(bh, 1), "plan_length_y": round(dy, 1), "rise_z": round(dz, 1)},
      "tolerance_mm": 200, "sources": SRC, "confidence": "estimated",
      "derivation": (f"RATIO METHOD (no scale at this plane in photo 8). Body width at the backlight base (Y={ybs}) = {W} x taper {taper(ybs):.3f} x factor {roof_factor(990.0):.3f} = {body_bl:.1f} mm (blockout, estimated). "
                     f"Photo 8: glass base {span(b['outer_base_x'])} px - 2x{fr} = {bbase_px} px; body edge to edge at that plane {span(b['body_at_base_x'])} px (the body edge is hard to see here: reading +/-10 px); ratio {ratio_b:.3f}. width_bottom = {bb:.1f} mm. "
                     f"width_top = x ({span(b['outer_top_x'])}-{2*fr} = {btop_px} px)/{bbase_px} px = {bt:.1f} mm. "
                     f"height: side-photo backlight line {S['backlight_line_px']} -> dy {dy:.1f}, dz {dz:.1f}, hypot = {bh:.1f} mm."),
      "notes": "PROVISIONAL (user-approved). Least certain of the three: the body edge at the window plane is barely visible in photo 8. Tolerance 200 mm (~14%)."}
# trunk
t = J["trunk"]
tw = span(t["lid_rear_edge_x"]) * t["bracket_scale_mm_per_px"]
(fx_, fy_), (rx_, ry_) = t["front_line_px"], t["rear_deck_px"]
tl = abs(Y(rx_) - Y(fx_))
tr = {"placement": {"front_y_mm": round(Y(fx_), 1), "rear_y_mm": round(Y(rx_), 1)}, "id": "trunk_aperture_dims", "component": "Trunk lid opening line on the deck: width at the rear edge and length front-to-rear (PROVISIONAL)",
      "dims": {"width_rear": round(tw, 1), "length_y": round(tl, 1)},
      "tolerance_mm": 150, "sources": SRC, "confidence": "estimated",
      "derivation": (f"width_rear: lid rear-edge pixels {t['lid_rear_edge_x']} = {span(t['lid_rear_edge_x'])} px x {t['bracket_scale_mm_per_px']} mm/px ({t['scale_source']}) = {tw:.1f} mm; scale is valid at the tail plane where the lid's rear edge lies, +/-10% plane/lens allowance (same method as rear_panel_width). "
                     f"length_y: lid front = backlight base (side-photo px {t['front_line_px']}, Y={Y(fx_):.1f}) to the rear deck point (px {t['rear_deck_px']}, Y={Y(rx_):.1f}) = {tl:.1f} mm; the true lid front edge/hinge line is not visible in any photo, so lid front is assumed at the glass base. "
                     f"Opening below the deck (trunk floor, sill height) is NOT covered: trunk_floor_height stays a gap."),
      "notes": "PROVISIONAL (user-approved). Lid outline only, not an opening depth. Tolerance 150 mm."}
new = [ws, bl, tr]
ids = {e["id"] for e in new}
body["entries"] = [e for e in body["entries"] if e["id"] not in ids] + new
body["gaps"] = [g for g in body["gaps"] if g.get("component") not in ids]
json.dump(body, open(os.path.join(ROOT, "specs/body.json"), "w"), indent=2)
print("[photo_glass] windshield %.0f/%.0f x %.0f | backlight %.0f/%.0f x %.0f | trunk %.0f x %.0f" % (wb, wt, wh, bb, bt, bh, tw, tl))
