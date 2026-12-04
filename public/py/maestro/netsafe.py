"""HTTP de saída sem redirecionamento automático.

O ``urllib`` segue 3xx e reenviaria cabeçalhos de credencial (``Authorization``, ``x-api-key``, ``api-key``) ao
destino do redirecionamento, que pode ser outro host. Todo cliente que envia credencial usa ``OPENER``: um 3xx vira
``HTTPError`` e é tratado como falha, nunca seguido.
"""

from __future__ import annotations

import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Não segue redirecionamentos: o urllib repassaria o cabeçalho de credencial a outro host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # vira HTTPError 3xx, tratado por quem chama como falha


OPENER = urllib.request.build_opener(NoRedirect)
