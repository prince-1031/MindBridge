"""Compare ranking and chat evidence selection on the same isolated collection."""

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
    print(
        f"{mode:8} N={n} HitRate@1=MRR@1={ranks.count(1) / n:.4f} "
        f"HitRate@3={sum(bool(r) for r in ranks) / n:.4f} "
        f"MRR@3={sum(1 / r for r in ranks if r) / n:.4f} "
        f"evidence@3={accepted}/{n} false_evidence={false_hits}/{len(negatives)}"
    )


def evaluate():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ.update(DATABASE_URL="sqlite://", VECTOR_DIR=tmp, CHROMA_HOST="")
        import db
        import rag

        db.Base.metadata.create_all(db.engine)
        rag.startup()
        tests = json.loads(Path("eval.json").read_text(encoding="utf8"))
        extra = json.loads(Path("eval_extended.json").read_text(encoding="utf8"))
        for suite in ["original", "extended"]:
            if suite == "extended":
                for name, body in extra["documents"].items():
                    rag.add(name, body)
                tests += extra["positive"]
            print(suite, "documents:", len(rag.lexical().passages))
            for mode in ["vector", "keyword", "hybrid"]:
                measure(rag.search, tests, extra["negative"], mode)


if __name__ == "__main__":
    evaluate()
