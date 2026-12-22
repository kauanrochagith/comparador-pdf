"""Bloqueio da tela do app depois de um tempo sem uso (cobre tudo até digitar a senha).

Se os dados estão protegidos por senha, desbloqueia com a senha dos dados; senão, com uma senha de bloqueio própria.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

import config
from ferramenta_simples import ErroFuncao

OPCOES = {"Desligado": 0, "5 minutos": 5, "10 minutos": 10, "15 minutos": 15, "30 minutos": 30, "1 hora": 60}


def _h(senha: str, sal: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(sal), 200_000).hex()


def preferencias() -> dict:
    p = {"minutos": 0, "sal": "", "hash": ""}
    p.update(config.ler().get("bloqueio") or {})
    return p


def minutos() -> int:
    return int(preferencias().get("minutos") or 0)


def usa_senha_dos_dados() -> bool:
    import cripto
    try:
        return cripto.protegida(config.pasta_dados())
    except OSError:
        return False


def configurar(minutos_: int, senha: str = "", repetir: str = "") -> None:
    p = preferencias()
    if minutos_ and not usa_senha_dos_dados():
        if senha or not p["hash"]:
            if len(senha) < 4:
                raise ErroFuncao("Crie uma senha de desbloqueio com pelo menos 4 caracteres.")
            if senha != repetir:
                raise ErroFuncao("As duas senhas estão diferentes.")
            p["sal"] = secrets.token_hex(16)
            p["hash"] = _h(senha, p["sal"])
    p["minutos"] = int(minutos_)
    config.gravar(bloqueio=p)


def confere(senha: str) -> bool:
    if usa_senha_dos_dados():
        import cripto
        try:
            cripto.desbloquear(config.pasta_dados(), senha)
            return True
        except (cripto.SenhaErrada, OSError, ValueError, KeyError):
            return False
    p = preferencias()
    return bool(p["hash"]) and hmac.compare_digest(_h(senha, p["sal"]), p["hash"])


def pode_bloquear() -> bool:
    return usa_senha_dos_dados() or bool(preferencias()["hash"])
