"""Headless UI tests: run the real Streamlit script with streamlit.testing (AppTest) and drive the demo workflow."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from database import db

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PAGES = ["Dashboard", "Supplier Quality Cases", "8D Report Analysis", "Inspection Monitoring", "Feedback History"]


def new_app(**state):
    at = AppTest.from_file(APP, default_timeout=60)
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_without_exceptions(page):
    at = new_app(nav=page)
    assert not at.exception, [e.value for e in at.exception]


def test_dashboard_contents_come_from_the_database():
    at = new_app(nav="Dashboard")
    html = " ".join(m.value for m in at.markdown)
    assert "Total quality cases" in html and "Potential recurring defects" in html
    assert any("QM-2026-001" in m.value for m in at.markdown)       # pending case offered on the dashboard
    assert len(at.tabs) == 2


def test_dashboard_open_button_navigates_to_analysis():
    at = new_app(nav="Dashboard")
    at.button(key="todo_QM-2026-001").click().run()
    assert not at.exception
    assert at.session_state["nav"] == "8D Report Analysis" and at.session_state["selected_case"] == "QM-2026-001"


def test_full_demo_workflow_in_the_ui():
    # Steps 2-5: open report, analyse, review one finding, save feedback
    at = new_app(nav="8D Report Analysis", selected_case="QM-2026-001")
    assert any("DEMONSTRATION MODE" in m.value or "Demonstration mode" in m.value for m in at.markdown)
    at.button(key="ra_analyse").click().run()
    assert not at.exception, [e.value for e in at.exception]
    ev = db.fetch_one("SELECT * FROM ai_evaluations WHERE case_id='QM-2026-001' ORDER BY evaluation_id DESC")
    assert ev and ev["mode"] == "demo"
    f = db.fetch_one("SELECT finding_id FROM ai_findings WHERE evaluation_id=? AND category_key='corrective_action'", (ev["evaluation_id"],))
    key = f"dec_{f['finding_id']}"
    at.radio(key=key).set_value("Edit").run()
    at.text_area(key=f"cmt_{f['finding_id']}").set_value(
        "Do not automatically classify retraining as inadequate. Evaluate whether it is supported by process-level controls and effectiveness evidence.")
    at.text_area(key=f"edit_t_{f['finding_id']}").set_value("Assessment: Needs Improvement\nExplanation: judge retraining on process controls.")
    at.selectbox(key=f"edit_a_{f['finding_id']}").set_value("Needs Improvement").run()
    at.button(key=f"save_review_{ev['evaluation_id']}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    fb = db.fetch_one("SELECT * FROM human_feedback WHERE finding_id=?", (f["finding_id"],))
    assert fb["decision"] == "EDIT" and "retraining" in fb["comment"] and fb["review_seconds"] is not None

    # Step 6: analyse the similar report; the stored feedback must influence it
    at = new_app(nav="8D Report Analysis", selected_case="QM-2026-004")
    at.button(key="ra_analyse").click().run()
    assert not at.exception, [e.value for e in at.exception]
    ev2 = db.fetch_one("SELECT * FROM ai_evaluations WHERE case_id='QM-2026-004' ORDER BY evaluation_id DESC")
    infl = db.fetch_one("SELECT feedback_influence, assessment FROM ai_findings WHERE evaluation_id=? AND category_key='corrective_action'",
                        (ev2["evaluation_id"],))
    assert infl["feedback_influence"] and infl["assessment"] == "Needs Improvement"
    html = " ".join(m.value for m in at.markdown)
    assert "Influenced by earlier engineer feedback" in html or any(
        "Influenced by earlier engineer feedback" in e.value for e in at.markdown)

    # Feedback History shows both
    at = new_app(nav="Feedback History")
    assert not at.exception
    assert len(at.dataframe) >= 2


def test_inspection_page_shows_the_recurrence_alert():
    at = new_app(nav="Inspection Monitoring")
    html = " ".join(m.value for m in at.markdown)
    assert "POTENTIAL RECURRENCE" in html and "QM-2025-014" in html
    assert "Potential recurrence detected" in html


def test_inspection_sample_upload_flow():
    at = new_app(nav="Inspection Monitoring")
    [b for b in at.button if b.label == "Load the sample file instead"][0].click().run()
    assert not at.exception
    imp = [b for b in at.button if b.label.startswith("Import")]
    assert imp, "import button should appear for the valid sample file"
    imp[0].click().run()
    assert not at.exception
    assert db.fetch_one("SELECT COUNT(*) n FROM inspection_records WHERE lot_number='BA-2603-A'")["n"] == 1


def test_create_case_form():
    at = new_app(nav="Supplier Quality Cases")
    assert not at.exception
    next(t for t in at.text_input if t.label == "Material").set_value("Test Bracket")
    next(t for t in at.text_area if t.label == "Defect description").set_value("Paint flaking on bracket surface")
    next(b for b in at.button if b.label == "Create case").click().run()
    assert not at.exception, [e.value for e in at.exception]
    row = db.fetch_one("SELECT * FROM quality_cases WHERE material='Test Bracket'")
    assert row and row["status"] == "8D Requested" and row["case_id"].startswith("QM-")
    assert at.session_state["selected_case"] == row["case_id"]


def test_case_without_report_shows_upload_prompt():
    at = new_app(nav="8D Report Analysis", selected_case="QM-2026-006")
    assert not at.exception
    assert any("no 8D report yet" in i.value for i in at.info)
