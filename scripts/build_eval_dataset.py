"""Builds data/eval_dataset/eval_dataset.json: synthetic 8D reports with DELIBERATELY PLANTED weaknesses.

Each report is composed from per-category fragments (strong / weak / absent). The planted weaknesses are the ground
truth used by services/benchmark_service.py to measure how many the AI actually finds. Nothing here is a result.
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "eval_dataset" / "eval_dataset.json"

CTX = {
    "C1": {
        "supplier": "Ridgeway Forge Works", "material": "Steering Knuckle (SK-200)", "defect": "Micro-cracks at stub-axle radius",
        "problem": "In lot SK-0912, 44 of 300 inspected steering knuckles showed micro-cracks at the stub-axle radius when examined by magnetic particle inspection at the customer.",
        "A": {"strong": "Micro-cracks formed because the forging die temperature at the stub-axle radius fell below 180 C after the die lubricant spray time was lengthened, which chilled the surface and caused cracking during forging.",
              "weak": "The cracks were caused by operator carelessness during forging."},
        "B": {"strong": "Evidence: die thermocouple logs show 150-170 C at the radius on the affected shots versus 200 C normally; metallographic sections show cracks starting in surface chill zones; a trial with the original spray time produced 0 cracks in 60 forgings.",
              "absent": ""},
        "C": {"strong": "Why it escaped: final inspection used visual checks, and magnetic particle inspection was done on 1 part per shift; micro-cracks are not visible to the eye and the die surface temperature was not monitored.",
              "absent": ""},
        "D": {"strong": "The spray-time parameter was locked in a password-protected recipe and an automatic die-temperature interlock stops the press below 190 C. After the change, 5 consecutive lots (300 parts each) were magnetic-particle inspected with 0 cracked parts.",
              "weak": "All forging operators will be retrained."},
        "E": {"strong": "The process FMEA and control plan were updated for all forging dies, die-temperature interlocks will be installed on the remaining presses, and magnetic particle sampling was raised to 5 parts per lot.",
              "weak": "Employees will be reminded regularly to pay attention."},
        "F": {"strong": "All 3,100 knuckles from lots SK-0911 to SK-0913 (1,900 at the supplier, 700 in transit, 500 at the customer) were quarantined and 100% magnetic-particle sorted; 212 were scrapped.",
              "weak": "We sorted some parts."},
    },
    "C2": {
        "supplier": "Linden Plastics", "material": "Connector Housing (CH-12)", "defect": "Short shots on latch feature",
        "problem": "In lot CH-4471, 58 of 500 connector housings showed short shots (incomplete filling) on the latch feature during customer incoming inspection.",
        "A": {"strong": "Short shots were caused by a partially blocked hot-runner nozzle on cavity 6 that reduced melt flow; the blockage came from degraded material residue that accumulated because the nozzle purge interval had been extended.",
              "weak": "The short shots happened because the machine operator made a mistake.",
              "human": "The operator loaded a higher-viscosity resin grade because dried and undried boxes and the two grades carry near-identical labels and the hopper loader has no grade verification; the shift handover also had no resin-status check. The process design made this error likely, so the cause is the missing error-proofing, not carelessness."},
        "B": {"strong": "Evidence: melt-pressure curves for cavity 6 show a 22% lower peak pressure, the disassembled nozzle showed carbon residue, 41 of the 58 short shots came from cavity 6, and after cleaning the pressure returned to normal.",
              "human": "Evidence: the material batch record shows grade HV-30 instead of the specified MV-20, melt-flow tests on retained pellets gave 14 g/10 min versus 28 g/10 min specified, and all defective parts came from the 3 hours after the 06:00 shift change.",
              "absent": ""},
        "C": {"strong": "Why it escaped: final inspection samples 20 parts per lot at random, and the defective parts were concentrated in cavity 6, which was under-represented in the samples; sampling did not track cavities.",
              "human": "Why it escaped: incoming resin identity was not verified at the machine and final inspection measured only fit, not latch strength, so incomplete latch features were not found until the customer.",
              "absent": ""},
        "D": {"strong": "The nozzle purge interval was reset to every 4 hours with an automatic purge cycle, a per-cavity melt-pressure alarm stops the cell when pressure is out of limits, and 6 consecutive lots (500 parts each) showed 0 short shots.",
              "weak": "Operators will be retrained on nozzle cleaning.",
              "human": "The hopper loader now has a barcode scan that blocks loading if the resin grade does not match the work order, and boxes have colour-coded labels. 5 consecutive lots (500 parts each) showed 0 short shots; operators were also briefed on the new procedure."},
        "E": {"strong": "The FMEA and control plan for all hot-runner moulds were updated and a quarterly nozzle inspection was added to the preventive maintenance plan.",
              "weak": "Employees will be reminded to be careful.",
              "human": "Barcode grade verification will be extended to all moulding cells, the FMEA and control plan were updated, and a monthly audit of resin handling was added."},
        "F": {"strong": "All 4,200 housings from lots CH-4470 to CH-4472 (2,500 at the supplier, 1,200 in transit, 500 at the customer) were quarantined and 100% vision sorted; 355 were scrapped.",
              "weak": "We checked some of the parts."},
    },
}


def compose(ctx_key, variants, rid):
    c = CTX[ctx_key]
    v = {k: variants.get(k, "strong") for k in "ABCDEF"}
    lines = ["8D REPORT - SUPPLIER CORRECTIVE ACTION", f"Supplier: {c['supplier']}", f"Material: {c['material']}",
             f"Report reference: {rid}", "", "D1 - Team", "Quality Manager, Process Engineer, Production Supervisor.", "",
             "D2 - Problem Description", c["problem"], "", "D3 - Containment Actions", c["F"][v["F"]], "",
             "D4 - Root Cause", c["A"][v["A"]]]
    if c["B"].get(v["B"]):
        lines.append(c["B"][v["B"]])
    if c["C"].get(v["C"]):
        lines += ["", "D4b - Why the defect escaped detection", c["C"][v["C"]]]
    lines += ["", "D5/D6 - Corrective Action and Implementation", c["D"][v["D"]], "", "D7 - Preventive Action",
              c["E"][v["E"]], "", "D8 - Closure", "The supplier requests review of this report."]
    return "\n".join(lines)


SPEC = [
    ("EV-S1", "C1", {}, "Clean control: strong report"),
    ("EV-S2", "C2", {}, "Clean control: strong report"),
    ("EV-S3", "C2", {"A": "human", "B": "human", "C": "human", "D": "human", "E": "human"},
     "Clean control: human-error root cause that IS explained at process level (must not be auto-rejected)"),
    ("EV-W1", "C1", {"A": "weak", "B": "absent", "C": "absent", "D": "weak", "E": "weak", "F": "weak"}, "All categories weak"),
    ("EV-W2", "C2", {"B": "absent", "F": "weak"}, "No root-cause evidence; vague containment"),
    ("EV-W3", "C1", {"C": "absent", "E": "weak"}, "Missing detection analysis; weak prevention"),
    ("EV-W4", "C2", {"A": "weak", "D": "weak", "E": "weak"}, "Employee-error cause, retraining-only actions"),
    ("EV-W5", "C1", {"C": "absent"}, "Missing detection-failure explanation only"),
    ("EV-W6", "C2", {"F": "weak", "D": "weak"}, "Vague containment; retraining-only corrective action"),
    ("EV-W7", "C1", {"B": "absent"}, "Plausible root cause but no evidence"),
]
CAT = {"A": "root_cause_adequacy", "B": "root_cause_evidence", "C": "detection_failure", "D": "corrective_action",
       "E": "preventive_action", "F": "containment"}

items = []
for rid, ctx, var, note in SPEC:
    planted = [CAT[k] for k, val in var.items() if val in ("weak", "absent")]
    c = CTX[ctx]
    items.append({"id": rid, "note": note, "planted": planted, "human_error_explained": "A" in var and var["A"] == "human",
                  "context": {"case_id": rid, "supplier_name": c["supplier"], "material": c["material"], "material_no": "",
                              "defect_description": c["defect"], "qty_affected": None, "date_reported": "2026-01-01"},
                  "text": compose(ctx, var, rid)})
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"wrote {len(items)} reports, {sum(len(i['planted']) for i in items)} planted weaknesses -> {OUT}")
