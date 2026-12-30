"""One-off: player seating for every U26/U21 round robin board, from LoveBridge."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scoring"))
import lovebridge as lb
out = {"sessions": []}
for ev, seg in (("U26", "940803"), ("U21", "940816")):
    for rnd in range(1, 15):
        mid = f"usbc_{seg}_{rnd}_1"
        regs = lb.get_json(f"/api/archive/teams/{mid}")
        if not regs:
            continue
        if isinstance(regs, dict):
            regs = regs.get("registrations") or regs.get("teams") or []
        boards = {}
        for b in range(1, 200):
            f = lb.get_json(f"/api/archive/team-frequencies/{mid}/{b}")
            if not isinstance(f, list) or not f:
                if b > 1 and boards:
                    break
                continue
            boards[b] = f
        out["sessions"].append({"ev": ev, "round": rnd, "mid": mid, "regs": regs, "boards": boards})
        print(ev, rnd, len(regs), len(boards))
json.dump(out, open("probe/pairs.json", "w"))
