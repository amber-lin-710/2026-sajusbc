"""Put a pairs round on the results page from board results entered by hand,
ahead of LoveBridge's 30-minute delay.

    python scoring/manual_round.py u16 Qualifier 15 results.csv [more.csv ...]
    python scoring/manual_round.py --clear

The CSV has a header row with Board, NS players, EW players and NS score, then
one row per table and board (players as "First Last / First Last"). The round
is scored the same way as the live results (build_results.py), with these
scores filling in the boards LoveBridge doesn't show yet. Where LoveBridge
already has a score, LoveBridge's is used. The result goes into MANUAL_ROUND in
index.html: the page shows it until the live feed has as many boards of the
round for every pair, then goes back to the feed. When the round finishes a
stage, the next stage's carryover goes on the page too, until the feed has it.
Commit and push index.html
afterwards (with a new build stamp).
"""
import argparse
import copy
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import lovebridge as lb  # noqa: E402
import pairs_scoring as ps  # noqa: E402
import build_results as br  # noqa: E402

PAGE = os.path.join(ROOT, "index.html")
LINE = re.compile(r"^const MANUAL_ROUND = (.*);$", re.M)


def read_scores(paths):
    rows, seen = [], {}
    for path in paths:
        lines = open(path, encoding="utf-8-sig", errors="replace").read().splitlines()
        head = next((k for k, l in enumerate(lines) if l.lower().startswith("board,")), None)
        if head is None:
            sys.exit(f"{path}: no header row starting with Board")
        for r in csv.DictReader(lines[head:]):
            if not (r.get("Board") or "").strip().isdigit():
                continue
            m = {"board": int(r["Board"]), "ns": r["NS players"].replace("/", "&"), "ew": r["EW players"].replace("/", "&"),
                 "score": int(float(r["NS score"]))}
            k = (m["board"], br.pair_key(m["ns"]))
            if k in seen and seen[k] != m["score"]:
                sys.exit(f"board {m['board']}, {m['ns']}: two different scores ({seen[k]} and {m['score']})")
            if k not in seen:
                seen[k] = m["score"]
                rows.append(m)
    return rows


def page_data():
    found = LINE.findall(open(PAGE, encoding="utf-8").read())
    if len(found) != 1:
        sys.exit("index.html should have one 'const MANUAL_ROUND = ...;' line")
    return json.loads(found[0])


def write_page(data):
    s = open(PAGE, encoding="utf-8").read()
    line = "const MANUAL_ROUND = " + json.dumps(data, separators=(",", ":"), ensure_ascii=False) + ";"
    open(PAGE, "w", encoding="utf-8").write(LINE.sub(lambda m: line, s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("event", nargs="?")
    ap.add_argument("stage", nargs="?")
    ap.add_argument("round", nargs="?", type=int)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--clear", action="store_true", help="take hand-entered rounds off the page")
    ap.add_argument("--dry-run", action="store_true", help="print the scores without changing index.html")
    a = ap.parse_args()
    if a.clear:
        write_page({})
        return
    if not (a.event and a.stage and a.round and a.files):
        ap.error("give the event, stage, round and at least one CSV file")
    config = json.load(open(os.path.join(HERE, "config.json")))
    ev = a.event.lower()
    evc = config["events"][ev]
    label = evc.get("label", ev).upper()
    manual = read_scores(a.files)
    sessions = lb.list_sessions()
    st = next(s for s in evc["stages"] if s["title"].lower() == a.stage.lower())
    if not st.get("segments"):
        st = dict(st, segments=br.find_segments(sessions, evc["find"], label, None if len(evc["stages"]) == 1 else st["title"]))

    # the LoveBridge session that holds the round, and the round's boards in it
    before, target, boards = 0, None, []
    for ms in br.stage_sessions(sessions, st):
        nr = ms.get("numberOfRounds", 1)
        if before < a.round <= before + nr:
            target = ms
            boards = ps.round_blocks(ms.get("firstBoard", 1), ms.get("boardsPerRound", 1), nr)[a.round - before - 1]
            break
        before += nr
    if target is None:
        sys.exit(f"round {a.round} is not in any {label} {st['title']} session on LoveBridge")
    bad = sorted({m["board"] for m in manual} - set(boards))
    if bad:
        sys.exit(f"boards {bad} are not in round {a.round}: it is boards {boards[0]}-{boards[-1]} of {target.get('name')}")

    name_of = br.namer(br.load_pairs(os.path.join(ROOT, config.get("players_file", "players-data.js")), ev))
    cache, tabs, log = {}, {}, {"added": 0, "same": 0, "conflict": []}

    def fetch(ms):
        if ms["miniSessionId"] not in cache:
            cache[ms["miniSessionId"]] = lb.fetch_pairs_session(ms)
        return cache[ms["miniSessionId"]]

    def read_tab(sheet, tab):
        if tab not in tabs:
            tabs[tab] = br.read_sheet_tab(sheet, tab)
        return tabs[tab]

    def without(ms):
        """The stage with nothing played in this round yet."""
        d = fetch(ms)
        if ms["miniSessionId"] != target["miniSessionId"]:
            return d
        d = copy.deepcopy(d)
        for b in boards:
            d["results"][b] = []
        return d

    def with_manual(ms):
        """LoveBridge's scores for this round, plus the hand-entered ones it doesn't have yet."""
        d = fetch(ms)
        if ms["miniSessionId"] != target["miniSessionId"]:
            return d
        d = copy.deepcopy(d)
        ids = {br.pair_key(name_of(r)): r["registrationId"] for r in d["registrations"]}
        for m in manual:
            ns, ew = ids.get(br.pair_key(m["ns"])), ids.get(br.pair_key(m["ew"]))
            if ns is None or ew is None:
                sys.exit(f"pair not found on LoveBridge: {m['ns'] if ns is None else m['ew']}")
            rows = d["results"].setdefault(m["board"], [])
            x = next((x for x in rows if {x["ns"], x["ew"]} & {ns, ew}), None)
            if x is None:
                rows.append({"ns": ns, "ew": ew, "score_ns": m["score"]})
                log["added"] += 1
            elif (x["ns"], x["ew"]) != (ns, ew):
                sys.exit(f"board {m['board']}: LoveBridge seats {m['ns']} and {m['ew']} differently")
            elif x["score_ns"] is None:
                x["score_ns"] = m["score"]
                log["added"] += 1
            elif x["score_ns"] == m["score"]:
                log["same"] += 1
            else:
                log["conflict"].append(f"board {m['board']}, {m['ns']}: file {m['score']}, LoveBridge {x['score_ns']} (LoveBridge's used)")
        return d

    cfg = {k: config[k] for k in ("overrides_sheet", "players_file") if k in config}
    cfg["events"] = {ev: dict(evc, stages=[{k: v for k, v in st.items() if k != "carryover"}])}

    def stage(f):
        return br.build(cfg, sessions, fetch=f, read_tab=read_tab, root=ROOT)["events"][ev]["stages"][0]

    excl = {r["pair"]: r["total"] for r in stage(without)["rows"]}
    s = stage(with_manual)
    k = a.round - 1
    of = s.get("boards_per_round") or len(boards)
    rows = {}
    for r in s["rows"]:
        c = r["rounds"][k]
        if not c:
            sys.exit(f"no round {a.round} score for {r['pair']}")
        rows[r["pair"]] = {"cell": {x: v for x, v in c.items() if v is not None}, "total": r["total"], "excl": excl[r["pair"]]}
    played = min(of if v["cell"].get("vp") is not None else v["cell"].get("played", 0) for v in rows.values())

    print(f"{label} {st['title']} round {a.round}: boards {boards[0]}-{boards[-1]} of {target.get('name')} ({target.get('status')})")
    print(f"scores from the file: {log['added']} used, {log['same']} already on LoveBridge and the same, {len(log['conflict'])} different")
    for c in log["conflict"]:
        print("  DIFFERENT:", c)
    print(f"boards completed by every pair: {played}/{of}")
    for r in s["rows"]:
        c = rows[r["pair"]]["cell"]
        v = c.get("vp", c.get("live_vp"))
        print(f"{r['rank']:>3} {r['pair']:<34} {excl[r['pair']]:>7.2f} + {v:>5.2f} = {r['total']:>7.2f}   {c.get('imps', '')} IMPs, {c.get('played', of)} boards")
    # If this round finishes the stage, the next stage's carryover follows from it
    nxt = next((x for x in evc["stages"] if (x.get("carryover") or {}).get("from") == st["title"]), None)
    start, calc = [], None
    if nxt and played >= of:
        full = br.build(dict(cfg, events={ev: evc}), sessions, fetch=with_manual, read_tab=read_tab, root=ROOT)["events"][ev]["stages"]
        f = next(x for x in full if x["title"] == nxt["title"])
        if f["rows"] and not f["complete_rounds"] and not f["live_round"]:
            calc = f.get("carry_calc")
            start = [{"pair": r["pair"], "rank": r["rank"], "carryover": r["carryover"], "total": r["total"], "rounds": []} for r in f["rows"]]
            print(f"{label} {nxt['title']} carryover:")
            for r in start:
                print(f"{r['rank']:>3} {r['pair']:<34} {r['carryover']:>6.2f}")
    if a.dry_run:
        return
    data = page_data()
    data.setdefault(ev, {})[st["title"]] = {"round": a.round, "played": played, "of": of, "rows": rows}
    if nxt:
        data[ev].pop(nxt["title"], None)
        if start:
            data[ev][nxt["title"]] = {"start": start, "from": st["title"], "round": a.round, "calc": calc}
    write_page(data)
    print("index.html updated")


if __name__ == "__main__":
    main()
