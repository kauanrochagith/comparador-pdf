"""Configurações do app e pasta de dados (local ou compartilhada pela equipe numa pasta de rede).

- %APPDATA%\\ComparadorPDF\\config.json  -> preferências deste computador (inclui "pasta_dados")
- pasta_dados()                          -> onde ficam histórico e modelos de fornecedor; por padrão a
                                            mesma pasta local, ou uma pasta de rede (ex.: \\\\servidor\\Compras)
"""
from __future__ import annotations

import contextlib
import json
import os
import time


def pasta_config() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    p = os.path.join(base, "ComparadorPDF")
    os.makedirs(p, exist_ok=True)
    return p


def _arq() -> str:
    return os.path.join(pasta_config(), "config.json")


def ler() -> dict:
    try:
        with open(_arq(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar(**valores) -> None:
    d = ler()
    d.update(valores)
    tmp = _arq() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _arq())


def pasta_dados() -> str:
    p = ler().get("pasta_dados") or ""
    if p:
        try:
            os.makedirs(p, exist_ok=True)
            return p
        except OSError:
            pass          # rede fora do ar: usa a pasta local para não parar o trabalho
    return pasta_config()


def compartilhada() -> bool:
    p = ler().get("pasta_dados") or ""
    return bool(p) and os.path.isdir(p)


@contextlib.contextmanager
def trava(nome: str, espera: float = 10.0):
    """Trava entre computadores (arquivo .lock na pasta de dados) para gravações simultâneas na rede."""
    caminho = os.path.join(pasta_dados(), nome + ".lock")
    fim = time.time() + espera
    fd = None
    while fd is None:
        try:
            fd = os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.environ.get('COMPUTERNAME', '')} {os.getpid()}".encode())
        except FileExistsError:
            try:   # trava esquecida (programa fechado no meio): vale por 60 s
                if time.time() - os.path.getmtime(caminho) > 60:
                    os.remove(caminho)
                    continue
            except OSError:
                pass
            if time.time() > fim:
                raise TimeoutError("Outro computador está gravando nos dados compartilhados. Tente de novo.")
            time.sleep(0.15)
    try:
        yield
    finally:
        os.close(fd)
        try:
            os.remove(caminho)
        except OSError:
            pass
