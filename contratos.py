"""Comparação de contratos com prioridade: cada mudança entre duas versões é classificada pelo risco
(ALTA: valor, multa, prazo, rescisão, reajuste, foro…; MÉDIA: obrigações, datas, números; BAIXA: redação),
com a cláusula onde está. Saída: PDF com o resumo ordenado por risco + a nova versão marcada por cores."""
from __future__ import annotations

import html
import os
import re
import unicodedata

import pymupdf

ALTA = ("valor", "r$", "preco", "pagamento", "pagar", "multa", "juros", "mora", "correcao", "reajust", "indice",
        "ipca", "igp", "rescis", "rescind", "resilicao", "prazo", "vigencia", "vigora", "renovacao", "renova",
        "indeniz", "responsabilidade", "responsabiliza", "foro", "comarca", "garantia", "fianca", "exclusividade",
        "penalidade", "clausula penal", "desconto", "comissao", "parcela", "vencimento", "aviso previo", "lgpd",
        "rescisoria", "limite", "teto", "%", "salario", "remuneracao", "honorario")
MEDIA = ("devera", "deverao", "obriga", "obrigacao", "compromete", "responsavel", "confidencial", "sigilo",
         "entrega", "fornecer", "prestar", "notificacao", "comunicacao", "dias", "meses", "anos", "data",
         "propriedade", "cessao", "subcontrat", "seguro", "auditoria", "nao podera", "vedado", "proibido")
CORES = {"ALTA": (0.86, 0.15, 0.15), "MÉDIA": (0.95, 0.55, 0.05), "BAIXA": (0.95, 0.8, 0.1)}
HEX = {"ALTA": "#dc2626", "MÉDIA": "#ea580c", "BAIXA": "#ca8a04"}


def _norm(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def prioridade(texto_mudanca: str, contexto: str) -> tuple[str, str]:
    m, c = _norm(texto_mudanca), _norm(contexto)
    for k in ALTA:
        if k in m:
            return "ALTA", f"muda “{k.upper() if k in ('r$', '%') else k}”"
    if re.search(r"\d", m):
        if re.search(r"\b(dias?|meses|m[eê]s|anos?|horas?)\b", c):
            return "ALTA", "prazo alterado"
        if any(k in c for k in ALTA):
            return "ALTA", "número alterado em cláusula de valor/prazo"
        return "MÉDIA", "número alterado"
    for k in ALTA:
        if k in c and len(m.split()) <= 6:
            return "ALTA" if k in ("multa", "prazo", "valor", "rescis", "foro", "reajust", "vigencia", "preco",
                                   "pagamento", "juros", "indeniz", "garantia") else "MÉDIA", \
                f"na cláusula sobre “{k}”"
    for k in MEDIA:
        if k in m or k in c:
            return "MÉDIA", f"obrigação/condição (“{k}”)"
    return "BAIXA", "redação"


def _linha(palavras, p):
    return " ".join(w.texto for w in palavras if w.pagina == p.pagina and w.bloco == p.bloco and w.linha == p.linha)


_RE_CLAUSULA = re.compile(r"^(cl[aá]usula|par[aá]grafo|art(igo|\.)|se[cç][aã]o|item|cap[ií]tulo)$", re.I)


def _clausula(palavras, idx: int) -> str:
    """Título da cláusula mais próxima antes da palavra idx (ex.: 'CLÁUSULA 5ª' ou '5.2 Do pagamento')."""
    for i in range(min(idx, len(palavras) - 1), -1, -1):
        w = palavras[i]
        inicio_linha = i == 0 or (palavras[i - 1].pagina, palavras[i - 1].bloco, palavras[i - 1].linha) != \
            (w.pagina, w.bloco, w.linha)
        if _RE_CLAUSULA.match(w.texto.strip(".:–-")):
            return " ".join(x.texto for x in palavras[i:i + 2]).strip(" .:–-")[:40]
        if inicio_linha and re.fullmatch(r"\d{1,2}(\.\d{1,2})*[.)]?", w.texto) and i + 1 < len(palavras) \
                and palavras[i + 1].texto[:1].isupper():
            return " ".join(x.texto for x in palavras[i:i + 4])[:40]
    return ""


def comparar_contratos(caminho_a: str, caminho_b: str, saida: str) -> str:
    import comparador_core as core
    import entradas
    pa, pb = entradas.como_pdf(caminho_a), entradas.como_pdf(caminho_b)
    res = core.comparar(pa, pb)
    idx_a = {id(w): i for i, w in enumerate(res.palavras_a)}
    idx_b = {id(w): i for i, w in enumerate(res.palavras_b)}
    itens = []
    for d in res.diferencas:
        if d.palavras_b:
            ref, lista, idx = d.palavras_b[0], res.palavras_b, idx_b.get(id(d.palavras_b[0]), 0)
        elif d.palavras_a:
            ref, lista, idx = d.palavras_a[0], res.palavras_a, idx_a.get(id(d.palavras_a[0]), 0)
        else:
            continue
        contexto = _linha(lista, ref)
        nivel, motivo = prioridade(f"{d.texto_a} {d.texto_b}", contexto)
        itens.append({"nivel": nivel, "motivo": motivo, "tipo": d.tipo, "antes": d.texto_a, "depois": d.texto_b,
                      "clausula": _clausula(lista, idx), "pagina": (d.paginas_b or d.paginas_a or [0])[0],
                      "contexto": contexto, "dif": d})
    ordem = {"ALTA": 0, "MÉDIA": 1, "BAIXA": 2}
    itens.sort(key=lambda x: (ordem[x["nivel"]], x["pagina"]))
    cont = {k: sum(1 for x in itens if x["nivel"] == k) for k in ordem}

    # ---- resumo (Story)
    linhas = []
    for x in itens:
        antes = html.escape(x["antes"] or "—")[:220]
        depois = html.escape(x["depois"] or "—")[:220]
        linhas.append(f"<tr><td style='color:{HEX[x['nivel']]};font-weight:bold'>{x['nivel']}</td>"
                      f"<td>{html.escape(x['clausula'] or '-')}<br/><span style='color:#777'>pág. {x['pagina']}</span></td>"
                      f"<td><s style='color:#b91c1c'>{antes}</s></td><td style='color:#15803d'>{depois}</td>"
                      f"<td style='color:#555'>{html.escape(x['motivo'])}</td></tr>")
    corpo = (f"<h2>Comparação de contratos — mudanças por risco</h2>"
             f"<p><b>Versão anterior:</b> {html.escape(os.path.basename(caminho_a))}<br/>"
             f"<b>Nova versão:</b> {html.escape(os.path.basename(caminho_b))}</p>"
             f"<p><b style='color:{HEX['ALTA']}'>{cont['ALTA']} de risco ALTO</b> • "
             f"<b style='color:{HEX['MÉDIA']}'>{cont['MÉDIA']} médio</b> • "
             f"<b style='color:{HEX['BAIXA']}'>{cont['BAIXA']} baixo</b> (redação)</p>"
             "<table><tr><th>Risco</th><th>Cláusula</th><th>Antes</th><th>Depois</th><th>Por quê</th></tr>"
             + "".join(linhas) + "</table>"
             + ("<p>Nenhuma diferença de texto entre as versões.</p>" if not itens else "")
             + "<p style='color:#777;font-size:8pt'>Classificação automática por palavras-chave: serve para "
               "priorizar a leitura, não substitui a análise jurídica.</p>")
    css = ("body{font-family:sans-serif;font-size:8.5pt} h2{font-size:14pt} table{border-collapse:collapse;width:100%} "
           "td,th{border:0.5px solid #ccc;padding:3px;vertical-align:top} th{background:#eef2f7;text-align:left}")
    import tempfile
    tmp = os.path.join(tempfile.mkdtemp(prefix="cpdf_ctr_"), "resumo.pdf")
    story = pymupdf.Story(html=corpo, user_css=css)
    w = pymupdf.DocumentWriter(tmp)
    caixa = pymupdf.paper_rect("a4")
    mais = 1
    while mais:
        dev = w.begin_page(caixa)
        mais, _ = story.place(caixa + (36, 36, -36, -36))
        story.draw(dev)
        w.end_page()
    w.close()
    # ---- nova versão marcada por cor
    out = pymupdf.open(tmp)
    with pymupdf.open(pb) as db:
        inicio = out.page_count
        out.insert_pdf(db)
        for x in itens:
            d = x["dif"]
            for p in d.palavras_b:
                pg = out[inicio + p.pagina]
                an = pg.add_highlight_annot(p.rect)
                an.set_colors(stroke=CORES[x["nivel"]])
                an.set_info(title=f"Risco {x['nivel']}", content=f"Antes: {x['antes'] or '—'}\nMotivo: {x['motivo']}")
                an.update(opacity=0.4)
            if not d.palavras_b and d.ancora_b:
                pgi, pt = d.ancora_b
                pg = out[inicio + pgi]
                nota = pg.add_text_annot(pt, f"REMOVIDO ({x['nivel']}): {x['antes']}", icon="Comment")
                nota.set_colors(stroke=CORES[x["nivel"]])
                nota.update()
    out.save(saida, garbage=3, deflate=True)
    out.close()
    top = [f"• {x['clausula'] or 'pág. ' + str(x['pagina'])}: “{x['antes'][:40]}” → “{x['depois'][:40]}”"
           for x in itens if x["nivel"] == "ALTA"][:6]
    return (f"{len(itens)} mudança(s): {cont['ALTA']} de risco alto, {cont['MÉDIA']} médio, {cont['BAIXA']} baixo."
            + ("\nRisco alto:\n" + "\n".join(top) if top else ""))
