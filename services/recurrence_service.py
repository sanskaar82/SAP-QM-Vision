"""Feature B (part 2): potential-recurrence detection for closed quality cases.

Division of labour (as required):
  * STATISTICS decide whether a measurable change in defect rate exists (volume-aware two-proportion test,
    minimum inspected / defective counts, comparison with the pre-corrective-action level).
  * AI (when configured) decides whether new inspection defect descriptions semantically match the earlier case;
    a lexical fallback is used otherwise and is labelled as such.
Nothing here reopens a notification or executes a transaction; alerts are advisory.
"""
import pandas as pd

from database import db
from services import ai_service, inspection_service, textutil

P_THRESHOLD = 0.01
MIN_INSPECTED = 100
MIN_DEFECTIVE = 5
RECOVERY_FACTOR = 0.5      # post-CA best rate must be <= 50% of pre-CA rate to call the action initially effective
RELAPSE_FACTOR = 0.5       # relapse must reach >= 50% of the pre-CA rate
SIM_THRESHOLD = 0.5
GENERIC = {"component", "found", "visible", "detected", "issue", "defect", "observed", "mounting", "surface-level"}


class RecurrenceError(Exception):
    pass


# ------------------------------------------------------------------ semantic matching

def lexical_similarity(case_desc: str, rec_desc: str, material: str) -> float:
    stop = set(textutil.tokens(material)) | GENERIC
    a = set(textutil.tokens(case_desc, stop))
    b = set(textutil.tokens(rec_desc, stop))
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def ai_match(case_desc: str, descriptions: list[str]) -> dict[str, dict]:
    system = ("You are a supplier quality engineer. Decide whether inspection defect descriptions refer to the SAME defect "
              "mode as an earlier quality case, judging by physical meaning, not wording. Reply with JSON only.")
    prompt = (f"Earlier closed case defect: {case_desc}\n\nInspection defect descriptions:\n"
              + "\n".join(f"- {d}" for d in descriptions)
              + '\n\nReturn {"matches": [{"description": "<exact text above>", "same_defect": true|false, '
                '"similarity": 0.0-1.0, "reason": "one sentence"}]} covering every description.')
    data = ai_service.generate_json(system, prompt)
    out = {}
    for m in data.get("matches", []):
        d = str(m.get("description", "")).strip()
        if d in descriptions:
            try:
                sim = float(m.get("similarity", 0))
            except (TypeError, ValueError):
                sim = 0.0
            out[d] = {"same": bool(m.get("same_defect")), "score": max(0.0, min(1.0, sim)),
                      "reason": str(m.get("reason", ""))}
    if len(out) < len(descriptions):
        raise RecurrenceError("AI did not classify every description.")
    return out


def match_records(case: dict, df: pd.DataFrame, use_ai: bool) -> tuple[pd.DataFrame, str, dict]:
    """Return (matched records, method label, per-description verdicts)."""
    df = df.copy()
    df["_desc"] = df["defect_description"].fillna(df["defect_type"]).fillna("").astype(str)
    descs = sorted({d for d in df["_desc"] if d})
    verdicts, method = {}, "lexical similarity (no AI configured)"
    if use_ai and ai_service.active_provider()["mode"] == "live" and descs:
        try:
            verdicts = {d: v for d, v in ai_match(case["defect_description"], descs).items()}
            method = "AI semantic comparison"
        except Exception as exc:  # fall back, but say so
            verdicts, method = {}, f"lexical similarity (AI comparison failed: {str(exc)[:80]})"
    if not verdicts:
        for d in descs:
            s = lexical_similarity(case["defect_description"], d, case["material"])
            verdicts[d] = {"same": s >= SIM_THRESHOLD, "score": round(s, 2),
                           "reason": "token overlap after removing material/generic words"}
    df["same_defect"] = df["_desc"].map(lambda d: verdicts.get(d, {}).get("same", False))
    df["similarity"] = df["_desc"].map(lambda d: verdicts.get(d, {}).get("score", 0.0))
    return df, method, verdicts


# ------------------------------------------------------------------ analysis

def monitored_cases() -> list[dict]:
    """Cases with an implemented corrective action (eligible for effectiveness monitoring)."""
    return db.fetch_all(
        """SELECT c.*, s.name AS supplier_name, MIN(a.implemented_date) AS ca_date
           FROM quality_cases c JOIN suppliers s USING (supplier_id)
           JOIN corrective_actions a ON a.case_id=c.case_id
           WHERE a.action_type='Corrective' AND a.implemented_date IS NOT NULL AND a.approval_status='Approved'
           GROUP BY c.case_id ORDER BY c.case_id""")


def analyze_case(case_id: str, use_ai: bool = False) -> dict:
    case = db.fetch_one("SELECT c.*, s.name AS supplier_name FROM quality_cases c JOIN suppliers s USING (supplier_id) "
                        "WHERE c.case_id=?", (case_id,))
    if not case:
        raise RecurrenceError(f"Unknown case {case_id}")
    cas = db.fetch_all("SELECT * FROM corrective_actions WHERE case_id=? ORDER BY implemented_date", (case_id,))
    done = [a for a in cas if a["action_type"] == "Corrective" and a["implemented_date"] and a["approval_status"] == "Approved"]
    result = {"case": case, "corrective_actions": cas, "classification": None, "status": "no_ca"}
    if not done:
        return result
    ca_date = pd.Timestamp(min(a["implemented_date"] for a in done))
    result["ca_date"] = ca_date
    df = inspection_service.load_records(case["supplier_id"], case["material"])
    if df.empty:
        result["status"] = "no_records"
        return result
    df, method, verdicts = match_records(case, df, use_ai)
    matched = df[df["same_defect"]].sort_values("inspection_date").reset_index(drop=True)
    result.update({"method": method, "verdicts": verdicts, "matched": matched,
                   "excluded": df[~df["same_defect"]].sort_values("inspection_date").reset_index(drop=True)})
    pre = matched[matched["inspection_date"] < ca_date]
    post = matched[matched["inspection_date"] >= ca_date].reset_index(drop=True)
    if pre.empty or len(post) < 2:
        result["status"] = "insufficient_data"
        result["pre_rate"] = inspection_service.pooled_rate(pre)
        return result
    pre_rate = inspection_service.pooled_rate(pre)
    qualifying, weak_signals = [], []
    best_idx = 0
    initial_effective = False
    for i in range(1, len(post)):
        # best (lowest-rate) earlier post-CA record is the demonstrated performance level
        best_idx = int(post.loc[: i - 1, "defect_rate"].idxmin())
        best = post.loc[best_idx]
        cur = post.loc[i]
        if best["defect_rate"] > RECOVERY_FACTOR * pre_rate:
            continue  # corrective action never demonstrated an improvement; no "recurrence" to speak of
        initial_effective = True
        test = inspection_service.two_proportion_test(int(best["defective_qty"]), int(best["inspected_qty"]),
                                                      int(cur["defective_qty"]), int(cur["inspected_qty"]))
        higher = cur["defect_rate"] > best["defect_rate"]
        volume_ok = cur["inspected_qty"] >= MIN_INSPECTED and cur["defective_qty"] >= MIN_DEFECTIVE
        rec = {"date": cur["inspection_date"], "lot": cur.get("lot_number"), "rate": float(cur["defect_rate"]),
               "inspected": int(cur["inspected_qty"]), "defective": int(cur["defective_qty"]),
               "baseline_date": best["inspection_date"], "baseline_rate": float(best["defect_rate"]),
               "z": test["z"], "p_value": test["p_value"], "volume_ok": bool(volume_ok),
               "near_pre_level": bool(cur["defect_rate"] >= RELAPSE_FACTOR * pre_rate)}
        if higher and test["p_value"] < P_THRESHOLD:
            (qualifying if volume_ok and rec["near_pre_level"] else weak_signals).append(rec)
    last = post.iloc[-1]
    best_post = post.loc[:, "defect_rate"].min()
    result.update({
        "pre_rate": pre_rate, "post_rate": inspection_service.pooled_rate(post),
        "best_post_rate": float(best_post), "latest_rate": float(last["defect_rate"]),
        "latest_date": last["inspection_date"], "initial_effective": initial_effective,
        "qualifying": qualifying, "weak_signals": weak_signals,
        "pre_n": int(pre["inspected_qty"].sum()), "post_n": int(post["inspected_qty"].sum()),
        "before_after": inspection_service.before_after(matched, ca_date)})
    if qualifying:
        first = qualifying[0]
        result.update(classification="Potential Recurrence", status="alert", first=first,
                      severity="High" if qualifying[-1]["rate"] >= 0.8 * pre_rate else "Medium",
                      p_value=min(q["p_value"] for q in qualifying))
    elif weak_signals:
        first = weak_signals[0]
        result.update(classification="Increase - Insufficient Evidence", status="watch", first=first,
                      severity="Low", p_value=weak_signals[0]["p_value"])
    else:
        result.update(status="ok")
    return result


# ------------------------------------------------------------------ explanation

def _fmt(x):
    return f"{x * 100:.1f}%"


def template_explanation(a: dict) -> dict:
    """Deterministic, number-driven explanation. Clearly NOT AI-generated."""
    case, first = a["case"], a["first"]
    if a["classification"] == "Potential Recurrence":
        text = (f"Potential recurrence detected. A defect matching the previously closed case {case['case_id']} "
                f"('{case['defect_description']}') has reappeared in subsequent inspection records. After the corrective action "
                f"({a['ca_date'].date()}) the defect rate fell from {_fmt(a['pre_rate'])} to {_fmt(first['baseline_rate'])} "
                f"({first['baseline_date'].date()}), but reached {_fmt(a['latest_rate'])} on {a['latest_date'].date()} "
                f"({len(a['qualifying'])} subsequent inspection(s) significantly above the post-action level, p={a['p_value']:.4f}; "
                f"inspection volumes of {first['inspected']} units make this a measurable change, not noise).")
        steps = ["Review the crack/defect evidence on the recent lots against the root cause documented in the closed case.",
                 "Check whether the corrective action (e.g. controls introduced) is still being applied on current production.",
                 "Decide whether to reopen the quality notification or request a supplier follow-up; the system does not do this automatically."]
        caveats = ["A statistical increase is not proof of the same root cause; confirm with part inspection and supplier process data."]
    else:
        text = (f"Defect rate increased to {_fmt(a['latest_rate'])} on {a['latest_date'].date()} versus {_fmt(first['baseline_rate'])} "
                f"after the corrective action, but the evidence is limited: only {first['defective']} defective of {first['inspected']} "
                f"inspected units. This is flagged for monitoring, not as a recurrence.")
        steps = ["Continue monitoring and inspect a larger sample on the next delivery.",
                 "Re-evaluate when at least 100 units and 5 defective parts are available."]
        caveats = ["Small inspection volume makes the rate unstable; the increase may be random variation."]
    return {"explanation": text, "next_steps": steps, "caveats": caveats}


def ai_explanation(a: dict) -> dict:
    first = a["first"]
    facts = {
        "closed_case": a["case"]["case_id"], "defect": a["case"]["defect_description"],
        "corrective_action_date": str(a["ca_date"].date()),
        "corrective_actions": [x["description"] for x in a["corrective_actions"] if x["action_type"] == "Corrective"],
        "pre_action_rate": round(a["pre_rate"], 4), "best_post_action_rate": round(first["baseline_rate"], 4),
        "latest_rate": round(a["latest_rate"], 4), "latest_inspected": first["inspected"], "latest_defective": first["defective"],
        "p_value_vs_best_post": round(a["p_value"], 5), "classification_by_statistics": a["classification"],
        "semantic_matching_method": a["method"],
        "matched_descriptions": sorted({v for v in a["matched"]["_desc"]}),
        "records": [{"date": str(r.inspection_date.date()), "inspected": int(r.inspected_qty), "defective": int(r.defective_qty)}
                    for r in a["matched"].itertuples()]}
    system = ("You are a supplier quality engineer explaining a statistical signal to a colleague. Use ONLY the facts given; "
              "do not invent causes. Be concrete and brief. Reply with JSON only.")
    prompt = (f"Facts (JSON): {facts}\n\nReturn {{\"explanation\": \"3-5 sentences: what changed, how it compares with history and the "
              "corrective action, and how confident the signal is given inspection volume\", \"next_steps\": [\"2-4 recommended "
              "verification steps for the engineer (never automatic transactions)\"], \"caveats\": [\"1-3 limitations\"]}}")
    data = ai_service.generate_json(system, prompt)
    if not isinstance(data.get("explanation"), str) or not data["explanation"].strip():
        raise RecurrenceError("AI explanation was empty.")
    return {"explanation": data["explanation"].strip(),
            "next_steps": [str(s) for s in data.get("next_steps", [])][:5],
            "caveats": [str(s) for s in data.get("caveats", [])][:4]}


def explain(a: dict, use_ai: bool) -> tuple[dict, str]:
    if use_ai and ai_service.active_provider()["mode"] == "live":
        try:
            return ai_explanation(a), "live-ai"
        except Exception:
            pass
    return template_explanation(a), "template"


# ------------------------------------------------------------------ alert persistence

def run_detection(use_ai: bool = False, case_ids: list[str] | None = None) -> list[dict]:
    """Analyse every monitored case and upsert alerts. Returns the analyses (including those without a signal)."""
    analyses = []
    for c in monitored_cases():
        if case_ids and c["case_id"] not in case_ids:
            continue
        a = analyze_case(c["case_id"], use_ai=use_ai)
        analyses.append(a)
        if a.get("classification"):
            save_alert(a, use_ai)
    return analyses


def save_alert(a: dict, use_ai: bool) -> int:
    first = a["first"]
    detected = str(first["date"].date())
    expl, mode = explain(a, use_ai)
    details = {"qualifying": [{k: (str(v.date()) if isinstance(v, pd.Timestamp) else v) for k, v in q.items()}
                              for q in a["qualifying"]],
               "weak_signals": [{k: (str(v.date()) if isinstance(v, pd.Timestamp) else v) for k, v in q.items()}
                                for q in a["weak_signals"]],
               "method": a["method"], "next_steps": expl["next_steps"], "caveats": expl["caveats"],
               "ca_date": str(a["ca_date"].date()), "latest_date": str(a["latest_date"].date()),
               "pre_n": a["pre_n"], "post_n": a["post_n"]}
    existing = db.fetch_one("SELECT alert_id, ai_explanation, explanation_mode FROM recurrence_alerts "
                            "WHERE related_case_id=? AND detected_on=?", (a["case"]["case_id"], detected))
    if existing:
        # keep an earlier AI explanation unless we just produced a fresh AI one
        if existing["explanation_mode"] == "live-ai" and mode == "template":
            expl_text, mode = existing["ai_explanation"], "live-ai"
        else:
            expl_text = expl["explanation"]
        db.execute("""UPDATE recurrence_alerts SET classification=?, severity=?, pre_rate=?, best_post_rate=?, latest_rate=?,
                      p_value=?, details_json=?, ai_explanation=?, explanation_mode=? WHERE alert_id=?""",
                   (a["classification"], a["severity"], a["pre_rate"], first["baseline_rate"], a["latest_rate"],
                    a["p_value"], db.dumps(details), expl_text, mode, existing["alert_id"]))
        return existing["alert_id"]
    return db.execute(
        """INSERT INTO recurrence_alerts (supplier_id, material, related_case_id, classification, severity, detected_on,
           pre_rate, best_post_rate, latest_rate, p_value, details_json, ai_explanation, explanation_mode, status, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?, 'Open', ?)""",
        (a["case"]["supplier_id"], a["case"]["material"], a["case"]["case_id"], a["classification"], a["severity"],
         detected, a["pre_rate"], first["baseline_rate"], a["latest_rate"], a["p_value"], db.dumps(details),
         expl["explanation"], mode, db.now_iso()))


def list_alerts(status: str | None = None) -> list[dict]:
    sql = """SELECT a.*, s.name AS supplier_name, c.defect_description FROM recurrence_alerts a
             JOIN suppliers s USING (supplier_id) JOIN quality_cases c ON c.case_id=a.related_case_id"""
    params = ()
    if status:
        sql += " WHERE a.status=?"
        params = (status,)
    rows = db.fetch_all(sql + " ORDER BY CASE a.classification WHEN 'Potential Recurrence' THEN 0 ELSE 1 END, a.detected_on DESC", params)
    for r in rows:
        r["details"] = db.loads(r["details_json"], {})
    return rows


def set_alert_status(alert_id: int, status: str, note: str = "") -> None:
    if status not in ("Open", "Acknowledged", "Dismissed"):
        raise RecurrenceError("Invalid status.")
    db.execute("UPDATE recurrence_alerts SET status=?, engineer_note=? WHERE alert_id=?", (status, note.strip(), alert_id))
