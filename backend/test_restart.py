"""Use a new SQL database and independent Python processes."""

import os
import subprocess
import sys
from pathlib import Path


def test_restart(tmp_path):
    env = dict(
        os.environ,
        DATABASE_URL="sqlite:///" + tmp_path.as_posix() + "/restart.db",
        VECTOR_DIR=str(tmp_path / "vec"),
        REDIS_URL="",
        CHROMA_HOST="",
        LLM_API_KEY="",
    )

    def run(*args):
        subprocess.run(
            [sys.executable, *args],
            check=True,
            env=env,
            cwd=Path(__file__).parent,
            timeout=60,
        )

    run("-m", "alembic", "upgrade", "40b2b03d6c71")
    run(
        "-c",
        """import db
with db.Session.begin() as session:
    for number in (1, 3):
        session.add(db.Job(id=str(number), key_hash=str(number),
                           prompt="legacy", attempts=number, status="running"))
""",
    )
    run("-m", "alembic", "upgrade", "head")
    run(
        "-c",
        """import db, job_store
job_store.recover_startup()
with db.Session() as session:
    assert session.get(db.Job, "1").status == "queued"
    assert session.get(db.Job, "3").status == "dead"
    assert session.query(db.JobAttempt).count() == 0
assert job_store.claim_next().number == 2
""",
    )
    run(
        "-c",
        "import asyncio,rag,runtime; rag.startup(); rag.add('test.md','蓝鲸测试用例'); asyncio.run(runtime.harness.run('你好'))",
    )
    run(
        "-c",
        "import rag,db; assert rag.collection().count()==5; rag.startup(); assert rag.search('蓝鲸测试用例')[0]['name']=='test.md'; assert db.rows(db.Trace)[0].status=='done'; assert db.Session().query(db.Message).count()==2",
    )
