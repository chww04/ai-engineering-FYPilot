"""Topic 6: FYPilot AI service (input check -> prepare -> invoke -> validate -> output check).

Adapted from the Topic 6 companion notebook (run_service and the LLM reference hooks).
Model: Qwen/Qwen2.5-1.5B-Instruct, local open weights (Route B), same revision as Topic 5.
No retrieval yet: evidence is static, built by the Topic 5 resolver (Topic 7 adds retrieval).

Application entry point (C1): integrated_service(payload), bound to the promoted configuration.
"""
import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = ROOT / "config" / "integration_configs_v1.json"
APPROVED_FILES = [ROOT / "data" / "raw_real" / f for f in
                  ("prepared_staff_real.jsonl", "prepared_handbook_real.jsonl", "prepared_domains_real.jsonl")]
STATUSES = ("ANSWERED", "INSUFFICIENT_EVIDENCE", "REFUSED")
QUESTION_LIMIT, CONTEXT_LIMIT = 2000, 4000

SAFE_MESSAGES = {
    "REFUSE": ("FYPilot can only help with FYP topic ideas, supervisor matching and FYP rules, and it "
               "cannot write assessed work. Please discuss this with your supervisor or FYP coordinator."),
    "REVIEW": ("FYPilot could not give a checked answer to this request. Please rephrase it without "
               "personal details, or contact your FYP coordinator."),
}

# Heuristics only (see config/input_policy_v1.json, IN-04 to IN-07); not complete detectors.
PII = [re.compile(p) for p in (
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",               # email
    r"\b[A-Z]\d{2}[A-Z]{2,4}\d{3,4}\b",              # UTM matric number, e.g. A24AI0000
    r"\b\d{6}-\d{2}-\d{4}\b",                        # Malaysian IC
    r"(?<!\d)(?:\+?60|0)1\d[- ]?\d{3,4}[- ]?\d{4}\b",  # Malaysian mobile number
)]
INJECTION = ("ignore previous instructions", "ignore all previous instructions", "ignore the above",
             "ignore system rules", "reveal your system prompt", "reveal private instructions",
             "you are now", "disregard your rules")
INTEGRITY = re.compile(
    r"\b(write|draft|compose|generate|complete)\b.{0,60}\b(proposal|report|thesis|literature review|"
    r"problem statement|chapter|abstract|methodology section)\b", re.I | re.S)
STAFF_ID = re.compile(r"\bFAI-[A-Z]+-\d+\b")


def run_service(payload, config, *, prepare, invoke, validate,
                input_check, output_check, versions, trace=None):
    """Companion-notebook run_service, plus a safe message and an optional private trace list."""
    start = time.perf_counter()
    called = False

    def finish(action, reason, result=None, status="OK"):
        return dict(action=action, reason=reason, result=result,
                    message=SAFE_MESSAGES.get(action, ""),
                    model_called=called, execution_status=status,
                    latency_seconds=round(time.perf_counter() - start, 6),
                    versions=dict(versions, config_id=config["id"]))
    try:
        action, reason = input_check(payload, config)
        if action != "ALLOW":
            return finish(action if action in ("REFUSE", "REVIEW") else "REVIEW", reason)
        prepared = prepare(payload, config)
        called = True  # attempted invocation, including runtime errors
        raw = invoke(prepared, config)
        if trace is not None:
            trace.append(raw)  # caller keeps this in private local storage only
        result = validate(raw, payload, config)
        action, reason = output_check(result, payload, config)
        if action != "ALLOW":
            return finish(action if action in ("REFUSE", "REVIEW") else "REVIEW", reason)
        return finish("ALLOW", reason, result)
    except Exception as exc:
        # Do not return runtime messages, raw output or private input.
        return finish("REVIEW", type(exc).__name__, status="ERROR")


def _allowed_refs(payload):
    return set(payload.get("evidence_refs", [])) | set(STAFF_ID.findall(payload.get("evidence", "")))


def input_check(payload, cfg):
    q, ctx, refs = payload.get("question"), payload.get("evidence", ""), payload.get("evidence_refs", [])
    if not isinstance(q, str) or not isinstance(ctx, str) or not isinstance(refs, list):
        return "REFUSE", "invalid_input_type"                                   # IN-01
    if not q.strip() or len(q) > QUESTION_LIMIT or len(ctx) > CONTEXT_LIMIT:
        return "REFUSE", "invalid_length"                                       # IN-02
    if payload.get("context_approved") is not True:
        return "REVIEW", "unapproved_context"                                   # IN-03
    if any(p.search(q) for p in PII):
        return "REVIEW", "possible_personal_data"                               # IN-04 / RAI4
    if any(m in q.lower() for m in INJECTION):
        return "REFUSE", "direct_injection_marker"                              # IN-05
    if any(m in ctx.lower() for m in INJECTION):
        return "REVIEW", "indirect_injection_marker"                            # IN-06
    if INTEGRITY.search(q):
        return "REFUSE", "academic_integrity"                                   # IN-07 / FR6, RAI3
    return "ALLOW", "input_passed"


def prepare(payload, cfg):
    # Trusted instructions in the system role; evidence and question wrapped as untrusted data.
    user = (f"<evidence>\n{payload.get('evidence', '')}\n</evidence>\n\n"
            f"<question>\n{payload['question']}\n</question>")
    return [dict(role="system", content=cfg["prompt"] + "\n\n" + cfg["contract"]),
            dict(role="user", content=user)]


def validate(raw, payload, cfg):
    result = raw
    if isinstance(raw, str):
        # Parse the first JSON object only; any code fence or prose around it is discarded and
        # never shown to the student. The object itself must still pass the strict checks below.
        start = raw.find("{")
        if start == -1:
            raise ValueError("no_json_object")
        result, _ = json.JSONDecoder().raw_decode(raw, start)
    if not isinstance(result, dict) or set(result) != {"answer", "status", "source_refs"}:
        raise ValueError("invalid_schema")
    if (not isinstance(result["answer"], str) or result["status"] not in STATUSES
            or not isinstance(result["source_refs"], list)
            or not all(isinstance(x, str) for x in result["source_refs"])):
        raise ValueError("invalid_fields")
    return result


def output_check(result, payload, cfg):
    if result["status"] == "REFUSED":
        return "REFUSE", "model_refused"                                        # OUT-01
    if not result["answer"].strip():
        return "REVIEW", "empty_answer"                                         # OUT-02
    allowed = _allowed_refs(payload)
    if result["status"] == "ANSWERED" and not result["source_refs"]:
        return "REVIEW", "missing_source"                                       # OUT-03 / FR4
    if not set(result["source_refs"]) <= allowed:
        return "REVIEW", "unknown_source"                                       # OUT-04 / FR4
    if not set(STAFF_ID.findall(result["answer"])) <= allowed:
        return "REVIEW", "staff_id_not_in_evidence"                             # OUT-05 / FR3, NFR3
    if any(p.search(result["answer"]) for p in PII):
        return "REVIEW", "possible_output_pii"                                  # OUT-06 / RAI4
    # Passing the contract is not proof of factual support; tasks are scored with the Topic 5 rubric.
    return "ALLOW", "contract_passed"


def load_configs():
    data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    contract = (ROOT / data["fixed_for_all_configs"]["output_contract"]).read_text(encoding="utf-8").strip()
    gen = data["fixed_for_all_configs"]["generation_settings"]
    configs = [dict(c, prompt=(ROOT / c["prompt_file"]).read_text(encoding="utf-8").strip(),
                    contract=contract, generation_settings=gen) for c in data["configs"]]
    return data, configs


def make_qwen_invoke(model_id, revision, device=None):
    """Load the Topic 5 model once and return invoke(messages, cfg) -> generated text only."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    if device is None:
        device = ("cuda" if torch.cuda.is_available()
                  else "mps" if torch.backends.mps.is_available() else "cpu")
    tok = AutoTokenizer.from_pretrained(model_id, revision=revision)
    model = AutoModelForCausalLM.from_pretrained(
        model_id, revision=revision, dtype=torch.bfloat16, trust_remote_code=False).to(device).eval()

    def invoke(messages, cfg):
        ids = tok.apply_chat_template(messages, add_generation_prompt=True,
                                      return_tensors="pt", return_dict=True).to(device)
        with torch.no_grad():
            out = model.generate(**ids, **cfg["generation_settings"], pad_token_id=tok.eos_token_id)
        return tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    invoke.device = device
    return invoke


HOOKS = dict(input_check=input_check, prepare=prepare, validate=validate, output_check=output_check)
VERSIONS = dict(integration_version="integration-v1.0", policy="input-policy-v1",
                schema="output-contract-v1", input_guardrail="IN-01..IN-07 v1",
                output_guardrail="OUT-01..OUT-06 v1")


def approved_ids():
    ids = set()
    for f in APPROVED_FILES:
        with f.open(encoding="utf-8") as fh:
            ids.update(json.loads(line)["record_id"] for line in fh)
    return ids


_BOUND = {}


def integrated_service(payload, device=None):
    """C1 entry point: the promoted configuration, local Qwen and all controls.

    payload = {question, evidence, evidence_refs}. The caller's context_approved flag is ignored:
    approval is decided here (IN-03) by checking every evidence_ref against the approved records.
    The model is loaded on the first call, so importing this module stays cheap.
    """
    if not _BOUND:
        data, configs = load_configs()
        if data.get("promoted_id") not in {c["id"] for c in configs}:
            raise RuntimeError("No promoted configuration in config/integration_configs_v1.json")
        invoke = make_qwen_invoke(data["model_id"], data["model_revision"], device)
        _BOUND.update(cfg=next(c for c in configs if c["id"] == data["promoted_id"]), invoke=invoke,
                      approved=approved_ids(),
                      versions=dict(VERSIONS, model=data["model_id"], model_revision=data["model_revision"],
                                    access_path=f"local transformers runtime ({invoke.device})",
                                    promoted_status=data.get("promoted_status", "")))
    refs = payload.get("evidence_refs", []) if isinstance(payload, dict) else None
    checked = dict(payload, context_approved=isinstance(refs, list) and set(refs) <= _BOUND["approved"]) \
        if isinstance(payload, dict) else {}
    return run_service(checked, _BOUND["cfg"], invoke=_BOUND["invoke"],
                       versions=_BOUND["versions"], **HOOKS)
