"""Demonstração gratuita: convite único, conta descartável, tempo e teto, rotas fechadas, conversão, limpeza."""

from __future__ import annotations

import os
import sys
import threading
import time

import pytest

pytest.importorskip("cryptography")
sys.path.insert(0, os.path.dirname(__file__))
from test_platform import Client  # noqa: E402

from maestro.platform import app as A  # noqa: E402
from maestro.platform import trials as T  # noqa: E402
from maestro.platform.orchestrator import PlatformError  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402

PW = "senha-forte-123"
PKG = {"title": "Gestão de estoque — Hospital Exemplo", "summary": "Versão demonstrativa.",
       "items": [{"kind": "problema", "status": "declaração", "text": "Rupturas de estoque no centro cirúrgico",
                  "source": "entrevista com a diretoria (2026-11)"},
                 {"kind": "causa", "status": "hipótese", "text": "Pedidos manuais sem ponto de reposição"},
                 {"kind": "funcionalidade", "status": "simulado", "text": "Alerta de reposição por item"},
                 {"kind": "benefício", "status": "estimado", "text": "Menos rupturas (a medir)"}],
       "offer": {"text": "Versão completa integrada ao ERP", "expansions": ["integração ERP", "previsão de demanda"]}}


@pytest.fixture()
def srv(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    s = A.PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path)), None)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def owner(s, email="dono@x.io"):
    c = Client(s)
    assert c.req("POST", "/api/auth/register", {"email": email, "password": PW})[0] == 200
    return c


def create(c, **kw):
    body = {"organization": "Hospital Exemplo", "minutes": 20, "max_ops": 5, "package": PKG} | kw
    st, _, js, _ = c.req("POST", "/api/trials", body)
    assert st == 200, js
    return js


def test_package_honesty_rules():
    bad = [({"kind": "problema", "status": "fato", "text": "x"}, "exige fonte"),
           ({"kind": "benefício", "status": "fato", "text": "x", "source": "s"}, "benefício"),
           ({"kind": "benefício", "status": "medido", "text": "x"}, "exige fonte"),
           ({"kind": "invenção", "status": "hipótese", "text": "x"}, "tipo")]
    for item, msg in bad:
        with pytest.raises(PlatformError, match=msg):
            T.validate_package({"title": "t", "items": [item]})
    assert T.validate_package(PKG)["items"][1]["status"] == "hipótese"


def test_full_trial_flow_isolation_limits_and_conversion(srv):
    o = owner(srv)
    js = create(o)
    tok, tid = js["invite"], js["trial"]["id"]
    assert js["trial"]["status"] == "convite" and "token_hash" not in js["trial"]
    p = Client(srv)
    st, h, d, _ = p.req("POST", "/api/trial/redeem", {"token": tok})
    assert st == 200 and d["demo"]["organization"] == "Hospital Exemplo" and 1190 < d["demo"]["remaining_s"] <= 1200
    assert "HttpOnly" in h["Set-Cookie"]
    assert Client(srv).req("POST", "/api/trial/redeem", {"token": tok})[0] == 400  # uso único
    # rotas fechadas: chaves, chamadas, exportação, autonomia, criação de demonstrações
    for m, path, body in [("POST", "/api/credentials", {"provider": "openai", "api_key": "sk-x"}), ("POST", "/api/run", {}),
                          ("GET", "/api/account/export", None), ("GET", "/api/autonomy", None), ("GET", "/api/trials", None),
                          ("POST", "/api/trials", {"organization": "x"}), ("POST", "/api/account/delete", {})]:
        st, _, r, _ = p.req(m, path, body)
        assert st == 403 and "demonstração" in r["error"], (path, st, r)
    # funcionalidade permitida, isolada do dono
    st, _, r, _ = p.req("POST", "/api/projects", {"name": "teste"})
    assert st == 200
    assert o.req("GET", "/api/projects")[2]["projects"] == []
    # teto de operações (5 POSTs; 1 já usado)
    for _ in range(4):
        assert p.req("POST", f"/api/projects/{r['project']['id']}/memories", {"text": "nota"})[0] == 200
    assert p.req("POST", "/api/projects", {"name": "x"})[0] == 429
    t = o.req("GET", "/api/trials")[2]["trials"][0]
    assert t["status"] == "ativa" and t["ops_used"] == 5
    # fim do tempo → conversão honesta em qualquer rota
    srv.platform.store.x("UPDATE trials SET ends=? WHERE id=?", (time.time() - 1, tid))
    st, _, r, _ = p.req("GET", "/api/trial/demo")
    assert st == 403 and r["trial_ended"]
    c = r["conversion"]
    assert c["benefits_measured"] == [] and c["benefits_not_yet_measured"][0]["status"] == "estimado"
    assert c["offer"]["expansions"] == ["integração ERP", "previsão de demanda"] and c["demonstrated"]
    assert o.req("GET", "/api/trials")[2]["trials"][0]["status"] == "encerrada"
    # após a carência, os dados da demonstração somem
    srv.platform.store.x("UPDATE trials SET ends=? WHERE id=?", (time.time() - T.GRACE_S - 1, tid))
    srv.platform.trials.purge()
    assert p.req("GET", "/api/trial/demo")[0] == 401
    assert srv.platform.store.q("SELECT COUNT(*) AS n FROM users WHERE plan='trial'")[0]["n"] == 0
    assert srv.platform.store.q("SELECT COUNT(*) AS n FROM projects")[0]["n"] == 0


def test_revoke_cuts_access_and_other_owner_cannot_touch(srv):
    o, x = owner(srv), owner(srv, "outro@x.io")
    js = create(o)
    p = Client(srv)
    p.req("POST", "/api/trial/redeem", {"token": js["invite"]})
    assert x.req("POST", f"/api/trials/{js['trial']['id']}/revoke", {})[0] == 400
    assert x.req("GET", "/api/trials")[2]["trials"] == []
    assert o.req("POST", f"/api/trials/{js['trial']['id']}/revoke", {})[2]["trial"]["status"] == "revogada"
    assert p.req("GET", "/api/trial/demo")[0] == 401


def test_bounds_bad_tokens_and_expired_invites(srv):
    o = owner(srv)
    for kw, msg in [({"minutes": 2}, "duração"), ({"minutes": 500}, "duração"), ({"max_ops": 0}, "teto"),
                    ({"package": {"title": "t", "items": []}}, "itens"), ({"organization": ""}, "organização")]:
        st, _, js, _ = o.req("POST", "/api/trials", {"organization": "Org", "minutes": 20, "max_ops": 5, "package": PKG} | kw)
        assert st == 400 and msg in js["error"], (kw, js)
    p = Client(srv)
    for bad in ["", "../../etc", "x" * 200, None]:
        assert p.req("POST", "/api/trial/redeem", {"token": bad})[0] == 400
    js = create(o)
    srv.platform.store.x("UPDATE trials SET invite_expires=? WHERE id=?", (time.time() - 1, js["trial"]["id"]))
    assert p.req("POST", "/api/trial/redeem", {"token": js["invite"]})[0] == 400
    assert o.req("GET", "/api/trials")[2]["trials"][0]["status"] == "expirada"


def test_concurrent_redeem_opens_only_one_demo(srv):
    js = create(owner(srv))
    res = []
    ths = [threading.Thread(target=lambda: res.append(Client(srv).req("POST", "/api/trial/redeem",
                                                                         {"token": js["invite"]})[0])) for _ in range(8)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    assert sorted(res).count(200) == 1
    assert srv.platform.store.q("SELECT COUNT(*) AS n FROM users WHERE plan='trial'")[0]["n"] == 1


def test_owner_account_deletion_removes_trials_and_demo_accounts(srv):
    o = owner(srv)
    js = create(o)
    Client(srv).req("POST", "/api/trial/redeem", {"token": js["invite"]})
    uid = srv.platform.store.q("SELECT id FROM users WHERE email='dono@x.io'")[0]["id"]
    srv.platform.store.delete_user(uid)
    assert srv.platform.store.q("SELECT COUNT(*) AS n FROM trials")[0]["n"] == 0
    assert srv.platform.store.q("SELECT COUNT(*) AS n FROM users")[0]["n"] == 0


def test_demo_account_cannot_create_trials_directly(srv):
    t = srv.platform.trials
    demo_uid, _ = t.redeem(create(owner(srv))["invite"])
    with pytest.raises(PlatformError, match="não criam"):
        t.create(demo_uid, "x", 20, 5, PKG)
