"""Shared settings for Lab 6 IT society simulation."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"
BACKLOG_PATH = DATA_DIR / "ticket_backlog.json"
POLICIES_PATH = DATA_DIR / "policies.json"
TRACE_PATH = ROOT / "simulation_trace.jsonl"

CHAT_MODEL = os.environ.get("LAB6_CHAT_MODEL", "llama3.1:8b")

# Utility weights in employee prompts / scoring notes
ALPHA_FREE_TIME = 2.0
BETA_EFFORT = 1.5
BASE_SALARY = 3000.0
DAILY_ENERGY = 10.0

# Token / energy costs (aligned with Lab PDF)
AI_TOKENS_CONCISE = 500
AI_TOKENS_BLOATED = 4500
AI_TOKENS_MUNDANE_MIN = 3500
AI_TOKENS_MUNDANE_MAX = 6000

LLM_CALLS = 0


def chat(messages, *, model=None, format=None, temperature=0.3):
    global LLM_CALLS
    import ollama
    LLM_CALLS += 1
    return ollama.chat(
        model=model or CHAT_MODEL,
        messages=messages,
        format=format,
        options={"temperature": temperature},
    )
