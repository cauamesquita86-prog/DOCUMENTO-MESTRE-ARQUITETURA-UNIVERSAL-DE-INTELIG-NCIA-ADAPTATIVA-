"""Guarda de portabilidade: nada importa módulos só-Unix no nível do módulo nem usa sinais inexistentes no Windows."""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [p for d in ("src", "scripts", "tests") for p in (ROOT / d).rglob("*.py")]
UNIX_ONLY_TOPLEVEL = re.compile(r"^(import (resource|fcntl|termios|pwd|grp)\b|from (resource|fcntl|termios|pwd|grp) import)",
                                re.M)


def test_no_unix_only_module_imports_at_top_level():
    bad = [str(p.relative_to(ROOT)) for p in FILES if UNIX_ONLY_TOPLEVEL.search(p.read_text(encoding="utf-8"))]
    assert bad == [], f"importe dentro de try/except ImportError: {bad}"


def test_no_sigkill_outside_guards():
    # SIGKILL não existe no Windows: use Popen.kill() (TerminateProcess) ou proteja com hasattr
    bad = [str(p.relative_to(ROOT)) for p in FILES
           if "signal.SIGKILL" in p.read_text(encoding="utf-8") and p.name != "test_portability_guard.py"]
    assert bad == [], bad
