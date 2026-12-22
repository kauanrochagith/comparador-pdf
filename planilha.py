"""Planilha (estilo Excel): fórmulas em português, formatação, gráficos, várias abas e modelos prontos.
Salva em .xlsx e exporta PDF, CSV e ODS. A grade fica em planilha_grade.py."""
from __future__ import annotations

import os
import tempfile
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

import formulas as F
import graficos
import planilha_modelo as M
import ui_comum
from planilha_grade import Grade

TITULO = "GoDocs"
EMOJI = ("Segoe UI Emoji", 9)

FUNCOES_EXPLICADAS = {
    "SOMA": ("SOMA(B2:B10)", "Soma os números do intervalo."),
    "MÉDIA": ("MÉDIA(B2:B10)", "Média dos números."),
    "MÍNIMO": ("MÍNIMO(B2:B10)", "O menor valor."),
    "MÁXIMO": ("MÁXIMO(B2:B10)", "O maior valor."),
    "CONT.NÚM": ("CONT.NÚM(B2:B10)", "Quantas células têm número."),
    "CONT.VALORES": ("CONT.VALORES(A2:A10)", "Quantas células não estão vazias."),
    "SE": ('SE(B2>100;"Alto";"Baixo")', "Escolhe um resultado conforme a condição."),
    "SEERRO": ("SEERRO(A2/B2;0)", "Troca um erro por outro valor."),
    "CONT.SE": ('CONT.SE(C2:C10;"Pago")', "Conta as células que atendem ao critério."),
    "SOMASE": ('SOMASE(C2:C10;"Pago";B2:B10)', "Soma só as linhas que atendem ao critério."),
    "SOMASES": ('SOMASES(D2:D9;A2:A9;"SP";B2:B9;">10")', "Soma com vários critérios ao mesmo tempo."),
    "CONT.SES": ('CONT.SES(A2:A9;"SP";B2:B9;">10")', "Conta com vários critérios."),
    "MÉDIASE": ('MÉDIASE(A2:A9;"SP";B2:B9)', "Média só das linhas que atendem ao critério."),
    "PROCV": ("PROCV(A2;F2:H50;3;FALSO)", "Procura um código numa tabela e traz a coluna pedida."),
    "ÍNDICE": ("ÍNDICE(B2:B50;3)", "Valor que está numa posição da tabela."),
    "CORRESP": ("CORRESP(A2;F2:F50;0)", "Em que posição da lista o valor está."),
    "SOMARPRODUTO": ("SOMARPRODUTO(B2:B9;C2:C9)", "Multiplica linha a linha e soma (ex.: qtd × preço)."),
    "ARRED": ("ARRED(B2;2)", "Arredonda com o número de casas informado."),
    "HOJE": ("HOJE()", "A data de hoje."),
    "DATA": ("DATA(2026;12;31)", "Monta uma data com ano, mês e dia."),
    "FIMMÊS": ("FIMMÊS(A2;0)", "Último dia do mês (0 = mesmo mês, 1 = próximo)."),
    "DATAM": ("DATAM(A2;1)", "Soma meses a uma data."),
    "DIATRABALHOTOTAL": ("DIATRABALHOTOTAL(A2;B2)", "Dias úteis entre duas datas."),
    "PGTO": ("PGTO(2%;12;-1000)", "Parcela de um financiamento."),
    "VF": ("VF(1%;12;-100)", "Valor futuro de uma aplicação."),
    "VP": ("VP(1%;12;-100)", "Valor presente de parcelas."),
    "CONCATENAR": ('CONCATENAR(A2;" ";B2)', "Junta textos (ou use o sinal &)."),
    "ESQUERDA": ("ESQUERDA(A2;3)", "Primeiras letras do texto."),
    "DIREITA": ("DIREITA(A2;3)", "Últimas letras do texto."),
    "SUBSTITUIR": ('SUBSTITUIR(A2;"-";"")', "Troca um trecho do texto por outro."),
    "ARRUMAR": ("ARRUMAR(A2)", "Tira espaços sobrando."),
    "MAIÚSCULA": ("MAIÚSCULA(A2)", "Texto em letras maiúsculas."),
    "MAIOR": ("MAIOR(B2:B10;2)", "O 2º maior valor (ou o 3º, 4º…)."),
    "MENOR": ("MENOR(B2:B10;2)", "O 2º menor valor."),
}

AJUDA = """
@planilha
P: Monte planilhas com contas automáticas, como no Excel: fórmulas em português, cores, moeda, porcentagem, gráficos e várias abas. Salve em Excel (.xlsx) e exporte em PDF, CSV ou ODS.
1. Clique em «Novo» para começar em branco ou com um modelo pronto (orçamento, fluxo de caixa, estoque, contas…), ou em «Abrir» para usar um arquivo do Excel.
2. Clique numa célula e digite. Enter confirma e desce; Tab confirma e vai para a direita.
3. Para uma conta, comece com = (ex.: =B2*C2). Enquanto escreve a fórmula, clique nas células para incluí-las.
4. Selecione células arrastando o mouse e use a faixa de botões para formatar.
5. Clique em «Salvar» (Excel) ou «Exportar» (PDF, CSV, ODS).
D: Nas fórmulas, use ponto e vírgula entre os argumentos e vírgula nos decimais: =SE(A1>2,5;"sim";"não").
D: O $ fixa a linha ou a coluna ao copiar: =B2*$F$1 continua apontando para F1.
D: Atalhos: Ctrl+C copiar, Ctrl+V colar (funciona com o Excel), Ctrl+Z desfazer, Ctrl+Y refazer, Ctrl+D copiar para baixo, Ctrl+B negrito, Ctrl+F localizar, Delete apagar, F2 editar, Ctrl+Home início.
D: Erros: #DIV/0! é divisão por zero; #NOME? é nome de função errado; #REF! é célula que não existe mais; #CIRC! é fórmula que depende dela mesma.
D: Ao abrir um arquivo do Excel, o app traz valores, fórmulas, cores e formatos. Gráficos, macros, imagens e células mescladas do arquivo original não são carregados: para preservá-los, use «Salvar como».
- Novo: Planilha em branco ou um modelo pronto com as fórmulas feitas.
- Abrir: Abre .xlsx, .csv, .xls (com o Excel instalado) ou .ods (com o LibreOffice).
- Salvar: Grava em Excel (.xlsx). Na primeira vez pergunta o nome e a pasta.
- Salvar como: Grava uma cópia com outro nome.
- Exportar: Gera PDF, CSV, Excel ou ODS.
- Imprimir: Gera um PDF e manda para a impressora padrão.
- Desfazer: Volta a última alteração (Ctrl+Z).
- Refazer: Refaz o que foi desfeito (Ctrl+Y).
- N: Negrito nas células selecionadas.
- I: Itálico.
- S: Sublinhado.
- A: Cor da letra.
- Fundo: Cor de fundo das células.
- Bordas: Liga ou desliga a linha em volta das células.
- Limpar formato: Tira cores, negrito, formato de número e bordas.
- Esquerda: Alinha o conteúdo à esquerda.
- Centro: Centraliza o conteúdo.
- Direita: Alinha o conteúdo à direita.
- Formato: Como o número aparece: geral, número, moeda (R$), porcentagem, data ou texto (para códigos com zero na frente).
- ,00 +: Mostra mais uma casa decimal.
- ,00 −: Mostra uma casa decimal a menos (o valor guardado não muda).
- Σ Somar: Coloca a soma embaixo (ou ao lado) dos números selecionados.
- fx Funções: Lista de funções com explicação e exemplo.
- ↓ Preencher: Copia a primeira linha da seleção para baixo, ajustando as fórmulas (Ctrl+D).
- + Linha: Insere linha acima da selecionada.
- − Linha: Exclui as linhas selecionadas.
- + Coluna: Insere coluna à esquerda.
- − Coluna: Exclui as colunas selecionadas.
- A→Z: Ordena a tabela selecionada do menor para o maior pela coluna do cursor.
- Z→A: Ordena do maior para o menor.
- Gráfico: Cria um gráfico com a tabela selecionada (1ª linha = títulos, 1ª coluna = nomes).
- Ver gráficos: Mostra os gráficos desta aba, para ver, salvar como imagem ou excluir.
- Localizar: Procura um texto na aba (Ctrl+F).
- Fixar 1ª linha: Mantém a primeira linha visível ao rolar (cabeçalho).
- Ajustar larguras: Ajusta a largura das colunas ao conteúdo.
- + Aba: Cria outra folha na mesma planilha.
"""


def eh_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


class PaginaPlanilha(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai)
        self.status = status
        self.pasta = M.Pasta()
        self.i_aba = 0
        self.caminho: str | None = None
        self.modificado = False
        self._desf: list = []
        self._ref: list = []
        self._copia = None
        self._perdas: list[str] = []
        self._montar()
        self._carregar(M.Pasta())

    @property
    def aba(self) -> M.Aba:
        return self.pasta.abas[self.i_aba]

    # ================================================================== interface
    def _montar(self):
        B = ui_comum.botao
        arq = tk.Frame(self, bg="white")
        arq.pack(fill="x", padx=8, pady=(6, 0))
        self.b_novo = B(arq, "📄 Novo ▾", self.menu_novo, "Em branco ou modelo pronto", EMOJI)
        B(arq, "📂 Abrir", self.abrir_dialogo, "Abrir Excel, CSV ou ODS (Ctrl+O)", EMOJI)
        B(arq, "💾 Salvar", self.salvar, "Salvar em Excel (Ctrl+S)", EMOJI)
        B(arq, "Salvar como…", lambda: self.salvar(True), "Salvar uma cópia")
        B(arq, "⇪ Exportar ▾", self._menu_exportar, "PDF, CSV, Excel ou ODS")
        B(arq, "🖨 Imprimir", self.imprimir, "Imprimir (Ctrl+P)", EMOJI)
        B(arq, "↶ Desfazer", self.desfazer, "Ctrl+Z")
        B(arq, "↷ Refazer", self.refazer, "Ctrl+Y")
        self.lbl_arquivo = tk.Label(arq, bg="white", fg="#6b7280", font=("Segoe UI", 9))
        self.lbl_arquivo.pack(side="right", padx=8)
        nb, fl = ui_comum.faixa(self, ["Início", "Fórmulas e dados", "Gráficos e exibição"])
        nb.pack(fill="x", padx=8, pady=(4, 0))
        ini, dad, gra = fl.values()
        g = ui_comum.grupo(ini, "Fonte")
        for k, t, est, dica in (("b", "N", "bold", "Negrito (Ctrl+B)"), ("i", "I", "italic", "Itálico (Ctrl+I)"),
                                ("u", "S", "underline", "Sublinhado (Ctrl+U)")):
            B(g, t, lambda k=k: self.alternar(k), dica, ("Segoe UI", 10, est))
        B(g, "A", lambda: self._cor("cor"), "Cor da letra", ("Segoe UI", 10, "bold")).configure(fg="#c00000")
        B(g, "Fundo", lambda: self._cor("fundo"), "Cor de fundo")
        B(g, "Bordas", lambda: self.alternar("borda"), "Linha em volta das células")
        B(g, "Limpar formato", self.limpar_formato, "Tirar cores, negrito e formatos")
        g = ui_comum.grupo(ini, "Alinhamento")
        for a, t in (("left", "Esquerda"), ("center", "Centro"), ("right", "Direita")):
            B(g, t, lambda a=a: self.formatar(al=a), f"Alinhar: {t.lower()}")
        g = ui_comum.grupo(ini, "Formato do número")
        self.var_num = tk.StringVar(value="Geral")
        self.nomes_num = {"Geral": None, "Número": "numero", "Moeda (R$)": "moeda", "Porcentagem": "pct",
                          "Data": "data", "Texto": "texto"}
        cb = ttk.Combobox(g, textvariable=self.var_num, values=list(self.nomes_num), state="readonly", width=12)
        cb.pack(side="left", padx=3)
        cb.bind("<<ComboboxSelected>>", lambda e: self.formato_numero(self.nomes_num[self.var_num.get()]))
        B(g, ",00 +", lambda: self.casas(1), "Mais uma casa decimal")
        B(g, ",00 −", lambda: self.casas(-1), "Menos uma casa decimal")
        g = ui_comum.grupo(ini, "Linhas e colunas")
        B(g, "+ Linha", lambda: self.inserir("linha"), "Inserir linha acima")
        B(g, "− Linha", lambda: self.excluir("linha"), "Excluir linhas selecionadas")
        B(g, "+ Coluna", lambda: self.inserir("coluna"), "Inserir coluna à esquerda")
        B(g, "− Coluna", lambda: self.excluir("coluna"), "Excluir colunas selecionadas")
        g = ui_comum.grupo(dad, "Fórmulas")
        B(g, "Σ Somar", self.autosoma, "Soma os números selecionados")
        B(g, "fx Funções", self.escolher_funcao, "Lista de funções com explicação")
        B(g, "↓ Preencher", self.preencher, "Copiar para baixo (Ctrl+D)")
        g = ui_comum.grupo(dad, "Dados")
        B(g, "A→Z", lambda: self.ordenar(False), "Ordenar do menor para o maior")
        B(g, "Z→A", lambda: self.ordenar(True), "Ordenar do maior para o menor")
        B(g, "⌕ Localizar", self.localizar, "Procurar na aba (Ctrl+F)")
        g = ui_comum.grupo(gra, "Gráficos")
        B(g, "Gráfico", self.criar_grafico, "Criar gráfico com a seleção")
        B(g, "Ver gráficos", self.ver_graficos, "Gráficos desta aba")
        g = ui_comum.grupo(gra, "Exibição")
        B(g, "Fixar 1ª linha", self.congelar, "Cabeçalho sempre visível")
        B(g, "Ajustar larguras", self.ajustar_larguras, "Largura das colunas conforme o conteúdo")

        bf = tk.Frame(self, bg="#f1f5f9")
        bf.pack(fill="x", padx=8, pady=(4, 0))
        self.var_nome = tk.StringVar()
        e = tk.Entry(bf, textvariable=self.var_nome, width=10, justify="center", font=("Segoe UI", 9))
        e.pack(side="left", padx=4, pady=3)
        e.bind("<Return>", lambda _: self.ir_para_ref(self.var_nome.get()))
        tk.Label(bf, text="fx", bg="#f1f5f9", fg="#64748b", font=("Segoe UI", 10, "italic")).pack(side="left", padx=4)
        self.var_formula = tk.StringVar()
        self.ent_formula = tk.Entry(bf, textvariable=self.var_formula, font=("Consolas", 10))
        self.ent_formula.pack(side="left", fill="x", expand=True, padx=4, pady=3, ipady=2)
        self.ent_formula.bind("<Return>", lambda _: self._formula_confirmada())
        self.ent_formula.bind("<Escape>", lambda _: (self.grade.cancelar(), self.selecao_mudou(), self.grade.focus_set()))
        self.ent_formula.bind("<KeyRelease>", self._formula_digitada)

        rod = tk.Frame(self, bg="#f1f5f9")
        rod.pack(side="bottom", fill="x", padx=8, pady=(0, 6))
        self.f_abas = tk.Frame(rod, bg="#f1f5f9")
        self.f_abas.pack(side="left")
        self.lbl_info = tk.Label(rod, bg="#f1f5f9", fg="#334155", font=("Segoe UI", 9))
        self.lbl_info.pack(side="right", padx=8)
        meio = tk.Frame(self)
        meio.pack(fill="both", expand=True, padx=8, pady=(2, 0))
        meio.rowconfigure(0, weight=1)
        meio.columnconfigure(0, weight=1)
        self.grade = Grade(meio, self)
        self.grade.grid(row=0, column=0, sticky="nsew")
        self.sv = ttk.Scrollbar(meio, command=lambda *a: self._rolagem("l0", *a))
        self.sv.grid(row=0, column=1, sticky="ns")
        self.sh = ttk.Scrollbar(meio, orient="horizontal", command=lambda *a: self._rolagem("c0", *a))
        self.sh.grid(row=1, column=0, sticky="ew")

    def _rolagem(self, campo, acao, valor, unidade=None):
        g = self.grade
        if acao == "moveto":
            total = self._extensao()[0 if campo == "l0" else 1]
            setattr(g, campo, max(1, int(float(valor) * total) + 1))
            g.redesenhar()
        else:
            passo = int(valor) * (20 if unidade == "pages" else 1)
            g.rolar(passo, 0) if campo == "l0" else g.rolar(0, passo)

    _ext = None

    def _extensao(self):
        if self._ext is None or self._ext[0] is not self.aba:      # calcula uma vez por alteração
            self._ext = (self.aba, self.aba.usado())
        ul, uc = self._ext[1]
        g = self.grade
        return max(ul + 30, g.l0 + 40), max(uc + 6, g.c0 + 12)

    def ao_rolar(self):
        g = self.grade
        tl, tc = self._extensao()
        self.sv.set((g.l0 - 1) / tl, min((g.l0 + len(g.linhas_visiveis())) / tl, 1))
        self.sh.set((g.c0 - 1) / tc, min((g.c0 + len(g.colunas_visiveis())) / tc, 1))

    def _desenhar_abas(self):
        for w in self.f_abas.winfo_children():
            w.destroy()
        for i, a in enumerate(self.pasta.abas):
            at = i == self.i_aba
            b = tk.Button(self.f_abas, text=a.nome, relief="flat", bd=0, padx=10, pady=3, cursor="hand2",
                          bg="white" if at else "#e2e8f0", fg="#15803d" if at else "#334155",
                          font=("Segoe UI", 9, "bold" if at else "normal"), command=lambda i=i: self.trocar_aba(i))
            b.pack(side="left", padx=(0, 2), pady=2)
            b.bind("<Button-3>", lambda e, i=i: self._menu_aba(e, i))
        ui_comum.botao(self.f_abas, "+ Aba", self.nova_aba, "Criar outra folha (botão direito na aba: renomear, excluir)")

    # ================================================================== estado
    def _carregar(self, pasta: M.Pasta, caminho=None):
        self.grade.cancelar()
        self.pasta, self.i_aba, self.caminho = pasta, 0, caminho
        self._desf, self._ref, self.modificado, self._perdas = [], [], False, []
        self._inicio()
        self._tudo()

    def _inicio(self):
        g = self.grade
        g.l0 = g.c0 = 1
        g.anc = g.cur = (1, 1)

    def _tudo(self):
        self._ext = None
        self.pasta.invalidar()
        self._desenhar_abas()
        self._titulo()
        self.selecao_mudou()
        self.grade.redesenhar()

    def _titulo(self):
        self.lbl_arquivo.configure(text=("● " if self.modificado else "") + os.path.basename(
            self.caminho or "Planilha sem nome"))

    def _foto(self):
        """Cópia do estado. Os formatos nunca são alterados no lugar, por isso basta copiar os dicionários."""
        abas = []
        for a in self.pasta.abas:
            n = M.Aba(a.nome)
            n.cel, n.fmt, n.larg, n.congelar = dict(a.cel), dict(a.fmt), dict(a.larg), a.congelar
            n.graficos = [dict(x) for x in a.graficos]
            abas.append(n)
        return abas, self.i_aba

    def guardar(self):
        """Guarda o estado antes de mudar (para desfazer)."""
        self._desf.append(self._foto())
        maximo = 60 if sum(len(a.cel) for a in self.pasta.abas) < 20000 else 10
        del self._desf[:-maximo]
        self._ref.clear()

    def modificar(self):
        self._ext = None
        self.modificado = True
        self.pasta.invalidar()
        self._titulo()
        self.selecao_mudou()
        self.grade.redesenhar()

    def _restaurar(self, de, para):
        self.grade.cancelar()
        if not de:
            return
        para.append(self._foto())
        self.pasta.abas, self.i_aba = de.pop()
        self.modificado = True
        self._tudo()

    def desfazer(self):
        self._restaurar(self._desf, self._ref)

    def refazer(self):
        self._restaurar(self._ref, self._desf)

    def _alterar(self, f):
        self.grade.confirmar()
        self.guardar()
        f()
        self.modificar()

    # ================================================================== seleção e barra de fórmulas
    def ativa(self):
        """Célula ativa (numa coluna/linha inteira selecionada, a primeira)."""
        l, c = self.grade.cur
        l1, c1, _, _ = self.grade.selecao()
        return (l1 if l == M.MAX_LINHAS else l), (c1 if c == M.MAX_COLUNAS else c)

    def selecao_mudou(self):
        g = self.grade
        l1, c1, l2, c2 = g.selecao()
        l, c = self.ativa()
        self.var_nome.set(f"{F.col_letras(c)}{l}")
        if not g.editor:
            self.var_formula.set(self.aba.cel.get((l, c), ""))
        n = self.aba.fmt.get((l, c), {}).get("num")
        self.var_num.set(next((k for k, v in self.nomes_num.items() if v == n), "Geral"))
        txt = ""
        if (l1, c1) != (l2, c2):
            vals = [self.pasta.valor(self.aba, *k) for k in self._preenchidas()]
            vals = [v for v in vals if v not in (None, "")]
            ns = [float(v) for v in vals if eh_num(v)]
            txt = f"Contagem: {len(vals)}"
            if ns:
                fm = F.formatar_numero
                txt = f"Soma: {fm(sum(ns), 2)}    Média: {fm(sum(ns) / len(ns), 2)}    " + txt
        self.lbl_info.configure(text=txt)

    def _preenchidas(self):
        l1, c1, l2, c2 = self.grade.selecao()
        if (l2 - l1 + 1) * (c2 - c1 + 1) < len(self.aba.cel):
            return [k for k in self.grade.celulas() if k in self.aba.cel]
        return sorted(k for k in self.aba.cel if l1 <= k[0] <= l2 and c1 <= k[1] <= c2)

    def selecionar_tudo(self):
        ul, uc = self.aba.usado()
        self.grade.anc, self.grade.cur = (1, 1), (max(ul, 1), max(uc, 1))
        self.selecao_mudou()
        self.grade.redesenhar()

    def selecionar(self, ref: str):
        a, _, b = ref.partition(":")
        _, l, c = F.parse_ref(a)
        self.grade.ir(l, c)
        if b:
            _, l, c = F.parse_ref(b)
            self.grade.ir(l, c, True)

    def ir_para_ref(self, ref):
        try:
            self.selecionar(ref.strip().upper())
        except Exception:  # noqa: BLE001
            messagebox.showwarning(TITULO, "Digite um endereço de célula, ex.: B12 ou A1:D10.", parent=self)
        self.grade.focus_set()

    def _formula_digitada(self, e):
        if e.keysym in ("Return", "Escape", "Tab"):
            return
        g, txt = self.grade, self.ent_formula.get()
        if not g.editor:
            if txt == self.aba.cel.get(self.ativa(), ""):
                return
            pos = self.ent_formula.index("insert")
            g.editar(txt)
            self.ent_formula.focus_set()
            self.ent_formula.icursor(pos)
        elif g.editor.get() != txt:
            g.editor.delete(0, "end")
            g.editor.insert(0, txt)
            g.redesenhar()

    def _formula_confirmada(self):
        txt, g = self.var_formula.get(), self.grade
        if not g.editor:
            g.editar()
        g.editor.delete(0, "end")
        g.editor.insert(0, txt)
        g.confirmar(1, 0)

    # ================================================================== formatação
    def formatar(self, **mud):
        def f():
            for k in self.grade.celulas():
                d = dict(self.aba.fmt.get(k, {}))
                for a, v in mud.items():
                    d.pop(a, None)
                    if v not in (None, False):
                        d[a] = v
                if d:
                    self.aba.fmt[k] = d
                else:
                    self.aba.fmt.pop(k, None)
        self._alterar(f)

    def alternar(self, campo):
        todos = all(self.aba.fmt.get(k, {}).get(campo) for k in self.grade.celulas())
        self.formatar(**{campo: not todos})

    def _cor(self, campo):
        cores = {"cor": (("Azul-escuro", "#1f4e79"), ("Vermelho", "#c00000"), ("Verde", "#15803d"),
                         ("Laranja", "#ea580c"), ("Cinza", "#6b7280"), ("Branco", "#ffffff")),
                 "fundo": (("Azul-escuro", "#1f4e79"), ("Azul-claro", "#dbeafe"), ("Verde-claro", "#dcfce7"),
                           ("Amarelo", "#fef08a"), ("Laranja-claro", "#fed7aa"), ("Vermelho-claro", "#fecaca"),
                           ("Cinza-claro", "#e2e8f0"))}[campo]
        m = tk.Menu(self, tearoff=0)
        for nome, cor in cores:
            m.add_command(label=f"   {nome}   ", background=cor, foreground="white" if cor in (
                "#1f4e79", "#c00000", "#15803d", "#ea580c", "#6b7280") else "black",
                command=lambda c=cor: self.formatar(**{campo: c}))
        m.add_separator()
        m.add_command(label="Outra cor…", command=lambda: self._outra_cor(campo))
        m.add_command(label="Sem cor", command=lambda: self.formatar(**{campo: None}))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _outra_cor(self, campo):
        c = colorchooser.askcolor(parent=self)[1]
        if c:
            self.formatar(**{campo: c})

    def limpar_formato(self):
        self._alterar(lambda: [self.aba.fmt.pop(k, None) for k in self.grade.celulas()])

    def formato_numero(self, n):
        self.formatar(num=n, casas=None if n in (None, "data", "texto") else 2)
        self.grade.focus_set()

    def casas(self, d):
        def f():
            for k in self.grade.celulas():
                x = dict(self.aba.fmt.get(k, {}))
                if x.get("num") in ("data", "texto"):
                    continue
                x.setdefault("num", "numero")
                x["casas"] = max(0, min(8, x.get("casas", 2) + d))
                self.aba.fmt[k] = x
        self._alterar(f)

    # ================================================================== conteúdo
    def apagar(self):
        self._alterar(lambda: [self.aba.cel.pop(k, None) for k in self._preenchidas()])

    def copiar(self, recortar=False):
        l1, c1, l2, c2 = self.grade.selecao_usada()
        a = self.aba
        tsv = "\n".join("\t".join(self.pasta.texto(a, l, c) for c in range(c1, c2 + 1)) for l in range(l1, l2 + 1))
        self.clipboard_clear()
        self.clipboard_append(tsv)
        ks = [(l, c) for l in range(l1, l2 + 1) for c in range(c1, c2 + 1)]
        self._copia = {"tsv": tsv, "orig": (l1, c1), "dim": (l2 - l1 + 1, c2 - c1 + 1), "recortar": recortar,
                       "cel": {(l - l1, c - c1): a.cel[(l, c)] for l, c in ks if (l, c) in a.cel},
                       "fmt": {(l - l1, c - c1): a.fmt[(l, c)] for l, c in ks if (l, c) in a.fmt}}
        self.status.set("Recortado." if recortar else "Copiado. Cole aqui ou no Excel com Ctrl+V.")
        if recortar:
            self._alterar(lambda: [(a.cel.pop(k, None), a.fmt.pop(k, None)) for k in ks])

    def colar(self):
        try:
            txt = self.clipboard_get().replace("\r\n", "\n")
        except tk.TclError:
            return
        l1, c1, l2, c2 = self.grade.selecao()
        cp = self._copia
        self.grade.confirmar()
        self.guardar()
        if cp and cp["tsv"].strip("\n") == txt.strip("\n"):
            (nl, nc), (ol, oc) = cp["dim"], cp["orig"]
            rep_l = max((min(l2, l1 + 5000) - l1 + 1) // nl, 1)          # 1 célula colada num bloco preenche o bloco
            rep_c = max((min(c2, c1 + 200) - c1 + 1) // nc, 1)
            for i in range(nl * rep_l):
                for j in range(nc * rep_c):
                    k, o = (l1 + i, c1 + j), (i % nl, j % nc)
                    e = cp["cel"].get(o)
                    if e and e.startswith("=") and not cp["recortar"]:
                        try:
                            e = "=" + F.deslocar(e[1:], k[0] - ol - o[0], k[1] - oc - o[1])
                        except F.ErroFormula:
                            pass
                    self.aba.fmt.pop(k, None)
                    if o in cp["fmt"]:
                        self.aba.fmt[k] = cp["fmt"][o]
                    self.pasta.definir(self.aba, *k, e, auto_formato=False)
            nl, nc = nl * rep_l, nc * rep_c
        else:
            linhas = [x.split("\t") for x in txt.rstrip("\n").split("\n")]
            for i, lin in enumerate(linhas):
                for j, v in enumerate(lin):
                    self.pasta.definir(self.aba, l1 + i, c1 + j, v)
            nl, nc = len(linhas), max(len(x) for x in linhas)
        self.grade.anc, self.grade.cur = (l1, c1), (l1 + nl - 1, c1 + nc - 1)
        self.modificar()

    def preencher(self):
        l1, c1, l2, c2 = self.grade.selecao()
        if l2 == M.MAX_LINHAS:
            l2 = self.grade.selecao_usada()[2]
        if l1 == l2:
            self.status.set("Selecione a célula com a fórmula e as de baixo, depois clique em Preencher (Ctrl+D).")
            return

        def f():
            for c in range(c1, c2 + 1):
                e, fm = self.aba.cel.get((l1, c)), self.aba.fmt.get((l1, c))
                for l in range(l1 + 1, l2 + 1):
                    v = "=" + F.deslocar(e[1:], l - l1, 0) if e and e.startswith("=") else e
                    self.pasta.definir(self.aba, l, c, v, auto_formato=False)
                    if fm:
                        self.aba.fmt[(l, c)] = fm
        self._alterar(f)

    def _faixa_sel(self, eixo):
        l1, c1, l2, c2 = self.grade.selecao()
        return (l1, l2 - l1 + 1) if eixo == "linha" else (c1, c2 - c1 + 1)

    def inserir(self, eixo):
        i, q = self._faixa_sel(eixo)
        q = q if q <= 500 else 1
        self._alterar(lambda: self.pasta.inserir(self.aba, eixo, i, q))

    def excluir(self, eixo):
        i, q = self._faixa_sel(eixo)
        self._alterar(lambda: self.pasta.excluir(self.aba, eixo, i, q))
        self.grade.ir(*(x for x in self.grade.selecao()[:2]))

    def autosoma(self):
        l1, c1, l2, c2 = self.grade.selecao_usada()
        a = self.aba

        def num(l, c):
            return eh_num(self.pasta.valor(a, l, c))

        def por(l, c, la, ca, lb, cb):
            self.pasta.definir(a, l, c, f"=SOMA({F.col_letras(ca)}{la}:{F.col_letras(cb)}{lb})")
            o = a.fmt.get((lb, cb), {})
            if o.get("num"):
                a.fmt[(l, c)] = dict(a.fmt.get((l, c), {}), num=o["num"], casas=o.get("casas", 2))

        def f():
            if (l1, c1) == (l2, c2):              # uma célula: soma os números logo acima (ou à esquerda)
                x = l1 - 1
                while x >= 1 and num(x, c1):
                    x -= 1
                if x < l1 - 1:
                    por(l1, c1, x + 1, c1, l1 - 1, c1)
                    return
                x = c1 - 1
                while x >= 1 and num(l1, x):
                    x -= 1
                if x < c1 - 1:
                    por(l1, c1, l1, x + 1, l1, c1 - 1)
            elif l1 == l2:
                por(l1, c2 + 1, l1, c1, l1, c2)
            else:
                fim = l2 - 1 if all((l2, c) not in a.cel for c in range(c1, c2 + 1)) else l2
                for c in range(c1, c2 + 1):
                    if any(num(l, c) for l in range(l1, fim + 1)):
                        por(fim + 1, c, l1, c, fim, c)
        self._alterar(f)

    def _bloco(self):
        """Seleção; se for uma célula só, a tabela em volta dela."""
        l1, c1, l2, c2 = self.grade.selecao_usada()
        if (l1, c1) != (l2, c2):
            return l1, c1, l2, c2
        cel, mudou = self.aba.cel, True
        while mudou:
            mudou = False
            if l1 > 1 and any((l1 - 1, c) in cel for c in range(c1, c2 + 1)):
                l1, mudou = l1 - 1, True
            if any((l2 + 1, c) in cel for c in range(c1, c2 + 1)):
                l2, mudou = l2 + 1, True
            if c1 > 1 and any((l, c1 - 1) in cel for l in range(l1, l2 + 1)):
                c1, mudou = c1 - 1, True
            if any((l, c2 + 1) in cel for l in range(l1, l2 + 1)):
                c2, mudou = c2 + 1, True
        return l1, c1, l2, c2

    def ordenar(self, desc):
        self.grade.confirmar()
        l1, c1, l2, c2 = self._bloco()
        col = min(max(self.ativa()[1], c1), c2)
        p, a = self.pasta, self.aba

        def so_texto(l):
            return all(p.valor(a, l, c) is None or isinstance(p.valor(a, l, c), str) for c in range(c1, c2 + 1))
        negrito = a.fmt.get((l1, c1), {}).get("b") and not a.fmt.get((l1 + 1, c1), {}).get("b")
        cab = so_texto(l1) and (negrito or any(not so_texto(l) for l in range(l1 + 1, l2 + 1)))
        ini = l1 + 1 if cab else l1                                     # 1ª linha só de textos = cabeçalho
        if l2 <= ini:
            self.status.set("Selecione a tabela (mais de uma linha) para ordenar.")
            return

        def chave(l):
            v = p.valor(a, l, col)
            if isinstance(v, (int, float)):
                return 0, float(v), ""
            if hasattr(v, "year"):
                return 1, float(v.toordinal()), ""
            return 2, 0.0, F.sem_acento(p.texto(a, l, col)).lower()
        cheias = [l for l in range(ini, l2 + 1) if p.valor(a, l, col) not in (None, "")]
        usadas = set(cheias)
        ordem = sorted(cheias, key=chave, reverse=desc) + [l for l in range(ini, l2 + 1) if l not in usadas]

        def f():
            nc, nf = {}, {}
            for novo, velho in zip(range(ini, l2 + 1), ordem):
                for c in range(c1, c2 + 1):
                    e = a.cel.pop((velho, c), None)
                    if e is not None:
                        nc[(novo, c)] = "=" + F.deslocar(e[1:], novo - velho, 0) if e.startswith("=") else e
                    fm = a.fmt.pop((velho, c), None)
                    if fm:
                        nf[(novo, c)] = fm
            a.cel.update(nc)
            a.fmt.update(nf)
        self._alterar(f)
        self.status.set(f"Ordenado pela coluna {F.col_letras(col)} (linhas {ini} a {l2}).")

    def congelar(self):
        self._alterar(lambda: setattr(self.aba, "congelar", not self.aba.congelar))
        self.status.set("1ª linha fixada." if self.aba.congelar else "1ª linha solta.")

    def ajustar_larguras(self, colunas=None):
        def f():
            alvo = set(colunas or range(1, self.aba.usado()[1] + 1))
            larg = dict.fromkeys(alvo, 40)
            for (l, c) in self.aba.cel:
                if c in alvo:
                    fonte = self.grade.fonte(self.aba.fmt.get((l, c), {}))
                    larg[c] = max(larg[c], min(fonte.measure(self.pasta.texto(self.aba, l, c)) + 14, 420))
            self.aba.larg.update(larg)
        self._alterar(f)

    # ================================================================== abas
    def trocar_aba(self, i):
        g = self.grade
        if g.editor and not g.em_formula():       # escrevendo fórmula: pode clicar numa célula de outra aba
            g.confirmar()
        self.i_aba = i
        self._inicio()
        self._desenhar_abas()
        self.selecao_mudou()
        g.redesenhar()

    def nova_aba(self, nome=None):
        self._alterar(lambda: self.pasta.nova_aba(nome))
        self.trocar_aba(len(self.pasta.abas) - 1)

    def renomear_aba(self, i):
        a = self.pasta.abas[i]
        n = simpledialog.askstring(TITULO, "Novo nome da aba:", initialvalue=a.nome, parent=self)
        n = (n or "").strip()[:31]
        if not n or n == a.nome:
            return
        if any(x is not a and x.nome.lower() == n.lower() for x in self.pasta.abas) or set(n) & set("[]:*?/\\!'"):
            messagebox.showwarning(TITULO, "Use outro nome: esse já existe ou tem um caractere não permitido "
                                           "([ ] : * ? / \\ ! ').", parent=self)
            return
        velho, novo = a.nome.lower(), n if n.isalnum() else f"'{n}'"

        def trocar(tipo, v):
            if tipo != "ref" or "!" not in v:
                return v
            aba, r = v.split("!", 1)
            return f"{novo}!{r}" if aba.strip("'").lower() == velho else v

        def f():
            for x in self.pasta.abas:             # fórmulas que citam a aba acompanham o novo nome
                for k, e in x.cel.items():
                    if e.startswith("=") and "!" in e:
                        try:
                            x.cel[k] = "=" + "".join(trocar(t, v) for t, v in F.tokens(e[1:]))
                        except F.ErroFormula:
                            pass
            a.nome = n
        self._alterar(f)
        self._desenhar_abas()

    def excluir_aba(self, i):
        if len(self.pasta.abas) == 1:
            messagebox.showinfo(TITULO, "A planilha precisa ter pelo menos uma aba.", parent=self)
            return
        if not messagebox.askyesno(TITULO, f"Excluir a aba «{self.pasta.abas[i].nome}»?", parent=self):
            return

        def f():
            self.pasta.abas.pop(i)
            self.i_aba = min(self.i_aba, len(self.pasta.abas) - 1)
        self._alterar(f)
        self.trocar_aba(self.i_aba)

    def _menu_aba(self, e, i):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Renomear…", command=lambda: self.renomear_aba(i))
        m.add_command(label="Excluir", command=lambda: self.excluir_aba(i))
        m.tk_popup(e.x_root, e.y_root)

    # ================================================================== funções e localizar
    def escolher_funcao(self):
        j = tk.Toplevel(self)
        j.title("Funções")
        j.transient(self.winfo_toplevel())
        j.geometry("600x460")
        f = ttk.Frame(j, padding=10)
        f.pack(fill="both", expand=True)
        v = tk.StringVar()
        ttk.Label(f, text="O que você quer fazer? (ex.: soma, data, procura)").pack(anchor="w")
        ent = ttk.Entry(f, textvariable=v)
        ent.pack(fill="x", pady=4)
        rod = ttk.Frame(f)
        rod.pack(side="bottom", fill="x")
        tv = ttk.Treeview(f, columns=("d",), show="tree headings")
        tv.heading("#0", text="Função")
        tv.heading("d", text="Para que serve")
        tv.column("#0", width=160, stretch=False)
        tv.pack(fill="both", expand=True)
        lbl = ttk.Label(rod, text="Escolha uma função para ver o exemplo.", font=("Consolas", 10), foreground="#1d4ed8")
        lbl.pack(side="left", pady=6)

        def encher(*_):
            tv.delete(*tv.get_children())
            t = F.sem_acento(v.get()).lower()
            for n, (_, d) in FUNCOES_EXPLICADAS.items():
                if t in F.sem_acento(n + " " + d).lower():
                    tv.insert("", "end", iid=n, text=n, values=(d,))

        def usar(*_):
            if not tv.selection():
                return
            n = tv.selection()[0]
            j.destroy()
            g = self.grade
            if not g.editor:
                g.editar("=")
            elif not g.editor.get():
                g.editor.insert(0, "=")
            g.editor.insert("insert", n + "(")
            g.editando()
            g.editor.focus_set()
            self.status.set("Exemplo: =" + FUNCOES_EXPLICADAS[n][0])
        v.trace_add("write", encher)
        tv.bind("<<TreeviewSelect>>", lambda e: tv.selection() and lbl.configure(
            text="Exemplo:  =" + FUNCOES_EXPLICADAS[tv.selection()[0]][0]))
        tv.bind("<Double-1>", usar)
        ttk.Button(rod, text="Usar na célula", command=usar).pack(side="right")
        encher()
        ent.focus_set()
        j.tv, j.usar, j.busca = tv, usar, v
        return j

    def localizar(self, termo=None):
        termo = termo or simpledialog.askstring(TITULO, "Procurar nesta aba:", parent=self)
        if not termo:
            return None
        t = F.sem_acento(termo).lower()
        achadas = sorted(k for k in self.aba.cel if t in F.sem_acento(self.pasta.texto(self.aba, *k)).lower())
        if not achadas:
            self.status.set(f"«{termo}» não encontrado nesta aba.")
            return None
        prox = next((k for k in achadas if k > self.ativa()), achadas[0])
        self.grade.ir(*prox)
        self.status.set(f"«{termo}»: {achadas.index(prox) + 1} de {len(achadas)}. Localizar de novo vai para o próximo.")
        return prox

    # ================================================================== gráficos
    def imagem_grafico(self, g, tam=(760, 440)):
        l1, c1, l2, c2 = g["intervalo"]
        linhas = []
        for l in range(l1, l2 + 1):
            vals = [self.pasta.valor(self.aba, l, c) for c in range(c1, c2 + 1)]
            linhas.append([v if eh_num(v) and (j or c1 == c2) else self.pasta.texto(self.aba, l, c1 + j)
                           for j, v in enumerate(vals)])
        cats, series = graficos.dados_de_tabela(linhas)
        return graficos.desenhar(g["tipo"], cats, series, g.get("titulo", ""), tam)

    def criar_grafico(self):
        self.grade.confirmar()
        iv = self._bloco()
        if iv[0] == iv[2]:
            messagebox.showinfo(TITULO, "Selecione a tabela do gráfico: títulos na 1ª linha, nomes na 1ª coluna e os "
                                        "números ao lado.", parent=self)
            return None
        return self._janela_graficos({"tipo": "colunas", "titulo": "", "intervalo": iv}, novo=True)

    def ver_graficos(self):
        if not self.aba.graficos:
            messagebox.showinfo(TITULO, "Esta aba ainda não tem gráficos. Selecione uma tabela e clique em «Gráfico».",
                                parent=self)
            return None
        return self._janela_graficos(self.aba.graficos[0], novo=False)

    def _janela_graficos(self, g, novo):
        from PIL import ImageTk
        j = tk.Toplevel(self)
        j.title("Gráfico")
        j.transient(self.winfo_toplevel())
        j.grab_set()                              # a planilha não muda enquanto esta janela está aberta
        f = ttk.Frame(j, padding=10)
        f.pack()
        barra = ttk.Frame(f)
        barra.pack(fill="x")
        est = {"g": g, "pausa": False}
        v_tipo, v_tit = tk.StringVar(value=graficos.TIPOS[g["tipo"]]), tk.StringVar(value=g.get("titulo", ""))
        ttk.Label(barra, text="Tipo:").pack(side="left")
        cb = ttk.Combobox(barra, textvariable=v_tipo, values=list(graficos.TIPOS.values()), state="readonly", width=10)
        cb.pack(side="left", padx=4)
        ttk.Label(barra, text="Título:").pack(side="left", padx=(8, 0))
        ttk.Entry(barra, textvariable=v_tit, width=34).pack(side="left", padx=4)
        lbl = tk.Label(f, bg="white")
        lbl.pack(pady=8)

        def pintar():
            lbl.foto = ImageTk.PhotoImage(self.imagem_grafico(est["g"]))
            lbl.configure(image=lbl.foto)

        def mudar(*_):
            if est["pausa"]:
                return
            est["g"].update(tipo=next(k for k, n in graficos.TIPOS.items() if n == v_tipo.get()), titulo=v_tit.get())
            if not novo:
                self.modificado = True
                self._titulo()
            pintar()

        def inserir():
            def faz():
                l1, _, _, c2 = g["intervalo"]
                g["ancora"] = f"{F.col_letras(c2 + 2)}{l1 + 17 * len(self.aba.graficos)}"
                self.aba.graficos.append(g)
            j.destroy()
            self._alterar(faz)
            self.status.set("Gráfico guardado nesta aba. Ele aparece no Excel ao salvar e em «Ver gráficos».")

        def salvar_img():
            d = filedialog.asksaveasfilename(title="Salvar imagem", parent=j, defaultextension=".png",
                                             filetypes=[("Imagem PNG", "*.png")])
            if d:
                self.imagem_grafico(est["g"], (1200, 700)).save(d)
                self.status.set(f"Imagem salva: {d}")

        def outro(p):
            gs = self.aba.graficos
            est["g"] = gs[(gs.index(est["g"]) + p) % len(gs)]
            est["pausa"] = True
            v_tipo.set(graficos.TIPOS[est["g"]["tipo"]])
            v_tit.set(est["g"].get("titulo", ""))
            est["pausa"] = False
            pintar()

        def excluir():
            i = self.aba.graficos.index(est["g"])
            j.destroy()
            self._alterar(lambda: self.aba.graficos.pop(i))
        cb.bind("<<ComboboxSelected>>", mudar)
        v_tit.trace_add("write", mudar)
        rod = ttk.Frame(f)
        rod.pack(fill="x")
        if novo:
            ttk.Button(rod, text="Inserir na planilha", command=inserir, style="Grande.TButton").pack(side="right")
        else:
            ttk.Button(rod, text="◀ Anterior", command=lambda: outro(-1)).pack(side="left")
            ttk.Button(rod, text="Próximo ▶", command=lambda: outro(1)).pack(side="left", padx=4)
            ttk.Button(rod, text="Excluir gráfico", command=excluir).pack(side="right")
        ttk.Button(rod, text="Salvar como imagem…", command=salvar_img).pack(side="right", padx=6)
        pintar()
        j.inserir, j.v_tipo, j.v_tit, j.mudar = inserir, v_tipo, v_tit, mudar
        return j

    # ================================================================== arquivos
    def pode_fechar(self) -> bool:
        self.grade.confirmar()
        if not self.modificado:
            return True
        r = messagebox.askyesnocancel(TITULO, "A planilha tem alterações não salvas. Salvar antes de fechar?", parent=self)
        if r is None:
            return False
        return self.salvar() if r else True

    def menu_novo(self):
        import planilha_modelos as P
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Planilha em branco", command=self.novo, font=("Segoe UI", 9, "bold"))
        m.add_separator()
        for n in P.MODELOS:
            m.add_command(label=n, command=lambda n=n: self.novo(n))
        m.tk_popup(self.b_novo.winfo_rootx(), self.b_novo.winfo_rooty() + self.b_novo.winfo_height())

    def novo(self, modelo=None):
        if not self.pode_fechar():
            return
        if modelo:
            import planilha_modelos as P
            self._carregar(P.gerar(modelo))
            self.status.set(f"Modelo «{modelo}»: troque os exemplos pelos seus dados; as contas já estão prontas.")
        else:
            self._carregar(M.Pasta())

    def abrir_dialogo(self):
        if not self.pode_fechar():
            return
        c = filedialog.askopenfilename(title="Abrir planilha", parent=self, filetypes=[
            ("Planilhas", "*.xlsx *.xlsm *.csv *.xls *.ods"), ("Todos", "*.*")])
        if c:
            self.abrir_arquivo(c, False)

    def abrir_arquivo(self, caminho, perguntar=True):
        if perguntar and not self.pode_fechar():
            return
        try:
            p = M.abrir(caminho)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não consegui abrir:\n{e}", parent=self)
            return
        self._carregar(p, caminho if caminho.lower().endswith(".xlsx") else None)
        try:
            import espaco
            espaco.arquivo_recente(caminho)
        except OSError:
            pass
        self.status.set(f"Aberto: {caminho}")
        self._avisar_perdas(caminho)

    def _avisar_perdas(self, caminho):
        """O que existe no arquivo e o app não carrega — para a pessoa não perder nada ao salvar por cima."""
        if not caminho.lower().endswith((".xlsx", ".xlsm")):
            return
        import zipfile
        try:
            with zipfile.ZipFile(caminho) as z:
                nomes = z.namelist()
                for pref, t in (("xl/charts/", "gráficos"), ("xl/media/", "imagens"), ("xl/vbaProject", "macros"),
                                ("xl/pivotTables/", "tabelas dinâmicas"), ("xl/comments", "comentários")):
                    if any(n.startswith(pref) for n in nomes):
                        self._perdas.append(t)
                if any(b"<mergeCell " in z.read(n) for n in nomes if n.startswith("xl/worksheets/sheet")):
                    self._perdas.append("células mescladas")
        except (zipfile.BadZipFile, OSError):
            return
        if self._perdas:
            self.status.set(f"Aberto. Atenção: {', '.join(self._perdas)} do arquivo original não são carregados aqui; "
                            f"use «Salvar como» para não perdê-los.")

    def salvar(self, como=False) -> bool:
        self.grade.confirmar()
        destino = self.caminho
        if destino and not como and self._perdas:
            como = not messagebox.askyesno(
                TITULO, f"Salvar por cima vai retirar do arquivo original: {', '.join(self._perdas)}.\n\n"
                        f"Quer mesmo substituir? («Não» deixa escolher outro nome.)", parent=self)
        if como or not destino:
            destino = filedialog.asksaveasfilename(title="Salvar planilha", parent=self, defaultextension=".xlsx",
                                                   initialfile=os.path.basename(destino or "Planilha.xlsx"),
                                                   filetypes=[("Planilha do Excel", "*.xlsx")])
            if not destino:
                return False
        try:
            M.salvar_xlsx(self.pasta, destino)
        except PermissionError:
            messagebox.showerror(TITULO, "Não foi possível gravar: o arquivo está aberto em outro programa (feche o "
                                         "Excel) ou a pasta está protegida.", parent=self)
            return False
        self.caminho, self.modificado, self._perdas = destino, False, []
        self._titulo()
        self.status.set(f"Salvo em: {destino}")
        return True

    def _menu_exportar(self):
        m = tk.Menu(self, tearoff=0)
        for r, e in (("PDF (.pdf)", ".pdf"), ("CSV — só esta aba (.csv)", ".csv"), ("Excel (.xlsx)", ".xlsx"),
                     ("LibreOffice (.ods)", ".ods")):
            m.add_command(label=r, command=lambda e=e: self.exportar(e))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def exportar(self, ext, destino=None):
        self.grade.confirmar()
        base = os.path.splitext(os.path.basename(self.caminho or "Planilha"))[0]
        destino = destino or filedialog.asksaveasfilename(title="Exportar", parent=self, defaultextension=ext,
                                                          initialfile=base + ext, filetypes=[(ext.upper(), "*" + ext)])
        if not destino:
            return None
        try:
            M.salvar(self.pasta, destino, self.aba)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível exportar:\n{e}", parent=self)
            return None
        self.status.set(f"Exportado: {destino}")
        if messagebox.askyesno(TITULO, f"Arquivo gerado:\n{destino}\n\nAbrir agora?", parent=self):
            os.startfile(destino)  # noqa: S606
        return destino

    def imprimir(self):
        self.grade.confirmar()
        pdf = os.path.join(tempfile.mkdtemp(), "imprimir.pdf")
        M.salvar_pdf(self.pasta, pdf, [self.aba])
        try:
            os.startfile(pdf, "print")  # noqa: S606
            self.status.set("Enviado para a impressora padrão.")
        except OSError:
            os.startfile(pdf)  # noqa: S606
            self.status.set("Abri o PDF: use Ctrl+P no leitor para imprimir.")
