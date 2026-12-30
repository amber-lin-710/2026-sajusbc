import re, urllib.request, json
H = {"User-Agent": "Mozilla/5.0"}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=60).read().decode("utf-8", "replace")
base = "https://vugraph.lovebridge.com"
html = get(base + "/screen/usbc/954064")
out = {"html": html[:3000], "hits": []}
srcs = re.findall(r'src="([^"]+\.js)"', html) + re.findall(r'href="([^"]+\.js)"', html)
out["srcs"] = srcs
for s in srcs:
    u = s if s.startswith("http") else base + ("" if s.startswith("/") else "/") + s
    try:
        js = get(u)
    except Exception as e:
        out["hits"].append([u, repr(e)]); continue
    for kw in ["score-card", "scoreCard", "registrationId", "calcTableId", "personal", "travel"]:
        for m in re.finditer(re.escape(kw), js):
            out["hits"].append([u[-40:], kw, js[max(0, m.start() - 250): m.end() + 250]])
            if sum(1 for h in out["hits"] if len(h) > 2 and h[1] == kw) > 12:
                break
json.dump(out, open("probe/js.json", "w"), indent=1)
