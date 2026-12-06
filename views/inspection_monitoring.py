"""Page 4: Inspection Monitoring (Feature B)."""
import pandas as pd
import streamlit as st

import config
from components import charts
from components.theme import badge, callout, esc, goto, kpi_row, page_title
from database import db
from services import ai_service, inspection_service, recurrence_service


def _pct(x):
    return f"{x * 100:.1f}%"


def render():
    page_title("Inspection Monitoring", "Corrective-action effectiveness: do closed defects come back?")
    prov = ai_service.active_provider()
    live = prov["mode"] == "live"
    if not live:
        callout("No API key configured: statistics run normally, defect descriptions are compared with a <b>lexical</b> method and the "
                "alert explanation is a <b>number-driven template (not AI-generated)</b>. With a key, semantic comparison and the "
                "explanation use the LLM.", "warn")
    c1, c2 = st.columns([1, 3])
    if c1.button("Re-run recurrence check" + (" (AI semantic + explanation)" if live else ""), key="rerun_rec"):
        with st.spinner("Analysing inspection records…"):
            recurrence_service.run_detection(use_ai=live)
        st.rerun()
    c2.caption("Alerts are advisory. The system never reopens notifications or executes business transactions.")

    _alerts()
    st.markdown("---")
    _case_analysis()
    st.markdown("---")
    _upload()
    st.markdown("---")
    _history()


def _alerts():
    alerts = recurrence_service.list_alerts()
    st.markdown("#### Recurrence alerts")
    if not alerts:
        st.success("No recurrence signals in the current inspection records.")
        return
    for a in alerts:
        d = a["details"]
        recur = a["classification"] == "Potential Recurrence"
        with st.container(border=True):
            h1, h2 = st.columns([4, 1])
            h1.markdown(f"{badge('POTENTIAL RECURRENCE' if recur else 'INCREASE · INSUFFICIENT EVIDENCE', 'b-red' if recur else 'b-amber')} "
                        f"&nbsp;**{esc(a['supplier_name'])}** · {esc(a['material'])} · related case **{a['related_case_id']}** "
                        f"· first detected {a['detected_on']} · {badge(a['status'], 'b-neutral')}", unsafe_allow_html=True)
            h2.button("Open related case", key=f"alert_case_{a['alert_id']}", on_click=goto, args=("Supplier Quality Cases",),
                      kwargs={"selected_case": a["related_case_id"]})
            kpi_row([("Historical defect rate", _pct(a["pre_rate"]), f"before corrective action ({d.get('pre_n', '?')} units)"),
                     ("Best rate after action", _pct(a["best_post_rate"]), f"since {d.get('ca_date')}"),
                     ("Current defect rate", _pct(a["latest_rate"]), f"latest inspection {d.get('latest_date')}", "alert" if recur else ""),
                     ("Statistical evidence", f"p = {a['p_value']:.4f}" if a["p_value"] >= 0.0001 else "p < 0.0001",
                      "latest vs best post-action level")])
            tag = "AI-generated explanation" if a["explanation_mode"] == "live-ai" else \
                "Explanation generated from the statistics (template, not AI)"
            st.markdown(f"<div class='ai-box'><div class='tag'>{tag}</div>{esc(a['ai_explanation'])}</div>", unsafe_allow_html=True)
            ca = db.fetch_all("SELECT description, implemented_date FROM corrective_actions WHERE case_id=? AND action_type='Corrective'",
                              (a["related_case_id"],))
            st.markdown("**Corrective action previously implemented:** " +
                        "; ".join(f"{esc(x['description'])} ({x['implemented_date']})" for x in ca), unsafe_allow_html=True)
            if d.get("next_steps"):
                st.markdown("**Recommended next steps**\n" + "\n".join(f"- {s}" for s in d["next_steps"]))
            if d.get("caveats"):
                st.caption("Caveats: " + " ".join(d["caveats"]))
            st.caption(f"Defect-description matching: {d.get('method')}")
            n1, n2, n3 = st.columns([3, 1, 1])
            note = n1.text_input("Engineer note", value=a["engineer_note"] or "", key=f"note_{a['alert_id']}")
            if n2.button("Acknowledge", key=f"ack_{a['alert_id']}"):
                recurrence_service.set_alert_status(a["alert_id"], "Acknowledged", note)
                st.rerun()
            if n3.button("Dismiss", key=f"dis_{a['alert_id']}"):
                recurrence_service.set_alert_status(a["alert_id"], "Dismissed", note)
                st.rerun()


def _case_analysis():
    st.markdown("#### Trend and before / after comparison")
    cases = recurrence_service.monitored_cases()
    if not cases:
        st.info("No case has an approved, implemented corrective action yet.")
        return
    ids = [c["case_id"] for c in cases]
    cur = st.session_state.get("monitor_case")
    idx = ids.index(cur) if cur in ids else 0
    pick = st.selectbox("Monitored case (closed, corrective action implemented)", ids, index=idx,
                        format_func=lambda i: next(f"{c['case_id']} · {c['supplier_name']} · {c['defect_description'][:55]}" for c in cases if c["case_id"] == i),
                        key="monitor_case_widget")
    st.session_state["monitor_case"] = pick
    a = recurrence_service.analyze_case(pick, use_ai=False)
    if a["status"] in ("insufficient_data", "no_records", "no_ca"):
        st.info("Not enough matching inspection records before and after the corrective action to compare.")
        return
    m = a["matched"]
    st.plotly_chart(charts.inspection_trend(m, a["ca_date"], a["pre_rate"],
                                            f"{a['case']['supplier_name']} · {a['case']['defect_description']}"), use_container_width=True)
    left, right = st.columns([1, 1.4])
    with left:
        st.plotly_chart(charts.before_after(a["pre_rate"], a["best_post_rate"], a["latest_rate"]), use_container_width=True)
    with right:
        ba = a["before_after"]
        st.markdown("**Before vs after corrective action (pooled)**")
        st.dataframe(pd.DataFrame([
            {"Period": f"Before {a['ca_date'].date()}", "Records": ba["pre_records"], "Units inspected": a["pre_n"], "Defect rate": _pct(a["pre_rate"])},
            {"Period": f"After {a['ca_date'].date()}", "Records": ba["post_records"], "Units inspected": a["post_n"], "Defect rate": _pct(a["post_rate"])}]),
            hide_index=True, use_container_width=True)
        st.caption("Pooled averages can hide a rebound: compare the individual inspections below. Statistical test: one-sided "
                   "two-proportion z-test of each later inspection against the best earlier post-action inspection "
                   f"(p < {recurrence_service.P_THRESHOLD}, at least {recurrence_service.MIN_INSPECTED} units and "
                   f"{recurrence_service.MIN_DEFECTIVE} defective parts required before calling it a recurrence).")
    t = m[["inspection_date", "lot_number", "inspected_qty", "defective_qty", "defect_rate", "_desc", "similarity"]].copy()
    t["Phase"] = t["inspection_date"].apply(lambda d: "Before action" if d < a["ca_date"] else "After action")
    t["inspection_date"] = t["inspection_date"].dt.date
    t["defect_rate"] = t["defect_rate"].apply(_pct)
    t.columns = ["Date", "Lot", "Inspected", "Defective", "Defect rate", "Defect description", "Similarity", "Phase"]
    st.dataframe(t, hide_index=True, use_container_width=True)
    with st.expander("Which inspection records were compared? (defect-description matching)"):
        st.caption(f"Method: {a['method']}. Records describing a different defect are excluded so that other defect types are not mistaken for recurrence.")
        v = pd.DataFrame([{"Inspection defect description": k, "Same defect as closed case?": "yes" if x["same"] else "no",
                           "Score": x["score"], "Reason": x["reason"]} for k, x in a["verdicts"].items()])
        st.dataframe(v, hide_index=True, use_container_width=True)
    if a.get("weak_signals") and not a.get("qualifying"):
        callout("An increase was observed but the inspection volume or defect count is too small to call it a recurrence.", "warn")


def _upload():
    st.markdown("#### Upload new inspection records")
    sups = db.fetch_all("SELECT supplier_id, name FROM suppliers ORDER BY name")
    st.caption("CSV columns: inspection_date, inspected_qty, defective_qty (required); supplier_id, material, lot_number, defect_type, "
               "defect_description (optional). A ready-made file is in data/sample_inspections/new_inspection_upload_sample.csv.")
    c1, c2, c3 = st.columns([2, 2, 2])
    dsup = c1.selectbox("Default supplier (if the file has no supplier_id)", [None] + [s["supplier_id"] for s in sups],
                        format_func=lambda i: "—" if i is None else next(s["name"] for s in sups if s["supplier_id"] == i))
    dmat = c2.text_input("Default material (if the file has none)")
    up = st.file_uploader("Inspection CSV", type=["csv"], key="insp_up")
    use_sample = c3.button("Load the sample file instead")
    data, name = None, None
    if up is not None:
        data, name = up.getvalue(), up.name
    elif use_sample or st.session_state.get("use_sample_insp"):
        st.session_state["use_sample_insp"] = True
        p = config.SAMPLE_INSPECTIONS_DIR / "new_inspection_upload_sample.csv"
        data, name = p.read_bytes(), p.name
        st.caption(f"Using sample file {p.name}")
    if data is not None:
        df, errors = inspection_service.parse_upload(data, name, dsup, dmat or None)
        for e in errors:
            st.error(e)
        if not df.empty:
            st.dataframe(df, hide_index=True, use_container_width=True)
            if st.button(f"Import {len(df)} valid record(s) and re-check for recurrence", type="primary"):
                n = inspection_service.insert_records(df, source="upload")
                recurrence_service.run_detection(use_ai=ai_service.active_provider()["mode"] == "live")
                st.session_state.pop("use_sample_insp", None)
                st.success(f"Imported {n} new record(s) ({len(df) - n} duplicate(s) skipped). Alerts refreshed.")
                st.rerun()


def _history():
    st.markdown("#### Historical inspection records")
    df = inspection_service.load_records()
    sups = ["All"] + sorted(df["supplier_name"].unique())
    pick = st.selectbox("Supplier", sups, key="hist_sup")
    if pick != "All":
        df = df[df["supplier_name"] == pick]
    v = df[["inspection_date", "supplier_name", "material", "lot_number", "inspected_qty", "defective_qty", "defect_rate",
            "defect_type", "defect_description", "source"]].copy()
    v["inspection_date"] = v["inspection_date"].dt.date
    v["defect_rate"] = (v["defect_rate"] * 100).round(1)
    v.columns = ["Date", "Supplier", "Material", "Lot", "Inspected", "Defective", "Defect rate %", "Defect type", "Description", "Source"]
    st.dataframe(v.sort_values("Date", ascending=False), hide_index=True, use_container_width=True)
