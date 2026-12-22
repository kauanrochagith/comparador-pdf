"""Comparação visual (pixel a pixel): acha mudanças que o texto não mostra — carimbos, assinaturas,
logotipos, imagens, desenhos, cores, posição — inclusive em PDFs escaneados.

Saída: PDF com a página B e as áreas alteradas circuladas em vermelho, opcionalmente lado a lado
com a A, + página de resumo com o % alterado de cada página."""
from __future__ import annotations

import os

import pymupdf
from PIL import Image, ImageChops, ImageFilter

VERMELHO = (0.86, 0.1, 0.1)


def _render(pg: pymupdf.Page, dpi: int, tamanho=None) -> Image.Image:
    pix = pg.get_pixmap(dpi=dpi, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if tamanho and img.size != tamanho:
        img = img.resize(tamanho, Image.LANCZOS)
    return img


def _regioes(mascara: Image.Image, celula: int) -> list[tuple[int, int, int, int]]:
    """Agrupa os pixels alterados em retângulos (grade + componentes conexos)."""
    w, h = mascara.size
    gw, gh = (w + celula - 1) // celula, (h + celula - 1) // celula
    peq = mascara.resize((gw, gh), Image.BOX)
    dados = peq.load()
    marc = [[dados[x, y] > 0 for x in range(gw)] for y in range(gh)]
    visto = [[False] * gw for _ in range(gh)]
    caixas = []
    for y in range(gh):
        for x in range(gw):
            if not marc[y][x] or visto[y][x]:
                continue
            pilha, x0, y0, x1, y1 = [(x, y)], x, y, x, y
            visto[y][x] = True
            while pilha:
                cx, cy = pilha.pop()
                x0, y0, x1, y1 = min(x0, cx), min(y0, cy), max(x1, cx), max(y1, cy)
                for nx in range(cx - 2, cx + 3):          # vizinhança folgada: junta pedaços próximos
                    for ny in range(cy - 2, cy + 3):
                        if 0 <= nx < gw and 0 <= ny < gh and marc[ny][nx] and not visto[ny][nx]:
                            visto[ny][nx] = True
                            pilha.append((nx, ny))
            caixas.append((x0 * celula, y0 * celula, min(w, (x1 + 1) * celula), min(h, (y1 + 1) * celula)))
    return caixas


def comparar_paginas(pa: pymupdf.Page, pb: pymupdf.Page, dpi: int = 100, sensibilidade: int = 40):
    """(percentual alterado, caixas em coordenadas visuais da página B)."""
    ib = _render(pb, dpi)
    ia = _render(pa, dpi, ib.size)
    dif = ImageChops.difference(ia, ib).convert("L")
    limiar = max(5, 120 - sensibilidade)          # sensibilidade 0..100
    masc = dif.point(lambda v: 255 if v > limiar else 0)
    masc = masc.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(5))   # tira ruído de 1 px
    hist = masc.histogram()
    pct = 100.0 * hist[255] / (masc.size[0] * masc.size[1])
    esc = 72 / dpi
    caixas = [pymupdf.Rect(x0 * esc, y0 * esc, x1 * esc, y1 * esc)        # coordenadas visuais
              for x0, y0, x1, y1 in _regioes(masc, 6)]
    return pct, caixas


def comparar(caminho_a: str, caminho_b: str, saida: str, dpi: int = 100, sensibilidade: int = 40,
             lado_a_lado: bool = True) -> str:
    da, db = pymupdf.open(caminho_a), pymupdf.open(caminho_b)
    out = pymupdf.open()
    resumo = []
    n = max(da.page_count, db.page_count)
    for i in range(n):
        if i >= db.page_count:
            resumo.append((i + 1, None, "Página só existe no A (foi removida no B)"))
            continue
        if i >= da.page_count:
            resumo.append((i + 1, None, "Página nova no B (não existe no A)"))
            pct, caixas = 100.0, [db[i].rect]
        else:
            pct, caixas = comparar_paginas(da[i], db[i], dpi, sensibilidade)
            resumo.append((i + 1, pct, f"{len(caixas)} área(s) alterada(s)" if caixas else "Sem diferença visual"))
        rb = db[i].rect
        if lado_a_lado and i < da.page_count:
            ra = da[i].rect
            larg = ra.width + rb.width + 30
            alt = max(ra.height, rb.height) + 40
            pg = out.new_page(width=larg, height=alt)
            pg.insert_text((10, 18), f"A - {os.path.basename(caminho_a)} (pág. {i + 1})", fontsize=9,
                           fontname="hebo")
            pg.insert_text((ra.width + 30, 18), f"B - {os.path.basename(caminho_b)} (pág. {i + 1})",
                           fontsize=9, fontname="hebo")
            alvo_a = pymupdf.Rect(10, 30, 10 + ra.width, 30 + ra.height)
            alvo_b = pymupdf.Rect(ra.width + 20, 30, ra.width + 20 + rb.width, 30 + rb.height)
            pg.show_pdf_page(alvo_a, da, i)
            pg.show_pdf_page(alvo_b, db, i)
            for a in (alvo_a, alvo_b):
                pg.draw_rect(a, color=(0.7, 0.7, 0.7), width=0.5)
            desloc = [alvo_a.tl, alvo_b.tl]
        else:
            pg = out.new_page(width=rb.width, height=rb.height)
            pg.show_pdf_page(pg.rect, db, i)
            desloc = [pymupdf.Point(0, 0)]
        for c in caixas:
            vis = c
            for d in desloc:
                r = pymupdf.Rect(vis.x0 + d.x - 2, vis.y0 + d.y - 2, vis.x1 + d.x + 2, vis.y1 + d.y + 2)
                pg.draw_rect(r, color=VERMELHO, width=1.4)
                pg.draw_rect(r, color=None, fill=VERMELHO, fill_opacity=0.08)
    # resumo no início
    res = out.new_page(0, width=595, height=842)
    y = 60
    res.insert_text((50, y), "Comparação visual (pixel a pixel)", fontsize=16, fontname="hebo")
    y += 22
    res.insert_text((50, y), f"A: {os.path.basename(caminho_a)}    B: {os.path.basename(caminho_b)}",
                    fontsize=9)
    y += 26
    alteradas = 0
    for pag, pct, txt in resumo:
        if y > 800:
            break
        cor = (0.1, 0.5, 0.2) if pct is not None and pct < 0.01 else VERMELHO
        if pct is None or pct >= 0.01:
            alteradas += 1
        res.insert_text((50, y), f"Página {pag}", fontsize=10, fontname="hebo")
        res.insert_text((130, y), (f"{pct:.2f}% alterado - ".replace(".", ",") if pct is not None else "") + txt, fontsize=10,
                        color=cor)
        y += 16
    res.insert_text((50, y + 16), "Áreas alteradas circuladas em vermelho nas páginas seguintes.", fontsize=9,
                    color=(0.4, 0.4, 0.4))
    out.save(saida, garbage=3, deflate=True)
    out.close()
    da.close()
    db.close()
    if not alteradas:
        return f"Nenhuma diferença visual nas {n} página(s)."
    return (f"{alteradas} de {n} página(s) com diferença visual:\n"
            + "\n".join(f"• Pág. {p}: " + (f"{v:.2f}% - ".replace(".", ",") if v is not None else "") + t
                        for p, v, t in resumo if v is None or v >= 0.01))
