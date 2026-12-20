"""One-off probe: which LoveBridge addresses give a board's deal and each table's
result, for the planned board-by-board view. Prints what it finds."""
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

st, page = get(f"https://{HOST}/")
print("index", st, len(page))
scripts = re.findall(r'src="([^"]+\.js)"', page)
print("scripts", scripts)
paths = set()
for s in scripts:
    u = s if s.startswith("http") else f"https://{HOST}/{s.lstrip('/')}"
    st, js = get(u)
    print("js", u, st, len(js))
    for m in re.findall(r'["`\']((?:/api|api)/[A-Za-z0-9_\-/${}.:]+)', js):
        paths.add(m)
    for m in re.findall(r'["`\'](/(?:screen|board|deal|table|play|lin)[A-Za-z0-9_\-/${}.:]*)', js):
        paths.add(m)
for p in sorted(paths):
    print("PATH", p)
# Context around words that look like deals or hands
for s in scripts[:6]:
    u = s if s.startswith("http") else f"https://{HOST}/{s.lstrip('/')}"
    st, js = get(u)
    for w in ("hands", "deal", "/records", "bidding", "auction"):
        for m in list(re.finditer(w, js))[:4]:
            print("CTX", w, js[max(0, m.start() - 120): m.end() + 120].replace("\n", " "))
