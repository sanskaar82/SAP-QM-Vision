import io

import pytest

import config
from database import db
from services import ai_service, demo_results, document_service, evaluation_service as es, benchmark_service as bm
from tests.conftest import raw_from_prepared


def report_id(case):
    return db.fetch_one("SELECT report_id FROM eight_d_reports WHERE case_id=?", (case,))["report_id"]


# ---------- document handling
def test_txt_docx_pdf_extraction():
    txt = b"D4 Root cause: die wear exceeded the limit and was not detected for three weeks of production."
    assert "die wear" in document_service.extract_text(txt, "a.txt")
    from docx import Document
    d = Document()
    d.add_paragraph("D4 Root cause: vacuum valve leakage caused porosity in the bolt boss area of the casting.")
    b = io.BytesIO()
    d.save(b)
    assert "vacuum valve" in document_service.extract_text(b.getvalue(), "r.docx")
    import pymupdf as fitz
    pdf = fitz.open()
    pg = pdf.new_page()
    pg.insert_text((72, 72), "D2 Problem: surface cracks were found on 38 of 500 brake housings.")
    assert "surface cracks" in document_service.extract_text(pdf.tobytes(), "r.pdf")


def test_unsupported_and_empty_documents():
    with pytest.raises(document_service.DocumentError, match="Unsupported"):
        document_service.extract_text(b"x", "r.xlsx")
    with pytest.raises(document_service.DocumentError):
        document_service.extract_text(b"", "r.txt")
    with pytest.raises(document_service.DocumentError, match="No readable text"):
        document_service.extract_text(b"  hi  ", "r.txt")


def test_corrupt_pdf_is_reported_not_crashed():
    with pytest.raises(document_service.DocumentError):
        document_service.extract_text(b"%PDF-1.4 this is not really a pdf", "r.pdf")


def test_pdf_of_sample_report_is_recognised_in_demo_mode():
    import pymupdf as fitz
    text = (config.SAMPLE_REPORTS_DIR / "QM-2026-001_ABC_8D.txt").read_text(encoding="utf-8")
    pdf = fitz.open()
    pg = pdf.new_page()
    pg.insert_textbox(fitz.Rect(40, 40, 560, 800), text, fontsize=8)
    extracted = document_service.extract_text(pdf.tobytes(), "r.pdf")
    assert demo_results.match_sample(extracted) == "R1"


# ---------- validation of model output
def test_valid_output_passes_and_verifies_quotes():
    text = (config.SAMPLE_REPORTS_DIR / "QM-2026-001_ABC_8D.txt").read_text(encoding="utf-8")
    out = es.validate_ai_output(raw_from_prepared("R1"), text)
    assert len(out["categories"]) == 7
    assert all(e["verified"] for c in out["categories"] for e in c["evidence"])


def test_invented_evidence_is_flagged_not_trusted():
    text = (config.SAMPLE_REPORTS_DIR / "QM-2026-001_ABC_8D.txt").read_text(encoding="utf-8")
    raw = raw_from_prepared("R1")
    raw["categories"][0]["evidence"] = ["The supplier performed a full metallurgical analysis."]
    out = es.validate_ai_output(raw, text)
    assert out["categories"][0]["evidence"][0]["verified"] is False


@pytest.mark.parametrize("mutate,msg", [
    (lambda r: r["categories"].pop(), "Missing categories"),
    (lambda r: r["categories"][0].update(assessment="Excellent"), "Invalid assessment"),
    (lambda r: r["categories"][0].update(explanation=""), "Empty explanation"),
    (lambda r: r["overall"].update(decision="Maybe"), "Invalid overall decision"),
    (lambda r: r.pop("overall"), "overall"),
])
def test_invalid_outputs_rejected(mutate, msg):
    raw = raw_from_prepared("R1")
    mutate(raw)
    with pytest.raises(es.ValidationError, match=msg):
        es.validate_ai_output(raw, "text")


def test_unknown_feedback_ids_are_dropped():
    raw = raw_from_prepared("R1")
    raw["categories"][3]["applied_feedback_ids"] = [999]
    raw["categories"][3]["feedback_influence"] = "made-up"
    out = es.validate_ai_output(raw, "x", allowed_feedback_ids={1})
    assert out["categories"][3]["applied_feedback_ids"] == [] and out["categories"][3]["feedback_influence"] is None


def test_extract_json_handles_fences_and_garbage():
    assert ai_service.extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert ai_service.extract_json('Sure! {"a": 2} hope that helps') == {"a": 2}
    with pytest.raises(ai_service.AIError):
        ai_service.extract_json("not json at all")


# ---------- live path with a mocked provider (no network)
def test_live_evaluation_persists_and_retries_invalid_json(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    calls = []

    def fake(system, prompt, temperature=0.1):
        calls.append(prompt)
        if len(calls) == 1:
            raise ai_service.AIError("The model response was not valid JSON.")
        return raw_from_prepared("R1")
    monkeypatch.setattr(ai_service, "generate_json", fake)
    eid = es.evaluate_report(report_id("QM-2026-001"))
    ev = es.get_evaluation(eid)
    assert ev["mode"] == "live" and len(calls) == 2 and "rejected" in calls[1]
    assert {f["category_key"] for f in ev["findings"]} >= {k for k, _, _ in config.CATEGORIES}


def test_live_failures_become_user_errors(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")

    def boom(*a, **k):
        raise ai_service.AIError("The AI request timed out after 90s.")
    monkeypatch.setattr(ai_service, "generate_json", boom)
    with pytest.raises(es.EvaluationError, match="timed out"):
        es.evaluate_report(report_id("QM-2026-001"))
    assert db.fetch_one("SELECT COUNT(*) n FROM ai_evaluations WHERE case_id='QM-2026-001'")["n"] == 0


def test_http_layer_maps_errors(monkeypatch):
    """Exercise the real HTTP code path with a mocked requests.post: bad status and non-JSON bodies."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy")

    class R:
        def __init__(self, code, body):
            self.status_code, self._b, self.text = code, body, str(body)

        def json(self):
            if isinstance(self._b, Exception):
                raise ValueError("bad")
            return self._b
    monkeypatch.setattr(ai_service.requests, "post", lambda *a, **k: R(401, "unauthorized"))
    with pytest.raises(ai_service.AIError, match="HTTP 401"):
        ai_service.generate_json("s", "p")
    monkeypatch.setattr(ai_service.requests, "post",
                        lambda *a, **k: R(200, {"choices": [{"message": {"content": "```json\n{\"ok\": true}\n```"}}]}))
    assert ai_service.generate_json("s", "p") == {"ok": True}

    def timeout(*a, **k):
        raise ai_service.requests.Timeout()
    monkeypatch.setattr(ai_service.requests, "post", timeout)
    monkeypatch.setattr(ai_service.time, "sleep", lambda s: None)
    with pytest.raises(ai_service.AIError, match="timed out"):
        ai_service.generate_json("s", "p")


def test_missing_credentials():
    assert ai_service.active_provider()["mode"] == "demo"
    with pytest.raises(ai_service.AIUnavailable):
        ai_service.generate_json("s", "p")
    with pytest.raises(ai_service.AIUnavailable):
        es.evaluate_report(report_id("QM-2026-001"), mode="live")


def test_prompt_contains_context_criteria_and_untrusted_marker():
    ctx = es.get_case_context("QM-2026-001")
    p = es.build_prompt("REPORT BODY", ctx, [], {"missing_sections": ["D3"]})
    assert "QM-2026-001" in p and "ABC Automotive Components" in p and "REPORT BODY" in p and "root_cause_adequacy" in p
    assert "D3" in p and "NEVER invent" in es.SYSTEM_PROMPT and "untrusted" in es.SYSTEM_PROMPT.lower()


# ---------- demo mode honesty
def test_demo_evidence_quotes_are_verbatim_in_every_sample():
    for key, fname in demo_results.SAMPLE_FILES.items():
        text = (config.SAMPLE_REPORTS_DIR / fname).read_text(encoding="utf-8")
        res = demo_results.demo_evaluation(text, [])
        bad = [e["quote"] for c in res["categories"] for e in c["evidence"] if not e["verified"]]
        assert not bad, (key, bad)


def test_demo_mode_is_labelled_and_refuses_unknown_documents():
    eid = es.evaluate_report(report_id("QM-2026-001"))
    assert es.get_evaluation(eid)["mode"] == "demo"
    rid = es.add_report("QM-2026-006", "x.txt", b"Totally different supplier report text about something else entirely, with enough characters.")
    with pytest.raises(es.EvaluationError, match="prepared results"):
        es.evaluate_report(rid)


def test_weak_report_findings_match_the_demo_story():
    ev = es.get_evaluation(es.evaluate_report(report_id("QM-2026-001")))
    a = {f["category_key"]: f["assessment"] for f in ev["findings"]}
    assert a["root_cause_adequacy"] == "Needs Improvement" and a["corrective_action"] == "Inadequate"
    assert a["detection_failure"] == "Insufficient Information"
    assert len(ev["supplier_questions"]) >= 4


def test_strong_report_is_recognised_as_good():
    ev = es.get_evaluation(es.evaluate_report(report_id("QM-2026-003")))
    assert ev["overall_decision"] == "Accept report"


def test_adding_report_moves_case_to_8d_received():
    es.add_report("QM-2026-006", "n.txt", b"Supplier 8D: root cause was found in the fixture; corrective action completed by date.")
    assert db.fetch_one("SELECT status FROM quality_cases WHERE case_id='QM-2026-006'")["status"] == "8D Received"


# ---------- benchmark scoring (pure logic with a fake evaluator; no AI performance number is claimed here)
def _fake_eval(flag_planted: bool, flag_all=False):
    ds = {i["text"]: i for i in bm.load_dataset()}

    def ev(text, ctx):
        item = ds[text]
        cats = []
        for k, n, _ in config.CATEGORIES:
            weak = flag_all or (flag_planted and k in item["planted"])
            cats.append({"key": k, "assessment": "Inadequate" if weak else "Strong"})
        return {"categories": cats}
    return ev


def test_benchmark_dataset_shape():
    ds = bm.load_dataset()
    assert len(ds) >= 8 and sum(len(i["planted"]) for i in ds) >= 10 and any(not i["planted"] for i in ds)


def test_benchmark_scoring_perfect_lazy_and_paranoid():
    perfect = bm.run_benchmark(evaluator=_fake_eval(True))
    assert perfect["detection_rate"] == 1.0 and perfect["false_flags"] == 0
    lazy = bm.run_benchmark(evaluator=_fake_eval(False))
    assert lazy["detection_rate"] == 0.0 and len(lazy["misses"]) == lazy["planted_total"]
    paranoid = bm.run_benchmark(evaluator=_fake_eval(False, flag_all=True))
    assert paranoid["detection_rate"] == 1.0 and paranoid["false_flag_rate"] == 1.0
    assert len(bm.list_runs()) == 3 and bm.latest_run()["run_id"] == bm.list_runs()[0]["run_id"]


def test_benchmark_refuses_demo_mode():
    with pytest.raises(ai_service.AIUnavailable):
        bm.run_benchmark()
