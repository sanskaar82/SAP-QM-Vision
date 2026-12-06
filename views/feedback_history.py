"""Page 5: Feedback History (Feature C)."""
import pandas as pd
import streamlit as st

import config
from components.theme import callout, esc, goto, kpi_row, page_title
from database import db
from services import evaluation_service, feedback_service


def render():
    page_title("Feedback History", "Every Accept / Edit / Reject decision, and where it was reused")
    callout("<b>How your feedback improves future assessments.</b><br>"
            "1. Each decision (Accept, Edit or Reject), your edited text and your comment are stored in SQLite with the original AI finding, "
            "the case and the category.<br>"
            "2. When a new report is analysed, the most relevant earlier feedback is <b>retrieved</b> by contextual matching (IDF-weighted "
            "overlap between your feedback and the new report; bare Accepts without a comment are ignored).<br>"
            "3. The retrieved items are placed in the evaluator's context and your guidance takes precedence over default heuristics.<br>"
            "4. The evaluator must state <b>how</b> a feedback item influenced a category. Those statements are stored, and shown below under "
            "“Evaluations influenced by feedback”. No model is fine-tuned; the behaviour changes through context.", "info")

    counts = feedback_service.decision_counts()
    applied = db.fetch_one("SELECT COUNT(*) n FROM feedback_usage WHERE influence_note IS NOT NULL")["n"]
    kpi_row([("Feedback items", sum(counts.values()), "stored decisions"), ("Accepted", counts["ACCEPT"], ""),
             ("Edited", counts["EDIT"], ""), ("Rejected", counts["REJECT"], ""),
             ("Times feedback changed an assessment", applied, "cited by the evaluator", "accent")])

    t1, t2, t3 = st.tabs(["Decisions", "Evaluations influenced by feedback", "All AI evaluations"])
    with t1:
        _decisions()
    with t2:
        _influenced()
    with t3:
        _evaluations()


def _decisions():
    c1, c2 = st.columns(2)
    dec = c1.selectbox("Decision", ["All", "ACCEPT", "EDIT", "REJECT"], format_func=lambda x: x.title() if x != "All" else x)
    cats = {"All": None, **{n: k for k, n, _ in config.CATEGORIES}, "Overall Recommendation": config.OVERALL_KEY}
    cat = c2.selectbox("Category", list(cats))
    rows = feedback_service.list_feedback(None if dec == "All" else dec, cats[cat])
    if not rows:
        st.info("No feedback matches the filters.")
        return
    df = pd.DataFrame(rows)
    view = pd.DataFrame({
        "Saved": df["created_at"], "Case": df["case_id"], "Supplier": df["supplier_name"],
        "Category": df["category_key"].map(config.CATEGORY_NAME), "Decision": df["decision"].str.title(),
        "AI assessment": df["original_assessment"], "Engineer assessment": df["edited_assessment"].fillna(""),
        "Comment": df["comment"].fillna(""), "Times applied": df["times_applied"]})
    ev = st.dataframe(view, hide_index=True, use_container_width=True, on_select="rerun", selection_mode="single-row", key="fb_table")
    sel = ev.selection.rows if ev and ev.selection else []
    if not sel:
        st.caption("Select a row to compare the original AI finding with your decision.")
        return
    r = rows[sel[0]]
    a, b = st.columns(2)
    a.markdown("**Original AI finding**")
    a.markdown(f'<div class="ai-box"><div class="tag">AI recommendation</div>{esc(r["original_finding"]).replace(chr(10), "<br>")}</div>',
               unsafe_allow_html=True)
    b.markdown(f"**Engineer decision: {r['decision'].title()}**")
    cls = {"ACCEPT": "", "EDIT": "edit", "REJECT": "reject"}[r["decision"]]
    body = esc(r["edited_finding"]).replace(chr(10), "<br>") if r["edited_finding"] else "<i>No edited text.</i>"
    b.markdown(f'<div class="human-box {cls}"><div class="tag">Engineer · {esc(r["created_at"])}</div>{body}'
               f'<div style="margin-top:6px"><b>Comment:</b> {esc(r["comment"]) or "<i>none</i>"}</div></div>', unsafe_allow_html=True)
    uses = db.fetch_all(
        """SELECT e.evaluation_id, e.case_id, e.created_at, u.influence_note FROM feedback_usage u
           JOIN ai_evaluations e USING (evaluation_id) WHERE u.feedback_id=? ORDER BY e.created_at DESC""", (r["feedback_id"],))
    st.markdown("**Reused in later evaluations**")
    if uses:
        st.dataframe(pd.DataFrame(uses).rename(columns={"evaluation_id": "Evaluation", "case_id": "Case", "created_at": "When",
                                                        "influence_note": "How it influenced the assessment"}).fillna("Retrieved, not cited"),
                     hide_index=True, use_container_width=True)
    else:
        st.caption("Not yet retrieved by a later evaluation.")


def _influenced():
    rows = [r for r in feedback_service.influenced_evaluations() if r["influence_note"]]
    if not rows:
        st.info("No evaluation has been influenced by stored feedback yet. Save an Edit or Reject decision with a comment on one report, "
                "then analyse a similar report.")
        return
    df = pd.DataFrame(rows)
    view = pd.DataFrame({
        "Evaluation": df["evaluation_id"], "Case": df["case_id"], "When": df["created_at"], "Mode": df["mode"],
        "Category": df["category_key"].map(config.CATEGORY_NAME), "Feedback": "#" + df["feedback_id"].astype(str),
        "Earlier decision": df["decision"].str.title(), "From case": df["feedback_case_id"],
        "Engineer's earlier comment": df["comment"].fillna(""), "How it influenced the assessment": df["influence_note"]})
    st.dataframe(view, hide_index=True, use_container_width=True)
    pick = st.selectbox("Open an influenced evaluation", sorted(set(df["evaluation_id"]), reverse=True),
                        format_func=lambda i: f"Evaluation #{i} · {df[df['evaluation_id'] == i].iloc[0]['case_id']}")
    case = df[df["evaluation_id"] == pick].iloc[0]["case_id"]
    st.button("Open in 8D Report Analysis", on_click=goto, args=("8D Report Analysis",),
              kwargs={"selected_case": case, "selected_evaluation_id": int(pick)}, key="open_influenced")


def _evaluations():
    evs = evaluation_service.list_evaluations()
    if not evs:
        st.info("No evaluations yet.")
        return
    rows = []
    for e in evs:
        n_dec = db.fetch_one("SELECT COUNT(*) n FROM human_feedback WHERE evaluation_id=?", (e["evaluation_id"],))["n"]
        n_f = db.fetch_one("SELECT COUNT(*) n FROM ai_findings WHERE evaluation_id=?", (e["evaluation_id"],))["n"]
        n_fb = db.fetch_one("SELECT COUNT(*) n FROM feedback_usage WHERE evaluation_id=? AND influence_note IS NOT NULL", (e["evaluation_id"],))["n"]
        rows.append({"Evaluation": e["evaluation_id"], "Case": e["case_id"], "Supplier": e["supplier_name"], "Created": e["created_at"],
                     "Mode": e["mode"], "AI recommendation": e["overall_decision"], "Reviewed": f"{n_dec}/{n_f}",
                     "Status": e["review_status"], "Feedback applied": n_fb})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
