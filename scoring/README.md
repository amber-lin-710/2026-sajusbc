# Live pairs results

The results page shows the U16 and U26W pairs standings while play is on.
A GitHub Action ("Live results") reads the scores from LoveBridge's vugraph,
scores each round by the Gotard method on the USBF VP scale, adds the
directors' adjustments, and writes `results-live.json` to the `live-data`
branch every few minutes. The page reads that file and refreshes itself.

Scores reach vugraph 30 minutes after they're played, so the page runs about
30 minutes behind, plus a few minutes for each update.

## Before the pairs start

1. In `config.json`, add each stage's LoveBridge segment number under
   `segments`, for example `{"server": "usbc", "segment": 558391}`. It's the
   number after the server name in the vugraph address. To list the sessions,
   run `python scoring/build_results.py --list SAJUSBC`.
2. Let the script read the "2026 SAJUSBC - Pairs Score Adjustments" sheet:
   in Google Sheets, Share > General access > Anyone with the link > Viewer.
3. Check that `active_dates` in `config.json` covers the pairs days.

## Directors' corrections

Jan and Al enter penalties, footnotes and corrected board scores in the
"2026 SAJUSBC - Pairs Score Adjustments" sheet. The sheet's "How to use" tab
explains each column. Changes show at the next update.

## Files

- `pairs_scoring.py`: IMP table, USBF VP scale and Gotard scoring of a round.
- `lovebridge.py`: reads sessions and board results from LoveBridge.
- `build_results.py`: builds `results-live.json`, including the U16 carryover.
- `run_live.py`: the update loop the Action runs.
- `check_2024.py`: reruns the 2024 U16 and U26W pairs and compares every
  round, total and carryover with the published 2024 results.
- `demo_2024.py`, `preview.py`: sample data and screenshots for testing.
