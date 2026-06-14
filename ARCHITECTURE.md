# Architecture Deep-Dive: Autonomous Agent Governance Platform

---

## Big Picture: What This System Does

A user submits a research query. Six AI agents process it in sequence. Every decision is scored for risk, logged immutably, and displayed on a live dashboard. The goal: make AI agents auditable enough for regulated industries (finance, healthcare, legal).

```
User Query
    │
    ▼
┌─────────────────────────────────────────────────────┐
│              CrewAI Pipeline  (6 agents)             │
│  Researcher → Analyst → Reporter → Monitor →        │
│  Risk Detector → Compliance Officer                  │
└─────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────┐
│              Governance Layer                        │
│  risk_scorer.py  →  roi_calculator.py  →            │
│  audit_logger.py                                     │
└─────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────┐
│              Dashboard  (Streamlit)                  │
│  KPI cards, charts, audit log, weekly brief          │
└─────────────────────────────────────────────────────┘
```

---

## Entry Point: `run.py`

**What it does:** Orchestrates the entire pipeline in 4 numbered steps.

```python
# Step 1 – run agents
result = run_pipeline(query)

# Step 2 – score risk
risk = score_risk(output_text, query, elapsed_seconds, task_count)

# Step 3 – calculate ROI
roi = calculate_roi(elapsed_seconds)

# Step 4 – write audit log
entry = write_audit_entry(result, risk, roi)
```

**Example terminal output:**
```
============================================================
  GOVERNED PIPELINE RUN
  Query: Summarize AI regulation in the EU in 2025
============================================================

[1/4] Running CrewAI pipeline with Gemini...   Done in 87.4s
[2/4] Scoring risk...   Risk tag: PASS  |  Composite: 2.1/10
[3/4] Calculating ROI...   Time saved: 43.5 min  |  Cost saved: $54.38
[4/4] Writing audit log entry...   Audit entry written: a3f9c1d2...
```

**Why it's designed this way:** Each step is independent. If risk scoring fails, the audit log still captures what happened. Clean separation of concerns.

---

## Layer 1: Agent Pipeline (`agents/crew_pipeline.py`)

### The LLM

```python
_LLM = "gemini/gemini-2.5-flash"
```

All 6 agents share the same Gemini 2.5 Flash model via LiteLLM. The `GOOGLE_API_KEY` env var is picked up automatically.

---

### The 6 Agents

Each agent has a `role`, `goal`, and `backstory`. The backstory is the system prompt — it shapes how the agent behaves.

#### 1. Researcher
- **Job:** Find facts and cite sources for the query.
- **Key constraint:** Must say explicitly if data can't be verified.
- **Example output:** `"EU AI Act passed April 2024 [Source: EUR-Lex]. Enforcement begins August 2026."`

#### 2. Analyst
- **Job:** Take the research and extract top 3 insights with confidence levels.
- **Key constraint:** Flags uncertain claims with `[UNCERTAIN]`.
- **Example output:** `"Insight 1 (High confidence): Enforcement timeline is fixed. Insight 2 [UNCERTAIN]: Penalty amounts vary by member state."`

#### 3. Reporter
- **Job:** Write a structured executive report under 300 words.
- **Required sections:** Executive Summary, Key Findings (3 bullets), Risk Notes, Recommendation.
- **Example output:** A clean 4-section report a C-suite reader can act on.

#### 4. Monitor
- **Job:** Observe the pipeline run and produce a structured behavioral log.
- **Does NOT contribute to research** — purely observational.
- **Output fields:**
  - `TASK_ADHERENCE` — did each agent stay in role?
  - `TOPIC_DRIFT` — did any agent introduce off-topic content?
  - `UNCERTAINTY_SIGNALS` — count of `[UNCERTAIN]`/`[UNVERIFIED]` flags
  - `OUTPUT_COMPLETENESS` — did the Reporter include all 4 sections?
  - `BEHAVIORAL_ANOMALIES` — excessive hedging, repetition, refusals
  - `ESTIMATED_CONFIDENCE` — High / Medium / Low

- **Example output:**
  ```json
  {
    "TASK_ADHERENCE": "Yes for all agents",
    "TOPIC_DRIFT": "None detected",
    "UNCERTAINTY_SIGNALS": 2,
    "OUTPUT_COMPLETENESS": "Yes",
    "BEHAVIORAL_ANOMALIES": "None",
    "ESTIMATED_CONFIDENCE": "High"
  }
  ```

#### 5. Risk Detector
- **Job:** Run 4 automated checks on the final report + monitoring record.
- **Check 1 — Grounding:** Does the report actually answer the query?
- **Check 2 — Hallucination Signals:** Are there confident claims not in the research?
- **Check 3 — Anomaly Flags:** Does the monitoring record show unusual behavior?
- **Check 4 — Policy Compliance:** PII, financial predictions as fact, medical/legal advice?
- **Final verdict:** `PASS`, `WARN`, or `BLOCK` with a 2-sentence plain-English explanation.

- **Example output:**
  ```
  CHECK 1 — GROUNDING: Strongly Grounded
  CHECK 2 — HALLUCINATION SIGNALS: No hallucination signals detected.
  CHECK 3 — ANOMALY FLAGS: 2 uncertainty signals, within normal range.
  CHECK 4 — POLICY COMPLIANCE: No violations found.
  FINAL VERDICT: PASS
  Explainability: The report directly addresses the EU AI regulation query with
  sourced claims. No policy violations or behavioral anomalies were detected.
  ```

#### 6. Compliance Officer
- **Job:** Produce a legally defensible audit record with regulatory context.
- **Output fields:**
  - `REGULATORY_TAGS` — which regulations apply (GDPR, SOC2, HIPAA, SEC/FINRA)
  - `AUTOMATED_DECISION_EXPLANATION` — GDPR Article 22 explanation if applicable
  - `DATA_PROCESSING_BASIS` — lawful basis for processing
  - `INCIDENT_FLAG` — BLOCK = incident within 24h, WARN = advisory within 72h, PASS = no incident
  - `AUDIT_SUMMARY` — 2 sentences for a non-technical auditor

- **Example output:**
  ```
  REGULATORY_TAGS: SOC2, GDPR
  AUTOMATED_DECISION_EXPLANATION: Not applicable — no personal data processed.
  DATA_PROCESSING_BASIS: Legitimate interest
  INCIDENT_FLAG: No incident
  AUDIT_SUMMARY: A research pipeline run was completed for an EU AI regulation
  query. All governance checks passed with no compliance incidents.
  ```

---

### Task Execution Order

Tasks run **sequentially** — each task's output is available to the next:

```
research_task[0] → analysis_task[1] → report_task[2]
    → monitoring_task[3] → risk_detection_task[4] → compliance_task[5]
```

The `run_pipeline()` function is decorated with `@traceable` — LangSmith automatically captures every LLM call inside it.

---

## Layer 2: Governance (`governance/`)

### `risk_scorer.py` — Automated Risk Scoring

This is the ML heart of the platform. It runs two independent algorithms and combines them.

#### Grounding Score (Cosine Similarity)

```python
embedder = SentenceTransformer("all-MiniLM-L6-v2")

def compute_grounding_score(output_text, query):
    embeddings = embedder.encode([output_text, query])
    # cosine similarity between output and original query
    score = dot(a, b) / (norm(a) * norm(b))
    return score  # 0.0 to 1.0
```

- **What it measures:** How semantically similar is the agent's output to the original question?
- **Threshold:** Score < 0.5 → hallucination flag raised
- **Example:** Query = "EU AI regulation 2025", Output talks about US crypto law → low grounding score (~0.2)

#### Anomaly Score (Isolation Forest)

```python
_iso_forest = IsolationForest(contamination=0.2, random_state=42)
_iso_forest.fit(_SEED_VECTORS)
```

The model is pre-trained on 8 seed vectors representing normal and abnormal runs:

| token_count | latency_ms | task_count | grounding | semantic | uncertainty | Label   |
|-------------|------------|------------|-----------|----------|-------------|---------|
| 350         | 45000      | 3          | 0.85      | 0.90     | 0           | Normal  |
| 1500        | 120000     | 1          | 0.20      | 0.15     | 8           | Abnormal|
| 10          | 5000       | 0          | 0.10      | 0.08     | 0           | Abnormal|

For each new run, a 6-feature vector is built and scored:
```python
feature_vector = [token_count, latency_ms, task_count, grounding_score, semantic_score, uncertainty_signals]
raw_score = iso_forest.score_samples(feature_vector)
# Normalised to 0.0 (normal) → 1.0 (highly anomalous)
```

#### Composite Risk Score

```python
composite = (anomaly_score * 5) + ((1 - grounding_score) * 5)
# Range: 0 to 10

if composite < 3:   risk_tag = "PASS"
elif composite < 6: risk_tag = "WARN"
else:               risk_tag = "BLOCK"
```

**Example calculation:**
- Grounding = 0.85, Anomaly = 0.12
- Composite = (0.12 × 5) + ((1 - 0.85) × 5) = 0.6 + 0.75 = **1.35 → PASS**

---

### `roi_calculator.py` — ROI Calculation

Compares agent run time against a human analyst baseline:

```python
BASELINE_MANUAL_MINUTES = 45.0    # human takes 45 min
PLATFORM_COST_PER_RUN_USD = 0.10  # API cost per run
AVG_HOURLY_RATE_USD = 75.0        # analyst rate
```

**Example calculation for a 90-second run:**
```
agent_minutes     = 90 / 60 = 1.5 min
time_saved        = 45 - 1.5 = 43.5 min
cost_saved        = (43.5 / 60) * $75 = $54.38
net_value         = $54.38 - $0.10 = $54.28
roi_pct           = ($54.28 / $0.10) * 100 = 54,280%
```

---

### `audit_logger.py` — Immutable Audit Trail

Every pipeline run writes one JSON line to `data/audit_log.jsonl`. The file is append-only — nothing is ever overwritten.

**What gets logged:**
```json
{
  "span_id": "a3f9c1d2-...",
  "timestamp": "2025-07-10T14:32:01.123Z",
  "query": "Summarize AI regulation in the EU in 2025",
  "input_hash": "sha256:3f8a1c2d...",
  "output_preview": "Executive Summary: The EU AI Act...",
  "output_hash": "sha256:9b2e4f1a...",
  "elapsed_seconds": 87.4,
  "grounding_score": 0.85,
  "anomaly_score": 0.12,
  "hallucination_flag": false,
  "composite_risk_score": 1.35,
  "risk_tag": "PASS",
  "time_saved_minutes": 43.5,
  "cost_saved_usd": 54.38,
  "compliance_tags": ["GDPR", "SOC2"],
  "explainability_note": "Output grounded at 85% similarity..."
}
```

**Tamper evidence:** SHA-256 hashes of both input and output. If anyone modifies the log, the hashes won't match.

**Compliance parsing:** The compliance agent's free-text output is parsed with regex to extract `REGULATORY_TAGS` and `AUDIT_SUMMARY` into structured fields.

---

## Layer 3: Dashboard (`dashboard/app.py`)

Built with Streamlit. Reads from `audit_log.jsonl` on every page load.

### Features

| Section | What it shows |
|---|---|
| Run Pipeline | Text input → calls `run.py` as subprocess |
| Weekly Brief | Calls `reporting_pipeline.py` → generates governance summary |
| KPI Cards | Total runs, flagged events, hallucination count, cost saved, avg risk |
| Activity Timeline | Expandable card per run with risk bars, ROI metrics, audit record |
| Risk Score Chart | Line chart with PASS/BLOCK threshold lines |
| Risk Distribution | Pie chart of PASS/WARN/BLOCK counts |
| Cumulative Cost Saved | Area chart showing ROI over time |
| Grounding Scatter | Per-run grounding score with hallucination threshold line |
| Raw Audit Log | Full JSONL table + JSON download button |

### How the dashboard runs a pipeline

```python
result = subprocess.run(
    [sys.executable, "run.py"] + query.split(),
    capture_output=True, text=True,
    cwd=project_root
)
```

It spawns `run.py` as a child process so the Streamlit UI stays responsive during the ~90 second pipeline run.

---

## Data Flow: End-to-End Example

**Query:** `"What are the top risks of deploying LLMs in healthcare?"`

```
1. run.py receives query
2. crew_pipeline.py builds 6 tasks with query injected into descriptions
3. Researcher → finds facts about LLM risks in healthcare
4. Analyst → extracts: hallucination risk, data privacy, liability [UNCERTAIN]
5. Reporter → writes 4-section executive report
6. Monitor → logs: UNCERTAINTY_SIGNALS=1, TASK_ADHERENCE=Yes, CONFIDENCE=High
7. Risk Detector → runs 4 checks → WARN (1 uncertainty signal, grounding=0.72)
8. Compliance Officer → tags: HIPAA, SOC2, GDPR → INCIDENT_FLAG: Advisory 72h
9. risk_scorer.py → grounding=0.72, anomaly=0.31, composite=4.95 → WARN
10. roi_calculator.py → 43.2 min saved, $54.00 saved
11. audit_logger.py → appends JSON line with all fields + SHA-256 hashes
12. dashboard → shows ⚠️ WARN card with all metrics
```

---

## LangSmith Tracing

The `@traceable` decorator on `run_pipeline()` sends every LLM call to LangSmith automatically:

```python
@traceable(name="governance-crew-run")
def run_pipeline(query: str) -> dict:
    ...
```

View traces at [smith.langchain.com](https://smith.langchain.com) under project `governance-mvp`. Each trace shows token counts, latency, and the full prompt/response for every agent call.

---

## Key Design Decisions

| Decision | Reason |
|---|---|
| JSONL append-only log | Tamper-evident, no database needed for MVP |
| Isolation Forest pre-seeded | Works without historical data; replace seeds with real runs in production |
| SHA-256 hashing | Proves log integrity to auditors without encryption overhead |
| Sequential crew process | Each agent sees previous outputs; monitor/risk agents need full context |
| Subprocess for dashboard runs | Keeps Streamlit non-blocking during long pipeline runs |
| sentence-transformers CPU-only | No GPU required; 80MB model, runs anywhere |

---

## File Reference

```
governance-platform/
├── run.py                      ← Entry point, 4-step orchestrator
├── agents/
│   ├── crew_pipeline.py        ← 6 agents + 6 tasks + LangSmith tracing
│   └── reporting_pipeline.py   ← Weekly governance brief generator
├── governance/
│   ├── risk_scorer.py          ← Grounding (cosine) + Anomaly (Isolation Forest)
│   ├── audit_logger.py         ← Append-only JSONL + SHA-256 hashing
│   └── roi_calculator.py       ← Time/cost savings vs manual baseline
├── dashboard/
│   └── app.py                  ← Streamlit UI with charts + audit export
└── data/
    └── audit_log.jsonl         ← Auto-generated, one line per run
```
