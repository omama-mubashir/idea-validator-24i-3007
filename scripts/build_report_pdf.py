"""Generate architecture figure PNG and concise <=10-page PDF report in docs/REPORT.pdf."""

from __future__ import annotations

from pathlib import Path

import matplotlib.patches as patches
import matplotlib.pyplot as plt
from PIL import Image as PILImage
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
        ["Project Mode", "Solo Adaptation (all modules M1–M14, GitHub PRs #1–#7, 2-pass self-labelled set)"],
        ["Repository", "https://github.com/omama-mubashir/idea-validator-24i-3007 (protected main)"],
        ["Date", "December 6, 2026"],
    ], [5.0 * cm, 12.0 * cm]))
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
        "Built a 360-example ChatML dataset (60 KB ideas x 6 dimensions, all levels 0..5) split strictly by idea_id into 288 train and 72 hand-checked test examples (0 overlap with labelled_set.json). Attempted CPU LoRA fallback on Qwen/Qwen2.5-0.5B-Instruct (r=16, alpha=32, lr=2e-4, 2,162,688 / 496,195,456 trainable params) in jobs/finetune/train_lora.py; completed all 288/288 training steps (eval_loss 1.7201 -> final batch loss 0.1151, 3532.4s), then stopped during post-epoch eval at the 23:59 submission cutoff.", body))
    story.append(tbl([
        ["Model", "Status", "MAE", "Within 1pt", "Valid JSON", "Real EIDs", "Latency", "Cost"],
        ["Naive Midpoint Baseline", "EXECUTED (72 rows)", "1.528", "0.417", "1.000", "1.000", "0.004 ms", "$0.00"],
        ["M10 Calibrated Fallback", "EXECUTED (72 rows)", "1.193", "0.528", "1.000", "1.000", "0.049 ms", "$0.00"],
        ["LoRA Qwen2.5-0.5B (CPU)", "PARTIAL (288/288 train; cutoff)", "—", "—", "—", "—", "—", "$0.00"],
        ["Base / QLoRA Qwen2.5-1.5B", "NOT_RUN (hardware/Colab cutoff)", "—", "—", "—", "—", "—", "—"],
        ["Hosted LLM (gpt-4o-mini)", "NOT_RUN (no LLM_API_KEY)", "—", "—", "—", "—", "—", "—"],
    ], [4.2 * cm, 3.8 * cm, 1.2 * cm, 1.6 * cm, 1.5 * cm, 1.5 * cm, 1.7 * cm, 1.7 * cm]))
    story.append(Paragraph(
        "<b>Scope & Fallback Rationale:</b> M10 Calibrated Fallback lowered MAE by 21.9% over the midpoint baseline (1.528 -> 1.193) with 100% valid JSON and real evidence IDs. Deterministic M9 patterns, M12 Guardrails, and M11's Risk Gate remain critical for euphemized ToS risks.", body))
    story.append(PageBreak())

    # Section 6, 7, 8
    story.append(Paragraph("6. AgenticOps & Live End-to-End Verification (M13)", h1))
    story.append(Paragraph(
        "M13 captures per-step JSONL traces (traces/*.jsonl), enforces token/page/step/cost budgets, hosts a prompt/rubric registry (12 versioned files), computes KB drift reports, and serves /metrics + HTML dashboard. All 4 recorded behaviour tests pass (invalid scorer JSON retry+fallback, tool timeout graceful degradation, empty source -> INSUFFICIENT_EVIDENCE, poisoned page sanitized by M5 and flagged by M12).", body))
    story.append(Paragraph(
        "<b>Live Kubernetes (kind) & Compose E2E (scripts/live_e2e_verify.py):</b> Verified all microservices + Vite UI (:5173) end-to-end inside both 17/17 Compose and the 18-pod kind cluster: Register -> Profile v2 -> Deep-search approval pause -> Validate (77.3 STABLE GO) -> Challenge (75.8 v2) -> What-If (79.4 v3) -> Clarifying question (350h -> NO-GO) -> History/Compare -> Discover -> M13 Dashboard (5 runs, 65 events, avg $0.0032/run, 17-step deterministic replay).", body))

    story.append(Paragraph("7. Platform, CI/CD & Kubernetes Verification (M14)", h1))
    story.append(tbl([
        ["Platform Component", "Implemented Artifacts & Observed Verification Status"],
        ["GitHub & Protected main", "EXECUTED: github.com/omama-mubashir/idea-validator-24i-3007 with protected main (strict=true, enforce_admins=true, 17 required checks). Merged PRs #1-#4, #6; verified real RED (#5 47680069936) -> GREEN (47680680401) CI and real add/add merge conflict resolution (#3/#4)."],
        ["GitHub Actions & Trivy", "EXECUTED: pr-checks.yml passed 18/18 checks on Ubuntu (ruff, mypy, pytest, retrieval, UI Vitest, kubeconform 50/50 Valid, 15 SHA-tagged Docker builds + Trivy CRITICAL=0)."],
        ["Kubernetes (kind + Calico)", "EXECUTED: k8s/00-08 running 18 pods + evaluation-job (0.9 acc, 0 false-GO) & model-import-job Complete; measured kubectl top (kb 117Mi/3m, gateway 52Mi/7m, ui 11Mi/1m); ImagePullBackOff -> rollout undo deploy/gateway; Calico NetworkPolicy blocked verdict (timed out) and allowed tools (200)."],
        ["Jenkins CD Pipeline", "NOT_RUN: Declarative Jenkinsfile & push_images.sh validated statically and merged in PR #6; local Jenkins execution abandoned at 23:59 hard stop due to low C: disk space and deadline."],
    ], [4.0 * cm, 13.2 * cm]))

    story.append(Paragraph("8. Known Limits & What Did Not Run", h1))
    story.append(Paragraph(
        "1. <b>Fine-Tuning & Hosted LLM (PARTIAL / NOT_RUN):</b> CPU LoRA (Qwen2.5-0.5B) completed all 288/288 training steps (loss 1.7201 -> 0.1151) but stopped during post-epoch eval at cutoff; 1.5B GPU QLoRA requires Colab T4 and hosted LLM scoring requires LLM_API_KEY.<br/>"
        "2. <b>Jenkins Runtime (NOT_RUN):</b> Abandoned local Jenkins server/registry setup due to C: disk exhaustion and submission cutoff; CI coverage is demonstrated via GitHub Actions.<br/>"
        "3. <b>Embeddings & Solo Labels:</b> KB uses 256-d hashing vectors + BM25 (bge-small ONNX ready offline) and 20 solo 2-pass labelled ideas (95% self-agreement).", body))

    # Screenshot Appendix (following the <=10 core pages)
    screenshots = [
        ("UI: Profile & Budget Constraints", "ui_profile.png"),
        ("UI: Discover Ranked Niche Ideas", "ui_discover.png"),
        ("UI: Budget Approval Gate (U4)", "ui_approval_prompt.png"),
        ("UI: Validate Verdict Card (77.3 GO)", "ui_verdict_card.png"),
        ("UI: Challenge Re-score (75.8 v2)", "ui_challenge.png"),
        ("UI: What-If Analysis (v2)", "ui_whatif_v2.png"),
        ("UI: Hard Gate (INSUFFICIENT_EVIDENCE)", "ui_insufficient_evidence.png"),
        ("UI: History & Run Comparison", "ui_history_compare.png"),
        ("UI: AgenticOps & Niche Explorer", "ui_agenticops_niches.png"),
        ("M13: AgenticOps Telemetry Dashboard", "agentops_dashboard.png"),
        ("K8s: Pods Status & kubectl top Metrics", "k8s_pods_top.png"),
        ("K8s: Bad Rollout -> Rollout Undo Recovery", "k8s_rollout_undo.png"),
        ("K8s: Calico NetworkPolicy Enforcement", "k8s_network_policy.png"),
        ("K8s/Sec: kubeconform & Trivy Scan", "trivy_kubeconform.png"),
        ("GitHub: Protected main & Required Rules", "gh_branch_protection.png"),
        ("GitHub: PR with All Required Checks", "gh_pr_required_checks.png"),
        ("GitHub: Real Merge Conflict Resolution", "gh_merge_conflict_pr.png"),
        ("GitHub: Failing PR Check (RED Run)", "gh_actions_failing.png"),
        ("GitHub: Passing Actions Workflow (GREEN)", "gh_actions_green.png"),
        ("M6/M10t: Retrieval & Fine-Tune Eval Charts", "retrieval_and_eval.png"),
    ]
    ss_dir = fig_path.parent / "screenshots"
    existing = [(cap, ss_dir / fn) for cap, fn in screenshots if (ss_dir / fn).exists()]
    if existing:
        story.append(PageBreak())
        story.append(Paragraph("Appendix: Captured System & Platform Screenshots", h1))
        story.append(Paragraph(
            f"All {len(existing)} screenshots below were captured from real live runs (K8s UI, M13 dashboard, kind/Calico/Trivy terminal verification, GitHub Actions/PRs, and evaluation charts).", small))
        max_w, max_h = 8.3 * cm, 5.1 * cm

        def scaled_img(p: Path) -> Image:
            with PILImage.open(p) as im:
                iw, ih = im.size
            scale = min(max_w / iw, max_h / ih)
            return Image(str(p), width=iw * scale, height=ih * scale)

        rows = []
        for i in range(0, len(existing), 2):
            pair = existing[i:i + 2]
            cells = []
            for cap, p in pair:
                cells.append([scaled_img(p), Paragraph(f"<b>{cap}</b><br/><font size=6.5 color='#475569'>docs/screenshots/{p.name}</font>", small)])
            while len(cells) < 2:
                cells.append("")
            rows.append(cells)
        grid = Table(rows, colWidths=[8.6 * cm, 8.6 * cm])
        grid.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(grid)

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
