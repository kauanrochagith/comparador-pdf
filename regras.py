"""Regras da empresa, montadas sem programar: «Se [frete] for maior que [5% do total] → avisar»."""
from __future__ import annotations

import datetime as dt
import os

import ferramenta_simples as F
import guardados
import leitura
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado, br

# chave: (nome na tela, tipo, explicação)
CAMPOS = {
    "total": ("Total do documento", "valor", "Valor total da nota ou do pedido"),
    "produtos": ("Total dos produtos", "valor", "Soma dos produtos, sem frete e impostos"),
    "frete": ("Frete", "valor", "Valor do frete (XML da NF-e)"), "desconto": ("Desconto", "valor", "Desconto total (XML)"),
    "seguro": ("Seguro", "valor", "Valor do seguro (XML)"), "outras": ("Outras despesas", "valor", "Outras despesas (XML)"),
    "icms": ("ICMS", "valor", "Total do ICMS (XML)"), "ipi": ("IPI", "valor", "Total do IPI (XML)"),
    "itens": ("Quantidade de itens", "numero", "Quantas linhas de produto há"),
    "maior_unit": ("Maior preço unitário", "valor", "Preço do item mais caro"),
    "maior_item": ("Maior valor de um item", "valor", "Quantidade × preço da maior linha"),
    "parcelas": ("Número de parcelas", "numero", "Duplicatas da nota (XML)"),
    "prazo1": ("Dias até a 1ª parcela", "numero", "Da emissão até o primeiro vencimento (XML)"),
    "idade": ("Dias desde a emissão", "numero", "Há quantos dias foi emitida"),
    "fornecedor": ("Fornecedor", "texto", "Nome de quem emitiu"), "cnpj": ("CNPJ do fornecedor", "texto", "Só números"),
    "destinatario": ("Destinatário", "texto", "Nome de quem recebe"), "uf": ("Estado do fornecedor", "texto", "Sigla, ex.: PR (XML)"),
    "natureza": ("Natureza da operação", "texto", "Ex.: Venda de mercadoria (XML)"), "cfops": ("CFOPs", "texto", "Todos os CFOP da nota"),
    "ncms": ("NCMs", "texto", "Todos os NCM da nota"), "produtos_txt": ("Nomes dos produtos", "texto", "Todas as descrições"),
    "info": ("Informações adicionais", "texto", "Texto livre da nota (XML)"), "texto": ("Qualquer texto do documento", "texto",
                                                                                     "Procura no documento inteiro")}
OPS = {"valor": ["maior que", "menor que", "igual a", "diferente de"], "texto": ["contém", "não contém", "é igual a", "é diferente de",
                                                                                "está vazio", "está preenchido"]}
OPS["numero"] = OPS["valor"]
EXEMPLOS = [
    {"nome": "Frete alto", "campo": "frete", "op": "maior que", "valor": "5", "pct": "total", "nivel": "aviso"},
    {"nome": "Nota sem parcela a prazo", "campo": "parcelas", "op": "igual a", "valor": "0", "pct": "", "nivel": "aviso"},
    {"nome": "Compra acima do limite", "campo": "total", "op": "maior que", "valor": "10.000,00", "pct": "", "nivel": "erro"},
    {"nome": "Nota antiga", "campo": "idade", "op": "maior que", "valor": "30", "pct": "", "nivel": "aviso"},
    {"nome": "Sem número do pedido na nota", "campo": "info", "op": "não contém", "valor": "pedido", "pct": "", "nivel": "aviso"}]


def listar() -> list[dict]:
    return guardados.ler("regras")


def conferir_regra(r: dict) -> dict:
    if not r.get("nome", "").strip():
        raise ErroFuncao("Dê um nome para a regra.")
    if r.get("campo") not in CAMPOS:
        raise ErroFuncao("Escolha o que a regra vai olhar.")
    tipo = CAMPOS[r["campo"]][1]
    if r.get("op") not in OPS[tipo]:
        raise ErroFuncao("Escolha a comparação.")
    if tipo != "texto":
        F.numero(r["valor"], "Valor da regra")
    elif r["op"] not in ("está vazio", "está preenchido") and not str(r["valor"]).strip():
        raise ErroFuncao("Escreva o texto que a regra deve procurar.")
    if r.get("pct") and (tipo != "valor" or CAMPOS[r["pct"]][1] != "valor"):
        raise ErroFuncao("Porcentagem só funciona entre valores em reais.")
    return {"id": r.get("id") or guardados.novo_id(), "nome": r["nome"].strip(), "campo": r["campo"], "op": r["op"],
            "valor": str(r.get("valor", "")).strip(), "pct": r.get("pct") or "", "nivel": r.get("nivel") or "aviso",
            "ligada": r.get("ligada", True)}


def salvar(r: dict) -> dict:
    r = conferir_regra(r)

    def f(lst):
        i = next((i for i, x in enumerate(lst) if x["id"] == r["id"]), None)
        lst.append(r) if i is None else lst.__setitem__(i, r)
    guardados.mudar("regras", f)
    return r


def remover(ident: str) -> None:
    guardados.mudar("regras", lambda lst: lst.__setitem__(slice(None), [x for x in lst if x["id"] != ident]))


def frase(r: dict) -> str:
    tipo = CAMPOS[r["campo"]][1]
    v = r["valor"]
    if r["op"] in ("está vazio", "está preenchido"):
        alvo = ""
    elif r["pct"]:
        alvo = f" {v}% de «{CAMPOS[r['pct']][0]}»"
    else:
        alvo = f" R$ {br(F.numero(v))}" if tipo == "valor" else f" {v}" if tipo == "numero" else f" «{v}»"
    return f"Se «{CAMPOS[r['campo']][0]}» {'for ' if tipo != 'texto' else ''}{r['op']}{alvo} → " + (
        "ERRO" if r["nivel"] == "erro" else "aviso")


def dados_de(caminho: str) -> dict:
    n = leitura.nota(caminho)
    if n.erro:
        raise ErroFuncao(n.erro)
    d = {"total": n.total, "produtos": sum(i.total or 0 for i in n.itens) if n.itens else None, "itens": len(n.itens),
         "maior_unit": max((i.unit or 0 for i in n.itens), default=None), "maior_item": max((i.total or 0 for i in n.itens), default=None),
         "fornecedor": n.emitente, "cnpj": leitura.digitos(n.cnpj), "destinatario": n.destinatario,
         "idade": (dt.date.today() - n.data).days if n.data else None, "produtos_txt": " ; ".join(i.descricao for i in n.itens)}
    if caminho.lower().endswith(".xml"):
        import fiscal
        raiz = fiscal._raiz(caminho)
        d["texto"] = " ".join(e.text.strip() for e in raiz.iter() if e.text and e.text.strip())
        inf = fiscal._busca(raiz, "infNFe")
        if inf is not None:
            t = fiscal._filho(inf, "total", "ICMSTot")
            for k, tag in (("frete", "vFrete"), ("desconto", "vDesc"), ("seguro", "vSeg"), ("outras", "vOutro"), ("icms", "vICMS"),
                           ("ipi", "vIPI"), ("produtos", "vProd")):
                d[k] = fiscal._num(t, tag) or 0.0 if t is not None else None
            d["uf"] = fiscal._txt(fiscal._filho(inf, "emit"), "enderEmit", "UF")
            d["natureza"] = fiscal._txt(fiscal._filho(inf, "ide"), "natOp")
            for k, tag in (("cfops", "CFOP"), ("ncms", "NCM")):
                d[k] = " ".join(dict.fromkeys(e.text for e in inf.iter() if fiscal._local(e.tag) == tag and e.text))
            d["info"] = " ".join(fiscal._txt(fiscal._filho(inf, "infAdic"), x) for x in ("infCpl", "infAdFisco")).strip()
            d["info"] += " " + " ".join(e.text for e in inf.iter() if fiscal._local(e.tag) == "xPed" and e.text)
            d["info"] = d["info"].strip()
            d["parcelas"] = len(n.parcelas)
            vs = [p[0] for p in n.parcelas if p[0]]
            if vs and n.data:
                d["prazo1"] = (min(vs) - n.data).days
    else:
        d["texto"] = leitura.texto(caminho) if caminho.lower().endswith(".pdf") else d["produtos_txt"]
    return d


def avaliar(r: dict, d: dict) -> tuple[bool | None, str]:
    """(quebrou a regra?, o que foi encontrado). None = o documento não tem essa informação."""
    tipo = CAMPOS[r["campo"]][1]
    v = d.get(r["campo"])
    if tipo == "texto":
        if v is None:
            return None, ""
        a, b = leitura.norm(v), leitura.norm(r["valor"])
        if r["campo"] == "cnpj":
            b = leitura.digitos(r["valor"])
        ok = {"contém": b in a, "não contém": b not in a, "é igual a": a == b, "é diferente de": a != b, "está vazio": not a,
              "está preenchido": bool(a)}[r["op"]]
        return ok, str(v)[:80] or "(vazio)"
    if v is None:
        return None, ""
    alvo = F.numero(r["valor"])
    achado = br(v) if tipo == "valor" else br(v, 0)
    if r["pct"]:
        base = d.get(r["pct"])
        if not base:
            return None, ""
        achado += f" ({br(v / base * 100, 1)}%)"
        alvo = base * alvo / 100
    folga = 0.005 if tipo == "valor" else 1e-9
    ok = {"maior que": v > alvo + folga, "menor que": v < alvo - folga, "igual a": abs(v - alvo) <= folga, "diferente de": abs(v - alvo) > folga}
    return ok[r["op"]], achado


def aplicar(v: dict) -> Resultado:
    rs = [r for r in listar() if r.get("ligada", True)]
    if not rs:
        raise ErroFuncao("Você ainda não tem regras ligadas. Clique em «Minhas regras» para criar a primeira.")
    ab = Aba("Resultado", ["Arquivo", "Fornecedor", "Total (R$)", "Regra", "Encontrado", "Situação"], [])
    sem = Aba("Não deu para avaliar", ["Arquivo", "Regra", "Motivo"], [])
    nerr = navi = limpos = 0
    for a in v["arquivos"]:
        nome = os.path.basename(a)
        try:
            d = dados_de(a)
        except Exception as e:  # noqa: BLE001
            sem.add([nome, "(todas)", str(e).splitlines()[0]], "erro")
            continue
        pegou = False
        for r in rs:
            q, achado = avaliar(r, d)
            if q is None:
                sem.add([nome, r["nome"], f"O documento não traz «{CAMPOS[r['campo']][0]}»"])
            elif q:
                pegou = True
                e = r["nivel"] == "erro"
                nerr, navi = nerr + e, navi + (not e)
                ab.add([nome, d["fornecedor"], d["total"], f"{r['nome']}: {frase(r).split(' → ')[0]}", achado, "ERRO" if e else "Aviso"],
                       "erro" if e else "aviso")
        if not pegou:
            limpos += 1
            ab.add([nome, d["fornecedor"], d["total"], "Passou em todas as regras", "", "OK"], "ok")
    return Resultado(f"{len(v['arquivos'])} documento(s) × {len(rs)} regra(s): {nerr} erro(s), {navi} aviso(s), {limpos} sem apontamento.",
                     [ab] + ([sem] if sem.linhas else []), problemas=nerr + navi)


def abrir_regras(pag) -> None:
    JanelaRegras(pag)


def JanelaRegras(pag):  # noqa: N802 — cria a janela sem importar tkinter na linha de comando
    import tkinter as tk
    from tkinter import messagebox, ttk
    j = tk.Toplevel(pag)
    j.title("Minhas regras")
    j.geometry("820x560")
    j.transient(pag.winfo_toplevel())
    f = ttk.Frame(j, padding=12)
    f.pack(fill="both", expand=True)
    ttk.Label(f, text="Monte a frase escolhendo as partes. Exemplo: Se «Frete» for maior que 5% de «Total do documento» → aviso.",
              foreground="#475569").pack(anchor="w")
    tv = ttk.Treeview(f, columns=("on", "nome", "frase"), show="headings", height=9)
    for c, t, w in (("on", "Ligada", 60), ("nome", "Nome", 240), ("frase", "Regra", 460)):
        tv.heading(c, text=t)
        tv.column(c, width=w, stretch=c == "frase", anchor="center" if c == "on" else "w")
    tv.pack(fill="both", expand=True, pady=8)
    ed = ttk.LabelFrame(f, text="Regra", padding=10)
    ed.pack(fill="x")
    nomes = {v[0]: k for k, v in CAMPOS.items()}
    vs = {k: tk.StringVar() for k in ("nome", "campo", "op", "valor", "pct", "nivel")}
    j.vs, j.atual = vs, None
    ttk.Label(ed, text="Nome:").grid(row=0, column=0, sticky="w")
    ttk.Entry(ed, textvariable=vs["nome"], width=38).grid(row=0, column=1, columnspan=3, sticky="w", pady=3)
    ttk.Label(ed, text="Se").grid(row=1, column=0, sticky="w")
    c1 = ttk.Combobox(ed, textvariable=vs["campo"], values=list(nomes), state="readonly", width=28)
    c2 = ttk.Combobox(ed, textvariable=vs["op"], state="readonly", width=15)
    c3 = ttk.Entry(ed, textvariable=vs["valor"], width=20)
    c4 = ttk.Combobox(ed, textvariable=vs["pct"], state="readonly", width=30)
    for i, w in enumerate((c1, c2, c3, c4), 1):
        w.grid(row=1, column=i, padx=3, pady=3, sticky="w")
    ttk.Label(ed, text="então mostrar").grid(row=2, column=0, sticky="w", padx=(0, 6))
    ttk.Combobox(ed, textvariable=vs["nivel"], values=["Aviso (amarelo)", "Erro (vermelho)"], state="readonly", width=20).grid(
        row=2, column=1, sticky="w", padx=3, pady=3)
    dica = ttk.Label(ed, foreground="#64748b")
    dica.grid(row=2, column=2, columnspan=3, sticky="w")

    def mudou(*_):
        k = nomes.get(vs["campo"].get(), "total")
        t = CAMPOS[k][1]
        dica.configure(text=CAMPOS[k][2])
        c2.configure(values=OPS[t])
        if vs["op"].get() not in OPS[t]:
            vs["op"].set(OPS[t][0])
        c4.configure(values=["em reais"] + [f"% de {v[0]}" for kk, v in CAMPOS.items() if v[1] == "valor" and kk != k] if t == "valor" else [""])
        if t != "valor":
            vs["pct"].set("")
        elif not vs["pct"].get():
            vs["pct"].set("em reais")
    c1.bind("<<ComboboxSelected>>", mudou)

    def carregar(r=None):
        j.atual = r
        r = r or {"nome": "", "campo": "total", "op": "maior que", "valor": "", "pct": "", "nivel": "aviso"}
        vs["nome"].set(r["nome"])
        vs["campo"].set(CAMPOS[r["campo"]][0])
        vs["op"].set(r["op"])
        vs["valor"].set(r["valor"])
        vs["pct"].set(f"% de {CAMPOS[r['pct']][0]}" if r["pct"] else "")
        vs["nivel"].set("Erro (vermelho)" if r["nivel"] == "erro" else "Aviso (amarelo)")
        mudou()

    def listar_():
        tv.delete(*tv.get_children())
        for r in listar():
            tv.insert("", "end", iid=r["id"], values=("sim" if r["ligada"] else "não", r["nome"], frase(r)))

    def gravar():
        p = vs["pct"].get()
        try:
            salvar({"id": (j.atual or {}).get("id"), "ligada": (j.atual or {}).get("ligada", True), "nome": vs["nome"].get(),
                    "campo": nomes.get(vs["campo"].get()), "op": vs["op"].get(), "valor": vs["valor"].get(),
                    "pct": nomes.get(p[5:], "") if p.startswith("% de ") else "", "nivel": "erro" if "Erro" in vs["nivel"].get() else "aviso"})
        except ErroFuncao as e:
            messagebox.showwarning("Regras", str(e), parent=j)
            return
        listar_()
        carregar()

    def sel():
        s = tv.selection()
        return next((r for r in listar() if s and r["id"] == s[0]), None)

    def liga():
        r = sel()
        if r:
            salvar(dict(r, ligada=not r["ligada"]))
            listar_()

    def apaga():
        r = sel()
        if r and messagebox.askyesno("Regras", f"Apagar a regra «{r['nome']}»?", parent=j):
            remover(r["id"])
            listar_()
            carregar()

    def exemplos():
        ja = {r["nome"] for r in listar()}
        for e in EXEMPLOS:
            if e["nome"] not in ja:
                salvar(e)
        listar_()
    tv.bind("<<TreeviewSelect>>", lambda e: carregar(sel()) if sel() else None)
    b = ttk.Frame(f)
    b.pack(fill="x", pady=(10, 0))
    for t, c, st in (("Salvar regra", gravar, "Grande.TButton"), ("Nova", carregar, "TButton"), ("Ligar/desligar", liga, "TButton"),
                     ("Apagar", apaga, "TButton"), ("Colocar exemplos", exemplos, "TButton")):
        ttk.Button(b, text=t, command=c, style=st).pack(side="left", padx=(0, 6))
    ttk.Button(b, text="Fechar", command=j.destroy).pack(side="right")
    j.gravar, j.exemplos, j.tv = gravar, exemplos, tv
    listar_()
    carregar()
    return j


F_REG = Ferr("regras", "Crie as regras da sua empresa sem programar (ex.: frete acima de 5% da nota) e aplique em quantos documentos "
             "quiser.", ["Clique em «Minhas regras» e crie a primeira, ou use «Colocar exemplos» e ajuste.", "Adicione as notas ou pedidos.",
                         "Clique em Aplicar regras."], "Aplicar regras", [
                 C("arquivos", "arquivos", "Documentos:", "XML dá acesso a todos os campos; em PDF e Excel valem total, itens, fornecedor, "
                   "datas e texto.", obrigatorio=True)],
             aplicar, ["Se um documento não traz a informação pedida (frete num PDF, por exemplo), ele aparece na aba «Não deu para "
                       "avaliar», nunca como certo.", "Com a pasta da equipe, todos usam as mesmas regras."], "regras_da_empresa",
             "Regras da empresa", {"Salvar regra": "Grava a frase montada acima.", "Ligar/desligar": "Deixa a regra guardada, mas sem usar."},
             [("Minhas regras…", abrir_regras, "Criar, mudar, desligar ou apagar regras.")])
tela_regras = F.tela(F_REG)
AJUDA = F.ajuda([F_REG])
