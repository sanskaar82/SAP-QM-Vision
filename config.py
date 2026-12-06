"""Central configuration for SAP QM-Vision. No secrets are stored here; keys come from the environment."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DB_PATH = os.getenv("QM8D_DB_PATH", str(BASE_DIR / "qm8d.sqlite"))
DATA_DIR = BASE_DIR / "data"
SAMPLE_REPORTS_DIR = DATA_DIR / "sample_8d_reports"
SAMPLE_INSPECTIONS_DIR = DATA_DIR / "sample_inspections"
SAMPLE_SUPPLIERS_DIR = DATA_DIR / "sample_suppliers"
EVAL_DATASET_PATH = DATA_DIR / "eval_dataset" / "eval_dataset.json"

# ---- AI provider settings (read lazily so tests / the UI can change env at runtime) ----


def gemini_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


def openrouter_key() -> str:
    return os.getenv("OPENROUTER_API_KEY", "").strip()


def gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()


def openrouter_model() -> str:
    return os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash").strip()


def ai_timeout() -> int:
    try:
        return int(os.getenv("AI_TIMEOUT_SECONDS", "90"))
    except ValueError:
        return 90


MAX_REPORT_CHARS = 30000
ENGINEER_NAME = "Supplier Quality Engineer"

# ---- Evaluation vocabulary ----
ASSESSMENTS = ["Strong", "Needs Improvement", "Inadequate", "Insufficient Information"]
WEAK_ASSESSMENTS = {"Needs Improvement", "Inadequate", "Insufficient Information"}
WEAKNESS_TYPES = ["confirmed_weakness", "missing_information", "potential_risk", "needs_human_verification", "none"]
WEAKNESS_LABELS = {
    "confirmed_weakness": "Confirmed weakness",
    "missing_information": "Missing information",
    "potential_risk": "Potential risk",
    "needs_human_verification": "Requires human verification",
    "none": "No weakness identified",
}

CATEGORIES = [
    ("root_cause_adequacy", "Root Cause Adequacy", "A"),
    ("root_cause_evidence", "Root Cause Evidence", "B"),
    ("detection_failure", "Detection Failure Analysis", "C"),
    ("corrective_action", "Corrective Action Effectiveness", "D"),
    ("preventive_action", "Preventive Action Adequacy", "E"),
    ("containment", "Containment and Affected Stock", "F"),
    ("completeness", "Overall Report Completeness", "G"),
]
CATEGORY_NAME = {k: n for k, n, _ in CATEGORIES}
OVERALL_KEY = "overall_recommendation"
CATEGORY_NAME[OVERALL_KEY] = "Overall Recommendation"
OVERALL_DECISIONS = ["Accept report", "Request clarification", "Reject and require rework"]

CASE_STATUSES = ["Open", "8D Requested", "8D Received", "AI Analysed", "Engineer Reviewed", "Closed"]

# Illustrative targets from the hackathon brief (NOT measured results)
MANUAL_REVIEW_MINUTES = (45, 60)
ASSISTED_REVIEW_MINUTES = (15, 20)
