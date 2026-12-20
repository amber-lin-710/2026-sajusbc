# Live pairs results

The results page shows the U16 and U26W pairs standings while play is on.
A GitHub Action ("Live results") reads the scores from LoveBridge's vugraph,
scores each round by the Gotard method on the USBF VP scale, adds the
directors' adjustments, and writes `results-live.json` to the `live-data`
branch every few minutes. The page reads that file and refreshes itself.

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

## Files

- `pairs_scoring.py`: IMP table, USBF VP scale and Gotard scoring of a round.
- `lovebridge.py`: reads sessions and board results from LoveBridge.
- `build_results.py`: builds `results-live.json`, including the U16 carryover.
- `run_live.py`: the update loop the Action runs.
- `check_2024.py`: reruns the 2024 U16 and U26W pairs and compares every
  round, total and carryover with the published 2024 results.
- `demo_2024.py`, `preview.py`: sample data and screenshots for testing.
- `live_test.py`: before the event, runs the script on any pairs session in
  play on LoveBridge, to test reading scores while a session is live.
