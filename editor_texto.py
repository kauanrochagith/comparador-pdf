"""Editor de documentos de texto (estilo Word): formatação, estilos, listas, tabelas, imagens, quebras de página,
cabeçalho/rodapé, localizar/substituir, zoom, modelos prontos. Salva em .docx e exporta PDF, HTML, TXT e ODT."""
from __future__ import annotations

import datetime as dt
import io
import os
import tempfile
import tkinter as tk
from tkinter import colorchooser, filedialog, font as tkfont, messagebox, simpledialog, ttk

import documento_texto as D
import ui_comum

TITULO = "GoDocs"
FONTES = ["Calibri", "Calibri Light", "Arial", "Segoe UI", "Times New Roman", "Cambria", "Georgia", "Verdana",
          "Tahoma", "Courier New", "Consolas", "Garamond", "Trebuchet MS"]
TAMANHOS = ["8", "9", "10", "10,5", "11", "12", "14", "16", "18", "20", "24", "28", "32", "36", "48", "72"]
TAGS_CHAR = ("b", "i", "u", "s", "sup", "sub")
PREF_CHAR = ("fam:", "tam:", "cor:", "marca:")
PREF_PAR = ("est:", "al:", "lista:", "recuo:")
PX_CM = 96 / 2.54

AJUDA = """
@editor_texto
P: Crie e edite documentos de texto dentro do app, como no Word: títulos, negrito, cores, listas, tabelas, imagens, cabeçalho e rodapé com número de página. Salve em Word (.docx) e exporte em PDF, HTML, texto ou ODT (LibreOffice).
1. Clique em «Novo» (ou escolha um modelo pronto: carta, ofício, recibo, ata…) ou em «Abrir» para editar um .docx.
2. Escreva na página branca. Selecione um trecho e use os botões da aba Início para formatar.
3. Use a aba Inserir para tabelas, imagens, quebra de página e data.
4. Na aba Layout, ajuste margens, orientação, cabeçalho, rodapé e numeração.
5. Clique em «Salvar» (Word) ou «Exportar» (PDF e outros formatos).
D: Atalhos: Ctrl+N novo, Ctrl+O abrir, Ctrl+S salvar, Ctrl+B negrito, Ctrl+I itálico, Ctrl+U sublinhado, Ctrl+F localizar, Ctrl+H substituir, Ctrl+Z desfazer, Ctrl+Y refazer, Ctrl+P imprimir.
D: Numa lista, tecle Enter numa linha vazia para sair da lista; Backspace logo depois do marcador também sai.
D: Clique com o botão direito numa tabela para inserir ou excluir linhas e colunas.
D: Se fechar sem salvar, o app pergunta antes.
- Novo: Abre um documento em branco ou a partir de um modelo pronto.
- Abrir: Abre um documento do Word (.docx), texto (.txt) ou do LibreOffice (.odt, se ele estiver instalado).
- Salvar: Grava no formato do Word (.docx). Na primeira vez, pergunta o nome e a pasta.
- Salvar como: Grava uma cópia com outro nome ou em outra pasta.
- Exportar: Gera o documento em PDF, HTML, texto (.txt) ou ODT.
- Imprimir: Gera um PDF e manda para a impressora padrão do Windows.
- Estilo: Formato do parágrafo: Normal, Título, Título 1/2/3 (subtítulos) ou Citação.
- Fonte: Tipo de letra do texto selecionado (ou do que você vai digitar).
- Tamanho: Tamanho da letra em pontos.
- N: Negrito (Ctrl+B).
- I: Itálico (Ctrl+I).
- S: Sublinhado (Ctrl+U).
- abc: Tachado (risco no meio do texto).
- x²: Sobrescrito (texto pequeno no alto, ex.: m²).
- x₂: Subscrito (texto pequeno embaixo, ex.: H₂O).
- A: Cor da letra.
- Marca-texto: Fundo colorido atrás do texto, como caneta marca-texto.
- Limpar formatação: Tira negrito, cores, fontes etc. do trecho selecionado.
- ≡ Esquerda: Alinha o parágrafo à esquerda.
- ≡ Centro: Centraliza o parágrafo.
- ≡ Direita: Alinha o parágrafo à direita.
- ≡ Justificar: Alinha nas duas margens (aparece justificado no Word e no PDF).
- • Lista: Lista com marcadores (bolinhas).
- 1. Lista: Lista numerada (1, 2, 3…); a numeração se ajusta sozinha.
- → Recuo: Afasta o parágrafo da margem esquerda.
- ← Recuo: Aproxima o parágrafo da margem esquerda.
- Tabela: Insere uma tabela; escolha quantas linhas e colunas.
- Imagem: Insere uma figura do computador (JPG, PNG…), ajustada à largura da página.
- Quebra de página: O que vier depois começa numa página nova.
- Data de hoje: Escreve a data por extenso (ex.: 18 de dezembro de 2026).
- Símbolo: Insere símbolos como ©, ®, °, §, €, ✓.
- Configurar página: Tamanho do papel, orientação, margens, cabeçalho, rodapé e numeração.
- Localizar: Procura uma palavra no documento (Ctrl+F).
- Substituir: Troca uma palavra por outra, uma a uma ou todas (Ctrl+H).
- Zoom: Aumenta ou diminui a visualização (não muda o documento).
- Contar palavras: Mostra palavras, caracteres, parágrafos e páginas estimadas.
"""


def _ehcor(s: str) -> bool:
    return isinstance(s, str) and s.startswith("#") and len(s) == 7


class TabelaEmbutida(tk.Frame):
    """Tabela dentro do texto: grade de campos editáveis; botão direito para linhas/colunas."""

    def __init__(self, pai, editor, linhas: list[list[str]], cabecalho: bool = True):
        super().__init__(pai, bg="#6b7280", padx=1, pady=1)
        self.editor, self.cabecalho = editor, cabecalho
        self.cels: list[list[tk.Entry]] = []
        self._montar(linhas)

    def _montar(self, linhas):
        for lin in self.cels:
            for c in lin:
                c.destroy()
        self.cels = []
        ncol = max((len(l) for l in linhas), default=1)
        larg = max(8, min(28, 90 // max(ncol, 1)))
        for i, l in enumerate(linhas):
            fila = []
            for j in range(ncol):
                e = tk.Entry(self, relief="flat", width=larg, font=("Calibri", 10, "bold" if i == 0 and self.cabecalho
                                                                     else "normal"),
                             bg="#f3f4f6" if i == 0 and self.cabecalho else "white")
                e.insert(0, l[j] if j < len(l) else "")
                e.grid(row=i, column=j, padx=(0, 1), pady=(0, 1), sticky="nsew")
                e.bind("<Button-3>", lambda ev, i=i, j=j: self._menu(ev, i, j))
                e.bind("<KeyRelease>", lambda ev: self.editor._modificado())
                e.bind("<Tab>", lambda ev, i=i, j=j: self._proxima(i, j))
                fila.append(e)
            self.cels.append(fila)

    def _proxima(self, i, j):
        j += 1
        if j >= len(self.cels[0]):
            i, j = i + 1, 0
        if i >= len(self.cels):
            d = self.dados()
            d.append([""] * len(self.cels[0]))
            self._montar(d)
        self.cels[i][j].focus_set()
        return "break"

    def dados(self) -> list[list[str]]:
        return [[c.get() for c in l] for l in self.cels]

    def _menu(self, ev, i, j):
        m = tk.Menu(self, tearoff=0)
        d = self.dados()
        ncol = len(d[0])

        def faz(f):
            novo = f([list(l) for l in d])
            if novo:
                self._montar(novo)
                self.editor._modificado()
        m.add_command(label="Inserir linha acima", command=lambda: faz(lambda x: x[:i] + [[""] * ncol] + x[i:]))
        m.add_command(label="Inserir linha abaixo", command=lambda: faz(lambda x: x[:i + 1] + [[""] * ncol] + x[i + 1:]))
        m.add_command(label="Inserir coluna à esquerda",
                      command=lambda: faz(lambda x: [l[:j] + [""] + l[j:] for l in x]))
        m.add_command(label="Inserir coluna à direita",
                      command=lambda: faz(lambda x: [l[:j + 1] + [""] + l[j + 1:] for l in x]))
        m.add_separator()
        m.add_command(label="Excluir esta linha", command=lambda: faz(lambda x: (x[:i] + x[i + 1:]) or None))
        m.add_command(label="Excluir esta coluna",
                      command=lambda: faz(lambda x: [l[:j] + l[j + 1:] for l in x] if ncol > 1 else None))
        m.add_command(label="Primeira linha como cabeçalho (negrito)",
                      command=lambda: (setattr(self, "cabecalho", not self.cabecalho), faz(lambda x: x)))
        m.add_separator()
        m.add_command(label="Excluir a tabela inteira", command=lambda: self.editor._remover_embutido(self))
        m.tk_popup(ev.x_root, ev.y_root)


class EditorTexto(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai)
        self.status = status
        self.caminho: str | None = None
        self.modificado = False
        self.zoom = 1.0
        self.config_doc = D.config_padrao()
        self.fmt: set[str] = set()
        self._ftags: set[str] = set()
        self._imgs: dict[str, tuple] = {}
        self._embutidos: dict[str, tuple] = {}
        self._montar_barra()
        self._montar_pagina()
        self._configurar_tags()
        self._atalhos()
        self.carregar(D.novo())

    # ================================================================== interface
    def _botao(self, pai, texto, cmd, dica="", largura=None, fonte=None):
        return ui_comum.botao(pai, texto, cmd, dica, fonte, largura)

    def _grupo(self, pai, nome):
        return ui_comum.grupo(pai, nome)

    def _montar_barra(self):
        arq = tk.Frame(self, bg="#ffffff")
        arq.pack(fill="x", padx=8, pady=(6, 0))
        self.b_novo = self._botao(arq, "📄 Novo ▾", self._menu_novo, "Documento em branco ou a partir de um modelo pronto",
                                  fonte=("Segoe UI Emoji", 9))
        self._botao(arq, "📂 Abrir", self.abrir_dialogo, "Abrir .docx, .txt ou .odt (Ctrl+O)", fonte=("Segoe UI Emoji", 9))
        self._botao(arq, "💾 Salvar", self.salvar, "Salvar em Word .docx (Ctrl+S)", fonte=("Segoe UI Emoji", 9))
        self._botao(arq, "Salvar como…", lambda: self.salvar(como=True), "Salvar uma cópia com outro nome")
        self._botao(arq, "⇪ Exportar ▾", self._menu_exportar, "PDF, HTML, texto ou ODT")
        self._botao(arq, "🖨 Imprimir", self.imprimir, "Imprimir (Ctrl+P)", fonte=("Segoe UI Emoji", 9))
        self.lbl_arquivo = tk.Label(arq, text="", bg="#ffffff", fg="#6b7280", font=("Segoe UI", 9))
        self.lbl_arquivo.pack(side="right", padx=8)

        self.ribbon, fl = ui_comum.faixa(self, ["Início", "Inserir", "Layout", "Revisão"])
        self.ribbon.pack(fill="x", padx=8, pady=(4, 0))
        ini, ins, lay, rev = fl["Início"], fl["Inserir"], fl["Layout"], fl["Revisão"]

        g = self._grupo(ini, "Estilo")
        self.var_estilo = tk.StringVar(value="Normal")
        cb = ttk.Combobox(g, textvariable=self.var_estilo, values=list(D.NOMES_ESTILO.values()), state="readonly",
                          width=11)
        cb.pack(side="left", padx=2, pady=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.estilo({v: k for k, v in D.NOMES_ESTILO.items()}[
            self.var_estilo.get()]))
        self.cb_estilo = cb
        g = self._grupo(ini, "Fonte")
        self.var_fonte = tk.StringVar(value="Calibri")
        cbf = ttk.Combobox(g, textvariable=self.var_fonte, values=FONTES, width=14)
        cbf.pack(side="left", padx=2, pady=4)
        cbf.bind("<<ComboboxSelected>>", lambda e: self.definir("fam", self.var_fonte.get()))
        cbf.bind("<Return>", lambda e: self.definir("fam", self.var_fonte.get()))
        self.var_tam = tk.StringVar(value="11")
        cbt = ttk.Combobox(g, textvariable=self.var_tam, values=TAMANHOS, width=4)
        cbt.pack(side="left", padx=2)
        cbt.bind("<<ComboboxSelected>>", lambda e: self._tam_escolhido())
        cbt.bind("<Return>", lambda e: self._tam_escolhido())
        self.cb_fonte, self.cb_tam = cbf, cbt
        self.btn_fmt = {}
        for chave, txt, fonte, dica in (("b", "N", ("Segoe UI", 10, "bold"), "Negrito (Ctrl+B)"),
                                        ("i", "I", ("Segoe UI", 10, "italic"), "Itálico (Ctrl+I)"),
                                        ("u", "S", ("Segoe UI", 10, "underline"), "Sublinhado (Ctrl+U)"),
                                        ("s", "abc", ("Segoe UI", 9, "overstrike"), "Tachado"),
                                        ("sup", "x²", ("Segoe UI", 9), "Sobrescrito"),
                                        ("sub", "x₂", ("Segoe UI", 9), "Subscrito")):
            self.btn_fmt[chave] = self._botao(g, txt, lambda c=chave: self.alternar(c), dica, fonte=fonte)
        self.b_cor = self._botao(g, "A", self._cor, "Cor da letra", fonte=("Segoe UI", 10, "bold"))
        self.b_cor.configure(fg="#c00000")
        self._botao(g, "Marca-texto", self._marca, "Fundo colorido atrás do texto")
        self._botao(g, "Limpar formatação", self.limpar_formatacao, "Tirar negrito, cores, fontes do trecho")
        g = self._grupo(ini, "Parágrafo")
        for al, txt, dica in (("left", "≡ Esquerda", "Alinhar à esquerda"), ("center", "≡ Centro", "Centralizar"),
                              ("right", "≡ Direita", "Alinhar à direita"),
                              ("justify", "≡ Justificar", "Justificar (aparece no Word e no PDF)")):
            self._botao(g, txt, lambda a=al: self.alinhar(a), dica)
        self._botao(g, "• Lista", lambda: self.lista("marcador"), "Lista com marcadores")
        self._botao(g, "1. Lista", lambda: self.lista("numero"), "Lista numerada")
        self._botao(g, "← Recuo", lambda: self.recuar(-1), "Diminuir recuo")
        self._botao(g, "→ Recuo", lambda: self.recuar(1), "Aumentar recuo")

        g = self._grupo(ins, "Inserir")
        self._botao(g, "▦ Tabela", self.inserir_tabela, "Inserir tabela")
        self._botao(g, "▣ Imagem", self.inserir_imagem, "Inserir figura do computador")
        self._botao(g, "⤓ Quebra de página", self.inserir_quebra, "O que vier depois começa em nova página")
        self._botao(g, "📅 Data de hoje", self.inserir_data, "Escreve a data por extenso", fonte=("Segoe UI Emoji", 9))
        self._botao(g, "Ω Símbolo", self._simbolos, "©, ®, °, §, €, ✓ …")
        g = self._grupo(lay, "Página")
        self._botao(g, "⚙ Configurar página", self.configurar_pagina,
                    "Papel, orientação, margens, cabeçalho, rodapé e numeração")
        self._botao(g, "Retrato", lambda: self._orientacao("retrato"), "Página em pé")
        self._botao(g, "Paisagem", lambda: self._orientacao("paisagem"), "Página deitada")
        g = self._grupo(rev, "Revisão")
        self._botao(g, "⌕ Localizar", lambda: self.localizar(False), "Procurar no documento (Ctrl+F)")
        self._botao(g, "⇄ Substituir", lambda: self.localizar(True), "Trocar palavras (Ctrl+H)")
        self._botao(g, "Contar palavras", self.contar, "Palavras, caracteres e páginas")
        g = self._grupo(rev, "Exibir")
        tk.Label(g, text="Zoom:", bg="#f8fafc").pack(side="left")
        self.var_zoom = tk.StringVar(value="100%")
        cz = ttk.Combobox(g, textvariable=self.var_zoom, values=["75%", "90%", "100%", "125%", "150%", "200%"],
                          state="readonly", width=6)
        cz.pack(side="left", padx=4)
        cz.bind("<<ComboboxSelected>>", lambda e: self.definir_zoom(int(self.var_zoom.get()[:-1]) / 100))

    def _montar_pagina(self):
        fundo = tk.Frame(self, bg="#d1d5db")
        fundo.pack(fill="both", expand=True, padx=8, pady=(4, 0))
        self.fundo = fundo
        self.sb = ttk.Scrollbar(fundo, orient="vertical")
        self.sb.pack(side="right", fill="y")
        self.pagina = tk.Frame(fundo, bg="white", highlightthickness=1, highlightbackground="#9ca3af")
        self.pagina.pack(fill="y", expand=True, pady=10)
        self.pagina.pack_propagate(False)
        self.txt = tk.Text(self.pagina, wrap="word", undo=True, autoseparators=True, maxundo=-1, relief="flat",
                           bg="white", font=("Calibri", 11), insertwidth=2, selectbackground="#bfdbfe",
                           selectforeground="black", yscrollcommand=self.sb.set, spacing1=0, spacing3=2)
        self.txt.pack(fill="both", expand=True)
        self.sb.configure(command=self.txt.yview)
        fundo.bind("<Configure>", lambda e: self._ajustar_pagina())
        rod = tk.Frame(self, bg="#f1f5f9")
        rod.pack(fill="x", padx=8, pady=(0, 6))
        self.lbl_info = tk.Label(rod, text="", bg="#f1f5f9", fg="#475569", font=("Segoe UI", 9), anchor="w")
        self.lbl_info.pack(side="left", padx=6)

    def _ajustar_pagina(self):
        w_cm, _ = D.tamanho_pagina(self.config_doc)
        largura = int(w_cm * PX_CM * self.zoom)
        disp = self.fundo.winfo_width() - 40
        largura = max(min(largura, disp), 300)
        self.pagina.configure(width=largura, height=max(self.fundo.winfo_height() - 20, 200))
        sup, inf, esq, dir_ = self.config_doc["margens"]
        escala = largura / (w_cm * PX_CM)
        self.txt.configure(padx=int(((esq + dir_) / 2) * PX_CM * escala * 0.8), pady=int(sup * PX_CM * escala * 0.5))

    def _atalhos(self):
        t = self.txt
        t.bind("<Key>", self._tecla)
        t.bind("<KeyRelease>", lambda e: self._cursor_mudou() if e.keysym in (
            "Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next") else self._info_depois())
        t.bind("<ButtonRelease-1>", lambda e: self._cursor_mudou())
        for tecla, cmd in (("b", lambda: self.alternar("b")), ("i", lambda: self.alternar("i")),
                           ("u", lambda: self.alternar("u")), ("s", self.salvar), ("o", self.abrir_dialogo),
                           ("n", self._menu_novo), ("f", lambda: self.localizar(False)),
                           ("h", lambda: self.localizar(True)), ("p", self.imprimir), ("a", self._selecionar_tudo),
                           ("y", self._refazer), ("z", self._desfazer), ("e", lambda: self.alinhar("center")),
                           ("l", lambda: self.alinhar("left")), ("r", lambda: self.alinhar("right")),
                           ("j", lambda: self.alinhar("justify"))):
            for t_ in (tecla, tecla.upper()):          # funciona também com Caps Lock
                t.bind(f"<Control-{t_}>", lambda e, c=cmd: (c(), "break")[1])
        t.bind("<<Paste>>", lambda e: (self._colar(), "break")[1])
        t.bind("<<Cut>>", lambda e: self.after_idle(self._depois_apagar))
        t.bind("<Button-3>", self._menu_contexto)

    # ================================================================== tags
    def _configurar_tags(self):
        t = self.txt
        for est, (fam, tam, neg, ita, cor, antes, depois) in D.ESTILOS.items():
            t.tag_configure(f"est:{est}", foreground=cor, spacing1=int(antes * 1.33), spacing3=int(depois * 1.33))
        t.tag_configure("al:left", justify="left")
        t.tag_configure("al:center", justify="center")
        t.tag_configure("al:right", justify="right")
        t.tag_configure("al:justify", justify="left")
        t.tag_configure("u", underline=True)
        t.tag_configure("s", overstrike=True)
        t.tag_configure("sup", offset=5)
        t.tag_configure("sub", offset=-3)
        t.tag_configure("prefixo", foreground="#374151")
        t.tag_configure("achado", background="#fde68a")
        t.tag_configure("quebra", justify="center")
        t.tag_raise("sel")

    def _tag_margem(self, recuo: int, lista: str | None, citacao: bool) -> str:
        nome = f"M|{recuo}|{bool(lista)}|{citacao}|{self.zoom}"
        if nome not in self.txt.tag_names():
            base = (recuo * 48 + (38 if citacao else 0)) * self.zoom
            if lista:
                self.txt.tag_configure(nome, lmargin1=base + 14 * self.zoom, lmargin2=base + 36 * self.zoom,
                                       tabs=(base + 36 * self.zoom,))
            else:
                self.txt.tag_configure(nome, lmargin1=base, lmargin2=base, rmargin=(38 if citacao else 0) * self.zoom)
            self.txt.tag_lower(nome)
        return nome

    def _tag_cor(self, pref, cor):
        nome = f"{pref}{cor}"
        if nome not in self.txt.tag_names():
            self.txt.tag_configure(nome, **({"foreground": cor} if pref == "cor:" else {"background": cor}))
        return nome

    def _ftag(self, tags) -> str:
        est = next((t[4:] for t in tags if t.startswith("est:")), "normal")
        fam, tam, neg, ita, *_ = D.ESTILOS.get(est, D.ESTILOS["normal"])
        for t in tags:
            if t.startswith("fam:"):
                fam = t[4:]
            elif t.startswith("tam:"):
                tam = float(t[4:])
        neg = neg or "b" in tags
        ita = ita or "i" in tags
        if "sup" in tags or "sub" in tags:
            tam = tam * 0.65
        px = max(int(round(tam * self.zoom)), 4)
        nome = f"F|{fam}|{px}|{int(neg)}|{int(ita)}"
        if nome not in self._ftags:
            self.txt.tag_configure(nome, font=tkfont.Font(family=fam, size=px, weight="bold" if neg else "normal",
                                                          slant="italic" if ita else "roman"))
            self._ftags.add(nome)
        return nome

    def _render(self, a="1.0", b="end"):
        t = self.txt
        segs = [(idx, len(v)) for k, v, idx in t.dump(a, b, text=True) if k == "text"]
        for nome in self._ftags:
            t.tag_remove(nome, a, b)
        for idx, n in segs:
            t.tag_add(self._ftag(t.tag_names(idx)), idx, f"{idx}+{n}c")

    # ------------------------------------------------------------------ parágrafos
    def _linha(self, idx="insert") -> int:
        return int(self.txt.index(idx).split(".")[0])

    def _ultima_linha(self) -> int:
        return int(self.txt.index("end-1c").split(".")[0])

    def _ptags(self, l: int) -> dict:
        tags = self.txt.tag_names(f"{l}.end")
        p = {"est": "normal", "al": "left", "lista": None, "recuo": 0}
        for t in tags:
            for pref in PREF_PAR:
                if t.startswith(pref):
                    v = t[len(pref):]
                    p[pref[:-1]] = int(v) if pref == "recuo:" else v
        return p

    def _tags_par(self, p: dict) -> tuple:
        tags = [f"est:{p['est']}", f"al:{p['al']}", f"recuo:{p['recuo']}",
                self._tag_margem(p["recuo"], p["lista"], p["est"] == "citacao")]
        if p["lista"]:
            tags.append(f"lista:{p['lista']}")
        return tuple(tags)

    def _aplicar_par(self, l: int, **mudancas) -> None:
        p = self._ptags(l)
        p.update(mudancas)
        ini, fim = f"{l}.0", f"{l + 1}.0"
        for t in self.txt.tag_names():
            if t.startswith(PREF_PAR) or t.startswith("M|"):
                self.txt.tag_remove(t, ini, fim)
        for t in self._tags_par(p):
            self.txt.tag_add(t, ini, fim)

    def _linhas_sel(self) -> range:
        if self.txt.tag_ranges("sel"):
            return range(self._linha("sel.first"), self._linha("sel.last") + 1)
        return range(self._linha(), self._linha() + 1)

    def _prefixo(self, l: int) -> tuple[str, str] | None:
        r = self.txt.tag_nextrange("prefixo", f"{l}.0", f"{l}.end")
        return (str(r[0]), str(r[1])) if r and self._linha(r[0]) == l else None

    def _definir_lista(self, l: int, tipo: str | None) -> None:
        pre = self._prefixo(l)
        if pre:
            self.txt.delete(*pre)
        self._aplicar_par(l, lista=tipo)
        if tipo:
            p = self._ptags(l)
            self.txt.insert(f"{l}.0", "•\t" if tipo == "marcador" else "1.\t", ("prefixo",) + self._tags_par(p))
            self._render(f"{l}.0", f"{l}.end")

    def _renumerar(self) -> None:
        n = 0
        for l in range(1, self._ultima_linha() + 1):
            p = self._ptags(l)
            if p["lista"] == "numero":
                n += 1
                pre = self._prefixo(l)
                esperado = f"{n}.\t"
                if pre and self.txt.get(*pre) != esperado:
                    tags = self.txt.tag_names(pre[0])
                    self.txt.delete(*pre)
                    self.txt.insert(f"{l}.0", esperado, tags)
            else:
                n = 0

    def _normalizar(self, l: int) -> None:
        """Depois de juntar/colar linhas: o parágrafo inteiro fica com um só formato de parágrafo."""
        if l < 1 or l > self._ultima_linha():
            return
        primeiro = self.txt.tag_names(f"{l}.0")
        p = {"est": "normal", "al": "left", "lista": None, "recuo": 0}
        fonte = primeiro if any(t.startswith("est:") for t in primeiro) else self.txt.tag_names(f"{l}.end")
        for t in fonte:
            for pref in PREF_PAR:
                if t.startswith(pref):
                    v = t[len(pref):]
                    p[pref[:-1]] = int(v) if pref == "recuo:" else v
        self._aplicar_par(l, **p)
        if p["lista"] and not self._prefixo(l):
            self._definir_lista(l, p["lista"])

    # ================================================================== digitação
    def _tags_digitar(self) -> tuple:
        p = self._ptags(self._linha())
        return tuple(self.fmt) + self._tags_par(p)

    def _tecla(self, e):
        ctrl = bool(e.state & 0x4) and not bool(e.state & 0x20000)
        if ctrl:
            return None
        if e.keysym in ("Return", "KP_Enter"):
            self._enter()
            return "break"
        if e.keysym == "BackSpace":
            return self._backspace()
        if e.keysym == "Delete":
            self.after_idle(self._depois_apagar)
            self._modificado()
            return None
        if e.keysym == "Tab":
            if self._ptags(self._linha())["lista"]:
                self.recuar(-1 if e.state & 0x1 else 1)
                return "break"
            self._digitar("\t")
            return "break"
        if e.char and e.char.isprintable():
            self._digitar(e.char)
            return "break"
        return None

    def _digitar(self, texto: str) -> None:
        t = self.txt
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        if "prefixo" in t.tag_names("insert") and self._prefixo(self._linha()):
            t.mark_set("insert", self._prefixo(self._linha())[1])
        ini = t.index("insert")
        t.insert("insert", texto, self._tags_digitar())
        self._render(ini, "insert")
        t.see("insert")
        self._modificado()

    def _enter(self):
        t = self.txt
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        l = self._linha()
        p = self._ptags(l)
        pre = self._prefixo(l)
        resto = t.get(pre[1] if pre else f"{l}.0", f"{l}.end")
        if p["lista"] and not resto.strip():
            self._definir_lista(l, None)          # Enter em item vazio: sai da lista
            self._renumerar()
            self._modificado()
            return
        no_fim = t.compare("insert", "==", f"{l}.end")
        t.insert("insert", "\n", self._tags_par(p))
        nova = l + 1
        if p["est"] != "normal" and no_fim:
            self._aplicar_par(nova, est="normal")
        else:
            self._aplicar_par(nova)
        if p["lista"]:
            self._definir_lista(nova, p["lista"])
            t.mark_set("insert", self._prefixo(nova)[1])
            self._renumerar()
        t.see("insert")
        self._modificado()

    def _backspace(self):
        t = self.txt
        if t.tag_ranges("sel"):
            self.after_idle(self._depois_apagar)
            self._modificado()
            return None
        l = self._linha()
        pre = self._prefixo(l)
        if pre and t.compare("insert", "<=", pre[1]):
            self._definir_lista(l, None)
            self._renumerar()
            self._modificado()
            return "break"
        self.after_idle(self._depois_apagar)
        self._modificado()
        return None

    def _depois_apagar(self):
        l = self._linha()
        self._normalizar(l)
        self._renumerar()
        self._info_depois()

    def _colar(self):
        try:
            texto = self.clipboard_get()
        except tk.TclError:
            return
        texto = texto.replace("\r\n", "\n")
        linhas = texto.split("\n")
        for k, linha in enumerate(linhas):
            if k:
                self._enter()
            self._digitar(linha) if linha else None
        self._renumerar()

    def _selecionar_tudo(self):
        self.txt.tag_add("sel", "1.0", "end-1c")

    def _desfazer(self):
        try:
            self.txt.edit_undo()
        except tk.TclError:
            pass
        self._render()

    def _refazer(self):
        try:
            self.txt.edit_redo()
        except tk.TclError:
            pass
        self._render()

    def _cursor_mudou(self):
        t = self.txt
        l = self._linha()
        pre = self._prefixo(l)
        ref = "insert"
        if t.compare("insert", ">", f"{l}.0") and not (pre and t.compare("insert", "<=", pre[1])):
            ref = "insert -1c"
        tags = t.tag_names(ref)
        self.fmt = {x for x in tags if x in TAGS_CHAR or x.startswith(PREF_CHAR)}
        self._atualizar_barra()
        self._info_depois()

    def _atualizar_barra(self):
        p = self._ptags(self._linha())
        self.var_estilo.set(D.NOMES_ESTILO.get(p["est"], "Normal"))
        fam, tam = D.ESTILOS.get(p["est"], D.ESTILOS["normal"])[:2]
        for x in self.fmt:
            if x.startswith("fam:"):
                fam = x[4:]
            elif x.startswith("tam:"):
                tam = float(x[4:])
        self.var_fonte.set(fam)
        self.var_tam.set(str(int(tam)) if float(tam) == int(tam) else str(tam).replace(".", ","))
        for k, b in self.btn_fmt.items():
            ativo = k in self.fmt or (k == "b" and D.ESTILOS.get(p["est"], D.ESTILOS["normal"])[2])
            b.configure(relief="sunken" if ativo else "flat", bg="#c7d2fe" if ativo else "#f8fafc")

    _info_id = None

    def _info_depois(self):
        if self._info_id:
            self.after_cancel(self._info_id)
        self._info_id = self.after(400, self._info)

    def _info(self):
        texto = self.txt.get("1.0", "end-1c")
        palavras = len(texto.split())
        pags = max(1, -(-palavras // 380))
        linha, col = self.txt.index("insert").split(".")
        self.lbl_info.configure(text=f"Linha {linha}, coluna {int(col) + 1}   ·   {palavras} palavra(s)   ·   "
                                     f"{len(texto)} caractere(s)   ·   ≈ {pags} página(s)   ·   Zoom {int(self.zoom * 100)}%")

    def _modificado(self):
        if not self.modificado:
            self.modificado = True
            self._titulo()
        self._info_depois()

    def _titulo(self):
        nome = os.path.basename(self.caminho) if self.caminho else "Documento sem nome"
        self.lbl_arquivo.configure(text=("● " if self.modificado else "") + nome)

    # ================================================================== formatação
    def _intervalo(self):
        if self.txt.tag_ranges("sel"):
            return self.txt.index("sel.first"), self.txt.index("sel.last")
        return None

    def alternar(self, chave: str) -> None:
        iv = self._intervalo()
        if not iv:
            self.fmt ^= {chave}
            if chave in ("sup", "sub") and chave in self.fmt:
                self.fmt.discard("sub" if chave == "sup" else "sup")
            self._atualizar_barra()
            return
        a, b = iv
        todos = all(chave in self.txt.tag_names(idx) for k, v, idx in self.txt.dump(a, b, text=True)
                    if k == "text" and v.strip() and "prefixo" not in self.txt.tag_names(idx))
        if todos:
            self.txt.tag_remove(chave, a, b)
        else:
            if chave in ("sup", "sub"):
                self.txt.tag_remove("sub" if chave == "sup" else "sup", a, b)
            self.txt.tag_add(chave, a, b)
        self._render(a, b)
        self._modificado()
        self._atualizar_barra()

    def definir(self, pref: str, valor) -> None:
        """Fonte (fam), tamanho (tam), cor ou marca-texto do trecho selecionado ou do que vai ser digitado."""
        p = pref + ":"
        nome = self._tag_cor(p, valor) if pref in ("cor", "marca") else f"{p}{valor}"
        iv = self._intervalo()
        if not iv:
            self.fmt = {x for x in self.fmt if not x.startswith(p)}
            if valor:
                self.fmt.add(nome)
        if iv:
            a, b = iv
            for t in self.txt.tag_names():
                if t.startswith(p):
                    self.txt.tag_remove(t, a, b)
            if valor:
                self.txt.tag_add(nome, a, b)
            self._render(a, b)
            self._modificado()
        self.txt.focus_set()

    def _tam_escolhido(self):
        try:
            v = float(self.var_tam.get().replace(",", "."))
        except ValueError:
            return
        if 1 <= v <= 400:
            self.definir("tam", f"{v:g}")

    def _cor(self):
        c = colorchooser.askcolor(title="Cor da letra", parent=self)[1]
        if c:
            self.b_cor.configure(fg=c)
            self.definir("cor", c)

    def _marca(self):
        m = tk.Menu(self, tearoff=0)
        for nome, cor in (("Amarelo", "#ffff00"), ("Verde", "#00ff00"), ("Azul-claro", "#00ffff"),
                          ("Rosa", "#ff00ff"), ("Cinza", "#c0c0c0")):
            m.add_command(label=f"■ {nome}", foreground=cor if cor != "#ffff00" else "#b59f00",
                          command=lambda c=cor: self.definir("marca", c))
        m.add_separator()
        m.add_command(label="Sem marca-texto", command=lambda: self.definir("marca", None))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def limpar_formatacao(self):
        iv = self._intervalo()
        self.fmt = set()
        if iv:
            a, b = iv
            for t in self.txt.tag_names():
                if t in TAGS_CHAR or t.startswith(PREF_CHAR):
                    self.txt.tag_remove(t, a, b)
            self._render(a, b)
            self._modificado()
        self._atualizar_barra()

    def estilo(self, est: str) -> None:
        for l in self._linhas_sel():
            self._aplicar_par(l, est=est)
            self._render(f"{l}.0", f"{l}.end")
        self._modificado()
        self.txt.focus_set()

    def alinhar(self, al: str) -> None:
        for l in self._linhas_sel():
            self._aplicar_par(l, al=al)
        self._modificado()

    def lista(self, tipo: str) -> None:
        linhas = list(self._linhas_sel())
        todas = all(self._ptags(l)["lista"] == tipo for l in linhas)
        for l in linhas:
            self._definir_lista(l, None if todas else tipo)
        self._renumerar()
        self._modificado()
        self.txt.focus_set()

    def recuar(self, d: int) -> None:
        for l in self._linhas_sel():
            r = max(0, min(8, self._ptags(l)["recuo"] + d))
            self._aplicar_par(l, recuo=r)
        self._modificado()

    # ================================================================== inserir
    def _linha_propria(self):
        """Garante o cursor numa linha vazia própria (para tabela, imagem, quebra)."""
        t = self.txt
        l = self._linha()
        if t.get(f"{l}.0", f"{l}.end").strip():
            t.mark_set("insert", f"{l}.end")
            self._enter()
            if self._ptags(self._linha())["lista"]:
                self._definir_lista(self._linha(), None)

    def inserir_tabela(self, linhas: list[list[str]] | None = None, cabecalho: bool = True):
        if linhas is None:
            dim = simpledialog.askstring(TITULO, "Tamanho da tabela (linhas x colunas), ex.: 4x3:", parent=self,
                                         initialvalue="4x3")
            if not dim:
                return
            try:
                nl, nc = (int(x) for x in dim.lower().replace(" ", "").split("x"))
                if not (1 <= nl <= 200 and 1 <= nc <= 20):
                    raise ValueError
            except ValueError:
                messagebox.showwarning(TITULO, "Use o formato linhas x colunas, ex.: 4x3 (até 200 x 20).", parent=self)
                return
            linhas = [[""] * nc for _ in range(nl)]
        self._linha_propria()
        tab = TabelaEmbutida(self.txt, self, linhas, cabecalho)
        self.txt.window_create("insert", window=tab, padx=2, pady=4)
        self._embutidos[str(tab)] = ("tabela", tab)
        self._enter()
        self._modificado()
        return tab

    def inserir_imagem(self, caminho: str | None = None, dados: bytes | None = None, largura_cm: float | None = None):
        if dados is None:
            caminho = caminho or filedialog.askopenfilename(title="Escolher imagem", parent=self, filetypes=[
                ("Imagens", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("Todos", "*.*")])
            if not caminho:
                return
            with open(caminho, "rb") as f:
                dados = f.read()
        from PIL import Image, ImageTk
        im = Image.open(io.BytesIO(dados))
        larg_util_cm = D.tamanho_pagina(self.config_doc)[0] - sum(self.config_doc["margens"][2:])
        largura_cm = min(largura_cm or im.width / 96 * 2.54, larg_util_cm)
        px = int(largura_cm * PX_CM * self.zoom)
        alt = int(im.height * px / im.width)
        foto = ImageTk.PhotoImage(im.convert("RGBA").resize((max(px, 1), max(alt, 1)), Image.LANCZOS))
        self._linha_propria()
        nome = self.txt.image_create("insert", image=foto, padx=2, pady=4)
        self._imgs[nome] = (foto, dados, largura_cm)
        self._enter()
        self._modificado()

    def inserir_quebra(self):
        self._linha_propria()
        lbl = tk.Label(self.txt, text="·······························  quebra de página  ·······························",
                       bg="white", fg="#9ca3af", font=("Segoe UI", 8))
        self.txt.window_create("insert", window=lbl)
        self._embutidos[str(lbl)] = ("quebra", lbl)
        self._enter()
        self._modificado()

    def _remover_embutido(self, w):
        idx = self.txt.index(w)
        self.txt.delete(idx)
        self._embutidos.pop(str(w), None)
        self._modificado()

    def inserir_data(self):
        from ui_desktop import MESES
        d = dt.date.today()
        self._digitar(f"{d.day} de {MESES[d.month - 1]} de {d.year}")

    def _simbolos(self):
        m = tk.Menu(self, tearoff=0)
        for s, nome in (("©", "copyright"), ("®", "registrado"), ("™", "marca"), ("°", "grau"), ("§", "parágrafo"),
                        ("€", "euro"), ("£", "libra"), ("±", "mais ou menos"), ("×", "vezes"), ("÷", "dividir"),
                        ("≤", "menor ou igual"), ("≥", "maior ou igual"), ("≠", "diferente"), ("→", "seta"),
                        ("✓", "certo"), ("✗", "errado"), ("•", "marcador"), ("—", "travessão"), ("…", "reticências"),
                        ("ª", "ordinal feminino"), ("º", "ordinal masculino"), ("½", "meio"), ("¼", "um quarto")):
            m.add_command(label=f"{s}   {nome}", command=lambda s=s: self._digitar(s))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _menu_contexto(self, e):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Recortar", command=lambda: self.txt.event_generate("<<Cut>>"))
        m.add_command(label="Copiar", command=lambda: self.txt.event_generate("<<Copy>>"))
        m.add_command(label="Colar", command=self._colar)
        m.add_separator()
        m.add_command(label="Negrito", command=lambda: self.alternar("b"))
        m.add_command(label="Itálico", command=lambda: self.alternar("i"))
        m.add_command(label="Limpar formatação", command=self.limpar_formatacao)
        m.tk_popup(e.x_root, e.y_root)

    # ================================================================== página
    def _orientacao(self, o):
        self.config_doc["orientacao"] = o
        self._ajustar_pagina()
        self._modificado()

    def configurar_pagina(self):
        j = tk.Toplevel(self)
        j.title("Configurar página")
        j.transient(self.winfo_toplevel())
        j.resizable(False, False)
        f = ttk.Frame(j, padding=14)
        f.pack(fill="both")
        c = self.config_doc
        v_tam = tk.StringVar(value=c["tamanho"])
        v_ori = tk.StringVar(value=c["orientacao"])
        ttk.Label(f, text="Papel:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(f, textvariable=v_tam, values=list(D.TAMANHOS), state="readonly", width=10).grid(
            row=0, column=1, sticky="w", pady=3)
        ttk.Label(f, text="Orientação:").grid(row=1, column=0, sticky="w")
        ttk.Combobox(f, textvariable=v_ori, values=["retrato", "paisagem"], state="readonly", width=10).grid(
            row=1, column=1, sticky="w", pady=3)
        vm = []
        for i, nome in enumerate(("Margem superior (cm):", "Margem inferior (cm):", "Margem esquerda (cm):",
                                  "Margem direita (cm):")):
            ttk.Label(f, text=nome).grid(row=2 + i, column=0, sticky="w")
            v = tk.StringVar(value=str(c["margens"][i]).replace(".", ","))
            ttk.Entry(f, textvariable=v, width=8).grid(row=2 + i, column=1, sticky="w", pady=2)
            vm.append(v)
        v_cab = tk.StringVar(value=c.get("cabecalho", ""))
        v_rod = tk.StringVar(value=c.get("rodape", ""))
        v_num = tk.BooleanVar(value=c.get("numerar", True))
        ttk.Label(f, text="Cabeçalho (topo de toda página):").grid(row=6, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(f, textvariable=v_cab, width=46).grid(row=7, column=0, columnspan=2, sticky="w")
        ttk.Label(f, text="Rodapé (pé de toda página):").grid(row=8, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(f, textvariable=v_rod, width=46).grid(row=9, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(f, text="Numerar as páginas («Página 1 de 5» no rodapé)", variable=v_num).grid(
            row=10, column=0, columnspan=2, sticky="w", pady=6)

        def ok():
            try:
                margens = [float(v.get().replace(",", ".")) for v in vm]
                if any(m < 0 or m > 8 for m in margens):
                    raise ValueError
            except ValueError:
                messagebox.showwarning(TITULO, "Margens devem ser números entre 0 e 8 cm.", parent=j)
                return
            c.update(tamanho=v_tam.get(), orientacao=v_ori.get(), margens=margens, cabecalho=v_cab.get().strip(),
                     rodape=v_rod.get().strip(), numerar=v_num.get())
            self._ajustar_pagina()
            self._modificado()
            j.destroy()
        ttk.Button(f, text="OK", command=ok, style="Grande.TButton").grid(row=11, column=1, sticky="e")
        self._dialogo_config = j

    def definir_zoom(self, z: float) -> None:
        self.zoom = z
        self.var_zoom.set(f"{int(z * 100)}%")
        doc = self.para_doc()
        mod = self.modificado
        self.carregar(doc, manter_caminho=True)
        self.modificado = mod
        self._titulo()
        self._ajustar_pagina()

    # ================================================================== localizar
    def localizar(self, substituir: bool):
        j = tk.Toplevel(self)
        j.title("Substituir" if substituir else "Localizar")
        j.transient(self.winfo_toplevel())
        j.resizable(False, False)
        f = ttk.Frame(j, padding=12)
        f.pack()
        v_busca, v_troca = tk.StringVar(), tk.StringVar()
        v_mai = tk.BooleanVar(value=False)
        if self._intervalo():
            v_busca.set(self.txt.get(*self._intervalo())[:60])
        ttk.Label(f, text="Procurar:").grid(row=0, column=0, sticky="w")
        e = ttk.Entry(f, textvariable=v_busca, width=34)
        e.grid(row=0, column=1, pady=3)
        if substituir:
            ttk.Label(f, text="Trocar por:").grid(row=1, column=0, sticky="w")
            ttk.Entry(f, textvariable=v_troca, width=34).grid(row=1, column=1, pady=3)
        ttk.Checkbutton(f, text="Diferenciar maiúsculas", variable=v_mai).grid(row=2, column=1, sticky="w")
        lbl = ttk.Label(f, text="", foreground="#6b7280")
        lbl.grid(row=4, column=0, columnspan=3, sticky="w")
        bts = ttk.Frame(f)
        bts.grid(row=0, column=2, rowspan=3, padx=(8, 0), sticky="n")

        def marcar():
            self.txt.tag_remove("achado", "1.0", "end")
            n, pos = 0, "1.0"
            termo = v_busca.get()
            while termo:
                pos = self.txt.search(termo, pos, "end", nocase=not v_mai.get())
                if not pos:
                    break
                fim = f"{pos}+{len(termo)}c"
                self.txt.tag_add("achado", pos, fim)
                pos, n = fim, n + 1
            return n

        def proximo():
            termo = v_busca.get()
            if not termo:
                return
            pos = self.txt.search(termo, "insert+1c" if self._intervalo() else "insert", "end",
                                  nocase=not v_mai.get()) or self.txt.search(termo, "1.0", "end",
                                                                               nocase=not v_mai.get())
            n = marcar()
            if not pos:
                lbl.configure(text="Não encontrado.")
                return
            self.txt.tag_remove("sel", "1.0", "end")
            self.txt.tag_add("sel", pos, f"{pos}+{len(termo)}c")
            self.txt.mark_set("insert", f"{pos}+{len(termo)}c")
            self.txt.see(pos)
            lbl.configure(text=f"{n} ocorrência(s) no documento.")

        def trocar():
            iv = self._intervalo()
            if iv and (self.txt.get(*iv) == v_busca.get() or
                       (not v_mai.get() and self.txt.get(*iv).lower() == v_busca.get().lower())):
                tags = tuple(t for t in self.txt.tag_names(iv[0]) if t not in ("sel", "achado"))
                self.txt.delete(*iv)
                self.txt.insert(iv[0], v_troca.get(), tags)
                self._modificado()
            proximo()

        def trocar_todos():
            termo, novo, n, pos = v_busca.get(), v_troca.get(), 0, "1.0"
            while termo:
                pos = self.txt.search(termo, pos, "end", nocase=not v_mai.get())
                if not pos:
                    break
                tags = tuple(t for t in self.txt.tag_names(pos) if t not in ("sel", "achado"))
                self.txt.delete(pos, f"{pos}+{len(termo)}c")
                self.txt.insert(pos, novo, tags)
                pos, n = f"{pos}+{len(novo)}c", n + 1
            self._render()
            if n:
                self._modificado()
            lbl.configure(text=f"{n} troca(s) feita(s).")
            return n
        ttk.Button(bts, text="Próximo", command=proximo).pack(fill="x")
        if substituir:
            ttk.Button(bts, text="Trocar", command=trocar).pack(fill="x", pady=2)
            ttk.Button(bts, text="Trocar todos", command=trocar_todos).pack(fill="x")
        e.bind("<Return>", lambda _: proximo())
        e.focus_set()
        j.bind("<Destroy>", lambda _: self.txt.tag_remove("achado", "1.0", "end") if self.winfo_exists() else None)
        j.proximo, j.trocar_todos, j.v_busca, j.v_troca, j.lbl = proximo, trocar_todos, v_busca, v_troca, lbl
        self._dialogo_busca = j
        return j

    def contar(self):
        doc = self.para_doc()
        texto = D.texto_puro(doc)
        pars = sum(1 for b in doc["blocos"] if b["tipo"] == "par" and any(r["t"].strip() for r in b["runs"]))
        palavras = len(texto.split())
        messagebox.showinfo(TITULO, f"Palavras: {palavras}\nCaracteres (com espaços): {len(texto)}\n"
                                    f"Caracteres (sem espaços): {len(''.join(texto.split()))}\nParágrafos: {pars}\n"
                                    f"Tabelas: {sum(1 for b in doc['blocos'] if b['tipo'] == 'tabela')}\n"
                                    f"Imagens: {sum(1 for b in doc['blocos'] if b['tipo'] == 'imagem')}\n"
                                    f"Páginas (estimativa): {max(1, -(-palavras // 380))}", parent=self)

    # ================================================================== documento <-> tela
    def para_doc(self) -> dict:
        t = self.txt
        blocos = []
        for l in range(1, self._ultima_linha() + 1):
            p = self._ptags(l)
            par = {"tipo": "par", "estilo": p["est"], "al": p["al"], "lista": p["lista"], "recuo": p["recuo"],
                   "runs": []}
            teve_embutido = False
            for k, v, idx in t.dump(f"{l}.0", f"{l}.end", text=True, image=True, window=True):
                if k == "text":
                    tags = t.tag_names(idx)
                    if "prefixo" in tags:
                        continue
                    r = D.run(v)
                    for x in tags:
                        if x in TAGS_CHAR:
                            r[x] = True
                        elif x.startswith("fam:"):
                            r["fam"] = x[4:]
                        elif x.startswith("tam:"):
                            r["tam"] = float(x[4:])
                        elif x.startswith("cor:"):
                            r["cor"] = x[4:]
                        elif x.startswith("marca:"):
                            r["marca"] = x[6:]
                    ant = par["runs"][-1] if par["runs"] else None
                    if ant and {a: b for a, b in ant.items() if a != "t"} == {a: b for a, b in r.items() if a != "t"}:
                        ant["t"] += v
                    else:
                        par["runs"].append(r)
                else:
                    teve_embutido = True
                    if par["runs"]:
                        blocos.append(par)
                        par = dict(par, runs=[])
                    if k == "image" and v in self._imgs:
                        _, dados, larg = self._imgs[v]
                        blocos.append({"tipo": "imagem", "dados": dados, "largura_cm": round(larg, 2)})
                    elif k == "window" and v in self._embutidos:
                        tipo, w = self._embutidos[v]
                        if tipo == "tabela":
                            blocos.append({"tipo": "tabela", "linhas": w.dados(), "cabecalho": w.cabecalho})
                        else:
                            blocos.append({"tipo": "quebra"})
            if par["runs"] or not teve_embutido:
                blocos.append(par)
        while len(blocos) > 1 and blocos[-1]["tipo"] == "par" and not blocos[-1]["runs"] and not blocos[-1]["lista"]:
            blocos.pop()
        return {"config": dict(self.config_doc), "blocos": blocos}

    def carregar(self, doc: dict, manter_caminho: bool = False) -> None:
        t = self.txt
        for nome, (tipo, w) in list(self._embutidos.items()):
            w.destroy()
        self._embutidos.clear()
        self._imgs.clear()
        t.delete("1.0", "end")
        self.config_doc = dict(D.config_padrao(), **(doc.get("config") or {}))
        blocos = doc.get("blocos") or [D.paragrafo("")]
        for k, b in enumerate(blocos):
            l = self._linha("end-1c")
            if b["tipo"] == "par":
                p = {"est": b.get("estilo", "normal"), "al": b.get("al", "left"), "lista": b.get("lista"),
                     "recuo": int(b.get("recuo", 0))}
                ptags = self._tags_par(p)
                for r in b["runs"]:
                    tags = [x for x in TAGS_CHAR if r.get(x)]
                    if r.get("fam"):
                        tags.append(f"fam:{r['fam']}")
                    if r.get("tam"):
                        tags.append(f"tam:{float(r['tam']):g}")
                    if _ehcor(r.get("cor")):
                        tags.append(self._tag_cor("cor:", r["cor"]))
                    if _ehcor(r.get("marca")):
                        tags.append(self._tag_cor("marca:", r["marca"]))
                    t.insert("end-1c", r["t"], tuple(tags) + ptags)
                if k < len(blocos) - 1:
                    t.insert("end-1c", "\n", ptags)
                self._aplicar_par(l, **p)
                if p["lista"]:
                    t.insert(f"{l}.0", "•\t" if p["lista"] == "marcador" else "1.\t", ("prefixo",) + ptags)
            else:
                t.mark_set("insert", "end-1c")
                if b["tipo"] == "tabela":
                    tab = TabelaEmbutida(t, self, b["linhas"], b.get("cabecalho", True))
                    t.window_create("end-1c", window=tab, padx=2, pady=4)
                    self._embutidos[str(tab)] = ("tabela", tab)
                elif b["tipo"] == "imagem":
                    from PIL import Image, ImageTk
                    im = Image.open(io.BytesIO(b["dados"]))
                    larg = b.get("largura_cm", 10)
                    px = int(larg * PX_CM * self.zoom)
                    foto = ImageTk.PhotoImage(im.convert("RGBA").resize(
                        (max(px, 1), max(int(im.height * px / im.width), 1)), Image.LANCZOS))
                    nome = t.image_create("end-1c", image=foto, padx=2, pady=4)
                    self._imgs[nome] = (foto, b["dados"], larg)
                elif b["tipo"] == "quebra":
                    lbl = tk.Label(t, text="·······························  quebra de página  "
                                           "·······························", bg="white", fg="#9ca3af",
                                   font=("Segoe UI", 8))
                    t.window_create("end-1c", window=lbl)
                    self._embutidos[str(lbl)] = ("quebra", lbl)
                if k < len(blocos) - 1:
                    t.insert("end-1c", "\n", self._tags_par({"est": "normal", "al": "left", "lista": None,
                                                             "recuo": 0}))
                self._aplicar_par(l)
        self._render()
        self._renumerar()
        t.edit_reset()
        t.mark_set("insert", "1.0")
        if not manter_caminho:
            self.caminho = None
        self.modificado = False
        self._titulo()
        self._ajustar_pagina()
        self._cursor_mudou()

    # ================================================================== arquivos
    def pode_fechar(self) -> bool:
        if not self.modificado:
            return True
        r = messagebox.askyesnocancel(TITULO, "O documento tem alterações não salvas. Salvar antes de fechar?",
                                      parent=self)
        if r is None:
            return False
        if r:
            return self.salvar()
        return True

    def _menu_novo(self):
        import documento_modelos as M
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Documento em branco", command=lambda: self.novo(), font=("Segoe UI", 9, "bold"))
        m.add_separator()
        for nome in M.MODELOS:
            m.add_command(label=nome, command=lambda n=nome: self.novo(n))
        x = self.b_novo.winfo_rootx()
        y = self.b_novo.winfo_rooty() + self.b_novo.winfo_height()
        m.tk_popup(x, y)

    def novo(self, modelo: str | None = None) -> None:
        if not self.pode_fechar():
            return
        if modelo:
            import documento_modelos as M
            doc = M.gerar(modelo, self)
            if doc is None:
                return
        else:
            doc = D.novo()
        self.carregar(doc)
        self.status.set(f"Novo documento{f' (modelo: {modelo})' if modelo else ''}.")

    def abrir_dialogo(self):
        if not self.pode_fechar():
            return
        c = filedialog.askopenfilename(title="Abrir documento", parent=self, filetypes=[
            ("Documentos", "*.docx *.txt *.odt *.doc *.rtf"), ("Word", "*.docx"), ("Texto", "*.txt"),
            ("Todos", "*.*")])
        if c:
            self.abrir_arquivo(c, perguntar=False)

    def abrir_arquivo(self, caminho: str, perguntar: bool = True) -> None:
        if perguntar and not self.pode_fechar():
            return
        try:
            doc = D.abrir(caminho)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não consegui abrir:\n{e}", parent=self)
            return
        self.carregar(doc)
        if caminho.lower().endswith(".docx"):
            self.caminho = caminho
        self._titulo()
        try:
            import espaco
            espaco.arquivo_recente(caminho)
        except OSError:
            pass
        self.status.set(f"Aberto: {caminho}")

    def salvar(self, como: bool = False) -> bool:
        destino = self.caminho
        if como or not destino:
            destino = filedialog.asksaveasfilename(title="Salvar documento", parent=self, defaultextension=".docx",
                                                   initialfile=os.path.basename(destino or "Documento.docx"),
                                                   filetypes=[("Documento do Word", "*.docx")])
            if not destino:
                return False
        try:
            D.salvar_docx(self.para_doc(), destino)
        except PermissionError:
            messagebox.showerror(TITULO, "Não foi possível gravar: o arquivo está aberto em outro programa "
                                         "(feche o Word) ou a pasta está protegida.", parent=self)
            return False
        self.caminho = destino
        self.modificado = False
        self._titulo()
        self.status.set(f"Salvo em: {destino}")
        return True

    def _menu_exportar(self):
        m = tk.Menu(self, tearoff=0)
        for rot, ext in (("PDF (.pdf)", ".pdf"), ("Word (.docx)", ".docx"), ("Página da internet (.html)", ".html"),
                         ("Texto simples (.txt)", ".txt"), ("LibreOffice (.odt)", ".odt")):
            m.add_command(label=rot, command=lambda e=ext: self.exportar(e))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def exportar(self, ext: str, destino: str | None = None) -> str | None:
        base = os.path.splitext(os.path.basename(self.caminho or "Documento"))[0]
        destino = destino or filedialog.asksaveasfilename(title="Exportar", parent=self, defaultextension=ext,
                                                          initialfile=base + ext, filetypes=[(ext.upper(), "*" + ext)])
        if not destino:
            return None
        try:
            D.salvar(self.para_doc(), destino)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível exportar:\n{e}", parent=self)
            return None
        self.status.set(f"Exportado: {destino}")
        if messagebox.askyesno(TITULO, f"Arquivo gerado:\n{destino}\n\nAbrir agora?", parent=self):
            os.startfile(destino)  # noqa: S606
        return destino

    def imprimir(self):
        pdf = os.path.join(tempfile.mkdtemp(), "imprimir.pdf")
        D.salvar_pdf(self.para_doc(), pdf)
        try:
            os.startfile(pdf, "print")  # noqa: S606
            self.status.set("Documento enviado para a impressora padrão.")
        except OSError:
            os.startfile(pdf)  # noqa: S606
            self.status.set("Abri o PDF: use Ctrl+P no leitor para imprimir.")
