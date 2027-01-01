"""Team events (U26 and U21) and the camp practice matches, from LoveBridge.

Round robin: each match's IMPs and VPs come from LoveBridge's match results
(its VPs follow the USBF scale, which in 2024 matched every published VP).
Knockouts: segment scores are added up from LoveBridge's board-by-board IMPs.
The directors' sheet adds VP penalties (round robin) and IMP penalties
(knockout segments), each with a note for the results page.
"""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import lovebridge as lb
import pairs_scoring as ps

PT = ZoneInfo("America/Los_Angeles")


def fetch_team_session(ms, need_boards=False):
    """{"status", "teams": {id: name}, "phantom": set of ids, "tables": {round: [...]},
    "freqs": {board: [...]}} for one team session (finished sessions come from the disk cache)."""
    return lb.cached_closed(f"team/{ms['miniSessionId']}/{int(bool(need_boards))}", ms,
                            lambda: _fetch_team_session(ms, need_boards))


def _fetch_team_session(ms, need_boards=False):
    mid = ms["miniSessionId"]
    first, bpr, nr = ms.get("firstBoard", 1), ms.get("boardsPerRound", 1), ms.get("numberOfRounds", 1)
    fr = ms.get("firstRound", 1) or 1
    rounds = list(range(fr, fr + nr))
    boards = list(range(first, first + bpr * nr)) if need_boards else []
    status = ms.get("status")
    teams = lb.get_json(f"/api/archive/teams/{mid}") or []
    tables, freqs = {}, {}
    if status not in lb.CLOSED:
        dests = [f"/tables/{mid}/{r}" for r in rounds] + [f"/team-frequencies/{mid}/{b}" for b in boards]
        try:
            snap = lb.snapshots(dests)
        except Exception as e:
            print("live feed failed for", mid, e)
            snap = {}
        for r in rounds:
            v = snap.get(f"/tables/{mid}/{r}")
            if isinstance(v, list):
                tables[r] = v
        for b in boards:
            v = snap.get(f"/team-frequencies/{mid}/{b}")
            if isinstance(v, list):
                freqs[b] = v
    for r in rounds:
        if r not in tables:
            tables[r] = lb.get_json(f"/api/archive/tables/{mid}/{r}") or []
    for b in boards:
        if b not in freqs:
            freqs[b] = lb.get_json(f"/api/archive/team-frequencies/{mid}/{b}") or []
    names = {t["registrationId"]: lb.pair_name(t) for t in teams if isinstance(t, dict)}
    phantom = {t["registrationId"] for t in teams if isinstance(t, dict) and
               (all(p.get("bye") for p in t.get("players", [])) and t.get("players") or re.match(r"^\s*bye\b", names.get(t["registrationId"], ""), re.I))}
    return {"status": status, "teams": names, "phantom": phantom, "rounds": rounds, "tables": tables,
            "freqs": freqs, "boards": boards}


def label_re(label):
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(label)}(?![A-Za-z0-9])", re.I)


def in_tournament(s, words):
    t = str(s.get("tournamentName", "")).lower()
    return all(w.lower() in t for w in words.split())


def base_name(n):
    return re.sub(r"\s*\((U\d+\w*)\)\s*$", "", n or "").strip()


def team_namer(site_teams, label):
    by = {t.lower(): t for t in site_teams}

    def name_of(n):
        m = re.search(r"\((U\d+\w*)\)\s*$", n or "")
        if m and m.group(1).upper() != label.upper():
            return None  # another event's team in a shared session
        b = base_name(n)
        return by.get(b.lower(), b)
    return name_of


def session_day(ms):
    t = ms.get("startDateTime") or ms.get("realStartDateTime")
    if not t:
        return None
    return datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(PT).date().isoformat()


def r2(x):
    import math
    return math.floor(x * 100 + 0.5 + 1e-9) / 100 if x >= 0 else -math.floor(-x * 100 + 0.5 + 1e-9) / 100


# ---------- round robin ----------
def build_rr(label, cfg, sessions, site_teams, adjustments, fetch=fetch_team_session):
    rx = label_re(label)
    mine = [s for s in sessions if s.get("type") == "TEAM" and s.get("arrangeType") != "KNOCK_OUT"
            and in_tournament(s, cfg["tournament"])
            and any(rx.search(str(s.get(k, ""))) for k in ("eventName", "segmentName", "name"))]
    mine.sort(key=lambda s: (s.get("startDateTime") or "", s.get("session", 0)))
    name_of = team_namer(site_teams, label)
    matches, byes, number, links = [], [], 0, []
    for ms in mine:
        d = fetch(ms)
        finished = d["status"] in lb.CLOSED
        links.append({"label": ms.get("name") or ms.get("segmentName"), "url": vugraph_url(ms)})
        for r in d["rounds"]:
            number += 1
            for t in d["tables"].get(r, []):
                h, v = t.get("home"), t.get("visiting")
                if h in d["phantom"] or v in d["phantom"]:
                    real = v if h in d["phantom"] else h
                    vp = t.get("vpHome") if real == h else t.get("vpVisiting")
                    byes.append({"round": number, "team": name_of(d["teams"].get(real, "")),
                                 "vp": vp if vp is not None else cfg.get("bye_vp", 10.0)})
                    continue
                a, b = name_of(d["teams"].get(h, "")), name_of(d["teams"].get(v, ""))
                if not a or not b:
                    continue
                n = t.get("boardCount") or ms.get("boardsPerRound")
                done = finished or (t.get("openPlayed") == n and t.get("closedPlayed") == n)
                ih, iv = t.get("impHome"), t.get("impVisiting")
                played = min(t.get("openPlayed") or 0, t.get("closedPlayed") or 0)
                if ih is None and not done:
                    continue
                m = {"round": number, "a": a, "b": b, "imps": [ih, iv], "boards": n, "played": played,
                     "complete": bool(done)}
                if done:
                    m["vp"] = [r2(t.get("vpHome") or 0), r2(t.get("vpVisiting") or 0)]
                elif played:
                    # Preliminary VPs from the IMPs so far, on the match's VP scale
                    h = ps.vp((ih or 0) - (iv or 0), n)
                    m["vp"], m["prelim"] = [h, r2(20 - h)], True
                if t.get("impAdjustHome") or t.get("impAdjustVisiting"):
                    m["lb_adjust"] = [t.get("impAdjustHome"), t.get("impAdjustVisiting")]
                matches.append(m)
    # Scores entered by hand in config.json ("manual_rr": round -> [home, visiting, home IMPs, visiting IMPs]),
    # for rounds LoveBridge could not score. They replace whatever LoveBridge has for that match.
    for rnd, rows in (cfg.get("manual_rr") or {}).items():
        for h, v, ih, iv in rows:
            a, b = name_of(h) or h, name_of(v) or v
            m = next((x for x in matches if x["round"] == int(rnd) and {x["a"], x["b"]} == {a, b}), None)
            if m is None:
                n = next((x["boards"] for x in matches if x["round"] == int(rnd) and x.get("boards")), None) or next((x["boards"] for x in matches if x.get("boards")), None) or cfg.get("rr_boards", 10)
                m = {"round": int(rnd), "a": a, "b": b, "boards": n}
                matches.append(m)
            if m["a"] != a:
                ih, iv = iv, ih
            n = m["boards"]
            vh = ps.vp(ih - iv, n)
            m.update({"imps": [ih, iv], "played": n, "complete": True, "vp": [vh, r2(20 - vh)], "manual": True})
            m.pop("prelim", None)
    if not matches and not byes:
        return None
    # directors' VP adjustments, by match number and team
    notes = []
    for a in adjustments:
        if a["stage"].lower() != "round robin":
            continue
        team = next((t for t in site_teams if t.lower() == a["pair"].lower()), a["pair"])
        m = next((x for x in matches if x["round"] == a["round"] and team in (x["a"], x["b"])), None)
        if m is None:
            print(f"adjustment skipped, no {label} round robin match {a['round']} for {a['pair']}")
            continue
        side = 0 if m["a"] == team else 1
        m.setdefault("adj", [0, 0])[side] += a["vp"] or 0
        if a["note"]:
            m.setdefault("notes", [[], []])[side].append(a["note"])
            notes.append(f"Match {a['round']}, {team}: {a['note']}")
    totals = {}
    for m in matches:
        for side, team in enumerate((m["a"], m["b"])):
            totals.setdefault(team, 0.0)
            if m.get("vp"):
                totals[team] += m["vp"][side]
            totals[team] += (m.get("adj") or [0, 0])[side]
    # A bye counts once its round has started (some board scored), not before
    started = max([m["round"] for m in matches if m.get("complete") or m.get("played")] or [0])
    for y in byes:
        y["counted"] = y["round"] <= started
        if y["counted"]:
            totals[y["team"]] = totals.get(y["team"], 0.0) + (y["vp"] or 0)
    order = sorted(totals, key=lambda t: -totals[t])
    standings, prev, rank = [], None, 0
    for i, t in enumerate(order):
        v = r2(totals[t])
        if v != prev:
            rank, prev = i + 1, v
        standings.append({"team": t, "total": v, "rank": rank})
    complete = bool(mine) and all(m.get("complete") for m in matches)
    return {"matches": matches, "byes": byes, "prelim": any(m.get("prelim") for m in matches), "standings": standings, "notes": notes, "complete": complete,
            "rounds": number, "links": links}


def vugraph_url(ms):
    return f"https://vugraph.lovebridge.com/screen/{ms['serverId']}/{ms['segmentId']}"


# ---------- knockouts ----------
def build_ko(label, cfg, sessions, site_teams, adjustments, rr, fetch=fetch_team_session):
    mine = [s for s in sessions if s.get("type") == "TEAM" and s.get("arrangeType") == "KNOCK_OUT"
            and in_tournament(s, cfg["tournament"])]
    mine.sort(key=lambda s: (s.get("startDateTime") or "", s.get("session", 0)))
    name_of = team_namer(site_teams, label)
    site = {t.lower() for t in site_teams}
    raw = {}  # (frozenset teams, day) -> match
    for ms in mine:
        d = fetch(ms, need_boards=True)
        day = session_day(ms)
        bpr = ms.get("boardsPerRound") or 15
        first = ms.get("firstBoard", 1)
        seg0 = ((ms.get("firstRound") or 1) - 1)  # segment number within the match before this session
        tabs, cards = {}, {}
        for b in d["boards"]:
            for f in d["freqs"].get(b, []):
                reg = f.get("registrations") or {}
                h, v = reg.get("HOME"), reg.get("VISITING")
                a, c = name_of(d["teams"].get(h, "")), name_of(d["teams"].get(v, ""))
                if not a or not c or (site and (a.lower() not in site or c.lower() not in site)):
                    continue
                k = (b - first) // bpr
                t = tabs.setdefault((a, c), {})
                seg = t.setdefault(seg0 + k, [0, 0, 0])
                calc = f.get("calculatedTableId")
                if calc is not None:  # LoveBridge score card for this match and segment
                    cards.setdefault((a, c), {})[seg0 + k] = (
                        f"{vugraph_url(ms)}?screen=score-card&calcTableId={calc}&round={f.get('round') or seg0 + k + 1}")
                if not (f.get("openResult") and f.get("closedResult")):
                    continue  # board not finished in both rooms yet
                # A director's cross-IMP ruling comes as +x to one team and -x to the other
                # (e.g. 6.44 / -6.44); only the positive side counts, as on LoveBridge's score card
                seg[0] += max(f.get("homeImp") or 0, 0)
                seg[1] += max(f.get("visitingImp") or 0, 0)
                seg[2] += 1
        for (a, c), segs in tabs.items():
            key = frozenset((a, c))
            m = raw.get(key)
            if m is None or (m["done"] and day and m["days"] and day > max(m["days"])):
                m = raw[key] = {"teamA": a, "teamB": c, "segs": {}, "cards": {}, "days": [], "done": False, "bpr": bpr}
            flip = m["teamA"] != a
            for s, (x, y, n) in segs.items():
                m["segs"][s] = [y, x, n] if flip else [x, y, n]
            m["cards"].update(cards.get((a, c), {}))
            if day and day not in m["days"]:
                m["days"].append(day)
    # place each match in a stage: USA1 while both teams are still unbeaten in USA1
    usa1 = set()
    if rr and rr.get("standings"):
        usa1 = {s["team"] for s in rr["standings"][:cfg.get("usa1_teams", 4)]}
    stages = {}
    for m in sorted(raw.values(), key=lambda m: min(m["days"]) if m["days"] else ""):
        day = min(m["days"]) if m["days"] else None
        bracket = "USA1" if {m["teamA"], m["teamB"]} <= usa1 else "USA2"
        st = next((s for s in cfg["ko_stages"] if s["bracket"] == bracket and day in s["days"]), None) or \
            next((s for s in cfg["ko_stages"] if day in s["days"]), None)
        name = st["name"] if st else f"Knockout {day or ''}".strip()
        boards = st["boards"] if st else len(m["segs"]) * m["bpr"]
        nseg = max(boards // m["bpr"], max(m["segs"]) + 1 if m["segs"] else 1)
        segments, live, live_done = [], None, None
        for s in range(nseg):
            x = m["segs"].get(s)
            if not x or x[2] == 0:
                segments.append([None, None])
            else:
                segments.append([x[0], x[1]])
                if x[2] < m["bpr"]:
                    live, live_done = s + 1, x[2]
        pen, notes = [0.0, 0.0], []
        for a in adjustments:
            if a["stage"].lower() != name.lower():
                continue
            for side, t in enumerate((m["teamA"], m["teamB"])):
                if t.lower() == a["pair"].lower():
                    pen[side] += a.get("imp") or 0
                    if a["note"]:
                        notes.append(f"{t}: {a['note']}")
        played = [g for g in segments if g[0] is not None]
        tot = [sum(g[0] for g in played) + pen[0], sum(g[1] for g in played) + pen[1]]
        finished = len(played) == nseg and live is None
        winner = (m["teamA"] if tot[0] > tot[1] else m["teamB"] if tot[1] > tot[0] else None) if finished else None
        # a team that withdrew mid-match (config "withdrawals": [{"stage", "team"}]): the other team wins
        wd = next((w["team"] for w in cfg.get("withdrawals", []) if w["stage"].lower() == name.lower() and w["team"] in (m["teamA"], m["teamB"])), None)
        if wd and not finished:
            finished, winner, live, live_done = True, (m["teamB"] if wd == m["teamA"] else m["teamA"]), None, None
            notes.append(f"{wd} withdrew after Q{len(played)}.")
        if finished and bracket == "USA1" and winner:
            usa1.discard(m["teamB"] if winner == m["teamA"] else m["teamA"])
        stg = stages.setdefault(name, {"stage": name, "boards": boards, "matches": [], "notes": []})
        stg["matches"].append({"teamA": m["teamA"], "teamB": m["teamB"], "segments": segments,
                               "totalA": r2(tot[0]), "totalB": r2(tot[1]), "winner": winner,
                               "penaltyA": pen[0] or None, "penaltyB": pen[1] or None, "live_segment": live,
                               "boards_done": live_done, "segment_boards": m["bpr"],
                               "cards": [m["cards"].get(s) for s in range(nseg)]})
        stg["notes"] += notes
    order = [s["name"] for s in cfg["ko_stages"]]
    return sorted(stages.values(), key=lambda s: order.index(s["stage"]) if s["stage"] in order else 99)


# ---------- camp practice matches ----------
def build_camp(cfg, sessions, fetch=fetch_team_session):
    mine = [s for s in sessions if s.get("type") == "TEAM" and in_tournament(s, cfg["tournament"])]
    mine.sort(key=lambda s: (s.get("startDateTime") or "", s.get("session", 0)))
    out = []
    for ms in mine:
        d = fetch(ms)
        finished = d["status"] in lb.CLOSED
        matches = []
        for r in d["rounds"]:
            for t in d["tables"].get(r, []):
                h, v = t.get("home"), t.get("visiting")
                if h in d["phantom"] or v in d["phantom"]:
                    continue
                n = t.get("boardCount") or ms.get("boardsPerRound")
                done = finished or (t.get("openPlayed") == n and t.get("closedPlayed") == n)
                if t.get("impHome") is None and not done:
                    continue
                matches.append({"a": d["teams"].get(h, ""), "b": d["teams"].get(v, ""),
                                "imps": [t.get("impHome"), t.get("impVisiting")],
                                "vp": [r2(t.get("vpHome") or 0), r2(t.get("vpVisiting") or 0)] if done else None,
                                "boards": n, "played": min(t.get("openPlayed") or 0, t.get("closedPlayed") or 0),
                                "complete": bool(done), "table": t.get("calcTableId"), "round": r})
        title = " ".join(x for x in [ms.get("eventName"), ms.get("segmentName") if ms.get("segmentName") != ms.get("eventName") else None] if x)
        out.append({"title": title or ms.get("name"), "day": session_day(ms), "status": d["status"],
                    "url": vugraph_url(ms), "matches": matches})
    return out
