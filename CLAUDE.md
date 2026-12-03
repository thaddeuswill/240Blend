# Standing rules

- Units are millimeters. Colors are hex strings (`#RRGGBB`). No other units in specs or scripts.
- Specs before geometry: nothing is modeled until its entry exists in `/specs/*.json`.
- Every spec figure cites a source and a confidence: measured | published | derived | estimated.
  Derived and estimated entries show the math. Never label an estimate as published.
- Missing figure = a `gaps` entry, never an invented number. Schema: `specs/SCHEMA.md`.
- Repeatable work is a script in `/scripts/` (Blender) or `/tools/` (repo chores), not a chat walkthrough.
  Scripts are full files, quiet by default: report to `logs/<script>_<date>.txt`, print failures and one summary line.
- Agents write results to files and return only paths, counts/status and blockers. No restating findings.
- Run `scripts/verify_dimensions.py` after each modeling stage; fix any deviation over tolerance before moving on.
- Run `python3 tools/validate_specs.py` after editing any spec file.
- Run modeling, debugging and image-checking loops in subagents. The main thread dispatches and reads only the return contract; stage reports go to `reports/stageN_report.md`, chat gets three lines.
- Agents inspect images themselves and report deviations in words; images reach the user only on request.
