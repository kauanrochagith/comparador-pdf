"""Testa manifestação, retenções, guias, códigos fiscais, exportação para ERP e QR Codes."""
import datetime as dt
import os
import shutil
import sys

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_fiscal2")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/fiscal2")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import pymupdf  # noqa: E402

import ferramenta_simples as F  # noqa: E402
import fiscal  # noqa: E402
import qrcodes as Q  # noqa: E402
import setor_fiscal as S  # noqa: E402

falhas = []
hoje = dt.date.today()


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, extra if not ok else "")
    if not ok:
        falhas.append(nome)


def nfe(nome, num, data, itens, uf=("PR", "PR"), ide="<tpNF>1</tpNF><idDest>1</idDest>", crt="3", dups=()):
    cnpj = "11222333000181"
    c43 = f"41{data:%y%m}{cnpj}55001{num:09d}1{num:08d}"
    ch = c43 + str(fiscal.dv_chave(c43))
    d = "".join(f"<det nItem='{i}'><prod><cProd>{i}</cProd><xProd>Produto {i}</xProd><NCM>{n}</NCM>" + (f"<CEST>{c}</CEST>" if c else "")
                + f"<CFOP>{f}</CFOP><uCom>UN</uCom><qCom>1</qCom><vUnCom>100</vUnCom><vProd>100.00</vProd></prod><imposto><ICMS><ICMSX>"
                f"<{'CSOSN' if len(s) == 3 else 'CST'}>{s}</{'CSOSN' if len(s) == 3 else 'CST'}></ICMSX></ICMS></imposto></det>"
                for i, (n, c, f, s) in enumerate(itens, 1))
    cob = "".join(f"<dup><nDup>{k:03d}</nDup><dVenc>{v}</dVenc><vDup>{x:.2f}</vDup></dup>" for k, (v, x) in enumerate(dups, 1))
    p = f"{OUT}/{nome}.xml"
    open(p, "w", encoding="utf-8").write(
        f"<nfeProc xmlns='http://www.portalfiscal.inf.br/nfe'><NFe><infNFe Id='NFe{ch}'><ide><mod>55</mod><serie>1</serie><nNF>{num}</nNF>"
        f"<dhEmi>{data}T10:00:00-03:00</dhEmi>{ide}</ide><emit><CNPJ>{cnpj}</CNPJ><xNome>Fornecedor Ltda</xNome><enderEmit><UF>{uf[0]}</UF>"
        f"</enderEmit><CRT>{crt}</CRT></emit><dest><CNPJ>11444777000161</CNPJ><xNome>Minha Empresa</xNome><enderDest><UF>{uf[1]}</UF></enderDest>"
        f"</dest>{d}<total><ICMSTot><vProd>{100 * len(itens)}.00</vProd><vNF>{100 * len(itens)}.00</vNF></ICMSTot></total><cobr>{cob}</cobr>"
        "</infNFe></NFe></nfeProc>")
    return p


N = [("82055900", "", "5102", "00")]
# ---- manifestação
a = nfe("nova", 1, hoje - dt.timedelta(days=3), N)
b = nfe("perto", 2, hoje - dt.timedelta(days=172), N)
c = nfe("velha", 3, hoje - dt.timedelta(days=200), N)
op = {"arquivos": [a, b, c], "prazo": 180, "ciencia": 10, "cnpj": "", "avisar": True}
r = S.manifestacao(op)
ck("prazos em ordem", [l[0] for l in r.abas[0].linhas] == ["Prazo vencido", "Urgente", "Pendente"], r.abas[0].linhas)
ck("ciência", "Dar ciência até" in r.abas[0].linhas[2][7])
import vencimentos  # noqa: E402
ck("lembretes na agenda", len(vencimentos.listar()) == 2 and vencimentos.listar()[0]["tipo"] == "lembrete")
ck("aviso só do urgente", [x["chave"] for x in vencimentos._verificar()] == ["manifestacao"], vencimentos._verificar())
r = S.manifestacao(dict(op, cnpj="11.222.333/0001-81"))
ck("ignora as da própria empresa", not r.abas[0].linhas)


# ---- retenções
def nfse(nome, ir, csll, pis, cof, inss=0, serv=1000.0):
    liq = serv - ir - csll - pis - cof - inss
    p = f"{OUT}/{nome}.xml"
    open(p, "w", encoding="utf-8").write(
        f"<CompNfse><Nfse><InfNfse><Numero>77</Numero><DataEmissao>2026-11-03T10:00:00</DataEmissao><Servico><Valores><ValorServicos>{serv}"
        f"</ValorServicos><ValorPis>{pis}</ValorPis><ValorCofins>{cof}</ValorCofins><ValorInss>{inss}</ValorInss><ValorIr>{ir}</ValorIr>"
        f"<ValorCsll>{csll}</ValorCsll><ValorLiquidoNfse>{liq:.2f}</ValorLiquidoNfse></Valores></Servico><PrestadorServico><RazaoSocial>"
        "Serviços SA</RazaoSocial><Cnpj>11222333000181</Cnpj></PrestadorServico></InfNfse></Nfse></CompNfse>")
    return p


al = {"irrf": 1.5, "inss": 0, "csll": 1, "pis": .65, "cofins": 3, "minimo": 10, "deduzir": False}
r = S.retencoes({"arquivos": [nfse("certa", 15, 10, 6.5, 30)], **al})
ck("retenções certas", r.problemas == 0 and all(l[10] == "OK" for l in r.abas[0].linhas), r.abas[0].linhas)
r = S.retencoes({"arquivos": [nfse("errada", 10, 10, 6.5, 0)], **al})
s = {l[5]: l[10] for l in r.abas[0].linhas}
ck("IR diferente e COFINS faltando", "equivale a 1,00%" in s["IRRF"] and "Não reteve" in s["COFINS"], s)
r = S.retencoes({"arquivos": [nfse("pequena", 0, 0, 0, 0, serv=100.0)], **al})
ck("valor baixo é dispensado", r.problemas == 0 and "Dispensado" in r.abas[0].linhas[0][10], r.abas[0].linhas)


# ---- guias
def arrec(valor, resto="00000000000000000000000000000"[:29]):
    corpo = "8" + "5" + "6" + "%011d" % round(valor * 100)      # 6 = valor efetivo, módulo 10
    livre = "0" * 29
    dv = fiscal._mod10(corpo + livre)
    barras = corpo[:3] + str(dv) + corpo[3:] + livre
    return " ".join(barras[i:i + 11] + "-" + str(fiscal._mod10(barras[i:i + 11])) for i in range(0, 44, 11))


def guia(nome, linhas):
    d = pymupdf.open()
    pg = d.new_page()
    for i, l in enumerate(linhas):
        pg.insert_text((50, 60 + i * 22), l, fontsize=10)
    p = f"{OUT}/{nome}.pdf"
    d.save(p)
    return p


venc = (hoje + dt.timedelta(days=12)).strftime("%d/%m/%Y")


def darf(nome, total="1.100,00", barra=1100.0, cnpj="11.444.777/0001-61"):
    return guia(nome, ["Documento de Arrecadação de Receitas Federais - DARF", f"CNPJ: {cnpj}", "Período de Apuração: 30/11/2026",
                       f"Data de Vencimento: {venc}", "Código da Receita: 0561", "Valor do Principal: 1.000,00", "Valor da Multa: 80,00",
                       "Juros: 20,00", f"Valor Total do Documento: {total}", arrec(barra)])


g1, g2, g3 = darf("ok"), darf("soma", "1.200,00", 1200.0), darf("barras", barra=1500.0, cnpj="11.222.333/0001-81")
r = S.guias({"arquivos": [g1, g2, g3, shutil.copy(g1, f"{OUT}/ok2.pdf")], "cnpj": "11444777000161", "agenda": True})
L = r.abas[0].linhas
ck("guia certa", L[0][10] == "OK" and L[0][1:5] == ["DARF", "0561", "30/11/2026", "11.444.777/0001-61"] and L[0][9] == 1100, L[0])
ck("soma errada", "= 1.100,00, mas o total é 1.200,00" in L[1][10], L[1])
ck("código de barras e CNPJ", "cobra R$ 1.500,00" in L[2][10] and "não é o da sua empresa" in L[2][10], L[2])
ck("guia repetida", "Igual à guia ok.pdf" in L[3][10], L[3])
ck("guia na agenda", sum(x["categoria"] == "Impostos" for x in vencimentos.listar()) == 1)

# ---- códigos
itens = [("82055900", "", "5102", "00"), ("8205", "", "5102", "00"), ("22030000", "", "5405", "60"), ("22030000", "0302100", "5405", "60"),
         ("82055900", "", "6102", "00"), ("82055900", "", "1102", "00"), ("82055900", "", "5102", "102"), ("82055900", "", "5403", "00")]
ach, _ = S.conferir_codigos(nfe("cod", 9, hoje, itens))
por = {}
for x in ach:
    por.setdefault(x[0][0], []).append(x[5])
ck("itens certos não acusam", "1" not in por and "4" not in por, por)
ck("NCM, CEST, CFOP e regime", "8 dígitos" in por["2"][0] and "falta o CEST" in por["3"][0] and "dentro do estado" in por["5"][0]
   and "entrada" in por["6"][0] and "CSOSN" in por["7"][0] and "substituição" in por["8"][0], por)
tab = f"{OUT}/cest.csv"
open(tab, "w", encoding="utf-8").write("NCM;CEST\n2203;0302100\n2203;0302200\n8205;1003300\n")
r = S.codigos({"arquivos": [nfe("cod2", 10, hoje, [("22030000", "9999999", "5405", "60"), ("22030000", "0302200", "5405", "60")])], "tabela": tab})
ck("tabela própria de CEST", r.problemas == 1 and "0302100 ou 0302200" in r.abas[0].linhas[0][8], r.abas[0].linhas)

# ---- ERP
x = nfe("erp", 50, dt.date(2026, 11, 3), N * 2, dups=[("2026-12-03", 100), ("2027-01-03", 100)])
linhas, av = S.linhas_erp([x], "Parcelas")
por, sep, fd, dec, cols = S.MODELOS_ERP["TOTVS Protheus — títulos (ponto de partida)"]
S.gerar_erp(f"{OUT}/t.csv", linhas, S.ler_colunas(cols), sep, fd, dec)
t = open(f"{OUT}/t.csv", encoding="utf-8-sig").read().splitlines()
ck("CSV com o formato do modelo", len(t) == 3 and t[1] == "1;50;001;NF;11222333000181;Fornecedor Ltda;20261103;20261203;100.00", t)
for nome, m in S.MODELOS_ERP.items():
    S.ler_colunas(m[4])
try:
    S.ler_colunas("Coluna=naoexiste")
    ck("campo inexistente é explicado", False)
except F.ErroFuncao as e:
    ck("campo inexistente é explicado", "naoexiste" in str(e))

# ---- QR
pix = Q.criar_pix("gdr@exemplo.com.br", "João da Silva", "Cascavel", 123.45, "PED77")
d = Q.analisar_pix(pix)
ck("Pix criado e lido", d["valido"] and d["valor"] == 123.45 and d["nome"] == "Joao da Silva" and d["chave"] == "gdr@exemplo.com.br", d)
ck("CRC oficial do exemplo do Banco Central", Q.crc16("123456789") == "29B1")
ck("Pix alterado é denunciado", not Q.analisar_pix(pix.replace("123.45", "923.45"))["valido"])
Q.salvar_qr(pix, f"{OUT}/pix.png", "Pague aqui com Pix")
c43 = "41261111222333000181650010000012341000012345"[:43]
ch = c43 + str(fiscal.dv_chave(c43))
url = f"http://www.fazenda.pr.gov.br/nfce/qrcode?p={ch}|2|1|1|ABCDEF"
Q.imagem_qr(url, 500).save(f"{OUT}/cupom.png")
doc = pymupdf.open()
pg = doc.new_page()
pg.insert_text((60, 60), "Cupom fiscal e cobrança")
pg.insert_image(pymupdf.Rect(60, 100, 180, 220), filename=f"{OUT}/cupom.png")
pg.insert_image(pymupdf.Rect(300, 100, 440, 250), filename=f"{OUT}/pix.png")
doc.save(f"{OUT}/qr.pdf")
r = Q.ler_qr({"arquivos": [f"{OUT}/qr.pdf", f"{OUT}/pix.png", a.replace("xml", "xml") if False else f"{OUT}/ok.pdf"]})
tp = sorted(l[2] for l in r.abas[0].linhas)
ck("lê 2 QR na mesma página + imagem", tp == ["NFC-e", "Pix", "Pix"], r.abas[0].linhas)
nf = next(l for l in r.abas[0].linhas if l[2] == "NFC-e")
ck("NFC-e: número e CNPJ", nf[4] == "1234" and nf[3] == "11.222.333/0001-81", nf)
ck("avisa quem não tem QR", r.abas[1].linhas[0][0] == "ok.pdf")
for k, ok in (("45 99999-0000", "+5545999990000"), ("529.982.247-25", "52998224725"), ("11.222.333/0001-81", "11222333000181")):
    ck(f"chave Pix {k}", Q.chave_pix(k) == ok, Q.chave_pix(k))
ck("Wi-Fi e WhatsApp", Q.conteudo_qr("Wi-Fi", {"principal": "Loja;1", "nome": "se,nha"}) == "WIFI:T:WPA;S:Loja\\;1;P:se\\,nha;;"
   and Q.conteudo_qr("WhatsApp", {"principal": "(45) 99999-0000", "nome": "Olá"}) == "https://wa.me/5545999990000?text=Ol%C3%A1")
print("FALHAS:", falhas or "nenhuma")
