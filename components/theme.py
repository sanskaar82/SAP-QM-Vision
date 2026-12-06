"""Enterprise styling (CSS) and small HTML helpers shared by every page."""
import html

import streamlit as st

BLUE = "#1F5FA8"
GREY = "#8A94A3"
RED = "#B3342F"
AMBER = "#B7791F"
GREEN = "#2F7D55"

CSS = """
<style>
html, body, [class*="css"] { font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; }
#MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"], .stAppDeployButton, [data-testid="stDecoration"] { visibility: hidden; height: 0; }
.block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1280px; }
h1, h2, h3, h4 { color: #1B2430; font-weight: 600; letter-spacing: 0; }
h1 { font-size: 1.55rem; margin-bottom: .2rem; }
h2 { font-size: 1.2rem; } h3 { font-size: 1.05rem; }
section[data-testid="stSidebar"] { background: #F3F5F8; border-right: 1px solid #DDE2E9; }
section[data-testid="stSidebar"] .block-container { padding-top: 1rem; }
.brand { padding: .2rem 0 .9rem 0; border-bottom: 1px solid #DDE2E9; margin-bottom: .8rem; }
.brand .name { font-size: 1.25rem; font-weight: 700; color: #1F5FA8; }
.brand .sub { font-size: .78rem; color: #5B6675; }
.page-title { border-bottom: 1px solid #DDE2E9; padding-bottom: .6rem; margin-bottom: 1rem; }
.page-title .sub { color: #5B6675; font-size: .9rem; }
.kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin: .4rem 0 1.1rem 0; }
.kpi { background: #FFFFFF; border: 1px solid #DDE2E9; border-radius: 4px; padding: 12px 14px; }
.kpi .label { font-size: .72rem; text-transform: uppercase; color: #5B6675; letter-spacing: .04em; }
.kpi .value { font-size: 1.7rem; font-weight: 600; color: #1B2430; line-height: 1.25; }
.kpi .hint { font-size: .75rem; color: #6B7686; }
.kpi.alert { border-left: 4px solid #B3342F; }
.kpi.accent { border-left: 4px solid #1F5FA8; }
.badge { display: inline-block; padding: 2px 9px; border-radius: 3px; font-size: .78rem; font-weight: 600; white-space: nowrap; }
.b-strong { background: #E6F4EC; color: #1E6B45; }
.b-needs { background: #FFF3D6; color: #8A5A00; }
.b-inadequate { background: #FBE7E6; color: #A12622; }
.b-insufficient { background: #E8EDF3; color: #3D4C61; }
.b-neutral { background: #EEF1F5; color: #3D4C61; }
.b-blue { background: #E3EEFA; color: #1A4F8E; }
.b-red { background: #FBE7E6; color: #A12622; }
.b-amber { background: #FFF3D6; color: #8A5A00; }
.b-green { background: #E6F4EC; color: #1E6B45; }
.panel { border: 1px solid #DDE2E9; border-radius: 4px; padding: 12px 16px; background: #FFFFFF; margin-bottom: 10px; }
.ai-box { border-left: 4px solid #1F5FA8; background: #F5F8FC; padding: 10px 14px; border-radius: 0 4px 4px 0; margin: 6px 0 8px 0; }
.ai-box .tag { font-size: .68rem; font-weight: 700; letter-spacing: .06em; color: #1F5FA8; text-transform: uppercase; }
.human-box { border-left: 4px solid #2F7D55; background: #F4FAF6; padding: 10px 14px; border-radius: 0 4px 4px 0; margin: 6px 0; }
.human-box.edit { border-left-color: #B7791F; background: #FFFAF0; }
.human-box.reject { border-left-color: #B3342F; background: #FEF6F5; }
.human-box .tag { font-size: .68rem; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: #3D4C61; }
.callout { border: 1px solid #DDE2E9; border-radius: 4px; padding: 9px 13px; font-size: .88rem; margin: 6px 0 10px 0; background: #F8F9FB; }
.callout.warn { border-color: #E3C27A; background: #FFF9EB; }
.callout.info { border-color: #B8D0EA; background: #F2F7FC; }
.callout.danger { border-color: #E3A5A2; background: #FEF4F3; }
.callout.good { border-color: #A9D2BC; background: #F2FAF5; }
.quote { font-size: .85rem; color: #2B3645; border-left: 3px solid #C8D0DA; padding: 2px 10px; margin: 3px 0; background: #FAFBFC; }
.quote.unverified { border-left-color: #B7791F; background: #FFF9EB; }
.muted { color: #5B6675; font-size: .85rem; }
.lbl { font-size: .72rem; text-transform: uppercase; color: #5B6675; letter-spacing: .04em; margin-top: 6px; }
.stButton > button { border-radius: 3px; font-weight: 500; }
div[data-testid="stDataFrame"] { border: 1px solid #DDE2E9; border-radius: 4px; }
.mode-pill { display:block; padding: 6px 10px; border-radius: 3px; font-size: .78rem; font-weight: 600; margin-bottom: 8px; }
.mode-live { background: #E6F4EC; color: #1E6B45; } .mode-demo { background: #FFF3D6; color: #8A5A00; }
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def page_title(title: str, subtitle: str = ""):
    st.markdown(f'<div class="page-title"><h1>{esc(title)}</h1><div class="sub">{esc(subtitle)}</div></div>',
                unsafe_allow_html=True)


ASSESS_CLASS = {"Strong": "b-strong", "Needs Improvement": "b-needs", "Inadequate": "b-inadequate",
                "Insufficient Information": "b-insufficient"}


def badge(text: str, cls: str = "b-neutral") -> str:
    return f'<span class="badge {cls}">{esc(text)}</span>'


def assessment_badge(a: str) -> str:
    return badge(a, ASSESS_CLASS.get(a, "b-neutral"))


STATUS_CLASS = {"Closed": "b-green", "Engineer Reviewed": "b-green", "AI Analysed": "b-blue", "8D Received": "b-amber",
                "8D Requested": "b-neutral", "Open": "b-neutral"}


def status_badge(s: str) -> str:
    return badge(s, STATUS_CLASS.get(s, "b-neutral"))


def callout(text_html: str, kind: str = ""):
    st.markdown(f'<div class="callout {kind}">{text_html}</div>', unsafe_allow_html=True)


def kpi_row(items: list[tuple]):
    """items: (label, value, hint, kind) where kind in '', 'alert', 'accent'."""
    cells = ""
    for it in items:
        label, value, hint = it[0], it[1], it[2] if len(it) > 2 else ""
        kind = it[3] if len(it) > 3 else ""
        cells += (f'<div class="kpi {kind}"><div class="label">{esc(label)}</div><div class="value">{esc(value)}</div>'
                  f'<div class="hint">{esc(hint)}</div></div>')
    st.markdown(f'<div class="kpi-row">{cells}</div>', unsafe_allow_html=True)


def goto(page: str, **state):
    """on_click callback: navigate to a page and set session state before the next run."""
    for k, v in state.items():
        st.session_state[k] = v
    st.session_state["nav"] = page
