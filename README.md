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

## Using live Meko Cloud (free tier)

1. Create a Meko Cloud account at https://cloud.mekodata.ai and create an
   API key in **Settings → API Keys**.
2. Export it — the code reads the key from the environment only:

```bash
export MEKO_API_KEY="mko_tkn_..."   # never commit this
python -m fraudtrace.live_check   # discover the server's real MCP tools
python -m fraudtrace.live_demo    # the full FraudTrace flow, live
```

`fraudtrace.demo` always runs the local client, which implements the
**same interface and semantics** (datapack, private/shared scopes,
`context_search`, traces) so the demo and tests are reproducible offline.
`fraudtrace.live_demo` runs the identical story against the real Meko MCP
server at `https://mcp.mekodata.ai/mcp` and writes `live_trace.json`.
Every run prints which backend it used — nothing is hidden.

## Live run — verified on Meko Cloud, 2026-12-03

The full flow ran end-to-end against the production Meko MCP server
(tool schemas read from the server's own `tools/list`):

- `conversation_create` → `datapack_create` (datapack
  `55032298-cc00-46ee-ac67-828e7a37927b`) → Triage `memory_add` (INC-001,
  private) → `memory_promote` → a **fresh** Detector conversation reads the
  shared store and links INC-002 to INC-001:
  **overlap = drainer wallet `0x1234…5678`, tactic "seed phrase theft",
  domain stem "verify" — verdict: linked = True.**

Two platform behaviours were measured, not assumed:

1. **Order matters.** The datapack tools reject calls without a
   `conversation_id`, so a conversation must be created before datapack
   operations (the reverse of the schema defaults' suggestion).
2. **Promotion is the sharing mechanism.** Promoted memories are readable
   datapack-wide by any fresh conversation
   (`memory_get_all(promoted=true)`), which is the channel the live
   Detector uses. Semantic `memory_search` / `context_search` over
   `memory_add` content returned no hits in any tested configuration
   (agent-scoped, cross-agent, short/exact queries) minutes after writing,
   so the live demo does not rely on them; the local client keeps the
   search-first interface for the offline story.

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
fraudtrace/live_check.py   live MCP discovery (tools/list + datapack_list)
fraudtrace/live_demo.py    the same story against live Meko Cloud
fraudtrace/probe_search.py which live retrieval routes actually work
data/cases.json            demo incidents (synthetic, .example domains)
tests/test_fraudtrace.py   gate, recall, control, evidence tests
```

All incidents are synthetic; domains use `.example` and the wallet is a
dummy address. No real user data is used anywhere.
