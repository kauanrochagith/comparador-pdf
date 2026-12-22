"""Guarda segredos (senhas de e-mail, autorizações do Google) cifrados pelo Windows (DPAPI).
Só o mesmo usuário, neste mesmo computador, consegue abrir. Nada é gravado em texto puro."""
from __future__ import annotations

import base64

_ROTULO = b"ComparadorPDF"


def proteger(texto: str) -> str:
    import win32crypt
    return base64.b64encode(win32crypt.CryptProtectData(texto.encode("utf-8"), "ComparadorPDF", _ROTULO, None, None,
                                                        0)).decode("ascii")


def abrir(cifrado: str) -> str:
    """Devolve "" se o segredo foi gravado por outro usuário/computador."""
    import pywintypes
    import win32crypt
    try:
        return win32crypt.CryptUnprotectData(base64.b64decode(cifrado), _ROTULO, None, None, 0)[1].decode("utf-8")
    except (pywintypes.error, ValueError, TypeError):
        return ""
