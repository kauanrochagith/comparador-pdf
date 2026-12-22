"""Calculadora: comum (com histórico e memória), financeira, porcentagem e datas."""
from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import formulas as F

TITULO = "GoDocs"

AJUDA = """
@calculadora
P: Calculadora completa dentro do app: a comum (com histórico e memória) e calculadoras prontas para o dia a dia da empresa — juros, parcelas, desconto, margem, markup, porcentagem, regra de três e contas com datas (dias corridos e úteis).
1. Escolha a aba: Comum, Financeira, Porcentagem ou Datas.
2. Na Comum, digite a conta (ex.: 1.250,00 * 3 + 10%) ou use os botões, e tecle Enter.
3. Nas outras abas, preencha os campos: o resultado aparece na hora.
D: «200 + 10%» dá 220 e «200 - 10%» dá 180, como nas calculadoras de mesa. «200 * 10%» dá 20.
D: Use vírgula para decimais (1,5) — como no Brasil. Pode digitar 1.250,00 com ponto de milhar.
D: Na Comum também funcionam funções da planilha: SOMA(10;20;30), ARRED(2,345;2), RAIZ(16).
D: Clique numa conta do histórico para reaproveitar o resultado.
D: A tabela de parcelas (Price ou SAC) pode ser exportada para o Excel.
- Visor: Mostra a conta que você está digitando. Pode digitar direto pelo teclado.
- Histórico: Lista das contas feitas. Clique numa linha para trazer o resultado de volta ao visor.
- MC: Apaga o número guardado na memória.
- MR: Traz para o visor o número guardado na memória.
- M+: Soma o resultado atual ao número da memória.
- M-: Subtrai o resultado atual do número da memória.
- C: Apaga a conta do visor.
- ⌫: Apaga o último caractere.
- √: Raiz quadrada do número do visor.
- x²: Eleva o número do visor ao quadrado.
- ±: Troca o sinal (positivo/negativo).
- 1/x: Inverso do número (1 dividido por ele).
- Copiar resultado: Copia o último resultado para colar em outro programa.
- Limpar histórico: Apaga a lista de contas feitas.
- Capital: Valor inicial aplicado ou emprestado.
- Taxa: Taxa de juros em porcentagem (ex.: 1,5 para 1,5%).
- Períodos: Quantidade de meses (ou anos, conforme a taxa).
- Aporte por período: Valor depositado todo mês (opcional).
- Valor financiado: Valor emprestado ou da compra a prazo.
- Número de parcelas: Em quantas vezes será pago.
- Sistema: Price = parcelas iguais; SAC = amortização constante (parcelas que diminuem).
- Exportar tabela para Excel: Salva a tabela parcela a parcela (juros, amortização e saldo).
- Custo: Quanto o produto custa para a empresa.
- Preço de venda: Por quanto o produto é vendido.
- Margem desejada: Margem de lucro sobre o preço de venda que você quer ter.
- Data inicial: Primeira data da conta, no formato dd/mm/aaaa.
- Data final: Última data da conta. Os dias úteis contam as duas datas.
- Somar quantos dias: Quantos dias somar à data (use número negativo para voltar no tempo).
D: Os dias úteis podem descontar os feriados nacionais e os dias sem expediente bancário (Carnaval e Corpus Christi). Feriados estaduais e municipais não entram.
"""


def _n(s: str) -> float:
    s = (s or "").strip()
    if not s:
        raise ValueError("vazio")
    return F.numero(s)


def _br(v: float, casas: int = 2) -> str:
    return F.formatar_numero(v, casas)


def _rs(v: float) -> str:
    return ("-" if v < 0 else "") + "R$ " + _br(abs(v))


def tabela_parcelas(valor: float, taxa: float, n: int, sistema: str = "Price") -> list[tuple]:
    """[(nº, parcela, juros, amortização, saldo)] — taxa em fração (0,015 = 1,5%)."""
    saldo, linhas = valor, []
    if sistema == "SAC":
        amort = valor / n
        for i in range(1, n + 1):
            juros = saldo * taxa
            saldo -= amort
            linhas.append((i, amort + juros, juros, amort, max(saldo, 0.0)))
    else:
        parcela = valor / n if taxa == 0 else valor * taxa / (1 - (1 + taxa) ** -n)
        for i in range(1, n + 1):
            juros = saldo * taxa
            amort = parcela - juros
            saldo -= amort
            linhas.append((i, parcela, juros, amort, max(saldo, 0.0)))
    return linhas


def pascoa(ano: int) -> dt.date:
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    lc = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * lc) // 451
    mes = (h + lc - 7 * m + 114) // 31
    dia = (h + lc - 7 * m + 114) % 31 + 1
    return dt.date(ano, mes, dia)


def feriados(ano: int, bancarios: bool = True) -> dict[dt.date, str]:
    """Feriados nacionais; com bancarios=True, também Carnaval e Corpus Christi (sem expediente bancário)."""
    p = pascoa(ano)
    fer = {dt.date(ano, 1, 1): "Confraternização Universal", dt.date(ano, 4, 21): "Tiradentes",
           dt.date(ano, 5, 1): "Dia do Trabalho", dt.date(ano, 9, 7): "Independência",
           dt.date(ano, 10, 12): "Nossa Senhora Aparecida", dt.date(ano, 11, 2): "Finados",
           dt.date(ano, 11, 15): "Proclamação da República", dt.date(ano, 12, 25): "Natal",
           p - dt.timedelta(days=2): "Sexta-feira Santa"}
    if ano >= 2024:
        fer[dt.date(ano, 11, 20)] = "Consciência Negra"
    if bancarios:
        fer[p - dt.timedelta(days=48)] = "Carnaval (segunda)"
        fer[p - dt.timedelta(days=47)] = "Carnaval (terça)"
        fer[p + dt.timedelta(days=60)] = "Corpus Christi"
    return fer


def dia_util(d: dt.date, com_feriados: bool = True) -> bool:
    return d.weekday() < 5 and not (com_feriados and d in feriados(d.year))


def proximo_dia_util(d: dt.date) -> dt.date:
    while not dia_util(d):
        d += dt.timedelta(days=1)
    return d


def dias_uteis(a: dt.date, b: dt.date, com_feriados: bool = False) -> int:
    if b < a:
        return -dias_uteis(b, a, com_feriados)
    n, d = 0, a
    while d <= b:
        n += dia_util(d, com_feriados)
        d += dt.timedelta(days=1)
    return n


def somar_dias_uteis(d: dt.date, n: int, com_feriados: bool = False) -> dt.date:
    passo = 1 if n >= 0 else -1
    while n:
        d += dt.timedelta(days=passo)
        if dia_util(d, com_feriados):
            n -= passo
    return d


def _data(s: str) -> dt.date:
    return dt.datetime.strptime(s.strip(), "%d/%m/%Y").date()


# calculadoras de formulário: (título, [(campo, padrão)], função(valores) -> [(rótulo, texto)], escolhas)
def _juros(v):
    c, i, n = _n(v["Capital"]), _n(v["Taxa (% ao período)"]) / 100, _n(v["Períodos"])
    ap = _n(v["Aporte por período"]) if v["Aporte por período"].strip() else 0.0
    m = c * (1 + i) ** n + (ap * (((1 + i) ** n - 1) / i) if i else ap * n)
    invest = c + ap * n
    return [("Montante final", _rs(m)), ("Total investido", _rs(invest)), ("Juros ganhos", _rs(m - invest)),
            ("Rendimento", f"{_br((m / invest - 1) * 100 if invest else 0)}%")]


def _desconto(v):
    val, p = _n(v["Valor"]), _n(v["Porcentagem (%)"])
    return [("Com desconto", _rs(val * (1 - p / 100))), ("Com acréscimo", _rs(val * (1 + p / 100))),
            ("Diferença", _rs(val * p / 100))]


def _margem(v):
    custo = _n(v["Custo"])
    out = []
    if v["Preço de venda"].strip():
        preco = _n(v["Preço de venda"])
        lucro = preco - custo
        out += [("Lucro por unidade", _rs(lucro)),
                ("Margem (sobre o preço)", f"{_br(lucro / preco * 100) if preco else '—'}%"),
                ("Markup (sobre o custo)", f"{_br(lucro / custo * 100) if custo else '—'}%"),
                ("Multiplicador (preço ÷ custo)", _br(preco / custo, 4) if custo else "—")]
    if v["Margem desejada (%)"].strip():
        m = _n(v["Margem desejada (%)"]) / 100
        if m >= 1:
            out.append(("Preço para a margem desejada", "margem precisa ser menor que 100%"))
        else:
            out.append(("Preço para a margem desejada", _rs(custo / (1 - m))))
    return out or [("", "Informe o preço de venda ou a margem desejada.")]


def _taxa(v):
    t = _n(v["Taxa (%)"]) / 100
    return [("Mensal → anual equivalente", f"{_br(((1 + t) ** 12 - 1) * 100, 4)}% ao ano"),
            ("Anual → mensal equivalente", f"{_br(((1 + t) ** (1 / 12) - 1) * 100, 4)}% ao mês")]


def _pct_de(v):
    return [("Resultado", _br(_n(v["Porcentagem (%)"]) / 100 * _n(v["do valor"]), 4).rstrip("0").rstrip(","))]


def _qual_pct(v):
    a, b = _n(v["O valor"]), _n(v["é quanto % de"])
    return [("Resultado", f"{_br(a / b * 100, 4)}%" if b else "não dá para dividir por zero")]


def _variacao(v):
    a, b = _n(v["De (valor antigo)"]), _n(v["Para (valor novo)"])
    if not a:
        return [("Variação", "o valor antigo não pode ser zero")]
    pct = (b / a - 1) * 100
    return [("Variação", f"{'+' if pct >= 0 else ''}{_br(pct, 2)}%"), ("Diferença", _br(b - a, 2)),
            ("Interpretação", "aumento" if pct > 0 else ("redução" if pct < 0 else "sem mudança"))]


def _regra3(v):
    a, b, c = _n(v["Se A"]), _n(v["corresponde a B"]), _n(v["então C"])
    if not a:
        return [("Corresponde a", "A não pode ser zero")]
    return [("Corresponde a (direta)", _br(b * c / a, 4)),
            ("Corresponde a (inversa)", _br(a * b / c, 4) if c else "—")]


def _entre_datas(v):
    a, b = _data(v["Data inicial (dd/mm/aaaa)"]), _data(v["Data final (dd/mm/aaaa)"])
    corridos = (b - a).days
    return [("Dias corridos", str(corridos)), ("Dias úteis (seg a sex, contando as duas datas)", str(dias_uteis(a, b))),
            ("Dias úteis sem os feriados nacionais e bancários", str(dias_uteis(a, b, True))),
            ("Semanas", _br(corridos / 7, 1)), ("Meses (aprox.)", _br(corridos / 30.4375, 1))]


def _somar_dias(v):
    d, n = _data(v["Data (dd/mm/aaaa)"]), int(_n(v["Somar quantos dias (negativo subtrai)"]))
    c = d + dt.timedelta(days=n)
    u = somar_dias_uteis(d, n)
    uf = somar_dias_uteis(d, n, True)
    nomes = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
    out = [("Somando dias corridos", f"{c.strftime('%d/%m/%Y')} ({nomes[c.weekday()]})"),
           ("Somando dias úteis (seg a sex)", f"{u.strftime('%d/%m/%Y')} ({nomes[u.weekday()]})"),
           ("Dias úteis sem feriados nacionais e bancários", f"{uf.strftime('%d/%m/%Y')} ({nomes[uf.weekday()]})")]
    if c in feriados(c.year):
        out.append(("Atenção", f"{c.strftime('%d/%m')} é {feriados(c.year)[c]}"))
    return out


FINANCEIRAS = [
    ("Juros compostos (aplicação)", [("Capital", "1.000,00"), ("Taxa (% ao período)", "1"), ("Períodos", "12"),
                                     ("Aporte por período", "")], _juros),
    ("Desconto e acréscimo", [("Valor", "100,00"), ("Porcentagem (%)", "10")], _desconto),
    ("Margem e markup", [("Custo", "60,00"), ("Preço de venda", "100,00"), ("Margem desejada (%)", "")], _margem),
    ("Converter taxa (mês ↔ ano)", [("Taxa (%)", "1")], _taxa),
]
PORCENTAGEM = [
    ("Quanto é X% de um valor", [("Porcentagem (%)", "15"), ("do valor", "200")], _pct_de),
    ("Um valor é quanto % do outro", [("O valor", "30"), ("é quanto % de", "200")], _qual_pct),
    ("Variação percentual (aumento/redução)", [("De (valor antigo)", "100"), ("Para (valor novo)", "120")], _variacao),
    ("Regra de três", [("Se A", "2"), ("corresponde a B", "10"), ("então C", "5")], _regra3),
]
DATAS = [
    ("Dias entre duas datas", [("Data inicial (dd/mm/aaaa)", dt.date.today().strftime("%d/%m/%Y")),
                               ("Data final (dd/mm/aaaa)", (dt.date.today() + dt.timedelta(days=30)).strftime("%d/%m/%Y"))],
     _entre_datas),
    ("Somar ou subtrair dias", [("Data (dd/mm/aaaa)", dt.date.today().strftime("%d/%m/%Y")),
                                ("Somar quantos dias (negativo subtrai)", "30")], _somar_dias),
]


class PaginaCalculadora(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai)
        self.status = status
        self.memoria = 0.0
        self.ultimo = 0.0
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=12, pady=10)
        self._comum()
        self._parcelas_e_form("Financeira", FINANCEIRAS, com_parcelas=True)
        self._parcelas_e_form("Porcentagem", PORCENTAGEM)
        self._parcelas_e_form("Datas", DATAS)

    # ------------------------------------------------------------------ comum
    def _comum(self):
        f = ttk.Frame(self.nb, padding=10)
        self.nb.add(f, text="  Comum  ")
        esq = ttk.Frame(f)
        esq.pack(side="left", fill="y")
        self.var_expr = tk.StringVar()
        self.visor = tk.Entry(esq, textvariable=self.var_expr, font=("Segoe UI", 22), justify="right", relief="flat",
                              bg="#f8fafc", width=19)
        self.visor.pack(fill="x", ipady=8)
        self.lbl_res = tk.Label(esq, text="0", font=("Segoe UI", 14), fg="#4c1d95", anchor="e")
        self.lbl_res.pack(fill="x", pady=(2, 8))
        self.visor.bind("<Return>", lambda e: self.igual())
        self.visor.bind("<KP_Enter>", lambda e: self.igual())
        self.visor.bind("<Escape>", lambda e: (self.var_expr.set(""), "break")[1])
        self.var_expr.trace_add("write", lambda *_: self._previa())
        grade = ttk.Frame(esq)
        grade.pack()
        teclas = [["MC", "MR", "M+", "M-", "C"],
                  ["√", "x²", "1/x", "(", ")"],
                  ["7", "8", "9", "÷", "⌫"],
                  ["4", "5", "6", "×", "%"],
                  ["1", "2", "3", "−", "±"],
                  ["0", "00", ",", "+", "="]]
        estilo = ttk.Style(self)
        estilo.configure("Calc.TButton", font=("Segoe UI", 13), padding=(4, 10))
        estilo.configure("CalcIgual.TButton", font=("Segoe UI", 13, "bold"), padding=(4, 10))
        for i, linha in enumerate(teclas):
            for j, t in enumerate(linha):
                ttk.Button(grade, text=t, width=5, style="CalcIgual.TButton" if t == "=" else "Calc.TButton",
                           command=lambda t=t: self.tecla(t)).grid(row=i, column=j, padx=2, pady=2, sticky="nsew")
        self.lbl_mem = ttk.Label(esq, text="", foreground="#6b7280")
        self.lbl_mem.pack(anchor="w", pady=(6, 0))
        dirt = ttk.Frame(f, padding=(16, 0, 0, 0))
        dirt.pack(side="left", fill="both", expand=True)
        ttk.Label(dirt, text="Histórico (clique para reaproveitar):", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.hist = tk.Listbox(dirt, font=("Consolas", 11), activestyle="none")
        self.hist.pack(fill="both", expand=True, pady=4)
        self.hist.bind("<<ListboxSelect>>", self._usar_hist)
        self._hist_vals: list[float] = []
        bts = ttk.Frame(dirt)
        bts.pack(fill="x")
        ttk.Button(bts, text="Copiar resultado", command=self.copiar).pack(side="left")
        ttk.Button(bts, text="Limpar histórico", command=self._limpar_hist).pack(side="left", padx=6)
        ttk.Label(dirt, text="Dica: digite direto, ex.: 1.250,00 * 3 + 10%   ou   SOMA(10;20;30)",
                  foreground="#6b7280").pack(anchor="w", pady=(6, 0))
        self.visor.focus_set()

    def _expr_py(self) -> str:
        import re
        e = self.var_expr.get().replace("×", "*").replace("÷", "/").replace("−", "-")
        # ponto de milhar (1.250,00 ou 1.250.000) sai; ponto decimal (1.5) fica
        return re.sub(r"\b\d{1,3}(?:\.\d{3})+\b(?!\.\d)", lambda m: m.group().replace(".", ""), e)

    def calcular(self, expr: str | None = None):
        import re
        expr = expr if expr is not None else self._expr_py()
        # como nas calculadoras de mesa: "200 + 10%" = 220 e "200 - 10%" = 180
        m = re.fullmatch(r"(.+?)([+-])\s*(\d+(?:[.,]\d+)?)\s*%\s*", expr)
        if m:
            base = self.calcular(m.group(1))
            if isinstance(base, float):
                p = F.numero(m.group(3)) / 100
                return base * (1 + p if m.group(2) == "+" else 1 - p)
        v = F.avaliar(expr)
        if isinstance(v, F.Erro):
            raise ValueError(v.codigo)
        return F.numero(v) if not isinstance(v, str) else v

    def _previa(self):
        if not self.var_expr.get().strip():
            self.lbl_res.configure(text="0", fg="#4c1d95")
            return
        try:
            v = self.calcular()
            self.lbl_res.configure(text="= " + (F.formatar_numero(v, None) if isinstance(v, float) else str(v)),
                                   fg="#4c1d95")
        except (ValueError, F.ErroFormula):
            self.lbl_res.configure(text="…", fg="#9ca3af")

    def igual(self):
        expr = self.var_expr.get().strip()
        if not expr:
            return
        try:
            v = self.calcular()
        except (ValueError, F.ErroFormula) as e:
            self.lbl_res.configure(text={"#DIV/0!": "Não dá para dividir por zero"}.get(str(e), "Conta incompleta"),
                                   fg="#b91c1c")
            return
        if isinstance(v, float):
            self.ultimo = v
            txt = F.formatar_numero(v, None)
            self.hist.insert(0, f"{expr} = {txt}")
            self._hist_vals.insert(0, v)
            self.var_expr.set(txt)
            self.visor.icursor("end")
            self.lbl_res.configure(text="", fg="#4c1d95")

    def tecla(self, t: str):
        e = self.var_expr.get()
        if t == "C":
            self.var_expr.set("")
        elif t == "⌫":
            self.var_expr.set(e[:-1])
        elif t == "=":
            self.igual()
        elif t in ("√", "x²", "1/x", "±"):
            try:
                v = self.calcular() if e.strip() else 0.0
            except (ValueError, F.ErroFormula):
                return
            if t == "√" and v < 0:
                self.lbl_res.configure(text="Raiz de número negativo não existe", fg="#b91c1c")
                return
            if t == "1/x" and v == 0:
                self.lbl_res.configure(text="Não dá para dividir por zero", fg="#b91c1c")
                return
            r = {"√": lambda x: x ** 0.5, "x²": lambda x: x * x, "1/x": lambda x: 1 / x, "±": lambda x: -x}[t](v)
            nome = {"√": f"√({e})", "x²": f"({e})²", "1/x": f"1/({e})", "±": f"-({e})"}[t]
            self.ultimo = r
            txt = F.formatar_numero(r, None)
            if t != "±":
                self.hist.insert(0, f"{nome} = {txt}")
                self._hist_vals.insert(0, r)
            self.var_expr.set(txt)
        elif t in ("MC", "MR", "M+", "M-"):
            if t == "MC":
                self.memoria = 0.0
            elif t == "MR":
                self.var_expr.set(e + F.formatar_numero(self.memoria, None))
            else:
                try:
                    v = self.calcular() if e.strip() else self.ultimo
                except (ValueError, F.ErroFormula):
                    return
                self.memoria += v if t == "M+" else -v
            self.lbl_mem.configure(text=f"Memória: {F.formatar_numero(self.memoria, None)}" if self.memoria else "")
        else:
            self.var_expr.set(e + {"÷": "÷", "×": "×", "−": "−"}.get(t, t))
        self.visor.focus_set()
        self.visor.icursor("end")

    def _usar_hist(self, _=None):
        s = self.hist.curselection()
        if s:
            self.var_expr.set(F.formatar_numero(self._hist_vals[s[0]], None))
            self.visor.focus_set()
            self.visor.icursor("end")

    def _limpar_hist(self):
        self.hist.delete(0, "end")
        self._hist_vals.clear()

    def copiar(self):
        self.clipboard_clear()
        self.clipboard_append(F.formatar_numero(self.ultimo, None))
        self.status.set("Resultado copiado. Cole com Ctrl+V.")

    # ------------------------------------------------------------------ calculadoras de formulário
    def _parcelas_e_form(self, aba, calculadoras, com_parcelas=False):
        f = ttk.Frame(self.nb, padding=10)
        self.nb.add(f, text=f"  {aba}  ")
        cv = tk.Canvas(f, highlightthickness=0)
        sb = ttk.Scrollbar(f, command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(fill="both", expand=True)
        interno = ttk.Frame(cv)
        jan = cv.create_window(0, 0, window=interno, anchor="nw")
        interno.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(jan, width=e.width))
        if com_parcelas:
            self._parcelas(interno)
        for titulo, campos, func in calculadoras:
            self._formulario(interno, titulo, campos, func)
        setattr(self, f"forms_{aba.lower()}", interno)

    def _formulario(self, pai, titulo, campos, func):
        lf = ttk.LabelFrame(pai, text=titulo, padding=10)
        lf.pack(fill="x", pady=6)
        vars_ = {}
        for i, (campo, padrao) in enumerate(campos):
            ttk.Label(lf, text=campo + ":").grid(row=i, column=0, sticky="w", pady=2)
            v = tk.StringVar(value=padrao)
            ttk.Entry(lf, textvariable=v, width=18).grid(row=i, column=1, sticky="w", padx=8)
            vars_[campo] = v
        res = tk.Label(lf, text="", justify="left", anchor="nw", font=("Segoe UI", 10), fg="#1e1b4b")
        res.grid(row=0, column=2, rowspan=max(len(campos), 3), sticky="nw", padx=(24, 0))

        def calc(*_):
            try:
                linhas = func({k: v.get() for k, v in vars_.items()})
                res.configure(text="\n".join(f"{a}:  {b}" if a else b for a, b in linhas), fg="#1e1b4b")
            except (ValueError, KeyError, F.ErroFormula, ZeroDivisionError, OverflowError):
                res.configure(text="Preencha os campos com números (e datas como dd/mm/aaaa).", fg="#9ca3af")
        for v in vars_.values():
            v.trace_add("write", calc)
        calc()
        lf.resultado = res
        lf.vars = vars_

    def _parcelas(self, pai):
        lf = ttk.LabelFrame(pai, text="Financiamento / parcelamento (Price ou SAC)", padding=10)
        lf.pack(fill="x", pady=6)
        self.p_vars = {}
        for i, (campo, padrao) in enumerate((("Valor financiado", "10.000,00"), ("Taxa (% ao mês)", "1,5"),
                                             ("Número de parcelas", "12"))):
            ttk.Label(lf, text=campo + ":").grid(row=i, column=0, sticky="w", pady=2)
            v = tk.StringVar(value=padrao)
            ttk.Entry(lf, textvariable=v, width=18).grid(row=i, column=1, sticky="w", padx=8)
            v.trace_add("write", lambda *_: self._calc_parcelas())
            self.p_vars[campo] = v
        ttk.Label(lf, text="Sistema:").grid(row=3, column=0, sticky="w")
        self.p_sis = tk.StringVar(value="Price")
        cb = ttk.Combobox(lf, textvariable=self.p_sis, values=["Price", "SAC"], state="readonly", width=8)
        cb.grid(row=3, column=1, sticky="w", padx=8)
        cb.bind("<<ComboboxSelected>>", lambda e: self._calc_parcelas())
        self.p_res = tk.Label(lf, text="", justify="left", font=("Segoe UI", 10), fg="#1e1b4b", anchor="nw")
        self.p_res.grid(row=0, column=2, rowspan=4, sticky="nw", padx=(24, 0))
        self.p_tv = ttk.Treeview(lf, columns=("n", "parc", "juros", "amort", "saldo"), show="headings", height=6)
        for c, t in (("n", "Nº"), ("parc", "Parcela"), ("juros", "Juros"), ("amort", "Amortização"),
                     ("saldo", "Saldo devedor")):
            self.p_tv.heading(c, text=t)
            self.p_tv.column(c, width=50 if c == "n" else 120, anchor="e")
        self.p_tv.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(8, 4))
        ttk.Button(lf, text="Exportar tabela para Excel…", command=self._exportar_parcelas).grid(row=5, column=0,
                                                                                               columnspan=2, sticky="w")
        self._calc_parcelas()

    def _calc_parcelas(self):
        self.p_tv.delete(*self.p_tv.get_children())
        try:
            valor = _n(self.p_vars["Valor financiado"].get())
            taxa = _n(self.p_vars["Taxa (% ao mês)"].get()) / 100
            n = int(_n(self.p_vars["Número de parcelas"].get()))
            if n < 1 or n > 600:
                raise ValueError
        except (ValueError, F.ErroFormula):
            self.p_res.configure(text="Preencha valor, taxa e parcelas (1 a 600).", fg="#9ca3af")
            self._linhas_parc = []
            return
        linhas = tabela_parcelas(valor, taxa, n, self.p_sis.get())
        self._linhas_parc = linhas
        total = sum(l[1] for l in linhas)
        juros = sum(l[2] for l in linhas)
        prim = linhas[0][1]
        ult = linhas[-1][1]
        txt = (f"Parcela: {_rs(prim)}" if self.p_sis.get() == "Price" else
               f"1ª parcela: {_rs(prim)}\nÚltima parcela: {_rs(ult)}")
        self.p_res.configure(text=f"{txt}\nTotal pago: {_rs(total)}\nTotal de juros: {_rs(juros)}\n"
                                  f"Custo efetivo: {_br(juros / valor * 100 if valor else 0)}% do valor", fg="#1e1b4b")
        for l in linhas:
            self.p_tv.insert("", "end", values=(l[0], *(_br(x) for x in l[1:])))

    def _exportar_parcelas(self):
        if not getattr(self, "_linhas_parc", None):
            return
        dest = filedialog.asksaveasfilename(title="Salvar tabela de parcelas", defaultextension=".xlsx",
                                            initialfile="parcelas.xlsx", filetypes=[("Excel", "*.xlsx")])
        if not dest:
            return
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook()
        ws = wb.active
        ws.title = "Parcelas"
        ws.append(["Nº", "Parcela", "Juros", "Amortização", "Saldo devedor"])
        for c in ws[1]:
            c.font = Font(bold=True)
        for l in self._linhas_parc:
            ws.append(list(l))
        n = len(self._linhas_parc) + 1
        ws.append(["Total", f"=SUM(B2:B{n})", f"=SUM(C2:C{n})", f"=SUM(D2:D{n})", None])
        for row in ws.iter_rows(min_row=2, min_col=2, max_col=5):
            for c in row:
                c.number_format = '"R$" #,##0.00'
        for col, w in zip("ABCDE", (8, 16, 16, 16, 18)):
            ws.column_dimensions[col].width = w
        wb.save(dest)
        self.status.set(f"Tabela salva em: {dest}")
        messagebox.showinfo(TITULO, f"Tabela de parcelas salva:\n{dest}")
