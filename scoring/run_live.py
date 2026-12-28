"""Keep results-live.json up to date during the event (run by the "Live
results" GitHub Action). Rebuilds the results every few minutes and pushes
the file to the live-data branch only when something changed. The website
reads the file from that branch, so these updates never rebuild the site.

    python scoring/run_live.py --minutes 28 --every 3
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(ROOT, ".live-data")
BRANCH = "live-data"


def git(*args, cwd=ROOT, check=True):
    return subprocess.run(["git", *args], cwd=cwd, check=check, text=True, capture_output=True)


def setup():
    if os.path.isdir(WORK):
        return
    if git("ls-remote", "--exit-code", "--heads", "origin", BRANCH, check=False).returncode == 0:
        git("fetch", "origin", BRANCH)
        git("worktree", "add", WORK, f"origin/{BRANCH}")
        git("checkout", "-B", BRANCH, cwd=WORK)
    else:
        git("worktree", "add", "--detach", WORK)
        git("checkout", "--orphan", BRANCH, cwd=WORK)
        git("rm", "-rfq", ".", cwd=WORK)
    git("config", "user.name", "SAJUSBC results bot", cwd=WORK)
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com", cwd=WORK)


def update():
    out = os.path.join(WORK, "results-live.json")
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_results.py"), "--out", out, "--root", ROOT],
                       text=True, capture_output=True)
    print(r.stdout + r.stderr, flush=True)
    if r.returncode != 0:
        return
    git("add", "results-live.json", cwd=WORK)
    if git("diff", "--cached", "--quiet", cwd=WORK, check=False).returncode == 0:
        print("no change", flush=True)
        return
    git("commit", "-qm", "Update live results", cwd=WORK)
    for k in range(4):
        if git("push", "origin", f"HEAD:{BRANCH}", cwd=WORK, check=False).returncode == 0:
            print("pushed", flush=True)
            return
        time.sleep(5 * (k + 1))
    print("push failed", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=28)
    ap.add_argument("--every", type=float, default=3)
    ap.add_argument("--any-day", action="store_true", help="run even outside the event dates")
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(HERE, "config.json")))
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    first, last = cfg.get("active_dates", ["0000", "9999"])
    if not a.any_day and not (first <= today <= last):
        print("outside the event dates, nothing to do")
        return
    setup()
    end = time.time() + a.minutes * 60
    while True:
        update()
        if time.time() + a.every * 60 > end:
            break
        time.sleep(a.every * 60)


if __name__ == "__main__":
    main()
