# dashboard/app.py

import streamlit as st
import pandas as pd
import plotly.express as px
import json
import subprocess
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from governance.audit_logger import load_all_entries
from agents.reporting_pipeline import run_weekly_report

# ── Page Config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Agent Governance Platform",
    page_icon="🛡️",
    layout="wide",
)

# ── Header ─────────────────────────────────────────────────────────────────────
st.title("🛡️ Agent Governance & Observability Platform")
st.caption("Real-time monitoring, risk scoring, and audit trails for AI agent pipelines")

# ── Run New Pipeline ────────────────────────────────────────────────────────────
st.subheader("▶ Run a Governed Agent Pipeline")

col_input, col_btn = st.columns([4, 1])
with col_input:
    query = st.text_input(
        "Research Query",
        value="Summarise AI regulation developments in the EU in 2025",
        label_visibility="collapsed",
    )
with col_btn:
    run_clicked = st.button("🚀 Run Pipeline", use_container_width=True)

if run_clicked and query:
    with st.spinner("Running CrewAI pipeline + governance checks..."):
        result = subprocess.run(
            [sys.executable, "run.py"] + query.split(),
            capture_output=True, text=True,
            cwd=os.path.dirname(os.path.dirname(__file__))
        )
    if result.returncode == 0:
        st.success("Pipeline complete. Audit log updated.")
    else:
        st.error("Pipeline failed. Check terminal for details.")
        st.code(result.stderr)
    st.rerun()

col_brief, _ = st.columns([1, 3])
with col_brief:
    brief_clicked = st.button("📋 Generate Weekly Brief", use_container_width=True)

if brief_clicked:
    with st.spinner("Generating governance brief..."):
        brief_text = run_weekly_report()
    st.session_state["weekly_brief"] = brief_text

if "weekly_brief" in st.session_state:
    with st.expander("📋 Weekly Governance Brief", expanded=True):
        st.markdown(st.session_state["weekly_brief"])
        st.download_button(
            label="📥 Download Brief",
            data=st.session_state["weekly_brief"],
            file_name="weekly_governance_brief.md",
            mime="text/markdown",
        )

st.divider()

# ── Load Data ───────────────────────────────────────────────────────────────────
entries = load_all_entries()

if not entries:
    st.info("No pipeline runs yet. Run your first query above.")
    st.stop()

df = pd.DataFrame(entries)
df["timestamp"] = pd.to_datetime(df["timestamp"])
df_sorted = df.sort_values("timestamp", ascending=False)

# ── KPI Cards ───────────────────────────────────────────────────────────────────
st.subheader("📊 Platform Summary")

k1, k2, k3, k4, k5 = st.columns(5)

total_runs = len(df)
flagged = len(df[df["risk_tag"].isin(["WARN", "BLOCK"])])
hallucinations = len(df[df["hallucination_flag"] == True])
total_saved = df["cost_saved_usd"].sum()
avg_risk = df["composite_risk_score"].mean()

k1.metric("Total Runs", total_runs)
k2.metric("Flagged Events", flagged,
          delta=f"{flagged} need review" if flagged else None, delta_color="inverse")
k3.metric("Hallucination Flags", hallucinations, delta_color="inverse")
k4.metric("Total Cost Saved", f"${total_saved:.2f}")
k5.metric("Avg Risk Score", f"{avg_risk:.1f}/10",
          delta_color="inverse" if avg_risk > 5 else "normal")

st.divider()

# ── Agent Activity Timeline ──────────────────────────────────────────────────────
st.subheader("📋 Agent Activity Timeline")

COLOR_MAP = {"PASS": "#22c55e", "WARN": "#f59e0b", "BLOCK": "#ef4444"}

for _, row in df_sorted.iterrows():
    tag_emoji = {"PASS": "✅", "WARN": "⚠️", "BLOCK": "🚨"}.get(row["risk_tag"], "❓")

    with st.expander(
        f"{tag_emoji} **{row['risk_tag']}** | {row['timestamp'].strftime('%H:%M:%S')} | "
        f"Risk: {row['composite_risk_score']}/10 | "
        f"Query: {row['query'][:60]}...",
        expanded=False,
    ):
        c1, c2, c3 = st.columns(3)

        with c1:
            st.markdown("**Risk Analysis**")
            st.progress(row["grounding_score"],
                        text=f"Grounding: {row['grounding_score']:.0%}")
            st.progress(min(1.0, row["anomaly_score"]),
                        text=f"Anomaly: {row['anomaly_score']:.2f}")
            st.progress(row["composite_risk_score"] / 10,
                        text=f"Composite Risk: {row['composite_risk_score']}/10")
            if row["hallucination_flag"]:
                st.error("⚠️ Hallucination flag raised")

        with c2:
            st.markdown("**ROI**")
            st.metric("Time Saved", f"{row['time_saved_minutes']} min")
            st.metric("Cost Saved", f"${row['cost_saved_usd']}")
            st.caption(f"Agent completed in {row.get('elapsed_seconds', '?')}s "
                       f"vs 45 min manual baseline")

        with c3:
            st.markdown("**Audit Record**")
            st.code(f"Span ID: {row['span_id'][:16]}...\n"
                    f"Input hash: {row['input_hash']}\n"
                    f"Compliance: {', '.join(row['compliance_tags'])}")
            st.caption(f"**Explainability:** {row['explainability_note']}")

st.divider()

# ── Charts ──────────────────────────────────────────────────────────────────────
st.subheader("📈 Analytics")

ch1, ch2 = st.columns(2)

with ch1:
    fig_risk = px.line(
        df_sorted.sort_values("timestamp"),
        x="timestamp", y="composite_risk_score",
        title="Risk Score Over Time",
        labels={"composite_risk_score": "Risk Score (0-10)", "timestamp": "Time"},
        color_discrete_sequence=["#f59e0b"],
    )
    fig_risk.add_hline(y=3, line_dash="dash", line_color="green",
                        annotation_text="PASS threshold")
    fig_risk.add_hline(y=6, line_dash="dash", line_color="red",
                        annotation_text="BLOCK threshold")
    st.plotly_chart(fig_risk, use_container_width=True)

with ch2:
    risk_counts = df["risk_tag"].value_counts().reset_index()
    risk_counts.columns = ["Risk Tag", "Count"]
    fig_pie = px.pie(
        risk_counts, names="Risk Tag", values="Count",
        title="Risk Distribution",
        color="Risk Tag",
        color_discrete_map=COLOR_MAP,
    )
    st.plotly_chart(fig_pie, use_container_width=True)

ch3, ch4 = st.columns(2)

with ch3:
    df_asc = df.sort_values("timestamp")
    df_asc["cumulative_saved"] = df_asc["cost_saved_usd"].cumsum()
    fig_roi = px.area(
        df_asc, x="timestamp", y="cumulative_saved",
        title="Cumulative Cost Saved ($)",
        labels={"cumulative_saved": "USD Saved", "timestamp": "Time"},
        color_discrete_sequence=["#22c55e"],
    )
    st.plotly_chart(fig_roi, use_container_width=True)

with ch4:
    fig_ground = px.scatter(
        df, x="timestamp", y="grounding_score",
        color="risk_tag",
        color_discrete_map=COLOR_MAP,
        title="Grounding Score per Run",
        labels={"grounding_score": "Grounding Score", "timestamp": "Time"},
    )
    fig_ground.add_hline(y=0.5, line_dash="dash", line_color="red",
                          annotation_text="Hallucination threshold")
    st.plotly_chart(fig_ground, use_container_width=True)

st.divider()

# ── Raw Audit Log ────────────────────────────────────────────────────────────────
st.subheader("📄 Raw Audit Log (JSONL)")

if st.checkbox("Show raw audit log"):
    st.dataframe(
        df_sorted[[
            "timestamp", "span_id", "risk_tag", "composite_risk_score",
            "grounding_score", "anomaly_score", "hallucination_flag",
            "time_saved_minutes", "cost_saved_usd", "compliance_tags"
        ]],
        use_container_width=True,
    )

    st.download_button(
        label="📥 Download audit_log.json",
        data=df_sorted.to_json(orient="records", indent=2),
        file_name="audit_log_export.json",
        mime="application/json",
    )