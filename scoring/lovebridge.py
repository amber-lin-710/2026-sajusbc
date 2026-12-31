"""Read pairs results from LoveBridge's vugraph (vugraph.lovebridge.com).

Closed sessions are read from LoveBridge's archive addresses. Sessions still
in play are read from its live feed (STOMP over a websocket), the same way
the vugraph page itself does: subscribing to a topic returns the current
results first, so the script takes that first message and moves on.
No sign-in is needed for either.
"""
import asyncio
import hashlib
import html
import json
import os
import pickle
import time
import urllib.error
import urllib.request

HOST = "vugraph.lovebridge.com"
HDR = {"User-Agent": "Mozilla/5.0 (SAJUSBC results script)", "Accept": "application/json, text/plain, */*"}
CLOSED = ("CLOSED", "ARCHIVED")
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
CLOSED_MAX_AGE = 15 * 60  # re-read a finished session this often, in case LoveBridge corrects it


def cached_closed(key, ms, fn, max_age=CLOSED_MAX_AGE):
    """fn() for a session, kept on disk while the session is finished.

    Each update re-reads only sessions in play; a finished session is read again
    once its copy is max_age seconds old. Directors' corrections and adjustments
    are applied after this, so they always apply."""
    if ms.get("status") not in CLOSED:
        return fn()
    path = os.path.join(CACHE, "s-" + hashlib.sha1(key.encode()).hexdigest() + ".pkl")
    try:
        if time.time() - os.path.getmtime(path) < max_age:
            with open(path, "rb") as f:
                return pickle.load(f)
    except Exception:
        pass
    v = fn()
    try:
        os.makedirs(CACHE, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            pickle.dump(v, f)
        os.replace(tmp, path)
    except Exception as e:
        print("could not cache", key, e)
    return v


def get_json(path, tries=3):
    for k in range(tries):
        try:
            req = urllib.request.Request(f"https://{HOST}{path}", headers=HDR)
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            return json.loads(body) if body.strip() else None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if k == tries - 1:
                return None
            time.sleep(2 * (k + 1))


def _frame(cmd, headers, body=""):
    return cmd + "\n" + "".join(f"{k}:{v}\n" for k, v in headers.items()) + "\n" + body + "\x00"


def _parse(raw):
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    if raw.strip("\r\n\x00") == "":
        return None
    head, _, body = raw.partition("\n\n")
    lines = head.split("\n")
    hdrs = dict(l.split(":", 1) for l in lines[1:] if ":" in l)
    return lines[0], hdrs, body.rstrip("\x00")


def _unwrap(msg):
    # The feed sends either the data itself or {"type": ..., "payload": data}.
    if isinstance(msg, dict) and "payload" in msg and "type" in msg:
        return msg["payload"]
    return msg


async def _snapshots(destinations, timeout=45):
    """Subscribe to each destination and return {destination: first message}."""
    import websockets
    got = {}
    async with websockets.connect(f"wss://{HOST}/api/websocket", subprotocols=["v12.stomp", "v11.stomp", "v10.stomp"],
                                  additional_headers={"Origin": f"https://{HOST}", "User-Agent": HDR["User-Agent"]},
                                  max_size=2 ** 25, open_timeout=30) as ws:
        await ws.send(_frame("CONNECT", {"accept-version": "1.2,1.1,1.0", "host": HOST, "heart-beat": "0,0"}))
        ids = {}
        for k, d in enumerate(destinations):
            ids[f"s{k}"] = d
            await ws.send(_frame("SUBSCRIBE", {"id": f"s{k}", "destination": d}))
        end = time.time() + timeout
        while len(got) < len(destinations) and time.time() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(1, end - time.time()))
            except asyncio.TimeoutError:
                break
            p = _parse(raw)
            if not p or p[0] != "MESSAGE":
                continue
            dest = p[1].get("destination") or ids.get(p[1].get("subscription"))
            if dest and dest not in got:
                try:
                    got[dest] = _unwrap(json.loads(p[2]))
                except json.JSONDecodeError:
                    got[dest] = None
    return got


def snapshots(destinations, timeout=45):
    return asyncio.run(_snapshots(destinations, timeout))


def list_sessions():
    """All sessions LoveBridge lists, with status (LIVE, DELAYED, CLOSED, ...)."""
    try:
        s = snapshots(["/miniSessions"], timeout=40).get("/miniSessions")
    except Exception as e:  # feed unreachable: fall back to the archive list
        print("live session list unavailable:", e)
        s = None
    if not isinstance(s, list):
        s = get_json("/api/archive/miniSessions") or []
    return [x for x in s if isinstance(x, dict) and "miniSessionId" in x]


def pair_name(reg):
    return html.unescape(reg.get("name", "")).replace("\xa0", " ")


def fetch_pairs_session(ms):
    """Results of one pairs session.

    ms: the session's entry from list_sessions().
    Returns {"status", "boards": [numbers], "registrations": [...],
             "results": {board: [{"ns", "ew", "score_ns"}]}}"""
    return cached_closed(f"pairs/{ms['miniSessionId']}", ms, lambda: _fetch_pairs_session(ms))


def _fetch_pairs_session(ms):
    mid = ms["miniSessionId"]
    first, bpr, nr = ms.get("firstBoard", 1), ms.get("boardsPerRound", 1), ms.get("numberOfRounds", 1)
    boards = list(range(first, first + bpr * nr))
    status = ms.get("status")
    regs, freqs = None, {}
    if status not in CLOSED:
        dests = [f"/registrations/{mid}"] + [f"/pair-frequencies/{mid}/{b}" for b in boards]
        try:
            snap = snapshots(dests)
        except Exception as e:
            print("live feed failed for", mid, e)
            snap = {}
        r = snap.get(f"/registrations/{mid}")
        regs = r.get("registrations") if isinstance(r, dict) else r
        for b in boards:
            v = snap.get(f"/pair-frequencies/{mid}/{b}")
            if isinstance(v, list):
                freqs[b] = v
    live_boards = len(freqs)
    if not regs:
        regs = get_json(f"/api/archive/registrations/{mid}")
    for b in boards:
        if b not in freqs:
            v = get_json(f"/api/archive/pair-frequencies/{mid}/{b}")
            freqs[b] = v if isinstance(v, list) else []
    results = {b: [{"ns": x["registrations"]["N-S"], "ew": x["registrations"]["E-W"],
                    "score_ns": (x.get("scores") or {}).get("N-S")}
                   for x in freqs[b] if isinstance(x, dict) and x.get("registrations")]
               for b in boards}
    return {"status": status, "boards": boards, "registrations": regs or [], "results": results,
            "source": {"live_feed_boards": live_boards, "archive_boards": len(boards) - live_boards}}
