"""Regressões de segurança/compatibilidade da v0.8."""
import http.client
import http.server
import json
import threading

import pytest

from maestro.server import MaestroServer, host_allowed


@pytest.mark.parametrize("host,ok", [
    ("127.0.0.1:8000", True), ("localhost:8000", True), ("[::1]:8000", True), ("127.0.0.1", True),
    ("evil.example:8000", False), ("127.0.0.1.evil.example:8000", False), ("localhost:9999", False), ("", False),
    (None, False), ("LOCALHOST:8000", True)])
def test_host_allowlist(host, ok):
    assert host_allowed(host, 8000) is ok


def test_regression_dns_rebinding_blocked_on_both_servers(tmp_path, monkeypatch):
    """Antes: Origin igual ao Host era aceito; com DNS rebinding o atacante controla os dois."""
    s = MaestroServer(("127.0.0.1", 0))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1])
        c.request("POST", "/api/task", json.dumps({"category": "math.arith", "payload": "1+1"}),
                  {"Host": f"atacante.example:{s.server_address[1]}", "Origin": f"http://atacante.example:{s.server_address[1]}",
                   "Content-Type": "application/json", "X-Maestro-Request": "1"})
        r = c.getresponse()
        assert r.status == 403 and b"rebinding" in r.read()
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1])  # servidor fechou a conexão recusada
        c.request("GET", "/api/health", headers={"Host": f"127.0.0.1:{s.server_address[1]}"})
        assert c.getresponse().status == 200
    finally:
        s.shutdown()
        s.server_close()
    pytest.importorskip("cryptography")
    from maestro.platform.app import PlatformServer
    from maestro.platform.services import Maestro
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    p = PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path)), allowed_hosts=("maestro.lan",))
    threading.Thread(target=p.serve_forever, daemon=True).start()
    try:
        port = p.server_address[1]
        for host, code in ((f"atacante.example:{port}", 403), (f"maestro.lan:{port}", 200), (f"localhost:{port}", 200)):
            c = http.client.HTTPConnection("127.0.0.1", port)
            c.request("GET", "/api/meta", headers={"Host": host})
            assert c.getresponse().status == code, host
    finally:
        p.shutdown()
        p.server_close()


def test_regression_gemini_invalid_key_is_auth_error():
    """Verificado na API real: Gemini responde chave inválida com HTTP 400 + API_KEY_INVALID (não 401)."""
    pytest.importorskip("cryptography")
    from maestro.platform.providers import PROVIDERS, AuthError, Provider

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            b = json.dumps({"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.",
                                      "status": "INVALID_ARGUMENT", "details": [{"reason": "API_KEY_INVALID"}]}}).encode()
            self.send_response(400)
            self.send_header("content-length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with pytest.raises(AuthError):
            Provider(PROVIDERS["gemini"], "chave-errada-xyz", f"http://127.0.0.1:{srv.server_address[1]}").list_models()
    finally:
        srv.shutdown()


def test_regression_rejected_post_closes_connection():
    """Antes: recusa antes de ler o corpo mantinha a conexão; o corpo não lido virava a "próxima requisição"."""
    s = MaestroServer(("127.0.0.1", 0))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1])
        c.request("POST", "/api/task", b'{"x": 1}', {"Content-Type": "application/json"})  # sem X-Maestro-Request
        r = c.getresponse()
        r.read()
        assert r.status == 403 and r.getheader("Connection", "").lower() == "close"
    finally:
        s.shutdown()
        s.server_close()
