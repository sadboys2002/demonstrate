#!/usr/bin/env python3
"""A small client for the local Penpot MCP server (npx -y @penpot/mcp@2.20.0, see docs/design-tool-plan.md), for
scripts and for Claude sessions that started before the server was registered. The Penpot MCP plugin must be open
and connected in the Penpot file.
usage: penpot-mcp.py list | penpot-mcp.py call <tool> '<json args>' | penpot-mcp.py code <file.js | ->

`code` refuses to run unless the plugin is connected in this app's own Penpot file: the plugin acts on whatever file
it was opened in, and a push or an upload into another project's file overwrites that project's work (it happened
once, to proxyforge's). So tokens-push.sh, screens-upload.py and component-sheet.js are all covered: each starts
with `code`. PENPOT_FILE_ID picks another file, as in tokens-pull.sh; PENPOT_FILE_ID=any turns the check off.
With several files connected at once, every call goes to the session on that file, picked by its id."""
import json, os, re, sys, urllib.request

URL = os.environ.get("PENPOT_MCP_URL", "http://localhost:4401/mcp")
FILE_ID = os.environ.get("PENPOT_FILE_ID", "a2940bc6-1b97-802d-8009-160a22243be9")   # Demonstrate's file
GUARD = ('if (penpot.currentFile.id !== %s) throw new Error("The Penpot plugin is connected in the file \\"" + '
         'penpot.currentFile.name + "\\" (" + penpot.currentFile.id + "), not in Demonstrate\'s. Nothing was changed. '
         'Open the plugin in the Demonstrate file and run this again."); ' % json.dumps(FILE_ID))
HDR = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
sid = None
nid = 0


def post(msg):
    global sid
    h = dict(HDR)
    if sid:
        h["Mcp-Session-Id"] = sid
    req = urllib.request.Request(URL, data=json.dumps(msg).encode(), headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        sid = r.headers.get("Mcp-Session-Id") or sid
        body = r.read().decode()
        if not body.strip():
            return None
        if "text/event-stream" in (r.headers.get("Content-Type") or ""):
            out = None
            for line in body.splitlines():
                if line.startswith("data:"):
                    d = json.loads(line[5:].strip())
                    if "id" in d:
                        out = d
            return out
        return json.loads(body)


def rpc(method, params=None):
    global nid
    nid += 1
    return post({"jsonrpc": "2.0", "id": nid, "method": method, "params": params or {}})


rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "demonstrate-tools", "version": "1"}})
post({"jsonrpc": "2.0", "method": "notifications/initialized"})

cmd = sys.argv[1]
if cmd == "list":
    for t in rpc("tools/list")["result"]["tools"]:
        print("==", t["name"], "\n", t.get("description", "")[:1500], "\n", json.dumps(t.get("inputSchema", {}))[:800])
else:
    if cmd == "code":
        js = sys.stdin.read() if sys.argv[2] == "-" else open(sys.argv[2]).read()
        tool, args = "execute_code", {"code": js if FILE_ID == "any" else GUARD + js}   # one line: line numbers hold
    else:
        tool, args = sys.argv[2], json.loads(sys.argv[3] if len(sys.argv) > 3 else "{}")
    r = rpc("tools/call", {"name": tool, "arguments": args})
    # Several Penpot files connected at once (proxyforge's is in the same instance): the server lists the sessions
    # and wants one named. The one to use is the session on this app's file, by id, never by its place in the list.
    said = " ".join(c.get("text", "") for c in (r.get("result") or {}).get("content", []) if c.get("type") == "text")
    if "Multiple Penpot sessions" in said:        # said as words, with no isError flag
        mine = [m.group(1) for m in re.finditer(r"^(\S+): .*\(file ([0-9a-f-]+)\)\s*$", said, re.M)
                if m.group(2) == FILE_ID]
        if len(mine) != 1:
            sys.exit(f"Penpot has several files connected and {len(mine)} of them are the wanted one ({FILE_ID}); "
                     f"nothing was changed. Set PENPOT_FILE_ID to one of these files' ids:\n{said}")
        r = rpc("tools/call", {"name": tool, "arguments": {**args, "sessionId": mine[0]}})
    if "error" in r:
        print("ERROR", json.dumps(r["error"]))
        sys.exit(1)
    # the server reports a script that threw as ordinary text, not as an error: it is one
    texts = [c.get("text", "") for c in r.get("result", {}).get("content", []) if c.get("type") == "text"]
    if r.get("result", {}).get("isError") or any(t.startswith("Tool execution failed") for t in texts):
        for c in r["result"].get("content", []):
            print(c.get("text", ""), file=sys.stderr)
        sys.exit(1)
    for c in r.get("result", {}).get("content", []):
        print(c.get("text") if c.get("type") == "text" else f"[{c.get('type')} {len(c.get('data', ''))} bytes]")
