#!/bin/bash
# How raw.githubusercontent.com caches a new file, and whether it caches a 404.
# Test files go in rawtest/ on this same branch (outside probe/, so the push starts no workflow).
set -u
B=faster-live
R=https://raw.githubusercontent.com/${GITHUB_REPOSITORY}/$B
N=$(date +%s)
hdr() { curl -s -o /dev/null -w "%{http_code} age=%header{age} cc=%header{cache-control} xcache=%header{x-cache}\n" "$1"; }
put() { mkdir -p rawtest; echo "$2" > rawtest/$1; git add rawtest; git commit -qm "raw cache test $1"; git push -q origin HEAD:$B; }
git checkout -q -B $B origin/$B
put a$N.json one; sleep 2
echo "new file a, 2s after push:"; hdr "$R/rawtest/a$N.json"
echo "missing file b, before it exists:"; hdr "$R/rawtest/b$N.json"
put b$N.json two
prev=0; for s in 2 10 30 60 120 200 320; do sleep $(( s - prev )); prev=$s; echo "b ${s}s after push:"; hdr "$R/rawtest/b$N.json"; done
echo "same file a after a change, 3s after push:"; put a$N.json changed; sleep 3; curl -s "$R/rawtest/a$N.json"; hdr "$R/rawtest/a$N.json"
