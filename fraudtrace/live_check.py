"""Live Meko check: discover the real MCP tools before adapting the client.

Run this YOURSELF in a terminal where MEKO_API_KEY is set in the environment.
The key is never printed. Output = MCP initialize result, the full tools/list
(names + schemas), and a datapack_list call if that tool exists.

    python -m fraudtrace.live_check > meko-tools.json

Send back ONLY the output file / a screenshot of it - never the API key.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

URL = "https://mcp.mekodata.ai/mcp"


def rpc(key: str, method: str, params: dict, rid: int):
    body = json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}).encode()
    req = urllib.request.Request(
        URL, data=body, method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream", "User-Agent": "fraudtrace-live-check/0.1"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode()
    # Streamable HTTP may answer as SSE: take the data: lines.
    if raw.lstrip().startswith("event:") or "\ndata:" in raw:
        parts = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
        raw = parts[-1] if parts else raw
    return json.loads(raw)


def main() -> int:
    key = os.environ.get("MEKO_API_KEY", "")
    if not key:
        print("MEKO_API_KEY is not set in this terminal. Set it first, then re-run.")
        return 2
    out = {}
    out["initialize"] = rpc(key, "initialize", {
        "protocolVersion": "2025-03-26", "capabilities": {},
        "clientInfo": {"name": "fraudtrace", "version": "0.1"}}, 1)
    tools = rpc(key, "tools/list", {}, 2)
    out["tools_list"] = tools
    names = []
    try:
        names = [t["name"] for t in tools["result"]["tools"]]
    except Exception:
        pass
    out["tool_names"] = names
    if "datapack_list" in names:
        out["datapack_list"] = rpc(key, "tools/call", {"name": "datapack_list", "arguments": {}}, 3)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
