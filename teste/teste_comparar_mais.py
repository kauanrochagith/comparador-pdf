"""Testa: pastas de versões, linha do tempo, tabelas célula a célula, modelo × vários, três versões, selo e limpeza."""
import os
import shutil
import sys
import time
import zipfile

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_cmais")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/saida_cmais")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import fitz  # noqa: E402
import openpyxl  # noqa: E402

import comparar_mais as M  # noqa: E402

falhas = []


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, "" if ok else extra)
    if not ok:
        falhas.append(nome)


def pdf(caminho, texto, meta=None, nota=False):
    d = fitz.open()
    p = d.new_page()
    p.insert_textbox(fitz.Rect(50, 50, 550, 800), texto, fontsize=11)
    if nota:
        p.add_text_annot((60, 60), "comentário interno: dar desconto de no máximo 5%")
    if meta:
        d.set_metadata(meta)
    d.save(caminho)
    d.close()
    return caminho


# ---- nome_chave
ck("nome sem versão", M.nome_chave("Contrato Silva v2.pdf") == M.nome_chave("contrato_silva - final.docx") == "contrato silva",
   M.nome_chave("contrato_silva - final.docx"))
ck("nome com data e (1)", M.nome_chave("Proposta 2026-01-10 (1).pdf") == "proposta")

# ---- pastas de versões
pa, pb = os.path.join(OUT, "antiga"), os.path.join(OUT, "nova")
os.makedirs(pa)
os.makedirs(pb)
pdf(os.path.join(pa, "Contrato Silva v1.pdf"), "O prazo de entrega é de 30 dias. O valor total é R$ 1.000,00.")
pdf(os.path.join(pb, "Contrato Silva v2.pdf"), "O prazo de entrega é de 15 dias. O valor total é R$ 1.000,00.")
pdf(os.path.join(pa, "Termo.pdf"), "Texto igual nas duas versões.")
pdf(os.path.join(pb, "Termo final.pdf"), "Texto igual nas duas versões.")
pdf(os.path.join(pb, "Aditivo.pdf"), "Documento novo.")
r = M.pastas_versoes({"pasta_a": pa, "pasta_b": pb, "maiusculas": True})
sit = {l[0]: l[1] for l in r.abas[0].linhas}
ck("pastas: par alterado, igual e novo", sit.get("Contrato Silva v2.pdf") == "Alterado" and sit.get("Termo final.pdf") == "Igual"
   and sit.get("Aditivo.pdf") == "Só na pasta nova", sit)
ck("pastas: diferença mostrada", any("30" in l[2] and "15" in l[3] for l in r.abas[1].linhas), r.abas[1].linhas)

# ---- linha do tempo
vs = []
for i, t in enumerate(["Multa de 2%. Prazo de 30 dias.", "Multa de 2%. Prazo de 45 dias.", "Multa de 10%. Prazo de 45 dias. Foro de Curitiba."], 1):
    vs.append(pdf(os.path.join(OUT, f"Acordo rev{i}.pdf"), t))
    time.sleep(0.05)
r = M.linha_tempo({"arquivos": list(reversed(vs)), "ordem": "Pelo nome (v1, v2, rev3…)"})
ck("linha: ordena por rev", [l[1] for l in r.abas[0].linhas] == ["Acordo rev1.pdf", "Acordo rev2.pdf", "Acordo rev3.pdf"],
   [l[1] for l in r.abas[0].linhas])
ck("linha: maior mudança v2→v3", "da v2 para a v3" in r.resumo and r.grafico, r.resumo)

# ---- tabelas célula a célula
xa, xb = os.path.join(OUT, "precos_antigo.xlsx"), os.path.join(OUT, "precos_novo.xlsx")
for c, linhas in ((xa, [["Código", "Produto", "Preço"], ["A1", "Parafuso", 1.50], ["B2", "Porca", 0.80], ["C3", "Arruela", 0.20]]),
                  (xb, [["Código", "Produto", "Preço"], ["B2", "Porca", 0.80], ["A1", "Parafuso", 1.65], ["D4", "Bucha", 0.35]])):
    wb = openpyxl.Workbook()
    for l in linhas:
        wb.active.append(l)
    wb.save(c)
r = M.tabelas_celulas({"arquivo_a": xa, "arquivo_b": xb, "chave": "", "tolerancia": 0, "maiusculas": True})
cel = r.abas[0].linhas
ck("tabelas: preço do A1 mudou (fora de ordem)", len(cel) == 1 and cel[0][1] == "A1" and cel[0][2] == "Preço"
   and abs(cel[0][5] - 0.15) < 1e-9, cel)
ck("tabelas: linha nova e retirada", [l[1] for l in r.abas[1].linhas] == ["D4"] and [l[1] for l in r.abas[2].linhas] == ["C3"],
   (r.abas[1].linhas, r.abas[2].linhas))
r2 = M.tabelas_celulas({"arquivo_a": xa, "arquivo_b": xb, "chave": "", "tolerancia": 0.2, "maiusculas": True})
ck("tabelas: tolerância", not r2.abas[0].linhas)

# ---- modelo × vários
mod = pdf(os.path.join(OUT, "modelo.pdf"), "CONTRATO. O locatário pagará R$ 1.000,00 até o dia 5. A multa por atraso é de 2%. "
          "O foro é o da comarca de Cascavel.")
d1 = pdf(os.path.join(OUT, "contrato_ana.pdf"), "CONTRATO. O locatário pagará R$ 2.500,00 até o dia 10. A multa por atraso é de 2%. "
         "O foro é o da comarca de Cascavel.")
d2 = pdf(os.path.join(OUT, "contrato_beto.pdf"), "CONTRATO. O locatário pagará R$ 1.000,00 até o dia 5. A multa por atraso é de 20% "
         "e juros de 5% ao mês. O foro é o da comarca de São Paulo.")
r = M.modelo_varios({"modelo": mod, "arquivos": [d1, d2], "ignorar_preenchidos": True})
sit = {l[0]: l[5] for l in r.abas[0].linhas}
ck("modelo: preenchimento não conta", sit["contrato_ana.pdf"] == "Segue o modelo", sit)
ck("modelo: texto mexido aparece", sit["contrato_beto.pdf"] == "Diferente do modelo" and any(
    "São Paulo" in l[3] for l in r.abas[1].linhas), r.abas[1].linhas)

# ---- três versões
o = pdf(os.path.join(OUT, "orig.pdf"), "Cláusula 1. O preço é fixo. Cláusula 2. A entrega é em 30 dias. Cláusula 3. A multa é de 2%.")
e = pdf(os.path.join(OUT, "minha.pdf"), "Cláusula 1. O preço é fixo. Cláusula 2. A entrega é em 20 dias. Cláusula 3. A multa é de 2%.")
x = pdf(os.path.join(OUT, "deles.pdf"), "Cláusula 1. O preço é reajustável. Cláusula 2. A entrega é em 45 dias. Cláusula 3. A multa é de 2%.")
r = M.tres_versoes({"original": o, "minha": e, "outra": x})
sits = [l[0] for l in r.abas[0].linhas]
ck("três: só a outra parte mudou o preço", any(s == "Só a outra parte mudou" for s in sits), r.abas[0].linhas)
ck("três: conflito na entrega", any(s.startswith("CONFLITO") for s in sits) and "1 conflitos" in r.resumo, r.resumo)

# ---- selo
import revisao  # noqa: E402

a, b = os.path.join(OUT, "Contrato Silva v1.pdf"), os.path.join(OUT, "Contrato Silva v2.pdf")
shutil.copy(os.path.join(pa, "Contrato Silva v1.pdf"), a)
shutil.copy(os.path.join(pb, "Contrato Silva v2.pdf"), b)
op = revisao.Opcoes()
res = revisao.comparar(a, b, op)
rev = revisao.nova(a, b, op)
rel = os.path.join(OUT, "relatorio.pdf")
revisao.relatorio(rev, res, rel)
r = M.verificar_selo({"relatorio": rel, "arquivos": [a, b]})
ck("selo íntegro", r.problemas == 0 and "íntegro" in r.resumo, r.resumo)
pdf(b, "O prazo de entrega é de 10 dias.")
r = M.verificar_selo({"relatorio": rel, "arquivos": [a, b]})
ck("selo acusa arquivo trocado", r.problemas == 1, [l[0] for l in r.abas[0].linhas])

# ---- limpar antes de enviar
sujo = pdf(os.path.join(OUT, "proposta.pdf"), "Proposta comercial.", {"author": "Fulano da Silva", "title": "rascunho interno"}, nota=True)
from docx import Document  # noqa: E402

dx = os.path.join(OUT, "carta.docx")
doc = Document()
doc.add_paragraph("Carta ao cliente.")
doc.core_properties.author = "Fulano da Silva"
doc.core_properties.last_modified_by = "Beltrano"
doc.save(dx)
limpos = os.path.join(OUT, "limpos")
r = M.limpar_envio({"arquivos": [sujo, dx], "pasta": limpos, "anotacoes": True})
lp = os.path.join(limpos, "proposta (limpo).pdf")
with fitz.open(lp) as d:
    ck("PDF limpo: sem autor e sem anotação", not d.metadata.get("author") and not list(d[0].annots() or [])
       and "Proposta" in d[0].get_text(), d.metadata)
with zipfile.ZipFile(os.path.join(limpos, "carta (limpo).docx")) as z:
    core_xml = z.read("docProps/core.xml").decode()
ck("Word limpo: sem autor", "Fulano" not in core_xml and "Beltrano" not in core_xml, core_xml[:300])
ck("Word limpo abre", Document(os.path.join(limpos, "carta (limpo).docx")).paragraphs[0].text == "Carta ao cliente.")
ck("original intacto", fitz.open(sujo).metadata.get("author") == "Fulano da Silva")
ck("relatório da limpeza", "Fulano" in r.abas[0].linhas[0][1] and "anotações" in r.abas[0].linhas[0][1], r.abas[0].linhas)

print("FALHAS:", ", ".join(falhas) if falhas else "nenhuma")
