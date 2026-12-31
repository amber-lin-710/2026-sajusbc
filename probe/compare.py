import json, sys
a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
if "boards" not in b and len(sys.argv) > 3: b["boards"] = json.load(open(sys.argv[3]))["boards"]
def walk(x, y, path, out):
    if type(x) != type(y): out.append((path, str(x)[:120], str(y)[:120])); return
    if isinstance(x, dict):
        for k in sorted(set(x) | set(y), key=str): walk(x.get(k), y.get(k), f"{path}.{k}", out)
    elif isinstance(x, list):
        if len(x) != len(y): out.append((path + " len", len(x), len(y)))
        for i, (p, q) in enumerate(zip(x, y)): walk(p, q, f"{path}[{i}]", out)
    elif x != y: out.append((path, x, y))
for key in ("events", "camp", "boards"):
    out = []; walk(a.get(key), b.get(key), key, out)
    print(f"{key}: {len(out)} differences")
    for d in out[:40]: print("  ", *d)
