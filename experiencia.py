"""Facilidades de uso: assistente da primeira vez (por setor), arrastar arquivos para a janela, tamanho do texto e alto
contraste, tutorial com documentos de exemplo, reportar problema (sem dados dos documentos) e escolher os módulos visíveis."""
from __future__ import annotations

import datetime as dt
import os
import platform
import re
import sys
import traceback

import config

TITULO = "GoDocs"

# ================================================================== 50. assistente por setor
SETORES = {
    "Compras": ["tres_vias", "cotacoes", "reajustes", "tabelas_celulas", "duplicadas", "conferir_pagamentos", "fornecedores", "divergencias"],
    "Financeiro": ["vencimentos", "conferir_pagamentos", "conciliacao", "boletos", "cnab", "fluxo_previsto", "dossie", "cartao"],
    "Fiscal e contábil": ["impostos", "fiscais_excel", "sped", "retencoes", "guias", "pacote_contador", "classificar_docs", "separar_notas"],
    "Jurídico e contratos": ["revisar", "contratos", "tres_versoes", "modelo_varios", "linha_tempo", "verificar_selo", "limpar_envio",
                             "assinar_digital"],
    "RH e administrativo": ["folha_ponto", "holerites", "assinar_lote", "aprovacoes", "contratos_vig", "protocolo", "lgpd", "ocultar"],
    "Vendas e marketing": ["clientes", "analise_vendas", "formar_preco", "mala_direta", "criar_qr", "editor_texto", "apresentacao",
                           "conteudo"],
    "Gestão e diretoria": ["indicadores", "painel", "relatorio_mensal", "divergencias", "aprovacoes", "centro_custo", "usuarios",
                           "copia_seguranca"],
    "Uso geral": ["revisar", "comparar", "leitor_pdf", "juntar", "comprimir", "ocr", "editor_texto", "planilha"],
}


def aplicar_setor(setor: str) -> list[str]:
    """Põe na área de trabalho os ícones das funções mais usadas no setor. Devolve as chaves colocadas."""
    import espaco
    import ui_desktop
    from ui_inicio import TITULOS
    postos = []
    for k in SETORES.get(setor, []):
        if k in TITULOS:
            espaco.adicionar_icone("funcao", k, TITULOS[k], ui_desktop.LINHAS)
            postos.append(k)
    config.gravar(setor=setor, assistente_feito=True)
    return postos


def precisa_assistente() -> bool:
    return not config.ler().get("assistente_feito") and not os.environ.get("GODOCS_SEM_ASSISTENTE")


def assistente(app):
    import tkinter as tk
    from tkinter import ttk
    j = tk.Toplevel(app)
    j.title("Bem-vindo ao GoDocs")
    j.transient(app)
    j.resizable(False, False)
    f = ttk.Frame(j, padding=22)
    f.pack()
    tk.Label(f, text="Bem-vindo ao GoDocs! 👋", font=("Segoe UI", 16, "bold")).pack(anchor="w")
    tk.Label(f, text="Duas perguntas rápidas para deixar o app com a sua cara. Dá para mudar tudo depois.", fg="#475569").pack(
        anchor="w", pady=(2, 12))
    tk.Label(f, text="1. Em qual área você trabalha?", font=("Segoe UI", 11, "bold")).pack(anchor="w")
    v_setor = tk.StringVar(value="Uso geral")
    g = ttk.Frame(f)
    g.pack(anchor="w", pady=(4, 10))
    for i, s in enumerate(SETORES):
        ttk.Radiobutton(g, text=s, value=s, variable=v_setor).grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 30), pady=2)
    tk.Label(f, text="2. Tamanho do texto", font=("Segoe UI", 11, "bold")).pack(anchor="w")
    v_tam = tk.StringVar(value="Normal")
    g2 = ttk.Frame(f)
    g2.pack(anchor="w", pady=(4, 10))
    for t in TAMANHOS:
        ttk.Radiobutton(g2, text=t, value=t, variable=v_tam).pack(side="left", padx=(0, 18))
    v_tut = tk.BooleanVar(value=True)
    ttk.Checkbutton(f, text="Abrir o tutorial com documentos de exemplo (5 minutos)", variable=v_tut).pack(anchor="w", pady=(4, 0))

    def ok():
        postos = aplicar_setor(v_setor.get())
        mudou = TAMANHOS[v_tam.get()] != preferencias_aparencia()["tamanho"]
        gravar_aparencia(tamanho=TAMANHOS[v_tam.get()])
        j.destroy()
        try:
            app.paginas["area_trabalho"].atualizar()
        except Exception:  # noqa: BLE001
            pass
        app.var_status.set(f"Pronto! {len(postos)} funções de «{v_setor.get()}» foram para a área de trabalho."
                           + (" O novo tamanho do texto vale quando o app abrir de novo." if mudou else ""))
        if v_tut.get():
            app.abrir("tutorial")

    def pular():
        config.gravar(assistente_feito=True)
        j.destroy()
    b = ttk.Frame(f)
    b.pack(fill="x", pady=(14, 0))
    ttk.Button(b, text="Começar", style="Grande.TButton", command=ok).pack(side="right")
    ttk.Button(b, text="Pular", command=pular).pack(side="right", padx=6)
    j.protocol("WM_DELETE_WINDOW", pular)
    j.v_setor, j.v_tam, j.v_tut, j.ok = v_setor, v_tam, v_tut, ok
    app.janela_assistente = j
    return j


# ================================================================== 51. arrastar arquivos para a janela
ABRIR_POR_EXT = {".pdf": "leitor_pdf", ".docx": "editor_texto", ".doc": "editor_texto", ".txt": "editor_texto", ".odt": "editor_texto",
                 ".xlsx": "planilha", ".xls": "planilha", ".csv": "planilha", ".ods": "planilha", ".pptx": "apresentacao"}


def soltou(app, arquivos: list[str]) -> str:
    """O que fazer com arquivos soltos na janela. Devolve a chave da tela usada."""
    arquivos = [a for a in arquivos if os.path.exists(a)]
    if not arquivos:
        return ""
    atual = app.atual or "area_trabalho"
    pag = app.paginas.get(atual)
    if atual not in ("area_trabalho", "inicio", "comparar") and pag is not None:
        if hasattr(pag, "precarregar"):
            for a in arquivos:
                pag.precarregar(a)
            app.var_status.set(f"{len(arquivos)} arquivo(s) colocado(s) em «{atual}».")
            return atual
        if hasattr(pag, "abrir_arquivo") and len(arquivos) == 1:
            pag.abrir_arquivo(arquivos[0])
            return atual
    if len(arquivos) == 2:
        app.var_a.set(arquivos[0])
        app.var_b.set(arquivos[1])
        app.abrir("comparar")
        app.var_status.set("Dois arquivos soltos: prontos para comparar. Clique em «Comparar» (ou em «Revisar na tela…»).")
        return "comparar"
    if len(arquivos) == 1:
        ext = os.path.splitext(arquivos[0])[1].lower()
        k = ABRIR_POR_EXT.get(ext)
        if k:
            app.abrir(k)
            p = app.paginas.get(k)
            if p is not None and hasattr(p, "abrir_arquivo"):
                p.abrir_arquivo(arquivos[0])
            return k
    app.abrir("classificar_docs")
    p = app.paginas.get("classificar_docs")
    if p is not None:
        for a in arquivos:
            p.precarregar(a)
    app.var_status.set(f"{len(arquivos)} arquivos soltos: veja o tipo de cada um em «Identificar documentos».")
    return "classificar_docs"


class Soltar:
    """Recebe arquivos arrastados do Windows Explorer (WM_DROPFILES), sem bibliotecas extras."""
    WM_DROPFILES = 0x0233
    GWLP_WNDPROC = -4

    def __init__(self, app, ao_soltar):
        import ctypes
        from ctypes import wintypes as W
        self.app, self.ao_soltar = app, ao_soltar
        u32, s32 = ctypes.windll.user32, ctypes.windll.shell32
        LRESULT = ctypes.c_ssize_t
        self.WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
        u32.CallWindowProcW.argtypes = [ctypes.c_void_p, W.HWND, W.UINT, W.WPARAM, W.LPARAM]
        u32.CallWindowProcW.restype = LRESULT
        u32.SetWindowLongPtrW.argtypes = [W.HWND, ctypes.c_int, ctypes.c_void_p]
        u32.SetWindowLongPtrW.restype = ctypes.c_void_p
        u32.GetParent.argtypes = [W.HWND]
        u32.GetParent.restype = W.HWND
        s32.DragQueryFileW.argtypes = [ctypes.c_void_p, W.UINT, ctypes.c_wchar_p, W.UINT]
        s32.DragQueryFileW.restype = W.UINT
        s32.DragFinish.argtypes = [ctypes.c_void_p]
        s32.DragAcceptFiles.argtypes = [W.HWND, W.BOOL]
        self.u32, self.s32, self.ctypes = u32, s32, ctypes
        app.update_idletasks()
        self.hwnd = u32.GetParent(app.winfo_id()) or app.winfo_id()
        self._proc = self.WNDPROC(self._wndproc)          # referência guardada: não pode ser recolhida
        self._antigo = u32.SetWindowLongPtrW(self.hwnd, self.GWLP_WNDPROC, ctypes.cast(self._proc, ctypes.c_void_p).value)
        s32.DragAcceptFiles(self.hwnd, True)

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == self.WM_DROPFILES:
            try:
                n = self.s32.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)
                arqs = []
                for i in range(n):
                    tam = self.s32.DragQueryFileW(wparam, i, None, 0) + 1
                    buf = self.ctypes.create_unicode_buffer(tam)
                    self.s32.DragQueryFileW(wparam, i, buf, tam)
                    arqs.append(buf.value)
                self.s32.DragFinish(wparam)
                self.app.after(10, lambda: self.ao_soltar(arqs))
            except Exception:  # noqa: BLE001
                pass
            return 0
        return self.u32.CallWindowProcW(self._antigo, hwnd, msg, wparam, lparam)


def ligar_soltar(app) -> Soltar | None:
    if sys.platform != "win32":
        return None
    try:
        return Soltar(app, lambda arqs: soltou(app, arqs))
    except Exception:  # noqa: BLE001 — sem arrastar, o resto funciona
        return None


# ================================================================== 54. aparência
TAMANHOS = {"Normal": 100, "Maior": 115, "Bem maior": 130, "Enorme": 150}
_CINZAS = {"#475569": "#111827", "#64748b": "#1f2937", "#94a3b8": "#374151", "#6b7280": "#111827", "#1e3a5f": "#000000",
           "#9ca3af": "#374151", "#334155": "#000000"}


def preferencias_aparencia() -> dict:
    p = {"tamanho": 100, "contraste": False}
    p.update(config.ler().get("aparencia") or {})
    return p


def gravar_aparencia(**kw) -> dict:
    p = preferencias_aparencia()
    p.update(kw)
    p["tamanho"] = int(p["tamanho"])
    config.gravar(aparencia=p)
    return p


def aplicar_aparencia(app) -> None:
    """Chamado ao abrir, antes de montar as telas."""
    import tkinter as tk
    from tkinter import ttk
    p = preferencias_aparencia()
    if p["tamanho"] != 100:
        try:
            base = float(app.tk.call("tk", "scaling"))
            app.tk.call("tk", "scaling", base * p["tamanho"] / 100)
            from tkinter import font as tkfont
            for n in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont", "TkSmallCaptionFont",
                      "TkIconFont", "TkTooltipFont", "TkFixedFont"):
                f = tkfont.nametofont(n)
                s = int(f.cget("size"))
                if s < 0:                                 # tamanho em pixels: aumenta à mão
                    f.configure(size=int(s * p["tamanho"] / 100))
        except Exception:  # noqa: BLE001
            pass
    if p["contraste"]:
        st = ttk.Style(app)
        st.configure(".", foreground="#000000")
        st.configure("TButton", foreground="#000000")
        st.configure("TLabel", foreground="#000000")
        st.configure("Treeview", foreground="#000000")
        app.option_add("*Entry.highlightThickness", 2)
        app.option_add("*Text.highlightThickness", 2)

        def troca(kw):
            for k in ("fg", "foreground"):
                v = kw.get(k)
                if isinstance(v, str) and v.lower() in _CINZAS:
                    kw[k] = _CINZAS[v.lower()]
            return kw
        if not getattr(tk.Label, "_godocs_contraste", False):
            orig_init, orig_cfg = tk.Label.__init__, tk.Label.configure

            def init(self, master=None, cnf=None, **kw):
                orig_init(self, master, cnf or {}, **troca(kw))

            def cfg(self, cnf=None, **kw):
                return orig_cfg(self, cnf, **troca(kw))
            tk.Label.__init__, tk.Label.configure, tk.Label.config = init, cfg, cfg
            tk.Label._godocs_contraste = True
            orig_t = ttk.Label.__init__

            def tinit(self, master=None, **kw):
                orig_t(self, master, **troca(kw))
            ttk.Label.__init__ = tinit


def tela_aparencia(pai, status):
    import tkinter as tk
    from tkinter import ttk
    pg = ttk.Frame(pai, padding=18)
    tk.Label(pg, text="Aparência", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    tk.Label(pg, text="Deixe o texto maior ou mais forte para ler melhor. As mudanças valem quando o app abrir de novo.", fg="#475569",
             anchor="w").pack(fill="x", pady=(0, 12))
    p = preferencias_aparencia()
    v_tam = tk.StringVar(value=next((k for k, x in TAMANHOS.items() if x == p["tamanho"]), "Normal"))
    v_con = tk.BooleanVar(value=p["contraste"])
    lf = ttk.LabelFrame(pg, text="Tamanho do texto", padding=10)
    lf.pack(fill="x")
    amostra = tk.Label(lf, text="Exemplo: Nota fiscal 123 — R$ 1.250,00", anchor="w")
    for t, x in TAMANHOS.items():
        ttk.Radiobutton(lf, text=f"{t} ({x}%)", value=t, variable=v_tam,
                        command=lambda: amostra.config(font=("Segoe UI", round(10 * TAMANHOS[v_tam.get()] / 100)))).pack(
            side="left", padx=(0, 18))
    amostra.pack(side="left", padx=20)
    amostra.config(font=("Segoe UI", round(10 * TAMANHOS[v_tam.get()] / 100)))
    lc = ttk.LabelFrame(pg, text="Contraste", padding=10)
    lc.pack(fill="x", pady=(12, 0))
    ttk.Checkbutton(lc, text="Alto contraste: textos pretos (em vez de cinza) e bordas de foco mais grossas", variable=v_con).pack(anchor="w")

    def salvar():
        gravar_aparencia(tamanho=TAMANHOS[v_tam.get()], contraste=v_con.get())
        status.set("Aparência salva. Feche e abra o app para ver.")
    b = ttk.Frame(pg)
    b.pack(fill="x", pady=(16, 0))
    ttk.Button(b, text="Salvar", style="Grande.TButton", command=salvar).pack(side="left")
    ttk.Button(b, text="Refazer o assistente inicial…", command=lambda: assistente(pg._root())).pack(side="left", padx=8)
    pg.v_tam, pg.v_con, pg.salvar = v_tam, v_con, salvar
    return pg


# ================================================================== 55. tutorial com exemplos
def pasta_exemplos() -> str:
    p = os.path.join(os.path.expanduser("~"), "Documents", "GoDocs", "Exemplos")
    os.makedirs(p, exist_ok=True)
    return p


def criar_exemplos(pasta: str | None = None) -> dict[str, str]:
    """Cria (uma vez) documentos fictícios para treinar. Nenhum dado real."""
    import fitz
    import openpyxl
    pasta = pasta or pasta_exemplos()
    os.makedirs(pasta, exist_ok=True)

    def pdf(nome, paginas):
        c = os.path.join(pasta, nome)
        d = fitz.open()
        for t in paginas:
            d.new_page().insert_textbox(fitz.Rect(50, 50, 550, 800), t, fontsize=11)
        d.save(c)
        d.close()
        return c
    base = ("CONTRATO DE FORNECIMENTO (EXEMPLO FICTÍCIO)\n\nCláusula 1. A Fornecedora Exemplo LTDA entregará 500 caixas por mês.\n"
            "Cláusula 2. O preço é de R$ 12,50 por caixa, fixo por 12 meses.\nCláusula 3. A entrega será feita em até 10 dias.\n"
            "Cláusula 4. A multa por atraso é de 2% do pedido.\nCláusula 5. O foro é o da comarca de Cascavel.")
    nova = (base.replace("R$ 12,50", "R$ 13,90").replace("fixo por 12 meses", "reajustável a cada 6 meses").replace("10 dias", "20 dias")
            .replace("2% do pedido", "0,5% do pedido") + "\nCláusula 6. A Fornecedora pode alterar as quantidades sem aviso.")
    nota = ("DANFE Documento Auxiliar da Nota Fiscal Eletrônica (EXEMPLO)\nNF-e Nº 001234\nEmitente: Fornecedora Exemplo LTDA\n"
            "CNPJ 11.222.333/0001-81\nNatureza da operação: Venda\nValor total da nota R$ 6.250,00")
    boleto = ("Recibo do Pagador (EXEMPLO)\nBeneficiário: Pagamentos Rápidos ME CNPJ 99.888.777/0001-66\nNosso número 555\n"
              "Local de pagamento: qualquer banco\nReferente NF 1234\nValor do documento R$ 6.250,00")
    comprov = "Comprovante de pagamento (EXEMPLO)\nPagamento efetuado\nFavorecido: Fornecedora Exemplo LTDA\nValor pago R$ 6.250,00"
    pedido = "Pedido de compra nº 88 (EXEMPLO)\nFornecedor: Fornecedora Exemplo LTDA CNPJ 11.222.333/0001-81\nTotal do pedido R$ 6.250,00\nNF 1234"
    out = {"contrato_v1": pdf("Contrato v1.pdf", [base]), "contrato_v2": pdf("Contrato v2.pdf", [nova]),
           "nota": pdf("Nota 1234.pdf", [nota]), "boleto": pdf("Boleto suspeito.pdf", [boleto]),
           "comprovante": pdf("Comprovante.pdf", [comprov]), "pedido": pdf("Pedido 88.pdf", [pedido]),
           "lote": pdf("Lote do scanner (3 documentos).pdf", [nota, boleto, comprov])}
    for nome, precos in (("Tabela de preços antiga.xlsx", (12.5, 8.0, 3.2)), ("Tabela de preços nova.xlsx", (13.9, 8.0, 3.5))):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Código", "Produto", "Preço"])
        for cod, prod, pr in zip(("CX01", "FT02", "LC03"), ("Caixa de papelão", "Fita adesiva", "Lacre"), precos):
            ws.append([cod, prod, pr])
        c = os.path.join(pasta, nome)
        wb.save(c)
        out["tabela_antiga" if "antiga" in nome else "tabela_nova"] = c
    return out


LICOES = [
    ("revisar", "Revisar duas versões de um contrato", "Veja cada mudança (preço, prazo, multa, cláusula nova), aceite ou rejeite e gere o "
     "relatório com selo."),
    ("tabelas_celulas", "Tabela de preços nova × antiga", "Descubra quais preços subiram, mesmo com as linhas fora de ordem."),
    ("conferir_pagamentos", "Antes de pagar: boleto suspeito", "O boleto de exemplo paga outra empresa: veja o alerta do golpe."),
    ("dossie", "Dossiê da compra", "Pedido, nota, boleto e comprovante juntos num PDF, com o que está faltando."),
    ("separar_notas", "Separar um PDF com vários documentos", "Um lote do scanner vira um arquivo por documento, com nome."),
    ("divergencias", "Acompanhar uma divergência", "Registre o problema, gere a contestação e veja os indicadores."),
]


def abrir_licao(app, chave: str, ex: dict) -> None:
    app.abrir(chave)
    p = app.paginas[chave]
    dica = ""
    if chave == "revisar":
        p.abrir_par(ex["contrato_v1"], ex["contrato_v2"], True)
        dica = "Use ◀ ▶ para passar pelas mudanças e ✔/✖ para decidir."
    elif chave == "tabelas_celulas":
        p.vars["arquivo_a"].set(ex["tabela_antiga"])
        p.vars["arquivo_b"].set(ex["tabela_nova"])
        dica = "Agora clique em «Comparar tabelas»."
    elif chave in ("conferir_pagamentos", "dossie"):
        lst = [ex["nota"], ex["boleto"]] + ([ex["comprovante"], ex["pedido"]] if chave == "dossie" else [])
        p.listas["arquivos"].caminhos[:] = lst
        p.listas["arquivos"]._redesenhar()
        if chave == "dossie":
            p.vars["pasta"].set(os.path.join(os.path.dirname(ex["nota"]), "Dossiês"))
            os.makedirs(p.vars["pasta"].get(), exist_ok=True)
        dica = f"Agora clique em «{p.f.botao}»."
    elif chave == "separar_notas":
        p.vars["arquivo"].set(ex["lote"])
        pasta = os.path.join(os.path.dirname(ex["lote"]), "Separados")
        os.makedirs(pasta, exist_ok=True)
        p.vars["pasta"].set(pasta)
        dica = "Agora clique em «Separar documentos»."
    elif chave == "divergencias":
        import divergencias
        p.editar(dict(divergencias.ficha_de("Tutorial", ex["nota"], "Boleto da nota 1234 paga outra empresa (exemplo)"),
                      fornecedor="Fornecedora Exemplo LTDA", valor=6250.0, tipo="Documento errado"))
        dica = "Salve a ficha; depois selecione e clique em «Gerar contestação…»."
    feitas = set(config.ler().get("tutorial_feito") or [])
    feitas.add(chave)
    config.gravar(tutorial_feito=sorted(feitas))
    app.var_status.set("Tutorial: " + dica)
    try:
        import ajuda
        alvo = getattr(p, "btn", None)
        if alvo is not None:
            ajuda.destacar([alvo], app)
    except Exception:  # noqa: BLE001
        pass


def tela_tutorial(pai, status):
    import tkinter as tk
    from tkinter import ttk

    from ui_inicio import TITULOS
    pg = ttk.Frame(pai, padding=18)
    tk.Label(pg, text="Tutorial com documentos de exemplo", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    tk.Label(pg, text="Treine sem medo: os documentos são fictícios e ficam em Documentos\\GoDocs\\Exemplos. Clique em «Fazer» e siga a "
             "dica que aparece embaixo, na barra de status.", fg="#475569", anchor="w", wraplength=1000, justify="left").pack(
        fill="x", pady=(0, 12))
    topo = ttk.Frame(pg)
    topo.pack(fill="x", pady=(0, 8))
    corpo = ttk.Frame(pg)
    corpo.pack(fill="both", expand=True)
    pg.ex = None

    def abrir_pasta():
        pg.ex = criar_exemplos()
        os.startfile(pasta_exemplos())
    ttk.Button(topo, text="Abrir a pasta dos exemplos", command=abrir_pasta).pack(side="left")

    def fazer(k):
        if pg.ex is None or not all(os.path.isfile(c) for c in pg.ex.values()):
            pg.ex = criar_exemplos()
        abrir_licao(pg._root(), k, pg.ex)

    def montar():
        for w in corpo.winfo_children():
            w.destroy()
        feitas = set(config.ler().get("tutorial_feito") or [])
        for i, (k, tit, desc) in enumerate(LICOES, 1):
            cx = tk.Frame(corpo, bg="#ffffff", highlightthickness=1, highlightbackground="#e2e8f0", padx=14, pady=10)
            cx.pack(fill="x", pady=4)
            tk.Label(cx, text=("✔ " if k in feitas else f"{i}. ") + tit, font=("Segoe UI", 11, "bold"), bg="#ffffff",
                     fg="#15803d" if k in feitas else "#0f172a").pack(side="left")
            tk.Label(cx, text="  " + desc, bg="#ffffff", fg="#475569").pack(side="left")
            ttk.Button(cx, text="Fazer" if k not in feitas else "Fazer de novo", command=lambda k=k: fazer(k)).pack(side="right")
        tk.Label(corpo, text=f"{len(feitas & {x[0] for x in LICOES})} de {len(LICOES)} lições feitas. Funções usadas: "
                 + ", ".join(TITULOS.get(k, k) for k, *_ in LICOES), fg="#64748b", anchor="w", wraplength=1000).pack(fill="x", pady=8)
    pg.bind("<Map>", lambda e: montar() if e.widget is pg else None)
    pg.fazer, pg.montar = fazer, montar
    montar()
    return pg


# ================================================================== 56. reportar problema
def arquivo_erros() -> str:
    return os.path.join(config.pasta_config(), "erros.log")


_RE_CAMINHO = re.compile(r"(?i)(?:[a-z]:\\|\\\\)(?:[^\"'<>|\r\n]*?\.[a-z0-9]{2,5}\b|[^\s\"'<>|]*)")
_RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_RE_NUM = re.compile(r"\d[\d.,/-]{5,}\d")


def anonimizar(t: str) -> str:
    """Tira caminhos de arquivo, e-mails e números longos (CPF, CNPJ, valores, contas)."""
    def cam(m):
        s = m.group(0)
        base = os.path.basename(s.rstrip("\\"))
        return "<arquivo" + (os.path.splitext(base)[1] if base.endswith(".py") is False else ":" + base) + ">"
    t = _RE_CAMINHO.sub(cam, t)
    t = _RE_EMAIL.sub("<e-mail>", t)
    return _RE_NUM.sub("<número>", t)


def registrar_erro(tipo, valor, tb, onde: str = "") -> None:
    try:
        texto = "".join(traceback.format_exception(tipo, valor, tb))
        with open(arquivo_erros(), "a", encoding="utf-8") as f:
            f.write(f"--- {dt.datetime.now():%Y-%m-%d %H:%M:%S} {onde}\n{anonimizar(texto)}\n")
        if os.path.getsize(arquivo_erros()) > 300_000:
            with open(arquivo_erros(), encoding="utf-8") as f:
                resto = f.read()[-150_000:]
            with open(arquivo_erros(), "w", encoding="utf-8") as f:
                f.write(resto)
    except OSError:
        pass


def instalar_registro(app) -> None:
    def ao_erro(tipo, valor, tb):
        registrar_erro(tipo, valor, tb, f"tela={getattr(app, 'atual', '')}")
        try:
            app.var_status.set("Algo deu errado nesta ação. Se continuar, use «Reportar problema» (Ajuda).")
        except Exception:  # noqa: BLE001
            pass
        traceback.print_exception(tipo, valor, tb)
    app.report_callback_exception = ao_erro


def relatorio_tecnico(descricao: str = "", app=None) -> str:
    from versao import VERSAO
    erros = ""
    try:
        with open(arquivo_erros(), encoding="utf-8") as f:
            erros = f.read()[-6000:]
    except OSError:
        erros = "(nenhum erro registrado)"
    try:
        larg, alt = (app.winfo_screenwidth(), app.winfo_screenheight()) if app else ("?", "?")
    except Exception:  # noqa: BLE001
        larg, alt = "?", "?"
    c = config.ler()
    linhas = [f"GoDocs {VERSAO} ({'exe' if getattr(sys, 'frozen', False) else 'código-fonte'})",
              f"Windows: {platform.platform()}", f"Python: {platform.python_version()}", f"Tela: {larg}x{alt}",
              f"Tela aberta: {getattr(app, 'atual', '') if app else ''}", f"Pasta da equipe: {'sim' if c.get('pasta_dados') else 'não'}",
              f"Aparência: {preferencias_aparencia()}", "", "O que aconteceu (escrito por você):", anonimizar(descricao.strip()) or "(vazio)",
              "", "Últimos erros (sem nomes de arquivo, e-mails nem números de documentos):", erros]
    return "\n".join(linhas)


def tela_reportar(pai, status):
    import tkinter as tk
    import urllib.parse
    import webbrowser
    from tkinter import filedialog, messagebox, ttk

    from versao import REPO, VERSAO
    pg = ttk.Frame(pai, padding=18)
    tk.Label(pg, text="Reportar um problema", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    tk.Label(pg, text="Conte o que aconteceu. O app junta informações técnicas SEM o conteúdo dos seus documentos, sem nomes de "
             "arquivos, e-mails ou números (CPF, CNPJ, valores). Você vê tudo antes de enviar.", fg="#475569", anchor="w",
             wraplength=1000, justify="left").pack(fill="x", pady=(0, 8))
    ttk.Label(pg, text="O que aconteceu? (o que você fez, o que esperava e o que apareceu)").pack(anchor="w")
    desc = tk.Text(pg, height=5, font=("Segoe UI", 10), relief="solid", bd=1, wrap="word")
    desc.pack(fill="x")
    ttk.Label(pg, text="O que será enviado:").pack(anchor="w", pady=(10, 2))
    prev = tk.Text(pg, height=14, font=("Consolas", 9), relief="flat", bg="#f8fafc", wrap="word")
    prev.pack(fill="both", expand=True)

    def atualizar(*_):
        prev.configure(state="normal")
        prev.delete("1.0", "end")
        prev.insert("1.0", relatorio_tecnico(desc.get("1.0", "end"), pg._root()))
        prev.configure(state="disabled")
    desc.bind("<KeyRelease>", atualizar)

    def copiar():
        pg.clipboard_clear()
        pg.clipboard_append(prev.get("1.0", "end"))
        status.set("Relatório copiado. Cole no e-mail ou na mensagem para quem cuida do app.")

    def salvar():
        d = filedialog.asksaveasfilename(parent=pg, title="Salvar relatório", defaultextension=".txt",
                                         initialfile=f"GoDocs-problema-{dt.date.today():%Y-%m-%d}.txt", filetypes=[("Texto", "*.txt")])
        if d:
            with open(d, "w", encoding="utf-8") as f:
                f.write(prev.get("1.0", "end"))
            status.set(f"Relatório salvo em {d}")

    def github():
        corpo = prev.get("1.0", "end")[:5500]
        titulo = (desc.get("1.0", "end").strip().splitlines() or ["Problema"])[0][:80]
        if not messagebox.askyesno(TITULO, "Abrir a página pública do projeto no navegador com este relatório preenchido?\n\n"
                                   "Nada é enviado sem você confirmar lá.", parent=pg):
            return
        webbrowser.open(f"https://github.com/{REPO}/issues/new?" + urllib.parse.urlencode(
            {"title": f"[{VERSAO}] {anonimizar(titulo)}", "body": corpo}))

    def limpar_registro():
        try:
            os.remove(arquivo_erros())
        except OSError:
            pass
        atualizar()
    b = ttk.Frame(pg)
    b.pack(fill="x", pady=(8, 0))
    ttk.Button(b, text="Copiar", style="Grande.TButton", command=copiar).pack(side="left")
    ttk.Button(b, text="Salvar arquivo…", command=salvar).pack(side="left", padx=6)
    ttk.Button(b, text="Abrir no GitHub…", command=github).pack(side="left")
    ttk.Button(b, text="Limpar registro de erros", command=limpar_registro).pack(side="right")
    pg.desc, pg.prev, pg.atualizar, pg.copiar = desc, prev, atualizar, copiar
    pg.bind("<Map>", lambda e: atualizar() if e.widget is pg else None)
    atualizar()
    return pg


# ================================================================== 59. escolher módulos
ESSENCIAIS = {"Meu espaço e escritório", "Comparar e conferir", "Segurança", "Automação"}


def categorias_ocultas() -> set[str]:
    return set(config.ler().get("categorias_ocultas") or [])


def aplicar_modulos() -> None:
    """Tira do catálogo (tela inicial, menu Iniciar e busca) as categorias escondidas. Chamado ao abrir."""
    import ui_inicio as U
    oc = categorias_ocultas() - ESSENCIAIS
    if oc:
        U.CATALOGO[:] = [c for c in U.CATALOGO if c[0] not in oc]


def tela_modulos(pai, status):
    import tkinter as tk
    from tkinter import ttk

    import catalogo_extra  # noqa: F401
    import ui_inicio as U
    pg = ttk.Frame(pai, padding=18)
    tk.Label(pg, text="Escolher módulos", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    tk.Label(pg, text="Mostre só o que a sua empresa usa: a tela inicial, o menu Iniciar e a busca ficam mais simples. As funções "
             "escondidas continuam no app e voltam quando você marcar de novo. Vale quando o app abrir de novo.",
             fg="#475569", anchor="w", wraplength=1000, justify="left").pack(fill="x", pady=(0, 10))
    oc = categorias_ocultas()
    vs = {}
    g = ttk.Frame(pg)
    g.pack(fill="x")
    todas = list(dict.fromkeys([c[0] for c in U.CATALOGO] + sorted(oc)))
    for i, cat in enumerate(todas):
        n = next((len(c[2]) for c in U.CATALOGO if c[0] == cat), 0)
        vs[cat] = tk.BooleanVar(value=cat not in oc)
        cb = ttk.Checkbutton(g, text=f"{cat}" + (f" ({n})" if n else ""), variable=vs[cat])
        cb.grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 30), pady=3)
        if cat in ESSENCIAIS:
            cb.state(["disabled"])

    def salvar():
        config.gravar(categorias_ocultas=sorted(k for k, v in vs.items() if not v.get() and k not in ESSENCIAIS))
        status.set("Módulos salvos. Feche e abra o app para ver a tela inicial nova.")
    ttk.Label(pg, text="Dica: existe também a «versão rápida» (pasta .zip), que abre mais depressa que o arquivo único.",
              foreground="#64748b").pack(anchor="w", pady=(12, 0))
    b = ttk.Frame(pg)
    b.pack(fill="x", pady=(12, 0))
    ttk.Button(b, text="Salvar", style="Grande.TButton", command=salvar).pack(side="left")
    ttk.Button(b, text="Mostrar tudo", command=lambda: [v.set(True) for v in vs.values()]).pack(side="left", padx=8)
    pg.vs, pg.salvar = vs, salvar
    return pg


AJUDA = """
@aparencia
P: Deixa o texto do app maior ou mais forte, para ler com conforto.
1. Escolha o tamanho do texto e, se quiser, o alto contraste.
2. Clique em «Salvar» e abra o app de novo.
- Tamanho do texto: Normal, Maior, Bem maior ou Enorme.
- Alto contraste: Textos pretos em vez de cinza e bordas de foco mais grossas.
- Refazer o assistente inicial: Escolhe de novo a sua área de trabalho (põe os atalhos do setor na área de trabalho).

@tutorial
P: Lições curtas com documentos fictícios para aprender as principais funções sem medo de errar.
1. Clique em «Fazer» numa lição.
2. A função abre já preenchida com o exemplo: siga a dica da barra de status.
D: Os exemplos ficam em Documentos\\GoDocs\\Exemplos. Pode apagar quando quiser.
- Fazer: Abre a função com os documentos de exemplo.
- Abrir a pasta dos exemplos: Cria os documentos fictícios (se ainda não existirem) e abre a pasta no Explorador.

@reportar
P: Junta as informações técnicas de um problema para quem cuida do app, sem nenhum dado dos seus documentos.
1. Escreva o que aconteceu.
2. Confira o que será enviado e clique em «Copiar», «Salvar arquivo…» ou «Abrir no GitHub…».
D: Nomes de arquivos, e-mails e números (CPF, CNPJ, valores, contas) são trocados por <arquivo>, <e-mail> e <número>.
- Copiar: Copia o relatório para colar num e-mail ou mensagem.
- Salvar arquivo…: Salva o relatório em .txt.
- Abrir no GitHub…: Abre a página pública do projeto com o relatório preenchido (você confirma lá).
- Limpar registro de erros: Apaga os erros guardados.

@modulos
P: Esconde as categorias de funções que a sua empresa não usa, para o app ficar mais simples.
1. Desmarque o que não usa.
2. Clique em «Salvar» e abra o app de novo.
D: Comparar, Segurança, Automação e Meu espaço sempre aparecem.
- Mostrar tudo: Marca todas as categorias de novo.
"""
