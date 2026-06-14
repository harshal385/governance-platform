# Autonomous Agent Governance & Observability Platform

> A multi-agent SaaS layer that makes AI agents trustworthy enough for regulated industries to deploy at scale.

## Overview

This platform provides real-time monitoring, risk detection, and compliance audit trails for autonomous AI agent systems. Built with CrewAI, Google Gemini, and LangSmith.

## Features

- ✅ **Real-time Monitoring**: Track every agent decision and action
- ✅ **Hallucination Detection**: Semantic grounding analysis with cosine similarity
- ✅ **Anomaly Detection**: Isolation Forest ML for behavioral analysis
- ✅ **Compliance Audit Trails**: GDPR/SOC2/HIPAA-ready immutable logs
- ✅ **ROI Calculation**: Automated cost/time savings per workflow
- ✅ **Executive Dashboard**: Streamlit UI with live risk alerts

## Tech Stack

- **Agent Framework**: CrewAI 0.28.8
- **LLM**: Google Gemini 1.5 Flash
- **Observability**: LangSmith
- **Risk Detection**: scikit-learn (Isolation Forest) + sentence-transformers
- **Storage**: JSONL (append-only)
- **Dashboard**: Streamlit + Plotly

## Quick Start

### 1. Installation

```bash
# Clone the repository
git clone <your-repo-url>
cd governance-platform

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configuration

Create/update `.env` file with your API keys:

```env
GOOGLE_API_KEY=AIza...               # Get from https://aistudio.google.com
LANGCHAIN_API_KEY=ls__...            # Get from https://smith.langchain.com
LANGCHAIN_TRACING_V2=true
LANGCHAIN_PROJECT=governance-mvp
```

**Getting API Keys:**

- **Google Gemini**: Visit [Google AI Studio](https://aistudio.google.com) → Get API Key
- **LangSmith**: Visit [LangSmith](https://smith.langchain.com) → Settings → API Keys (free tier available)

### 3. Run Your First Pipeline

```bash
# Run a governed agent pipeline
python run.py "Summarize AI regulation developments in the EU in 2025"
```

### 4. Launch Dashboard

```bash
# Start the Streamlit dashboard
streamlit run dashboard/app.py
```

Open your browser at `http://localhost:8501`

## Project Structure

```
governance-platform/
├── agents/
│   ├── crew_pipeline.py        # 3-agent CrewAI pipeline with Gemini
│   └── tools.py                # Custom tools (reserved)
├── governance/
│   ├── risk_scorer.py          # Hallucination + anomaly detection
│   ├── audit_logger.py         # Immutable audit trail
│   └── roi_calculator.py       # ROI calculation
├── dashboard/
│   └── app.py                  # Streamlit dashboard
├── data/
│   └── audit_log.jsonl         # Auto-generated audit log
├── .env                        # API keys (create this)
├── requirements.txt            # Python dependencies
├── run.py                      # Main pipeline runner
├── research.md                 # Research & architecture doc
└── implementation.md           # Detailed implementation guide
```

## Usage

### Running Pipelines

```bash
# Basic usage
python run.py "Your research query here"

# Example queries
python run.py "What are the top risks of deploying LLMs in healthcare?"
python run.py "Analyze Q1 2025 revenue trends for cloud AI companies"
python run.py "Summarize GDPR enforcement actions in 2025"
```

### Dashboard Features

1. **Run New Pipeline**: Submit queries directly from the UI
2. **Platform Summary**: KPI cards showing total runs, flagged events, cost saved
3. **Activity Timeline**: Expandable cards per run with risk analysis
4. **Analytics Charts**: 
   - Risk score over time
   - Risk distribution (PASS/WARN/BLOCK)
   - Cumulative cost saved
   - Grounding score scatter plot
5. **Audit Log Export**: Download compliance-ready JSON reports

### Understanding Risk Scores

| Score | Range | Meaning | Action |
|---|---|---|---|
| **PASS** | 0-3 | Low risk, normal behavior | Proceed automatically |
| **WARN** | 3-6 | Moderate risk, unusual pattern | Human review recommended |
| **BLOCK** | 6-10 | High risk, potential hallucination | Mandatory review required |

**Risk Components:**
- **Grounding Score** (0-1): Semantic similarity to query (< 0.5 = hallucination risk)
- **Anomaly Score** (0-1): Behavioral outlier detection via Isolation Forest
- **Composite Risk** (0-10): Combined score = (anomaly × 5) + ((1 - grounding) × 5)

## Architecture

```
User Query
    ↓
CrewAI Pipeline (3 agents: Researcher → Analyst → Reporter)
    ↓
LangSmith Tracing (automatic)
    ↓
Risk Scoring (grounding + anomaly detection)
    ↓
ROI Calculation (time/cost saved)
    ↓
Audit Logger (immutable JSONL)
    ↓
Dashboard Display
```

## Customization

### Adjust ROI Baselines

Edit `governance/roi_calculator.py`:

```python
BASELINE_MANUAL_MINUTES = 45.0   # Your manual process time
PLATFORM_COST_PER_RUN_USD = 0.10 # Your API costs
AVG_HOURLY_RATE_USD = 75.0       # Your analyst hourly rate
```

### Adjust Risk Thresholds

Edit `governance/risk_scorer.py`:

```python
# Hallucination threshold
def compute_hallucination_flag(grounding_score: float) -> bool:
    return grounding_score < 0.5  # Adjust threshold here

# Risk tag thresholds
if composite < 3:
    risk_tag = "PASS"
elif composite < 6:
    risk_tag = "WARN"
else:
    risk_tag = "BLOCK"
```

### Change Gemini Model

Edit `agents/crew_pipeline.py`:

```python
gemini_llm = ChatGoogleGenerativeAI(
    model="gemini-1.5-flash",  # or "gemini-1.5-pro", "gemini-pro"
    temperature=0.7,
    google_api_key=os.getenv("GOOGLE_API_KEY")
)
```

**Available Models:**
- `gemini-1.5-flash`: Fast, cost-effective (recommended for MVP)
- `gemini-1.5-pro`: More capable, higher quality
- `gemini-pro`: Previous generation

## Deployment

### Streamlit Cloud (Free)

1. Push to GitHub
2. Visit [share.streamlit.io](https://share.streamlit.io)
3. Connect your repo
4. Add secrets (GOOGLE_API_KEY, LANGCHAIN_API_KEY)
5. Deploy

### Docker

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

## Troubleshooting

### LangSmith traces not appearing

```bash
# Check environment variables
echo $LANGCHAIN_TRACING_V2  # Should be "true"
echo $LANGCHAIN_API_KEY     # Should start with "ls__"
```

### Gemini API errors

```bash
# Verify API key
python -c "import os; from dotenv import load_dotenv; load_dotenv(); print(os.getenv('GOOGLE_API_KEY'))"

# Check quota at https://aistudio.google.com
```

### Dashboard shows no data

```bash
# Run a pipeline first
python run.py "Test query"

# Check audit log exists
ls -lh data/audit_log.jsonl
```

## Documentation

- **research.md**: Full research document with problem analysis, architecture, and rationale
- **implementation.md**: Detailed implementation guide with code explanations
- **LangSmith Traces**: View at [smith.langchain.com](https://smith.langchain.com)

## Compliance

This platform generates audit trails compatible with:

- **GDPR**: Right to explanation, data minimization, audit trails
- **SOC 2**: Continuous monitoring, access logging, incident response
- **HIPAA**: Tamper-evident logs, role-based access (with enhancements)

## Future Enhancements

- [ ] PostgreSQL storage for production scale
- [ ] User authentication & multi-tenancy
- [ ] Policy engine with YAML rules
- [ ] Self-healing agents with auto-retry
- [ ] Ollama integration for local LLM reports
- [ ] Real-time guardrails & PII redaction
- [ ] Slack/JIRA/PagerDuty integrations

## License

[Your License Here]

## Contributing

[Your Contributing Guidelines Here]

## Support

For questions or issues:
- Review `implementation.md` for detailed explanations
- Check LangSmith traces for debugging
- Open an issue on GitHub

---

**Built with ❤️ for regulated industries that need trustworthy AI agents**
