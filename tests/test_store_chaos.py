"""Caos transacional: processos INDEPENDENTES gravam no mesmo banco e são mortos com SIGKILL em pontos aleatórios.

Invariantes verificados após cada rodada (reabrindo o banco, como num reinício):
* ``PRAGMA integrity_check`` = ok;
* atomicidade: cada transação grava 1 chamada E 1 reserva com o mesmo identificador — nunca só uma das duas;
* dinheiro: ``cost_nusd`` == round(cost_est * 1e9) e ``nusd`` == round(usd * 1e9) em TODAS as linhas;
* nenhuma transação confirmada se perde (o contador confirmado por cada processo <= linhas no banco).
"""
import os
import random
import subprocess
import sys
import textwrap
import time


from maestro.platform.store import Store


WORKER = textwrap.dedent('''
    import random, sys, time
    sys.path.insert(0, sys.argv[4])
    from maestro.platform.store import Store
    s, wid, uid = Store(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    log = open(sys.argv[1] + "." + wid + ".ok", "a")  # confirmações em arquivo: o pipe de um processo morto
                                                       # não é confiável no Windows (0 confirmadas lidas)
    rng = random.Random(wid)
    i = 0
    while True:
        i += 1
        tag = f"{wid}-{i}"
        usd = rng.randrange(0, 10**7) / 10**6     # até US$ 10 em micro-dólares
        with s.tx():
            s.x("INSERT INTO calls(run_id, user_id, step, provider, model, status, latency, cost_est, created) "
                "VALUES (?,?,?,?,?,?,?,?,?)", (i, uid, tag, "openai", "m", "ok", 0.0, usd, time.time()))
            if rng.random() < 0.5:
                time.sleep(rng.random() / 200)    # amplia a janela dentro da transação
            s.x("INSERT INTO budget_reservations(token, user_id, usd, created, owner) VALUES (?,?,?,?,?)",
                (tag, uid, usd, time.time(), "chaos"))
        log.write(tag + "\\n")                     # só depois do COMMIT
        log.flush()
''')


def _check(db):
    s = Store(db)
    assert s.q("PRAGMA integrity_check")[0]["integrity_check"] == "ok"
    calls = {r["step"]: r for r in s.q("SELECT step, cost_est, cost_nusd FROM calls")}
    resv = {r["token"]: r for r in s.q("SELECT token, usd, nusd FROM budget_reservations")}
    assert set(calls) == set(resv), "transação parcial: chamada sem reserva ou vice-versa"
    for k, r in calls.items():
        assert r["cost_nusd"] == round(r["cost_est"] * 1e9), k
        assert resv[k]["nusd"] == round(resv[k]["usd"] * 1e9), k
    return s, set(calls)


def test_sigkill_during_transactions_never_corrupts_or_splits(tmp_path):
    db = str(tmp_path / "p.db")
    uid = Store(db).create_user("chaos@x.io", "senha-forte-123")
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
    script = tmp_path / "w.py"
    script.write_text(WORKER)
    rng = random.Random(1234)
    confirmed: set[str] = set()
    kills = 0
    for rnd in range(6):
        procs = [subprocess.Popen([sys.executable, str(script), db, f"r{rnd}w{w}", str(uid), src],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for w in range(4)]
        # A janela aleatória de morte só começa quando todos os processos já partiram (arquivo criado antes do laço)
        # e há ao menos uma transação confirmada: no Windows a partida do Python leva >1 s e uma janela fixa matava
        # os processos antes da 1ª transação (0 confirmadas).
        oks = [f"{db}.r{rnd}w{w}.ok" for w in range(4)]
        deadline = time.time() + 60
        while time.time() < deadline and not (all(os.path.exists(f) for f in oks)
                                              and sum(os.path.getsize(f) for f in oks) > 0):
            time.sleep(0.02)
        time.sleep(0.2 + rng.random() * 0.6)
        for p in procs:
            time.sleep(rng.random() * 0.05)
            p.kill()  # SIGKILL no POSIX, TerminateProcess no Windows
            kills += 1
        for p in procs:
            _, err = p.communicate(timeout=30)
            assert "Traceback" not in err, err[-2000:]
        for f in oks:
            if os.path.exists(f):
                with open(f) as fh:
                    data = fh.read()
                confirmed |= {ln for ln in data.split("\n")[:-1] if ln}  # só linhas completas
        s, rows = _check(db)
        assert confirmed <= rows, f"transações confirmadas perdidas: {sorted(confirmed - rows)[:5]}"
        # dinheiro agregado em inteiro bate com a soma exata das linhas
        assert s.reserved_nusd(uid) == sum(round(r["usd"] * 1e9) for r in s.q("SELECT usd FROM budget_reservations"))
    assert kills == 24 and len(confirmed) > 50
