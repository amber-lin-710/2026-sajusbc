import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lovebridge as lb
ss = lb.list_sessions()
keep = [s for s in ss if (s.get("startDateTime") or "") >= "2026-12-27" or s.get("status") in ("LIVE", "DELAYED", "PLANNED", "OPEN")]
json.dump(keep, open("probe/recent.json", "w"), indent=1, default=str)
