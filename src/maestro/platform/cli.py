"""Argumentos do comando `platform` (sem dependências: o CLI básico não exige o extra [platform])."""

from __future__ import annotations

import argparse
import os


def add_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--data", default=os.path.expanduser("~/.maestro-platform"), help="diretório de dados (banco e chave mestra)")
    ap.add_argument("--simulator", action="store_true", help="habilita o SIMULADOR LOCAL de provedores (sem chaves reais)")
    ap.add_argument("--no-signup", action="store_true", help="desativa novos cadastros")
    ap.add_argument("--secure-cookie", action="store_true")
    ap.add_argument("--allowed-host", action="append", default=[],
                    help="nome de host aceito além de localhost (proteção contra DNS rebinding; repita para vários)")
    ap.add_argument("--open", action="store_true", help="abre o navegador ao iniciar")
    ap.add_argument("--allow-custom-base-url", action="store_true",
                    help="permite endereço de API personalizado (ex.: servidor compatível local); risco de SSRF em servidor público")


def add_admin_arguments(ap: argparse.ArgumentParser) -> None:
    sub = ap.add_subparsers(dest="admin", required=True)
    r = sub.add_parser("reset-password", help="define nova senha (pede no terminal) e desativa o 2FA da conta")
    r.add_argument("--email", required=True)
    b = sub.add_parser("backup", help="cópia consistente do banco (e aviso sobre a chave mestra)")
    b.add_argument("--dest", required=True)
    s = sub.add_parser("restore", help="restaura um backup (PARE a plataforma antes; o banco atual é preservado)")
    s.add_argument("--src", required=True)
    sub.add_parser("purge", help="apaga memórias expiradas e sessões vencidas")
    sub.add_parser("check", help="verifica dados, chave mestra e integridade do banco")
    sub.add_parser("forget-credentials", help="apaga as chaves de API cifradas (ex.: chave mestra perdida); contas e histórico ficam")
    rp = sub.add_parser("report", help="relatório de diagnóstico SEM segredos (para avaliação independente ou suporte)")
    rp.add_argument("--out", default="maestro-diagnostico.json")
    vr = sub.add_parser("validate-real", help="valida, com SUAS chaves já cadastradas na interface, os provedores reais "
                                              "(autenticação, modelos, tarefa, streaming, cancelamento, erros, custo, orçamento)")
    vr.add_argument("--email", required=True, help="a conta da interface (a senha é pedida no terminal)")
    vr.add_argument("--max-usd", type=float, required=True, help="teto por execução durante a validação (ex.: 0.05)")
    vr.add_argument("--model", action="append", default=[], metavar="PROVEDOR=MODELO",
                    help="modelo a usar num provedor (padrão: o mais barato com preço cadastrado)")
    vr.add_argument("--out", default="maestro-validacao-real.md")
    vr.add_argument("--yes", action="store_true", help="não pedir confirmação de custo")
    vr.add_argument("--include-local", action="store_true", help=argparse.SUPPRESS)  # testes: inclui o simulador
    for p in (r, b, s, sub.choices["purge"], sub.choices["check"], sub.choices["forget-credentials"], rp, vr):
        p.add_argument("--data", default=os.path.expanduser("~/.maestro-platform"))


def admin(a) -> int:
    import getpass
    import shutil
    import sqlite3
    import time

    try:
        from .services import Maestro
    except ImportError as exc:
        print(exc)
        return 2
    if a.admin == "restore":
        db = os.path.join(a.data, "platform.sqlite3")
        if not os.path.isfile(a.src):
            print("backup não encontrado")
            return 1
        try:
            con = sqlite3.connect(f"file:{a.src}?mode=ro", uri=True)
            ok = con.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and bool(
                con.execute("SELECT name FROM sqlite_master WHERE name='users'").fetchone())
            con.close()
        except sqlite3.DatabaseError:
            ok = False
        if not ok:
            print("o backup falhou na verificação de integridade; nada foi alterado")
            return 1
        print("Atenção: a plataforma (python -m maestro platform) deve estar PARADA durante a restauração.")
        if os.path.exists(db):
            keep = f"{db}.antes-da-restauracao-{int(time.time())}"
            shutil.copy2(db, keep)
            print(f"banco atual preservado em {keep}")
        for suffix in ("-wal", "-shm"):
            if os.path.exists(db + suffix):
                os.remove(db + suffix)
        shutil.copy2(a.src, db)
        print("restaurado. As chaves de API só decifram com a MESMA chave mestra (master.key ou MAESTRO_MASTER_KEY).")
        return 0
    if a.admin == "forget-credentials":
        db = os.path.join(a.data, "platform.sqlite3")
        if not os.path.exists(db):
            print("nenhum banco encontrado")
            return 1
        if input("Apagar TODAS as chaves de API cifradas e segredos 2FA? Contas e histórico ficam. Digite APAGAR: ") != "APAGAR":
            print("cancelado")
            return 1
        con = sqlite3.connect(db)
        n = con.execute("DELETE FROM credentials").rowcount
        try:
            con.execute("DELETE FROM azure_links")  # tokens Microsoft cifrados com a chave perdida
            con.execute("DELETE FROM mave_secrets")  # credenciais da validação autônoma
        except sqlite3.OperationalError:
            pass
        con.execute("UPDATE users SET totp_secret=NULL, totp_enabled=0")
        con.commit()
        con.close()
        print(f"{n} chaves apagadas; 2FA desativado. Cadastre as chaves de novo na interface (uma chave mestra nova será criada).")
        return 0
    try:
        m = Maestro(a.data)
    except Exception as exc:
        print(f"não foi possível abrir os dados: {exc}")
        return 1
    try:
        return _admin_cmd(a, m, getpass, time)
    finally:
        m.store.close()  # nunca deixa conexão aberta (importante para restauração e para chamadas no mesmo processo)


def _admin_cmd(a, m, getpass, time) -> int:
    if a.admin == "reset-password":
        pw = getpass.getpass("nova senha: ")
        if pw != getpass.getpass("repita: "):
            print("as senhas não conferem")
            return 1
        try:
            m.admin_reset_password(a.email, pw)
        except ValueError as exc:
            print(exc)
            return 1
        print("senha redefinida; sessões encerradas; 2FA desativado (ative de novo na interface)")
        return 0
    if a.admin == "backup":
        m.store.backup(a.dest)
        if os.name == "posix":
            os.chmod(a.dest, 0o600)
        print(f"backup gravado em {a.dest}. Guarde também a chave mestra ({os.path.join(a.data, 'master.key')} ou "
              "MAESTRO_MASTER_KEY) em local SEPARADO: sem ela as chaves de API não podem ser decifradas.")
        return 0
    if a.admin == "purge":
        n = m.purge_expired()
        m.store.x("DELETE FROM sessions WHERE expires < ?", (time.time(),))
        print(f"{n} memórias expiradas apagadas; sessões vencidas removidas")
        return 0
    if a.admin == "validate-real":
        from .realcheck import run_validation, to_markdown
        import sys
        # sem terminal (ex.: entrada redirecionada), lê uma linha: no Windows o getpass ignoraria a entrada e travaria
        pw = getpass.getpass("senha da conta: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
        uid = m.store.authenticate(a.email, pw)
        if not uid:
            print("e-mail ou senha incorretos")
            return 1
        if not 0 < a.max_usd <= 5:
            print("--max-usd deve estar entre 0 e 5 (dólares por execução)")
            return 1
        override = dict(x.split("=", 1) for x in a.model if "=" in x)
        print(f"Isto faz chamadas REAIS e pagas (poucos tokens por chamada; teto US$ {a.max_usd} por execução), "
              "a cada provedor conectado.")
        if not a.yes and input("Digite SIM para continuar: ").strip().upper() != "SIM":
            print("cancelado")
            return 1
        rep = run_validation(m, uid, a.max_usd, override, include_local=a.include_local)
        md = to_markdown(rep)
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(md)
        print(md)
        print(f"relatório gravado em {a.out}")
        fails = [c for p in rep["providers"] for c in p["checks"] if c["ok"] is False]
        return 0 if rep["providers"] and not fails else 1
    if a.admin == "report":
        rep = diagnostic_report(m)
        import json
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=1)
        print(f"relatório gravado em {a.out} (sem chaves, e-mails, tarefas ou respostas; revise antes de compartilhar)")
        return 0
    ok = m.store.q("PRAGMA integrity_check")[0]["integrity_check"] == "ok"
    n_users = m.store.q("SELECT COUNT(*) AS n FROM users")[0]["n"]
    bad = 0
    for c in m.store.q("SELECT user_id, secret FROM credentials"):
        try:
            m.vault.open(c["user_id"], c["secret"])
        except Exception:
            bad += 1
    print(f"banco íntegro: {ok}; contas: {n_users}; credenciais que não decifram com a chave mestra atual: {bad}")
    return 0 if ok and not bad else 1


def diagnostic_report(m) -> dict:
    """Só contagens e estados agregados. Nunca: chaves (nem a dica), e-mails, tarefas, respostas, nomes de conexão."""
    import platform
    import sys

    from .. import __version__
    q = m.store.q
    try:
        import cryptography
        crypto = cryptography.__version__
    except Exception:  # pragma: no cover
        crypto = None
    calls = q("SELECT provider, COUNT(*) AS n, SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END) AS ok, "
              "AVG(latency) AS lat FROM calls GROUP BY provider")
    return {
        "maestro": __version__, "python": sys.version.split()[0], "os": platform.system(), "os_release": platform.release(),
        "machine": platform.machine(), "cryptography": crypto,
        "database_ok": q("PRAGMA integrity_check")[0]["integrity_check"] == "ok",
        "accounts": q("SELECT COUNT(*) AS n FROM users")[0]["n"],
        "connections_by_provider_and_status": q("SELECT provider, status, COUNT(*) AS n FROM credentials GROUP BY provider, status"),
        "calls_by_provider": [{"provider": c["provider"], "calls": c["n"], "ok": c["ok"],
                               "mean_latency_s": round(c["lat"] or 0, 3)} for c in calls],
        "runs_by_mode_and_status": q("SELECT mode, status, COUNT(*) AS n FROM runs GROUP BY mode, status"),
        "note": "sem chaves, e-mails, tarefas, respostas ou nomes de conexão; conexões de simulador aparecem com o provedor imitado",
    }


def _has_table(m, name: str) -> bool:
    return bool(m.store.q("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)))


def entry() -> int:
    """Comando ``maestro-platform`` (instalado pelo pip): mesmo que ``python -m maestro platform``."""
    import sys
    ap = argparse.ArgumentParser(prog="maestro-platform", description="MAESTRO Platform — interface local de orquestração multimodelo")
    add_arguments(ap)
    a = ap.parse_args(sys.argv[1:])
    try:
        from .app import main
    except ImportError as exc:
        print(exc)
        return 2
    return main(a)
