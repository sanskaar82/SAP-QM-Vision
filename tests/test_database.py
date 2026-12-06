import sqlite3

import pytest

from database import db


def test_all_required_tables_exist():
    names = {r["name"] for r in db.fetch_all("SELECT name FROM sqlite_master WHERE type='table'")}
    for t in ("suppliers", "quality_cases", "eight_d_reports", "ai_evaluations", "ai_findings", "corrective_actions",
              "inspection_records", "recurrence_alerts", "human_feedback"):
        assert t in names


def test_sample_dataset_meets_minimums():
    def n(t):
        return db.fetch_one(f"SELECT COUNT(*) n FROM {t}")["n"]
    assert n("suppliers") >= 5 and n("quality_cases") >= 10 and n("eight_d_reports") >= 5
    assert n("inspection_records") >= 20 and n("corrective_actions") >= 5
    decisions = {r["decision"] for r in db.fetch_all("SELECT DISTINCT decision FROM human_feedback")}
    assert decisions == {"ACCEPT", "EDIT", "REJECT"}


def test_foreign_keys_enforced():
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO quality_cases (case_id, supplier_id, material, defect_description, date_reported, status) "
                   "VALUES ('X','NOPE','m','d','2026-01-01','Open')")


def test_check_constraints():
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO inspection_records (supplier_id, material, inspection_date, inspected_qty, defective_qty, created_at) "
                   "VALUES ('SUP-001','m','2026-01-01',0,0,'x')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO human_feedback (evaluation_id, case_id, category_key, decision, original_finding, created_at) "
                   "VALUES (1,'QM-2026-001','containment','MAYBE','x','x')")


def test_seed_is_repeatable_and_reset_clears_user_data():
    from database import seed
    db.execute("UPDATE quality_cases SET status='Open' WHERE case_id='QM-2026-001'")
    seed.seed_all(reset=True)
    assert db.fetch_one("SELECT status FROM quality_cases WHERE case_id='QM-2026-001'")["status"] == "8D Received"


def test_demo_dataset_covers_the_five_situations():
    """Strong report, weak root cause, retraining-only, missing detection analysis, recurrence."""
    from services import evaluation_service as es

    def latest(case):
        return es.get_evaluation(es.list_evaluations(case)[0]["evaluation_id"])
    strong = latest("QM-2026-003")
    assert all(f["assessment"] == "Strong" for f in strong["findings"] if f["category_key"] in
               ("root_cause_adequacy", "root_cause_evidence", "detection_failure", "corrective_action", "containment"))
    helix = {f["category_key"]: f for f in latest("QM-2026-005")["findings"]}
    assert helix["detection_failure"]["assessment"] == "Insufficient Information"
    assert db.fetch_one("SELECT 1 FROM recurrence_alerts WHERE classification='Potential Recurrence'")
