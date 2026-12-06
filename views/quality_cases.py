"""Page 2: Supplier Quality Cases."""
from datetime import date

import pandas as pd
import streamlit as st

import config
from components.theme import callout, esc, goto, page_title, status_badge
from database import db
from services import document_service, evaluation_service


def _next_case_id(year: int) -> str:
    rows = db.fetch_all("SELECT case_id FROM quality_cases WHERE case_id LIKE ?", (f"QM-{year}-%",))
    nums = [int(r["case_id"].rsplit("-", 1)[1]) for r in rows if r["case_id"].rsplit("-", 1)[1].isdigit()]
    return f"QM-{year}-{(max(nums) + 1) if nums else 1:03d}"


def render():
    page_title("Supplier Quality Cases", "Simulated SAP-style quality notifications")
    cases = pd.DataFrame(db.fetch_all(
        """SELECT c.case_id, s.name AS supplier, c.material, c.defect_description, c.date_reported, c.status, c.assigned_engineer
           FROM quality_cases c JOIN suppliers s USING (supplier_id) ORDER BY c.case_id"""))

    f1, f2, f3 = st.columns([2, 2, 3])
    sup = f1.selectbox("Supplier", ["All"] + sorted(cases["supplier"].unique()))
    stt = f2.selectbox("Status", ["All"] + config.CASE_STATUSES)
    q = f3.text_input("Search defect / material / case ID")
    view = cases
    if sup != "All":
        view = view[view["supplier"] == sup]
    if stt != "All":
        view = view[view["status"] == stt]
    if q:
        m = view.apply(lambda r: q.lower() in " ".join(map(str, r.values)).lower(), axis=1)
        view = view[m]
    view = view.reset_index(drop=True)
    table = view.rename(columns={"case_id": "Quality case ID", "supplier": "Supplier name", "material": "Material",
                                 "defect_description": "Defect description", "date_reported": "Date reported",
                                 "status": "Current status", "assigned_engineer": "Assigned engineer"})
    st.caption("Select a row to open the case.")
    ev = st.dataframe(table, hide_index=True, use_container_width=True, on_select="rerun", selection_mode="single-row",
                      key="cases_table", height=min(40 + 35 * len(table), 420))
    sel_rows = ev.selection.rows if ev and ev.selection else []
    if sel_rows:
        st.session_state["selected_case"] = view.loc[sel_rows[0], "case_id"]

    with st.expander("Create a new quality case"):
        _create_form()

    case_id = st.session_state.get("selected_case")
    if case_id and case_id in set(cases["case_id"]):
        _detail(case_id)
    else:
        st.info("Select a case above to see its history, corrective actions and 8D reports.")


def _create_form():
    sups = db.fetch_all("SELECT supplier_id, name FROM suppliers ORDER BY name")
    with st.form("new_case"):
        c1, c2 = st.columns(2)
        sid = c1.selectbox("Supplier", [s["supplier_id"] for s in sups], format_func=lambda i: next(s["name"] for s in sups if s["supplier_id"] == i))
        material = c2.text_input("Material")
        c3, c4 = st.columns(2)
        mno = c3.text_input("Material number")
        cat = c4.text_input("Defect category", placeholder="e.g. Surface Crack")
        desc = st.text_area("Defect description", height=80)
        c5, c6, c7 = st.columns(3)
        qty = c5.number_input("Quantity affected", min_value=0, value=0, step=1)
        sev = c6.selectbox("Severity", ["Minor", "Major", "Critical"], index=1)
        reported = c7.date_input("Date reported", value=date.today())
        eng = st.text_input("Assigned engineer", value="A. Rao")
        if st.form_submit_button("Create case", type="primary"):
            if not material.strip() or not desc.strip():
                st.error("Material and defect description are required.")
            else:
                cid = _next_case_id(reported.year)
                db.execute("""INSERT INTO quality_cases (case_id, supplier_id, material, material_no, defect_description, defect_category,
                              date_reported, status, assigned_engineer, qty_affected, severity, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (cid, sid, material.strip(), mno.strip() or None, desc.strip(), cat.strip() or None, str(reported),
                            "8D Requested", eng.strip() or None, int(qty) or None, sev, "Created in SAP QM-Vision"))
                st.session_state["selected_case"] = cid
                st.success(f"Created {cid} (status: 8D Requested).")
                st.rerun()


def _detail(case_id: str):
    c = db.fetch_one("SELECT c.*, s.name AS supplier_name, s.country FROM quality_cases c JOIN suppliers s USING (supplier_id) WHERE case_id=?", (case_id,))
    st.markdown(f"### {c['case_id']} · {esc(c['defect_description'])}")
    a, b, d = st.columns(3)
    a.markdown(f"**Supplier**<br>{esc(c['supplier_name'])} ({esc(c['country'])})", unsafe_allow_html=True)
    b.markdown(f"**Material**<br>{esc(c['material'])} {esc(c['material_no'] or '')}", unsafe_allow_html=True)
    d.markdown(f"**Status**<br>{status_badge(c['status'])}", unsafe_allow_html=True)
    a, b, d = st.columns(3)
    a.markdown(f"**Reported**<br>{c['date_reported']}" + (f" · closed {c['closed_date']}" if c['closed_date'] else ""), unsafe_allow_html=True)
    b.markdown(f"**Severity / quantity**<br>{esc(c['severity'])} · {c['qty_affected'] or '-'} pcs", unsafe_allow_html=True)
    d.markdown(f"**Assigned engineer**<br>{esc(c['assigned_engineer'])}", unsafe_allow_html=True)
    if c["notes"]:
        st.caption(c["notes"])

    t1, t2, t3, t4 = st.tabs(["8D reports", "Corrective actions", "AI evaluations", "Inspection & alerts"])
    with t1:
        reports = db.fetch_all("SELECT report_id, filename, supplier_8d_no, source, uploaded_at, length(extracted_text) AS chars "
                               "FROM eight_d_reports WHERE case_id=? ORDER BY report_id DESC", (case_id,))
        if reports:
            st.dataframe(pd.DataFrame(reports).rename(columns={"report_id": "ID", "filename": "File", "supplier_8d_no": "Supplier 8D no.",
                                                               "source": "Source", "uploaded_at": "Added", "chars": "Characters"}),
                         hide_index=True, use_container_width=True)
            st.button("Open in 8D Report Analysis", type="primary", on_click=goto, args=("8D Report Analysis",),
                      kwargs={"selected_case": case_id, "selected_evaluation_id": None}, key=f"qc_open_{case_id}")
        else:
            st.info("No 8D report has been uploaded for this case yet.")
        st.markdown("**Upload an 8D report** (PDF, DOCX or TXT)")
        up = st.file_uploader("8D report", type=None, key=f"up_{case_id}", label_visibility="collapsed")
        no = st.text_input("Supplier 8D number (optional)", key=f"upno_{case_id}")
        if up is not None and st.button("Extract and attach report", key=f"upbtn_{case_id}"):
            try:
                rid = evaluation_service.add_report(case_id, up.name, up.getvalue(), no or None)
                st.success(f"Report attached (ID {rid}). Open the 8D Report Analysis page to analyse it.")
                st.session_state["selected_case"] = case_id
                st.rerun()
            except document_service.DocumentError as exc:
                st.error(str(exc))
    with t2:
        acts = db.fetch_all("SELECT action_type AS Type, description AS Description, owner AS Owner, implemented_date AS Implemented, "
                            "approval_status AS Approval, effectiveness_status AS Effectiveness FROM corrective_actions WHERE case_id=?", (case_id,))
        st.dataframe(pd.DataFrame(acts), hide_index=True, use_container_width=True) if acts else st.info("No actions recorded.")
    with t3:
        evs = evaluation_service.list_evaluations(case_id)
        if evs:
            df = pd.DataFrame(evs)[["evaluation_id", "created_at", "mode", "overall_decision", "review_status"]]
            df.columns = ["Evaluation", "Created", "Mode", "AI overall recommendation", "Review status"]
            st.dataframe(df, hide_index=True, use_container_width=True)
        else:
            st.info("No AI evaluation yet.")
    with t4:
        n = db.fetch_one("SELECT COUNT(*) n FROM inspection_records WHERE supplier_id=? AND material=?", (c["supplier_id"], c["material"]))["n"]
        al = db.fetch_all("SELECT classification, severity, detected_on, status FROM recurrence_alerts WHERE related_case_id=?", (case_id,))
        st.markdown(f"{n} inspection records for this supplier and material.")
        for x in al:
            callout(f"<b>{esc(x['classification'])}</b> · severity {esc(x['severity'])} · detected {x['detected_on']} · {esc(x['status'])}",
                    "danger" if x["classification"] == "Potential Recurrence" else "warn")
        st.button("Open Inspection Monitoring", on_click=goto, args=("Inspection Monitoring",), kwargs={"monitor_case": case_id},
                  key=f"qc_insp_{case_id}")
