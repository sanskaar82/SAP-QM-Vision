"""Rendering of AI findings and the Accept / Edit / Reject review controls."""
import streamlit as st

import config
from components.theme import assessment_badge, badge, callout, esc
from services import feedback_service

DECISION_LABEL = {"ACCEPT": "Accepted", "EDIT": "Edited", "REJECT": "Rejected"}
DECISION_CLASS = {"ACCEPT": "", "EDIT": "edit", "REJECT": "reject"}


def mode_banner(ev: dict):
    m = ev["mode"]
    if m == "live":
        callout(f"<b>LIVE AI ANALYSIS</b> · {esc(ev['provider'])} / {esc(ev['model'])} · "
                f"{ev['analysis_seconds']}s. Findings are AI recommendations; verify before relying on them.", "good")
    elif m == "demo":
        callout("<b>DEMONSTRATION MODE</b> · prepared sample results, <b>not a live AI analysis</b>. Document handling, "
                "storage and feedback retrieval are real; the findings text is prepared. Configure an API key in "
                "<code>.env</code> for live analysis.", "warn")
    else:
        callout("<b>PRE-LOADED SAMPLE EVALUATION</b> · part of the synthetic demo dataset (prepared results), not a live AI run.",
                "warn")


def evidence_html(evidence: list[dict]) -> str:
    if not evidence:
        return '<div class="muted">No supporting quotation in the report (missing information is stated explicitly).</div>'
    out = ""
    for e in evidence:
        if e["verified"]:
            out += f'<div class="quote">“{esc(e["quote"])}” {badge("found in document", "b-green")}</div>'
        else:
            out += (f'<div class="quote unverified">“{esc(e["quote"])}” '
                    f'{badge("not found verbatim in document: verify", "b-amber")}</div>')
    return out


def render_ai_box(f: dict):
    wt = config.WEAKNESS_LABELS.get(f.get("weakness_type") or "none", "")
    st.markdown(
        f'<div class="ai-box"><div class="tag">AI recommendation (advisory)</div>'
        f'<div style="margin:4px 0">{assessment_badge(f["assessment"])} '
        f'{badge(wt, "b-neutral") if f["weakness_type"] not in (None, "none") else ""}</div>'
        f'<div>{esc(f["explanation"])}</div></div>', unsafe_allow_html=True)
    if f["category_key"] != config.OVERALL_KEY:
        st.markdown('<div class="lbl">Supporting evidence from the report</div>' + evidence_html(f["evidence"]),
                    unsafe_allow_html=True)
        if f.get("weakness"):
            st.markdown(f'<div class="lbl">Identified weakness</div><div>{esc(f["weakness"])}</div>', unsafe_allow_html=True)
    if f.get("recommendation"):
        st.markdown(f'<div class="lbl">Recommended improvement</div><div>{esc(f["recommendation"])}</div>',
                    unsafe_allow_html=True)
    if f.get("feedback_influence"):
        callout(f"<b>Influenced by earlier engineer feedback:</b> {esc(f['feedback_influence'])}", "info")


def render_decision(d: dict):
    cls = DECISION_CLASS[d["decision"]]
    body = ""
    if d["decision"] == "EDIT":
        body += f'<div><b>Engineer\'s edited finding</b> ({esc(d["edited_assessment"] or "assessment unchanged")}):<br>' \
                f'{esc(d["edited_finding"]).replace(chr(10), "<br>")}</div>'
    if d.get("comment"):
        body += f'<div style="margin-top:4px"><b>Comment:</b> {esc(d["comment"])}</div>'
    st.markdown(f'<div class="human-box {cls}"><div class="tag">Engineer decision · {DECISION_LABEL[d["decision"]]} · '
                f'{esc(d["created_at"])}</div>{body}</div>', unsafe_allow_html=True)


def render_finding(f: dict, ev: dict, expanded: bool = False):
    """Render one finding card. Review controls appear only if no human decision exists yet."""
    d = ev["decisions"].get(f["finding_id"])
    status = DECISION_LABEL[d["decision"]] if d else "Not yet reviewed"
    title = f'{f["category_name"]} · {f["assessment"]} · {status}'
    with st.expander(title, expanded=expanded):
        render_ai_box(f)
        if d:
            render_decision(d)
            return
        fid = f["finding_id"]
        st.markdown('<div class="lbl">Your review (human decision)</div>', unsafe_allow_html=True)
        choice = st.radio("Decision", ["Not reviewed", "Accept", "Edit", "Reject"], horizontal=True, key=f"dec_{fid}",
                          label_visibility="collapsed")
        if choice == "Edit":
            opts = config.OVERALL_DECISIONS if f["category_key"] == config.OVERALL_KEY else config.ASSESSMENTS
            default = opts.index(f["assessment"]) if f["assessment"] in opts else 0
            st.selectbox("Your assessment", opts, index=default, key=f"edit_a_{fid}")
            st.text_area("Edited finding", value=feedback_service.format_finding(f), height=140, key=f"edit_t_{fid}")
        if choice != "Not reviewed":
            st.text_area("Comment for future evaluations (optional but valuable)", key=f"cmt_{fid}", height=70,
                         placeholder="e.g. what the AI should do differently next time")
