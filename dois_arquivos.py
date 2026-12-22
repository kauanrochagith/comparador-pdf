"""Escolha da pasta e dos nomes dos 2 arquivos de saída (diferenças + corrigido), comum às abas."""
from __future__ import annotations

import errno
import os
import tempfile
from tkinter import filedialog, messagebox

TITULO = "GoDocs"

_SINAIS_BLOQUEIO = ("permission denied", "access is denied", "acesso negado", "permissão negada",
                    "cannot open", "cannot remove", "cannot create", "cannot save", "errno 13", "winerror 5")


def pasta_alternativa() -> str:
    """Pasta fora das pastas protegidas (Documentos, Área de Trabalho...) usada quando a gravação é bloqueada."""
    for raiz in (os.environ.get("LOCALAPPDATA"), tempfile.gettempdir()):
        if not raiz:
            continue
        p = os.path.join(raiz, "GoDocs", "Saidas")
        try:
            os.makedirs(p, exist_ok=True)
            return p
        except OSError:
            continue
    return tempfile.gettempdir()


def _foi_bloqueio(e: BaseException) -> bool:
    if isinstance(e, PermissionError):
        return True
    if isinstance(e, OSError) and e.errno in (errno.EACCES, errno.EPERM):
        return True
    txt = str(e).lower()
    return any(s in txt for s in _SINAIS_BLOQUEIO)


def gravar(funcao, destino: str, *args, **kwargs):
    """Chama funcao(..., destino) e devolve (caminho_real, resultado).

    Se o Windows/antivírus (ex.: WithSecure DataGuard) bloquear a escrita na pasta escolhida,
    grava de novo em pasta_alternativa() e devolve esse caminho."""
    try:
        r = funcao(*args, destino, **kwargs)
        if os.path.isfile(destino) and os.path.getsize(destino) > 0:
            return destino, r
        erro: BaseException = PermissionError(f"O arquivo não apareceu na pasta: {destino}")
    except Exception as e:  # noqa: BLE001
        if not _foi_bloqueio(e):
            raise
        erro = e
    alt = os.path.join(pasta_alternativa(), os.path.basename(destino))
    try:
        r = funcao(*args, alt, **kwargs)
    except Exception as e2:  # noqa: BLE001
        raise RuntimeError(f"A gravação foi bloqueada em:\n{destino}\n\nE também falhou em:\n{alt}\n\n"
                           f"Detalhe: {e2}") from erro
    return alt, r


def aviso_bloqueio(pedidos: list[str], reais: list[str]) -> str:
    """Texto explicando que algum arquivo foi salvo na pasta alternativa ('' se nada foi desviado)."""
    desviados = [(p, r) for p, r in zip(pedidos, reais) if os.path.abspath(p) != os.path.abspath(r)]
    if not desviados:
        return ""
    return ("ATENÇÃO: o Windows/antivírus bloqueou a gravação em\n" + os.path.dirname(desviados[0][0])
            + "\n\nPor isso o(s) arquivo(s) foi(ram) salvo(s) em:\n" + os.path.dirname(desviados[0][1])
            + "\n\nVocê pode copiá-los de lá pelo Explorador de Arquivos. Para salvar direto na pasta "
              "desejada, peça ao TI para liberar o GoDocs.exe no antivírus (DataGuard).")


def pedir_destinos(base: str, ext_dif: str, ext_corr: str, entradas: list[str],
                   sufixo_corr: str = "corrigido") -> tuple[str, str] | None:
    """Pergunta a pasta e devolve (arquivo_diferencas, arquivo_corrigido), ou None se cancelado."""
    pasta = filedialog.askdirectory(title="Escolha a pasta onde salvar os 2 arquivos",
                                    initialdir=os.path.dirname(base) or None, mustexist=True)
    if not pasta:
        return None
    nome = os.path.splitext(os.path.basename(base))[0]
    dif = os.path.join(pasta, f"{nome}_diferencas{ext_dif}")
    corr = os.path.join(pasta, f"{nome}_{sufixo_corr}{ext_corr}")
    entradas_abs = {os.path.abspath(e) for e in entradas if e}
    if {os.path.abspath(dif), os.path.abspath(corr)} & entradas_abs:
        messagebox.showwarning(TITULO, "Os arquivos de saída teriam o mesmo nome de um arquivo de entrada. "
                                       "Escolha outra pasta.")
        return None
    existentes = [os.path.basename(p) for p in (dif, corr) if os.path.exists(p)]
    if existentes and not messagebox.askyesno(TITULO, "Já existe(m) nesta pasta:\n\n" + "\n".join(existentes)
                                              + "\n\nSubstituir?"):
        return None
    return dif, corr


def concluir(dif: str, corr: str, detalhe: str = "", pedidos: tuple[str, str] | None = None) -> None:
    mesma = os.path.dirname(dif) == os.path.dirname(corr)
    msg = (f"Pronto! Foram gerados 2 arquivos:\n\n• Diferenças: {os.path.basename(dif) if mesma else dif}\n"
           f"• Corrigido: {os.path.basename(corr) if mesma else corr}")
    if mesma:
        msg += f"\n\nNa pasta: {os.path.dirname(dif)}"
    if detalhe:
        msg += f"\n\n{detalhe}"
    aviso = aviso_bloqueio(list(pedidos), [dif, corr]) if pedidos else ""
    if aviso:
        msg += f"\n\n{aviso}"
    pasta = os.path.dirname(corr if aviso and os.path.dirname(corr) != os.path.dirname(pedidos[1]) else dif)
    if messagebox.askyesno(TITULO, msg + "\n\nAbrir a pasta agora?"):
        os.startfile(pasta)


def arquivo_pronto(destino_pedido: str, destino_real: str, msg: str) -> None:
    """Mensagem final para fluxos de 1 arquivo (avisa se foi desviado por bloqueio)."""
    aviso = aviso_bloqueio([destino_pedido], [destino_real])
    if aviso:
        if messagebox.askyesno(TITULO, f"{msg}\n\n{aviso}\n\nAbrir a pasta agora?"):
            os.startfile(os.path.dirname(destino_real))
    elif messagebox.askyesno(TITULO, f"{msg}\n\nDeseja abrir o arquivo agora?"):
        os.startfile(destino_real)


def gravar_pasta(funcao, pasta: str):
    """Como gravar(), para ferramentas que criam vários arquivos numa pasta. Devolve (pasta_real, resultado)."""
    try:
        return pasta, funcao(pasta)
    except Exception as e:  # noqa: BLE001
        if not _foi_bloqueio(e):
            raise
    alt = pasta_alternativa()
    return alt, funcao(alt)
