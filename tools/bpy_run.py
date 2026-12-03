#!/root/venv-bpy42/bin/python
"""Run a /scripts/*.py Blender script headless with the pip `bpy` 4.2 module and save the .blend.
Usage: /root/venv-bpy42/bin/python tools/bpy_run.py FILE.blend scripts/NAME.py [script args...]
FILE.blend is loaded if it exists, otherwise an empty scene is created. Saved afterwards (unless --nosave).
The script runs as __main__ with sys.argv = [blender, '--', args...], like `blender --python script -- args`.
Exit code is the script's own (verify_dimensions.py: 1 on any deviation).
"""
import os, runpy, sys

import bpy

args = sys.argv[1:]
if len(args) < 2:
    sys.exit(__doc__)
blend, script, rest = args[0], args[1], args[2:]
save = "--nosave" not in rest
rest = [a for a in rest if a != "--nosave"]
if os.path.exists(blend):
    bpy.ops.wm.open_mainfile(filepath=blend)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
sys.argv = ["blender", "--"] + rest
sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
code = 0
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
if save and code in (0, None):
    bpy.ops.wm.save_as_mainfile(filepath=blend)
sys.exit(code)
