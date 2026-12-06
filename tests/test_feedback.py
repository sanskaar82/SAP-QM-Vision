import pytest

from database import db
from services import ai_service, evaluation_service as es, feedback_service as fs
from tests.conftest import raw_from_prepared

RETRAIN = ("Do not automatically classify retraining as inadequate. Evaluate whether it is supported by "
           "process-level controls and effectiveness evidence.")


def rid(case):
    return db.fetch_one("SELECT report_id FROM eight_d_reports WHERE case_id=?", (case,))["report_id"]


def finding(eid, cat):
    return db.fetch_one("SELECT * FROM ai_findings WHERE evaluation_id=? AND category_key=?", (eid, cat))


def record_retraining_feedback(decision="EDIT"):
    eid = es.evaluate_report(rid("QM-2026-001"), mode="demo")
    f = finding(eid, "corrective_action")
    return fs.save_feedback(f["finding_id"], decision, RETRAIN, "Needs Improvement" if decision == "EDIT" else None,
                            "Assessment: Needs Improvement\nExplanation: judge retraining on process controls." if decision == "EDIT" else None)


def test_all_three_decisions_are_stored_with_required_fields():
    eid = es.evaluate_report(rid("QM-2026-001"), mode="demo")
    ids = {}
    for cat, dec in (("root_cause_adequacy", "ACCEPT"), ("corrective_action", "EDIT"), ("containment", "REJECT")):
        f = finding(eid, cat)
        ids[dec] = fs.save_feedback(f["finding_id"], dec, "because", "Strong" if dec == "EDIT" else None,
                                    "edited text" if dec == "EDIT" else None, review_seconds=42)
    rows = {r["decision"]: r for r in db.fetch_all("SELECT * FROM human_feedback WHERE feedback_id IN (?,?,?)", tuple(ids.values()))}
    assert rows["EDIT"]["edited_finding"] == "edited text" and rows["EDIT"]["edited_assessment"] == "Strong"
    assert rows["REJECT"]["edited_finding"] is None
    for r in rows.values():
        assert r["original_finding"].startswith("Assessment:") and r["case_id"] == "QM-2026-001"
        assert r["created_at"] and r["category_key"] and r["comment"] == "because" and r["review_seconds"] == 42


def test_validation_rules():
    eid = es.evaluate_report(rid("QM-2026-001"), mode="demo")
    f = finding(eid, "containment")
    with pytest.raises(fs.FeedbackError):
        fs.save_feedback(f["finding_id"], "MAYBE")
    with pytest.raises(fs.FeedbackError, match="edited finding"):
        fs.save_feedback(f["finding_id"], "EDIT", "x", None, "  ")
    fs.save_feedback(f["finding_id"], "ACCEPT")
    with pytest.raises(fs.FeedbackError, match="already"):
        fs.save_feedback(f["finding_id"], "REJECT")


def test_review_status_progression():
    eid = es.evaluate_report(rid("QM-2026-001"), mode="demo")
    assert fs.refresh_review_status(eid) == "Pending Review"
    findings = db.fetch_all("SELECT finding_id FROM ai_findings WHERE evaluation_id=?", (eid,))
    fs.save_feedback(findings[0]["finding_id"], "ACCEPT")
    assert fs.refresh_review_status(eid) == "Partially Reviewed"
    for f in findings[1:]:
        fs.save_feedback(f["finding_id"], "ACCEPT")
    assert fs.refresh_review_status(eid) == "Reviewed"
    assert db.fetch_one("SELECT status FROM quality_cases WHERE case_id='QM-2026-001'")["status"] == "Engineer Reviewed"


def test_retrieval_finds_retraining_feedback_for_a_similar_report_and_ignores_bare_accepts():
    fid = record_retraining_feedback()
    sigma = db.fetch_one("SELECT extracted_text FROM eight_d_reports WHERE case_id='QM-2026-004'")["extracted_text"]
    got = fs.retrieve_relevant(sigma, "SUP-004", "Door Seal Profile")
    assert fid in [g["feedback_id"] for g in got]
    assert all(not (g["decision"] == "ACCEPT" and not g["comment"]) for g in got)
    # an unrelated text must not pull the retraining feedback in
    unrelated = fs.retrieve_relevant("Paint colour on the packaging box was slightly different from the sample shade.")
    assert fid not in [g["feedback_id"] for g in unrelated]


def test_feedback_genuinely_changes_the_next_evaluation():
    """The mandatory loop: store feedback on report 1, analyse a similar report 2, the assessment and reasoning change."""
    before = es.get_evaluation(es.evaluate_report(rid("QM-2026-004"), mode="demo"))
    b = {f["category_key"]: f for f in before["findings"]}
    assert b["corrective_action"]["assessment"] == "Inadequate" and not b["corrective_action"]["feedback_influence"]

    fid = record_retraining_feedback()
    after = es.get_evaluation(es.evaluate_report(rid("QM-2026-004"), mode="demo"))
    a = {f["category_key"]: f for f in after["findings"]}
    assert a["corrective_action"]["assessment"] == "Needs Improvement"
    assert RETRAIN[:40] in a["corrective_action"]["explanation"]
    assert a["corrective_action"]["feedback_influence"]
    used = {u["feedback_id"]: u for u in after["feedback_used"]}
    assert fid in used and used[fid]["influence_note"]
    # ... and switching the feedback off reproduces the original behaviour
    off = es.get_evaluation(es.evaluate_report(rid("QM-2026-004"), use_feedback=False, mode="demo"))
    assert {f["category_key"]: f for f in off["findings"]}["corrective_action"]["assessment"] == "Inadequate"
    assert off["feedback_used"] == []


def test_live_prompt_receives_the_stored_feedback(monkeypatch):
    fid = record_retraining_feedback("REJECT")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    seen = {}

    def fake(system, prompt, temperature=0.1):
        seen["prompt"] = prompt
        raw = raw_from_prepared("R3")
        raw["categories"][3]["applied_feedback_ids"] = [fid]
        raw["categories"][3]["feedback_influence"] = "Retraining was assessed against process controls."
        return raw
    monkeypatch.setattr(ai_service, "generate_json", fake)
    eid = es.evaluate_report(rid("QM-2026-004"))
    assert RETRAIN in seen["prompt"] and f"feedback_id={fid}" in seen["prompt"]
    assert "REJECTED" in seen["prompt"]
    ev = es.get_evaluation(eid)
    assert next(f for f in ev["findings"] if f["category_key"] == "corrective_action")["feedback_influence"]
    assert {u["feedback_id"]: u["influence_note"] for u in ev["feedback_used"]}[fid]


def test_history_queries():
    record_retraining_feedback()
    es.evaluate_report(rid("QM-2026-004"), mode="demo")
    assert fs.decision_counts()["EDIT"] >= 3
    assert any(r["influence_note"] for r in fs.influenced_evaluations())
    row = next(r for r in fs.list_feedback("EDIT") if r["comment"] == RETRAIN)
    assert row["times_applied"] >= 1 and row["supplier_name"] == "ABC Automotive Components"
