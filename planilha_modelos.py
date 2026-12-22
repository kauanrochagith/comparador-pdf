"""Modelos prontos de planilha (com fórmulas): orçamento, fluxo de caixa, estoque, contas, horas, comissões, metas…"""
from __future__ import annotations

import datetime as dt

import planilha_modelo as M

CAB = {"b": True, "fundo": "#1f4e79", "cor": "#ffffff", "al": "center", "borda": True}
TOT = {"b": True, "fundo": "#e2e8f0", "borda": True}
MOEDA = {"num": "moeda", "casas": 2}
PCT = {"num": "pct", "casas": 1}
DATA = {"num": "data", "casas": 0}
MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


class _Ajud:
    def __init__(self, nome, titulo, larguras):
        self.a = M.Aba(nome)
        self.a.cel[(1, 1)] = titulo
        self.a.fmt[(1, 1)] = {"b": True, "cor": "#1f4e79"}
        for i, w in enumerate(larguras, 1):
            self.a.larg[i] = w

    def linha(self, l, valores, fmts=None, c0=1, base=None):
        for i, v in enumerate(valores):
            if v is not None and v != "":
                self.a.cel[(l, c0 + i)] = str(v)
            f = dict(base or {})
            x = fmts[i] if isinstance(fmts, (list, tuple)) and i < len(fmts) else (fmts if isinstance(fmts, dict) else None)
            f.update(x or {})
            if f:
                self.a.fmt[(l, c0 + i)] = f

    def cab(self, l, nomes):
        self.linha(l, nomes, CAB)


def _pasta(*aj):
    return M.Pasta([x.a for x in aj])


def _d(n):
    return (dt.date.today() + dt.timedelta(days=n)).strftime("%d/%m/%Y")


BORDA = {"borda": True}


def orcamento():
    p = _Ajud("Orçamento", "ORÇAMENTO PARA CLIENTE", [60, 260, 70, 80, 110, 120])
    p.linha(2, ["Cliente:", "[nome do cliente]", "", "Data:", _d(0)])
    p.linha(3, ["Válido até:", _d(15)])
    p.cab(5, ["Item", "Descrição", "Unid.", "Qtd", "Valor unit.", "Total"])
    for i in range(10):
        l = 6 + i
        ex = [("Produto A", "un", "10", "25,00"), ("Serviço B", "h", "4", "120,00")]
        d = ex[i] if i < 2 else ("", "", "", "")
        p.linha(l, [i + 1, *d, f'=SE(D{l}="";"";D{l}*E{l})'], [None, None, {"al": "center"}, None, MOEDA, MOEDA], base=BORDA)
    p.linha(16, ["", "", "", "", "Subtotal", "=SOMA(F6:F15)"], [TOT] * 5 + [dict(TOT, **MOEDA)])
    p.linha(17, ["", "", "", "", "Desconto (%)", "5%"], [TOT] * 5 + [dict(TOT, **PCT)])
    p.linha(18, ["", "", "", "", "TOTAL", "=F16*(1-F17)"], [TOT] * 5 + [dict(TOT, **MOEDA)])
    p.linha(20, ["Condições:", "[forma de pagamento, prazo de entrega, garantia]"])
    return _pasta(p)


def fluxo_de_caixa():
    p = _Ajud("Fluxo de caixa", f"FLUXO DE CAIXA {dt.date.today().year}", [190] + [95] * 12 + [110])
    p.cab(3, ["Descrição", *MESES, "Total"])
    import formulas as F
    cols = [F.col_letras(c) for c in range(2, 14)]
    p.linha(4, ["Saldo inicial", "10000", *[f"={cols[i]}18" for i in range(11)], ""], [TOT] + [dict(TOT, **MOEDA)] * 13)

    def bloco(l0, nomes, total, exemplo):
        for i, n in enumerate(nomes):
            l = l0 + i
            p.linha(l, [n, *([exemplo[i]] * 12), f"=SOMA(B{l}:M{l})"], [None] + [MOEDA] * 13, base=BORDA)
        f = l0 + len(nomes)
        p.linha(f, [total, *[f"=SOMA({c}{l0}:{c}{f - 1})" for c in cols + ["N"]]], [TOT] + [dict(TOT, **MOEDA)] * 13)
    bloco(5, ["Vendas à vista", "Vendas a prazo", "Outras entradas"], "Total de entradas", ["8000", "12000", "0"])
    bloco(9, ["Fornecedores", "Salários e encargos", "Aluguel", "Água, luz, internet", "Impostos", "Outras saídas"],
          "Total de saídas", ["7000", "6000", "2000", "600", "1500", "500"])
    p.linha(17, ["Resultado do mês", *[f"={c}8-{c}15" for c in cols + ["N"]]], [TOT] + [dict(TOT, **MOEDA)] * 13)
    p.linha(18, ["Saldo final", *[f"={c}4+{c}17" for c in cols], "=M18"], [TOT] + [dict(TOT, **MOEDA)] * 13)
    return _pasta(p)


def estoque():
    p = _Ajud("Estoque", "CONTROLE DE ESTOQUE", [80, 220, 60, 80, 80, 80, 80, 80, 100, 110, 110])
    p.cab(3, ["Código", "Produto", "Unid.", "Inicial", "Entradas", "Saídas", "Saldo", "Mínimo", "Custo unit.",
              "Valor", "Situação"])
    ex = [("001", "Papel A4", "cx", 20, 10, 18, 8, "189,90"), ("002", "Toner", "un", 5, 0, 4, 3, "320,00")]
    for i in range(20):
        l = 4 + i
        d = ex[i] if i < len(ex) else [""] * 8
        p.linha(l, ["'" + d[0] if d[0] else "", *d[1:6], f'=SE(B{l}="";"";D{l}+E{l}-F{l})', d[6], d[7],
                    f'=SE(B{l}="";"";G{l}*I{l})',
                    f'=SE(B{l}="";"";SE(G{l}<=0;"SEM ESTOQUE";SE(G{l}<H{l};"COMPRAR";"OK")))'],
                [None] * 8 + [MOEDA, MOEDA, {"al": "center"}], base=BORDA)
    p.linha(24, ["", "Total em estoque", "", "", "", "", "", "", "", "=SOMA(J4:J23)", '=CONT.SE(K4:K23;"COMPRAR")&" p/ comprar"'],
            [TOT] * 9 + [dict(TOT, **MOEDA), TOT])
    return _pasta(p)


def _contas(titulo, quem, pago):
    p = _Ajud(titulo, f"CONTAS A {titulo.upper().split()[-1]}", [200, 180, 100, 110, 100, 110])
    p.cab(3, [quem, "Descrição", "Vencimento", "Valor", pago, "Situação"])
    ex = [("[nome]", "Parcela 1/3", _d(5), "850,00", ""), ("[nome]", "Serviço mensal", _d(-3), "1200,00", "")]
    for i in range(25):
        l = 4 + i
        d = ex[i] if i < len(ex) else [""] * 5
        p.linha(l, [*d, f'=SE(D{l}="";"";SE(E{l}<>"";"QUITADO";SE(C{l}<HOJE();"VENCIDO";SE(C{l}-HOJE()<=7;"VENCE LOGO";"EM DIA"))))'],
                [None, None, DATA, MOEDA, DATA, {"al": "center"}], base=BORDA)
    p.linha(29, ["Total em aberto", "", "", '=SOMA(D4:D28)-SOMASE(F4:F28;"QUITADO";D4:D28)'],
            [TOT, TOT, TOT, dict(TOT, **MOEDA)])
    p.linha(30, ["Total vencido", "", "", '=SOMASE(F4:F28;"VENCIDO";D4:D28)'], [TOT, TOT, TOT, dict(TOT, **MOEDA)])
    return p


def contas():
    return _pasta(_contas("Contas a pagar", "Fornecedor", "Pago em"), _contas("Contas a receber", "Cliente", "Recebido em"))


def horas():
    p = _Ajud("Horas", "CONTROLE DE HORAS", [100, 80, 80, 80, 80, 100, 110])
    p.linha(2, ["Nome:", "[nome]", "", "Jornada/dia (h):", "", "8"])
    p.cab(4, ["Data", "Entrada", "Saída", "Entrada", "Saída", "Horas", "Saldo do dia"])
    p.linha(3, ["(digite as horas em decimal: 8,5 = 8h30)"])
    for i in range(31):
        l = 5 + i
        ex = ["8", "12", "13", "17,5"] if i < 2 else [""] * 4
        p.linha(l, [_d(i), *ex, f'=SE(C{l}="";"";(C{l}-B{l})+(E{l}-D{l}))', f'=SE(F{l}="";"";F{l}-$F$2)'],
                [DATA, None, None, None, None, {"num": "numero", "casas": 2}, {"num": "numero", "casas": 2}], base=BORDA)
    n = {"num": "numero", "casas": 2}
    p.linha(36, ["Total", "", "", "", "", "=SOMA(F5:F35)", "=SOMA(G5:G35)"], [TOT] * 5 + [dict(TOT, **n)] * 2)
    return _pasta(p)


def comissoes():
    p = _Ajud("Comissões", "COMISSÃO DE VENDEDORES", [200, 120, 120, 90, 100, 120])
    p.linha(2, ["Bônus por bater a meta:", "1%"], [None, PCT])
    p.cab(4, ["Vendedor", "Meta", "Vendido", "Atingido", "Comissão %", "A receber"])
    ex = [("Vendedor 1", "50000", "56000", "3%"), ("Vendedor 2", "40000", "31000", "3%")]
    for i in range(12):
        l = 5 + i
        d = ex[i] if i < len(ex) else [""] * 4
        p.linha(l, [*d[:3], f'=SE(B{l}="";"";C{l}/B{l})', d[3], f'=SE(B{l}="";"";C{l}*(E{l}+SE(C{l}>=B{l};$B$2;0)))'],
                [None, MOEDA, MOEDA, PCT, PCT, MOEDA], base=BORDA)
    p.linha(17, ["Total", "=SOMA(B5:B16)", "=SOMA(C5:C16)", '=SE(B17=0;"";C17/B17)', "", "=SOMA(F5:F16)"],
            [TOT, dict(TOT, **MOEDA), dict(TOT, **MOEDA), dict(TOT, **PCT), TOT, dict(TOT, **MOEDA)])
    return _pasta(p)


def metas():
    p = _Ajud("Metas", f"METAS × REALIZADO {dt.date.today().year}", [90, 120, 120, 110, 120])
    p.cab(3, ["Mês", "Meta", "Realizado", "Atingido", "Diferença"])
    for i, m in enumerate(MESES):
        l = 4 + i
        p.linha(l, [m, 50000 + i * 1000, 47000 + i * 1600 if i < 3 else "", f'=SE(C{l}="";"";C{l}/B{l})',
                    f'=SE(C{l}="";"";C{l}-B{l})'], [None, MOEDA, MOEDA, PCT, MOEDA], base=BORDA)
    p.linha(16, ["Ano", "=SOMA(B4:B15)", "=SOMA(C4:C15)", "=C16/B16", "=C16-B16"],
            [TOT, dict(TOT, **MOEDA), dict(TOT, **MOEDA), dict(TOT, **PCT), dict(TOT, **MOEDA)])
    p.a.graficos.append({"tipo": "colunas", "titulo": "Meta × Realizado", "intervalo": (3, 1, 15, 3), "ancora": "G3"})
    return _pasta(p)


def cotacao():
    p = _Ajud("Cotação", "COTAÇÃO DE PREÇOS — 3 FORNECEDORES", [220, 60, 120, 120, 120, 120, 130])
    p.cab(3, ["Produto", "Qtd", "Fornecedor 1", "Fornecedor 2", "Fornecedor 3", "Menor preço", "Comprar de"])
    ex = [("Caneta azul", 100, "1,20", "1,05", "1,30"), ("Papel A4 (cx)", 10, "195,00", "199,90", "189,90")]
    for i in range(15):
        l = 4 + i
        d = ex[i] if i < len(ex) else [""] * 5
        p.linha(l, [*d, f'=SE(CONT.NÚM(C{l}:E{l})=0;"";MÍNIMO(C{l}:E{l}))',
                    f'=SE(F{l}="";"";ÍNDICE($C$3:$E$3;1;CORRESP(F{l};C{l}:E{l};0)))'],
                [None, None, MOEDA, MOEDA, MOEDA, MOEDA, {"al": "center"}], base=BORDA)
    tm = dict(TOT, **MOEDA)
    p.linha(19, ["Total se comprar tudo de um só", "", *[f"=SOMARPRODUTO($B$4:$B$18;{c}4:{c}18)" for c in "CDE"],
                 "=SOMARPRODUTO($B$4:$B$18;F4:F18)", "← melhor por item"], [TOT, TOT, tm, tm, tm, tm, TOT])
    return _pasta(p)


MODELOS = {"Orçamento para cliente": orcamento, "Fluxo de caixa (ano)": fluxo_de_caixa, "Controle de estoque": estoque,
           "Contas a pagar e a receber": contas, "Controle de horas": horas, "Comissão de vendedores": comissoes,
           "Metas × realizado (com gráfico)": metas, "Cotação com 3 fornecedores": cotacao}


def gerar(nome: str) -> M.Pasta:
    return MODELOS[nome]()
