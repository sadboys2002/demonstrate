#!/usr/bin/env python3
"""Rebuilds bridge/data/combos.txt, the list the bridge's Classifier uses for its "infinite-combo" tag.
Source: Commander Spellbook (https://commanderspellbook.com), every Commander-legal combo of exactly two named
cards, with no other requirement, that produces something infinite. usage: fetch_combos.py"""
import json, os, sys, time, urllib.request

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "combos.txt")
url = "https://backend.commanderspellbook.com/variants/?limit=100&q=cards%3D2+legal%3Acommander"
combos = {}
while url:
    req = urllib.request.Request(url, headers={"User-Agent": "demonstrate-combo-list/1.0", "Accept": "application/json"})
    for attempt in range(6):   # the server is slow at times; a page that fails is asked for again
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                page = json.load(r)
            break
        except OSError as ex:
            if attempt == 5: raise
            print(f"\n{ex}; trying again", file=sys.stderr); time.sleep(10 * (attempt + 1))
    for v in page["results"]:
        names = sorted(u["card"]["name"].split(" // ")[0] for u in v["uses"])
        makes = sorted(p["feature"]["name"] for p in v["produces"] if "infinite" in p["feature"]["name"].lower())
        if len(names) == 2 and not v["requires"] and makes and v["legalities"].get("commander"):
            combos.setdefault(" + ".join(names), makes)
    url = page["next"]
    print(f"\r{len(combos)} combos", end="", file=sys.stderr)
    time.sleep(0.5)
with open(OUT, "w") as f:
    f.write("# Two-card infinite combos, Commander-legal, from Commander Spellbook. Written by bridge/fetch_combos.py; do not edit.\n")
    f.write(f"# {len(combos)} combos, fetched {time.strftime('%Y-%m-%d')}.\n")
    for k in sorted(combos):
        f.write(f"{k}  # {'; '.join(combos[k][:3])}\n")
print(f"\nwrote {OUT}", file=sys.stderr)
