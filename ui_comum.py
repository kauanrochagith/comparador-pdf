"""Peças de interface comuns aos aplicativos de escritório (texto, planilha, apresentação):
botões planos com dica, grupos da faixa de opções que quebram de linha quando a janela é estreita."""
from __future__ import annotations

import tkinter as tk

FUNDO = "#f8fafc"


class Fluxo(tk.Frame):
    """Organiza os grupos lado a lado e passa para a linha de baixo quando não cabem."""

    def __init__(self, pai, **kw):
        super().__init__(pai, bg=FUNDO, **kw)
        self.itens: list[tk.Widget] = []
        self._larg = 0
        self.bind("<Configure>", self._ao_mudar)

    def adicionar(self, w: tk.Widget) -> None:
        self.itens.append(w)
        self.after_idle(self.organizar)

    def _ao_mudar(self, e):
        if e.width != self._larg:
            self._larg = e.width
            self.organizar(e.width)
            self.after(80, lambda: self.organizar(self._larg))   # 2ª passada: tamanhos já calculados

    def organizar(self, largura: int | None = None):
        largura = max(largura or self._larg or self.winfo_width(), 200)
        x = y = altura_linha = 0
        for w in self.itens:
            w.update_idletasks()
            lw, lh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + lw > largura:
                x, y = 0, y + altura_linha + 2
                altura_linha = 0
            w.place(x=x, y=y)
            x += lw + 4
            altura_linha = max(altura_linha, lh)
        self.configure(height=y + altura_linha + 2)


def botao(pai, texto, cmd, dica="", fonte=None, largura=None):
    b = tk.Button(pai, text=texto, command=cmd, relief="flat", bg=FUNDO, activebackground="#e0e7ff", bd=0,
                  padx=7, pady=3, cursor="hand2", font=fonte or ("Segoe UI", 9))
    if largura:
        b.configure(width=largura)
    b.pack(side="left", padx=1, pady=2)
    b.bind("<Enter>", lambda e: b.configure(bg="#e0e7ff") if b.cget("relief") == "flat" else None)
    b.bind("<Leave>", lambda e: b.configure(bg=FUNDO) if b.cget("relief") == "flat" else None)
    if dica:
        from ui_desktop import Dica
        Dica(b, dica)
    return b


def grupo(fluxo: Fluxo, nome: str) -> tk.Frame:
    """Grupo com nome embaixo (como na faixa de opções do Office). Devolve o quadro onde vão os botões."""
    g = tk.Frame(fluxo, bg=FUNDO, highlightthickness=0)
    linha = tk.Frame(g, bg="#e5e7eb", width=1)
    linha.pack(side="right", fill="y", padx=(6, 0), pady=3)
    tk.Label(g, text=nome, bg=FUNDO, fg="#9ca3af", font=("Segoe UI", 7)).pack(side="bottom")
    corpo = tk.Frame(g, bg=FUNDO)
    corpo.pack(fill="x")
    fluxo.adicionar(g)
    return corpo


def faixa(pai, abas: list[str]):
    """Notebook com uma aba por nome; cada aba é um Fluxo. Devolve (notebook, {nome: fluxo})."""
    from tkinter import ttk
    nb = ttk.Notebook(pai)
    fluxos = {}
    for nome in abas:
        f = Fluxo(nb, pady=2)
        nb.add(f, text=f"  {nome}  ")
        fluxos[nome] = f

    def ajustar(e):      # as abas escondidas também precisam da largura real, senão a faixa fica alta demais
        for f in fluxos.values():
            f._larg = e.width - 6
            f.organizar(f._larg)
    nb.bind("<Configure>", ajustar)
    return nb, fluxos
