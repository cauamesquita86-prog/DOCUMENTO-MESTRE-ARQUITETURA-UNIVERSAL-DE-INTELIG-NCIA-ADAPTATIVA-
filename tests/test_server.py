"""API da vitrine contra um servidor HTTP real em porta efêmera (sem mocks)."""
import http.client
import json
import threading

import pytest

from maestro import server as S


@pytest.fixture()
def srv():
    s = S.MaestroServer(("127.0.0.1", 0))
    th = threading.Thread(target=s.serve_forever, daemon=True)
    th.start()
    yield s
    s.shutdown()
    s.server_close()


def req(srv, method, path, body=None, headers=None, raw=None):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=30)
    h = {"Content-Type": "application/json", "X-Maestro-Request": "1"} if method == "POST" else {}
    h.update(headers or {})
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    payload = r.read()
    c.close()
    try:
        js = json.loads(payload)
    except ValueError:
        js = None
    return r.status, dict(r.getheaders()), js, payload


def cookie(headers):
    return headers["Set-Cookie"].split(";")[0]


def test_static_and_security_headers(srv):
    for path in ("/", "/static/app.js", "/static/app.css"):
        st, h, _, body = req(srv, "GET", path)
        assert st == 200 and body
        assert "default-src 'self'" in h["Content-Security-Policy"] and h["X-Frame-Options"] == "DENY"
        assert "Access-Control-Allow-Origin" not in h
    assert req(srv, "GET", "/../pyproject.toml")[0] == 404
    assert req(srv, "GET", "/static/../server.py")[0] == 404


def test_info_and_health(srv):
    st, _, js, _ = req(srv, "GET", "/api/info")
    assert st == 200 and len(js["scenarios"]) == 7 and "NÃO HÁ" in js["nature"]["llm"]
    assert req(srv, "GET", "/api/health")[2]["ok"]


def test_task_flow_and_session_isolation(srv):
    st, h, js, _ = req(srv, "POST", "/api/task", {"category": "math.arith", "payload": "6 * 7"})
    assert st == 200 and js["expected"] == 42 and js["explain"] and js["decisions"]
    assert "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
    a = cookie(h)
    m = req(srv, "GET", "/api/metrics", headers={"Cookie": a})[2]
    assert len(m["history"]) == 1 and m["counters"]["runs"] == 1 and m["memory"]["integrity"]["chain"]
    other = req(srv, "GET", "/api/metrics")[2]  # visitante novo não vê nada do anterior
    assert other["history"] == [] and other["counters"]["runs"] == 0
    forged = req(srv, "GET", "/api/metrics", headers={"Cookie": "maestro_sid=forjado"})[2]
    assert forged["history"] == []


@pytest.mark.parametrize("body,msg", [
    ({"category": "os.system", "payload": "ls"}, "categoria"),
    ({"category": "math.arith", "payload": "__import__('os')"}, "entrada"),
    ({"category": "math.sort", "payload": "[1, \"a\"]"}, "inteiros"),
    ({"category": "math.arith", "payload": "9" * 1500}, "excede"),
    ({"category": "math.arith"}, "payload"),
    ({"category": 1, "payload": 2}, "payload"),
])
def test_input_validation_rejects(srv, body, msg):
    st, _, js, raw = req(srv, "POST", "/api/task", body)
    assert st == 400 and msg in js["error"]
    assert b"Traceback" not in raw and b"/home" not in raw and b"site-packages" not in raw


def test_post_protections(srv):
    assert req(srv, "POST", "/api/task", {}, headers={"X-Maestro-Request": "0"})[0] == 403
    assert req(srv, "POST", "/api/task", {}, headers={"Origin": "https://evil.example"})[0] == 403
    assert req(srv, "POST", "/api/task", {}, headers={"Content-Type": "text/plain"})[0] == 415
    assert req(srv, "POST", "/api/task", raw=b"x" * (S.MAX_BODY + 1))[0] == 413
    assert req(srv, "POST", "/api/task", raw=b"{nao json")[0] == 400
    assert req(srv, "POST", "/api/task", raw=b"[1,2]")[0] == 400
    assert req(srv, "POST", "/api/admin", {})[0] == 404
    assert req(srv, "POST", "/api/scenario", {"name": "rm -rf /"})[0] == 400
    assert req(srv, "PUT", "/api/task")[0] in (501, 405)


def test_scenario_runs_real_processes(srv):
    st, _, js, _ = req(srv, "POST", "/api/scenario", {"name": "timeout"})
    assert st == 200 and js["metrics"]["killed_process_alive"] is False


def test_busy_returns_503(srv):
    for _ in range(S.MAX_PARALLEL_SCENARIOS):
        srv.scenario_slots.acquire()
    try:
        assert req(srv, "POST", "/api/scenario", {"name": "normal"})[0] == 503
    finally:
        for _ in range(S.MAX_PARALLEL_SCENARIOS):
            srv.scenario_slots.release()


def test_rate_limit_429(srv, monkeypatch):
    monkeypatch.setitem(S.RATE, "api", (3, 60.0))
    codes = [req(srv, "GET", "/api/health")[0] for _ in range(5)]
    assert codes[:3] == [200] * 3 and codes[3:] == [429, 429]


def test_rate_limiter_window_and_sessions_cap(monkeypatch):
    rl = S.RateLimiter()
    lim = S.RATE["scenario"][0]
    assert all(rl.allow("a", "scenario", now=0.0) for _ in range(lim))
    assert not rl.allow("a", "scenario", now=1.0) and rl.allow("b", "scenario", now=1.0)
    assert rl.allow("a", "scenario", now=61.0)
    monkeypatch.setattr(S, "MAX_SESSIONS", 3)
    ss = S.Sessions()
    ids = [ss.get(None)[0] for _ in range(5)]
    assert len(ss) == 3 and len(set(ids)) == 5 and ss.get(ids[0])[0] != ids[0]  # mais antiga despejada


def test_forwarded_for_ignored_by_default(srv, monkeypatch):
    monkeypatch.setitem(S.RATE, "api", (2, 60.0))
    codes = [req(srv, "GET", "/api/health", headers={"X-Forwarded-For": f"10.0.0.{i}"})[0] for i in range(3)]
    assert codes[-1] == 429  # trocar o cabeçalho não contorna o limite
