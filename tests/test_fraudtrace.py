import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fraudtrace.agents import DetectorAgent, PromotionGate, TriageAgent
from fraudtrace.meko_client import LocalMekoClient

CASES = {c["id"]: c["text"] for c in json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "cases.json")))}


def make(tmp_path):
    return LocalMekoClient(str(tmp_path / "meko.json"))


def test_promotion_gate_blocks_unshared_memory(tmp_path):
    meko = make(tmp_path)
    r1 = TriageAgent(meko).solve("INC-001", CASES["INC-001"])
    # Still private: a fresh Detector must NOT see it.
    det = DetectorAgent(meko)
    r = det.solve("INC-002", CASES["INC-002"])
    assert r["hits"] == []
    assert not r["linked_to_prior"]
    # After governed promotion it becomes visible.
    PromotionGate(meko).approve(r1["memory_id"])


def test_fresh_detector_recalls_shared_attacker(tmp_path):
    meko = make(tmp_path)
    r1 = TriageAgent(meko).solve("INC-001", CASES["INC-001"])
    PromotionGate(meko).approve(r1["memory_id"])
    r2 = DetectorAgent(meko).solve("INC-002", CASES["INC-002"])
    assert r2["linked_to_prior"]
    assert "0x1234567890abcdef1234567890abcdef12345678" in json.dumps(r2["links"])


def test_control_without_memory_misses_link(tmp_path):
    meko = make(tmp_path)
    r1 = TriageAgent(meko).solve("INC-001", CASES["INC-001"])
    PromotionGate(meko).approve(r1["memory_id"])
    r = DetectorAgent(meko, use_memory=False).solve("INC-002", CASES["INC-002"])
    assert not r["linked_to_prior"]


def test_promotion_requires_evidence(tmp_path):
    meko = make(tmp_path)
    item = meko.write_memory(author="triage", text="no evidence case", signals={}, evidence="")
    try:
        PromotionGate(meko).approve(item.id)
        raise AssertionError("promotion without evidence must fail")
    except ValueError:
        pass
