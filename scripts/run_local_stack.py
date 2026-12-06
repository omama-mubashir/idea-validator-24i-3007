"""Launch all 13 backend services + UI locally (non-Docker fallback runner for development)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

SERVICES: list[tuple[str, str, int]] = [
    ("profile", "services.profile.src.main:app", 8102),
    ("tools", "services.tools.src.main:app", 8105),
    ("scouts", "services.scouts.src.main:app", 8104),
    ("kb", "services.kb.src.main:app", 8106),
    ("analyst", "services.analyst.src.main:app", 8107),
    ("ideation", "services.ideation.src.main:app", 8108),
    ("scorer", "services.scorer.src.main:app", 8110),
    ("validators", "services.validators.src.main:app", 8109),
    ("verdict", "services.verdict.src.main:app", 8111),
    ("critic", "services.critic.src.main:app", 8112),
    ("agentops", "services.agentops.src.main:app", 8113),
    ("orchestrator", "services.orchestrator.src.main:app", 8103),
    ("gateway", "services.gateway.src.main:app", 8000),
]


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root)
    env["PROFILE_SERVICE_URL"] = "http://127.0.0.1:8102"
    env["ORCHESTRATOR_URL"] = "http://127.0.0.1:8103"
    env["SCOUTS_URL"] = "http://127.0.0.1:8104"
    env["TOOLS_URL"] = "http://127.0.0.1:8105"
    env["KB_URL"] = "http://127.0.0.1:8106"
    env["ANALYST_URL"] = "http://127.0.0.1:8107"
    env["IDEATION_URL"] = "http://127.0.0.1:8108"
    env["VALIDATORS_URL"] = "http://127.0.0.1:8109"
    env["SCORER_URL"] = "http://127.0.0.1:8110"
    env["VERDICT_URL"] = "http://127.0.0.1:8111"
    env["CRITIC_URL"] = "http://127.0.0.1:8112"
    env["AGENTOPS_URL"] = "http://127.0.0.1:8113"
    env["DATABASE_URL"] = ""  # SQLite fallback for non-Docker local run
    env["REDIS_URL"] = ""
    env["QDRANT_URL"] = ""

    procs: list[subprocess.Popen[bytes]] = []
    for name, app_path, port in SERVICES:
        p = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", app_path, "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
            cwd=str(root),
            env=env,
        )
        procs.append(p)
        print(f"Started {name} on 127.0.0.1:{port} (pid={p.pid})")

    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    ui_proc = subprocess.Popen(
        [npm_cmd, "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173"],
        cwd=str(root / "services" / "ui"),
        env=env,
    )
    procs.append(ui_proc)
    print(f"Started UI dev server on http://127.0.0.1:5173 (pid={ui_proc.pid})")

    time.sleep(5)
    for name, _, port in SERVICES:
        try:
            r1 = httpx.get(f"http://127.0.0.1:{port}/health", timeout=5.0)
            r2 = httpx.get(f"http://127.0.0.1:{port}/ready", timeout=5.0)
            print(f"CHECK {name} :{port} -> /health={r1.status_code}, /ready={r2.status_code}")
        except Exception as exc:
            print(f"CHECK {name} :{port} FAILED: {exc}")

    print("ALL SERVICES READY. UI at http://127.0.0.1:5173", flush=True)

    def _shutdown(*_: object) -> None:
        for p in procs:
            p.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    try:
        while True:
            time.sleep(2)
    except KeyboardInterrupt:
        _shutdown()


if __name__ == "__main__":
    main()
