# Live results

The results page shows the standings while play is on: the U16 and U26W
pairs, the U26 and U21 teams (round robin and knockout brackets), and the
training camp practice matches on the Training Camp page. A GitHub Action
("Live results") reads the scores from LoveBridge's vugraph every few
minutes, adds the directors' adjustments, and writes `results-live.json` to
the `live-data` branch. The page reads that file and refreshes itself.

- Pairs: each round is scored by the Gotard method on the USBF VP scale.
- Teams round robin: match IMPs and VPs as LoveBridge gives them (its VPs
  matched every 2024 match that wasn't corrected afterwards).
- Knockouts: segment scores added up from LoveBridge's board-by-board IMPs.
  A match goes in the USA1 bracket while both teams are still in it (the
  round robin's top four, less any team that has lost a USA1 match), and in
  the stage played that day (`ko_stages` in `config.json`).

Scores reach vugraph 30 minutes after they're played, so the page runs about
30 minutes behind, plus a few minutes for each update.

## Before the pairs start

1. Nothing to enter for LoveBridge: the script finds the sessions itself,
   by tournament name ("2026 ... Junior USBC") and event name (U16, U26W).
   If LoveBridge names them differently, add each stage's segment number
   under `segments` in `config.json`, for example
   `{"server": "usbc", "segment": 558391}` (the number after the server name
   in the vugraph address). `python scoring/build_results.py --list Junior`
   lists matching sessions.
2. Let the script read the "2026 SAJUSBC - Score Adjustments" sheet:
   in Google Sheets, Share > General access > Anyone with the link > Viewer.
3. Check that `active_dates` in `config.json` covers the pairs days.

## Directors' corrections

Jan and Al enter penalties, footnotes and corrected board scores for all four
events in the
"2026 SAJUSBC - Score Adjustments" sheet. The sheet's "How to use" tab
explains each column. Pairs changes show at the next update; the script
reads only the U16 and U26W rows.

## A round entered by hand

To show a pairs round before LoveBridge's 30-minute delay is up, put the board
results in a CSV (columns Board, NS players, EW players, NS score; one row per
table and board) and run

    python scoring/manual_round.py u16 Qualifier 15 results.csv

It scores the round the same way as the live results, uses LoveBridge's own
score wherever it already has one, and writes the result into `MANUAL_ROUND`
in `index.html`. Push `index.html` with a new build stamp. The page shows the
hand-entered round, marked as unofficial, until the live feed has as many
boards of that round for every pair. Run it again with more boards to update
it; `--clear` takes it off the page.

## Files

- `pairs_scoring.py`: IMP table, USBF VP scale and Gotard scoring of a round.
- `teams.py`: team round robins, knockouts and camp practice matches.
- `lovebridge.py`: reads sessions and board results from LoveBridge.
- `build_results.py`: builds `results-live.json`, including the U16 carryover.
- `run_live.py`: the update loop the Action runs.
- `manual_round.py`: a pairs round from board results entered by hand (above).
- `check_2024.py`: reruns the 2024 events and compares them with the
  published 2024 results: every pairs round, total and carryover, and every
  team match.
- `demo_2024.py`, `preview.py`: sample data and screenshots for testing.
- `live_test.py`: before the event, runs the script on any pairs session in
  play on LoveBridge, to test reading scores while a session is live.

## A team that withdraws mid-match

Add it to the event's `withdrawals` in `config.json`, e.g. `{"stage": "USA1 Final", "team": "Blocher"}`. The match is
closed with the other team as winner and a note under the bracket. The page has the same list in `KO_WITHDREW`
(index.html), which covers the time until the live job restarts with the new config.

## A volunteer pair that fills in an odd field

The U16 Challenger has 13 pairs and a pair of volunteers. List the volunteers under the stage's
`volunteers` in `config.json`, named as LoveBridge has them (`"Ace O. Clubs & Jack O. Diamonds"`).
Their table is left out of every round's comparisons, they have no row, and the pair that plays
them gets the stage's `volunteer_vp` (10) for that round, shown as "Vol. 10.00". `boards.skip_events` keeps the event off the
board-by-board page.

## Boards that will be replaced

When the directors take boards out of a round to replay them later, list them under the stage's
`replaced_boards` in `config.json`: `{"round": 3, "boards": [20, 21, 22, 23, 24]}` (the stage's
round number, the day's board numbers). The round is then scored on its other boards, on the full
round's VP scale, and each result carries a note. The page marks the round from `PAIR_REPLACED`
in `index.html`.
