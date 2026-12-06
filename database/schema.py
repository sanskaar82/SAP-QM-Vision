"""SQLite schema for SAP QM-Vision (SAP-style simulated records)."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id   TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    country       TEXT,
    commodity     TEXT,
    contact       TEXT,
    quality_score REAL
);

CREATE TABLE IF NOT EXISTS quality_cases (
    case_id            TEXT PRIMARY KEY,
    supplier_id        TEXT NOT NULL REFERENCES suppliers(supplier_id),
    material           TEXT NOT NULL,
    material_no        TEXT,
    defect_description TEXT NOT NULL,
    defect_category    TEXT,
    date_reported      TEXT NOT NULL,
    status             TEXT NOT NULL,
    assigned_engineer  TEXT,
    qty_affected       INTEGER,
    severity           TEXT,
    closed_date        TEXT,
    notes              TEXT
);

CREATE TABLE IF NOT EXISTS eight_d_reports (
    report_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id       TEXT NOT NULL REFERENCES quality_cases(case_id),
    filename      TEXT NOT NULL,
    file_type     TEXT,
    extracted_text TEXT NOT NULL,
    supplier_8d_no TEXT,
    source        TEXT NOT NULL DEFAULT 'upload',
    uploaded_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_evaluations (
    evaluation_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id        INTEGER NOT NULL REFERENCES eight_d_reports(report_id),
    case_id          TEXT NOT NULL REFERENCES quality_cases(case_id),
    mode             TEXT NOT NULL,            -- live | demo | seed
    provider         TEXT,
    model            TEXT,
    created_at       TEXT NOT NULL,
    analysis_seconds REAL,
    overall_decision TEXT,
    overall_rationale TEXT,
    supplier_questions TEXT,                   -- JSON list
    structure_json   TEXT,                     -- D1-D8 structure check
    feedback_enabled INTEGER NOT NULL DEFAULT 1,
    review_status    TEXT NOT NULL DEFAULT 'Pending Review'
);

CREATE TABLE IF NOT EXISTS ai_findings (
    finding_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    evaluation_id   INTEGER NOT NULL REFERENCES ai_evaluations(evaluation_id) ON DELETE CASCADE,
    category_key    TEXT NOT NULL,
    category_name   TEXT NOT NULL,
    assessment      TEXT,
    explanation     TEXT,
    evidence_json   TEXT,                      -- JSON list of {quote, verified}
    weakness_type   TEXT,
    weakness        TEXT,
    recommendation  TEXT,
    feedback_influence TEXT
);

CREATE TABLE IF NOT EXISTS corrective_actions (
    action_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id            TEXT NOT NULL REFERENCES quality_cases(case_id),
    action_type        TEXT NOT NULL,          -- Containment | Corrective | Preventive
    description        TEXT NOT NULL,
    owner              TEXT,
    implemented_date   TEXT,
    approval_status    TEXT,                   -- Approved | Pending | Rejected
    effectiveness_status TEXT                  -- Not assessed | Effective | Monitoring
);

CREATE TABLE IF NOT EXISTS inspection_records (
    record_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id       TEXT NOT NULL REFERENCES suppliers(supplier_id),
    case_id           TEXT REFERENCES quality_cases(case_id),
    material          TEXT NOT NULL,
    inspection_date   TEXT NOT NULL,
    lot_number        TEXT,
    inspected_qty     INTEGER NOT NULL CHECK (inspected_qty > 0),
    defective_qty     INTEGER NOT NULL CHECK (defective_qty >= 0),
    defect_type       TEXT,
    defect_description TEXT,
    source            TEXT NOT NULL DEFAULT 'sample',
    created_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recurrence_alerts (
    alert_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id      TEXT NOT NULL REFERENCES suppliers(supplier_id),
    material         TEXT NOT NULL,
    related_case_id  TEXT NOT NULL REFERENCES quality_cases(case_id),
    classification   TEXT NOT NULL,            -- Potential Recurrence | Increase - Insufficient Evidence
    severity         TEXT,
    detected_on      TEXT,
    pre_rate         REAL,
    best_post_rate   REAL,
    latest_rate      REAL,
    p_value          REAL,
    details_json     TEXT,
    ai_explanation   TEXT,
    explanation_mode TEXT,                     -- live-ai | template
    status           TEXT NOT NULL DEFAULT 'Open',
    engineer_note    TEXT,
    created_at       TEXT NOT NULL,
    UNIQUE (related_case_id, detected_on)
);

CREATE TABLE IF NOT EXISTS human_feedback (
    feedback_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_id       INTEGER REFERENCES ai_findings(finding_id) ON DELETE SET NULL,
    evaluation_id    INTEGER NOT NULL REFERENCES ai_evaluations(evaluation_id) ON DELETE CASCADE,
    case_id          TEXT NOT NULL REFERENCES quality_cases(case_id),
    category_key     TEXT NOT NULL,
    decision         TEXT NOT NULL CHECK (decision IN ('ACCEPT','EDIT','REJECT')),
    original_assessment TEXT,
    original_finding TEXT NOT NULL,
    edited_assessment TEXT,
    edited_finding   TEXT,
    comment          TEXT,
    engineer         TEXT,
    review_seconds   INTEGER,
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback_usage (
    usage_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    evaluation_id INTEGER NOT NULL REFERENCES ai_evaluations(evaluation_id) ON DELETE CASCADE,
    feedback_id   INTEGER NOT NULL REFERENCES human_feedback(feedback_id) ON DELETE CASCADE,
    category_key  TEXT,
    relevance     REAL,
    influence_note TEXT
);

CREATE TABLE IF NOT EXISTS eval_runs (
    run_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at        TEXT NOT NULL,
    provider          TEXT,
    model             TEXT,
    n_reports         INTEGER,
    planted_total     INTEGER,
    planted_detected  INTEGER,
    clean_total       INTEGER,
    false_flags       INTEGER,
    detection_rate    REAL,
    false_flag_rate   REAL,
    details_json      TEXT
);

CREATE INDEX IF NOT EXISTS idx_findings_eval ON ai_findings(evaluation_id);
CREATE INDEX IF NOT EXISTS idx_feedback_cat ON human_feedback(category_key);
CREATE INDEX IF NOT EXISTS idx_insp_supplier ON inspection_records(supplier_id, material, inspection_date);
"""
