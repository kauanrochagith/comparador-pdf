"""Compras: pedido × nota × recebimento, reajuste escondido, nota duplicada, tabela nova × antiga e cotações."""
from __future__ import annotations

import datetime as dt
import os

import ferramenta_simples as F
import guardados
import leitura
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado, br


def _itens(caminho: str, rot: str) -> list:
    import pedidos_extracao as px
    d = px.extrair(caminho)
    if not d.itens:
        raise ErroFuncao(f"Não encontrei itens no {rot} ({os.path.basename(caminho)})."
                         + ("\n" + d.avisos[-1] if d.avisos else ""))
    return d.itens


def _somar(itens: list) -> list:
    """Junta linhas repetidas do mesmo código (a nota às vezes divide o item por lote). Preço = média ponderada."""
    import copy

    import pedidos_conferencia as pc
    out: dict[str, object] = {}
    for it in itens:
        k = pc._chave_codigo(it.codigo) if it.codigo else "d:" + leitura.norm(it.descricao)
        if k not in out:
            out[k] = copy.copy(it)
            continue
        a = out[k]
        qa, qb = a.qtd or 0, it.qtd or 0
        if a.unit is not None and it.unit is not None and qa + qb:
            a.unit = (a.unit * qa + it.unit * qb) / (qa + qb)
        a.qtd = qa + qb
        a.total = (a.total or 0) + (it.total or 0)
    return list(out.values())


# ============================================================================ 1. três vias
def tres_vias(v: dict) -> Resultado:
    import pedidos_conferencia as pc
    ped = _somar(_itens(v["pedido"], "pedido"))
    nota = _somar(_itens(v["nota"], "nota"))
    rec = _somar(_itens(v["recebimento"], "recebimento")) if v.get("recebimento") else None
    tol = v.get("tolerancia", 0) / 100
    trios = []
    for a, b in pc._parear(ped, nota):
        trios.append([a, b, None])
    sobra = []
    if rec is not None:
        livres = list(rec)
        for alvo in (1, 0):                   # casa o recebimento com a nota; o que sobrar, com o pedido
            faltam = [t for t in trios if t[alvo] is not None and t[2] is None]
            for a, b in pc._parear([t[alvo] for t in faltam], livres):
                if a is not None and b is not None:
                    next(t for t in faltam if t[alvo] is a)[2] = b
                    livres = [x for x in livres if x is not b]
        sobra = livres
    trios += [[None, None, r] for r in sobra]
    ab = Aba("Conferência", ["Código", "Descrição", "Qtd pedida", "Qtd na nota", "Qtd recebida", "Preço pedido",
                             "Preço na nota", "Cobrado a mais (R$)", "Situação"], [], inteiros=(2, 3, 4))
    prob, mais, total_nota = 0, 0.0, 0.0
    for p, n, r in trios:
        obs, cor, extra = [], "ok", 0.0
        base = n or p or r
        qp, qn, qr = (x.qtd if x else None for x in (p, n, r))
        pp, pn = (p.unit if p else None), (n.unit if n else None)
        vn = (n.total if n.total is not None else (qn or 0) * (pn or 0)) if n else 0
        total_nota += vn
        if p is None and n is not None:
            obs.append("Na nota, mas não foi pedido")
            extra = vn
        elif n is None and p is not None:
            obs.append("Pedido, mas não veio na nota")
        elif p is None and n is None:
            obs.append("Recebido sem pedido e sem nota")
        else:
            if pn is not None and pp is not None and pn > pp * (1 + tol) + 0.005:
                obs.append(f"Preço maior que o pedido (+{br((pn / pp - 1) * 100, 1)}%)" if pp else "Preço maior")
                extra += (pn - pp) * (qn or 0)
            elif pn is not None and pp is not None and pn < pp - 0.005:
                obs.append("Preço menor que o pedido")
            if (qn or 0) > (qp or 0) + 1e-9:
                obs.append("Nota cobra mais do que foi pedido")
                extra += ((qn or 0) - (qp or 0)) * min(x for x in (pn, pp) if x is not None) if pn or pp else 0
            elif (qn or 0) < (qp or 0) - 1e-9:
                obs.append("Entrega parcial")
        if rec is not None and n is not None:
            falta = (qn or 0) - (qr or 0)
            if falta > 1e-9:
                obs.append("Cobrado e não recebido" if not qr else "Recebido menos do que a nota cobra")
                passou = max((qn or 0) - (qp or 0), 0) if p else (qn or 0)      # já contado acima
                extra += max(falta - passou, 0) * (min(x for x in (pn, pp) if x is not None) if pn or pp else 0)
            elif falta < -1e-9:
                obs.append("Recebido mais do que está na nota")
        if rec is not None and n is None and p is not None and r is not None:
            obs.append("Recebido sem nota")
        if obs:
            cor = "erro" if extra > 0.005 or any("não" in o or "sem " in o for o in obs) else "aviso"
            prob += 1
        mais += extra
        ab.add([base.codigo, base.descricao, qp, qn, qr, pp, pn, round(extra, 2) or None, "; ".join(obs) or "OK"], cor)
    ab.add(["", "TOTAL", None, None, None, None, None, round(mais, 2), ""], "total")
    r = (f"{len(trios)} item(ns): {len(trios) - prob} certos, {prob} com diferença. "
         f"Total dos itens da nota: R$ {br(total_nota)}.")
    r += (f"\nCobrado a mais: R$ {br(mais)}. Valor que bate com o pedido"
          + (" e o recebimento" if rec is not None else "") + f": R$ {br(total_nota - mais)}." if mais > 0.005 else
          "\nNada foi cobrado a mais.")
    return Resultado(r, [ab], problemas=prob)


# ============================================================================ 2. reajuste escondido
def _ler_notas(arqs: list[str]) -> tuple[list, list[str]]:
    ns = [leitura.nota(a) for a in arqs]
    return [n for n in ns if not n.erro], [f"{n.nome}: {n.erro}" for n in ns if n.erro]


def reajustes(v: dict) -> Resultado:
    import precos
    notas, erros = _ler_notas(v["arquivos"])
    comp, novos = precos.analisar(notas, v["limite"], v.get("guardar", True))
    ab = Aba("Mudanças de preço", ["Fornecedor", "Código", "Produto", "Preço anterior", "Em", "Nota anterior", "Preço novo",
                                   "Data", "Nota", "Variação", "Qtd", "Impacto (R$)", "Observação"], [], pct=(9,), inteiros=(10,))
    altas = [c for c in comp if c["pct"] * 100 >= v["limite"]]
    quedas = [c for c in comp if c["pct"] < -0.0005]
    for c in sorted(altas, key=lambda c: -c["impacto"]) + sorted(quedas, key=lambda c: c["pct"]):
        un = (c["unid_antes"] or "").lower() != (c["unidade"] or "").lower()
        ab.add([c["fornecedor"], c["codigo"], c["descricao"], c["antes"], c["data_antes"], c["doc_antes"], c["agora"],
                c["data"], c["doc"], c["pct"], c["qtd"], c["impacto"],
                f"Unidade mudou de {c['unid_antes']} para {c['unidade']}: confira" if un else ""],
               "aviso" if un else "erro" if c["pct"] > 0 else "ok")
    abas = [ab]
    if erros:
        abas.append(Aba("Não lidos", ["Arquivo e motivo"], [[e] for e in erros]))
    s = sum(c["impacto"] for c in altas)
    r = (f"{len(altas)} produto(s) subiram de preço, {len(quedas)} baixaram. Impacto das altas nestas notas: R$ {br(s)}.\n"
         f"{len(notas)} documento(s) lidos, {novos} preço(s) novos guardados no histórico, {len(comp)} comparados.")
    if not comp:
        r += "\nAinda não havia preço anterior para comparar: as próximas notas já serão comparadas com estas."
    return Resultado(r, abas, problemas=len(altas))


def ver_evolucao(pag) -> None:
    from tkinter import messagebox, simpledialog

    import precos
    p = simpledialog.askstring("Evolução de preço", "Código ou parte do nome do produto:", parent=pag)
    if not p:
        return
    regs = precos.evolucao(p)
    if not regs:
        messagebox.showinfo("Evolução de preço", f"Nenhum preço guardado para «{p}».")
        return
    ab = Aba("Preços", ["Data", "Fornecedor", "Código", "Produto", "Preço", "Nota"],
             [[dt.date.fromisoformat(r["data"]), r["nome"], r["codigo"], r["descricao"], r["preco"], r["doc"]] for r in regs])
    datas = sorted({r["data"] for r in regs})
    series = []
    for nome in sorted({r["nome"] for r in regs})[:6]:
        ult, vals = None, []
        for d in datas:
            ult = next((r["preco"] for r in reversed(regs) if r["data"] == d and r["nome"] == nome), ult)
            vals.append(ult or 0)
        series.append((nome[:30], vals))
    pag.mostrar(Resultado(f"{len(regs)} preço(s) de «{p}». Menor: R$ {br(min(r['preco'] for r in regs))}, "
                          f"maior: R$ {br(max(r['preco'] for r in regs))}.", [ab],
                          grafico=("linhas", [f"{d[8:]}/{d[5:7]}" for d in datas], series, f"Preço de {p}")))


# ============================================================================ 3. nota duplicada
def duplicadas(v: dict) -> Resultado:
    import historico
    notas = [leitura.nota(a, itens=False) for a in v["arquivos"]]
    marcas = []
    for a, n in zip(v["arquivos"], notas):
        cnpj = leitura.digitos(n.cnpj)
        num = leitura.digitos(n.numero).lstrip("0")
        linhas = []
        if a.lower().endswith(".pdf"):
            import fiscal
            try:
                linhas = [leitura.digitos(x) for x in fiscal.boletos_do_texto(leitura.texto(a))]
            except Exception:  # noqa: BLE001
                pass
        boleto = bool(linhas)
        marcas.append({"hash": historico.sha256(a), "chave": n.chave if len(n.chave) == 44 else "", "linhas": linhas,
                       "num": f"{cnpj or leitura.norm(n.emitente)}:{num}:{n.serie if n.chave else ''}"
                       if num and (cnpj or n.emitente) and not boleto else "",
                       "valor": f"{cnpj or leitura.norm(n.emitente)}:{n.total:.2f}" if n.total and (cnpj or n.emitente) else "",
                       "data": n.data.isoformat() if n.data else "", "nome": n.nome, "numero": n.numero,
                       "emitente": n.emitente, "total": n.total, "tipo": n.tipo, "boleto": boleto,
                       "caminho": os.path.abspath(a).lower()})
    base = guardados.ler("notas_vistas") if v.get("historico") else []
    ab = Aba("Repetidas", ["Documento", "Igual a", "Motivo", "Certeza", "Fornecedor", "Número", "Data", "Valor (R$)"], [])
    achados = 0
    em_risco = 0.0

    def comparar(a, b):
        if a["chave"] and a["chave"] == b["chave"]:
            return "Mesma chave de acesso", "Certa"
        if set(a["linhas"]) & set(b["linhas"]):
            return "Mesma linha digitável de boleto", "Certa"
        if a["hash"] and a["hash"] == b["hash"]:
            return "Arquivo idêntico", "Certa"
        if a["chave"] and b["chave"]:
            return None                      # chaves diferentes = notas diferentes, com certeza
        if a["boleto"] or b["boleto"]:
            return None                      # boleto da nota não é nota repetida
        if a["num"] and a["num"].rsplit(":", 1)[0] == b["num"].rsplit(":", 1)[0]:
            return "Mesmo fornecedor e mesmo número", "Muito provável"
        if a["valor"] and a["valor"] == b["valor"]:
            if a["data"] and b["data"]:
                dias = abs((dt.date.fromisoformat(a["data"]) - dt.date.fromisoformat(b["data"])).days)
                if dias <= v.get("dias", 10):
                    return f"Mesmo fornecedor e valor, com {dias} dia(s) de diferença", "Conferir"
        return None
    for i, m in enumerate(marcas):
        for outro, origem in [(x, "") for x in marcas[:i]] + [(x, " (conferida antes)") for x in base
                                                              if x["caminho"] != m["caminho"]]:
            # PDF e XML da mesma nota são o mesmo documento, não uma cobrança repetida
            par = {os.path.splitext(m["nome"])[1].lower(), os.path.splitext(outro["nome"])[1].lower()}
            r = comparar(m, outro)
            if not r:
                continue
            if par == {".pdf", ".xml"} and r[0].startswith("Mesma chave"):
                r = ("PDF e XML da mesma nota (normal)", "Informação")
            ab.add([m["nome"], outro["nome"] + origem, r[0], r[1], m["emitente"] or outro["emitente"], m["numero"],
                    dt.date.fromisoformat(m["data"]) if m["data"] else None, m["total"]],
                   {"Certa": "erro", "Muito provável": "erro", "Conferir": "aviso"}.get(r[1], "info"))
            if r[1] != "Informação":
                achados += 1
                if r[1] != "Conferir":
                    em_risco += m["total"] or 0
            break
    erros = [n for n in notas if n.erro]
    abas = [ab]
    if erros:
        abas.append(Aba("Não lidos", ["Arquivo", "Motivo"], [[n.nome, n.erro] for n in erros]))
    if v.get("guardar"):
        def f(lst):
            ja = {(x["hash"], x["caminho"]) for x in lst}
            lst.extend(m for m in marcas if (m["hash"], m["caminho"]) not in ja)
            del lst[:-20000]
        guardados.mudar("notas_vistas", f)
    r = (f"{len(notas)} documento(s) conferidos: {achados} possível(is) repetição(ões)."
         + (f" Valor em risco: R$ {br(em_risco)}." if em_risco else ""))
    if v.get("historico"):
        r += f"\nComparados também com {len(base)} documento(s) já conferidos antes."
    return Resultado(r, abas, problemas=achados)


# ============================================================================ 8. tabela nova × antiga
def tabelas_preco(v: dict) -> Resultado:
    import pedidos_conferencia as pc
    ant, nova = _itens(v["antiga"], "tabela antiga"), _itens(v["nova"], "tabela nova")
    uso: dict[str, float] = {}
    if v.get("consumo"):
        for l in leitura.tabela(v["consumo"], {"codigo": ["codigo", "cod", "referencia", "produto"],
                                               "qtd": ["quantidade", "qtd", "qtde", "consumo"]}, ("codigo", "qtd")):
            k = pc._chave_codigo(str(l["codigo"] or "").removesuffix(".0"))
            if k:
                uso[k] = uso.get(k, 0) + (leitura.num(l["qtd"]) or 0)
    ab = Aba("Comparação", ["Código", "Produto", "Preço antigo", "Preço novo", "Diferença", "Variação"]
             + (["Compra por mês", "Impacto por mês (R$)"] if uso else []) + ["Situação"], [], pct=(5,),
             inteiros=(6,) if uso else ())
    lin, sobe, desce, novos, saiu, imp, somas, sem_uso = [], 0, 0, 0, 0, 0.0, [], 0
    usados = set()
    for a, b in pc._parear(ant, nova):
        it = b or a
        k = pc._chave_codigo(it.codigo) if it.codigo else leitura.norm(it.descricao)
        pa, pb = (a.unit if a else None), (b.unit if b else None)
        q = uso.get(k)
        if q is not None:
            usados.add(k)
        dif = pct = i = None
        cor = None
        if a is None:
            sit, cor = "Produto novo", "info"
            novos += 1
        elif b is None:
            sit, cor = "Saiu da tabela", "aviso"
            saiu += 1
        elif pa is None or pb is None:
            sit, cor = "Sem preço para comparar", "aviso"
        else:
            dif, pct = pb - pa, (pb / pa - 1 if pa else None)
            i = round(dif * q, 2) if q is not None else None
            imp += i or 0
            if pct is not None:
                somas.append(pct)
            if dif > 0.0049:
                sit, cor = "Subiu", "erro"
                sobe += 1
            elif dif < -0.0049:
                sit, cor = "Baixou", "ok"
                desce += 1
            else:
                sit = "Igual"
        lin.append(([it.codigo, it.descricao, pa, pb, dif, pct] + ([q, i] if uso else []) + [sit], cor))
    for l, cor in sorted(lin, key=lambda x: (-(x[0][7] or 0) if uso else 0, -(x[0][5] if x[0][5] is not None else -9))):
        ab.add(l, cor)
    sem_uso = len([k for k in uso if k not in usados])
    media = sum(somas) / len(somas) if somas else 0
    r = (f"{sobe} produto(s) subiram, {desce} baixaram, {novos} novos, {saiu} saíram da tabela. "
         f"Reajuste médio: {br(media * 100, 1)}%.")
    if uso:
        base = sum((l[2] or 0) * (l[6] or 0) for l, _ in lin if l[2] is not None and l[3] is not None)
        r += (f"\nImpacto no mês, pelo que você compra: R$ {br(imp)}"
              + (f" ({br(imp / base * 100, 1)}% sobre R$ {br(base)})." if base else "."))
        if sem_uso:
            r += f"\n{sem_uso} código(s) da planilha de consumo não estão nas tabelas."
    maiores = sorted([(l, c) for l, c in lin if l[5]], key=lambda x: -abs(x[0][5]))[:10]
    gr = ("barras", [str(l[0] or l[1])[:14] for l, _ in maiores], [("Variação %", [round(l[5] * 100, 1) for l, _ in maiores])],
          "Maiores variações (%)") if maiores else None
    return Resultado(r, [ab], grafico=gr, problemas=sobe)


# ============================================================================ 18. cotações
def cotacoes(v: dict) -> Resultado:
    import pedidos_conferencia as pc
    if len(v["arquivos"]) < 2:
        raise ErroFuncao("Adicione os orçamentos de pelo menos dois fornecedores.")
    forn, listas = [], []
    for a in v["arquivos"]:
        n = leitura.nota(a)
        if n.erro:
            raise ErroFuncao(f"{n.nome}: {n.erro}")
        if not n.itens:
            raise ErroFuncao(f"Não encontrei itens em {n.nome}.")
        nome = (n.emitente or os.path.splitext(n.nome)[0])[:28]
        while nome in forn:
            nome += " (2)"
        forn.append(nome)
        listas.append(_somar(n.itens))
    if v.get("lista"):
        linhas = [{"ref": it, "q": it.qtd} for it in _somar(_itens(v["lista"], "pedido de cotação"))]
        fixa = True
    else:
        linhas, fixa = [{"ref": it, "q": it.qtd} for it in listas[0]], False
    for l in linhas:
        l["p"] = [None] * len(forn)
    extras = 0
    for j, itens in enumerate(listas):
        livres = list(itens)
        for a, b in pc._parear([l["ref"] for l in linhas], itens):
            if a is not None and b is not None:
                next(l for l in linhas if l["ref"] is a)["p"][j] = b
                livres = [x for x in livres if x is not b]
        # códigos próprios de cada fornecedor: casa pela descrição parecida
        import difflib
        for l in linhas:
            if l["p"][j] is None and livres:
                da = leitura.norm(l["ref"].descricao)
                nota_, b = max(((difflib.SequenceMatcher(None, da, leitura.norm(x.descricao)).ratio(), i)
                                for i, x in enumerate(livres)), default=(0, 0))
                if da and nota_ >= 0.82:
                    l["p"][j] = livres.pop(b)
        for x in livres:
            if fixa:
                extras += 1
            else:
                linhas.append({"ref": x, "q": x.qtd, "p": [x if k == j else None for k in range(len(forn))]})
    ab = Aba("Comparação", ["Código", "Produto", "Qtd", *[f"{f} (R$ unit.)" for f in forn], "Melhor preço", "Fornecedor",
                            "Economia × mais caro (R$)"], [], inteiros=(2,))
    tot, falta = [0.0] * len(forn), [0] * len(forn)
    split, caro, ganhou = 0.0, 0.0, [0] * len(forn)
    for l in linhas:
        q = l["q"] if l["q"] is not None else next((x.qtd for x in l["p"] if x and x.qtd), 1) or 1
        ps = [x.unit if x and x.unit else None for x in l["p"]]
        val = [p for p in ps if p is not None]
        for j, p in enumerate(ps):
            if p is None:
                falta[j] += 1
            else:
                tot[j] += p * q
        if not val:
            ab.add([l["ref"].codigo, l["ref"].descricao, q, *ps, None, "Ninguém cotou", None], "aviso")
            continue
        m = min(val)
        quem = [forn[j] for j, p in enumerate(ps) if p == m]
        ganhou[ps.index(m)] += 1
        split += m * q
        caro += max(val) * q
        ab.add([l["ref"].codigo, l["ref"].descricao, q, *ps, m, " ou ".join(quem), round((max(val) - m) * q, 2)],
               "aviso" if len(val) < len(forn) else None)
    ab.add(["", "TOTAL", None, *[round(t, 2) for t in tot], round(split, 2), "comprando cada item do mais barato",
            round(caro - split, 2)], "total")
    rk = Aba("Fornecedores", ["Fornecedor", "Total cotado (R$)", "Itens cotados", "Itens que faltam", "Itens com melhor preço"], [])
    completos = [j for j in range(len(forn)) if not falta[j]]
    melhor = min(completos, key=lambda j: tot[j]) if completos else None
    for j in sorted(range(len(forn)), key=lambda j: (falta[j] > 0, tot[j])):
        rk.add([forn[j], round(tot[j], 2), len(linhas) - falta[j], falta[j], ganhou[j]],
               "ok" if j == melhor else "aviso" if falta[j] else None)
    r = f"{len(forn)} fornecedor(es), {len(linhas)} item(ns)."
    if melhor is not None:
        r += (f" Comprando tudo de um só: {forn[melhor]}, por R$ {br(tot[melhor])}."
              f"\nComprando cada item de quem é mais barato: R$ {br(split)}"
              + (f" (economiza mais R$ {br(tot[melhor] - split)})." if tot[melhor] - split > 0.005 else " (dá no mesmo)."))
    else:
        r += " Nenhum fornecedor cotou todos os itens; compare item a item." + f"\nSoma dos melhores preços: R$ {br(split)}."
    if extras:
        r += f"\n{extras} item(ns) dos orçamentos não estão na sua lista e ficaram de fora."
    r += "\nCompare também frete, prazo de entrega e condição de pagamento, que não entram nesta conta."
    return Resultado(r, [ab, rk], grafico=("barras", [f[:16] for f in forn], [("Total cotado", [round(t, 2) for t in tot])],
                                           "Total por fornecedor (R$)"))


# ============================================================================ descrição das telas
F_TRES = Ferr("tres_vias", "Confere o que foi pedido, o que a nota cobra e o que realmente chegou, item por item, antes de "
              "liberar o pagamento.",
              ["Escolha o pedido de compra (PDF, Word ou Excel).", "Escolha a nota fiscal (o XML é o mais exato; PDF também serve).",
               "Se tiver, escolha a lista do que foi recebido no estoque (código e quantidade).",
               "Clique em Conferir e olhe as linhas vermelhas: são as que geram cobrança a mais."],
              "Conferir", [
                  C("arquivo", "pedido", "Pedido de compra:", "O que a empresa pediu ao fornecedor: códigos, quantidades e "
                    "preços combinados.", obrigatorio=True),
                  C("arquivo", "nota", "Nota fiscal:", "O que o fornecedor está cobrando. Use o XML quando tiver: a leitura é "
                    "exata.", obrigatorio=True),
                  C("arquivo", "recebimento", "Recebimento (opcional):", "Planilha ou PDF com o que chegou de verdade: basta ter "
                    "código (ou descrição) e quantidade."),
                  C("numero", "tolerancia", "Tolerância de preço (%):", "Diferença de preço aceita sem marcar erro. Com 1, um "
                    "preço até 1% maior passa.", 0, maximo=50, passo=0.5)],
              tres_vias, ["Verde: tudo igual. Amarelo: diferença que não aumenta o valor. Vermelho: cobrança a mais ou item que "
                          "não confere.", "Itens repetidos na nota (por lote, por exemplo) são somados antes de comparar."],
              "pedido_nota_recebimento", "Pedido × nota × recebimento")
F_REAJ = Ferr("reajustes", "Descobre produtos que subiram de preço sem aviso, comparando cada nota com a compra anterior do "
              "mesmo fornecedor.",
              ["Adicione as notas (XML ou PDF). Na primeira vez, inclua notas antigas para criar a base.",
               "Clique em Procurar reajustes.", "Veja o que subiu, quanto subiu e quanto isso pesou na nota."],
              "Procurar reajustes", [
                  C("arquivos", "arquivos", "Notas:", "Notas de compra. Pode misturar fornecedores e meses: o app separa pelo "
                    "CNPJ e pela data.", obrigatorio=True),
                  C("numero", "limite", "Avisar a partir de (%):", "Só entram como alta os aumentos iguais ou maiores que este.",
                    0.5, maximo=100, passo=0.5),
                  C("marcar", "guardar", "Guardar estes preços para comparar com as próximas notas", "Deixe marcado para o app "
                    "aprender os preços. Desmarque para só fazer um teste.", True)],
              reajustes, ["Cada aumento encontrado também aparece no sino de notificações do app.",
                          "Conferir a mesma nota duas vezes não duplica o histórico."],
              "reajustes_de_preco", "Reajuste de preços",
              acoes=[("Ver evolução de um produto…", ver_evolucao, "Digite um código ou nome e veja o gráfico do preço ao longo "
                      "do tempo, por fornecedor.")])
F_DUP = Ferr("duplicadas", "Encontra notas e boletos que chegaram duas vezes, para não pagar em dobro.",
             ["Adicione as notas e os boletos (use «Uma pasta…» para pegar todos de uma vez).", "Clique em Procurar repetidas.",
              "Confira as linhas vermelhas antes de pagar."], "Procurar repetidas", [
                 C("arquivos", "arquivos", "Notas e boletos:", "Os documentos a conferir, em PDF ou XML.", obrigatorio=True),
                 C("numero", "dias", "Mesmo valor em até (dias):", "Quando dois documentos do mesmo fornecedor têm o mesmo valor, "
                   "só avisa se as datas estiverem a até tantos dias uma da outra.", 10, maximo=365),
                 C("marcar", "historico", "Comparar também com os documentos conferidos antes", "Procura repetição com tudo que já "
                   "passou por aqui, mesmo em outro mês.", True),
                 C("marcar", "guardar", "Guardar estes documentos para as próximas conferências", "Guarda número, valor e fornecedor "
                   "(não guarda o arquivo).", True)],
             duplicadas, ["«Certa»: mesma chave, mesmo código de boleto ou arquivo idêntico. «Conferir»: só o valor e o fornecedor "
                          "coincidem; pode ser uma mensalidade normal.",
                          "O PDF e o XML da mesma nota não contam como repetição."], "notas_repetidas", "Nota duplicada")
F_TAB = Ferr("tabelas_preco", "Compara a tabela de preços antiga com a nova: o que subiu, quanto subiu e quanto isso pesa no seu "
             "mês.", ["Escolha a tabela antiga e a nova (PDF, Excel, CSV ou Word).",
                      "Se quiser saber o impacto em reais, escolha uma planilha com código e quantidade comprada por mês.",
                      "Clique em Comparar tabelas."], "Comparar tabelas", [
                 C("arquivo", "antiga", "Tabela antiga:", "A tabela de preços que valia até agora.", obrigatorio=True),
                 C("arquivo", "nova", "Tabela nova:", "A tabela que o fornecedor acabou de enviar.", obrigatorio=True),
                 C("arquivo", "consumo", "Consumo por mês (opcional):", "Planilha com duas colunas: código e quantidade. Serve para "
                   "calcular o impacto em reais e mostrar primeiro o que mais pesa.", tipos=F.T_PLAN)],
             tabelas_preco, ["Com o consumo informado, a lista fica em ordem de impacto, o que ajuda a negociar."],
             "tabela_nova_x_antiga", "Tabela de preços nova × antiga")
F_COT = Ferr("cotacoes", "Coloca os orçamentos de vários fornecedores lado a lado e mostra quem é mais barato em cada item e no "
             "total.", ["Adicione um arquivo de orçamento por fornecedor.",
                        "Se tiver a sua lista de itens e quantidades, escolha em «Sua lista»: ela manda na comparação.",
                        "Clique em Comparar orçamentos."], "Comparar orçamentos", [
                 C("arquivos", "arquivos", "Orçamentos:", "Um arquivo por fornecedor, em PDF, Word, Excel ou XML.", obrigatorio=True),
                 C("arquivo", "lista", "Sua lista (opcional):", "O que você pediu para cotar, com quantidades. Sem ela, o app usa os "
                   "itens dos próprios orçamentos.")],
             cotacoes, ["Produtos com códigos diferentes em cada fornecedor são casados pela descrição parecida: confira os nomes "
                        "antes de decidir.", "Amarelo: algum fornecedor não cotou o item."], "comparacao_de_orcamentos",
             "Comparação de orçamentos")

tela_tres, tela_reaj, tela_dup, tela_tab, tela_cot = map(F.tela, (F_TRES, F_REAJ, F_DUP, F_TAB, F_COT))
FERRS = [F_TRES, F_REAJ, F_DUP, F_TAB, F_COT]
AJUDA = F.ajuda(FERRS)
