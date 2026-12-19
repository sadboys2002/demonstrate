#!/usr/bin/env python3
"""Puts the pictures design/snap-screens.py took on the "Reference" page in Penpot: one board per screen, named with
its title, the app's version and the date, laid out in rows. Running it again replaces the page's boards, so the page
always shows the app as it is now. Mark them up, or draw changes over them, on another page.

usage: design/screens-upload.py [screens.json, default build/screens/screens.json]
Needs the local Penpot MCP server and the plugin connected in the file, like design/tokens-push.sh."""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MCP = [sys.executable, "-I", os.path.join(ROOT, "design/penpot-mcp.py")]
PAGE = "Reference"
COLUMNS, GAP = 4, 160


def code(js):
    r = subprocess.run(MCP + ["code", "-"], input=js, capture_output=True, text=True)
    if r.returncode:
        sys.exit("Penpot: " + (r.stdout + r.stderr).strip())
    return json.loads(r.stdout)["result"]


def call(tool, args):
    r = subprocess.run(MCP + ["call", tool, json.dumps(args)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"Penpot {tool}: " + (r.stdout + r.stderr).strip())
    return json.loads(r.stdout)


listing = json.load(open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build/screens/screens.json")))
screens = listing["screens"]
if not screens:
    sys.exit("No pictures listed: run design/snap-screens.py first.")

# the page, emptied: it holds only what this script put there
cleared = code(f"""
let page = penpot.currentFile.pages.find(p => p.name === {json.dumps(PAGE)});
if (!page) {{ page = penpot.createPage(); page.name = {json.dumps(PAGE)}; }}
await penpot.openPage(page);
const old = [...page.root.children];
old.forEach(s => s.remove());
return old.length;
""")

# pictures are 2x: a 2560-pixel window is a 1280-point board
x = y = row_h = 0
for i, s in enumerate(screens):
    path = os.path.join(ROOT, s["file"])
    w, h = (int(v) for v in subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", path],
                                            capture_output=True, text=True).stdout.split()[-3::2])
    w, h = w / 2, h / 2
    if i and i % COLUMNS == 0:
        x, y, row_h = 0, y + row_h + GAP, 0
    rect = call("import_image", {"filePath": path, "x": x, "y": y, "width": w})["shapeId"]
    name = f"{s['title']} · {listing['version']} · {s['taken']}"
    code(f"""
const pic = penpot.currentPage.getShapeById({json.dumps(rect)});
const board = penpot.createBoard();
board.name = {json.dumps(name)};
board.x = {x}; board.y = {y}; board.resize({w}, {h});
board.fills = [];
board.appendChild(pic);
pic.x = {x}; pic.y = {y};
pic.name = {json.dumps(s['name'])};
board.setPluginData("screen", {json.dumps(s['name'])});
return board.id;
""")
    print(f"{s['name']:13} {name}")
    x += w + GAP
    row_h = max(row_h, h)

print(f"{len(screens)} boards on {PAGE} (replaced {cleared} shapes)")
