import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scoring"))
import lovebridge as lb
ss = lb.list_sessions()
out = {"sessions": [], "data": {}}
mine = [s for s in ss if s.get("type") == "PAIR" and "JUSBC" in str(s.get("tournamentName", ""))]
for s in mine:
    out["sessions"].append({k: s.get(k) for k in s if not isinstance(s.get(k), (list, dict))})
for s in [x for x in mine if "U16" in str(x.get("eventName"))][:2]:
    mid = s["miniSessionId"]
    fr = s.get("firstRound", 1) or 1
    first, bpr = s.get("firstBoard", 1), s.get("boardsPerRound", 1)
    dests = [f"/tables/{mid}/{fr}", f"/tables/{mid}/{fr+1}", f"/pair-frequencies/{mid}/{first}", f"/registrations/{mid}"]
    try:
        snap = lb.snapshots(dests)
    except Exception as e:
        snap = {"error": repr(e)}
    arch = {d: lb.get_json("/api/archive" + d) for d in dests}
    out["data"][mid] = {"live": snap, "archive": arch}
json.dump(out, open("probe/u16.json", "w"), indent=1, default=str)
