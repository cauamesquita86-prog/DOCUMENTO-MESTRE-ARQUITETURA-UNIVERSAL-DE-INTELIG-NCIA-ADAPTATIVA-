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
    ap.add_argument("--allow-custom-base-url", action="store_true",
                    help="permite endereço de API personalizado (ex.: servidor compatível local); risco de SSRF em servidor público")
