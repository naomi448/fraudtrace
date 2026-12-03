"""Probe: which search route can a FRESH conversation use to find the
promoted INC-001 memory? Tries a matrix of agent_id / query / tool combos
against the known FraudTrace datapack and prints result counts.

Run:  python -m fraudtrace.probe_search
Requires MEKO_API_KEY in the environment.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fraudtrace.live_check import rpc
from fraudtrace.live_demo import unwrap, find_id

DATAPACK_ID = os.environ.get("FRAUDTRACE_DATAPACK_ID", "55032298-cc00-46ee-ac67-828e7a37927b")
WALLET = "0x1234567890abcdef1234567890abcdef12345678"
SHORT_Q = "wallet drainer seed phrase theft"
_rid = [200]


def call(tool, args):
    _rid[0] += 1
    try:
        resp = rpc(os.environ["MEKO_API_KEY"], "tools/call", {"name": tool, "arguments": args}, _rid[0])
    except Exception as e:
        return {"error": str(e)}
    return unwrap(resp)


def count_hits(data) -> int:
    if not isinstance(data, dict):
        return 0
    total = 0
    for key in ("results", "memories", "promoted_memories", "hits"):
        v = data.get(key)
        if isinstance(v, list):
            total += len(v)
        elif isinstance(v, dict):
            total += count_hits(v)
    return total


def probe(label, tool, args):
    data = call(tool, args)
    text = json.dumps(data) if data else ""
    linked = "INC-001" in text or WALLET in text
    print(f"[{label}] hits={count_hits(data)} linked={linked}")
    print("   ", text[:400].replace("\n", " "))
    return linked


def main() -> int:
    if not os.environ.get("MEKO_API_KEY"):
        print("MEKO_API_KEY is not set in this terminal.")
        return 2
    dp = {"datapack_id": DATAPACK_ID}
    conv = call("conversation_create",
                {"agent_id": "fraudtrace:detector", "title": "FraudTrace probe", **dp})
    conv_id = find_id(conv, ("conversation_id", "id"))
    print(f"[probe conversation] {conv_id}\n")

    results = {}
    results["search agent=triage"] = probe(
        "memory_search agent_id=triage", "memory_search",
        {"query": SHORT_Q, "conversation_id": conv_id, "agent_id": "fraudtrace:triage", "limit": 10, **dp})
    results["search agent=detector"] = probe(
        "memory_search agent_id=detector", "memory_search",
        {"query": SHORT_Q, "conversation_id": conv_id, "agent_id": "fraudtrace:detector", "limit": 10, **dp})
    results["search short query"] = probe(
        "memory_search short query, no agent", "memory_search",
        {"query": SHORT_Q, "conversation_id": conv_id, "limit": 10, **dp})
    results["search wallet query"] = probe(
        "memory_search wallet query, no agent", "memory_search",
        {"query": WALLET, "conversation_id": conv_id, "limit": 10, **dp})
    results["context agent=triage"] = probe(
        "context_search agent_id=triage force=memory", "context_search",
        {"query": SHORT_Q, "conversation_id": conv_id, "agent_id": "fraudtrace:triage",
         "limit": 10, "force_source": "memory", **dp})
    results["list regular"] = probe(
        "memory_get_all promoted=false", "memory_get_all",
        {"conversation_id": conv_id, **dp})
    results["list promoted"] = probe(
        "memory_get_all promoted=true", "memory_get_all",
        {"conversation_id": conv_id, "promoted": True, **dp})

    print("\n=== SUMMARY ===")
    for k, v in results.items():
        print(f"{k}: linked={v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
