import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lovebridge as lb
ss = [s for s in lb.list_sessions() if "JUSBC" in str(s.get("tournamentName", ""))]
out = {"sessions": ss, "tables": {}}
for s in ss:
    mid = s["miniSessionId"]
    fr = s.get("firstRound", 1) or 1
    rounds = list(range(fr, fr + (s.get("numberOfRounds") or 1)))
    snap = {}
    try:
        snap = lb.snapshots([f"/tables/{mid}/{r}" for r in rounds] + [f"/tables/{mid}/{r}" for r in range(1, 4)], timeout=30)
    except Exception as e:
        snap = {"error": str(e)}
    arch = {r: lb.get_json(f"/api/archive/tables/{mid}/{r}") for r in range(1, 4)}
    out["tables"][mid] = {"snap": snap, "archive": arch}
json.dump(out, open("probe/rr.json", "w"), indent=1, default=str)
print(len(ss))
