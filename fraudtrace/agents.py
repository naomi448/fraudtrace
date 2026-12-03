"""FraudTrace agents: Triage, Detector (search-before-solve), Explainer.

Signal extraction is deterministic (regex/rules) on purpose: judges score the
Meko workflow, and a deterministic core makes tests exact and the demo
retake-proof. No LLM key is required.
"""
from __future__ import annotations

import json
import re

DOMAIN_RE = re.compile(r"\b(?:[a-z0-9-]+\.)+(?:example|com|net|io|xyz|top|site)\b", re.I)
WALLET_RE = re.compile(r"\b0x[a-fA-F0-9]{40}\b")
IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b")

TACTICS = {
    "wallet drainer": ["drainer", "approve all", "sign this transaction"],
    "fake support": ["support agent", "dm me", "helpdesk"],
    "seed phrase theft": ["seed phrase", "recovery phrase", "validate your wallet"],
    "fake airdrop": ["airdrop", "claim now", "free tokens"],
}


def extract_signals(text: str) -> dict:
    low = text.lower()
    tactics = [name for name, keys in TACTICS.items() if any(k in low for k in keys)]
    return {
        "domains": sorted(set(d.lower() for d in DOMAIN_RE.findall(text))),
        "wallets": sorted(set(w.lower() for w in WALLET_RE.findall(text))),
        "ips": sorted(set(IP_RE.findall(text))),
        "tactics": tactics,
    }


def signal_overlap(a: dict, b: dict) -> dict:
    out = {}
    for k in ("domains", "wallets", "ips", "tactics"):
        both = sorted(set(a.get(k, [])) & set(b.get(k, [])))
        if both:
            out[k] = both
    # Lookalike domains (same brand stem) count as a domain link too.
    stems_a = {d.split(".")[0].split("-")[-1] for d in a.get("domains", [])}
    stems_b = {d.split(".")[0].split("-")[-1] for d in b.get("domains", [])}
    stem = sorted(stems_a & stems_b)
    if stem and "domains" not in out:
        out["domain_stems"] = stem
    return out


class TriageAgent:
    name = "triage"

    def __init__(self, meko):
        self.meko = meko

    def solve(self, case_id: str, text: str) -> dict:
        signals = extract_signals(text)
        verdict = "FRAUD" if (signals["wallets"] and signals["tactics"]) else "REVIEW"
        memory_text = f"Case {case_id}: {text}"
        item = self.meko.write_memory(
            author=self.name, text=memory_text, signals=signals,
            evidence=f"verdict={verdict}; signals={json.dumps(signals)}",
        )
        return {"case": case_id, "verdict": verdict, "signals": signals,
                "memory_id": item.id, "scope": item.scope}


class PromotionGate:
    """Governed learning: an agent's private memory becomes shared knowledge
    only with evidence attached and an explicit approval."""

    def __init__(self, meko):
        self.meko = meko

    def approve(self, memory_id: str, approver: str = "human-reviewer"):
        return self.meko.promote(memory_id, promoted_by=approver)


class DetectorAgent:
    """A fresh agent that has never seen earlier cases. It MUST search Meko
    before solving; that single retrieval is the whole point of the product."""

    name = "detector"

    def __init__(self, meko, use_memory: bool = True):
        self.meko = meko
        self.use_memory = use_memory

    def solve(self, case_id: str, text: str) -> dict:
        signals = extract_signals(text)
        hits, links = [], {}
        if self.use_memory:
            hits = self.meko.context_search(text, scope="shared")
            for h in hits:
                ov = signal_overlap(signals, h["memory"]["signals"])
                if ov:
                    links[h["memory"]["id"]] = ov
        linked = bool(links)
        verdict = "FRAUD (same attacker as prior case)" if linked else (
            "FRAUD" if (signals["wallets"] and signals["tactics"]) else "REVIEW")
        return {"case": case_id, "verdict": verdict, "signals": signals,
                "searched_memory": self.use_memory,
                "hits": [{"id": h["memory"]["id"], "score": h["score"]} for h in hits],
                "links": links, "linked_to_prior": linked}


class ExplainerAgent:
    name = "explainer"

    def __init__(self, meko):
        self.meko = meko

    def token_report(self, retrieved_texts: list[str]) -> dict:
        def approx_tokens(s: str) -> int:
            return max(1, round(len(s) / 4))
        retrieved = sum(approx_tokens(t) for t in retrieved_texts)
        full = approx_tokens(self.meko.full_history_text()) if hasattr(self.meko, "full_history_text") else retrieved
        saving = round(100 * (1 - retrieved / full), 1) if full else 0.0
        return {"retrieved_tokens": retrieved, "full_history_tokens": full,
                "saving_percent": saving}

    def trace_report(self) -> list[dict]:
        return self.meko.traces()
