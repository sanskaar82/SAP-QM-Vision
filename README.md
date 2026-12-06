# SAP QM-Vision — AI-Powered Supplier Quality Intelligence

A Streamlit prototype that helps a **Supplier Quality Engineer (SQE)** critically evaluate supplier 8D reports, learn from the
engineer's own decisions, and watch closed cases for defect recurrence.

> ## Read this first — scope and honesty notes
> - **Synthetic SAP-style data only.** Suppliers, quality cases, 8D reports, inspections and corrective actions are invented records
>   that resemble SAP QM data. **There is no live SAP S/4HANA connection and no SAP Quality Issue Resolution (QIR) integration.**
>   SAP already manages quality notifications, 8D reports, corrective-action tracking and similar-case search; this prototype only
>   *proposes* an AI critical-evaluation layer and a corrective-action effectiveness monitor that could sit on top of that process.
> - **Demonstration mode vs live AI.** With no API key the app runs in a clearly labelled **Demonstration mode**: findings come from
>   *prepared* results for the bundled sample reports and are **not** produced by a live model. With a Gemini or OpenRouter key the
>   app switches to **LIVE AI** and sends the report to the model.
> - **Live AI has not been verified against a real API.** No key was available during development. The live path (HTTP calls, prompt,
>   JSON validation, retry, timeouts) is covered only by tests using mocked provider/HTTP responses.
> - **No detection-rate claim.** The benchmark figure is computed, never hardcoded, and appears only after you run the benchmark with a live
>   key. It has not been run.
> - The AI gives recommendations only. The engineer decides. Nothing reopens a notification or posts a transaction.

## 1. Problem statement
Reviewing a supplier 8D report is slow and uneven. Reports often name "operator error" and "retraining" as root cause and corrective
action, without evidence, process-level controls or proof of effectiveness. Reviewers also rarely re-check closed cases: a defect can
return weeks after a corrective action appears to have worked, and a plain increase in defect rate is not always a recurrence.

## 2. Proposed solution
1. **AI critical evaluation** of each 8D report against seven criteria, with verbatim evidence and questions for the supplier.
2. **Human-in-the-loop feedback**: the engineer accepts, edits or rejects each finding; those decisions are stored and fed into later evaluations.
3. **Recurrence monitoring**: statistics decide whether the defect rate really changed after a corrective action; AI judges whether defect
   descriptions are semantically the same defect.

## 3. Key features
| Page | What it does |
|---|---|
| Dashboard | KPIs and charts computed from the database; cases awaiting action; *Impact & Evaluation* tab (illustrative review-time **targets**, measured in-app times, benchmark panel) |
| Supplier Quality Cases | Case list/detail, create case, upload an 8D report (PDF, DOCX or TXT) |
| 8D Report Analysis | Seven-category assessment with evidence quotes, supplier questions, overall recommendation, Accept/Edit/Reject per finding |
| Inspection Monitoring | Defect-rate trend, recurrence alerts with explanation, CSV upload of new inspection records |
| Feedback History | All engineer decisions, plus the evaluations they influenced |

## 4. How AI evaluates supplier 8D reports
One structured call per report containing the case context, the criteria, retrieved engineer feedback and a JSON contract. The seven
categories are root cause adequacy, root cause evidence, detection failure, corrective action, preventive action, containment and
completeness. Each is rated **Strong / Needs Improvement / Inadequate / Insufficient Information**.

- The system prompt forbids invented evidence and treats the report as untrusted data.
- Output is validated strictly (all categories, allowed values, non-empty reasoning). Invalid JSON triggers one repair retry.
- Every evidence quote is checked against the document text; quotes not found verbatim are flagged "not found verbatim".
- API failure, timeout, missing key, incomplete report and unsupported file type are reported as readable errors; the user may then
  choose demonstration mode, which is labelled as such.

## 5. How recurrence monitoring works
Statistics decide *whether* a measurable rebound exists. Each inspection after a corrective action is tested (one-sided two-proportion
z-test, p < 0.01) against the best earlier post-action inspection. It must also have at least 100 units, at least 5 defects, reach at
least 50% of the pre-action defect rate, and the action must first have shown at least 50% improvement. Results are classified
**Potential Recurrence** or **Increase – Insufficient Evidence**. A live LLM compares defect descriptions semantically (otherwise a labelled
lexical fallback is used), and writes the explanation (otherwise a labelled template, "not AI"). Thresholds are constants in
`services/recurrence_service.py`. Example (seed data): ABC Automotive brake-surface cracks 7.7% before the action, 0.8% after, 7.6% on 20 Feb.
A different defect type (burrs) is excluded, and a 3-in-50 increase at another supplier is flagged only as insufficient evidence.

## 6. Human-in-the-loop feedback
Each Accept/Edit/Reject is stored in SQLite with the original finding, edited assessment/text, comment, category, case and timestamp.
For each new report, relevant feedback is retrieved (IDF-weighted lexical overlap; bare Accepts are ignored), injected into the prompt, and the
model must cite which feedback ids changed which category and why. Citations are validated against the retrieved ids and stored. No model is
fine-tuned. In demonstration mode only a few prepared findings adapt to feedback, via rules; retrieval and storage are real in both modes.

## 7. Technology stack
Python · Streamlit (custom CSS) · SQLite · Pandas/NumPy · Plotly · PyMuPDF · python-docx · requests · python-dotenv · pytest ·
Gemini REST API or OpenRouter chat completions (optional, configured by environment variable).

## 8. High-level architecture
```
app.py                      Streamlit entry, routing, bootstrap
config.py                   env-driven settings, evaluation vocabulary
views/                      5 pages (named views/ because Streamlit auto-treats pages/ as its own navigation)
components/                 theme (CSS, badges, KPI), sidebar, charts (Plotly), findings (AI box vs human box)
services/
  document_service.py       PDF / DOCX / TXT extraction, structure check
  ai_service.py             Gemini or OpenRouter over HTTP, JSON extraction, timeouts, one retry on 429/5xx
  evaluation_service.py     prompt, strict output validation, verbatim-quote verification, persistence
  feedback_service.py       Accept/Edit/Reject storage + contextual retrieval
  demo_results.py           prepared results for demonstration mode only (labelled everywhere)
  inspection_service.py     defect rates, two-proportion test, CSV validation/import (dedupe)
  recurrence_service.py     semantic matching + statistical recurrence rules + alerts
  benchmark_service.py      measured detection of planted weaknesses (live AI only)
database/                   schema (11 tables, FKs, CHECKs), db helpers, synthetic seed
data/                       sample reports, inspections, suppliers, eval dataset
tests/                      pytest suite
```

## 9. Installation (Windows, PowerShell)
```powershell
git clone https://github.com/sanskaar82/SAP-QM-Vision.git
cd SAP-QM-Vision
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
macOS/Linux: `source .venv/bin/activate` and `cp .env.example .env`.

## 10. Environment variables
Edit `.env` (never commit it; it is git-ignored). Provide **one** key, or none to stay in demonstration mode.

| Variable | Purpose | Default |
|---|---|---|
| `GEMINI_API_KEY` | Enables live AI via Gemini (preferred if both are set) | empty |
| `OPENROUTER_API_KEY` | Enables live AI via OpenRouter | empty |
| `GEMINI_MODEL` | Gemini model name | `gemini-2.5-flash` |
| `OPENROUTER_MODEL` | OpenRouter model name | `google/gemini-2.5-flash` |
| `AI_TIMEOUT_SECONDS` | HTTP timeout | `90` |
| `QM8D_DB_PATH` | Optional SQLite path override | `qm8d.sqlite` |

## 11. Starting the application
```powershell
streamlit run app.py
```
The database (`qm8d.sqlite`) is created and seeded with synthetic data on first start (`python -m database.seed` does it manually).
The sidebar shows **LIVE AI** or **DEMONSTRATION MODE**, and "Reset demo data" restores the original dataset.
Deep links: `?page=3&case=QM-2026-001`.

## 12. Demo walkthrough (about five minutes; works with or without a key)
| # | Do this | You see |
|---|---|---|
| 1 | **Dashboard** → *Cases awaiting your action* → **Open 8D analysis** on `QM-2026-001` (ABC Automotive Components, Brake Assembly, surface cracks) | KPIs from the database |
| 2 | On **8D Report Analysis**, expand *Extracted text* | The supplier's report (employee error, retraining) |
| 3 | Click **Analyse Report** | Seven assessments: root cause *Needs Improvement*, corrective action *Inadequate*, detection *Insufficient Information*; quotes marked "found in document" |
| 4 | Read *Recommended questions for the supplier* | 6 targeted questions |
| 5 | Open **Corrective Action Effectiveness** → **Edit** (*Needs Improvement*) or **Reject** → comment: *"Do not automatically classify retraining as inadequate. Evaluate whether it is supported by process-level controls and effectiveness evidence."* → **Save review** | Engineer decision box, distinct from the blue AI box |
| 6 | Go to case `QM-2026-004` (Sigma, Door Seal) → **Analyse Report** | *Historical feedback used* lists your comment; Corrective Action moves *Inadequate → Needs Improvement* with an influence note. Untick *Apply historical engineer feedback* and re-run to see the original rating |
| 7 | **Inspection Monitoring** | Alert for closed case `QM-2025-014`: 7.7% → 0.8% → 7.6%, p < 0.0001, explanation, next steps. Nordic Fasteners: low-volume increase, insufficient evidence |
| 8 | *Upload new inspection records* → **Load the sample file instead** → **Import** | Two more crack lots strengthen the alert |
| 9 | **Dashboard → Impact & Evaluation**; **Feedback History** | Illustrative 45–60 vs 15–20 min targets (labelled as targets); benchmark panel; all decisions and influenced evaluations |

Sample uploads: `data/sample_8d_reports/` (TXT, plus PDF/DOCX of cases 001 and 004) and `data/sample_inspections/`.

## 13. Testing
```powershell
python -m pytest tests -q
```
Covers database constraints and seed, document extraction, output validation, the live path with a **mocked** provider (retry, timeouts,
HTTP errors), feedback storage and retrieval, proof that stored feedback changes the next evaluation, inspection statistics and upload
validation, recurrence detection including false-positive guards, benchmark scoring logic (with fake evaluators), and headless UI runs of
all five pages plus the end-to-end demo workflow. Last local run before upload: 66 passed.

## 14. Known limitations
- Live Gemini/OpenRouter calls are untested against the real services; model names are configurable.
- Demonstration mode analyses only the bundled sample reports (matched by text) and adapts only a few findings to feedback.
- The benchmark needs a live key; no detection rate has been measured.
- Feedback retrieval is lexical (TF-IDF style), not embedding-based, so loosely related items can be retrieved (shown as "retrieved, not cited").
- Scanned (image-only) PDFs are not OCR'd; inspection upload accepts CSV only.
- The z-test is an approximation for lot-sized samples, hence the volume guards.
- Only the Dashboard was checked in a real browser; other pages were exercised by headless Streamlit tests.
- All data is synthetic and there is no SAP connectivity.

Internal identifiers (`qm8d.sqlite`, `QM8D_DB_PATH`) keep their original short name so existing setups keep working.
