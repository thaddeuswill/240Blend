#!/usr/bin/env python3
"""Validate spec JSONs against specs/SCHEMA.md rules and print a review summary.
Usage: python3 tools/validate_specs.py [specs_dir]
Exit code 1 if any hard error. Run this instead of reading the JSON by hand.
"""
import json, re, sys, glob, os
from collections import Counter

CONF = {"measured", "published", "derived", "estimated"}
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
BODY_IDS = """overall_length overall_width_excl_mirrors overall_height_unladen wheelbase track_front track_rear
ground_clearance front_overhang rear_overhang hood_height_at_cowl beltline_height roof_height_at_peak
windshield_rake_deg door_aperture_front door_aperture_rear windshield_dims backlight_dims tire_stock
wheel_diameter_stock bolt_pattern center_bore wheel_offset_stock""".split()
INT_IDS = """seat_front_dims steering_wheel_diameter dash_depth console_dims pedal_box_dims headliner_height
door_card_dims_front floor_height""".split()
REQUIRED = {"body.json": BODY_IDS, "interior.json": INT_IDS}

def check(path):
    errs, warns, counts = [], [], Counter()
    try:
        d = json.load(open(path))
    except Exception as e:
        return [f"invalid JSON: {e}"], [], counts, 0
    ids = set()
    for e in d.get("entries", []):
        i = e.get("id", "<no id>")
        ids.add(i)
        c = e.get("confidence")
        counts[c] += 1
        if c not in CONF: errs.append(f"{i}: bad confidence {c!r}")
        has_val = any(k in e for k in ("value_mm", "values_mm", "dims", "hex", "notes"))
        if not has_val: errs.append(f"{i}: no value")
        if ("value_mm" in e or "values_mm" in e or "dims" in e) and "tolerance_mm" not in e:
            warns.append(f"{i}: missing tolerance_mm")
        if "hex" in e and not HEX.match(str(e["hex"])): errs.append(f"{i}: bad hex {e['hex']!r}")
        if c in ("derived", "estimated") and not e.get("derivation"): errs.append(f"{i}: {c} without derivation")
        if c in ("published", "measured") and not e.get("sources"): errs.append(f"{i}: {c} without sources")
        if c == "published" and len(e.get("sources", [])) < 2: warns.append(f"{i}: published with <2 sources")
        for s in e.get("sources", []):
            if not str(s.get("url", "")).startswith(("http", "specs/USER_BRIEF", "user-supplied document")): errs.append(f"{i}: source without URL")
    base = os.path.basename(path)
    for rid in REQUIRED.get(base, []):
        if rid not in ids and not any(g.get("component") == rid for g in d.get("gaps", [])):
            warns.append(f"missing id (and not in gaps): {rid}")
    return errs, warns, counts, len(d.get("gaps", []))

def main():
    sd = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "specs")
    bad = False
    for p in sorted(glob.glob(os.path.join(sd, "*.json"))):
        errs, warns, counts, gaps = check(p)
        print(f"\n== {os.path.basename(p)}: {dict(counts)} gaps={gaps}")
        for x in errs: print("  ERROR", x)
        for x in warns: print("  warn ", x)
        bad |= bool(errs)
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
