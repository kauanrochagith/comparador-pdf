"""Exporta o documento reorganizado (alocação do modelo + informações do PDF2) em Excel, PDF e Word.

Layout do resultado:
  "arquivo1" -> mesmo formato do modelo (seções / matriz / coluna de tópico)
  "arquivo2" -> mesmo formato do documento de informações
  "nenhum"   -> lista simples (uma linha por pessoa), sem seções nem cores
"""
from __future__ import annotations

import datetime as _dt
import html
from alocacao import ST_AJUSTAR, ST_FORA, ST_OK, ST_SEM_INFO, ConferenciaAlocacao, Leitura, LinhaPessoa

import relatorio
from relatorio import AMARELO, LILAS, VERDE, VERMELHO, LinhaOut, Secao
SIT_JA = "Já estava"
SIT_INCLUIDO = "Incluído (faltava no PDF2)"
SIT_SEM_DADOS = "Sem dados no PDF2"
NOMES_ESTILO = {"secoes": "seções por tópico", "matriz": "matriz (tópicos em colunas com X)",
                "coluna": "tabela com coluna de tópicos", "simples": "lista simples"}


def estilo_de(leitura: Leitura) -> str:
    f = leitura.formato
    if "matriz" in f:
        return "matriz"
    if "coluna de tópico" in f:
        return "coluna"
    return "secoes"


def estilo_escolhido(conf: ConferenciaAlocacao, layout: str) -> str:
    return {"arquivo1": estilo_de(conf.modelo), "arquivo2": estilo_de(conf.doc)}.get(layout, "simples")


# ------------------------------------------------------------------ conteúdo independente do formato

def _sit(l: LinhaPessoa, topico: str) -> str:
    if l.pessoa_doc is None:
        return SIT_SEM_DADOS
    return SIT_INCLUIDO if topico in l.faltava else SIT_JA


def _fora(conf):
    return [l for l in conf.linhas if l.status == ST_FORA]


def _do_modelo(conf):
    return [l for l in conf.linhas if l.status != ST_FORA]


def montar(conf: ConferenciaAlocacao, estilo: str) -> list[Secao]:
    rot, topicos = conf.rotulos, conf.modelo.topicos
    secoes: list[Secao] = []
    if estilo == "secoes":
        for t in topicos:
            linhas = []
            for l in conf.pessoas_do_topico(t):
                info, s = conf.info(l), _sit(l, t)
                linhas.append(LinhaOut([l.nome] + [info[x] for x in rot],
                                       VERDE if s == SIT_INCLUIDO else (AMARELO if s == SIT_SEM_DADOS else None)))
            secoes.append(Secao(t, ["Nome"] + rot, linhas, contar_pessoas=True))
    elif estilo == "matriz":
        linhas = []
        for l in _do_modelo(conf):
            info = conf.info(l)
            vals = [l.nome] + [info[x] for x in rot] + ["X" if t in l.no_modelo else "" for t in topicos]
            cores = {1 + len(rot) + i: VERDE for i, t in enumerate(topicos) if t in l.faltava}
            linhas.append(LinhaOut(vals, AMARELO if l.pessoa_doc is None else None, cores))
        n0 = 1 + len(rot)
        secoes.append(Secao(None, ["Nome"] + rot + topicos, linhas, colunas_x=list(range(n0, n0 + len(topicos)))))
    elif estilo == "coluna":
        linhas = []
        for l in _do_modelo(conf):
            info = conf.info(l)
            cor = AMARELO if l.pessoa_doc is None else None
            cores = {1 + len(rot): VERDE} if l.faltava and l.pessoa_doc is not None else {}
            linhas.append(LinhaOut([l.nome] + [info[x] for x in rot] + [" / ".join(l.no_modelo)], cor, cores))
        secoes.append(Secao(None, ["Nome"] + rot + ["Tópicos"], linhas, contar_pessoas=True))
    else:  # simples: sem layout, sem cores
        linhas = []
        for l in sorted(conf.linhas, key=lambda l: l.nome.casefold()):
            info = conf.info(l)
            tops = l.no_modelo if l.status != ST_FORA else l.no_doc
            obs = {ST_SEM_INFO: "Sem dados no PDF2", ST_FORA: "Não está no modelo (tópicos do PDF2)"}.get(l.status, "")
            linhas.append(LinhaOut([l.nome] + [info[x] for x in rot] + [", ".join(tops), obs]))
        return [Secao(None, ["Nome"] + rot + ["Tópicos", "Observação"], linhas, contar_pessoas=True)]
    fora = _fora(conf)
    if fora:
        secoes.append(Secao("Pessoas do PDF2 que não aparecem no modelo (confira)", ["Nome"] + rot + ["Tópicos no PDF2"],
                            [LinhaOut([l.nome] + [conf.info(l)[x] for x in rot] + [", ".join(l.no_doc)], LILAS)
                             for l in fora], alerta=True))
    return secoes


def _legenda(estilo: str) -> str:
    if estilo == "simples":
        return ""
    if estilo == "matriz":
        return "X verde = pessoa incluída no tópico; linha amarela = sem dados no PDF2."
    return "Verde = pessoa incluída/ajustada; amarelo = sem dados no PDF2."


def _subtitulo(conf: ConferenciaAlocacao, estilo: str) -> str:
    c = conf.contagem()
    return (f"Modelo: {conf.modelo.nome}  •  Informações: {conf.doc.nome}  •  Layout: {NOMES_ESTILO[estilo]}  •  "
            f"{_dt.datetime.now():%d/%m/%Y %H:%M}\n"
            f"{c[ST_OK]} pessoa(s) já corretas, {c[ST_AJUSTAR]} ajustada(s), {c[ST_SEM_INFO]} sem dados no PDF2, "
            f"{c[ST_FORA]} fora do modelo. {_legenda(estilo)}")


# ------------------------------------------------------------------ Excel

def gerar_excel(conf: ConferenciaAlocacao, destino: str, layout: str = "arquivo1") -> None:
    from openpyxl import Workbook
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as L

    estilo = estilo_escolhido(conf, layout)
    simples = estilo == "simples"
    azul = PatternFill("solid", fgColor="2F5597")
    azul_claro = PatternFill("solid", fgColor="D9E2F3")
    preench = lambda cor: PatternFill("solid", fgColor=cor)  # noqa: E731
    branco_neg = Font(bold=True, color="FFFFFF")
    fino = Side(style="thin", color="BFBFBF")
    borda = Border(left=fino, right=fino, top=fino, bottom=fino)
    topicos, rot = conf.modelo.topicos, conf.rotulos

    wb = Workbook()
    ws = wb.active
    ws.title = "Organizado"
    ws.cell(1, 1, "Documento organizado conforme o modelo").font = Font(size=15, bold=True)
    for i, txt in enumerate(_subtitulo(conf, estilo).split("\n"), start=2):
        ws.cell(i, 1, txt).font = Font(color="666666")
    r = 5
    larguras: dict[int, int] = {}
    for s in montar(conf, estilo):
        ncol = len(s.cabecalho)
        if s.titulo:
            ws.cell(r, 1, s.titulo).font = branco_neg if not simples else Font(bold=True)
            if not simples:
                for c in range(1, ncol + 1):
                    ws.cell(r, c).fill = preench("9C0006") if s.alerta else azul
                ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=ncol)
            r += 1
        for c, h in enumerate(s.cabecalho, start=1):
            cel = ws.cell(r, c, h)
            cel.font, cel.border = Font(bold=True), borda
            if not simples:
                cel.fill = azul_claro
            cel.alignment = Alignment(wrap_text=True, horizontal="center" if c - 1 in s.colunas_x else "left")
            larguras[c] = max(larguras.get(c, 0), min(len(h) + 4, 40))
        r += 1
        ini = r
        for lo in s.linhas:
            for c, v in enumerate(lo.valores, start=1):
                cel = ws.cell(r, c, v)
                cel.border = borda
                cor = lo.cores_celula.get(c - 1) or lo.cor
                if cor and not simples:
                    cel.fill = preench(cor)
                if c - 1 in s.colunas_x:
                    cel.alignment = Alignment(horizontal="center")
                larguras[c] = max(larguras.get(c, 0), min(len(str(v)) + 3, 45))
            r += 1
        fim = r - 1
        if s.contar_pessoas or s.colunas_x:
            ws.cell(r, 1, "Total de pessoas" if not s.colunas_x else "Pessoas por tópico").font = Font(bold=True)
            if s.contar_pessoas:
                ws.cell(r, 2, f"=COUNTA(A{ini}:A{fim})" if fim >= ini else 0).font = Font(bold=True)
                ws.cell(r, 2).alignment = Alignment(horizontal="left")
            for ci in s.colunas_x:
                col = L(ci + 1)
                cel = ws.cell(r, ci + 1, f'=COUNTIF({col}{ini}:{col}{fim},"X")')
                cel.font, cel.alignment = Font(bold=True), Alignment(horizontal="center")
            r += 1
        r += 1
    for c, w in larguras.items():
        ws.column_dimensions[L(c)].width = max(w, 12)

    # ---------------- Matriz (sempre) — base das fórmulas do resumo
    wm = wb.create_sheet("Matriz")
    cab = ["Nome"] + rot + topicos + ["Qtd. de tópicos"]
    wm.append(cab)
    for c in wm[1]:
        c.font, c.fill, c.border = branco_neg, azul, borda
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    wm.row_dimensions[1].height = 32
    c0, c1 = 2 + len(rot), 1 + len(rot) + len(topicos)
    for l in _do_modelo(conf):
        info = conf.info(l)
        wm.append([l.nome] + [info[x] for x in rot] + ["X" if t in l.no_modelo else "" for t in topicos] + [None])
        rr = wm.max_row
        wm.cell(rr, c1 + 1, f'=COUNTIF({L(c0)}{rr}:{L(c1)}{rr},"X")')
        for c in wm[rr]:
            c.border = borda
        for c in range(c0, c1 + 1):
            wm.cell(rr, c).alignment = Alignment(horizontal="center")
    u = wm.max_row
    tot = u + 1
    wm.cell(tot, 1, "Pessoas por tópico").font = Font(bold=True)
    for c in range(c0, c1 + 1):
        cel = wm.cell(tot, c, f'=COUNTIF({L(c)}2:{L(c)}{u},"X")')
        cel.font, cel.alignment = Font(bold=True), Alignment(horizontal="center")
    wm.conditional_formatting.add(f"{L(c0)}2:{L(c1)}{u}", CellIsRule(operator="equal", formula=['"X"'],
                                                                     fill=preench(VERDE)))
    wm.column_dimensions["A"].width = 30
    for c in range(2, len(cab) + 1):
        wm.column_dimensions[L(c)].width = 16
    wm.freeze_panes = wm.cell(2, 2)
    wm.auto_filter.ref = f"A1:{L(len(cab))}{u}"

    # ---------------- Conferência
    wc = wb.create_sheet("Conferência")
    wc.append(["Nome", "Status", "Tópicos no modelo", "Tópicos no PDF2 (antes)", "Incluído em", "Retirado de"])
    for c in wc[1]:
        c.font, c.fill, c.border = branco_neg, azul, borda
    cor_st = {ST_OK: VERDE, ST_AJUSTAR: AMARELO, ST_SEM_INFO: VERMELHO, ST_FORA: LILAS}
    for l in conf.linhas:
        wc.append([l.nome, l.status, ", ".join(l.no_modelo), ", ".join(l.no_doc), ", ".join(l.faltava),
                   ", ".join(l.sobrava)])
        rr = wc.max_row
        for c in wc[rr]:
            c.border = borda
            c.alignment = Alignment(wrap_text=True, vertical="top")
        wc.cell(rr, 2).fill = preench(cor_st[l.status])
    for col, w in zip("ABCDEF", (30, 18, 45, 45, 35, 30)):
        wc.column_dimensions[col].width = w
    wc.freeze_panes = "B2"
    wc.auto_filter.ref = f"A1:F{wc.max_row}"
    uc = wc.max_row

    # ---------------- Resumo
    rs = wb.create_sheet("Resumo", 0)
    rs["A1"] = "Resumo da reorganização"
    rs["A1"].font = Font(size=15, bold=True)
    rs["A2"] = f"Modelo (arquivo 1): {conf.modelo.nome}  ({conf.modelo.formato})"
    rs["A3"] = f"Informações (arquivo 2): {conf.doc.nome}  ({conf.doc.formato})"
    rs.append([])
    rs.append(["Tópico", "Pessoas no modelo", "Pessoas no arquivo 2 (antes)", "Pessoas no organizado",
               "Diferença (organizado - antes)"])
    for c in rs[5]:
        c.font, c.fill, c.border = branco_neg, azul, borda
        c.alignment = Alignment(wrap_text=True, horizontal="center")
    for i, t in enumerate(topicos):
        rr = rs.max_row + 1
        rs.append([t, len(conf.modelo.membros(t)), sum(1 for l in conf.linhas if t in l.no_doc),
                   f"=Matriz!{L(c0 + i)}{tot}", f"=D{rr}-C{rr}"])
        for c in rs[rr]:
            c.border = borda
    ur = rs.max_row
    rs.conditional_formatting.add(f"E6:E{ur}", CellIsRule(operator="greaterThan", formula=["0"], fill=preench(VERDE)))
    rs.conditional_formatting.add(f"E6:E{ur}", CellIsRule(operator="lessThan", formula=["0"], fill=preench(VERMELHO)))
    rr = ur + 2
    rs.cell(rr, 1, "Situação das pessoas").font = Font(bold=True)
    for k, st in enumerate((ST_OK, ST_AJUSTAR, ST_SEM_INFO, ST_FORA), start=1):
        rs.cell(rr + k, 1, {ST_OK: "Já estavam corretas", ST_AJUSTAR: "Precisaram de ajuste",
                            ST_SEM_INFO: "Estão no modelo mas não no arquivo 2",
                            ST_FORA: "Estão no arquivo 2 mas não no modelo"}[st]).fill = preench(cor_st[st])
        rs.cell(rr + k, 2, f"=COUNTIF('Conferência'!B2:B{uc},\"{st}\")")
    rs.column_dimensions["A"].width = 38
    for c in "BCDE":
        rs.column_dimensions[c].width = 20
    wb.move_sheet("Organizado", offset=-1)   # Organizado primeiro, Resumo em seguida
    wb.active = 0
    wb.save(destino)


# ------------------------------------------------------------------ PDF / Word (documento organizado)

TITULO_ORG = "Documento organizado conforme o modelo"


def gerar_pdf(conf: ConferenciaAlocacao, destino: str, layout: str = "arquivo1") -> None:
    est = estilo_escolhido(conf, layout)
    relatorio.gerar_pdf(destino, TITULO_ORG, _subtitulo(conf, est).splitlines(), montar(conf, est), est == "simples")


def gerar_docx(conf: ConferenciaAlocacao, destino: str, layout: str = "arquivo1") -> None:
    est = estilo_escolhido(conf, layout)
    relatorio.gerar_docx(destino, TITULO_ORG, _subtitulo(conf, est).splitlines(), montar(conf, est), est == "simples")


# ------------------------------------------------------------------ arquivo de DIFERENÇAS

def secoes_diferencas(conf: ConferenciaAlocacao) -> list[Secao]:
    cor = {ST_OK: VERDE, ST_AJUSTAR: AMARELO, ST_SEM_INFO: VERMELHO, ST_FORA: LILAS}
    secoes = []
    ajustar = [l for l in conf.linhas if l.status == ST_AJUSTAR]
    if ajustar:
        secoes.append(Secao("Pessoas em tópicos errados ou faltando", ["Nome", "Tópicos no modelo",
                            "Tópicos no arquivo 2", "Faltava em", "Estava a mais em"],
                            [LinhaOut([l.nome, ", ".join(l.no_modelo), ", ".join(l.no_doc), ", ".join(l.faltava),
                                       ", ".join(l.sobrava)], AMARELO) for l in ajustar], contar_pessoas=True))
    sem = [l for l in conf.linhas if l.status == ST_SEM_INFO]
    if sem:
        secoes.append(Secao("Pessoas do modelo que não estão no arquivo 2", ["Nome", "Tópicos no modelo"],
                            [LinhaOut([l.nome, ", ".join(l.no_modelo)], VERMELHO) for l in sem],
                            contar_pessoas=True, alerta=True))
    fora = _fora(conf)
    if fora:
        secoes.append(Secao("Pessoas do arquivo 2 que não estão no modelo", ["Nome", "Tópicos no arquivo 2"],
                            [LinhaOut([l.nome, ", ".join(l.no_doc)], LILAS) for l in fora], contar_pessoas=True))
    linhas_top = []
    for t in conf.modelo.topicos:
        antes = sum(1 for l in conf.linhas if t in l.no_doc)
        depois = len(conf.pessoas_do_topico(t))
        linhas_top.append(LinhaOut([t, depois, antes, depois - antes], None if depois == antes else AMARELO))
    secoes.append(Secao("Quantidade de pessoas por tópico", ["Tópico", "No modelo", "No arquivo 2", "Diferença"],
                        linhas_top))
    secoes.append(Secao("Situação de todas as pessoas", ["Nome", "Status", "Tópicos no modelo", "Tópicos no arquivo 2"],
                        [LinhaOut([l.nome, l.status, ", ".join(l.no_modelo), ", ".join(l.no_doc)], None,
                                  {1: cor[l.status]}) for l in conf.linhas]))
    if not ajustar and not sem and not fora:
        secoes.insert(0, Secao("Nenhuma diferença: todas as pessoas estão nos tópicos certos.", [], []))
    return secoes


def gerar_diferencas(conf: ConferenciaAlocacao, destino: str) -> None:
    c = conf.contagem()
    sub = [f"Modelo (arquivo 1): {conf.modelo.nome}  •  Arquivo 2: {conf.doc.nome}",
           f"{c[ST_OK]} corretas, {c[ST_AJUSTAR]} para ajustar, {c[ST_SEM_INFO]} faltando no arquivo 2, "
           f"{c[ST_FORA]} fora do modelo"]
    tit = "Diferenças de alocação (modelo x arquivo 2)"
    ext = destino.lower().rsplit(".", 1)[-1]
    {"docx": relatorio.gerar_docx, "xlsx": relatorio.gerar_xlsx_simples}.get(ext, relatorio.gerar_pdf)(
        destino, tit, sub, secoes_diferencas(conf))
