"""One-off probe of LoveBridge's live vugraph feed (STOMP over websocket),
to see how results arrive while a session is in play. It lists the sessions
LoveBridge shows as live, then listens to one live pairs session (and one
teams session) for a few minutes and saves what arrives. It also tries the
plain data addresses during play. Output goes to probe-data/ on this branch.
Nothing is published to the site."""
import asyncio, json, os, re, time, urllib.request, urllib.error
import websockets

HOST = "vugraph.lovebridge.com"
OUT = "probe-data"
os.makedirs(OUT, exist_ok=True)
HDR = {"User-Agent": "Mozilla/5.0 (SAJUSBC results probe)", "Accept": "application/json, text/plain, */*"}
LISTEN_SECONDS = 240
log = {"started": time.time(), "frames": [], "rest": [], "code_hints": []}


def rest(path):
    req = urllib.request.Request(f"https://{HOST}{path}", headers=HDR)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body, st = r.read(), r.status
    except urllib.error.HTTPError as e:
        body, st = e.read(), e.code
    except Exception as e:
        body, st = str(e).encode(), None
    try:
        data = json.loads(body)
    except Exception:
        data = body[:300].decode("utf-8", "replace")
    log["rest"].append({"t": round(time.time() - log["started"], 1), "path": path, "status": st,
                        "len": len(body), "data": data if len(body) < 200000 else "(large)"})
    return data


def frame(cmd, headers, body=""):
    return cmd + "\n" + "".join(f"{k}:{v}\n" for k, v in headers.items()) + "\n" + body + "\x00"


def parse(raw):
    if raw in ("\n", "\r\n"):
        return None
    head, _, body = raw.partition("\n\n")
    lines = head.split("\n")
    hdrs = dict(l.split(":", 1) for l in lines[1:] if ":" in l)
    return lines[0], hdrs, body.rstrip("\x00")


# How the web app builds its live topics (short code extracts)
html = urllib.request.urlopen(urllib.request.Request(f"https://{HOST}/", headers=HDR), timeout=30).read()
for js in set(re.findall(rb"/assets/index-[\w.-]+\.js", html)):
    code = urllib.request.urlopen(urllib.request.Request(f"https://{HOST}{js.decode()}", headers=HDR), timeout=60).read().decode("utf-8", "replace")
    for m in re.finditer(r"subscribe\(|destination|/topic/|/queue/|/app/", code):
        log["code_hints"].append(code[max(0, m.start() - 200): m.start() + 250])
log["code_hints"] = log["code_hints"][:120]


async def main():
    async with websockets.connect(f"wss://{HOST}/api/websocket", subprotocols=["v12.stomp", "v11.stomp", "v10.stomp"],
                                  additional_headers={"Origin": f"https://{HOST}", "User-Agent": HDR["User-Agent"]},
                                  max_size=2 ** 24) as ws:
        await ws.send(frame("CONNECT", {"accept-version": "1.2,1.1,1.0", "host": HOST, "heart-beat": "0,0"}))
        sub_id = 0

        async def sub(dest):
            nonlocal sub_id
            sub_id += 1
            await ws.send(frame("SUBSCRIBE", {"id": f"sub-{sub_id}", "destination": dest}))

        for d in ["/miniSessions", "/topic/miniSessions"]:
            await sub(d)
        sessions, chosen, end = {}, {}, time.time() + LISTEN_SECONDS
        while time.time() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=10)
            except asyncio.TimeoutError:
                continue
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", "replace")
            p = parse(raw)
            if not p:
                continue
            cmd, hdrs, body = p
            dest = hdrs.get("destination", "")
            entry = {"t": round(time.time() - log["started"], 1), "cmd": cmd, "dest": dest,
                     "len": len(body), "body": body[:20000]}
            log["frames"].append(entry)
            if cmd == "MESSAGE" and dest.endswith("miniSessions"):
                try:
                    msg = json.loads(body)
                except Exception:
                    continue
                items = msg.get("payload") if isinstance(msg, dict) else msg
                items = items if isinstance(items, list) else [items]
                for s in items:
                    if isinstance(s, dict) and "miniSessionId" in s:
                        sessions[s["miniSessionId"]] = s
                for kind in ["PAIR", "TEAM"]:
                    if kind in chosen:
                        continue
                    live = [s for s in sessions.values() if s.get("type") == kind and s.get("status") in ("LIVE", "DELAYED")]
                    if live:
                        s = sorted(live, key=lambda x: (x.get("calcType") != "IMP", x.get("status") != "LIVE"))[0]
                        chosen[kind] = s
                        mid = s["miniSessionId"]
                        for d in [f"/tables/{mid}", f"/rounds/{mid}", f"/cross-imps/{mid}/0",
                                  f"/pair-frequencies/{mid}/{s.get('firstBoard', 1)}"]:
                            await sub(d)
                        for path in [f"/api/archive/boards/{mid}", f"/api/archive/registrations/{mid}",
                                     f"/api/archive/running-scores/{mid}", f"/api/archive/running-scores/{mid}/1",
                                     f"/api/archive/pair-frequencies/{mid}/{s.get('firstBoard', 1)}",
                                     f"/api/archive/tables/{mid}/{s.get('firstRound', 1)}"]:
                            rest(path)
        log["sessions"] = list(sessions.values())
        log["chosen"] = chosen


asyncio.run(main())
log["frames_total"] = len(log["frames"])
log["frames"] = log["frames"][:400]
with open(os.path.join(OUT, "live_probe.json"), "w") as f:
    json.dump(log, f)
print("sessions seen:", len(log.get("sessions", [])), "chosen:", {k: v.get("miniSessionId") for k, v in log.get("chosen", {}).items()})
print("frames:", log["frames_total"])
for r in log["rest"]:
    print(r["status"], r["len"], r["path"])
