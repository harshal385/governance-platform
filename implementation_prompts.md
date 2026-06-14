# Implementation Prompts — Autonomous Agent Governance & Observability Platform

> One focused prompt per feature. Paste each prompt into your AI coding assistant exactly as written. Execute them in order.

---

## Prompt 1 — Environment Setup

```
Set up a Python project called `governance-platform` for an AI agent governance system.

Do the following:
1. Create the full folder structure:
   governance-platform/
   ├── agents/
   │   ├── __init__.py
   │   └── tools.py
   ├── governance/
   │   └── __init__.py
   ├── dashboard/
   │   └── __init__.py
   ├── data/              ← leave empty, will be auto-created at runtime
   ├── .env
   ├── requirements.txt
   └── README.md

2. Write requirements.txt with these exact pinned versions:
   crewai==0.28.8
   langsmith==0.1.77
   openai==1.30.1
   scikit-learn==1.4.2
   sentence-transformers==2.7.0
   streamlit==1.35.0
   python-dotenv==1.0.1
   pandas==2.2.2
   numpy==1.26.4
   plotly==5.22.0

3. Write a .env template with these keys (leave values blank):
   OPENAI_API_KEY=
   LANGCHAIN_API_KEY=
   LANGCHAIN_TRACING_V2=true
   LANGCHAIN_PROJECT=governance-mvp

4. Write a README.md with:
   - Project title: "Agent Governance & Observability Platform"
   - One-line description
   - Setup instructions: create venv, activate, pip install -r requirements.txt, fill .env
   - Run instructions: python run.py "<query>" then streamlit run dashboard/app.py

Output: all files written to disk. Do not install packages yet — just create the files.
```

---

## Prompt 2 — CrewAI Agent Pipeline

```
Create the file `agents/crew_pipeline.py` for a 3-agent CrewAI research pipeline with LangSmith tracing.

Requirements:
- Import: os, time, uuid, dotenv, crewai (Agent, Task, Crew, Process), langsmith (traceable)
- Call load_dotenv() at the top
- Define three CrewAI agents at module level (not inside a function):
    1. `researcher` — role: "Research Specialist", goal: find accurate sourced information, backstory: meticulous analyst who only reports well-supported facts and cites sources, verbose=True, allow_delegation=False
    2. `analyst` — role: "Data Analyst", goal: analyse findings and extract key insights with numbers, backstory: senior analyst who validates data and flags inconsistencies, verbose=True, allow_delegation=False
    3. `reporter` — role: "Report Writer", goal: write concise structured executive reports, backstory: C-suite writer who includes a risk disclaimer for uncertain data, verbose=True, allow_delegation=False

- Define a function `build_tasks(query: str) -> list` that builds three Task objects:
    - research_task: assigned to researcher, asks to research the query and return facts with sources; if data can't be verified say so explicitly. expected_output: "Bullet list of researched facts with source references"
    - analysis_task: assigned to analyst, identifies top 3 insights and confidence level (High/Medium/Low), flags uncertain claims with [UNCERTAIN]. expected_output: "Structured analysis with insights and confidence flags"
    - report_task: assigned to reporter, writes Executive Summary + Key Findings (3 bullets) + Risk Notes + Recommendation, under 300 words. expected_output: "Formatted executive report under 300 words"

- Define a function `run_pipeline(query: str) -> dict` decorated with @traceable(name="governance-crew-run"):
    - Generates a trace_id with uuid4
    - Records start_time
    - Calls build_tasks(query)
    - Creates a Crew with the 3 agents, 3 tasks, Process.sequential, verbose=True
    - Calls crew.kickoff()
    - Returns a dict with keys: trace_id, query, output (str of result), elapsed_seconds (rounded 2dp), agents (list of agent role names), task_count (int)

Add a docstring to run_pipeline explaining that LangSmith automatically captures all LLM calls inside the @traceable decorator.

Output: complete file agents/crew_pipeline.py. No placeholder comments — full working code only.
```

---

## Prompt 3 — Risk Scorer (Hallucination + Anomaly Detection)

```
Create the file `governance/risk_scorer.py` that scores AI agent output for risk using two independent methods: cosine similarity grounding and Isolation Forest anomaly detection.

Requirements:

IMPORTS: numpy, sentence_transformers (SentenceTransformer), sklearn.ensemble (IsolationForest)

MODULE-LEVEL SETUP:
- Load SentenceTransformer("all-MiniLM-L6-v2") into a variable called `embedder`
- Define a numpy array `_SEED_VECTORS` with shape (8, 5) representing historical runs. Columns are: [token_count, latency_ms, task_count, grounding_score, semantic_score]. Include at least 6 normal vectors (token_count 95-140, latency 6000-9000, grounding 0.80-0.93) and 2 abnormal vectors (one with token_count=500, latency=30000, grounding=0.20; one with token_count=10, latency=1000, grounding=0.10)
- Instantiate `_iso_forest = IsolationForest(contamination=0.2, random_state=42)` and call `_iso_forest.fit(_SEED_VECTORS)`

FUNCTIONS (write all four):

1. `compute_grounding_score(output_text: str, query: str) -> float`
   - Encode both strings with the embedder
   - Compute cosine similarity: dot(a,b) / (norm(a) * norm(b))
   - Return rounded to 4 decimal places
   - Docstring: score < 0.5 suggests the output has drifted from the query (hallucination risk)

2. `compute_anomaly_score(output_text: str, query: str, elapsed_seconds: float, task_count: int) -> float`
   - token_count = len(output_text.split())
   - latency_ms = elapsed_seconds * 1000
   - grounding = compute_grounding_score(output_text, query)
   - semantic_score = cosine similarity between output_text and "This report summarises findings based on verified sources."
   - Build feature_vector = [[token_count, latency_ms, task_count, grounding, semantic_score]]
   - raw_score = _iso_forest.score_samples(feature_vector)[0]
   - normalised = round(1 - (raw_score + 0.5), 4), clipped to [0.0, 1.0]
   - Return normalised

3. `compute_hallucination_flag(grounding_score: float) -> bool`
   - Returns True if grounding_score < 0.5

4. `score_risk(output_text: str, query: str, elapsed_seconds: float, task_count: int) -> dict`
   - Calls all three functions above
   - composite = round((anomaly * 5) + ((1 - grounding) * 5), 2), capped at 10.0
   - risk_tag = "PASS" if composite < 3, "WARN" if < 6, else "BLOCK"
   - Returns dict with keys: grounding_score, anomaly_score, hallucination_flag, composite_risk_score, risk_tag

Output: complete file governance/risk_scorer.py. No placeholder code.
```

---

## Prompt 4 — Audit Logger

```
Create the file `governance/audit_logger.py` that writes append-only JSONL audit records and loads them for display.

Requirements:

IMPORTS: json, hashlib, os, datetime (datetime, timezone)

CONSTANTS:
- LOG_PATH = absolute path to "../data/audit_log.jsonl" relative to this file's location (use os.path.dirname(__file__))

PRIVATE HELPERS:
- `_ensure_log_dir()` — creates the data/ directory if it doesn't exist using os.makedirs with exist_ok=True
- `_hash_text(text: str) -> str` — returns "sha256:" + first 16 chars of SHA-256 hex digest of the text

MAIN FUNCTIONS:

1. `write_audit_entry(pipeline_result: dict, risk_report: dict, roi_delta: dict, compliance_tags: list = None) -> dict`
   - Default compliance_tags to ["GDPR", "SOC2"] if None
   - Build a record dict with ALL of these keys:
       span_id, trace_id (both from pipeline_result["trace_id"])
       timestamp (UTC ISO format)
       workflow_id ("research_run_" + first 8 chars of trace_id)
       agents_involved (pipeline_result["agents"])
       query (pipeline_result["query"])
       input_hash (_hash_text of the query)
       output_preview (first 200 chars of output + "...")
       output_hash (_hash_text of full output)
       elapsed_seconds
       grounding_score, anomaly_score, hallucination_flag, composite_risk_score, risk_tag (all from risk_report)
       time_saved_minutes, cost_saved_usd, roi_pct (all from roi_delta)
       compliance_tags
       explainability_note (result of _generate_explainability(risk_report))
   - Append the record as a JSON line to LOG_PATH
   - Return the record

2. `_generate_explainability(risk_report: dict) -> str`
   - If risk_tag is "PASS": return a message saying output is grounded at {grounding:.0%} similarity, anomaly score {anomaly:.2f} is within normal range, no policy violations
   - If "WARN": return a message saying grounding is below threshold, anomaly suggests unusual behavior, human review recommended
   - If "BLOCK": return a message flagging HIGH RISK, both scores, output flagged for hallucination, blocked from downstream use, mandatory human review required

3. `load_all_entries() -> list`
   - Calls _ensure_log_dir()
   - Returns [] if LOG_PATH doesn't exist
   - Reads every non-empty line, parses as JSON, returns list of dicts

Output: complete file governance/audit_logger.py.
```

---

## Prompt 5 — ROI Calculator

```
Create the file `governance/roi_calculator.py` that computes ROI per pipeline run by comparing agent execution time to a manual baseline.

Requirements:

MODULE-LEVEL CONSTANTS (at the top, not inside the function):
- BASELINE_MANUAL_MINUTES = 45.0   (how long a human analyst takes for the same task)
- PLATFORM_COST_PER_RUN_USD = 0.10  (estimated API cost per pipeline run)
- AVG_HOURLY_RATE_USD = 75.0        (average analyst hourly rate)

FUNCTION: `calculate_roi(elapsed_seconds: float) -> dict`
- agent_minutes = elapsed_seconds / 60.0
- time_saved_minutes = BASELINE_MANUAL_MINUTES - agent_minutes, rounded to 2dp
- time_saved_hours = time_saved_minutes / 60.0
- cost_saved_usd = time_saved_hours * AVG_HOURLY_RATE_USD, rounded to 2dp
- net_value = cost_saved_usd - PLATFORM_COST_PER_RUN_USD, rounded to 2dp
- roi_pct = (net_value / PLATFORM_COST_PER_RUN_USD) * 100, rounded to 1dp. If PLATFORM_COST_PER_RUN_USD is 0, set roi_pct = 0.0
- Return dict with keys: baseline_minutes, agent_minutes (rounded 2dp), time_saved_minutes (max 0), cost_saved_usd (max 0), platform_cost_usd, net_value_usd, roi_pct

Add a module-level docstring explaining the three constants and how to change them for different use cases.

Output: complete file governance/roi_calculator.py.
```

---

## Prompt 6 — Main Runner (Glue Script)

```
Create the file `run.py` at the project root. This script wires the four modules together and executes a full governed pipeline from the command line.

Requirements:

IMPORTS: sys, and the four project modules:
- from agents.crew_pipeline import run_pipeline
- from governance.risk_scorer import score_risk
- from governance.audit_logger import write_audit_entry
- from governance.roi_calculator import calculate_roi

FUNCTION: `main(query: str)`
- Print a header block: 60 "=" chars, "  GOVERNED PIPELINE RUN", "  Query: {query}", 60 "=" chars
- Step 1 — print "[1/4] Running CrewAI pipeline..." then call run_pipeline(query), print elapsed time
- Step 2 — print "[2/4] Scoring risk..." then call score_risk(output_text=result["output"], query=query, elapsed_seconds=result["elapsed_seconds"], task_count=result["task_count"]), print risk_tag and composite score
- Step 3 — print "[3/4] Calculating ROI..." then call calculate_roi(result["elapsed_seconds"]), print time_saved_minutes and cost_saved_usd
- Step 4 — print "[4/4] Writing audit log entry..." then call write_audit_entry(result, risk, roi), print the span_id
- Print a result summary block with: Risk tag + score, Grounding %, Time saved (minutes), Cost saved ($)
- End with: print "Open the dashboard: streamlit run dashboard/app.py"

`if __name__ == "__main__"` block:
- query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "Summarise the key risks in AI agent deployment for financial services in 2025"
- Call main(query)

Output: complete file run.py. All print statements must match the format above exactly.
```

---

## Prompt 7 — Streamlit Dashboard

```
Create the file `dashboard/app.py` — a Streamlit dashboard that reads the audit log and displays governance data in real time.

Requirements:

IMPORTS: streamlit, pandas, plotly.express, json, subprocess, sys, os. Also: from governance.audit_logger import load_all_entries

PAGE CONFIG:
- page_title: "Agent Governance Platform"
- page_icon: "🛡️"
- layout: "wide"

SECTION 1 — HEADER:
- st.title("🛡️ Agent Governance & Observability Platform")
- st.caption("Real-time monitoring, risk scoring, and audit trails for AI agent pipelines")

SECTION 2 — RUN PIPELINE INPUT:
- st.subheader("▶ Run a Governed Agent Pipeline")
- Two columns [4, 1]: left has st.text_input with default value "Summarise AI regulation developments in the EU in 2025", right has st.button("🚀 Run Pipeline")
- On button click: run subprocess [sys.executable, "run.py"] + query.split() with capture_output=True, cwd set to project root (two levels up from this file). Show st.success on returncode 0, else st.error + st.code(result.stderr). Call st.rerun() after.

SECTION 3 — LOAD DATA:
- Call load_all_entries(). If empty, show st.info and st.stop()
- Build DataFrame, parse "timestamp" as datetime, create df_sorted descending by timestamp

SECTION 4 — KPI CARDS (5 columns):
- Total Runs
- Flagged Events (risk_tag in ["WARN", "BLOCK"]) with delta in inverse color
- Hallucination Flags (hallucination_flag == True) with inverse delta
- Total Cost Saved ($) summed from cost_saved_usd
- Avg Risk Score (/10) with delta_color based on whether avg > 5

SECTION 5 — AGENT ACTIVITY TIMELINE:
- st.subheader("📋 Agent Activity Timeline")
- Iterate df_sorted rows. For each, create an st.expander with: emoji (✅/⚠️/🚨) + risk_tag + timestamp + risk score + first 60 chars of query
- Inside each expander, three columns:
    - Col 1 "Risk Analysis": three st.progress bars for grounding_score, anomaly_score (capped at 1.0), composite_risk_score/10. If hallucination_flag is True, show st.error
    - Col 2 "ROI": st.metric for time_saved_minutes and cost_saved_usd, caption comparing to 45 min manual baseline
    - Col 3 "Audit Record": st.code showing span_id (first 16 chars), input_hash, compliance_tags. st.caption for explainability_note

SECTION 6 — CHARTS (2x2 grid using st.columns):
- Chart 1 (line): Risk Score Over Time — composite_risk_score vs timestamp. Add horizontal dashed lines at y=3 (green, "PASS threshold") and y=6 (red, "BLOCK threshold")
- Chart 2 (pie): Risk Distribution — count of each risk_tag, color_discrete_map {"PASS": "#22c55e", "WARN": "#f59e0b", "BLOCK": "#ef4444"}
- Chart 3 (area): Cumulative Cost Saved ($) — cumsum of cost_saved_usd over time, color "#22c55e"
- Chart 4 (scatter): Grounding Score per Run — grounding_score vs timestamp, colored by risk_tag using same color map. Add horizontal dashed red line at y=0.5 ("Hallucination threshold")

SECTION 7 — RAW AUDIT LOG:
- st.subheader("📄 Raw Audit Log (JSONL)")
- st.checkbox("Show raw audit log") — if checked, show st.dataframe with columns: timestamp, span_id, risk_tag, composite_risk_score, grounding_score, anomaly_score, hallucination_flag, time_saved_minutes, cost_saved_usd, compliance_tags
- st.download_button to export df_sorted as JSON

Output: complete file dashboard/app.py. All section headers and labels must match exactly as specified.
```

---

## Prompt 8 — End-to-End Integration Test

```
I have a Python project called `governance-platform` with the following structure:
- agents/crew_pipeline.py     (CrewAI 3-agent pipeline with LangSmith tracing)
- governance/risk_scorer.py   (Isolation Forest + cosine similarity risk scorer)
- governance/audit_logger.py  (append-only JSONL audit logger)
- governance/roi_calculator.py (ROI calculator)
- run.py                       (glue script)
- dashboard/app.py             (Streamlit dashboard)

Do the following:
1. Write a test script `test_integration.py` that:
   - Imports run_pipeline from agents.crew_pipeline
   - Imports score_risk from governance.risk_scorer
   - Imports calculate_roi from governance.roi_calculator
   - Imports write_audit_entry, load_all_entries from governance.audit_logger
   - Runs a mock integration test WITHOUT calling the OpenAI API by:
       a. Constructing a fake pipeline_result dict manually (trace_id, query, output, elapsed_seconds=2.5, agents, task_count=3)
       b. Calling score_risk() with the fake output and query
       c. Calling calculate_roi(2.5)
       d. Calling write_audit_entry() with the fake data
       e. Calling load_all_entries() and asserting len > 0
       f. Printing "ALL TESTS PASSED" if no assertions fail

2. Write a `Makefile` with these targets:
   - `install`: pip install -r requirements.txt
   - `test`: python test_integration.py
   - `run`: python run.py "Summarise AI regulation in the EU for 2025"
   - `dashboard`: streamlit run dashboard/app.py
   - `clean`: remove data/audit_log.jsonl if it exists

3. Review run.py and check: does it correctly pass query, output, elapsed_seconds, and task_count to score_risk()? Does it pass all three dicts to write_audit_entry()? If anything is missing, fix it.

Output: test_integration.py, Makefile, and any fixes to run.py.
```

---

## Prompt 9 — LangSmith Tracing Verification

```
I have a governed CrewAI pipeline decorated with @traceable from LangSmith in agents/crew_pipeline.py.

Help me verify that LangSmith tracing is working correctly:

1. Explain exactly what the @traceable(name="governance-crew-run") decorator does — what data it captures, where it sends it, and what I will see in the LangSmith UI

2. Write a standalone Python script `verify_langsmith.py` that:
   - Loads .env with python-dotenv
   - Checks that LANGCHAIN_API_KEY and LANGCHAIN_TRACING_V2 are set, raises ValueError with a helpful message if not
   - Makes a simple @traceable call that does NOT call OpenAI — just returns {"status": "ok"}
   - Prints "LangSmith connection OK — check smith.langchain.com for the trace"

3. After running this script, tell me exactly where in the LangSmith UI I should look:
   - Which project the trace appears in
   - What the run is called
   - What fields are visible per trace (latency, token count, etc.)

4. List the 3 most common reasons LangSmith traces don't appear, and how to debug each one.

Output: verify_langsmith.py script and the written explanation.
```

---

## Prompt 10 — Demo Data Seeder (Hackathon Prep)

```
I need to populate my governance dashboard with realistic demo data before a hackathon presentation, without making real OpenAI API calls.

Create a script `seed_demo_data.py` that:

1. Imports write_audit_entry and load_all_entries from governance.audit_logger
2. Imports calculate_roi from governance.roi_calculator
3. Defines a list of 8 realistic seed records covering all three risk scenarios:
   - 4 PASS records (composite_risk_score < 3, grounding > 0.80, elapsed 30-60s)
   - 2 WARN records (composite 3-6, grounding 0.45-0.65, elapsed 25-40s)
   - 2 BLOCK records (composite > 6, grounding < 0.40, hallucination_flag=True, elapsed 90-120s)
4. For each seed record, construct a fake pipeline_result dict and a fake risk_report dict
5. Call calculate_roi() for each using that record's elapsed_seconds
6. Call write_audit_entry() for each
7. After writing all records, call load_all_entries() and print "Seeded {n} demo records to audit_log.jsonl"

Use realistic queries like:
- "Summarise AI regulation trends in the EU for 2025"
- "What are the top risks of deploying LLMs in healthcare?"
- "Analyse Q1 2025 revenue trends for cloud AI companies"
- "Summarise GDPR enforcement actions in 2025"

Timestamps should be spread across the past 24 hours (use datetime.now(timezone.utc) minus varying timedeltas).

Output: complete seed_demo_data.py. Running it should immediately make the Streamlit dashboard show a populated, realistic timeline.
```

---

## Prompt 11 — Post-MVP: PostgreSQL Migration

```
I have a working MVP that stores audit logs in a JSONL file at data/audit_log.jsonl.
I want to migrate storage to PostgreSQL for production without breaking the existing dashboard.

Do the following:

1. Add these to requirements.txt:
   psycopg2-binary==2.9.9
   sqlalchemy==2.0.30

2. Create `governance/db.py` with:
   - SQLAlchemy engine setup reading DATABASE_URL from environment
   - A table definition `audit_events` with columns matching every field in the current JSONL records (use the exact field names already in audit_logger.py)
   - A function `init_db()` that creates the table if it doesn't exist
   - A function `write_db_entry(record: dict)` that inserts one record
   - A function `load_db_entries() -> list` that returns all records as a list of dicts ordered by timestamp descending

3. Modify governance/audit_logger.py so that write_audit_entry() does both:
   - Still writes to JSONL (for backup)
   - Also calls write_db_entry() if DATABASE_URL is set in the environment. If DATABASE_URL is not set, skip silently and use JSONL only.

4. Modify governance/audit_logger.py so that load_all_entries() does:
   - If DATABASE_URL is set: call load_db_entries() and return results
   - Otherwise: read from JSONL as before

5. Add DATABASE_URL= to the .env template

The dashboard (dashboard/app.py) should require zero changes — it only calls load_all_entries().

Output: governance/db.py (complete), updated governance/audit_logger.py (show full file), updated .env template.
```

---

## Prompt 12 — Post-MVP: Policy Rules Engine

```
I want to add a configurable policy rules engine to my governance platform. Currently risk_tag is hardcoded (PASS/WARN/BLOCK based on composite score thresholds). I want these rules to be defined in a YAML file so non-engineers can change them.

Do the following:

1. Create `governance/policies.yaml` with these default rules:
   - block_if_composite_above: 6.0
   - warn_if_composite_above: 3.0
   - block_if_hallucination: true
   - block_if_grounding_below: 0.3
   - require_human_review_tags: ["BLOCK"]
   - compliance_required: ["GDPR", "SOC2"]
   - max_elapsed_seconds: 300   (flag as anomaly if pipeline takes > 5 min)

2. Create `governance/policy_engine.py` with:
   - A function `load_policies(path="governance/policies.yaml") -> dict` that reads the YAML
   - A function `apply_policies(risk_report: dict, elapsed_seconds: float, policies: dict) -> dict` that:
       - Takes the raw risk_report from score_risk()
       - Re-evaluates risk_tag based on the loaded YAML rules (YAML rules take precedence over the hardcoded thresholds in risk_scorer.py)
       - Adds a new field "policy_violations": list of strings describing which rules triggered
       - Adds "requires_human_review": bool
       - Returns the updated risk_report

3. Update run.py to:
   - Import load_policies and apply_policies
   - After calling score_risk(), call load_policies() then apply_policies(risk, result["elapsed_seconds"], policies)
   - Pass the policy-updated risk report to write_audit_entry()

4. Update governance/audit_logger.py to include policy_violations and requires_human_review in the written record (add them to the record dict in write_audit_entry())

5. Update dashboard/app.py to show policy_violations (if any) as st.warning() items inside the expander Col 1 section

Output: governance/policies.yaml, governance/policy_engine.py (complete), updated run.py and audit_logger.py and app.py (show changed sections only with clear markers).
```

---

## Build Order Quick Reference

| Prompt | Feature | File(s) Created | Est. Time |
|--------|---------|----------------|-----------|
| 1 | Environment setup | folder structure, .env, requirements.txt, README | 15 min |
| 2 | CrewAI pipeline | agents/crew_pipeline.py | 30 min |
| 3 | Risk scorer | governance/risk_scorer.py | 45 min |
| 4 | Audit logger | governance/audit_logger.py | 20 min |
| 5 | ROI calculator | governance/roi_calculator.py | 10 min |
| 6 | Main runner | run.py | 15 min |
| 7 | Streamlit dashboard | dashboard/app.py | 60 min |
| 8 | Integration test | test_integration.py, Makefile | 20 min |
| 9 | LangSmith verification | verify_langsmith.py | 15 min |
| 10 | Demo data seeder | seed_demo_data.py | 15 min |
| 11 | PostgreSQL migration | governance/db.py + updates | 45 min |
| 12 | Policy rules engine | governance/policies.yaml, policy_engine.py + updates | 45 min |

**MVP (Prompts 1–8): ~4 hours**  
**Demo-ready (add Prompt 9–10): +30 min**  
**Production-ready (add Prompts 11–12): +90 min**
