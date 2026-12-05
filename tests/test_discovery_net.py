"""Conectores de rede do Discovery: desligados por padrão, SSRF, redirecionamento, limites e proveniência.
Nenhum teste acessa a internet: o servidor é local (127.0.0.1) e o DNS é injetado."""
import hashlib
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from maestro.discovery.engine import DiscoveryError, JSONFileSource, run
from maestro.discovery.net import Fetcher, NetworkPolicy, NetworkSource

ISSUES = [{"html_url": "https://github.com/acme/app/issues/1", "title": "Processo manual com planilha",
           "body": "retrabalho e atraso", "updated_at": "2026-11-30T10:00:00Z", "state": "open", "labels": []}]


class _H(BaseHTTPRequestHandler):
    routes: dict = {}
    seen: list = []

    def do_GET(self):
        _H.seen.append((self.path, self.headers.get("Host")))
        status, headers, body = _H.routes.get(self.path, (404, {}, b""))
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        if not headers.get("X-No-Length"):
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture()
def server():
    srv = HTTPServer(("127.0.0.1", 0), _H)
    _H.seen = []
    body = json.dumps(ISSUES).encode()
    _H.routes = {"/ok": (200, {"Content-Type": "application/json", "ETag": '"v1"'}, body),
                 "/redir": (302, {"Location": "http://169.254.169.254/latest/meta-data/"}, b""),
                 "/big": (200, {"Content-Type": "application/json"}, b"[" + b"1," * 600 + b"1]"),
                 "/big-nolen": (200, {"Content-Type": "application/json", "X-No-Length": "1", "Connection": "close"},
                                b"[" + b"1," * 600 + b"1]"),
                 "/html": (200, {"Content-Type": "text/html"}, b"<html></html>"),
                 "/obj": (200, {"Content-Type": "application/json"}, b"{}")}
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv.server_address[1], body
    srv.shutdown()
    srv.server_close()


def _local(port, **kw):
    pol = NetworkPolicy(enabled=True, allowed_hosts=("dados.exemplo.test",), allow_http=True, allow_private=True,
                        min_interval_s=0, **kw)
    return Fetcher(pol, resolver=lambda h, p: ["127.0.0.1"]), f"http://dados.exemplo.test:{port}"


@pytest.fixture()
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("tentou acessar a rede")
    monkeypatch.setattr(socket, "create_connection", boom)
    monkeypatch.setattr(socket, "getaddrinfo", boom)
    monkeypatch.setattr(socket.socket, "connect", boom)


def test_default_policy_refuses_before_any_socket(no_network):
    f = Fetcher(NetworkPolicy())
    with pytest.raises(DiscoveryError, match="desabilitada"):
        f.get("https://api.github.com/repos/a/b/issues")
    assert f.audit[0]["ok"] is False and "desabilitada" in f.audit[0]["reason"]


def test_from_env_requires_explicit_flag_and_hosts():
    assert not NetworkPolicy.from_env({}).enabled
    assert not NetworkPolicy.from_env({"MAESTRO_DISCOVERY_NETWORK": "1"}).enabled  # sem hosts: desligado
    assert not NetworkPolicy.from_env({"MAESTRO_DISCOVERY_NETWORK": "true", "MAESTRO_DISCOVERY_HOSTS": "a.b"}).enabled
    p = NetworkPolicy.from_env({"MAESTRO_DISCOVERY_NETWORK": "1", "MAESTRO_DISCOVERY_HOSTS": " API.GitHub.com. ,"})
    assert p.enabled and p.allowed_hosts == ("api.github.com",)


def test_local_offline_pipeline_never_touches_network(no_network, tmp_path):
    p = tmp_path / "d.json"
    p.write_text(json.dumps([{"organization": "Acme", "problem": "planilha manual"}]), encoding="utf-8")
    rep = run([JSONFileSource(p)])
    assert rep.findings and not rep.errors


@pytest.mark.parametrize("url,why", [
    ("http://api.github.com/x", "esquema"),
    ("ftp://api.github.com/x", "esquema"),
    ("https://evil.example/x", "lista de permitidos"),
    ("https://api.github.com.evil.example/x", "lista de permitidos"),
    ("https://user:pw@api.github.com/x", "credencial"),
])
def test_url_policy_refusals(no_network, url, why):
    f = Fetcher(NetworkPolicy(enabled=True, allowed_hosts=("api.github.com",)))
    with pytest.raises(DiscoveryError, match=why):
        f.get(url)


@pytest.mark.parametrize("ips", [["127.0.0.1"], ["10.0.0.5"], ["169.254.169.254"], ["::1"], ["fc00::1"], ["0.0.0.0"],
                                 ["100.64.0.1"], ["192.168.1.1"], ["140.82.112.5", "10.0.0.1"], ["::ffff:127.0.0.1"]])
def test_ssrf_internal_addresses_refused_even_for_allowed_host(no_network, ips):
    f = Fetcher(NetworkPolicy(enabled=True, allowed_hosts=("api.github.com",)), resolver=lambda h, p: ips)
    with pytest.raises(DiscoveryError, match="SSRF"):
        f.get("https://api.github.com/repos/a/b/issues")


def test_dns_failure_is_refused_cleanly(no_network):
    def bad(h, p):
        raise OSError("nxdomain")
    f = Fetcher(NetworkPolicy(enabled=True, allowed_hosts=("api.github.com",)), resolver=bad)
    with pytest.raises(DiscoveryError, match="DNS"):
        f.get("https://api.github.com/x")


def test_http_only_allowed_together_with_private_for_tests():
    with pytest.raises(DiscoveryError):
        NetworkPolicy(enabled=True, allow_http=True)


def test_fetch_pins_validated_ip_records_provenance_and_feeds_engine(server):
    port, body = server
    f, base = _local(port)
    src = NetworkSource(base + "/ok", f, previous_sha256=hashlib.sha256(body).hexdigest())
    rep = run([src])
    assert not rep.errors and rep.findings and rep.findings[0].origin == "network"
    assert "REDE" in rep.findings[0].label
    assert src.provenance["sha256"] == hashlib.sha256(body).hexdigest() and src.provenance["etag"] == '"v1"'
    assert src.provenance["unchanged"] is True  # mesmo conteúdo da coleta anterior (detecção de obsoleto/repetido)
    assert _H.seen == [("/ok", f"dados.exemplo.test:{port}")]  # conectou no IP fixado com o Host original
    assert f.audit[-1]["ok"] and f.audit[-1]["bytes"] == len(body)


@pytest.mark.parametrize("path,why", [("/redir", "redirecionamento"), ("/big", "tamanho"),
                                      ("/big-nolen", "tamanho"), ("/html", "Content-Type"),
                                      ("/nada", "HTTP 404")])
def test_dangerous_or_invalid_responses_refused(server, path, why):
    port, _ = server
    f, base = _local(port, max_bytes=1000)
    with pytest.raises(DiscoveryError, match=why):
        f.get(base + path)
    assert [p for p, _ in _H.seen] == [path]  # redirecionamento NÃO foi seguido


def test_non_list_json_is_reported_not_crashed(server):
    port, _ = server
    f, base = _local(port)
    rep = run([NetworkSource(base + "/obj", f)])
    assert rep.errors and "lista" in rep.errors[0]


def test_request_budget_and_min_interval(server):
    port, _ = server
    pol = NetworkPolicy(enabled=True, allowed_hosts=("dados.exemplo.test",), allow_http=True, allow_private=True,
                        max_requests=2, min_interval_s=5)
    t, slept = {"now": 100.0}, []
    f = Fetcher(pol, resolver=lambda h, p: ["127.0.0.1"], clock=lambda: t["now"], sleep=slept.append)
    url = f"http://dados.exemplo.test:{port}/ok"
    f.get(url)
    t["now"] += 1
    f.get(url)
    assert slept == [4.0]
    with pytest.raises(DiscoveryError, match="limite de requisições"):
        f.get(url)


def test_spoofed_network_origin_still_refused():
    class Fake:
        name, origin = "net:fake", "network"

        def fetch(self):
            raise AssertionError("não pode ser chamada")
    assert run([Fake()]).errors == ["net:fake: origem não permitida"]
