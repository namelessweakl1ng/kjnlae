# Security Overhaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Improve the gateway's authorization, model reliability, evaluation, and deployment while preserving the offline CPU workflow.

**Architecture:** Keep the existing Python SDK and FastAPI service. Strengthen host-owned authority at the execution boundary before expanding training and evaluation workflows.

**Tech Stack:** Python 3.12, Pydantic, pytest, ONNX Runtime, React, TypeScript.

**Spec:** User-provided comprehensive engineering task, sections 1–22.

## Global Constraints

- Keep CPU-first local inference, explicit verified model installation, and offline inference.
- Never derive authority from untrusted text or detector scores.
- Preserve public SDK and HTTP contracts where practical.
- Do not weaken security tests or fabricate model quality results.

## Review Focus

- Mutation of nested action parameters between approval and callback must not change executed action.
- A reviewer approval for one task must not authorize a different task.
- Resource version changes between authorization and callback must deny execution.
- Model failure must remain explicit and block sensitive actions.
- Tenant identity must remain host-owned at every resource lookup.

## Tasks

### Task 1: Baseline and authorization integrity

**Files:** `src/kjnlae/guards/actions.py`, `src/kjnlae/guards/executor.py`, `tests/security/test_guarded_executor.py`.

- [x] Add failing tests for cross-task approval use and post-approval action mutation.
- [x] Run the focused tests to confirm the failures.
- [x] Bind approval to the trusted task and take an execution snapshot.
- [x] Run focused tests and the repository verification suite.
- [ ] Commit the verified change.

### Task 2: Durable and extensible enforcement

**Files:** `src/kjnlae/guards/`, `tests/security/`, `docs/`.

- [x] Specify durable store transactions in tests.
- [x] Implement exact grant and approval consumption with tenant and task scope.
- [x] Exercise local concurrency, restart, and replay cases.
- [x] Document local deployment limitations.
- [x] Add an extensible tool registry and test its denial behavior.
- [x] Commit the verified durable store stage.

### Task 3: Model and evaluation reliability

**Files:** `src/kjnlae/training/`, `src/kjnlae/evaluation/`, `tests/training/`, `tests/evaluation/`.

- [ ] Record verified baseline artifact and dataset provenance.
- [x] Add normalized deduplication and direct-fit leakage tests.
- [x] Add optional false-positive-constrained calibration and leakage tests.
- [ ] Evaluate a newly trained model against frozen held-out data.
- [ ] Implement and evaluate improvements with measured results.
- [ ] Preserve original weights and commit.

### Task 4: API, frontend, and full verification

**Files:** `src/kjnlae/api/`, `frontend/`, `docs/`, `.github/workflows/`.

- [ ] Add failing API and UI tests for new enforcement outcomes.
- [ ] Implement minimal compatible responses and operational controls.
- [x] Run Python, frontend, packaging, container smoke, and available model gates.
- [ ] Review diff, document limitations, commit, and open a draft PR if incomplete.
