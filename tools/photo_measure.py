#!/usr/bin/env python3
"""Turn pixel measurements on a (near-orthographic) photo into millimeters.

Scale comes from a reference whose real size is a published spec (e.g. wheelbase 2640 mm
measured axle-center to axle-center in a straight-on side photo).

Usage:
  python3 tools/photo_measure.py job.json            # prints table, writes entries to out file
  python3 tools/photo_measure.py --template > job.json

job.json:
{
  "photo": "side.jpg",                       # label only
  "view": "side",                            # side|front|top (documentation)
  "reference": {"name": "wheelbase", "spec_id": "wheelbase", "mm": 2640,
                "p1": [412, 880], "p2": [1488, 884]},     # pixel coords (x,y)
  "reference_tol_mm": 5,
  "measurements": [
    {"id": "beltline_height", "component": "Beltline above ground",
     "p1": [900, 884], "p2": [900, 520], "axis": "vertical"}   # axis: vertical|horizontal|free
  ],
  "source_note": "photo credit / URL"
}
Axis 'vertical'/'horizontal' uses only that pixel component, which removes small tilt error.
Error estimate = 1 pixel at each endpoint + reference pixel error + the declared perspective allowance.
Output entries have confidence "derived" with the math shown. Never use for 'published'.
"""
import json, math, sys

PERSPECTIVE_ALLOWANCE = 0.03  # default; override per job with "perspective_allowance" (e.g. 0.05 for a dealer snapshot)


def dist(p, q, axis):
    dx, dy = q[0] - p[0], q[1] - p[1]
    return abs(dy) if axis == "vertical" else abs(dx) if axis == "horizontal" else math.hypot(dx, dy)


def run(job):
    pa = job.get("perspective_allowance", PERSPECTIVE_ALLOWANCE)
    ref = job["reference"]
    ref_axis = ref.get("axis", "horizontal")
    ref_px = dist(ref["p1"], ref["p2"], ref_axis)
    if ref_px < 50:
        sys.exit("reference span too short in pixels; pick a longer reference")
    scale = ref["mm"] / ref_px  # mm per pixel
    ref_rel = math.sqrt((1 / ref_px) ** 2 * 2)
    out = []
    for m in job["measurements"]:
        px = dist(m["p1"], m["p2"], m.get("axis", "free"))
        mm = px * scale
        rel = math.sqrt(ref_rel ** 2 + (math.sqrt(2) / max(px, 1)) ** 2 + pa ** 2)
        tol = max(round(mm * rel), 3)
        out.append({
            "id": m["id"],
            "component": m.get("component", m["id"]),
            "value_mm": round(mm, 1),
            "tolerance_mm": tol,
            "sources": [{"url": job.get("source_note", job["photo"]),
                         "quote": f"photo {job['photo']} ({job.get('view', '?')} view), pixels {m['p1']}->{m['p2']}",
                         "figure": f"{px:.1f} px"}],
            "confidence": "derived",
            "derivation": (f"{px:.1f} px x scale {scale:.4f} mm/px = {mm:.1f} mm; scale = {ref['name']} "
                           f"{ref['mm']} mm (spec id {ref.get('spec_id', '?')}) / {ref_px:.1f} px; "
                           f"error est. +/-{tol} mm incl. {pa*100:.0f}% perspective allowance"),
        })
    return scale, out


TEMPLATE = {"photo": "side.jpg", "view": "side", "source_note": "photo credit",
            "reference": {"name": "wheelbase", "spec_id": "wheelbase", "mm": 2640, "axis": "horizontal",
                          "p1": [0, 0], "p2": [100, 0]},
            "measurements": [{"id": "beltline_height", "p1": [0, 0], "p2": [0, 100], "axis": "vertical"}]}

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--template":
        print(json.dumps(TEMPLATE, indent=2)); sys.exit()
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    job = json.load(open(sys.argv[1]))
    scale, entries = run(job)
    print(f"scale {scale:.4f} mm/px")
    for e in entries:
        print(f"{e['id']:<28}{e['value_mm']:>9.1f} mm  +/-{e['tolerance_mm']}")
    out = sys.argv[1].replace(".json", ".entries.json")
    json.dump(entries, open(out, "w"), indent=2)
    print("entries written:", out, "(append to the matching specs JSON entries list, drop the filled gap, run tools/validate_specs.py)")
