"""Screenshot the results page with a sample results-live.json (used by the
test workflow). python scoring/preview.py demo/results-live.json out-folder"""
import os
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

data, outdir = sys.argv[1], sys.argv[2]
os.makedirs(outdir, exist_ok=True)
srv = subprocess.Popen([sys.executable, "-m", "http.server", "8123"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.5)
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        for w, tag in [(1280, "desktop"), (390, "phone")]:
            for ev in ["u16", "u26w", "u26", "u21", "camp", "boards"]:
                pg = b.new_page(viewport={"width": w, "height": 900})
                pg.route("**/live-data/results-live.json*", lambda r: r.fulfill(path=data, content_type="application/json"))
                pg.goto("http://localhost:8123/index.html#" + (ev if ev in ("camp", "boards") else f"results-{ev}"))
                pg.wait_for_timeout(2500)
                pg.screenshot(path=os.path.join(outdir, f"{ev}-{tag}.png"), full_page=True)
                pg.close()
        b.close()
finally:
    srv.terminate()
