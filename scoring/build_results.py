"""Build the live results for the SAJUSBC pairs events (U16 and U26W).

Reads each pairs session from LoveBridge, scores every round by the Gotard
method (pairs_scoring.py), applies the adjustments and score corrections that
the directors enter in the "2026 SAJUSBC - Score Adjustments" Google Sheet, works out
the U16 carryover into the final the same way as in 2024, and writes
results-live.json for the event website.

    python scoring/build_results.py [--config scoring/config.json] [--out results-live.json]
    python scoring/build_results.py --list SAJUSBC     # find the event's LoveBridge sessions
"""
import argparse
import csv
import io
import json
import math
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lovebridge as lb  # noqa: E402
import pairs_scoring as ps  # noqa: E402
import teams as tm  # noqa: E402
import boards as bd  # noqa: E402


def r2(x):
    """Round to 2 decimals, halves up, as a spreadsheet does."""
    return math.floor(x * 100 + 0.5 + 1e-9) / 100 if x >= 0 else -math.floor(-x * 100 + 0.5 + 1e-9) / 100


# ---------- directors' sheet ----------
def read_sheet_tab(sheet_id, tab):
    url = (f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet="
           + urllib.parse.quote(tab))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "SAJUSBC results script"}),
                                    timeout=30) as r:
            text = r.read().decode("utf-8")
    except Exception as e:
        print(f"could not read the '{tab}' tab of the adjustments sheet: {e}")
        return None
    if text.lstrip().startswith("<"):
        print(f"the adjustments sheet is not readable by link, so '{tab}' was skipped")
        return None
    rows = list(csv.DictReader(io.StringIO(text)))
    return [r for r in rows if (r.get("Status") or "").strip().lower() == "active"]


def col(row, *names):
    """A row's value under the first of these column names that the sheet has."""
    for n in names:
        if n in row:
            return row[n] or ""
    return ""


def num(x):
    try:
        return float(str(x).replace("+", "").strip())
    except (TypeError, ValueError):
        return None


# ---------- names ----------
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", "", re.sub(r"\(.*?\)", "", s)).split()


def load_pairs(players_file, ev):
    try:
        s = open(players_file, encoding="utf-8").read()
        d = json.JSONDecoder().raw_decode(s[s.index("{", s.index("window.PLAYERS")):])[0]
        return [(g["name"], [m["name"] for m in g["members"]]) for g in d.get(ev, {}).get("groups", [])]
    except Exception:
        return []


def namer(site_pairs):
    full = {frozenset(" ".join(norm(n)) for n in names): pn for pn, names in site_pairs}
    last = {frozenset(norm(n)[-1] for n in names if norm(n)): pn for pn, names in site_pairs}

    def name_of(reg):
        players = [p.get("name", "") for p in reg.get("players", []) if not p.get("bye")]
        k = frozenset(" ".join(norm(n)) for n in players)
        if k in full:
            return full[k]
        k = frozenset(norm(n)[-1] for n in players if norm(n))
        if k in last:
            return last[k]
        return " & ".join(players) or lb.pair_name(reg)
    return name_of


def is_phantom(reg):
    pl = reg.get("players", [])
    return bool(pl) and all(p.get("bye") for p in pl) or bool(re.match(r"^\s*bye", lb.pair_name(reg), re.I))


# ---------- scoring one stage ----------
def in_play(sessions, tournament, hours=6):
    """Is a session of the tournament that started in the last few hours still open?
    The board-by-board data waits until play is over: LoveBridge doesn't release the
    deals of boards in play, and asking for each one held up the scores for 10 minutes."""
    now = datetime.now(timezone.utc)
    for s in sessions:
        if s.get("status") in lb.CLOSED or not tm.in_tournament(s, tournament):
            continue
        try:
            t = datetime.fromisoformat(str(s.get("startDateTime")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if 0 <= (now - t).total_seconds() < hours * 3600:
            return True
    return False


def find_segments(sessions, find, label, title=None):
    """The event's LoveBridge segments, found by name: pairs sessions whose
    tournament name has every word in find["tournament"] and whose event name
    is find["event"] (U16, U26 Women). Earliest segment first. With a title,
    only segments named for that stage ("U16 Qualifier Day 2" for "Qualifier")."""
    words = [w.lower() for w in find.get("tournament", "").split()]
    segs = {}
    for s in sessions:
        t = str(s.get("tournamentName", "")).lower()
        if s.get("type") == "PAIR" and all(w in t for w in words) and \
                str(s.get("eventName", "")).strip().upper() == find.get("event", label).upper() and \
                (not title or title.lower() in str(s.get("segmentName", "")).lower()):
            k = (str(s.get("serverId")), str(s.get("segmentId")))
            segs[k] = min(segs.get(k, (9e9, "")), (s.get("segmentOrder") or 0, s.get("startDateTime") or ""))
    return [{"server": k[0], "segment": k[1]} for k in sorted(segs, key=segs.get)]


def stage_sessions(sessions, stage):
    want = [(str(s.get("server", "usbc")), str(s["segment"])) for s in stage.get("segments", [])]
    order = {w: k for k, w in enumerate(want)}
    mine = [s for s in sessions if (str(s.get("serverId")), str(s.get("segmentId"))) in order and s.get("type") == "PAIR"]
    return sorted(mine, key=lambda s: (order[(str(s["serverId"]), str(s["segmentId"]))], s.get("session", 0), s.get("miniSession", 0)))


def score_stage(ev_label, stage, sessions, name_of, adjustments, corrections, fetch=lb.fetch_pairs_session, info=None):
    rounds = []  # one {pair: result} per round, in order
    for ms in stage_sessions(sessions, stage):
        if info is not None and ms.get("boardsPerRound"):
            info["boards_per_round"] = ms["boardsPerRound"]
        d = fetch(ms)
        regs = {r["registrationId"]: r for r in d["registrations"]}
        names = {rid: name_of(r) for rid, r in regs.items()}
        # A volunteer pair that fills in an odd field: its table is left out of the scoring,
        # and the pair that plays it gets the stage's volunteer_vp for that round (no result if unset)
        vol_keys = {pair_key(v) for v in stage.get("volunteers", [])}
        vols = {rid for rid in regs if pair_key(names[rid]) in vol_keys}
        real = [rid for rid, r in regs.items() if not is_phantom(r) and rid not in vols]
        # A final whose LoveBridge segment still lists every pair of the stage before (the U16 final
        # has all 16 qualifier pairs): only the pairs at a table count, or no round would ever be
        # complete while the session is open
        n_field = (stage.get("carryover") or {}).get("finalists")
        seated = {x[k] for v in d["results"].values() for x in v for k in ("ns", "ew")}
        if n_field and len(real) > n_field and len([rid for rid in real if rid in seated]) >= n_field:
            real = [rid for rid in real if rid in seated]
        finished = d["status"] in lb.CLOSED
        blocks = ps.round_blocks(ms.get("firstBoard", 1), ms.get("boardsPerRound", 1), ms.get("numberOfRounds", 1))
        for boards in blocks:
            rno = len(rounds) + 1
            res = {b: [dict(x) for x in d["results"].get(b, [])] for b in boards}
            for c in corrections:
                if c["stage"] == stage["title"] and c["round"] == rno and c["board"] in res:
                    for x in res[c["board"]]:
                        if pair_key(names.get(x["ns"])) == pair_key(c["ns"]) and \
                                (not c["ew"] or pair_key(names.get(x["ew"])) == pair_key(c["ew"])):
                            x["score_ns"] = c["score"]
            # Boards taken out of a round, to be replaced later: the round is scored on its other
            # boards, on the full round's VP scale, and each result carries a note
            gone = sorted({b for x in stage.get("replaced_boards", []) if x["round"] == rno for b in x["boards"]} & set(boards))
            kept = [b for b in boards if b not in gone]
            for b in gone:
                res[b] = []
            vs = {}  # the pair at the volunteers' table this round: boards played there
            if vols:
                for b in boards:
                    for x in res[b]:
                        if x["ns"] in vols or x["ew"] in vols:
                            o = x["ew"] if x["ns"] in vols else x["ns"]
                            vs[o] = vs.get(o, 0) + (x["score_ns"] is not None)
                    res[b] = [x for x in res[b] if x["ns"] not in vols and x["ew"] not in vols]
            if not any(x["score_ns"] is not None for b in boards for x in res[b]):
                rounds.append({})  # not started: show nothing for it
                continue
            bpr = ms.get("boardsPerRound", len(boards))
            out = ps.score_round(res, kept, len(kept) if gone else bpr, real, finished=finished, scale_boards=bpr)
            if gone:
                span = f"{gone[0]}–{gone[-1]}" if len(gone) > 1 else str(gone[0])
                for v in out.values():
                    v["note"] = f"Boards {span} will be replaced. Scored on {len(kept)} of {bpr} boards until then."
            if vols:
                done = bool(out) and all(v["complete"] for v in out.values())
                for p in {p for p, v in out.items() if v.get("bye")} | {p for p in vs if p in real and p not in out}:
                    vvp = stage.get("volunteer_vp")  # counts from the start of the round, so the standings stay level
                    out[p] = {"vp": vvp if done else None, "imps": 0.0, "complete": done, "played": vs.get(p, 0), "bye": False,
                              "vol": True, "opp": None, "live_vp": None if done else vvp}
            # LoveBridge personal score card for the pair, for the session that holds this round
            card = (f"https://vugraph.lovebridge.com/screen/{ms['serverId']}/{ms['segmentId']}"
                    f"?screen=private-score&registrationId={{}}&session={ms.get('session') or 1}") if ms.get("serverId") and ms.get("segmentId") else None
            rounds.append({names[p]: dict(v, opp=names.get(v["opp"]), card=card.format(p) if card and not v.get("bye") and not v.get("vol") else None)
                           for p, v in out.items() if p in names})
    pairs = sorted({p for r in rounds for p in r})
    known = {pair_key(p): p for p in pairs}
    adj = {}
    for a in adjustments:
        if a["stage"] != stage["title"]:
            continue
        p = known.get(pair_key(a["pair"]))
        if p is None:
            if pairs:
                print(f"adjustment skipped, pair not found in {ev_label} {stage['title']}: {a['pair']}")
            continue
        adj.setdefault((p, a["round"]), []).append(a)
    return rounds, pairs, adj


def pair_key(name):
    return frozenset(" ".join(norm(n)) for n in re.split(r"&| - ", name or "") if norm(n))


def round_cell(res, adjs):
    vp = res.get("vp") if res else None
    extra = sum(a["vp"] or 0 for a in adjs)
    notes = ([res["note"]] if res and res.get("note") else []) + [a["note"] for a in adjs if a["note"]]
    if res and res.get("vol"):  # the round against the volunteer pair: a set number of VPs, or no result
        v = res.get("vp") if res.get("complete") else res.get("live_vp")
        cell = {"vp": None, "vol": True, "played": res.get("played"), "note": "; ".join(notes) or None}
        cell["vp" if res.get("complete") else "live_vp"] = r2(v + extra) if v is not None else None
        return cell
    if res and res.get("complete"):
        return {"vp": r2(vp + extra), "bye": res.get("bye", False) or None, "note": "; ".join(notes) or None,
                "card": res.get("card")}
    if res:
        lv = res.get("live_vp")
        return {"imps": round(res["imps"], 1), "played": res["played"], "note": "; ".join(notes) or None,
                "card": res.get("card"), "live_vp": r2(lv + extra) if lv is not None else None}
    if adjs:
        return {"vp": round(extra, 2) if extra else None, "note": "; ".join(notes) or None}
    return None


def carryover(*args, **kwargs):
    return carryover_detail(*args, **kwargs)[0]


def carryover_detail(qual_rounds, qual_total, finalists, n_pairs, n_qual_rounds, n_final_rounds, max_share, legacy_2024=False, nonq_total=None):
    """U16 carryover, as in the 2024 calculation sheet. Returns the carryover
    and each step of the calculation, for the results page.

    VPs a finalist won against other finalists (in rounds where the opponent
    at its table was another finalist) count double, the totals are scaled so
    the finalists' VPs add up as before, and each finalist carries the
    difference from the lowest finalist, times the share of pairs that
    qualified, capped for the leader at max_share of the qualifier's maximum
    VPs (others scaled with it), times final rounds / qualifier rounds."""
    D = {p: sum((r[p]["vp"] or 0) for r in qual_rounds if p in r and r[p].get("opp") in finalists) for p in finalists}
    C = {p: qual_total[p] for p in finalists}
    E = {p: C[p] - D[p] for p in finalists}
    dt, et = sum(D.values()), sum(E.values())
    # legacy_2024: the 2024 sheet's scaling step counted 3 of each finalist's
    # 4 matches against non-finalists, which made carryovers about 4% smaller.
    et_scale = nonq_total if nonq_total is not None else (et * 0.75 if legacy_2024 else et)
    scale = (dt + et_scale) / (2 * dt + et_scale)
    F = {p: (2 * D[p] + E[p]) * scale for p in finalists}
    low = min(F.values())
    H = {p: (F[p] - low) * len(finalists) / n_pairs for p in finalists}
    top = max(H, key=H.get)
    cap = max_share * n_qual_rounds * 20
    k = 1.0 if H[top] <= cap or H[top] == 0 else cap / H[top]
    carry = {p: H[p] * k * n_final_rounds / n_qual_rounds for p in finalists}
    calc = {"pairs": n_pairs, "finalists": len(finalists), "qual_rounds": n_qual_rounds, "final_rounds": n_final_rounds,
            "scale": round(scale, 4), "cap": r2(cap), "capped": k < 1, "cap_factor": round(k, 4),
            "rows": {p: {"total": r2(C[p]), "vs_q": r2(D[p]), "vs_nq": r2(E[p]), "doubled": r2(2 * D[p] + E[p]), "reweighted": r2(F[p]),
                         "diff": r2(F[p] - low), "share": r2(H[p]), "capped": r2(H[p] * k), "carry": r2(carry[p])} for p in finalists}}
    return carry, calc


def build(config, sessions, fetch=lb.fetch_pairs_session, read_tab=read_sheet_tab, root="."):
    sheet = config.get("overrides_sheet")
    adj_rows = (read_tab(sheet, "Adjustments") or []) if sheet else []
    cor_rows = (read_tab(sheet, "Score corrections") or []) if sheet else []
    out = {"events": {}}
    for ev, evc in config["events"].items():
        label = evc.get("label", ev).upper()
        adjustments = [{"stage": r.get("Stage", "").strip(), "round": int(num(col(r, "Round or segment", "Round")) or 0),
                        "pair": col(r, "Pair or team", "Pair").strip(), "vp": num(r.get("VP adjustment")),
                        "imp": num(r.get("IMP adjustment")),
                        "note": (r.get("Note shown on results page") or "").strip()}
                       for r in adj_rows if (r.get("Event") or "").strip().upper() == label]
        corrections = [{"stage": r.get("Stage", "").strip(), "round": int(num(col(r, "Round or segment", "Round")) or 0),
                        "board": int(num(r.get("Board")) or 0), "ns": col(r, "N/S pair or team", "N/S pair").strip(),
                        "ew": col(r, "E/W pair or team", "E/W pair").strip(), "score": int(num(r.get("Corrected N/S score")) or 0)}
                       for r in cor_rows if (r.get("Event") or "").strip().upper() == label
                       and num(r.get("Corrected N/S score")) is not None]
        if evc.get("type") == "teams":
            site_teams = evc.get("teams") or [g for g, _m in load_pairs(os.path.join(root, config.get("players_file", "players-data.js")), ev)]
            t_fetch = evc.get("_fetch_team") or tm.fetch_team_session
            rr = tm.build_rr(label, evc, sessions, site_teams, adjustments, fetch=t_fetch)
            ko = tm.build_ko(label, evc, sessions, site_teams, adjustments, rr, fetch=t_fetch)
            out["events"][ev] = {"rr": rr, "ko": ko}
            continue
        name_of = namer(load_pairs(os.path.join(root, config.get("players_file", "players-data.js")), ev))
        stages_out, done = [], {}
        found = find_segments(sessions, evc["find"], label) if evc.get("find") else []
        for k, st in enumerate(evc["stages"]):
            if not st.get("segments") and len(evc["stages"]) == 1 and found:
                st = dict(st, segments=found)  # one stage: every segment, in order (for example one per day)
            elif not st.get("segments") and evc.get("find"):
                st = dict(st, segments=find_segments(sessions, evc["find"], label, st["title"]))
            info = {}
            rounds, pairs, adj = score_stage(label, st, sessions, name_of, adjustments, corrections, fetch, info=info)
            n = st["rounds"]
            complete = [k for k, r in enumerate(rounds) if r and all(v.get("complete") for v in r.values())]
            live = [k for k, r in enumerate(rounds) if r and k not in complete]
            totals = {p: sum(((rounds[k].get(p) or {}).get("vp") or 0) for k in complete)
                      + sum(a["vp"] or 0 for (q, _r), l in adj.items() if q == p for a in l) for p in pairs}
            # the round in play counts too, at its running VPs, so the totals move as boards come in
            live_vps = {p: sum(((rounds[k].get(p) or {}).get("live_vp") or 0) for k in live) for p in pairs}
            totals = {p: totals[p] + live_vps[p] for p in pairs}
            carry, calc = None, None
            co = st.get("carryover")
            if co and co["from"] in done and done[co["from"]]["finished"]:
                q = done[co["from"]]
                # Until every finalist has a score in, fill the field from the top of the stage before:
                # the carryover compares the finalists with each other, so it needs all of them
                top = sorted(q["totals"], key=q["totals"].get, reverse=True)
                finalists = list(dict.fromkeys(list(pairs) + top))[:max(co["finalists"], len(pairs))]
                finalists = [p for p in finalists if p in q["totals"]]
                if len(finalists) >= 2:
                    carry, calc = carryover_detail(q["rounds"], q["totals"], finalists, len(q["totals"]),
                                                   co.get("qualifier_matches", q["n"]), n, co["max_share"],
                                                   co.get("legacy_2024", False), co.get("nonq_total"))
                    for p in carry:
                        totals[p] = totals.get(p, 0) + carry[p]
                    pairs = sorted(set(pairs) | set(carry))
            if st.get("dropin_vp") is not None:
                # A pair that joins after the start gets the average result for each
                # completed round played before its first round (U26W drop-ins on Day 2).
                carry = dict(carry or {})
                for p in pairs:
                    first = next((k for k, r in enumerate(rounds) if p in r), None)
                    missed = len([k for k in complete if first is not None and k < first])
                    if missed:
                        carry[p] = carry.get(p, 0) + st["dropin_vp"] * missed
                        totals[p] = totals.get(p, 0) + st["dropin_vp"] * missed
                carry = carry or None
            ranked = sorted(pairs, key=lambda p: -totals.get(p, 0))
            rows, prev, rank = [], None, 0
            for i, p in enumerate(ranked):
                t = r2(totals.get(p, 0))
                if t != prev:
                    rank, prev = i + 1, t
                cells = [round_cell(rounds[k].get(p) if k < len(rounds) else None, adj.get((p, k + 1), []))
                         for k in range(max(n, len(rounds)))]
                rows.append({"pair": p, "rank": rank if complete or carry or live else None,
                             "carryover": r2(carry[p]) if carry and p in carry else None, "rounds": cells, "total": t})
            done[st["title"]] = {"rounds": rounds, "totals": {p: totals[p] - (carry or {}).get(p, 0) - live_vps.get(p, 0) for p in pairs},
                                 "n": n, "finished": len(complete) >= n}
            stages_out.append({"title": st["title"], "rounds": n, "complete_rounds": len(complete),
                               "live_round": (live[0] + 1) if live else None,
                               "boards_per_round": info.get("boards_per_round"), "rows": rows if rounds or carry else []})
            if calc:
                stages_out[-1]["carry_calc"] = calc  # the carryover step by step, for the page
        out["events"][ev] = {"stages": stages_out}
    if config.get("boards") and not in_play(sessions, config["boards"]["tournament"]):
        namers = {evc.get("label", ev).upper(): namer(load_pairs(os.path.join(root, config.get("players_file", "players-data.js")), ev))
                  for ev, evc in config["events"].items() if evc.get("type") != "teams"}

        def pair_name_of(ev, rid, res):
            reg = res["regs"].get(rid) or {}
            return (namers[ev](reg) if ev in namers else None) or lb.pair_name(reg)
        out["boards"] = bd.build_boards(config["boards"], sessions, pair_name_of, **config["boards"].get("_fetch", {}))
    if config.get("camp"):
        out["camp"] = tm.build_camp(config["camp"], sessions, fetch=config["camp"].get("_fetch_team") or tm.fetch_team_session)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"))
    ap.add_argument("--out", default="results-live.json")
    ap.add_argument("--boards-out", help="write the board-by-board data here instead of into --out, "
                    "so the file the page checks often stays small")
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    help="website folder (for players-data.js)")
    ap.add_argument("--list", metavar="TEXT", help="list LoveBridge sessions whose names contain TEXT")
    a = ap.parse_args()
    sessions = lb.list_sessions()
    if a.list:
        for s in sessions:
            blob = " ".join(str(s.get(k, "")) for k in ("tournamentName", "eventName", "segmentName", "name"))
            if a.list.lower() in blob.lower():
                print(s["miniSessionId"], s.get("status"), s.get("type"), "|", blob)
        return
    config = json.load(open(a.config))
    data = build(config, sessions, root=a.root)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def load(path):
        try:
            return json.load(open(path)) if path and os.path.exists(path) else {}
        except Exception:
            return {}
    if a.boards_out and "boards" in data:  # left as it was while play is on
        bdata = {"boards": data.pop("boards", None)}
        old = load(a.boards_out)
        bdata["updated"] = old.get("updated") if old.get("boards") == bdata["boards"] else now
        with open(a.boards_out, "w") as f:
            json.dump(bdata, f, separators=(",", ":"))
    old = load(a.out)
    same = old.get("events") == data["events"] and old.get("boards") == data.get("boards") and old.get("camp") == data.get("camp")
    data["updated"] = old.get("updated") if same else now
    with open(a.out, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    for ev, e in data["events"].items():
        if "rr" in e:
            print(ev, "round robin matches:", len((e["rr"] or {}).get("matches", [])),
                  "knockout matches:", sum(len(k["matches"]) for k in e["ko"]))
            continue
        for st in e["stages"]:
            print(ev, st["title"], "complete rounds:", st["complete_rounds"], "live round:", st["live_round"],
                  "pairs:", len(st["rows"]))


if __name__ == "__main__":
    main()
