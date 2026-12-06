"""CLI replay command for M13 AgenticOps (Guide Section 7)."""

from __future__ import annotations

import argparse
import json

from .ops import AgenticOpsStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay a recorded run from traces/<run_id>.jsonl")
    parser.add_argument("run_id", help="Run ID to replay")
    args = parser.parse_args()
    store = AgenticOpsStore()
    result = store.replay_run(args.run_id)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
