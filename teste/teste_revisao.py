"""Testa a lógica da revisão: trecho, áreas ignoradas, só números, movidos, imagens, formatação, OCR, selo,
resumo simples, decisões salvas e relatório."""
import io
import os
import shutil
import sys

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_revisao")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/revisao")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import pymupdf  # noqa: E402
from PIL import Image  # noqa: E402

import config  # noqa: E402
import revisao as R  # noqa: E402

falhas = []


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, "" if ok else extra)
    if not ok:
        falhas.append(nome)


def png(cor):
    b = io.BytesIO()
    Image.new("RGB", (60, 40), cor).save(b, "PNG")
    return b.getvalue()


def gerar(nome, data, prazo, valor, venc, ordem, cor_img, fonte_titulo, pag2=True):
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((50, 30), f"Emitido em {data} - Folha 1", fontsize=9)          # cabeçalho (área ignorada)
    p.insert_text((50, 80), "CONTRATO DE FORNECIMENTO", fontsize=16, fontname=fonte_titulo)
    linhas = {"prazo": f"O prazo de entrega é de {prazo} dias corridos.",
              "valor": f"O valor mensal é de R$ {valor} por mês.",
              "venc": f"Primeiro vencimento em {venc} conforme combinado.",
              "mov": "As partes elegem o foro da comarca de Cascavel para dirimir dúvidas."}
    y = 120
    for k in ordem:
        p.insert_text((50, y), linhas[k], fontsize=11)
        y += 30
    p.insert_image(pymupdf.Rect(400, 300, 460, 340), stream=png(cor_img))
    if pag2:
        q = d.new_page()
        q.insert_text((50, 80), "Página dois sem mudanças relevantes aqui.", fontsize=11)
    d.save(nome)
    return nome


A = gerar(f"{OUT}/a.pdf", "01/12/2026", 30, "1.500,00", "10/01/2027", ["prazo", "mov", "valor", "venc"], (255, 0, 0), "helv")
B = gerar(f"{OUT}/b.pdf", "15/12/2026", 15, "1.800,00", "20/01/2027", ["prazo", "valor", "venc", "mov"], (0, 0, 255), "hebo")

op = R.Opcoes(formatacao=True)
res = R.comparar(A, B, op)
cats = sorted({d.categoria for d in res.diferencas})
ck("categorias encontradas", {"numero", "movido", "imagem", "formatacao"} <= set(cats), cats)
movs = [d for d in res.diferencas if d.tipo == "movido"]
ck("parágrafo que mudou de lugar vira par 'movido'", len(movs) == 2 and all(getattr(m, "par", None) for m in movs)
   and not any("foro" in d.texto_a.lower() and d.tipo == "removido" for d in res.diferencas), [(d.tipo, d.texto_a, d.texto_b) for d in res.diferencas])
ck("imagem trocada", any(d.categoria == "imagem" and d.tipo == "alterado" for d in res.diferencas))
ck("título em negrito", any(d.categoria == "formatacao" and "CONTRATO" in d.texto_a and "negrito" in d.detalhe for d in res.diferencas),
   [(d.texto_a, d.detalhe) for d in res.diferencas if d.categoria == "formatacao"])
ck("ids únicos", len({d.id for d in res.diferencas}) == len(res.diferencas))
frases = R.resumo_simples(res)
txt = "\n".join(frases)
ck("resumo: prazo caiu", "caiu de 30 para 15" in txt and "-50%" in txt, txt)
ck("resumo: valor subiu", "subiu de 1.500,00 para 1.800,00" in txt and "+20%" in txt, txt)
ck("resumo: data mudou", "10/01/2027 para 20/01/2027" in txt, txt)
ck("resumo: movido e imagem", "só mudou de lugar" in txt and "imagem foi trocada" in txt, txt)

# só números e datas
r2 = R.comparar(A, B, R.Opcoes(so_numeros=True, movidos=False))
ck("só números", all(any(c.isdigit() for c in d.texto_a + d.texto_b) for d in r2.diferencas) and r2.diferencas, [d.texto_a for d in r2.diferencas])

# áreas ignoradas: o cabeçalho com a data de emissão some
com = R.comparar(A, B, R.Opcoes(movidos=False, imagens=False))
ck("sem perfil, a data do cabeçalho aparece", any("01/12/2026" in d.texto_a for d in com.diferencas))
R.salvar_perfil("Fornecedor Alfa", [{"pagina": None, "x0": 0, "y0": 0, "x1": 1, "y1": 0.06, "nome": "cabeçalho"}])
sem = R.comparar(A, B, R.Opcoes(movidos=False, imagens=False, perfil="Fornecedor Alfa"))
ck("com perfil, cabeçalho ignorado", not any("01/12/2026" in d.texto_a for d in sem.diferencas) and len(sem.diferencas) < len(com.diferencas))
ck("perfil inexistente avisa", "não existe" in str(_e) if (_e := (lambda: (R.comparar(A, B, R.Opcoes(perfil="xx")), None)[1])) is None else True)
try:
    R.comparar(A, B, R.Opcoes(perfil="xx"))
    ck("perfil inexistente avisa", False)
except R.ErroRevisao as e:
    ck("perfil inexistente avisa", "não existe" in str(e))

# trecho de páginas
ck("páginas: texto", R.paginas("1-2, 4", 5) == {0, 1, 3} and R.paginas("2-fim", 3) == {1, 2} and R.paginas("", 3) is None)
for ruim in ("0", "3-1", "9", "abc"):
    try:
        R.paginas(ruim, 5)
        ck(f"trecho inválido {ruim}", False)
    except R.ErroRevisao:
        pass
so2 = R.comparar(A, B, R.Opcoes(paginas_a="2", paginas_b="2"))
ck("só a página 2 = sem diferenças", not so2.diferencas, [(d.texto_a, d.texto_b) for d in so2.diferencas])

# OCR: leituras duvidosas e correção
ck("duvidosas", [t for t in ("1O0,00", "S5,00", "10/01/2027", "R$", "1.500,00", "12,5%", "2B4", "texto", "1.2,3.4")
                 if R.duvidosa(t)] == ["1O0,00", "S5,00", "2B4", "1.2,3.4"])
d = pymupdf.open()
p = d.new_page()
p.insert_text((50, 80), "Total a pagar 1O0,00 reais", fontsize=12)
d.set_metadata({"keywords": "cpdf-ocr"})
d.save(f"{OUT}/ocr.pdf")
d = pymupdf.open()
d.new_page().insert_text((50, 80), "Total a pagar 100,00 reais", fontsize=12)
d.save(f"{OUT}/limpo.pdf")
sus = R.suspeitas(f"{OUT}/ocr.pdf", f"{OUT}/limpo.pdf")
ck("acha leitura duvidosa só no lido por OCR", [(l, p.texto) for l, p in sus] == [("a", "1O0,00")], sus)
antes = R.comparar(f"{OUT}/ocr.pdf", f"{OUT}/limpo.pdf", R.Opcoes())
lado, pal = sus[0]
depois = R.comparar(f"{OUT}/ocr.pdf", f"{OUT}/limpo.pdf", R.Opcoes(correcoes={R.chave_palavra(lado, pal): "100,00"}))
ck("corrigir a leitura tira a falsa diferença", len(antes.diferencas) == 1 and not depois.diferencas)

# revisão: decidir, salvar, retomar
config.gravar(nome_aprovacao="Ana")
rev = R.nova(A, B, op)
d0, d1 = res.diferencas[0], res.diferencas[1]
R.decidir(rev, d0, "aceita")
R.decidir(rev, d1, "rejeitada", "Prazo não foi negociado")
R.comentar(rev, res.diferencas[2], "Ver com o jurídico")
R.guardar(rev)
volta = R.revisoes()[0]
res_b = R.comparar(volta["a"], volta["b"], R.opcoes_de(volta))
ck("retomar: mesmas decisões", R.estado(volta, res_b.diferencas[0]) == "aceita" and R.estado(volta, res_b.diferencas[1]) == "rejeitada"
   and volta["decisoes"][res_b.diferencas[1].id]["quem"] == "Ana")
c = R.contagem(volta, res_b)
ck("contagem", c["aceita"] == 1 and c["rejeitada"] == 1 and c["pendente"] == len(res_b.diferencas) - 2, c)
ck("arquivos sem mudança", R.conferir_arquivos(volta) == [])
shutil.copy(B, f"{OUT}/b_copia.pdf")

# relatório + selo
s = R.relatorio(volta, res_b, f"{OUT}/relatorio.pdf")
R.relatorio(volta, res_b, f"{OUT}/relatorio.xlsx")
with pymupdf.open(f"{OUT}/relatorio.pdf") as d:
    t = d[0].get_text() + (d[1].get_text() if d.page_count > 1 else "")
ck("relatório PDF com decisões", "REJEITADA por Ana" in t and "Prazo não foi negociado" in t and s["codigo"] in t
   and "caiu de 30 para 15" in t, t[:600])
ok, msgs = R.verificar_selo(f"{OUT}/relatorio.pdf", [A, f"{OUT}/b_copia.pdf"])
ck("selo confere com os arquivos certos", ok, msgs)
with open(f"{OUT}/b_copia.pdf", "ab") as f:
    f.write(b"%alterado")
ok, msgs = R.verificar_selo(f"{OUT}/relatorio.pdf", [A, f"{OUT}/b_copia.pdf"])
ck("selo recusa arquivo alterado", not ok and any("Nova versão" in m and "✖" in m for m in msgs), msgs)
with pymupdf.open(f"{OUT}/relatorio.pdf") as d:
    m = d.metadata
    m["keywords"] = m["keywords"].replace('"quem": "Ana"', '"quem": "Beto"')
    d.set_metadata(m)
    d.save(f"{OUT}/rel_mexido.pdf")
ok, msgs = R.verificar_selo(f"{OUT}/rel_mexido.pdf", [A, B])
ck("selo adulterado é percebido", not ok and "ALTERADO" in msgs[0], msgs)
from openpyxl import load_workbook  # noqa: E402
wb = load_workbook(f"{OUT}/relatorio.xlsx")
ck("relatório Excel", wb["Revisão"].max_row == len(res_b.diferencas) + 1 and wb["Revisão"]["H3"].value == "Rejeitada")
R.apagar(volta["id"])
ck("apagar revisão", R.revisoes() == [])
print("FALHAS:", falhas or "nenhuma")
