"""Gotard-method scoring for the SAJUSBC IMP pairs events.

In each round, each pair's results are compared with every other pair's in
the same direction as a separate match. IMPs on each board are totaled and
converted to VPs using the USBF (WBF continuous) scale for that number of
boards. A pair's VPs for the round are the average of those matches.

Input is LoveBridge's per-board results (pair-frequencies). Boards are
grouped into rounds by who sat against whom, so the script needs no
movement file.
"""
import math

IMP_TABLE = [(10, 0), (40, 1), (80, 2), (120, 3), (160, 4), (210, 5), (260, 6), (310, 7), (360, 8),
             (420, 9), (490, 10), (590, 11), (740, 12), (890, 13), (1090, 14), (1290, 15),
             (1490, 16), (1740, 17), (1990, 18), (2240, 19), (2490, 20), (2990, 21), (3490, 22),
             (3990, 23)]
TAU = (math.sqrt(5) - 1) / 2


def imps(diff):
    a = abs(diff)
    v = 24
    for limit, i in IMP_TABLE:
        if a <= limit:
            v = i
            break
    return v if diff >= 0 else -v


# Where USBF's published scale differs from the WBF formula by 0.01
# (usbf.org/victory-point-scales/usbf-15-board-victory-point-scale,
# as copied into the 2024 calculation sheet). Winner's VPs by IMP margin.
USBF_EXCEPTIONS = {15: {13: 13.62, 35: 17.61, 39: 18.13, 41: 18.37},
                   8: {40: 19.74}}  # usbf.org/victory-point-scales/usbf-8-board-victory-point-scale


def vp(margin, boards):
    """USBF VP scale, winner's VPs to 2 decimals. Uses the WBF continuous
    formula, with USBF's published table where the two differ."""
    exc = USBF_EXCEPTIONS.get(boards, {})
    if isinstance(margin, int) or float(margin).is_integer():
        m = int(abs(margin))
        if m in exc:
            return exc[m] if margin >= 0 else round(20 - exc[m], 2)
    b = 15 * math.sqrt(boards)
    if margin >= b:
        return 20.0
    if margin <= -b:
        return 0.0
    w = round(10 + 10 * (1 - TAU ** (3 * abs(margin) / b)) / (1 - TAU ** 3), 2)
    return w if margin >= 0 else round(20 - w, 2)


def split_rounds(board_results):
    """Group consecutive boards that share the same seating into rounds.
    Used only to check finished sessions; live scoring uses round_blocks."""
    rounds = []
    for b in sorted(board_results):
        seats = frozenset((r["ns"], r["ew"]) for r in board_results[b])
        if not seats:
            continue
        if rounds and (seats <= rounds[-1]["seats"] or rounds[-1]["seats"] <= seats):
            rounds[-1]["boards"].append(b)
            rounds[-1]["seats"] |= seats
        else:
            rounds.append({"boards": [b], "seats": set(seats)})
    for r in rounds:
        r["tables"] = sorted(r.pop("seats"))
    return rounds


def round_blocks(first_board, boards_per_round, number_of_rounds):
    """Board numbers of each round of a session, from LoveBridge's session settings."""
    return [list(range(first_board + k * boards_per_round, first_board + (k + 1) * boards_per_round))
            for k in range(number_of_rounds)]


def score_round(board_results, boards, boards_per_round, real_pairs, finished=False, bye_vp=10.0, scale_boards=None):
    """Score one round.

    board_results: {board: [{"ns", "ew", "score_ns"}]}, score_ns None when the
    board is marked "Not played". boards: the round's board numbers.
    real_pairs: the pairs in the event (phantom or sit-out pair left out).
    finished: True once LoveBridge has closed the session, so a board that a
    table never played no longer holds up the round.
    scale_boards: the length of the VP scale, when it is not boards_per_round
    (a round scored on fewer boards until its replacement boards are played).

    Returns {pair: {"vp", "imps", "complete", "played", "bye", "opp"}}.
    VPs come only when the round is complete: every table has played every
    board, or the session is finished. Before that "vp" is None and "imps" is
    the running average IMPs against the field on boards played so far, for
    pairs that have played at least one board. A pair whose table has no
    scores in a complete round had a bye and gets bye_vp."""
    score, tables = {}, set()
    for b in boards:
        for r in board_results.get(b, []):
            tables.add((r["ns"], r["ew"]))
            if r.get("score_ns") is not None:
                score[(r["ns"], b)] = r["score_ns"]
    playing = sorted(t for t in tables if any((t[0], b) in score for b in boards))
    ns_pairs = [t[0] for t in playing]
    seated = {p for t in playing for p in t}
    expected = len([p for p in real_pairs]) // 2
    all_boards = len(boards) == boards_per_round and all((k, b) in score for k in ns_pairs for b in boards)
    complete = bool(playing) and ((all_boards and len(playing) >= expected) or finished)
    out = {}
    for ns, ew in playing:
        vps, run = [], []
        for other in ns_pairs:
            if other == ns:
                continue
            common = [b for b in boards if (ns, b) in score and (other, b) in score]
            m = sum(imps(score[(ns, b)] - score[(other, b)]) for b in common)
            run.append(m)
            vps.append(vp(m, scale_boards or boards_per_round))
        n = len(run) or 1
        ns_vp = sum(vps) / len(vps) if complete and vps else None
        played = sum(1 for b in boards if (ns, b) in score)
        # Round in play: the running VPs, from the comparisons with boards in common so far
        live = [v for v, o in zip(vps, [o for o in ns_pairs if o != ns])
                if any((ns, b) in score and (o, b) in score for b in boards)] if not complete else []
        live_vp = sum(live) / len(live) if live else None
        out[ns] = {"vp": ns_vp, "imps": sum(run) / n, "complete": complete, "played": played, "bye": False, "opp": ew,
                   "live_vp": live_vp}
        out[ew] = {"vp": None if ns_vp is None else 20 - ns_vp, "imps": -sum(run) / n,
                   "complete": complete, "played": played, "bye": False, "opp": ns,
                   "live_vp": None if live_vp is None else 20 - live_vp}
    if complete:
        for p in real_pairs:
            if p not in seated:
                out[p] = {"vp": bye_vp, "imps": 0.0, "complete": True, "played": 0, "bye": True, "opp": None}
    return out
