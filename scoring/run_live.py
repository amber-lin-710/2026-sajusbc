"""Keep the live results up to date during the event (run by the "Live
results" GitHub Action). Rebuilds the results every minute and pushes them to
the live-data branch, so these updates never rebuild the site:

    results-live.json     events and camp (small; the results page reads it)
    results-boards.json   the board-by-board data (large)
    live/YYYYMMDDHHMM.json  a copy of results-live.json for each minute (UTC),
                          the last 15 minutes kept

raw.githubusercontent.com caches a file for 5 minutes and ignores query
strings, so the page reads the file for the minute just written, which no one
has asked for before, and falls back to the minute before and then to
results-live.json.

    python scoring/run_live.py --minutes 28 --every 1
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(ROOT, ".live-data")
BRANCH = "live-data"
KEEP_MINUTES = 15


def git(*args, cwd=ROOT, check=True):
    return subprocess.run(["git", *args], cwd=cwd, check=check, text=True, capture_output=True)


def setup():
    if os.path.isdir(WORK):
        return
    if git("ls-remote", "--exit-code", "--heads", "origin", BRANCH, check=False).returncode == 0:
        git("fetch", "--depth", "1", "origin", BRANCH)
        git("worktree", "add", WORK, f"origin/{BRANCH}")
        git("checkout", "-B", BRANCH, cwd=WORK)
    else:
        git("worktree", "add", "--detach", WORK)
        git("checkout", "--orphan", BRANCH, cwd=WORK)
        git("rm", "-rfq", ".", cwd=WORK)
    git("config", "user.name", "SAJUSBC results bot", cwd=WORK)
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com", cwd=WORK)


def slot(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y%m%d%H%M")


def update(start):
    out = os.path.join(WORK, "results-live.json")
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_results.py"), "--out", out,
                        "--boards-out", os.path.join(WORK, "results-boards.json"), "--root", ROOT],
                       text=True, capture_output=True)
    print(r.stdout + r.stderr, flush=True)
    print(f"build took {time.time() - t0:.1f}s", flush=True)
    if r.returncode != 0:
        return
    os.makedirs(os.path.join(WORK, "live"), exist_ok=True)
    shutil.copyfile(out, os.path.join(WORK, "live", slot(start) + ".json"))
    oldest = slot(start - KEEP_MINUTES * 60)
    for f in glob.glob(os.path.join(WORK, "live", "*.json")):
        if os.path.basename(f)[:-5] < oldest:
            os.remove(f)
    git("add", "-A", ".", cwd=WORK)
    if git("diff", "--cached", "--quiet", cwd=WORK, check=False).returncode == 0:
        print("no change", flush=True)
        return
    git("commit", "-qm", "Update live results", cwd=WORK)
    for k in range(4):
        if git("push", "origin", f"HEAD:{BRANCH}", cwd=WORK, check=False).returncode == 0:
            print(f"pushed {slot(start)} at +{time.time() - start:.1f}s", flush=True)
            return
        time.sleep(5 * (k + 1))
    print("push failed", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=28)
    ap.add_argument("--every", type=float, default=1)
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
    period = a.every * 60
    while True:
        start = time.time()
        update(start)
        # next update on the next whole period (whole minutes for --every 1), so each minute's file is
        # written early in its minute, as the page expects
        nxt = (int(time.time() // period) + 1) * period
        if nxt > end:
            break
        time.sleep(max(0, nxt - time.time()))


if __name__ == "__main__":
    main()
