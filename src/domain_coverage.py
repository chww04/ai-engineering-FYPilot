"""Lecturer coverage per handbook AI domain (report Figure 2, Section 5.4).

Reads the prepared staff chunks from real_pilot_pipeline.py and counts, for each of
the 15 handbook Table 2.1 domains, how many lecturers list matching expertise.
A lecturer counts toward a domain if their research text contains any of that
domain's keywords (word-start match, case-insensitive); one lecturer can count
toward several domains. This is an indicative keyword match, not a judgement of
who can supervise what.

Counts are computed twice: department-page text only, and department page merged
with UTM Scholar keywords, to show the measurement bias in the staff pages.

Usage (from any folder):  python3.12 src/domain_coverage.py   (add --no-show to skip the window)
Outputs (counts only, no names):
    data/domain_coverage.json
    docs/fig_domain_coverage.png
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAFF = ROOT / "data" / "raw_real" / "prepared_staff_real.jsonl"
OUT_JSON = ROOT / "data" / "domain_coverage.json"
OUT_PNG = ROOT / "docs" / "fig_domain_coverage.png"

# Keywords come from each domain's name and illustrative topics in handbook Table 2.1,
# plus common synonyms. "visual" is left out because it matches "data visualisation".
KW = {
 "Machine Learning & Data Analytics": ["machine learning","data analytic","data mining","data science","predictive model","clustering","regression","classification","feature engineering","anomaly detection"],
 "Deep Learning": ["deep learning","neural network","convolutional","cnn","lstm","transformer","transfer learning","representation learning"],
 "Natural Language Processing & Generative AI": ["natural language","nlp","text mining","text classification","sentiment","language model","llm","generative ai","question answering","summari","chatbot","information extraction"],
 "Computer Vision & Multimedia AI": ["computer vision","image","object detection","segmentation","video","pattern recognition","multimedia","ocr","optical character"],
 "Speech & Audio AI": ["speech","audio","acoustic","speaker recognition","voice"],
 "Intelligent Systems, Agents & Optimisation": ["optimization","optimisation","intelligent system","agent","metaheuristic","evolutionary","genetic algorithm","swarm","reinforcement learning","scheduling","decision support","soft computing","fuzzy"],
 "Recommender & Personalisation Systems": ["recommender","recommendation system","personalisation","personalization","collaborative filtering"],
 "Knowledge-Based & Semantic AI": ["knowledge graph","ontolog","semantic web","semantic search","expert system","knowledge representation","knowledge-based"],
 "Robotics, Autonomous & Edge AI": ["robot","autonomous","edge ai","edge computing","embedded","internet of things","iot","drone","uav","mechatronic","control system"],
 "AI for Cybersecurity": ["cyber security","cybersecurity","security","forensic","intrusion","malware","phishing","network security","information security","cryptograph","digital forensic","authentication"],
 "Time-Series, Forecasting & Predictive AI": ["forecast","time series","time-series","predictive analytic","prediction","sensor"],
 "Explainable & Responsible AI": ["explainab","xai","fairness","responsible ai","ethic","trustworthy","interpretab"],
 "Human-Centred AI & Affective Computing": ["human-computer","human computer","affective","emotion","user experience","usability","hci"],
 "Federated, Privacy-Preserving & Distributed AI": ["federated","privacy","distributed comput","distributed system","parallel computing","blockchain"],
 "Multimodal AI": ["multimodal","multi-modal","vision-language","vision language","sensor fusion"],
}


def research_text(chunk, scholar=True):
    """Expertise lines only (not name or position), lower-cased."""
    keep = ["Research areas (department page)"] + (["Research keywords (UTM Scholar)"] if scholar else [])
    parts = [line.split(":", 1)[1] for line in chunk.splitlines() if line.split(":", 1)[0] in keep]
    return " ".join(p for p in parts if p.strip().lower() != "not listed").lower()


def matches(text, keywords):
    return any(re.search(r"\b" + re.escape(k), text) for k in keywords)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-show", action="store_true", help="save the chart without opening a window")
    args = ap.parse_args()
    rows = [json.loads(line) for line in STAFF.read_text(encoding="utf-8").splitlines() if line.strip()]
    result = {"lecturers_indexed": len(rows), "method": "keyword match on research text; indicative", "domains": []}
    any_dept = any_merged = 0
    for r in rows:
        any_dept += any(matches(research_text(r["text"], False), k) for k in KW.values())
        any_merged += any(matches(research_text(r["text"]), k) for k in KW.values())
    for domain, keywords in KW.items():
        result["domains"].append(dict(
            domain=domain,
            dept_page_only=sum(matches(research_text(r["text"], False), keywords) for r in rows),
            merged_with_scholar=sum(matches(research_text(r["text"]), keywords) for r in rows)))
    result["lecturers_matching_any_domain"] = dict(dept_page_only=any_dept, merged_with_scholar=any_merged)
    result["domains"].sort(key=lambda d: -d["merged_with_scholar"])
    OUT_JSON.write_text(json.dumps(result, indent=2), encoding="utf-8")

    import matplotlib
    if args.no_show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    doms = result["domains"][::-1]
    vals = [d["merged_with_scholar"] for d in doms]
    fig, ax = plt.subplots(figsize=(10, 6.2))
    ax.barh([d["domain"] for d in doms], vals, color="#3F6E8C", height=0.62)
    for i, v in enumerate(vals):
        ax.text(v + 0.3, i, f"{v}" if v else "0 (no listed lecturer)", va="center", fontsize=11)
    ax.set_xlabel(f"Lecturers with matching expertise (of {len(rows)} indexed; {any_merged} match at least one domain;\n"
                  "a lecturer can count in more than one domain)", fontsize=11)
    ax.set_xlim(0, max(vals) + 4)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="y", length=0, labelsize=11)
    ax.xaxis.grid(True, color="#E5E5E5")
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=160, bbox_inches="tight")

    for d in result["domains"]:
        print(f"{d['merged_with_scholar']:3d}  (dept page only {d['dept_page_only']:2d})  {d['domain']}")
    print("lecturers matching any domain:", result["lecturers_matching_any_domain"])
    print("chart saved to", OUT_PNG)
    if not args.no_show:
        plt.show()  # opens a window; close it to finish


if __name__ == "__main__":
    main()
