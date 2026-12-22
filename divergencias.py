"""Divergências: do problema encontrado na conferência até o dinheiro de volta.

- Registrar divergência a partir de qualquer conferência (ficha já preenchida).
- Gerar a contestação para o fornecedor (mensagem + PDF com as diferenças, documentos anexados).
- Indicadores: fornecedores que mais erram, tempo médio para resolver, valor encontrado × recuperado,
  conferências por pessoa, setor e mês.
"""
from __future__ import annotations

import datetime as dt
import os
from collections import defaultdict

import cadastros as D
import ferramenta_simples as F
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado

TITULO = "GoDocs"
CAD = D.CADASTROS["divergencias"]


def _app(w):
    return w._root() if hasattr(w, "_root") else w


def _hoje() -> dt.date:
    return dt.date.today()


def _d(iso) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ registrar a partir de uma conferência
def ficha_de(origem: str, documento: str = "", resumo: str = "", valor=None, fornecedor: str = "") -> dict:
    import usuarios
    return {"nome": (resumo or "").splitlines()[0][:200] if resumo else "", "situacao": "Pendente", "origem": origem,
            "documento": documento, "valor": float(valor) if isinstance(valor, (int, float)) else None,
            "fornecedor": fornecedor, "responsavel": usuarios.nome_atual(), "setor": usuarios.setor_atual(),
            "prazo": (_hoje() + dt.timedelta(days=7)).isoformat()}


def registrar_na_tela(w, dados: dict):
    """Abre «Divergências» com a ficha nova já preenchida (a pessoa confere e salva)."""
    app = _app(w)
    app.abrir("divergencias")
    pag = app.paginas.get("divergencias")
    return pag.editar(dados) if pag is not None else None


def registrar_de_ferramenta(pagina):
    """Botão «Registrar divergência…» das funções de conferência."""
    r = getattr(pagina, "res", None)
    arqs = []
    for c in pagina.f.campos:
        if c.tipo == "arquivos":
            arqs += list(pagina.listas[c.chave].caminhos)
        elif c.tipo == "arquivo" and pagina.vars[c.chave].get():
            arqs.append(pagina.vars[c.chave].get())
    import ui_inicio as U
    origem = U.TITULOS.get(pagina.f.chave, pagina.f.historico or pagina.f.chave)
    return registrar_na_tela(pagina, ficha_de(origem, arqs[0] if arqs else "", r.resumo if r else ""))


# ------------------------------------------------------------------ contestação
def _email_fornecedor(nome: str) -> str:
    if not nome:
        return ""
    n = nome.casefold().strip()
    for x in D.listar(D.CADASTROS["fornecedores"]):
        if str(x.get("nome", "")).casefold().strip() == n:
            return x.get("email") or ""
    return ""


def texto_contestacao(item: dict) -> tuple[str, str]:
    import usuarios
    doc = os.path.basename(item.get("documento") or "")
    prazo = _d(item.get("prazo")) or (_hoje() + dt.timedelta(days=5))
    linhas = [f"Prezados{', ' + item['fornecedor'] if item.get('fornecedor') else ''},", "",
              f"Na conferência {('do documento ' + doc) if doc else 'que fizemos'} encontramos a seguinte divergência:", "",
              f"• {item.get('nome', '')}"]
    if item.get("tipo"):
        linhas.append(f"• Tipo: {item['tipo']}")
    if item.get("valor") not in (None, ""):
        linhas.append(f"• Valor da diferença: R$ {F.br(item['valor'])}")
    if item.get("obs"):
        linhas.append(f"• Detalhes: {item['obs']}")
    linhas += ["", f"Pedimos a correção (nota corrigida, carta de correção, desconto ou crédito) até {prazo:%d/%m/%Y}.",
               "Seguem em anexo o resumo da divergência" + (" e o documento conferido." if doc else "."), "",
               "Atenciosamente,", usuarios.nome_atual() + (f" — {usuarios.setor_atual()}" if usuarios.setor_atual() else "")]
    assunto = f"Divergência{(' — ' + doc) if doc else ''}: {item.get('nome', '')}"[:150]
    return assunto, "\n".join(linhas)


def pdf_contestacao(item: dict, destino: str) -> str:
    import fitz
    assunto, texto = texto_contestacao(item)
    doc = fitz.open()
    pg = doc.new_page(width=595, height=842)
    pg.draw_rect(fitz.Rect(0, 0, 595, 70), color=None, fill=(0.15, 0.39, 0.92))
    pg.insert_text((40, 44), "Divergência encontrada na conferência", fontsize=17, color=(1, 1, 1), fontname="helv")
    y = 100
    campos = [("O que aconteceu", item.get("nome")), ("Fornecedor", item.get("fornecedor")), ("Tipo", item.get("tipo")),
              ("Valor da diferença", f"R$ {F.br(item['valor'])}" if item.get("valor") not in (None, "") else ""),
              ("Documento", os.path.basename(item.get("documento") or "")), ("Encontrada por", item.get("origem")),
              ("Registrada em", (_d(item.get("criado")) or _hoje()).strftime("%d/%m/%Y")),
              ("Corrigir até", (_d(item.get("prazo")) or (_hoje() + dt.timedelta(days=5))).strftime("%d/%m/%Y"))]
    for rot, val in campos:
        if not val:
            continue
        pg.insert_text((40, y), rot + ":", fontsize=10, fontname="hebo", color=(0.3, 0.3, 0.35))
        r = fitz.Rect(170, y - 10, 555, y + 40)
        pg.insert_textbox(r, str(val), fontsize=10, fontname="helv")
        y += 22 if len(str(val)) < 70 else 36
    y += 10
    pg.draw_line((40, y), (555, y), color=(0.8, 0.8, 0.85))
    pg.insert_textbox(fitz.Rect(40, y + 12, 555, 800), texto, fontsize=10, fontname="helv")
    doc.set_metadata({"title": assunto, "producer": "GoDocs", "creator": "GoDocs"})
    doc.save(destino)
    doc.close()
    return destino


def contestar(pagina, item=None):
    """Ação da tela Divergências: abre o e-mail pronto para o fornecedor (com anexos) e marca «Contestada»."""
    from tkinter import filedialog, messagebox
    if item is None:
        messagebox.showinfo(TITULO, "Selecione na lista a divergência que quer contestar.", parent=pagina)
        return None
    import tempfile
    pasta = os.path.join(tempfile.gettempdir(), "GoDocs-contestacoes")
    os.makedirs(pasta, exist_ok=True)
    pdf = pdf_contestacao(item, os.path.join(pasta, f"Divergencia-{item['id']}.pdf"))
    anexos = [pdf] + ([item["documento"]] if item.get("documento") and os.path.isfile(item["documento"]) else [])
    assunto, texto = texto_contestacao(item)
    app = _app(pagina)
    comp = None
    try:
        app.abrir("correio")
        cor = app.paginas.get("correio")
        comp = cor.escrever(_email_fornecedor(item.get("fornecedor", "")), assunto, texto, anexos) if cor is not None else None
    except Exception:  # noqa: BLE001 — sem correio: salva o PDF e copia o texto
        comp = None
    if comp is None:
        destino = filedialog.asksaveasfilename(parent=pagina, title="Salvar a contestação", defaultextension=".pdf",
                                               initialfile=f"Contestacao - {item.get('fornecedor') or 'fornecedor'}.pdf",
                                               filetypes=[("PDF", "*.pdf")])
        if not destino:
            return None
        pdf_contestacao(item, destino)
        app.clipboard_clear()
        app.clipboard_append(texto)
        messagebox.showinfo(TITULO, "Sem conta de e-mail conectada no Correio.\n\nO PDF da contestação foi salvo e o texto da "
                            "mensagem foi copiado: cole no seu e-mail e anexe o PDF" + (" e o documento." if len(anexos) > 1 else "."),
                            parent=pagina)
    if item.get("situacao") in ("Pendente", "Em análise"):
        novo = dict(item, situacao="Contestada", contestado=item.get("contestado") or _hoje().isoformat())
        for k in CAD.campos:          # volta ao formato da tela para salvar
            if k.tipo in ("data", "valor") and novo.get(k.chave) not in (None, ""):
                novo[k.chave] = D.texto(k, novo[k.chave])
        D.salvar(CAD, novo)
        if hasattr(pagina, "atualizar"):
            pagina.atualizar()
    return comp or True


def abrir_indicadores(pagina, item=None):
    _app(pagina).abrir("indicadores")


# ------------------------------------------------------------------ indicadores
def indicadores(v: dict) -> Resultado:
    ini = F.data(v["de"], "De") if v.get("de") else None
    fim = F.data(v["ate"], "Até") if v.get("ate") else None
    if ini and fim and ini > fim:
        raise ErroFuncao("A data «De» é depois da data «Até».")

    def no_periodo(d):
        return d is not None and (not ini or d >= ini) and (not fim or d <= fim)
    divs = [x for x in D.listar(CAD) if no_periodo(_d(x.get("criado")))]

    # por fornecedor (ranking)
    porf = defaultdict(lambda: {"n": 0, "abertas": 0, "enc": 0.0, "rec": 0.0, "tipos": defaultdict(int)})
    for x in divs:
        f = porf[x.get("fornecedor") or "(sem fornecedor)"]
        f["n"] += 1
        f["abertas"] += x.get("situacao") not in CAD.fim
        f["enc"] += x.get("valor") or 0
        f["rec"] += x.get("recuperado") or 0
        f["tipos"][x.get("tipo") or "Outro"] += 1
    a1 = Aba("Fornecedores com mais erros", ["Posição", "Fornecedor", "Divergências", "Em aberto", "Erro mais comum", "Valor encontrado",
                                            "Valor recuperado", "% recuperado"], [], pct=(7,), inteiros=(0, 2, 3))
    for i, (nome, f) in enumerate(sorted(porf.items(), key=lambda t: (-t[1]["n"], -t[1]["enc"])), 1):
        comum = max(f["tipos"].items(), key=lambda t: t[1])[0]
        a1.add([i, nome, f["n"], f["abertas"], comum, f["enc"], f["rec"], f["rec"] / f["enc"] if f["enc"] else None],
               "erro" if i <= 3 and f["n"] > 1 else None)

    # tempo médio para resolver
    grupos = {"Tipo": defaultdict(list), "Responsável": defaultdict(list), "Fornecedor": defaultdict(list)}
    todos = []
    for x in divs:
        a, b = _d(x.get("criado")), _d(x.get("resolvida"))
        if a and b:
            dias = (b - a).days
            todos.append(dias)
            grupos["Tipo"][x.get("tipo") or "Outro"].append(dias)
            grupos["Responsável"][x.get("responsavel") or "(sem responsável)"].append(dias)
            grupos["Fornecedor"][x.get("fornecedor") or "(sem fornecedor)"].append(dias)
    a2 = Aba("Tempo para resolver", ["Agrupado por", "Quem/qual", "Resolvidas", "Dias em média", "Mais demorada (dias)"], [],
             inteiros=(2, 4))
    if todos:
        a2.add(["Todas", "Todas", len(todos), sum(todos) / len(todos), max(todos)], "total")
    for g, d in grupos.items():
        for k, ds in sorted(d.items(), key=lambda t: -sum(t[1]) / len(t[1])):
            a2.add([g, k, len(ds), sum(ds) / len(ds), max(ds)])
    hoje = _hoje()
    atrasadas = [x for x in divs if x.get("situacao") not in CAD.fim and _d(x.get("prazo")) and _d(x.get("prazo")) < hoje]

    # encontrado × recuperado por mês
    pm = defaultdict(lambda: [0, 0.0, 0.0])
    for x in divs:
        m = str(x.get("criado"))[:7]
        pm[m][0] += 1
        pm[m][1] += x.get("valor") or 0
        pm[m][2] += x.get("recuperado") or 0
    a3 = Aba("Encontrado × recuperado", ["Mês", "Divergências", "Valor encontrado", "Valor recuperado", "% recuperado", "Ainda a recuperar"],
             [], pct=(4,), inteiros=(1,))
    meses = sorted(pm)
    for m in meses:
        n, e, r = pm[m]
        a3.add([f"{m[5:]}/{m[:4]}", n, e, r, r / e if e else None, max(e - r, 0)])
    te, tr = sum(p[1] for p in pm.values()), sum(p[2] for p in pm.values())
    if meses:
        a3.add(["Total", len(divs), te, tr, tr / te if te else None, max(te - tr, 0)], "total")

    # conferências por pessoa, setor e mês (histórico) + divergências por responsável
    import historico
    hist = [h for h in historico.listar() if no_periodo(_d(h.get("quando")))]
    por = {"Pessoa": defaultdict(lambda: [0, 0, 0]), "Setor": defaultdict(lambda: [0, 0, 0]), "Mês": defaultdict(lambda: [0, 0, 0])}
    for h in hist:
        p = h.get("problemas") or 0
        for g, k in (("Pessoa", h.get("usuario") or "?"), ("Setor", h.get("setor") or "(sem setor)"),
                     ("Mês", f"{h['quando'][5:7]}/{h['quando'][:4]}")):
            por[g][k][0] += 1
            por[g][k][1] += bool(p)
            por[g][k][2] += p
    a4 = Aba("Conferências por pessoa, setor e mês", ["Agrupado por", "Quem/qual", "Conferências", "Com problemas", "Problemas encontrados"],
             [], inteiros=(2, 3, 4))
    for g, d in por.items():
        for k, (n, c, p) in sorted(d.items(), key=lambda t: (t[0] if g == "Mês" else "", -t[1][0])):
            a4.add([g, k, n, c, p])
    resp = defaultdict(lambda: [0, 0, 0.0])
    for x in divs:
        r = resp[(x.get("responsavel") or "(sem responsável)", x.get("setor") or "")]
        r[0] += 1
        r[1] += x.get("situacao") not in CAD.fim
        r[2] += x.get("recuperado") or 0
    a5 = Aba("Divergências por responsável", ["Responsável", "Setor", "Divergências", "Em aberto", "Valor recuperado"], [], inteiros=(2, 3))
    for (nome, setor), (n, ab, rec) in sorted(resp.items(), key=lambda t: -t[1][0]):
        a5.add([nome, setor, n, ab, rec])

    per = (f"de {ini:%d/%m/%Y} " if ini else "") + (f"até {fim:%d/%m/%Y}" if fim else "") or "todo o período"
    media = f"{sum(todos) / len(todos):.0f} dias".replace(".", ",") if todos else "—"
    resumo = (f"{len(divs)} divergências ({per}) • R$ {F.br(te)} encontrados • R$ {F.br(tr)} recuperados"
              f" ({(tr / te * 100 if te else 0):.0f}%)\nTempo médio para resolver: {media} • {len(atrasadas)} passaram do prazo • "
              f"{len(hist)} conferências no histórico")
    top = sorted(porf.items(), key=lambda t: -t[1]["enc"])[:8]
    graf = ("barras", [t[0][:18] for t in top], [("Encontrado", [t[1]["enc"] for t in top]), ("Recuperado", [t[1]["rec"] for t in top])],
            "Encontrado × recuperado por fornecedor") if top else None
    return Resultado(resumo, [a1, a2, a3, a4, a5], grafico=graf, problemas=len(atrasadas))


F_IND = Ferr("indicadores", "Mostra quem mais erra, quanto tempo leva para resolver cada divergência e quanto dinheiro voltou de verdade. "
             "Também conta as conferências por pessoa, setor e mês.",
             ["Escolha o período (ou deixe em branco para ver tudo).", "Clique em «Ver indicadores».",
              "Use as abas e exporte para Excel ou PDF para a reunião."], "Ver indicadores", [
                 C("texto", "de", "De (dia/mês/ano):", "Primeiro dia do período. Em branco: desde o começo.", largura=14),
                 C("texto", "ate", "Até (dia/mês/ano):", "Último dia do período. Em branco: até hoje.", largura=14)],
             indicadores, ["As divergências vêm da tela «Divergências»; as conferências, do histórico.",
                           "O tempo para resolver conta do dia em que a divergência foi registrada até o dia em que foi encerrada.",
                           "O setor de cada pessoa vem de «Usuários e permissões»."], "indicadores_divergencias")
tela_indicadores = F.tela(F_IND)
AJUDA = F.ajuda([F_IND])
