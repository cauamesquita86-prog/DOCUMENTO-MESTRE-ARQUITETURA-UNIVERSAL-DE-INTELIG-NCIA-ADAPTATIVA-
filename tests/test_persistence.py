"""Persistência sob interrupção abrupta e corrupção — processos e arquivos REAIS."""
import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from maestro import AdaptiveRouter, Episode, ExperienceStore
from maestro.memory import CorruptDatabase

SRC = str(Path(__file__).resolve().parents[1] / "src")
WRITER = r"""
import sys, time
sys.path.insert(0, sys.argv[2])
from maestro import Episode, ExperienceStore, AdaptiveRouter
m = ExperienceStore(sys.argv[1])
r = AdaptiveRouter()
i = 0
print("pronto", flush=True)
while True:
    m.record(Episode(f"t{i}", "math.a", "s", 0, True, 1.0, 1.0, 0.1, None, {"s": 0.5}))
    r.update("math.a", "s", 1.0, 1.0, 0.1)
    if i % 50 == 0:
        m.save_snapshot(r, f"v{i}")
    i += 1
"""


@pytest.mark.parametrize("round_", range(3))
def test_abrupt_kill_during_writes_leaves_consistent_database(tmp_path, round_):
    db = str(tmp_path / f"crash{round_}.sqlite3")
    p = subprocess.Popen([sys.executable, "-c", WRITER, db, SRC], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "pronto"
    time.sleep(0.3 + 0.2 * round_)
    if os.name == "posix":
        os.kill(p.pid, signal.SIGKILL)  # sem chance de limpeza
    else:
        p.kill()
    p.wait(10)
    with ExperienceStore(db) as m:
        integ = m.check_integrity()
        assert integ["sqlite"] and integ["chain"], integ
        n = len(m.episodes())
        assert n > 0
        snaps = m.list_snapshots()
        r = AdaptiveRouter()
        m.load_snapshot(r)  # último snapshot comitado é carregável
        m.record(Episode("depois", "math.a", "s", 0, True, 1.0, 1.0, 0.1, None, {}))  # banco segue utilizável
        assert len(m.episodes()) == n + 1 and m.verify_chain() == (True, None)
        assert snaps


def test_garbage_file_raises_clear_error(tmp_path):
    bad = tmp_path / "lixo.sqlite3"
    bad.write_bytes(b"isto nao e um banco sqlite" * 100)
    with pytest.raises(CorruptDatabase, match="restaure"):
        ExperienceStore(str(bad))
    assert bad.read_bytes().startswith(b"isto nao")  # nunca sobrescreve o arquivo corrompido


def test_page_level_corruption_is_detected_and_backup_restores(tmp_path):
    db, bkp = tmp_path / "m.sqlite3", tmp_path / "bkp.sqlite3"
    with ExperienceStore(str(db)) as m:
        for i in range(400):
            m.record(Episode(f"t{i}", "c", "s", 0, True, 1.0, 1, 1, None, {"k": "x" * 50}))
        m.backup(str(bkp))
    con = sqlite3.connect(str(db))
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    raw = bytearray(db.read_bytes())
    for off in range(8192, min(len(raw), 8192 + 4096)):  # danifica uma página de dados
        raw[off] = 0xFF
    db.write_bytes(bytes(raw))
    try:
        m = ExperienceStore(str(db))
        integ = m.check_integrity()
        m.close()
        assert not (integ["sqlite"] and integ["chain"])
    except CorruptDatabase:
        pass  # também aceitável: ilegível já na abertura
    with ExperienceStore(str(bkp)) as r:
        assert r.check_integrity()["chain"] and len(r.episodes()) == 400


def test_regression_integer_costs_do_not_break_hash_chain():
    """Gravar cost/latency como int (ex.: 1) fazia verify_chain() acusar adulteração inexistente."""
    with ExperienceStore() as m:
        m.record(Episode("a", "c", "s", 0, True, 1, 1, 2, None, {}))
        m.record(Episode("b", "c", "s", 1, False, 0, 3, 0, "x", {}))
        assert m.verify_chain() == (True, None)
