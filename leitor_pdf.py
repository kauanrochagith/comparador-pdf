"""Leitor de PDF (estilo Foxit): rolagem contínua, miniaturas, sumário, busca, seleção e cópia de texto,
marca-texto, sublinhado, notas, caneta, caixa de texto, formulários, girar/excluir páginas e impressão."""
from __future__ import annotations

import os
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import fitz
from PIL import Image, ImageTk

import ui_comum

TITULO = "GoDocs"
EMOJI = ("Segoe UI Emoji", 9)
VAO = 12
CORES = {"Amarelo": (1, .92, .23), "Verde": (.55, .9, .45), "Azul": (.4, .75, 1), "Rosa": (1, .6, .8),
         "Vermelho": (.86, .1, .1), "Preto": (0, 0, 0)}
MODOS = {"texto": "Selecionar", "mao": "Mão", "realce": "Marca-texto", "sublinhar": "Sublinhar", "riscar": "Riscar",
         "nota": "Nota", "caneta": "Caneta", "escrever": "Escrever", "retangulo": "Retângulo", "borracha": "Borracha"}

AJUDA = """
@leitor_pdf
P: Leia PDFs dentro do app e faça anotações, como no Foxit Reader: marca-texto, notas, caneta, texto, formulários, busca e impressão. As anotações ficam dentro do próprio PDF e aparecem em qualquer leitor.
1. Clique em «Abrir» e escolha o PDF.
2. Role com a roda do mouse. Use Ctrl + roda para aproximar ou afastar.
3. Para marcar um trecho, clique em «Marca-texto» e arraste sobre o texto.
4. Para preencher um formulário, clique no campo com a ferramenta «Selecionar».
5. Clique em «Salvar» para gravar no mesmo arquivo ou em «Salvar como» para criar outro.
D: Atalhos: Ctrl+O abrir, Ctrl+S salvar, Ctrl+F localizar, F3 próxima ocorrência, Ctrl+C copiar o texto selecionado, Ctrl+Z desfazer, Ctrl+P imprimir, Home e End primeira e última página.
D: PDF escaneado (foto) não tem texto para selecionar ou buscar: passe antes pela função «OCR».
D: Se o PDF tem assinatura digital, qualquer anotação salva invalida a assinatura: use «Salvar como» e guarde o original.
- Abrir: Escolhe o PDF. Se tiver senha, o app pergunta.
- Salvar: Grava as anotações no mesmo arquivo.
- Salvar como: Grava em outro arquivo e deixa o original como estava.
- Imprimir: Manda para a impressora padrão do Windows.
- Desfazer: Volta a última anotação ou alteração (Ctrl+Z).
- Miniaturas: Mostra as páginas pequenas ao lado; clique para ir.
- Sumário: Mostra os capítulos, quando o PDF tem.
- Página: Digite o número e tecle Enter.
- −: Afasta.
- +: Aproxima.
- Largura: Ajusta a página à largura da janela.
- Página inteira: Mostra a página toda.
- Selecionar: Seleciona texto para copiar (Ctrl+C) e preenche formulários.
- Mão: Arrasta a página.
- Marca-texto: Pinta o fundo do texto, como caneta marca-texto.
- Sublinhar: Linha embaixo do texto.
- Riscar: Linha no meio do texto.
- Nota: Clique na página e escreva um recado; aparece como um balãozinho. Clique nele com «Selecionar» para ler ou alterar.
- Caneta: Desenho livre.
- Escrever: Clique e digite um texto sobre a página.
- Retângulo: Arraste para contornar uma parte.
- Borracha: Clique numa anotação para apagar.
- Cor: Cor das próximas anotações.
- Localizar: Procura uma palavra em todas as páginas.
- ◀: Ocorrência anterior.
- ▶: Próxima ocorrência.
- Girar: Gira a página atual 90 graus.
- Excluir página: Retira a página atual.
- Copiar texto: Copia todo o texto da página atual.
"""


class PaginaLeitor(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai)
        self.status = status
        self.doc = None
        self.caminho = None
        self.modificado = False
        self.zoom, self.ajuste = 1.0, "largura"
        self.modo = "texto"
        self.atual = 0
        self._fotos, self._mini = {}, {}
        self._desf: list[bytes] = []
        self._pos: list[tuple[float, float, float, float]] = []       # x, y, largura, altura de cada página (tela)
        self._sel = None                                              # (página, [palavras])
        self._achados, self._k = [], -1
        self._arr = None
        self._montar()

    # ================================================================== interface
    def _montar(self):
        B = ui_comum.botao
        nb, fl = ui_comum.faixa(self, ["Ler e anotar", "Páginas"])
        nb.pack(fill="x", padx=8, pady=(6, 0))
        ini, pag = fl.values()
        g = ui_comum.grupo(ini, "Arquivo")
        B(g, "📂 Abrir", self.abrir_dialogo, "Ctrl+O", EMOJI)
        B(g, "💾 Salvar", self.salvar, "Gravar no mesmo arquivo (Ctrl+S)", EMOJI)
        B(g, "Salvar como…", lambda: self.salvar(True), "Gravar em outro arquivo")
        B(g, "🖨 Imprimir", self.imprimir, "Ctrl+P", EMOJI)
        B(g, "↶ Desfazer", self.desfazer, "Ctrl+Z")
        g = ui_comum.grupo(ini, "Zoom")
        B(g, "−", lambda: self.dar_zoom(1 / 1.2), "Afastar")
        self.lbl_zoom = tk.Label(g, text="100%", bg=ui_comum.FUNDO, width=5)
        self.lbl_zoom.pack(side="left")
        B(g, "+", lambda: self.dar_zoom(1.2), "Aproximar")
        B(g, "Largura", lambda: self.ajustar("largura"), "Ajustar à largura")
        B(g, "Página inteira", lambda: self.ajustar("pagina"), "Ver a página toda")
        g = ui_comum.grupo(ini, "Ferramentas")
        self.b_modo = {}
        for m, t in MODOS.items():
            self.b_modo[m] = B(g, t, lambda m=m: self.definir_modo(m), t)
        self.var_cor = tk.StringVar(value="Amarelo")
        tk.Label(g, text="Cor:", bg=ui_comum.FUNDO).pack(side="left")
        ttk.Combobox(g, textvariable=self.var_cor, values=list(CORES), state="readonly", width=9).pack(side="left", padx=3)
        g = ui_comum.grupo(ini, "Localizar")
        self.var_busca = tk.StringVar()
        self.e_busca = ttk.Entry(g, textvariable=self.var_busca, width=18)
        self.e_busca.pack(side="left", padx=3)
        self.e_busca.bind("<Return>", lambda e: self.localizar())
        B(g, "Localizar", self.localizar, "Procurar (Ctrl+F)")
        B(g, "◀", lambda: self.proximo(-1), "Anterior")
        B(g, "▶", lambda: self.proximo(1), "Próxima (F3)")
        g = ui_comum.grupo(pag, "Painel lateral")
        B(g, "Miniaturas", lambda: self._lateral("mini"), "Páginas pequenas")
        B(g, "Sumário", lambda: self._lateral("sumario"), "Capítulos")
        g = ui_comum.grupo(pag, "Página atual")
        B(g, "Girar", self.girar, "90 graus")
        B(g, "Excluir página", self.excluir_pagina, "Retirar a página atual")
        B(g, "Copiar texto", self.copiar_pagina, "Copiar o texto da página")

        corpo = tk.Frame(self, bg="#7a7f87")
        corpo.pack(fill="both", expand=True, padx=8, pady=(4, 0))
        self.lat = tk.Frame(corpo, bg="#e5e7eb", width=170)
        self.lat.pack(side="left", fill="y")
        self.lat.pack_propagate(False)
        sm = ttk.Scrollbar(self.lat)
        sm.pack(side="right", fill="y")
        self.cv_m = tk.Canvas(self.lat, bg="#e5e7eb", highlightthickness=0, yscrollcommand=sm.set)
        self.cv_m.pack(fill="both", expand=True)
        sm.configure(command=lambda *a: (self.cv_m.yview(*a), self._pintar_mini()))
        self.cv_m.bind("<Button-1>", lambda e: self.ir(int(self.cv_m.canvasy(e.y) // 160)))
        self.cv_m.bind("<MouseWheel>", lambda e: (self.cv_m.yview_scroll(-1 if e.delta > 0 else 1, "units"),
                                                  self._pintar_mini()))
        self.tv = ttk.Treeview(self.lat, show="tree")
        self.tv.bind("<<TreeviewSelect>>", lambda e: self.tv.selection() and self.ir(
            int(self.tv.item(self.tv.selection()[0], "values")[0]) - 1))
        sv = ttk.Scrollbar(corpo, command=self._rolar_barra)
        sv.pack(side="right", fill="y")
        sh = ttk.Scrollbar(corpo, orient="horizontal", command=lambda *a: (self.cv.xview(*a), self._visiveis()))
        sh.pack(side="bottom", fill="x")
        c = self.cv = tk.Canvas(corpo, bg="#7a7f87", highlightthickness=0, takefocus=1, yscrollcommand=sv.set,
                                xscrollcommand=sh.set, yscrollincrement=1, xscrollincrement=1)
        c.pack(side="left", fill="both", expand=True)
        c.bind("<Configure>", lambda e: self._redimensionou())
        c.bind("<Button-1>", self._clique)
        c.bind("<B1-Motion>", self._arrastar)
        c.bind("<ButtonRelease-1>", self._soltar)
        c.bind("<Double-Button-1>", self._duplo)
        c.bind("<MouseWheel>", lambda e: self._rolar(-e.delta))
        c.bind("<Control-MouseWheel>", lambda e: self.dar_zoom(1.1 if e.delta > 0 else 1 / 1.1))
        c.bind("<Shift-MouseWheel>", lambda e: (c.xview_scroll(-e.delta, "units"), self._visiveis()))
        for t, f in (("o", self.abrir_dialogo), ("s", self.salvar), ("f", self.e_busca.focus_set), ("c", self.copiar),
                     ("z", self.desfazer), ("p", self.imprimir)):
            for k in (t, t.upper()):
                c.bind(f"<Control-{k}>", lambda e, f=f: (f(), "break")[1])
        for k, f in (("Down", lambda: self._rolar(60)), ("Up", lambda: self._rolar(-60)), ("F3", lambda: self.proximo(1)),
                     ("Next", lambda: self._rolar(c.winfo_height() - 40)), ("Prior", lambda: self._rolar(40 - c.winfo_height())),
                     ("Home", lambda: self.ir(0)), ("End", lambda: self.doc and self.ir(self.doc.page_count - 1)),
                     ("space", lambda: self._rolar(c.winfo_height() - 40))):
            c.bind(f"<{k}>", lambda e, f=f: (f(), "break")[1])
        rod = tk.Frame(self, bg="#f1f5f9")
        rod.pack(fill="x", padx=8, pady=(0, 6))
        tk.Label(rod, text="Página:", bg="#f1f5f9").pack(side="left", padx=(6, 2))
        self.var_pag = tk.StringVar(value="")
        e = ttk.Entry(rod, textvariable=self.var_pag, width=5, justify="center")
        e.pack(side="left", pady=2)
        e.bind("<Return>", lambda _: self.var_pag.get().isdigit() and self.ir(int(self.var_pag.get()) - 1))
        self.lbl_tot = tk.Label(rod, text="", bg="#f1f5f9")
        self.lbl_tot.pack(side="left", padx=4)
        self.lbl_arq = tk.Label(rod, text="Nenhum PDF aberto", bg="#f1f5f9", fg="#6b7280")
        self.lbl_arq.pack(side="right", padx=8)
        self.definir_modo("texto")

    def _lateral(self, qual):
        for w, n in ((self.cv_m, "mini"), (self.tv, "sumario")):
            w.pack_forget()
            if n == qual:
                w.pack(fill="both", expand=True)
        if qual == "sumario" and self.doc and not self.doc.get_toc():
            self.status.set("Este PDF não tem sumário.")

    def definir_modo(self, m):
        self.modo = m
        for k, b in self.b_modo.items():
            b.configure(relief="sunken" if k == m else "flat", bg="#c7d2fe" if k == m else ui_comum.FUNDO)
        self.cv.configure(cursor={"mao": "fleur", "texto": "xterm", "nota": "plus", "caneta": "pencil",
                                  "borracha": "X_cursor"}.get(m, "crosshair"))
        if m in ("caneta", "retangulo", "escrever") and self.var_cor.get() == "Amarelo":
            self.var_cor.set("Vermelho")
        elif m == "realce" and self.var_cor.get() in ("Vermelho", "Preto"):
            self.var_cor.set("Amarelo")

    # ================================================================== arquivo
    def pode_fechar(self):
        if not self.modificado:
            return True
        r = messagebox.askyesnocancel(TITULO, "O PDF tem alterações não salvas. Salvar antes de fechar?", parent=self)
        return False if r is None else self.salvar() if r else True

    def abrir_dialogo(self):
        c = filedialog.askopenfilename(title="Abrir PDF", parent=self, filetypes=[("PDF", "*.pdf")])
        if c:
            self.abrir_arquivo(c)

    def precarregar(self, caminho):
        self.abrir_arquivo(caminho)

    def abrir_arquivo(self, caminho):
        if not self.pode_fechar():
            return
        try:
            with open(caminho, "rb") as f:              # em memória: não prende o arquivo
                d = fitz.open("pdf", f.read())
            while d.needs_pass:
                s = simpledialog.askstring(TITULO, "Este PDF tem senha. Digite a senha:", show="•", parent=self)
                if s is None:
                    return
                if not d.authenticate(s):
                    messagebox.showwarning(TITULO, "Senha incorreta.", parent=self)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não consegui abrir:\n{e}", parent=self)
            return
        self.doc, self.caminho, self.modificado, self._desf = d, caminho, False, []
        self._assinado = d.get_sigflags() > 0
        self.atual = 0
        self._novo_conteudo()
        self.cv.yview_moveto(0)
        self.cv.focus_set()
        try:
            import espaco
            espaco.arquivo_recente(caminho)
        except OSError:
            pass
        campos = bool(d.is_form_pdf)
        self.status.set(f"Aberto: {caminho}" + ("  •  tem formulário: clique nos campos para preencher" if campos else ""))

    def _novo_conteudo(self):
        self._fotos.clear()
        self._mini.clear()
        self._achados, self._k, self._sel = [], -1, None
        self.atual = min(self.atual, self.doc.page_count - 1)
        self.tv.delete(*self.tv.get_children())
        pais = {0: ""}
        for niv, t, p in self.doc.get_toc():
            pais[niv] = self.tv.insert(pais.get(niv - 1, ""), "end", text=t, values=(max(p, 1),), open=niv == 1)
        self._layout()

    def salvar(self, como=False):
        if not self.doc:
            return False
        destino = self.caminho
        if self._assinado and not como:
            como = not messagebox.askyesno(TITULO, "Este PDF tem assinatura digital. Salvar por cima invalida a "
                                                   "assinatura.\n\nGravar mesmo assim? («Não» deixa salvar uma cópia.)",
                                           parent=self)
        if como:
            destino = filedialog.asksaveasfilename(title="Salvar PDF", parent=self, defaultextension=".pdf",
                                                   initialfile=os.path.splitext(os.path.basename(destino))[0] + "_anotado.pdf",
                                                   filetypes=[("PDF", "*.pdf")])
            if not destino:
                return False
        try:
            tmp = destino + ".tmp"
            with open(tmp, "wb") as f:
                f.write(self.doc.tobytes(garbage=3, deflate=True, encryption=fitz.PDF_ENCRYPT_KEEP))
            os.replace(tmp, destino)
        except (OSError, RuntimeError, ValueError) as e:
            try:
                os.remove(destino + ".tmp")
            except OSError:
                pass
            messagebox.showerror(TITULO, f"Não foi possível gravar (o arquivo pode estar aberto em outro programa):\n{e}",
                                 parent=self)
            return False
        self.caminho, self.modificado = destino, False
        self._rotulos()
        self.status.set(f"Salvo em: {destino}")
        return True

    def imprimir(self):
        if not self.doc:
            return
        pdf = os.path.join(tempfile.mkdtemp(), "imprimir.pdf")
        self.doc.save(pdf)
        try:
            os.startfile(pdf, "print")  # noqa: S606
            self.status.set("Enviado para a impressora padrão.")
        except OSError:
            os.startfile(pdf)  # noqa: S606

    def _guardar(self):
        self._desf.append(self.doc.tobytes(encryption=fitz.PDF_ENCRYPT_NONE))
        limite = 20 if len(self._desf[-1]) < 5_000_000 else 4
        del self._desf[:-limite]

    def _mudou(self, pagina=None):
        self.modificado = True
        if pagina is None:
            self._novo_conteudo()
        else:
            self._fotos.pop(pagina, None)
            self._mini.pop(pagina, None)
            self._visiveis()
            self._pintar_mini()
        self._rotulos()

    def desfazer(self):
        if not self._desf:
            self.status.set("Nada para desfazer.")
            return
        y = self.cv.yview()[0]
        self.doc = fitz.open("pdf", self._desf.pop())
        self._mudou()
        self.cv.yview_moveto(y)
        self._visiveis()

    # ================================================================== exibição
    def _redimensionou(self):
        if self.doc:
            f = self.cv.yview()[0]
            self._layout()
            self.cv.yview_moveto(f)
            self._visiveis()
        else:
            self.cv.delete("all")
            self.cv.create_text(self.cv.winfo_width() / 2, self.cv.winfo_height() / 2, fill="white",
                                text="Clique em «Abrir» para ler um PDF", font=("Segoe UI", 14))

    def _layout(self):
        c = self.cv
        W, H = max(c.winfo_width(), 100), max(c.winfo_height(), 100)
        rs = [p.rect for p in self.doc]
        if self.ajuste == "largura":
            self.zoom = (W - 30) / max(r.width for r in rs)
        elif self.ajuste == "pagina":
            r = rs[self.atual]
            self.zoom = min((W - 30) / r.width, (H - 2 * VAO) / r.height)
        self.zoom = min(max(self.zoom, .1), 6)
        self._pos, y = [], VAO
        larg = max(W, max(r.width for r in rs) * self.zoom + 20)
        for r in rs:
            w, h = r.width * self.zoom, r.height * self.zoom
            self._pos.append(((larg - w) / 2, y, w, h))
            y += h + VAO
        self._fotos.clear()
        c.delete("all")
        c.configure(scrollregion=(0, 0, larg, y))
        for i, (x, yy, w, h) in enumerate(self._pos):
            c.create_rectangle(x, yy, x + w, yy + h, fill="white", outline="#4b5563")
        self.cv_m.configure(scrollregion=(0, 0, 150, 160 * len(rs)))
        self._pintar_mini()
        self._visiveis()
        self._rotulos()

    def _rotulos(self):
        self.lbl_zoom.configure(text=f"{self.zoom * 100:.0f}%")
        self.var_pag.set(str(self.atual + 1))
        self.lbl_tot.configure(text=f"de {self.doc.page_count}")
        self.lbl_arq.configure(text=("● " if self.modificado else "") + os.path.basename(self.caminho))

    def _rolar_barra(self, *a):
        if self.doc:
            self.cv.yview(*a)
            self._visiveis()

    def _rolar(self, d):
        if self.doc:
            self.cv.yview_scroll(int(d), "units")
            self._visiveis()

    def _foto(self, i):
        pix = self.doc[i].get_pixmap(matrix=fitz.Matrix(self.zoom, self.zoom), alpha=False)
        return ImageTk.PhotoImage(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))

    def _visiveis(self):
        """Só as páginas na tela são desenhadas (PDF de mil páginas abre na hora)."""
        if not self.doc:
            return
        c = self.cv
        topo = c.canvasy(0)
        fim = topo + c.winfo_height()
        vis = [i for i, (_, y, _, h) in enumerate(self._pos) if y < fim and y + h > topo]
        for i in [k for k in self._fotos if k not in vis]:
            c.delete(f"p{i}")
            del self._fotos[i]
        for i in vis:
            if i not in self._fotos:
                c.delete(f"p{i}")
                self._fotos[i] = self._foto(i)
                c.create_image(self._pos[i][0], self._pos[i][1], image=self._fotos[i], anchor="nw", tags=(f"p{i}",))
        meio = topo + c.winfo_height() / 3
        atual = next((i for i in vis if self._pos[i][1] + self._pos[i][3] + VAO >= meio), self.atual)
        if atual != self.atual:
            self.atual = atual
            self.var_pag.set(str(atual + 1))
            self._pintar_mini(True)
        self._marcas()

    def _marcas(self):
        c = self.cv
        c.delete("marca")
        k = self.zoom
        for n, (i, q) in enumerate(self._achados):
            if i in self._fotos:
                x, y = self._pos[i][:2]
                r = q.rect * self.doc[i].rotation_matrix
                c.create_rectangle(x + r.x0 * k, y + r.y0 * k, x + r.x1 * k, y + r.y1 * k, tags="marca", width=2,
                                   outline="#ea580c" if n == self._k else "#facc15")
        if self._sel and self._sel[0] in self._fotos:
            x, y = self._pos[self._sel[0]][:2]
            m = self.doc[self._sel[0]].rotation_matrix       # texto vem nas medidas da página sem giro
            for w in (fitz.Rect(v[:4]) * m for v in self._sel[1]):
                c.create_rectangle(x + w[0] * k, y + w[1] * k, x + w[2] * k, y + w[3] * k, fill="#3b82f6", outline="",
                                   stipple="gray50", tags="marca")

    def _pintar_mini(self, seguir=False):
        if not self.doc:
            return
        c = self.cv_m
        if seguir:
            a, b = c.yview()
            t = self.doc.page_count
            if not a <= self.atual / t <= b - 1 / t:
                c.yview_moveto(max(self.atual - 1, 0) / t)
        c.delete("all")
        ini = int(max(c.canvasy(0), 0) // 160)
        for i in range(ini, min(ini + c.winfo_height() // 160 + 2, self.doc.page_count)):
            if i not in self._mini:
                r = self.doc[i].rect
                e = min(120 / r.width, 130 / r.height)
                p = self.doc[i].get_pixmap(matrix=fitz.Matrix(e, e), alpha=False)
                self._mini[i] = ImageTk.PhotoImage(Image.frombytes("RGB", (p.width, p.height), p.samples))
            f = self._mini[i]
            c.create_image(75, i * 160 + 72, image=f)
            w, h = f.width() / 2 + 2, f.height() / 2 + 2
            c.create_rectangle(75 - w, i * 160 + 72 - h, 75 + w, i * 160 + 72 + h, width=3 if i == self.atual else 1,
                               outline="#6d28d9" if i == self.atual else "#9ca3af")
            c.create_text(75, i * 160 + 148, text=str(i + 1), font=("Segoe UI", 8))

    def ir(self, i, y=0):
        if self.doc and 0 <= i < self.doc.page_count:
            tot = float(self.cv.cget("scrollregion").split()[3])
            self.cv.yview_moveto(max(self._pos[i][1] + y * self.zoom - VAO, 0) / tot)
            self.atual = i
            self.var_pag.set(str(i + 1))
            self._visiveis()
            self.atual = i
            self._pintar_mini(True)

    def dar_zoom(self, f):
        if self.doc:
            p = self.cv.yview()[0]
            self.ajuste, self.zoom = None, self.zoom * f
            self._layout()
            self.cv.yview_moveto(p)
            self._visiveis()

    def ajustar(self, como):
        if self.doc:
            i = self.atual
            self.ajuste = como
            self._layout()
            self.ir(i)

    # ================================================================== mouse
    def _pt(self, e, pag=None):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        if pag is None:
            pag = next((i for i in self._fotos if self._pos[i][1] <= y <= self._pos[i][1] + self._pos[i][3]
                        and self._pos[i][0] <= x <= self._pos[i][0] + self._pos[i][2]), None)
            if pag is None:
                return None, None
        px, py, w, h = self._pos[pag]
        return pag, fitz.Point(min(max((x - px) / self.zoom, 0), w / self.zoom), min(max((y - py) / self.zoom, 0), h / self.zoom))

    def _palavras(self, pag, a, b):
        """Palavras entre dois pontos, na ordem de leitura (como selecionar texto num editor)."""
        pg = self.doc[pag]
        a, b = a * pg.derotation_matrix, b * pg.derotation_matrix
        ws = pg.get_text("words", sort=True)
        if not ws:
            return []

        def perto(p):
            return min(range(len(ws)), key=lambda n: max(ws[n][1] - p.y, p.y - ws[n][3], 0) * 5 + max(
                ws[n][0] - p.x, p.x - ws[n][2], 0))
        i, j = sorted((perto(a), perto(b)))
        return ws[i:j + 1]

    def _clique(self, e):
        self.cv.focus_set()
        self._sel = None
        if not self.doc:
            return
        pag, p = self._pt(e)
        self._marcas()
        if pag is None:
            return
        if self.modo == "mao":
            self._arr = ("mao", e.x, e.y)
        elif self.modo == "nota":
            self._nota(pag, p)
        elif self.modo == "escrever":
            self._escrever(pag, p)
        elif self.modo == "borracha":
            self._apagar(pag, p)
        else:
            if self.modo == "texto" and (self._campo(pag, p) or self._abrir_nota(pag, p) or self._link(pag, p)):
                return
            self._arr = (self.modo, pag, p, [p])

    def _arrastar(self, e):
        if not self._arr:
            return
        if self._arr[0] == "mao":
            _, x, y = self._arr
            self.cv.yview_scroll(int(y - e.y), "units")
            self.cv.xview_scroll(int(x - e.x), "units")
            self._arr = ("mao", e.x, e.y)
            self._visiveis()
            return
        modo, pag, a, pts = self._arr
        _, p = self._pt(e, pag)
        ox, oy = self._pos[pag][:2]
        k = self.zoom
        if modo == "caneta":
            q = pts[-1]
            pts.append(p)
            self.cv.create_line(ox + q.x * k, oy + q.y * k, ox + p.x * k, oy + p.y * k, width=2, fill=self._hex(), tags="tmp")
        elif modo == "retangulo":
            self.cv.delete("tmp")
            self.cv.create_rectangle(ox + a.x * k, oy + a.y * k, ox + p.x * k, oy + p.y * k, width=2, outline=self._hex(),
                                     tags="tmp")
            self._arr = (modo, pag, a, [a, p])
        else:
            self._sel = (pag, self._palavras(pag, a, p))
            self._marcas()
            if not self._sel[1]:
                self.status.set("Esta página não tem texto selecionável (PDF escaneado?). Use a função OCR.")

    def _soltar(self, e):
        arr, self._arr = self._arr, None
        self.cv.delete("tmp")
        if not arr or arr[0] == "mao":
            return
        modo, pag, _, pts = arr
        pg = self.doc[pag]
        m = pg.derotation_matrix
        if modo == "caneta" and len(pts) > 2:
            self._guardar()
            an = pg.add_ink_annot([[tuple(p * m) for p in pts]])
            an.set_border(width=2)
        elif modo == "retangulo" and len(pts) == 2:
            r = fitz.Rect(pts[0], pts[1]).normalize()
            if r.width < 3 or r.height < 3:
                return
            self._guardar()
            an = pg.add_rect_annot(r * m)
            an.set_border(width=2)
        elif modo in ("realce", "sublinhar", "riscar") and self._sel and self._sel[1]:
            self._guardar()
            qs = [r.quad for r in self._linhas(self._sel[1])]
            an = {"realce": pg.add_highlight_annot, "sublinhar": pg.add_underline_annot,
                  "riscar": pg.add_strikeout_annot}[modo](qs)
            self._sel = None
        else:
            return
        an.set_colors(stroke=CORES[self.var_cor.get()])
        an.update()
        self._mudou(pag)

    @staticmethod
    def _linhas(ws):
        out = {}
        for w in ws:
            out.setdefault((w[5], w[6]), fitz.Rect(w[:4])).include_rect(fitz.Rect(w[:4]))
        return list(out.values())

    def _hex(self):
        return "#%02x%02x%02x" % tuple(int(v * 255) for v in CORES[self.var_cor.get()])

    def _duplo(self, e):
        if self.doc and self.modo == "texto":
            pag, p = self._pt(e)
            if pag is not None:
                pg = self.doc[pag]
                ws = [w for w in pg.get_text("words") if fitz.Rect(w[:4]).contains(p * pg.derotation_matrix)]
                self._sel = (pag, ws) if ws else None
                self._marcas()

    # ================================================================== anotações e formulários
    def _nota(self, pag, p):
        t = simpledialog.askstring(TITULO, "Texto da nota:", parent=self)
        if t:
            self._guardar()
            pg = self.doc[pag]
            an = pg.add_text_annot(p * pg.derotation_matrix, t, icon="Comment")
            an.set_colors(stroke=CORES[self.var_cor.get()])
            an.update()
            self._mudou(pag)

    def _escrever(self, pag, p):
        t = simpledialog.askstring(TITULO, "Texto para escrever na página:", parent=self)
        if not t:
            return
        self._guardar()
        pg = self.doc[pag]
        larg = fitz.get_text_length(t, fontsize=12) + 10
        r = fitz.Rect(p.x, p.y - 10, min(p.x + larg, max(pg.rect.width - 4, p.x + 40)), p.y + 10)
        while fitz.get_text_length(t, fontsize=12) > (r.width - 6) * (r.height // 16):      # quebra quando não cabe
            r.y1 += 16
        an = pg.add_freetext_annot(r * pg.derotation_matrix, t, fontsize=12, text_color=CORES[self.var_cor.get()],
                                   rotate=pg.rotation)
        an.update()
        self._mudou(pag)

    def _anot_em(self, pag, p):
        pg = self.doc[pag]
        q = p * pg.derotation_matrix
        achadas = [a for a in pg.annots() or [] if (a.rect + (-3, -3, 3, 3)).contains(q)]
        return pg, (achadas[-1] if achadas else None)

    def _abrir_nota(self, pag, p):
        pg, a = self._anot_em(pag, p)
        if a is None or a.type[0] != fitz.PDF_ANNOT_TEXT:
            return False
        t = simpledialog.askstring(TITULO, "Nota (altere se quiser):", initialvalue=a.info.get("content", ""), parent=self)
        if t is not None and t != a.info.get("content"):
            xref = a.xref
            self._guardar()
            pg = self.doc[pag]
            a = next(x for x in pg.annots() if x.xref == xref)
            a.set_info(content=t)
            a.update()
            self._mudou(pag)
        return True

    def _apagar(self, pag, p):
        pg, a = self._anot_em(pag, p)
        if a is None:
            self.status.set("Nenhuma anotação nesse ponto.")
            return
        xref = a.xref
        self._guardar()
        pg = self.doc[pag]
        pg.delete_annot(next(x for x in pg.annots() if x.xref == xref))
        self._mudou(pag)

    def _link(self, pag, p):
        for l in self.doc[pag].get_links():
            if fitz.Rect(l["from"]).contains(p):
                if l["kind"] == fitz.LINK_GOTO:
                    self.ir(l["page"])
                    return True
                uri = l.get("uri", "")
                if uri.lower().startswith(("http://", "https://", "mailto:")):
                    if messagebox.askyesno(TITULO, f"Abrir este endereço no navegador?\n\n{uri}", parent=self):
                        import webbrowser
                        webbrowser.open(uri)
                    return True
        return False

    def _campo(self, pag, p):
        pg = self.doc[pag]
        q = p * pg.derotation_matrix
        w = next((w for w in pg.widgets() or [] if w.rect.contains(q)), None)
        if w is None or w.field_flags and w.field_flags & 1:             # somente leitura
            return False
        xref, t = w.xref, w.field_type
        novo = None
        if t == fitz.PDF_WIDGET_TYPE_CHECKBOX:
            novo = w.field_value in (None, "", "Off", False)
        elif t == fitz.PDF_WIDGET_TYPE_RADIOBUTTON:
            novo = True
        elif t in (fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX):
            m = tk.Menu(self, tearoff=0)
            for op in w.choice_values or []:
                v = op if isinstance(op, str) else op[1]
                m.add_command(label=v, command=lambda v=v: self.preencher(pag, xref, v))
            m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
            return True
        elif t == fitz.PDF_WIDGET_TYPE_TEXT:
            novo = simpledialog.askstring(TITULO, f"{w.field_label or w.field_name or 'Campo'}:",
                                          initialvalue=w.field_value or "", parent=self)
        else:
            return False
        if novo is not None:
            self.preencher(pag, xref, novo)
        return True

    def preencher(self, pag, xref, valor):
        self._guardar()
        pg = self.doc[pag]                 # a página precisa continuar viva enquanto o campo é usado
        w = next(x for x in pg.widgets() if x.xref == xref)
        w.field_value = valor
        w.update()
        self._mudou(pag)

    # ================================================================== texto e busca
    def copiar(self):
        if self._sel and self._sel[1]:
            linhas = {}
            for w in self._sel[1]:
                linhas.setdefault((w[5], w[6]), []).append(w[4])
            self._por_area("\n".join(" ".join(v) for v in linhas.values()))
            self.status.set("Texto copiado.")

    def copiar_pagina(self):
        if self.doc:
            self._por_area(self.doc[self.atual].get_text())
            self.status.set(f"Texto da página {self.atual + 1} copiado.")

    def _por_area(self, t):
        self.clipboard_clear()
        self.clipboard_append(t)

    def localizar(self):
        t = self.var_busca.get().strip()
        if not self.doc or not t:
            return
        if getattr(self, "_termo", None) == t and self._achados:
            self.proximo(1)
            return
        self._termo = t
        self._achados = [(i, q) for i, p in enumerate(self.doc) for q in p.search_for(t, quads=True)]
        self._k = next((n for n, (i, _) in enumerate(self._achados) if i >= self.atual), 0) - 1
        if not self._achados:
            self._marcas()
            self.status.set(f"«{t}» não encontrado.")
        else:
            self.proximo(1)

    def proximo(self, d):
        if self._achados:
            self._k = (self._k + d) % len(self._achados)
            i, q = self._achados[self._k]
            self.ir(i, max((q.rect * self.doc[i].rotation_matrix).y0 - 80, 0))
            self.status.set(f"«{self._termo}»: {self._k + 1} de {len(self._achados)} (página {i + 1}).")

    # ================================================================== páginas
    def girar(self):
        if self.doc:
            i = self.atual
            self._guardar()
            self.doc[i].set_rotation((self.doc[i].rotation + 90) % 360)
            self._mudou()
            self.ir(i)

    def excluir_pagina(self):
        if not self.doc:
            return
        if self.doc.page_count == 1:
            messagebox.showinfo(TITULO, "O PDF precisa ter pelo menos uma página.", parent=self)
            return
        if messagebox.askyesno(TITULO, f"Excluir a página {self.atual + 1}?", parent=self):
            i = self.atual
            self._guardar()
            self.doc.delete_page(i)
            self._mudou()
            self.ir(min(i, self.doc.page_count - 1))
