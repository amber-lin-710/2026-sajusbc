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

    data = br.build(CONFIG, sessions, fetch=fetch, read_tab=lambda sid, tab: DEMO_TABS[tab], root=ROOT)
    data["updated"] = "2026-12-30T22:42:00Z"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    json.dump(data, open(out, "w"), separators=(",", ":"))
    for ev, e in data["events"].items():
        for st in e["stages"]:
            print(ev, st["title"], st["complete_rounds"], st["live_round"], len(st["rows"]))


if __name__ == "__main__":
    main()
