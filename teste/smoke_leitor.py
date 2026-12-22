"""Leitor de PDF: anotações, formulário, busca, páginas, salvar."""
import os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "teste"))
import kit  # noqa: E402
import fitz  # noqa: E402
w = kit.iniciar("smoke_leitor")


class Ev:
    def __init__(s, x=0, y=0):
        s.x, s.y = x, y


def roteiro():
    C = kit.checar
    arq = os.path.join(kit.OUT, "doc.pdf")
    d = fitz.open()
    for n in range(12):
        p = d.new_page(); p.insert_text((72, 100), f"Pagina {n + 1}: pedido de compra numero {n}", fontsize=14)
    for nome, tipo, r in (("cliente", fitz.PDF_WIDGET_TYPE_TEXT, (72, 200, 300, 225)), ("aceito", fitz.PDF_WIDGET_TYPE_CHECKBOX, (72, 250, 90, 268))):
        f = fitz.Widget(); f.field_name, f.field_type, f.rect = nome, tipo, fitz.Rect(r); d[0].add_widget(f)
    d[7].insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(72, 300, 200, 330), "page": 2}); d.set_toc([[1, "Começo", 1], [1, "Fim", 12]]); d.save(arq); d.close()
    w.abrir("leitor_pdf"); yield from kit.pausa(0.5)
    p = w.paginas["leitor_pdf"]; p.abrir_arquivo(arq); yield from kit.pausa(0.3)

    def ev(x, y, pag=0):
        ox, oy = p._pos[pag][:2]
        return Ev(ox + x * p.zoom - p.cv.canvasx(0), oy + y * p.zoom - p.cv.canvasy(0))

    def arrasta(a, b):
        p._clique(ev(*a)); p._arrastar(ev((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)); p._arrastar(ev(*b)); p._soltar(ev(*b))
    tipos = lambda i=0: [a.type[1] for a in p.doc[i].annots()]
    C("só desenha o visível", 0 < len(p._fotos) < 4, str(len(p._fotos)))
    arrasta((75, 96), (200, 96)); p.copiar(); C("selecionar e copiar", "pedido" in w.clipboard_get(), w.clipboard_get())
    p.definir_modo("realce"); arrasta((75, 96), (200, 96)); C("marca-texto", tipos() == ["Highlight"], str(tipos()))
    p.definir_modo("caneta"); arrasta((100, 400), (200, 450)); p.definir_modo("retangulo"); arrasta((300, 400), (400, 480))
    kit.respostas["texto"] = "Conferir valor"; p.definir_modo("nota"); p._clique(ev(450, 100))
    kit.respostas["texto"] = "Aprovado em 10/01 por mim, com acentuação"; p.definir_modo("escrever"); p._clique(ev(72, 330))
    C("todas as anotações", tipos() == ["Highlight", "Ink", "Square", "Text", "FreeText"], str(tipos()))
    p.definir_modo("texto"); kit.respostas["texto"] = "Empresa X"; p._clique(ev(100, 210)); p._clique(ev(80, 258))
    pg0 = p.doc[0]; vals = [x.field_value for x in pg0.widgets()]; C("formulário", vals[0] == "Empresa X" and vals[1] not in ("Off", False, None), str(vals))
    yield from kit.foto("1_leitor")
    p.definir_modo("borracha"); p._clique(ev(350, 400)); C("borracha", "Square" not in tipos()); p.desfazer(); C("desfazer", "Square" in tipos())
    p.var_busca.set("numero 7"); p.localizar(); C("busca", p.atual == 7, str(p.atual + 1))
    p.girar(); C("girar", p.doc[7].rotation == 90); p.definir_modo("realce"); p.ir(7); ws = p.doc[7].get_text("words")
    pg7 = p.doc[7]; vis = [fitz.Rect(x[:4]) * pg7.rotation_matrix for x in ws]
    meio = lambda r: ((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, 7)
    arrasta(meio(vis[0]), meio(vis[2])); pg7 = p.doc[7]; an = list(pg7.annots())
    alvo = fitz.Rect(ws[0][:4]) | fitz.Rect(ws[2][:4])
    C("marca em página girada cobre o texto", an and abs(an[0].rect.x0 - alvo.x0) < 8 and abs(an[0].rect.x1 - alvo.x1) < 8 and abs(an[0].rect.y0 - alvo.y0) < 8, f"{an and an[0].rect} {alvo}")
    r = fitz.Rect(72, 300, 200, 330) * p.doc[7].rotation_matrix; p.definir_modo("texto"); p._clique(ev(*meio(r)))
    C("link em página girada", p.atual == 2, str(p.atual)); p.ir(7)
    yield from kit.foto("2_girada")
    kit.respostas["sim"] = True; p.excluir_pagina(); C("excluir página", p.doc.page_count == 11)
    p.ir(10); C("ir para o fim", p.atual == 10); p.dar_zoom(1.5); p._lateral("sumario"); C("sumário", len(p.tv.get_children()) >= 1)
    out = os.path.join(kit.OUT, "anotado.pdf"); kit.respostas["salvar"] = out; C("salvar como", p.salvar(True) and not p.modificado)
    with fitz.open(out) as q: C("gravado", sum(1 for _ in q[0].annots()) == 5 and q.page_count == 11)
    C("original intacto", fitz.open(arq).page_count == 12)


kit.rodar(roteiro())
