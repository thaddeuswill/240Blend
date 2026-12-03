#!/usr/bin/env python3
"""Fetch Wikimedia Commons reference photos with headless Chromium (via tools/pw_commons.js).
Usage:
  python3 tools/get_photos.py list "Category:Volvo 244" [--max 40]
  python3 tools/get_photos.py get OUTDIR "File:Name.jpg" [...] [--width 1600]
Saves <slug>.jpg and <slug>.json (page URL, author, licence) per image. Polite: sequential, 3 s pauses, stops on 429/403.
"""
import os, subprocess, sys

if len(sys.argv) < 3:
    sys.exit(__doc__)
js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pw_commons.js")
env = dict(os.environ, NODE_EXTRA_CA_CERTS="/root/.ccr/ca-bundle.crt", NODE_PATH=os.environ.get("NODE_PATH", "") or subprocess.run(
    ["npm", "root", "-g"], capture_output=True, text=True).stdout.strip())
sys.exit(subprocess.run(["node", js] + sys.argv[1:], env=env).returncode)
