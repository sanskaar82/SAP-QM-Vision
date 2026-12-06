"""Synthetic demonstration data: suppliers, quality cases, 8D reports, corrective actions, inspections,
evaluations (pre-loaded, labelled 'seed') and engineer feedback. All data is fictional."""
import pandas as pd

import config
from database import db
from services import evaluation_service, feedback_service, inspection_service, recurrence_service

ENG = {"QM-2026-001": "A. Rao", "QM-2025-014": "A. Rao", "QM-2025-021": "M. Iyer", "QM-2026-003": "M. Iyer",
       "QM-2026-004": "A. Rao", "QM-2026-005": "S. Khan", "QM-2026-006": "M. Iyer", "QM-2026-007": "S. Khan",
       "QM-2026-008": "M. Iyer", "QM-2026-009": "S. Khan"}

# case_id, supplier, material, material_no, defect, category, date_reported, status, qty, severity, closed_date, notes
CASES = [
    ("QM-2026-001", "SUP-001", "Brake Assembly", "BA-4410", "Surface cracks in brake components (mounting flange)", "Surface Crack",
     "2026-02-24", "8D Received", 500, "Critical", None, "Customer complaint after incoming inspection of lot BA-2602-B. Supplier 8D received 2026-03-02."),
    ("QM-2025-014", "SUP-001", "Brake Assembly", "BA-4410", "Surface cracks in brake components", "Surface Crack",
     "2025-12-08", "Closed", 500, "Critical", "2026-02-10", "Root cause: quenchant concentration drift. Corrective action approved and implemented 2026-02-01."),
    ("QM-2025-021", "SUP-003", "M10 Flange Bolt", "FB-M10-88", "Thread damage - flattened thread crests on M10 flange bolts", "Thread Damage",
     "2025-12-02", "Closed", 200, "Major", "2026-01-25", "Thread-rolling die wear. Corrective action approved and implemented 2026-01-12."),
    ("QM-2026-003", "SUP-002", "Engine Mount Bracket", "EMB-310", "Gas porosity at bolt boss of engine mount bracket", "Porosity",
     "2026-02-26", "Engineer Reviewed", 400, "Major", None, "Supplier 8D reviewed. Effectiveness review due in 3 months."),
    ("QM-2026-004", "SUP-004", "Door Seal Profile", "DS-220", "Cross-section height out of tolerance on door seal profile", "Dimensional",
     "2026-03-03", "8D Received", 800, "Major", None, "Lot DS-2603-A. 8D received 2026-03-16."),
    ("QM-2026-005", "SUP-005", "Wire Harness", "WH-77", "Crimp pull-force below minimum on pin 4 terminal", "Crimp Pull Force",
     "2026-02-28", "AI Analysed", 60, "Critical", None, "AI evaluation available; awaiting engineer approval."),
    ("QM-2026-006", "SUP-002", "Engine Mount Bracket", "EMB-310", "Hole position out of tolerance on mounting face", "Dimensional",
     "2026-03-14", "8D Requested", 12, "Minor", None, "8D requested 2026-03-14, due 2026-03-28."),
    ("QM-2026-007", "SUP-004", "Door Seal Profile", "DS-220", "Surface contamination (oil marks) on seal profile", "Contamination",
     "2026-03-17", "8D Requested", 40, "Minor", None, "8D requested 2026-03-17."),
    ("QM-2026-008", "SUP-003", "M10 Flange Bolt", "FB-M10-88", "Zinc coating thickness below specification", "Coating",
     "2026-03-11", "Open", 100, "Major", None, "Containment active; 8D to be requested."),
    ("QM-2026-009", "SUP-005", "Wire Harness", "WH-77", "Insulation damage near connector entry", "Insulation",
     "2026-03-18", "8D Requested", 25, "Major", None, "8D requested 2026-03-18."),
]

# case_id, type, description, owner, implemented, approval, effectiveness
ACTIONS = [
    ("QM-2025-014", "Containment", "Block 4,000 housings (lots BA-2511-A/B); 100% visual and dye-penetrant sorting", "ABC Quality Manager", "2025-12-10", "Approved", "Effective"),
    ("QM-2025-014", "Corrective", "Restore quenchant to 20%; weekly refractometer check with control chart; re-validate furnace load profile", "ABC Heat-Treatment Supervisor", "2026-02-01", "Approved", "Monitoring"),
    ("QM-2025-014", "Preventive", "Add quenchant concentration with reaction limits to the control plan; quench tank check in shift audit", "ABC Quality Manager", "2026-02-05", "Approved", "Not assessed"),
    ("QM-2025-021", "Containment", "Block lot FB-2510-D (12,000 pcs), 100% optical sorting, 940 scrapped", "Nordic Quality Manager", "2025-12-05", "Approved", "Effective"),
    ("QM-2025-021", "Corrective", "Track die life by piece counter with automatic stop at 240,000 pcs; thread gauge check every 2 hours", "Nordic Tooling Engineer", "2026-01-12", "Approved", "Monitoring"),
    ("QM-2025-021", "Preventive", "Update control plan and die-change work instruction; die inventory with piece counts", "Nordic Quality Manager", "2026-01-15", "Approved", "Not assessed"),
    ("QM-2026-003", "Containment", "Quarantine 6,200 brackets; 100% X-ray sorting; 412 scrapped", "Delta Quality Manager", "2026-02-28", "Approved", "Effective"),
    ("QM-2026-003", "Corrective", "Replace vacuum valve seat; vacuum alarm with shot-reject interlock; die temperature monitoring", "Delta Process Engineer", "2026-03-05", "Pending", "Not assessed"),
    ("QM-2026-001", "Containment", "Block remaining stock of lot BA-2602-B (supplier statement, quantities not given)", "ABC Quality Manager", "2026-03-02", "Pending", "Not assessed"),
    ("QM-2026-001", "Corrective", "Operator retraining on handling of forged components (supplier proposal)", "ABC Production Supervisor", None, "Pending", "Not assessed"),
    ("QM-2026-004", "Corrective", "Retrain Extrusion Line 3 operators on WI-EXT-07 (completed 2026-03-14)", "Sigma Line 3 Supervisor", "2026-03-14", "Pending", "Not assessed"),
    ("QM-2026-005", "Corrective", "Replace applicator A-12; 2-hourly crimp height check", "Helix Tooling Engineer", "2026-03-10", "Pending", "Not assessed"),
]

# (sample file, case) -> stored as eight_d_reports
REPORTS = [
    ("QM-2026-001", "QM-2026-001_ABC_8D.txt", "ABC-8D-0317"),
    ("QM-2025-014", "QM-2025-014_ABC_8D.txt", "ABC-8D-0291"),
    ("QM-2025-021", "QM-2025-021_NORDIC_8D.txt", "NFG-8D-1180"),
    ("QM-2026-003", "QM-2026-003_DELTA_8D.txt", "DPC-8D-2211"),
    ("QM-2026-004", "QM-2026-004_SIGMA_8D.txt", "SRS-8D-0092"),
    ("QM-2026-005", "QM-2026-005_HELIX_8D.txt", "HEX-8D-0458"),
]

# Seeded evaluations (pre-loaded, mode='seed'): case -> timestamp
SEED_EVALS = [("QM-2025-014", "2026-02-06 10:20:00"), ("QM-2025-021", "2026-01-18 14:05:00"),
              ("QM-2026-003", "2026-03-10 09:40:00")]
# Evaluated AFTER the feedback above exists so feedback retrieval is real: (case, ts)
SEED_EVAL_AFTER_FEEDBACK = ("QM-2026-005", "2026-03-13 11:15:00")

# Seeded engineer decisions: (case, category, decision, edited_assessment, edited_text, comment, timestamp)
SEED_DECISIONS = {
    "QM-2025-014": {
        "detection_failure": ("ACCEPT", None, None,
                              "Agreed. Concentration checks were too infrequent; the supplier was asked for the outgoing-inspection rationale.",
                              "2026-02-06 11:00:00"),
        "corrective_action": ("EDIT", "Strong",
                              "Assessment: Strong\nExplanation: Weekly refractometer checks with a control chart and a re-validated furnace profile are process-level controls that address the established cause. A plan to report crack rates on the next three lots is an acceptable effectiveness mechanism at this stage.",
                              "Weekly checks with a control chart are an acceptable effectiveness mechanism. Do not downgrade a corrective action solely because lot results are not yet available; ask for a verification plan instead.",
                              "2026-02-06 11:05:00"),
        "completeness": ("REJECT", None, None,
                         "Role titles are acceptable in D1 for this supplier template; named team members are not required. Do not flag a missing named team as a completeness weakness.",
                         "2026-02-06 11:10:00"),
    },
    "QM-2025-021": {
        "containment": ("REJECT", None, None,
                        "Containment quantities are stated in D3 (12,000 pieces blocked, 940 scrapped), and sampling the adjacent lots is proportionate. Do not flag missing stock quantities when D3 states them.",
                        "2026-01-18 14:30:00"),
    },
    "QM-2026-003": {
        "preventive_action": ("EDIT", "Needs Improvement",
                              "Assessment: Needs Improvement\nExplanation: FMEA update and maintenance interval are good, but the interlock roll-out to the remaining dies is still open, so prevention is not yet complete.",
                              "Do not rate preventive action Strong while the roll-out to similar dies is still open; hold it at Needs Improvement until completion is verified.",
                              "2026-03-10 10:15:00"),
    },
}


def _ts(table, col, where_col, where_val, ts):
    db.execute(f"UPDATE {table} SET {col}=? WHERE {where_col}=?", (ts, where_val))


def seed_all(reset: bool = True) -> dict:
    db.init_db(reset=reset)
    now = db.now_iso()
    with db.get_conn() as conn:
        sup = pd.read_csv(config.SAMPLE_SUPPLIERS_DIR / "suppliers.csv")
        for r in sup.to_dict("records"):
            conn.execute("INSERT INTO suppliers VALUES (?,?,?,?,?,?)",
                         (r["supplier_id"], r["name"], r["country"], r["commodity"], r["contact"], r["quality_score"]))
        for c in CASES:
            conn.execute("""INSERT INTO quality_cases (case_id, supplier_id, material, material_no, defect_description,
                            defect_category, date_reported, status, assigned_engineer, qty_affected, severity, closed_date, notes)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                         (c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7], ENG[c[0]], c[8], c[9], c[10], c[11]))
        for a in ACTIONS:
            conn.execute("""INSERT INTO corrective_actions (case_id, action_type, description, owner, implemented_date,
                            approval_status, effectiveness_status) VALUES (?,?,?,?,?,?,?)""", a)
        for case_id, fname, no in REPORTS:
            text = (config.SAMPLE_REPORTS_DIR / fname).read_text(encoding="utf-8").strip()
            conn.execute("""INSERT INTO eight_d_reports (case_id, filename, file_type, extracted_text, supplier_8d_no, source, uploaded_at)
                            VALUES (?,?,?,?,?,?,?)""", (case_id, fname, "txt", text, no, "sample", now))
    inspection_service.insert_records(pd.read_csv(config.SAMPLE_INSPECTIONS_DIR / "historical_inspections.csv")
                                      .where(lambda d: d.notna(), None), source="sample")
    # --- pre-loaded AI evaluations and engineer decisions
    for case_id, ts in SEED_EVALS:
        _seed_eval(case_id, ts)
    case_id, ts = SEED_EVAL_AFTER_FEEDBACK
    _seed_eval(case_id, ts)
    # --- recurrence detection (statistics + lexical matching; explanations are templates, labelled as such)
    recurrence_service.run_detection(use_ai=False)
    return summary()


def _seed_eval(case_id: str, ts: str) -> None:
    report = db.fetch_one("SELECT report_id FROM eight_d_reports WHERE case_id=?", (case_id,))
    eid = evaluation_service.evaluate_report(report["report_id"], use_feedback=True, mode="seed")
    db.execute("UPDATE ai_evaluations SET created_at=?, analysis_seconds=NULL WHERE evaluation_id=?", (ts, eid))
    for cat, (decision, edited_a, edited_t, comment, fts) in SEED_DECISIONS.get(case_id, {}).items():
        f = db.fetch_one("SELECT finding_id FROM ai_findings WHERE evaluation_id=? AND category_key=?", (eid, cat))
        fid = feedback_service.save_feedback(f["finding_id"], decision, comment, edited_a, edited_t)
        db.execute("UPDATE human_feedback SET created_at=? WHERE feedback_id=?", (fts, fid))
    if case_id in SEED_DECISIONS or case_id == "QM-2026-003":
        # the engineer accepted all remaining findings of the fully reviewed seed evaluations
        for f in db.fetch_all("SELECT finding_id, category_key FROM ai_findings WHERE evaluation_id=?", (eid,)):
            if not db.fetch_one("SELECT 1 FROM human_feedback WHERE finding_id=?", (f["finding_id"],)):
                fid = feedback_service.save_feedback(f["finding_id"], "ACCEPT", "")
                db.execute("UPDATE human_feedback SET created_at=? WHERE feedback_id=?", (ts, fid))
        feedback_service.refresh_review_status(eid)
    # Seeded cases that were fully reviewed keep their intended status
    if case_id in ("QM-2025-014", "QM-2025-021"):
        db.execute("UPDATE quality_cases SET status='Closed' WHERE case_id=?", (case_id,))


def summary() -> dict:
    out = {}
    for t in ("suppliers", "quality_cases", "eight_d_reports", "ai_evaluations", "ai_findings", "corrective_actions",
              "inspection_records", "recurrence_alerts", "human_feedback", "feedback_usage"):
        out[t] = db.fetch_one(f"SELECT COUNT(*) n FROM {t}")["n"]
    return out


if __name__ == "__main__":
    print(seed_all(reset=True))
