#!/usr/bin/env python3
"""A small client for the local Penpot MCP server (npx -y @penpot/mcp@2.20.0, see docs/design-tool-plan.md), for
scripts and for Claude sessions that started before the server was registered. The Penpot MCP plugin must be open
and connected in the Penpot file.
usage: penpot-mcp.py list | penpot-mcp.py call <tool> '<json args>' | penpot-mcp.py code <file.js | ->"""
import json, os, sys, urllib.request

URL = os.environ.get("PENPOT_MCP_URL", "http://localhost:4401/mcp")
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
        tool, args = "execute_code", {"code": sys.stdin.read() if sys.argv[2] == "-" else open(sys.argv[2]).read()}
    else:
        tool, args = sys.argv[2], json.loads(sys.argv[3] if len(sys.argv) > 3 else "{}")
    r = rpc("tools/call", {"name": tool, "arguments": args})
    if "error" in r:
        print("ERROR", json.dumps(r["error"]))
        sys.exit(1)
    if r.get("result", {}).get("isError"):
        for c in r["result"].get("content", []):
            print(c.get("text", ""), file=sys.stderr)
        sys.exit(1)
    for c in r.get("result", {}).get("content", []):
        print(c.get("text") if c.get("type") == "text" else f"[{c.get('type')} {len(c.get('data', ''))} bytes]")
