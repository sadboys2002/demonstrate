#!/usr/bin/env python3
"""Writes a token file in one stable shape, so a pull or a keep changes only lines whose tokens changed: keys
sorted (Penpot sends them in any order), hex colors in capitals, two-space indents.
usage: tokens-normalize.py <in> [out, default: in place]   Exits non-zero if <in> holds no token sets."""
import json, re, sys

HEX = re.compile(r"#[0-9a-fA-F]{3,8}")

def norm(node):
    if isinstance(node, dict):
        return {k: (v.upper() if k == "$value" and isinstance(v, str) and HEX.fullmatch(v) else norm(v))
                for k, v in node.items()}
    if isinstance(node, list):
        return [norm(v) for v in node]
    return node

src = sys.argv[1]
dest = sys.argv[2] if len(sys.argv) > 2 else src
doc = json.load(open(src))
if not isinstance(doc, dict) or not any(not k.startswith("$") for k in doc):
    sys.exit("no token sets in " + src)
with open(dest, "w") as f:
    json.dump(norm(doc), f, indent=2, sort_keys=True, ensure_ascii=False)
    f.write("\n")
