"""Export the 2024 U26 and U21 boards from LoveBridge for the 2024 Example's
Boards view (boards-2024.json): each session's deals and, for every board,
every match's open and closed room results.

    python scoring/export_boards_2024.py boards-2024.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boards as bd  # noqa: E402
import lovebridge as lb  # noqa: E402
import teams as tm  # noqa: E402


def res(r):
    if not r:
        return None
    return [r.get("contract"), r.get("decl"), r.get("lead"), r.get("result"), bd.score_of(r.get("score"))]


def main():
    out = sys.argv[1]
    sessions = [s for s in lb.list_sessions() if s.get("type") == "TEAM" and tm.in_tournament(s, "2024 Junior USBC")]
    sessions.sort(key=lambda s: (s.get("startDateTime") or "", s["miniSessionId"]))
    data = {"sessions": {}, "deals": {}, "boards": {}}
    keys = {}
    for ms in sessions:
        mid = ms["miniSessionId"]
        teams = lb.get_json(f"/api/archive/teams/{mid}") or []
        names = {t["registrationId"]: lb.pair_name(t) for t in teams if isinstance(t, dict)}
        phantom = {t["registrationId"] for t in teams if isinstance(t, dict) and bd.is_phantom(t)}
        players = {p.get("playerId"): t["registrationId"] for t in teams if isinstance(t, dict) for p in t.get("players", [])}
        deals = bd.fetch_deals(dict(ms, status="CLOSED"))
        data["sessions"][mid] = {"seg": str(ms.get("segmentId")), "server": ms.get("serverId"), "name": ms.get("name"),
                                 "event": ms.get("eventName"), "segment": ms.get("segmentName"), "session": ms.get("session"),
                                 "day": tm.session_day(ms), "start": ms.get("startDateTime"), "ko": ms.get("arrangeType") == "KNOCK_OUT",
                                 "first": ms.get("firstBoard", 1), "bpr": ms.get("boardsPerRound", 1), "rounds": ms.get("numberOfRounds", 1),
                                 "firstRound": ms.get("firstRound") or 1}
        bmap = {}
        for b in bd.session_boards(ms):
            d = deals.get(b)
            k = bd.deal_key(d) if d else None
            if k and k not in keys:
                keys[k] = str(len(keys) + 1)
                data["deals"][keys[k]] = bd.deal_out(d)
            rows = []
            for f in lb.get_json(f"/api/archive/team-frequencies/{mid}/{b}") or []:
                reg = f.get("registrations") or {}
                h, v = reg.get("HOME"), reg.get("VISITING")
                if h in phantom or v in phantom or h is None:
                    continue
                ons = next((players[p] for p in f.get("openNs") or [] if p in players), h)
                rows.append([f.get("calculatedTableId"), f.get("round"), names.get(h, ""), names.get(v, ""),
                             1 if ons == h else 0, res(f.get("openResult")), res(f.get("closedResult")),
                             f.get("homeImp"), f.get("visitingImp")])
            bmap[str(b)] = {"d": keys.get(k), "t": rows}
        data["boards"][mid] = bmap
        print(mid, ms.get("name"), ms.get("segmentName"), ms.get("eventName"), len(bmap), "boards",
              sum(len(x["t"]) for x in bmap.values()), "matches")
    json.dump(data, open(out, "w"), separators=(",", ":"))
    print("deals", len(data["deals"]), "bytes", os.path.getsize(out))


if __name__ == "__main__":
    main()
