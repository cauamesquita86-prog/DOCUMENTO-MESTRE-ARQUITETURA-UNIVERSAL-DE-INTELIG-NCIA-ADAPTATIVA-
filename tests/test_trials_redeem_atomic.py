"""Resgate de convite: falha no meio não pode consumir o convite nem deixar conta órfã."""
from __future__ import annotations

import pytest

pytest.importorskip("cryptography")

from maestro.platform.services import Maestro  # noqa: E402

PKG = {"title": "Demo", "summary": "s",
       "items": [{"kind": "problema", "status": "hipótese", "text": "x"}],
       "offer": {"text": "o", "expansions": []}}


@pytest.fixture()
def plat(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    return Maestro(str(tmp_path))


def _owner(plat):
    return plat.store.create_user("dono@x.io", "senha-forte-123")


@pytest.mark.parametrize("fail_on", ["create_user", "plan", "link"])
def test_failure_after_marking_used_rolls_back(plat, monkeypatch, fail_on):
    t, s = plat.trials, plat.store
    inv = t.create(_owner(plat), "Org", 20, 5, PKG)["invite"]
    users_before = s.q("SELECT COUNT(*) AS n FROM users")[0]["n"]
    real_x, real_create = s.x, s.create_user

    def boom_create(*a, **k):
        raise RuntimeError("falha simulada")

    def boom_x(sql, args=()):
        if (fail_on == "plan" and "SET plan='trial'" in sql) or (fail_on == "link" and "SET demo_user=?" in sql):
            raise RuntimeError("falha simulada")
        return real_x(sql, args)

    if fail_on == "create_user":
        monkeypatch.setattr(s, "create_user", boom_create)
    else:
        monkeypatch.setattr(s, "x", boom_x)
    with pytest.raises(RuntimeError):
        t.redeem(inv)
    monkeypatch.setattr(s, "x", real_x)
    monkeypatch.setattr(s, "create_user", real_create)
    row = s.q("SELECT status, demo_user, redeemed, ends FROM trials")[0]
    assert row == {"status": "convite", "demo_user": None, "redeemed": None, "ends": None}
    assert s.q("SELECT COUNT(*) AS n FROM users")[0]["n"] == users_before  # nenhuma conta órfã
    uid, secs = t.redeem(inv)  # o convite continua válido e funciona
    assert uid and secs == 20 * 60
