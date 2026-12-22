"""Listas do app gravadas em JSON (contas, preços, regras, cadastros…), com trava para uso em equipe.

Ficam na pasta de dados (config.pasta_dados): no computador ou na pasta compartilhada da equipe.
"""
from __future__ import annotations

import os
import threading
import uuid

import config
import cripto

_tr = threading.RLock()


class ErroDados(ValueError):
    pass


def novo_id() -> str:
    return uuid.uuid4().hex[:12]


def caminho(nome: str, local: bool = False) -> str:
    return os.path.join(config.pasta_config() if local else config.pasta_dados(), nome + ".json")


def ler(nome: str, padrao=None, local: bool = False):
    """Devolve o conteúdo ou o padrão. Se o arquivo estiver danificado, guarda uma cópia e avisa (não apaga nada)."""
    padrao = [] if padrao is None else padrao
    arq = caminho(nome, local)
    try:
        d = cripto.ler_json(arq, padrao)
        return d if isinstance(d, type(padrao)) else padrao
    except FileNotFoundError:
        return padrao
    except cripto.PrecisaSenha:
        raise
    except ValueError:
        return padrao
    except OSError as e:
        raise ErroDados(f"Não consegui ler os dados em {arq}: {e}") from None


def mudar(nome: str, func, padrao=None, local: bool = False):
    """Lê, aplica func(dados) e grava, sem deixar dois computadores gravarem ao mesmo tempo. func pode devolver
    um valor (repassado) e altera a lista/dict recebida no lugar."""
    with _tr, config.trava(nome):
        d = ler(nome, padrao, local)
        r = func(d)
        cripto.gravar_json(caminho(nome, local), d)
        return r
