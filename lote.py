"""Conferência em lote: uma pasta de pedidos (referência) x uma pasta de notas/planilhas.
Os pares são formados automaticamente pelos códigos dos itens em comum (e pelo número do
documento no nome/conteúdo) e o resultado sai num Excel consolidado."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

import pedidos_conferencia as pc
import pedidos_extracao as px

EXTS = (".pdf", ".docx", ".xlsx", ".xlsm", ".csv", ".xml")


@dataclass
class Par:
    a: px.Documento
    b: px.Documento
    afinidade: float
    conf: pc.Conferencia | None = None
    corrigido: str | None = None


@dataclass
class ResultadoLote:
    pares: list[Par] = field(default_factory=list)
    sem_par_a: list[px.Documento] = field(default_factory=list)
    sem_par_b: list[px.Documento] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)


def _codigos(d: px.Documento) -> set[str]:
    return {pc._chave_codigo(i.codigo) for i in d.itens if i.codigo}


def _numeros(d: px.Documento) -> set[str]:
    nome = os.path.splitext(d.nome)[0]
    return {n.lstrip("0") for n in re.findall(r"\d{3,}", nome) if n.lstrip("0")}


def afinidade(a: px.Documento, b: px.Documento) -> float:
    """0..1: fração dos itens do menor documento com código em comum (+ bônus por número no nome)."""
    ca, cb = _codigos(a), _codigos(b)
    if ca and cb:
        base = len(ca & cb) / min(len(ca), len(cb))
    else:   # sem códigos: compara descrições
        da = {px.normalizar(i.descricao) for i in a.itens if i.descricao}
        db = {px.normalizar(i.descricao) for i in b.itens if i.descricao}
        base = len(da & db) / min(len(da), len(db)) if da and db else 0.0
    if _numeros(a) & _numeros(b):
        base += 0.25
    return min(base, 1.0)


def ler_pasta(pasta: str, progresso=None, erros: list | None = None) -> list[px.Documento]:
    docs = []
    nomes = sorted(n for n in os.listdir(pasta) if n.lower().endswith(EXTS) and not n.startswith("~$"))
    for k, n in enumerate(nomes):
        if progresso:
            progresso(f"Lendo {n} ({k + 1}/{len(nomes)})…")
        try:
            d = px.extrair(os.path.join(pasta, n))
            if d.itens:
                docs.append(d)
            elif erros is not None:
                erros.append(f"{n}: nenhum item encontrado")
        except Exception as e:  # noqa: BLE001
            if erros is not None:
                erros.append(f"{n}: {e}")
    return docs


def parear(docs_a, docs_b, minimo: float = 0.3) -> tuple[list[Par], list, list]:
    cand = sorted(((afinidade(a, b), i, j) for i, a in enumerate(docs_a) for j, b in enumerate(docs_b)),
                  reverse=True)
    usados_a, usados_b, pares = set(), set(), []
    for s, i, j in cand:
        if s < minimo or i in usados_a or j in usados_b:
            continue
        usados_a.add(i)
        usados_b.add(j)
        pares.append(Par(docs_a[i], docs_b[j], s))
    pares.sort(key=lambda p: p.a.nome.lower())
    return (pares, [d for i, d in enumerate(docs_a) if i not in usados_a],
            [d for j, d in enumerate(docs_b) if j not in usados_b])


def conferir_pastas(pasta_a: str, pasta_b: str, modo: str = "completo", progresso=None) -> ResultadoLote:
    r = ResultadoLote()
    docs_a = ler_pasta(pasta_a, progresso, r.erros)
    docs_b = ler_pasta(pasta_b, progresso, r.erros)
    if not docs_a:
        raise ValueError("Nenhum documento com itens na pasta de referência (pedidos).")
    if not docs_b:
        raise ValueError("Nenhum documento com itens na pasta a conferir (notas).")
    r.pares, r.sem_par_a, r.sem_par_b = parear(docs_a, docs_b)
    for p in r.pares:
        if progresso:
            progresso(f"Conferindo {p.a.nome} × {p.b.nome}…")
        p.conf = pc.conferir(p.a, p.b, modo)
    return r


def _ext_corrigido(d: px.Documento) -> str:
    return os.path.splitext(d.caminho)[1].lower()


def gerar_corrigidos(r: ResultadoLote, pasta: str, remover_sobras: bool = False) -> int:
    """Gera o corrigido de cada par com problema na pasta. Retorna quantos arquivos."""
    os.makedirs(pasta, exist_ok=True)
    n = 0
    for p in r.pares:
        c = p.conf.contagem()
        if not (c[pc.ST_DIV] or c[pc.ST_FALTA] or c[pc.ST_SOBRA]):
            continue
        base = os.path.splitext(p.b.nome)[0]
        dest = os.path.join(pasta, f"{base}_corrigido{_ext_corrigido(p.b)}")
        try:
            pc.gerar_corrigido(p.conf, dest, remover_sobras=remover_sobras)
            p.corrigido = dest
            n += 1
        except Exception as e:  # noqa: BLE001
            r.erros.append(f"Corrigido de {p.b.nome}: {e}")
    return n


def _situacao(c: dict, conf: pc.Conferencia) -> str:
    probl = c[pc.ST_DIV] + c[pc.ST_FALTA] + c[pc.ST_SOBRA]
    return "Confere" if not probl and not conf.obs_gerais else f"{probl} problema(s)"


def gerar_excel(r: ResultadoLote, destino: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    verde, vermelho, amarelo, azul = (PatternFill("solid", fgColor=c) for c in
                                      ("D6F5DC", "FAD4D4", "FFF2A8", "DDEBF7"))
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    cab = ["Referência (A)", "Conferido (B)", "Afinidade", "Situação", "OK", "Divergentes", "Faltando no B",
           "A mais no B", "Total A", "Total B", "Diferença", "Observações", "Corrigido"]
    ws.append(cab)
    for p in r.pares:
        c = p.conf.contagem()
        ta = p.a.total_informado if p.a.total_informado is not None else p.a.soma_itens
        tb = p.b.total_informado if p.b.total_informado is not None else p.b.soma_itens
        ws.append([p.a.nome, p.b.nome, f"{p.afinidade:.0%}", _situacao(c, p.conf), c[pc.ST_OK], c[pc.ST_DIV],
                   c[pc.ST_FALTA], c[pc.ST_SOBRA], ta, tb, round((tb or 0) - (ta or 0), 2),
                   " • ".join(p.conf.obs_gerais), os.path.basename(p.corrigido) if p.corrigido else ""])
        ws.cell(ws.max_row, 4).fill = verde if _situacao(c, p.conf) == "Confere" else vermelho
        for col in (9, 10, 11):
            ws.cell(ws.max_row, col).number_format = "#,##0.00"
        if p.corrigido:
            ws.cell(ws.max_row, 13).hyperlink = p.corrigido
    for d in r.sem_par_a:
        ws.append([d.nome, "(sem par na pasta B)", "", "Sem par"])
        ws.cell(ws.max_row, 4).fill = amarelo
    for d in r.sem_par_b:
        ws.append(["(sem par na pasta A)", d.nome, "", "Sem par"])
        ws.cell(ws.max_row, 4).fill = amarelo
    for c in ws[1]:
        c.font, c.fill = Font(bold=True), azul
    for col, w in zip("ABCDEFGHIJKLM", (30, 30, 10, 16, 6, 11, 13, 11, 13, 13, 12, 50, 30)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"

    wd = wb.create_sheet("Divergências")
    wd.append(["Referência (A)", "Conferido (B)", "Status", "Código", "Descrição", "Qtd A", "Qtd B",
               "Unit. A", "Unit. B", "Total A", "Total B", "Observação"])
    for c in wd[1]:
        c.font, c.fill = Font(bold=True), azul
    for p in r.pares:
        for l in p.conf.linhas:
            if l.status == pc.ST_OK:
                continue
            a, b = l.a, l.b
            wd.append([p.a.nome, p.b.nome, l.status, l.codigo, l.descricao,
                       a.qtd if a else None, b.qtd if b else None, a.unit if a else None, b.unit if b else None,
                       a.total if a else None, b.total if b else None, " • ".join(l.obs)])
            wd.cell(wd.max_row, 3).fill = {pc.ST_DIV: vermelho, pc.ST_FALTA: amarelo}.get(l.status, azul)
            for col in range(8, 12):
                wd.cell(wd.max_row, col).number_format = "#,##0.00"
            wd.cell(wd.max_row, 12).alignment = Alignment(wrap_text=True)
    for col, w in zip("ABCDEFGHIJKL", (26, 26, 14, 10, 36, 8, 8, 10, 10, 11, 11, 60)):
        wd.column_dimensions[col].width = w
    wd.freeze_panes = "A2"
    if wd.max_row > 1:
        wd.auto_filter.ref = wd.dimensions
    if r.erros:
        we = wb.create_sheet("Avisos")
        we.append(["Arquivos não lidos ou com problema"])
        we.cell(1, 1).font = Font(bold=True)
        for e in r.erros:
            we.append([e])
        we.column_dimensions["A"].width = 100
    wb.save(destino)


def resumo_texto(r: ResultadoLote) -> str:
    ok = sum(1 for p in r.pares if _situacao(p.conf.contagem(), p.conf) == "Confere")
    txt = (f"{len(r.pares)} par(es) conferido(s): {ok} conferem, {len(r.pares) - ok} com problema."
           + (f"\n{len(r.sem_par_a)} documento(s) de referência sem par." if r.sem_par_a else "")
           + (f"\n{len(r.sem_par_b)} documento(s) conferido(s) sem par." if r.sem_par_b else "")
           + (f"\n{len(r.erros)} arquivo(s) com aviso (veja a aba Avisos)." if r.erros else ""))
    return txt
