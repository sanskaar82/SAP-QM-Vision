"""Human feedback capture (ACCEPT / EDIT / REJECT) and contextual retrieval for later evaluations."""
import config
from database import db
from services import textutil

DECISIONS = ("ACCEPT", "EDIT", "REJECT")
MIN_TEXT_SCORE = 0.08       # minimum topical overlap (IDF-weighted) for a feedback item to be retrieved
# Words that occur in nearly every 8D finding carry no topical signal; ignore them when matching.
GENERIC_8D = {"action", "actions", "process", "control", "controls", "evidence", "assessment", "explanation", "weakness",
              "recommended", "improvement", "needs", "strong", "inadequate", "insufficient", "information", "finding",
              "findings", "rate", "rating", "rated", "preventive", "corrective", "containment", "stated", "state", "states",
              "provide", "provided", "supplier", "case", "none", "check", "list", "level", "report", "include", "included"}


class FeedbackError(ValueError):
    pass


def format_finding(f: dict) -> str:
    """Canonical text form of an AI finding (what the engineer actually reviewed)."""
    lines = [f"Assessment: {f.get('assessment') or '-'}", f"Explanation: {f.get('explanation') or '-'}"]
    if f.get("weakness"):
        lines.append(f"Weakness: {f['weakness']}")
    if f.get("recommendation"):
        lines.append(f"Recommended improvement: {f['recommendation']}")
    return "\n".join(lines)


def save_feedback(finding_id: int, decision: str, comment: str = "", edited_assessment: str | None = None,
                  edited_finding: str | None = None, review_seconds: int | None = None) -> int:
    decision = (decision or "").upper()
    if decision not in DECISIONS:
        raise FeedbackError(f"Decision must be one of {DECISIONS}.")
    finding = db.fetch_one("SELECT f.*, e.case_id FROM ai_findings f JOIN ai_evaluations e USING (evaluation_id) "
                           "WHERE f.finding_id=?", (finding_id,))
    if not finding:
        raise FeedbackError("Finding not found.")
    if decision == "EDIT" and not (edited_finding or "").strip():
        raise FeedbackError("An edited finding text is required when editing.")
    if db.fetch_one("SELECT feedback_id FROM human_feedback WHERE finding_id=?", (finding_id,)):
        raise FeedbackError("This finding already has a recorded human decision.")
    return db.execute(
        """INSERT INTO human_feedback (finding_id, evaluation_id, case_id, category_key, decision, original_assessment,
           original_finding, edited_assessment, edited_finding, comment, engineer, review_seconds, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (finding_id, finding["evaluation_id"], finding["case_id"], finding["category_key"], decision,
         finding["assessment"], format_finding(finding),
         edited_assessment if decision == "EDIT" else None,
         (edited_finding or "").strip() if decision == "EDIT" else None,
         (comment or "").strip(), config.ENGINEER_NAME, review_seconds, db.now_iso()))


def finding_decisions(evaluation_id: int) -> dict[int, dict]:
    rows = db.fetch_all("SELECT * FROM human_feedback WHERE evaluation_id=?", (evaluation_id,))
    return {r["finding_id"]: r for r in rows}


def refresh_review_status(evaluation_id: int) -> str:
    """Mark the evaluation (and case) reviewed once every finding has a human decision."""
    total = db.fetch_one("SELECT COUNT(*) n FROM ai_findings WHERE evaluation_id=?", (evaluation_id,))["n"]
    done = db.fetch_one("SELECT COUNT(DISTINCT finding_id) n FROM human_feedback WHERE evaluation_id=?",
                        (evaluation_id,))["n"]
    status = "Reviewed" if total and done >= total else ("Partially Reviewed" if done else "Pending Review")
    db.execute("UPDATE ai_evaluations SET review_status=? WHERE evaluation_id=?", (status, evaluation_id))
    if status == "Reviewed":
        ev = db.fetch_one("SELECT case_id FROM ai_evaluations WHERE evaluation_id=?", (evaluation_id,))
        db.execute("UPDATE quality_cases SET status='Engineer Reviewed' WHERE case_id=? AND status IN "
                   "('AI Analysed','8D Received')", (ev["case_id"],))
    return status


# ------------------------------------------------------------------ retrieval

def _doc_text(fb: dict) -> str:
    signal = " ".join(filter(None, [fb.get("comment"), fb.get("edited_finding")]))
    return signal


def retrieve_relevant(query_text: str, supplier_id: str | None = None, material: str | None = None,
                      max_total: int = 8, per_category: int = 2) -> list[dict]:
    """Return the most relevant past engineer feedback for a new report.

    Relevance = IDF-weighted topical overlap between the feedback (comment + edited text + original finding)
    and the new report, plus a same-category bonus, plus small supplier/material context bonuses.
    Plain ACCEPTs without a comment carry little instructional signal and are down-weighted.
    """
    rows = db.fetch_all(
        """SELECT h.*, c.supplier_id, c.material FROM human_feedback h
           JOIN quality_cases c ON c.case_id = h.case_id""")
    if not rows:
        return []
    tok = lambda t: textutil.tokens(t, GENERIC_8D)  # noqa: E731
    corpus = [tok(_doc_text(r) + " " + (r["original_finding"] or "")) for r in rows]
    idf = textutil.idf_table(corpus)
    q = set(tok(query_text))
    scored = []
    for r in rows:
        has_signal = bool((r.get("comment") or "").strip()) or r["decision"] != "ACCEPT"
        if not has_signal:
            continue  # a bare ACCEPT carries no instruction to apply
        signal = tok(_doc_text(r))
        orig = tok(r["original_finding"] or "")
        text_score = 0.75 * textutil.coverage(signal, q, idf) + 0.25 * textutil.coverage(orig, q, idf) \
            if signal else textutil.coverage(orig, q, idf) * 0.6
        if text_score < MIN_TEXT_SCORE:
            continue  # topical gate: feedback must overlap with this report's content
        rel = text_score
        if supplier_id and r["supplier_id"] == supplier_id:
            rel += 0.03
        if material and r["material"] == material:
            rel += 0.03
        r = dict(r)
        r["relevance"] = round(rel, 4)
        scored.append(r)
    scored.sort(key=lambda x: (-x["relevance"], -x["feedback_id"]))
    chosen, per_cat = [], {}
    for r in scored:
        if per_cat.get(r["category_key"], 0) >= per_category:
            continue
        per_cat[r["category_key"]] = per_cat.get(r["category_key"], 0) + 1
        chosen.append(r)
        if len(chosen) >= max_total:
            break
    return chosen


def record_usage(evaluation_id: int, retrieved: list[dict], applied: dict[int, str]) -> None:
    """Persist which feedback items were retrieved for an evaluation and which the AI cited as influential."""
    for fb in retrieved:
        db.execute(
            "INSERT INTO feedback_usage (evaluation_id, feedback_id, category_key, relevance, influence_note) "
            "VALUES (?,?,?,?,?)",
            (evaluation_id, fb["feedback_id"], fb["category_key"], fb["relevance"], applied.get(fb["feedback_id"])))


# ------------------------------------------------------------------ history queries

def list_feedback(decision: str | None = None, category_key: str | None = None) -> list[dict]:
    sql = """SELECT h.*, c.supplier_id, s.name AS supplier_name, c.material, c.defect_description,
                    (SELECT COUNT(*) FROM feedback_usage u WHERE u.feedback_id = h.feedback_id
                       AND u.influence_note IS NOT NULL) AS times_applied
             FROM human_feedback h JOIN quality_cases c ON c.case_id = h.case_id
             JOIN suppliers s ON s.supplier_id = c.supplier_id WHERE 1=1"""
    params = []
    if decision:
        sql += " AND h.decision=?"
        params.append(decision)
    if category_key:
        sql += " AND h.category_key=?"
        params.append(category_key)
    return db.fetch_all(sql + " ORDER BY h.created_at DESC, h.feedback_id DESC", params)


def influenced_evaluations() -> list[dict]:
    """Evaluations in which earlier feedback was retrieved and applied, with the cited feedback."""
    return db.fetch_all(
        """SELECT e.evaluation_id, e.case_id, e.mode, e.created_at, u.category_key, u.feedback_id, u.relevance,
                  u.influence_note, h.decision, h.comment, h.case_id AS feedback_case_id
           FROM feedback_usage u JOIN ai_evaluations e USING (evaluation_id)
           JOIN human_feedback h ON h.feedback_id = u.feedback_id
           ORDER BY e.created_at DESC, e.evaluation_id DESC, u.relevance DESC""")


def decision_counts() -> dict:
    out = {d: 0 for d in DECISIONS}
    for r in db.fetch_all("SELECT decision, COUNT(*) n FROM human_feedback GROUP BY decision"):
        out[r["decision"]] = r["n"]
    return out
