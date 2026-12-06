"""Page 1: Dashboard (overview + impact & evaluation)."""
import statistics

import pandas as pd
import streamlit as st

import config
from components import charts
from components.theme import assessment_badge, callout, esc, goto, kpi_row, page_title, status_badge
from database import db
from services import ai_service, benchmark_service, inspection_service, recurrence_service


def _kpis():
    total = db.fetch_one("SELECT COUNT(*) n FROM quality_cases")["n"]
    pending = db.fetch_one("SELECT COUNT(*) n FROM quality_cases WHERE status='8D Requested'")["n"]
    received = db.fetch_one("SELECT COUNT(*) n FROM quality_cases WHERE status='8D Received'")["n"]
    analysed = db.fetch_one("SELECT COUNT(DISTINCT report_id) n FROM ai_evaluations")["n"]
    # latest evaluation per report that is not fully reviewed
    awaiting = db.fetch_one(
        """SELECT COUNT(*) n FROM ai_evaluations e WHERE review_status != 'Reviewed' AND evaluation_id =
           (SELECT MAX(evaluation_id) FROM ai_evaluations x WHERE x.report_id = e.report_id)""")["n"]
    recur = db.fetch_one("SELECT COUNT(*) n FROM recurrence_alerts WHERE classification='Potential Recurrence' "
                         "AND status='Open'")["n"]
    kpi_row([("Total quality cases", total, "all suppliers"),
             ("Pending supplier 8D reports", pending, f"requested, not yet received · {received} received, awaiting AI analysis",
              "accent"),
             ("Reports analysed by AI", analysed, "incl. pre-loaded samples"),
             ("Awaiting human approval", awaiting, "latest evaluation not fully reviewed", "accent"),
             ("Potential recurring defects", recur, "open recurrence alerts", "alert" if recur else "")])


def _activity() -> pd.DataFrame:
    rows = db.fetch_all("""
        SELECT date_reported || ' 00:00:00' AS ts, 'Quality case reported' AS activity, case_id || ' · ' || defect_description AS detail
          FROM quality_cases
        UNION ALL SELECT uploaded_at, '8D report on file', case_id || ' · ' || filename FROM eight_d_reports
        UNION ALL SELECT created_at, 'AI evaluation (' || mode || ')', case_id || ' · evaluation #' || evaluation_id FROM ai_evaluations
        UNION ALL SELECT created_at, 'Engineer ' || lower(decision) || ' finding', case_id || ' · ' || category_key FROM human_feedback
        UNION ALL SELECT created_at, 'Recurrence alert', related_case_id || ' · ' || classification FROM recurrence_alerts
        ORDER BY ts DESC LIMIT 10""")
    return pd.DataFrame(rows).rename(columns={"ts": "When", "activity": "Activity", "detail": "Detail"})


def render():
    page_title("SAP QM-Vision — Dashboard", "AI-Powered Supplier Quality Intelligence · supplier quality overview for the Supplier Quality Engineer")
    tab1, tab2 = st.tabs(["Overview", "Impact & Evaluation"])
    with tab1:
        _overview()
    with tab2:
        _impact()


def _overview():
    _kpis()
    cases = pd.DataFrame(db.fetch_all("SELECT c.*, s.name AS supplier_name FROM quality_cases c JOIN suppliers s USING (supplier_id)"))

    st.markdown("#### Cases awaiting your action")
    todo = cases[cases["status"].isin(["8D Received", "AI Analysed"])].sort_values("case_id")
    if todo.empty:
        st.info("No cases are waiting for analysis or approval.")
    for r in todo.itertuples():
        c = st.columns([1.1, 2.2, 3.2, 1.3, 1.4])
        c[0].markdown(f"**{r.case_id}**")
        c[1].markdown(f"{esc(r.supplier_name)}<br><span class='muted'>{esc(r.material)}</span>", unsafe_allow_html=True)
        c[2].markdown(esc(r.defect_description))
        c[3].markdown(status_badge(r.status), unsafe_allow_html=True)
        label = "Open 8D analysis" if r.status == "8D Received" else "Review findings"
        c[4].button(label, key=f"todo_{r.case_id}", on_click=goto, args=("8D Report Analysis",),
                    kwargs={"selected_case": r.case_id, "selected_evaluation_id": None}, type="primary")

    col1, col2 = st.columns(2)
    with col1:
        st.plotly_chart(charts.status_overview(cases), use_container_width=True)
    insp = inspection_service.load_records()
    with col2:
        sdf = insp.rename(columns={"supplier_name": "supplier", "inspected_qty": "inspected", "defective_qty": "defective"})
        st.plotly_chart(charts.supplier_summary(sdf), use_container_width=True)

    st.markdown("#### Inspection trend")
    groups = insp.groupby(["supplier_name", "material", "defect_type"]).size().reset_index()[["supplier_name", "material", "defect_type"]]
    labels = [f"{g.supplier_name} · {g.material} · {g.defect_type}" for g in groups.itertuples()]
    default = next((i for i, l in enumerate(labels) if "ABC" in l and "Surface Crack" in l), 0)
    pick = st.selectbox("Supplier / material / defect type", labels, index=default, key="dash_group")
    g = groups.iloc[labels.index(pick)]
    sub = insp[(insp["supplier_name"] == g.supplier_name) & (insp["material"] == g.material) & (insp["defect_type"] == g.defect_type)]
    ca = next((c for c in recurrence_service.monitored_cases() if c["supplier_name"] == g.supplier_name and c["material"] == g.material
               and c["defect_category"] == g.defect_type), None)
    st.plotly_chart(charts.inspection_trend(sub, ca["ca_date"] if ca else None), use_container_width=True)

    left, right = st.columns([1.2, 1])
    with left:
        st.markdown("#### Recent AI findings (weaknesses flagged)")
        rows = db.fetch_all(
            """SELECT e.created_at, e.case_id, e.mode, f.category_name, f.assessment,
                      (SELECT decision FROM human_feedback h WHERE h.finding_id = f.finding_id) AS decision
               FROM ai_findings f JOIN ai_evaluations e USING (evaluation_id)
               WHERE f.assessment IN ('Needs Improvement','Inadequate','Insufficient Information')
               ORDER BY e.created_at DESC, f.finding_id LIMIT 10""")
        if rows:
            df = pd.DataFrame(rows)
            df["decision"] = df["decision"].fillna("awaiting review")
            df.columns = ["Evaluated", "Case", "Mode", "Category", "AI assessment", "Engineer decision"]
            st.dataframe(df, hide_index=True, use_container_width=True)
        else:
            st.caption("No AI findings yet.")
    with right:
        st.markdown("#### Recent supplier quality activities")
        st.dataframe(_activity(), hide_index=True, use_container_width=True)


def _impact():
    callout("<b>Illustrative targets, not measured results.</b> The review-time figures below are the hackathon brief's "
            "demonstration targets. Only the figures labelled <i>measured</i> are computed from this application's own data.", "info")
    mn, mx = config.MANUAL_REVIEW_MINUTES, config.ASSISTED_REVIEW_MINUTES
    c1, c2 = st.columns([1.3, 1])
    with c1:
        st.plotly_chart(charts.time_comparison(mn, mx), use_container_width=True)
    with c2:
        saved = 1 - (sum(mx) / 2) / (sum(mn) / 2)
        st.markdown("**Target comparison (illustrative)**")
        st.markdown(f"- Manual 8D review: **{mn[0]}–{mn[1]} min**\n- AI-assisted review: **{mx[0]}–{mx[1]} min**\n"
                    f"- Implied reduction at the midpoints: **{saved * 100:.0f}%** (calculated from the targets)")
        fb = db.fetch_all("SELECT review_seconds FROM human_feedback WHERE review_seconds IS NOT NULL")
        evs = db.fetch_all("SELECT analysis_seconds FROM ai_evaluations WHERE mode='live' AND analysis_seconds IS NOT NULL")
        st.markdown("**Measured in this application**")
        if fb:
            med = statistics.median(r["review_seconds"] for r in fb) / 60
            st.markdown(f"- Median time from AI result to saved decision: **{med:.1f} min** (n={len(fb)} findings; includes idle time)")
        else:
            st.markdown("- Time from AI result to saved decision: *no live reviews recorded yet*")
        if evs:
            st.markdown(f"- Median live AI analysis time: **{statistics.median(r['analysis_seconds'] for r in evs):.0f} s** (n={len(evs)})")
        else:
            st.markdown("- Live AI analysis time: *no live analyses yet*")

    st.markdown("#### AI evaluation performance on planted weaknesses")
    ds = benchmark_service.load_dataset()
    planted = sum(len(i["planted"]) for i in ds)
    st.markdown(f"The evaluation dataset has **{len(ds)} synthetic 8D reports**: {sum(1 for i in ds if not i['planted'])} clean controls "
                f"(one with a human-error cause that *is* explained) and {sum(1 for i in ds if i['planted'])} reports with "
                f"**{planted} deliberately planted weaknesses**. Detection = the AI rated the affected category as anything other than "
                "Strong. False flags = non-planted categories rated weaker than Strong.")
    prov = ai_service.active_provider()
    run = benchmark_service.latest_run()
    if prov["mode"] != "live":
        callout("<b>Benchmark needs a live AI model.</b> It is intentionally not run against the prepared demonstration results "
                "(that would be circular). Set <code>GEMINI_API_KEY</code> or <code>OPENROUTER_API_KEY</code> in <code>.env</code>.", "warn")
    elif st.button("Run benchmark with live AI (10 API calls, feedback disabled)", type="primary"):
        bar = st.progress(0.0, text="Starting…")
        run_result = benchmark_service.run_benchmark(
            progress=lambda i, n, rid: bar.progress(i / n, text=f"Evaluating {rid}…" if rid != "done" else "Scoring…"))
        bar.empty()
        st.success(f"Benchmark finished: {run_result['planted_detected']}/{run_result['planted_total']} planted weaknesses detected.")
        run = benchmark_service.latest_run()
    if run:
        d = run["details"]
        kpi_row([("Planted weaknesses detected", f"{run['planted_detected']}/{run['planted_total']}",
                  f"detection rate {run['detection_rate'] * 100:.0f}%", "accent"),
                 ("False flags on clean categories", f"{run['false_flags']}/{run['clean_total']}",
                  f"false-flag rate {run['false_flag_rate'] * 100:.0f}%"),
                 ("Human-error control passed", d.get("human_error_control_ok", "n/a"), "explained operator error not auto-rejected"),
                 ("Run", f"#{run['run_id']}", f"{run['provider']} / {run['model']} · {run['created_at']}")])
        if d.get("misses"):
            st.markdown("**Missed weaknesses**")
            st.dataframe(pd.DataFrame(d["misses"]), hide_index=True, use_container_width=True)
        if d.get("false_flag_list"):
            st.markdown("**False flags**")
            st.dataframe(pd.DataFrame(d["false_flag_list"]), hide_index=True, use_container_width=True)
        with st.expander("Per-report results"):
            rows = [{"report": p["id"], "scenario": p["note"], "planted": ", ".join(p.get("planted", [])),
                     "detected": ", ".join(p.get("detected", [])), "status": p["status"]} for p in d.get("per_report", [])]
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    else:
        st.info("No benchmark run has been recorded yet. No performance figure is shown until one is measured.")
    with st.expander("Evaluation dataset (ground truth)"):
        st.dataframe(pd.DataFrame([{"id": i["id"], "scenario": i["note"], "planted weaknesses": ", ".join(i["planted"]) or "none"}
                                   for i in ds]), hide_index=True, use_container_width=True)
