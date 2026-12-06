"""DEMONSTRATION MODE: prepared evaluation results for the bundled sample 8D reports.

These are NOT live AI output. They exist so the workflow can be demonstrated offline / without an API key.
The app labels every evaluation created from this module as 'Demonstration mode (prepared sample results)'.

What is real in demo mode: document upload/extraction, SQLite storage, feedback capture and feedback RETRIEVAL.
What is prepared: the wording and ratings of the findings, plus a small set of rules that adapt specific findings
when relevant engineer feedback was retrieved (so the feedback loop can be shown without a live model).
"""
import copy
import difflib

import config
from services import document_service

SAMPLE_FILES = {
    "R1": "QM-2026-001_ABC_8D.txt",
    "R2": "QM-2026-003_DELTA_8D.txt",
    "R3": "QM-2026-004_SIGMA_8D.txt",
    "R4": "QM-2026-005_HELIX_8D.txt",
    "R5": "QM-2025-014_ABC_8D.txt",
    "R6": "QM-2025-021_NORDIC_8D.txt",
}


class DemoUnavailable(Exception):
    pass


def _c(key, assessment, explanation, evidence, wtype, weakness, rec):
    return {"key": key, "name": config.CATEGORY_NAME[key], "assessment": assessment, "explanation": explanation,
            "evidence": list(evidence), "weakness_type": wtype, "weakness": weakness, "recommendation": rec,
            "applied_feedback_ids": [], "feedback_influence": None}


PREPARED = {
    # ---------------------------------------------------------------- R1: weak report (demo case QM-2026-001)
    "R1": {
        "categories": [
            _c("root_cause_adequacy", "Needs Improvement",
               "The supplier attributes the defect to employee negligence but does not explain the underlying "
               "manufacturing conditions that allowed surface cracks to form after forging. The report names no process "
               "step, handling condition, tooling or temperature mechanism that links 'handling' to cracking, and does not "
               "say why the operator was able to make the mistake.",
               ["The defect occurred because an employee made a mistake during manufacturing.",
                "The operator on the night shift was negligent and did not handle the parts correctly after forging."],
               "confirmed_weakness",
               "Root cause stops at individual behaviour; no systemic or process-level cause is established.",
               "Provide a structured analysis (e.g. 5-Why / Ishikawa) that explains the physical crack mechanism and why the "
               "process allowed the error (instructions, fixtures, shift conditions, controls)."),
            _c("root_cause_evidence", "Inadequate",
               "No data, measurements, metallurgical analysis, photographs or process records are cited to support the "
               "stated cause. The report does not say how the night-shift handling was linked to the 38 cracked housings.",
               [], "missing_information",
               "The root cause is asserted without any supporting evidence in the document.",
               "Supply evidence such as crack metallography, shift-wise defect distribution, process parameter records or "
               "handling observations."),
            _c("detection_failure", "Insufficient Information",
               "The report does not explain why the supplier's own inspection or process controls did not detect the surface "
               "cracks before shipment; the defect was found by the customer.",
               ["The defect was reported by the customer's inspection team."], "missing_information",
               "No escape analysis: it is unknown which inspection step failed or whether one exists for surface cracks.",
               "Explain the existing final inspection method, sampling plan and why it missed the cracks, and what will change."),
            _c("corrective_action", "Inadequate",
               "Employee retraining and a reminder notice are the only corrective actions. They do not address a "
               "manufacturing-process failure, introduce a process-level control, or include any evidence of verified "
               "effectiveness. Retraining alone may not prevent recurrence.",
               ["All operators will receive additional training on correct handling of forged components.",
                "A reminder notice has been placed in the production area."],
               "confirmed_weakness",
               "Actions target people, not the process condition that allowed the defect; effectiveness is not demonstrated.",
               "Define process-level controls (e.g. handling fixtures, error-proofing, in-process crack inspection) and an "
               "effectiveness check with defect-rate data."),
            _c("preventive_action", "Inadequate",
               "Monthly training sessions are a recurring awareness measure, not a systemic prevention. There is no "
               "control-plan, FMEA, or similar-process review.",
               ["Monthly employee training sessions will be conducted to maintain awareness of quality requirements."],
               "confirmed_weakness",
               "No systemic change to prevent the same defect on this or similar products.",
               "Update FMEA/control plan, extend learning to similar parts and add audit checks of the controlling step."),
            _c("containment", "Needs Improvement",
               "Stock was blocked and suspect parts returned, but no quantities, locations (supplier / in transit / customer), "
               "sorting method or sorting results are given. 'Informing production to be more careful' is not a containment "
               "action.",
               ["The remaining stock was blocked. Suspect parts were returned.",
                "We have informed production to be more careful."],
               "missing_information",
               "Affected stock cannot be quantified; it is unknown whether other lots from the same shift are affected.",
               "State quantities and locations of all suspect lots, the sorting method and the number of rejected parts."),
            _c("completeness", "Needs Improvement",
               "Sections D1-D8 are present, but D3 lacks quantities, D4 lacks evidence, D6 lists only a training date, and "
               "closure is proposed before any effectiveness verification.",
               ["We consider the issue resolved after training is completed."],
               "confirmed_weakness",
               "The report proposes closure without verification of effectiveness and omits owners and dates for most actions.",
               "Add action owners and dates, verification results and the effectiveness-review plan before closure."),
        ],
        "supplier_questions": [
            "What specific manufacturing-process failure resulted in the surface cracks?",
            "Why did the existing inspection process fail to detect these defects before shipment?",
            "What process-level controls have been introduced (not only training)?",
            "What evidence demonstrates that the corrective action is effective?",
            "Why was the night-shift operator able to handle the parts incorrectly, and are other shifts affected?",
            "How many parts are suspect, and where are they (supplier, in transit, customer)?",
        ],
        "overall": {"decision": "Request clarification",
                    "rationale": "Root-cause reasoning is attributed to individual behaviour without supporting evidence, the "
                                 "detection failure is not explained and the only actions are retraining and awareness. Request "
                                 "additional clarification before accepting the corrective-action report. The engineer "
                                 "retains the decision."},
    },
    # ---------------------------------------------------------------- R3: retraining-centred (Sigma)
    "R3": {
        "categories": [
            _c("root_cause_adequacy", "Needs Improvement",
               "The report identifies a specific trigger (line-speed adjustment after a material change) but stops at operator "
               "non-compliance with the work instruction. It does not explain why the speed could be set incorrectly, whether the "
               "instruction was clear, or why the process did not prevent or flag an out-of-range setting.",
               ["The operator did not follow the work instruction when adjusting the extrusion line speed after a material change.",
                "The operator failed to follow the instruction and the line speed was set too high."],
               "confirmed_weakness",
               "Human error is stated, but the process conditions that allowed it are not analysed.",
               "Explain why the setting was possible (set-point verification, interlocks, instruction clarity, setup aids)."),
            _c("root_cause_evidence", "Insufficient Information",
               "Measured heights are reported (14.6-15.2 mm) but no line-speed records, trial or analysis are cited to show that "
               "high line speed produces the oversize cross-section.",
               ["Measured values ranged from 14.6 mm to 15.2 mm."], "missing_information",
               "The link between line speed and cross-section height is asserted, not demonstrated in the report.",
               "Provide line-speed logs for the affected lot and a trial or data showing the speed/height relationship."),
            _c("detection_failure", "Insufficient Information",
               "The report does not explain how oversize profiles passed the supplier's in-process and final inspection before "
               "shipment, or what gauge-checking frequency applied on Line 3.",
               [], "missing_information",
               "No escape analysis for the 120 non-conforming profiles.",
               "Describe the inspection plan on Line 3, why it missed the defect, and any change to it."),
            _c("corrective_action", "Inadequate",
               "Retraining on the work instruction is the only corrective action. The report names no process-level control "
               "(e.g. speed interlock or set-point verification) and gives no evidence that the retraining is effective. Retraining "
               "alone may not address the process failure.",
               ["All operators on Extrusion Line 3 will be retrained on work instruction WI-EXT-07.",
                "Training attendance records will be maintained."],
               "confirmed_weakness",
               "Action is people-focused; no process control or effectiveness evidence.",
               "Add process-level controls and show effectiveness data on subsequent lots."),
            _c("preventive_action", "Inadequate",
               "An annual refresher is a recurring awareness measure and does not systemically prevent the failure.",
               ["Annual refresher training will be given to all extrusion operators."],
               "confirmed_weakness",
               "No systemic change (control plan/FMEA/other lines).",
               "Review other extrusion lines and add set-up verification to the control plan."),
            _c("containment", "Strong",
               "Quantities, sorting method and results are stated, and the replacement lot was released only after 100% sorting.",
               ["The remaining 680 pieces of lot DS-2603-A were quarantined at our plant and 100% sorted with a go/no-go gauge.",
                "62 additional non-conforming pieces were found and scrapped."],
               "needs_human_verification",
               "The report does not say whether other lots run after the same material change were checked.",
               "Confirm that adjacent lots on Line 3 were assessed."),
            _c("completeness", "Needs Improvement",
               "All D-sections are present and containment is well documented, but root-cause evidence and detection analysis are "
               "absent and closure is requested after training alone.",
               ["The supplier considers the case closed."], "confirmed_weakness",
               "Closure requested without effectiveness verification.",
               "Add root-cause evidence, detection analysis and an effectiveness check before closure."),
        ],
        "supplier_questions": [
            "Why was it possible to set the line speed incorrectly after a material change, and what stops that now?",
            "What line-speed records show the speed/height relationship for lot DS-2603-A?",
            "Why did the oversize profiles pass your own inspection before shipment?",
            "Beyond retraining, what process-level controls were introduced?",
            "What data demonstrate the corrective action is effective on subsequent lots?",
        ],
        "overall": {"decision": "Request clarification",
                    "rationale": "Containment is well documented, but the root cause stops at operator non-compliance and the corrective "
                                 "and preventive actions rely on training without process-level controls or effectiveness evidence. "
                                 "Request clarification. The engineer retains the decision."},
    },
    # ---------------------------------------------------------------- R2: strong report (Delta)
    "R2": {
        "categories": [
            _c("root_cause_adequacy", "Strong",
               "The report explains the physical mechanism (vacuum leakage plus a hot bolt boss slowing solidification) and "
               "traces it to specific equipment conditions rather than to individual error.",
               ["Gas porosity was caused by insufficient vacuum level during die filling.",
                "a partly blocked cooling channel increased the die temperature at the bolt boss"],
               "none", "", "No change needed."),
            _c("root_cause_evidence", "Strong",
               "Multiple independent data sources support the cause: vacuum logs, thermal imaging, a designed experiment that "
               "reproduced the defect, and cross-sections.",
               ["vacuum logs show levels of 120-180 mbar on the affected shots versus the 50 mbar set point",
                "porosity found in 9 of 10 trial parts"],
               "none", "", "Attach the underlying logs and DOE report to the case file."),
            _c("detection_failure", "Strong",
               "The report explains the escape: a 1-in-50 sampling X-ray plan was unlikely to catch clustered porosity and the "
               "vacuum level had no alarm limit.",
               ["Final inspection used a sampling X-ray plan of 1 part in 50.",
                "The valve leak was not detected because vacuum level was recorded but had no alarm limit."],
               "none", "", "No change needed."),
            _c("corrective_action", "Strong",
               "Process-level controls (alarm with automatic shot-reject interlock, temperature monitoring) address the "
               "established cause, and effectiveness was verified on three consecutive 100% X-ray inspected lots.",
               ["A vacuum alarm with an automatic shot-reject interlock was installed at 100 mbar.",
                "Three consecutive production lots (600 parts each) were 100% X-ray inspected and showed 0 parts with porosity above the limit."],
               "none", "", "Review again after the planned 3-month effectiveness check."),
            _c("preventive_action", "Strong",
               "FMEA update, preventive-maintenance interval, sampling-plan change and horizontal roll-out to other dies are described.",
               ["The process FMEA for all vacuum die-casting dies was updated.",
                "the same alarm interlock will be rolled out to dies 1-3 and 5-6 by 2026-04-30"],
               "needs_human_verification",
               "Roll-out to the remaining dies is still open until 2026-04-30.",
               "Verify completion of the roll-out on the stated date."),
            _c("containment", "Strong",
               "All affected lots are quantified by location (supplier, in transit, customer) with sorting results and certified replacement lots.",
               ["All 6,200 brackets from lots EMB-2602-B and EMB-2602-C (3,800 at the supplier, 1,400 in transit, 1,000 at the customer) were quarantined."],
               "none", "", "No change needed."),
            _c("completeness", "Strong",
               "All D-sections are present, consistent, dated and include verification and a follow-up review.",
               ["Effectiveness will be reviewed again after 3 months."], "none", "", "No change needed."),
        ],
        "supplier_questions": [
            "Please confirm completion of the alarm-interlock roll-out to dies 1-3 and 5-6 by 2026-04-30.",
            "Please share the 3-month effectiveness review results when available.",
        ],
        "overall": {"decision": "Accept report",
                    "rationale": "Root cause is explained and evidenced, the escape is analysed, actions are process-level and effectiveness "
                                 "was verified. Only the roll-out to the remaining dies needs follow-up. The engineer retains the decision."},
    },
    # ---------------------------------------------------------------- R4: missing detection / thin containment (Helix)
    "R4": {
        "categories": [
            _c("root_cause_adequacy", "Strong",
               "The report ties the failure to a specific mechanism: a worn applicator anvil allowed crimp height to drift above limit.",
               ["The crimp height on applicator A-12 had drifted above the allowed range because the applicator anvil was worn."],
               "none", "", "No change needed."),
            _c("root_cause_evidence", "Strong",
               "Cross-sections, measured crimp height and pull-force values from failed samples support the cause (based on three samples).",
               ["the crimp height measured 1.12 mm against the specification of 1.00 +/- 0.05 mm",
                "Pull-force data of the failed samples ranged from 52 N to 74 N."],
               "needs_human_verification", "Evidence comes from three failed samples; sample selection is not described.",
               "Ask how the three samples were selected."),
            _c("detection_failure", "Insufficient Information",
               "The report does not explain why in-process crimp checks or end-of-line testing did not detect low pull-force "
               "terminals before shipment.",
               [], "missing_information",
               "No explanation of the detection failure or of the previous crimp monitoring.",
               "Describe the previous crimp-height check and pull-test frequency and why they missed the drift."),
            _c("corrective_action", "Needs Improvement",
               "Applicator replacement and a recurring crimp-height check address the cause, but there is no evidence that they were "
               "effective and no verification plan.",
               ["Applicator A-12 was replaced with a new one and the anvil wear limit was added to the tooling checklist.",
                "Crimp height is now checked every two hours with a micrometer and recorded."],
               "missing_information",
               "No effectiveness data or verification plan is given.",
               "Provide pull-force and crimp-height results for production after the applicator change."),
            _c("preventive_action", "Needs Improvement",
               "Adding applicator wear inspection to weekly preventive maintenance is systemic, but it does not mention other applicators' "
               "current condition, FMEA or control-plan updates.",
               ["Applicator wear inspection will be added to the weekly preventive maintenance plan for all crimp presses."],
               "potential_risk", "Other worn applicators may still be in use.",
               "Confirm the current wear status of other applicators and update the control plan."),
            _c("containment", "Inadequate",
               "The only containment is a hold on one lot, with no quantities, locations, sorting method or results, and no check of other "
               "lots produced with applicator A-12.",
               ["Harnesses from lot WH-2602-F were put on hold."],
               "missing_information",
               "The extent of affected harnesses is unknown.",
               "Quantify held/shipped harnesses and check all lots produced with applicator A-12."),
            _c("completeness", "Needs Improvement",
               "Sections are present, but D3 is minimal, detection analysis is absent and no effectiveness verification is described.",
               ["The supplier requests closure of the 8D."], "confirmed_weakness",
               "Closure is requested without verification evidence.",
               "Add containment detail, detection analysis and verification data."),
        ],
        "supplier_questions": [
            "Why did the existing crimp checks and end-of-line tests not detect the low pull-force terminals?",
            "How many harnesses are affected and where are they (supplier, in transit, customer)?",
            "Were other lots made with applicator A-12 checked?",
            "What results show the corrective action is effective?",
        ],
        "overall": {"decision": "Request clarification",
                    "rationale": "The root cause is well explained and supported, but the detection failure and the scope of affected stock are "
                                 "missing and effectiveness is not shown. Request clarification. The engineer retains the decision."},
    },
    # ---------------------------------------------------------------- R5: earlier ABC case (quenchant drift)
    "R5": {
        "categories": [
            _c("root_cause_adequacy", "Strong",
               "The report identifies a mechanism: quenchant concentration drift increased cooling rate and caused thermal stress cracking.",
               ["The polymer quenchant concentration in the quench tank had drifted to 14% against a specification of 18-22%"],
               "none", "", "No change needed."),
            _c("root_cause_evidence", "Strong",
               "Concentration measurement and metallographic sections of three cracked parts support the cause.",
               ["Metallographic sections of three cracked parts showed cracks following quench-stress patterns."],
               "none", "", "No change needed."),
            _c("detection_failure", "Needs Improvement",
               "The report indicates that the concentration check frequency was inadequate (3 weeks) but does not explain why the final "
               "inspection did not detect cracked parts before shipment.",
               ["Concentration was last checked 3 weeks before the event."],
               "missing_information", "The outgoing inspection escape is not explained.",
               "Explain why outgoing inspection missed the cracks."),
            _c("corrective_action", "Needs Improvement",
               "Process-level controls (weekly refractometer checks with a control chart, re-validated furnace profile) address the cause; "
               "effectiveness is planned but not yet shown.",
               ["A weekly refractometer concentration check with a control chart was introduced and the furnace load profile was re-validated."],
               "needs_human_verification", "No effectiveness data yet.",
               "Monitor crack rates in the next lots and request results."),
            _c("preventive_action", "Strong",
               "The control plan and shift audit were updated with reaction limits.",
               ["The control plan was updated to include quenchant concentration with reaction limits."],
               "none", "", "No change needed."),
            _c("containment", "Strong",
               "Quantities, locations, sorting method and results are given.",
               ["All 4,000 housings from lots BA-2511-A and BA-2511-B were blocked (2,600 at the supplier, 1,400 at the customer)."],
               "none", "", "No change needed."),
            _c("completeness", "Needs Improvement",
               "All D-sections are present, but D1 lists roles rather than named individuals and D8 contains a monitoring commitment "
               "instead of verified results.",
               ["Quality Manager, Heat-Treatment Supervisor, Metallurgical Lab Technician, Forging Shop Lead."],
               "potential_risk", "No named team members in D1; effectiveness results pending.",
               "Request named team members and the post-implementation results."),
        ],
        "supplier_questions": [
            "Why did outgoing inspection not detect the cracked parts?",
            "Please provide crack rates for the next three lots.",
        ],
        "overall": {"decision": "Request clarification",
                    "rationale": "Strong root cause and containment. Outgoing-inspection escape and effectiveness results are still missing. "
                                 "The engineer retains the decision."},
    },
    # ---------------------------------------------------------------- R6: earlier Nordic case (die wear)
    "R6": {
        "categories": [
            _c("root_cause_adequacy", "Strong",
               "Die wear beyond the limit is tied to a system weakness (die life tracked by time, not pieces).",
               ["Die life was tracked by calendar time and not by pieces produced"], "none", "", "No change needed."),
            _c("root_cause_evidence", "Strong",
               "Die measurements and piece-count estimates support the cause.",
               ["Die measurements confirmed worn thread form."], "none", "", "No change needed."),
            _c("detection_failure", "Strong",
               "The report explains that the gauge check was done only at shift start.",
               ["The final gauge check was performed at the start of the shift only"], "none", "", "No change needed."),
            _c("corrective_action", "Needs Improvement",
               "Piece-counter stop and a 2-hourly gauge check are process-level controls; effectiveness results are promised, not shown.",
               ["Die life is now tracked by piece counter with an automatic stop at 240,000 pieces."],
               "needs_human_verification", "No effectiveness data yet.", "Request the next three lots' results."),
            _c("preventive_action", "Strong",
               "The control plan, die-change instruction and die inventory were updated.",
               ["The control plan and die-change work instruction were updated."], "none", "", "No change needed."),
            _c("containment", "Needs Improvement",
               "The blocked lot is quantified, but quantities for the sampled adjacent lots are not given.",
               ["Lot FB-2510-D (12,000 pieces) was blocked."], "missing_information",
               "Stock quantities for lots FB-2510-C and FB-2510-E are not stated.",
               "State quantities and sample sizes for the adjacent lots."),
            _c("completeness", "Strong",
               "All D-sections are present and consistent.",
               ["Results of the next three lots are to be provided to the customer."], "none", "", "No change needed."),
        ],
        "supplier_questions": ["Please state quantities and sample sizes for lots FB-2510-C and FB-2510-E."],
        "overall": {"decision": "Accept report",
                    "rationale": "Root cause, detection and preventive actions are well supported. Request the next three lots' results. "
                                 "The engineer retains the decision."},
    },
}


def _norm(t):
    return document_service.normalize(t)


def match_sample(report_text: str) -> str:
    """Return the sample key whose text matches the report (exact after normalisation, else >=90% similar)."""
    nt = _norm(report_text)
    best, best_ratio = None, 0.0
    for key, fname in SAMPLE_FILES.items():
        path = config.SAMPLE_REPORTS_DIR / fname
        if not path.exists():
            continue
        ns = _norm(path.read_text(encoding="utf-8"))
        if ns == nt:
            return key
        ratio = difflib.SequenceMatcher(None, ns, nt, autojunk=False).ratio() if abs(len(ns) - len(nt)) < 0.2 * len(ns) else 0
        if ratio > best_ratio:
            best, best_ratio = key, ratio
    if best and best_ratio >= 0.90:
        return best
    raise DemoUnavailable(
        "Demonstration mode only has prepared results for the bundled sample 8D reports. "
        "Configure GEMINI_API_KEY or OPENROUTER_API_KEY in .env to analyse other documents with a live AI model.")


def _quote(text, n=230):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _apply_feedback_rules(key: str, result: dict, retrieved: list[dict]) -> None:
    """Prepared adaptation rules: change specific findings when relevant retrieved feedback exists."""
    def pick(cat, needle):
        for fb in retrieved:
            blob = ((fb.get("comment") or "") + " " + (fb.get("edited_finding") or "")).lower()
            if fb["category_key"] == cat and fb["decision"] in ("EDIT", "REJECT") and needle in blob:
                return fb
        return None

    cats = {c["key"]: c for c in result["categories"]}
    if key in ("R1", "R3"):
        fb = pick("corrective_action", "train")
        if fb:
            c = cats["corrective_action"]
            note = (f"Engineer feedback #{fb['feedback_id']} (case {fb['case_id']}): “{_quote(fb['comment'] or fb['edited_finding'])}”. "
                    "Retraining was therefore not treated as inadequate by default; this evaluation checked whether it is supported by "
                    "process-level controls and effectiveness evidence.")
            if key == "R1":
                c["explanation"] = (note + " In this report neither is present: there is no process change, error-proofing or verification "
                                    "data besides training and a reminder notice, so the rating stays Inadequate on the evidence, not "
                                    "because training was proposed.")
                c["feedback_influence"] = ("Feedback changed the basis of the rating: retraining was assessed for process controls and "
                                           "effectiveness evidence (none found) rather than rejected automatically.")
            else:
                c["assessment"] = "Needs Improvement"
                c["explanation"] = (note + " Here the retraining is tied to a specific work instruction (WI-EXT-07) and completion is "
                                    "documented by an attendance sheet, but no process-level control (e.g. line-speed interlock or "
                                    "set-point verification) and no post-training defect data are given, so it is rated Needs Improvement "
                                    "instead of Inadequate.")
                c["weakness"] = "Retraining is documented but not supported by process-level controls or effectiveness evidence."
                c["recommendation"] = ("Ask for process-level controls and post-retraining defect data for subsequent lots; retraining "
                                       "can remain part of the action set.")
                c["feedback_influence"] = ("Per engineer feedback, retraining was weighed against documented implementation and missing "
                                           "process controls: rating moved from Inadequate to Needs Improvement.")
            c["applied_feedback_ids"] = [fb["feedback_id"]]
    if key == "R4":
        fb = pick("corrective_action", "effectiveness")
        if fb:
            c = cats["corrective_action"]
            c["explanation"] += (f" Engineer feedback #{fb['feedback_id']}: “{_quote(fb['comment'] or fb['edited_finding'])}” "
                                 "The weekly/2-hourly checks are an acceptable monitoring mechanism, so results are not demanded "
                                 "immediately; the gap is that no verification plan is stated.")
            c["recommendation"] = "Ask for a verification plan (what will be measured, for how many lots) rather than final results."
            c["feedback_influence"] = ("Earlier engineer guidance on effectiveness evidence changed the recommendation from "
                                       "'provide results' to 'provide a verification plan'.")
            c["applied_feedback_ids"] = [fb["feedback_id"]]


def demo_evaluation(report_text: str, retrieved: list[dict] | None = None) -> dict:
    key = match_sample(report_text)
    result = copy.deepcopy(PREPARED[key])
    norm_report = _norm(report_text)
    for c in result["categories"]:
        c["evidence"] = [{"quote": q, "verified": _norm(q).strip(' "\'.') in norm_report} for q in c["evidence"]]
    result["overall"].setdefault("applied_feedback_ids", [])
    result["overall"].setdefault("feedback_influence", None)
    _apply_feedback_rules(key, result, retrieved or [])
    result["sample_key"] = key
    return result
