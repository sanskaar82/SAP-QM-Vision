"""Page 3: 8D Report Analysis (Feature A) with the human review loop (Feature C)."""
from datetime import datetime

import pandas as pd
import streamlit as st

import config
from components import findings as fcomp
from components.theme import assessment_badge, badge, callout, esc, page_title, status_badge
from database import db
from services import ai_service, demo_results, document_service, evaluation_service, feedback_service


def _select(label, options, current, fmt=str, key=None):
    idx = options.index(current) if current in options else 0
    return st.selectbox(label, options, index=idx, format_func=fmt, key=key)


def render():
    page_title("8D Report Analysis", "AI evaluates the supplier's reasoning. The engineer reviews and decides.")
    cases = db.fetch_all("SELECT c.case_id, c.defect_description, s.name AS supplier FROM quality_cases c JOIN suppliers s USING (supplier_id) ORDER BY c.case_id")
    ids = [c["case_id"] for c in cases]
    labels = {c["case_id"]: f"{c['case_id']} · {c['supplier']} · {c['defect_description'][:60]}" for c in cases}
    default = st.session_state.get("selected_case") or "QM-2026-001"
    case_id = _select("Quality case", ids, default, lambda i: labels[i], key="ra_case_widget")
    if case_id != st.session_state.get("selected_case"):
        st.session_state["selected_case"] = case_id
        st.session_state["selected_evaluation_id"] = None
    ctx = evaluation_service.get_case_context(case_id)

    a, b, c = st.columns(3)
    a.markdown(f"**Supplier**<br>{esc(ctx['supplier_name'])}", unsafe_allow_html=True)
    b.markdown(f"**Material**<br>{esc(ctx['material'])} {esc(ctx['material_no'] or '')}", unsafe_allow_html=True)
    c.markdown(f"**Case**<br>{ctx['case_id']} · {status_badge(ctx['status'])}", unsafe_allow_html=True)
    st.markdown(f"**Reported defect:** {esc(ctx['defect_description'])} &nbsp;·&nbsp; reported {ctx['date_reported']} &nbsp;·&nbsp; "
                f"{ctx['qty_affected'] or '-'} pcs &nbsp;·&nbsp; severity {esc(ctx['severity'])}", unsafe_allow_html=True)

    reports = db.fetch_all("SELECT * FROM eight_d_reports WHERE case_id=? ORDER BY report_id DESC", (case_id,))
    st.markdown("#### 1 · Supplier 8D report")
    up = st.file_uploader("Upload an 8D report (PDF, DOCX or TXT)", key=f"ra_up_{case_id}")
    if up is not None and st.button("Extract text and attach", key=f"ra_attach_{case_id}"):
        try:
            rid = evaluation_service.add_report(case_id, up.name, up.getvalue())
            st.session_state["selected_report"] = rid
            st.success("Text extracted and report attached.")
            st.rerun()
        except document_service.DocumentError as exc:
            st.error(str(exc))
    if not reports:
        st.info("This case has no 8D report yet. Upload one above, or use the sample files in `data/sample_8d_reports/`.")
        return
    rids = [r["report_id"] for r in reports]
    rmap = {r["report_id"]: r for r in reports}
    rid = _select("Report", rids, st.session_state.get("selected_report"),
                  lambda i: f"#{i} · {rmap[i]['filename']} ({rmap[i]['source']}, {rmap[i]['uploaded_at'][:10]})", key="ra_report_widget")
    st.session_state["selected_report"] = rid
    report = rmap[rid]
    struct = document_service.check_structure(report["extracted_text"])
    chips = " ".join(badge(k, "b-green" if v else "b-amber") for k, v in struct["sections_present"].items())
    with st.expander(f"Extracted text · {struct['words']} words", expanded=False):
        st.markdown(f"Visible 8D sections: {chips}", unsafe_allow_html=True)
        st.text_area("Extracted report text", report["extracted_text"], height=300, disabled=True, label_visibility="collapsed")
    if struct["too_short"]:
        callout("This document is very short; the AI will probably report insufficient information.", "warn")

    st.markdown("#### 2 · AI evaluation")
    prov = ai_service.active_provider()
    c1, c2 = st.columns([1.2, 3])
    use_fb = c2.checkbox("Apply historical engineer feedback", value=True, key="ra_use_fb",
                         help="Retrieves the most relevant previous Accept/Edit/Reject decisions from SQLite and gives them to the evaluator.")
    n_fb = db.fetch_one("SELECT COUNT(*) n FROM human_feedback")["n"]
    c2.caption(f"{n_fb} stored feedback items available for contextual retrieval.")
    if prov["mode"] != "live":
        callout("<b>Demonstration mode.</b> No API key is configured, so analysis uses prepared sample results (bundled sample "
                "reports only). Feedback retrieval from SQLite is real; the prepared findings text is not live AI output.", "warn")
    run_clicked = c1.button("Analyse Report", type="primary", key="ra_analyse")
    if run_clicked:
        st.session_state.pop("ra_error", None)
        with st.spinner("Evaluating report…" if prov["mode"] == "live" else "Loading prepared demonstration evaluation…"):
            try:
                eid = evaluation_service.evaluate_report(rid, use_feedback=use_fb)
                st.session_state["selected_evaluation_id"] = eid
                st.rerun()
            except ai_service.AIUnavailable as exc:
                st.session_state["ra_error"] = ("unavailable", str(exc))
            except evaluation_service.EvaluationError as exc:
                st.session_state["ra_error"] = ("error", str(exc))
    err = st.session_state.get("ra_error")
    if err:
        st.error(err[1])
        if prov["mode"] == "live":
            if st.button("Run in demonstration mode instead (prepared sample results)", key="ra_demo_fallback"):
                try:
                    eid = evaluation_service.evaluate_report(rid, use_feedback=use_fb, mode="demo")
                    st.session_state.pop("ra_error", None)
                    st.session_state["selected_evaluation_id"] = eid
                    st.rerun()
                except evaluation_service.EvaluationError as exc:
                    st.error(str(exc))

    evs = [e for e in evaluation_service.list_evaluations(case_id) if e["report_id"] == rid]
    if not evs:
        st.info("No evaluation for this report yet. Click **Analyse Report**.")
        return
    eids = [e["evaluation_id"] for e in evs]
    emap = {e["evaluation_id"]: e for e in evs}
    cur = st.session_state.get("selected_evaluation_id")
    eid = _select("Evaluation", eids, cur if cur in eids else eids[0],
                  lambda i: f"#{i} · {emap[i]['created_at']} · {emap[i]['mode']} · {emap[i]['review_status']}", key="ra_eval_widget")
    st.session_state["selected_evaluation_id"] = eid
    _results(evaluation_service.get_evaluation(eid), report, eids)


def _results(ev: dict, report: dict, all_eids: list[int]):
    fcomp.mode_banner(ev)
    by_key = {f["category_key"]: f for f in ev["findings"]}
    overall = by_key[config.OVERALL_KEY]

    st.markdown("#### 3 · Result summary")
    cols = st.columns(4)
    for i, (key, name, letter) in enumerate(config.CATEGORIES):
        f = by_key[key]
        cols[i % 4].markdown(f'<div class="panel" style="padding:8px 12px"><div class="muted">{letter} · {esc(name)}</div>'
                             f'{assessment_badge(f["assessment"])}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="ai-box"><div class="tag">AI overall recommendation (advisory)</div>'
                f'<div style="margin:4px 0">{badge(overall["assessment"], "b-blue")}</div>{esc(overall["explanation"])}</div>',
                unsafe_allow_html=True)
    if ev["supplier_questions"]:
        st.markdown("**Recommended questions for the supplier**")
        for i, q in enumerate(ev["supplier_questions"], 1):
            st.markdown(f"{i}. {q}")
    unverified = [(f["category_name"], e["quote"]) for f in ev["findings"] for e in f["evidence"] if not e["verified"]]
    if unverified:
        callout(f"<b>{len(unverified)} quoted evidence item(s) could not be found verbatim in the document.</b> They are flagged below; "
                "verify them before relying on those findings.", "warn")

    _feedback_panel(ev)
    _comparison(ev, all_eids)

    st.markdown("#### 4 · Category findings and your review")
    st.caption("AI recommendations are shown in blue. Your decisions (green / amber / red) are stored separately and are used to "
               "improve later evaluations.")
    for f in ev["findings"]:
        fcomp.render_finding(f, ev, expanded=(f["category_key"] in ("corrective_action",) and not ev["decisions"]))

    pending = [f for f in ev["findings"] if f["finding_id"] not in ev["decisions"]]
    chosen = [f for f in pending if st.session_state.get(f"dec_{f['finding_id']}", "Not reviewed") != "Not reviewed"]
    st.markdown("#### 5 · Save review")
    done = len(ev["decisions"])
    st.markdown(f"{done} of {len(ev['findings'])} findings reviewed · {len(chosen)} decision(s) ready to save.")
    if st.button("Save review", type="primary", disabled=not chosen, key=f"save_review_{ev['evaluation_id']}"):
        _save(ev, chosen)


def _feedback_panel(ev: dict):
    st.markdown("#### Historical feedback used in this evaluation")
    if not ev["feedback_enabled"]:
        st.caption("Feedback was switched off for this run.")
        return
    used = ev["feedback_used"]
    if not used:
        st.caption("No previously recorded feedback was relevant to this report.")
        return
    applied = [u for u in used if u["influence_note"]]
    callout(f"{len(used)} relevant feedback item(s) retrieved from SQLite; <b>{len(applied)}</b> cited by the evaluator as having "
            "influenced an assessment." + (" <i>(Demonstration mode can adapt only the prepared rules; the rest is shown as retrieved.)</i>"
                                           if ev["mode"] != "live" else ""), "info")
    rows = [{"Feedback": f"#{u['feedback_id']}", "Category": config.CATEGORY_NAME.get(u["category_key"], u["category_key"]),
             "Earlier decision": u["decision"].title(), "From case": u["feedback_case_id"],
             "Engineer comment": u["comment"] or "", "Relevance": round(u["relevance"], 2),
             "How it influenced this assessment": u["influence_note"] or "Retrieved, not cited"} for u in used]
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)


def _comparison(ev: dict, all_eids: list[int]):
    older = [i for i in all_eids if i < ev["evaluation_id"]]
    if not older:
        return
    prev = evaluation_service.get_evaluation(older[0])
    pa = {f["category_key"]: f["assessment"] for f in prev["findings"]}
    rows, changed = [], 0
    for f in ev["findings"]:
        if f["category_key"] == config.OVERALL_KEY:
            continue
        diff = pa.get(f["category_key"]) != f["assessment"]
        changed += diff
        rows.append({"Category": f["category_name"], f"Previous (#{prev['evaluation_id']})": pa.get(f["category_key"]),
                     f"This evaluation (#{ev['evaluation_id']})": f["assessment"], "Changed": "yes" if diff else ""})
    with st.expander(f"Compare with previous evaluation of this report ({changed} assessment(s) changed)"):
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)


def _save(ev: dict, chosen: list[dict]):
    seconds = None
    if ev["mode"] in ("live", "demo"):
        try:
            seconds = int((datetime.now() - datetime.strptime(ev["created_at"], "%Y-%m-%d %H:%M:%S")).total_seconds())
        except ValueError:
            seconds = None
    errors, saved = [], 0
    for f in chosen:
        fid = f["finding_id"]
        decision = st.session_state[f"dec_{fid}"].upper()
        try:
            feedback_service.save_feedback(
                fid, decision, st.session_state.get(f"cmt_{fid}", ""),
                st.session_state.get(f"edit_a_{fid}") if decision == "EDIT" else None,
                st.session_state.get(f"edit_t_{fid}") if decision == "EDIT" else None, seconds)
            saved += 1
        except feedback_service.FeedbackError as exc:
            errors.append(f"{f['category_name']}: {exc}")
    status = feedback_service.refresh_review_status(ev["evaluation_id"])
    for e in errors:
        st.error(e)
    if saved:
        st.toast(f"Saved {saved} decision(s). Review status: {status}.")
        if not errors:
            st.rerun()
