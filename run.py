# run.py

import sys
import re
from agents.crew_pipeline import run_pipeline
from governance.risk_scorer import score_risk
from governance.audit_logger import write_audit_entry
from governance.roi_calculator import calculate_roi


def main(query: str):
    print(f"\n{'='*60}")
    print(f"  GOVERNED PIPELINE RUN")
    print(f"  Query: {query}")
    print(f"{'='*60}\n")

    # Step 1: Run the agent pipeline
    print("[1/4] Running CrewAI pipeline with Gemini...")
    result = run_pipeline(query)
    print(f"      Done in {result['elapsed_seconds']}s\n")

    # Step 2: Score risk
    print("[2/4] Scoring risk...")
    # Extract UNCERTAINTY_SIGNALS count from monitoring output if present
    uncertainty_signals = 0
    match = re.search(r'UNCERTAINTY_SIGNALS["\s:]+([0-9]+)', result.get("monitoring_output", ""), re.IGNORECASE)
    if match:
        uncertainty_signals = int(match.group(1))

    risk = score_risk(
        output_text=result["output"],
        query=query,
        elapsed_seconds=result["elapsed_seconds"],
        task_count=result["task_count"],
        uncertainty_signals=uncertainty_signals,
    )
    print(f"      Risk tag: {risk['risk_tag']}  |  Composite: {risk['composite_risk_score']}/10\n")

    # Step 3: Calculate ROI
    print("[3/4] Calculating ROI...")
    roi = calculate_roi(result["elapsed_seconds"])
    print(f"      Time saved: {roi['time_saved_minutes']} min  |  Cost saved: ${roi['cost_saved_usd']}\n")

    # Step 4: Write audit log
    print("[4/4] Writing audit log entry...")
    entry = write_audit_entry(
        result, risk, roi,
        agent_explainability=result.get("risk_verdict_output") or None,
        compliance_output=result.get("compliance_output") or None,
    )
    print(f"      Audit entry written: {entry['span_id']}\n")

    print("=" * 60)
    print(f"  RESULT SUMMARY")
    print(f"  Risk:      {risk['risk_tag']} ({risk['composite_risk_score']}/10)")
    print(f"  Grounding: {risk['grounding_score']:.0%}")
    print(f"  Time saved: {roi['time_saved_minutes']} minutes")
    print(f"  Cost saved: ${roi['cost_saved_usd']}")
    print("=" * 60)
    print("\nOpen the dashboard: streamlit run dashboard/app.py\n")


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else \
        "Summarise the key risks in AI agent deployment for financial services in 2025"
    main(query)
