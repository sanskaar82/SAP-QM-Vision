import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402


@pytest.fixture(scope="session")
def seeded_template(tmp_path_factory):
    path = tmp_path_factory.mktemp("tpl") / "template.sqlite"
    old = config.DB_PATH
    config.DB_PATH = str(path)
    try:
        from database import seed
        seed.seed_all(reset=True)
    finally:
        config.DB_PATH = old
    return path


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch, seeded_template):
    """Every test gets its own copy of the seeded database and runs without API keys (demonstration mode)."""
    import shutil
    target = tmp_path / "test.sqlite"
    shutil.copy(seeded_template, target)
    monkeypatch.setattr(config, "DB_PATH", str(target))
    for k in ("GEMINI_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    yield


def raw_from_prepared(key):
    """Convert a prepared result into the raw JSON shape an LLM is asked to return."""
    from services import demo_results
    p = demo_results.PREPARED[key]
    return {
        "categories": [{"key": c["key"], "assessment": c["assessment"], "explanation": c["explanation"],
                        "evidence": list(c["evidence"]), "weakness_type": c["weakness_type"], "weakness": c["weakness"],
                        "recommended_improvement": c["recommendation"], "applied_feedback_ids": [], "feedback_influence": None}
                       for c in p["categories"]],
        "supplier_questions": list(p["supplier_questions"]),
        "overall": {"decision": p["overall"]["decision"], "rationale": p["overall"]["rationale"],
                    "applied_feedback_ids": [], "feedback_influence": None}}
