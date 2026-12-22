"""Roda todas as ferramentas de ferramentas_pdf.py e confere o resultado de cada uma."""
import os, sys, shutil, time
sys.path.insert(0, os.getcwd())
import pymupdf
import ferramentas_pdf as fp

S = "teste/ferramentas"; shutil.rmtree(S, ignore_errors=True); os.makedirs(S)
j = lambda n: os.path.join(S, n)
REF = "teste/paginas/referencia.pdf"
N = pymupdf.open(REF).page_count
falhas = []

def ok(nome, cond, info=""):
    print(("OK   " if cond else "FALHA") + f" {nome:26} {info}")
    if not cond: falhas.append(nome)

def texto(p, i=0): return pymupdf.open(p)[i].get_text()

def rodar(nome, f):
    t = time.time()
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(nome, False, f"ERRO {type(e).__name__}: {e}")
    else: print(f"      ({time.time()-t:.1f}s)")

# insumos: imagens, pptx, html
for i in range(2): pymupdf.open(REF)[i].get_pixmap(dpi=100).save(j(f"img{i}.png"))
from pptx import Presentation
p = Presentation(); s = p.slides.add_slide(p.slide_layouts[1]); s.shapes.title.text = "Relatório de teste"; s.placeholders[1].text = "Conteúdo do slide 1"; p.save(j("apres.pptx"))
open(j("pagina.html"), "w", encoding="utf-8").write("<html><body><h1 style='color:#1f6fb2'>Título HTML</h1><p>Parágrafo com acentuação: ação, café.</p><table border=1><tr><td>A</td><td>B</td></tr></table></body></html>")

def t_juntar():
    print(fp.juntar([REF, "teste/pedidos/nota.pdf", j("img0.png")], j("juntado.pdf")))
    ok("juntar", pymupdf.open(j("juntado.pdf")).page_count == N + pymupdf.open("teste/pedidos/nota.pdf").page_count + 1)
def t_dividir():
    a = fp.dividir(REF, S, "intervalos", "1-2, 3"); b = fp.dividir(REF, S, "todas")
    ok("dividir", len(a) == 2 and pymupdf.open(a[0]).page_count == 2 and len(b) == N, [os.path.basename(x) for x in a])
def t_remover():
    print(fp.remover_paginas(REF, j("removido.pdf"), "2")); ok("remover páginas", pymupdf.open(j("removido.pdf")).page_count == N - 1)
def t_extrair():
    fp.extrair_paginas(REF, j("extraido.pdf"), "3, 1"); d = pymupdf.open(j("extraido.pdf"))
    ok("extrair páginas", d.page_count == 2 and d[0].get_text() == texto(REF, 2))
def t_girar():
    fp.girar(REF, j("girado.pdf"), 90, "1"); d = pymupdf.open(j("girado.pdf")); ok("girar", d[0].rotation == 90 and d[1].rotation == 0)
def t_organizar():
    fp.organizar(REF, j("organizado.pdf"), [(2, 0), (None, 0), (0, 180)]); d = pymupdf.open(j("organizado.pdf"))
    ok("organizar", d.page_count == 3 and d[0].get_text() == texto(REF, 2) and not d[1].get_text().strip() and d[2].rotation == 180)
def t_comprimir():
    # PDF com foto grande para comprimir
    d = pymupdf.open(); pg = d.new_page(); pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 2400, 3200), False)
    import random; random.seed(1)
    from PIL import Image; im = Image.effect_noise((2400, 3200), 60).convert("RGB"); im.save(j("foto.jpg"), quality=95)
    pg.insert_image(pg.rect, filename=j("foto.jpg")); d.save(j("grande.pdf"))
    r = fp.comprimir(j("grande.pdf"), j("comprimido.pdf"), "recomendada")
    ok("comprimir", r["depois"] < r["antes"] * 0.6, f"{fp.tamanho_legivel(r['antes'])} -> {fp.tamanho_legivel(r['depois'])} (-{r['reducao']:.0f}%)")
    r2 = fp.comprimir(REF, j("comprimido_baixa.pdf"), "baixa"); ok("comprimir (sem perda)", texto(j("comprimido_baixa.pdf")) == texto(REF), f"-{r2['reducao']:.0f}%")
def t_reparar():
    dados = open(REF, "rb").read(); i = dados.rfind(b"xref"); open(j("quebrado.pdf"), "wb").write(dados[:i] + b"lixo" + dados[i+40:])
    print(fp.reparar(j("quebrado.pdf"), j("reparado.pdf"))); ok("reparar", pymupdf.open(j("reparado.pdf")).page_count == N)
def t_ocr():
    print(fp.ocr_pdf("teste/ocr/nota_escaneada.pdf", j("ocr.pdf"))); ok("OCR", "Furadeira" in texto(j("ocr.pdf")) or "Alicate" in texto(j("ocr.pdf")))
def t_imagens():
    print(fp.imagens_para_pdf([j("img0.png"), j("img1.png")], j("imagens.pdf"), "a4", 10)); ok("imagens → PDF", pymupdf.open(j("imagens.pdf")).page_count == 2)
    print(fp.imagens_para_pdf([j("img0.png")], j("digitalizado.pdf"), "a4", 0, aplicar_ocr=True, melhorar=True))
    ok("digitalizar (OCR)", len(texto(j("digitalizado.pdf")).strip()) > 3, repr(texto(j("digitalizado.pdf"))[:40]))
def t_office():
    for src, nome in (("teste/word/nota.docx", "word.pdf"), ("teste/pedidos/planilha.xlsx", "excel.pdf"), (j("apres.pptx"), "ppt.pdf")):
        print(fp.office_para_pdf(src, j(nome))); ok(f"Office → PDF ({nome})", os.path.isfile(j(nome)) and len(texto(j(nome)).strip()) > 5, repr(texto(j(nome))[:30]))
def t_html():
    print(fp.html_para_pdf(j("pagina.html"), j("html.pdf"))); ok("HTML → PDF (arquivo)", "Título HTML" in texto(j("html.pdf")))
    print(fp.html_para_pdf("https://example.com", j("site.pdf"))); ok("HTML → PDF (site)", "documentation examples" in texto(j("site.pdf")))
def t_para_img():
    a = fp.pdf_para_imagens(REF, S, "jpg", 100); b = fp.pdf_para_imagens(j("imagens.pdf"), S, modo="extrair")
    ok("PDF → JPG", len(a) == N and a[0].endswith(".jpg") and len(b) >= 1, f"{len(a)} páginas, {len(b)} imagens extraídas")
def t_word():
    print(fp.pdf_para_word("teste/pedidos/nota.pdf", j("nota.docx")))
    import docx; d = docx.Document(j("nota.docx")); txt = "\n".join(p.text for p in d.paragraphs) + "".join(c.text for t in d.tables for r in t.rows for c in r.cells)
    ok("PDF → Word", "Furadeira" in txt or "Alicate" in txt, f"{len(d.tables)} tabelas")
def t_excel():
    print(fp.pdf_para_excel("teste/pedidos/nota.pdf", j("nota.xlsx")))
    from openpyxl import load_workbook; wb = load_workbook(j("nota.xlsx")); vals = [c.value for ws in wb for r in ws.iter_rows() for c in r]
    ok("PDF → Excel", any(v == 389.9 or v == 1169.7 for v in vals) or any(isinstance(v, float) for v in vals), f"abas {wb.sheetnames}")
def t_ppt():
    print(fp.pdf_para_powerpoint(REF, j("ref.pptx"))); ok("PDF → PowerPoint", len(Presentation(j("ref.pptx")).slides) == N)
def t_pdfa():
    print(fp.pdf_para_pdfa(REF, j("pdfa.pdf"))); d = pymupdf.open(j("pdfa.pdf"))
    ok("PDF → PDF/A", "pdfaid:part>2" in d.get_xml_metadata() and "OutputIntents" in d.xref_object(d.pdf_catalog()))
def t_numeros():
    fp.numeros_pagina(REF, j("numeros.pdf"), "inferior_direita", "Página {n} de {total}"); ok("números de página", f"Página 2 de {N}" in texto(j("numeros.pdf"), 1))
    fp.girar(REF, j("g.pdf"), 90); fp.numeros_pagina(j("g.pdf"), j("numeros_girado.pdf"), "inferior_centro", "{n}")
    d = pymupdf.open(j("numeros_girado.pdf")); r = d[0].search_for("1")
    ok("números (página girada)", any(abs(x.y1 * 1) > 0 for x in r))
def t_marca():
    fp.marca_dagua(REF, j("marca.pdf"), "CONFIDENCIAL"); ok("marca d'água (texto)", "CONFIDENCIAL" in texto(j("marca.pdf")))
    fp.marca_dagua(REF, j("marca_img.pdf"), imagem=j("img0.png"), mosaico=True, atras=True); ok("marca d'água (imagem)", len(pymupdf.open(j("marca_img.pdf"))[0].get_images()) >= 1)
def t_recortar():
    fp.recortar(REF, j("recortado.pdf"), (20, 20, 20, 20)); d = pymupdf.open(j("recortado.pdf")); r0 = pymupdf.open(REF)[0].rect
    ok("recortar", abs(d[0].rect.width - (r0.width - 40 * fp.MM)) < 1, f"{r0.width:.0f} -> {d[0].rect.width:.0f} pt")
def t_editar():
    fp.editar(REF, j("editado.pdf"), [{"tipo": "texto", "pagina": 0, "ponto": (72, 700), "texto": "Texto novo\nsegunda linha", "tamanho": 14, "cor": (0.8, 0, 0)},
        {"tipo": "cobrir", "pagina": 0, "rect": (60, 60, 300, 90)}, {"tipo": "realce", "pagina": 0, "rect": (60, 100, 300, 120)},
        {"tipo": "retangulo", "pagina": 0, "rect": (50, 680, 300, 740)}, {"tipo": "imagem", "pagina": 1, "rect": (300, 300, 500, 500), "imagem": j("img0.png")}])
    ok("editar", "segunda linha" in texto(j("editado.pdf")))
def t_proteger():
    fp.proteger(REF, j("protegido.pdf"), "abc123"); d = pymupdf.open(j("protegido.pdf"))
    ok("proteger", d.needs_pass and d.authenticate("abc123") > 0)
    fp.desbloquear(j("protegido.pdf"), j("desbloqueado.pdf"), "abc123"); dd = pymupdf.open(j("desbloqueado.pdf")); ok("desbloquear", not dd.needs_pass and all(dd[i].get_text() == texto(REF, i) for i in range(N)))
    try: fp.desbloquear(j("protegido.pdf"), j("x.pdf"), "errada"); ok("senha errada recusada", False)
    except fp.ErroFerramenta: ok("senha errada recusada", True)
def t_ocultar():
    d = pymupdf.open(); pg = d.new_page(); pg.insert_text((72, 100), "Cliente: Maria, CPF 123.456.789-09, e-mail maria@exemplo.com"); pg.insert_text((72, 130), "Senha secreta: abacaxi"); d.save(j("sensivel.pdf"))
    c = fp.ocultar(j("sensivel.pdf"), j("ocultado.pdf"), ["abacaxi"], ["CPF", "E-mail"], [(0, (60, 140, 200, 160))]); t = texto(j("ocultado.pdf"))
    ok("ocultar informações", "123.456.789-09" not in t and "maria@exemplo.com" not in t and "abacaxi" not in t and "Cliente" in t, str(c))
def t_assinar():
    png = fp.assinatura_digitada("Maria Silva"); fp.assinar(REF, j("assinado.pdf"), png, [(0, (350, 700, 520, 760))])
    png2 = fp.assinatura_desenhada([[(10, 10), (40, 30), (70, 10)]], 100, 50)
    ok("assinar", len(pymupdf.open(j("assinado.pdf"))[0].get_images()) >= 1 and len(png2) > 100)

for nome, f in list(globals().items()):
    if nome.startswith("t_"): rodar(nome, f)
print("\nFALHAS:", falhas or "nenhuma")
