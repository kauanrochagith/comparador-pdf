"""Alinha as páginas de dois PDFs: descobre quais são iguais/alteradas, quais faltam e quais sobram."""
from __future__ import annotations

from dataclasses import dataclass

import pymupdf

from pedidos_extracao import normalizar

LIMIAR = 0.45   # semelhança mínima para considerar "a mesma página" (com alterações)


@dataclass
class ParPagina:
    tipo: str            # "igual" | "alterada" | "falta_no_b" | "so_no_b"
    a: int | None        # índice 0-based no A
    b: int | None        # índice 0-based no B
    semelhanca: float = 0.0


def _assinatura(pg: pymupdf.Page) -> tuple[set, str, bytes | None]:
    txt = normalizar(pg.get_text())
    palavras = set(txt.split())
    miniatura = None
    if not palavras:   # página só com imagem: compara uma miniatura
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(0.08, 0.08), colorspace=pymupdf.csGRAY)
        miniatura = pix.samples
    return palavras, txt, miniatura


def _semelhanca(x, y) -> float:
    pa, ta, ma = x
    pb, tb, mb = y
    if ma is not None or mb is not None:
        if ma is None or mb is None or len(ma) != len(mb):
            return 0.0
        dif = sum(abs(p - q) for p, q in zip(ma, mb)) / (len(ma) * 255)
        return 1.0 - dif * 4 if dif < 0.25 else 0.0
    if ta == tb:
        return 1.0
    if not pa or not pb:
        return 0.0
    return len(pa & pb) / len(pa | pb)


def alinhar(caminho_a: str, caminho_b: str) -> list[ParPagina]:
    with pymupdf.open(caminho_a) as da, pymupdf.open(caminho_b) as db:
        sa = [_assinatura(p) for p in da]
        sb = [_assinatura(p) for p in db]
    n, m = len(sa), len(sb)
    sim = [[_semelhanca(sa[i], sb[j]) for j in range(m)] for i in range(n)]
    # Alinhamento ótimo (como um "diff" de páginas): maximiza a soma das semelhanças, mantendo a ordem
    melhor = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            casar = melhor[i + 1][j + 1] + sim[i][j] if sim[i][j] >= LIMIAR else -1
            melhor[i][j] = max(casar, melhor[i + 1][j], melhor[i][j + 1])
    pares: list[ParPagina] = []
    i = j = 0
    while i < n and j < m:
        if sim[i][j] >= LIMIAR and melhor[i][j] == melhor[i + 1][j + 1] + sim[i][j]:
            pares.append(ParPagina("igual" if sim[i][j] >= 0.999 else "alterada", i, j, sim[i][j]))
            i, j = i + 1, j + 1
        elif melhor[i][j] == melhor[i + 1][j]:
            pares.append(ParPagina("falta_no_b", i, None))
            i += 1
        else:
            pares.append(ParPagina("so_no_b", None, j))
            j += 1
    pares += [ParPagina("falta_no_b", k, None) for k in range(i, n)]
    pares += [ParPagina("so_no_b", None, k) for k in range(j, m)]
    # Uma página "faltando" vizinha de uma "sobrando" na mesma posição é, na verdade, a mesma página
    # muito alterada (ex.: páginas curtas com metade do texto trocado).
    final: list[ParPagina] = []
    k = 0
    while k < len(pares):
        p = pares[k]
        q = pares[k + 1] if k + 1 < len(pares) else None
        if q and {p.tipo, q.tipo} == {"falta_no_b", "so_no_b"}:
            ia = p.a if p.a is not None else q.a
            ib = p.b if p.b is not None else q.b
            if sim[ia][ib] >= 0.2:
                final.append(ParPagina("alterada", ia, ib, sim[ia][ib]))
                k += 2
                continue
        final.append(p)
        k += 1
    return final


def resumo(pares: list[ParPagina]) -> dict:
    r = {"igual": 0, "alterada": 0, "falta_no_b": 0, "so_no_b": 0}
    for p in pares:
        r[p.tipo] += 1
    return r
