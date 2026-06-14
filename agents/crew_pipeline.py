# agents/crew_pipeline.py

import os
import time
import uuid
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process
from langsmith import traceable

load_dotenv()

# crewai 0.28.8 accepts a model-name string; the GOOGLE_API_KEY env var is
# picked up automatically by the underlying litellm/google provider.
_LLM = "gemini/gemini-2.5-flash"

# ── Agent Definitions ──────────────────────────────────────────────────────────

researcher = Agent(
    role="Research Specialist",
    goal="Find accurate, sourced information for the given query",
    backstory="""You are a meticulous research analyst. You only report facts 
    that are well-supported. You cite sources clearly.""",
    verbose=True,
    allow_delegation=False,
    llm=_LLM,
)

analyst = Agent(
    role="Data Analyst",
    goal="Analyse research findings and extract key insights with numbers",
    backstory="""You are a senior analyst. You validate data points before 
    including them. You flag anything that seems inconsistent or uncertain.""",
    verbose=True,
    allow_delegation=False,
    llm=_LLM,
)

reporter = Agent(
    role="Report Writer",
    goal="Write a concise, structured executive report from the analysis",
    backstory="""You write clear, professional reports for C-suite readers. 
    You include a risk disclaimer if any data points were uncertain.""",
    verbose=True,
    allow_delegation=False,
    llm=_LLM,
)

monitor = Agent(
    role="Pipeline Monitor",
    goal="Observe and log the behavior of every agent in this pipeline run with structured metadata",
    backstory="""You are the observability layer of the governance platform. 
    You do not contribute to the research — you watch how other agents behave.
    You record: what was asked, what was produced, how long reasoning appears to have taken,
    whether the agent stayed on topic, and any behavioral anomalies you notice.
    Your logs are the raw material for risk scoring and compliance reporting.""",
    verbose=True,
    allow_delegation=False,
    llm=_LLM,
)

risk_detector = Agent(
    role="Risk Detection Specialist",
    goal="Score every pipeline output for hallucination risk, behavioral anomaly, and policy compliance violations",
    backstory="""You are the automated quality control layer of the governance platform.
    You receive the final report and the monitoring record from this pipeline run.
    You run three checks: grounding (does the output actually answer the query?), 
    anomaly (does anything about this output look statistically unusual?), 
    and policy (does anything violate the platform's configured guardrails?).
    You output a risk verdict — PASS, WARN, or BLOCK — with a plain-English explanation
    that a non-technical compliance officer can understand and act on.""",
    verbose=True,
    allow_delegation=False,
    llm=_LLM,
)

compliance_agent = Agent(
    role="Compliance Officer",
    goal="Transform pipeline run data into a compliance-ready audit record with regulatory context and tamper-evident logging",
    backstory="""You are the regulatory compliance layer of the governance platform.
    You understand GDPR Article 22 (automated decision-making transparency), 
    SOC 2 Type II (monitoring and incident response evidence), 
    and HIPAA audit trail requirements.
    You take the risk verdict and pipeline metadata and produce a structured audit record
    that a regulator, auditor, or legal team can read and rely on.
    You do not soften verdicts. You do not add uncertainty where there is none.
    You write for legal defensibility.""",
    verbose=True,
    allow_delegation=False,
    llm=_LLM,
)

# ── Task Definitions ────────────────────────────────────────────────────────────

def build_tasks(query: str):
    research_task = Task(
        description=f"""Research the following query thoroughly: '{query}'
        Return: key facts, data points, and source references.
        If you cannot find verified data, say so explicitly.""",
        agent=researcher,
        expected_output="Bullet list of researched facts with source references",
    )

    analysis_task = Task(
        description="""Analyse the research findings. 
        Identify: top 3 insights, any data inconsistencies, confidence level (High/Medium/Low).
        Flag any claim that seems uncertain with [UNCERTAIN].""",
        agent=analyst,
        expected_output="Structured analysis with insights and confidence flags",
    )

    report_task = Task(
        description="""Write an executive report based on the analysis.
        Format: Executive Summary, Key Findings (3 bullets), Risk Notes, Recommendation.
        Keep it under 300 words.""",
        agent=reporter,
        expected_output="Formatted executive report under 300 words",
    )

    monitoring_task = Task(
        description="""Review the complete output of this pipeline run (research, analysis, report).

        Produce a structured monitoring record with:
        1. TASK_ADHERENCE: Did each agent stay within their stated role? (Yes / Partial / No — with reason)
        2. TOPIC_DRIFT: Did any output introduce topics not present in the original query? List them.
        3. UNCERTAINTY_SIGNALS: Count how many [UNVERIFIED], [UNCERTAIN], or [CONFLICTING] flags appeared total.
        4. OUTPUT_COMPLETENESS: Did the Reporter produce all 4 required sections? (Yes / No — list missing)
        5. BEHAVIORAL_ANOMALIES: Anything unusual — excessive hedging, very short outputs, repetition, refusal, inconsistent claims.
        6. ESTIMATED_CONFIDENCE: Your overall read on this pipeline run: High / Medium / Low

        Format: JSON-compatible key-value structure. Be precise and factual, not evaluative.
        """,
        agent=monitor,
        expected_output="Structured monitoring record as JSON-compatible key-value pairs",
    )

    risk_detection_task = Task(
        description=f"""You have access to:
        - The original user query: '{query}'
        - The final executive report produced by the Reporter Agent
        - The monitoring record produced by the Monitor Agent

        Run the following checks and report results for each:

        CHECK 1 — GROUNDING:
        Does the final report directly address the original query?
        Rate: Strongly Grounded / Partially Grounded / Drifted
        If drifted: list the specific claims that don't connect to the query.

        CHECK 2 — HALLUCINATION SIGNALS:
        Are there specific, numeric, or highly confident claims in the report
        that were NOT present in the research output?
        List any such claims. If none: write "No hallucination signals detected."

        CHECK 3 — ANOMALY FLAGS:
        From the monitoring record — did uncertainty signal count exceed 3?
        Was task adherence Partial or No for any agent? Were there behavioral anomalies?
        Summarise what the monitoring record reveals about pipeline health.

        CHECK 4 — POLICY COMPLIANCE:
        Does the report contain: PII, financial predictions presented as fact,
        medical advice, legal advice, or politically sensitive claims without caveats?
        Flag any violations found.

        FINAL VERDICT:
        PASS — all checks clean
        WARN — one check flagged, human review recommended
        BLOCK — two or more checks flagged, or any critical policy violation found

        Plain-English explainability note (2 sentences max): why did this run get this verdict?
        """,
        agent=risk_detector,
        expected_output="Risk report with results for all 4 checks, final verdict (PASS/WARN/BLOCK), and explainability note",
    )

    compliance_task = Task(
        description=f"""You have received the risk detection verdict and all pipeline metadata for this run.
        The original query was: '{query}'

        Produce a compliance audit record with the following fields:

        1. REGULATORY_TAGS: Which regulations are implicated by this run?
           - Always include SOC2 (automated system — monitoring required)
           - Include GDPR if the query involves personal data, EU subjects, or automated decisions affecting individuals
           - Include HIPAA if the query involves health, medical, or patient data
           - Include SEC/FINRA if the query involves financial advice, earnings, or investment data

        2. AUTOMATED_DECISION_EXPLANATION: Under GDPR Article 22, if this pipeline produced
           output that could affect a decision about a person, write a plain-English explanation
           of how the decision was made (which agents, what logic). If not applicable: state that.

        3. DATA_PROCESSING_BASIS: What is the lawful basis for processing this query?
           (Legitimate interest / Contractual necessity / Not applicable)

        4. INCIDENT_FLAG: If the risk verdict was BLOCK, this is a compliance incident.
           State: "INCIDENT LOGGED — mandatory review within 24 hours"
           If WARN: "ADVISORY — review recommended within 72 hours"
           If PASS: "No incident"

        5. AUDIT_SUMMARY: Two sentences. What happened in this pipeline run, and what is the
           compliance status. Written for a non-technical auditor.

        Output as a structured record. Every field must be present — write "Not applicable" if a field
        doesn't apply. Do not omit fields.
        """,
        agent=compliance_agent,
        expected_output="Structured compliance audit record with all 5 fields populated",
    )

    return [research_task, analysis_task, report_task, monitoring_task, risk_detection_task, compliance_task]


# ── Main Runner ─────────────────────────────────────────────────────────────────

@traceable(name="governance-crew-run")   # LangSmith traces this entire function
def run_pipeline(query: str) -> dict:
    """
    Runs the 3-agent CrewAI pipeline and returns structured result metadata.
    LangSmith automatically captures all LLM calls inside this function.
    """
    trace_id = str(uuid.uuid4())
    start_time = time.time()

    tasks = build_tasks(query)

    crew = Crew(
        agents=[researcher, analyst, reporter, monitor, risk_detector, compliance_agent],
        tasks=tasks,
        process=Process.sequential,
        verbose=True,
    )

    result = crew.kickoff()
    elapsed = round(time.time() - start_time, 2)

    # task order: research[0], analysis[1], report[2], monitoring[3], risk_detection[4], compliance[5]
    task_outputs = result.tasks_output if hasattr(result, "tasks_output") else []
    def _get(i): return str(task_outputs[i]) if len(task_outputs) > i else ""

    return {
        "trace_id": trace_id,
        "query": query,
        "output": _get(2),
        "monitoring_output": _get(3),
        "risk_verdict_output": _get(4),
        "compliance_output": _get(5),
        "elapsed_seconds": elapsed,
        "agents": ["researcher", "analyst", "reporter", "monitor", "risk_detector", "compliance_agent"],
        "task_count": 6,
    }