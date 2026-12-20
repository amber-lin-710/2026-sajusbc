"""One-off probe of LoveBridge vugraph data for the 2024 SAJUSBC pairs events
(U16 and U26W, both stages), so the live-results script can be written
against the real format. Output goes to probe-out/, uploaded as a workflow
artifact. Nothing is published to the site."""
import json, os, re, urllib.request, urllib.error

BASE = "https://vugraph.lovebridge.com"
OUT = "probe-out"
os.makedirs(OUT, exist_ok=True)
HDR = {"User-Agent": "Mozilla/5.0 (SAJUSBC results probe)", "Accept": "application/json, text/plain, */*"}

# 2024 SAJUSBC pairs events, from the LoveBridge links in Amber's 2024 results sheets
EVENTS = {"u16_s1": ("usbc", 558391, 11), "u16_s2": ("usbc", 558456, 7),
          "u26w_s1": ("usbc", 558313, 11), "u26w_s2": ("usbc", 558373, 7)}
log = []

def get(path):
    req = urllib.request.Request(BASE + path, headers=HDR)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except Exception as e:
        return None, {}, str(e).encode()

def save(name, path):
    st, hd, body = get(path)
    log.append({"name": name, "path": path, "status": st, "len": len(body), "ctype": hd.get("Content-Type"),
                "cors": {k: v for k, v in hd.items() if k.lower().startswith("access-control")}})
    with open(os.path.join(OUT, name), "wb") as f:
        f.write(body)
    return st, body

# 1. The web app's code: keep every JS file so the data paths and key format can be read
st, html = save("screen.html", "/screen/usbc/558391?screen=running-score")
seen, queue = set(), [m.decode() for m in re.findall(rb'/assets/[\w.-]+\.js', html)]
while queue and len(seen) < 40:
    js = queue.pop(0)
    if js in seen:
        continue
    seen.add(js)
    s, body = save("js_" + js.split("/")[-1], js)
    queue += ["/assets/" + m.decode() for m in re.findall(rb'["\'(]\./([\w.-]+\.js)', body)]
    queue += [m.decode() for m in re.findall(rb'/assets/[\w.-]+\.js', body)]

# 2. Data for each 2024 pairs event, trying the key format seen on the 2026 USBC page
for name, (acct, eid, rounds) in EVENTS.items():
    for kind in ["rounds", "teams", "boards", "substitutes"]:
        for key in [f"{acct}_{eid}_{rounds}_1", f"{acct}_{eid}_1_1", f"{acct}_{eid}"]:
            st, body = save(f"{name}_{kind}_{key}.json", f"/api/archive/{kind}/{key}")
            if st == 200 and len(body) > 50:
                break

# 3. Short extracts of the app code around its data paths (the full JS stays out of git)
snips = []
for fn in sorted(os.listdir(OUT)):
    if fn.startswith("js_"):
        body = open(os.path.join(OUT, fn), "rb").read().decode("utf-8", "replace")
        for m in re.finditer(r"/api/|archive|wss?://|socket", body):
            snips.append(f"--- {fn} @{m.start()}\n" + body[max(0, m.start() - 250): m.start() + 350])
with open(os.path.join(OUT, "api_snippets.txt"), "w") as f:
    f.write("\n".join(snips[:400]))
with open(os.path.join(OUT, "log.json"), "w") as f:
    json.dump(log, f, indent=1)
for row in log:
    print(row["status"], row["len"], row["path"])
