"""Painel de resultados: quanto o app evitou de pagar a mais (por mês) e ranking dos fornecedores que
mais erram. Calculado a partir do histórico (conferências de pedidos/notas e conferências em lote)."""
from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import dataclass, field


# ============================================================================ detalhes gravados no histórico

def fornecedor_de(doc) -> tuple[str, str]:
    """(nome, CNPJ) de quem emitiu o documento B (nota/planilha do fornecedor)."""
    caminho = doc.caminho_original or doc.caminho
    if caminho.lower().endswith(".xml"):
        try:
            import nfe
            n = nfe.ler(caminho)
            return n.emitente, n.cnpj_emitente
        except Exception:  # noqa: BLE001
            pass
    nome, cnpj = "", ""
    for a in doc.avisos:      # modelo de fornecedor reconhecido = nome confiável
        if "Modelo de colunas do fornecedor" in a:
            nome = a.split("“", 1)[-1].split("”", 1)[0]
    try:
        import dados
        info = dados.ler_info(caminho)
        nome = nome or info.empresa
        cnpj = info.cnpj
    except Exception:  # noqa: BLE001
        pass
    return nome or "(fornecedor não identificado)", cnpj


def detalhes_conferencia(conf) -> dict:
    import pedidos_conferencia as pc
    mais = menos = falta = 0.0
    for l in conf.linhas:
        a, b = l.a, l.b
        if l.status == pc.ST_DIV and a and b:
            ta = a.total if a.total is not None else (a.qtd or 0) * (a.unit or 0)
            tb = b.total if b.total is not None else (b.qtd or 0) * (b.unit or 0)
            d = round(tb - ta, 2)
            if d > 0:
                mais += d
            else:
                menos -= d
        elif l.status == pc.ST_SOBRA and b:
            mais += b.total if b.total is not None else (b.qtd or 0) * (b.unit or 0)
        elif l.status == pc.ST_FALTA and a:
            falta += a.total if a.total is not None else (a.qtd or 0) * (a.unit or 0)
    nome, cnpj = fornecedor_de(conf.doc_b)
    c = conf.contagem()
    return {"fornecedor": nome, "cnpj": cnpj, "cobrado_a_mais": round(mais, 2), "cobrado_a_menos": round(menos, 2),
            "nao_entregue": round(falta, 2), "itens": len(conf.linhas),
            "itens_com_problema": c[pc.ST_DIV] + c[pc.ST_FALTA] + c[pc.ST_SOBRA],
            "total_a": conf.doc_a.total_informado if conf.doc_a.total_informado is not None else conf.doc_a.soma_itens,
            "total_b": conf.doc_b.total_informado if conf.doc_b.total_informado is not None else conf.doc_b.soma_itens}


# ============================================================================ agregação

@dataclass
class Linha:
    chave: str
    conferencias: int = 0
    com_problema: int = 0
    a_mais: float = 0.0
    a_menos: float = 0.0
    nao_entregue: float = 0.0
    itens: int = 0
    itens_problema: int = 0
    cnpjs: set = field(default_factory=set)

    @property
    def taxa_erro(self) -> float:
        return self.com_problema / self.conferencias if self.conferencias else 0.0


def _conferencias(hist: list[dict]):
    """(data 'AAAA-MM', detalhes) de cada documento conferido (lote conta cada par)."""
    for e in hist:
        det = e.get("detalhes") or {}
        mes = e.get("quando", "")[:7]
        if "pares" in det:
            for p in det["pares"]:
                yield mes, p
        elif "cobrado_a_mais" in det:
            yield mes, det


def calcular(hist: list[dict], de: str = "", ate: str = "") -> tuple[list[Linha], list[Linha]]:
    """(por mês, por fornecedor). de/ate = 'AAAA-MM' (inclusive)."""
    meses: dict[str, Linha] = {}
    forn: dict[str, Linha] = {}
    for mes, d in _conferencias(hist):
        if (de and mes < de) or (ate and mes > ate):
            continue
        chave_f = (d.get("cnpj") or "").strip() or d.get("fornecedor", "?")
        for alvo, chave in ((meses, mes), (forn, chave_f)):
            l = alvo.setdefault(chave, Linha(chave))
            l.conferencias += 1
            l.com_problema += 1 if d.get("itens_com_problema") else 0
            l.a_mais += d.get("cobrado_a_mais", 0) or 0
            l.a_menos += d.get("cobrado_a_menos", 0) or 0
            l.nao_entregue += d.get("nao_entregue", 0) or 0
            l.itens += d.get("itens", 0) or 0
            l.itens_problema += d.get("itens_com_problema", 0) or 0
        forn[chave_f].cnpjs.add(d.get("fornecedor", ""))
    por_mes = [meses[k] for k in sorted(meses)]
    ranking = sorted(forn.values(), key=lambda l: (-l.a_mais, -l.taxa_erro, l.chave))
    return por_mes, ranking


def nome_fornecedor(l: Linha) -> str:
    nomes = sorted(n for n in l.cnpjs if n and not n.startswith("("))
    return f"{nomes[0]} ({l.chave})" if nomes and nomes[0] != l.chave else (nomes[0] if nomes else l.chave)


def _br(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def texto_resumo(por_mes: list[Linha], ranking: list[Linha]) -> str:
    if not por_mes:
        return "Ainda não há conferências de pedidos/notas no histórico."
    tot = sum(l.a_mais for l in por_mes)
    n = sum(l.conferencias for l in por_mes)
    pior = ranking[0] if ranking else None
    t = (f"{n} documento(s) conferido(s). Cobranças a mais encontradas: R$ {_br(tot)}"
         f" (média de R$ {_br(tot / len(por_mes))} por mês).")
    if pior and pior.a_mais:
        t += f"\nFornecedor com mais cobrança a mais: {nome_fornecedor(pior)} — R$ {_br(pior.a_mais)}."
    return t


def exportar(hist: list[dict], destino: str, de: str = "", ate: str = "") -> str:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Font, PatternFill
    por_mes, ranking = calcular(hist, de, ate)
    wb = Workbook()
    ws = wb.active
    ws.title = "Economia por mês"
    azul = PatternFill("solid", fgColor="DDEBF7")
    ws.append(["Mês", "Documentos conferidos", "Com problema", "Cobrado a mais (R$)", "Cobrado a menos (R$)",
               "Não entregue (R$)"])
    for l in por_mes:
        ws.append([l.chave, l.conferencias, l.com_problema, round(l.a_mais, 2), round(l.a_menos, 2),
                   round(l.nao_entregue, 2)])
    ws.append(["TOTAL", f"=SUM(B2:B{ws.max_row})", f"=SUM(C2:C{ws.max_row})", f"=SUM(D2:D{ws.max_row})",
               f"=SUM(E2:E{ws.max_row})", f"=SUM(F2:F{ws.max_row})"])
    for c in ws[1] + ws[ws.max_row]:
        c.font = Font(bold=True)
    for c in ws[1]:
        c.fill = azul
    for r in ws.iter_rows(min_row=2, min_col=4, max_col=6):
        for c in r:
            c.number_format = "#,##0.00"
    for col, w in zip("ABCDEF", (10, 22, 14, 20, 20, 18)):
        ws.column_dimensions[col].width = w
    if por_mes:
        g = BarChart()
        g.title = "Cobranças a mais encontradas por mês (R$)"
        g.add_data(Reference(ws, min_col=4, min_row=1, max_row=len(por_mes) + 1), titles_from_data=True)
        g.set_categories(Reference(ws, min_col=1, min_row=2, max_row=len(por_mes) + 1))
        g.height, g.width = 8, 18
        ws.add_chart(g, "H2")
    wr = wb.create_sheet("Ranking de fornecedores")
    wr.append(["Posição", "Fornecedor", "Documentos", "Com problema", "% com erro", "Itens com problema",
               "Cobrado a mais (R$)", "Cobrado a menos (R$)", "Não entregue (R$)"])
    for i, l in enumerate(ranking, 1):
        wr.append([i, nome_fornecedor(l), l.conferencias, l.com_problema, l.taxa_erro, l.itens_problema,
                   round(l.a_mais, 2), round(l.a_menos, 2), round(l.nao_entregue, 2)])
        wr.cell(wr.max_row, 5).number_format = "0%"
        for c in range(7, 10):
            wr.cell(wr.max_row, c).number_format = "#,##0.00"
    for c in wr[1]:
        c.font, c.fill = Font(bold=True), azul
    for col, w in zip("ABCDEFGHI", (8, 46, 12, 13, 11, 17, 19, 19, 17)):
        wr.column_dimensions[col].width = w
    if ranking:
        g = BarChart()
        g.type = "bar"
        g.title = "Cobrado a mais por fornecedor (R$)"
        n = min(len(ranking), 10)
        g.add_data(Reference(wr, min_col=7, min_row=1, max_row=n + 1), titles_from_data=True)
        g.set_categories(Reference(wr, min_col=2, min_row=2, max_row=n + 1))
        g.height, g.width = 9, 18
        wr.add_chart(g, "K2")
    wb.save(destino)
    return texto_resumo(por_mes, ranking)
