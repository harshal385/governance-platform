# governance/roi_calculator.py

BASELINE_MANUAL_MINUTES = 45.0   # How long a human takes for this research task
PLATFORM_COST_PER_RUN_USD = 0.10 # Estimated API cost per pipeline run
AVG_HOURLY_RATE_USD = 75.0       # Average analyst hourly rate


def calculate_roi(elapsed_seconds: float) -> dict:
    """
    Compares agent run time vs manual baseline.
    Returns time saved, cost saved, and ROI %.
    """
    agent_minutes = elapsed_seconds / 60.0
    time_saved_minutes = round(BASELINE_MANUAL_MINUTES - agent_minutes, 2)
    time_saved_hours = time_saved_minutes / 60.0

    cost_saved_usd = round(time_saved_hours * AVG_HOURLY_RATE_USD, 2)
    net_value = round(cost_saved_usd - PLATFORM_COST_PER_RUN_USD, 2)

    if PLATFORM_COST_PER_RUN_USD > 0:
        roi_pct = round((net_value / PLATFORM_COST_PER_RUN_USD) * 100, 1)
    else:
        roi_pct = 0.0

    return {
        "baseline_minutes": BASELINE_MANUAL_MINUTES,
        "agent_minutes": round(agent_minutes, 2),
        "time_saved_minutes": max(0, time_saved_minutes),
        "cost_saved_usd": max(0, cost_saved_usd),
        "platform_cost_usd": PLATFORM_COST_PER_RUN_USD,
        "net_value_usd": net_value,
        "roi_pct": roi_pct,
    }