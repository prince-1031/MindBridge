"""Compare ranking and chat evidence selection on the same isolated collection."""

import argparse
import json
import os
import tempfile
from pathlib import Path


def measure(search, positives, negatives, mode):
    ranks = []
    accepted = 0
    for query, expected in positives:
        hits = search(query, 3, mode)
        ranks.append(
            next((i for i, h in enumerate(hits, 1) if h["name"] == expected), 0)
        )
        selected = [h["name"] for h in hits if h["eligible"]]
        accepted += int(expected in selected)
    false_hits = sum(any(h["eligible"] for h in search(q, 3, mode)) for q in negatives)
    n = len(ranks)
    hit1 = ranks.count(1) / n
    hit3 = sum(bool(rank) for rank in ranks) / n
    mrr3 = sum(1 / rank for rank in ranks if rank) / n
    print(
        f"{mode:8} N={n} HitRate@1=MRR@1={hit1:.4f} "
        f"HitRate@3={hit3:.4f} MRR@3={mrr3:.4f} "
        f"evidence@3={accepted}/{n} false_evidence={false_hits}/{len(negatives)}"
    )
    return dict(
        positives=n, negatives=len(negatives), hit_rate_at_1=hit1,
        hit_rate_at_3=hit3, mrr_at_3=mrr3, evidence_at_3=accepted,
        false_evidence=false_hits,
    )


def evaluate():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ.update(DATABASE_URL="sqlite://", VECTOR_DIR=tmp, CHROMA_HOST="")
        import db
        import rag

        db.Base.metadata.create_all(db.engine)
        rag.startup()
        base = Path(__file__).parent
        tests = json.loads((base / "eval.json").read_text(encoding="utf8"))
        extra = json.loads((base / "eval_extended.json").read_text(encoding="utf8"))
        report = {}
        for suite in ["original", "extended"]:
            if suite == "extended":
                for name, body in extra["documents"].items():
                    rag.add(name, body)
                tests += extra["positive"]
            print(suite, "documents:", len(rag.lexical().passages))
            report[suite] = {
                mode: measure(rag.search, tests, extra["negative"], mode)
                for mode in ("vector", "keyword", "hybrid")
            }
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=Path, help="Write retrieval metrics to a JSON file")
    args = parser.parse_args()
    result = evaluate()
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
