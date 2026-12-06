"""Validation tests for M10t fine-tuning dataset and comparison pipeline."""

from __future__ import annotations

import json
from pathlib import Path

from shared.config_loader import repo_root


def test_finetune_dataset_constraints() -> None:
    root = repo_root()
    data_dir = root / "jobs" / "finetune" / "data"
    all_rows = [
        json.loads(line)
        for line in (data_dir / "finetune_dataset.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    train_rows = [
        json.loads(line)
        for line in (data_dir / "train.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    test_rows = [
        json.loads(line)
        for line in (data_dir / "test.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    assert len(all_rows) >= 300
    assert sum(1 for r in test_rows if r.get("hand_checked")) >= 60

    train_ideas = {r["idea_id"] for r in train_rows}
    test_ideas = {r["idea_id"] for r in test_rows}
    assert train_ideas.isdisjoint(test_ideas), "Train/test leakage across idea_id!"

    dims = {r["dimension"] for r in all_rows}
    assert dims == {"demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"}

    # Verify ChatML format & valid assistant JSON
    for r in all_rows:
        assert len(r["messages"]) == 3
        parsed = json.loads(r["messages"][2]["content"])
        assert 0.0 <= float(parsed["score"]) <= 5.0
        assert 0.0 <= float(parsed["confidence"]) <= 1.0
        assert isinstance(parsed["evidence_ids"], list)
        assert Path(data_dir / "dataset_summary.json").is_file()
