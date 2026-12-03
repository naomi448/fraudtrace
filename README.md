# FraudTrace: Remember the Attacker

**ContextCon "Remember Everything" — Theme 03: Agentic Fraud Detection**

Three specialised agents share **one Meko datapack**. When the Triage agent
solves a phishing / account-takeover case, it writes the attack signals to
Meko as *private* memory. A governed promotion gate (evidence required,
human approves) turns verified signals into *shared* knowledge. The next
time a **different, fresh agent** sees the same attacker, it runs
`context_search` **before** solving, links the new case to the prior attack
in one retrieval, and an Explainer publishes the full decision trace —
including the measured token saving versus loading the entire history.

Remove Meko and the product does nothing: search-before-solving, private →
shared promotion, and decision traces *are* the workflow.

## Quick start

```bash
# No dependencies beyond Python 3.10+. No LLM key required.
python -m fraudtrace.demo        # 3-act demo, writes report.html + trace.json
python -m pytest tests/ -q       # 4 tests (or run them with any test runner)
```

Open `report.html` for the audit view of the run.

## Using live Meko Cloud (optional, free tier)

1. Create a Meko Cloud account at https://cloud.mekodata.ai and create an
   API key in **Settings → API Keys**.
2. Export it — the code reads the key from the environment only:

```bash
export MEKO_API_KEY="mko_tkn_..."   # never commit this
python -m fraudtrace.demo
```

With a key present, `fraudtrace.meko_client.get_client()` returns the live
MCP client for `https://mcp.mekodata.ai/mcp`. Without one, it returns a
local client implementing the **same interface and semantics** (datapack,
private/shared scopes, relevance-scored `context_search`, traces) so the
demo and tests are reproducible offline. Every run prints which backend it
used — nothing is hidden.

## How Meko is used (judging: Use of Meko)

| Meko capability | Where in FraudTrace |
|---|---|
| Datapack as the single context layer | One `fraudtrace` datapack holds memory, signals (knowledge), and traces |
| Memory, private by default | Triage writes `scope="private"` (`meko_client.write_memory`) |
| Governed promotion private → shared | `PromotionGate.approve()` — evidence required, human approver recorded (`memory_promote` trace) |
| `context_search` before solving | `DetectorAgent.solve()` searches shared memory *first*; verdict cites hit IDs + relevance scores |
| Decision traces | Every write / promote / search is traced; `ExplainerAgent` renders them into `report.html` / `trace.json` |
| Token efficiency | Explainer measures retrieved-slice tokens vs. full-history tokens for the actual run and prints the saving |

## The demo story

1. **Teach** — INC-001: phishing page, seed-phrase theft, drainer wallet.
   Triage verdict FRAUD; signals go to Meko privately, then are promoted.
2. **Recall** — INC-002: different wording, same drainer wallet and
   lookalike domain. A fresh Detector links it: *same attacker*, citing
   INC-001, in one search.
3. **Prove** — Control run with memory off misses the link entirely.
   Trace + token report close the demo.

## Layout

```
fraudtrace/meko_client.py  MCP client + local Meko-semantics client
fraudtrace/agents.py       Triage, PromotionGate, Detector, Explainer
fraudtrace/demo.py         3-act demo -> report.html, trace.json
data/cases.json            demo incidents (synthetic, .example domains)
tests/test_fraudtrace.py   gate, recall, control, evidence tests
```

All incidents are synthetic; domains use `.example` and the wallet is a
dummy address. No real user data is used anywhere.
