"""N-04: motor de descoberta integrado à plataforma — via Maestro, MACS e HTTP. Dados do usuário (origem 'local');
nenhuma fonte em rede, nenhuma ação externa."""
import pytest

pytest.importorskip("cryptography")
from maestro.platform import macs  # noqa: E402
from maestro.platform.macs import ALLOW  # noqa: E402
from maestro.platform.orchestrator import PlatformError  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402

RECS = [
    {"organization": "Padaria Sol Ltda", "problem": "controle manual em planilha gera retrabalho e atraso",
     "sector": "alimentos", "observed_at": "2026-11-01", "source_url": "https://exemplo.invalid/a"},
    {"organization": "PADARIA SOL", "problem": "controle manual em planilha gera retrabalho e atraso",
     "region": "SP", "observed_at": "2026-11-02"},
    {"organization": "Loja X", "problem": "sem multa e sem reclamação"},           # negação: nenhuma categoria
    {"organization": "", "problem": "sem organização"},                           # descartado
    "não é objeto",                                                                # ignorado
]


@pytest.fixture()
def m(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    return Maestro(str(tmp_path))


@pytest.fixture()
def uid(m):
    return m.store.create_user("dono@x.io", "senha-forte-123")


def test_ingest_dedups_keeps_evidence_and_is_idempotent(m, uid):
    r1 = m.discovery_ingest(uid, RECS, "planilha")
    assert r1["collected"] == 4 and r1["discarded"] == 1 and r1["duplicates_merged"] == 1
    f1 = m.discovery_findings(uid)
    padaria = [f for f in f1 if f["organization"].lower().startswith("padaria")]
    assert len(padaria) == 1 and "processos" in padaria[0]["categories"] and padaria[0]["origin"] == "local"
    m.discovery_ingest(uid, RECS, "planilha")  # regravar não duplica
    assert len(m.discovery_findings(uid)) == len(f1)
    assert any(e["action"] == "discovery.ingest" for e in m.store.q("SELECT action FROM audit WHERE user_id=?", (uid,)))


def test_findings_are_isolated_per_user(m, uid):
    other = m.store.create_user("outro@x.io", "senha-forte-123")
    m.discovery_ingest(uid, RECS)
    assert m.discovery_findings(other) == []


@pytest.mark.parametrize("bad", [None, "texto", {"a": 1}, [{}] * 10_001])
def test_invalid_input_is_refused(m, uid, bad):
    with pytest.raises(PlatformError):
        m.discovery_ingest(uid, bad)


def test_bad_label_is_refused(m, uid):
    with pytest.raises(PlatformError):
        m.discovery_ingest(uid, RECS, "../../etc/passwd")


def test_agents_reach_discovery_only_through_macs(m, uid):
    assert {"descoberta.processar", "descoberta.consultar"} <= set(macs.TOOLS)
    # sem concessão no perfil: negado por padrão
    assert m.macs.execute(uid, "descoberta.processar", "*", {"records": RECS})["effect"] != ALLOW
    assert m.discovery_findings(uid) == []
    p = m.macs.profile(uid)
    p["level"] = 3
    p["tools"].update({"descoberta.processar": ["*"], "descoberta.consultar": ["*"]})
    m.macs.set_profile(uid, p)
    r = m.macs.execute(uid, "descoberta.processar", "*", {"records": RECS[:2], "label": "agente"})
    assert r["effect"] == ALLOW and r["result"]["findings"] == 1
    q = m.macs.execute(uid, "descoberta.consultar", "*", {})
    assert q["result"]["untrusted_data"] is True and q["result"]["findings"][0]["origin"] == "local"
    m.macs.halt(uid, "teste")
    assert m.macs.execute(uid, "descoberta.processar", "*", {"records": RECS})["effect"] != ALLOW


def test_delete_account_removes_discovery_db(m, uid):
    m.discovery_ingest(uid, RECS)
    path = m._discovery_path(uid)
    assert path.exists()
    m.delete_account(uid, "senha-forte-123")
    assert not path.exists()
