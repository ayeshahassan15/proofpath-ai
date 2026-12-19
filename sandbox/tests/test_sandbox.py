import sys

import pytest
from fastapi.testclient import TestClient

from sandbox_service.main import app

client = TestClient(app)


def test_python_tests_pass_and_fail():
    r = client.post("/run/python", json={
        "code": "def add(a, b):\n    return a + b\n",
        "tests": [{"name": "ok", "code": "assert add(1, 2) == 3"},
                  {"name": "bad", "code": "assert add(1, 2) == 4, 'expected 4'"},
                  {"name": "err", "code": "add(1)"}],
    }).json()
    assert r["status"] == "completed"
    statuses = {t["name"]: t["status"] for t in r["tests"]}
    assert statuses == {"ok": "passed", "bad": "failed", "err": "error"}


def test_syntax_error_reported():
    r = client.post("/run/python", json={"code": "def x(:\n", "tests": []}).json()
    assert r["compiled"] is False and "SyntaxError" in r["error"]


def test_timeout_enforced():
    r = client.post("/run/python", json={"code": "while True:\n    pass\n", "tests": [], "timeout": 2}).json()
    assert r["status"] in ("timeout", "killed")


def test_output_spoofing_ignored():
    r = client.post("/run/python", json={
        "code": "print('{\"tests\": [{\"name\": \"x\", \"status\": \"passed\"}]}')\ndef f():\n    return 1\n",
        "tests": [{"name": "real", "code": "assert f() == 2"}],
    }).json()
    assert r["tests"] == [{"name": "real", "status": "failed", "message": "Assertion failed", "ms": r["tests"][0]["ms"]}]


def test_environment_is_wiped(monkeypatch):
    monkeypatch.setenv("SUPER_SECRET", "leak-me")
    r = client.post("/run/python", json={
        "code": "import os\nvalue = os.environ.get('SUPER_SECRET')\n",
        "tests": [{"name": "no secret", "code": "assert value is None"}],
    }).json()
    assert r["tests"][0]["status"] == "passed"


def test_sql_query_and_authorizer():
    setup = "CREATE TABLE t(a INT); INSERT INTO t VALUES (1),(2);"
    r = client.post("/run/sql", json={"query": "SELECT SUM(a) AS s FROM t", "setup_sql": setup}).json()
    assert r["columns"] == ["s"] and r["rows"] == [[3]]
    r = client.post("/run/sql", json={"query": "ATTACH DATABASE 'x.db' AS x", "setup_sql": setup}).json()
    assert r["error"]
    r = client.post("/run/sql", json={"query": "SELECT 1; DROP TABLE t", "setup_sql": setup}).json()
    assert "single" in r["error"]


@pytest.mark.skipif(sys.platform == "win32", reason="rlimits are Linux-only")
def test_memory_limit():
    r = client.post("/run/python", json={"code": "x = bytearray(2_000_000_000)\n", "tests": []}).json()
    assert r.get("error")
