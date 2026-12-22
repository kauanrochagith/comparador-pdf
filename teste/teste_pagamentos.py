"""Testa conferir pagamentos (beneficiário, banco e Pix trocados), CNAB 240/400 e leitura de certidões."""
import datetime as dt
import os
import shutil
import sys

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_pag")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/saida_pag")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import fitz  # noqa: E402

import cadastros as D  # noqa: E402
import fiscal  # noqa: E402
import pagamentos as P  # noqa: E402
import qrcodes  # noqa: E402

falhas = []
H = dt.date.today()


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, "" if ok else extra)
    if not ok:
        falhas.append(nome)


def linha_boleto(banco: str, valor: float, venc: dt.date) -> str:
    fator = (venc - dt.date(2022, 5, 29)).days + 1000
    livre = "1234567890123456789012345"
    sem = banco + "9" + f"{fator:04d}" + f"{round(valor * 100):010d}" + livre
    dv = fiscal._mod11_barras(sem)
    b = sem[:4] + str(dv) + sem[4:]
    c1 = b[0:4] + b[19:24]
    c2, c3 = b[24:34], b[34:44]
    return (f"{c1[:5]}.{c1[5:]}{fiscal._mod10(c1)} {c2[:5]}.{c2[5:]}{fiscal._mod10(c2)} {c3[:5]}.{c3[5:]}{fiscal._mod10(c3)} "
            f"{b[4]} {b[5:19]}"), b


def pdf(nome, texto, png=None):
    c = os.path.join(OUT, nome)
    d = fitz.open()
    p = d.new_page()
    p.insert_textbox(fitz.Rect(50, 50, 550, 500), texto, fontsize=10)
    if png:
        p.insert_image(fitz.Rect(50, 520, 250, 720), filename=png)
    d.save(c)
    d.close()
    return c


VENC = H + dt.timedelta(days=10)
NOTA = ("DANFE Documento Auxiliar da Nota Fiscal Eletrônica\nNF-e Nº 004512\nEmitente: Parafusos Silva LTDA\nCNPJ 12.345.678/0001-95\n"
        "Natureza da operação: Venda\nValor total da nota R$ 1.250,00")
l237, _ = linha_boleto("237", 1250.00, VENC)
l341, _ = linha_boleto("341", 1250.00, VENC)
ck("linha de teste válida", fiscal.analisar_linha(l237).valido)
nota = pdf("nota.pdf", NOTA)


def boleto(nome, linha, cnpj="12.345.678/0001-95", empresa="Parafusos Silva LTDA"):
    return pdf(nome, f"Recibo do Pagador\nBeneficiário: {empresa} CNPJ {cnpj}\nNosso número 998877\nLocal de pagamento: qualquer banco\n"
                     f"Referente NF 4512\nValor do documento R$ 1.250,00\n{linha}")


# ---- 1ª vez: tudo certo, guarda o banco
r = P.conferir_pagamentos({"arquivos": [nota, boleto("boleto_ok.pdf", l237)], "guardar": True})
ck("boleto certo: sem alerta", r.problemas == 0 and r.abas[-1].linhas[0][8] == "Primeira vez: dados guardados", r.abas[-1].linhas)
# ---- beneficiário diferente
r = P.conferir_pagamentos({"arquivos": [nota, boleto("boleto_golpe.pdf", l237, "98.765.432/0001-10", "Fulano Pagamentos ME")]})
ck("beneficiário ≠ emitente", any("outra empresa" in l[3] for l in r.abas[0].linhas), r.abas[0].linhas)
# ---- banco mudou
r = P.conferir_pagamentos({"arquivos": [nota, boleto("boleto_banco.pdf", l341)]})
ck("banco do boleto mudou", any("Bradesco" in l[3] for l in r.abas[0].linhas), r.abas[0].linhas)
# ---- Pix diferente do cadastrado
D.salvar(D.CADASTROS["fornecedores"], {"nome": "Parafusos Silva LTDA", "doc": "12.345.678/0001-95", "pix": "financeiro@parafusos.exemplo"})
payload = qrcodes.criar_pix("golpista@exemplo.com", "PARAFUSOS SILVA", "CASCAVEL", 1250.00)
png = os.path.join(OUT, "pix.png")
qrcodes.imagem_qr(payload).save(png)
r = P.conferir_pagamentos({"arquivos": [nota, pdf("pix.pdf", "Pague com Pix\nValor R$ 1.250,00", png)]})
ck("chave Pix diferente", any("Chave Pix" in l[2] for l in r.abas[0].linhas), [l[:3] for l in r.abas[0].linhas])
ck("beneficiário lido", P._beneficiario("Beneficiário\nACME Peças LTDA - CNPJ 11.222.333/0001-81\nAgência") ==
   ("ACME Peças LTDA", "11.222.333/0001-81"), P._beneficiario("Beneficiário\nACME Peças LTDA - CNPJ 11.222.333/0001-81\nAgência"))


# ---- CNAB 240
def put(l, i, t):
    return l[:i] + t + l[i + len(t):]


def reg(lote, tipo, seg="", **campos):
    l = " " * 240
    l = put(l, 0, "237")
    l = put(l, 3, lote)
    l = put(l, 7, tipo)
    if seg:
        l = put(l, 13, seg)
    for pos, t in campos.values():
        l = put(l, pos, t)
    return l


def dmy(d):
    return d.strftime("%d%m%Y")


_, barras = linha_boleto("341", 300.00, VENC)
pagamentos = [("Parafusos Silva LTDA", "12345678000195", "237", "01234", "000000056789", "1", "NF4512", 1250.00),
              ("Cabos Sul LTDA", "11222333000181", "341", "00456", "000000011111", "2", "NF7001", 800.00),
              ("Cabos Sul LTDA", "11222333000181", "341", "00456", "000000011111", "2", "NF7001", 800.00),      # repetido
              ("Fulano", "12345678900", "104", "00001", "000000000001", "0", "REEMB1", 90.00)]               # CPF inválido
linhas = [reg("0000", "0", a=(72, "MINHA EMPRESA".ljust(30)), b=(142, "1")), reg("0001", "1")]
seq = 0
for nome, doc, bco, ag, cc, dv, seu, valor in pagamentos:
    seq += 1
    linhas.append(reg("0001", "3", "A", s=(8, f"{seq:05d}"), b=(20, bco), a=(23, ag), c=(29, cc), d=(41, dv), n=(43, nome.ljust(30)),
                      u=(73, seu.ljust(20)), dt=(93, dmy(VENC)), v=(119, f"{round(valor * 100):015d}")))
    seq += 1
    linhas.append(reg("0001", "3", "B", s=(8, f"{seq:05d}"), d=(18, doc.zfill(14))))
seq += 1
linhas.append(reg("0001", "3", "J", s=(8, f"{seq:05d}"), b=(17, barras), n=(61, "Energia Boa SA".ljust(30)), dt=(91, dmy(VENC)),
                  v=(99, f"{30000:015d}"), u=(182, "LUZ-12".ljust(20))))
total = sum(p[7] for p in pagamentos) + 300
n_lote = len(linhas) - 1 + 1
linhas.append(reg("0001", "5", q=(17, f"{n_lote:06d}"), s=(23, f"{round(total * 100):018d}")))
linhas.append(reg("9999", "9", q=(23, f"{len(linhas) + 1:06d}")))
rem = os.path.join(OUT, "remessa.rem")
with open(rem, "w", encoding="latin-1", newline="\r\n") as f:
    f.write("\n".join(linhas) + "\n")
info = P.ler_cnab(rem)
ck("CNAB 240 lido", info["layout"] == "CNAB 240" and info["tipo"] == "Remessa" and len(info["titulos"]) == 5 and not info["problemas"],
   (len(info["titulos"]), info["problemas"]))
D.salvar(D.CADASTROS["fornecedores"], dict(D.listar(D.CADASTROS["fornecedores"])[0], banco="237 / 1234 / 99999-9"))
r = P.cnab({"remessa": rem, "guardar": True})
sit = {l[0]: l[8] for l in r.abas[0].linhas}
ck("CNAB: repetido", any("repetido" in s for s in sit.values()), sit)
ck("CNAB: CPF inválido", any("CPF/CNPJ inválido" in s for s in sit.values()), sit)
ck("CNAB: conta diferente da cadastrada", "CONTA DIFERENTE" in sit[3], sit[3])
ck("CNAB: boleto J com barras ok", sit[max(sit)] == "OK", sit)
# retorno: 1º pago, 2º rejeitado
ret_l = list(linhas)
ret_l[0] = put(ret_l[0], 142, "2")
ret_l[2] = put(ret_l[2], 230, "00".ljust(10))
ret_l[4] = put(ret_l[4], 230, "AN".ljust(10))
ret = os.path.join(OUT, "retorno.ret")
with open(ret, "w", encoding="latin-1") as f:
    f.write("\n".join(ret_l) + "\n")
r = P.cnab({"remessa": rem, "retorno": ret, "guardar": False})
rb = {l[0]: l[5] for l in r.abas[1].linhas}
ck("retorno: rejeitado com motivo", ["NF7001", "REJEITADO"] in [[l[0], l[5]] for l in r.abas[1].linhas] and any("Conta do favorecido" in l[4] for l in r.abas[1].linhas),
   r.abas[1].linhas)
# trailer errado
ruim = list(linhas)
ruim[-2] = put(ruim[-2], 23, f"{1:018d}")
with open(os.path.join(OUT, "ruim.rem"), "w", encoding="latin-1") as f:
    f.write("\n".join(ruim))
ck("CNAB: total do trailer errado", any("total no trailer" in p for p in P.ler_cnab(os.path.join(OUT, "ruim.rem"))["problemas"]))
# CNAB 400
l4 = [put(put(put(" " * 400, 0, "01"), 46, "MINHA EMPRESA".ljust(30)), 76, "237")]
for i, (seu, val, nome) in enumerate((("T1", 150.0, "Cliente A"), ("T2", 99.9, "Cliente B")), 2):
    x = put(" " * 400, 0, "1")
    x = put(x, 110, seu.ljust(10))
    x = put(x, 120, VENC.strftime("%d%m%y"))
    x = put(x, 126, f"{round(val * 100):013d}")
    x = put(x, 220, "12345678000195")
    x = put(x, 234, nome.ljust(40))
    x = put(x, 394, f"{i:06d}")
    l4.append(x)
l4.append(put(put(" " * 400, 0, "9"), 394, f"{4:06d}"))
c400 = os.path.join(OUT, "cobranca400.rem")
with open(c400, "w", encoding="latin-1") as f:
    f.write("\n".join(l4))
i4 = P.ler_cnab(c400)
ck("CNAB 400 lido", i4["layout"].startswith("CNAB 400") and [t["valor"] for t in i4["titulos"]] == [150.0, 99.9] and not i4["problemas"],
   i4)
with open(os.path.join(OUT, "nao.txt"), "w") as f:
    f.write("isto não é CNAB\n")
try:
    P.ler_cnab(os.path.join(OUT, "nao.txt"))
    ck("recusa arquivo que não é CNAB", False)
except Exception as e:  # noqa: BLE001
    ck("recusa arquivo que não é CNAB", "não parece um arquivo CNAB" in str(e), e)

# ---- certidões
v1 = (H + dt.timedelta(days=100)).strftime("%d/%m/%Y")
v2 = (H + dt.timedelta(days=5)).strftime("%d/%m/%Y")
v3 = (H - dt.timedelta(days=3)).strftime("%d/%m/%Y")
c1 = pdf("cnd.pdf", f"MINISTÉRIO DA FAZENDA\nCERTIDÃO NEGATIVA DE DÉBITOS RELATIVOS AOS TRIBUTOS FEDERAIS E À DÍVIDA ATIVA DA UNIÃO\n"
                    f"Nome: PARAFUSOS SILVA LTDA\nCNPJ: 12.345.678/0001-95\nVálida até {v1}.")
c2 = pdf("crf.pdf", f"CERTIFICADO DE REGULARIDADE DO FGTS - CRF\nRazão Social: PARAFUSOS SILVA LTDA\nInscrição: 12.345.678/0001-95\n"
                    f"Validade: {H.strftime('%d/%m/%Y')} a {v2}")
c3 = pdf("cndt.pdf", f"CERTIDÃO NEGATIVA DE DÉBITOS TRABALHISTAS\nNome: CABOS SUL LTDA\nCNPJ: 11.222.333/0001-81\nValidade: {v3}")
r = P.certidoes({"arquivos": [c1, c2, c3], "dias": 15, "guardar": True})
sit = {l[0]: (l[3], l[7]) for l in r.abas[0].linhas}
ck("CND válida", sit["cnd.pdf"] == ("CND Federal", "Válida"), sit)
ck("FGTS vence em 5 dias", sit["crf.pdf"][0] == "FGTS (CRF)" and sit["crf.pdf"][1] == "Vence em 5 dias", sit)
ck("CNDT vencida", sit["cndt.pdf"][0] == "Trabalhista (CNDT)" and sit["cndt.pdf"][1].startswith("VENCIDA"), sit)
cad = D.listar(D.CADASTROS["certidoes"])
ck("guardou no cadastro", len(cad) == 3 and any(x["validade"] == (H + dt.timedelta(days=5)).isoformat() for x in cad), cad)
P.certidoes({"arquivos": [c1], "dias": 15, "guardar": True})
ck("não duplica a mesma certidão", len(D.listar(D.CADASTROS["certidoes"])) == 3)
avisos = D._verificar()
ck("sino avisa a certidão perto de vencer", any("Certidão" in a.get("titulo", "") + a.get("texto", "") for a in avisos),
   [a.get("titulo") for a in avisos])

print("FALHAS:", ", ".join(falhas) if falhas else "nenhuma")
