"""Generate architecture figure PNG and concise <=10-page PDF report in docs/REPORT.pdf."""

from __future__ import annotations

from pathlib import Path

import matplotlib.patches as patches
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def build_architecture_diagram(out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(11, 6.8), dpi=200)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 68)
    ax.axis("off")

    def box(x: float, y: float, w: float, h: float, title: str, sub: str, fc: str, ec: str = "#334155", ls: str = "-") -> None:
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.35,rounding_size=0.8",
            facecolor=fc, edgecolor=ec, linewidth=1.2, linestyle=ls,
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h * 0.64, title, ha="center", va="center", fontsize=7.5, fontweight="bold", color="#0f172a")
        ax.text(x + w / 2, y + h * 0.28, sub, ha="center", va="center", fontsize=6.0, color="#334155")

    def arrow(x1: float, y1: float, x2: float, y2: float, label: str = "", bi: bool = True, color: str = "#1e293b", ls: str = "-") -> None:
        style = "<->" if bi else "->"
        ax.annotate(
            "", xy=(x2, y2), xytext=(x1, y1),
            arrowprops=dict(arrowstyle=style, color=color, lw=1.1, linestyle=ls, shrinkA=1, shrinkB=1),
        )
        if label:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 1.0, label, ha="center", va="center", fontsize=5.8, color=color, style="italic")

    # Outer cluster dashed box
    cluster = patches.FancyBboxPatch(
        (16, 11), 81, 49, boxstyle="round,pad=0.4,rounding_size=1.0",
        facecolor="#f8fafc", edgecolor="#64748b", linewidth=1.2, linestyle="--",
    )
    ax.add_patch(cluster)
    ax.text(17.5, 58.6, "Kubernetes cluster (namespace: idea-validator)", fontsize=7.0, style="italic", color="#475569")

    # User
    box(40, 62, 22, 4.2, "User (student, browser)", "chat / progress stream", "#f1f5f9")
    box(40, 52.5, 22, 4.5, "M1 Web UI + API Gateway", "SPA, auth, rate limit, SSE", "#e0f2fe")
    arrow(51, 62, 51, 57, "HTTPS / SSE")

    # Row 2: M2, M3, M12, M11
    box(19, 43, 18, 5.5, "M2 Profile & Cache", "Postgres + Redis (versioned keys)", "#fef3c7")
    box(41, 43, 20, 5.5, "M3 Orchestrator", "Discover & Validate state machines", "#e0f2fe")
    box(64, 43, 15, 5.5, "M12 Critic", "claim check, injection rail", "#fee2e2")
    box(82, 43, 14, 5.5, "M11 Verdict Engine", "deterministic code (NO LLM)", "#ffedd5")

    arrow(51, 52.5, 51, 48.5)
    arrow(37, 45.7, 41, 45.7)
    arrow(61, 45.7, 64, 45.7)
    arrow(79, 45.7, 82, 45.7, "verdict")

    # Row 3: M8, M7, M9, M10
    box(19, 32, 21, 5.5, "M8 Idea Generator", "Ideator, Gap Analyst, Skeptic", "#e0e7ff")
    box(43, 32, 16, 5.5, "M7 Niche Analyst", "clusters, trends, gaps", "#fef9c3")
    box(62, 32, 17, 5.5, "M9 Validation Agents", "4 parallel rubric scorers", "#e0e7ff")
    box(82, 32, 14, 5.5, "M10 Scoring Model", "LoRA / calibrated fallback", "#dcfce7")

    arrow(45, 43, 31, 37.5)
    arrow(51, 43, 51, 37.5)
    arrow(57, 43, 69, 37.5)
    arrow(79, 34.7, 82, 34.7, "scores")
    arrow(89, 37.5, 89, 43, "", bi=False)

    # Row 4: M6 KB & M10t
    box(19, 23, 60, 5.0, "M6 Knowledge Base (RAG)", "Qdrant vector + BM25 hybrid + rerank | 1,702 real cards | citations", "#fef3c7")
    box(82, 23, 14, 5.0, "M10t Fine-tuning", "offline: 360 ex, QLoRA", "#dcfce7", ls="--")

    arrow(29.5, 32, 29.5, 28)
    arrow(51, 32, 51, 28)
    arrow(70.5, 32, 70.5, 28)
    arrow(89, 28, 89, 32, "model", bi=False)

    # Row 5: M5, M4, M6i + External
    box(2, 14, 12, 6.2, "External Sources", "HN, GitHub, Dev.to\n(official APIs)", "#f8fafc", ls="--")
    box(19, 14, 18, 5.5, "M5 Tool Layer", "allow-list, robots, sanitizer", "#f1f5f9")
    box(40, 14, 18, 5.5, "M4 Scout Agents", "scheduled & on-demand", "#e0f2fe")
    box(61, 14, 18, 5.5, "M6i Ingestion", "dedupe, chunk, embed", "#fef3c7")

    arrow(14, 17, 19, 17)
    arrow(37, 16.7, 40, 16.7)
    arrow(58, 16.7, 61, 16.7, "", bi=False)
    arrow(70, 19.5, 70, 23, "", bi=False)

    # Row 6: M13 AgenticOps + Green dotted telemetry lines
    box(19, 11.2, 77, 1.8, "", "", "#dcfce7")
    ax.text(57.5, 12.1, "M13 AgenticOps: JSONL traces, budgets, prompt/rubric registry, eval harness, replay, drift, /metrics",
            ha="center", va="center", fontsize=6.5, fontweight="bold", color="#14532d")

    # Green dotted telemetry spine
    ax.plot([17.5, 17.5], [12.1, 45.7], color="#16a34a", linestyle=":", linewidth=1.4)
    for ty in (45.7, 34.7, 25.5, 16.7):
        ax.annotate("", xy=(17.5, ty), xytext=(19, ty), arrowprops=dict(arrowstyle="->", color="#16a34a", lw=1.0, ls=":"))
    ax.annotate("", xy=(19, 12.1), xytext=(17.5, 12.1), arrowprops=dict(arrowstyle="->", color="#16a34a", lw=1.2, ls=":"))
    ax.text(17.1, 39.5, "telemetry", rotation=90, fontsize=5.8, color="#15803d", va="center", ha="right")

    # Right telemetry spine from M11 & M10
    ax.plot([96.5, 96.5], [12.1, 45.7], color="#16a34a", linestyle=":", linewidth=1.4)
    for ty in (45.7, 34.7):
        ax.annotate("", xy=(96.5, ty), xytext=(96, ty), arrowprops=dict(arrowstyle="->", color="#16a34a", lw=1.0, ls=":"))
    ax.annotate("", xy=(96, 12.1), xytext=(96.5, 12.1), arrowprops=dict(arrowstyle="->", color="#16a34a", lw=1.2, ls=":"))

    # Bottom Platform row: M14
    ax.text(9, 4.5, "Platform:", fontsize=7.0, fontweight="bold", color="#334155")
    box(16, 2.2, 17, 4.5, "M14 GitHub", "PRs, protected main", "#f1f5f9")
    box(36, 2.2, 18, 4.5, "M14 GH Actions", "lint, mypy, pytest, trivy", "#f1f5f9")
    box(57, 2.2, 18, 4.5, "M14 Jenkins", "deploy + nightly eval", "#f1f5f9")
    box(78, 2.2, 15, 4.5, "M14 Registry", "SHA-tagged images", "#f1f5f9")
    arrow(33, 4.4, 36, 4.4, "", bi=False)
    arrow(54, 4.4, 57, 4.4, "", bi=False)
    arrow(75, 4.4, 78, 4.4, "", bi=False)
    arrow(85.5, 6.7, 85.5, 11.0, "deploy", bi=False)

    plt.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def build_pdf(pdf_path: Path, fig_path: Path) -> None:
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], fontSize=22, leading=26, spaceAfter=10, textColor=colors.HexColor("#0f172a"))
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=13, leading=16, spaceBefore=10, spaceAfter=5, textColor=colors.HexColor("#0369a1"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=10.5, leading=13, spaceBefore=6, spaceAfter=3, textColor=colors.HexColor("#1e293b"))
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9.0, leading=12.5, spaceAfter=4)
    small = ParagraphStyle("Small", parent=styles["Normal"], fontSize=8.0, leading=10.5, spaceAfter=3)

    cell_hdr = ParagraphStyle("CellHdr", parent=styles["Normal"], fontSize=7.8, leading=10, textColor=colors.white, fontName="Helvetica-Bold")
    cell_txt = ParagraphStyle("CellTxt", parent=styles["Normal"], fontSize=7.6, leading=10, textColor=colors.HexColor("#0f172a"))

    def tbl(data: list[list[str]], col_widths: list[float]) -> Table:
        wrapped = []
        for r_idx, row in enumerate(data):
            st = cell_hdr if r_idx == 0 else cell_txt
            wrapped.append([Paragraph(str(c), st) for c in row])
        t = Table(wrapped, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return t

    story = []

    # Page 1: Title Page
    story.append(Spacer(1, 3.2 * cm))
    story.append(Paragraph("CS4032 Software Construction and Development", h2))
    story.append(Paragraph("National University of Computer and Emerging Sciences (FAST-NUCES)<br/>Department of Software Engineering", small))
    story.append(Spacer(1, 1.4 * cm))
    story.append(Paragraph("Idea Generator with Go / No-Go", title_style))
    story.append(Paragraph("An Interactive Multi-Agent System Built and Deployed End-to-End", h2))
    story.append(Spacer(1, 1.5 * cm))
    story.append(tbl([
        ["Deliverable Metadata", "Details"],
        ["Student Name", "Omama Mubashir"],
        ["Roll Number", "24I-3007"],
        ["Section", "A"],
        ["Project Mode", "Solo Adaptation (all modules M1–M14, 11 PRs, 2-pass self-labelled set)"],
        ["Date", "December 6, 2026"],
    ], [5.5 * cm, 11.5 * cm]))
    story.append(Spacer(1, 1.2 * cm))
    story.append(Paragraph(
        "<b>Abstract:</b> This project implements an end-to-end multi-agent decision-support platform that collects real developer/startup pain signals from Hacker News, GitHub, and Dev.to (1,702 unique cards), clusters them into niche time series (M7), proposes profile-fitted ideas via a bounded 3-round debate (M8+M12), scores ideas across six rubric-anchored dimensions (M9+M10), and computes deterministic, explainable verdicts (GO, PIVOT, NO-GO, INSUFFICIENT_EVIDENCE) strictly in code (M11), instrumented with AgenticOps tracing/replay (M13) and CI/CD + Kubernetes NetworkPolicy manifests (M14).",
        body,
    ))
    story.append(PageBreak())

    # Section 1 & 2
    story.append(Paragraph("1. Summary & Architecture Reconciliations", h1))
    story.append(Paragraph(
        "<b>Core Design Principle:</b> Language models never decide verdicts. M9+M10 produce rubric-anchored scores citing immutable KB evidence IDs, and M11 executes deterministic hard gates, weighted scoring, confidence gating, 14-run sensitivity, and minimal what-would-make-GO search.", body))
    story.append(Paragraph(
        "<b>Key Reconciliations vs. Specification Diagrams:</b> (1) <i>M1 Gateway Routing:</i> M1 serves as the single public entrance, forwarding auth/profile/history to M2 (matching Fig 2 Step 1 & Guide Sec 3) and Discover/Validate state machines to M3 (matching Fig 1). (2) <i>M11 Invocation:</i> M3 orchestrates Steps 1–8 sequentially, calling M9+M10, M7, M11, and M8+M12. (3) <i>BORDERLINE Output:</i> Returned as verdict='GO', stability='BORDERLINE' per Guide Sec 2.3 JSON. (4) <i>Solo Workflow & Offline Fallback:</i> Solo self-reviews with automated PR checks replace 2nd-member approval; M10 serves a calibrated offline fallback until Colab LoRA weights or LLM_API_KEY are supplied.", body))

    story.append(Paragraph("2. Modules (M1–M14) & System Architecture", h1))
    story.append(Image(str(fig_path), width=17.2 * cm, height=10.6 * cm))
    story.append(Spacer(1, 0.2 * cm))
    story.append(tbl([
        ["Module", "Path", "Key Implementation Details"],
        ["M1 Web UI + Gateway", "services/ui, gateway", "React+Vite SPA with runtime config.js (/api); FastAPI JWT auth, sliding-window rate limit, SSE"],
        ["M2 Profile & Cache", "services/profile", "Layered routes/services/repositories; Postgres SQL migrations; Redis keyed by profile+rubric ver"],
        ["M3 Orchestrator", "services/orchestrator", "Discover (max 3 debate rounds) & Validate state machines, U4 budget approval, U5 clarification"],
        ["M4 Scouts & M5 Tools", "services/scouts, tools", "HN, GitHub, Dev.to scouts; M5 sole internet exit: allow-list, robots.txt, rate limit, sanitizer"],
        ["M6 KB & M6i Ingest", "services/kb, jobs/ingestion", "1,702 real cards (3,552 chunks); hybrid BM25 + 256-d dense RRF + rerank; Qdrant sync"],
        ["M7 Niche Analyst", "services/analyst", "Niche clusters, monthly time series, trend slope (rising/flat/saturated), gap & feature extraction"],
        ["M8 Ideation & M9 Val.", "services/ideation, validators", "Ideator/Gap/Skeptic; 4 parallel M9 scorers enforcing KB evidence_id citation or abstaining"],
        ["M10 Scorer & M10t", "services/scorer, jobs/finetune", "Retry-once + logged fallback server; 360-example dataset, QLoRA script & Colab notebook"],
        ["M11 Verdict & M12 Critic", "services/verdict, critic", "Deterministic code verdict engine; M12 input injection rail, approval gate & claim verification"],
        ["M13 AgenticOps & M14", "services/agentops, k8s, CI", "JSONL traces, replay, drift, dashboard; GH Actions, Jenkinsfile, 15 Dockerfiles, K8s NetworkPolicy"],
    ], [3.5 * cm, 3.8 * cm, 9.9 * cm]))
    story.append(PageBreak())

    # Section 3: Verdict Design & Tuning
    story.append(Paragraph("3. Verdict Design, Worked Example & Tuning", h1))
    story.append(Paragraph(
        "<b>Hard Gates (Figure 4 order):</b> (1) Evidence >=3 sources on >=2 platforms and 0 abstained dimensions -> INSUFFICIENT_EVIDENCE; (2) Feasibility estimated_hours <= available_hours -> NO-GO; (3) Risk legal/safety blocker -> NO-GO; (4) Duplicate same-user clone unless differentiation >=3.0 -> NO-GO. Confidence = 0.7*mean_dim_conf + 0.3*min(1, sources/5) (<0.5 -> INSUFFICIENT_EVIDENCE). Sensitivity runs 14 perturbations (+/-20% weights redistributed proportionally + +/-1.0 on least confident dimension).", body))
    story.append(Paragraph(
        "<b>Worked Example Verification (Sec 5.4):</b> Portfolio (15/15/15/25/10/20) with scores 3.5/2.0/3.0/4.0/3.5/4.5 gives <b>70.5 GO</b>; -20% Feasibility weight drops to <b>69.87 (~69.9) PIVOT</b> (<b>BORDERLINE</b>); What-If raises Competition 2.0->3.0 to <b>73.5</b> (69.87-><b>73.07</b> under same shift = <b>STABLE GO</b>). Verified via pytest.", body))
    story.append(Paragraph("<b>Verdict Tuning (20-Idea Solo Labelled Set, 2-Pass Agreement 95%):</b>", h2))
    story.append(tbl([
        ["Metric", "Before (T_go=70.0, T_no=50.0, floor=1.5)", "After (T_go=74.0, T_no=46.0, floor=1.5)"],
        ["Agreement Accuracy", "85.0% (17 / 20)", "90.0% (18 / 20)"],
        ["False-GO on Human NO-GO", "0", "0"],
        ["False-GO Total (PIVOT -> GO)", "3", "1 (reduced 67%)"],
        ["Confusion Matrix [GO, PIVOT, NO-GO, INSUFF]", "GO:[5,0,0,0] PIV:[3,3,0,0] NO:[0,0,5,0] INS:[0,0,0,4]", "GO:[4,1,0,0] PIV:[1,5,0,0] NO:[0,0,5,0] INS:[0,0,0,4]"],
    ], [6.2 * cm, 5.5 * cm, 5.5 * cm]))
    story.append(Spacer(1, 0.3 * cm))

    # Section 4: Knowledge Base
    story.append(Paragraph("4. Knowledge Base & Retrieval Evaluation", h1))
    story.append(Paragraph(
        "Live ingestion via M4 Scouts -> M5 Tool Layer collected <b>1,702 unique real IdeaCards</b> (0 errors): <b>831 Hacker News</b> (Firebase + Algolia), <b>449 Dev.to</b>, and <b>422 GitHub</b> repos, chunked into <b>3,552</b> evidence records with immutable card_id. Re-running ingestion produces 0 duplicates. Measured on 22 hand-written queries (eval/results/retrieval_ablation.json):", body))
    story.append(tbl([
        ["Retrieval Mode", "Recall@5", "MRR@10", "Avg Latency (ms)"],
        ["Dense Vector Only (256-d hashing)", "1.0000", "0.9318", "4.02"],
        ["BM25 Lexical Only", "1.0000", "0.9773", "3.45"],
        ["Hybrid (BM25 + Dense RRF + Exact Rerank)", "1.0000", "0.9773", "14.78"],
    ], [7.5 * cm, 3.2 * cm, 3.2 * cm, 3.3 * cm]))
    story.append(Spacer(1, 0.3 * cm))

    # Section 5: Fine-Tuning
    story.append(Paragraph("5. Fine-Tuning Pipeline (M10t)", h1))
    story.append(Paragraph(
        "Built a 360-example ChatML dataset (60 KB ideas x 6 dimensions, all levels 0..5) split strictly by idea_id into 288 train and 72 hand-checked test examples (0 overlap with labelled_set.json). Configured QLoRA 4-bit NF4 on Qwen/Qwen2.5-1.5B-Instruct (r=16, alpha=32, lr=2e-4, 3 epochs) in jobs/finetune/train_lora.py and colab_finetune.ipynb.", body))
    story.append(tbl([
        ["Model", "Status", "MAE", "Within 1pt", "Valid JSON", "Real EIDs", "Latency", "Cost"],
        ["Naive Midpoint Baseline", "Executed", "1.528", "0.417", "1.000", "1.000", "0.001 ms", "$0.00"],
        ["M10 Calibrated Fallback", "Executed", "1.193", "0.528", "1.000", "1.000", "0.020 ms", "$0.00"],
        ["Base Qwen2.5-1.5B-Instruct", "NOT_RUN (Colab pending)", "—", "—", "—", "—", "—", "—"],
        ["Fine-Tuned LoRA Qwen2.5-1.5B", "NOT_RUN (Colab pending)", "—", "—", "—", "—", "—", "—"],
        ["Hosted LLM (gpt-4o-mini)", "NOT_RUN (no LLM_API_KEY)", "—", "—", "—", "—", "—", "—"],
    ], [4.0 * cm, 3.6 * cm, 1.3 * cm, 1.6 * cm, 1.6 * cm, 1.6 * cm, 1.8 * cm, 1.7 * cm]))
    story.append(Paragraph(
        "<b>Where Fine-Tuning Did Not Help:</b> On euphemized ToS risks (e.g., 'automated export of portals lacking an API'), a 1.5B single-dimension scorer misses implicit organizational ToS violations without explicit keywords. M9 deterministic patterns, M12 Guardrails, and M11's Risk Gate remain essential.", body))
    story.append(PageBreak())

    # Section 6, 7, 8
    story.append(Paragraph("6. AgenticOps & Live End-to-End Verification (M13)", h1))
    story.append(Paragraph(
        "M13 captures per-step JSONL traces (traces/*.jsonl), enforces token/page/step/cost budgets, hosts a prompt/rubric registry (12 versioned files), computes KB drift reports, and serves /metrics + HTML dashboard. All 4 recorded behaviour tests pass (invalid scorer JSON retry+fallback, tool timeout graceful degradation, empty source -> INSUFFICIENT_EVIDENCE, poisoned page sanitized by M5 and flagged by M12).", body))
    story.append(Paragraph(
        "<b>Live 14-Service E2E Run (scripts/live_e2e_verify.py):</b> Verified all 13 Python microservices + Vite UI (:5173) live: Register -> Profile v2 -> Deep-search approval pause -> Validate (77.3 STABLE GO) -> Challenge (75.8 v2) -> What-If (79.4 v3) -> Clarifying question (350h -> NO-GO) -> History/Compare -> Discover (2 ranked ideas) -> M13 Dashboard (5 runs, 65 events, avg $0.0032/run, 17-step deterministic replay).", body))

    story.append(Paragraph("7. Platform, CI/CD & Kubernetes Design (M14)", h1))
    story.append(tbl([
        ["Platform Component", "Implemented Artifacts & Verification Status"],
        ["Git & PR Checks", "11 PRs merged to main (PR #9 resolved deliberate merge conflict on config/verdict_rules.yaml). .github/workflows/pr-checks.yml runs ruff, mypy, pytest (37 tests), retrieval gate, UI Vitest (4 tests), kubeconform, and SHA-tagged Docker + Trivy scans."],
        ["Jenkins CD & Eval", "Jenkinsfile builds & tags by 7-char GIT_COMMIT SHA, pushes, deploys to idea-validator, runs smoke_test.sh, and runs nightly TimerTrigger evaluation-job compared against eval_baseline.json."],
        ["Kubernetes Manifests", "k8s/00–08 deploy 14 stateless Deployments (RollingUpdate maxUnavailable=0, non-root, liveness/readiness probes, pinned v1.0.0 tags), Postgres & Qdrant PVCs, Redis, Gateway HPA, 3 CronJobs, 2 Jobs, Ingress, and 5 NetworkPolicies (default-deny egress, DNS, internal, ui->gateway only, internet egress ONLY for app: tool-layer)."],
        ["Requests/Limits & Gap", "Baseline requests (50m–150m CPU, 64Mi–256Mi RAM) sized from FastAPI/Qdrant footprints. Live Docker builds, Trivy scans, and kind+Calico cluster tests (kubectl top, rollout undo, NetworkPolicy exec) were not executed locally because Docker daemon & kind were unavailable (commands in docs/MANUAL_STEPS.md)."],
    ], [4.0 * cm, 13.2 * cm]))

    story.append(Paragraph("8. Known Limits & Next Steps", h1))
    story.append(Paragraph(
        "1. <b>Pending External Infra Steps (docs/MANUAL_STEPS.md):</b> Start Docker Desktop + kind/Calico to run Trivy, capture live kubectl top metrics, rollout/rollback, and NetworkPolicy verification; push to GitHub/Jenkins and capture UI screenshots in Chrome.<br/>"
        "2. <b>Model & Embedding Upgrades:</b> Run jobs/finetune/colab_finetune.ipynb on a free Colab T4 GPU to evaluate real LoRA weights against the 72 hand-checked test rows; upgrade 256-d hashing embeddings to bge-small-en-v1.5 ONNX.<br/>"
        "3. <b>Solo Label Set:</b> Expanding the 20-idea tuning set with independent second-reviewer annotations will reduce single-annotator bias.", body))

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title="CS4032 Semester Project Report - Omama Mubashir (24I-3007)",
        author="Omama Mubashir (24I-3007, Section A)",
    )
    doc.build(story)


if __name__ == "__main__":
    docs = Path("docs")
    fig = docs / "architecture_figure.png"
    pdf = docs / "REPORT.pdf"
    build_architecture_diagram(fig)
    build_pdf(pdf, fig)
    print(f"Built {fig} and {pdf}")
