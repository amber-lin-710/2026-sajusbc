"""Board-by-board view across events, from LoveBridge.

For each deal played at the championships, every table that played it, in
every event: contract, declarer, lead, tricks, N/S score and cross-IMPs
against all the other tables. Events that play the same boards at the same
time (the U26 and U21 knockouts, the U26W and U16 pairs) are matched by the
deal itself, so their board numbers don't have to line up.

A deal is shown only once every table in every event that plays it has
finished it, so it can't reach a table that is still to play it.
"""
import hashlib
import json
import os
import time

import lovebridge as lb
import pairs_scoring as ps
import teams as tm

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
SEAT = {"NORTH": "N", "EAST": "E", "SOUTH": "S", "WEST": "W"}
STRAIN = {"NT": "N", "SPADE": "S", "HEART": "H", "DIAMOND": "D", "CLUB": "C"}


# ---------- reading LoveBridge ----------
def _cached(key, fn, keep, max_age=None):
    """fn() once per key for finished sessions (kept on disk between runs; read
    again once the copy is max_age seconds old, if max_age is given)."""
    path = os.path.join(CACHE, hashlib.sha1(key.encode()).hexdigest() + ".json")
    if keep and os.path.exists(path) and (max_age is None or time.time() - os.path.getmtime(path) < max_age):
        try:
            return json.load(open(path))
        except Exception:
            pass
    v = fn()
    if keep and v:
        os.makedirs(CACHE, exist_ok=True)
        json.dump(v, open(path, "w"))
    return v


def session_boards(ms):
    first, bpr, nr = ms.get("firstBoard", 1), ms.get("boardsPerRound", 1), ms.get("numberOfRounds", 1)
    return list(range(first, first + bpr * nr))


def fetch_deals(ms):
    """{board: deal} for one session: hands, dealer, vulnerability, par and double dummy."""
    mid, closed = ms["miniSessionId"], ms.get("status") in lb.CLOSED
    out = {}
    for b in session_boards(ms):
        d = _cached(f"deal/{mid}/{b}", lambda: lb.get_json(f"/api/archive/board/{mid}/{b}"), keep=True)
        if isinstance(d, dict) and d.get("hands"):
            out[b] = d
    if len(out) < len(session_boards(ms)) and not closed:
        # Still in play: try the live feed's board list (deals may not be in the archive yet).
        try:
            snap = lb.snapshots([f"/boards/{mid}"], timeout=30).get(f"/boards/{mid}")
        except Exception:
            snap = None
        for d in snap if isinstance(snap, list) else []:
            if isinstance(d, dict) and d.get("boardNumber") not in out and (d.get("hands") or d.get("optimumScores")):
                out[d["boardNumber"]] = d
    return out


def fetch_results(ms):
    """{"names": {id: name}, "phantom": set, "players": {playerId: team id}, "freqs": {board: [...]}}"""
    mid, closed = ms["miniSessionId"], ms.get("status") in lb.CLOSED
    team = ms.get("type") == "TEAM"

    def get():
        regs = lb.get_json(f"/api/archive/{'teams' if team else 'registrations'}/{mid}") or []
        if isinstance(regs, dict):
            regs = regs.get("registrations") or regs.get("teams") or []
        freqs = {}
        kind = "team-frequencies" if team else "pair-frequencies"
        if not closed:
            try:
                snap = lb.snapshots([f"/{kind}/{mid}/{b}" for b in session_boards(ms)])
            except Exception as e:
                print("live feed failed for", mid, e)
                snap = {}
            for b in session_boards(ms):
                v = snap.get(f"/{kind}/{mid}/{b}")
                if isinstance(v, list):
                    freqs[str(b)] = v
        for b in session_boards(ms):
            if str(b) not in freqs:
                v = lb.get_json(f"/api/archive/{kind}/{mid}/{b}")
                freqs[str(b)] = v if isinstance(v, list) else []
        return {"regs": regs, "freqs": freqs}

    raw = _cached(f"results/{mid}", get, keep=closed, max_age=lb.CLOSED_MAX_AGE)
    regs = [r for r in raw["regs"] if isinstance(r, dict) and "registrationId" in r]
    names = {r["registrationId"]: lb.pair_name(r) for r in regs}
    phantom = {r["registrationId"] for r in regs if is_phantom(r)}
    players = {p.get("playerId"): r["registrationId"] for r in regs for p in r.get("players", []) if p.get("playerId")}
    return {"names": names, "phantom": phantom, "players": players, "regs": {r["registrationId"]: r for r in regs},
            "freqs": {int(b): v for b, v in raw["freqs"].items()}}


def is_phantom(reg):
    pl = reg.get("players", [])
    return bool(pl) and all(p.get("bye") for p in pl) or lb.pair_name(reg).strip().lower().startswith("bye")


# ---------- shaping ----------
def deal_key(d):
    """Same deal, same key: the four hands (or, failing those, par and double dummy)."""
    if d.get("hands"):
        h = d["hands"]
        return "h:" + "|".join(".".join(h.get(s, [])) for s in ("NORTH", "EAST", "SOUTH", "WEST"))
    o = d.get("optimumScores") or {}
    if o.get("maxTricks"):
        return "d:" + json.dumps([d.get("dealer"), d.get("vulnerability"), o.get("score"), o.get("maxTricks")], sort_keys=True)
    return None


def deal_out(d):
    o = d.get("optimumScores") or {}
    dd = {SEAT[s]: {STRAIN[k]: v for k, v in t.items() if k in STRAIN} for s, t in (o.get("maxTricks") or {}).items() if s in SEAT}
    return {"dealer": SEAT.get(d.get("dealer"), d.get("dealer")), "vul": d.get("vulnerability"),
            "par": o.get("score"), "dd": dd or None,
            "hands": {SEAT[s]: v for s, v in (d.get("hands") or {}).items() if s in SEAT} or None}


def tricks(contract, result):
    try:
        return int(contract[0]) + 6 + int(result)
    except (TypeError, ValueError, IndexError):
        return None


def score_of(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def event_of(ms, team_name=""):
    """U16, U26W, U26 or U21: from the session's names, or a team's "(U26)" suffix in shared sessions."""
    import re
    m = re.search(r"\((U\d+\w*)\)\s*$", team_name or "")
    if m:
        return m.group(1).upper()
    for k in ("eventName", "segmentName", "name"):
        m = re.search(r"(?<![A-Za-z0-9])(U\d+W?)(?![A-Za-z0-9])", str(ms.get(k, "")), re.I)
        if m:
            return m.group(1).upper()
    return ""


def instance_rows(ms, b, res, pair_name_of):
    """(finished, rows) for one board of one session."""
    team = ms.get("type") == "TEAM"
    first, bpr = ms.get("firstBoard", 1), ms.get("boardsPerRound", 1) or 1
    rnd = (b - first) // bpr + (ms.get("firstRound") or 1)
    url = f"https://vugraph.lovebridge.com/screen/{ms['miniSessionId']}"
    rows, finished = [], ms.get("status") in lb.CLOSED
    entries = res["freqs"].get(b, [])
    pending = 0
    for f in entries:
        reg = f.get("registrations") or {}
        if team:
            h, v = reg.get("HOME"), reg.get("VISITING")
            if h in res["phantom"] or v in res["phantom"]:
                continue
            hn, vn = res["names"].get(h, ""), res["names"].get(v, "")
            ev = event_of(ms, hn) or event_of(ms, vn)
            for room, key, nsk in (("Open", "openResult", "openNs"), ("Closed", "closedResult", "closedNs")):
                r = f.get(key)
                if not r or score_of(r.get("score")) is None:
                    pending += 1
                    continue
                ns_ids = f.get(nsk) or []
                ns_team = next((res["players"][p] for p in ns_ids if p in res["players"]), None)
                if ns_team is None:  # usual seating: home N/S in the open room
                    ns_team = h if room == "Open" else v
                ns, ew = (hn, vn) if ns_team == h else (vn, hn)
                rows.append({"ev": ev, "round": rnd, "board": b, "room": room,
                             "ns": tm.base_name(ns), "ew": tm.base_name(ew),
                             "contract": r.get("contract"), "by": r.get("decl"), "lead": r.get("lead"),
                             "tricks": tricks(r.get("contract"), r.get("result")), "score": score_of(r.get("score")), "url": url})
        else:
            ns, ew = reg.get("N-S"), reg.get("E-W")
            if ns in res["phantom"] or ew in res["phantom"]:
                continue
            s = score_of((f.get("scores") or {}).get("N-S"))
            if s is None:
                pending += 1
                continue
            ev = event_of(ms)
            rows.append({"ev": ev, "round": rnd, "board": b, "ns": pair_name_of(ev, ns, res), "ew": pair_name_of(ev, ew, res),
                         "contract": f.get("contract"), "by": f.get("declarer"), "lead": f.get("lead"),
                         "tricks": tricks(f.get("contract"), f.get("result")), "score": s, "url": url})
    if not finished:
        # Every table has a score in: each pair (or both rooms of each match) that isn't a bye.
        real = [i for i in res["names"] if i not in res["phantom"]]
        expected = (len(real) // 2) * (2 if team else 1)
        finished = bool(rows) and pending == 0 and len(rows) >= expected
    return finished, rows


def cross_imps(rows):
    scores = [r["score"] for r in rows]
    for r in rows:
        others = [s for s in scores if s is not None]
        others.remove(r["score"])
        r["ximp"] = round(sum((1 if r["score"] - s >= 0 else -1) * ps.imps(abs(r["score"] - s)) for s in others) / len(others), 2) if others else None


def build_boards(cfg, sessions, pair_name_of=None, fetch_results=fetch_results, fetch_deals=fetch_deals):
    """{"days": [{"day", "deals": [{"n", "dealer", "vul", "par", "dd", "hands", "rows": [...]}]}]}"""
    pair_name_of = pair_name_of or (lambda ev, rid, res: res["names"].get(rid, ""))
    skip = [w.lower() for w in cfg.get("skip_events", [])]  # events left off the board-by-board page
    mine = [s for s in sessions if s.get("type") in ("PAIR", "TEAM") and tm.in_tournament(s, cfg["tournament"])
            and not any(w in str(s.get("eventName", "")).lower() for w in skip)]
    groups, unknown, blocked = {}, [], set()
    for ms in mine:
        day = tm.session_day(ms)
        if not day:
            continue
        deals = fetch_deals(ms)
        res = fetch_results(ms)
        for b in session_boards(ms):
            d = deals.get(b)
            fin, rows = instance_rows(ms, b, res, pair_name_of)
            key = deal_key(d) if d else None
            if key is None:
                # Deal not readable yet, so it can't be matched to the other events' boards:
                # while it is still in play, hold back every deal from that day.
                if not fin:
                    blocked.add(day)
                unknown.append((day, b, fin, rows))
                continue
            g = groups.setdefault(key, {"day": day, "deal": deal_out(d), "n": b, "rows": [], "finished": True, "numbers": set(),
                                        "first": (ms.get("startDateTime") or "", ms["miniSessionId"], b), "ms": ms})
            g["day"] = min(g["day"], day)
            first = (ms.get("startDateTime") or "", ms["miniSessionId"], b)
            if first < g["first"]:  # numbered as in the session that played it first
                g.update(first=first, n=b, ms=ms)
            g["numbers"].add((day, b))
            g["finished"] = g["finished"] and fin
            g["rows"] += rows
    for day, b, fin, rows in unknown:  # attach to the same-numbered deal that day, if there is one
        g = next((g for g in groups.values() if (day, b) in g["numbers"]), None)
        if g:
            g["rows"] += rows
            g["finished"] = g["finished"] and fin
    days = {}
    for g in groups.values():
        if not g["finished"] or g["day"] in blocked or not g["rows"]:
            continue
        rows = sorted(g["rows"], key=lambda r: (-r["score"], r["ev"], r["round"], r.get("room", "")))
        cross_imps(rows)
        days.setdefault(g["day"], []).append(dict(g["deal"], n=g["n"], rows=rows, _first=g["first"], _ms=g["ms"],
                                                  events=sorted({r["ev"] for r in rows if r["ev"]})))
    out = []
    for day in sorted(days):
        deals = sorted(days[day], key=lambda d: d["_first"])
        sets = []
        for i, d in enumerate(deals):
            ms = d.pop("_ms")
            d.pop("_first")
            d["id"] = i + 1
            sid = ms["miniSessionId"]
            if not sets or sets[-1]["sid"] != sid:
                sets.append({"sid": sid, "start": ms.get("startDateTime"), "events": [], "ids": []})
            sets[-1]["ids"].append(d["id"])
            sets[-1]["events"] = sorted(set(sets[-1]["events"]) | set(d["events"]))
        out.append({"day": day, "sets": sets, "deals": deals})
    return {"days": out}
