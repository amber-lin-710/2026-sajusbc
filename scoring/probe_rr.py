import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lovebridge as lb
want = {"usbc_940816_2_1": range(9, 17), "usbc_940816_3_1": range(17, 25), "usbc_940803_2_1": range(11, 21)}
out = {}
for mid, bs in want.items():
    dests = [f"/team-frequencies/{mid}/{b}" for b in bs] + [f"/registrations/{mid}", f"/session/{mid}", f"/miniSession/{mid}"]
    try:
        snap = lb.snapshots(dests, timeout=40)
    except Exception as e:
        snap = {"error": str(e)}
    arch = {b: lb.get_json(f"/api/archive/team-frequencies/{mid}/{b}") for b in bs}
    out[mid] = {"snap": snap, "archive": arch}
json.dump(out, open("probe/freq.json", "w"), indent=1, default=str)
