"""Testa identificar tipo, separar PDF com vários documentos, dossiê, endireitar escaneado, etiquetas e montagem do PDF do scanner."""
import os
import shutil
import sys

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_docs")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/saida_docs")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import fitz  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import classificar as K  # noqa: E402
import etiquetas as E  # noqa: E402
import scanner as S  # noqa: E402

falhas = []


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, "" if ok else extra)
    if not ok:
        falhas.append(nome)


NOTA = ("DANFE - Documento Auxiliar da Nota Fiscal Eletrônica\nNF-e Nº 004512  Série 1\nFolha {f}/2\nEmitente: Parafusos Silva LTDA\n"
        "CNPJ 12.345.678/0001-95\nNatureza da operação: Venda\nEmissão 10/12/2026\nValor total da nota R$ 1.250,00")
BOLETO = ("Recibo do Pagador\nBeneficiário: Parafusos Silva LTDA  CNPJ 12.345.678/0001-95\nNosso número 998877\n"
          "Local de pagamento: qualquer banco\nReferente NF 4512\nVencimento 20/12/2026\nValor do documento R$ 1.250,00\n"
          "Linha digitável 23790.00000 00000.000000 00000.000000 1 00000000125000")
COMPROV = ("Comprovante de pagamento\nPagamento efetuado em 19/12/2026\nFavorecido: Parafusos Silva LTDA\nID da transação 55AA\n"
           "Valor pago R$ 1.250,00\nAutenticação 9F8E7D")
PEDIDO = "Pedido de compra nº 777\nFornecedor Parafusos Silva LTDA CNPJ 12.345.678/0001-95\nItens: parafusos\nTotal do pedido R$ 1.250,00\nNF 4512"
CONTRATO = "CONTRATO DE PRESTAÇÃO DE SERVIÇOS\nCONTRATANTE: Empresa A. CONTRATADA: Empresa B.\nCláusula 1ª - Do objeto.\nCláusula 2ª - Da rescisão."


def pdf(nome, paginas):
    c = os.path.join(OUT, nome)
    d = fitz.open()
    for t in paginas:
        d.new_page().insert_textbox(fitz.Rect(50, 50, 550, 800), t, fontsize=11)
    d.save(c)
    d.close()
    return c


# ---- tipo
for txt, esperado in ((NOTA, "Nota fiscal"), (BOLETO, "Boleto"), (COMPROV, "Comprovante de pagamento"), (PEDIDO, "Pedido de compra"),
                      (CONTRATO, "Contrato"), ("Olá, tudo bem?", "Outro")):
    ck(f"tipo: {esperado}", K.tipo_do_texto(txt)[0] == esperado, K.tipo_do_texto(txt))
docs = [pdf("nota.pdf", [NOTA.format(f=1), NOTA.format(f=2)]), pdf("boleto.pdf", [BOLETO]), pdf("comprovante.pdf", [COMPROV]),
        pdf("pedido.pdf", [PEDIDO]), pdf("contrato.pdf", [CONTRATO])]
r = K.classificar_docs({"arquivos": docs, "pasta": os.path.join(OUT, "por_tipo"), "etiquetar": True})
tipos = [l[1] for l in r.abas[0].linhas]
ck("identificar vários", tipos == ["Nota fiscal", "Boleto", "Comprovante de pagamento", "Pedido de compra", "Contrato"], tipos)
ck("cópias por tipo", os.path.isfile(os.path.join(OUT, "por_tipo", "Boleto", "boleto.pdf")))
ck("etiquetou com o tipo", E.de(docs[1]) and E.de(docs[1])["etiquetas"] == ["Boleto"])

# ---- separar
lote = pdf("lote_scanner.pdf", [NOTA.format(f=1), NOTA.format(f=2), BOLETO, COMPROV, NOTA.replace("004512", "004600").replace(
    "Folha {f}/2", "Folha 1/1")])
ck("limites", K.limites([NOTA.format(f=1), NOTA.format(f=2), BOLETO, COMPROV]) == [(0, 1), (2, 2), (3, 3)],
   K.limites([NOTA.format(f=1), NOTA.format(f=2), BOLETO, COMPROV]))
r = K.separar({"arquivo": lote, "pasta": os.path.join(OUT, "separados")})
nomes = [l[0] for l in r.abas[0].linhas]
ck("separou em 4", len(r.arquivos) == 4 and [l[1] for l in r.abas[0].linhas] == ["1 a 2", "3", "4", "5"], r.abas[0].linhas)
ck("nomes pelo conteúdo", nomes[0].startswith("Nota fiscal") and "Parafusos Silva" in nomes[0] and nomes[1].startswith("Boleto"), nomes)

# ---- dossiê
outra = pdf("nota2.pdf", [NOTA.replace("004512", "009999").replace("1.250,00", "300,00").replace("12.345.678/0001-95", "98.765.432/0001-10")
                          .replace("Folha {f}/2", "")])
r = K.dossie({"arquivos": docs[:4] + [outra], "pasta": os.path.join(OUT, "dossies")})
lin = {l[0].lstrip("0"): l for l in r.abas[0].linhas}
ck("dossiê completo da nota 4512", "4512" in lin and lin["4512"][7] == "Completo" and lin["4512"][4] == "boleto.pdf"
   and lin["4512"][5] == "comprovante.pdf" and lin["4512"][3] == "pedido.pdf", r.abas[0].linhas)
ck("nota sem boleto acusa falta", "9999" in lin and "falta boleto" in lin["9999"][7], lin.get("9999"))
with fitz.open(os.path.join(OUT, "dossies", lin["4512"][8])) as d:
    ck("PDF do dossiê: capa + 5 páginas", d.page_count == 6 and "Dossiê da nota" in d[0].get_text(), d.page_count)

# ---- endireitar
img = Image.new("L", (1240, 1754), 255)
dr = ImageDraw.Draw(img)
try:
    fonte = ImageFont.truetype("arial.ttf", 34)
except OSError:
    fonte = ImageFont.load_default()
for i in range(30):
    dr.text((120, 120 + i * 50), "Linha de texto do documento escaneado número %02d ......" % i, fill=0, font=fonte)
torta = img.rotate(4, resample=Image.BICUBIC, fillcolor=255)
dr2 = ImageDraw.Draw(torta)
dr2.rectangle((0, 0, 1239, 30), fill=20)                # sombra na borda de cima
ang = K._angulo(torta)
ck("detecta inclinação ~4°", abs(abs(ang) - 4) <= 0.6, ang)
c_img = os.path.join(OUT, "torta.png")
torta.save(c_img, dpi=(150, 150))
esc = os.path.join(OUT, "escaneado.pdf")
d = fitz.open()
p = d.new_page(width=595, height=842)
p.insert_image(p.rect, filename=c_img)
d.save(esc)
d.close()
r = K.endireitar({"arquivo": esc, "pasta": OUT, "limpar": True, "ocr": False, "todas": False})
ck("endireitou a página", os.path.isfile(r.arquivos[0]) and abs(abs(r.abas[0].linhas[0][1]) - 4) <= 0.6, r.abas[0].linhas)
g, _ = K.endireitar_imagem(torta)
ck("sombra da borda virou branco", min(g.crop((0, 0, 1240, 10)).getdata()) > 200)

# ---- etiquetas
E.marcar([docs[0]], "Urgente, a pagar", "ligar para o fornecedor")
E.marcar([docs[0], docs[2]], ["Pago"])
ck("etiquetas somam", E.de(docs[0])["etiquetas"] == ["Nota fiscal", "Urgente", "a pagar", "Pago"] and E.de(docs[0])["obs"] == "ligar para o fornecedor",
   E.de(docs[0]))
ck("contagem por etiqueta", E.todas().get("Pago") == 2, E.todas())
ck("filtro e busca", [x["nome"] for x in E.listar("pago", "comprov")] == ["comprovante.pdf"])
movido = os.path.join(OUT, "movido.pdf")
shutil.copy(docs[0], movido)
ck("reconhece arquivo copiado pelo conteúdo", E.de(movido) and E.de(movido)["obs"] == "ligar para o fornecedor")
E.marcar([docs[2]], [], "", substituir=True)
ck("tirar tudo remove o registro", E.de(docs[2]) is None)

# ---- scanner (sem abrir a janela do Windows)
ck("mensagem sem scanner", "Nenhum scanner" in S._erro_wia(Exception("(-2145320939, 'WIA')")))
saida = os.path.join(OUT, "scanner.pdf")
msg = S.montar_pdf([c_img, c_img], saida, arrumar=True, aplicar_ocr=False)
ck("PDF do scanner", "2 página" in msg and fitz.open(saida).page_count == 2, msg)

print("FALHAS:", ", ".join(falhas) if falhas else "nenhuma")
