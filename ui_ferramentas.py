"""Telas das ferramentas de PDF (uma tela por ferramenta, abertas a partir da tela inicial)."""
from __future__ import annotations

import io
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import pymupdf

import dois_arquivos
import ferramentas_pdf as fp

TITULO = "GoDocs"
T_PDF = [("Arquivos PDF", "*.pdf")]
T_IMG = [("Imagens", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.gif *.webp")]
T_PDF_IMG = [("PDF ou imagens", "*.pdf *.jpg *.jpeg *.png *.bmp *.tif *.tiff")] + T_PDF + T_IMG
T_WORD = [("Documentos do Word", "*.docx *.doc *.rtf *.odt")]
T_EXCEL = [("Planilhas do Excel", "*.xlsx *.xlsm *.xls *.ods *.csv")]
T_PPT = [("Apresentações do PowerPoint", "*.pptx *.ppt *.odp")]
T_HTML = [("Páginas HTML", "*.html *.htm")]
CORES = {"Cinza": (0.55, 0.55, 0.55), "Preto": (0, 0, 0), "Vermelho": (0.8, 0.05, 0.05),
         "Azul": (0.1, 0.3, 0.75), "Verde": (0.1, 0.5, 0.2)}


def _base(caminho: str) -> str:
    return os.path.splitext(os.path.basename(caminho))[0]


# ============================================================================ base comum

class PaginaBase(ttk.Frame):
    """Cabeçalho com descrição + rodapé com botão de ação, barra de progresso e execução em segundo plano."""

    def __init__(self, pai, status: tk.StringVar, descricao: str, rotulo_botao: str):
        super().__init__(pai)
        self.status = status
        ttk.Label(self, text=descricao, wraplength=900, foreground="#444", padding=(14, 10, 14, 4)).pack(fill="x")
        rod = ttk.Frame(self, padding=(14, 8, 14, 12))
        rod.pack(fill="x", side="bottom")        # rodapé antes do corpo: o botão nunca fica cortado
        self.btn = ttk.Button(rod, text=rotulo_botao, style="Grande.TButton", command=self._acionar)
        self.btn.pack(side="left")
        self.progresso = ttk.Progressbar(rod, mode="indeterminate", length=180)   # só aparece trabalhando
        self.corpo = ttk.Frame(self, padding=(14, 4))
        self.corpo.pack(fill="both", expand=True)

    # --- a implementar nas subclasses
    def _acionar(self):  # pragma: no cover
        raise NotImplementedError

    def precarregar(self, caminho: str) -> None:
        """Abre a tela já com o arquivo (menu do botão direito do Windows)."""
        if isinstance(getattr(self, "arquivo", None), EntradaArquivo):
            self.arquivo.var.set(caminho)
            if self.arquivo.ao_mudar:
                self.arquivo.ao_mudar(caminho)
        elif hasattr(self, "lista"):
            self.lista.caminhos.append(caminho)
            self.lista._redesenhar()
        elif hasattr(self, "var_pasta"):
            self.var_pasta.set(caminho if os.path.isdir(caminho) else os.path.dirname(caminho))

    # --- execução
    def rodar(self, msg: str, trabalho, fim) -> None:
        self.btn.configure(state="disabled")
        self.progresso.pack(side="right")
        self.progresso.start(12)
        self.status.set(msg)

        def alvo():
            try:
                r = trabalho()
                self.after(0, self._fim, fim, r)
            except Exception as e:  # noqa: BLE001
                self.after(0, self._erro, e)

        threading.Thread(target=alvo, daemon=True).start()

    def _fim(self, fim, r):
        self.progresso.stop()
        self.progresso.pack_forget()
        self.btn.configure(state="normal")
        fim(r)

    def _erro(self, e):
        self.progresso.stop()
        self.progresso.pack_forget()
        self.btn.configure(state="normal")
        self.status.set("Erro.")
        nosso = isinstance(e, fp.ErroFerramenta) or type(e).__name__.startswith("Erro")
        msg = str(e) if nosso else f"Não foi possível concluir:\n\n{e}"
        messagebox.showerror(TITULO, msg)

    def pedir_arquivo_saida(self, entrada: str, sufixo: str, ext: str, tipo: str) -> str | None:
        destino = filedialog.asksaveasfilename(
            title="Salvar como", defaultextension=ext, initialdir=os.path.dirname(entrada) or None,
            initialfile=f"{_base(entrada)}{sufixo}{ext}", filetypes=[(tipo, f"*{ext}")])
        if destino and os.path.abspath(destino) == os.path.abspath(entrada):
            messagebox.showwarning(TITULO, "Escolha outro nome: não é possível sobrescrever o arquivo de entrada.")
            return None
        return destino or None

    def salvar_um(self, msg: str, destino: str, funcao) -> None:
        """funcao(destino) -> texto de resumo. Grava com desvio se o antivírus bloquear a pasta."""
        def trabalho():
            return dois_arquivos.gravar(funcao, destino)

        def fim(r):
            real, resumo = r
            self.status.set(f"Arquivo salvo em: {real}")
            dois_arquivos.arquivo_pronto(destino, real, resumo or "Pronto!")

        self.rodar(msg, trabalho, fim)


# ============================================================================ entrada de arquivos

class EntradaArquivo(ttk.Frame):
    def __init__(self, pai, rotulo: str, tipos, ao_mudar=None):
        super().__init__(pai)
        self.var = tk.StringVar()
        self.tipos = tipos
        self.ao_mudar = ao_mudar
        self.columnconfigure(1, weight=1)
        ttk.Label(self, text=rotulo).grid(row=0, column=0, sticky="w")
        ttk.Entry(self, textvariable=self.var).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(self, text="Procurar…", command=self._procurar).grid(row=0, column=2)

    def _procurar(self):
        c = filedialog.askopenfilename(title="Escolher arquivo", filetypes=self.tipos)
        if c:
            self.var.set(c)
            if self.ao_mudar:
                self.ao_mudar(c)

    def get(self) -> str:
        return self.var.get().strip().strip('"')


class ListaArquivos(ttk.Frame):
    """Lista ordenável de arquivos (juntar, imagens para PDF)."""

    def __init__(self, pai, tipos, altura: int = 8):
        super().__init__(pai)
        self.tipos = tipos
        self.lista = tk.Listbox(self, height=altura, selectmode="extended", activestyle="none")
        self.lista.pack(side="left", fill="both", expand=True)
        bt = ttk.Frame(self, padding=(6, 0))
        bt.pack(side="left", fill="y")
        for txt, cmd in (("Adicionar…", self._add), ("Remover", self._rem), ("▲ Subir", lambda: self._mover(-1)),
                         ("▼ Descer", lambda: self._mover(1)), ("Ordenar A-Z", self._ordenar), ("Limpar", self._limpar)):
            ttk.Button(bt, text=txt, command=cmd, width=13).pack(pady=2)
        self.caminhos: list[str] = []

    def _redesenhar(self, sel=()):
        self.lista.delete(0, "end")
        for i, c in enumerate(self.caminhos, 1):
            self.lista.insert("end", f"{i:>3}.  {os.path.basename(c)}    —  {os.path.dirname(c)}")
        for s in sel:
            self.lista.selection_set(s)

    def _add(self):
        for c in filedialog.askopenfilenames(title="Escolher arquivos", filetypes=self.tipos):
            self.caminhos.append(c)
        self._redesenhar()

    def _rem(self):
        for i in sorted(self.lista.curselection(), reverse=True):
            del self.caminhos[i]
        self._redesenhar()

    def _mover(self, d):
        sel = list(self.lista.curselection())
        if not sel:
            return
        ordem = sel if d < 0 else sel[::-1]
        for i in ordem:
            j = i + d
            if 0 <= j < len(self.caminhos):
                self.caminhos[i], self.caminhos[j] = self.caminhos[j], self.caminhos[i]
        self._redesenhar([min(max(i + d, 0), len(self.caminhos) - 1) for i in sel])

    def _ordenar(self):
        self.caminhos.sort(key=lambda c: os.path.basename(c).lower())
        self._redesenhar()

    def _limpar(self):
        self.caminhos.clear()
        self._redesenhar()

    def get(self) -> list[str]:
        return list(self.caminhos)


# ============================================================================ campos de opções

class Opcoes(ttk.LabelFrame):
    """Monta campos a partir de uma lista de especificações e devolve os valores em dict."""

    def __init__(self, pai, campos: list[tuple], titulo: str = "Opções"):
        super().__init__(pai, text=titulo, padding=(12, 6))
        self.vars: dict[str, tuple] = {}
        self.widgets: dict[str, list] = {}
        for lin, c in enumerate(campos):
            tipo, chave, rotulo = c[0], c[1], c[2]
            ws = []
            if tipo == "check":
                v = tk.BooleanVar(value=c[3])
                w = ttk.Checkbutton(self, text=rotulo, variable=v)
                w.grid(row=lin, column=0, columnspan=6, sticky="w", pady=2)
                ws.append(w)
            else:
                ttk.Label(self, text=rotulo).grid(row=lin, column=0, sticky="w", pady=3, padx=(0, 8))
                if tipo == "radio":
                    v = tk.StringVar(value=c[4])
                    for col, (val, txt) in enumerate(c[3], start=1):
                        w = ttk.Radiobutton(self, text=txt, value=val, variable=v)
                        w.grid(row=lin, column=col, sticky="w", padx=(0, 12))
                        ws.append(w)
                elif tipo == "entry":
                    v = tk.StringVar(value=c[3])
                    w = ttk.Entry(self, textvariable=v, width=c[4] if len(c) > 4 else 30,
                                  show=c[5] if len(c) > 5 else "")
                    w.grid(row=lin, column=1, columnspan=5, sticky="w")
                    ws.append(w)
                    if len(c) > 6 and c[6]:
                        ttk.Label(self, text=c[6], foreground="#777").grid(row=lin, column=6, sticky="w", padx=8)
                elif tipo == "spin":
                    v = tk.StringVar(value=str(c[5]))
                    w = ttk.Spinbox(self, from_=c[3], to=c[4], textvariable=v, width=7,
                                    increment=c[6] if len(c) > 6 else 1)
                    w.grid(row=lin, column=1, sticky="w")
                    ws.append(w)
                elif tipo == "combo":
                    v = tk.StringVar(value=c[4])
                    w = ttk.Combobox(self, values=c[3], textvariable=v, state="readonly", width=c[5] if len(c) > 5 else 28)
                    w.grid(row=lin, column=1, columnspan=5, sticky="w")
                    ws.append(w)
                elif tipo == "arquivo":
                    v = tk.StringVar(value="")
                    f = ttk.Frame(self)
                    f.grid(row=lin, column=1, columnspan=6, sticky="ew")
                    ttk.Entry(f, textvariable=v, width=48).pack(side="left")
                    ttk.Button(f, text="Procurar…", command=lambda v=v, t=c[3]: v.set(
                        filedialog.askopenfilename(filetypes=t) or v.get())).pack(side="left", padx=4)
                    ttk.Button(f, text="Limpar", command=lambda v=v: v.set("")).pack(side="left")
                    ws.append(f)
                else:
                    raise ValueError(tipo)
            self.vars[chave] = (tipo, v)
            self.widgets[chave] = ws

    def valores(self) -> dict:
        out = {}
        for k, (tipo, v) in self.vars.items():
            val = v.get()
            if tipo == "spin":
                try:
                    val = float(str(val).replace(",", "."))
                except ValueError:
                    raise fp.ErroFerramenta(f"Valor inválido: {val}")
            out[k] = val
        return out


# ============================================================================ tela genérica

class PaginaSimples(PaginaBase):
    """entrada: 'pdf' | 'lista' | 'arquivo' | 'html'. saida: ('arquivo', sufixo, ext, tipo) ou ('pasta',)."""

    def __init__(self, pai, status, cfg: dict):
        super().__init__(pai, status, cfg["descricao"], cfg["botao"])
        self.cfg = cfg
        ent = cfg.get("entrada", "pdf")
        if ent == "lista":
            ttk.Label(self.corpo, text=cfg.get("rotulo_lista", "Arquivos (na ordem):")).pack(anchor="w")
            self.lista = ListaArquivos(self.corpo, cfg.get("tipos", T_PDF_IMG))
            self.lista.pack(fill="both", expand=True, pady=(2, 8))
        elif ent == "pasta":
            f = ttk.Frame(self.corpo)
            f.pack(fill="x", pady=(0, 8))
            f.columnconfigure(1, weight=1)
            self.var_pasta = tk.StringVar()
            ttk.Label(f, text=cfg.get("rotulo", "Pasta:")).grid(row=0, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.var_pasta).grid(row=0, column=1, sticky="ew", padx=6)
            ttk.Button(f, text="Pasta…", command=lambda: self.var_pasta.set(
                filedialog.askdirectory(title="Escolher pasta") or self.var_pasta.get())).grid(row=0, column=2)
        elif ent == "html":
            f = ttk.Frame(self.corpo)
            f.pack(fill="x", pady=(0, 8))
            f.columnconfigure(1, weight=1)
            self.var_html = tk.StringVar()
            ttk.Label(f, text="Endereço do site ou arquivo .html:").grid(row=0, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.var_html).grid(row=0, column=1, sticky="ew", padx=6)
            ttk.Button(f, text="Arquivo…", command=lambda: self.var_html.set(
                filedialog.askopenfilename(filetypes=T_HTML) or self.var_html.get())).grid(row=0, column=2)
            ttk.Label(f, text="Ex.: https://www.gov.br", foreground="#777").grid(row=1, column=1, sticky="w", padx=6)
        else:
            self.arquivo = EntradaArquivo(self.corpo, cfg.get("rotulo", "Arquivo PDF:"), cfg.get("tipos", T_PDF),
                                          ao_mudar=self._info)
            self.arquivo.pack(fill="x", pady=(0, 4))
            self.lbl_info = ttk.Label(self.corpo, text="", foreground="#666")
            self.lbl_info.pack(anchor="w", pady=(0, 6))
        self.opcoes = Opcoes(self.corpo, cfg["campos"]) if cfg.get("campos") else None
        if self.opcoes:
            self.opcoes.pack(fill="x", anchor="n")
        if cfg.get("ao_montar"):
            cfg["ao_montar"](self)

    def _info(self, caminho):
        if caminho.lower().endswith(".pdf"):
            try:
                with pymupdf.open(caminho) as d:
                    senha = "  •  protegido por senha" if d.needs_pass else ""
                    self.lbl_info.configure(text=f"{d.page_count} página(s)  •  "
                                                 f"{fp.tamanho_legivel(os.path.getsize(caminho))}{senha}")
            except Exception:  # noqa: BLE001
                self.lbl_info.configure(text="Não foi possível ler este arquivo (talvez danificado).")

    def _entrada(self):
        ent = self.cfg.get("entrada", "pdf")
        if ent == "lista":
            v = self.lista.get()
            if not v:
                raise fp.ErroFerramenta("Adicione os arquivos à lista.")
            return v
        if ent == "pasta":
            v = self.var_pasta.get().strip().strip('"')
            if not v or not os.path.isdir(v):
                raise fp.ErroFerramenta("Escolha uma pasta válida.")
            return v
        if ent == "html":
            v = self.var_html.get().strip()
            if not v:
                raise fp.ErroFerramenta("Informe o endereço do site ou escolha um arquivo .html.")
            return v
        v = self.arquivo.get()
        if not v or not os.path.isfile(v):
            raise fp.ErroFerramenta("Escolha um arquivo válido.")
        return v

    def _acionar(self):
        try:
            ent = self._entrada()
            op = self.opcoes.valores() if self.opcoes else {}
            if self.cfg.get("validar"):
                self.cfg["validar"](ent, op)
        except fp.ErroFerramenta as e:
            messagebox.showwarning(TITULO, str(e))
            return
        executar = self.cfg["executar"]
        ref = ent[0] if isinstance(ent, list) else (ent if os.path.isfile(ent) else (
            os.path.join(ent, os.path.basename(ent.rstrip("\\/")) or "pasta") if os.path.isdir(ent) else
            os.path.join(os.path.expanduser("~"), "Documents", "pagina")))
        saida = self.cfg["saida"]
        if saida[0] == "nenhuma":
            def fim_info(msg):
                self.status.set("Pronto.")
                messagebox.showinfo(TITULO, msg or "Pronto.")
            self.rodar("Processando…", lambda: executar(ent, op, None), fim_info)
            return
        if saida[0] == "pasta":
            pasta = filedialog.askdirectory(title="Escolha a pasta onde salvar",
                                            initialdir=os.path.dirname(ref) or None, mustexist=True)
            if not pasta:
                return

            def trabalho():
                return dois_arquivos.gravar_pasta(lambda p: executar(ent, op, p), pasta)

            def fim(r):
                real, resumo = r
                self.status.set(f"Arquivos salvos em: {real}")
                aviso = dois_arquivos.aviso_bloqueio([os.path.join(pasta, "x")], [os.path.join(real, "x")])
                if messagebox.askyesno(TITULO, f"{resumo}\n\nPasta: {real}" + (f"\n\n{aviso}" if aviso else "")
                                       + "\n\nAbrir a pasta agora?"):
                    os.startfile(real)

            self.rodar("Processando…", trabalho, fim)
            return
        _, sufixo, ext, tipo = saida
        destino = self.pedir_arquivo_saida(ref, sufixo, ext, tipo)
        if destino:
            self.salvar_um("Processando…", destino, lambda d: executar(ent, op, d))


# ============================================================================ visualizador de páginas

class Visualizador(ttk.Frame):
    """Mostra uma página do PDF; permite clicar (ponto) ou arrastar (retângulo). Coordenadas = página visual."""

    def __init__(self, pai, ao_clicar=None, ao_arrastar=None):
        super().__init__(pai)
        self.doc: pymupdf.Document | None = None
        self.pag = 0
        self.zoom = 1.0
        self.ox = self.oy = 0
        self.img = None
        self.marcas: list[tuple[int, tuple, str, str]] = []   # (página, rect/ponto, cor, rótulo)
        self.imagens_extra: list[tuple[int, tuple, bytes]] = []  # (página, rect, png) – ex.: assinatura
        self.ao_clicar, self.ao_arrastar = ao_clicar, ao_arrastar
        nav = ttk.Frame(self)
        nav.pack(fill="x")
        ttk.Button(nav, text="◀", width=3, command=lambda: self.ir(self.pag - 1)).pack(side="left")
        self.lbl = ttk.Label(nav, text="—", width=16, anchor="center")
        self.lbl.pack(side="left")
        ttk.Button(nav, text="▶", width=3, command=lambda: self.ir(self.pag + 1)).pack(side="left")
        self.dica = ttk.Label(nav, text="", foreground="#666")
        self.dica.pack(side="left", padx=10)
        self.cv = tk.Canvas(self, bg="#7a7f87", highlightthickness=0, cursor="crosshair")
        self.cv.pack(fill="both", expand=True, pady=(4, 0))
        self.cv.bind("<Configure>", lambda e: self.desenhar())
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._move)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self.cv.bind("<MouseWheel>", lambda e: self.ir(self.pag + (1 if e.delta < 0 else -1)))
        self._ini = None
        self._ret = None
        self._fotos = []

    def abrir(self, caminho: str) -> None:
        if self.doc:
            self.doc.close()
        self.doc = fp.abrir(caminho)
        self.pag = 0
        self.marcas.clear()
        self.imagens_extra.clear()
        self.desenhar()

    def ir(self, n: int) -> None:
        if self.doc and 0 <= n < self.doc.page_count:
            self.pag = n
            self.desenhar()

    def desenhar(self) -> None:
        from PIL import Image, ImageTk
        self.cv.delete("all")
        self._fotos.clear()
        if not self.doc:
            self.cv.create_text(self.cv.winfo_width() / 2, self.cv.winfo_height() / 2, fill="white",
                                text="Escolha um PDF para visualizar", font=("Segoe UI", 12))
            return
        pg = self.doc[self.pag]
        lw, lh = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        self.zoom = min((lw - 20) / pg.rect.width, (lh - 20) / pg.rect.height)
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(self.zoom, self.zoom), alpha=False)
        self.img = ImageTk.PhotoImage(Image.open(io.BytesIO(pix.tobytes("ppm"))))
        self.ox, self.oy = (lw - pix.width) / 2, (lh - pix.height) / 2
        self.cv.create_image(self.ox, self.oy, image=self.img, anchor="nw")
        z = self.zoom
        for num, r, png in self.imagens_extra:
            if num == self.pag:
                im = Image.open(io.BytesIO(png))
                w, h = int((r[2] - r[0]) * z), int((r[3] - r[1]) * z)
                if w > 2 and h > 2:
                    im.thumbnail((w, h))
                    foto = ImageTk.PhotoImage(im)
                    self._fotos.append(foto)
                    self.cv.create_image(self.ox + r[0] * z + w / 2, self.oy + r[1] * z + h / 2, image=foto)
        for num, r, cor, rot in self.marcas:
            if num != self.pag:
                continue
            if len(r) == 2:
                x, y = self.ox + r[0] * z, self.oy + r[1] * z
                self.cv.create_line(x - 6, y, x + 6, y, fill=cor, width=2)
                self.cv.create_line(x, y - 6, x, y + 6, fill=cor, width=2)
                self.cv.create_text(x + 4, y - 4, text=rot, anchor="sw", fill=cor, font=("Segoe UI", 9, "bold"))
            else:
                self.cv.create_rectangle(self.ox + r[0] * z, self.oy + r[1] * z, self.ox + r[2] * z, self.oy + r[3] * z,
                                         outline=cor, width=2, dash=(4, 2))
                if rot:
                    self.cv.create_text(self.ox + r[0] * z + 2, self.oy + r[1] * z - 2, text=rot, anchor="sw",
                                        fill=cor, font=("Segoe UI", 9, "bold"))
        self.lbl.configure(text=f"Página {self.pag + 1} de {self.doc.page_count}")

    def _pdf(self, x, y):
        pg = self.doc[self.pag].rect
        return (min(max((x - self.ox) / self.zoom, 0), pg.width), min(max((y - self.oy) / self.zoom, 0), pg.height))

    def _press(self, e):
        if self.doc:
            self._ini = (e.x, e.y)

    def _move(self, e):
        if self._ini and self.ao_arrastar:
            if self._ret:
                self.cv.delete(self._ret)
            self._ret = self.cv.create_rectangle(*self._ini, e.x, e.y, outline="#ff3b30", width=2)

    def _release(self, e):
        if not self._ini:
            return
        x0, y0 = self._ini
        self._ini = None
        if self._ret:
            self.cv.delete(self._ret)
            self._ret = None
        if abs(e.x - x0) > 6 and abs(e.y - y0) > 6 and self.ao_arrastar:
            a, b = self._pdf(min(x0, e.x), min(y0, e.y)), self._pdf(max(x0, e.x), max(y0, e.y))
            self.ao_arrastar(self.pag, (a[0], a[1], b[0], b[1]))
        elif self.ao_clicar:
            self.ao_clicar(self.pag, self._pdf(e.x, e.y))


class PaginaVisual(PaginaBase):
    """Base para ferramentas com visualizador: painel de controles à esquerda, página à direita."""

    def __init__(self, pai, status, descricao, botao, dica):
        super().__init__(pai, status, descricao, botao)
        self.arquivo = EntradaArquivo(self.corpo, "Arquivo PDF:", T_PDF, ao_mudar=self._carregar)
        self.arquivo.pack(fill="x", pady=(0, 6))
        div = ttk.Frame(self.corpo)
        div.pack(fill="both", expand=True)
        self.lateral = ttk.Frame(div, width=330)
        self.lateral.pack(side="left", fill="y", padx=(0, 10))
        self.vis = Visualizador(div, ao_clicar=self.clicou, ao_arrastar=self.arrastou)
        self.vis.pack(side="left", fill="both", expand=True)
        self.vis.dica.configure(text=dica)

    def _carregar(self, caminho):
        try:
            self.vis.abrir(caminho)
            self.ao_carregar()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, str(e))

    def ao_carregar(self):
        pass

    def clicou(self, pag, ponto):
        pass

    def arrastou(self, pag, rect):
        pass

    def entrada_ok(self) -> str | None:
        c = self.arquivo.get()
        if not c or not os.path.isfile(c) or not self.vis.doc:
            messagebox.showwarning(TITULO, "Escolha um arquivo PDF primeiro.")
            return None
        return c


# ---------------------------------------------------------------------------- editar

class PaginaEditar(PaginaVisual):
    FERRAMENTAS = (("texto", "Adicionar texto (clique)"), ("cobrir", "Cobrir/apagar área (arraste)"),
                   ("realce", "Realçar (arraste)"), ("retangulo", "Desenhar retângulo (arraste)"),
                   ("imagem", "Inserir imagem (arraste)"))

    def __init__(self, pai, status):
        super().__init__(pai, status, "Adicione textos, imagens, realces e retângulos, ou cubra partes do documento. "
                         "Escolha a ferramenta à esquerda e clique/arraste na página.", "Salvar PDF editado…",
                         "clique = texto  •  arraste = área")
        self.ops: list[dict] = []
        self.var_ferr = tk.StringVar(value="texto")
        f = ttk.LabelFrame(self.lateral, text="Ferramenta", padding=8)
        f.pack(fill="x")
        for val, txt in self.FERRAMENTAS:
            ttk.Radiobutton(f, text=txt, value=val, variable=self.var_ferr).pack(anchor="w")
        o = ttk.LabelFrame(self.lateral, text="Texto", padding=8)
        o.pack(fill="x", pady=6)
        self.txt = tk.Text(o, height=3, width=34, font=("Segoe UI", 10))
        self.txt.pack(fill="x")
        self.txt.insert("1.0", "Digite o texto aqui")
        lin = ttk.Frame(o)
        lin.pack(fill="x", pady=(4, 0))
        ttk.Label(lin, text="Tamanho:").pack(side="left")
        self.var_tam = tk.StringVar(value="12")
        ttk.Spinbox(lin, from_=6, to=72, textvariable=self.var_tam, width=5).pack(side="left", padx=4)
        ttk.Label(lin, text="Cor:").pack(side="left", padx=(8, 0))
        self.var_cor = tk.StringVar(value="Preto")
        ttk.Combobox(lin, values=list(CORES), textvariable=self.var_cor, state="readonly", width=9).pack(side="left", padx=4)
        self.var_img = tk.StringVar()
        im = ttk.Frame(self.lateral)
        im.pack(fill="x")
        ttk.Label(im, text="Imagem:").pack(side="left")
        ttk.Entry(im, textvariable=self.var_img, width=22).pack(side="left", padx=4)
        ttk.Button(im, text="…", width=3, command=lambda: self.var_img.set(
            filedialog.askopenfilename(filetypes=T_IMG) or self.var_img.get())).pack(side="left")
        ttk.Button(self.lateral, text="Desfazer a última", command=self._desfazer).pack(fill="x", side="bottom")
        self.lista = tk.Listbox(self.lateral, height=8)
        self.lista.pack(fill="both", expand=True, pady=6)

    def _add(self, op, marca):
        self.ops.append(op)
        self.vis.marcas.append(marca)
        self.lista.insert("end", f"Pág. {op['pagina'] + 1}: {op['tipo']}" +
                          (f" “{op['texto'][:20]}”" if op.get("texto") else ""))
        self.vis.desenhar()

    def clicou(self, pag, p):
        if self.var_ferr.get() != "texto":
            return
        t = self.txt.get("1.0", "end").strip()
        if not t:
            return
        tam = float(self.var_tam.get() or 12)
        self._add({"tipo": "texto", "pagina": pag, "ponto": (p[0], p[1] + tam * 0.8), "texto": t, "tamanho": tam,
                   "cor": CORES[self.var_cor.get()]}, (pag, p, "#1e6fd9", t.splitlines()[0][:24]))

    def arrastou(self, pag, r):
        tipo = self.var_ferr.get()
        if tipo == "texto":
            return self.clicou(pag, (r[0], r[1]))
        op = {"tipo": tipo, "pagina": pag, "rect": r, "cor": CORES[self.var_cor.get()]}
        if tipo == "realce":
            op["cor"] = (1, 0.9, 0)
        if tipo == "imagem":
            if not os.path.isfile(self.var_img.get()):
                messagebox.showinfo(TITULO, "Escolha a imagem (campo 'Imagem') antes de arrastar.")
                return
            op["imagem"] = self.var_img.get()
        self._add(op, (pag, r, {"cobrir": "#ff9500", "realce": "#e6c200"}.get(tipo, "#1e6fd9"), tipo))

    def _desfazer(self):
        if self.ops:
            self.ops.pop()
            self.vis.marcas.pop()
            self.lista.delete("end")
            self.vis.desenhar()

    def ao_carregar(self):
        self.ops.clear()
        self.lista.delete(0, "end")

    def _acionar(self):
        c = self.entrada_ok()
        if not c:
            return
        if not self.ops:
            messagebox.showinfo(TITULO, "Nenhuma edição feita ainda.")
            return
        destino = self.pedir_arquivo_saida(c, "_editado", ".pdf", "Arquivo PDF")
        if destino:
            ops = list(self.ops)
            self.salvar_um("Salvando…", destino, lambda d: fp.editar(c, d, ops))


# ---------------------------------------------------------------------------- assinar

class PaginaAssinar(PaginaVisual):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Crie sua assinatura (desenhando, digitando ou com uma imagem) e clique no "
                         "documento para posicioná-la. Assinatura visual (imagem), sem certificado digital.",
                         "Salvar PDF assinado…", "clique = posicionar  •  arraste = posicionar com tamanho")
        self.png: bytes | None = None
        self.tracos: list[list[tuple]] = []
        abas = ttk.Notebook(self.lateral)
        abas.pack(fill="x")
        # desenhar
        f1 = ttk.Frame(abas, padding=6)
        abas.add(f1, text="Desenhar")
        self.cv = tk.Canvas(f1, width=300, height=120, bg="white", highlightthickness=1, highlightbackground="#bbb")
        self.cv.pack()
        self.cv.bind("<ButtonPress-1>", lambda e: self.tracos.append([(e.x, e.y)]))
        self.cv.bind("<B1-Motion>", self._tracar)
        ttk.Button(f1, text="Limpar", command=self._limpar).pack(anchor="e", pady=(4, 0))
        # digitar
        f2 = ttk.Frame(abas, padding=6)
        abas.add(f2, text="Digitar")
        self.var_nome = tk.StringVar()
        ttk.Label(f2, text="Seu nome:").pack(anchor="w")
        ttk.Entry(f2, textvariable=self.var_nome, width=34).pack(fill="x")
        self.var_fonte = tk.StringVar(value="Segoe Script")
        ttk.Label(f2, text="Estilo:").pack(anchor="w", pady=(6, 0))
        ttk.Combobox(f2, values=["Segoe Script", "Segoe Print", "Ink Free"], textvariable=self.var_fonte,
                     state="readonly").pack(fill="x")
        # imagem
        f3 = ttk.Frame(abas, padding=6)
        abas.add(f3, text="Imagem")
        self.var_img = tk.StringVar()
        ttk.Entry(f3, textvariable=self.var_img, width=30).pack(fill="x")
        ttk.Button(f3, text="Escolher imagem…", command=lambda: self.var_img.set(
            filedialog.askopenfilename(filetypes=T_IMG) or self.var_img.get())).pack(anchor="w", pady=4)
        ttk.Label(f3, text="Dica: PNG com fundo transparente fica melhor.", foreground="#777").pack(anchor="w")
        self.abas = abas
        ttk.Button(self.lateral, text="Usar esta assinatura ✓", command=self._criar).pack(fill="x", pady=6)
        self.lbl_prev = ttk.Label(self.lateral, text="(nenhuma assinatura criada)", foreground="#777")
        self.lbl_prev.pack()
        self.posicoes: list[tuple[int, tuple]] = []
        ttk.Button(self.lateral, text="Remover a última", command=self._desfazer).pack(fill="x", side="bottom")
        self.lista = tk.Listbox(self.lateral, height=6)
        self.lista.pack(fill="both", expand=True, pady=6)

    def _tracar(self, e):
        if self.tracos:
            x0, y0 = self.tracos[-1][-1]
            self.cv.create_line(x0, y0, e.x, e.y, width=3, fill="#142878", capstyle="round", smooth=True)
            self.tracos[-1].append((e.x, e.y))

    def _limpar(self):
        self.tracos.clear()
        self.cv.delete("all")

    def _criar(self):
        aba = self.abas.index(self.abas.select())
        try:
            if aba == 0:
                self.png = fp.assinatura_desenhada(self.tracos, 300, 120)
            elif aba == 1:
                if not self.var_nome.get().strip():
                    raise fp.ErroFerramenta("Digite o nome.")
                fonte = {"Segoe Script": "segoesc.ttf", "Segoe Print": "segoepr.ttf", "Ink Free": "Inkfree.ttf"}
                self.png = fp.assinatura_digitada(self.var_nome.get().strip(), fonte[self.var_fonte.get()])
            else:
                if not os.path.isfile(self.var_img.get()):
                    raise fp.ErroFerramenta("Escolha a imagem da assinatura.")
                with open(self.var_img.get(), "rb") as f:
                    self.png = f.read()
        except fp.ErroFerramenta as e:
            messagebox.showwarning(TITULO, str(e))
            return
        from PIL import Image, ImageTk
        im = Image.open(io.BytesIO(self.png))
        im.thumbnail((280, 70))
        self._foto = ImageTk.PhotoImage(im)
        self.lbl_prev.configure(image=self._foto, text="")
        self.vis.dica.configure(text="Agora clique no documento onde a assinatura deve ficar.")

    def _proporcao(self):
        from PIL import Image
        w, h = Image.open(io.BytesIO(self.png)).size
        return h / w if w else 0.4

    def clicou(self, pag, p):
        if not self.png:
            messagebox.showinfo(TITULO, "Crie a assinatura primeiro (botão 'Usar esta assinatura').")
            return
        larg = 150
        alt = larg * self._proporcao()
        self.arrastou(pag, (p[0] - larg / 2, p[1] - alt / 2, p[0] + larg / 2, p[1] + alt / 2))

    def arrastou(self, pag, r):
        if not self.png:
            return self.clicou(pag, (r[0], r[1]))
        self.posicoes.append((pag, r))
        self.vis.imagens_extra.append((pag, r, self.png))
        self.vis.marcas.append((pag, r, "#1e6fd9", ""))
        self.lista.insert("end", f"Página {pag + 1}")
        self.vis.desenhar()

    def _desfazer(self):
        if self.posicoes:
            self.posicoes.pop()
            self.vis.imagens_extra.pop()
            self.vis.marcas.pop()
            self.lista.delete("end")
            self.vis.desenhar()

    def ao_carregar(self):
        self.posicoes.clear()
        self.lista.delete(0, "end")

    def _acionar(self):
        c = self.entrada_ok()
        if not c:
            return
        if not self.png or not self.posicoes:
            messagebox.showinfo(TITULO, "Crie a assinatura e clique no documento para posicioná-la.")
            return
        destino = self.pedir_arquivo_saida(c, "_assinado", ".pdf", "Arquivo PDF")
        if destino:
            png, pos = self.png, list(self.posicoes)
            self.salvar_um("Assinando…", destino, lambda d: fp.assinar(c, d, png, pos))


# ---------------------------------------------------------------------------- recortar

class PaginaRecortar(PaginaVisual):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Arraste sobre a página para marcar a área que deve FICAR, ou informe as margens "
                         "a cortar em milímetros.", "Salvar PDF recortado…", "arraste = área que fica")
        self.rect = None
        self.var_modo = tk.StringVar(value="area")
        f = ttk.LabelFrame(self.lateral, text="Como recortar", padding=8)
        f.pack(fill="x")
        ttk.Radiobutton(f, text="Pela área marcada na página", value="area", variable=self.var_modo).pack(anchor="w")
        ttk.Radiobutton(f, text="Pelas margens (mm):", value="margens", variable=self.var_modo).pack(anchor="w")
        g = ttk.Frame(f)
        g.pack(anchor="w", padx=18)
        self.margens = {}
        for i, nome in enumerate(("Superior", "Direita", "Inferior", "Esquerda")):
            ttk.Label(g, text=nome).grid(row=i // 2, column=(i % 2) * 2, sticky="w", padx=(0, 4))
            v = tk.StringVar(value="10")
            ttk.Spinbox(g, from_=0, to=200, textvariable=v, width=5).grid(row=i // 2, column=(i % 2) * 2 + 1, pady=2)
            self.margens[nome] = v
        a = ttk.LabelFrame(self.lateral, text="Aplicar em", padding=8)
        a.pack(fill="x", pady=6)
        self.var_onde = tk.StringVar(value="todas")
        ttk.Radiobutton(a, text="Todas as páginas", value="todas", variable=self.var_onde).pack(anchor="w")
        ttk.Radiobutton(a, text="Só a página visível", value="atual", variable=self.var_onde).pack(anchor="w")

    def arrastou(self, pag, r):
        self.rect = r
        self.var_modo.set("area")
        self.vis.marcas[:] = [(p, r, "#ff3b30", "área que fica") for p in range(self.vis.doc.page_count)]
        self.vis.desenhar()

    def _acionar(self):
        c = self.entrada_ok()
        if not c:
            return
        spec = "todas" if self.var_onde.get() == "todas" else str(self.vis.pag + 1)
        if self.var_modo.get() == "area":
            if not self.rect:
                messagebox.showinfo(TITULO, "Arraste sobre a página para marcar a área.")
                return
            kw = {"retangulo": pymupdf.Rect(self.rect)}
        else:
            try:
                kw = {"margens_mm": tuple(float(self.margens[n].get().replace(",", "."))
                                          for n in ("Superior", "Direita", "Inferior", "Esquerda"))}
            except ValueError:
                messagebox.showwarning(TITULO, "Margens inválidas.")
                return
        destino = self.pedir_arquivo_saida(c, "_recortado", ".pdf", "Arquivo PDF")
        if destino:
            self.salvar_um("Recortando…", destino, lambda d: fp.recortar(c, d, spec=spec, **kw))


# ---------------------------------------------------------------------------- ocultar

class PaginaOcultar(PaginaVisual):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Remove de verdade (não só cobre) informações sensíveis: palavras, padrões como "
                         "CPF e e-mail, e áreas que você marcar na página. O texto removido não pode ser recuperado.",
                         "Salvar PDF com informações ocultadas…", "arraste = marcar área para ocultar")
        ttk.Label(self.lateral, text="Palavras/frases (uma por linha):").pack(anchor="w")
        self.txt = tk.Text(self.lateral, height=6, width=34, font=("Segoe UI", 10))
        self.txt.pack(fill="x")
        p = ttk.LabelFrame(self.lateral, text="Encontrar automaticamente", padding=8)
        p.pack(fill="x", pady=6)
        self.padroes = {}
        for i, nome in enumerate(fp.PADROES_SENSIVEIS):
            v = tk.BooleanVar(value=nome in ("CPF", "E-mail"))
            ttk.Checkbutton(p, text=nome, variable=v).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 10))
            self.padroes[nome] = v
        ttk.Button(self.lateral, text="Pré-visualizar o que será ocultado", command=self._previa).pack(fill="x")
        self.areas: list[tuple[int, tuple]] = []
        self.lbl = ttk.Label(self.lateral, text="", foreground="#666", wraplength=300)
        self.lbl.pack(anchor="w", pady=6)
        ttk.Button(self.lateral, text="Remover a última área", command=self._desfazer).pack(fill="x", side="bottom")

    def _termos(self):
        return [t for t in self.txt.get("1.0", "end").splitlines() if t.strip()]

    def _previa(self):
        if not self.vis.doc:
            return
        import re
        termos = self._termos()
        rx = [re.compile(fp.PADROES_SENSIVEIS[n]) for n, v in self.padroes.items() if v.get()]
        marcas = [(p, r, "#ff3b30", "área") for p, r in self.areas]
        n = 0
        for i, pg in enumerate(self.vis.doc):
            achados = set(termos)
            if rx:
                txt = pg.get_text()
                achados |= {m.group(0) for r in rx for m in r.finditer(txt)}
            for a in achados:
                for r in pg.search_for(a.strip()):
                    marcas.append((i, tuple(r), "#000000", ""))
                    n += 1
        self.vis.marcas[:] = marcas
        self.vis.desenhar()
        self.lbl.configure(text=f"{n} ocorrência(s) encontrada(s) + {len(self.areas)} área(s) marcada(s). "
                                "(PDF escaneado: o OCR é aplicado ao salvar.)")

    def arrastou(self, pag, r):
        self.areas.append((pag, r))
        self.vis.marcas.append((pag, r, "#ff3b30", "área"))
        self.vis.desenhar()

    def _desfazer(self):
        if self.areas:
            self.areas.pop()
            self._previa()

    def ao_carregar(self):
        self.areas.clear()

    def _acionar(self):
        c = self.entrada_ok()
        if not c:
            return
        termos, padroes, areas = self._termos(), [n for n, v in self.padroes.items() if v.get()], list(self.areas)
        if not termos and not padroes and not areas:
            messagebox.showinfo(TITULO, "Informe palavras, marque padrões ou arraste áreas para ocultar.")
            return
        destino = self.pedir_arquivo_saida(c, "_ocultado", ".pdf", "Arquivo PDF")
        if destino:
            def f(d):
                r = fp.ocultar(c, d, termos, padroes, areas)
                return (f"Informações removidas: {r['termos']} palavra(s), {r['padroes']} dado(s) encontrado(s) "
                        f"pelos padrões e {r['areas']} área(s).")
            self.salvar_um("Ocultando…", destino, f)


# ---------------------------------------------------------------------------- organizar (miniaturas)

class PaginaOrganizar(PaginaBase):
    TAM = 150

    def __init__(self, pai, status):
        super().__init__(pai, status, "Reordene, gire, exclua ou insira páginas em branco. Clique numa miniatura para "
                         "selecionar (Ctrl+clique para várias) e use os botões.", "Salvar PDF organizado…")
        self.arquivo = EntradaArquivo(self.corpo, "Arquivo PDF:", T_PDF, ao_mudar=self._carregar)
        self.arquivo.pack(fill="x", pady=(0, 6))
        bt = ttk.Frame(self.corpo)
        bt.pack(fill="x")
        for txt, cmd in (("◀ Mover", lambda: self._mover(-1)), ("Mover ▶", lambda: self._mover(1)),
                         ("⟲ Girar", lambda: self._girar(-90)), ("⟳ Girar", lambda: self._girar(90)),
                         ("✕ Excluir", self._excluir), ("+ Página em branco", self._branca),
                         ("Restaurar original", self._restaurar)):
            ttk.Button(bt, text=txt, command=cmd).pack(side="left", padx=(0, 4))
        quadro = ttk.Frame(self.corpo)
        quadro.pack(fill="both", expand=True, pady=6)
        self.cv = tk.Canvas(quadro, bg="#eef0f3", highlightthickness=0)
        sb = ttk.Scrollbar(quadro, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.cv.bind("<Configure>", lambda e: self._desenhar())
        self.cv.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.cv.bind("<Button-1>", self._clique)
        self.doc = None
        self.plano: list[list] = []      # [índice ou None, rotação]
        self.sel: set[int] = set()
        self._miniaturas: dict[int, object] = {}
        self._fotos = []
        self._caixas: list[tuple] = []

    def _carregar(self, c):
        try:
            if self.doc:
                self.doc.close()
            self.doc = fp.abrir(c)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, str(e))
            return
        self._miniaturas.clear()
        self._restaurar()

    def _restaurar(self):
        if self.doc:
            self.plano = [[i, 0] for i in range(self.doc.page_count)]
            self.sel.clear()
            self._desenhar()

    def _mini(self, idx):
        from PIL import Image
        if idx not in self._miniaturas:
            pg = self.doc[idx]
            z = self.TAM / max(pg.rect.width, pg.rect.height)
            pix = pg.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
            self._miniaturas[idx] = Image.open(io.BytesIO(pix.tobytes("ppm")))
        return self._miniaturas[idx]

    def _desenhar(self):
        from PIL import Image, ImageTk
        self.cv.delete("all")
        self._fotos.clear()
        self._caixas.clear()
        if not self.doc:
            return
        larg = max(self.cv.winfo_width(), 300)
        cel = self.TAM + 30
        cols = max(larg // cel, 1)
        for k, (idx, rot) in enumerate(self.plano):
            x, y = (k % cols) * cel + 12, (k // cols) * (cel + 14) + 10
            if idx is None:
                im = Image.new("RGB", (int(self.TAM * 0.7), self.TAM), "white")
            else:
                im = self._mini(idx)
            if rot:
                im = im.rotate(-rot, expand=True)
            foto = ImageTk.PhotoImage(im)
            self._fotos.append(foto)
            cor = "#1e6fd9" if k in self.sel else "#c8ccd2"
            self.cv.create_rectangle(x - 4, y - 4, x + cel - 20, y + cel - 6, outline=cor, width=3 if k in self.sel else 1,
                                     fill="#ffffff")
            self.cv.create_image(x + (cel - 24) / 2, y + self.TAM / 2, image=foto)
            rot_txt = f"  ↻{rot}°" if rot else ""
            nome = "em branco" if idx is None else f"pág. {idx + 1}"
            self.cv.create_text(x + (cel - 24) / 2, y + self.TAM + 12, text=f"{k + 1}  ({nome}){rot_txt}",
                                font=("Segoe UI", 8), fill="#333")
            self._caixas.append((x - 4, y - 4, x + cel - 20, y + cel - 6))
        linhas = (len(self.plano) + cols - 1) // cols
        self.cv.configure(scrollregion=(0, 0, larg, linhas * (cel + 14) + 20))

    def _clique(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        for k, (x0, y0, x1, y1) in enumerate(self._caixas):
            if x0 <= x <= x1 and y0 <= y <= y1:
                if e.state & 0x4:      # Ctrl
                    self.sel ^= {k}
                else:
                    self.sel = {k}
                self._desenhar()
                return

    def _mover(self, d):
        if not self.sel:
            return
        ordem = sorted(self.sel, reverse=d > 0)
        nova = set()
        for k in ordem:
            j = k + d
            if 0 <= j < len(self.plano) and j not in nova:
                self.plano[k], self.plano[j] = self.plano[j], self.plano[k]
                nova.add(j)
            else:
                nova.add(k)
        self.sel = nova
        self._desenhar()

    def _girar(self, g):
        for k in self.sel:
            self.plano[k][1] = (self.plano[k][1] + g) % 360
        self._desenhar()

    def _excluir(self):
        if len(self.sel) >= len(self.plano):
            messagebox.showwarning(TITULO, "Não é possível excluir todas as páginas.")
            return
        self.plano = [p for k, p in enumerate(self.plano) if k not in self.sel]
        self.sel.clear()
        self._desenhar()

    def _branca(self):
        pos = (max(self.sel) + 1) if self.sel else len(self.plano)
        self.plano.insert(pos, [None, 0])
        self.sel = {pos}
        self._desenhar()

    def _acionar(self):
        c = self.arquivo.get()
        if not self.doc or not c:
            messagebox.showwarning(TITULO, "Escolha um arquivo PDF primeiro.")
            return
        destino = self.pedir_arquivo_saida(c, "_organizado", ".pdf", "Arquivo PDF")
        if destino:
            plano = [tuple(p) for p in self.plano]
            self.salvar_um("Salvando…", destino, lambda d: fp.organizar(c, d, plano))


# ============================================================================ catálogo de ferramentas

def _spec_paginas(rotulo="Páginas:", padrao="todas", dica="ex.: 1-3, 5, 8-10  ou  todas"):
    return ("entry", "paginas", rotulo, padrao, 22, "", dica)


def _comprimir(ent, op, d):
    r = fp.comprimir(ent, d, op["nivel"])
    return (f"Antes: {fp.tamanho_legivel(r['antes'])}   →   Depois: {fp.tamanho_legivel(r['depois'])}\n"
            f"Redução de {r['reducao']:.0f}%." + ("" if r["reducao"] > 0.5 else
                                                 "\n(O arquivo já estava otimizado; foi mantido como estava.)"))


def _dividir(ent, op, pasta):
    criados = fp.dividir(ent, pasta, op["modo"], op["intervalos"], int(op["a_cada"]))
    return f"{len(criados)} arquivo(s) criado(s)."


def _validar_senha(ent, op):
    if op["senha"] != op["confirmar"]:
        raise fp.ErroFerramenta("A senha e a confirmação não são iguais.")


def _graus(op):
    return {"dir": 90, "180": 180, "esq": 270}[op["graus"]]


POSICOES_UI = {"Embaixo, no centro": "inferior_centro", "Embaixo, à direita": "inferior_direita",
               "Embaixo, à esquerda": "inferior_esquerda", "Em cima, no centro": "superior_centro",
               "Em cima, à direita": "superior_direita", "Em cima, à esquerda": "superior_esquerda"}
MODELOS_UI = {"1, 2, 3…": "{n}", "Página 1 de 10": "Página {n} de {total}", "1 / 10": "{n} / {total}",
              "Página 1": "Página {n}", "- 1 -": "- {n} -"}

T_DOCS = [("PDF, Word, Excel ou XML", "*.pdf *.docx *.xlsx *.xlsm *.csv *.xml"), ("PDF", "*.pdf")]


def _registrar(tipo: str, entrada: str, saida: str, msg: str) -> str:
    import historico
    historico.registrar(tipo, [entrada], str(msg).splitlines()[0], [saida])
    return msg


def _nfe_excel(e: str, d: str) -> str:
    import nfe
    n = nfe.ler(e)
    nfe.para_xlsx(n, d)
    valor = "" if n.total is None else \
        ", valor da nota R$ " + f"{n.total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"NF-e {n.numero} de {n.emitente}: {len(n.itens)} item(ns){valor}."


SEM_CERT_WIN = "(usar arquivo .pfx abaixo)"
_CERTS_WIN: dict[str, str] = {}


def _thumb(o: dict) -> str | None:
    return _CERTS_WIN.get(o.get("cert_win", ""))


def _carregar_certs_windows(pagina) -> None:
    """Lista em segundo plano os certificados do Windows (A3 em token/cartão ou A1 instalado)."""
    combo = pagina.opcoes.widgets["cert_win"][0]

    def buscar():
        try:
            import assinatura_digital as ad
            cs = ad.certificados_windows()
        except Exception:  # noqa: BLE001
            cs = []
        for c in cs:
            _CERTS_WIN[f"{c['titular']} — {c['emissor']} (até {c['valido_ate']})"] = c["thumbprint"]
        pagina.after(0, lambda: combo.configure(values=[SEM_CERT_WIN] + list(_CERTS_WIN)))
    threading.Thread(target=buscar, daemon=True).start()


def _validar_pfx(o: dict) -> None:
    import assinatura_digital as ad
    if _thumb(o):
        return            # certificado do Windows: o PIN do token é pedido pelo próprio Windows
    if not o["pfx"]:
        raise fp.ErroFerramenta("Escolha o certificado: um do Windows (token A3 / A1 instalado) na lista, ou o "
                                "arquivo .pfx (A1).")
    try:
        info = ad.info_certificado(o["pfx"], o["senha"])
    except ad.ErroAssinatura as e:
        raise fp.ErroFerramenta(str(e)) from None
    if info["vencido"]:
        raise fp.ErroFerramenta(f"O certificado venceu em {info['valido_ate']}.")


def _verificar_assinaturas(e: str) -> str:
    import assinatura_digital as ad
    sits = ad.verificar(e)
    if not sits:
        return "Este PDF não tem assinaturas digitais."
    return "\n\n".join(f"{'✔' if s.integra else '✖'} {s.assinante}\n   {s.data}  •  {s.detalhe}" for s in sits)


CONFIG: dict[str, dict] = {
    # ---------------- organizar
    "juntar": dict(descricao="Junte vários PDFs (e imagens) num único arquivo, na ordem que quiser.",
                   botao="Juntar arquivos…", entrada="lista", rotulo_lista="Arquivos, na ordem em que vão ficar:",
                   saida=("arquivo", "_juntado", ".pdf", "Arquivo PDF"),
                   executar=lambda e, o, d: fp.juntar(e, d)),
    "dividir": dict(descricao="Separe um PDF em vários arquivos: por intervalos, a cada N páginas ou uma página "
                              "por arquivo.", botao="Dividir PDF…",
                    campos=[("radio", "modo", "Dividir:", [("intervalos", "Por intervalos"), ("a_cada", "A cada N páginas"),
                                                          ("todas", "Uma página por arquivo")], "intervalos"),
                            ("entry", "intervalos", "Intervalos:", "1-3, 4-6", 26, "", "cada intervalo vira um arquivo"),
                            ("spin", "a_cada", "N páginas:", 1, 999, 2)],
                    saida=("pasta",), executar=_dividir),
    "remover": dict(descricao="Exclua páginas do PDF.", botao="Remover páginas…",
                    campos=[_spec_paginas("Páginas a remover:", "", "ex.: 2, 5-7")],
                    saida=("arquivo", "_sem_paginas", ".pdf", "Arquivo PDF"),
                    executar=lambda e, o, d: fp.remover_paginas(e, d, o["paginas"])),
    "extrair": dict(descricao="Crie um novo PDF só com as páginas escolhidas (na ordem informada).",
                    botao="Extrair páginas…", campos=[_spec_paginas("Páginas a extrair:", "", "ex.: 1, 3-4")],
                    saida=("arquivo", "_extraido", ".pdf", "Arquivo PDF"),
                    executar=lambda e, o, d: fp.extrair_paginas(e, d, o["paginas"])),
    "girar": dict(descricao="Gire páginas do PDF.", botao="Girar páginas…",
                  campos=[("radio", "graus", "Girar:", [("dir", "90° à direita ⟳"), ("180", "180°"),
                                                       ("esq", "90° à esquerda ⟲")], "dir"), _spec_paginas()],
                  saida=("arquivo", "_girado", ".pdf", "Arquivo PDF"),
                  executar=lambda e, o, d: fp.girar(e, d, _graus(o), o["paginas"])),
    # ---------------- otimizar
    "comprimir": dict(descricao="Reduza o tamanho do PDF recomprimindo imagens e limpando a estrutura do arquivo.",
                      botao="Comprimir PDF…",
                      campos=[("radio", "nivel", "Compressão:", [("baixa", "Baixa (sem perda)"),
                                                                ("recomendada", "Recomendada"),
                                                                ("extrema", "Extrema (menor qualidade)")], "recomendada")],
                      saida=("arquivo", "_comprimido", ".pdf", "Arquivo PDF"), executar=_comprimir),
    "reparar": dict(descricao="Tente recuperar um PDF danificado (que não abre ou abre com erros).",
                    botao="Reparar PDF…", saida=("arquivo", "_reparado", ".pdf", "Arquivo PDF"),
                    executar=lambda e, o, d: fp.reparar(e, d)),
    "ocr": dict(descricao="Torne pesquisável um PDF escaneado: o texto das imagens é reconhecido (OCR do Windows, "
                          "em português) e fica selecionável e copiável, sem mudar a aparência.",
                botao="Aplicar OCR…",
                campos=[("check", "todas", "Reconhecer todas as páginas (inclusive as que já têm texto)", False)],
                saida=("arquivo", "_ocr", ".pdf", "Arquivo PDF"),
                executar=lambda e, o, d: fp.ocr_pdf(e, d, o["todas"])),
    # ---------------- converter para PDF
    "jpg_pdf": dict(descricao="Converta imagens (JPG, PNG…) em PDF. Cada imagem vira uma página.",
                    botao="Converter para PDF…", entrada="lista", tipos=T_IMG, rotulo_lista="Imagens, na ordem:",
                    campos=[("radio", "pagina", "Tamanho da página:", [("original", "Igual à imagem"), ("a4", "A4"),
                                                                      ("carta", "Carta")], "a4"),
                            ("spin", "margem", "Margem (mm):", 0, 50, 0),
                            ("check", "ocr", "Reconhecer texto (OCR) para o PDF ficar pesquisável", False)],
                    saida=("arquivo", "", ".pdf", "Arquivo PDF"),
                    executar=lambda e, o, d: fp.imagens_para_pdf(e, d, o["pagina"], o["margem"], o["ocr"])),
    "digitalizar": dict(descricao="Transforme fotos de documentos (tiradas com o celular) num PDF limpo e "
                                  "pesquisável: escala de cinza, contraste melhorado e OCR.",
                        botao="Criar PDF digitalizado…", entrada="lista", tipos=T_IMG,
                        rotulo_lista="Fotos das páginas, na ordem:",
                        campos=[("check", "ocr", "Reconhecer texto (OCR)", True),
                                ("check", "melhorar", "Melhorar a imagem (cinza + contraste)", True)],
                        saida=("arquivo", "_digitalizado", ".pdf", "Arquivo PDF"),
                        executar=lambda e, o, d: fp.imagens_para_pdf(e, d, "a4", 0, o["ocr"], o["melhorar"])),
    "word_pdf": dict(descricao="Converta documentos do Word em PDF (usa o Microsoft Office, se instalado, para "
                               "manter a formatação).", botao="Converter para PDF…", entrada="arquivo",
                     rotulo="Documento do Word:", tipos=T_WORD, saida=("arquivo", "", ".pdf", "Arquivo PDF"),
                     executar=lambda e, o, d: fp.office_para_pdf(e, d)),
    "excel_pdf": dict(descricao="Converta planilhas do Excel em PDF.", botao="Converter para PDF…", entrada="arquivo",
                      rotulo="Planilha do Excel:", tipos=T_EXCEL, saida=("arquivo", "", ".pdf", "Arquivo PDF"),
                      executar=lambda e, o, d: fp.office_para_pdf(e, d)),
    "ppt_pdf": dict(descricao="Converta apresentações do PowerPoint em PDF.", botao="Converter para PDF…",
                    entrada="arquivo", rotulo="Apresentação:", tipos=T_PPT, saida=("arquivo", "", ".pdf", "Arquivo PDF"),
                    executar=lambda e, o, d: fp.office_para_pdf(e, d)),
    "html_pdf": dict(descricao="Converta uma página da internet (ou um arquivo .html) em PDF, usando o Microsoft "
                               "Edge do Windows.", botao="Converter para PDF…", entrada="html",
                     saida=("arquivo", "pagina_web", ".pdf", "Arquivo PDF"),
                     executar=lambda e, o, d: fp.html_para_pdf(e, d)),
    # ---------------- converter de PDF
    "pdf_jpg": dict(descricao="Converta cada página do PDF em imagem, ou extraia as imagens que estão dentro dele.",
                    botao="Converter em imagens…",
                    campos=[("radio", "modo", "O que fazer:", [("paginas", "Cada página vira imagem"),
                                                              ("extrair", "Extrair as imagens do PDF")], "paginas"),
                            ("radio", "formato", "Formato:", [("jpg", "JPG"), ("png", "PNG")], "jpg"),
                            ("combo", "dpi", "Qualidade:", ["72 (tela)", "150 (normal)", "300 (impressão)"],
                             "150 (normal)", 16), _spec_paginas()],
                    saida=("pasta",),
                    executar=lambda e, o, p: f"{len(fp.pdf_para_imagens(e, p, o['formato'], int(o['dpi'].split()[0]), o['modo'], o['paginas']))} imagem(ns) criada(s)."),
    "pdf_word": dict(descricao="Converta PDF em documento do Word editável (texto, tabelas e imagens). PDF escaneado "
                               "passa por OCR automaticamente.", botao="Converter para Word…",
                     saida=("arquivo", "", ".docx", "Documento do Word"),
                     executar=lambda e, o, d: fp.pdf_para_word(e, d)),
    "pdf_excel": dict(descricao="Leve as tabelas do PDF para o Excel (uma aba por tabela), com números reconhecidos "
                                "como números.", botao="Converter para Excel…",
                      saida=("arquivo", "", ".xlsx", "Planilha do Excel"),
                      executar=lambda e, o, d: fp.pdf_para_excel(e, d)),
    "pdf_ppt": dict(descricao="Transforme cada página do PDF num slide do PowerPoint.", botao="Converter para PowerPoint…",
                    saida=("arquivo", "", ".pptx", "Apresentação do PowerPoint"),
                    executar=lambda e, o, d: fp.pdf_para_powerpoint(e, d)),
    "pdf_pdfa": dict(descricao="Converta para PDF/A-2B, o formato de arquivamento de longo prazo (perfil de cor, "
                               "metadados, sem JavaScript nem anexos).", botao="Converter para PDF/A…",
                     saida=("arquivo", "_pdfa", ".pdf", "Arquivo PDF"),
                     executar=lambda e, o, d: fp.pdf_para_pdfa(e, d)),
    # ---------------- editar
    "numeros": dict(descricao="Numere as páginas do PDF.", botao="Inserir números…",
                    campos=[("combo", "posicao", "Posição:", list(POSICOES_UI), "Embaixo, no centro"),
                            ("combo", "modelo", "Formato:", list(MODELOS_UI), "1, 2, 3…"),
                            ("spin", "inicio", "Começar em:", 0, 9999, 1), ("spin", "tamanho", "Tamanho da fonte:", 6, 48, 10),
                            _spec_paginas("Numerar as páginas:")],
                    saida=("arquivo", "_numerado", ".pdf", "Arquivo PDF"),
                    executar=lambda e, o, d: fp.numeros_pagina(e, d, POSICOES_UI[o["posicao"]], MODELOS_UI[o["modelo"]],
                                                              int(o["inicio"]), o["tamanho"], spec=o["paginas"])),
    "marca": dict(descricao="Aplique um texto (ex.: CONFIDENCIAL) ou uma imagem (ex.: logotipo) por cima ou por trás "
                            "do conteúdo.", botao="Aplicar marca d'água…",
                  campos=[("entry", "texto", "Texto:", "CONFIDENCIAL", 30),
                          ("arquivo", "imagem", "Ou imagem:", T_IMG),
                          ("spin", "opacidade", "Opacidade (%):", 5, 100, 30, 5),
                          ("spin", "angulo", "Inclinação (°):", -90, 90, 45, 15),
                          ("spin", "tamanho", "Tamanho do texto:", 10, 200, 60, 5),
                          ("combo", "cor", "Cor:", list(CORES), "Cinza", 12),
                          ("check", "mosaico", "Repetir pela página (mosaico)", False),
                          ("check", "atras", "Colocar por trás do conteúdo", False), _spec_paginas()],
                  saida=("arquivo", "_marca", ".pdf", "Arquivo PDF"),
                  executar=lambda e, o, d: fp.marca_dagua(e, d, "" if o["imagem"] else o["texto"], o["imagem"] or None,
                                                         o["opacidade"] / 100, o["angulo"], o["tamanho"], CORES[o["cor"]],
                                                         o["mosaico"], o["atras"], o["paginas"])),
    # ---------------- segurança
    "proteger": dict(descricao="Proteja o PDF com senha (criptografia AES-256) e escolha o que é permitido fazer.",
                     botao="Proteger PDF…",
                     campos=[("entry", "senha", "Senha:", "", 24, "•"), ("entry", "confirmar", "Repita a senha:", "", 24, "•"),
                             ("check", "imprimir", "Permitir imprimir", True), ("check", "copiar", "Permitir copiar o texto", False),
                             ("check", "editar", "Permitir editar", False)],
                     validar=_validar_senha, saida=("arquivo", "_protegido", ".pdf", "Arquivo PDF"),
                     executar=lambda e, o, d: fp.proteger(e, d, o["senha"], o["imprimir"], o["copiar"], o["editar"])),
    "desbloquear": dict(descricao="Remova a senha e as restrições do PDF (é preciso saber a senha de abertura, "
                                  "se houver).", botao="Desbloquear PDF…",
                        campos=[("entry", "senha", "Senha (se houver):", "", 24, "•")],
                        saida=("arquivo", "_desbloqueado", ".pdf", "Arquivo PDF"),
                        executar=lambda e, o, d: fp.desbloquear(e, d, o["senha"])),
    # ---------------- dados e conferência
    "nfe": dict(descricao="Abra o XML de uma NF-e e veja os itens numa planilha do Excel (código, descrição, "
                          "quantidade, valores, NCM, CFOP) + os dados da nota. O XML também pode ser usado direto em "
                          "“Conferir pedidos e notas” e na conferência em lote.",
                botao="Converter para Excel…", entrada="arquivo", rotulo="XML da NF-e:",
                tipos=[("XML da NF-e", "*.xml")], saida=("arquivo", "", ".xlsx", "Planilha do Excel"),
                executar=lambda e, o, d: _nfe_excel(e, d)),
    "cpf": dict(descricao="Encontre todos os CPF e CNPJ do documento (inclusive o novo CNPJ com letras) e confira os "
                          "dígitos verificadores: válidos ficam marcados em verde, inválidos em vermelho.",
                botao="Conferir CPF/CNPJ…", entrada="arquivo", rotulo="Arquivo:", tipos=T_DOCS,
                campos=[("check", "lista", "Gerar também a lista em Excel", True)],
                saida=("arquivo", "_cpf_cnpj", ".pdf", "Arquivo PDF"),
                executar=lambda e, o, d: _registrar("Conferir CPF/CNPJ", e, d,
                                                    __import__("dados").validar_documentos(e, d, o["lista"]))),
    "somas": dict(descricao="Confira as contas de qualquer documento: quantidade × preço = total em cada linha, a soma "
                            "dos itens contra o total e contas escritas no texto (ex.: 12 x 150 = 1.800). Os erros "
                            "ficam marcados em vermelho, com o valor certo.",
                  botao="Conferir contas…", entrada="arquivo", rotulo="Arquivo:", tipos=T_DOCS[:1] + [("Word", "*.docx")],
                  saida=("arquivo", "_contas", ".pdf", "Arquivo PDF"),
                  executar=lambda e, o, d: _registrar("Conferir contas", e, d,
                                                      __import__("dados").conferir_somas(e, d))),
    "juntar_tabelas": dict(descricao="Junte as tabelas de itens de vários arquivos (PDF, escaneado, Word, Excel, XML) "
                                     "numa única planilha: uma aba “Todas” com a coluna Arquivo, pronta para filtrar e "
                                     "fazer tabela dinâmica, + uma aba por arquivo.",
                           botao="Juntar tabelas…", entrada="lista", tipos=T_DOCS,
                           rotulo_lista="Arquivos com tabelas:", saida=("arquivo", "_tabelas", ".xlsx", "Planilha do Excel"),
                           executar=lambda e, o, d: __import__("dados").juntar_tabelas(e, d)),
    "assinar_digital": dict(descricao="Assine o PDF com certificado digital ICP-Brasil: A3 (token/cartão) ou A1 instalado "
                                      "no Windows, ou arquivo .pfx. Padrão PAdES. Qualquer alteração depois da assinatura a invalida. A validade "
                                      "jurídica pode ser conferida em validar.iti.gov.br.",
                            botao="Assinar digitalmente…",
                            campos=[("combo", "cert_win", "Certificado:", [SEM_CERT_WIN], SEM_CERT_WIN, 60),
                                    ("arquivo", "pfx", "Arquivo .pfx (A1):", [("Certificado A1", "*.pfx *.p12")]),
                                    ("entry", "senha", "Senha do certificado:", "", 24, "•"),
                                    ("check", "visivel", "Mostrar o carimbo da assinatura na página", True),
                                    ("combo", "posicao", "Posição do carimbo:", ["inferior direita", "inferior esquerda",
                                                                                 "inferior centro", "superior direita",
                                                                                 "superior esquerda"],
                                     "inferior direita", 20),
                                    ("radio", "pagina", "Página:", [("-1", "Última"), ("0", "Primeira")], "-1"),
                                    ("entry", "motivo", "Motivo (opcional):", "", 40),
                                    ("entry", "local", "Local (opcional):", "", 30)],
                            validar=lambda e, o: _validar_pfx(o), ao_montar=_carregar_certs_windows,
                            saida=("arquivo", "_assinado", ".pdf", "Arquivo PDF"),
                            executar=lambda e, o, d: _registrar("Assinatura digital", e, d, __import__(
                                "assinatura_digital").assinar(e, d, o["pfx"], o["senha"], o["visivel"], int(o["pagina"]),
                                                              o["posicao"], o["motivo"], o["local"],
                                                              _thumb(o)))),
    "impostos": dict(descricao="Confira os impostos das NF-e (XML) item a item: base × alíquota de ICMS, IPI, PIS e "
                               "COFINS, soma dos itens contra os totais, fórmula do valor da nota, chave de acesso e "
                               "alíquota por NCM (com sua tabela, opcional: colunas NCM;ICMS;IPI).",
                     botao="Conferir impostos…", entrada="lista", tipos=[("XML da NF-e", "*.xml")],
                     rotulo_lista="XMLs das notas:",
                     campos=[("arquivo", "tabela", "Tabela de alíquotas por NCM (opcional):",
                              [("CSV ou Excel", "*.csv *.xlsx")])],
                     saida=("arquivo", "_impostos", ".xlsx", "Planilha do Excel"),
                     executar=lambda e, o, d: __import__("fiscal").conferir_impostos(e, d, o["tabela"] or None)),
    "fiscais_excel": dict(descricao="Leia vários XMLs fiscais de uma vez — NF-e, CT-e (frete) e NFS-e (serviços, "
                                    "padrão ABRASF ou Nacional) — numa planilha, com as contas de cada um conferidas.",
                          botao="Gerar planilha…", entrada="lista", tipos=[("XML fiscal", "*.xml")],
                          rotulo_lista="XMLs (NF-e, CT-e, NFS-e):",
                          saida=("arquivo", "_documentos_fiscais", ".xlsx", "Planilha do Excel"),
                          executar=lambda e, o, d: __import__("fiscal").documentos_para_excel(e, d)),
    "boletos": dict(descricao="Confira boletos (PDF, inclusive escaneados): dígitos da linha digitável, valor e "
                              "vencimento da linha × o que está escrito no boleto, vencidos e, opcionalmente, a soma "
                              "dos boletos × o total da nota/pedido.",
                    botao="Conferir boletos…", entrada="lista", tipos=T_PDF, rotulo_lista="Boletos:",
                    campos=[("arquivo", "ref", "Nota ou pedido para comparar o total (opcional):", T_DOCS)],
                    saida=("arquivo", "_boletos", ".xlsx", "Planilha do Excel"),
                    executar=lambda e, o, d: __import__("fiscal").conferir_boletos(e, d, o["ref"] or None)),
    "lgpd": dict(descricao="Descubra onde estão os dados pessoais (CPF, RG, e-mail, telefone, cartão, nascimento, "
                           "dados de saúde…) em todos os arquivos de uma pasta — para adequação à LGPD. No relatório "
                           "os valores aparecem mascarados.",
                 botao="Mapear dados pessoais…", entrada="pasta", rotulo="Pasta a examinar:",
                 campos=[("check", "sub", "Incluir subpastas", True)],
                 saida=("arquivo", "_mapa_lgpd", ".xlsx", "Planilha do Excel"),
                 executar=lambda e, o, d: __import__("dados").mapa_lgpd(
                     __import__("dados").arquivos_da_pasta(e, o["sub"]), d)),
    "verificar_assinaturas": dict(descricao="Veja quem assinou o PDF, quando, e se o documento foi alterado depois "
                                            "da assinatura.", botao="Verificar assinaturas",
                                  saida=("nenhuma",), executar=lambda e, o, d: _verificar_assinaturas(e)),
}

PAGINAS_VISUAIS = {"organizar": PaginaOrganizar, "editar": PaginaEditar, "assinar": PaginaAssinar,
                   "recortar": PaginaRecortar, "ocultar": PaginaOcultar}


def criar_pagina(chave: str, pai, status: tk.StringVar) -> ttk.Frame:
    import recursos
    import ui_dados
    if chave in recursos.PAGINAS:
        p = recursos.fabrica(chave)(pai, status)
    elif chave in PAGINAS_VISUAIS:
        p = PAGINAS_VISUAIS[chave](pai, status)
    elif chave in ui_dados.PAGINAS:
        p = ui_dados.PAGINAS[chave](pai, status)
    else:
        p = PaginaSimples(pai, status, CONFIG[chave])
    p.chave = chave
    return p
