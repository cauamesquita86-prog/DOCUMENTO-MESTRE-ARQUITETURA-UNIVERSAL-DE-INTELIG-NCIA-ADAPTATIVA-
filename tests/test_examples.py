"""Os exemplos documentados no README precisam funcionar."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_quickstart_runs_and_learns():
    spec = importlib.util.spec_from_file_location("quickstart", ROOT / "examples/quickstart.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = mod.main()
    assert out["summary"]["n"] == 200
    assert out["last50"].count("exato") >= 40          # aprendeu a preferir o especialista correto
    assert out["integrity"]["chain"] and out["integrity"]["sqlite"]
