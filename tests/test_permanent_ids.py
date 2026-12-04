"""Ids que nunca se repetem (migração v6) e referências presas ao provedor.

Defeito de origem (reproduzido): o SQLite reaproveitava o id do último registro apagado; uma equipe salva com a conexão
OpenAI nº 2 passava a rodar, sem aviso, numa conexão Anthropic criada depois com o mesmo nº 2."""

import json
import os
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from maestro.platform import store as store_mod  # noqa: E402
from maestro.platform.services import Maestro, PlatformError  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    sim = Simulator()
    (tmp_path / "d").mkdir()
    m = Maestro(str(tmp_path / "d"))
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    yield m, uid, sim
    sim.close()


def conn(m, uid, sim, provider, label):
    return m.connect(uid, provider, label, f"sim-{provider}-key-123456", sim.base_url(provider), trusted_base=True)


def test_deleted_connection_id_is_never_reused_and_old_team_is_invalidated(env):
    m, uid, sim = env
    conn(m, uid, sim, "openai", "a")
    c2 = conn(m, uid, sim, "openai", "b")
    model = c2["models"][0]["id"]
    team = m.save_team(uid, "equipe", {"flow": "sequential", "steps": [{"credential_id": c2["id"], "model": model}]})
    wf = m.save_workflow(uid, "wf", {"steps": [{"id": "s1", "type": "model", "prompt": "oi",
                                               "target": {"credential_id": c2["id"], "model": model}}]})
    m.disconnect(uid, c2["id"])
    c3 = conn(m, uid, sim, "anthropic", "c")
    assert c3["id"] > c2["id"], "o id de uma conexão apagada foi reaproveitado"
    with pytest.raises(PlatformError, match="conexão não encontrada"):  # referência antiga continua inválida
        m.run(uid, {"mode": "team", "team_id": team["id"], "prompt": "oi", "confirm_unknown_cost": True})
    spec = json.loads(m.store.q("SELECT spec FROM teams WHERE id=?", (team["id"],))[0]["spec"])
    assert spec["steps"][0]["provider"] == "openai"
    wspec = json.loads(m.store.q("SELECT spec FROM workflows WHERE id=?", (wf["id"],))[0]["spec"])
    assert wspec["steps"][0]["target"]["provider"] == "openai"
    # nada foi enviado para a conexão Anthropic
    assert m.store.q("SELECT COUNT(*) n FROM calls WHERE user_id=? AND provider='anthropic'", (uid,))[0]["n"] == 0


def test_reference_pinned_to_another_provider_is_refused(env):
    """Uma referência antiga (salva antes da v6, quando o id já tinha sido reaproveitado) é recusada pelo provedor."""
    m, uid, sim = env
    c = conn(m, uid, sim, "anthropic", "an")
    model = c["models"][0]["id"]
    spec = {"flow": "sequential", "steps": [{"credential_id": c["id"], "provider": "openai", "model": model,
                                             "role": None, "instructions": None}], "consolidator": None}
    tid = m.store.x("INSERT INTO teams(user_id, name, spec, created) VALUES (?,?,?,?)", (uid, "velha", json.dumps(spec), 0))
    with pytest.raises(PlatformError, match="outro provedor"):
        m.run(uid, {"mode": "team", "team_id": tid, "prompt": "oi", "confirm_unknown_cost": True})
    assert m.store.q("SELECT COUNT(*) n FROM calls WHERE user_id=?", (uid,))[0]["n"] == 0


def _v5_database(path: Path) -> None:
    """Banco no formato v5 (tabelas SEM AUTOINCREMENT), como os das instalações existentes."""
    db = sqlite3.connect(path)
    db.executescript(store_mod.SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT,", "INTEGER PRIMARY KEY,"))
    db.execute("INSERT INTO meta VALUES ('schema', '5')")
    db.execute("INSERT INTO users(id, email, pw, created) VALUES (1, 'a@x.io', 'x', 0)")
    for cid, prov in ((1, "openai"), (2, "anthropic"), (5, "gemini")):
        db.execute("INSERT INTO credentials(id, user_id, provider, label, secret, hint, models, created) "
                   "VALUES (?,1,?,?,x'00','abcd','[]',0)", (cid, prov, f"c{cid}"))
    team = {"flow": "sequential", "steps": [{"credential_id": 2, "model": "m"}, {"credential_id": 99, "model": "m"}],
            "consolidator": {"credential_id": 1, "model": "m"}}
    db.execute("INSERT INTO teams(id, user_id, name, spec, created) VALUES (3, 1, 't', ?, 0)", (json.dumps(team),))
    wf = {"steps": [{"id": "s", "type": "model", "prompt": "p", "target": {"credential_id": 5, "model": "m"}},
                    {"id": "a", "type": "model", "prompt": "p", "target": "auto"}]}
    db.execute("INSERT INTO workflows(id, user_id, name, spec, created, updated) VALUES (4, 1, 'w', ?, 0, 0)", (json.dumps(wf),))
    db.commit()
    db.close()


def _snapshot(path: Path) -> dict:
    db = sqlite3.connect(path)
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                                        "AND name != 'meta' ORDER BY name")]
    out = {t: sorted(db.execute(f'SELECT * FROM "{t}"').fetchall()) for t in tables if t not in ("teams", "workflows")}
    out["_indexes"] = sorted(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"))
    db.close()
    return out


def test_migration_v6_on_a_copy_preserves_data_and_makes_ids_permanent(tmp_path):
    path = tmp_path / "platform.sqlite3"
    _v5_database(path)
    before = _snapshot(path)
    s = store_mod.Store(str(path))
    assert s.q("SELECT value FROM meta WHERE key='schema'")[0]["value"] == "6"
    assert s.q("PRAGMA integrity_check")[0]["integrity_check"] == "ok"
    after = _snapshot(path)
    assert after == before, "a migração alterou dados, linhas ou índices"
    sqls = {r["name"]: r["sql"] for r in s.q("SELECT name, sql FROM sqlite_master WHERE type='table'")}
    assert all("AUTOINCREMENT" in sqls[t] for t in ("credentials", "teams", "workflows", "mave_projects", "projects", "users"))
    team = json.loads(s.q("SELECT spec FROM teams WHERE id=3")[0]["spec"])
    assert [st.get("provider") for st in team["steps"]] == ["anthropic", None]  # conexão 99 não existe: fica sem provedor
    assert team["consolidator"]["provider"] == "openai"
    wf = json.loads(s.q("SELECT spec FROM workflows WHERE id=4")[0]["spec"])
    assert wf["steps"][0]["target"]["provider"] == "gemini" and wf["steps"][1]["target"] == "auto"
    # o maior id (5) é apagado: o próximo NÃO é 5
    s.x("DELETE FROM credentials WHERE id=5")
    new = s.x("INSERT INTO credentials(user_id, provider, label, secret, hint, models, created) "
              "VALUES (1,'xai','n',x'00','abcd','[]',0)")
    assert new == 6
    s.close()
    s2 = store_mod.Store(str(path))  # reabrir não migra de novo nem perde nada
    assert s2.q("SELECT value FROM meta WHERE key='schema'")[0]["value"] == "6"
    assert s2.q("SELECT COUNT(*) n FROM credentials")[0]["n"] == 3
    s2.close()


def test_migration_v6_failure_rolls_back_to_v5_intact(tmp_path, monkeypatch):
    path = tmp_path / "platform.sqlite3"
    _v5_database(path)
    before = _snapshot(path)

    def boom(db):
        store_mod._migrate_v6_permanent_ids(db)  # faz todo o trabalho…
        raise RuntimeError("falha simulada no fim da migração")  # …e falha antes do COMMIT
    monkeypatch.setitem(store_mod.MIGRATIONS, 6, [boom])
    with pytest.raises(RuntimeError, match="falha simulada"):
        store_mod.Store(str(path))
    db = sqlite3.connect(path)
    assert db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0] == "5"
    assert "AUTOINCREMENT" not in db.execute("SELECT sql FROM sqlite_master WHERE name='credentials'").fetchone()[0]
    db.close()
    assert _snapshot(path) == before, "o ROLLBACK não restaurou o estado v5"


def test_fresh_install_uses_permanent_ids(tmp_path):
    s = store_mod.Store(str(tmp_path / "novo.sqlite3"))
    assert s.q("SELECT value FROM meta WHERE key='schema'")[0]["value"] == str(store_mod.SCHEMA_VERSION)
    assert "AUTOINCREMENT" in s.q("SELECT sql FROM sqlite_master WHERE name='credentials'")[0]["sql"]
    s.close()
    assert os.path.exists(tmp_path / "novo.sqlite3")
