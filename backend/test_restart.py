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

    run("-m", "alembic", "upgrade", "head")
    run(
        "-c",
        "import asyncio,rag,runtime; rag.startup(); rag.add('test.md','蓝鲸测试用例'); asyncio.run(runtime.harness.run('你好'))",
    )
    run(
        "-c",
        "import rag,db; assert rag.collection().count()==5; rag.startup(); assert rag.search('蓝鲸测试用例')[0]['name']=='test.md'; assert db.rows(db.Trace)[0].status=='done'; assert db.Session().query(db.Message).count()==2",
    )
