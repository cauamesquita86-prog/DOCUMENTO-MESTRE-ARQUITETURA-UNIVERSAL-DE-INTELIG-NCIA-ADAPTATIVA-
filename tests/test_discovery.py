"""Motor de descoberta: pipeline, rastreabilidade, separação fixture/local, idempotência e CLI (sem rede)."""
from __future__ import annotations

import json
import socket
from datetime import datetime, timezone

import pytest

from maestro.__main__ import main
from maestro.discovery import (CSVFileSource, DiscoveryError, FixtureSource, JSONFileSource, Store, classify, org_key,
                               run, source_from_path)

NOW = datetime(2026, 12, 4, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def deny(*a, **k):
        raise AssertionError("o motor de descoberta não pode acessar a rede")
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket.socket, "connect", deny)


def test_org_key_normalizes_accents_case_and_company_suffix():
    assert org_key("Padaria São João LTDA.") == org_key("padaria sao joao") == "padaria sao joao"
    assert org_key("ACME S.A.") == org_key("Acme")


def test_classify_is_deterministic_and_multilingual():
    assert classify("Multa por LGPD e planilha manual") == ["processos", "conformidade"]
    assert classify("legacy system outage") == ["tecnologia"]
    assert classify("tudo bem por aqui") == []


def test_negated_terms_do_not_classify():
    assert classify("Sem multa e nenhuma reclamação registrada") == []
    assert classify("no complaints, but a legacy system outage") == ["tecnologia"]
    assert classify("não há fila; o custo subiu") == ["custos"]
    assert classify("multa recebida, sem atraso") == ["conformidade"]


def test_pipeline_dedupes_across_sources_and_keeps_every_evidence(tmp_path):
    j = tmp_path / "a.json"
    j.write_text(json.dumps([{"organization": "Acme Ltda", "problem": "Retrabalho em planilha manual",
                              "sector": "varejo", "observed_at": "2026-10-01"}]), encoding="utf-8")
    c = tmp_path / "b.csv"
    c.write_text("organization,problem,region\nACME,Atraso por planilha,SP\n", encoding="utf-8")
    rep = run([JSONFileSource(j), CSVFileSource(c)], now=NOW)
    assert rep.collected == 2 and rep.duplicates_merged == 1 and len(rep.findings) == 1
    f = rep.findings[0]
    assert {e.source for e in f.evidence} == {"json:a.json", "csv:b.csv"}
    assert all(len(e.raw_hash) == 16 for e in f.evidence)
    assert f.sector == "varejo" and f.region == "SP"  # a segunda fonte completa o que faltava
    assert f.origin == "local" and not rep.simulated_only


def test_incomplete_records_are_flagged_not_invented_and_unusable_ones_counted(tmp_path):
    rep = run([FixtureSource([{"organization": "X", "problem": "custo alto"}, {"organization": "", "problem": "a"},
                              {"problem": "sem empresa"}, {"organization": "Y", "problem": "x",
                                                            "observed_at": "ontem"}])], now=NOW)
    assert rep.discarded == 2
    x = next(f for f in rep.findings if f.organization == "X")
    assert "sem sector" in x.quality and x.sector is None
    y = next(f for f in rep.findings if f.organization == "Y")
    assert "data inválida" in y.quality and y.observed_at is None


def test_stale_information_is_marked_and_ranked_lower():
    rep = run([FixtureSource([
        {"organization": "Antiga", "problem": "multa fiscal", "observed_at": "2020-01-01"},
        {"organization": "Nova", "problem": "multa fiscal", "observed_at": "2026-11-01"}])], now=NOW)
    old, new = (next(f for f in rep.findings if f.organization == n) for n in ("Antiga", "Nova"))
    assert old.stale and not new.stale and old.relevance < new.relevance


def test_fixture_data_is_always_labelled_simulated():
    rep = run([FixtureSource([{"organization": "Demo", "problem": "fila no atendimento"}])], now=NOW)
    assert rep.simulated_only
    assert rep.findings[0].origin == "fixture" and "SIMULADO" in rep.findings[0].label


def test_broken_source_does_not_hide_others_and_error_is_reported(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{nope", encoding="utf-8")
    rep = run([JSONFileSource(bad), FixtureSource([{"organization": "Z", "problem": "custo"}])], now=NOW)
    assert len(rep.findings) == 1 and rep.errors and "JSON inválido" in rep.errors[0]


def test_unknown_origin_and_format_are_refused(tmp_path):
    class Net:
        name, origin = "http:x", "network"

        def fetch(self):
            raise AssertionError("não pode ser chamada")
    rep = run([Net()], now=NOW)
    assert rep.errors == ["http:x: origem não permitida"]
    with pytest.raises(DiscoveryError):
        source_from_path(tmp_path / "x.xlsx")


def test_control_characters_are_stripped():
    rep = run([FixtureSource([{"organization": "A\x1b[31mB", "problem": "custo\x00 alto"}])], now=NOW)
    assert "\x1b" not in rep.findings[0].organization and "\x00" not in rep.findings[0].problem


def test_store_is_idempotent_and_fixture_hidden_by_default(tmp_path):
    db = tmp_path / "d.sqlite3"
    rep = run([FixtureSource([{"organization": "F", "problem": "custo"}])], now=NOW)
    st = Store(db)
    st.save(rep)
    st.save(rep)
    assert st.runs() == 2
    assert st.findings() == []  # só fixture: não aparece como descoberta real
    rows = st.findings(include_fixture=True)
    assert len(rows) == 1 and len(rows[0]["evidence"]) == 1 and rows[0]["origin"] == "fixture"
    st.close()


def test_local_confirmation_is_never_downgraded_to_fixture(tmp_path):
    st = Store(tmp_path / "d.sqlite3")
    st.save(run([FixtureSource([{"organization": "G", "problem": "custo"}]), ], now=NOW))
    j = tmp_path / "g.json"
    j.write_text(json.dumps([{"organization": "G", "problem": "custo"}]), encoding="utf-8")
    st.save(run([JSONFileSource(j)], now=NOW))
    st.save(run([FixtureSource([{"organization": "G", "problem": "custo"}])], now=NOW))
    rows = st.findings()
    assert len(rows) == 1 and rows[0]["origin"] == "local"
    st.close()


def test_cli_run_and_report(tmp_path, capsys):
    j = tmp_path / "e.json"
    j.write_text(json.dumps([{"organization": "Beta", "problem": "Sistema legado fora do ar"}]), encoding="utf-8")
    db = str(tmp_path / "c.sqlite3")
    assert main(["discovery", "run", str(j), "--db", db, "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["findings"][0]["categories"] == ["tecnologia"] and out["simulated_only"] is False
    assert main(["discovery", "report", "--db", db]) == 0
    assert "Beta" in capsys.readouterr().out
    assert main(["discovery", "run", str(tmp_path / "x.txt"), "--db", db]) == 2


def test_future_date_is_flagged_and_never_counts_as_freshest():
    from maestro.discovery.engine import FixtureSource, run
    recs = [{"organization": "A", "problem": "faturamento manual com erros", "observed_at": "2020-01-01"},
            {"organization": "A", "problem": "faturamento manual com erros", "observed_at": "2099-01-01"}]
    f = run([FixtureSource(recs)]).findings[0]
    assert f.observed_at == "2020-01-01" and f.stale  # a data futura não "rejuvenesce" o achado
    solo = run([FixtureSource(recs[1:])]).findings[0]
    assert "data no futuro" in solo.quality and solo.observed_at is None


@pytest.mark.parametrize("raw,iso", [
    ("2024-01-01T00:00:00.123Z", "2024-01-01T00:00:00.123000+00:00"),
    ("2024-01-01 10:00:00", "2024-01-01T10:00:00+00:00"),
    ("2024-01-01T03:00:00.5-03:00", "2024-01-01T06:00:00.500000+00:00"),
    ("2024-01-01T00:00:00.123456789Z", "2024-01-01T00:00:00.123456+00:00")])
def test_common_iso_timestamps_are_parsed(raw, iso):
    from maestro.discovery.engine import _parse_date
    assert _parse_date(raw).isoformat() == iso


@pytest.mark.parametrize("raw", ["2024-13-01T00:00:00Z", "2024-01-01T25:00:00", "ontem", "2024-01-01T00:00:00+99:00"])
def test_invalid_timestamps_are_still_refused(raw):
    from maestro.discovery.engine import _parse_date
    assert _parse_date(raw) is None


def test_offsets_are_compared_as_instants_not_local_dates():
    from maestro.discovery.engine import FixtureSource, run
    # 01:00+05:00 = 20:00Z do dia 1 (mais ANTIGO); 22:00Z do dia 1 é o mais recente -> data UTC 2024-01-01
    recs = [{"organization": "A", "problem": "faturamento manual", "observed_at": "2024-01-02T01:00:00+05:00"},
            {"organization": "A", "problem": "faturamento manual", "observed_at": "2024-01-01T22:00:00Z"}]
    for order in (recs, recs[::-1]):
        assert run([FixtureSource(order)]).findings[0].observed_at == "2024-01-01"
    same = [{"organization": "B", "problem": "estoque", "observed_at": "2024-01-01T23:30:00-03:00"}]
    assert run([FixtureSource(same)]).findings[0].observed_at == "2024-01-02"  # 02:30Z


def _rec(obs, org="A"):
    return {"organization": org, "problem": "faturamento manual com erros", "observed_at": obs}


def test_same_day_records_keep_the_later_instant_in_any_order():  # N-24
    recs = [_rec("2024-01-01T08:00:00Z"), _rec("2024-01-01T17:30:00.250Z")]
    for order in (recs, recs[::-1]):
        f = run([FixtureSource(order)], now=NOW).findings[0]
        assert f.observed_instant == "2024-01-01T17:30:00.250000+00:00" and f.observed_precision == "instante"


def test_same_instant_with_different_offsets_is_one_instant():
    recs = [_rec("2024-01-01T12:00:00+02:00"), _rec("2024-01-01T10:00:00Z")]
    f = run([FixtureSource(recs)], now=NOW).findings[0]
    assert f.observed_instant == "2024-01-01T10:00:00.000000+00:00"


def test_date_only_never_invents_a_time_and_loses_to_a_real_instant_of_that_day():
    f = run([FixtureSource([_rec("2024-01-01")])], now=NOW).findings[0]
    assert f.observed_instant is None and f.observed_precision == "dia"
    recs = [_rec("2024-01-01"), _rec("2024-01-01T00:00:01Z")]
    for order in (recs, recs[::-1]):
        f = run([FixtureSource(order)], now=NOW).findings[0]
        assert f.observed_precision == "instante" and f.observed_instant.startswith("2024-01-01T00:00:01")


def test_tie_keeps_first_and_future_is_ignored():
    recs = [_rec("2024-01-01T10:00:00Z"), _rec("2024-01-01T07:00:00-03:00"), _rec("2099-01-01T00:00:00Z")]
    f = run([FixtureSource(recs)], now=NOW).findings[0]
    assert f.observed_instant == "2024-01-01T10:00:00.000000+00:00"


def test_store_keeps_latest_instant_and_stale_ages_after_persistence(tmp_path):
    st = Store(tmp_path / "d.db")
    st.save(run([FixtureSource([_rec("2026-12-01T18:00:00Z")])], now=NOW))
    st.save(run([FixtureSource([_rec("2026-12-01T09:00:00Z")])], now=NOW))  # mais antiga, mesmo dia: não regride
    row = st.findings(include_fixture=True, now=NOW)[0]
    assert row["observed_instant"] == "2026-12-01T18:00:00.000000+00:00" and not row["stale"]
    later = datetime(2028, 1, 1, tzinfo=timezone.utc)
    assert st.findings(include_fixture=True, now=later)[0]["stale"]  # envelhece sem nova ingestão
    st.close()


def test_store_migrates_old_database_without_losing_rows(tmp_path):
    import sqlite3
    from maestro.discovery.store import SCHEMA
    p = tmp_path / "old.db"
    db = sqlite3.connect(p)
    db.executescript(SCHEMA)
    db.execute("INSERT INTO findings VALUES ('k','A','p','[]',NULL,NULL,'2020-01-01','[]',0,1.0,'local',1,1)")
    db.commit()
    db.close()
    st = Store(p)
    row = st.findings(now=NOW)[0]
    assert row["key"] == "k" and row["observed_instant"] is None and row["stale"]
    st.close()


def test_github_issues_adapter_contract_offline(tmp_path):
    """Fixture no formato da API REST v3 do GitHub (dados FICTÍCIOS). Sem rede: o teste nega sockets."""
    from pathlib import Path
    from maestro.discovery import GitHubIssuesFileSource
    src = GitHubIssuesFileSource(Path(__file__).parent / "fixtures" / "github_issues_sample.json")
    raw = src.fetch()
    assert [r.data["source_url"].rsplit("/", 1)[-1] for r in raw] == ["12", "12", "7"]  # PR e URL inválida fora
    rep = run([src], now=NOW)
    by = {f.organization: f for f in rep.findings}
    acme = by["acme-ficticia"]
    assert acme.observed_instant == "2026-12-01T09:00:00.000000+00:00"  # N-24: o instante mais recente vence
    assert "processos" in acme.categories and len({e.raw_hash for e in acme.evidence}) == 2
    assert all(e.source_url and e.source_url.startswith("https://github.com/") for e in acme.evidence)
    assert by["outra-ficticia"].stale  # 2020: desatualizado
    st = Store(tmp_path / "g.db")
    st.save(rep)
    st.save(run([src], now=NOW))  # idempotente: mesma evidência não duplica
    assert st.runs() == 2 and len(st.findings()) == 2


def test_github_issues_adapter_rejects_wrong_shape(tmp_path):
    from maestro.discovery import GitHubIssuesFileSource
    p = tmp_path / "x.json"
    p.write_text('{"message": "Not Found"}', encoding="utf-8")  # resposta de erro da API
    with pytest.raises(DiscoveryError):
        GitHubIssuesFileSource(p).fetch()
