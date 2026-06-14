# Next Steps — Governance Platform

> Current state: MVP is running. Pipeline executes, audit log writes, dashboard renders.
> Three real runs exist in `data/audit_log.jsonl`. All runs show `anomaly_score = 1.0` (broken).

---

## 🔴 Critical Fixes (Do These First)

### 1. Fix Anomaly Score Always = 1.0

**Problem:** Every run returns `anomaly_score: 1.0` because the Isolation Forest seed vectors
use `latency_ms` in the range 6000–9000ms, but real Gemini runs take 43–67 seconds
(43000–67000ms). Every real run lands in the "abnormal" region of the feature space.

**Fix — `governance/risk_scorer.py`:**
- Update `_SEED_VECTORS` latency column to match real Gemini run times (40000–70000ms)
- Also update token counts to match real output lengths (real outputs are ~300–600 words)

```python
_SEED_VECTORS = np.array([
    [350, 45000, 3, 0.85, 0.90],   # normal Gemini run
    [280, 52000, 3, 0.88, 0.92],
    [420, 60000, 3, 0.80, 0.87],
    [310, 48000, 3, 0.83, 0.91],
    [390, 55000, 3, 0.86, 0.89],
    [300, 43000, 3, 0.87, 0.93],
    [1500, 120000, 1, 0.20, 0.15], # abnormal: runaway
    [10,  5000,  0, 0.10, 0.08],   # abnormal: empty
])
```

---

### 2. Fix Grounding Score for Short Queries

**Problem:** Short queries like `"Test query with gemini"` produce low grounding scores (0.27)
because the query has almost no semantic content to match against a 400-word report.

**Fix — `governance/risk_scorer.py`:** Add a minimum query length guard:

```python
def compute_grounding_score(output_text: str, query: str) -> float:
    # Pad very short queries to avoid misleading low scores
    if len(query.split()) < 5:
        query = f"Research report about: {query}"
    ...
```

---

### 3. Add Missing `__init__.py` Files

**Problem:** `governance/` and `agents/` are missing `__init__.py`, which can cause import
errors in some environments.

```bash
# Run once
echo. > governance\__init__.py
echo. > agents\__init__.py
echo. > dashboard\__init__.py
```

---

## 🟡 Important Improvements (Do These Next)

### 4. Add Demo Data Seeder

The dashboard looks empty until you run several real pipelines (each costs API credits and
takes ~60s). Add `seed_demo_data.py` to populate realistic fake data instantly.

**Create `seed_demo_data.py`** (see `implementation_prompts.md` Prompt 10 for full spec):
- 4 PASS records, 2 WARN records, 2 BLOCK records
- Timestamps spread across past 24 hours
- Realistic queries, grounding scores, elapsed times

```bash
python seed_demo_data.py
# → "Seeded 8 demo records to audit_log.jsonl"
```

---

### 5. Add Integration Test

No tests exist. Before adding more features, add a fast smoke test that runs without
calling the Gemini API.

**Create `test_integration.py`** (see `implementation_prompts.md` Prompt 8):
- Constructs a fake `pipeline_result` dict manually
- Calls `score_risk()`, `calculate_roi()`, `write_audit_entry()`, `load_all_entries()`
- Asserts all return values have expected keys
- Prints `ALL TESTS PASSED`

```bash
python test_integration.py
```

---

### 6. Add LangSmith Verification Script

LangSmith tracing is wired in but unverified. Traces may not be appearing at
`smith.langchain.com`.

**Create `verify_langsmith.py`** (see `implementation_prompts.md` Prompt 9):
- Checks `LANGCHAIN_API_KEY` and `LANGCHAIN_TRACING_V2` are set
- Makes a minimal `@traceable` call (no LLM)
- Confirms connection before running full pipelines

```bash
python verify_langsmith.py
```

---

### 7. Add Makefile for Common Commands

Running commands is currently manual. Add a `Makefile`:

```makefile
install:
	pip install -r requirements.txt

test:
	python test_integration.py

run:
	python run.py "Summarise AI regulation in the EU for 2025"

dashboard:
	streamlit run dashboard/app.py

seed:
	python seed_demo_data.py

clean:
	del data\audit_log.jsonl
```

---

## 🟢 Phase 2 — Production Features

### 8. Policy Rules Engine

Currently risk thresholds are hardcoded in `risk_scorer.py`. Move them to a YAML file
so they can be changed without touching code.

**Create `governance/policies.yaml` + `governance/policy_engine.py`**
(see `implementation_prompts.md` Prompt 12 for full spec):

```yaml
block_if_composite_above: 6.0
warn_if_composite_above: 3.0
block_if_hallucination: true
block_if_grounding_below: 0.3
max_elapsed_seconds: 300
```

Update `run.py` to load and apply policies after `score_risk()`.

---

### 9. PostgreSQL Storage

JSONL works for demos but breaks at scale (no indexing, no concurrent writes, no queries).

**Create `governance/db.py`** (see `implementation_prompts.md` Prompt 11):
- SQLAlchemy `audit_events` table matching all JSONL fields
- `write_db_entry()` and `load_db_entries()` functions
- `audit_logger.py` writes to both JSONL (backup) and DB (if `DATABASE_URL` is set)
- Dashboard requires zero changes

Add to `.env`:
```
DATABASE_URL=postgresql://user:password@localhost:5432/governance
```

---

### 10. Authentication for Dashboard

The Streamlit dashboard is currently open to anyone. Add login before deploying publicly.

```bash
pip install streamlit-authenticator
```

Add to `dashboard/app.py`:
```python
import streamlit_authenticator as stauth
# ... login gate before any st.* calls
```

---

## 🔵 Phase 3 — Demo & Deployment

### 11. Seed + Screenshot for Pitch Deck

Before any demo or presentation:
1. Run `python seed_demo_data.py` to populate 8 realistic runs
2. Open dashboard at `http://localhost:8501`
3. Screenshot: KPI cards, timeline, risk chart, grounding scatter
4. These screenshots go in pitch deck / README

---

### 12. Deploy to Streamlit Cloud

```bash
# 1. Push to GitHub
git init && git add . && git commit -m "MVP complete"
git remote add origin https://github.com/<you>/governance-platform
git push -u origin main

# 2. Go to share.streamlit.io
# 3. Connect repo → set secrets:
#    GOOGLE_API_KEY = ...
#    LANGCHAIN_API_KEY = ...
#    LANGCHAIN_TRACING_V2 = true
# 4. Deploy
```

---

### 13. Docker for Self-Hosted Demo

```dockerfile
FROM python:3.10-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 8501
CMD ["streamlit", "run", "dashboard/app.py", "--server.port=8501"]
```

```bash
docker build -t governance-platform .
docker run -p 8501:8501 --env-file .env governance-platform
```

---

## Priority Order

| # | Task | Effort | Impact |
|---|------|--------|--------|
| 1 | Fix anomaly score seed vectors | 5 min | 🔴 Fixes broken scoring |
| 2 | Fix grounding score for short queries | 5 min | 🔴 Fixes misleading BLOCK flags |
| 3 | Add `__init__.py` files | 1 min | 🟡 Prevents import errors |
| 4 | Seed demo data | 30 min | 🟡 Dashboard looks real instantly |
| 5 | Integration test | 20 min | 🟡 Catch regressions early |
| 6 | LangSmith verification | 15 min | 🟡 Confirm tracing works |
| 7 | Makefile | 10 min | 🟢 Developer convenience |
| 8 | Policy rules engine | 45 min | 🟢 Configurable governance |
| 9 | PostgreSQL migration | 45 min | 🟢 Production storage |
| 10 | Authentication | 30 min | 🟢 Secure deployment |
| 11 | Seed + screenshot | 15 min | 🔵 Demo/pitch ready |
| 12 | Streamlit Cloud deploy | 20 min | 🔵 Public URL |
| 13 | Docker | 20 min | 🔵 Self-hosted option |
