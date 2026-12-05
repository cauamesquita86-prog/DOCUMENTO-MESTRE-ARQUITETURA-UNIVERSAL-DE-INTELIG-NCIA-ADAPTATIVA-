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


_CRASH = r'''
import os, sys
from maestro.platform.services import Maestro
plat = Maestro(sys.argv[1])
s = plat.store
real = s.x
def x(sql, args=()):
    r = real(sql, args)
    if "SET demo_user=?" in sql:
        os._exit(17)  # morte abrupta DEPOIS de criar a conta e ANTES do COMMIT: sem finally, sem except
    return r
s.x = x
plat.trials.redeem(sys.argv[2])
'''


def test_process_killed_mid_redeem_leaves_invite_intact(tmp_path, monkeypatch):
    import os
    import subprocess
    import sys
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    plat = Maestro(str(tmp_path))
    inv = plat.trials.create(_owner(plat), "Org", 20, 5, PKG)["invite"]
    users = plat.store.q("SELECT COUNT(*) AS n FROM users")[0]["n"]
    plat.store.close()
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [os.path.join(os.path.dirname(__file__), "..", "src"),
                                                                       os.environ.get("PYTHONPATH")]))}
    env.pop("MAESTRO_MASTER_KEY", None)
    rc = subprocess.run([sys.executable, "-c", _CRASH, str(tmp_path), inv], env=env, timeout=60).returncode
    assert rc == 17  # morreu mesmo, no ponto escolhido
    plat = Maestro(str(tmp_path))  # reabre: o SQLite descarta a transação não confirmada
    row = plat.store.q("SELECT status, demo_user FROM trials")[0]
    assert row == {"status": "convite", "demo_user": None}
    assert plat.store.q("SELECT COUNT(*) AS n FROM users")[0]["n"] == users
    uid, _ = plat.trials.redeem(inv)  # e o convite continua utilizável
    assert plat.trials.is_trial_user(uid)


def test_concurrent_redeems_open_exactly_one_demo(plat):
    import threading
    inv = plat.trials.create(_owner(plat), "Org", 20, 5, PKG)["invite"]
    ok, errs, go = [], [], threading.Barrier(8)

    def worker():
        go.wait()
        try:
            ok.append(plat.trials.redeem(inv))
        except Exception as exc:  # noqa: BLE001
            errs.append(type(exc).__name__)
    th = [threading.Thread(target=worker) for _ in range(8)]
    for t in th:
        t.start()
    for t in th:
        t.join(30)
    assert len(ok) == 1 and len(errs) == 7 and set(errs) == {"PlatformError"}
    assert plat.store.q("SELECT COUNT(*) AS n FROM users WHERE plan='trial'")[0]["n"] == 1


def test_repeated_redeem_is_refused_and_changes_nothing(plat):
    inv = plat.trials.create(_owner(plat), "Org", 20, 5, PKG)["invite"]
    plat.trials.redeem(inv)
    before = plat.store.q("SELECT * FROM trials")
    with pytest.raises(Exception, match="já usado"):
        plat.trials.redeem(inv)
    assert plat.store.q("SELECT * FROM trials") == before


def test_delete_user_is_all_or_nothing(plat, monkeypatch):
    s = plat.store
    uid = _owner(plat)
    plat.trials.create(uid, "Org", 20, 5, PKG)
    real = s._db

    class Boom:
        def __init__(self, db):
            self.db = db

        def execute(self, sql, *a):
            if sql.startswith("DELETE FROM users"):
                raise RuntimeError("queda simulada no fim da exclusão")
            return self.db.execute(sql, *a)
    monkeypatch.setattr(s, "_db", Boom(real))
    with pytest.raises(RuntimeError):
        s.delete_user(uid)
    monkeypatch.setattr(s, "_db", real)
    assert s.q("SELECT COUNT(*) AS n FROM trials")[0]["n"] == 1  # nada foi apagado pela metade
    s.delete_user(uid)
    assert s.q("SELECT COUNT(*) AS n FROM trials")[0]["n"] == 0
