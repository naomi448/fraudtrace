"""FraudTrace 3-act demo.

Act 1 TEACH : Triage solves INC-001, writes private memory to Meko,
              promotion gate approves it into shared knowledge.
Act 2 RECALL: A fresh Detector (never saw INC-001) searches Meko BEFORE
              solving INC-002 and links it to the same attacker in one step.
Act 3 PROVE : Control run with memory OFF misses the link; Explainer prints
              the decision trace and the measured token saving.

Run:  python -m fraudtrace.demo
Writes report.html and trace.json next to the repo root.
"""
from __future__ import annotations

import html
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fraudtrace.agents import DetectorAgent, ExplainerAgent, PromotionGate, TriageAgent
from fraudtrace.meko_client import LocalMekoClient

ROOT = os.path.join(os.path.dirname(__file__), "..")


def main() -> int:
    store = os.path.join(ROOT, "meko_local.json")
    if os.path.exists(store):
        os.remove(store)
    # The 3-act demo ALWAYS runs the local client (documented behaviour);
    # the live Meko Cloud story is fraudtrace.live_demo. Forcing local here
    # also means a stray MEKO_API_KEY in the environment cannot hijack it.
    meko = LocalMekoClient(store)
    print(f"[backend] {meko.backend}")
    print(f"[datapack] {meko.datapack_list()}")

    with open(os.path.join(ROOT, "data", "cases.json")) as f:
        cases = {c["id"]: c["text"] for c in json.load(f)}

    print("\n=== ACT 1 - TEACH (Triage solves case 1) ===")
    triage = TriageAgent(meko)
    r1 = triage.solve("INC-001", cases["INC-001"])
    print(json.dumps(r1, indent=2))
    print(f"Memory {r1['memory_id']} is PRIVATE - other agents cannot use it yet.")

    print("\n--- Promotion gate: evidence checked, human approves ---")
    promoted = PromotionGate(meko).approve(r1["memory_id"])
    print(f"{promoted.id} -> scope={promoted.scope}, promoted_by={promoted.promoted_by}")

    print("\n=== ACT 2 - RECALL (fresh Detector, search BEFORE solving) ===")
    detector = DetectorAgent(meko, use_memory=True)
    r2 = detector.solve("INC-002", cases["INC-002"])
    print(json.dumps(r2, indent=2))
    assert r2["linked_to_prior"], "expected Detector to link INC-002 to INC-001"

    print("\n=== ACT 3 - PROVE (control: memory OFF) ===")
    control = DetectorAgent(meko, use_memory=False)
    r3 = control.solve("INC-002", cases["INC-002"])
    print(json.dumps(r3, indent=2))
    assert not r3["linked_to_prior"], "control run must miss the link"

    explainer = ExplainerAgent(meko)
    retrieved = [h["memory"]["text"] for h in meko.context_search(cases["INC-002"])]
    tokens = explainer.token_report(retrieved)
    traces = explainer.trace_report()
    print("\n--- Token efficiency (measured this run) ---")
    print(json.dumps(tokens, indent=2))
    print("--- Decision trace ---")
    for t in traces:
        print(f'{t["ts"]}  {t["event"]:<16} {t["detail"]}')

    trace_doc = {"backend": meko.backend, "act1": r1, "act2": r2, "control": r3,
                 "tokens": tokens, "traces": traces}
    with open(os.path.join(ROOT, "trace.json"), "w") as f:
        json.dump(trace_doc, f, indent=2)

    rows = "".join(
        f"<tr><td>{html.escape(t['ts'])}</td><td>{html.escape(t['event'])}</td>"
        f"<td>{html.escape(json.dumps(t['detail']))}</td></tr>" for t in traces)
    report = f"""<!doctype html><meta charset="utf-8"><title>FraudTrace - Decision Trace</title>
<style>body{{font-family:system-ui;margin:2rem;max-width:900px}}table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:.4rem .6rem}}</style>
<h1>FraudTrace: Remember the Attacker</h1>
<p>Backend: {html.escape(meko.backend)}</p>
<h2>Act 1 - Teach</h2><p>INC-001 verdict: <b>{r1['verdict']}</b>. Signals written to Meko as private memory, then promoted to shared by the governance gate.</p>
<h2>Act 2 - Recall</h2><p>INC-002 verdict: <b>{html.escape(r2['verdict'])}</b>. A fresh Detector linked it to INC-001 via shared signals: {html.escape(json.dumps(r2['links']))}</p>
<h2>Act 3 - Prove</h2><p>Control (memory off): linked_to_prior = {r3['linked_to_prior']} - the link is missed without Meko. Token saving this run: <b>{tokens['saving_percent']}%</b> (retrieved {tokens['retrieved_tokens']} vs full history {tokens['full_history_tokens']} approx tokens).</p>
<h2>Decision trace</h2><table><tr><th>Time</th><th>Event</th><th>Detail</th></tr>{rows}</table>
"""
    with open(os.path.join(ROOT, "report.html"), "w") as f:
        f.write(report)
    print("\n[done] wrote report.html and trace.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
