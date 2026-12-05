"""N-08: ``python -m maestro bench`` repassa as opções ao benchmark (antes: "unrecognized arguments")."""
import json

from maestro.__main__ import main


def test_bench_subcommand_forwards_leading_options(tmp_path, capsys):
    rc = main(["bench", "--seeds", "1", "--scenarios", "stationary", "--strategies", "rule_based", "adaptive",
               "--out", str(tmp_path)])
    assert rc == 0
    s = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert "stationary" in json.dumps(s)
    assert "adaptive" in capsys.readouterr().out
