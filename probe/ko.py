import json, sys
sys.path.insert(0, "scoring")
import lovebridge as lb, teams as tm
out = []
for s in lb.list_sessions():
    if s.get("type") != "TEAM" or s.get("arrangeType") != "KNOCK_OUT" or not tm.in_tournament(s, "2026 JUSBC"):
        continue
    if (s.get("startDateTime") or "") < "2026-12-30":
        continue
    d = tm.fetch_team_session(s, need_boards=True)
    for b in (14, 15, 16, 29, 30):
        for f in d["freqs"].get(b, []):
            reg = f.get("registrations") or {}
            out.append({"ms": s.get("miniSessionId"), "board": b, "home": d["teams"].get(reg.get("HOME")), "vis": d["teams"].get(reg.get("VISITING")),
                        **{k: v for k, v in f.items() if k not in ("registrations",)}})
json.dump(out, open("probe/ko.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str)[:3000])
