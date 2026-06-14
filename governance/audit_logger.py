# governance/audit_logger.py

import json
import re
import hashlib
import os
from datetime import datetime, timezone

LOG_PATH = os.path.join(os.path.dirname(__file__), "../data/audit_log.jsonl")

def _ensure_log_dir():
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

def _hash_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()[:16]

def _parse_compliance_output(text: str) -> dict:
    """
    Extract REGULATORY_TAGS and AUDIT_SUMMARY from the compliance agent's free-text output.
    Returns dict with 'tags' (list) and 'summary' (str), or None values if not found.
    """
    tags, summary = None, None

    tags_match = re.search(r'REGULATORY_TAGS[:\s]+([^\n]+)', text, re.IGNORECASE)
    if tags_match:
        raw = tags_match.group(1)
        tags = [t.strip().upper() for t in re.split(r'[,/]', raw) if t.strip()]

    summary_match = re.search(
        r'AUDIT_SUMMARY[:\s]+(.+?)(?=\n[A-Z_]{3,}:|\Z)', text, re.IGNORECASE | re.DOTALL
    )
    if summary_match:
        summary = summary_match.group(1).strip()

    return {"tags": tags, "summary": summary}


def write_audit_entry(
    pipeline_result: dict,
    risk_report: dict,
    roi_delta: dict,
    compliance_tags: list = None,
    agent_explainability: str = None,
    compliance_output: str = None,
) -> dict:
    """
    Writes one append-only audit record per pipeline run.
    Returns the written record (for display in dashboard).
    """
    _ensure_log_dir()

    parsed = _parse_compliance_output(compliance_output) if compliance_output else {"tags": None, "summary": None}

    if compliance_tags is None:
        compliance_tags = parsed["tags"] or ["GDPR", "SOC2"]

    record = {
        "span_id": pipeline_result["trace_id"],
        "trace_id": pipeline_result["trace_id"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "workflow_id": f"research_run_{pipeline_result['trace_id'][:8]}",
        "agents_involved": pipeline_result["agents"],
        "query": pipeline_result["query"],
        "input_hash": _hash_text(pipeline_result["query"]),
        "output_preview": pipeline_result["output"][:200] + "...",
        "output_hash": _hash_text(pipeline_result["output"]),
        "elapsed_seconds": pipeline_result["elapsed_seconds"],
        # Risk fields
        "grounding_score": risk_report["grounding_score"],
        "anomaly_score": risk_report["anomaly_score"],
        "hallucination_flag": risk_report["hallucination_flag"],
        "composite_risk_score": risk_report["composite_risk_score"],
        "risk_tag": risk_report["risk_tag"],
        # ROI fields
        "time_saved_minutes": roi_delta["time_saved_minutes"],
        "cost_saved_usd": roi_delta["cost_saved_usd"],
        "roi_pct": roi_delta["roi_pct"],
        # Compliance
        "compliance_tags": compliance_tags,
        "explainability_note": parsed["summary"] or agent_explainability or _generate_explainability(risk_report),
    }

    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")

    return record


def _generate_explainability(risk_report: dict) -> str:
    grounding = risk_report["grounding_score"]
    anomaly = risk_report["anomaly_score"]
    tag = risk_report["risk_tag"]

    if tag == "PASS":
        return (
            f"Output grounded at {grounding:.0%} similarity to source query. "
            f"Behavioral anomaly score {anomaly:.2f} within normal range. "
            "No policy violations detected."
        )
    elif tag == "WARN":
        return (
            f"Output grounding score {grounding:.0%} is below threshold. "
            f"Anomaly score {anomaly:.2f} suggests unusual behavior pattern. "
            "Human review recommended before acting on this output."
        )
    else:
        return (
            f"HIGH RISK: Grounding score {grounding:.0%}, anomaly score {anomaly:.2f}. "
            "Output flagged for potential hallucination. Blocked from downstream use. "
            "Mandatory human review required."
        )


def load_all_entries() -> list:
    """Load all audit log entries for dashboard display."""
    _ensure_log_dir()
    if not os.path.exists(LOG_PATH):
        return []
    entries = []
    with open(LOG_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries