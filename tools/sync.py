#!/usr/bin/env python3
"""Commit everything and push to the current branch, with retries.
Usage: python3 tools/sync.py "commit message"
"""
import subprocess, sys, time

TRAILER = ("\n\nCo-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>\n"
           "Claude-Session: https://claude.ai/code/session_01NVDN83GbesDegdAUPykfce")

def run(*a, check=True):
    r = subprocess.run(a, capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"FAILED: {' '.join(a)}\n{r.stdout}{r.stderr}")
    return r

def main():
    msg = sys.argv[1] if len(sys.argv) > 1 else "Update build files"
    branch = run("git", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    run("git", "add", "-A")
    if run("git", "status", "--porcelain").stdout.strip():
        run("git", "commit", "-q", "-m", msg + TRAILER)
        print("committed:", msg)
    else:
        print("nothing to commit")
    for i in range(4):
        r = run("git", "push", "-u", "origin", branch, check=False)
        if r.returncode == 0:
            print("pushed to", branch); return
        print("push failed, retrying:", r.stderr.strip().splitlines()[-1:])
        time.sleep(2 ** (i + 1))
    sys.exit("push failed after retries")

if __name__ == "__main__":
    main()
