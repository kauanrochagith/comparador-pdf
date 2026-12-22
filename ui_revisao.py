"""Tela «Revisar diferenças»: as duas versões na tela, uma diferença de cada vez, com aceitar / rejeitar / comentar."""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import pymupdf
from PIL import Image, ImageDraw, ImageTk

import config
import entradas
import guardados
import revisao as R
from ui_desktop import Dica
from ui_ferramentas import TITULO

AJUDA = """
@revisar
P: Mostra as duas versões lado a lado e leva você de diferença em diferença. Em cada uma você aceita, rejeita ou comenta; no fim, o relatório diz o que foi aprovado, por quem e quando, com um selo que prova quais arquivos foram comparados.
1. Escolha o Original (A) e a Nova versão (B) — PDF, Word ou Excel — e clique em «Comparar».
2. Use «Próxima ▶» e «◀ Anterior» (ou as setas → e ←) para andar pelas diferenças. A diferença atual fica com moldura grossa nas duas versões.
3. Para cada uma: «✔ Aceitar» (tecla A), «✖ Rejeitar» (R) ou «💬 Comentar» (C).
4. Parou no meio? «Salvar para continuar depois» guarda tudo; em «Revisões salvas…» você retoma de onde parou.
5. No fim, «Relatório…» gera o PDF (com o selo e as páginas marcadas) ou o Excel com todas as decisões.
D: Cores: verde = incluído na nova versão; vermelho = retirado; amarelo = trocado; azul = só mudou de lugar; roxo = formatação.
D: «Áreas ignoradas»: marque com o mouse cabeçalho, rodapé, data de emissão ou carimbo e salve como perfil (por exemplo, o nome do fornecedor). Da próxima vez, escolha o perfil e esses pedaços não geram alerta.
D: «Só números e datas» compara apenas valores, datas, quantidades e outros números — ótimo para conferir propostas e pedidos.
D: «Páginas» compara só um trecho: por exemplo 3-5 no original e 4-6 na nova versão.
D: Em documentos escaneados, o app avisa as leituras duvidosas do OCR (como 1O0,00 com a letra O). Em «Conferir leitura» você corrige antes de comparar.
D: O resumo em linguagem simples é feito no próprio computador; nenhum documento sai da sua máquina.
- Original (A): O documento de referência (a versão antiga ou a aprovada).
- Nova versão (B): O documento que você quer conferir.
- Comparar: Compara com as opções marcadas e mostra a primeira diferença.
- Revisões salvas: Retoma uma revisão guardada (as decisões continuam lá).
- Ignorar maiúsculas/minúsculas: «Valor» e «VALOR» contam como iguais.
- Ignorar pontuação: vírgulas e pontos no fim das palavras não contam.
- Só números e datas: compara só valores, datas, quantidades e outros números.
- Texto que mudou de lugar: reconhece o trecho que só foi movido (em azul), em vez de marcar como retirado e incluído.
- Imagens: avisa logotipos, assinaturas e fotos trocados, retirados ou incluídos.
- Formatação: avisa texto igual com outra fonte, tamanho ou negrito.
- Áreas ignoradas: perfil com as áreas que não devem gerar alerta (cabeçalho, data, carimbo).
- Editar áreas: Desenha as áreas com o mouse sobre a página e salva como perfil.
- Páginas A: Trecho do original para comparar (vazio = todas). Ex.: 1-3, 5
- Páginas B: Trecho da nova versão para comparar (vazio = todas).
- Minhas opções: Combinações de opções que você salvou com ☆ para usar de novo com um clique.
- Conferir leitura: Lista as leituras duvidosas do OCR com a imagem do trecho para você corrigir.
- Mostrar: Filtra a lista pela decisão (pendentes, aceitas, rejeitadas).
- Tipo: Filtra pelo tipo de mudança (texto, número, mudou de lugar, imagem, formatação).
- Lado a lado: As duas versões, com rolagem e zoom juntos.
- Sobreposição: Uma versão por cima da outra; a barra escolhe a transparência (esquerda = só A, direita = só B).
- Colorir: Na sobreposição, pinta o original de vermelho e a nova versão de azul; o que é igual fica escuro.
- Anterior: Vai para a diferença anterior (tecla ←).
- Próxima: Vai para a próxima diferença (tecla →).
- Aceitar: A mudança está certa (tecla A).
- Rejeitar: A mudança não foi aceita; escreva o motivo se quiser (tecla R).
- Comentar: Anotação sobre a diferença, sem decidir (tecla C).
- Resumo simples: O que mudou em frases curtas, valores e datas primeiro.
- Salvar para continuar depois: Guarda as decisões; retome em «Revisões salvas».
- Relatório: PDF com selo de integridade e as páginas marcadas, ou Excel com a lista.
- Lista: Abre a lista de verificação do tipo de documento, para marcar o que foi conferido.
- Divergência: Registra a diferença selecionada como divergência, para acompanhar até resolver (responsável, prazo, contestação).
"""

FUNDO = {"adicionado": (34, 197, 94), "removido": (239, 68, 68), "alterado": (250, 204, 21), "movido": (59, 130, 246),
         "formatacao": (168, 85, 247)}
ESCALA_BASE = 1.25
ESPACO = 14
MOSTRAR = {"Todas": None, "Pendentes": "pendente", "Aceitas": "aceita", "Rejeitadas": "rejeitada"}
TIPOS = {"Todos": None, **{v: k for k, v in R.CATEGORIAS.items()}}
ARQ_FAV = "opcoes_comparacao"


def _cor(d) -> tuple:
    return FUNDO["formatacao"] if getattr(d, "categoria", "") == "formatacao" else FUNDO.get(d.tipo, (148, 163, 184))


class Visor(tk.Canvas):
    """Uma pilha de páginas de um PDF, desenhadas só quando aparecem (abre rápido mesmo com muitas páginas)."""

    def __init__(self, pai, **kw):
        super().__init__(pai, bg="#94a3b8", highlightthickness=0, **kw)
        self.doc = None
        self.marcas: dict[int, list] = {}
        self.zoom = 1.0
        self.tops: list[float] = []
        self.tams: list[pymupdf.Rect] = []
        self.fotos: dict[int, ImageTk.PhotoImage] = {}
        self.itens: dict[int, int] = {}
        self.titulo = ""
        self.bind("<Configure>", lambda e: self.desenhar_visiveis())

    def carregar(self, doc, marcas: dict[int, list], titulo: str) -> None:
        self.doc, self.marcas, self.titulo = doc, marcas, titulo
        self.refazer()

    def escala(self) -> float:
        return ESCALA_BASE * self.zoom

    def refazer(self) -> None:
        self.delete("all")
        self.fotos.clear()
        self.itens.clear()
        self.tops, self.tams = [], []
        if not self.doc:
            return
        y = ESPACO
        larg = 0
        for pg in self.doc:
            self.tams.append(pg.rect)
            self.tops.append(y)
            y += pg.rect.height * self.escala() + ESPACO
            larg = max(larg, pg.rect.width * self.escala())
        self.configure(scrollregion=(0, 0, larg + 2 * ESPACO, y))
        for n, top in enumerate(self.tops):
            r = self.tams[n]
            self.create_rectangle(ESPACO, top, ESPACO + r.width * self.escala(), top + r.height * self.escala(),
                                  fill="white", outline="#64748b", tags=("folha",))
            self.create_text(ESPACO + 4, top - 2, text=f"{self.titulo} — pág. {n + 1}", anchor="sw", fill="#0f172a",
                             font=("Segoe UI", 8, "bold"))
        self.desenhar_visiveis()

    def desenhar_visiveis(self) -> None:
        if not self.doc or not self.tops:
            return
        alt = max(self.winfo_height(), 200)
        y0 = self.canvasy(0) - alt
        y1 = self.canvasy(alt) + alt
        for n, top in enumerate(self.tops):
            fim = top + self.tams[n].height * self.escala()
            if fim < y0 or top > y1 or n in self.itens:
                continue
            im = self.imagem(n)
            self.fotos[n] = ImageTk.PhotoImage(im)
            self.itens[n] = self.create_image(ESPACO, top, image=self.fotos[n], anchor="nw")
            self.tag_raise("foco")

    def imagem(self, n: int, marcar: bool = True) -> Image.Image:
        pix = self.doc[n].get_pixmap(matrix=pymupdf.Matrix(self.escala(), self.escala()), alpha=False)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if marcar and self.marcas.get(n):
            camada = Image.new("RGBA", im.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(camada)
            e = self.escala()
            for r, cor in self.marcas[n]:
                d.rectangle([r.x0 * e - 1, r.y0 * e - 1, r.x1 * e + 1, r.y1 * e + 1], fill=cor + (80,), outline=cor + (200,))
            im = Image.alpha_composite(im.convert("RGBA"), camada).convert("RGB")
        return im

    def ponto(self, pagina: int, r: pymupdf.Rect) -> tuple[float, float, float, float]:
        e, top = self.escala(), self.tops[pagina]
        return ESPACO + r.x0 * e, top + r.y0 * e, ESPACO + r.x1 * e, top + r.y1 * e

    def focar(self, pedacos: list[tuple[int, pymupdf.Rect]], cor: str) -> None:
        self.delete("foco")
        if not pedacos or not self.tops:
            return
        for pg, r in pedacos:
            if pg >= len(self.tops):
                continue
            x0, y0, x1, y1 = self.ponto(pg, r)
            self.create_rectangle(x0 - 4, y0 - 4, x1 + 4, y1 + 4, outline=cor, width=3, tags=("foco",))
        pg, r = pedacos[0]
        if pg < len(self.tops):
            _, y0, _, _ = self.ponto(pg, r)
            total = float(self.cget("scrollregion").split()[3])
            self.yview_moveto(max(0.0, (y0 - self.winfo_height() * 0.3) / max(total, 1)))
            x0 = self.ponto(pg, r)[0]
            larg = float(self.cget("scrollregion").split()[2])
            if x0 > self.winfo_width() * 0.8:
                self.xview_moveto(max(0.0, (x0 - 60) / max(larg, 1)))
            else:
                self.xview_moveto(0)
        self.after(10, self.desenhar_visiveis)


class PaginaRevisao(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai, padding=(10, 6))
        self.status = status
        self.res = None
        self.rev = None
        self.mudou = False
        self.docs = [None, None]
        self.pdfs = ["", ""]
        self.lista: list = []          # diferenças visíveis com o filtro
        self.atual = -1
        self.vA, self.vB = tk.StringVar(), tk.StringVar()
        self.ops = {k: tk.BooleanVar(value=v) for k, v in (("maiusculas", False), ("pontuacao", False), ("so_numeros", False),
                                                            ("movidos", True), ("imagens", True), ("formatacao", False))}
        self.v_perfil, self.v_pa, self.v_pb = tk.StringVar(value="(nenhum)"), tk.StringVar(), tk.StringVar()
        self.v_fav = tk.StringVar()
        self.correcoes: dict = {}
        self.sus: list = []
        self._montar()
        top = self.winfo_toplevel()
        for tecla, f in (("<Right>", self.proxima), ("<Left>", self.anterior), ("a", lambda: self.decidir("aceita")),
                         ("r", lambda: self.decidir("rejeitada")), ("c", self.comentar)):
            top.bind(tecla, lambda e, f=f: self._tecla(e, f), add="+")

    # ------------------------------------------------------------------ montagem
    def _montar(self):
        t = ttk.Frame(self)
        t.pack(fill="x")
        t.columnconfigure(1, weight=1)
        t.columnconfigure(4, weight=1)
        for col, (rot, var) in enumerate((("Original (A):", self.vA), ("Nova versão (B):", self.vB))):
            ttk.Label(t, text=rot).grid(row=0, column=col * 3, sticky="w", padx=(0 if col == 0 else 10, 4))
            ttk.Entry(t, textvariable=var).grid(row=0, column=col * 3 + 1, sticky="ew")
            ttk.Button(t, text="Procurar…", command=lambda v=var: self._escolher(v)).grid(row=0, column=col * 3 + 2, padx=4)
        self.btn = ttk.Button(t, text="Comparar", style="Grande.TButton", command=self.comparar)
        self.btn.grid(row=0, column=6, padx=(8, 0))
        b = ttk.Button(t, text="Revisões salvas…", command=self.salvas)
        b.grid(row=0, column=7, padx=(6, 0))
        Dica(b, "Continuar uma revisão que você guardou")

        o = ttk.Frame(self)
        o.pack(fill="x", pady=(6, 0))
        for k, txt, dica in (("maiusculas", "Ignorar maiúsculas/minúsculas", "«Valor» e «VALOR» contam como iguais"),
                             ("pontuacao", "Ignorar pontuação", "Vírgulas e pontos no fim das palavras não contam"),
                             ("so_numeros", "Só números e datas", "Compara só valores, datas e quantidades"),
                             ("movidos", "Texto que mudou de lugar", "Mostra em azul o trecho que só foi movido"),
                             ("imagens", "Imagens", "Logotipos, assinaturas e fotos trocados"),
                             ("formatacao", "Formatação", "Mesmo texto com outra fonte, tamanho ou negrito")):
            c = ttk.Checkbutton(o, text=txt, variable=self.ops[k])
            c.pack(side="left", padx=(0, 10))
            Dica(c, dica)
        o2 = ttk.Frame(self)
        o2.pack(fill="x", pady=(4, 0))
        ttk.Label(o2, text="Áreas ignoradas:").pack(side="left")
        self.cb_perfil = ttk.Combobox(o2, textvariable=self.v_perfil, width=22, state="readonly", postcommand=self._perfis)
        self.cb_perfil.pack(side="left", padx=4)
        ttk.Button(o2, text="Editar áreas…", command=self.editar_areas).pack(side="left")
        ttk.Label(o2, text="Páginas A:").pack(side="left", padx=(14, 2))
        e = ttk.Entry(o2, textvariable=self.v_pa, width=9)
        e.pack(side="left")
        Dica(e, "Vazio = todas. Ex.: 1-3, 5")
        ttk.Label(o2, text="B:").pack(side="left", padx=(6, 2))
        e = ttk.Entry(o2, textvariable=self.v_pb, width=9)
        e.pack(side="left")
        Dica(e, "Vazio = todas. Ex.: 2-4")
        ttk.Label(o2, text="Minhas opções:").pack(side="left", padx=(14, 2))
        self.cb_fav = ttk.Combobox(o2, textvariable=self.v_fav, width=18, state="readonly", postcommand=self._favs)
        self.cb_fav.pack(side="left")
        self.cb_fav.bind("<<ComboboxSelected>>", lambda e: self.usar_fav())
        b = ttk.Button(o2, text="☆", width=3, command=self.salvar_fav)
        b.pack(side="left", padx=2)
        Dica(b, "Salvar esta combinação de opções com um nome")
        self.btn_ocr = ttk.Button(o2, text="Conferir leitura…", command=self.conferir_leitura)
        self.btn_ocr.pack(side="left", padx=(14, 0))
        Dica(self.btn_ocr, "Leituras duvidosas do OCR (documentos escaneados), para corrigir antes de comparar")
        self.lbl_aviso = tk.Label(self, text="", fg="#b45309", anchor="w", font=("Segoe UI", 9, "bold"))
        self.lbl_aviso.pack(fill="x")

        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, pady=(4, 0))
        self.pw = pw
        pw.bind("<Map>", lambda e: self.after(50, lambda: pw.sashpos(0, int(pw.winfo_width() * 0.34))), add="+")
        esq = ttk.Frame(pw)
        pw.add(esq, weight=2)
        f = ttk.Frame(esq)
        f.pack(fill="x")
        ttk.Label(f, text="Mostrar:").pack(side="left")
        self.v_mostrar = tk.StringVar(value="Todas")
        cb = ttk.Combobox(f, textvariable=self.v_mostrar, values=list(MOSTRAR), width=11, state="readonly")
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.preencher())
        ttk.Label(f, text="Tipo:").pack(side="left", padx=(6, 0))
        self.v_tipo = tk.StringVar(value="Todos")
        cb = ttk.Combobox(f, textvariable=self.v_tipo, values=list(TIPOS), width=15, state="readonly")
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.preencher())
        self.tv = ttk.Treeview(esq, columns=("n", "tipo", "dec", "antes", "depois"), show="headings", selectmode="browse")
        for c, txt, w, est in (("n", "#", 32, False), ("tipo", "Tipo", 92, False), ("dec", "Decisão", 74, False),
                               ("antes", "Original (A)", 90, True), ("depois", "Nova versão (B)", 90, True)):
            self.tv.heading(c, text=txt)
            self.tv.column(c, width=w, stretch=est, anchor="w" if est else "center")
        for k, cor in (("aceita", "#d6f5dc"), ("rejeitada", "#fad4d4"), ("pendente", "#ffffff")):
            self.tv.tag_configure(k, background=cor)
        self.lbl_cont = ttk.Label(esq, text="", font=("Segoe UI", 9, "bold"))
        self.lbl_cont.pack(side="bottom", fill="x", pady=(4, 0))
        sb = ttk.Scrollbar(esq, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True, pady=(4, 0))
        sb.pack(side="left", fill="y", pady=(4, 0))
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._selecionou())

        dir_ = ttk.Frame(pw)
        pw.add(dir_, weight=5)
        bar = ttk.Frame(dir_)
        bar.pack(fill="x")
        self.v_modo = tk.StringVar(value="lado")
        for val, txt in (("lado", "Lado a lado"), ("sobre", "Sobreposição")):
            ttk.Radiobutton(bar, text=txt, value=val, variable=self.v_modo, command=self.trocar_modo).pack(side="left", padx=(0, 8))
        ttk.Label(bar, text="A").pack(side="left")
        self.v_transp = tk.DoubleVar(value=0.5)
        self.esc = ttk.Scale(bar, from_=0, to=1, variable=self.v_transp, length=120, command=lambda v: self._sobre_mudou())
        self.esc.pack(side="left")
        ttk.Label(bar, text="B").pack(side="left")
        self.v_colorir = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Colorir", variable=self.v_colorir, command=self._sobre_mudou).pack(side="left", padx=6)
        ttk.Button(bar, text="−", width=3, command=lambda: self.zoom(1 / 1.25)).pack(side="right")
        self.lbl_zoom = ttk.Label(bar, text="100%", width=6, anchor="center")
        self.lbl_zoom.pack(side="right")
        ttk.Button(bar, text="+", width=3, command=lambda: self.zoom(1.25)).pack(side="right")
        self.vis = ttk.Frame(dir_)
        self.vis.pack(fill="both", expand=True, pady=(4, 0))
        self.vis.rowconfigure(0, weight=1)
        self.va, self.vb = Visor(self.vis), Visor(self.vis)
        self.vs = Visor(self.vis)            # sobreposição
        self.sy = ttk.Scrollbar(self.vis, orient="vertical", command=self._rolar_y)
        self.sx = ttk.Scrollbar(self.vis, orient="horizontal", command=self._rolar_x)
        for v in (self.va, self.vb, self.vs):
            v.configure(yscrollcommand=self._barra_y, xscrollcommand=self.sx.set)
            v.bind("<MouseWheel>", self._roda)
        self.trocar_modo()

        self.det = tk.Text(dir_, height=4, wrap="word", font=("Segoe UI", 9), relief="flat", bg="#f8fafc")
        self.det.pack(fill="x", pady=(4, 0))
        self.det.configure(state="disabled")

        bt = ttk.Frame(self)
        bt.pack(fill="x", pady=(6, 0))
        self.bts = {}
        for k, txt, cmd, dica in (("ant", "◀ Anterior", self.anterior, "Diferença anterior (tecla ←)"),
                                  ("prox", "Próxima ▶", self.proxima, "Próxima diferença (tecla →)"),
                                  ("ac", "✔ Aceitar", lambda: self.decidir("aceita"), "A mudança está certa (tecla A)"),
                                  ("rj", "✖ Rejeitar", lambda: self.decidir("rejeitada"), "A mudança não foi aceita (tecla R)"),
                                  ("cm", "💬 Comentar", self.comentar, "Anotar sem decidir (tecla C)")):
            b = ttk.Button(bt, text=txt, command=cmd, style="Grande.TButton" if k in ("ac", "rj") else "TButton")
            b.pack(side="left", padx=(0, 6))
            Dica(b, dica)
            self.bts[k] = b
        for k, txt, cmd in (("rel", "Relatório…", self.relatorio), ("sal", "Salvar para continuar depois", self.salvar),
                            ("res", "Resumo simples", self.resumo), ("lst", "☑ Lista…", self.lista),
                            ("div", "Divergência…", self.divergencia)):
            b = ttk.Button(bt, text=txt, command=cmd)
            b.pack(side="right", padx=(6, 0))
            self.bts[k] = b
        self._habilitar()

    def _habilitar(self):
        tem = bool(self.res)
        for k, b in self.bts.items():
            b.configure(state="normal" if tem else "disabled")

    # ------------------------------------------------------------------ utilidades
    def _tecla(self, e, f):
        if not self.winfo_ismapped() or not self.res:
            return
        foco = self.focus_get()
        if foco is not None and foco.winfo_class() in ("TEntry", "Entry", "Text", "TCombobox", "Spinbox"):
            return
        if getattr(e, "state", 0) & 0x4:      # Ctrl+tecla é de outra coisa
            return
        f()
        return "break"

    def _escolher(self, var):
        c = filedialog.askopenfilename(title="Escolher arquivo", filetypes=entradas.TIPOS_DIALOGO)
        if c:
            var.set(c)

    def precarregar(self, arquivo):
        (self.vB if self.vA.get() else self.vA).set(arquivo)

    def abrir_par(self, a: str, b: str, comparar: bool = True):
        self.vA.set(a)
        self.vB.set(b)
        if comparar:
            self.after(50, self.comparar)

    def _perfis(self):
        self.cb_perfil.configure(values=["(nenhum)"] + [p["nome"] for p in R.perfis()])

    def _favs(self):
        self.cb_fav.configure(values=[f["nome"] for f in guardados.ler(ARQ_FAV, [])])

    def opcoes(self) -> R.Opcoes:
        return R.Opcoes(**{k: v.get() for k, v in self.ops.items()},
                        perfil="" if self.v_perfil.get() in ("", "(nenhum)") else self.v_perfil.get(),
                        paginas_a=self.v_pa.get().strip(), paginas_b=self.v_pb.get().strip(), correcoes=dict(self.correcoes))

    def _aplicar_opcoes(self, op: R.Opcoes):
        for k, v in self.ops.items():
            v.set(getattr(op, k))
        self.v_perfil.set(op.perfil or "(nenhum)")
        self.v_pa.set(op.paginas_a)
        self.v_pb.set(op.paginas_b)
        self.correcoes = dict(op.correcoes or {})

    def salvar_fav(self):
        nome = simpledialog.askstring(TITULO, "Nome para esta combinação de opções\n(ex.: «Propostas — só números»):", parent=self)
        if not nome or not nome.strip():
            return
        op = self.opcoes().__dict__ | {"correcoes": {}}
        guardados.mudar(ARQ_FAV, lambda lst: lst.__setitem__(slice(None), [f for f in lst if f["nome"] != nome.strip()]
                                                              + [{"nome": nome.strip(), "opcoes": op}]), [])
        self.v_fav.set(nome.strip())
        self.status.set(f"Opções salvas como «{nome.strip()}».")

    def usar_fav(self):
        f = next((x for x in guardados.ler(ARQ_FAV, []) if x["nome"] == self.v_fav.get()), None)
        if f:
            campos = R.Opcoes.__dataclass_fields__
            self._aplicar_opcoes(R.Opcoes(**{k: v for k, v in f["opcoes"].items() if k in campos}))
            self.status.set(f"Opções «{f['nome']}» aplicadas. Clique em «Comparar».")

    def _quem(self) -> str | None:
        q = R.quem_sou()
        if q:
            return q
        q = simpledialog.askstring(TITULO, "Como você quer aparecer no relatório? (seu nome)", parent=self)
        if q and q.strip():
            config.gravar(nome_aprovacao=q.strip())
            return q.strip()
        return None

    # ------------------------------------------------------------------ comparar
    def comparar(self, rev: dict | None = None):
        a, b = self.vA.get().strip().strip('"'), self.vB.get().strip().strip('"')
        for rot, c in (("Original (A)", a), ("Nova versão (B)", b)):
            if not c or not os.path.isfile(c):
                messagebox.showwarning(TITULO, f"Escolha um arquivo válido (PDF, Word ou Excel) em «{rot}».", parent=self)
                return
        if not self.pode_fechar():
            return
        try:
            op = R.opcoes_de(rev) if rev else self.opcoes()
            if rev:
                self._aplicar_opcoes(op)
        except (TypeError, ValueError) as e:
            messagebox.showwarning(TITULO, str(e), parent=self)
            return
        self.btn.configure(state="disabled")
        self.status.set("Comparando… (documentos escaneados passam pelo OCR e podem demorar)")

        def trabalho():
            try:
                pa, pb = entradas.como_pdf(a), entradas.como_pdf(b)
                res = R.comparar(pa, pb, op)
                sus = R.suspeitas(pa, pb)
                self.after(0, self._comparou, a, b, pa, pb, res, op, rev, sus)
            except Exception as e:  # noqa: BLE001
                self.after(0, self._erro, e)
        threading.Thread(target=trabalho, daemon=True).start()

    def _erro(self, e):
        self.btn.configure(state="normal")
        self.status.set("Não foi possível comparar.")
        messagebox.showerror(TITULO, f"Não foi possível comparar:\n\n{e}", parent=self)

    def _comparou(self, a, b, pa, pb, res, op, rev, sus):
        self.btn.configure(state="normal")
        for d in self.docs:
            if d:
                d.close()
        self.docs = [pymupdf.open(pa), pymupdf.open(pb)]
        self.pdfs = [pa, pb]
        self.res = res
        import em_uso
        if self.rev and self.rev.get("id"):
            em_uso.soltar("revisao:" + self.rev["id"])
        if rev:
            avisos = R.conferir_arquivos(rev)
            self.rev = rev
            if rev.get("id") and (outros := em_uso.pegar("revisao:" + rev["id"])):
                avisos = [*avisos, em_uso.aviso(outros)]
            if avisos:
                messagebox.showwarning(TITULO, "\n\n".join(avisos), parent=self)
        else:
            self.rev = R.nova(a, b, op)
        self.mudou = False
        self.sus = sus
        n_sus = len([1 for lado, p in sus if R.chave_palavra(lado, p) not in self.correcoes])
        self.lbl_aviso.configure(text=f"⚠ {n_sus} leitura(s) duvidosa(s) do OCR em documento escaneado — clique em «Conferir "
                                      "leitura…» para corrigir antes de confiar no resultado." if n_sus else "")
        marcas = [{}, {}]
        for d in res.diferencas:
            for lado, pals in ((0, d.palavras_a), (1, d.palavras_b)):
                for p in pals:
                    marcas[lado].setdefault(p.pagina, []).append((p.rect, _cor(d)))
        self.va.carregar(self.docs[0], marcas[0], "A")
        self.vb.carregar(self.docs[1], marcas[1], "B")
        self.vs.carregar(None, {}, "")
        self.trocar_modo()
        self.preencher()
        self._habilitar()
        self.status.set(f"{len(res.diferencas)} diferença(s). Use Próxima ▶ (ou →) e decida cada uma." if res.diferencas
                        else "Nenhuma diferença encontrada com estas opções.")
        if self.lista:
            self.ir(0)

    # ------------------------------------------------------------------ lista e navegação
    def preencher(self):
        if not self.res:
            return
        filtro_dec, filtro_tipo = MOSTRAR[self.v_mostrar.get()], TIPOS[self.v_tipo.get()]
        self.lista = [d for d in self.res.diferencas
                      if (filtro_dec is None or R.estado(self.rev, d) == filtro_dec)
                      and (filtro_tipo is None or getattr(d, "categoria", "texto") == filtro_tipo)]
        self.tv.delete(*self.tv.get_children())
        num = {id(d): n for n, d in enumerate(self.res.diferencas, 1)}
        for i, d in enumerate(self.lista):
            est = R.estado(self.rev, d)
            com = " 💬" if self.rev["decisoes"].get(d.id, {}).get("comentario") else ""
            self.tv.insert("", "end", iid=str(i), tags=(est,), values=(
                num[id(d)], R.CATEGORIAS.get(getattr(d, "categoria", "texto")) if d.tipo != "movido" else "Mudou de lugar",
                R.NOME_ESTADO[est] + com, " ".join(d.texto_a.split())[:120], " ".join(d.texto_b.split())[:120]))
        self._contar()

    def _contar(self):
        c = R.contagem(self.rev, self.res)
        self.lbl_cont.configure(text=f"{c['aceita']} aceita(s) • {c['rejeitada']} rejeitada(s) • {c['pendente']} pendente(s)")

    def _selecionou(self):
        s = self.tv.selection()
        if s:
            self.ir(int(s[0]), da_lista=True)

    def ir(self, i: int, da_lista: bool = False):
        if not self.lista:
            return
        i = max(0, min(i, len(self.lista) - 1))
        self.atual = i
        d = self.lista[i]
        if not da_lista:
            self.tv.selection_set(str(i))
        self.tv.see(str(i))
        cor = "#%02x%02x%02x" % _cor(d)
        pa = [(p.pagina, p.rect) for p in d.palavras_a]
        pb = [(p.pagina, p.rect) for p in d.palavras_b]
        par = getattr(d, "par", None)          # "mudou de lugar": de um lado a saída, do outro a chegada
        if not pa and par and par.palavras_a:
            pa = [(p.pagina, p.rect) for p in par.palavras_a]
        if not pb and par and par.palavras_b:
            pb = [(p.pagina, p.rect) for p in par.palavras_b]
        if not pb and d.ancora_b:
            pg, pt = d.ancora_b
            pb = [(pg, pymupdf.Rect(pt.x - 2, pt.y, pt.x + 2, pt.y + 12))]
        if self.v_modo.get() == "lado":
            self.va.focar(_juntar(pa), cor)
            self.vb.focar(_juntar(pb), cor)
        elif isinstance(self.vs.doc, _Sobreposto):
            so = self.vs.doc
            pedacos = [(so.mapa_b[pg], r) for pg, r in pb if pg in so.mapa_b] or [(so.mapa_a[pg], r) for pg, r in pa if pg in so.mapa_a]
            self.vs.focar(_juntar(pedacos), cor)
        self._detalhe(d)

    def _detalhe(self, d):
        x = self.rev["decisoes"].get(d.id, {})
        n = self.res.diferencas.index(d) + 1
        linhas = [f"Diferença {n} de {len(self.res.diferencas)} — "
                  + ("mudou de lugar" if d.tipo == "movido" else f"{R.CATEGORIAS.get(getattr(d, 'categoria', 'texto'))}: {d.tipo}")
                  + (f" ({d.detalhe})" if getattr(d, "detalhe", "") else "")]
        if d.texto_a:
            linhas.append(f"Antes (A, pág. {','.join(map(str, d.paginas_a)) or '-'}): {' '.join(d.texto_a.split())[:400]}")
        if d.texto_b:
            linhas.append(f"Depois (B, pág. {','.join(map(str, d.paginas_b)) or '-'}): {' '.join(d.texto_b.split())[:400]}")
        if x.get("estado", "pendente") != "pendente":
            linhas.append(f"Decisão: {R.NOME_ESTADO[x['estado']]} por {x.get('quem', '')} em {R._br(x.get('quando', ''))}")
        if x.get("comentario"):
            linhas.append(f"Comentário: {x['comentario']}")
        self.det.configure(state="normal")
        self.det.delete("1.0", "end")
        self.det.insert("1.0", "\n".join(linhas))
        self.det.configure(state="disabled")

    def proxima(self):
        if self.lista:
            self.ir(self.atual + 1 if self.atual < len(self.lista) - 1 else self.atual)
            if self.atual == len(self.lista) - 1:
                self.status.set("Esta é a última diferença da lista.")

    def anterior(self):
        if self.lista:
            self.ir(self.atual - 1)

    def _diferenca_atual(self):
        if not self.lista or not (0 <= self.atual < len(self.lista)):
            return None
        return self.lista[self.atual]

    def decidir(self, estado: str):
        d = self._diferenca_atual()
        if not d:
            return
        quem = self._quem()
        if quem is None:
            return
        com = None
        if estado == "rejeitada":
            com = simpledialog.askstring(TITULO, "Motivo da rejeição (opcional):", parent=self,
                                         initialvalue=self.rev["decisoes"].get(d.id, {}).get("comentario", ""))
            if com is None:
                return
        R.decidir(self.rev, d, estado, com, quem)
        if getattr(d, "par", None):        # o par do "mudou de lugar" recebe a mesma decisão
            R.decidir(self.rev, d.par, estado, com, quem)
        self.mudou = True
        i = self.atual
        self.preencher()
        if self.lista:
            prox = next((k for k in range(i, len(self.lista)) if R.estado(self.rev, self.lista[k]) == "pendente"), None)
            self.ir(prox if prox is not None else min(i, len(self.lista) - 1))
        self.status.set(f"Diferença {R.NOME_ESTADO[estado].lower()}. "
                        + ("Todas decididas — gere o relatório." if R.contagem(self.rev, self.res)["pendente"] == 0 else ""))

    def divergencia(self):
        """Registra a diferença atual (ou a revisão toda) como divergência para acompanhar."""
        import divergencias
        d = self._diferenca_atual()
        if d is not None:
            import dataclasses
            try:
                frases = R.resumo_simples(dataclasses.replace(self.res, diferencas=[d]), 1)
            except Exception:  # noqa: BLE001
                frases = []
            linha = (frases[0].lstrip("•- ").strip() if frases else "") or (getattr(d, "detalhe", "") or d.tipo)
        else:
            linha = f"{len(self.res.diferencas)} diferenças entre as versões"
        return divergencias.registrar_na_tela(self, divergencias.ficha_de("Revisar diferenças", self.pdfs[1] if self.pdfs else "",
                                                                          linha))

    def lista(self):
        import checklists
        return checklists.dialogo(self, self.pdfs[1] if self.pdfs else "")

    def comentar(self):
        d = self._diferenca_atual()
        if not d:
            return
        quem = self._quem()
        if quem is None:
            return
        t = simpledialog.askstring(TITULO, "Comentário sobre esta diferença:", parent=self,
                                   initialvalue=self.rev["decisoes"].get(d.id, {}).get("comentario", ""))
        if t is None:
            return
        R.comentar(self.rev, d, t, quem)
        self.mudou = True
        i = self.atual
        self.preencher()
        self.ir(i)

    # ------------------------------------------------------------------ visualização
    def trocar_modo(self):
        for w in (self.va, self.vb, self.vs, self.sy, self.sx):
            w.grid_forget()
        for c in range(3):
            self.vis.columnconfigure(c, weight=0)
        if self.v_modo.get() == "lado":
            self.va.grid(row=0, column=0, sticky="nsew", padx=(0, 2))
            self.vb.grid(row=0, column=1, sticky="nsew")
            self.vis.columnconfigure(0, weight=1)
            self.vis.columnconfigure(1, weight=1)
            self.sy.grid(row=0, column=2, sticky="ns")
            self.esc.state(["disabled"])
        else:
            self.vs.grid(row=0, column=0, sticky="nsew")
            self.vis.columnconfigure(0, weight=1)
            self.sy.grid(row=0, column=1, sticky="ns")
            self.esc.state(["!disabled"])
            self._sobre_mudou()
        self.sx.grid(row=1, column=0, columnspan=2, sticky="ew")
        if self.lista and self.atual >= 0:
            self.after(30, lambda: self.ir(self.atual))

    def _sobre_mudou(self):
        if self.v_modo.get() != "sobre" or not self.res:
            return
        self.vs.doc = _Sobreposto(self, self.docs[0], self.docs[1], self.res.paginas, self.v_transp.get(), self.v_colorir.get())
        self.vs.titulo = "A+B"
        self.vs.marcas = {}
        self.vs.zoom = self.va.zoom
        self.vs.refazer()

    def _visores(self):
        return (self.va, self.vb) if self.v_modo.get() == "lado" else (self.vs,)

    def _rolar_y(self, *a):
        for v in self._visores():
            v.yview(*a)
            v.desenhar_visiveis()

    def _rolar_x(self, *a):
        for v in self._visores():
            v.xview(*a)

    def _barra_y(self, a, b):
        self.sy.set(a, b)

    def _roda(self, e):
        if e.state & 0x4:
            self.zoom(1.1 if e.delta > 0 else 1 / 1.1)
            return "break"
        for v in self._visores():
            v.yview_scroll(int(-e.delta / 40), "units")
            v.desenhar_visiveis()
        return "break"

    def zoom(self, fator):
        z = max(0.4, min(3.0, self.va.zoom * fator))
        for v in (self.va, self.vb, self.vs):
            v.zoom = z
            v.refazer()
        self.lbl_zoom.configure(text=f"{z * 100:.0f}%")
        if self.lista and self.atual >= 0:
            self.ir(self.atual)

    # ------------------------------------------------------------------ outras janelas
    def resumo(self):
        if not self.res:
            return
        j = tk.Toplevel(self)
        j.title("O que mudou, em poucas palavras")
        j.geometry("700x420")
        t = tk.Text(j, wrap="word", font=("Segoe UI", 10), padx=12, pady=10)
        t.pack(fill="both", expand=True)
        t.insert("1.0", "\n".join("• " + f for f in R.resumo_simples(self.res)))
        t.insert("end", "\n\nFeito no próprio computador: nenhum documento foi enviado para a internet.")
        t.configure(state="disabled")
        ttk.Button(j, text="Copiar", command=lambda: (j.clipboard_clear(), j.clipboard_append(t.get("1.0", "end")))).pack(pady=6)
        self.janela_resumo = j

    def salvar(self) -> bool:
        if not self.rev:
            return False
        R.guardar(self.rev)
        self.mudou = False
        self.status.set("Revisão guardada. Para continuar depois: «Revisões salvas…».")
        return True

    def pode_fechar(self) -> bool:
        if self.rev and self.rev.get("id"):
            __import__("em_uso").soltar("revisao:" + self.rev["id"])
        if not self.mudou:
            return True
        r = messagebox.askyesnocancel(TITULO, "Há decisões que ainda não foram guardadas. Guardar a revisão para continuar depois?",
                                      parent=self)
        if r is None:
            return False
        if r:
            self.salvar()
        self.mudou = False
        return True

    def relatorio(self):
        if not self.res:
            return
        c = R.contagem(self.rev, self.res)
        if c["pendente"] and not messagebox.askyesno(TITULO, f"Ainda há {c['pendente']} diferença(s) pendente(s). "
                                                     "Gerar o relatório mesmo assim?", parent=self):
            return
        base = os.path.splitext(os.path.basename(self.rev["b"]))[0]
        destino = filedialog.asksaveasfilename(title="Salvar relatório da revisão", defaultextension=".pdf",
                                               initialdir=os.path.dirname(self.rev["b"]), initialfile=f"{base}_revisao.pdf",
                                               filetypes=[("PDF com selo e páginas marcadas", "*.pdf"), ("Excel", "*.xlsx")])
        if not destino:
            return
        if self._quem() is None:
            return
        self.status.set("Gerando o relatório…")
        try:
            s = R.relatorio(self.rev, self.res, destino)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível gerar o relatório:\n\n{e}", parent=self)
            return
        R.guardar(self.rev)
        self.mudou = False
        try:
            import historico
            historico.registrar("Revisar diferenças", [self.rev["a"], self.rev["b"]],
                                f"{c['aceita']} aceita(s), {c['rejeitada']} rejeitada(s), {c['pendente']} pendente(s)",
                                [destino], c["rejeitada"])
        except Exception:  # noqa: BLE001
            pass
        self.status.set(f"Relatório salvo. Selo {s['codigo']}.")
        if messagebox.askyesno(TITULO, f"Relatório salvo em:\n{destino}\n\nSelo de integridade: {s['codigo']}\n\nAbrir agora?",
                               parent=self):
            os.startfile(destino)  # noqa: S606

    def salvas(self):
        JanelaSalvas(self)

    def editar_areas(self):
        a = self.vA.get().strip().strip('"')
        if not a or not os.path.isfile(a):
            messagebox.showwarning(TITULO, "Escolha primeiro o Original (A): as áreas são marcadas sobre ele.", parent=self)
            return
        try:
            pdf = entradas.como_pdf(a)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, str(e), parent=self)
            return
        self.janela_areas = EditorAreas(self, pdf, "" if self.v_perfil.get() == "(nenhum)" else self.v_perfil.get())

    def conferir_leitura(self):
        if not self.res:
            messagebox.showinfo(TITULO, "Compare primeiro. Depois este botão lista as leituras duvidosas do OCR.", parent=self)
            return
        if not self.sus:
            messagebox.showinfo(TITULO, "Nenhuma leitura duvidosa: os documentos têm texto próprio ou o OCR leu tudo com "
                                        "formato normal.", parent=self)
            return
        self.janela_leitura = ConferirLeitura(self, self.sus)


def _juntar(pedacos):
    """Junta retângulos da mesma linha (moldura única por linha)."""
    out = []
    for pg, r in pedacos:
        if out and out[-1][0] == pg and abs(out[-1][1].y0 - r.y0) < 3:
            out[-1][1].include_rect(r)
        else:
            out.append((pg, pymupdf.Rect(r)))
    return out


class _PaginaSobreposta:
    def __init__(self, dono, ia, ib):
        self.dono, self.ia, self.ib = dono, ia, ib
        ra = dono.a[ia].rect if ia is not None else None
        rb = dono.b[ib].rect if ib is not None else None
        self.rect = pymupdf.Rect(0, 0, max(r.width for r in (ra, rb) if r), max(r.height for r in (ra, rb) if r))

    def get_pixmap(self, matrix, alpha=False):
        e = matrix.a
        w, h = int(self.rect.width * e), int(self.rect.height * e)

        def img(doc, i, cor):
            if i is None:
                return Image.new("RGB", (w, h), "white")
            pix = doc[i].get_pixmap(matrix=matrix, alpha=False)
            im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            if self.dono.colorir:       # A em vermelho, B em azul: o que é igual fica escuro ao misturar
                g = im.convert("L")
                cheio = Image.new("L", g.size, 255)
                im = Image.merge("RGB", (cheio, g, g)) if cor == "a" else Image.merge("RGB", (g, g, cheio))
            fundo = Image.new("RGB", (w, h), "white")
            fundo.paste(im, (0, 0))
            return fundo
        ia, ib = img(self.dono.a, self.ia, "a"), img(self.dono.b, self.ib, "b")
        if self.dono.colorir:
            from PIL import ImageChops
            mistura = ImageChops.multiply(ia, ib)
            out = Image.blend(Image.blend(ia, ib, self.dono.t), mistura, 0.65)
        else:
            out = Image.blend(ia, ib, self.dono.t)
        return _Pix(out)


class _Pix:
    def __init__(self, im):
        self.width, self.height, self.samples = im.width, im.height, im.tobytes()


class _Sobreposto:
    """Imita um documento: cada página é o par (A, B) desenhado um sobre o outro."""

    def __init__(self, pag, a, b, pares, t, colorir):
        self.a, self.b, self.t, self.colorir = a, b, t, colorir
        self.pares = [(p.a, p.b) for p in pares] if pares else [(i if i < a.page_count else None, i if i < b.page_count else None)
                                                                 for i in range(max(a.page_count, b.page_count))]
        self.paginas = [_PaginaSobreposta(self, x, y) for x, y in self.pares]
        self.mapa_b = {y: k for k, (x, y) in enumerate(self.pares) if y is not None}
        self.mapa_a = {x: k for k, (x, y) in enumerate(self.pares) if x is not None}

    def __iter__(self):
        return iter(self.paginas)

    def __getitem__(self, i):
        return self.paginas[i]


class JanelaSalvas(tk.Toplevel):
    def __init__(self, pag: PaginaRevisao):
        super().__init__(pag)
        self.pag = pag
        self.title("Revisões salvas")
        self.geometry("820x360")
        self.transient(pag.winfo_toplevel())
        self.tv = ttk.Treeview(self, columns=("a", "b", "dec", "quando"), show="headings")
        for c, txt, w in (("a", "Original (A)", 220), ("b", "Nova versão (B)", 220), ("dec", "Decididas", 110), ("quando", "Última vez", 130)):
            self.tv.heading(c, text=txt)
            self.tv.column(c, width=w)
        self.tv.pack(fill="both", expand=True, padx=10, pady=10)
        self.revs = R.revisoes()
        for r in self.revs:
            n = sum(1 for x in r["decisoes"].values() if x.get("estado", "pendente") != "pendente")
            self.tv.insert("", "end", iid=r["id"], values=(os.path.basename(r["a"]), os.path.basename(r["b"]), n,
                                                           R._br(r.get("atualizada") or r["criada"])))
        b = ttk.Frame(self)
        b.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(b, text="Continuar esta revisão", style="Grande.TButton", command=self.abrir).pack(side="left")
        ttk.Button(b, text="Apagar", command=self.apagar).pack(side="left", padx=6)
        ttk.Button(b, text="Fechar", command=self.destroy).pack(side="right")
        if not self.revs:
            ttk.Label(self, text="Nenhuma revisão guardada ainda.").pack()

    def _sel(self):
        s = self.tv.selection()
        return next((r for r in self.revs if r["id"] == s[0]), None) if s else None

    def abrir(self):
        r = self._sel()
        if not r:
            return
        self.destroy()
        self.pag.vA.set(r["a"])
        self.pag.vB.set(r["b"])
        self.pag.comparar(rev=r)

    def apagar(self):
        r = self._sel()
        if r and messagebox.askyesno(TITULO, "Apagar esta revisão guardada? As decisões serão perdidas.", parent=self):
            R.apagar(r["id"])
            self.tv.delete(r["id"])


class EditorAreas(tk.Toplevel):
    """Desenhe retângulos sobre a página (cabeçalho, rodapé, data, carimbo) e salve como perfil."""

    def __init__(self, pag: PaginaRevisao, pdf: str, perfil: str):
        super().__init__(pag)
        self.pag = pag
        self.title("Áreas ignoradas")
        self.transient(pag.winfo_toplevel())
        self.doc = pymupdf.open(pdf)
        self.n = 0
        self.areas: list[dict] = []
        self.v_nome = tk.StringVar(value=perfil)
        self.v_so = tk.BooleanVar(value=False)
        t = ttk.Frame(self, padding=8)
        t.pack(fill="x")
        ttk.Label(t, text="Perfil (ex.: nome do fornecedor):").pack(side="left")
        cb = ttk.Combobox(t, textvariable=self.v_nome, values=[p["nome"] for p in R.perfis()], width=26)
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.carregar())
        ttk.Button(t, text="◀", width=3, command=lambda: self.pagina(-1)).pack(side="left", padx=(12, 0))
        self.lbl = ttk.Label(t, text="", width=12, anchor="center")
        self.lbl.pack(side="left")
        ttk.Button(t, text="▶", width=3, command=lambda: self.pagina(1)).pack(side="left")
        ttk.Checkbutton(t, text="Nova área só nesta página", variable=self.v_so).pack(side="left", padx=12)
        ttk.Label(self, text="Arraste o mouse sobre o que deve ser ignorado (cabeçalho, data de emissão, carimbo…). "
                             "Botão direito numa área apaga.", foreground="#475569", padding=(8, 0)).pack(fill="x")
        self.cv = tk.Canvas(self, bg="#94a3b8", highlightthickness=0)
        self.cv.pack(fill="both", expand=True, padx=8, pady=6)
        self.cv.bind("<ButtonPress-1>", self._ini)
        self.cv.bind("<B1-Motion>", self._mov)
        self.cv.bind("<ButtonRelease-1>", self._fim)
        self.cv.bind("<Button-3>", self._apagar)
        b = ttk.Frame(self, padding=8)
        b.pack(fill="x")
        ttk.Button(b, text="Salvar perfil", style="Grande.TButton", command=self.salvar).pack(side="left")
        ttk.Button(b, text="Apagar perfil", command=self.apagar_perfil).pack(side="left", padx=6)
        ttk.Button(b, text="Limpar áreas", command=lambda: (self.areas.clear(), self.desenhar())).pack(side="left")
        ttk.Button(b, text="Fechar", command=self.fechar).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.geometry("760x900")
        self.carregar()

    def carregar(self):
        p = R.perfil(self.v_nome.get())
        self.areas = [dict(a) for a in (p or {}).get("areas", [])]
        self.after(60, self.desenhar)

    def pagina(self, passo):
        self.n = max(0, min(self.doc.page_count - 1, self.n + passo))
        self.desenhar()

    def desenhar(self):
        self.update_idletasks()
        pg = self.doc[self.n]
        disp_w, disp_h = max(self.cv.winfo_width(), 300), max(self.cv.winfo_height(), 300)
        e = min(disp_w / pg.rect.width, disp_h / pg.rect.height) * 0.98
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(e, e), alpha=False)
        self.foto = ImageTk.PhotoImage(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
        self.cv.delete("all")
        self.ox, self.oy, self.w, self.h = 4, 4, pix.width, pix.height
        self.cv.create_image(self.ox, self.oy, image=self.foto, anchor="nw")
        for i, a in enumerate(self.areas):
            if a.get("pagina") not in (None, self.n + 1):
                continue
            self.cv.create_rectangle(self.ox + a["x0"] * self.w, self.oy + a["y0"] * self.h, self.ox + a["x1"] * self.w,
                                     self.oy + a["y1"] * self.h, outline="#dc2626", width=2, fill="#dc2626", stipple="gray25",
                                     tags=(f"a{i}",))
            self.cv.create_text(self.ox + a["x0"] * self.w + 4, self.oy + a["y0"] * self.h + 2, anchor="nw", fill="#7f1d1d",
                                text=("só pág. %d" % a["pagina"]) if a.get("pagina") else "todas as páginas", font=("Segoe UI", 8, "bold"))
        self.lbl.configure(text=f"pág. {self.n + 1} de {self.doc.page_count}")

    def _rel(self, x, y):
        return (min(max((x - self.ox) / self.w, 0), 1), min(max((y - self.oy) / self.h, 0), 1))

    def _ini(self, e):
        self.p0 = (e.x, e.y)
        self.cv.delete("novo")

    def _mov(self, e):
        self.cv.delete("novo")
        self.cv.create_rectangle(*self.p0, e.x, e.y, outline="#2563eb", width=2, dash=(4, 2), tags=("novo",))

    def _fim(self, e):
        self.cv.delete("novo")
        (x0, y0), (x1, y1) = self._rel(*self.p0), self._rel(e.x, e.y)
        if abs(x1 - x0) < 0.01 or abs(y1 - y0) < 0.005:
            return
        self.areas.append({"pagina": self.n + 1 if self.v_so.get() else None, "x0": min(x0, x1), "y0": min(y0, y1),
                           "x1": max(x0, x1), "y1": max(y0, y1)})
        self.desenhar()

    def _apagar(self, e):
        x, y = self._rel(e.x, e.y)
        for i in range(len(self.areas) - 1, -1, -1):
            a = self.areas[i]
            if a.get("pagina") in (None, self.n + 1) and a["x0"] <= x <= a["x1"] and a["y0"] <= y <= a["y1"]:
                del self.areas[i]
                self.desenhar()
                return

    def salvar(self):
        try:
            p = R.salvar_perfil(self.v_nome.get(), self.areas)
        except R.ErroRevisao as e:
            messagebox.showwarning(TITULO, str(e), parent=self)
            return
        self.pag.v_perfil.set(p["nome"])
        self.pag.status.set(f"Perfil «{p['nome']}» salvo com {len(p['areas'])} área(s). Clique em «Comparar».")
        self.fechar()

    def apagar_perfil(self):
        nome = self.v_nome.get()
        if R.perfil(nome) and messagebox.askyesno(TITULO, f"Apagar o perfil «{nome}»?", parent=self):
            R.apagar_perfil(R.perfil(nome)["nome"])
            if self.pag.v_perfil.get() == nome:
                self.pag.v_perfil.set("(nenhum)")
            self.v_nome.set("")
            self.areas.clear()
            self.desenhar()

    def fechar(self):
        self.doc.close()
        self.destroy()


class ConferirLeitura(tk.Toplevel):
    """Leituras duvidosas do OCR: mostra o pedaço da imagem e deixa corrigir o texto antes de comparar."""

    def __init__(self, pag: PaginaRevisao, sus):
        super().__init__(pag)
        self.pag = pag
        self.title("Conferir leitura (OCR)")
        self.transient(pag.winfo_toplevel())
        self.geometry("640x520")
        ttk.Label(self, text="O OCR pode confundir 0 com O, 1 com l, 5 com S. Confira cada trecho e corrija o texto se "
                             "precisar; depois clique em «Usar correções e comparar de novo».", wraplength=600,
                  padding=10).pack(fill="x")
        corpo = ttk.Frame(self)
        corpo.pack(fill="both", expand=True, padx=10)
        cv = tk.Canvas(corpo, highlightthickness=0)
        sb = ttk.Scrollbar(corpo, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        dentro = ttk.Frame(cv)
        cv.create_window(0, 0, window=dentro, anchor="nw")
        dentro.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        self.vars = []
        self.fotos = []
        for lin, (lado, p) in enumerate(sus[:200]):
            doc = pag.docs[0 if lado == "a" else 1]
            r = pymupdf.Rect(p.rect) + (-30, -6, 30, 6)
            pix = doc[p.pagina].get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=r & doc[p.pagina].rect, alpha=False)
            foto = ImageTk.PhotoImage(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
            self.fotos.append(foto)
            ttk.Label(dentro, text=f"{'A' if lado == 'a' else 'B'} pág. {p.pagina + 1}").grid(row=lin, column=0, sticky="w", padx=4)
            tk.Label(dentro, image=foto, relief="solid", bd=1).grid(row=lin, column=1, sticky="w", padx=4, pady=3)
            k = R.chave_palavra(lado, p)
            v = tk.StringVar(value=pag.correcoes.get(k, p.texto))
            ttk.Entry(dentro, textvariable=v, width=16).grid(row=lin, column=2, padx=4)
            self.vars.append((k, p.texto, v))
        b = ttk.Frame(self, padding=10)
        b.pack(fill="x")
        ttk.Button(b, text="Usar correções e comparar de novo", style="Grande.TButton", command=self.usar).pack(side="left")
        ttk.Button(b, text="Fechar", command=self.destroy).pack(side="right")

    def usar(self):
        for k, original, v in self.vars:
            novo = v.get().strip()
            if novo and novo != original:
                self.pag.correcoes[k] = novo
            else:
                self.pag.correcoes.pop(k, None)
        self.destroy()
        self.pag.comparar()
