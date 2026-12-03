"""FraudTrace LIVE demo against the real Meko MCP server.

Flow (all tool names / argument shapes verified from the server's own
tools/list schemas on 2026-12-03):
  0. datapack_search / datapack_create  -> the FraudTrace datapack UUID
  1. conversation_create (triage)       -> conversation UUID for trace nesting
  2. memory_add (triage)                -> INC-001 signals as PRIVATE memory
  3. memory_search / memory_get_all     -> obtain the memory UUID
  4. memory_promote                     -> governed promotion to SHARED
  5. conversation_create (detector, fresh) + context_search on INC-002
                                          -> the fresh agent finds INC-001
  6. memory_get_all(promoted=true)      -> show the shared memory

Every step prints its raw server response (truncated) and the run is saved
to live_trace.json. Requires MEKO_API_KEY in the environment.
Run:  python -m fraudtrace.live_demo
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fraudtrace.agents import extract_signals, signal_overlap
from fraudtrace.live_check import rpc

ROOT = os.path.join(os.path.dirname(__file__), "..")
LOG: list = []


def unwrap(resp):
    """FastMCP wraps tool results: dig the JSON payload out of content /
    structuredContent, whichever carries it."""
    try:
        result = resp.get("result", {})
        sc = result.get("structuredContent", {})
        if isinstance(sc, dict) and "result" in sc:
            raw = sc["result"]
            return json.loads(raw) if isinstance(raw, str) else raw
        for part in result.get("content", []):
            if part.get("type") == "text":
                try:
                    return json.loads(part["text"])
                except Exception:
                    return {"text": part["text"]}
    except Exception:
        pass
    return resp


def find_id(obj, keys=("datapack_id", "conversation_id", "memory_id", "id")):
    if isinstance(obj, dict):
        for k in keys:
            v = obj.get(k)
            if isinstance(v, str) and v:
                return v
        for v in obj.values():
            got = find_id(v, keys)
            if got:
                return got
    if isinstance(obj, list):
        for v in obj:
            got = find_id(v, keys)
            if got:
                return got
    return None


def step(rid, label, tool, args, key):
    print(f"\n--- {label}: {tool} ---")
    try:
        resp = rpc(key, "tools/call", {"name": tool, "arguments": args}, rid)
    except Exception as e:  # HTTP errors etc.
        print(f"ERROR: {e}")
        LOG.append({"step": label, "tool": tool, "error": str(e)})
        return None
    data = unwrap(resp)
    print(json.dumps(data, indent=2)[:1500])
    LOG.append({"step": label, "tool": tool, "args": args, "result": data})
    if isinstance(data, dict) and data.get("error"):
        print(f"SERVER ERROR: {data.get('error')} - {data.get('detail', '')}")
    return data


def main() -> int:
    key = os.environ.get("MEKO_API_KEY", "")
    if not key:
        print("MEKO_API_KEY is not set in this terminal.")
        return 2
    cases = {c["id"]: c["text"] for c in json.load(open(os.path.join(ROOT, "data", "cases.json")))}
    rid = [100]

    def call(label, tool, args):
        rid[0] += 1
        return step(rid[0], label, tool, args, key)

    # 0. Bootstrap conversation FIRST: verified live 2026-12-03, the datapack
    # tools reject calls without a conversation_id, so the order is
    # conversation -> datapack, not the other way round.
    boot = call("bootstrap conversation", "conversation_create",
                {"agent_id": "fraudtrace:bootstrap", "title": "FraudTrace bootstrap"})
    boot_conv = find_id(boot, ("conversation_id", "id")) if boot else None
    print(f"[bootstrap conversation] {boot_conv}")
    if not boot_conv:
        print("Bootstrap conversation failed - if the error is datapack_id_required,")
        print("the account default datapack UUID must come from the Meko Cloud UI.")
        return 1

    # 0b. Datapack: search first, create if needed (now with conversation_id).
    search = call("find datapack", "datapack_search",
                  {"query": "fraudtrace", "conversation_id": boot_conv})
    datapack_id = find_id(search) if search else None
    if not datapack_id:
        for name in ("fraudtrace-yan-listy", "fraudtrace"):
            created = call(f"create datapack {name}", "datapack_create",
                           {"name": name, "conversation_id": boot_conv})
            datapack_id = find_id(created) if created else None
            if datapack_id:
                break
    print(f"\n[datapack_id] {datapack_id}")
    if not datapack_id:
        print("Could not obtain a datapack id - see raw responses above.")
        return 1
    dp = {"datapack_id": datapack_id}

    # 1-2. Triage conversation + private memory for INC-001.
    tri = call("triage conversation", "conversation_create",
               {"agent_id": "fraudtrace:triage", "title": "FraudTrace INC-001 triage", **dp})
    tri_conv = find_id(tri, ("conversation_id", "id")) if tri else None
    print(f"[triage conversation] {tri_conv}")
    signals1 = extract_signals(cases["INC-001"])
    mem_text = f"Case INC-001 verdict FRAUD. Signals: {json.dumps(signals1)}. Report: {cases['INC-001']}"
    added = call("triage memory_add (private)", "memory_add",
                 {"text": mem_text, "conversation_id": tri_conv, "agent_id": "fraudtrace:triage",
                  "metadata": json.dumps({"case": "INC-001", "signals": signals1}), **dp})
    memory_id = find_id(added, ("memory_id", "id")) if added else None

    # 3. Get the memory UUID if memory_add did not return it directly.
    if not memory_id:
        found = call("memory_search INC-001", "memory_search",
                     {"query": "INC-001 wallet drainer seed phrase", "conversation_id": tri_conv, **dp})
        memory_id = find_id(found, ("memory_id", "id"))
    if not memory_id:
        allm = call("memory_get_all", "memory_get_all", {"conversation_id": tri_conv, **dp})
        memory_id = find_id(allm, ("memory_id", "id"))
    print(f"[memory_id] {memory_id}")
    if not memory_id:
        print("Could not obtain a memory id - promotion/search steps will show raw errors.")
    else:
        # 4. Governed promotion to shared.
        call("PROMOTE to shared", "memory_promote",
             {"conversation_id": tri_conv, "memory_ids": [memory_id], **dp})

    # 5. Fresh Detector conversation + context_search BEFORE solving INC-002.
    det = call("detector conversation (fresh)", "conversation_create",
               {"agent_id": "fraudtrace:detector", "title": "FraudTrace INC-002 detection", **dp})
    det_conv = find_id(det, ("conversation_id", "id")) if det else None
    print(f"[detector conversation] {det_conv}")
    # Detector retrieval, three routes (v1 live run: plain context_search did
    # NOT surface the just-promoted memory; memory_search is cross-agent by
    # design and force_source="memory" targets the memory store directly).
    attempts = [
        ("detector memory_search INC-002", "memory_search",
         {"query": cases["INC-002"], "conversation_id": det_conv, "limit": 10, **dp}),
        ("detector context_search force=memory", "context_search",
         {"query": cases["INC-002"], "conversation_id": det_conv, "limit": 10,
          "force_source": "memory", **dp}),
        ("detector context_search auto (retry)", "context_search",
         {"query": cases["INC-002"], "conversation_id": det_conv, "limit": 10, **dp}),
    ]
    signals2 = extract_signals(cases["INC-002"])
    linked = False
    for label, tool, args in attempts:
        res = call(label, tool, args)
        text = json.dumps(res) if res else ""
        hit = "INC-001" in text or signals1["wallets"][0] in text
        print(f"[route] {label}: linked={hit}")
        linked = linked or hit

    # The VERIFIED shared channel (probe 2026-12-03): promoted memories are
    # readable datapack-wide by any fresh conversation via
    # memory_get_all(promoted=true), while semantic search over memory_add
    # content returned no hits in any configuration. The Detector therefore
    # consumes the governed shared store directly and links by signal overlap.
    shared = call("detector reads SHARED promoted memories", "memory_get_all",
                  {"conversation_id": det_conv, "promoted": True, **dp})
    entries = []
    if isinstance(shared, dict):
        entries = shared.get("promoted_memories", []) or []
    print(f"[shared entries] {len(entries)}")
    shared_overlap = {}
    for e in entries:
        data_text = e.get("data", "") if isinstance(e, dict) else ""
        if "INC-001" in data_text:
            shared_overlap = signal_overlap(signals2, extract_signals(data_text))
            if shared_overlap.get("wallets") or shared_overlap.get("domains") or shared_overlap.get("ips"):
                linked = True
    print(f"[shared overlap] {json.dumps(shared_overlap)}")
    print(f"\n[verdict] INC-002 linked to INC-001 via LIVE Meko shared memory: {linked}")
    print(f"[signals INC-002] {json.dumps(signals2)}")
    print(f"[overlap with INC-001] {json.dumps(signal_overlap(signals2, signals1))}")

    # 6. Show promoted (shared) memories.
    call("shared memories", "memory_get_all",
         {"conversation_id": det_conv, "promoted": True, **dp})

    with open(os.path.join(ROOT, "live_trace.json"), "w") as f:
        json.dump(LOG, f, indent=2)
    print("\n[done] wrote live_trace.json")
    return 0 if linked else 3


if __name__ == "__main__":
    raise SystemExit(main())
