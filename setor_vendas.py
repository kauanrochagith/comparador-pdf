"""Vendas e marketing: análise de vendas (curva ABC), formação de preço, retorno de campanhas, link rastreável, mala direta."""
from __future__ import annotations

import datetime as dt
import os
import re
import urllib.parse

import ferramenta_simples as F
import leitura
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado, br


# ============================================================================ análise de vendas
def vendas(v: dict) -> Resultado:
    ls = leitura.tabela(v["planilha"], {
        "data": ["data", "emissao", "data da venda"], "cliente": ["cliente", "comprador", "razao social"],
        "produto": ["produto", "descricao", "item", "servico"], "vendedor": ["vendedor", "representante", "consultor"],
        "qtd": ["quantidade", "qtd", "qtde"], "valor": ["valor total", "total", "valor", "receita", "faturamento"],
        "custo": ["custo total", "custo"]}, ("valor",))
    dados = []
    for l in ls:
        x = leitura.num(l["valor"])
        nome = " ".join(str(l.get(k) or "") for k in ("cliente", "produto", "vendedor"))
        if x is None or leitura.norm(nome).startswith(("total", "subtotal")):
            continue
        dados.append({"d": leitura._data(l.get("data")), "v": x, "q": leitura.num(l.get("qtd")) or 0,
                      "c": leitura.num(l.get("custo")), **{k: " ".join(str(l.get(k) or "").split()) for k in (
                          "cliente", "produto", "vendedor")}})
    if not dados:
        raise ErroFuncao("A planilha não tem vendas com valor.")
    total = sum(x["v"] for x in dados)
    if total <= 0:
        raise ErroFuncao("A soma das vendas é zero ou negativa; confira a coluna de valor.")
    tem_custo = any(x["c"] is not None for x in dados)
    abas, frases = [], []
    for campo, rot in (("produto", "Produtos"), ("cliente", "Clientes"), ("vendedor", "Vendedores")):
        g: dict[str, dict] = {}
        for x in dados:
            if not x[campo]:
                continue
            e = g.setdefault(leitura.norm(x[campo]), {"n": x[campo], "v": 0.0, "q": 0.0, "k": 0, "c": 0.0, "u": None})
            e["v"] += x["v"]
            e["q"] += x["q"]
            e["k"] += 1
            e["c"] += x["c"] or 0
            e["u"] = max(filter(None, (e["u"], x["d"])), default=None)
        if not g:
            continue
        ab = Aba(rot, [rot[:-1] if campo != "vendedor" else "Vendedor", "Vendas (R$)", "Parte", "Acumulado", "Classe", "Nº de vendas",
                       "Quantidade", "Valor médio (R$)", "Última venda"] + (["Margem"] if tem_custo else []), [], pct=(2, 3, 9),
                 inteiros=(6,))
        ac = 0.0
        ordem = sorted(g.values(), key=lambda e: -e["v"])
        for e in ordem:
            classe = "A" if ac < .8 * total else "B" if ac < .95 * total else "C"
            ac += e["v"]
            ab.add([e["n"], e["v"], e["v"] / total, ac / total, classe, e["k"], e["q"], e["v"] / e["k"], e["u"]]
                   + ([1 - e["c"] / e["v"] if e["v"] else None] if tem_custo else []), {"A": "ok", "B": "aviso"}.get(classe))
        abas.append(ab)
        na = sum(1 for l in ab.linhas if l[4] == "A")
        frases.append(f"{na} de {len(ordem)} {rot.lower()} respondem por 80% das vendas; o maior é {ordem[0]['n']}.")
        if campo == "cliente" and any(e["u"] for e in ordem):
            ult = max(e["u"] for e in ordem if e["u"])
            par = [e for e in ordem if e["u"] and (ult - e["u"]).days > v["parado"] and e["k"] > 1]
            if par:
                abas.append(Aba("Clientes parados", ["Cliente", "Última compra", "Dias sem comprar", "Já comprou (R$)"], [
                    [e["n"], e["u"], (ult - e["u"]).days, e["v"]] for e in sorted(par, key=lambda e: -e["v"])],
                    ["aviso"] * len(par)))
                frases.append(f"{len(par)} cliente(s) que compravam estão há mais de {int(v['parado'])} dias sem comprar.")
    gr = None
    ms = sorted({(x["d"].year, x["d"].month) for x in dados if x["d"]})
    if len(ms) > 1:
        val = [sum(x["v"] for x in dados if x["d"] and (x["d"].year, x["d"].month) == m) for m in ms]
        rot = [f"{m:02d}/{a}" for a, m in ms]
        abas.append(Aba("Por mês", ["Mês", "Vendas (R$)", "Variação"], [
            [r, x, (x / val[i - 1] - 1 if i and val[i - 1] else None)] for i, (r, x) in enumerate(zip(rot, val))], pct=(2,)))
        gr = ("colunas", rot[-24:], [("Vendas", val[-24:])], "Vendas por mês (R$)")
    elif abas:
        t = abas[0].linhas[:10]
        gr = ("barras", [str(l[0])[:22] for l in t], [("Vendas", [l[1] for l in t])], f"{abas[0].nome}: maiores vendas (R$)")
    return Resultado(f"{len(dados)} venda(s), total R$ {br(total)}, valor médio R$ {br(total / len(dados))}.\n" + "\n".join(frases),
                     abas, grafico=gr)


# ============================================================================ formação de preço
def preco(v: dict) -> Resultado:
    custo = F.numero(v["custo"], "Custo") + F.numero(v["outros"] or 0, "Outros custos")
    pct = v["impostos"] + v["comissao"] + v["cartao"] + v["fixas"]
    if custo <= 0:
        raise ErroFuncao("O custo precisa ser maior que zero.")
    if pct + v["lucro"] >= 100:
        raise ErroFuncao(f"Impostos, taxas, despesas e lucro somam {br(pct + v['lucro'], 1)}% do preço: não sobra nada para o custo. "
                         "Reduza algum percentual.")
    p = custo / (1 - (pct + v["lucro"]) / 100)
    minimo = custo / (1 - pct / 100)
    ab = Aba("Composição do preço", ["Parte", "Percentual do preço", "Valor (R$)"], [], pct=(1,))
    for rot, x in (("Custo do produto + outros custos", custo / p), ("Impostos", v["impostos"] / 100), ("Comissão", v["comissao"] / 100),
                   ("Taxa de cartão", v["cartao"] / 100), ("Despesas fixas", v["fixas"] / 100), ("Lucro", v["lucro"] / 100)):
        ab.add([rot, x, round(x * p, 2)], "ok" if rot == "Lucro" else None)
    ab.add(["PREÇO DE VENDA", 1.0, round(p, 2)], "total")
    sim = Aba("E se der desconto?", ["Desconto", "Preço (R$)", "Lucro (R$)", "Lucro sobre o preço"], [], pct=(0, 3))
    for d in (0, 5, 10, 15, 20, 25, 30):
        x = p * (1 - d / 100)
        lu = x * (1 - pct / 100) - custo
        sim.add([d / 100, round(x, 2), round(lu, 2), lu / x], "erro" if lu < -0.005 else "aviso" if lu < x * .05 else "ok")
    extra = ""
    if v.get("concorrente"):
        c = F.numero(v["concorrente"], "Preço do concorrente")
        lu = c * (1 - pct / 100) - custo
        extra = f"\nVendendo ao preço do concorrente (R$ {br(c)}), o lucro seria de R$ {br(lu)} ({br(lu / c * 100, 1)}%)." if c else ""
    return Resultado(f"Preço de venda: R$ {br(p)}. Preço mínimo, sem lucro e sem prejuízo: R$ {br(minimo)}. Markup: {br(p / custo, 2)} × o "
                     f"custo.{extra}", [ab, sim], grafico=("pizza", [l[0] for l in ab.linhas[:-1] if l[2]],
                                                           [("R$", [l[2] for l in ab.linhas[:-1] if l[2]])], "Para onde vai o preço"))


# ============================================================================ marketing: retorno
def campanhas(v: dict) -> Resultado:
    ls = leitura.tabela(v["planilha"], {
        "nome": ["campanha", "nome", "anuncio", "canal"], "gasto": ["investimento", "gasto", "custo", "valor gasto"],
        "imp": ["impressoes", "visualizacoes", "alcance"], "cli": ["cliques", "cliques no link"],
        "leads": ["leads", "contatos", "conversoes", "resultados"], "ven": ["vendas", "pedidos", "compras", "clientes"],
        "rec": ["receita", "faturamento", "valor das vendas", "valor de conversao"]}, ("nome", "gasto"))
    ab = Aba("Campanhas", ["Campanha", "Gasto (R$)", "Impressões", "Cliques", "Taxa de cliques", "Custo por clique", "Contatos",
                           "Custo por contato", "Vendas", "Custo por venda", "Receita (R$)", "Retorno (receita ÷ gasto)", "Lucro estimado (R$)",
                           "Situação"], [], pct=(4,), inteiros=(2, 3, 6, 8))
    tot = dict.fromkeys(("gasto", "imp", "cli", "leads", "ven", "rec"), 0.0)
    margem = v["margem"] / 100
    ruins = 0
    linhas = []
    for l in ls:
        if not l["nome"] or leitura.norm(l["nome"]).startswith("total"):
            continue
        d = {k: leitura.num(l.get(k)) for k in tot}
        if d["gasto"] is None:
            continue
        for k in tot:
            tot[k] += d[k] or 0
        linhas.append((str(l["nome"]), d))

    def div(a, b):
        return a / b if a is not None and b else None

    def linha(nome, d):
        roas = div(d["rec"], d["gasto"])
        lucro = d["rec"] * margem - d["gasto"] if d["rec"] is not None else None
        sit, cor = ("Sem receita informada", None) if lucro is None else ("Dá lucro", "ok") if lucro > 0 else (
            "Dá prejuízo", "erro") if lucro < -0.005 else ("Empata", "aviso")
        return [nome, d["gasto"], d["imp"], d["cli"], div(d["cli"], d["imp"]), div(d["gasto"], d["cli"]), d["leads"],
                div(d["gasto"], d["leads"]), d["ven"], div(d["gasto"], d["ven"]), d["rec"], roas, lucro, sit], cor
    for nome, d in sorted(linhas, key=lambda x: -(div(x[1]["rec"], x[1]["gasto"]) or 0)):
        l, cor = linha(nome, d)
        ruins += cor == "erro"
        ab.add(l, cor)
    if not linhas:
        raise ErroFuncao("Nenhuma campanha com gasto na planilha.")
    tl, _ = linha("TOTAL", tot)
    tl[13] = ""
    ab.add(tl, "total")
    roas = div(tot["rec"], tot["gasto"]) or 0
    return Resultado(f"{len(linhas)} campanha(s), gasto de R$ {br(tot['gasto'])}, receita de R$ {br(tot['rec'])}: cada R$ 1,00 trouxe "
                     f"R$ {br(roas)}.\n" + (f"{ruins} campanha(s) dão prejuízo com margem de {br(v['margem'], 0)}%." if ruins else
                                            f"Nenhuma campanha com receita informada dá prejuízo com margem de {br(v['margem'], 0)}%."),
                     [ab], problemas=ruins,
                     grafico=("barras", [n[:20] for n, _ in linhas[:12]], [("Gasto", [d["gasto"] for _, d in linhas[:12]]), (
                         "Receita", [d["rec"] or 0 for _, d in linhas[:12]])], "Gasto × receita (R$)"))


def link_rastreavel(v: dict) -> Resultado:
    url = v["url"].strip()
    if not re.match(r"(?i)https?://", url):
        url = "https://" + url
    u = urllib.parse.urlparse(url)
    if not u.hostname or "." not in u.hostname:
        raise ErroFuncao("O endereço da página parece incompleto. Exemplo: https://minhaloja.com.br/promocao")

    def limpo(t):
        return re.sub(r"[^a-z0-9_.-]+", "-", leitura.norm(t).replace(" ", "-")).strip("-")
    base = [(k, x) for k, x in urllib.parse.parse_qsl(u.query, keep_blank_values=True) if not k.startswith("utm_")]
    ab = Aba("Links", ["Onde divulgar", "Link"], [])
    for canal in [c.strip() for c in re.split(r"[,;\n]", v["canais"]) if c.strip()]:
        orig, _, meio = canal.partition("/")
        q = base + [("utm_source", limpo(orig)), ("utm_medium", limpo(meio) or "social"), ("utm_campaign", limpo(v["campanha"]))]
        if v["conteudo"]:
            q.append(("utm_content", limpo(v["conteudo"])))
        ab.add([canal, urllib.parse.urlunparse(u._replace(query=urllib.parse.urlencode(q)))])
    if not ab.linhas:
        raise ErroFuncao("Escreva pelo menos um canal, por exemplo: instagram/bio")
    arqs = []
    if v.get("pasta"):
        import qrcodes
        for canal, l in ab.linhas:
            d = os.path.join(v["pasta"], f"qr_{limpo(v['campanha'])}_{limpo(canal)}.png")
            qrcodes.salvar_qr(l, d, canal)
            arqs.append(d)
    return Resultado(f"{len(ab.linhas)} link(s) para a campanha «{v['campanha']}». Dois cliques numa linha mostram o link inteiro.", [ab], arqs)


def copiar_link(pag) -> None:
    from tkinter import messagebox
    if not pag.res or not pag.tvs or not pag.tvs[0].selection():
        messagebox.showinfo("Links", "Crie os links e selecione um na tabela.")
        return
    pag.clipboard_clear()
    pag.clipboard_append("\n".join(pag.res.abas[0].linhas[int(i)][1] for i in pag.tvs[0].selection()))
    pag.status.set("Link copiado.")


# ============================================================================ mala direta
def _linhas_lista(caminho: str) -> tuple[list[str], list[dict]]:
    for _, g in leitura.grades(caminho):
        for r, l in enumerate(g[:20]):
            nomes = [" ".join(str(c or "").split()) for c in l]
            if sum(1 for n in nomes if n) >= 2 or (len([n for n in nomes if n]) == 1 and len(g) > 1):
                out = []
                for x in g[r + 1:]:
                    if any(c not in (None, "") for c in x):
                        out.append({n: F.mostrar(int(c) if isinstance(c, float) and c.is_integer() else c)
                                    for n, c in zip(nomes, x) if n})
                if out:
                    return [n for n in nomes if n], out
    raise ErroFuncao("A lista precisa ter uma linha de títulos (Nome, E-mail…) e pelo menos uma pessoa.")


def _trocar(t: str, d: dict, falta: set) -> str:
    norm = {leitura.norm(k): x for k, x in d.items()}

    def f(m):
        k = leitura.norm(m.group(1))
        if k not in norm:
            falta.add(m.group(1))
            return m.group(0)
        return norm[k]
    return re.sub(r"\{([^{}\n]{1,40})\}", f, t)


def _trocar_docx(par, d: dict, falta: set) -> None:
    """Troca os {campos} mesmo quando o Word dividiu o texto em pedaços; mantém o formato do primeiro pedaço."""
    t = "".join(r.text for r in par.runs)
    if "{" not in t:
        return
    for r in par.runs:                       # caso comum: campo inteiro num pedaço só
        if "{" in r.text and "}" in r.text:
            r.text = _trocar(r.text, d, falta)
    t = "".join(r.text for r in par.runs)
    for m in reversed(list(re.finditer(r"\{([^{}\n]{1,40})\}", t))):
        novo = _trocar(m.group(0), d, falta)
        if novo == m.group(0):
            continue
        pos, dentro = 0, []
        for r in par.runs:
            fim = pos + len(r.text)
            if fim > m.start() and pos < m.end():
                dentro.append((r, max(m.start() - pos, 0), min(m.end() - pos, len(r.text))))
            pos = fim
        for i, (r, a, b) in enumerate(dentro):
            r.text = r.text[:a] + (novo if i == 0 else "") + r.text[b:]


def mala_direta(v: dict) -> Resultado:
    cols, pessoas = _linhas_lista(v["lista"])
    falta: set = set()
    os.makedirs(v["saida"], exist_ok=True)
    ab = Aba("Documentos", ["Nº", "Para", "Arquivo", "Situação"], [])
    nome_col = next((c for c in cols if leitura.norm(c).startswith(("nome", "cliente", "empresa", "razao"))), cols[0])
    feitos, usados = [], set()
    pdf = v["formato"] == "PDF"
    from docx import Document
    pdfs = []
    for i, p in enumerate(pessoas, 1):
        doc = Document(v["modelo"])
        blocos = list(doc.paragraphs) + [q for t in doc.tables for c in t._cells for q in c.paragraphs]
        for s in doc.sections:
            blocos += list(s.header.paragraphs) + list(s.footer.paragraphs)
        for q in blocos:
            _trocar_docx(q, p, falta)
        if falta:
            raise ErroFuncao("O modelo usa campos que não existem na lista: " + ", ".join("{" + x + "}" for x in sorted(falta))
                             + ".\nColunas da lista: " + ", ".join(cols))
        base = re.sub(r'[<>:"/\\|?*]+', " ", f"{os.path.splitext(os.path.basename(v['modelo']))[0]} - {p.get(nome_col, i)}").strip()[:100]
        n, k = base, 2
        while n.lower() in usados:
            n, k = f"{base} ({k})", k + 1
        usados.add(n.lower())
        d = os.path.join(v["saida"], n + ".docx")
        doc.save(d)
        pdfs.append((i, p, d))
    for i, p, d in pdfs:
        sit, cor = "OK", "ok"
        if pdf:
            import ferramentas_pdf as fp
            alvo = d[:-5] + ".pdf"
            try:
                fp.office_para_pdf(d, alvo)
                os.remove(d)
                d = alvo
            except Exception as e:  # noqa: BLE001
                sit, cor = f"Ficou em Word: {str(e).splitlines()[0]}", "aviso"
        feitos.append(d)
        ab.add([i, p.get(nome_col, ""), os.path.basename(d), sit], cor)
    return Resultado(f"{len(feitos)} documento(s) criados, um para cada linha da lista.", [ab], feitos)


F_VEN = Ferr("analise_vendas", "Mostra quais produtos, clientes e vendedores trazem mais dinheiro (curva ABC), o movimento por mês e "
             "quem parou de comprar.", ["Exporte as vendas do seu sistema em Excel ou CSV.", "Escolha o arquivo e clique em Analisar."],
             "Analisar", [
                 C("arquivo", "planilha", "Planilha de vendas:", "Precisa da coluna de valor e, de preferência, data, cliente, produto, "
                   "vendedor, quantidade e custo. Os títulos podem variar.", tipos=F.T_PLAN, obrigatorio=True),
                 C("numero", "parado", "Cliente parado após (dias):", "Lista quem já comprou mais de uma vez e está há mais tempo que isso "
                   "sem comprar.", 60, minimo=7, maximo=720)],
             vendas, ["Classe A: os itens que somam 80% das vendas. B: os 15% seguintes. C: o resto.",
                      "Com a coluna de custo, aparece também a margem."], "analise_de_vendas", "Análise de vendas")
F_PRE = Ferr("formar_preco", "Calcula por quanto vender para cobrir custos, impostos e taxas e ainda ter o lucro que você quer.",
             ["Digite o custo e os percentuais que saem do preço.", "Clique em Calcular preço.", "Veja na aba «E se der desconto?» até "
              "onde dá para negociar."], "Calcular preço", [
                 C("texto", "custo", "Custo do produto (R$):", "Quanto você paga por unidade.", "0,00", largura=12, obrigatorio=True),
                 C("texto", "outros", "Outros custos por unidade (R$):", "Frete, embalagem, etiqueta…", "0,00", largura=12),
                 C("numero", "impostos", "Impostos (%):", "Percentual sobre a venda. No Simples, a alíquota efetiva.", 6, maximo=99, passo=.5),
                 C("numero", "comissao", "Comissão (%):", "Do vendedor, sobre o preço.", 0, maximo=99, passo=.5),
                 C("numero", "cartao", "Taxa de cartão (%):", "Cobrada pela maquininha ou pelo site.", 3, maximo=99, passo=.5),
                 C("numero", "fixas", "Despesas fixas (%):", "Parte do preço que paga aluguel, salários, luz… (despesas fixas ÷ "
                   "faturamento).", 15, maximo=99, passo=.5),
                 C("numero", "lucro", "Lucro desejado (%):", "Quanto do preço deve sobrar.", 15, maximo=99, passo=.5),
                 C("texto", "concorrente", "Preço do concorrente (opcional):", "Mostra quanto você lucraria vendendo por ele.", largura=12)],
             preco, ["Os percentuais são sobre o preço de venda, não sobre o custo: é o jeito certo de não vender com prejuízo."],
             "formacao_de_preco")
F_CAM = Ferr("retorno_campanhas", "Mostra quais campanhas dão lucro: custo por clique, por contato e por venda, e o retorno de cada real.",
             ["Monte ou exporte uma planilha com campanha e gasto (e, se tiver, cliques, contatos, vendas e receita).",
              "Informe a sua margem e clique em Calcular retorno."], "Calcular retorno", [
                 C("arquivo", "planilha", "Planilha das campanhas:", "Aceita o relatório exportado dos anúncios, com os títulos em "
                   "português.", tipos=F.T_PLAN, obrigatorio=True),
                 C("numero", "margem", "Margem sobre a venda (%):", "Quanto sobra de cada venda antes do anúncio. Serve para saber se a "
                   "campanha paga a si mesma.", 30, minimo=1, maximo=100)],
             campanhas, ["Retorno de 4,00 quer dizer que cada R$ 1,00 gasto trouxe R$ 4,00 em vendas."], "retorno_de_campanhas")
F_LIN = Ferr("link_campanha", "Cria links que identificam de onde veio cada visita (Instagram, e-mail, panfleto…), com QR Code para "
             "imprimir.", ["Cole o endereço da página.", "Dê um nome para a campanha e liste onde vai divulgar.",
                           "Clique em Criar links e use um link diferente em cada lugar."], "Criar links", [
                 C("texto", "url", "Página de destino:", "O endereço que a pessoa vai abrir.", largura=70, obrigatorio=True),
                 C("texto", "campanha", "Nome da campanha:", "Exemplo: natal 2026. Espaços e acentos são ajustados sozinhos.",
                   largura=28, obrigatorio=True),
                 C("texto", "conteudo", "Versão (opcional):", "Para comparar duas artes, por exemplo: banner azul.", largura=22),
                 C("memo", "canais", "Onde divulgar:", "Um por linha, no formato origem/meio. Exemplo: instagram/bio.",
                   "instagram/bio\nfacebook/anuncio\nwhatsapp/mensagem\nemail/newsletter\npanfleto/qrcode", obrigatorio=True, altura=5),
                 C("pasta", "pasta", "Salvar QR Codes em (opcional):", "Cria uma imagem de QR Code para cada link.")],
             link_rastreavel, ["As visitas aparecem separadas no Google Analytics, em Origem/Mídia."], "links_da_campanha",
             acoes=[("Copiar link selecionado", copiar_link, "Copia o link marcado na tabela.")])
F_MAL = Ferr("mala_direta", "Cria um documento para cada pessoa de uma lista, trocando os campos do modelo: cartas, convites, propostas, "
             "etiquetas.", ["Escreva o modelo no editor do app ou no Word, com campos entre chaves: Olá, {Nome}!",
                            "Tenha uma planilha com uma coluna para cada campo.", "Escolha os dois, a pasta, e clique em Criar documentos."],
             "Criar documentos", [
                 C("arquivo", "modelo", "Modelo (Word):", "Documento .docx com os {campos}. O nome do campo é o título da coluna.",
                   tipos=[("Word", "*.docx")], obrigatorio=True),
                 C("arquivo", "lista", "Lista (planilha):", "Primeira linha com os títulos; depois, uma pessoa por linha.",
                   tipos=[("Planilha", "*.xlsx *.csv")], obrigatorio=True),
                 C("pasta", "saida", "Salvar na pasta:", "Um arquivo por pessoa, com o nome dela.", obrigatorio=True),
                 C("escolha", "formato", "Formato:", "PDF para enviar, Word para editar depois.", "PDF", opcoes=["PDF", "Word"], largura=8)],
             mala_direta, ["Se um campo do modelo não existir na lista, nada é criado e o app diz qual é."], "mala_direta")

tela_vendas, tela_preco, tela_camp, tela_link, tela_mala = map(F.tela, (F_VEN, F_PRE, F_CAM, F_LIN, F_MAL))
F_PRE.agendar = F_LIN.agendar = F_MAL.agendar = False
FERRS = [F_VEN, F_PRE, F_CAM, F_LIN, F_MAL]
AJUDA = F.ajuda(FERRS)
assert dt
