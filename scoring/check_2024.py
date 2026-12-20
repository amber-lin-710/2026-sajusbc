"""Check the results script against the published 2024 SAJUSBC pairs results.

Runs build_results on the 2024 U16 and U26W LoveBridge sessions and compares
round VPs, totals and the U16 carryover with results-data.js (the 2024
results shown on the site's Example tab).

    python scoring/check_2024.py [folder of saved session files]

With no folder it reads the 2024 sessions from LoveBridge.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_results as br  # noqa: E402
import lovebridge as lb  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = {"events": {
    "u16": {"label": "U16", "stages": [
        {"title": "Qualifier", "rounds": 11, "segments": [{"server": "usbc", "segment": 558391}]},
        # 2024's sheet used 3/4 of the finalists' VPs against non-finalists when scaling; reproduce that here.
        {"title": "Final", "rounds": 7, "segments": [{"server": "usbc", "segment": 558456}],
         "carryover": {"from": "Qualifier", "finalists": 8, "max_share": 0.2, "legacy_2024": True}}]},
    "u26w": {"label": "U26W", "stages": [
        {"title": "Qualifier", "rounds": 11, "segments": [{"server": "usbc", "segment": 558313}]},
        # 2024's U26W sheet counted 10 qualifying matches (11 rounds less the bye) and used a fixed 384 VPs in the scaling step.
        {"title": "Final", "rounds": 7, "segments": [{"server": "usbc", "segment": 558373}],
         "carryover": {"from": "Qualifier", "finalists": 8, "max_share": 0.2, "qualifier_matches": 10, "nonq_total": 384}}]}}}


def stg(name, boards, days, bracket):
    return {"name": name, "boards": boards, "days": days, "bracket": bracket}


TEAMS_2024 = {
    "u26": {"type": "teams", "label": "U26", "tournament": "2024 Junior USBC", "usa1_teams": 4,
            "ko_stages": [stg("USA1 Semifinal", 60, ["2024-12-30"], "USA1"), stg("USA1 Final", 120, ["2024-12-31", "2025-01-01"], "USA1"),
                          stg("USA2 Stage 1", 60, ["2024-12-30"], "USA2"), stg("USA2 Quarterfinal", 60, ["2024-12-31"], "USA2"),
                          stg("USA2 Semifinal", 60, ["2025-01-01"], "USA2"), stg("USA2 Final", 60, ["2025-01-02"], "USA2")]},
    "u21": {"type": "teams", "label": "U21", "tournament": "2024 Junior USBC", "usa1_teams": 4,
            "ko_stages": [stg("USA1 Semifinal", 60, ["2024-12-30"], "USA1"), stg("USA1 Final", 60, ["2024-12-31"], "USA1"),
                          stg("USA2 Semifinal", 60, ["2024-12-31"], "USA2"), stg("USA2 Final", 60, ["2025-01-01"], "USA2")]}}


def check_teams(sessions, pub):
    """Compare 2024 U26 and U21 round robin VPs and knockout segments with results-data.js."""
    bad = checked = 0
    for ev, cfg in TEAMS_2024.items():
        P = pub[ev]
        rrs = [P["rr"]] + ([P["rr"]["rr2"]] if P["rr"].get("rr2") else [])
        teams = sorted({t for r in rrs for t in r["cross"]["teams"]})
        cfg = dict(cfg, teams=teams)
        out = br.build({"events": {ev: cfg}}, sessions, read_tab=lambda *a: [], root=ROOT)["events"][ev]
        for m in (out["rr"] or {}).get("matches", []):
            want = [r["cross"]["vp"].get(m["a"], {}).get(m["b"]) for r in rrs]
            checked += 1
            if not m.get("complete") or not any(w is not None and abs(w - m["vp"][0]) < 0.005 for w in want):
                bad += 1
                print(f"{ev} round robin match {m['round']} {m['a']}-{m['b']}: script {m.get('vp')}, published {want}")
        got = {frozenset((x["teamA"], x["teamB"])): (st["stage"], x) for st in out["ko"] for x in st["matches"]}
        for st in P["ko"]:
            for x in st["matches"]:
                checked += 1
                g = got.get(frozenset((x["teamA"], x["teamB"])))
                if g is None:
                    bad += 1
                    print(f"{ev} {st['stage']} {x['teamA']}-{x['teamB']}: not found by the script")
                    continue
                stage, y = g
                flip = y["teamA"] != x["teamA"]
                segs = [[b, a] if flip else [a, b] for a, b in y["segments"]]
                want = [[a, b] for a, b in x["segments"]]
                same = stage == st["stage"] and all(
                    w[0] is None or not isinstance(w[1], (int, float)) or (g2[0] == w[0] and g2[1] == w[1])
                    for w, g2 in zip(want, segs))
                if not same:
                    bad += 1
                    print(f"{ev} {st['stage']} {x['teamA']}-{x['teamB']}: script {stage} {segs}, published {want}")
    print(f"teams: checked {checked} matches, {bad} differ")


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else None
    sessions = lb.list_sessions()
    if folder:
        def fetch(ms):
            d = json.load(open(os.path.join(folder, f"ms_{ms['miniSessionId']}.json")))
            res = {int(b): [{"ns": x["registrations"]["N-S"], "ew": x["registrations"]["E-W"],
                             "score_ns": (x.get("scores") or {}).get("N-S")} for x in v]
                   for b, v in d["pair-frequencies"].items()}
            return {"status": ms.get("status", "CLOSED"), "registrations": d["registrations"], "results": res}
    else:
        fetch = lb.fetch_pairs_session
    out = br.build(CONFIG, sessions, fetch=fetch, read_tab=lambda *a: [], root=ROOT)
    s = open(os.path.join(ROOT, "results-data.js")).read()
    pub = json.JSONDecoder().raw_decode(s[s.index("{", s.index("window.RESULTS")):])[0]
    bad = checked = 0
    for ev in ("u16", "u26w"):
        for k, st in enumerate(out["events"][ev]["stages"]):
            ps = pub[ev]["stages"][k]
            col = {c: i for i, c in enumerate(ps["columns"])}
            want = {}
            for r in ps["rows"]:
                key = frozenset(br.norm(r[col["player_NE"]])[-1:] + br.norm(r[col["player_SW"]])[-1:])
                want[key] = r
            for row in st["rows"]:
                key = frozenset(br.norm(n)[-1] for n in row["pair"].split(" & "))
                w = want.get(key)
                if w is None:
                    print("no published row for", ev, st["title"], row["pair"]); bad += 1; continue
                pairs = [(f"R{i + 1}", (row["rounds"][i] or {}).get("vp"), w[col[f"round_{i + 1}"]])
                         for i in range(st["rounds"]) if f"round_{i + 1}" in col]
                tot = "total" if "total" in col else "total_vps"
                pairs.append(("total", row["total"], w[col[tot]]))
                if "carryover" in col:
                    pairs.append(("carryover", row["carryover"], w[col["carryover"]]))
                for what, got, exp in pairs:
                    checked += 1
                    if exp is None and got is None:
                        continue
                    if got is None or exp is None or abs(float(got) - float(exp)) > 0.005:
                        bad += 1
                        print(f"{ev} {st['title']} {row['pair']} {what}: script {got}, published {exp}")
    print(f"checked {checked} numbers, {bad} differ")
    if not folder:
        check_teams(sessions, pub)
        check_cross_imps(sessions)


def check_cross_imps(sessions):
    """The board view's cross-IMPs, worked out within one 2024 pairs session,
    against LoveBridge's own cross-IMPs for the same tables."""
    import boards as bd
    bad = checked = 0
    for mid in ("usbc_558391_1_1", "usbc_558373_1_1"):
        ms = next(s for s in sessions if s["miniSessionId"] == mid)
        for b in bd.session_boards(ms)[:12]:
            v = lb.get_json(f"/api/archive/pair-frequencies/{mid}/{b}") or []
            rows = [{"score": int(x["scores"]["N-S"]), "lb": x["points"]["N-S"]} for x in v
                    if (x.get("scores") or {}).get("N-S") is not None and x.get("points")]
            bd.cross_imps(rows)
            for r in rows:
                checked += 1
                if abs(r["ximp"] - r["lb"]) > 0.051:
                    bad += 1
                    print(f"cross-IMPs {mid} board {b} score {r['score']}: script {r['ximp']}, LoveBridge {r['lb']}")
    print(f"cross-IMPs: checked {checked} tables, {bad} differ")


if __name__ == "__main__":
    main()
