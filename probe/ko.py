import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scoring"))
import lovebridge as lb
import teams as tm
ss = lb.list_sessions()
out = {"sessions": [], "data": {}}
ko = [s for s in ss if s.get("type") == "TEAM" and "JUSBC" in str(s.get("tournamentName", ""))]
for s in ko:
    out["sessions"].append({k: s.get(k) for k in s if not isinstance(s.get(k), (list, dict))})
kos = [s for s in ko if s.get("arrangeType") == "KNOCK_OUT"]
for s in kos[-6:]:
    mid = s["miniSessionId"]
    first, bpr, nr = s.get("firstBoard", 1), s.get("boardsPerRound", 1), s.get("numberOfRounds", 1)
    fr = s.get("firstRound", 1) or 1
    boards = list(range(first, first + min(bpr * nr, 4)))
    dests = [f"/tables/{mid}/{fr}"] + [f"/team-frequencies/{mid}/{b}" for b in boards]
    try:
        snap = lb.snapshots(dests)
    except Exception as e:
        snap = {"error": repr(e)}
    arch = {d: lb.get_json("/api/archive" + d) for d in dests}
    out["data"][mid] = {"live": snap, "archive": arch}
json.dump(out, open("probe/ko.json", "w"), indent=1, default=str)
print(json.dumps(out["sessions"], default=str)[:20000])
