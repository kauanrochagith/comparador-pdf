"""Núcleo do Comparador de PDFs: extrai palavras, compara e gera o PDF de resultado."""
from __future__ import annotations

import datetime as _dt
import difflib
import os
import string
from dataclasses import dataclass, field

import pymupdf

# Cores (RGB 0-1)
VERDE = (0.20, 0.80, 0.30)
VERMELHO = (0.95, 0.25, 0.25)
AMARELO = (1.00, 0.80, 0.10)

_PONTUACAO = string.punctuation + "“”‘’«»–—…·•¡¿"


@dataclass
class Palavra:
    pagina: int          # índice 0-based
    rect: pymupdf.Rect
    texto: str
    bloco: int
    linha: int


@dataclass
class Diferenca:
    tipo: str            # "adicionado" | "removido" | "alterado"
    texto_a: str
    texto_b: str
    paginas_a: list[int] = field(default_factory=list)  # 1-based
    paginas_b: list[int] = field(default_factory=list)
    palavras_a: list[Palavra] = field(default_factory=list)
    palavras_b: list[Palavra] = field(default_factory=list)
    ancora_b: tuple[int, pymupdf.Point] | None = None   # onde marcar uma remoção no PDF novo


@dataclass
class Resultado:
    caminho_a: str
    caminho_b: str
    paginas_a: int
    paginas_b: int
    total_palavras_a: int
    total_palavras_b: int
    diferencas: list[Diferenca]
    palavras_a: list[Palavra] = field(default_factory=list)
    palavras_b: list[Palavra] = field(default_factory=list)
    opcodes: list[tuple] = field(default_factory=list)
    paginas: list = field(default_factory=list)      # alinhamento de páginas (paginas.ParPagina)

    @property
    def contagem(self) -> dict[str, int]:
        c = {"adicionado": 0, "removido": 0, "alterado": 0}
        for d in self.diferencas:
            c[d.tipo] += 1
        return c

    @property
    def similaridade(self) -> float:
        iguais_a = self.total_palavras_a - sum(len(d.palavras_a) for d in self.diferencas)
        total = self.total_palavras_a + self.total_palavras_b
        if total == 0:
            return 100.0
        iguais_b = self.total_palavras_b - sum(len(d.palavras_b) for d in self.diferencas)
        return 100.0 * (iguais_a + iguais_b) / total


def _normalizar(txt: str, ignorar_maiusculas: bool, ignorar_pontuacao: bool) -> str:
    if ignorar_pontuacao:
        txt = txt.strip(_PONTUACAO)
    if ignorar_maiusculas:
        txt = txt.casefold()
    return txt


def extrair_palavras(doc: pymupdf.Document) -> list[Palavra]:
    palavras: list[Palavra] = []
    for num, pagina in enumerate(doc):
        for x0, y0, x1, y1, txt, bloco, linha, _ in pagina.get_text("words", sort=True):
            palavras.append(Palavra(num, pymupdf.Rect(x0, y0, x1, y1), txt, bloco, linha))
    return palavras


def comparar(caminho_a: str, caminho_b: str, ignorar_maiusculas: bool = False,
             ignorar_pontuacao: bool = False) -> Resultado:
    with pymupdf.open(caminho_a) as doc_a, pymupdf.open(caminho_b) as doc_b:
        pal_a = extrair_palavras(doc_a)
        pal_b = extrair_palavras(doc_b)
        n_pag_a, n_pag_b = doc_a.page_count, doc_b.page_count

    if not pal_a and not pal_b:
        raise ValueError("Nenhum dos PDFs tem texto selecionável (parecem ser imagens/escaneados).")

    # Remove da comparação os tokens que ficam vazios após normalizar (ex.: só pontuação)
    def preparar(pals):
        chaves, filtradas = [], []
        for p in pals:
            k = _normalizar(p.texto, ignorar_maiusculas, ignorar_pontuacao)
            if k:
                chaves.append(k)
                filtradas.append(p)
        return chaves, filtradas

    chaves_a, pal_a = preparar(pal_a)
    chaves_b, pal_b = preparar(pal_b)

    sm = difflib.SequenceMatcher(None, chaves_a, chaves_b, autojunk=False)
    opcodes = sm.get_opcodes()
    diferencas: list[Diferenca] = []
    for op, i1, i2, j1, j2 in opcodes:
        if op == "equal":
            continue
        tipo = {"delete": "removido", "insert": "adicionado", "replace": "alterado"}[op]
        wa, wb = pal_a[i1:i2], pal_b[j1:j2]
        d = Diferenca(
            tipo=tipo,
            texto_a=" ".join(p.texto for p in wa),
            texto_b=" ".join(p.texto for p in wb),
            paginas_a=sorted({p.pagina + 1 for p in wa}),
            paginas_b=sorted({p.pagina + 1 for p in wb}),
            palavras_a=wa,
            palavras_b=wb,
        )
        if op == "delete":
            # Âncora no PDF novo: logo antes da próxima palavra, ou após a anterior
            if j1 < len(pal_b):
                p = pal_b[j1]
                d.ancora_b = (p.pagina, pymupdf.Point(p.rect.x0, p.rect.y0))
                d.paginas_b = [p.pagina + 1]
            elif pal_b:
                p = pal_b[-1]
                d.ancora_b = (p.pagina, pymupdf.Point(p.rect.x1, p.rect.y0))
                d.paginas_b = [p.pagina + 1]
        diferencas.append(d)

    import paginas as _pg
    return Resultado(caminho_a, caminho_b, n_pag_a, n_pag_b, len(pal_a), len(pal_b), diferencas,
                     pal_a, pal_b, opcodes, _pg.alinhar(caminho_a, caminho_b))


def resumo_paginas(res: "Resultado") -> list[tuple[str, tuple]]:
    """Linhas de texto sobre páginas iguais/alteradas/faltando/sobrando (com cor)."""
    if not res.paginas:
        return []
    cont = {"igual": [], "alterada": [], "falta_no_b": [], "so_no_b": []}
    for p in res.paginas:
        cont[p.tipo].append(p)
    linhas = [(f"Páginas: {len(cont['igual'])} iguais, {len(cont['alterada'])} com alterações, "
               f"{len(cont['falta_no_b'])} faltando na nova versão, {len(cont['so_no_b'])} só na nova versão", (0, 0, 0))]
    if cont["falta_no_b"]:
        linhas.append(("FALTANDO na nova versão: página(s) " + ", ".join(str(p.a + 1) for p in cont["falta_no_b"])
                       + " do original", (0.8, 0.1, 0.1)))
    if cont["so_no_b"]:
        linhas.append(("A MAIS na nova versão: página(s) " + ", ".join(str(p.b + 1) for p in cont["so_no_b"])
                       + " (não existem no original)", (0.1, 0.3, 0.7)))
    return linhas


# ---------------------------------------------------------------- geração do PDF

def _retangulos_agrupados(palavras: list[Palavra]) -> list[tuple[int, pymupdf.Rect]]:
    """Junta palavras consecutivas da mesma linha num único retângulo."""
    grupos: list[tuple[int, pymupdf.Rect]] = []
    chave_ant = None
    for p in palavras:
        chave = (p.pagina, p.bloco, p.linha)
        if grupos and chave == chave_ant:
            grupos[-1][1].include_rect(p.rect)
        else:
            grupos.append((p.pagina, pymupdf.Rect(p.rect)))
        chave_ant = chave
    return grupos


def _cor(tipo: str, lado: str) -> tuple[float, float, float]:
    if tipo == "alterado":
        return AMARELO
    return VERMELHO if lado == "a" else VERDE


def _cortar(txt: str, n: int) -> str:
    txt = " ".join(txt.split())
    return txt if len(txt) <= n else txt[: n - 1] + "…"


def _pagina_resumo(saida: pymupdf.Document, res: Resultado, modo: str) -> None:
    larg, alt = pymupdf.paper_size("a4")
    margem = 50
    pag = saida.new_page(width=larg, height=alt)
    y = margem

    def linha(txt, tam=10, cor=(0, 0, 0), negrito=False, x=margem):
        nonlocal pag, y
        if y > alt - margem:
            pag = saida.new_page(width=larg, height=alt)
            y = margem
        pag.insert_text((x, y), txt, fontsize=tam, fontname="hebo" if negrito else "helv", color=cor)
        y += tam * 1.5

    linha("Relatório de comparação de PDFs", 18, negrito=True)
    y += 4
    linha(f"Gerado em: {_dt.datetime.now():%d/%m/%Y %H:%M}", 9, (0.4, 0.4, 0.4))
    linha(f"PDF Original (A): {os.path.basename(res.caminho_a)}  —  {res.paginas_a} pág., {res.total_palavras_a} palavras", 10)
    linha(f"Nova Versão (B): {os.path.basename(res.caminho_b)}  —  {res.paginas_b} pág., {res.total_palavras_b} palavras", 10)
    c = res.contagem
    linha(f"Similaridade: {res.similaridade:.1f}%   |   Diferenças: {len(res.diferencas)} "
          f"(adicionados {c['adicionado']}, removidos {c['removido']}, alterados {c['alterado']})", 10, negrito=True)
    for txt, cor in resumo_paginas(res):
        linha(txt, 10, cor, negrito=cor != (0, 0, 0))
    y += 6

    # Legenda
    for cor, nome in ((VERDE, "Adicionado na nova versão"), (VERMELHO, "Removido da versão original"),
                      (AMARELO, "Alterado (texto trocado)")):
        pag.draw_rect(pymupdf.Rect(margem, y - 9, margem + 14, y + 2), color=None, fill=cor, fill_opacity=0.5)
        linha(nome, 10, x=margem + 20)
    if modo == "lado_a_lado":
        linha("Páginas seguintes: PDF Original (A) à esquerda, Nova Versão (B) à direita.", 9, (0.4, 0.4, 0.4))
    else:
        linha("Páginas seguintes: nova versão anotada (passe o mouse nas marcações para ver o texto antigo).",
              9, (0.4, 0.4, 0.4))
    y += 8

    if not res.diferencas:
        linha("Os documentos têm o mesmo texto. Nenhuma diferença encontrada.", 12, VERDE, negrito=True)
        return

    linha("Lista de diferenças", 13, negrito=True)
    for n, d in enumerate(res.diferencas, 1):
        pa = ",".join(map(str, d.paginas_a)) or "-"
        pb = ",".join(map(str, d.paginas_b)) or "-"
        cor_tit = {"adicionado": (0.1, 0.55, 0.2), "removido": (0.8, 0.1, 0.1), "alterado": (0.7, 0.5, 0.0)}[d.tipo]
        linha(f"{n}. {d.tipo.upper()}  (pág. A: {pa} | pág. B: {pb})", 9, cor_tit, negrito=True)
        if d.texto_a:
            linha(f"   antes:  {_cortar(d.texto_a, 95)}", 9, (0.3, 0.3, 0.3))
        if d.texto_b:
            linha(f"   depois: {_cortar(d.texto_b, 95)}", 9, (0.3, 0.3, 0.3))


def _marcar(doc: pymupdf.Document, palavras: list[Palavra], cor) -> None:
    for num, r in _retangulos_agrupados(palavras):
        doc[num].draw_rect(r + (-1, -1, 1, 1), color=None, fill=cor, fill_opacity=0.35, overlay=True)


def _gerar_lado_a_lado(saida: pymupdf.Document, res: Resultado) -> None:
    doc_a = pymupdf.open(res.caminho_a)
    doc_b = pymupdf.open(res.caminho_b)
    try:
        for d in res.diferencas:
            _marcar(doc_a, d.palavras_a, _cor(d.tipo, "a"))
            _marcar(doc_b, d.palavras_b, _cor(d.tipo, "b"))
            if d.tipo == "removido" and d.ancora_b:
                num, pt = d.ancora_b
                doc_b[num].draw_line(pt, pt + (0, 10), color=VERMELHO, width=2, overlay=True)

        topo, espaco = 36, 24
        pares = [(p.a, p.b, p.tipo) for p in res.paginas] or \
                [(i if i < doc_a.page_count else None, i if i < doc_b.page_count else None, "")
                 for i in range(max(doc_a.page_count, doc_b.page_count))]
        avisos = {"falta_no_b": ("", "FALTANDO NA NOVA VERSÃO"), "so_no_b": ("NÃO EXISTE NO ORIGINAL", "")}
        for ia, ib, tipo in pares:
            pa = doc_a[ia] if ia is not None else None
            pb = doc_b[ib] if ib is not None else None
            ra = pa.rect if pa else (pb.rect if pb else pymupdf.Rect(0, 0, 595, 842))
            rb = pb.rect if pb else ra
            larg = ra.width + espaco + rb.width
            alt = topo + max(ra.height, rb.height)
            nova = saida.new_page(width=larg, height=alt)
            nova.draw_rect(nova.rect, color=None, fill=(0.93, 0.93, 0.93))
            alvo_a = pymupdf.Rect(0, topo, ra.width, topo + ra.height)
            alvo_b = pymupdf.Rect(ra.width + espaco, topo, larg, topo + rb.height)
            for lado, (alvo, pg, rot) in enumerate(((alvo_a, pa, "PDF ORIGINAL (A)"), (alvo_b, pb, "NOVA VERSÃO (B)"))):
                nova.insert_text((alvo.x0 + 8, 24), f"{rot} — página {pg.number + 1}" if pg else f"{rot} — (sem página)",
                                 fontsize=12, fontname="hebo")
                nova.draw_rect(alvo, color=None, fill=(1, 1, 1))
                if pg:
                    nova.show_pdf_page(alvo, pg.parent, pg.number)
                else:
                    aviso = avisos.get(tipo, ("", ""))[lado] or "PÁGINA AUSENTE"
                    nova.draw_rect(alvo + (20, 20, -20, -20), color=VERMELHO, width=2, dashes="[6] 0")
                    nova.insert_textbox(alvo + (30, alvo.height / 2 - 30, -30, 0), aviso, fontsize=18,
                                        fontname="hebo", color=VERMELHO, align=1)
    finally:
        doc_a.close()
        doc_b.close()


def _gerar_anotado(saida: pymupdf.Document, res: Resultado) -> None:
    inicio = saida.page_count
    with pymupdf.open(res.caminho_b) as doc_b:
        saida.insert_pdf(doc_b)
    paginas = [saida[inicio + i] for i in range(saida.page_count - inicio)]  # manter referências vivas
    for d in res.diferencas:
        if d.tipo == "removido":
            if d.ancora_b:
                num, pt = d.ancora_b
                a = paginas[num].add_text_annot(pt + (-14, -14), f"REMOVIDO:\n{d.texto_a}", icon="Comment")
                a.set_colors(stroke=VERMELHO)
                a.set_info(title="Comparador PDF")
                a.update()
            continue
        conteudo = f"ADICIONADO:\n{d.texto_b}" if d.tipo == "adicionado" else f"ANTES:\n{d.texto_a}\n\nDEPOIS:\n{d.texto_b}"
        for num, r in _retangulos_agrupados(d.palavras_b):
            a = paginas[num].add_highlight_annot(r)
            a.set_colors(stroke=_cor(d.tipo, "b"))
            a.set_info(content=conteudo, title="Comparador PDF")
            a.update()


def gerar_pdf(res: Resultado, caminho_saida: str, modo: str = "lado_a_lado") -> None:
    """modo: 'lado_a_lado' ou 'anotado'."""
    saida = pymupdf.open()
    try:
        _pagina_resumo(saida, res, modo)
        if modo == "anotado":
            _gerar_anotado(saida, res)
        else:
            _gerar_lado_a_lado(saida, res)
        saida.set_metadata({"title": "Comparação de PDFs", "creator": "Comparador PDF"})
        saida.save(caminho_saida, garbage=3, deflate=True)
    finally:
        saida.close()
