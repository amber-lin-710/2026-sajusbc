"""Test the live part of the script before the event, on whatever pairs
session is in play on LoveBridge (any club, anywhere). Waits for one, then
builds results from it twice, some minutes apart, and saves what it read and
built, plus page screenshots, to test-output/live-test/.

    python scoring/live_test.py --wait-hours 5
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_results as br  # noqa: E402
import lovebridge as lb  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "test-output", "live-test")
LIVE = ("LIVE", "DELAYED")


def pick(sessions):
    live = [s for s in sessions if s.get("type") == "PAIR" and s.get("status") in LIVE]
    # prefer IMP scoring and sessions with several tables' worth of boards
    live.sort(key=lambda s: (s.get("calcType") != "IMP", s.get("status") != "LIVE", -(s.get("numberOfRounds") or 0)))
    return live[0] if live else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait-hours", type=float, default=5)
    ap.add_argument("--gap-minutes", type=float, default=8)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    end = time.time() + a.wait_hours * 3600
    ms, checks = None, 0
    while time.time() < end:
        sessions = lb.list_sessions()
        checks += 1
        ms = pick(sessions)
        counts = {}
        for s in sessions:
            counts[s.get("status")] = counts.get(s.get("status"), 0) + 1
        print(time.strftime("%H:%M:%S"), "sessions by status:", counts, flush=True)
        if ms:
            break
        time.sleep(300)
    log = {"checks": checks, "session": ms, "runs": []}
    if not ms:
        log["result"] = "no pairs session was in play on LoveBridge while the test waited"
        json.dump(log, open(os.path.join(OUT, "live-test.json"), "w"), indent=1)
        print(log["result"])
        return
    print("testing on", ms["miniSessionId"], ms.get("tournamentName"), ms.get("eventName"), ms.get("status"), flush=True)
    rounds = ms.get("numberOfRounds", 1) * max(1, ms.get("numberOfSessions") or 1)
    cfg = {"events": {"u16": {"label": "TEST", "stages": [
        {"title": "Qualifier", "rounds": rounds, "segments": [{"server": ms["serverId"], "segment": ms["segmentId"]}]}]}}}
    for k in range(2):
        if k:
            time.sleep(a.gap_minutes * 60)
        sessions = lb.list_sessions()
        raw = {}

        def fetch(m):
            d = lb.fetch_pairs_session(m)
            raw[m["miniSessionId"]] = {"status": d["status"], "source": d.get("source"),
                                       "registrations": len(d["registrations"]),
                                       "boards_with_results": sum(1 for v in d["results"].values() if v),
                                       "scores": sum(1 for v in d["results"].values() for x in v if x["score_ns"] is not None)}
            return d
        data = br.build(cfg, sessions, fetch=fetch, read_tab=lambda *x: [], root=os.path.dirname(HERE))
        data["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        path = os.path.join(OUT, f"results-live-{k + 1}.json")
        json.dump(data, open(path, "w"), separators=(",", ":"))
        st = data["events"]["u16"]["stages"][0]
        log["runs"].append({"at": data["updated"], "sessions_read": raw, "complete_rounds": st["complete_rounds"],
                            "live_round": st["live_round"], "pairs": len(st["rows"])})
        print(json.dumps(log["runs"][-1]), flush=True)
        subprocess.run([sys.executable, os.path.join(HERE, "preview.py"), path, os.path.join(OUT, f"preview-{k + 1}")])
    json.dump(log, open(os.path.join(OUT, "live-test.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
