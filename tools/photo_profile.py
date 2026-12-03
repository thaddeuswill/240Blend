#!/usr/bin/env python3
"""Convert specs/photo_jobs/side_profile.json (pixel readings) into mm entries in specs/body.json.
Usage: python3 tools/photo_profile.py
Mapping (documented in every entry's derivation):
  Y (forward, mm): between hub centres scale ks = wheelbase / hub_px; beyond the hubs scale is set so the nose and tail
  land on the published overhangs (front_overhang, rear_overhang): absorbs bumper foreshortening in the snapshot.
  Z (up, mm): (ground_y - y) * kz, kz chosen so the roof peak = published overall height.
All outputs are confidence 'derived'. Origin: mid-wheelbase, ground (SCHEMA.md).
"""
import json, math, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
job = json.load(open(os.path.join(ROOT, "specs/photo_jobs/side_profile.json")))
body = json.load(open(os.path.join(ROOT, "specs/body.json")))
E = {e["id"]: e for e in body["entries"]}
WB, FO, RO, H = (E[k]["value_mm"] for k in ("wheelbase", "front_overhang", "rear_overhang", "overall_height_unladen"))
fx, rx = job["front_hub"][0], job["rear_hub"][0]
ks = WB / (rx - fx)
kf, kr = FO / (fx - job["nose_x"]), RO / (job["tail_x"] - rx)
kz = H / (job["ground_y"] - job["roof_y"])

def Y(x):
    if x <= fx: return WB / 2 + (fx - x) * kf
    if x >= rx: return -WB / 2 - (x - rx) * kr
    return WB / 2 - (x - fx) * ks
def Z(y): return (job["ground_y"] - y) * kz
def dx(x0, x1): return abs(x1 - x0) * ks
def dz(y0, y1): return abs(y1 - y0) * kz

SRC = [{"url": job["source_note"], "quote": job["photo"], "figure": "pixel readings in specs/photo_jobs/side_profile.json"}]
MAP = (f"Y: ks={ks:.3f} mm/px between hubs (wheelbase {WB}/{rx-fx:.1f} px), kf={kf:.3f}, kr={kr:.3f} mm/px beyond hubs "
       f"(pinned to published overhangs); Z: kz={kz:.3f} mm/px (roof peak pinned to published height {H}). ")
NOTE = ("Measured on a 1989 Volvo 240 DL (user-supplied snapshot), not committed. Shell above the sills assumed unchanged vs other years. "
        "Pixel reading +/-2 px plus ~5% snapshot allowance.")
def ent(i, comp, dims=None, value=None, tol=None, deriv=""):
    e = {"id": i, "component": comp, "tolerance_mm": tol, "sources": SRC, "confidence": "derived",
         "derivation": MAP + deriv, "notes": NOTE}
    if dims is not None: e["dims"] = {k: round(v, 1) for k, v in dims.items()}
    else: e["value_mm"] = round(value, 1)
    return e
t = lambda v: max(15, round(v * 0.08))
new = []
up = [[round(Y(x), 1), round(Z(y), 1)] for x, y in job["outline_upper_px"]]
new.append(ent("side_profile_upper", "Side silhouette points (Y,Z mm) from front fascia over hood, roof, deck to rear fascia",
               tol=60, deriv="Each point = (Y(x_px), Z(y_px)) of outline_upper_px.", dims={}))
new[-1]["points_mm"] = up; new[-1].pop("dims")
new[-1]["value_mm"] = None; new[-1].pop("value_mm")
# body_bottom_height (belly) is NOT a photo reading any more: it lives in specs/body.json (ground_clearance 120 + 30 allowance = 150).
# The photo reading is the visible rocker line. Re-running this tool must keep the hand-edited body_bottom_height entry.
new.append(ent("rocker_line_height", "Visible lower edge of the painted rocker panel / sill (side-photo line)", value=Z(job["body_bottom_y"]), tol=40,
               deriv=f"Z(y={job['body_bottom_y']}), the line where the paint ends in the side photo."))
for side, nm in (("front", "bumper_front_dims"), ("rear", "bumper_rear_dims")):
    b = job[f"bumper_{side}_px"]
    new.append(ent(nm, f"{side.capitalize()} bumper, heights above ground (width not measurable from side view)",
                   dims={"top_height": Z(b["top_y"]), "bottom_height": Z(b["bottom_y"]), "height": dz(b["top_y"], b["bottom_y"])},
                   tol=t(dz(b["top_y"], b["bottom_y"])) + 20, deriv="Z() of the black bumper's top and bottom edges."))
def rake(line):
    (x0, y0), (x1, y1) = line
    return math.degrees(math.atan2(abs(x1 - x0) * ks, abs(y1 - y0) * kz))
rk = rake(job["windshield_line_px"])
new.append(ent("windshield_rake_deg", "Windshield/A-pillar angle from vertical (side view)", value=rk, tol=4,
               deriv=f"atan(dx*ks / dz*kz) of line {job['windshield_line_px']}; angle from VERTICAL, 90-this = from horizontal."))
new.append(ent("a_pillar_rake_deg", "A-pillar angle from vertical (same line as windshield edge in side view)", value=rk, tol=4,
               deriv="Same measured line as windshield_rake_deg."))
new.append(ent("backlight_rake_deg", "Rear window angle from vertical (side view)", value=rake(job["backlight_line_px"]), tol=4,
               deriv=f"Same method on line {job['backlight_line_px']}."))
for k, nm in (("front", "door_aperture_front"), ("rear", "door_aperture_rear")):
    d = job[f"door_{k}_px"]
    new.append(ent(nm, f"{k.capitalize()} door opening, side view: width along body and height sill to roof drip",
                   dims={"width": dx(d["x0"], d["x1"]), "height": dz(d["sill_y"], d["top_y"])},
                   tol=t(dx(d["x0"], d["x1"])), deriv=f"x {d['x0']}->{d['x1']}, y {d['sill_y']}->{d['top_y']}."))
    ytop = d["top_y"] + 4  # stay just below the roof drip edge so the outline lies on the side face
    if k == "front":  # front edge follows the A-pillar line up from the cowl
        (tx, ty), (bx, by) = job["windshield_line_px"]  # top end first, cowl end second
        poly = [(d["x0"], d["sill_y"]), (d["x0"], by), (tx - 1, ty + 4), (d["x1"], ytop), (d["x1"], d["sill_y"])]
    else:
        poly = [(d["x0"], d["sill_y"]), (d["x0"], ytop), (d["x1"], ytop), (d["x1"], d["sill_y"])]
    new[-1]["outline_yz_mm"] = [[round(Y(px), 1), round(Z(py), 1)] for px, py in poly]
    new[-1]["derivation"] += " outline_yz_mm = polygon of the opening (front door front edge follows the A-pillar line; top kept 4 px below the roof drip edge), same mapping."
for k, nm in (("front", "side_glass_front_dims"), ("rear", "side_glass_rear_dims")):
    g = job[f"glass_{k}_px"]
    new.append(ent(nm, f"{k.capitalize()} door side glass at its lower edge: width and height",
                   dims={"width_bottom": dx(g["x0"], g["x1"]), "height": dz(g["top_y"], g["bottom_y"]),
                          **({"width_top": dx(g["x0_top"], g["x1_top"])} if "x0_top" in g else {})},
                   tol=t(dx(g["x0"], g["x1"])), deriv=f"x {g['x0']}->{g['x1']}, y {g['top_y']}->{g['bottom_y']} (glass is a trapezoid; width_top from x0_top->x1_top at the top edge, read at stage 3)."))
    gp = [(g["x0"], g["bottom_y"]), (g["x1"], g["bottom_y"]), (g.get("x1_top", g["x1"]), g["top_y"]), (g.get("x0_top", g["x0"]), g["top_y"])]
    new[-1]["outline_yz_mm"] = [[round(Y(px), 1), round(Z(py), 1)] for px, py in gp]
for side, hub in (("front", "front_hub"), ("rear", "rear_hub")):
    a = job[f"arch_{side}_px"]
    new.append(ent(f"wheel_arch_{side}_dims", f"{side.capitalize()} wheel arch opening: width and height above hub centre",
                   dims={"width": dx(a["x0"], a["x1"]), "height_above_hub": abs(job[hub][1] - a["top_y"]) * kz},
                   tol=60, deriv=f"x {a['x0']}->{a['x1']}, arch top y={a['top_y']}, hub y={job[hub][1]}."))
ids = {e["id"] for e in new}
body["entries"] = [e for e in body["entries"] if e["id"] not in ids] + new
fill = {"windshield_rake_deg", "a_pillar_rake_deg", "door_aperture_front", "door_aperture_rear", "side_glass_front_dims",
        "side_glass_rear_dims", "wheel_arch_front_dims", "wheel_arch_rear_dims", "bumper_front_dims", "bumper_rear_dims"}
def keep(g):
    parts = {x.strip() for x in g.get("component", "").replace("/", ",").split(",")}
    left = parts - fill
    if not left: return False
    g["component"] = ", ".join(sorted(left)); return True
body["gaps"] = [g for g in body["gaps"] if keep(g)]
json.dump(body, open(os.path.join(ROOT, "specs/body.json"), "w"), indent=2)
print(f"[photo_profile] wrote {len(new)} entries; ks={ks:.3f} kz={kz:.3f}; windshield rake {rk:.1f} deg from vertical")
