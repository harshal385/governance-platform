# agents/reporting_pipeline.py

import json
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process

from governance.audit_logger import load_all_entries

load_dotenv()

_LLM = "gemini/gemini-2.5-flash"

# ── Agent Definition ────────────────────────────────────────────────────────────

reporting_agent = Agent(
    role="Governance Reporting Analyst",
    goal="Synthesize the week's pipeline run data into a CIO-ready governance brief with risk trends, ROI summary, and recommended actions",
    backstory="""You are the strategic reporting layer of the governance platform.
    Every week you read all audit log entries from the past 7 days and produce 
    a structured governance brief that a CIO or Head of AI can present to the board.
    You translate raw numbers into business narrative: what risks appeared, 
    how much value was generated, where human review was required, and what to watch next week.
    You write like a management consultant — precise, confident, no filler.
    You always end with 3 specific recommended actions ranked by priority.""",
    verbose=True,
    allow_delegation=False,
    llm=_LLM,
)


# ── Aggregation ─────────────────────────────────────────────────────────────────

def _aggregate_weekly(entries: list) -> dict:
    """Reduce audit log entries from the past 7 days into a summary dict."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    week = [
        e for e in entries
        if datetime.fromisoformat(e["timestamp"]) >= cutoff
    ]

    if not week:
        return {"error": "No pipeline runs in the past 7 days."}

    total = len(week)
    tag_counts = {"PASS": 0, "WARN": 0, "BLOCK": 0}
    for e in week:
        tag_counts[e.get("risk_tag", "PASS")] += 1

    total_time_saved = round(sum(e.get("time_saved_minutes", 0) for e in week) / 60, 2)
    total_cost_saved = round(sum(e.get("cost_saved_usd", 0) for e in week), 2)
    avg_roi = round(sum(e.get("roi_pct", 0) for e in week) / total, 1)

    # Outlier runs
    highest_risk = max(week, key=lambda e: e.get("composite_risk_score", 0))
    lowest_grounding = min(week, key=lambda e: e.get("grounding_score", 1))

    compliance_sets = [set(e.get("compliance_tags", [])) for e in week]
    all_tags = set().union(*compliance_sets)

    return {
        "period": "last 7 days",
        "total_runs": total,
        "pass_count": tag_counts["PASS"],
        "warn_count": tag_counts["WARN"],
        "block_count": tag_counts["BLOCK"],
        "pass_rate_pct": round(tag_counts["PASS"] / total * 100, 1),
        "warn_rate_pct": round(tag_counts["WARN"] / total * 100, 1),
        "block_rate_pct": round(tag_counts["BLOCK"] / total * 100, 1),
        "total_time_saved_hours": total_time_saved,
        "total_cost_saved_usd": total_cost_saved,
        "average_roi_pct": avg_roi,
        "compliance_tags_seen": sorted(all_tags),
        "highest_risk_run": {
            "query": highest_risk.get("query", "")[:80],
            "risk_score": highest_risk.get("composite_risk_score"),
            "risk_tag": highest_risk.get("risk_tag"),
            "timestamp": highest_risk.get("timestamp"),
        },
        "lowest_grounding_run": {
            "query": lowest_grounding.get("query", "")[:80],
            "grounding_score": lowest_grounding.get("grounding_score"),
            "timestamp": lowest_grounding.get("timestamp"),
        },
    }


# ── Runner ──────────────────────────────────────────────────────────────────────

def run_weekly_report() -> str:
    """
    Aggregates the last 7 days of audit log entries, injects the summary into
    the reporting task, runs the single-agent crew, and returns the brief as a string.
    """
    entries = load_all_entries()
    summary = _aggregate_weekly(entries)

    if "error" in summary:
        return summary["error"]

    weekly_summary_json = json.dumps(summary, indent=2)

    reporting_task = Task(
        description=f"""You have been provided with a summary of all pipeline runs from the past 7 days:
        {weekly_summary_json}

        Produce a Weekly Governance Brief with these sections:

        1. EXECUTIVE HEADLINE (1 sentence): The single most important thing leadership needs to know this week.

        2. PIPELINE PERFORMANCE:
           - Total runs, PASS rate %, WARN rate %, BLOCK rate %
           - Most common risk trigger this week
           - Any single run that stands out (highest risk score, longest latency, lowest grounding)

        3. ROI SUMMARY:
           - Total time saved (hours)
           - Total cost saved (USD)
           - Average ROI % across all runs
           - Any runs where ROI was negative or low — explain why

        4. COMPLIANCE STATUS:
           - How many BLOCK events occurred (potential incidents)?
           - Were any queries touching HIPAA or financial data? How were they handled?
           - Is the audit log complete and tamper-evident? (Yes / No — with reason if No)

        5. RISK TREND:
           - Is risk increasing, decreasing, or stable week-over-week?
           - Any pattern in what types of queries trigger WARN or BLOCK?

        6. RECOMMENDED ACTIONS (exactly 3, ranked by urgency):
           Action 1 — URGENT (do this week)
           Action 2 — IMPORTANT (do this month)
           Action 3 — STRATEGIC (do this quarter)

        Tone: Executive. Factual. Direct. Under 500 words total.
        """,
        agent=reporting_agent,
        expected_output="Weekly Governance Brief with all 6 sections, under 500 words",
    )

    crew = Crew(
        agents=[reporting_agent],
        tasks=[reporting_task],
        process=Process.sequential,
        verbose=True,
    )

    result = crew.kickoff()
    task_outputs = result.tasks_output if hasattr(result, "tasks_output") else []
    return str(task_outputs[0]) if task_outputs else str(result)
