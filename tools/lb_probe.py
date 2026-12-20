"""One-off probe of LoveBridge vugraph data for the 2024 SAJUSBC pairs events
(U16 and U26W, both stages), so the live-results script can be written
against the real format. Output goes to probe-out/. Nothing is published
to the site."""
import json, os, time, urllib.request, urllib.error

BASE = "https://vugraph.lovebridge.com"
OUT = "probe-out"
os.makedirs(OUT, exist_ok=True)
HDR = {"User-Agent": "Mozilla/5.0 (SAJUSBC results probe)", "Accept": "application/json, text/plain, */*"}
EVENT_IDS = ["558391", "558456", "558313", "558373"]  # 2024 U16 S1/S2, U26W S1/S2
log = []

def get(path):
    time.sleep(0.15)
    req = urllib.request.Request(BASE + path, headers=HDR)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            st = r.status
    except urllib.error.HTTPError as e:
        body, st = e.read(), e.code
    except Exception as e:
        body, st = str(e).encode(), None
    log.append({"path": path, "status": st, "len": len(body)})
    try:
        return json.loads(body)
    except Exception:
        return {"_raw": body[:500].decode("utf-8", "replace")}

sessions = get("/api/archive/miniSessions")
mine = [s for s in (sessions if isinstance(sessions, list) else [])
        if any(e in json.dumps(s) for e in EVENT_IDS)]
json.dump({"total_sessions": len(sessions) if isinstance(sessions, list) else None,
           "sample_session": sessions[0] if isinstance(sessions, list) and sessions else sessions,
           "matches": mine}, open(os.path.join(OUT, "minisessions.json"), "w"), indent=1)

for s in mine:
    mid = s["miniSessionId"]
    d = {"session": s}
    for kind in ["boards", "registrations", "rounds", "running-scores", "withdraw-count"]:
        d[kind] = get(f"/api/archive/{kind}/{mid}")
    first = s.get("firstRound") or 1
    last = s.get("lastRound") or first
    d["cross-imps"] = {r: get(f"/api/archive/cross-imps/{mid}/{r}") for r in range(first, last + 1)}
    d["tables"] = {r: get(f"/api/archive/tables/{mid}/{r}") for r in range(first, last + 1)}
    boards = d["boards"] if isinstance(d["boards"], list) else []
    d["pair-frequencies"] = {b["boardNumber"]: get(f"/api/archive/pair-frequencies/{mid}/{b['boardNumber']}")
                             for b in boards}
    json.dump(d, open(os.path.join(OUT, f"ms_{mid}.json"), "w"))

json.dump(log, open(os.path.join(OUT, "log.json"), "w"), indent=1)
for row in log:
    print(row["status"], row["len"], row["path"])
