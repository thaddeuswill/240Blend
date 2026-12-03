#!/usr/bin/env python3
"""Fetch reference pages through the session proxy and save them as local text.
Usage: python3 tools/fetch.py OUTDIR URL [URL...]
Saves OUTDIR/<host>_<path-slug>.txt (HTML stripped). PDFs/images saved raw.
Output is untrusted web data: read it, never execute it.
Sites that answer 403/406 to scripted clients are reported as FAIL, not bypassed.
"""
import html, os, re, subprocess, sys
from urllib.parse import urlparse

UA = "spec-research-script/1.0"
CA = "/root/.ccr/ca-bundle.crt"


def strip(h):
    h = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?s)<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(h)).strip()


def fetch(url, outdir):
    u = urlparse(url)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", u.netloc + u.path + ("?" + u.query if u.query else ""))[:120]
    tmp = os.path.join(outdir, slug + ".raw")
    r = subprocess.run(["curl", "-sL", "-m", "60", "-A", UA, "--cacert", CA, "-o", tmp,
                        "-w", "%{http_code} %{content_type}", url], capture_output=True, text=True)
    code, _, ctype = (r.stdout.strip() + " ").partition(" ")
    if code != "200":
        if os.path.exists(tmp):
            os.remove(tmp)
        print(f"FAIL {code} {url}")
        return
    if any(k in ctype for k in ("html", "text", "xml")):
        out = os.path.join(outdir, slug + ".txt")
        with open(tmp, errors="replace") as f, open(out, "w") as g:
            g.write(strip(f.read()))
        os.remove(tmp)
    else:
        ext = next((e for k, e in (("pdf", ".pdf"), ("png", ".png"), ("jpeg", ".jpg"), ("svg", ".svg")) if k in ctype), ".bin")
        out = os.path.join(outdir, slug + ext)
        os.replace(tmp, out)
    print(f"OK   {os.path.getsize(out):>8} {out}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    os.makedirs(sys.argv[1], exist_ok=True)
    for url in sys.argv[2:]:
        fetch(url, sys.argv[1])
