"""Plotly charts with a restrained enterprise palette."""
import pandas as pd
import plotly.graph_objects as go

from components.theme import BLUE, GREY, RED, AMBER

LAYOUT = dict(template="simple_white", font=dict(family="Segoe UI, Arial, sans-serif", size=12, color="#1B2430"),
              margin=dict(l=10, r=10, t=36, b=10), height=300, paper_bgcolor="white", plot_bgcolor="white",
              legend=dict(orientation="h", y=-0.2))


def _base(fig, title="", height=None):
    fig.update_layout(title=dict(text=title, font=dict(size=14), x=0), **LAYOUT)
    if height:
        fig.update_layout(height=height)
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#E7EAEF")
    return fig


def status_overview(cases: pd.DataFrame) -> go.Figure:
    order = ["Open", "8D Requested", "8D Received", "AI Analysed", "Engineer Reviewed", "Closed"]
    counts = cases["status"].value_counts().reindex(order).fillna(0).astype(int)
    fig = go.Figure(go.Bar(x=counts.values, y=counts.index, orientation="h", marker_color=BLUE, text=counts.values,
                           textposition="outside"))
    fig.update_yaxes(autorange="reversed")
    return _base(fig, "Quality cases by status")


def supplier_summary(df: pd.DataFrame) -> go.Figure:
    """df columns: supplier, inspected, defective."""
    g = df.groupby("supplier", as_index=False).agg(inspected=("inspected", "sum"), defective=("defective", "sum"))
    g["rate"] = g["defective"] / g["inspected"] * 100
    g = g.sort_values("rate", ascending=False)
    fig = go.Figure(go.Bar(x=g["supplier"], y=g["rate"], marker_color=BLUE,
                           text=[f"{r:.1f}%" for r in g["rate"]], textposition="outside",
                           customdata=g[["defective", "inspected"]],
                           hovertemplate="%{x}<br>%{customdata[0]} defective of %{customdata[1]}<extra></extra>"))
    fig.update_yaxes(title="Defect rate (%)")
    return _base(fig, "Supplier-wise defect rate (all inspection records)")


def inspection_trend(df: pd.DataFrame, ca_date=None, pre_rate=None, title="Defect rate by inspection date") -> go.Figure:
    d = df.sort_values("inspection_date")
    colors = [GREY if (ca_date is not None and r < pd.Timestamp(ca_date)) else BLUE for r in d["inspection_date"]]
    hover = [f"{r.inspection_date.date()}<br>{int(r.defective_qty)} defective of {int(r.inspected_qty)} "
             f"({r.defect_rate * 100:.1f}%)<br>Lot {r.lot_number}" for r in d.itertuples()]
    fig = go.Figure(go.Scatter(x=d["inspection_date"], y=d["defect_rate"] * 100, mode="lines+markers",
                               line=dict(color=BLUE, width=2), marker=dict(size=9, color=colors, line=dict(width=1, color="white")),
                               hovertext=hover, hoverinfo="text", name="Defect rate"))
    if ca_date is not None:
        x = pd.Timestamp(ca_date)
        fig.add_shape(type="line", x0=x, x1=x, y0=0, y1=1, yref="paper", line=dict(color=AMBER, dash="dash", width=1.5))
        fig.add_annotation(x=x, y=1.02, yref="paper", text="Corrective action implemented", showarrow=False,
                           font=dict(color=AMBER, size=11), xanchor="left")
    if pre_rate is not None and pre_rate == pre_rate:
        fig.add_hline(y=pre_rate * 100, line=dict(color=GREY, dash="dot"), annotation_text=f"Pre-action rate {pre_rate * 100:.1f}%",
                      annotation_position="bottom right", annotation_font=dict(size=10, color=GREY))
    fig.update_yaxes(title="Defect rate (%)", rangemode="tozero")
    fig.update_xaxes(tickformat="%d %b %Y")
    return _base(fig, title, 340)


def before_after(pre, best_post, latest) -> go.Figure:
    labels = ["Before corrective action", "Best after action", "Latest inspection"]
    vals = [pre * 100, best_post * 100, latest * 100]
    cols = [GREY, BLUE, RED if latest > best_post * 2 else BLUE]
    fig = go.Figure(go.Bar(x=labels, y=vals, marker_color=cols, text=[f"{v:.1f}%" for v in vals], textposition="outside"))
    fig.update_yaxes(title="Defect rate (%)", range=[0, max(vals) * 1.25 + 0.5])
    return _base(fig, "Before / after corrective action", 300)


def time_comparison(manual, assisted) -> go.Figure:
    fig = go.Figure()
    for name, (lo, hi), col in (("Manual 8D review", manual, GREY), ("AI-assisted review", assisted, BLUE)):
        fig.add_trace(go.Bar(y=[name], x=[hi - lo], base=[lo], orientation="h", marker_color=col,
                             text=f"{lo}-{hi} min", textposition="inside", name=name, showlegend=False))
    fig.update_xaxes(title="Minutes per report (illustrative targets)", range=[0, 70])
    return _base(fig, "Review time: target comparison", 200)
