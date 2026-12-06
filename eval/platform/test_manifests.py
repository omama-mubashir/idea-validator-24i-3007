"""Static & structural validation for M14 Dockerfiles, Compose, GitHub Actions, and K8s manifests."""

from __future__ import annotations

from pathlib import Path

import yaml

from shared.config_loader import repo_root


def test_dockerfiles_follow_guide_pattern() -> None:
    root = repo_root()
    dockerfiles = list((root / "services").glob("*/Dockerfile")) + list(
        (root / "jobs").glob("*/Dockerfile")
    )
    assert len(dockerfiles) >= 14
    for df in dockerfiles:
        txt = df.read_text(encoding="utf-8")
        assert "AS build" in txt, f"{df} must be multi-stage"
        assert "USER " in txt, f"{df} must run as non-root USER"
        assert ":latest" not in txt, f"{df} must not use :latest tag"


def test_k8s_manifests_valid_and_hardened() -> None:
    root = repo_root()
    k8s_files = sorted((root / "k8s").glob("*.yaml"))
    assert len(k8s_files) >= 8

    docs = []
    for kf in k8s_files:
        loaded = list(yaml.safe_load_all(kf.read_text(encoding="utf-8")))
        for d in loaded:
            if d:
                docs.append((kf.name, d))

    kinds = {d["kind"] for _, d in docs}
    assert {"Namespace", "ConfigMap", "Secret", "StatefulSet", "Deployment", "Service", "CronJob", "Job", "HorizontalPodAutoscaler", "NetworkPolicy", "Ingress"}.issubset(kinds)

    # Every workload in 04-deployments.yaml has probes, requests/limits, non-root, RollingUpdate maxUnavailable 0, pinned tag
    for fname, d in docs:
        if d["kind"] != "Namespace":
            assert d["metadata"]["namespace"] == "idea-validator", f"{fname} missing idea-validator namespace"
        if fname == "04-deployments.yaml" and d["kind"] == "Deployment":
            spec = d["spec"]
            assert spec["strategy"]["type"] == "RollingUpdate"
            assert spec["strategy"]["rollingUpdate"]["maxUnavailable"] == 0
            pod_spec = spec["template"]["spec"]
            assert pod_spec["securityContext"]["runAsNonRoot"] is True
            c = pod_spec["containers"][0]
            assert ":latest" not in c["image"]
            assert "livenessProbe" in c and "readinessProbe" in c
            assert "requests" in c["resources"] and "limits" in c["resources"]


def test_compose_and_workflow_valid_yaml() -> None:
    root = repo_root()
    compose = yaml.safe_load((root / "docker-compose.yml").read_text(encoding="utf-8"))
    assert "services" in compose
    assert len(compose["services"]) >= 14
    wf = yaml.safe_load((root / ".github" / "workflows" / "pr-checks.yml").read_text(encoding="utf-8"))
    assert "jobs" in wf
    assert len(wf["jobs"]) >= 4
