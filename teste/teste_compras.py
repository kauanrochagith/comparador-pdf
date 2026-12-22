"""Testa a lógica de compras e da agenda de vencimentos (sem interface)."""
import datetime as dt
import os
import shutil
import sys

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_compras")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/compras")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import fiscal  # noqa: E402
import setor_compras as S  # noqa: E402
import vencimentos as V  # noqa: E402

falhas = []


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, extra if not ok else "")
    if not ok:
        falhas.append(nome)


def xlsx(nome, linhas):
    from openpyxl import Workbook
    wb = Workbook()
    for l in linhas:
        wb.active.append(l)
    p = f"{OUT}/{nome}.xlsx"
    wb.save(p)
    return p


def nfe(nome, num, data, itens, cnpj="11222333000181", forn="Distribuidora Exemplo Ltda", dups=()):
    c43 = f"41{data[2:4]}{data[5:7]}{cnpj}55001{num:09d}1{num:08d}"
    chave = c43 + str(fiscal.dv_chave(c43))
    tot = sum(round(q * u, 2) for _, _, q, u in itens)
    d = "".join(f"<det nItem='{i}'><prod><cProd>{c}</cProd><xProd>{x}</xProd><NCM>82055900</NCM><CFOP>5102</CFOP><uCom>UN</uCom>"
                f"<qCom>{q}</qCom><vUnCom>{u}</vUnCom><vProd>{q * u:.2f}</vProd></prod></det>" for i, (c, x, q, u) in enumerate(itens, 1))
    cob = "".join(f"<dup><nDup>{n:03d}</nDup><dVenc>{v}</dVenc><vDup>{val:.2f}</vDup></dup>" for n, (v, val) in enumerate(dups, 1))
    p = f"{OUT}/{nome}.xml"
    open(p, "w", encoding="utf-8").write(
        f"<nfeProc xmlns='http://www.portalfiscal.inf.br/nfe'><NFe><infNFe Id='NFe{chave}'><ide><serie>1</serie><nNF>{num}</nNF>"
        f"<dhEmi>{data}T10:00:00-03:00</dhEmi></ide><emit><CNPJ>{cnpj}</CNPJ><xNome>{forn}</xNome></emit><dest><CNPJ>11444777000161"
        f"</CNPJ><xNome>Cliente SA</xNome></dest>{d}<total><ICMSTot><vProd>{tot:.2f}</vProd><vNF>{tot:.2f}</vNF></ICMSTot></total>"
        f"<cobr>{cob}</cobr></infNFe></NFe></nfeProc>")
    return p


# ---- três vias
ped = xlsx("pedido", [["Código", "Descrição", "Qtd", "Valor unitário", "Total"], ["A1", "Parafuso", 100, 1.0, 100],
                      ["B2", "Porca", 50, 2.0, 100], ["C3", "Arruela", 10, 3.0, 30], ["D4", "Martelo", 2, 40.0, 80]])
nota = nfe("nota3", 1, "2026-12-01", [("A1", "Parafuso", 60, 1.0), ("A1", "Parafuso", 40, 1.0), ("B2", "Porca", 50, 2.2),
                                      ("C3", "Arruela", 12, 3.0), ("X9", "Brinde", 1, 5.0)])
rec = xlsx("receb", [["Código", "Quantidade"], ["A1", 90], ["B2", 50], ["C3", 12]])
r = S.tres_vias({"pedido": ped, "nota": nota, "recebimento": rec, "tolerancia": 0})
L = {l[0]: l for l in r.abas[0].linhas}
ck("item repetido na nota é somado", L["A1"][3] == 100, L["A1"])
ck("recebido menos que o cobrado", L["A1"][7] == 10.0 and "Recebido menos" in L["A1"][8], L["A1"])
ck("preço maior", abs(L["B2"][7] - 10.0) < .01 and "Preço maior" in L["B2"][8], L["B2"])
ck("quantidade maior que o pedido", L["C3"][7] == 6.0, L["C3"])
ck("não pedido", L["X9"][7] == 5.0 and "não foi pedido" in L["X9"][8], L["X9"])
ck("não veio", "não veio" in L["D4"][8], L["D4"])
ck("total cobrado a mais", L[""][7] == 31.0, L[""])
r = S.tres_vias({"pedido": ped, "nota": nota, "recebimento": rec, "tolerancia": 15})
ck("tolerância de preço", {l[0]: l for l in r.abas[0].linhas}["B2"][8] == "OK")
r = S.tres_vias({"pedido": ped, "nota": ped, "recebimento": "", "tolerancia": 0})
ck("sem recebimento, iguais", r.problemas == 0 and "Nada foi cobrado" in r.resumo, r.resumo)

# ---- reajustes
n1 = nfe("jan", 10, "2026-01-10", [("A1", "Parafuso", 10, 1.0), ("B2", "Porca", 10, 2.0)])
n2 = nfe("fev", 11, "2026-02-10", [("A1", "Parafuso", 10, 1.10), ("B2", "Porca", 10, 1.9)])
n3 = nfe("outro", 12, "2026-02-11", [("A1", "Parafuso", 10, 9.0)], "44555666000181", "Outro Ltda")
r = S.reajustes({"arquivos": [n2, n1, n3], "limite": 0.5, "guardar": True})
ab = r.abas[0].linhas
ck("acha alta e queda, por fornecedor", len(ab) == 2 and ab[0][1] == "A1" and abs(ab[0][9] - .1) < 1e-6, ab)
ck("impacto", ab[0][11] == 1.0)
r = S.reajustes({"arquivos": [n2], "limite": 0.5, "guardar": True})
ck("mesma nota não duplica e continua comparando", "0 preço(s) novos" in r.resumo and r.problemas == 1, r.resumo)
import precos  # noqa: E402
ck("evolução", [x["preco"] for x in precos.evolucao("A1")] == [1.0, 1.10, 9.0])
ck("aviso no sino", len(precos._verificar()) == 1, precos._verificar())

# ---- duplicadas
copia = shutil.copy(n1, f"{OUT}/copia.xml")
mes = nfe("mesmo_valor", 20, "2026-01-15", [("Z", "Outro item", 1, 30.0)])
r = S.duplicadas({"arquivos": [n1, n2, copia, mes], "dias": 10, "historico": True, "guardar": True})
d = r.abas[0].linhas
ck("chave repetida", len(d) == 1 and d[0][3] == "Certa" and d[0][0] == "copia.xml", d)
r = S.duplicadas({"arquivos": [shutil.copy(n2, f"{OUT}/outro_mes.xml")], "dias": 10, "historico": True, "guardar": False})
ck("compara com o histórico", r.problemas == 1 and "conferida antes" in r.abas[0].linhas[0][1], r.abas[0].linhas)
r = S.duplicadas({"arquivos": [n1], "dias": 10, "historico": True, "guardar": False})
ck("o mesmo arquivo de novo não acusa a si mesmo", "copia" in str(r.abas[0].linhas) or r.problemas == 0)
r = S.duplicadas({"arquivos": ["teste/pedidos/nota.pdf", "teste/pedidos/orcamento.pdf"], "dias": 10, "historico": False, "guardar": False})
ck("PDFs diferentes", r.problemas == 0, r.abas[0].linhas)

# ---- tabelas
t1 = xlsx("t1", [["Código", "Descrição", "Preço"], ["001", "Café", 10.0], ["2", "Chá", 5.0], ["3", "Suco", 4.0]])
t2 = xlsx("t2", [["Código", "Descrição", "Preço"], ["1", "Café", 11.0], ["2", "Chá", 4.5], ["4", "Água", 2.0]])
cons = xlsx("cons", [["Código", "Quantidade"], [1, 100], [2, 10], [99, 5]])
r = S.tabelas_preco({"antiga": t1, "nova": t2, "consumo": cons})
L = {l[1]: l for l in r.abas[0].linhas}
ck("impacto no mês", L["Café"][7] == 100.0 and "R$ 95,00" in r.resumo and "1 código" in r.resumo, r.resumo)
ck("novo e saiu", L["Água"][8] == "Produto novo" and L["Suco"][8] == "Saiu da tabela")

# ---- cotações
o1 = xlsx("Fornecedor Um", [["Código", "Descrição", "Qtd", "Valor unitário"], ["A", "Papel A4 caixa", 10, 20.0], ["B", "Caneta azul", 100, 1.0]])
o2 = xlsx("Fornecedor Dois", [["Código", "Descrição", "Qtd", "Valor unitário"], ["77", "Papel A4 caixa", 10, 18.0], ["78", "Caneta azul", 100, 1.2]])
o3 = xlsx("Fornecedor Tres", [["Código", "Descrição", "Qtd", "Valor unitário"], ["A", "Papel A4 caixa", 10, 10.0]])
r = S.cotacoes({"arquivos": [o1, o2, o3], "lista": ""})
ck("cotação: um só e separado", "Fornecedor Um, por R$ 300,00" in r.resumo and "R$ 200,00" in r.resumo, r.resumo)
ck("cotação: quem faltou", r.abas[1].linhas[-1][0] == "Fornecedor Tres" and r.abas[1].linhas[-1][3] == 1, r.abas[1].linhas)

# ---- exportar
import ferramenta_simples as F  # noqa: E402
F.para_excel(r, f"{OUT}/r.xlsx", "Cotações")
F.para_pdf(r, f"{OUT}/r.pdf", "Cotações")
ck("exporta Excel e PDF", os.path.getsize(f"{OUT}/r.xlsx") > 5000 and os.path.getsize(f"{OUT}/r.pdf") > 3000)

# ---- vencimentos
h = dt.date.today()
c = V.salvar({"descricao": "Aluguel", "valor": 1500, "data": dt.date(2026, 1, 31), "tipo": "pagar", "repetir": "mensal"})
V.pagar(c["id"])
ab = [x for x in V.listar() if not x["pago"]]
ck("repete: 31/jan → 28/fev", ab[0]["data"] == "2026-02-28", ab)
V.pagar(ab[0]["id"])
ck("e volta para 31/mar", [x for x in V.listar() if not x["pago"]][0]["data"] == "2026-03-31")
V.remover([x["id"] for x in V.listar()])
nf = nfe("parc", 30, h.isoformat(), [("A", "Coisa", 1, 300.0)],
         dups=[((h + dt.timedelta(days=2)).isoformat(), 150), ((h + dt.timedelta(days=32)).isoformat(), 150)])
cs, av = V.ler_documentos([nf, "teste/fiscal/boleto_1001.pdf"])
ck("parcelas da nota + boleto", len(cs) == 3 and any(x["linha"] for x in cs), (cs, av))
ck("gravar e ignorar repetidas", V.salvar_varias(cs) == (3, 0) and V.salvar_varias(cs) == (0, 3))
ck("próximos para a área de trabalho", any(p["dias"] == 2 and p["valor_br"] == "R$ 150,00" for p in V.proximos(15)), V.proximos(15))
av = V._verificar()
ck("aviso no sino", any("2 dias" in a["titulo"] for a in av), av)
try:
    V.salvar({"descricao": "", "valor": 1, "data": h, "tipo": "pagar"})
    ck("sem descrição é recusada", False)
except V.ErroVencimento:
    ck("sem descrição é recusada", True)
V.exportar(f"{OUT}/v.xlsx", V.listar())
V.exportar(f"{OUT}/v.pdf", V.listar())
print("FALHAS:", falhas or "nenhuma")
