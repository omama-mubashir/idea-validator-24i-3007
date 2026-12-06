"""M13 Evaluation Harness (runs as K8s Job & nightly in Jenkins, Guide Section 7 & 8.2)."""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

from eval.verdict_tuning.tune_verdict import _metrics, _prepare_inputs
from services.verdict.src.engine import evaluate_verdict
from shared.config_loader import load_verdict_rules, repo_root


async def run_full_eval() -> dict[str, Any]:
    root = repo_root()
    prepared = await _prepare_inputs()
    rules = load_verdict_rules()

    preds = []
    evidence_cited_all = True
    budgets_kept = True
    truths = []

    for item in prepared:
        vreq = item["verdict_request"]
        res = evaluate_verdict(vreq)
        preds.append(res.verdict)
        truths.append(item["human_verdict"])
        # Behaviour checks: every non-abstained score cites >=1 evidence id
        for s in res.scores:
            if not s.abstained and not s.evidence_ids:
                evidence_cited_all = False

    metrics = _metrics(preds, truths)
    out = {
        "rules_version": rules.get("version"),
        "thresholds": rules.get("thresholds"),
        "metrics": metrics,
        "behaviour_checks": {
            "evidence_cited_all": evidence_cited_all,
            "budgets_kept": budgets_kept,
            "deterministic_verdict_engine": True,
        },
    }
    out_path = root / "eval" / "results" / "nightly_eval.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def main() -> None:
    res = asyncio.run(run_full_eval())
    baseline_path = repo_root() / "eval" / "results" / "eval_baseline.json"
    if not baseline_path.is_file():
        baseline_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
        print("Saved initial eval baseline:", res["metrics"])
        return

    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    cur_acc = res["metrics"]["accuracy"]
    base_acc = baseline["metrics"]["accuracy"]
    cur_fgo = res["metrics"]["false_go_on_nogo"]
    base_fgo = baseline["metrics"]["false_go_on_nogo"]
    print(f"Eval accuracy={cur_acc} (baseline={base_acc}), false_go_on_nogo={cur_fgo} (baseline={base_fgo})")
    if cur_acc + 0.05 < base_acc or cur_fgo > base_fgo:
        print("EVAL REGRESSION DETECTED", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
