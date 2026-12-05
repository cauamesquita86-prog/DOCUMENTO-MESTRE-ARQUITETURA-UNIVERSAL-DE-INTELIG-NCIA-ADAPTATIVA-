"""Conectores de REDE do motor de descoberta — desligados por padrão.

Nada aqui acessa a internet sem uma ``NetworkPolicy`` com ``enabled=True`` construída explicitamente pelo operador
(ou ``NetworkPolicy.from_env()`` com ``MAESTRO_DISCOVERY_NETWORK=1`` e uma lista de hosts). Sem isso, toda tentativa
falha ANTES de abrir qualquer socket.

Proteções (cada uma testada em ``tests/test_discovery_net.py``, sem rede real):

* só ``https`` (``allow_http`` existe apenas para testes locais e exige ``allow_private``);
* host na lista de permitidos (comparação exata, minúsculas);
* resolução DNS validada: rejeita loopback, rede privada, link-local, multicast, reservado e não especificado (SSRF);
* conexão FIXADA no IP validado (sem segunda resolução: impede DNS rebinding); SNI e certificado validados pelo
  nome do host;
* redirecionamentos nunca seguidos (3xx = erro);
* limites: tamanho da resposta, tempo, número de requisições por fonte e intervalo mínimo entre elas;
* resposta validada (JSON; ``Content-Type`` JSON) e proveniência registrada: URL, status, SHA-256 do corpo,
  ``ETag``/``Last-Modified``, instante; registro de auditoria de cada tentativa (inclusive recusas).
"""
from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import os
import socket
import ssl
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Callable

from .engine import DiscoveryError, RawRecord, _now, github_issue_records

Resolver = Callable[[str, int], list[str]]


def _system_resolver(host: str, port: int) -> list[str]:
    return sorted({ai[4][0] for ai in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)})


@dataclass
class NetworkPolicy:
    enabled: bool = False
    allowed_hosts: tuple[str, ...] = ()
    max_bytes: int = 2_000_000
    timeout_s: float = 15.0
    max_requests: int = 10
    min_interval_s: float = 1.0
    allow_http: bool = False      # SÓ para testes locais
    allow_private: bool = False   # SÓ para testes locais
    user_agent: str = "maestro-discovery/1 (+coleta autorizada pelo operador)"

    def __post_init__(self):
        self.allowed_hosts = tuple(h.strip().lower().rstrip(".") for h in self.allowed_hosts if h.strip())
        if self.allow_http and not self.allow_private:
            raise DiscoveryError("allow_http só é aceito junto com allow_private (uso exclusivo em testes locais)")
        if not (0 < self.max_bytes <= 50_000_000 and 0 < self.timeout_s <= 120 and 0 < self.max_requests <= 1000):
            raise DiscoveryError("limites de rede fora do intervalo")

    @classmethod
    def from_env(cls, env: dict | None = None) -> NetworkPolicy:
        env = os.environ if env is None else env
        enabled = env.get("MAESTRO_DISCOVERY_NETWORK", "") == "1"
        hosts = tuple(h for h in env.get("MAESTRO_DISCOVERY_HOSTS", "").split(",") if h.strip())
        return cls(enabled=enabled and bool(hosts), allowed_hosts=hosts)


@dataclass
class Fetch:
    url: str
    status: int
    sha256: str
    nbytes: int
    fetched_at: str
    etag: str | None
    last_modified: str | None
    body: bytes = field(repr=False, default=b"")


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Conecta no IP já validado; SNI e verificação do certificado usam o nome do host."""

    def __init__(self, host, ip, port, timeout, context):
        super().__init__(host, port, timeout=timeout, context=context)
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class Fetcher:
    """Cliente HTTP com a política aplicada. ``audit`` guarda cada tentativa (url, resultado, motivo)."""

    def __init__(self, policy: NetworkPolicy, resolver: Resolver | None = None, clock=time.monotonic, sleep=time.sleep):
        self.policy, self.resolver, self.clock, self.sleep = policy, resolver or _system_resolver, clock, sleep
        self.audit: list[dict] = []
        self._count, self._last = 0, None

    def _refuse(self, url: str, why: str):
        self.audit.append({"url": url, "ok": False, "reason": why, "at": _now()})
        raise DiscoveryError(f"rede recusada ({why}): {url}")

    def check(self, url: str) -> tuple[str, str, int, str]:
        """Valida a URL contra a política e devolve (esquema, host, porta, ip). Não abre socket."""
        pol = self.policy
        if not pol.enabled:
            self._refuse(url, "rede desabilitada por padrão")
        u = urllib.parse.urlsplit(url)
        if u.scheme not in (("https", "http") if pol.allow_http else ("https",)):
            self._refuse(url, "esquema não permitido")
        if u.username or u.password:
            self._refuse(url, "credencial embutida na URL")
        host = (u.hostname or "").lower().rstrip(".")
        if not host or host not in pol.allowed_hosts:
            self._refuse(url, "host fora da lista de permitidos")
        port = u.port or (443 if u.scheme == "https" else 80)
        if self._count >= pol.max_requests:
            self._refuse(url, "limite de requisições atingido")
        try:
            ips = self.resolver(host, port)
        except OSError:
            self._refuse(url, "falha de DNS")
        if not ips:
            self._refuse(url, "falha de DNS")
        for ip in ips:  # TODOS precisam ser públicos: um único endereço interno já recusa
            a = ipaddress.ip_address(ip.split("%")[0])
            if not pol.allow_private and (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast
                                          or a.is_reserved or a.is_unspecified or not a.is_global):
                self._refuse(url, "endereço interno/reservado (SSRF)")
        return u.scheme, host, port, ips[0]

    def get(self, url: str) -> Fetch:
        scheme, host, port, ip = self.check(url)
        pol = self.policy
        if self._last is not None:
            wait = pol.min_interval_s - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        self._count += 1
        self._last = self.clock()
        u = urllib.parse.urlsplit(url)
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        if scheme == "https":
            conn = _PinnedHTTPSConnection(host, ip, port, pol.timeout_s, ssl.create_default_context())
        else:
            conn = _PinnedHTTPConnection(host, ip, port, pol.timeout_s)
        try:
            conn.request("GET", path, headers={"Host": host if port in (80, 443) else f"{host}:{port}",
                                               "User-Agent": pol.user_agent, "Accept": "application/json"})
            r = conn.getresponse()
            if 300 <= r.status < 400:
                self._refuse(url, f"redirecionamento {r.status} não é seguido")
            if r.status != 200:
                self._refuse(url, f"HTTP {r.status}")
            clen = r.getheader("Content-Length")
            if clen and clen.isdigit() and int(clen) > pol.max_bytes:
                self._refuse(url, "resposta acima do limite de tamanho")
            body = r.read(pol.max_bytes + 1)
            if len(body) > pol.max_bytes:
                self._refuse(url, "resposta acima do limite de tamanho")
            ctype = (r.getheader("Content-Type") or "").split(";")[0].strip().lower()
            if ctype not in ("application/json", "application/vnd.github+json"):
                self._refuse(url, f"Content-Type não aceito: {ctype or 'ausente'}")
            f = Fetch(url, r.status, hashlib.sha256(body).hexdigest(), len(body), _now(), r.getheader("ETag"),
                      r.getheader("Last-Modified"), body)
        except (OSError, http.client.HTTPException) as exc:
            self._refuse(url, f"falha de transporte: {type(exc).__name__}")
        finally:
            conn.close()
        self.audit.append({"url": url, "ok": True, "status": f.status, "sha256": f.sha256, "bytes": f.nbytes,
                           "etag": f.etag, "at": f.fetched_at})
        return f


class NetworkSource:
    """Fonte de REDE: baixa JSON de uma URL autorizada e o converte com ``parser`` (padrão: issues do GitHub).
    Proveniência em ``provenance`` (URL, SHA-256, ETag, instante). Cada registro herda ``source_url``/hash."""
    origin = "network"

    def __init__(self, url: str, fetcher: Fetcher, parser: Callable[[list, str, str], list[RawRecord]] = github_issue_records,
                 previous_sha256: str | None = None):
        self.url, self.fetcher, self.parser, self.previous_sha256 = url, fetcher, parser, previous_sha256
        self.provenance: dict | None = None

    @property
    def name(self) -> str:
        return f"net:{urllib.parse.urlsplit(self.url).hostname}{urllib.parse.urlsplit(self.url).path}"

    def fetch(self) -> list[RawRecord]:
        f = self.fetcher.get(self.url)
        try:
            data = json.loads(f.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise DiscoveryError(f"{self.name}: JSON inválido") from None
        if not isinstance(data, list):
            raise DiscoveryError(f"{self.name}: esperado uma lista")
        self.provenance = {"url": f.url, "sha256": f.sha256, "bytes": f.nbytes, "etag": f.etag,
                           "last_modified": f.last_modified, "fetched_at": f.fetched_at,
                           "unchanged": self.previous_sha256 == f.sha256}
        return self.parser(data, self.name, self.origin)
