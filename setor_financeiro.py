"""Financeiro: cartão corporativo × comprovantes, fluxo de caixa previsto, centro de custo, recibo e pacote do contador."""
from __future__ import annotations

import datetime as dt
import os
import re
import zipfile

import ferramenta_simples as F
import leitura
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado, br

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def mes_de(t: str, rot: str = "Mês") -> tuple[dt.date, dt.date]:
    """«12/2026» → (primeiro dia, último dia)"""
    import calendar
    m = re.fullmatch(r"\s*(\d{1,2})\s*[/-]\s*(\d{4})\s*", t or "")
    if not m or not 1 <= int(m.group(1)) <= 12:
        raise ErroFuncao(f"Escreva o {rot.lower()} no formato mês/ano, por exemplo 12/2026.")
    me, an = int(m.group(1)), int(m.group(2))
    return dt.date(an, me, 1), dt.date(an, me, calendar.monthrange(an, me)[1])


def mes_passado() -> str:
    d = dt.date.today().replace(day=1) - dt.timedelta(days=1)
    return d.strftime("%m/%Y")


# ============================================================================ 19. cartão corporativo
def _comprovante(a: str) -> dict:
    """Valor, data e nome do comprovante: XML, PDF, foto (OCR) ou cupom com QR."""
    nome = os.path.basename(a)
    if a.lower().endswith((".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp")):
        import ocr
        try:
            txt = ocr.texto_de_imagem(a)
        except ocr.OcrIndisponivel as e:
            return {"nome": nome, "valor": None, "valores": [], "data": None, "quem": "", "erro": str(e)}
    elif a.lower().endswith(".xml"):
        n = leitura.nota(a, itens=False)
        return {"nome": nome, "valor": n.total, "valores": [n.total] if n.total else [], "data": n.data, "quem": n.emitente,
                "erro": n.erro}
    else:
        import dados
        txt = leitura.texto(dados.texto_pdf(a)) if not a.lower().endswith(".pdf") else leitura.texto(a)
    vals = [leitura.num(x) for x in re.findall(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2})(?![\d,])", txt)]
    m = re.search(r"(?:valor\s+(?:total|pago|a\s+pagar)|total(?:\s+a\s+pagar|\s+r\$)?|valor)\D{0,25}?(\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2})",
                  txt, re.I)
    md = re.search(r"\b(\d{2}/\d{2}/(?:\d{4}|\d{2}))\b", txt)
    linhas = [l.strip() for l in txt.splitlines() if re.search(r"[A-Za-zÀ-ú]{4}", l)]
    v = leitura.num(m.group(1)) if m else (max(vals) if vals else None)
    return {"nome": nome, "valor": v, "valores": sorted({x for x in vals if x}), "data": leitura._data(md.group(1)) if md else None,
            "quem": linhas[0][:50] if linhas else "", "erro": "" if v else "Não achei o valor"}


def cartao(v: dict) -> Resultado:
    import difflib

    import conciliacao
    lan = [l for l in conciliacao.ler_extrato(v["fatura"]) if abs(l.valor) > 0.004]
    if not lan:
        raise ErroFuncao("Não encontrei lançamentos na fatura. Se puder, baixe a fatura em Excel, CSV ou OFX no site do banco.")
    positivos = sum(1 for l in lan if l.valor > 0)
    sinal = 1 if positivos >= len(lan) / 2 else -1           # em fatura, compra pode vir positiva ou negativa
    comp = [_comprovante(a) for a in v["comprovantes"]]
    janela = int(v["dias"])
    livres = set(range(len(comp)))
    casados: dict[int, tuple[int, str]] = {}

    def quem(a, b):
        return difflib.SequenceMatcher(None, leitura.norm(a), leitura.norm(b)).ratio()
    for passo in ("total", "qualquer"):
        cand = []
        for i, l in enumerate(lan):
            if i in casados or l.valor * sinal < 0:
                continue
            alvo = abs(l.valor)
            for j in livres:
                c = comp[j]
                bate = c["valor"] is not None and abs(c["valor"] - alvo) < 0.006 if passo == "total" else any(
                    abs(x - alvo) < 0.006 for x in c["valores"])
                if not bate:
                    continue
                d = abs((l.data - c["data"]).days) if l.data and c["data"] else None
                if d is not None and d > janela:
                    continue
                cand.append((d if d is not None else janela, -quem(l.descricao, c["quem"] + " " + c["nome"]), i, j))
        for d, _, i, j in sorted(cand):
            if i not in casados and j in livres:
                casados[i] = (j, passo)
                livres.discard(j)
    ab = Aba("Fatura", ["Data", "Lançamento", "Valor (R$)", "Comprovante", "Situação"], [])
    sem = dupl = 0.0
    nsem = 0
    vistos: dict = {}
    for i, l in enumerate(lan):
        val = l.valor * sinal
        if val < 0:
            ab.add([l.data, l.descricao, val, "", "Pagamento ou estorno"], "info")
            continue
        k = (l.data, round(val, 2), leitura.norm(l.descricao))
        rep = k in vistos
        vistos[k] = True
        if i in casados:
            j, passo = casados[i]
            sit, cor = ("OK", "ok") if passo == "total" else ("Valor aparece no comprovante, mas não como total: confira", "aviso")
            nome = comp[j]["nome"]
        else:
            sit, cor, nome = "SEM comprovante", "erro", ""
            sem += val
            nsem += 1
        if rep:
            sit += " • Lançamento repetido (mesmo dia, valor e local)"
            cor = "erro"
            dupl += val
        ab.add([l.data, l.descricao, val, nome, sit], cor)
    ab2 = Aba("Comprovantes sobrando", ["Comprovante", "Data", "Valor (R$)", "De quem", "Observação"], [])
    for j in sorted(livres):
        c = comp[j]
        ab2.add([c["nome"], c["data"], c["valor"], c["quem"], c["erro"] or "Não está nesta fatura"], "aviso")
    tot = sum(l.valor * sinal for l in lan if l.valor * sinal > 0)
    r = (f"{len(lan)} lançamento(s), compras de R$ {br(tot)}. {len(casados)} com comprovante, {nsem} sem (R$ {br(sem)}).")
    if dupl:
        r += f"\nPossível cobrança repetida: R$ {br(dupl)}."
    if livres:
        r += f"\n{len(livres)} comprovante(s) não correspondem a nenhum lançamento."
    return Resultado(r, [ab, ab2], problemas=nsem)


# ============================================================================ fluxo de caixa previsto
def fluxo(v: dict) -> Resultado:
    import vencimentos as V
    saldo = F.numero(v["saldo"] or 0, "Saldo de hoje")
    hoje, n = dt.date.today(), int(v["dias"])
    fim = hoje + dt.timedelta(days=n)
    contas = []
    for x in V.listar():
        if x["pago"] or x["tipo"] == "lembrete":
            continue
        d = V._data(x["data"])
        while d <= fim:
            contas.append((max(d, hoje), x, d < hoje))
            if not v.get("repetir") or not x["repetir"]:
                break
            d = V.proxima_data(dict(x, data=d.isoformat()))
    if not contas:
        raise ErroFuncao("Não há contas em aberto na agenda de vencimentos. Cadastre ou importe os boletos e notas primeiro.")
    passo = {"Dia": 1, "Semana": 7}.get(v["por"], 0)
    per, ini = [], hoje
    while ini <= fim:
        prox = ini + dt.timedelta(days=passo) if passo else V.somar_meses(ini.replace(day=1), 1)
        per.append((ini, min(prox - dt.timedelta(days=1), fim)))
        ini = prox
    ab = Aba("Previsão", ["Período", "Entradas (R$)", "Saídas (R$)", "Resultado (R$)", "Saldo no fim (R$)", "Situação"], [])
    s, minimo, quando, negativo = saldo, saldo, hoje, None
    cats, serie = [], []
    for a, b in per:
        e = sum(x["valor"] for d, x, _ in contas if a <= d <= b and x["tipo"] == "receber")
        p = sum(x["valor"] for d, x, _ in contas if a <= d <= b and x["tipo"] == "pagar")
        s = round(s + e - p, 2)
        if s < minimo:
            minimo, quando = s, b
        if s < 0 and negativo is None:
            negativo = b
        rot = a.strftime("%d/%m") if a == b else f"{a:%d/%m} a {b:%d/%m}"
        cats.append(a.strftime("%d/%m"))
        serie.append(s)
        ab.add([rot, e, p, round(e - p, 2), s, "FALTA DINHEIRO" if s < 0 else "Abaixo da reserva" if s < F.numero(v["reserva"] or 0)
                else "OK"], "erro" if s < 0 else "aviso" if s < F.numero(v["reserva"] or 0) else None)
    det = Aba("Contas consideradas", ["Data", "Tipo", "Descrição", "Valor (R$)", "Observação"], [[
        d, V.TIPOS[x["tipo"]], x["descricao"], x["valor"], "Vencida: contada hoje" if atras else ""]
        for d, x, atras in sorted(contas, key=lambda t: (t[0], t[1]["descricao"]))])
    r = f"Saldo hoje R$ {br(saldo)} → em {n} dias R$ {br(s)}. Ponto mais baixo: R$ {br(minimo)} em {quando:%d/%m/%Y}."
    r += (f"\nATENÇÃO: com as contas cadastradas, falta dinheiro a partir de {negativo:%d/%m/%Y}." if negativo else
          "\nO saldo não fica negativo com as contas cadastradas.")
    pulo = max(len(cats) // 12, 1)
    return Resultado(r, [ab, det], grafico=("linhas", cats[::pulo], [("Saldo", serie[::pulo])], "Saldo previsto (R$)"),
                     problemas=int(bool(negativo)))


# ============================================================================ 20. centro de custo
def centros(v: dict) -> Resultado:
    de, _ = mes_de(v["de"], "Mês inicial")
    _, ate = mes_de(v["ate"], "Mês final")
    if ate < de:
        raise ErroFuncao("O mês final vem antes do inicial.")
    linhas = []
    if v.get("planilha"):
        for l in leitura.tabela(v["planilha"], {"data": ["data", "vencimento", "emissao"], "valor": ["valor", "total"],
                                                "centro": ["centro de custo", "centro", "departamento", "setor"],
                                                "categoria": ["categoria", "conta", "tipo"], "descricao": ["descricao", "historico",
                                                                                                          "fornecedor"]},
                                ("data", "valor", "centro")):
            d, x = leitura._data(l["data"]), leitura.num(l["valor"])
            if d and x:
                linhas.append((d, abs(x), str(l["centro"] or "").strip(), str(l.get("categoria") or "").strip(),
                               str(l.get("descricao") or "")))
    else:
        import vencimentos as V
        linhas = [(V._data(x["data"]), x["valor"], x["centro"], x["categoria"], x["descricao"]) for x in V.listar()
                  if x["tipo"] == "pagar"]
    linhas = [l for l in linhas if de <= l[0] <= ate]
    if not linhas:
        raise ErroFuncao("Nenhuma despesa nesse período. Use a planilha ou cadastre as contas na agenda de vencimentos com o campo "
                         "«Centro de custo».")
    orc = {}
    if v.get("orcamento"):
        for l in leitura.tabela(v["orcamento"], {"centro": ["centro de custo", "centro", "departamento", "setor"],
                                                 "valor": ["orcamento", "orcado", "limite", "valor", "meta"]}, ("centro", "valor")):
            orc[leitura.norm(l["centro"])] = leitura.num(l["valor"]) or 0
    nm = (ate.year - de.year) * 12 + ate.month - de.month + 1
    ms = [(de.year * 12 + de.month - 1 + i) for i in range(nm)]
    rot = [f"{k % 12 + 1:02d}/{k // 12}" for k in ms]
    tab: dict[str, dict] = {}
    for d, x, c, cat, _ in linhas:
        c = c or "(sem centro de custo)"
        k = next((e for e in tab if leitura.norm(e) == leitura.norm(c)), c)       # «TI» e «ti» são o mesmo
        t = tab.setdefault(k, {"m": [0.0] * nm, "cat": {}})
        t["m"][d.year * 12 + d.month - 1 - ms[0]] += x
        t["cat"][cat or "(sem categoria)"] = t["cat"].get(cat or "(sem categoria)", 0) + x
    total = sum(sum(t["m"]) for t in tab.values())
    cols = ["Centro de custo", *rot, "Total (R$)", "Parte"] + (["Orçamento no período (R$)", "Usado", "Situação"] if orc else [])
    ab = Aba("Por centro de custo", cols, [], pct=(nm + 2, nm + 4))
    estouro = 0
    ordem = sorted(tab.items(), key=lambda t: -sum(t[1]["m"]))
    for c, t in ordem:
        s = sum(t["m"])
        l = [c, *[round(x, 2) for x in t["m"]], round(s, 2), s / total]
        cor = "aviso" if c.startswith("(sem") else None
        if orc:
            o = orc.get(leitura.norm(c))
            o = o * nm if o else None
            uso = s / o if o else None
            sit = "Sem orçamento definido" if not o else "ESTOUROU" if uso > 1.0001 else "Perto do limite" if uso > .9 else "OK"
            cor = "erro" if sit == "ESTOUROU" else "aviso" if sit != "OK" else "ok"
            estouro += sit == "ESTOUROU"
            l += [o, uso, sit]
        ab.add(l, cor)
    ab.add(["TOTAL", *[round(sum(t["m"][i] for t in tab.values()), 2) for i in range(nm)], round(total, 2), 1.0]
           + ([None, None, ""] if orc else []), "total")
    det = Aba("Por categoria", ["Centro de custo", "Categoria", "Valor (R$)"],
              [[c, k, round(x, 2)] for c, t in ordem for k, x in sorted(t["cat"].items(), key=lambda i: -i[1])])
    maior = ordem[0]
    r = (f"R$ {br(total)} em {len(tab)} centro(s) de custo, de {rot[0]} a {rot[-1]}. Maior gasto: {maior[0]} "
         f"({br(sum(maior[1]['m']) / total * 100, 1)}%).")
    if orc:
        r += f"\n{estouro} centro(s) passaram do orçamento." if estouro else "\nNenhum centro passou do orçamento."
    if any(c.startswith("(sem") for c in tab):
        r += "\nHá despesas sem centro de custo: preencha para o painel ficar completo."
    if nm > 1:
        g = ("colunas", rot, [(c[:22], t["m"]) for c, t in ordem[:6]], "Gasto por mês e centro de custo (R$)")
    else:
        g = ("barras", [c[:20] for c, _ in ordem[:10]], [("Gasto", [sum(t["m"]) for _, t in ordem[:10]])],
             f"Gasto por centro de custo em {rot[0]} (R$)")
    return Resultado(r, [ab, det], grafico=g, problemas=estouro)


# ============================================================================ recibo
def recibo(v: dict) -> Resultado:
    import dados
    import dois_arquivos
    import extenso
    val = F.numero(v["valor"], "Valor")
    if val <= 0:
        raise ErroFuncao("O valor do recibo precisa ser maior que zero.")
    d = F.data(v["data"] or dt.date.today(), "Data")
    for k, rot in (("doc_de", "CPF/CNPJ de quem pagou"), ("doc_para", "CPF/CNPJ de quem recebeu")):
        n = leitura.digitos(v[k])
        if v[k] and not (dados.cpf_valido(v[k]) if len(n) == 11 else dados.cnpj_valido(v[k])):
            raise ErroFuncao(f"{rot} inválido: {v[k]}")

    def doc(t):
        n = leitura.digitos(t)
        return "" if not t else f", CPF {dados.formatar_cpf(n)}" if len(n) == 11 else f", CNPJ {dados.formatar_cnpj(n)}"
    import html
    e = html.escape
    corpo = (f"Recebi(emos) de <b>{e(v['de'])}</b>{doc(v['doc_de'])}, a importância de <b>R$ {br(val)}</b> "
             f"({e(extenso.reais(val))}), referente a {e(v['referente'])}.")
    via = (f"<table style='width:100%'><tr><td><h1>RECIBO</h1></td><td style='text-align:right'><p class='n'>"
           f"{'Nº ' + e(v['numero']) + ' &nbsp; ' if v['numero'] else ''}<b>R$ {br(val)}</b></p></td></tr></table>"
           f"<p>{corpo}</p><p>Para clareza, firmo(amos) o presente recibo, dando plena quitação do valor recebido.</p>"
           f"<p class='d'>{e(v['cidade'] + ', ' if v['cidade'] else '')}{d.day} de {MESES[d.month - 1]} de {d.year}.</p>"
           f"<p class='a'>______________________________________________<br/><b>{e(v['para'])}</b><br/>{doc(v['doc_para']).lstrip(', ')}</p>")
    css = ("* {font-family: sans-serif; font-size: 11px;} h1 {font-size: 20px; margin:0;} .n {font-size: 15px; margin:0;} "
           "p {line-height: 1.6; text-align: justify;} .d {text-align: right;} .a {text-align: center; margin-top: 26px;} "
           "b {font-size: inherit;}")
    destino = v["saida"] if v.get("saida") else None
    if not destino:
        raise ErroFuncao("Escolha a pasta onde salvar o recibo.")
    nome = re.sub(r'[<>:"/\\|?*]+', " ", f"Recibo {v['numero']} {v['de']} {d:%Y-%m-%d}").replace("  ", " ").strip()[:110] + ".pdf"

    def gravar(x):
        import pymupdf
        doc_ = pymupdf.open()
        pg = doc_.new_page(width=595, height=842)
        vias = 2 if v.get("duas") else 1
        for i in range(vias):
            r = pymupdf.Rect(50, 45 + i * 400, 545, 415 + i * 400)
            sobra, _ = pg.insert_htmlbox(r, via, css=css)
            if sobra < 0:
                raise ErroFuncao("O texto ficou grande demais para o recibo. Encurte o campo «Referente a».")
            if vias == 2 and i == 0:
                pg.draw_line((40, 422), (555, 422), color=(.6, .6, .6), dashes="[4 4]")
        doc_.save(x, garbage=3, deflate=True)
        return ""
    real, _ = dois_arquivos.gravar(gravar, os.path.join(destino, nome))
    return Resultado(f"Recibo de R$ {br(val)} criado: {nome}", [Aba("Recibo", ["Campo", "Valor"], [
        ["Recebido de", v["de"]], ["Valor", val], ["Por extenso", extenso.reais(val)], ["Referente a", v["referente"]],
        ["Quem recebeu", v["para"]], ["Data", d]])], [real])


# ============================================================================ 22. pacote do contador
TIPOS_PACOTE = [("1 Notas recebidas e emitidas (XML)", ("NF-e",)), ("2 Transporte (CT-e)", ("CT-e",)), ("3 Notas de serviço", ("NFS-e",)),
                ("4 Boletos e comprovantes", ("Boleto", "Comprovante")), ("5 Extratos bancários", ("Extrato",)),
                ("6 Guias de imposto", ("Guia",)), ("7 Outros documentos", ("Outro",))]


def classificar(a: str) -> tuple[str, dt.date | None, leitura.Nota | None]:
    ext = os.path.splitext(a)[1].lower()
    nome = leitura.norm(os.path.basename(a))
    if ext == ".xml":
        n = leitura.nota(a, itens=False)
        return ("Outro" if n.erro else n.tipo), n.data, n
    if ext == ".ofx" or "extrato" in nome:
        import conciliacao
        try:
            ds = [l.data for l in conciliacao.ler_extrato(a) if l.data]
            return "Extrato", max(ds) if ds else None, None
        except Exception:  # noqa: BLE001
            return "Extrato", None, None
    if ext == ".pdf":
        try:
            t = leitura.texto(a)
        except Exception:  # noqa: BLE001
            return "Outro", None, None
        p = leitura.norm(t)
        m = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", t)
        d = leitura._data(m.group(1)) if m else None
        import fiscal
        if any(k in p for k in ("darf", "gnre", "simples nacional", "arrecadacao de receitas", "guia da previdencia", "guia do fgts")):
            return "Guia", d, None
        if "extrato" in p[:400]:
            return "Extrato", d, None
        if fiscal.boletos_do_texto(t):
            b = fiscal.analisar_linha(fiscal.boletos_do_texto(t)[0])
            return "Boleto", b.vencimento or d, None
        if any(k in p for k in ("comprovante", "pagamento efetuado", "pix enviado", "transferencia realizada")):
            return "Comprovante", d, None
        if any(k in p for k in ("danfe", "nota fiscal", "nfs e")):
            n = leitura.nota(a, itens=False)
            return ("NFS-e" if "servico" in p[:600] else "NF-e"), n.data or d, n
        return "Outro", d, None
    return "Outro", None, None


def pacote(v: dict) -> Resultado:
    import dois_arquivos
    import fiscal
    ini, fim = mes_de(v["mes"])
    arqs = [os.path.join(r, n) for r, _, ns in os.walk(v["pasta"]) for n in sorted(ns)
            if not n.startswith("~$") and n.lower().endswith((".xml", ".pdf", ".ofx", ".csv", ".xlsx"))
            and not n.lower().startswith("pacote_contador")]
    if not arqs:
        raise ErroFuncao("A pasta não tem XML, PDF, OFX, CSV nem Excel.")
    ab = Aba("Incluídos", ["Pasta no pacote", "Arquivo", "Tipo", "Número", "Data", "Emitente", "Valor (R$)", "Conferência"], [])
    fora = Aba("Fora do pacote", ["Arquivo", "Tipo", "Data", "Motivo"], [])
    itens, nums, erros, total = [], {}, 0, 0.0
    vistos = {}
    import historico
    for a in arqs:
        tipo, d, n = classificar(a)
        if d is None and not v.get("sem_data"):
            fora.add([os.path.relpath(a, v["pasta"]), tipo, None, "Não achei a data"], "aviso")
            continue
        if d and not ini <= d <= fim:
            fora.add([os.path.relpath(a, v["pasta"]), tipo, d, "Outro mês"])
            continue
        h = historico.sha256(a)
        if h in vistos:
            fora.add([os.path.relpath(a, v["pasta"]), tipo, d, f"Cópia idêntica de {vistos[h]}"])
            continue
        vistos[h] = os.path.basename(a)
        pasta = next(p for p, ts in TIPOS_PACOTE if tipo in ts)
        conf, cor = "", None
        if a.lower().endswith(".xml") and n and not n.erro:
            try:
                ach = (fiscal.conferir_nfe(a)[0] if tipo == "NF-e" else fiscal.conferir_cte(a) if tipo == "CT-e" else
                       fiscal.conferir_nfse(a))
                ruins = [x for x in ach if x.gravidade == "erro"]
                conf, cor = (f"{len(ruins)} erro(s): {ruins[0].descricao}", "erro") if ruins else ("OK", "ok")
                erros += bool(ruins)
            except Exception as e:  # noqa: BLE001
                conf, cor = str(e).splitlines()[0], "aviso"
            total += n.total or 0
            if tipo == "NF-e" and n.numero.isdigit():
                nums.setdefault((n.cnpj, n.emitente, n.serie), set()).add(int(n.numero))
        itens.append((a, pasta))
        ab.add([pasta, os.path.basename(a), tipo, n.numero if n else "", d, n.emitente if n else "", n.total if n else None, conf], cor)
    if not itens:
        raise ErroFuncao(f"Nenhum documento de {v['mes']} nessa pasta. Confira o mês ou marque «Incluir documentos sem data».")
    abas = [ab, fora]
    meu = leitura.digitos(v.get("cnpj"))
    buracos = []
    for (cnpj, emi, serie), s in nums.items():
        if meu and leitura.digitos(cnpj)[:8] == meu[:8]:
            falta = [k for k in range(min(s), max(s)) if k not in s][:60]
            buracos += [[emi, serie, k] for k in falta]
    if buracos:
        abas.append(Aba("Números que faltam", ["Emitente", "Série", "Número da nota"], buracos, ["aviso"] * len(buracos)))
    r = (f"{len(itens)} documento(s) de {v['mes']} no pacote; {len(fora.linhas)} ficaram de fora. "
         f"Soma das notas em XML: R$ {br(total)}.")
    if erros:
        r += f"\n{erros} nota(s) com erro de cálculo ou chave: avise o contador."
    if buracos:
        r += f"\n{len(buracos)} número(s) pulados nas notas da sua empresa (canceladas, inutilizadas ou XML faltando)."
    res = Resultado(r, abas, problemas=erros)
    destino = os.path.join(v["saida"] or v["pasta"], f"pacote_contador_{ini:%Y-%m}.zip")

    def gravar(x):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(x, "w", zipfile.ZIP_DEFLATED) as z:
            F.para_excel(res, os.path.join(tmp, "i.xlsx"), f"Documentos de {v['mes']}")
            z.write(os.path.join(tmp, "i.xlsx"), "0 LEIA PRIMEIRO - lista de documentos.xlsx")
            usados = set()
            for a, p in itens:
                base, e = os.path.splitext(os.path.basename(a))
                nome, k = f"{p}/{base}{e}", 2
                while nome.lower() in usados:
                    nome, k = f"{p}/{base} ({k}){e}", k + 1
                usados.add(nome.lower())
                z.write(a, nome)
        return ""
    real, _ = dois_arquivos.gravar(gravar, destino)
    res.arquivos = [real]
    res.resumo += f"\nArquivo: {os.path.basename(real)}"
    return res


# ============================================================================ descrição das telas
T_FAT = [("Fatura (Excel, CSV, OFX ou PDF)", "*.xlsx *.csv *.ofx *.pdf")]
T_COMP = [("Comprovantes", "*.pdf *.xml *.jpg *.jpeg *.png *.tif *.tiff *.webp *.bmp")]
F_CAR = Ferr("cartao", "Cruza a fatura do cartão da empresa com as notas e cupons: mostra o que está sem comprovante e o que foi "
             "cobrado duas vezes.", ["Escolha a fatura (Excel, CSV ou OFX são mais exatos que PDF).",
                                     "Adicione os comprovantes: PDFs, XMLs e fotos de cupons.", "Clique em Cruzar."], "Cruzar", [
                 C("arquivo", "fatura", "Fatura do cartão:", "O arquivo baixado no site do banco.", tipos=T_FAT, obrigatorio=True),
                 C("arquivos", "comprovantes", "Comprovantes:", "Notas, cupons e fotos. Foto é lida com OCR: quanto mais nítida, "
                   "melhor.", tipos=T_COMP, obrigatorio=True),
                 C("numero", "dias", "Diferença de datas aceita (dias):", "A compra às vezes cai na fatura dias depois.", 5, maximo=60)],
             cartao, ["O cruzamento é pelo valor; a data e o nome desempatam.", "Compra parcelada aparece na fatura com o valor da "
                      "parcela, diferente da nota: confira à mão."], "cartao_x_comprovantes", "Cartão × comprovantes")
F_FLU = Ferr("fluxo_previsto", "Mostra como vai ficar o dinheiro da empresa nos próximos dias, com base nas contas da agenda de "
             "vencimentos, e avisa se vai faltar.", ["Cadastre as contas a pagar e a receber na «Agenda de vencimentos».",
                                                   "Digite o saldo de hoje.", "Clique em Calcular previsão."], "Calcular previsão", [
                 C("texto", "saldo", "Saldo de hoje (R$):", "Soma do que há em caixa e no banco. Pode ser negativo.", "0,00",
                   largura=14),
                 C("numero", "dias", "Próximos (dias):", "Até onde olhar.", 60, minimo=7, maximo=730),
                 C("escolha", "por", "Mostrar por:", "Um resultado por dia, semana ou mês.", "Semana", opcoes=["Dia", "Semana", "Mês"],
                   largura=9),
                 C("texto", "reserva", "Reserva mínima (R$):", "Avisa em amarelo quando o saldo ficar abaixo deste valor.", "0,00",
                   largura=14),
                 C("marcar", "repetir", "Contar também as próximas repetições (aluguel, internet…)", "Contas que se repetem entram em "
                   "todos os meses do período.", True)],
             fluxo, ["A previsão é tão boa quanto a agenda: conta que não está lá não aparece aqui."], "fluxo_previsto")
F_CEN = Ferr("centro_custo", "Painel de quanto cada setor gastou, mês a mês, com comparação com o orçamento.",
             ["Escolha o período.", "Use a agenda de vencimentos (com o campo «Centro de custo») ou escolha uma planilha de despesas.",
              "Clique em Montar painel."], "Montar painel", [
                 C("texto", "de", "De (mês/ano):", "Primeiro mês do painel.", mes_passado(), largura=9),
                 C("texto", "ate", "Até (mês/ano):", "Último mês do painel.", dt.date.today().strftime("%m/%Y"), largura=9),
                 C("arquivo", "planilha", "Planilha de despesas (opcional):", "Colunas: data, valor, centro de custo e, se quiser, "
                   "categoria e descrição. Sem ela, o app usa a agenda de vencimentos.", tipos=F.T_PLAN),
                 C("arquivo", "orcamento", "Orçamento por mês (opcional):", "Duas colunas: centro de custo e valor mensal. Mostra quem "
                   "estourou.", tipos=F.T_PLAN)],
             centros, ["A aba Gráfico mostra a comparação entre os setores."], "centro_de_custo")
F_REC = Ferr("recibo", "Cria um recibo em PDF com o valor escrito por extenso, pronto para assinar.",
             ["Preencha quem pagou, quem recebeu, o valor e o motivo.", "Escolha a pasta e clique em Criar recibo.",
              "Imprima ou assine pelo app em «Assinar PDF»."], "Criar recibo", [
                 C("texto", "de", "Recebido de:", "Nome de quem pagou.", largura=46, obrigatorio=True),
                 C("texto", "doc_de", "CPF/CNPJ de quem pagou:", "Opcional. O app confere se o número é válido.", largura=20),
                 C("texto", "valor", "Valor (R$):", "Ex.: 1.250,00. O extenso é escrito sozinho.", largura=14, obrigatorio=True),
                 C("texto", "numero", "Número:", "Número do recibo, se você controla.", largura=8),
                 C("texto", "referente", "Referente a:", "O que foi pago. Ex.: aluguel de dezembro de 2026.", largura=70,
                   obrigatorio=True),
                 C("texto", "para", "Quem recebeu:", "Nome de quem assina o recibo.", largura=46, obrigatorio=True),
                 C("texto", "doc_para", "CPF/CNPJ de quem recebeu:", "Opcional. O app confere se o número é válido.", largura=20),
                 C("texto", "cidade", "Cidade:", "Aparece antes da data.", largura=20),
                 C("texto", "data", "Data:", "Dia/mês/ano. Vazio usa a data de hoje.", largura=11),
                 C("marcar", "duas", "Duas vias na mesma folha", "Uma para quem pagou e outra para guardar.", True),
                 C("pasta", "saida", "Salvar na pasta:", "Onde o PDF será gravado.", obrigatorio=True)], recibo, [], "recibo", "Recibo")
F_PAC = Ferr("pacote_contador", "Junta tudo do mês para o contador num arquivo só: separa notas, boletos, extratos e guias em pastas, "
             "confere as notas e faz a lista.", ["Escolha a pasta onde ficam os documentos (as subpastas entram também).",
                                                 "Escreva o mês, por exemplo 11/2026.", "Clique em Montar pacote e envie o ZIP ao contador."],
             "Montar pacote", [
                 C("pasta", "pasta", "Pasta dos documentos:", "Onde estão XMLs, PDFs, extratos e planilhas.", obrigatorio=True),
                 C("pasta", "saida", "Salvar o ZIP em (opcional):", "Vazio: salva na própria pasta dos documentos."),
                 C("texto", "mes", "Mês:", "Só entram documentos com data dentro deste mês.", mes_passado(), largura=9, obrigatorio=True),
                 C("texto", "cnpj", "CNPJ da empresa (opcional):", "Com ele, o app avisa se falta algum número na sequência das suas "
                   "notas.", largura=20),
                 C("marcar", "sem_data", "Incluir documentos sem data", "Coloca no pacote também o que o app não conseguiu datar.", False)],
             pacote, ["Os arquivos originais não são mexidos: o pacote leva cópias."], "pacote_do_contador", "Pacote do contador")

tela_cartao, tela_fluxo, tela_centro, tela_recibo, tela_pacote = map(F.tela, (F_CAR, F_FLU, F_CEN, F_REC, F_PAC))
F_REC.agendar = False
FERRS = [F_CAR, F_FLU, F_CEN, F_REC, F_PAC]
AJUDA = F.ajuda(FERRS)
