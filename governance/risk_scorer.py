# governance/risk_scorer.py

import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.ensemble import IsolationForest

# Load once at module level (cached after first call)
embedder = SentenceTransformer("all-MiniLM-L6-v2")   # 80MB, runs CPU-only

# Isolation Forest — pre-seeded with synthetic "normal" behavior vectors
# In production: train on real historical runs. For MVP: use seed data.
_SEED_VECTORS = np.array([
    [350, 45000, 3, 0.85, 0.90, 0],   # normal Gemini run
    [280, 52000, 3, 0.88, 0.92, 1],
    [420, 60000, 3, 0.80, 0.87, 0],
    [310, 48000, 3, 0.83, 0.91, 2],
    [390, 55000, 3, 0.86, 0.89, 1],
    [300, 43000, 3, 0.87, 0.93, 0],
    [1500, 120000, 1, 0.20, 0.15, 8], # abnormal: runaway tokens, low grounding
    [10,  5000,  0, 0.10, 0.08, 0],   # abnormal: empty/minimal output
])
# Columns: [token_count, latency_ms, task_count, grounding_score, semantic_score, uncertainty_signals]

_iso_forest = IsolationForest(contamination=0.2, random_state=42)
_iso_forest.fit(_SEED_VECTORS)



def compute_grounding_score(output_text: str, query: str) -> float:
    """
    Cosine similarity between the agent output and the original user query.
    Score < 0.5 suggests the output has drifted far from the question (hallucination risk).
    """
    embeddings = embedder.encode([output_text, query])
    a, b = embeddings[0], embeddings[1]
    score = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
    return round(score, 4)


def compute_anomaly_score(
    output_text: str,
    query: str,
    elapsed_seconds: float,
    task_count: int,
    uncertainty_signals: int = 0,
) -> float:
    """
    Isolation Forest anomaly score.
    Returns 0.0 (normal) to 1.0 (highly anomalous).
    """
    token_count = len(output_text.split())
    latency_ms = elapsed_seconds * 1000
    grounding = compute_grounding_score(output_text, query)

    # Semantic score: similarity to a neutral "expected" response style
    expected = "This report summarises findings based on verified sources."
    sem_embeddings = embedder.encode([output_text, expected])
    a, b = sem_embeddings[0], sem_embeddings[1]
    semantic_score = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))

    feature_vector = np.array([[
        token_count,
        latency_ms,
        task_count,
        grounding,
        semantic_score,
        uncertainty_signals,
    ]])

    raw_score = _iso_forest.score_samples(feature_vector)[0]
    # score_samples returns ~[-1, 0]: 0 = normal, -1 = anomalous
    # Negate and clip to [0, 1] so 0 = normal, 1 = anomalous
    normalised = round(max(0.0, min(1.0, -raw_score)), 4)
    return normalised


def compute_hallucination_flag(grounding_score: float) -> bool:
    """Simple threshold rule: grounding < 0.5 → flag as potential hallucination."""
    return grounding_score < 0.5


def score_risk(output_text: str, query: str, elapsed_seconds: float, task_count: int, uncertainty_signals: int = 0) -> dict:
    """
    Master function — runs all checks and returns a unified risk report.
    Call this once per pipeline run.
    """
    grounding = compute_grounding_score(output_text, query)
    anomaly = compute_anomaly_score(output_text, query, elapsed_seconds, task_count, uncertainty_signals)
    hallucination_flag = compute_hallucination_flag(grounding)

    # Composite risk score 0-10
    composite = round((anomaly * 5) + ((1 - grounding) * 5), 2)
    composite = min(10.0, composite)

    if composite < 3:
        risk_tag = "PASS"
    elif composite < 6:
        risk_tag = "WARN"
    else:
        risk_tag = "BLOCK"

    return {
        "grounding_score": grounding,
        "anomaly_score": anomaly,
        "hallucination_flag": hallucination_flag,
        "composite_risk_score": composite,
        "risk_tag": risk_tag,
    }