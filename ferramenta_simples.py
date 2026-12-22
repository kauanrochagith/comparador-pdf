"""Tela padrão das funções por setor: preencher → clicar → ver o resultado colorido → exportar (Excel ou PDF).

Cada função é descrita por uma Ferr (campos + função que calcula). O texto de ajuda de cada campo fica no próprio
campo, então a dica do mouse e o botão «Como usar» sempre explicam todas as partes.

A função recebe um dict com os valores e devolve um Resultado; nada de interface aqui dentro, o que permite usar a
mesma função na linha de comando e nos testes.
"""
from __future__ import annotations

import datetime as dt
import os
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox, ttk

T_TUDO = [("PDF, Word, Excel, CSV ou XML", "*.pdf *.docx *.xlsx *.xlsm *.csv *.xml"), ("PDF", "*.pdf"),
          ("Excel e CSV", "*.xlsx *.xlsm *.csv"), ("XML", "*.xml")]
T_PLAN = [("Planilha (Excel, CSV ou PDF com tabela)", "*.xlsx *.xlsm *.csv *.pdf")]
T_XML = [("XML da nota", "*.xml")]
T_PDF = [("Arquivos PDF", "*.pdf")]

CORES = {"erro": "#fad4d4", "aviso": "#fff2a8", "ok": "#d6f5dc", "info": "#dbeafe", "total": "#e2e8f0"}


class ErroFuncao(ValueError):
    """Erro com mensagem pronta para o usuário."""


@dataclass
class C:
    """Campo da tela. tipo: arquivo, arquivos, pasta, texto, senha, numero, escolha, marcar, memo."""
    tipo: str
    chave: str
    rotulo: str
    ajuda: str = ""
    padrao: object = None
    tipos: list | None = None
    opcoes: list | None = None
    obrigatorio: bool = False
    largura: int = 30
    minimo: float = 0
    maximo: float = 999999
    passo: float = 1
    altura: int = 5


@dataclass
class Aba:
    nome: str
    colunas: list[str]
    linhas: list[list]                       # valores nativos (float, date, str…)
    cores: list[str | None] = field(default_factory=list)      # "erro", "aviso", "ok", "info", "total"
    larguras: dict[int, int] = field(default_factory=dict)
    pct: tuple = ()                          # índices de colunas em fração mostradas como %
    inteiros: tuple = ()                     # colunas numéricas sem casas decimais

    def add(self, valores: list, cor: str | None = None) -> None:
        self.cores += [None] * (len(self.linhas) - len(self.cores))
        self.linhas.append(list(valores))
        self.cores.append(cor)


@dataclass
class Resultado:
    resumo: str
    abas: list[Aba] = field(default_factory=list)
    arquivos: list[str] = field(default_factory=list)          # já gravados pela função
    grafico: tuple | None = None                                # (tipo, categorias, series, titulo)
    problemas: int | None = None


@dataclass
class Ferr:
    chave: str
    para: str
    passos: list[str]
    botao: str
    campos: list[C]
    func: object
    dicas: list[str] = field(default_factory=list)
    nome_saida: str = "resultado"
    historico: str = ""                      # nome no histórico ("" = não registra)
    partes: dict[str, str] = field(default_factory=dict)
    acoes: list[tuple] = field(default_factory=list)           # [(rótulo, func(pagina), ajuda)]
    agendar: bool = True                     # mostra «Agendar…»


# ------------------------------------------------------------------ texto
def br(v, casas: int = 2) -> str:
    if v is None or v == "":
        return ""
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def mostrar(v, pct: bool = False, inteiro: bool = False) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "sim" if v else "não"
    if isinstance(v, dt.datetime):
        return v.strftime("%d/%m/%Y %H:%M")
    if isinstance(v, dt.date):
        return v.strftime("%d/%m/%Y")
    if pct and isinstance(v, (int, float)):
        return br(v * 100, 1) + "%"
    if isinstance(v, float):
        return br(v, 0 if inteiro else 2) if not inteiro or abs(v - round(v)) < 1e-9 else br(v, 3)
    return str(v)


def numero(t, rot: str = "valor") -> float:
    """Número em formato brasileiro (1.234,56) ou simples (12.5)."""
    if isinstance(t, (int, float)):
        return float(t)
    s = str(t or "").replace("R$", "").replace("%", "").replace(" ", "").replace("\u00a0", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") == 1 and len(s.rsplit(".", 1)[1]) == 3 and s.rsplit(".", 1)[0].lstrip("-") not in ("", "0"):
        s = s.replace(".", "")            # 1.500 = mil e quinhentos
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        raise ErroFuncao(f"«{t}» não é um número válido em {rot}. Exemplo: 1.234,56") from None


def data(t, rot: str = "data") -> dt.date:
    if isinstance(t, dt.datetime):
        return t.date()
    if isinstance(t, dt.date):
        return t
    s = str(t or "").strip()
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(s[:10], f).date()
        except ValueError:
            continue
    if len(s) == 5 and s[2] == "/":
        try:
            return dt.datetime.strptime(f"{s}/{dt.date.today().year}", "%d/%m/%Y").date()
        except ValueError:
            pass
    raise ErroFuncao(f"«{t}» não é uma data válida em {rot}. Use dia/mês/ano, por exemplo 25/12/2026.")


# ------------------------------------------------------------------ exportação
def para_excel(r: Resultado, destino: str, titulo: str = "") -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    usados = set()
    for a in r.abas:
        nome = "".join(c for c in a.nome if c not in "[]:*?/\\")[:28] or "Resultado"
        while nome.lower() in usados:
            nome += "_"
        usados.add(nome.lower())
        ws = wb.create_sheet(nome)
        ws.append(a.colunas)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
            c.alignment = Alignment(wrap_text=True, vertical="center")
        larg = [len(str(c)) for c in a.colunas]
        for i, l in enumerate(a.linhas):
            ws.append(["" if v is None else v for v in l])
            lin = ws.max_row
            cor = a.cores[i] if i < len(a.cores) else None
            for j, v in enumerate(l):
                cel = ws.cell(lin, j + 1)
                if isinstance(v, str) and v[:1] in "=+-@":
                    cel.value, cel.data_type = v, "s"       # texto do documento nunca vira fórmula
                if j in a.pct and isinstance(v, (int, float)):
                    cel.number_format = "0.0%"
                elif isinstance(v, float):
                    cel.number_format = "#,##0.###" if j in a.inteiros else "#,##0.00"
                elif isinstance(v, dt.datetime):
                    cel.number_format = "dd/mm/yyyy hh:mm"
                elif isinstance(v, dt.date):
                    cel.number_format = "dd/mm/yyyy"
                if cor:
                    cel.fill = PatternFill("solid", fgColor=CORES[cor].lstrip("#").upper())
                    if cor == "total":
                        cel.font = Font(bold=True)
                if j < len(larg):
                    larg[j] = max(larg[j], min(len(mostrar(v, j in a.pct)), 60))
        for j, w in enumerate(larg, 1):
            ws.column_dimensions[get_column_letter(j)].width = w + 3
        ws.freeze_panes = "A2"
        if a.linhas:
            ws.auto_filter.ref = ws.dimensions
    if r.grafico and wb.worksheets:
        import io

        import graficos
        from openpyxl.drawing.image import Image as XI
        im = graficos.desenhar(*r.grafico, tamanho=(900, 460))
        b = io.BytesIO()
        im.save(b, "PNG")
        b.seek(0)
        wb.create_sheet("Gráfico").add_image(XI(b), "A1")
    ws = wb.create_sheet("Resumo")
    for l in [titulo] * bool(titulo) + r.resumo.splitlines() + [f"Gerado em {dt.datetime.now():%d/%m/%Y %H:%M}"]:
        ws.append([l])
        ws.cell(ws.max_row, 1).data_type = "s"
    ws.column_dimensions["A"].width = 110
    if titulo:
        ws["A1"].font = Font(bold=True, size=13)
    wb.save(destino)
    return r.resumo


def para_pdf(r: Resultado, destino: str, titulo: str) -> str:
    import relatorio
    secoes = []
    for a in r.abas:
        linhas = []
        for i, l in enumerate(a.linhas):
            cor = a.cores[i] if i < len(a.cores) else None
            linhas.append(relatorio.LinhaOut([mostrar(v, j in a.pct, j in a.inteiros) for j, v in enumerate(l)],
                                             CORES[cor].lstrip("#") if cor else None))
        secoes.append(relatorio.Secao(a.nome, a.colunas, linhas))
    relatorio.gerar_pdf(destino, titulo, r.resumo.splitlines() + [f"Gerado em {dt.datetime.now():%d/%m/%Y %H:%M}"],
                        secoes)
    return r.resumo


# ------------------------------------------------------------------ ajuda a partir da própria descrição
def ajuda(ferrs: list[Ferr]) -> str:
    out = []
    for f in ferrs:
        out += [f"@{f.chave}", f"P: {f.para}"]
        out += [f"{i}. {p}" for i, p in enumerate(f.passos, 1)]
        out += [f"D: {d}" for d in f.dicas]
        out += [f"- {c.rotulo.rstrip(':').replace(':', ' ')}: {c.ajuda}" for c in f.campos if c.ajuda]
        out += [f"- {k}: {v}" for k, v in f.partes.items()]
        out += [f"- {a[0]}: {a[2]}" for a in f.acoes if len(a) > 2]
        out += [f"- {f.botao}: Executa a função com o que foi preenchido. O resultado aparece na tabela, nesta tela.",
                "- Exportar Excel: Salva o resultado em planilha, com as mesmas cores, filtros e uma aba de resumo.",
                "- Exportar PDF: Salva o resultado em PDF, pronto para imprimir ou enviar."]
        if f.agendar:
            out.append("- Agendar: Faz o Windows repetir esta função sozinho, no horário que você escolher.")
        out.append("")
    return "\n".join(out)


# ------------------------------------------------------------------ tela
def tela(f: Ferr):
    """Fábrica da página (usada em recursos.PAGINAS como «modulo:nome»)."""
    def criar(pai, status):
        return Pagina(pai, status, f)
    criar.ferr = f
    return criar


def arvore(pai, colunas: list[str], larguras=None, altura: int = 8) -> ttk.Treeview:
    fr = ttk.Frame(pai)
    fr.pack(fill="both", expand=True)
    tv = ttk.Treeview(fr, columns=[str(i) for i in range(len(colunas))], show="headings", height=altura)
    sy = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
    sx = ttk.Scrollbar(fr, orient="horizontal", command=tv.xview)
    tv.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
    sy.pack(side="right", fill="y")
    sx.pack(side="bottom", fill="x")
    tv.pack(side="left", fill="both", expand=True)
    for i, c in enumerate(colunas):
        tv.heading(str(i), text=c)
        tv.column(str(i), width=(larguras or {}).get(i, 110), minwidth=40, stretch=False)
    for n, cor in CORES.items():
        tv.tag_configure(n, background=cor)
    return tv


def encher(tv: ttk.Treeview, aba: Aba, limite: int = 3000) -> None:
    from tkinter import font as tkfont
    fn = tkfont.nametofont("TkDefaultFont")
    tv.delete(*tv.get_children())
    larg = [fn.measure(str(c)) + 22 for c in aba.colunas]
    num = [True] * len(aba.colunas)
    for i, l in enumerate(aba.linhas[:limite]):
        txt = [mostrar(v, j in aba.pct, j in aba.inteiros) for j, v in enumerate(l)]
        if i < 300:
            for j, t in enumerate(txt[:len(larg)]):
                larg[j] = max(larg[j], min(fn.measure(t) + 18, 420))
                if t and not isinstance(l[j], (int, float)):
                    num[j] = False
        cor = aba.cores[i] if i < len(aba.cores) else None
        tv.insert("", "end", iid=str(i), values=txt, tags=(cor,) if cor else ())
    for j, w in enumerate(larg):
        tv.column(str(j), width=aba.larguras.get(j, w), anchor="e" if num[j] and aba.linhas else "w")


class Pagina(ttk.Frame):
    """Subclasse tardia de PaginaBase (montada em __new__ para não importar a interface na linha de comando)."""

    def __new__(cls, pai, status, f: Ferr):
        return _classe()(pai, status, f)


_cls = None


def _classe():
    global _cls
    if _cls is not None:
        return _cls
    import dois_arquivos
    from ui_desktop import Dica
    from ui_ferramentas import TITULO, ListaArquivos, PaginaBase

    class PaginaFerramenta(PaginaBase):
        def __init__(self, pai, status, f: Ferr):
            super().__init__(pai, status, f.para, f.botao)
            self.f = f
            self.res: Resultado | None = None
            self.vars: dict[str, object] = {}
            self.listas: dict[str, object] = {}
            self.widgets: dict[str, tk.Widget] = {}
            topo = ttk.Frame(self.corpo)
            topo.pack(fill="x")
            topo.columnconfigure(1, weight=1)
            lin = 0
            pequenos = None
            for c in f.campos:
                if c.tipo in ("arquivo", "pasta", "arquivos", "memo"):
                    pequenos = None
                    ttk.Label(topo, text=c.rotulo).grid(row=lin, column=0, sticky="nw" if c.tipo in (
                        "arquivos", "memo") else "w", pady=3, padx=(0, 8))
                    w = getattr(self, "_c_" + c.tipo)(topo, c, ListaArquivos)
                    w.grid(row=lin, column=1, sticky="ew", pady=3)
                    self._rot_dica(Dica, w, c)
                    lin += 1
                    continue
                if pequenos is None or pequenos[1] >= 3 or c.tipo == "marcar" or c.largura > 45:
                    fr = ttk.Frame(topo)
                    fr.grid(row=lin, column=0, columnspan=2, sticky="w", pady=2)
                    lin += 1
                    pequenos = [fr, 0]
                w = self._c_pequeno(pequenos[0], c)
                self._rot_dica(Dica, w, c)
                pequenos[1] += 1
                if c.tipo == "marcar" or c.largura > 45:
                    pequenos = None
            bt = self.btn.master
            self.b_xlsx = ttk.Button(bt, text="Exportar Excel…", command=lambda: self.exportar(".xlsx"), state="disabled")
            self.b_pdf = ttk.Button(bt, text="Exportar PDF…", command=lambda: self.exportar(".pdf"), state="disabled")
            self.b_xlsx.pack(side="left", padx=(10, 4))
            self.b_pdf.pack(side="left")
            for a in f.acoes:
                b = ttk.Button(bt, text=a[0], command=lambda a=a: a[1](self))
                b.pack(side="left", padx=(8, 0))
                if len(a) > 2:
                    Dica(b, a[2])
            if f.historico and f.chave != "indicadores":
                b = ttk.Button(bt, text="Divergência…", command=lambda: __import__("divergencias").registrar_de_ferramenta(self))
                b.pack(side="left", padx=(8, 0))
                Dica(b, "Anotar um problema encontrado para acompanhar até resolver (responsável, prazo, contestação)")
                b = ttk.Button(bt, text="☑ Lista…", command=lambda: __import__("checklists").dialogo(self, next(
                    (self.vars[c.chave].get() for c in f.campos if c.tipo == "arquivo"), "")))
                b.pack(side="left", padx=(8, 0))
                Dica(b, "Lista de verificação: marque o que foi conferido neste tipo de documento")
            if f.agendar:
                b = ttk.Button(bt, text="Pôr na fila", command=lambda: __import__("fila").por_na_fila(self))
                b.pack(side="left", padx=(8, 0))
                Dica(b, "Rodar depois, uma de cada vez, enquanto você faz outra coisa (veja em «Fila de processamento»)")
                b = ttk.Button(bt, text="Agendar…", command=lambda: __import__("agendamentos").dialogo(self))
                b.pack(side="left", padx=(8, 0))
                Dica(b, "Fazer isto sozinho, no dia e na hora que você escolher")
            self.lbl = tk.Label(self.corpo, text="", font=("Segoe UI", 10, "bold"), fg="#1e3a5f", justify="left",
                                anchor="w", wraplength=1080)
            self.lbl.pack(fill="x", pady=(6, 2))
            self.nb = ttk.Notebook(self.corpo)
            self.vazio = tk.Label(self.corpo, text="O resultado aparece aqui.\n\nPreencha acima e clique em «"
                                  + f.botao + "». Dúvida em algum campo? Pare o mouse em cima dele ou clique em "
                                  "«? Como usar».", fg="#94a3b8", font=("Segoe UI", 11), justify="center",
                                  wraplength=640)
            self.vazio.pack(expand=True)

        @staticmethod
        def _rot_dica(Dica, w, c):
            if c.ajuda:
                Dica(w, c.ajuda)
                for x in w.winfo_children():
                    Dica(x, c.ajuda)

        # --- campos
        def _c_arquivo(self, pai, c, _l):
            fr = ttk.Frame(pai)
            v = self.vars[c.chave] = tk.StringVar(value=c.padrao or "")
            ttk.Entry(fr, textvariable=v).pack(side="left", fill="x", expand=True)
            ttk.Button(fr, text="Procurar…", command=lambda: v.set(
                filedialog.askopenfilename(title=c.rotulo, filetypes=c.tipos or T_TUDO) or v.get())).pack(
                side="left", padx=4)
            return fr

        def _c_pasta(self, pai, c, _l):
            fr = ttk.Frame(pai)
            v = self.vars[c.chave] = tk.StringVar(value=c.padrao or "")
            ttk.Entry(fr, textvariable=v).pack(side="left", fill="x", expand=True)
            ttk.Button(fr, text="Pasta…", command=lambda: v.set(
                filedialog.askdirectory(title=c.rotulo) or v.get())).pack(side="left", padx=4)
            return fr

        def _c_arquivos(self, pai, c, ListaArquivos):
            w = ListaArquivos(pai, c.tipos or T_TUDO, altura=c.altura)
            bt = w.winfo_children()[-1]
            ttk.Button(bt, text="Uma pasta…", width=13, command=lambda: self._pasta_toda(w, c)).pack(pady=2)
            nomes = {"Adicionar…", "Remover", "Limpar", "Uma pasta…"}       # ordem não importa nestas funções
            for b in bt.winfo_children():
                if b.cget("text") not in nomes:
                    b.destroy()
            self.listas[c.chave] = w
            if not hasattr(self, "lista"):
                self.lista = w
            return w

        def _pasta_toda(self, w, c):
            p = filedialog.askdirectory(title="Escolher a pasta")
            if not p:
                return
            exts = tuple(e.strip("*") for _, g in (c.tipos or T_TUDO)[:1] for e in g.split())
            novos = [os.path.join(r, n) for r, _, ns in os.walk(p) for n in sorted(ns) if n.lower().endswith(exts)]
            w.caminhos += [n for n in novos if n not in w.caminhos]
            w._redesenhar()
            self.status.set(f"{len(novos)} arquivo(s) encontrados na pasta.")

        def _c_memo(self, pai, c, _l):
            t = tk.Text(pai, height=c.altura, font=("Segoe UI", 10), wrap="word", relief="solid", bd=1, undo=True)
            if c.padrao:
                t.insert("1.0", c.padrao)
            self.vars[c.chave] = t
            return t

        def _c_pequeno(self, pai, c):
            fr = ttk.Frame(pai)
            fr.pack(side="left", padx=(0, 18))
            if c.tipo == "marcar":
                v = self.vars[c.chave] = tk.BooleanVar(value=bool(c.padrao))
                w = ttk.Checkbutton(fr, text=c.rotulo, variable=v)
                w.pack(side="left")
                self.widgets[c.chave] = w
                return fr
            ttk.Label(fr, text=c.rotulo).pack(side="left", padx=(0, 6))
            v = self.vars[c.chave] = tk.StringVar(value="" if c.padrao is None else str(c.padrao))
            if c.tipo == "escolha":
                w = ttk.Combobox(fr, textvariable=v, values=c.opcoes or [], state="readonly", width=c.largura)
            elif c.tipo == "numero":
                w = ttk.Spinbox(fr, textvariable=v, from_=c.minimo, to=c.maximo, increment=c.passo, width=9)
            else:
                w = ttk.Entry(fr, textvariable=v, width=c.largura, show="•" if c.tipo == "senha" else "")
                w.bind("<Return>", lambda _e: self._acionar())
            w.pack(side="left")
            self.widgets[c.chave] = w
            return fr

        # --- execução
        def valores(self) -> dict:
            out = {}
            for c in self.f.campos:
                if c.tipo == "arquivos":
                    v = list(self.listas[c.chave].caminhos)
                elif c.tipo == "memo":
                    v = self.vars[c.chave].get("1.0", "end").strip()
                else:
                    v = self.vars[c.chave].get()
                    if isinstance(v, str):
                        v = v.strip().strip('"') if c.tipo != "senha" else v
                rot = c.rotulo.rstrip(":")
                if c.obrigatorio and not v:
                    raise ErroFuncao(f"Preencha «{rot}».")
                if c.tipo == "arquivo" and v and not os.path.isfile(v):
                    raise ErroFuncao(f"O arquivo de «{rot}» não existe:\n{v}")
                if c.tipo == "pasta" and v and not os.path.isdir(v):
                    raise ErroFuncao(f"A pasta de «{rot}» não existe:\n{v}")
                if c.tipo == "numero":
                    v = numero(v or 0, rot)
                out[c.chave] = v
            return out

        def precarregar(self, caminho: str) -> None:
            if hasattr(self, "lista"):
                self.lista.caminhos.append(caminho)
                self.lista._redesenhar()
                return
            c = next((c for c in self.f.campos if c.tipo == "arquivo"), None)
            if c:
                self.vars[c.chave].set(caminho)

        def _acionar(self):
            try:
                v = self.valores()
            except ErroFuncao as e:
                messagebox.showwarning(TITULO, str(e))
                return
            self.rodar("Trabalhando…", lambda: self.f.func(v), self.mostrar)

        def mostrar(self, r: Resultado) -> None:
            self.res = r
            self.vazio.pack_forget()
            for t in self.nb.tabs():
                self.nb.forget(t)
            for w in self.nb.winfo_children():
                w.destroy()
            self.lbl.configure(text=r.resumo)
            self.nb.pack(fill="both", expand=True)
            self.tvs = []
            for a in r.abas:
                fr = ttk.Frame(self.nb)
                tv = arvore(fr, a.colunas)
                encher(tv, a)
                tv.bind("<Double-1>", lambda e, a=a, tv=tv: self._detalhe(a, tv))
                self.tvs.append(tv)
                self.nb.add(fr, text=f"{a.nome} ({len(a.linhas)})")
            if r.grafico:
                fr = ttk.Frame(self.nb)
                self.nb.add(fr, text="Gráfico")
                cv = tk.Label(fr, bg="#ffffff")
                cv.pack(fill="both", expand=True)
                fr.bind("<Configure>", lambda e: self._grafico(cv, e.width, e.height))
            est = "normal" if r.abas else "disabled"
            self.b_xlsx.configure(state=est)
            self.b_pdf.configure(state=est)
            self.status.set(r.resumo.splitlines()[0] if r.resumo else "Pronto.")
            if self.f.historico:
                import historico
                arqs = [x for c in self.f.campos if c.tipo == "arquivos" for x in self.listas[c.chave].caminhos]
                arqs += [self.vars[c.chave].get() for c in self.f.campos
                         if c.tipo == "arquivo" and self.vars[c.chave].get()]
                historico.registrar(self.f.historico, arqs, r.resumo.splitlines()[0], r.arquivos, r.problemas)
            if r.arquivos:
                self._gravados(r)

        def _gravados(self, r):
            pasta = os.path.dirname(os.path.abspath(r.arquivos[0]))
            if messagebox.askyesno(TITULO, f"{r.resumo}\n\nSalvo em:\n{pasta}\n\nAbrir a pasta agora?"):
                os.startfile(pasta)  # noqa: S606

        def _grafico(self, rot, w, h):
            if w < 60 or h < 60 or not self.res or not self.res.grafico:
                return
            import graficos
            from PIL import ImageTk
            im = graficos.desenhar(*self.res.grafico, tamanho=(min(w, 1100), min(h, 520)))
            rot.foto = ImageTk.PhotoImage(im)
            rot.configure(image=rot.foto)

        def _detalhe(self, aba, tv):
            s = tv.selection()
            if not s:
                return
            l = aba.linhas[int(s[0])]
            txt = "\n\n".join(f"{c}:\n{mostrar(v, j in aba.pct, j in aba.inteiros)}"
                              for j, (c, v) in enumerate(zip(aba.colunas, l)) if mostrar(v))
            messagebox.showinfo(aba.nome, txt)

        def exportar(self, ext: str) -> None:
            if not self.res:
                return
            from ui_inicio import TITULOS
            d = filedialog.asksaveasfilename(
                title="Salvar resultado", defaultextension=ext, initialfile=self.f.nome_saida + ext,
                filetypes=[("Excel", "*.xlsx") if ext == ".xlsx" else ("PDF", "*.pdf")])
            if not d:
                return
            tit = TITULOS.get(self.f.chave, self.f.chave)
            r = self.res
            self.rodar("Salvando…", lambda: dois_arquivos.gravar(
                lambda x: (para_excel if ext == ".xlsx" else para_pdf)(r, x, tit), d),
                lambda x: (self.status.set(f"Arquivo salvo em: {x[0]}"),
                           dois_arquivos.arquivo_pronto(d, x[0], "Pronto!")))

    _cls = PaginaFerramenta
    return _cls
