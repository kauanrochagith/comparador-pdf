"""Arquivos de imagem do app (capa, ícone, papel de parede) e registro das telas carregadas sob demanda."""
from __future__ import annotations

import importlib
import os
import sys


def caminho(nome: str) -> str:
    """Caminho de um arquivo da pasta assets (funciona no código-fonte e no .exe do PyInstaller)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", nome)


# Telas novas: "chave": "módulo:Classe" (o módulo só é importado quando a tela é aberta)
PAGINAS: dict[str, str] = {}


def registrar(chave: str, alvo: str) -> None:
    PAGINAS[chave] = alvo


def fabrica(chave: str):
    mod, cls = PAGINAS[chave].split(":")
    return getattr(importlib.import_module(mod), cls)


_imagens: dict = {}


def imagem_tk(nome: str, tamanho: tuple[int, int] | None = None, modo: str = "contem"):
    """PhotoImage (Pillow) de um arquivo de assets ou caminho absoluto, com cache.
    modo: "contem" (cabe inteiro), "cobre" (preenche cortando) ou "estica"."""
    from PIL import Image, ImageTk
    chave = (nome, tamanho, modo)
    if chave in _imagens:
        return _imagens[chave]
    arq = nome if os.path.isabs(nome) else caminho(nome)
    im = Image.open(arq)
    im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
    if tamanho:
        w, h = tamanho
        if modo == "estica":
            im = im.resize((max(w, 1), max(h, 1)), Image.LANCZOS)
        else:
            esc = (max if modo == "cobre" else min)(w / im.width, h / im.height)
            im = im.resize((max(int(im.width * esc), 1), max(int(im.height * esc), 1)), Image.LANCZOS)
            if modo == "cobre":
                x, y = (im.width - w) // 2, (im.height - h) // 2
                im = im.crop((x, y, x + w, y + h))
    foto = ImageTk.PhotoImage(im)
    if len(_imagens) > 40:
        _imagens.clear()
    _imagens[chave] = foto
    return foto


def aplicar_icone(janela) -> None:
    """Ícone da capa na janela (barra de título e barra de tarefas do Windows)."""
    try:
        janela.iconbitmap(default=caminho("icone.ico"))
    except Exception:  # noqa: BLE001
        pass
    try:
        janela.iconphoto(True, imagem_tk("icone64.png"))
    except Exception:  # noqa: BLE001
        pass
