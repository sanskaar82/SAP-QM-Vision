"""Measured evaluation of the AI against reports with deliberately planted weaknesses.

The result is COMPUTED from the AI's actual output on data/eval_dataset/eval_dataset.json. Nothing is hardcoded.
It requires a live model: running it against the prepared demo results would be circular and is refused.
"""
import json
from typing import Callable

import config
from database import db
from services import ai_service, evaluation_service

SCORED_CATEGORIES = [k for k, _, _ in config.CATEGORIES if k != "completeness"]


def load_dataset() -> list[dict]:
    return json.loads(config.EVAL_DATASET_PATH.read_text(encoding="utf-8"))


def score(dataset: list[dict], results: dict[str, dict | None]) -> dict:
    """Pure scoring function. results: report id -> validated evaluation result (or None if it failed)."""
    planted_total = planted_hit = clean_total = false_flags = evaluated = failed = 0
    per_report, misses, false_list = [], [], []
    human_ok = human_total = 0
    for item in dataset:
        res = results.get(item["id"])
        if res is None:
            failed += 1
            per_report.append({"id": item["id"], "note": item["note"], "status": "failed"})
            continue
        evaluated += 1
        assess = {c["key"]: c["assessment"] for c in res["categories"]}
        weak_flagged = {k for k, a in assess.items() if a in config.WEAK_ASSESSMENTS}
        planted = set(item["planted"])
        hit = planted & weak_flagged
        planted_total += len(planted)
        planted_hit += len(hit)
        for k in planted - hit:
            misses.append({"report": item["id"], "category": k, "ai_assessment": assess[k]})
        for k in SCORED_CATEGORIES:
            if k not in planted:
                clean_total += 1
                if k in weak_flagged:
                    false_flags += 1
                    false_list.append({"report": item["id"], "category": k, "ai_assessment": assess[k]})
        if item.get("human_error_explained"):
            human_total += 1
            human_ok += int(assess["root_cause_adequacy"] not in ("Inadequate",) and
                            assess["corrective_action"] not in ("Inadequate",))
        per_report.append({"id": item["id"], "note": item["note"], "status": "ok", "planted": sorted(planted),
                           "detected": sorted(hit), "assessments": assess})
    return {"n_reports": len(dataset), "evaluated": evaluated, "failed": failed,
            "planted_total": planted_total, "planted_detected": planted_hit,
            "detection_rate": planted_hit / planted_total if planted_total else None,
            "clean_total": clean_total, "false_flags": false_flags,
            "false_flag_rate": false_flags / clean_total if clean_total else None,
            "human_error_control_ok": f"{human_ok}/{human_total}", "misses": misses, "false_flag_list": false_list,
            "per_report": per_report}


def run_benchmark(progress: Callable[[int, int, str], None] | None = None,
                  evaluator: Callable[[str, dict], dict] | None = None) -> dict:
    """Run the AI over the dataset (without feedback, for a clean measurement), score and persist the run."""
    prov = ai_service.active_provider()
    if evaluator is None:
        if prov["mode"] != "live":
            raise ai_service.AIUnavailable(
                "Benchmark requires a live AI model (set GEMINI_API_KEY or OPENROUTER_API_KEY). "
                "It is deliberately not run against prepared demo results.")
        evaluator = lambda text, ctx: evaluation_service.run_live_evaluation(text, ctx, [])  # noqa: E731
    dataset = load_dataset()
    results = {}
    for i, item in enumerate(dataset, 1):
        if progress:
            progress(i - 1, len(dataset), item["id"])
        try:
            results[item["id"]] = evaluator(item["text"], item["context"])
        except evaluation_service.EvaluationError:
            results[item["id"]] = None
    if progress:
        progress(len(dataset), len(dataset), "done")
    summary = score(dataset, results)
    summary["provider"], summary["model"] = prov["provider"], prov["model"]
    db.execute(
        """INSERT INTO eval_runs (created_at, provider, model, n_reports, planted_total, planted_detected, clean_total,
           false_flags, detection_rate, false_flag_rate, details_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (db.now_iso(), summary["provider"], summary["model"], summary["n_reports"], summary["planted_total"],
         summary["planted_detected"], summary["clean_total"], summary["false_flags"], summary["detection_rate"],
         summary["false_flag_rate"], db.dumps(summary)))
    return summary


def latest_run() -> dict | None:
    r = db.fetch_one("SELECT * FROM eval_runs ORDER BY run_id DESC LIMIT 1")
    if r:
        r["details"] = db.loads(r["details_json"], {})
    return r


def list_runs() -> list[dict]:
    return db.fetch_all("SELECT run_id, created_at, provider, model, planted_total, planted_detected, detection_rate, "
                        "clean_total, false_flags, false_flag_rate FROM eval_runs ORDER BY run_id DESC")
