import json, sys
sys.path.insert(0, "scoring")
import lovebridge as lb, teams as tm
out = []
for s in lb.list_sessions():
    if s.get("type") != "TEAM" or not tm.in_tournament(s, "2026 JUSBC"):
        continue
    if (s.get("startDateTime") or "") < "2026-12-30":
        continue
    row = {k: s.get(k) for k in ("miniSessionId", "segmentId", "serverId", "name", "eventName", "segmentName", "arrangeType",
                                 "status", "startDateTime", "firstRound", "numberOfRounds", "firstBoard", "boardsPerRound", "session")}
    try:
        d = tm.fetch_team_session(s, need_boards=True)
        done = {}
        for b, fs in d["freqs"].items():
            for f in fs:
                if f.get("openResult") and f.get("closedResult"):
                    done[b] = done.get(b, 0) + 1
        row["boards_done"] = done
        row["teams"] = sorted(d["teams"].values())
    except Exception as e:
        row["error"] = str(e)
    out.append(row)
json.dump(out, open("probe/ko.json", "w"), indent=1)
print(json.dumps(out, indent=1)[:5000])
