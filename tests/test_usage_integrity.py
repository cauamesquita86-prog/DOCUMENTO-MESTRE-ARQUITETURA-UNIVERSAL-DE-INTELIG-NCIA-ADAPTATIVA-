"""Integridade do custo a partir do ``usage`` devolvido pelo provedor (auditoria extrema, 2026-12-05).

Antes: tokens_in/tokens_out vinham do JSON do provedor sem validação. ``prompt_tokens`` negativo gerava custo
NEGATIVO, que REDUZIA o gasto registrado (orçamento do usuário e teto global contornáveis por um endpoint
compatível com OpenAI configurado pelo próprio usuário). E sem ``usage`` a chamada entrava com custo 0.
"""
import pytest

pytest.importorskip("cryptography")
from maestro.platform.orchestrator import Platform  # noqa: E402
from maestro.platform.providers import Provider, Reply  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402


@pytest.fixture(scope="module")
def sim():
    s = Simulator()
    yield s
    s.close()


@pytest.fixture()
def setup(tmp_path, monkeypatch, sim):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    p = Platform(str(tmp_path))
    uid = p.store.create_user("a@x.io", "senha-forte-123")
    c = p.connect(uid, "openai", "oa", "sim-key-SEGREDO-AAAA-1234", sim.base_url("openai"), trusted_base=True)
    p.set_price(uid, "openai", "sim-gpt-a", 1000, 1000)
    p.set_budget(uid, None, None, None, confirm_unknown=True)
    return p, uid, [{"credential_id": c["id"], "model": "sim-gpt-a"}]


def _run_with_usage(monkeypatch, p, uid, t, tin, tout):
    monkeypatch.setattr(Provider, "chat", lambda self, *a, **k: Reply("2", tin, tout, "sim-gpt-a", 0.01))
    r = p.run(uid, {"mode": "single", "prompt": "1+1", "targets": t, "max_tokens": 64})
    return r["steps"][0], p.store.q("SELECT cost_est, cost_known FROM calls WHERE id=?", (r["steps"][0]["call_id"],))[0]


@pytest.mark.parametrize("tin,tout", [(-10**9, 5), (5, -10**9), (float("nan"), 5), (float("inf"), 5), ("123", 5),
                                      (True, 5), (10**13, 5), (1.5, 5)])
def test_invalid_usage_never_lowers_or_zeroes_recorded_spend(setup, monkeypatch, tin, tout):
    p, uid, t = setup
    step, row = _run_with_usage(monkeypatch, p, uid, t, tin, tout)
    assert step["status"] == "ok"
    assert row["cost_est"] > 0 and row["cost_known"] == 0  # estimativa conservadora, marcada como desconhecida
    assert p.store.spent_since(uid, 0) > 0
    assert p.store.spent_nusd_since(0) > 0


def test_missing_usage_is_charged_at_the_estimate_not_zero(setup, monkeypatch):
    p, uid, t = setup
    step, row = _run_with_usage(monkeypatch, p, uid, t, None, None)
    assert row["cost_est"] > 0 and row["cost_known"] == 0 and step["cost_usd"] is None


def test_valid_usage_is_exact_and_known(setup, monkeypatch):
    p, uid, t = setup
    step, row = _run_with_usage(monkeypatch, p, uid, t, 1000, 2000)
    assert row["cost_known"] == 1 and row["cost_est"] == pytest.approx((1000 * 1000 + 2000 * 1000) / 1e6)
