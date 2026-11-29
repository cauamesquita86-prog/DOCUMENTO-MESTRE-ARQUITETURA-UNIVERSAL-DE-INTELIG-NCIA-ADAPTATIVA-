"""Cofre de credenciais.

* Chaves de API são cifradas com Fernet (AES-128-CBC + HMAC-SHA256, biblioteca ``cryptography``).
* A chave mestra NUNCA fica no banco: vem de ``MAESTRO_MASTER_KEY`` ou de um arquivo ``master.key``
  com permissão 0600 no diretório de dados.
* O texto cifrado contém o id do usuário dono; decifrar com outro usuário falha (impede trocar
  ciphertexts entre contas no banco).
* A chave em claro só existe em memória durante a chamada ao provedor; nunca volta ao navegador.
"""

from __future__ import annotations

import json
import os
import stat

try:
    from cryptography.fernet import Fernet, InvalidToken
except ImportError as exc:  # pragma: no cover
    raise ImportError('a plataforma requer o extra "platform": pip install -e ".[platform]"') from exc


class VaultError(RuntimeError):
    pass


class Vault:
    def __init__(self, data_dir: str, allow_create: bool = True):
        env = os.environ.get("MAESTRO_MASTER_KEY")
        if env:
            key = env.encode()
        else:
            path = os.path.join(data_dir, "master.key")
            if not os.path.exists(path):
                if not allow_create:
                    raise VaultError(
                        f"chave mestra ausente ({path}), mas o banco já tem chaves de API cifradas. Restaure o arquivo "
                        "master.key do seu backup (ou defina MAESTRO_MASTER_KEY). Se ela foi perdida de vez, rode "
                        "'python -m maestro platform-admin forget-credentials' para apagar as chaves ilegíveis e "
                        "cadastrá-las de novo.")
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(Fernet.generate_key())
            if os.name == "posix" and stat.S_IMODE(os.stat(path).st_mode) & 0o077:
                raise VaultError(f"permissão insegura em {path}: use chmod 600")
            with open(path, "rb") as f:
                key = f.read().strip()
        try:
            self._f = Fernet(key)
        except (ValueError, TypeError):
            raise VaultError("chave mestra inválida (esperado Fernet base64 de 32 bytes)") from None

    def seal(self, user_id: int, secret: str) -> bytes:
        return self._f.encrypt(json.dumps({"u": user_id, "s": secret}).encode())

    def open(self, user_id: int, blob: bytes) -> str:
        try:
            d = json.loads(self._f.decrypt(blob))
        except (InvalidToken, ValueError):
            raise VaultError("credencial ilegível (chave mestra trocada ou dado corrompido)") from None
        if d.get("u") != user_id:
            raise VaultError("credencial não pertence a este usuário")
        return d["s"]


def hint(secret: str) -> str:
    """Só os 4 últimos caracteres, para o usuário reconhecer a chave."""
    return ("…" + secret[-4:]) if len(secret) >= 12 else "…"
