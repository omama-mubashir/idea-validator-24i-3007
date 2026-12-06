"""Export Pydantic schemas to JSON Schema files in shared/json_schemas/."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from shared.schemas import (
    CheckRequest,
    CheckResponse,
    DimensionScore,
    EvidenceItem,
    FetchRequest,
    FetchResponse,
    IdeaCard,
    ScoreRequest,
    SearchRequest,
    SearchResponse,
    StudentProfile,
    TraceRecord,
    VerdictRequest,
    VerdictResult,
    WhatIfRequest,
)


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "json_schemas"
    out_dir.mkdir(parents=True, exist_ok=True)
    models: dict[str, type[BaseModel]] = {
        "idea_card": IdeaCard,
        "student_profile": StudentProfile,
        "evidence_item": EvidenceItem,
        "dimension_score": DimensionScore,
        "verdict_request": VerdictRequest,
        "whatif_request": WhatIfRequest,
        "verdict_result": VerdictResult,
        "trace_record": TraceRecord,
        "fetch_request": FetchRequest,
        "fetch_response": FetchResponse,
        "search_request": SearchRequest,
        "search_response": SearchResponse,
        "score_request": ScoreRequest,
        "check_request": CheckRequest,
        "check_response": CheckResponse,
    }
    for name, cls in models.items():
        target = out_dir / f"{name}.schema.json"
        target.write_text(json.dumps(cls.model_json_schema(), indent=2), encoding="utf-8")
    print(f"Exported {len(models)} JSON schemas to {out_dir}")


if __name__ == "__main__":
    main()
