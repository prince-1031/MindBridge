"""Run from repo root. Creates a synthetic conversation. Reuse its ID after restart."""

import argparse
import http.cookiejar
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from getpass import getpass

parser = argparse.ArgumentParser()
parser.add_argument("base", nargs="?", default="http://127.0.0.1")
parser.add_argument("--after", help="conversation ID printed before restart")
parser.add_argument(
    "--compose", action="store_true", help="also verify auth, Redis, jobs and MCP"
)
parser.add_argument("--username", help="workspace owner, prompted if omitted")
parser.add_argument(
    "--local", action="store_true", help="isolated check_local.py run only"
)
args = parser.parse_args()
base = urllib.parse.urlsplit(args.base)
if (
    not base.hostname
    or base.username is not None
    or base.query
    or base.fragment
    or (
        base.scheme != "https" and (base.scheme, base.hostname) != ("http", "127.0.0.1")
    )
):
    parser.error("Use HTTPS or loopback")
if args.local and (
    args.compose
    or args.base != "http://127.0.0.1:18018"
    or not os.getenv("MB_SMOKE_PASSWORD")
):
    parser.error("--local is reserved for scripts/check_local.py")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


handlers = [NoRedirect()]
if base.hostname == "127.0.0.1":
    handlers.append(urllib.request.ProxyHandler({}))
opener = urllib.request.build_opener(
    *handlers, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def request(path, data=None):
    headers = {"Content-Type": "application/json", "X-MindBridge": "1"}
    req = urllib.request.Request(
        args.base.rstrip("/") + path,
        headers=headers,
        data=json.dumps(data).encode() if data is not None else None,
    )
    with opener.open(req, timeout=60) as res:
        return json.load(res) if path != "/" else res.read()


def assert_private():
    try:
        request("/api/dashboard")
    except urllib.error.HTTPError as exc:
        assert exc.code == 401
    else:
        raise AssertionError("Dashboard did not require a session")


def sign_in():
    assert_private()
    setup = request("/api/auth/session")["needs_setup"]
    if setup and not args.local:
        parser.error("Finish first-time setup in the browser before testing.")
    credentials = {
        "username": "smoke" if args.local else args.username or input("Username: "),
        "password": os.environ["MB_SMOKE_PASSWORD"]
        if args.local
        else getpass("Password: "),
    }
    if setup:
        credentials["setup_code"] = os.environ["APP_TOKEN"]
    request("/api/auth/setup" if setup else "/api/auth/login", credentials)
    assert request("/api/auth/session")["username"] == credentials["username"]


def verify_compose(cid, history):

    second = request("/api/traces/" + history[2]["trace_id"])
    plan = next(t for t in second["tasks"] if t["agent"] == "CoordinatorAgent")
    assert plan["result"]["memory"]["source"] == "redis"
    print("Auth 401, second turn Redis OK. First answer:", history[1]["origin"])
    if args.after:
        return
    payload = {"text": "生成报告 学习复盘", "key": "smoke-" + cid}
    jid = request("/api/jobs", payload)["id"]
    assert request("/api/jobs", payload)["id"] == jid
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        job = request("/api/jobs/" + jid)
        if job["status"] in ("done", "dead"):
            break
        time.sleep(1)
    assert job["status"] == "done", job["status"]
    calls = request("/api/traces/" + job["trace_id"])["calls"]
    assert [(c["name"], c["status"]) for c in calls] == [("create_report", "done")]
    print("Job deduplication and MCP create_report OK", jid)


assert b"MindBridge" in request("/")
assert request("/health")["status"] == "ok"
sign_in()
try:
    assert request("/api/search", {"text": "睡眠习惯"})
    cid = args.after
    if not cid:
        answer = request("/api/chat", {"text": "睡前可以刷手机吗？"})
        assert answer["sources"] and answer["answer"]
        cid = answer["conversation_id"]
        request("/api/chat", {"text": "还记得上个问题吗", "conversation_id": cid})
    history = request("/api/conversations/" + cid)
    assert len(history) >= 4 and "手机" in history[3]["content"]
    trace = request("/api/traces/" + history[0]["trace_id"])
    assert trace["trace"]["status"] == "done" and len(trace["tasks"]) == 3
    if args.compose:
        verify_compose(cid, history)
finally:
    request("/api/auth/logout", {})
assert_private()
print("Smoke OK. Use --after", cid, "after restart")
