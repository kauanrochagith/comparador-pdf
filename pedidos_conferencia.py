"""Conferência item a item entre dois documentos (pedido, nota, planilha, tabela de preços)
e geração do Excel de conferência + documento corrigido."""
from __future__ import annotations

import csv
import difflib
import os
import shutil
from dataclasses import dataclass, field

import pymupdf

import corretor
from pedidos_extracao import Documento, Item, formatar_como, normalizar

TOL_VALOR = 0.005
TOL_CONTA = 0.02

ST_OK = "OK"
ST_DIV = "Divergente"
ST_FALTA = "Faltando no B"
ST_SOBRA = "A mais no B"


@dataclass
class Linha:
    status: str
    a: Item | None
    b: Item | None
    divergencias: dict = field(default_factory=dict)   # campo -> (valor_a, valor_b)
    obs: list[str] = field(default_factory=list)

    @property
    def codigo(self) -> str:
        return (self.a or self.b).codigo

    @property
    def descricao(self) -> str:
        return (self.a.descricao if self.a and self.a.descricao else (self.b.descricao if self.b else ""))


@dataclass
class Conferencia:
    doc_a: Documento
    doc_b: Documento
    modo: str                     # "completo" | "precos"
    linhas: list[Linha]
    obs_gerais: list[str] = field(default_factory=list)

    def contagem(self) -> dict:
        c = {ST_OK: 0, ST_DIV: 0, ST_FALTA: 0, ST_SOBRA: 0}
        for l in self.linhas:
            c[l.status] += 1
        return c


def _br(v: float | None, casas: int = 2) -> str:
    if v is None:
        return "-"
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _qtd(v: float | None) -> str:
    if v is None:
        return "-"
    return _br(v, 0) if abs(v - round(v)) < 1e-9 else _br(v, 3)


def _chave_codigo(c: str) -> str:
    c = normalizar(c).replace(" ", "")
    return c.lstrip("0") or c


def _parear(itens_a: list[Item], itens_b: list[Item]) -> list[tuple[Item | None, Item | None]]:
    pares: list[tuple[Item | None, Item | None]] = []
    livres_b = list(range(len(itens_b)))
    sem_par_a: list[Item] = []
    # 1) pelo código
    for a in itens_a:
        ka = _chave_codigo(a.codigo) if a.codigo else ""
        idx = next((j for j in livres_b if ka and _chave_codigo(itens_b[j].codigo) == ka), None)
        if idx is not None:
            pares.append((a, itens_b[idx]))
            livres_b.remove(idx)
        else:
            sem_par_a.append(a)
    # 2) pela descrição (quando não há código igual)
    for a in sem_par_a:
        melhor, nota = None, 0.0
        da = normalizar(a.descricao)
        for j in livres_b:
            b = itens_b[j]
            if a.codigo and b.codigo:
                continue     # os dois têm código e são diferentes: não são o mesmo produto
            r = difflib.SequenceMatcher(None, da, normalizar(b.descricao)).ratio() if da else 0
            if r > nota:
                melhor, nota = j, r
        if melhor is not None and nota >= 0.8:
            pares.append((a, itens_b[melhor]))
            livres_b.remove(melhor)
        else:
            pares.append((a, None))
    pares += [(None, itens_b[j]) for j in livres_b]
    return pares


def _verificar_conta(it: Item, rotulo: str) -> str | None:
    if it.qtd is None or it.unit is None or it.total is None or it.total_calculado:
        return None
    certo = round(it.qtd * it.unit, 2)
    if abs(certo - it.total) > TOL_CONTA:
        return f"Conta errada no {rotulo}: {_qtd(it.qtd)} x {_br(it.unit)} = {_br(certo)} (está {_br(it.total)})"
    return None


def conferir(doc_a: Documento, doc_b: Documento, modo: str = "completo") -> Conferencia:
    """doc_a = referência (o correto); doc_b = o documento a conferir."""
    campos = ("unit",) if modo == "precos" else ("qtd", "unit", "total")
    linhas: list[Linha] = []
    for a, b in _parear(doc_a.itens, doc_b.itens):
        if a is None:
            l = Linha(ST_SOBRA, None, b, obs=["Não existe na referência (A)"
                                                + (" — produto fora da tabela de preços" if modo == "precos" else "")])
        elif b is None:
            if modo == "precos":
                continue     # produto da tabela que não foi pedido: normal
            l = Linha(ST_FALTA, a, None, obs=["Item da referência que não está no B"])
        else:
            l = Linha(ST_OK, a, b)
            for c in campos:
                va, vb = getattr(a, c), getattr(b, c)
                if va is None or vb is None:
                    continue
                if abs(va - vb) > (1e-6 if c == "qtd" else TOL_VALOR):
                    l.divergencias[c] = (va, vb)
            if modo == "completo":
                for c in ("marca", "modelo"):
                    va, vb = normalizar(getattr(a, c)), normalizar(getattr(b, c))
                    if va and vb and va != vb:
                        l.divergencias[c] = (getattr(a, c), getattr(b, c))
                if a.descricao and b.descricao and difflib.SequenceMatcher(
                        None, normalizar(a.descricao), normalizar(b.descricao)).ratio() < 0.5:
                    l.obs.append("Descrição bem diferente: confira se é o mesmo produto")
            if l.divergencias:
                l.status = ST_DIV
                nomes = {"qtd": "Quantidade", "unit": "Valor unitário", "total": "Valor total",
                         "marca": "Marca", "modelo": "Modelo"}
                for c, (va, vb) in l.divergencias.items():
                    if c in ("marca", "modelo"):
                        l.obs.append(f"{nomes[c]}: A = {va} | B = {vb}")
                    else:
                        f = _qtd if c == "qtd" else _br
                        l.obs.append(f"{nomes[c]}: A = {f(va)} | B = {f(vb)}")
        if l.b:
            erro = _verificar_conta(l.b, "B")
            if erro:
                l.obs.append(erro)
                if l.status == ST_OK:
                    l.status = ST_DIV
        if l.a and modo == "completo":
            erro = _verificar_conta(l.a, "A")
            if erro:
                l.obs.append(erro + " (a referência também tem erro!)")
        linhas.append(l)

    conf = Conferencia(doc_a, doc_b, modo, linhas)
    for d, rot in ((doc_a, "A"), (doc_b, "B")):
        if d.total_informado is not None and modo == "completo" and abs(d.total_informado - d.soma_itens) > TOL_CONTA:
            conf.obs_gerais.append(f"Total informado no {rot} (R$ {_br(d.total_informado)}) não bate com a soma "
                                   f"dos itens (R$ {_br(d.soma_itens)}).")
        conf.obs_gerais += [f"{rot}: {a}" for a in d.avisos]
    return conf


# ------------------------------------------------------------------ valores corrigidos do B

def valores_corrigidos(conf: Conferencia) -> list[tuple[Item, str, float]]:
    """Lista (item_b, campo, valor_novo) que deixa o B igual à referência e com as contas certas."""
    mudancas: list[tuple[Item, str, float]] = []
    for l in conf.linhas:
        if not l.b:
            continue
        novo = {c: getattr(l.b, c) for c in ("qtd", "unit", "total")}
        for c, (va, _vb) in l.divergencias.items():
            if c in novo:
                novo[c] = va
        if novo["qtd"] is not None and novo["unit"] is not None and l.b.total is not None \
                and not l.b.total_calculado:
            novo["total"] = round(novo["qtd"] * novo["unit"], 2)
        for c, v in novo.items():
            antigo = getattr(l.b, c)
            if v is not None and antigo is not None and abs(v - antigo) > 1e-9:
                mudancas.append((l.b, c, v))
        for c in ("marca", "modelo"):           # textos: a referência manda
            if c in l.divergencias:
                mudancas.append((l.b, c, l.divergencias[c][0]))
    return mudancas


def _novo_total_b(conf: Conferencia, mudancas, faltantes=(), removidos=()) -> float:
    ajuste = {id(it): {} for it, _, _ in mudancas}
    for it, c, v in mudancas:
        ajuste[id(it)][c] = v
    soma = 0.0
    ids_rem = {id(x) for x in removidos}
    for it in [x for x in conf.doc_b.itens if id(x) not in ids_rem] + list(faltantes):
        aj = ajuste.get(id(it), {})
        t = aj.get("total", it.total)
        if t is None:
            t = aj.get("qtd", it.qtd or 0) * aj.get("unit", it.unit or 0)
        soma += t
    return round(soma, 2)


def itens_faltantes(conf: Conferencia) -> list[Item]:
    return [l.a for l in conf.linhas if l.status == ST_FALTA and l.a is not None]


def itens_sobrando(conf: Conferencia) -> list[Item]:
    return [l.b for l in conf.linhas if l.status == ST_SOBRA and l.b is not None]


# ------------------------------------------------------------------ documento corrigido

def gerar_corrigido(conf: Conferencia, destino: str, destacar: bool = True, incluir_faltantes: bool = True,
                    remover_sobras: bool = False) -> int:
    """Gera a versão corrigida do documento B no mesmo formato dele.
    Corrige valores e (opcional) inclui os itens que faltavam. Retorna o nº de alterações."""
    mudancas = valores_corrigidos(conf)
    faltantes = itens_faltantes(conf) if incluir_faltantes else []
    sobras = itens_sobrando(conf) if remover_sobras else []
    ids = {id(x) for x in sobras}
    mudancas = [m for m in mudancas if id(m[0]) not in ids]
    doc_b = conf.doc_b
    total_novo = _novo_total_b(conf, mudancas, faltantes, sobras)
    if doc_b.tipo == "pdf":
        return _corrigir_pdf(conf, mudancas, faltantes, total_novo, destino, destacar, sobras)
    if doc_b.tipo == "xlsx":
        return _corrigir_xlsx(doc_b, mudancas, faltantes, destino, destacar, sobras)
    if doc_b.tipo == "docx":
        return _corrigir_docx(doc_b, mudancas, faltantes, total_novo, destino, destacar, sobras)
    return _corrigir_csv(doc_b, mudancas, faltantes, destino, sobras)


def _corrigir_pdf(conf: Conferencia, mudancas, faltantes, total_novo, destino, destacar, sobras=()) -> int:
    import tempfile

    import relatorio
    doc_b = conf.doc_b
    doc = pymupdf.open(doc_b.caminho)
    por_pag: dict[int, list] = {}
    dicts: dict[int, dict] = {}
    alvos = [(it.origem.get(c), it.texto.get(c), c, v) for it, c, v in mudancas]
    if doc_b.total_origem and doc_b.total_informado is not None and abs(total_novo - doc_b.total_informado) > 1e-9:
        alvos.append((doc_b.total_origem, doc_b.total_texto, "total", total_novo))
    for origem, texto, campo, valor in alvos:
        if not origem or origem[0] != "pdf":
            continue
        _, num, rect = origem
        if num not in dicts:
            dicts[num] = doc[num].get_text("dict")
        span = corretor._span_em(dicts[num], pymupdf.Point(rect.x0 + 1, (rect.y0 + rect.y1) / 2))
        texto_puro = isinstance(valor, str)
        novo_txt = valor if texto_puro else formatar_como(valor, texto, campo)
        prefixo_r = (texto or "").upper().startswith("R$") and not texto_puro
        if prefixo_r:   # o "R$" é uma palavra separada no PDF: trocar só o número
            novo_txt = novo_txt.replace("R$ ", "").replace("R$", "")
        por_pag.setdefault(num, []).append(corretor._Troca(
            rect_apagar=pymupdf.Rect(rect), origem=pymupdf.Point(rect.x0, span["origin"][1] if span else rect.y1 - 2),
            texto=novo_txt, tamanho=span["size"] if span else rect.height * 0.8,
            cor=corretor._cor_int(span["color"]) if span else (0, 0, 0),
            fonte=corretor._fonte_base14(span["font"], span["flags"]) if span else "helv",
            largura_max=rect.width * 1.6, direita=not texto_puro))
    for num, trocas in por_pag.items():
        corretor._aplicar_trocas(doc[num], trocas, destacar)
    n = sum(len(t) for t in por_pag.values())
    for it in sobras:   # apaga a linha inteira do item que não existe na referência
        rects = [o[2] for o in it.origem.values() if o[0] == "pdf"]
        if not rects:
            continue
        num = next(o[1] for o in it.origem.values() if o[0] == "pdf")
        y0, y1 = min(r.y0 for r in rects), max(r.y1 for r in rects)
        pg = doc[num]
        import ocr
        fill, imagens = ocr.opcoes_redacao(doc)
        if ocr.eh_escaneado(doc):   # texto está na imagem: cobre a faixa inteira da linha
            pg.add_redact_annot(pymupdf.Rect(pg.rect.x0, y0 - 1.5, pg.rect.x1, y1 + 1.5), fill=fill)
        for w in pg.get_text("words"):
            if y0 <= (w[1] + w[3]) / 2 <= y1:
                pg.add_redact_annot(pymupdf.Rect(w[:4]), fill=fill)
        pg.apply_redactions(images=imagens, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        if destacar:
            a = pg.add_text_annot(pymupdf.Point(max(min(r.x0 for r in rects) - 16, 2), y0),
                                  f"Item removido (não consta na referência): {it.codigo} {it.descricao}", icon="Note")
            a.update()
        n += 1
    if faltantes:
        # Página anexa com os itens que faltavam (não dá para abrir espaço na tabela de um PDF)
        linhas = [relatorio.LinhaOut([it.codigo, it.descricao, _qtd(it.qtd), _br(it.unit), _br(it.total)],
                                     relatorio.VERDE if destacar else None) for it in faltantes]
        secoes = [relatorio.Secao("Itens incluídos (faltavam neste documento)",
                                  ["Código", "Descrição", "Qtd", "Valor unit.", "Valor total"], linhas,
                                  contar_pessoas=True, rotulo_total="item",
                                  texto=f"Os itens abaixo constam na referência ({conf.doc_a.nome}) e não estavam "
                                        f"neste documento.")]
        secoes.append(relatorio.Secao(None, [], [], texto=f"Total do documento corrigido (com os itens incluídos): "
                                                          f"R$ {_br(total_novo)}"))
        with tempfile.TemporaryDirectory() as tmp:
            anexo = os.path.join(tmp, "anexo.pdf")
            relatorio.gerar_pdf(anexo, "Anexo da correção", [f"Documento: {doc_b.nome}"], secoes)
            with pymupdf.open(anexo) as a:
                doc.insert_pdf(a)
        n += len(faltantes)
    doc.save(destino, garbage=3, deflate=True)
    doc.close()
    return n


def _colunas_b(doc_b: Documento, tipo: str) -> tuple[object, dict, int]:
    """(aba, {campo: coluna}, última linha de item) do documento B planilha."""
    cols, aba, ultima = {}, None, 0
    # colunas pelo cabeçalho (pega também colunas de fórmula sem valor salvo, como o Total)
    for campo, nome in doc_b.colunas.items():
        if nome in doc_b.cabecalhos:
            cols[campo] = doc_b.cabecalhos.index(nome) + (1 if tipo == "xlsx" else 0)
    for it in doc_b.itens:
        for campo, o in it.origem.items():
            if o[0] != tipo:
                continue
            if tipo == "xlsx":
                aba = o[1]
                cols.setdefault(campo, o[3])
                ultima = max(ultima, o[2])
            else:
                cols.setdefault(campo, o[2])
                ultima = max(ultima, o[1])
    return aba, cols, ultima


def _corrigir_xlsx(doc_b: Documento, mudancas, faltantes, destino, destacar, sobras=()) -> int:
    import re
    from copy import copy

    from openpyxl import load_workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import PatternFill

    shutil.copyfile(doc_b.caminho, destino)
    wb = load_workbook(destino)
    n = 0
    for it, campo, valor in mudancas:
        o = it.origem.get(campo)
        if not o or o[0] != "xlsx":
            continue
        _, aba, linha, col = o
        cel = wb[aba].cell(linha, col)
        if isinstance(cel.value, str) and cel.value.startswith("="):
            continue      # fórmula: o Excel recalcula sozinho
        antes = cel.value
        cel.value = valor
        if destacar:
            cel.fill = PatternFill("solid", fgColor="FFF2A8")
            cel.comment = Comment(f"Corrigido pelo GoDocs. Antes: {antes}", "GoDocs")
        n += 1

    aba, cols, ultima = _colunas_b(doc_b, "xlsx")
    for it in sobras:   # limpa a linha (apagar a linha quebraria fórmulas de outras células)
        linhas_it = {o[2] for o in it.origem.values() if o[0] == "xlsx"}
        for r in linhas_it:
            for c in range(1, wb[aba].max_column + 1):
                wb[aba].cell(r, c).value = None
            if destacar:
                wb[aba].cell(r, 1).value = "(item removido: não consta na referência)"
        n += 1
    if faltantes and aba:
        ws = wb[aba]
        maxc = max(ws.max_column, max(cols.values()))
        livre = all(ws.cell(r, c).value in (None, "") for r in range(ultima + 1, ultima + len(faltantes) + 1)
                    for c in range(1, maxc + 1))
        verde = PatternFill("solid", fgColor="D6F5DC")
        if livre:
            destino_ws, r0 = ws, ultima + 1
        else:   # há conteúdo logo abaixo (ex.: linha de total): não empurrar linhas para não quebrar fórmulas
            destino_ws = wb.create_sheet("Itens incluídos")
            for campo, c in cols.items():
                destino_ws.cell(1, c, doc_b.colunas.get(campo, campo))
            destino_ws.cell(1, maxc + 1, "Observação")
            r0 = 2
        for k, it in enumerate(faltantes):
            r = r0 + k
            for campo, c in cols.items():
                modelo = ws.cell(ultima, c)
                valor = getattr(it, campo)
                if isinstance(modelo.value, str) and modelo.value.startswith("=") and destino_ws is ws:
                    valor = re.sub(rf"(?<=[A-Z]){ultima}(?!\d)", str(r), modelo.value)   # copia a fórmula
                elif campo == "codigo" and isinstance(modelo.value, (int, float)) and str(valor).isdigit():
                    valor = int(valor)
                cel = destino_ws.cell(r, c, valor)
                if destino_ws is ws and modelo.has_style:
                    cel.font, cel.border, cel.alignment = copy(modelo.font), copy(modelo.border), copy(modelo.alignment)
                    cel.number_format = modelo.number_format
                if destacar:
                    cel.fill = verde
            if destacar:
                destino_ws.cell(r, min(cols.values())).comment = Comment(
                    "Item incluído pelo GoDocs: faltava neste documento.", "GoDocs")
            if destino_ws is not ws:
                destino_ws.cell(r, maxc + 1, "Faltava no documento: incluir na tabela principal")
        n += len(faltantes)
    wb.save(destino)
    return n


def _corrigir_docx(doc_b: Documento, mudancas, faltantes, total_novo, destino, destacar, sobras=()) -> int:
    from copy import deepcopy

    from docx import Document as _Docx
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.table import _Row

    d = _Docx(doc_b.caminho)
    tabelas = d.tables

    def sombrear(cel, cor):
        pr = cel._tc.get_or_add_tcPr()
        for velho in pr.findall(qn("w:shd")):
            pr.remove(velho)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), cor)
        pr.append(shd)

    def escrever(cel, txt, cor=None):
        p = cel.paragraphs[0]
        if p.runs:
            p.runs[0].text = txt
            for r in p.runs[1:]:
                r.text = ""
        else:
            p.add_run(txt)
        for extra in cel.paragraphs[1:]:
            for r in extra.runs:
                r.text = ""
        if cor:
            sombrear(cel, cor)

    n = 0
    for it, campo, valor in mudancas:
        o = it.origem.get(campo)
        if not o or o[0] != "docx":
            continue
        _, ti, r, c = o
        cel = tabelas[ti].rows[r].cells[c]
        novo = valor if isinstance(valor, str) else formatar_como(valor, cel.text, campo)
        escrever(cel, novo, "FFF2A8" if destacar else None)
        n += 1

    # total escrito num parágrafo ("Total do pedido: R$ ...")
    if doc_b.total_origem and doc_b.total_origem[0] == "docxp" and doc_b.total_informado is not None \
            and abs(total_novo - doc_b.total_informado) > 1e-9:
        _, i, num = doc_b.total_origem
        for run in d.paragraphs[i].runs:
            if num in run.text:
                run.text = run.text.replace(num, formatar_como(total_novo, num, "total"))
                break

    remover = [tabelas[o[1]].rows[o[2]]._tr for it in sobras for o in it.origem.values() if o[0] == "docx"]
    remover = list({id(t): t for t in remover}.values())

    if faltantes:
        origens = [o for it in doc_b.itens for o in it.origem.values() if o[0] == "docx"]
        if origens:
            ti = origens[0][1]
            ultima = max(o[2] for o in origens if o[1] == ti)
            tabela = tabelas[ti]
            modelo = tabela.rows[ultima]._tr
            cols = {campo: doc_b.cabecalhos.index(nome) for campo, nome in doc_b.colunas.items()
                    if nome in doc_b.cabecalhos}
            anterior = modelo
            for it in faltantes:
                novo_tr = deepcopy(modelo)
                anterior.addnext(novo_tr)
                anterior = novo_tr
                linha = _Row(novo_tr, tabela)
                for cel in linha.cells:
                    escrever(cel, "", "D6F5DC" if destacar else None)
                for campo, c in cols.items():
                    v = getattr(it, campo)
                    if v is None or c >= len(linha.cells):
                        continue
                    modelo_txt = tabela.rows[ultima].cells[c].text
                    txt = formatar_como(v, modelo_txt, campo) if campo in ("qtd", "unit", "total") else str(v)
                    escrever(linha.cells[c], txt)
                n += 1
    for tr in remover:
        tr.getparent().remove(tr)
        n += 1
    d.save(destino)
    return n


def _corrigir_csv(doc_b: Documento, mudancas, faltantes, destino, sobras=()) -> int:
    with open(doc_b.caminho, "rb") as f:
        bruto = f.read()
    enc = "utf-8-sig"
    try:
        txt = bruto.decode(enc)
    except UnicodeDecodeError:
        enc, txt = "cp1252", bruto.decode("cp1252")
    try:
        dialeto = csv.Sniffer().sniff(txt[:5000], delimiters=";,\t|")
    except csv.Error:
        dialeto = csv.excel
        dialeto.delimiter = ";"
    linhas = list(csv.reader(txt.splitlines(), dialeto))
    n = 0
    for it, campo, valor in mudancas:
        o = it.origem.get(campo)
        if o and o[0] == "csv":
            _, r, c = o
            linhas[r][c] = valor if isinstance(valor, str) else formatar_como(valor, linhas[r][c], campo)
            n += 1
    _, cols, ultima = _colunas_b(doc_b, "csv")
    if faltantes and cols:
        largura = max(len(linhas[ultima]), max(cols.values()) + 1)
        novas = []
        for it in faltantes:
            nova = [""] * largura
            for campo, c in cols.items():
                v = getattr(it, campo)
                if v is None:
                    continue
                nova[c] = formatar_como(v, linhas[ultima][c], campo) if campo in ("qtd", "unit", "total") else str(v)
            novas.append(nova)
        linhas[ultima + 1:ultima + 1] = novas
        n += len(faltantes)
    remover = {o[1] for it in sobras for o in it.origem.values() if o[0] == "csv"}
    if remover:
        n += len(sobras)
        linhas = [l for i, l in enumerate(linhas) if i not in remover]
    with open(destino, "w", newline="", encoding=enc) as f:
        csv.writer(f, delimiter=dialeto.delimiter).writerows(linhas)
    return n


# ------------------------------------------------------------------ Excel de conferência

def gerar_excel_conferencia(conf: Conferencia, destino: str) -> None:
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    MOEDA = '"R$" #,##0.00'
    QTD = '#,##0.000'
    cor_status = {ST_OK: "D6F5DC", ST_DIV: "FFF1C2", ST_FALTA: "FBD9D9", ST_SOBRA: "DDE7FF"}
    cab_fill = PatternFill("solid", fgColor="2F5597")
    cab_font = Font(bold=True, color="FFFFFF")
    fino = Side(style="thin", color="BFBFBF")
    borda = Border(left=fino, right=fino, top=fino, bottom=fino)

    wb = Workbook()

    # ---------------- Conferência
    ws = wb.active
    ws.title = "Conferência"
    cab = ["Status", "Código", "Descrição", "Qtd A", "Qtd B", "Dif. Qtd", "Unit. A", "Unit. B", "Dif. Unit.",
           "Total A", "Total B", "Dif. Total", "Conta B (Qtd x Unit.)", "Conta B confere?", "Observações"]
    ws.append(cab)
    for c in ws[1]:
        c.fill, c.font, c.border = cab_fill, cab_font, borda
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 30
    for l in conf.linhas:
        a, b = l.a, l.b
        ws.append([l.status, l.codigo, l.descricao,
                   a.qtd if a else None, b.qtd if b else None, None,
                   a.unit if a else None, b.unit if b else None, None,
                   a.total if a else None, b.total if b else None, None, None, None,
                   " • ".join(l.obs)])
        r = ws.max_row
        ws[f"F{r}"] = f'=IF(AND(ISNUMBER(D{r}),ISNUMBER(E{r})),E{r}-D{r},"")'
        ws[f"I{r}"] = f'=IF(AND(ISNUMBER(G{r}),ISNUMBER(H{r})),H{r}-G{r},"")'
        ws[f"L{r}"] = f'=IF(AND(ISNUMBER(J{r}),ISNUMBER(K{r})),K{r}-J{r},"")'
        ws[f"M{r}"] = f'=IF(AND(ISNUMBER(E{r}),ISNUMBER(H{r})),ROUND(E{r}*H{r},2),"")'
        ws[f"N{r}"] = f'=IF(AND(ISNUMBER(K{r}),ISNUMBER(M{r})),IF(ABS(K{r}-M{r})<0.02,"OK","ERRO"),"")'
        for c in ws[r]:
            c.border = borda
            c.alignment = Alignment(vertical="top", wrap_text=c.column in (3, 15))
        ws[f"A{r}"].fill = PatternFill("solid", fgColor=cor_status[l.status])
        for col in "DE":
            v = ws[f"{col}{r}"].value
            ws[f"{col}{r}"].number_format = QTD if isinstance(v, float) and not v.is_integer() else "#,##0"
        ws[f"F{r}"].number_format = "General"
        for col in "GHIJKLM":
            ws[f"{col}{r}"].number_format = MOEDA
    ult = ws.max_row
    tot = ult + 1
    ws[f"C{tot}"] = "TOTAIS"
    for col in "JKLM":
        ws[f"{col}{tot}"] = f"=SUM({col}2:{col}{ult})"
        ws[f"{col}{tot}"].number_format = MOEDA
    for c in ws[tot]:
        c.font = Font(bold=True)
        c.border = borda
    # destaque automático das diferenças (continua funcionando se ela editar os valores)
    vermelho = PatternFill("solid", fgColor="F8B4B4")
    for col in "FIL":
        ws.conditional_formatting.add(f"{col}2:{col}{ult}", FormulaRule(
            formula=[f'AND(ISNUMBER({col}2),ABS({col}2)>0.004)'], fill=vermelho, font=Font(bold=True, color="9C0006")))
    ws.conditional_formatting.add(f"N2:N{ult}", FormulaRule(formula=['N2="ERRO"'], fill=vermelho))
    for i, larg in enumerate((15, 12, 38, 9, 9, 9, 12, 12, 11, 13, 13, 12, 14, 11, 60), start=1):
        ws.column_dimensions[get_column_letter(i)].width = larg
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:O{ult}"

    # ---------------- Resumo
    rs = wb.create_sheet("Resumo", 0)
    rs["A1"] = "Conferência de pedidos"
    rs["A1"].font = Font(size=16, bold=True)
    rs["A2"] = "Tabela de preços (A) x documento (B)" if conf.modo == "precos" else "Referência (A) x documento conferido (B)"
    linhas_res = [
        ("A (referência)", conf.doc_a.nome, None),
        ("B (conferido)", conf.doc_b.nome, None),
        ("Itens lidos em A", len(conf.doc_a.itens), None),
        ("Itens lidos em B", len(conf.doc_b.itens), None),
        ("Itens OK", f"=COUNTIF('Conferência'!A2:A{ult},\"{ST_OK}\")", None),
        ("Itens divergentes", f"=COUNTIF('Conferência'!A2:A{ult},\"{ST_DIV}\")", None),
        ("Faltando no B", f"=COUNTIF('Conferência'!A2:A{ult},\"{ST_FALTA}\")", None),
        ("A mais no B", f"=COUNTIF('Conferência'!A2:A{ult},\"{ST_SOBRA}\")", None),
        ("Soma dos itens A", f"='Conferência'!J{tot}", MOEDA),
        ("Soma dos itens B", f"='Conferência'!K{tot}", MOEDA),
        ("Diferença (B - A)", "=B13-B12", MOEDA),
        ("Total informado no documento A", conf.doc_a.total_informado, MOEDA),
        ("Total informado no documento B", conf.doc_b.total_informado, MOEDA),
    ]
    for i, (k, v, fmt) in enumerate(linhas_res, start=4):
        rs.cell(i, 1, k).font = Font(bold=True)
        c = rs.cell(i, 2, v if v is not None else "-")
        if fmt:
            c.number_format = fmt
    rs.conditional_formatting.add("B14", FormulaRule(formula=["ABS(B14)>0.004"], fill=vermelho))
    r = 4 + len(linhas_res) + 1
    if conf.obs_gerais:
        rs.cell(r, 1, "Atenção").font = Font(bold=True, color="9C0006")
        for o in conf.obs_gerais:
            r += 1
            rs.cell(r, 1, o)
        r += 1
    rs.cell(r + 1, 1, "Legenda").font = Font(bold=True)
    for k, (st, cor) in enumerate(cor_status.items(), start=r + 2):
        rs.cell(k, 1, st).fill = PatternFill("solid", fgColor=cor)
    rs.column_dimensions["A"].width = 34
    rs.column_dimensions["B"].width = 50

    # ---------------- Itens de cada documento (com conta conferida por fórmula)
    for d, nome in ((conf.doc_a, "Itens A"), (conf.doc_b, "Itens B")):
        wi = wb.create_sheet(nome)
        wi.append(["Código", "Descrição", "Marca", "Modelo", "Unidade", "Qtd", "Unit.", "Total",
                   "Qtd x Unit.", "Confere?", "Página/linha no original"])
        for c in wi[1]:
            c.fill, c.font = cab_fill, cab_font
        for it in d.itens:
            wi.append([it.codigo, it.descricao, it.marca, it.modelo, it.unidade, it.qtd, it.unit, it.total,
                       None, None, it.pagina])
            r = wi.max_row
            wi[f"I{r}"] = f'=IF(AND(ISNUMBER(F{r}),ISNUMBER(G{r})),ROUND(F{r}*G{r},2),"")'
            wi[f"J{r}"] = f'=IF(AND(ISNUMBER(H{r}),ISNUMBER(I{r})),IF(ABS(H{r}-I{r})<0.02,"OK","ERRO"),"")'
            wi[f"F{r}"].number_format = QTD if it.qtd is not None and not float(it.qtd).is_integer() else "#,##0"
            for col in "GHI":
                wi[f"{col}{r}"].number_format = MOEDA
        u = wi.max_row
        wi[f"G{u + 1}"] = "Soma:"
        wi[f"H{u + 1}"] = f"=SUM(H2:H{u})"
        wi[f"H{u + 1}"].number_format = MOEDA
        wi[f"H{u + 1}"].font = Font(bold=True)
        wi.conditional_formatting.add(f"J2:J{u}", FormulaRule(formula=['J2="ERRO"'], fill=vermelho))
        for i, larg in enumerate((12, 40, 14, 14, 8, 9, 12, 13, 13, 10, 12), start=1):
            wi.column_dimensions[get_column_letter(i)].width = larg
        wi.freeze_panes = "A2"
        wi.auto_filter.ref = f"A1:K{u}"

    wb.active = 0
    wb.save(destino)


def nome_sugerido(caminho: str, sufixo: str, ext: str | None = None) -> str:
    base, e = os.path.splitext(os.path.basename(caminho))
    return f"{base}_{sufixo}{ext or e}"


# ------------------------------------------------------------------ arquivo de DIFERENÇAS (PDF / Word / Excel)

def secoes_diferencas(conf: Conferencia):
    import relatorio as R
    secoes = []
    div = [l for l in conf.linhas if l.status == ST_DIV]
    if div:
        secoes.append(R.Secao("Itens com divergência", ["Código", "Descrição", "Qtd A", "Qtd B", "Unit. A", "Unit. B",
                                                         "Total A", "Total B", "O que está diferente"],
                              [R.LinhaOut([l.codigo, l.descricao, _qtd(l.a.qtd), _qtd(l.b.qtd), _br(l.a.unit),
                                           _br(l.b.unit), _br(l.a.total), _br(l.b.total), " • ".join(l.obs)], R.AMARELO)
                               for l in div], contar_pessoas=True, rotulo_total="item"))
    falta = [l for l in conf.linhas if l.status == ST_FALTA]
    if falta:
        secoes.append(R.Secao("Itens que faltam no documento B", ["Código", "Descrição", "Qtd", "Valor unit.", "Valor total"],
                              [R.LinhaOut([l.codigo, l.descricao, _qtd(l.a.qtd), _br(l.a.unit), _br(l.a.total)], R.VERMELHO)
                               for l in falta], contar_pessoas=True, rotulo_total="item", alerta=True))
    sobra = [l for l in conf.linhas if l.status == ST_SOBRA]
    if sobra:
        secoes.append(R.Secao("Itens a mais no documento B (não constam na referência)",
                              ["Código", "Descrição", "Qtd", "Valor unit.", "Valor total"],
                              [R.LinhaOut([l.codigo, l.descricao, _qtd(l.b.qtd), _br(l.b.unit), _br(l.b.total)], R.LILAS)
                               for l in sobra], contar_pessoas=True, rotulo_total="item"))
    tot = [("Soma dos itens", _br(conf.doc_a.soma_itens), _br(conf.doc_b.soma_itens)),
           ("Total informado no documento", _br(conf.doc_a.total_informado), _br(conf.doc_b.total_informado))]
    secoes.append(R.Secao("Totais", ["", "A (referência)", "B (conferido)"],
                          [R.LinhaOut(list(t), None if t[1] == t[2] else R.AMARELO) for t in tot]))
    if conf.obs_gerais:
        secoes.append(R.Secao("Atenção", ["Observação"], [R.LinhaOut([o], R.VERMELHO) for o in conf.obs_gerais], alerta=True))
    if not (div or falta or sobra):
        secoes.insert(0, R.Secao("Nenhuma diferença: todos os itens conferem.", [], []))
    return secoes


def gerar_diferencas(conf: Conferencia, destino: str) -> None:
    import relatorio as R
    ext = destino.lower().rsplit(".", 1)[-1]
    if ext == "xlsx":
        gerar_excel_conferencia(conf, destino)
        return
    c = conf.contagem()
    sub = [f"A (referência): {conf.doc_a.nome}  •  B (conferido): {conf.doc_b.nome}  •  "
           f"{'Só preços' if conf.modo == 'precos' else 'Conferência completa'}",
           f"{c[ST_OK]} OK, {c[ST_DIV]} divergente(s), {c[ST_FALTA]} faltando no B, {c[ST_SOBRA]} a mais no B"]
    (R.gerar_docx if ext == "docx" else R.gerar_pdf)(destino, "Diferenças entre os documentos", sub,
                                                     secoes_diferencas(conf))
