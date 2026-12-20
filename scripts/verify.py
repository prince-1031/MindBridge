"""Offline backend regression suite and retrieval checks. Run with the project Python."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    env = dict(
        os.environ, APP_ENV="test", CHROMA_HOST="", REDIS_URL="", LLM_API_KEY="",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS="", PYTHONDONTWRITEBYTECODE="1",
    )
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        env.update(DATABASE_URL="sqlite://", VECTOR_DIR=str(work / "index"))
        metrics = work / "metrics.json"
        for args in (
            ["-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", str(work / "pytest")],
            ["evaluate.py", "--json", str(metrics)],
        ):
            subprocess.run(
                [sys.executable, *args], cwd=ROOT / "backend", env=env, check=True,
                timeout=300,
            )
        result = json.loads(metrics.read_text(encoding="utf8"))
        report = ROOT / ".tmp" / "retrieval-metrics.json"
        report.parent.mkdir(exist_ok=True)
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
        print("Retrieval metrics:", report)
        # Pin the known regression set, not production or answer quality.
        hybrid = result["extended"]["hybrid"]
        if (
            (hybrid["positives"], hybrid["negatives"]) != (28, 12)
            or hybrid["hit_rate_at_1"] < 27 / 28
            or hybrid["mrr_at_3"] < 27 / 28
            or hybrid["false_evidence"] > 3
        ):
            raise SystemExit("Extended hybrid retrieval baseline changed; inspect the report.")


if __name__ == "__main__":
    main()
