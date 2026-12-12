#!/usr/bin/env python3
"""Keeps the token file in step with the Metric calls in the app's code (Tokens.swift).

Every `Metric.font("help", 11)` in app/Sources/Demonstrate names a role (`font.help`) and the value the code falls
back to. This script finds them all and compares them with app/Resources/demonstrate.tokens.json:
  - a role used with two different fallbacks is an error: one role, one value
  - a role missing from the file is added; type sizes, spacing and radii point at a primitive of the same value
    (`font.help` -> `{scale.font.11}`), sizes, line widths and motion hold the number itself
  - a role whose token resolves to something other than the code's fallback is noted (a keep changed it, or the code
    did); the token file wins in the app, so this is a note, not an error
  - with --sync-code, those fallbacks in the Swift code are rewritten to the token file's values, so the code shows
    what ships; run it after design/tokens-keep.sh
  - with --write, roles no longer in the code and primitives nothing points at are removed

usage: design/tokens-scan.py [--write] [--sync-code] [token file]
Without --write it only reports, and exits 1 if the file is missing roles or a role is used wrongly."""
import json, os, re, subprocess, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = os.path.join(ROOT, "app/Sources/Demonstrate")
args = [a for a in sys.argv[1:] if not a.startswith("--")]
WRITE = "--write" in sys.argv[1:]
SYNC = "--sync-code" in sys.argv[1:]
FILE = args[0] if args else os.path.join(ROOT, "app/Resources/demonstrate.tokens.json")

# Metric function -> (token prefix, Penpot type, whether roles point at a scale primitive)
KINDS = {
    "font": ("font", "fontSizes", True),
    "space": ("space", "spacing", True),
    "radius": ("radius", "borderRadius", True),
    "size": ("size", "sizing", False),
    "border": ("border", "borderWidth", False),
    "time": ("motion", "number", False),
}
CALL = re.compile(r'Metric\.(font|space|radius|size|border|time)\(\s*"([A-Za-z0-9_.]+)"\s*,\s*(-?[0-9]*\.?[0-9]+)\s*\)')
LOOSE = re.compile(r'Metric\.(font|space|radius|size|border|time)\(')


def fmt(v):
    """11.0 -> "11", 8.5 -> "8.5": how Penpot stores a number."""
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def scale_name(kind, v):
    return f"scale.{KINDS[kind][0]}.{fmt(v).replace('.', '_').replace('-', 'minus')}"


# 1. the code
uses = defaultdict(list)          # token name -> [(kind, value, file:line)]
errors = []
for fn in sorted(os.listdir(SOURCES)):
    if not fn.endswith(".swift"):
        continue
    for i, line in enumerate(open(os.path.join(SOURCES, fn)), 1):
        found = CALL.findall(line)
        if len(found) != len(LOOSE.findall(line)):
            errors.append(f"{fn}:{i}: a Metric call without a plain role and number literal")
        for kind, role, value in found:
            uses[f"{KINDS[kind][0]}.{role}"].append((kind, float(value), f"{fn}:{i}"))

for name, us in sorted(uses.items()):
    if len({v for _, v, _ in us}) > 1:
        errors.append(f"{name}: different fallbacks: " + ", ".join(f"{fmt(v)} at {w}" for _, v, w in us))

names = set(uses)
for name in sorted(names):
    for other in names:
        if other.startswith(name + "."):
            errors.append(f"{name} is also the group of {other}: a token can't be both, rename one (e.g. {name}.base)")
            break

# 2. the file
doc = json.load(open(FILE))
order = doc.get("$metadata", {}).get("tokenSetOrder") or [k for k in doc if not k.startswith("$")]
SET = order[0]


def flatten(node, path=""):
    out = {}
    for k, v in node.items():
        if k.startswith("$"):
            continue
        p = f"{path}.{k}" if path else k
        if isinstance(v, dict) and "$value" in v:
            out[p] = v
        elif isinstance(v, dict):
            out.update(flatten(v, p))
    return out


tokens = {}
for s in order:
    tokens.update(flatten(doc.get(s, {})))
own = flatten(doc[SET])


def resolve(name, seen=()):
    """The token's value with references followed; arithmetic on them ("{scale.font.11} * 1.5") worked out, as the
    app does (Tokens.swift). None if a reference leads nowhere or round in a circle."""
    t = tokens.get(name)
    if t is None or name in seen:
        return None
    v = str(t["$value"])
    m = re.fullmatch(r"\{([^}]+)\}", v)
    if m:
        return resolve(m.group(1).strip(), seen + (name,))
    if "{" not in v:
        return v
    parts = []
    for piece in re.split(r"(\{[^}]+\})", v):
        if piece.startswith("{"):
            inner = resolve(piece[1:-1].strip(), seen + (name,))
            if inner is None:
                return None
            piece = "(" + inner + ")"
        parts.append(piece)
    expr = "".join(parts).replace("px", "")
    if not re.fullmatch(r"[0-9.+\-*/() ]+", expr):
        return None
    try:
        return fmt(eval(expr, {"__builtins__": {}}))   # digits, + - * / and parentheses only
    except Exception:
        return None


def setp(name, token):
    node = doc[SET]
    *groups, leaf = name.split(".")
    for g in groups:
        node = node.setdefault(g, {})
    node[leaf] = token
    own[name] = tokens[name] = token


def delete(name):
    node, chain = doc[SET], []
    *groups, leaf = name.split(".")
    for g in groups:
        chain.append((node, g))
        node = node[g]
    del node[leaf]
    for parent, g in reversed(chain):   # drop groups left empty
        if not parent[g]:
            del parent[g]
    own.pop(name, None)
    tokens.pop(name, None)


added, mismatched, removed = [], [], []
resync = defaultdict(list)        # swift file -> [(kind, role, new value)]
for name, us in sorted(uses.items()):
    kind, value, _ = us[0]
    files = sorted({w.split(":")[0] for _, _, w in us})
    where = "Used in " + ", ".join(f"{f} ({sum(w.startswith(f + ':') for _, _, w in us)})" for f in files)
    if name in tokens:
        got = resolve(name)
        try:
            same = got is not None and abs(float(got.removesuffix("px")) - value) < 1e-9
        except ValueError:
            same = False
        if not same:
            mismatched.append(f"{name}: the file says {got}, the code falls back to {fmt(value)}")
            try:
                new = fmt(float(got.removesuffix("px")))
            except (AttributeError, ValueError):
                new = None            # not a plain number: leave the code alone
            if SYNC and new is not None:
                for f in files:
                    resync[f].append((kind, name.split(".", 1)[1], new))
        if WRITE and name in own and own[name].get("$description", "").startswith("Used in "):
            own[name]["$description"] = where   # keep the "where" note current; a hand-written one stays
        continue
    added.append(name)
    if WRITE:
        prefix, ptype, scaled = KINDS[kind]
        if scaled:
            prim = scale_name(kind, value)
            if prim not in tokens:
                setp(prim, {"$value": fmt(value), "$type": ptype, "$description": f"Scale step: {fmt(value)}"})
            setp(name, {"$value": "{" + prim + "}", "$type": ptype, "$description": where})
        else:
            setp(name, {"$value": fmt(value), "$type": ptype, "$description": where})

if WRITE:
    prefixes = tuple(p + "." for p, _, _ in KINDS.values())
    for name in sorted(own):
        if name.startswith(prefixes) and name not in uses:
            delete(name)
            removed.append(name)
    referenced = {m for t in tokens.values() for m in re.findall(r"\{([^}]+)\}", str(t["$value"]))}
    for name in sorted(own):
        if name.startswith("scale.") and name not in referenced:
            delete(name)
            removed.append(name)
    with open(FILE, "w") as f:
        json.dump(doc, f)
    subprocess.run([sys.executable, "-I", os.path.join(ROOT, "design/tokens-normalize.py"), FILE], check=True)

if SYNC:
    for fn, changes in resync.items():
        path = os.path.join(SOURCES, fn)
        text = open(path).read()
        for kind, role, new in changes:
            text = re.sub(r'(Metric\.%s\(\s*"%s"\s*,\s*)-?[0-9]*\.?[0-9]+(\s*\))' % (kind, re.escape(role)),
                          lambda m: m.group(1) + new + m.group(2), text)
        open(path, "w").write(text)

kinds = defaultdict(int)
for name in uses:
    kinds[name.split(".")[0]] += 1
print(f"{len(uses)} roles in the code ({', '.join(f'{k} {n}' for k, n in sorted(kinds.items()))}), "
      f"{sum(len(u) for u in uses.values())} calls")
for title, items in (("errors", errors),
                     ("code fallbacks rewritten to the file's value" if SYNC else
                      "not the code's value (a note: the file wins; --sync-code rewrites the code)", mismatched),
                     ("added" if WRITE else "missing from the file", added), ("removed", removed)):
    if items:
        print(f"{title} ({len(items)}):")
        for x in items:
            print("  " + x)
sys.exit(1 if errors or (added and not WRITE) else 0)
