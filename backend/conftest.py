import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(
    DATABASE_URL="sqlite:///" + Path(tmp.name).as_posix() + "/test.db",
    VECTOR_DIR=tmp.name,
    APP_TOKEN="test" * 8,
    CHROMA_HOST="",
    REDIS_URL="",
    LLM_API_KEY="",
    APP_ENV="test",
    TRUST_PROXY="0",
)
import db

db.Base.metadata.create_all(db.engine)

LOGIN = {"username": "demo-user", "password": "fictional-test-password"}
SETUP = {**LOGIN, "setup_code": os.environ["APP_TOKEN"]}


@pytest.fixture
def client():
    from main import app, limits

    limits.clear()
    with db.Session.begin() as s:
        s.query(db.LoginSession).delete()
        s.query(db.User).delete()
    with TestClient(app, headers={"X-MindBridge": "1"}) as client:
        yield client


@pytest.fixture
def api(client):
    assert client.post("/api/auth/setup", json=SETUP).status_code == 201
    return client
