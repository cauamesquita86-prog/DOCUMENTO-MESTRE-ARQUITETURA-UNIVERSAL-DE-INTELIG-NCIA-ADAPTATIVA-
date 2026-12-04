"""Conexão com a conta Microsoft Azure: login (Microsoft Entra ID) e descoberta de recursos e implantações.

Fluxos oficiais usados (sem bibliotecas extras):
* **Código de dispositivo (OAuth 2.0 device authorization grant)** — ideal para o celular: o MAESTRO mostra um código,
  você abre microsoft.com/devicelogin, entra e autoriza. Pede só ``user_impersonation`` do Azure Resource Manager
  (age com as SUAS permissões; nada de permissão administrativa global) + ``offline_access`` (renovação).
* **Credenciais de aplicativo com federação OIDC do GitHub Actions** — sem segredo permanente: o token OIDC do job
  é trocado por um token do Entra ID (``client_assertion``).
* **Azure Resource Manager** — lista assinaturas → contas Cognitive Services (``OpenAI``/``AIServices``) →
  implantações (o que está REALMENTE implantado na sua conta, não o catálogo da Microsoft) e, se você permitir,
  ``listKeys`` para obter a chave do recurso escolhido.

Tokens nunca são gravados em log nem devolvidos à interface; o token de renovação fica cifrado no cofre.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from ..netsafe import OPENER
from typing import Any

from ..redact import redact

ARM = "https://management.azure.com"
LOGIN = "https://login.microsoftonline.com"
ARM_SCOPE = "https://management.azure.com/user_impersonation offline_access"
ARM_DEFAULT_SCOPE = "https://management.azure.com/.default"
COGNITIVE_SCOPE = "https://cognitiveservices.azure.com/.default"
API_SUBS = "2022-12-01"
API_COG = "2023-05-01"
KINDS = ("OpenAI", "AIServices")


class AzureError(RuntimeError):
    pass


def _call(method: str, url: str, form: dict | None = None, token: str | None = None, timeout: float = 30.0) -> dict:
    data = urllib.parse.urlencode(form).encode() if form is not None else (b"" if method == "POST" else None)
    h = {"user-agent": "maestro-platform", "accept": "application/json"}
    if form is not None:
        h["content-type"] = "application/x-www-form-urlencoded"
    if token:
        h["authorization"] = f"Bearer {token}"
    secrets_ = tuple(x for x in (token, *(form or {}).values()) if isinstance(x, str) and len(x) > 12)
    try:
        with OPENER.open(urllib.request.Request(url, data=data, method=method, headers=h), timeout=timeout) as r:
            return json.loads(r.read(4_000_000) or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read(20000) or b"{}")
        except ValueError:
            body = {}
        if isinstance(body, dict) and body.get("error") in ("authorization_pending", "slow_down"):
            return body  # device code ainda esperando o usuário
        body = body if isinstance(body, dict) else {}
        err = body.get("error")
        msg = body.get("error_description") or (err.get("message") if isinstance(err, dict) else "") or ""
        code = err if isinstance(err, str) else ((err or {}).get("code") or "")
        raise AzureError(f"Microsoft respondeu HTTP {exc.code} {code}: {redact(str(msg or ''), secrets_)[:240]}") from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise AzureError(f"falha de rede ao falar com a Microsoft: {type(exc).__name__}") from None


# -- autenticação -------------------------------------------------------------------------------------
def device_start(client_id: str, tenant: str = "organizations") -> dict:
    r = _call("POST", f"{LOGIN}/{urllib.parse.quote(tenant)}/oauth2/v2.0/devicecode", {"client_id": client_id, "scope": ARM_SCOPE})
    if not r.get("device_code"):
        raise AzureError("a Microsoft não iniciou o login por código")
    return r


def device_poll(client_id: str, tenant: str, device_code: str) -> dict:
    """{'pending': True} enquanto o usuário não autorizou; senão os tokens."""
    r = _call("POST", f"{LOGIN}/{urllib.parse.quote(tenant)}/oauth2/v2.0/token",
              {"grant_type": "urn:ietf:params:oauth:grant-type:device_code", "client_id": client_id, "device_code": device_code})
    if r.get("error") in ("authorization_pending", "slow_down"):
        return {"pending": True}
    if not r.get("access_token"):
        raise AzureError("login não concluído")
    return r


def refresh(client_id: str, tenant: str, refresh_token: str, scope: str = ARM_SCOPE) -> dict:
    return _call("POST", f"{LOGIN}/{urllib.parse.quote(tenant)}/oauth2/v2.0/token",
                 {"grant_type": "refresh_token", "client_id": client_id, "refresh_token": refresh_token, "scope": scope})


def github_oidc_token() -> str:
    """Token OIDC do GitHub Actions (só existe dentro de um job com ``permissions: id-token: write``)."""
    url, tok = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"), os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not url or not tok:
        raise AzureError("token OIDC do GitHub indisponível (o workflow precisa de permissions: id-token: write)")
    sep = "&" if "?" in url else "?"
    r = _call("GET", f"{url}{sep}audience=api://AzureADTokenExchange", token=tok)
    if not r.get("value"):
        raise AzureError("o GitHub não emitiu o token OIDC")
    return r["value"]


def client_token(tenant: str, client_id: str, scope: str, secret: str | None = None, assertion: str | None = None) -> str:
    form = {"grant_type": "client_credentials", "client_id": client_id, "scope": scope}
    if assertion:
        form |= {"client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer", "client_assertion": assertion}
    elif secret:
        form["client_secret"] = secret
    else:
        raise AzureError("informe client_secret ou use a federação OIDC")
    r = _call("POST", f"{LOGIN}/{urllib.parse.quote(tenant)}/oauth2/v2.0/token", form)
    if not r.get("access_token"):
        raise AzureError("o Entra ID não emitiu o token")
    return r["access_token"]


# -- descoberta (Azure Resource Manager) --------------------------------------------------------------
def _pages(url: str, token: str, limit: int = 20) -> list[dict]:
    out = []
    for _ in range(limit):
        r = _call("GET", url, token=token)
        out += [x for x in r.get("value", []) if isinstance(x, dict)]
        nxt = r.get("nextLink")
        if not nxt or not str(nxt).startswith(ARM):
            break
        url = nxt
    return out


def _endpoints(acc: dict) -> dict[str, str]:
    props = acc.get("properties") or {}
    eps = props.get("endpoints") or {}
    out = {}
    oai = eps.get("OpenAI Language Model Instance API") or (props.get("endpoint") if acc.get("kind") == "OpenAI" else None)
    inf = eps.get("Azure AI Model Inference API")
    if oai:
        out["azure-openai"] = oai
    if inf:
        out["azure-foundry"] = inf
    return out


def discover(arm_token: str) -> list[dict[str, Any]]:
    """Recursos de IA ACESSÍVEIS com as permissões do token e o que está implantado em cada um."""
    res = []
    for sub in _pages(f"{ARM}/subscriptions?api-version={API_SUBS}", arm_token):
        sid = sub.get("subscriptionId")
        if not sid or sub.get("state") not in (None, "Enabled"):
            continue
        accs = _pages(f"{ARM}/subscriptions/{sid}/providers/Microsoft.CognitiveServices/accounts?api-version={API_COG}", arm_token)
        for acc in accs:
            if acc.get("kind") not in KINDS or not isinstance(acc.get("id"), str):
                continue
            deps = []
            try:
                for d in _pages(f"{ARM}{acc['id']}/deployments?api-version={API_COG}", arm_token):
                    p, mdl = d.get("properties") or {}, ((d.get("properties") or {}).get("model") or {})
                    deps.append({"name": d.get("name"), "model": mdl.get("name"), "version": mdl.get("version"),
                                 "format": mdl.get("format"), "state": p.get("provisioningState"),
                                 "sku": (d.get("sku") or {}).get("name"), "capacity": (d.get("sku") or {}).get("capacity")})
            except AzureError as exc:
                deps = [{"error": str(exc)[:160]}]
            props = acc.get("properties") or {}
            res.append({"id": acc["id"], "name": acc.get("name"), "kind": acc.get("kind"), "location": acc.get("location"),
                        "subscription": sub.get("displayName") or "assinatura", "endpoints": _endpoints(acc),
                        "local_auth_disabled": bool(props.get("disableLocalAuth")), "deployments": deps})
    return res


def list_keys(arm_token: str, resource_id: str) -> str:
    if not resource_id.startswith("/subscriptions/") or ".." in resource_id:
        raise AzureError("identificador de recurso inválido")
    r = _call("POST", f"{ARM}{resource_id}/listKeys?api-version={API_COG}", token=arm_token)
    if not r.get("key1"):
        raise AzureError("a Microsoft não devolveu a chave (sem permissão listKeys ou autenticação local desativada)")
    return r["key1"]
