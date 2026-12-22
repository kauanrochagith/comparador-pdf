"""Editor de apresentações (estilo PowerPoint): slides com textos, imagens, formas, tabelas e gráficos; temas,
layouts prontos, anotações e tela cheia. Salva em .pptx e exporta PDF, imagens e ODP."""
from __future__ import annotations

import io
import os
import time
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import Image, ImageTk

import apresentacao_modelo as A
import graficos
import ui_comum

TITULO = "GoDocs"
EMOJI = ("Segoe UI Emoji", 9)
ALCAS = {"nw": (0, 0), "n": (.5, 0), "ne": (1, 0), "e": (1, .5), "se": (1, 1), "s": (.5, 1), "sw": (0, 1), "w": (0, .5)}

AJUDA = """
@apresentacao
P: Monte apresentações de slides como no PowerPoint: textos, imagens, formas, tabelas e gráficos, com temas prontos e modo tela cheia. Salve em PowerPoint (.pptx) e exporte em PDF ou imagens.
1. Clique em «Novo» e escolha em branco ou um modelo (proposta comercial, resultados do mês, treinamento, plano de marketing).
2. Dê dois cliques num texto para escrever. Clique fora para terminar.
3. Arraste os objetos para mover e puxe os quadradinhos dos cantos para mudar o tamanho.
4. Use «+ Slide» para acrescentar slides com layout pronto.
5. Clique em «Apresentar» (F5) para ver em tela cheia. Setas avançam e voltam; Esc sai.
6. Salve em PowerPoint ou exporte em PDF.
D: Atalhos: F5 apresentar, Ctrl+M novo slide, Ctrl+D duplicar, Delete apagar, Ctrl+C e Ctrl+V copiar e colar objetos, Ctrl+Z desfazer, setas movem o objeto selecionado, Page Up e Page Down trocam de slide.
D: Ao abrir um PowerPoint pronto, o app traz textos, imagens, tabelas e formas simples. Animações, vídeos, gráficos nativos e o desenho de fundo do tema original não são carregados: use «Salvar como» para não perdê-los.
- Novo: Apresentação em branco ou modelo pronto.
- Abrir: Abre um arquivo do PowerPoint (.pptx).
- Salvar: Grava em PowerPoint (.pptx).
- Salvar como: Grava uma cópia com outro nome.
- Exportar: PDF, PDF com anotações, imagens PNG ou ODP (com o LibreOffice).
- Apresentar: Mostra em tela cheia a partir do slide atual (F5).
- Desfazer: Volta a última alteração (Ctrl+Z).
- Refazer: Refaz o que foi desfeito (Ctrl+Y).
- + Slide: Novo slide depois do atual, com layout pronto (tópicos, duas colunas, números…).
- Duplicar: Copia o slide atual.
- ▲ Subir: Move o slide para antes.
- ▼ Descer: Move o slide para depois.
- Excluir slide: Apaga o slide atual.
- Tema: Conjunto de cores da apresentação inteira.
- Fundo do slide: Cor de fundo só deste slide.
- T Texto: Nova caixa de texto.
- ▣ Imagem: Coloca uma figura do computador.
- ◆ Forma: Retângulo, círculo, seta ou linha.
- ▦ Tabela: Nova tabela; dê dois cliques para preencher.
- Gráfico: Digite nomes e valores e o app desenha o gráfico.
- Tamanho: Tamanho da letra do objeto selecionado.
- N: Negrito.
- I: Itálico.
- Cor: Cor da letra ou da forma selecionada.
- • Tópicos: Liga ou desliga as bolinhas do texto.
- Esquerda: Alinha o texto à esquerda.
- Centro: Centraliza o texto.
- Direita: Alinha o texto à direita.
- Para frente: Coloca o objeto por cima dos outros.
- Para trás: Coloca o objeto atrás dos outros.
- Centralizar no slide: Põe o objeto no meio do slide.
- Apagar: Remove o objeto selecionado (Delete).
- Anotações: Lembretes para quem apresenta; não aparecem na tela cheia.
"""


class PaginaApresentacao(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai)
        self.status = status
        self.deck = A.nova()
        self.i = 0
        self.sel: int | None = None
        self.caminho: str | None = None
        self.modificado = False
        self._desf, self._ref = [], []
        self._copiado = None
        self._perdas = False
        self._arr = None
        self._ed = None
        self._thumbs: dict = {}
        self._pend = None
        self._montar()
        self.carregar(A.nova())

    # ================================================================== interface
    def _montar(self):
        B = ui_comum.botao
        arq = tk.Frame(self, bg="white")
        arq.pack(fill="x", padx=8, pady=(6, 0))
        self.b_novo = B(arq, "📄 Novo ▾", self._menu_novo, "Em branco ou modelo pronto", EMOJI)
        B(arq, "📂 Abrir", self.abrir_dialogo, "Abrir PowerPoint (Ctrl+O)", EMOJI)
        B(arq, "💾 Salvar", self.salvar, "Salvar em PowerPoint (Ctrl+S)", EMOJI)
        B(arq, "Salvar como…", lambda: self.salvar(True), "Salvar uma cópia")
        B(arq, "⇪ Exportar ▾", self._menu_exportar, "PDF, imagens ou ODP")
        B(arq, "▶ Apresentar", self.apresentar, "Tela cheia (F5)", ("Segoe UI", 9, "bold"))
        B(arq, "↶ Desfazer", self.desfazer, "Ctrl+Z")
        B(arq, "↷ Refazer", self.refazer, "Ctrl+Y")
        self.lbl_arquivo = tk.Label(arq, bg="white", fg="#6b7280", font=("Segoe UI", 9))
        self.lbl_arquivo.pack(side="right", padx=8)
        nb, fl = ui_comum.faixa(self, ["Início", "Inserir", "Design"])
        nb.pack(fill="x", padx=8, pady=(4, 0))
        ini, ins, des = fl.values()
        g = ui_comum.grupo(ini, "Slides")
        self.b_slide = B(g, "+ Slide ▾", self._menu_slide, "Novo slide com layout pronto (Ctrl+M)")
        B(g, "Duplicar", self.duplicar_slide, "Copiar o slide atual")
        B(g, "▲ Subir", lambda: self.mover_slide(-1), "Mover o slide para antes")
        B(g, "▼ Descer", lambda: self.mover_slide(1), "Mover o slide para depois")
        B(g, "Excluir slide", self.excluir_slide, "Apagar o slide atual")
        g = ui_comum.grupo(ini, "Texto")
        tk.Label(g, text="Tamanho:", bg=ui_comum.FUNDO).pack(side="left")
        self.var_tam = tk.StringVar(value="24")
        cb = ttk.Combobox(g, textvariable=self.var_tam, width=4, values=[12, 14, 16, 18, 20, 24, 28, 32, 36, 42, 48, 60, 72, 96])
        cb.pack(side="left", padx=3)
        for ev in ("<<ComboboxSelected>>", "<Return>"):
            cb.bind(ev, lambda e: self._tamanho())
        B(g, "N", lambda: self._alternar("b"), "Negrito", ("Segoe UI", 10, "bold"))
        B(g, "I", lambda: self._alternar("i"), "Itálico", ("Segoe UI", 10, "italic"))
        B(g, "Cor", self._cor, "Cor da letra ou da forma")
        B(g, "• Tópicos", lambda: self._alternar("lista"), "Bolinhas no início de cada linha")
        for a, t in (("left", "Esquerda"), ("center", "Centro"), ("right", "Direita")):
            B(g, t, lambda a=a: self.mudar(al=a), f"Alinhar texto: {t.lower()}")
        g = ui_comum.grupo(ini, "Organizar")
        B(g, "Para frente", lambda: self._ordem(True), "Por cima dos outros")
        B(g, "Para trás", lambda: self._ordem(False), "Atrás dos outros")
        B(g, "Centralizar no slide", self._centralizar, "Pôr no meio")
        B(g, "Apagar", self.apagar, "Remover o objeto (Delete)")
        g = ui_comum.grupo(ins, "Inserir no slide")
        B(g, "T Texto", lambda: self.inserir(A.texto("Digite aqui", 340, 300, 600, 90, 28)), "Caixa de texto")
        B(g, "▣ Imagem", self.inserir_imagem, "Figura do computador")
        B(g, "◆ Forma ▾", self._menu_forma, "Retângulo, círculo, seta, linha")
        B(g, "▦ Tabela", lambda: self.inserir(A.tabela([["Item", "Valor"], ["", ""], ["", ""]], 240, 220, 800, 210, 22)),
          "Nova tabela")
        B(g, "Gráfico", self.inserir_grafico, "Gráfico com nomes e valores")
        g = ui_comum.grupo(des, "Aparência")
        tk.Label(g, text="Tema:", bg=ui_comum.FUNDO).pack(side="left")
        self.var_tema = tk.StringVar(value="Claro")
        cb = ttk.Combobox(g, textvariable=self.var_tema, values=list(A.TEMAS), state="readonly", width=16)
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.definir_tema(self.var_tema.get()))
        B(g, "Fundo do slide", self._fundo, "Cor só deste slide")

        corpo = tk.Frame(self, bg="#d1d5db")
        corpo.pack(fill="both", expand=True, padx=8, pady=(4, 6))
        esq = tk.Frame(corpo, bg="#e5e7eb", width=196)
        esq.pack(side="left", fill="y")
        esq.pack_propagate(False)
        self.cv_t = tk.Canvas(esq, bg="#e5e7eb", highlightthickness=0)
        sb = ttk.Scrollbar(esq, command=self.cv_t.yview)
        sb.pack(side="right", fill="y")
        self.cv_t.pack(fill="both", expand=True)
        self.cv_t.configure(yscrollcommand=sb.set)
        self.cv_t.bind("<Button-1>", self._clique_thumb)
        self.cv_t.bind("<MouseWheel>", lambda e: self.cv_t.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        dirt = tk.Frame(corpo, bg="#d1d5db")
        dirt.pack(side="left", fill="both", expand=True)
        nt = tk.Frame(dirt, bg="#f8fafc")
        nt.pack(side="bottom", fill="x")
        tk.Label(nt, text="Anotações (só você vê):", bg="#f8fafc", fg="#6b7280", font=("Segoe UI", 8)).pack(anchor="w", padx=6)
        self.txt_notas = tk.Text(nt, height=3, font=("Segoe UI", 9), relief="flat", wrap="word", bg="#fffbeb")
        self.txt_notas.pack(fill="x", padx=6, pady=(0, 4))
        self.txt_notas.bind("<KeyRelease>", lambda e: self._notas())
        self.cv = tk.Canvas(dirt, bg="#d1d5db", highlightthickness=0, takefocus=1)
        self.cv.pack(fill="both", expand=True)
        c = self.cv
        c.bind("<Configure>", lambda e: self.redesenhar())
        c.bind("<Button-1>", self._clique)
        c.bind("<B1-Motion>", self._arrastar)
        c.bind("<ButtonRelease-1>", self._soltar)
        c.bind("<Double-Button-1>", self._duplo)
        c.bind("<Button-3>", self._menu_obj)
        c.bind("<MouseWheel>", lambda e: self.ir(self.i + (-1 if e.delta > 0 else 1)))
        c.bind("<Key>", self._tecla)

    # ================================================================== estado
    @property
    def slide(self):
        return self.deck["slides"][self.i]

    @property
    def obj(self):
        return self.slide["objs"][self.sel] if self.sel is not None and self.sel < len(self.slide["objs"]) else None

    def carregar(self, deck, caminho=None):
        self._fechar_editor(False)
        self.deck, self.i, self.sel, self.caminho = deck, 0, None, caminho
        self._desf, self._ref, self.modificado, self._perdas = [], [], False, False
        self._tudo()

    def _tudo(self):
        self.i = min(self.i, len(self.deck["slides"]) - 1)
        self._thumbs.clear()
        self.var_tema.set(self.deck["tema"])
        self._mostrar_notas()
        self._titulo()
        self._miniaturas()
        self.redesenhar()

    def _mostrar_notas(self):
        self.txt_notas.delete("1.0", "end")
        self.txt_notas.insert("1.0", self.slide["notas"])

    def _titulo(self):
        self.lbl_arquivo.configure(text=("● " if self.modificado else "") + os.path.basename(
            self.caminho or "Apresentação sem nome"))

    def guardar(self):
        self._desf.append((A.copiar(self.deck), self.i))
        del self._desf[:-50]
        self._ref.clear()

    def modificar(self, todos=False):
        self.modificado = True
        if todos:
            self._thumbs.clear()
        else:
            self._thumbs.pop(self.i, None)
        self._titulo()
        self._miniaturas()
        self.redesenhar()

    def _restaurar(self, de, para):
        self._fechar_editor()
        if de:
            para.append((A.copiar(self.deck), self.i))
            self.deck, self.i = de.pop()
            self.sel, self.modificado = None, True
            self._tudo()

    def desfazer(self):
        self._fechar_editor()
        self._restaurar(self._desf, self._ref)

    def refazer(self):
        self._restaurar(self._ref, self._desf)

    def ir(self, i):
        if 0 <= i < len(self.deck["slides"]) and i != self.i:
            self._fechar_editor()
            self.i, self.sel = i, None
            self._mostrar_notas()
            self._miniaturas()
            self.redesenhar()

    def _notas(self):
        n = self.txt_notas.get("1.0", "end-1c")
        if n != self.slide["notas"]:
            self.slide["notas"] = n
            self.modificado = True
            self._titulo()

    # ================================================================== desenho
    def _miniaturas(self):
        c = self.cv_t
        c.delete("all")
        dw, dh = self.deck["tam"]
        alt = round(148 * dh / dw)
        for k, s in enumerate(self.deck["slides"]):
            if k not in self._thumbs:
                self._thumbs[k] = ImageTk.PhotoImage(A.desenhar(self.deck, s, 148))
            y = 8 + k * (alt + 12)
            c.create_text(12, y + 8, text=str(k + 1), font=("Segoe UI", 8), fill="#374151")
            c.create_image(24, y, image=self._thumbs[k], anchor="nw")
            c.create_rectangle(23, y - 1, 173, y + alt + 1, outline="#6d28d9" if k == self.i else "#9ca3af",
                               width=3 if k == self.i else 1)
        total = 8 + len(self.deck["slides"]) * (alt + 12)
        c.configure(scrollregion=(0, 0, 180, max(total, c.winfo_height())))
        if total > c.winfo_height() > 1:
            y = 8 + self.i * (alt + 12)
            topo = c.canvasy(0)
            if y < topo or y + alt > topo + c.winfo_height():
                c.yview_moveto(max(y - 20, 0) / total)

    def _clique_thumb(self, e):
        dw, dh = self.deck["tam"]
        self.ir(int((self.cv_t.canvasy(e.y) - 8) // (round(148 * dh / dw) + 12)))
        self.cv.focus_set()

    def redesenhar(self):
        if self._pend is None:
            self._pend = self.after_idle(self._desenhar)

    def _geo(self):
        dw, dh = self.deck["tam"]
        cw, ch = max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)
        e = max(min((cw - 30) / dw, (ch - 24) / dh), 0.05)
        return e, (cw - dw * e) / 2, (ch - dh * e) / 2

    def _desenhar(self):
        self._pend = None
        c = self.cv
        c.delete("all")
        e, ox, oy = self._geo()
        dw, dh = self.deck["tam"]
        im = A.desenhar(self.deck, self.slide, max(round(dw * e), 10), self.sel if self._ed else None)
        self._foto = ImageTk.PhotoImage(im)
        c.create_rectangle(ox + 3, oy + 3, ox + dw * e + 3, oy + dh * e + 3, fill="#9ca3af", outline="")
        c.create_image(ox, oy, image=self._foto, anchor="nw")
        o = self.obj
        if o and not self._ed:
            x, y, w, h = ox + o["x"] * e, oy + o["y"] * e, o["w"] * e, o["h"] * e
            c.create_rectangle(x, y, x + w, y + h, outline="#6d28d9", width=1, dash=(4, 2))
            for fx, fy in ALCAS.values():
                c.create_rectangle(x + w * fx - 4, y + h * fy - 4, x + w * fx + 4, y + h * fy + 4, fill="white",
                                   outline="#6d28d9")

    # ================================================================== mouse e teclado
    def _pt(self, e):
        k, ox, oy = self._geo()
        return (e.x - ox) / k, (e.y - oy) / k

    def _em(self, x, y):
        for n in range(len(self.slide["objs"]) - 1, -1, -1):
            o = self.slide["objs"][n]
            if o["x"] <= x <= o["x"] + o["w"] and o["y"] <= y <= o["y"] + o["h"]:
                return n
        return None

    def _clique(self, e):
        self._fechar_editor()
        self.cv.focus_set()
        x, y = self._pt(e)
        o, k = self.obj, self._geo()[0]
        if o:
            for nome, (fx, fy) in ALCAS.items():
                if abs(x - o["x"] - o["w"] * fx) * k <= 7 and abs(y - o["y"] - o["h"] * fy) * k <= 7:
                    self._arr = [nome, x, y, dict(o), False]
                    return
        self.sel = self._em(x, y)
        if self.obj:
            self._arr = ["mover", x, y, dict(self.obj), False]
            if "tam" in self.obj:
                self.var_tam.set(f"{self.obj['tam']:g}")
        self.redesenhar()

    def _arrastar(self, e):
        o = self.obj
        if not self._arr or not o:
            return
        modo, x0, y0, ini, mexeu = self._arr
        x, y = self._pt(e)
        dx, dy = x - x0, y - y0
        if not mexeu:
            if abs(dx) + abs(dy) < 4:
                return
            self.guardar()
            self._arr[4] = True
        if modo == "mover":
            o["x"], o["y"] = ini["x"] + dx, ini["y"] + dy
            dw, dh = self.deck["tam"]
            for eixo, d, tot in (("x", "w", dw), ("y", "h", dh)):        # encaixa no centro do slide
                if abs(o[eixo] + o[d] / 2 - tot / 2) < 8:
                    o[eixo] = (tot - o[d]) / 2
        else:
            l, t, r, b = ini["x"], ini["y"], ini["x"] + ini["w"], ini["y"] + ini["h"]
            if "w" in modo:
                l = min(l + dx, r - 12)
            if "e" in modo:
                r = max(r + dx, l + 12)
            if "n" in modo:
                t = min(t + dy, b - 12)
            if "s" in modo:
                b = max(b + dy, t + 12)
            if o["tipo"] == "imagem" and len(modo) == 2:                 # pelos cantos, a figura não deforma
                prop = ini["h"] / ini["w"]
                if "n" in modo:
                    t = b - (r - l) * prop
                else:
                    b = t + (r - l) * prop
            o.update(x=l, y=t, w=r - l, h=b - t)
        self.redesenhar()

    def _soltar(self, _):
        if self._arr and self._arr[4]:
            self.modificar()
        self._arr = None

    def _duplo(self, e):
        self._arr = None
        self.sel = self._em(*self._pt(e))
        if self.obj:
            self.editar()

    def _tecla(self, e):
        ctrl = bool(e.state & 4) and not e.state & 0x20000
        k = e.keysym
        if ctrl:
            f = {"z": self.desfazer, "y": self.refazer, "c": self.copiar, "v": self.colar, "s": self.salvar,
                 "o": self.abrir_dialogo, "n": self._menu_novo, "m": lambda: self.novo_slide("Título e tópicos"),
                 "d": self.duplicar, "b": lambda: self._alternar("b"), "i": lambda: self._alternar("i")}.get(k.lower())
            if f:
                f()
                return "break"
            return None
        if k in ("Delete", "BackSpace"):
            self.apagar()
        elif k == "F5":
            self.apresentar()
        elif k in ("Prior", "Next"):
            self.ir(self.i + (1 if k == "Next" else -1))
        elif k == "Escape":
            self.sel = None
            self.redesenhar()
        elif k in ("Return", "F2") and self.obj:
            self.editar()
        elif k in ("Up", "Down", "Left", "Right"):
            if self.obj:
                p = 1 if e.state & 1 else 8
                self.mudar(x=self.obj["x"] + {"Left": -p, "Right": p}.get(k, 0),
                           y=self.obj["y"] + {"Up": -p, "Down": p}.get(k, 0))
            else:
                self.ir(self.i + (1 if k in ("Down", "Right") else -1))
        else:
            return None
        return "break"

    def _menu_obj(self, e):
        self._fechar_editor()
        self.sel = self._em(*self._pt(e))
        self.redesenhar()
        m = tk.Menu(self, tearoff=0)
        if self.obj:
            for t, f in (("Editar", self.editar), ("Copiar", self.copiar), ("Duplicar", self.duplicar),
                         ("Para frente", lambda: self._ordem(True)), ("Para trás", lambda: self._ordem(False)),
                         ("Cor…", self._cor), ("Apagar", self.apagar)):
                m.add_command(label=t, command=f)
        else:
            m.add_command(label="Colar", command=self.colar)
            m.add_command(label="Duplicar slide", command=self.duplicar_slide)
            m.add_command(label="Fundo do slide…", command=self._fundo)
        m.tk_popup(e.x_root, e.y_root)

    # ================================================================== edição do texto no slide
    def editar(self):
        o = self.obj
        if not o or self._ed:
            return None
        if o["tipo"] == "tabela":
            return self._editar_tabela(o)
        if o["tipo"] == "imagem":
            return self._janela_grafico(o) if o.get("grafico") else None
        tema = A.TEMAS.get(self.deck["tema"], A.TEMAS["Claro"])
        e, ox, oy = self._geo()
        fundo = (o.get("fundo") or self.slide.get("fundo") or tema["fundo"]) if o["tipo"] == "texto" else A.cor_de(o, tema)
        cor = A.cor_de(o, tema) if o["tipo"] == "texto" else o.get("cor_texto") or "#ffffff"
        if o["tipo"] == "texto" and not o.get("fundo"):       # texto claro sobre uma forma: usa a cor do que está atrás
            im = A.desenhar(self.deck, self.slide, 320, self.sel)
            fx = min(max(int((o["x"] + o["w"] / 2) / self.deck["tam"][0] * 320), 0), im.width - 1)
            fy = min(max(int((o["y"] + o["h"] / 2) / self.deck["tam"][1] * im.height), 0), im.height - 1)
            fundo = "#%02x%02x%02x" % im.getpixel((fx, fy))
        t = tk.Text(self.cv, wrap="word", relief="flat", bd=0, highlightthickness=1, highlightbackground="#6d28d9",
                    highlightcolor="#6d28d9", bg=fundo, fg=cor, insertbackground=cor, undo=True, padx=6, pady=4,
                    font=("Segoe UI", -max(round(o["tam"] * e), 6), "bold" if o.get("b") or o["tipo"] == "forma"
                          else "normal"))
        t.tag_configure("al", justify=o.get("al", "left") if o["tipo"] == "texto" else "center")
        t.insert("1.0", o.get("texto", ""), "al")
        t.bind("<Escape>", lambda ev: (self._fechar_editor(), "break")[1])
        t.bind("<Control-Return>", lambda ev: (self._fechar_editor(), "break")[1])
        self._ed = (t, o)
        self._desenhar()
        self.cv.create_window(ox + o["x"] * e, oy + o["y"] * e, window=t, anchor="nw", width=max(o["w"] * e, 40),
                              height=max(o["h"] * e, 26))
        if o.get("texto") in ("Digite aqui",) or o.get("texto", "").startswith("["):
            t.tag_add("sel", "1.0", "end-1c")
        t.mark_set("insert", "end-1c")
        t.focus_set()
        return t

    def _fechar_editor(self, gravar=True):
        if not self._ed:
            return
        t, o = self._ed
        novo = t.get("1.0", "end-1c")
        self._ed = None
        t.destroy()
        if gravar and novo != o.get("texto", ""):
            self.guardar()
            o["texto"] = novo
            self.modificar()
        else:
            self.redesenhar()

    def _editar_tabela(self, o):
        j = tk.Toplevel(self)
        j.title("Tabela")
        j.transient(self.winfo_toplevel())
        f = ttk.Frame(j, padding=10)
        f.pack()
        ttk.Label(f, text="Uma linha da tabela por linha; separe as colunas com ponto e vírgula (;). A primeira linha é "
                          "o título.\nTambém dá para colar direto do Excel.", justify="left").pack(anchor="w")
        t = tk.Text(f, width=70, height=12, font=("Consolas", 10))
        t.pack(pady=6)
        t.insert("1.0", "\n".join("; ".join(l) for l in o["linhas"]))

        def ok():
            linhas = [[c.strip() for c in l.replace("\t", ";").split(";")] for l in t.get("1.0", "end").split("\n") if l.strip()]
            if linhas:
                n = max(len(l) for l in linhas)
                self.guardar()
                o["linhas"] = [l + [""] * (n - len(l)) for l in linhas]
                self.modificar()
            j.destroy()
        ttk.Button(f, text="OK", command=ok, style="Grande.TButton").pack(anchor="e")
        t.focus_set()
        j.txt, j.ok = t, ok
        return j

    # ================================================================== objetos
    def inserir(self, o):
        self._fechar_editor()
        self.guardar()
        self.slide["objs"].append(o)
        self.sel = len(self.slide["objs"]) - 1
        self.modificar()
        self.cv.focus_set()

    def inserir_imagem(self, caminho=None):
        caminho = caminho or filedialog.askopenfilename(title="Escolher imagem", parent=self, filetypes=[
            ("Imagens", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("Todos", "*.*")])
        if not caminho:
            return
        try:
            with open(caminho, "rb") as f:
                dados = f.read()
            w, h = Image.open(io.BytesIO(dados)).size
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não consegui ler a imagem:\n{e}", parent=self)
            return
        dw, dh = self.deck["tam"]
        k = min(dw * 0.6 / w, dh * 0.6 / h, 2)
        self.inserir(A.imagem(dados, (dw - w * k) / 2, (dh - h * k) / 2, w * k, h * k))

    def _menu_forma(self):
        m = tk.Menu(self, tearoff=0)
        for k, n in A.FORMAS.items():
            dim = (300, 20) if k == "linha" else (200, 200) if k == "elipse" else (300, 160)
            m.add_command(label=n, command=lambda k=k, d=dim: self.inserir(A.forma(k, 490, 280, *d)))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def inserir_grafico(self):
        return self._janela_grafico(None)

    def _janela_grafico(self, o):
        j = tk.Toplevel(self)
        j.title("Gráfico")
        j.transient(self.winfo_toplevel())
        f = ttk.Frame(j, padding=10)
        f.pack()
        g = o["grafico"] if o else {"tipo": "colunas", "titulo": "", "dados": "Mês; Vendas\nJan; 1200\nFev; 1500\nMar; 1800"}
        ttk.Label(f, text="Uma linha por item: nome; valor (pode ter mais colunas). A 1ª linha tem os títulos.\n"
                          "Também dá para colar direto do Excel.").grid(row=0, column=0, columnspan=4, sticky="w")
        t = tk.Text(f, width=34, height=14, font=("Consolas", 10))
        t.grid(row=1, column=0, rowspan=3, columnspan=2, pady=6, sticky="n")
        t.insert("1.0", g["dados"])
        v_tipo, v_tit = tk.StringVar(value=graficos.TIPOS[g["tipo"]]), tk.StringVar(value=g["titulo"])
        ttk.Label(f, text="Tipo:").grid(row=4, column=0, sticky="w")
        cb = ttk.Combobox(f, textvariable=v_tipo, values=list(graficos.TIPOS.values()), state="readonly")
        cb.grid(row=4, column=1, sticky="ew")
        ttk.Label(f, text="Título:").grid(row=5, column=0, sticky="w")
        ttk.Entry(f, textvariable=v_tit).grid(row=5, column=1, sticky="ew", pady=4)
        prev = tk.Label(f, bg="white")
        prev.grid(row=1, column=2, columnspan=2, rowspan=4, padx=(10, 0))

        def gerar(tam):
            linhas = [[c.strip() for c in l.replace("\t", ";").split(";")] for l in t.get("1.0", "end").split("\n") if l.strip()]
            for l in linhas:
                for k in range(1, len(l)):
                    s = l[k].replace("R$", "").replace("%", "").strip()
                    try:
                        l[k] = float(s.replace(".", "").replace(",", ".") if "," in s or s.count(".") > 1 or (
                            "." in s and len(s.split(".")[-1]) == 3) else s)
                    except ValueError:
                        pass
            tipo = next(k for k, n in graficos.TIPOS.items() if n == v_tipo.get())
            return graficos.desenhar(tipo, *graficos.dados_de_tabela(linhas), v_tit.get(), tam), tipo

        def ver(*_):
            prev.foto = ImageTk.PhotoImage(gerar((480, 290))[0])
            prev.configure(image=prev.foto)

        def ok():
            im, tipo = gerar((1400, 840))
            b = io.BytesIO()
            im.save(b, "PNG")
            info = {"tipo": tipo, "titulo": v_tit.get(), "dados": t.get("1.0", "end-1c")}
            if o:
                self.guardar()
                o.update(dados=b.getvalue(), grafico=info)
                self.modificar()
            else:
                self.inserir(A.imagem(b.getvalue(), 290, 160, 700, 420, grafico=info))
            j.destroy()
        cb.bind("<<ComboboxSelected>>", ver)
        t.bind("<KeyRelease>", ver)
        v_tit.trace_add("write", ver)
        ttk.Button(f, text="Inserir no slide" if not o else "Atualizar", command=ok, style="Grande.TButton").grid(
            row=6, column=3, sticky="e", pady=(8, 0))
        ver()
        j.txt, j.v_tit, j.ok = t, v_tit, ok
        return j

    def mudar(self, **kw):
        o = self.obj
        if not o:
            self.status.set("Clique primeiro num objeto do slide.")
            return
        self._fechar_editor()
        self.guardar()
        o.update(kw)
        self.modificar()

    def _tamanho(self):
        try:
            v = float(self.var_tam.get().replace(",", "."))
        except ValueError:
            return
        if 4 <= v <= 400:
            self.mudar(tam=v)
        self.cv.focus_set()

    def _alternar(self, k):
        if self.obj and self.obj["tipo"] == "texto":
            self.mudar(**{k: not self.obj.get(k)})
        else:
            self.status.set("Clique primeiro num texto do slide.")

    def _cor(self):
        if not self.obj or self.obj["tipo"] not in ("texto", "forma"):
            self.status.set("Clique primeiro num texto ou forma.")
            return
        c = colorchooser.askcolor(parent=self)[1]
        if c:
            self.mudar(cor=c)

    def _ordem(self, frente):
        if not self.obj:
            return
        self.guardar()
        objs = self.slide["objs"]
        o = objs.pop(self.sel)
        self.sel = len(objs) if frente else 0
        objs.insert(self.sel, o)
        self.modificar()

    def _centralizar(self):
        if self.obj:
            dw, dh = self.deck["tam"]
            self.mudar(x=(dw - self.obj["w"]) / 2, y=(dh - self.obj["h"]) / 2)

    def apagar(self):
        if self.obj:
            self._fechar_editor(False)
            self.guardar()
            self.slide["objs"].pop(self.sel)
            self.sel = None
            self.modificar()

    def copiar(self):
        if self.obj:
            self._copiado = A.copiar(self.obj)

    def colar(self):
        if self._copiado:
            o = A.copiar(self._copiado)
            o["x"] += 24
            o["y"] += 24
            self.inserir(o)

    def duplicar(self):
        if self.obj:
            self.copiar()
            self.colar()
        else:
            self.duplicar_slide()

    # ================================================================== slides
    def _menu_slide(self):
        m = tk.Menu(self, tearoff=0)
        for n in A.LAYOUTS:
            m.add_command(label=n, command=lambda n=n: self.novo_slide(n))
        m.tk_popup(self.b_slide.winfo_rootx(), self.b_slide.winfo_rooty() + self.b_slide.winfo_height())

    def novo_slide(self, layout):
        self._por(A.LAYOUTS[layout]())

    def duplicar_slide(self):
        self._fechar_editor()
        self._por(A.copiar(self.slide))

    def _por(self, s):
        self._fechar_editor()
        self.guardar()
        self.deck["slides"].insert(self.i + 1, s)
        self.i, self.sel = self.i + 1, None
        self._mostrar_notas()
        self.modificar(True)

    def mover_slide(self, d):
        n = self.i + d
        if 0 <= n < len(self.deck["slides"]):
            self._fechar_editor()
            self.guardar()
            s = self.deck["slides"].pop(self.i)
            self.deck["slides"].insert(n, s)
            self.i = n
            self.modificar(True)

    def excluir_slide(self):
        if len(self.deck["slides"]) == 1:
            self.status.set("A apresentação precisa ter pelo menos um slide.")
            return
        self._fechar_editor(False)
        self.guardar()
        self.deck["slides"].pop(self.i)
        self.i, self.sel = min(self.i, len(self.deck["slides"]) - 1), None
        self._mostrar_notas()
        self.modificar(True)

    def definir_tema(self, t):
        self._fechar_editor()
        self.guardar()
        self.deck["tema"] = t
        self.var_tema.set(t)
        self.modificar(True)

    def _fundo(self):
        c = colorchooser.askcolor(parent=self, title="Fundo deste slide")[1]
        if c:
            self.guardar()
            self.slide["fundo"] = c
            self.modificar()

    # ================================================================== tela cheia
    def apresentar(self):
        self._fechar_editor()
        j = tk.Toplevel(self)
        j.configure(bg="black")
        j.attributes("-fullscreen", True)
        j.attributes("-topmost", True)
        c = tk.Canvas(j, bg="black", highlightthickness=0, cursor="none")
        c.pack(fill="both", expand=True)
        est = {"i": self.i, "preto": False, "t0": time.time()}

        def pintar():
            c.delete("all")
            w, h = max(j.winfo_width(), 200), max(j.winfo_height(), 200)
            if est["i"] >= len(self.deck["slides"]):
                c.create_text(w / 2, h / 2, text="Fim da apresentação — clique ou tecle Esc para sair", fill="#9ca3af",
                              font=("Segoe UI", 16))
                return
            if est["preto"]:
                return
            dw, dh = self.deck["tam"]
            e = min(w / dw, h / dh)
            c.foto = ImageTk.PhotoImage(A.desenhar(self.deck, self.deck["slides"][est["i"]], round(dw * e)))
            c.create_image(w / 2, h / 2, image=c.foto)

        def passo(d):
            if d > 0 and est["i"] >= len(self.deck["slides"]):
                sair()
                return
            est["i"], est["preto"] = max(0, min(est["i"] + d, len(self.deck["slides"]))), False
            pintar()

        def sair(*_):
            j.destroy()
            seg = int(time.time() - est["t0"])
            self.ir(min(est["i"], len(self.deck["slides"]) - 1))
            self.status.set(f"Apresentação encerrada. Duração: {seg // 60} min {seg % 60:02d} s.")
            self.cv.focus_set()

        def tecla(e):
            if e.keysym in ("Escape", "F5"):
                sair()
            elif e.keysym in ("Right", "Down", "space", "Next", "Return"):
                passo(1)
            elif e.keysym in ("Left", "Up", "Prior", "BackSpace"):
                passo(-1)
            elif e.keysym == "Home":
                passo(-est["i"])
            elif e.keysym.lower() == "b":
                est["preto"] = not est["preto"]
                pintar()
        j.bind("<Key>", tecla)
        c.bind("<Button-1>", lambda e: passo(1))
        c.bind("<Button-3>", lambda e: passo(-1))
        c.bind("<Configure>", lambda e: pintar())
        j.focus_force()
        j.passo, j.sair, j.est, j.cv = passo, sair, est, c
        return j

    # ================================================================== arquivos
    def pode_fechar(self) -> bool:
        self._fechar_editor()
        if not self.modificado:
            return True
        r = messagebox.askyesnocancel(TITULO, "A apresentação tem alterações não salvas. Salvar antes de fechar?", parent=self)
        if r is None:
            return False
        return self.salvar() if r else True

    def _menu_novo(self):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Apresentação em branco", command=self.novo, font=("Segoe UI", 9, "bold"))
        m.add_separator()
        for n in A.MODELOS:
            m.add_command(label=n, command=lambda n=n: self.novo(n))
        m.tk_popup(self.b_novo.winfo_rootx(), self.b_novo.winfo_rooty() + self.b_novo.winfo_height())

    def novo(self, modelo=None):
        if self.pode_fechar():
            self.carregar(A.MODELOS[modelo]() if modelo else A.nova())
            self.status.set("Dê dois cliques num texto para escrever.")

    def abrir_dialogo(self):
        if not self.pode_fechar():
            return
        c = filedialog.askopenfilename(title="Abrir apresentação", parent=self, filetypes=[("PowerPoint", "*.pptx")])
        if c:
            self.abrir_arquivo(c, False)

    def abrir_arquivo(self, caminho, perguntar=True):
        if perguntar and not self.pode_fechar():
            return
        try:
            d = A.abrir_pptx(caminho)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não consegui abrir:\n{e}", parent=self)
            return
        self.carregar(d, caminho)
        self._perdas = True            # arquivo de fora: avisa antes de gravar por cima
        try:
            import espaco
            espaco.arquivo_recente(caminho)
        except OSError:
            pass
        self.status.set(f"Aberto: {caminho}  (animações, vídeos e o desenho de fundo do tema original não são carregados)")

    def salvar(self, como=False) -> bool:
        self._fechar_editor()
        destino = self.caminho
        if destino and not como and self._perdas:
            como = not messagebox.askyesno(
                TITULO, "Salvar por cima pode retirar do arquivo original animações, vídeos, gráficos nativos e o fundo do "
                        "tema.\n\nQuer mesmo substituir? («Não» deixa escolher outro nome.)", parent=self)
        if como or not destino:
            destino = filedialog.asksaveasfilename(title="Salvar apresentação", parent=self, defaultextension=".pptx",
                                                   initialfile=os.path.basename(destino or "Apresentação.pptx"),
                                                   filetypes=[("PowerPoint", "*.pptx")])
            if not destino:
                return False
        try:
            A.salvar_pptx(self.deck, destino)
        except PermissionError:
            messagebox.showerror(TITULO, "Não foi possível gravar: o arquivo está aberto em outro programa (feche o "
                                         "PowerPoint) ou a pasta está protegida.", parent=self)
            return False
        self.caminho, self.modificado, self._perdas = destino, False, False
        self._titulo()
        self.status.set(f"Salvo em: {destino}")
        return True

    def _menu_exportar(self):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="PDF (.pdf)", command=lambda: self.exportar(".pdf"))
        m.add_command(label="PDF com as anotações", command=lambda: self.exportar(".pdf", notas=True))
        m.add_command(label="Imagens PNG (uma por slide)", command=lambda: self.exportar(".png"))
        m.add_command(label="LibreOffice (.odp)", command=lambda: self.exportar(".odp"))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def exportar(self, ext, notas=False):
        self._fechar_editor()
        base = os.path.splitext(os.path.basename(self.caminho or "Apresentação"))[0]
        try:
            if ext == ".png":
                destino = filedialog.askdirectory(title="Pasta para as imagens", parent=self)
                if not destino:
                    return None
                n = len(A.salvar_imagens(self.deck, destino, base))
                self.status.set(f"{n} imagem(ns) salva(s) em {destino}")
            else:
                destino = filedialog.asksaveasfilename(title="Exportar", parent=self, defaultextension=ext,
                                                       initialfile=base + ext, filetypes=[(ext.upper(), "*" + ext)])
                if not destino:
                    return None
                A.salvar_pdf(self.deck, destino, notas) if ext == ".pdf" else A.salvar(self.deck, destino)
                self.status.set(f"Exportado: {destino}")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível exportar:\n{e}", parent=self)
            return None
        if messagebox.askyesno(TITULO, f"Pronto:\n{destino}\n\nAbrir agora?", parent=self):
            os.startfile(destino)  # noqa: S606
        return destino
