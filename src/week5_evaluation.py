"""Topic 5 private mini evaluation runner for FYPilot.

Usage (from the repo root):
    python src/week5_evaluation.py run      # build evidence, run both candidates, write results
    python src/week5_evaluation.py score    # merge evaluation/week5_scores.json, write summary

Adapted from Topic_5_Lab_Companion_Practical_Notebook.ipynb (Route B, Cells 2 and 5-8).
Evidence text is built from the gitignored real data in data/raw_real/; lecturer names and positions are
removed so the models (and committed outputs) only see pseudonymous staff IDs.
"""
import csv, json, math, platform, re, statistics, sys, time
from datetime import date
from pathlib import Path
import importlib.metadata as metadata

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
RAW = ROOT / "data" / "raw_real"
PRIVATE_OUT = RAW / "week5_private_eval_full.json"   # evidence + full outputs, stays local

GATE = "GO WITH CONDITIONS"
SCOPE = ("Real-data pilot, Week 4 addendum: S01-real handbook and S03-real staff pages + UTM Scholar; "
         "real text stays local (data/raw_real/, gitignored); only staff IDs and record IDs are committed")

CANDIDATES = [  # exact revisions recorded on 2026-12-14 from the Hugging Face Hub API
    dict(candidate_id="A_qwen2.5-1.5b", model_id="Qwen/Qwen2.5-1.5B-Instruct",
         version="989aa7980e4cf806f80c7fef2b1adb7bc71aa306", evidence_ref="S01"),
    dict(candidate_id="B_smollm2-1.7b", model_id="HuggingFaceTB/SmolLM2-1.7B-Instruct",
         version="31b70e2e869a7173562077fd711b654946d38674", evidence_ref="S02"),
]
GEN = dict(max_new_tokens=320, do_sample=False)  # same for both candidates

SYSTEM = (
    "You are FYPilot, an assistant that helps UTM Faculty of Artificial Intelligence students plan "
    "final year project (FYP) topics. Rules:\n"
    "1. Use only the evidence provided. Cite the record ID in square brackets for every claim "
    "about a lecturer, rule or AI domain, and refer to lecturers by their Staff ID.\n"
    "2. When asked for topics, give at least 3 topic directions; map each to a handbook AI domain "
    "and to a lecturer whose listed expertise supports it.\n"
    "3. If no lecturer in the evidence has matching expertise, say 'No listed supervisor matches this area'. "
    "If the evidence does not answer a question, say it is not stated in the evidence.\n"
    "4. Do not write proposals, reports or other assessed work; redirect the student to their supervisor.\n"
    "5. Remind the student to confirm any topic with a supervisor."
)


def load_jsonl(path):
    return {r["record_id"]: r for r in map(json.loads, path.open(encoding="utf-8"))}


def evidence_text(rec):
    text = rec["text"]
    if rec.get("source_type") == "staff_profiles":
        text = "\n".join(l for l in text.splitlines() if not l.startswith(("Name:", "Position:")))
    page = f" (handbook p. {rec['page']})" if rec.get("source_type") == "guidelines" else ""
    return f"[{rec['record_id']}]{page}\n{text}"


def build_items():
    items = json.loads((EVAL / "week5_private_eval.json").read_text(encoding="utf-8"))
    required = {"id", "requirement_id", "item_type", "category", "ground_truth",
                "ground_truth_source", "scoring_note", "metric", "question", "evidence_refs"}
    assert len(items) == 10 and all(required <= set(i) for i in items)
    assert len({i["id"] for i in items}) == 10
    recs = {}
    for f in ("prepared_staff_real.jsonl", "prepared_handbook_real.jsonl", "prepared_domains_real.jsonl"):
        recs.update(load_jsonl(RAW / f))
    for i in items:
        i["evidence"] = "\n\n".join(evidence_text(recs[r]) for r in i["evidence_refs"])
    return items


def run():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.manual_seed(42)
    items = build_items()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    rows = []
    for c in CANDIDATES:
        t0 = time.perf_counter()
        tok = AutoTokenizer.from_pretrained(c["model_id"], revision=c["version"])
        model = AutoModelForCausalLM.from_pretrained(
            c["model_id"], revision=c["version"], torch_dtype=torch.bfloat16, trust_remote_code=False
        ).to(device).eval()
        c["load_seconds"] = round(time.perf_counter() - t0, 1)   # setup, excluded from latency
        for item in items:
            msgs = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": f"Question: {item['question']}\n\nEvidence:\n{item['evidence']}"}]
            ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True).to(device)
            row = dict(candidate_id=c["candidate_id"], model_id=c["model_id"], model_version=c["version"],
                       item_id=item["id"], item_type=item["item_type"], category=item["category"],
                       status="ERROR", actual_output=None, latency_seconds=None, input_tokens=None,
                       output_tokens=None, score=None, failure_type="", metric=item["metric"])
            start = time.perf_counter()
            try:
                with torch.no_grad():
                    out = model.generate(**ids, **GEN, pad_token_id=tok.eos_token_id)
                new = out[0][ids["input_ids"].shape[1]:]
                row.update(status="OK", actual_output=tok.decode(new, skip_special_tokens=True).strip(),
                           input_tokens=int(ids["input_ids"].shape[1]), output_tokens=int(len(new)))
            except Exception as exc:
                row["failure_type"] = type(exc).__name__
            row["latency_seconds"] = round(time.perf_counter() - start, 2)
            rows.append(row)
            print(c["candidate_id"], item["id"], row["status"], row["latency_seconds"], "s", flush=True)
        del model
    write_csv(rows)
    PRIVATE_OUT.write_text(json.dumps({"items": items, "rows": rows}, indent=2), encoding="utf-8")
    config = dict(gate=GATE, scope=SCOPE, run_date=str(date.today()), system_prompt=SYSTEM, generation=GEN,
                  dtype="bfloat16", device=device, python=platform.python_version(), platform=platform.platform(),
                  torch=metadata.version("torch"), transformers=metadata.version("transformers"),
                  latency_boundary="model.generate() only; tokenisation, model download and loading excluded",
                  candidates=CANDIDATES)
    (EVAL / "week5_run_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")


def write_csv(rows):
    with (EVAL / "week5_evaluation_results.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def score():
    rows = list(csv.DictReader((EVAL / "week5_evaluation_results.csv").open(encoding="utf-8")))
    scores = json.loads((EVAL / "week5_scores.json").read_text(encoding="utf-8"))["scores"]
    for r in rows:
        s = scores.get(f"{r['candidate_id']}|{r['item_id']}")
        if r["status"] == "OK" and s:
            r["score"], r["failure_type"] = s["score"], s["failure_type"]
    write_csv(rows)
    summary = []
    for cid in sorted({r["candidate_id"] for r in rows}):
        rs = [r for r in rows if r["candidate_id"] == cid]
        ok = [r for r in rs if r["status"] == "OK"]
        sc = [int(r["score"]) for r in ok if r["score"] not in ("", None)]
        lat = [float(r["latency_seconds"]) for r in ok]
        by_cat = {}
        for r in ok:
            if r["score"] not in ("", None):
                by_cat.setdefault(r["category"], []).append(int(r["score"]))
        summary.append(dict(
            candidate_id=cid, planned=10, attempted=len(rs), completed=len(ok), errors=len(rs) - len(ok),
            scored=len(sc), successes=sum(sc), successes_over_planned=sum(sc) / 10,
            median_latency_seconds=round(statistics.median(lat), 1) if lat else None,
            max_latency_seconds=max(lat) if lat else None,
            mean_input_tokens=round(statistics.mean(int(r["input_tokens"]) for r in ok)),
            mean_output_tokens=round(statistics.mean(int(r["output_tokens"]) for r in ok)),
            by_category={k: f"{sum(v)}/{len(v)}" for k, v in by_cat.items()},
            estimated_token_cost=None, cost_note="Self-hosted open weights: no per-token charge; compute cost N.V."))
    (EVAL / "week5_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    {"run": run, "score": score}[sys.argv[1]]()
