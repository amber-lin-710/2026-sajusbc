"""Export the 2024 U26 Women and U16 pairs boards from LoveBridge for the 2024 Example's
Boards view (boards-pairs-2024.json): each session's deals and, for every board, every
table's result with both pairs' names.

    python scoring/export_pairs_boards_2024.py boards-pairs-2024.json
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boards as bd  # noqa: E402
import lovebridge as lb  # noqa: E402
import teams as tm  # noqa: E402


def short_name(p):
    last = (p.get("lastName") or p.get("surname") or "").strip()
    first = (p.get("firstName") or (p.get("name") if last else "") or "").strip()
    if not (first or last):
        parts = (p.get("name") or "").split()
        first, last = (parts[0], " ".join(parts[1:])) if len(parts) > 1 else ("", " ".join(parts))
    first, last = lb.html.unescape(first), lb.html.unescape(last)
    return f"{first[0]}. {last}" if first and last else (last or first)


def pair_label(reg):
    names = [short_name(p) for p in reg.get("players", []) if isinstance(p, dict) and not p.get("bye")]
    names = [n for n in names if n]
    return " – ".join(names) if len(names) >= 2 else lb.pair_name(reg)


def stage_of(ms):
    t = " ".join(str(ms.get(k, "")) for k in ("segmentName", "name", "eventName")).lower()
    if "final" in t or "stage 2" in t:
        return "Final"
    if "qual" in t or "stage 1" in t:
        return "Qualifier"
    return ms.get("segmentName") or ms.get("name") or ""


def seg_no(ms):
    t = " ".join(str(ms.get(k, "")) for k in ("name", "segmentName"))
    m = re.search(r"(?:segment|seg|session)\s*(\d+)", t, re.I) or re.search(r"\b(\d+)\s*/\s*\d+\b", t)
    return int(m.group(1)) if m else ms.get("session")


def num(x):
    if isinstance(x, dict):
        x = x.get("N-S", x.get("NS"))
    try:
        return float(x) if x is not None else None
    except (TypeError, ValueError):
        return None


def main():
    out = sys.argv[1]
    sessions = [s for s in lb.list_sessions() if s.get("type") != "TEAM" and tm.in_tournament(s, "2024 Junior USBC")]
    sessions.sort(key=lambda s: (s.get("startDateTime") or "", s["miniSessionId"]))
    data = {"sessions": {}, "deals": {}, "boards": {}}
    keys = {}
    shown = False
    for ms in sessions:
        mid = ms["miniSessionId"]
        regs = lb.get_json(f"/api/archive/registrations/{mid}") or []
        if isinstance(regs, dict):
            regs = regs.get("registrations") or []
        regs = [r for r in regs if isinstance(r, dict) and "registrationId" in r]
        label = {r["registrationId"]: pair_label(r) for r in regs}
        full = {r["registrationId"]: lb.pair_name(r) for r in regs}
        phantom = {r["registrationId"] for r in regs if bd.is_phantom(r)}
        deals = bd.fetch_deals(dict(ms, status="CLOSED"))
        evs = sorted({bd.event_of(ms, full[i]) for i in full if i not in phantom} - {""}) or [bd.event_of(ms)]
        data["sessions"][mid] = {"seg": str(ms.get("segmentId")), "server": ms.get("serverId"), "name": ms.get("name"),
                                 "event": ms.get("eventName"), "segment": ms.get("segmentName"), "session": ms.get("session"),
                                 "day": tm.session_day(ms), "start": ms.get("startDateTime"), "stage": stage_of(ms),
                                 "segNo": seg_no(ms), "events": [e.lower() for e in evs],
                                 "first": ms.get("firstBoard", 1), "bpr": ms.get("boardsPerRound", 1),
                                 "rounds": ms.get("numberOfRounds", 1), "firstRound": ms.get("firstRound") or 1}
        bmap = {}
        for b in bd.session_boards(ms):
            d = deals.get(b)
            k = bd.deal_key(d) if d else None
            if k and k not in keys:
                keys[k] = str(len(keys) + 1)
                data["deals"][keys[k]] = bd.deal_out(d)
            rows = []
            for f in lb.get_json(f"/api/archive/pair-frequencies/{mid}/{b}") or []:
                if not shown:
                    print("frequency fields:", sorted(f.keys()), "scores:", f.get("scores"), "points:", f.get("points"))
                    shown = True
                reg = f.get("registrations") or {}
                ns, ew = reg.get("N-S"), reg.get("E-W")
                if ns in phantom or ew in phantom or ns is None:
                    continue
                score = bd.score_of((f.get("scores") or {}).get("N-S"))
                ev = (bd.event_of(ms, full.get(ns, "")) or bd.event_of(ms, full.get(ew, "")) or (evs[0] if len(evs) == 1 else "")).lower()
                rows.append([label.get(ns, ""), label.get(ew, ""), f.get("contract"), f.get("declarer"), f.get("lead"),
                             f.get("result"), score, num(f.get("points")), ev])
            bmap[str(b)] = {"d": keys.get(k), "t": rows}
        data["boards"][mid] = bmap
        print(mid, "|", ms.get("name"), "|", ms.get("segmentName"), "|", ms.get("eventName"), "| events", evs,
              "| stage", data["sessions"][mid]["stage"], "seg", data["sessions"][mid]["segNo"],
              "| boards", len(bmap), "tables", sum(len(x["t"]) for x in bmap.values()))
    json.dump(data, open(out, "w"), separators=(",", ":"))
    print("deals", len(data["deals"]), "bytes", os.path.getsize(out))


if __name__ == "__main__":
    main()
