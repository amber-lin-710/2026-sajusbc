"""One-off probe: what LoveBridge's board address returns, and the vugraph page
routes, for the planned board-by-board view. Prints what it finds."""
import json
import re
import urllib.request
from lovebridge import HOST, HDR, get_json

def get(url):
    try:
        req = urllib.request.Request(url, headers=HDR)
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        return getattr(e, "code", "ERR"), str(e)

for mid, b in (("usbc_558283_1_1", 1), ("usbc_558391_1_1", 1), ("usbc_558391_1_1", 2)):
    d = get_json(f"/api/archive/board/{mid}/{b}")
    print("BOARD", mid, b, json.dumps(d)[:2500])
    if mid.startswith("usbc_558391"):
        f = get_json(f"/api/archive/pair-frequencies/{mid}/{b}")
        print("PAIRFREQ", json.dumps(f)[:1500])
st, page = get(f"https://{HOST}/")
js_url = f"https://{HOST}" + re.findall(r'src="([^"]+\.js)"', page)[0]
st, js = get(js_url)
for m in sorted(set(re.findall(r'path:\s*"([^"]+)"', js))):
    print("ROUTE", m)
for w in ("/watch/", "query:{table", "calcTableId:", "router.push"):
    for m in list(re.finditer(re.escape(w), js))[:3]:
        print("CTX", w, js[max(0, m.start() - 150): m.end() + 150].replace("\n", " "))
