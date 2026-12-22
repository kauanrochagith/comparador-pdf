"""Testa financeiro, RH, vendas e marketing (sem interface)."""
import datetime as dt
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_setores")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/setores")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import pymupdf  # noqa: E402
from openpyxl import Workbook  # noqa: E402

import ferramenta_simples as F  # noqa: E402
import leitura  # noqa: E402
import setor_financeiro as S  # noqa: E402
import setor_rh as R  # noqa: E402
import setor_vendas as N  # noqa: E402
import vencimentos as V  # noqa: E402

falhas = []
hoje = dt.date.today()


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, extra if not ok else "")
    if not ok:
        falhas.append(nome)


def erro(f, *a):
    try:
        f(*a)
    except F.ErroFuncao as e:
        return str(e)
    return ""


def xlsx(nome, linhas):
    wb = Workbook()
    for l in linhas:
        wb.active.append(l)
    p = f"{OUT}/{nome}.xlsx"
    wb.save(p)
    return p


def pdf(nome, paginas):
    d = pymupdf.open()
    for linhas in paginas:
        pg = d.new_page()
        for i, l in enumerate(linhas):
            pg.insert_text((50, 60 + i * 20), l, fontsize=10)
    p = f"{OUT}/{nome}.pdf"
    d.save(p)
    return p


# ---- números e horas
ck("números", [F.numero(x) for x in ("1.234,56", "1.500", "0.85", "12.5", "R$ 3,00", "-2,5")] == [1234.56, 1500, .85, 12.5, 3, -2.5])
ck("horas", [round(leitura.horas(x), 3) for x in ("176:30", "176h30", "176,5", dt.timedelta(hours=30), dt.time(2, 15))] == [176.5, 176.5, 176.5, 30, 2.25])
ck("hora negativa", leitura.hora_txt(-1.5) == "-1:30")

# ---- cartão
fat = xlsx("fatura", [["Data", "Descrição", "Valor"], ["01/12/2026", "POSTO SOL", 200.0], ["02/12/2026", "HOTEL LUA", 350.5],
                      ["03/12/2026", "UBER", 25.9], ["03/12/2026", "UBER", 25.9], ["05/12/2026", "PAGAMENTO RECEBIDO", -900.0]])
c1 = pdf("posto", [["POSTO SOL LTDA", "Data: 01/12/2026", "Gasolina 40 L", "TOTAL R$ 200,00"]])
c2 = pdf("hotel", [["HOTEL LUA", "30/11/2026", "Diária 300,50", "Taxa 50,00", "Total: 350,50"]])
c3 = pdf("sobra", [["PAPELARIA", "04/12/2026", "Total: 77,00"]])
r = S.cartao({"fatura": fat, "comprovantes": [c1, c2, c3], "dias": 5})
s = [l[4] for l in r.abas[0].linhas]
ck("cartão: casa pelo valor", s[0] == "OK" and s[1] == "OK" and r.abas[0].linhas[1][3] == "hotel.pdf", r.abas[0].linhas)
ck("cartão: repetido e sem comprovante", "repetido" in s[3] and s[2].startswith("SEM") and s[4] == "Pagamento ou estorno", s)
ck("cartão: comprovante sobrando", [l[0] for l in r.abas[1].linhas] == ["sobra.pdf"], r.abas[1].linhas)

# ---- fluxo
V.salvar({"descricao": "Aluguel", "valor": 1000, "data": hoje + dt.timedelta(days=5), "tipo": "pagar", "repetir": "mensal", "centro": "Adm"})
V.salvar({"descricao": "Cliente X", "valor": 600, "data": hoje + dt.timedelta(days=10), "tipo": "receber"})
r = S.fluxo({"saldo": "1.500,00", "dias": 40, "por": "Dia", "reserva": "0", "repetir": True})
ck("fluxo com repetição", r.abas[0].linhas[-1][4] == 100.0 and "não fica negativo" in r.resumo, r.resumo)
r = S.fluxo({"saldo": "500", "dias": 20, "por": "Semana", "reserva": "0", "repetir": False})
ck("fluxo avisa falta", r.problemas == 1 and "falta dinheiro" in r.resumo, r.resumo)

# ---- centro de custo
desp = xlsx("desp", [["Data", "Descrição", "Centro de custo", "Categoria", "Valor"], ["10/10/2026", "a", "TI", "Software", 1000],
                     ["10/11/2026", "b", "ti", "Software", 2500], ["12/11/2026", "c", "Vendas", "Viagem", 500], ["13/11/2026", "d", "", "X", 10]])
orc = xlsx("orc", [["Setor", "Orçamento"], ["TI", 1500], ["Vendas", 1000]])
r = S.centros({"de": "10/2026", "ate": "11/2026", "planilha": desp, "orcamento": orc})
L = {l[0]: l for l in r.abas[0].linhas}
ck("centro de custo junta TI e ti", L["TI"][1:4] == [1000, 2500, 3500] and L["TI"][7] == "ESTOUROU" and L["Vendas"][7] == "OK", L)
ck("sem centro é avisado", "sem centro" in r.resumo)
ck("mês inválido", "mês/ano" in erro(S.centros, {"de": "2026", "ate": "11/2026"}))

# ---- recibo
op = dict(de="Maria & Cia", doc_de="11.222.333/0001-81", valor="1.250,00", numero="7", referente="aluguel de dezembro", para="José",
          doc_para="529.982.247-25", cidade="Cascavel", data="05/12/2026", duas=True, saida=OUT)
r = S.recibo(op)
with pymupdf.open(r.arquivos[0]) as d:
    t = " ".join(d[0].get_text().split())
ck("recibo em 2 vias com extenso", t.count("RECIBO") == 2 and "mil duzentos e cinquenta reais" in t and "5 de dezembro de 2026" in t
   and "Maria & Cia" in t and "529.982.247-25" in t, t[:300])
ck("CPF errado é recusado", "inválido" in erro(S.recibo, dict(op, doc_para="111.111.111-12")))

# ---- pacote
P = f"{OUT}/docs"
os.makedirs(P + "/sub")
sys.argv = ["x"]


def nfe(num, data, pasta=P):
    import fiscal
    c43 = f"41{data[2:4]}{data[5:7]}1122233300018155001{num:09d}1{num:08d}"
    ch = c43 + str(fiscal.dv_chave(c43))
    open(f"{pasta}/nf{num}.xml", "w", encoding="utf-8").write(
        f"<nfeProc><NFe><infNFe Id='NFe{ch}'><ide><mod>55</mod><serie>1</serie><nNF>{num}</nNF><dhEmi>{data}T10:00:00</dhEmi></ide><emit><CNPJ>"
        "11222333000181</CNPJ><xNome>Eu Ltda</xNome></emit><det nItem='1'><prod><cProd>1</cProd><xProd>P</xProd><NCM>82055900</NCM><qCom>1</qCom>"
        "<vUnCom>10</vUnCom><vProd>10.00</vProd></prod></det><total><ICMSTot><vProd>10.00</vProd><vNF>10.00</vNF></ICMSTot></total></infNFe></NFe></nfeProc>")


nfe(1, "2026-11-02")
nfe(2, "2026-11-03", P + "/sub")
nfe(4, "2026-11-04")
nfe(5, "2026-12-01")
shutil.copy(f"{P}/nf1.xml", f"{P}/nf1 copia.xml")
shutil.copy("teste/conciliacao/extrato.ofx", P)
shutil.copy(pdf("guia", [["DARF", "Vencimento 20/11/2026"]]), P)
pdf("semdata", [["Texto qualquer"]])
shutil.move(f"{OUT}/semdata.pdf", P)
r = S.pacote({"pasta": P, "saida": OUT, "mes": "11/2026", "cnpj": "11222333000181", "sem_data": False})
nomes = zipfile.ZipFile(r.arquivos[0]).namelist()
ck("pacote: pastas e índice", any(n.startswith("0 LEIA") for n in nomes) and sum("1 Notas" in n for n in nomes) == 3 and
   any("6 Guias" in n for n in nomes), nomes)
ck("pacote: número que falta", r.abas[2].linhas == [["Eu Ltda", "1", 3]], r.abas[-1].linhas)
mot = {l[0]: l[3] for l in r.abas[1].linhas}
ck("pacote: fora com motivo", mot["nf5.xml"] == "Outro mês" and "data" in mot["semdata.pdf"] and any("Cópia" in m for m in mot.values()), mot)

# ---- folha x ponto
fo = xlsx("folha", [["Matrícula", "Nome", "Horas trabalhadas", "Horas extras"], [1, "Ana Lima", "176:00", "10:00"], [2, "Beto Reis", 176, 5],
                    [3, "Caio Luz", 176, 0]])
po = xlsx("ponto", [["Matrícula", "Nome", "Horas trabalhadas", "Horas extras"], ["001", "Ana Lima", "88:00", "5:00"], ["001", "Ana Lima", "88:00", "5:05"],
                    ["2", "Beto Reis", "176:00", "2:00"], [9, "Davi Sol", "100:00", "0:00"]])
r = R.folha_ponto({"folha": fo, "ponto": po, "tolerancia": 10})
L = {l[1]: l[-1] for l in r.abas[0].linhas}
ck("folha: soma dias e tolera 5 min", L["Ana Lima"] == "OK", r.abas[0].linhas)
ck("folha: extra paga a mais", L["Beto Reis"] == "Horas extras: folha paga 3:00 a mais", L)
ck("folha: faltando de cada lado", "não tem ponto" in L["Caio Luz"] and "não está na folha" in L["Davi Sol"], L)

# ---- holerites
h = pdf("holerites", [["EMPRESA X", "Nome: Ana Maria Lima   CPF: 529.982.247-25", "Salário 2.000,00"], ["Continuação", "Descontos 200,00"],
                      ["EMPRESA X", "Nome: Beto dos Reis   CPF: 111.444.777-35", "Salário 3.000,00"], ["EMPRESA X", "Nome: Caio Luz", "Salário 1,00"]])
r = R.holerites({"pdf": h, "lista": "", "saida": f"{OUT}/hol", "senha": "CPF completo (só números)", "competencia": "11/2026"})
ck("holerites: 2 feitos, 1 sem CPF", len(r.arquivos) == 2 and r.problemas == 1 and "sem CPF" in r.abas[0].linhas[2][5], r.abas[0].linhas)
d = pymupdf.open(r.arquivos[0])
ck("holerite com senha e 2 páginas", d.needs_pass and d.authenticate("52998224725") and d.page_count == 2 and not pymupdf.open(
    r.arquivos[0]).authenticate("123"), os.path.basename(r.arquivos[0]))
ck("nome do arquivo", os.path.basename(r.arquivos[0]) == "Ana Maria Lima - 11-2026.pdf", r.arquivos[0])
li = xlsx("lista", [["Nome", "CPF"], ["Caio Luz", "39053344705"], ["Beto dos Reis", "11144477735"], ["Rita Alves", "52998224725"]])
r = R.holerites({"pdf": h, "lista": li, "saida": f"{OUT}/hol2", "senha": "6 primeiros números do CPF", "competencia": ""})
ck("lista completa o CPF", any(l[0] == "Caio Luz" and l[5] == "OK" for l in r.abas[0].linhas), r.abas[0].linhas)

# ---- assinatura em lote
r = R.assinar_lote({"arquivos": ["teste/a.pdf", "teste/b.pdf", h], "certificado": "", "pfx": "teste/assinatura/teste.pfx", "senha": open(
    "teste/gerar_pfx.py", encoding="utf-8").read().split('SENHA = "')[-1].split('"')[0] if 'SENHA = "' in open("teste/gerar_pfx.py", encoding="utf-8").read()
    else "1234", "saida": f"{OUT}/ass", "pagina": "Última", "posicao": "Inferior direita", "motivo": "", "local": "", "visivel": True})
ck("assina em lote", len(r.arquivos) == 3 and r.problemas == 0, r.abas[0].linhas)

# ---- vendas
ve = xlsx("vendas", [["Data", "Cliente", "Produto", "Vendedor", "Quantidade", "Valor total", "Custo"], ["01/09/2026", "Alfa", "Café", "Ana", 10, 800, 400],
                     ["05/09/2026", "Alfa", "Café", "Ana", 1, 100, 50], ["20/11/2026", "Beta", "Chá", "Beto", 5, 80, 60], ["30/11/2026", "Beta", "Suco", "Beto", 1, 20, 5]])
r = N.vendas({"planilha": ve, "parado": 60})
n = {a.nome: a for a in r.abas}
ck("curva ABC", [l[4] for l in n["Produtos"].linhas] == ["A", "B", "C"], n["Produtos"].linhas)
ck("cliente parado", n["Clientes parados"].linhas[0][:1] == ["Alfa"] and n["Clientes parados"].linhas[0][2] == 86, n["Clientes parados"].linhas)
ck("vendas por mês", [l[1] for l in n["Por mês"].linhas] == [900, 100])
pr = dict(custo="50,00", outros="0", impostos=6, comissao=4, cartao=0, fixas=15, lucro=25, concorrente="80")
r = N.preco(pr)
ck("formação de preço", "R$ 100,00" in r.resumo and "R$ 66,67" in r.resumo and "lucro seria de R$ 10,00" in r.resumo, r.resumo)
ck("percentual impossível", "não sobra nada" in erro(N.preco, dict(pr, lucro=80)))
ca = xlsx("camp", [["Campanha", "Investimento", "Impressões", "Cliques", "Leads", "Vendas", "Receita"], ["Boa", 100, 10000, 200, 20, 5, 1000],
                   ["Ruim", 100, 5000, 50, 2, 1, 200]])
r = N.campanhas({"planilha": ca, "margem": 30})
ck("retorno de campanhas", r.abas[0].linhas[0][11] == 10 and r.abas[0].linhas[1][13] == "Dá prejuízo" and r.problemas == 1, r.abas[0].linhas)
r = N.link_rastreavel({"url": "loja.com.br/p?id=3&utm_source=x", "campanha": "Natal Mágico", "conteudo": "", "canais": "Instagram/bio\nPanfleto", "pasta": OUT})
ck("link rastreável", r.abas[0].linhas[0][1] == "https://loja.com.br/p?id=3&utm_source=instagram&utm_medium=bio&utm_campaign=natal-magico", r.abas[0].linhas)
import qrcodes  # noqa: E402
ck("QR do link", qrcodes.ler_arquivo(r.arquivos[1])[0][1] == r.abas[0].linhas[1][1])

# ---- mala direta
from docx import Document  # noqa: E402
d = Document()
p = d.add_paragraph("Olá, ")
for x, b in (("{No", True), ("me}", False), ("! Seu saldo é {Saldo} em {nome}.", False)):
    p.add_run(x).bold = b
d.add_table(1, 1).cell(0, 0).text = "Cidade: {Cidade}"
d.save(f"{OUT}/modelo.docx")
li = xlsx("pessoas", [["Nome", "Cidade", "Saldo"], ["Ana", "Cascavel", 10.5], ["Beto", "Toledo", 20]])
r = N.mala_direta({"modelo": f"{OUT}/modelo.docx", "lista": li, "saida": f"{OUT}/mala", "formato": "Word"})
d = Document(r.arquivos[0])
ck("mala direta: campo dividido e tabela", d.paragraphs[0].text == "Olá, Ana! Seu saldo é 10,50 em Ana." and d.tables[0].cell(0, 0).text == "Cidade: Cascavel",
   d.paragraphs[0].text)
d2 = Document()
d2.add_paragraph("{Inexistente}")
d2.save(f"{OUT}/ruim.docx")
ck("campo que não existe", "{Inexistente}" in erro(N.mala_direta, {"modelo": f"{OUT}/ruim.docx", "lista": li, "saida": f"{OUT}/mala", "formato": "Word"}))
print("FALHAS:", falhas or "nenhuma")
