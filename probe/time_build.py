"""Time a full update with the new code, cold and warm, and count LoveBridge reads."""
import json, os, sys, time
sys.path.insert(0, "scoring")
import lovebridge as lb
stats = {"get_json": [0, 0.0], "snapshots": [0, 0.0]}
og, osn = lb.get_json, lb.snapshots
def g(*a, **k):
    t = time.time(); v = og(*a, **k); stats["get_json"][0] += 1; stats["get_json"][1] += time.time() - t; return v
def sn(d, *a, **k):
    t = time.time(); v = osn(d, *a, **k); dt = time.time() - t; stats["snapshots"][0] += 1; stats["snapshots"][1] += dt
    if dt > 3: print(f"  slow snapshot {dt:.1f}s for {len(d)} destinations, first {d[0]}, got {len(v)}")
    return v
lb.get_json, lb.snapshots = g, sn
import build_results as br
cfg = json.load(open("scoring/config.json"))
for k in range(3):
    for s in stats.values(): s[0], s[1] = 0, 0.0
    t0 = time.time(); sessions = lb.list_sessions(); t1 = time.time()
    data = br.build(cfg, sessions, root=".")
    t2 = time.time()
    print(f"run {k + 1}: list_sessions {t1 - t0:.1f}s, build {t2 - t1:.1f}s, total {t2 - t0:.1f}s; "
          f"get_json {stats['get_json'][0]} calls {stats['get_json'][1]:.1f}s; snapshots {stats['snapshots'][0]} calls {stats['snapshots'][1]:.1f}s", flush=True)
    json.dump(data, open(f"/tmp/new{k + 1}.json", "w"), separators=(",", ":"))
live = [s for s in sessions if s.get("status") not in lb.CLOSED and "2026" in str(s.get("tournamentName"))]
print("sessions in play:", [(s["miniSessionId"], s.get("status"), s.get("type")) for s in live])
