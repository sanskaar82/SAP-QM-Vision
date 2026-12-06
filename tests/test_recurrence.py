import config
import pandas as pd

from database import db
from services import inspection_service as ins, recurrence_service as rs


def alert(case):
    return next((a for a in rs.list_alerts() if a["related_case_id"] == case), None)


def test_abc_surface_crack_recurrence_is_detected():
    a = alert("QM-2025-014")
    assert a and a["classification"] == "Potential Recurrence" and a["severity"] == "High"
    assert a["detected_on"] == "2026-02-20"
    assert abs(a["pre_rate"] - 0.077) < 1e-9 and abs(a["best_post_rate"] - 0.008) < 1e-9 and abs(a["latest_rate"] - 0.076) < 1e-9
    assert a["p_value"] < 0.001
    assert a["explanation_mode"] == "template"                       # honest label when no AI is configured
    assert "Potential recurrence detected" in a["ai_explanation"]
    assert a["details"]["next_steps"] and a["details"]["caveats"]


def test_low_volume_increase_is_not_called_a_recurrence():
    a = alert("QM-2025-021")
    assert a and a["classification"] == "Increase - Insufficient Evidence" and a["severity"] == "Low"
    an = rs.analyze_case("QM-2025-021")
    assert an["qualifying"] == [] and an["weak_signals"][0]["inspected"] == 50 and not an["weak_signals"][0]["volume_ok"]


def test_other_defect_types_are_not_mixed_in():
    an = rs.analyze_case("QM-2025-014")
    assert set(an["matched"]["defect_type"]) == {"Surface Crack"}
    assert "Edge Burr" in set(an["excluded"]["defect_type"])


def test_lexical_semantic_matching():
    m = "Brake Assembly"
    case = "Surface cracks in brake components"
    assert rs.lexical_similarity(case, "Hairline cracks visible on the surface of brake assembly flange", m) >= rs.SIM_THRESHOLD
    assert rs.lexical_similarity(case, "Sharp edge burrs on brake assembly bracket", m) < rs.SIM_THRESHOLD
    assert rs.lexical_similarity("Thread damage on M10 flange bolts", "Damaged threads found on M10 flange bolt", "M10 Flange Bolt") >= rs.SIM_THRESHOLD


def test_uploading_new_records_updates_the_alert():
    df, errors = ins.parse_upload((config.SAMPLE_INSPECTIONS_DIR / "new_inspection_upload_sample.csv").read_bytes(), "n.csv")
    assert not errors and ins.insert_records(df) == 2
    rs.run_detection(use_ai=False)
    a = alert("QM-2025-014")
    assert a["detected_on"] == "2026-02-20" and len(a["details"]["qualifying"]) == 3     # Feb 20, Mar 6, Mar 20
    assert abs(a["latest_rate"] - 36 / 500) < 1e-9
    assert len([x for x in rs.list_alerts() if x["related_case_id"] == "QM-2025-014"]) == 1


def test_no_alert_when_corrective_action_holds():
    db.execute("DELETE FROM recurrence_alerts")
    db.execute("DELETE FROM inspection_records WHERE supplier_id='SUP-001' AND defect_type='Surface Crack' AND inspection_date='2026-02-20'")
    df = pd.DataFrame([{"supplier_id": "SUP-001", "material": "Brake Assembly", "inspection_date": "2026-02-20", "lot_number": "X",
                        "inspected_qty": 500, "defective_qty": 5, "defect_type": "Surface Crack",
                        "defect_description": "Surface cracks on brake assembly mounting flange"}])
    ins.insert_records(df)
    rs.run_detection()
    assert alert("QM-2025-014") is None


def test_small_random_fluctuation_is_not_flagged():
    db.execute("DELETE FROM recurrence_alerts")
    db.execute("UPDATE inspection_records SET defective_qty=8 WHERE inspection_date='2026-02-20' AND defect_type='Surface Crack'")
    rs.run_detection()
    assert alert("QM-2025-014") is None                              # 8/500 vs 4/500 is not significant


def test_alert_status_workflow_and_no_automatic_transactions():
    a = alert("QM-2025-014")
    rs.set_alert_status(a["alert_id"], "Acknowledged", "Checked with supplier")
    assert alert("QM-2025-014")["status"] == "Acknowledged" and alert("QM-2025-014")["engineer_note"] == "Checked with supplier"
    # the closed case must stay closed: detection never reopens notifications
    assert db.fetch_one("SELECT status FROM quality_cases WHERE case_id='QM-2025-014'")["status"] == "Closed"


def test_ai_semantic_path_and_explanation_with_mocked_provider(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    from services import ai_service

    def fake(system, prompt, temperature=0.1):
        if "SAME defect" in system:
            descs = [l[2:] for l in prompt.splitlines() if l.startswith("- ")]
            return {"matches": [{"description": d, "same_defect": "crack" in d.lower(), "similarity": 0.9, "reason": "mock"} for d in descs]}
        return {"explanation": "Mock AI explanation of the rebound.", "next_steps": ["Inspect lots"], "caveats": ["Mock"]}
    monkeypatch.setattr(ai_service, "generate_json", fake)
    rs.run_detection(use_ai=True)
    a = alert("QM-2025-014")
    assert a["explanation_mode"] == "live-ai" and a["ai_explanation"] == "Mock AI explanation of the rebound."
    assert a["details"]["method"] == "AI semantic comparison"
