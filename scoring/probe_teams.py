"""One-off: save how LoveBridge reports 2024 SAJUSBC team sessions (round
robin, knockout, camp practice match), to write the teams results against
the real format. Output: test-output/teams-probe/. Reads closed 2024 sessions only."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lovebridge as lb  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "test-output", "teams-probe")
os.makedirs(OUT, exist_ok=True)
IDS = ["usbc_557961_1_1", "usbc_557961_9_1", "usbc_558061_1_1", "usbc_558283_1_1", "usbc_558283_2_1",
       "usbc_558293_1_1", "usbc_559254_1_1"]
log = []
for mid in IDS:
    d = {}
    for kind in ["rounds", "teams", "substitutes", "running-scores", "withdraw-count", "boards"]:
        d[kind] = lb.get_json(f"/api/archive/{kind}/{mid}")
        log.append((mid, kind, len(json.dumps(d[kind]))))
    for r in range(0, 3):
        d[f"cross-table/{r}"] = lb.get_json(f"/api/archive/cross-table/{mid}/{r}")
        d[f"tables/{r}"] = lb.get_json(f"/api/archive/tables/{mid}/{r}")
    boards = d.get("boards") or []
    if isinstance(boards, list) and boards:
        b = boards[0].get("boardNumber", 1)
        d["team-frequencies"] = lb.get_json(f"/api/archive/team-frequencies/{mid}/{b}")
        for kind in ("boards",):
            d[kind] = [{k: v for k, v in x.items() if k != "hands"} for x in boards[:3]]
    json.dump(d, open(os.path.join(OUT, f"{mid}.json"), "w"), indent=1)
for row in log:
    print(*row)
