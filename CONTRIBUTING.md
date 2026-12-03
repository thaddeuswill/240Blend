# Repo conventions (not loaded every turn)

- Commit and push with `python3 tools/sync.py "message"` (adds the session trailer, retries pushes).
- Fetch web pages with `python3 tools/fetch.py OUTDIR URL...` and grep the saved text instead of pasting pages into context.
- Do not commit user-supplied PDFs or manuals; cite them in specs as "user-supplied document: <title/number>". `*.pdf` is git-ignored to enforce this.
- Reference photos may be committed under `/reference/` (they are spec input); renders and `.blend` files are not.

## Running Blender in the cloud container
Blender 4.2.0 is installed as the `bpy` module in `/root/venv-bpy42` (container-local; reinstall with
`python3.11 -m venv /root/venv-bpy42 && /root/venv-bpy42/bin/pip install bpy==4.2.0`).
Run any script and save the result:
`/root/venv-bpy42/bin/python tools/bpy_run.py build/car.blend scripts/<name>.py [args] [--nosave]`
No Metal here: setup_render falls back to CPU. Keep real renders for the Mac.

## Silhouette check against the photo (repeat after every modeling stage)
`/root/venv-bpy42/bin/python tools/bpy_run.py build/car.blend scripts/render_side_mask.py --nosave -- --out build/side_mask.png`
`python3 tools/overlay_photo.py <side photo.jpg> build/side_mask.png build/overlay_side.png` (yellow outline = model).
