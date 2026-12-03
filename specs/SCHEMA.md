# Spec schema (shared contract for all agents)

Project: 1989 Volvo 240 DL sedan (244 body, US), semi-photorealistic exterior + interior. Blender 4.2 LTS, Cycles, Apple M3 MacBook Air (Cycles Metal, OIDN denoise).
Units: millimeters. Colors: hex strings "#RRGGBB". Coordinate system: X = right (driver side is LEFT in US-spec LHD car => driver at -X), Y = forward (front of car +Y), Z = up. Origin: ground plane (Z=0) at the midpoint between front and rear axle centerlines, on the car centerline (X=0). Blender units: 1 BU = 1 m, scripts convert mm/1000.

## File format (one per assembly)
{
  "assembly": "body",
  "vehicle": "1989 Volvo 240 DL sedan (US spec)",
  "status": "draft | reviewed",
  "entries": [ <entry>, ... ],
  "gaps": [ {"component": "...", "what_is_missing": "...", "tried": ["urls/searches"]} ]
}

## Entry
{
  "id": "unique_snake_case_id",          // e.g. "overall_length"
  "component": "human readable",
  "value_mm": 4790,                       // number, OR "values_mm": {"x":..,"y":..,"z":..} for vectors, OR "dims": {name: mm}
  "tolerance_mm": 5,                      // how far the mesh may deviate (verify_dimensions.py reads this)
  "sources": [ {"url": "https://...", "quote": "short supporting excerpt", "figure": "as stated in source (with original units)"} ],
  "confidence": "measured | published | derived | estimated",
  "derivation": "REQUIRED when derived/estimated: show the math and which entry ids feed it",
  "hex": "#RRGGBB",                        // colors only
  "notes": ""
}

## Rules
- "published" requires >=2 agreeing independent sources (otherwise "published" with a note, or downgrade). Disagreements: list both in sources, pick one in value_mm, explain in notes.
- Never mark an estimate as published. If nothing is found, add to "gaps" and do NOT invent a value.
- Inches/feet -> convert to mm and keep the original figure in sources[].figure.
- Every entry used by the scripts must have id + value_mm|values_mm|dims + tolerance_mm.
- Colors: hex string + source (paint code, chip scan, or "approx: user brief").

## Canonical body ids (research-dimensions MUST use these; scripts key on them)
overall_length, overall_width_excl_mirrors, overall_height_unladen, wheelbase, track_front, track_rear,
ground_clearance, front_overhang (derived ok), rear_overhang (derived ok), curb_weight (info only),
hood_height_at_cowl, beltline_height, roof_height_at_peak, windshield_rake_deg, a_pillar_rake_deg,
door_aperture_front (dims: width,height), door_aperture_rear, windshield_dims, backlight_dims, side_glass_front_dims, side_glass_rear_dims,
trunk_aperture_dims, trunk_floor_height, wheel_arch_front_dims, wheel_arch_rear_dims,
tire_stock (dims: section,aspect,rim_in), wheel_diameter_stock, bolt_pattern, center_bore, wheel_offset_stock,
headlight_aperture_dims, grille_dims, bumper_front_dims, bumper_rear_dims.
Interior canonical ids (research-interior): seat_front_dims, seat_front_cushion_height, seat_rear_dims, steering_wheel_diameter,
steering_wheel_position (values_mm xyz from origin), dash_depth, dash_top_height, instrument_cluster_dims, console_dims,
pedal_box_dims, headliner_height, door_card_dims_front, door_card_dims_rear, shifter_position, floor_height, headroom_front, legroom_front, headroom_rear, legroom_rear.
Bounding-box checks: any entry may add "check": {"object": "<blender object name>", "measure": "bbox_x|bbox_y|bbox_z|dist:<empty_a>:<empty_b>"} so verify_dimensions.py can test it.
