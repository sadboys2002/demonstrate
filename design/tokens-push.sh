#!/bin/zsh
# Pushes the app's token file into Penpot: for every token set in the file, the Penpot set of the same name gets
# exactly the file's tokens (missing ones added, changed ones updated, others removed), and the active sets follow
# the file's $metadata. Use it after changing tokens in code, so Penpot shows what the app ships. Shapes bound to
# tokens (the Components page) are bound again afterwards, so they show the new values.
#
# usage: design/tokens-push.sh [--dry-run] [token file, default app/Resources/demonstrate.tokens.json]
#   --dry-run   change nothing; list what a push would add, change (old -> new) and remove in Penpot
# Needs the local Penpot MCP server (npx -y @penpot/mcp@2.20.0) and the Penpot MCP plugin connected in the file.
set -e
ROOT="${0:A:h:h}"
DRY=0
[[ $1 == --dry-run ]] && { DRY=1; shift }
SRC=${1:-"$ROOT/app/Resources/demonstrate.tokens.json"}
python3 -I - "$SRC" "$DRY" <<'PY' | python3 -I "$ROOT/design/penpot-mcp.py" code -
import json, re, sys
doc = json.load(open(sys.argv[1]))
meta = doc.get("$metadata", {})
sets = {}
for name, node in doc.items():
    if name.startswith("$"): continue
    out = []
    def walk(n, prefix, gtype):
        gtype = n.get("$type", gtype)
        for k, v in n.items():
            if k.startswith("$") or not isinstance(v, dict): continue
            full = f"{prefix}.{k}" if prefix else k
            if "$value" in v: out.append([v.get("$type", gtype), full, str(v["$value"]), v.get("$description", "")])
            else: walk(v, full, gtype)
    walk(node, "", None)
    # Penpot refuses an alias whose target isn't there yet: plain values first, then aliases by how deep they point
    values = {t[1]: t[2] for t in out}
    def depth(name, seen=()):
        m = re.fullmatch(r"\{([^}]+)\}", values.get(name, ""))
        return 0 if not m or m.group(1) in seen else 1 + depth(m.group(1), seen + (name,))
    out.sort(key=lambda t: depth(t[1]))
    sets[name] = out
active = meta.get("activeSets", list(sets))
print("""
const want = %s, active = %s, dry = %s;
const cat = penpot.library.local.tokens, report = {};
if (dry) {   // only look: what a push would do
  for (const [setName, tokens] of Object.entries(want)) {
    const set = cat.sets.find(s => s.name === setName);
    const have = new Map((set ? set.tokens : []).map(t => [t.name, t]));
    const names = new Set(tokens.map(t => t[1]));
    const add = [], change = [], remove = [...have.keys()].filter(n => !names.has(n));
    for (const [type, name, value] of tokens) {
      const t = have.get(name);
      if (!t) add.push(`${name} = ${value}`);
      else if (t.type !== type || t.value !== value) change.push(`${name}: ${t.value} -> ${value}`);
    }
    report[setName] = { wouldAdd: add, wouldChange: change, wouldRemove: remove };
  }
  return report;
}
for (const [setName, tokens] of Object.entries(want)) {
  let set = cat.sets.find(s => s.name === setName) || cat.addSet({ name: setName });
  const names = new Set(tokens.map(t => t[1]));
  let added = 0, updated = 0, removed = 0;
  const have = new Map();
  for (const t of [...set.tokens]) if (!names.has(t.name)) { t.remove(); removed++; } else have.set(t.name, t);
  for (const [type, name, value, description] of tokens) {
    let t = have.get(name);
    if (t && t.type !== type) { t.remove(); t = undefined; }
    if (!t) { t = set.addToken({ type, name, value }); added++; }
    else if (t.value !== value) { t.value = value; updated++; }
    if (description && t.description !== description) t.description = description;
  }
  if (set.active !== active.includes(setName)) set.toggleActive();
  report[setName] = { tokens: set.tokens.length, added, updated, removed, active: set.active };
}
// Penpot doesn't redraw shapes bound to a token whose value the plugin changed (an edit in its Tokens panel does);
// binding them again does. Applying a token a shape already has takes it off, as clicking it in the panel does, so
// every binding is applied twice: off, then on again with the new value. Bindings land a moment after the call.
const byName = new Map(cat.sets.flatMap(s => s.active ? s.tokens : []).map(t => [t.name, t]));
const back = penpot.currentPage;
const pause = ms => new Promise(r => setTimeout(r, ms));
let rebound = 0, lost = 0, missing = new Set();
for (const page of penpot.currentFile.pages) {
  const jobs = [];
  const walk = s => {
    if (s.tokens && Object.keys(s.tokens).length) {
      const props = {};
      for (const [prop, name] of Object.entries(s.tokens)) if (name) (props[name] = props[name] || []).push(prop);
      for (const [name, list] of Object.entries(props)) {
        if (byName.has(name)) jobs.push([s, byName.get(name), list]); else missing.add(name);
      }
    }
    (s.children || []).forEach(walk);
  };
  page.root.children.forEach(walk);
  if (!jobs.length) continue;
  await penpot.openPage(page);
  for (const [s, t, list] of jobs) s.applyToken(t, list);   // off
  await pause(800);
  for (const [s, t, list] of jobs) s.applyToken(t, list);   // on, with today's value
  await pause(800);
  for (const [s, t, list] of jobs) { if (list.every(p => s.tokens[p] === t.name)) rebound++; else { s.applyToken(t, list); lost++; } }
}
if (back) await penpot.openPage(back);
if (lost) report.reboundLate = lost;   // bound once more after the check; worth a look if this ever shows
report.rebound = rebound;
if (missing.size) report.boundToMissingTokens = [...missing];
return report;
""" % (json.dumps(sets), json.dumps(active), "true" if sys.argv[2] == "1" else "false"))
PY
