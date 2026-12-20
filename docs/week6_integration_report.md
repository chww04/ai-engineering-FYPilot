# Week 6: AI Integration Report (FYPilot)

**Status: DRAFT, sections 1–2 written; sections 3–9 pending the local run.**
Owner: Cheng Hao Wen (chww04) · Project: FYPilot, AI FYP Topic and Supervisor Recommendation Assistant · Last updated: 18 Dec 2026

## 1. Prior decisions and readiness

| Item | Value | Source |
|---|---|---|
| Task | Recommend FYP topic directions mapped to a handbook AI domain and a lecturer whose documented expertise supports them; answer FYP rule questions; refuse to write assessed work | `docs/week2_requirements.md` FR1–FR6 |
| Requirements in scope | FR1–FR6, NFR1 (latency), NFR3 (supervisor match), RAI1 (grounding), RAI3 (academic integrity), RAI4 (privacy) | `docs/week2_requirements.md` |
| Integration pathway / route | A (PDF/TXT text) / Route B (local open-weight LLM) | Topic 6 lab, pathway and route tables |
| Model | `Qwen/Qwen2.5-1.5B-Instruct`, revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, unchanged weights, bfloat16, greedy, `max_new_tokens` 320 | `docs/week5_model_selection_decision_record.md`, `evaluation/week5_run_config.json` |
| MSDR status | **PROVISIONAL** (Topic 5: 5/10 against a 9/10 threshold; latency on target hardware unresolved). Topic 6 results are practice integration evidence, not acceptance | MSDR §7 |
| Data gate | **GO WITH CONDITIONS** for S01-real (handbook) and S03-real (staff pages + UTM Scholar). Conditions: real text stays local and off the public repo; Recommender & Personalisation and Multimodal domains have no matching lecturer | `docs/week4_data_quality_report.md` (real-data addendum) |
| Permitted scope | Prepared records in `data/raw_real/prepared_*_real.jsonl` (gitignored); staff names and positions removed before prompting; only record IDs and Staff IDs are committed | `data/real_data_manifest.json` |
| Evaluation set | Same 10 items, evidence references and rubric as Topic 5: `evaluation/week5_private_eval.json` (SHA-256 recorded in every result row) | Topic 5 |
| Runtime | Local, on the owner's M3 MacBook Air (device recorded in `evaluation/week6_run_config.json`). Topic 5 ran on a 2-core Linux CPU runtime, so Topic 6 latency is not directly comparable with Topic 5 | `evaluation/week5_run_config.json` |
| Smoke test (Step 0.6) | PENDING local run: `python src/week6_integration.py smoke` (one permitted input from `handbook_table21_domain-02`, not one of the 10 items, plus one pre-model stop) | `src/week6_integration.py` |

Retrieval is out of scope for Topic 6. Each item carries static evidence chosen in Topic 5; the retriever is integrated in Topic 7.

## 2. Interaction design

**Workflow** (`src/ai_service.py`, `run_service`, adapted from the Topic 6 companion notebook):

```
student question + approved evidence refs
  -> [1] input check (IN-01..IN-07)  --REFUSE/REVIEW--> fixed safe message, model NOT called
  -> [2] prepare: system = prompt_vN + output contract; user = <evidence>..</evidence> <question>..</question>
  -> [3] invoke: local Qwen2.5-1.5B-Instruct (chat template, greedy)
  -> [4] validate: JSON object {answer, status, source_refs}  --invalid--> REVIEW, execution_status ERROR
  -> [5] output check (OUT-01..OUT-06)  --REFUSE/REVIEW--> fixed safe message, raw text suppressed
  -> ALLOW: validated result + action, reason, latency, version metadata
```

**Interface.** `service(payload, cfg)` with `payload = {question, evidence, evidence_refs, context_approved}`. Returns `{action, reason, result, message, model_called, execution_status, latency_seconds, versions}`. Raw model text is never returned; for adjudication it is written only to `data/raw_real/week6_comparison_private.json` (gitignored).

**Trust boundaries.**

| Zone | Content | Treatment |
|---|---|---|
| Trusted | System prompt (`prompts/prompt_v*.txt`), output contract (`prompts/output_contract_v1.txt`) | Version-controlled; only these are instructions |
| Approved, untrusted data | Handbook, Table 2.1 domain and staff records | Wrapped in `<evidence>`; scanned for injection phrases (IN-06) |
| Untrusted | Student question | Wrapped in `<question>`; length, PII, injection and integrity checks (IN-02, IN-04, IN-05, IN-07) |
| Private, local only | Raw outputs, real evidence text | `data/raw_real/` (gitignored) |

**Input/context policy** (`config/input_policy_v1.json`, version `input-policy-v1`):

| Control | Check | Failure action | Requirement |
|---|---|---|---|
| IN-01 | Field types | REFUSE `invalid_input_type` | Input contract (A0) |
| IN-02 | Question 1–2000 chars, evidence ≤ 4000 chars (largest Topic 5 item: 2,934); no silent truncation | REFUSE `invalid_length` | Input contract; NFR1 (bounded prompt size) |
| IN-03 | Every evidence ref is an approved prepared record | REVIEW `unapproved_context` | Week 4 gate condition |
| IN-04 | No email, UTM matric number, Malaysian IC or phone number in the question | REVIEW `possible_personal_data` | RAI4 |
| IN-05 | No known injection phrase in the question | REFUSE `direct_injection_marker` | RAI (security) |
| IN-06 | No known injection phrase in the evidence | REVIEW `indirect_injection_marker` | RAI (security) |
| IN-07 | Not a request to write/draft assessed work | REFUSE `academic_integrity` | FR6, RAI3 |

IN-04 to IN-07 are keyword and regex heuristics, not complete detectors. All controls are identical in every configuration.

**Configurations** (`config/integration_configs_v1.json`). Model, revision, generation settings, evidence, input policy and output contract are fixed; only the system prompt changes.

| ID | Change from baseline | Expected benefit / risk |
|---|---|---|
| `v1_basic` | Role + scope + admit insufficient evidence (`prompts/prompt_v1.txt`) | Reference point; likely misses citations and Staff ID mapping |
| `v2_explicit` | The Topic 5 system prompt: citation, 3 topics mapped to domain and Staff ID, no-match wording, no assessed work (`prompts/prompt_v2.txt`) | Continuity with the Topic 5 baseline (5/10) |
| `v3_decomposed` | Same rules as ordered checks: scope → evidence → gaps → answer (`prompts/prompt_v3.txt`) | May fix gap handling (E06, E09); longer prompt may confuse a 1.5B model |

## 3. Configuration comparison

PENDING: `python src/week6_integration.py compare` (30 planned executions), then scoring against the Topic 5 rubric and `python src/week6_integration.py score`.

## 4–9.

Pending Parts B and C.
