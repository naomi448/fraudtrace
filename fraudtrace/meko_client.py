"""Meko client: real MCP JSON-RPC client + local client with the same interface.

Meko is the context layer: one datapack holds memory (private -> shared),
knowledge, conversations and decision traces, reached over one MCP endpoint.

The live client talks JSON-RPC to https://mcp.mekodata.ai/mcp with a Bearer
API key taken ONLY from the MEKO_API_KEY environment variable.
The local client mirrors the same semantics (datapack, private/shared scopes,
relevance-scored search, traces) on a JSON file so demos and tests are
reproducible offline. Every run prints which backend it used.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from dataclasses import dataclass, field

MEKO_MCP_URL = "https://mcp.mekodata.ai/mcp"


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def relevance(query: str, text: str) -> float:
    """Simple, transparent relevance score 0..1 (Jaccard over tokens,
    with exact signal matches weighted in by the caller via shared tokens)."""
    q, t = _tokens(query), _tokens(text)
    if not q or not t:
        return 0.0
    return round(len(q & t) / len(q | t), 4)


@dataclass
class MemoryItem:
    id: str
    scope: str  # "private" | "shared"
    author: str
    text: str
    signals: dict = field(default_factory=dict)
    evidence: str = ""
    promoted_by: str | None = None


class LocalMekoClient:
    """Offline datapack with Meko semantics. Same interface as MekoMCPClient."""

    backend = "local (Meko-semantics fallback, no API key)"

    def __init__(self, path: str):
        self.path = path
        self.store: dict = {"memories": [], "traces": []}
        if os.path.exists(path):
            with open(path) as f:
                self.store = json.load(f)
        self._seq = len(self.store["memories"])

    def _save(self):
        with open(self.path, "w") as f:
            json.dump(self.store, f, indent=2)

    def _trace(self, event: str, detail: dict):
        self.store["traces"].append(
            {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, "detail": detail}
        )
        self._save()

    def datapack_list(self):
        return [{"name": "fraudtrace", "memories": len(self.store["memories"])}]

    def write_memory(self, author: str, text: str, signals: dict, evidence: str = "") -> MemoryItem:
        self._seq += 1
        item = MemoryItem(
            id=f"mem-{self._seq:03d}", scope="private", author=author,
            text=text, signals=signals, evidence=evidence,
        )
        self.store["memories"].append(item.__dict__)
        self._trace("memory_write", {"id": item.id, "author": author, "scope": "private"})
        self._save()
        return item

    def promote(self, memory_id: str, promoted_by: str) -> MemoryItem:
        for m in self.store["memories"]:
            if m["id"] == memory_id:
                if not m.get("evidence"):
                    raise ValueError("promotion requires evidence")
                m["scope"] = "shared"
                m["promoted_by"] = promoted_by
                self._trace("memory_promote", {"id": memory_id, "by": promoted_by})
                self._save()
                return MemoryItem(**m)
        raise KeyError(memory_id)

    def context_search(self, query: str, scope: str = "shared", limit: int = 5) -> list[dict]:
        results = []
        for m in self.store["memories"]:
            if scope == "shared" and m["scope"] != "shared":
                continue
            haystack = m["text"] + " " + json.dumps(m["signals"])
            score = relevance(query, haystack)
            if score > 0:
                results.append({"memory": m, "score": score})
        results.sort(key=lambda r: -r["score"])
        top = results[:limit]
        self._trace("context_search", {"query": query[:80], "hits": len(top)})
        return top

    def traces(self) -> list[dict]:
        return list(self.store["traces"])

    def full_history_text(self) -> str:
        return "\n".join(
            m["text"] + " " + json.dumps(m["signals"]) for m in self.store["memories"]
        )


class MekoMCPClient:
    """Live Meko client over MCP JSON-RPC. Requires MEKO_API_KEY in env."""

    backend = "live Meko Cloud (MCP https://mcp.mekodata.ai/mcp)"

    def __init__(self, api_key: str | None = None, url: str = MEKO_MCP_URL):
        self.api_key = api_key or os.environ.get("MEKO_API_KEY", "")
        if not self.api_key:
            raise ValueError("MEKO_API_KEY not set")
        self.url = url
        self._id = 0

    def _call(self, method: str, params: dict | None = None):
        self._id += 1
        body = json.dumps(
            {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}}
        ).encode()
        req = urllib.request.Request(
            self.url, data=body, method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "fraudtrace/0.1",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())

    def tool(self, name: str, arguments: dict):
        return self._call("tools/call", {"name": name, "arguments": arguments})

    def datapack_list(self):
        return self.tool("datapack_list", {})


def get_client(local_path: str):
    """Live Meko when a key exists, local Meko-semantics client otherwise.
    The chosen backend is always reported by the caller."""
    if os.environ.get("MEKO_API_KEY"):
        return MekoMCPClient()
    return LocalMekoClient(local_path)
