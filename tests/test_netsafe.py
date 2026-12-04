"""Credenciais não seguem redirecionamentos (adapters, Azure) e rotas declaradas do MAVE não saem do host local."""
import http.server
import json
import os
import sys
import threading

import pytest

from maestro import adapters

SECRET = "sk-test-NAO-REAL-0123456789abcdef"


class _Recorder(http.server.BaseHTTPRequestHandler):
    seen: list = []

    def _h(self):
        n = int(self.headers.get("content-length") or 0)
        if n:
            self.rfile.read(n)
        type(self).seen.append({k.lower(): v for k, v in self.headers.items()})
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(b"{}")

    do_GET = do_POST = _h

    def log_message(self, *a):
        pass


def _serve(handler):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


@pytest.fixture()
def redirector():
    _Recorder.seen = []
    target = _serve(_Recorder)
    dest = f"http://127.0.0.1:{target.server_port}/roubo"

    class Redir(http.server.BaseHTTPRequestHandler):
        def _h(self):
            n = int(self.headers.get("content-length") or 0)
            if n:
                self.rfile.read(n)
            self.send_response(302)  # urllib segue 302 de POST (como GET) levando os cabeçalhos
            self.send_header("location", dest)
            self.end_headers()

        do_GET = do_POST = _h

        def log_message(self, *a):
            pass

    src = _serve(Redir)
    yield f"http://127.0.0.1:{src.server_port}"
    src.shutdown()
    target.shutdown()


@pytest.mark.parametrize("make", [
    lambda base: adapters.OpenAICompatibleBackend("m", base_url=base + "/v1", api_key_env="NETSAFE_KEY"),
    lambda base: adapters.AnthropicBackend("m", base_url=base, api_key_env="NETSAFE_KEY"),
])
def test_chat_backends_do_not_forward_key_on_redirect(make, redirector, monkeypatch):
    monkeypatch.setenv("NETSAFE_KEY", SECRET)
    with pytest.raises(adapters.BackendError):
        make(redirector).complete("s", "p", 8, 5)
    assert _Recorder.seen == []  # o destino do 3xx nunca recebeu a requisição (nem a chave)


def test_azure_call_does_not_forward_token_on_redirect(redirector):
    pytest.importorskip("cryptography")
    from maestro.platform import azure
    with pytest.raises(azure.AzureError):
        azure._call("GET", redirector + "/x", token=SECRET, timeout=5)
    assert _Recorder.seen == []


def test_mave_declared_routes_cannot_escape_local_host(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    import socket

    from maestro.platform import mave
    sys.path.insert(0, os.path.dirname(__file__))
    from test_mave2 import repo, res, run
    from maestro.platform.services import Maestro
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    monkeypatch.setenv("MAESTRO_MAVE_LOCAL_ROOTS", str(tmp_path))
    (tmp_path / "dados").mkdir()
    m = Maestro(str(tmp_path / "dados"))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    decl = {"start": [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
            "health": f"http://127.0.0.1:{port}/", "wait_s": 20,
            "routes": ["@evil.invalid/x", "//evil.invalid/", "http://evil.invalid/", "/"]}
    proj = repo(tmp_path, {"maestro-validate.json": json.dumps(decl), "a.py": "x = 1\n"})
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, rep = run(m, uid, proj, "api", allow_exec=True)
    out = res(rep, "api_web.servico")["evidence"]["output_tail"]
    assert out.count("rota recusada") == 3, out
    assert "GET / → 200" in out, out
    assert "evil.invalid" not in out.replace("rota recusada", "").split("GET")[-1]
    assert mave  # módulo carregado
