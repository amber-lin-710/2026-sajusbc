"""Make a sample results-live.json from the 2024 pairs sessions, to preview
the results page before the event. The 2024 U16 qualifier is shown as the
U16 qualifier with its last session still in play (some boards removed), and
the 2024 U26W final as the U26W final. Not used during the event.

    python scoring/demo_2024.py demo/results-live.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_results as br  # noqa: E402
import lovebridge as lb  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = {"overrides_sheet": "demo", "events": {
    "u16": {"label": "U16", "stages": [{"title": "Qualifier", "rounds": 15, "segments": [{"server": "usbc", "segment": 558391}]}]},
    "u26w": {"label": "U26W", "stages": [{"title": "Final", "rounds": 21, "segments": [{"server": "usbc", "segment": 558373}]}]}}}
DEMO_TABS = {"Adjustments": [{"Status": "Active", "Event": "U16", "Stage": "Qualifier", "Round": "3", "Pair": "Adam Hemmer & Kate Lee",
                              "VP adjustment": "-1", "Note shown on results page": "1 VP slow play penalty (sample)"}],
             "Score corrections": []}


def main():
    out = sys.argv[1]
    sessions = [dict(s) for s in lb.list_sessions()]
    for s in sessions:
        if s["miniSessionId"] == "usbc_558391_4_1":
            s["status"] = "LIVE"

    def fetch(ms):
        d = lb.fetch_pairs_session(dict(ms, status="CLOSED"))
        if ms["status"] == "LIVE":  # round 10 finished, round 11 part-way through
            d["status"] = "LIVE"
            for b in d["results"]:
                if b >= 37 + 9 - 4:
                    d["results"][b] = d["results"][b][:3] if b < 37 + 9 - 2 else []
        return d

    from check_2024 import TEAMS_2024
    cfg = dict(CONFIG, events={**{k: dict(v, teams=None) for k, v in TEAMS_2024.items()}, **CONFIG["events"]},
               camp={"tournament": "2024 Junior Camp Training"})
    for k in TEAMS_2024:  # 2024 team names, as on the 2024 round robin
        s = open(os.path.join(ROOT, "results-data.js")).read()
        pub = json.JSONDecoder().raw_decode(s[s.index("{", s.index("window.RESULTS")):])[0]
        cfg["events"][k]["teams"] = pub[k]["rr"]["cross"]["teams"]
    import boards as bd

    def demo_results(ms):  # the same boards still in play as above
        d = bd.fetch_results(dict(ms, status="CLOSED"))
        if ms["status"] == "LIVE":
            for b in d["freqs"]:
                if b >= 37 + 9 - 4:
                    d["freqs"][b] = d["freqs"][b][:3] if b < 37 + 9 - 2 else []
        return d
    cfg["boards"] = {"tournament": "2024 Junior USBC", "_fetch": {"fetch_results": demo_results}}
    data = br.build(cfg, sessions, fetch=fetch, read_tab=lambda sid, tab: DEMO_TABS[tab], root=ROOT)
    data["updated"] = "2026-12-30T22:42:00Z"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    json.dump(data, open(out, "w"), separators=(",", ":"))
    for ev, e in data["events"].items():
        if "rr" in e:
            print(ev, "rr matches", len((e["rr"] or {}).get("matches", [])), "ko", [(k["stage"], len(k["matches"])) for k in e["ko"]])
            continue
        for st in e["stages"]:
            print(ev, st["title"], st["complete_rounds"], st["live_round"], len(st["rows"]))
    print("boards", [(d["day"], len(d["deals"]), sum(len(x["rows"]) for x in d["deals"]),
                      sum(1 for x in d["deals"] if len(x.get("events", [])) > 1)) for d in data.get("boards", {}).get("days", [])])
    print("camp sessions", [(c["title"], len(c["matches"])) for c in data.get("camp", [])])


if __name__ == "__main__":
    main()
