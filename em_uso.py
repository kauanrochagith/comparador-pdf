"""Quem está com o quê aberto (pasta da equipe): avisa quando duas pessoas abrem a mesma ficha ou revisão."""
from __future__ import annotations

import datetime as dt
import os

import guardados

ARQ = "em_uso"
VALIDADE_H = 8          # marca mais velha que isso é de um app que fechou sem avisar


def sessao() -> str:
    return f"{os.environ.get('COMPUTERNAME', '')}:{os.environ.get('USERNAME', '')}:{os.getpid()}"


def _limpar(d: dict) -> None:
    corte = (dt.datetime.now() - dt.timedelta(hours=VALIDADE_H)).isoformat()
    for k in list(d):
        d[k] = {s: i for s, i in (d[k] or {}).items() if i.get("quando", "") >= corte}
        if not d[k]:
            del d[k]


def pegar(chave: str) -> list[dict]:
    """Marca que esta sessão abriu «chave». Devolve quem mais está com ela aberta."""
    try:
        import usuarios
        nome = usuarios.nome_atual()
    except Exception:  # noqa: BLE001
        nome = os.environ.get("USERNAME", "")
    eu = sessao()

    def f(d):
        _limpar(d)
        outros = [dict(i, sessao=s) for s, i in d.get(chave, {}).items() if s != eu]
        d.setdefault(chave, {})[eu] = {"quem": nome, "computador": os.environ.get("COMPUTERNAME", ""),
                                       "quando": dt.datetime.now().isoformat(timespec="seconds")}
        return outros
    try:
        return guardados.mudar(ARQ, f, {})
    except Exception:  # noqa: BLE001 — pasta fora do ar: não atrapalha
        return []


def soltar(chave: str) -> None:
    eu = sessao()

    def f(d):
        if chave in d:
            d[chave].pop(eu, None)
            if not d[chave]:
                del d[chave]
    try:
        guardados.mudar(ARQ, f, {})
    except Exception:  # noqa: BLE001
        pass


def quem(chave: str) -> list[dict]:
    d = guardados.ler(ARQ, {})
    _limpar(d)
    return [dict(i, sessao=s) for s, i in d.get(chave, {}).items() if s != sessao()]


def aviso(outros: list[dict]) -> str:
    if not outros:
        return ""
    nomes = ", ".join(f"{o['quem']} ({o['computador']}, desde {o['quando'][11:16]})" for o in outros)
    return f"⚠ Também aberto por {nomes}. Se os dois salvarem, a última gravação vale — combinem antes."
