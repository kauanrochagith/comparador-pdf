"""Gera uma versão CORRIGIDA de um PDF.

Duas correções (podem ser combinadas):
  1. Referência: onde o texto do PDF alvo difere do PDF de referência, a linha recebe o texto da referência.
  2. Cálculos: expressões como "1 + 1 = 3" têm o resultado recalculado e trocado.
"""
from __future__ import annotations

import ast
import operator
import re
from dataclasses import dataclass

import pymupdf

import comparador_core as core

DESTAQUE = (0.55, 0.95, 0.55)


@dataclass
class Correcao:
    tipo: str        # "referência" | "cálculo"
    pagina: int      # 1-based
    antes: str
    depois: str


@dataclass
class _Troca:
    rect_apagar: pymupdf.Rect
    origem: pymupdf.Point
    texto: str
    tamanho: float
    cor: tuple
    fonte: str
    largura_max: float
    direita: bool = False   # alinhar pela borda direita (números em tabelas)


# ------------------------------------------------------------------ utilidades de fonte/escrita

def _fonte_base14(nome: str, flags: int = 0) -> str:
    n = nome.lower()
    negrito = "bold" in n or "black" in n or bool(flags & 16)
    if "courier" in n or "mono" in n or "consol" in n:
        return "cobo" if negrito else "cour"
    if "times" in n or "serif" in n and "sans" not in n or "georgia" in n or "garamond" in n:
        return "tibo" if negrito else "tiro"
    return "hebo" if negrito else "helv"


def _cor_int(c: int) -> tuple:
    return ((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255


def _span_em(pagina_dict: dict, ponto: pymupdf.Point) -> dict | None:
    """Encontra o span (com origem, tamanho, cor, fonte) que contém o ponto."""
    melhor, dist = None, 1e9
    for b in pagina_dict["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                r = pymupdf.Rect(s["bbox"])
                if ponto in r:
                    return s
                d = abs(r.y0 + r.height / 2 - ponto.y) + max(0, r.x0 - ponto.x, ponto.x - r.x1)
                if d < dist:
                    melhor, dist = s, d
    return melhor


def _aplicar_trocas(pagina: pymupdf.Page, trocas: list[_Troca], destacar: bool) -> None:
    if not trocas:
        return
    import ocr
    fill, imagens = ocr.opcoes_redacao(pagina.parent)
    for t in trocas:
        r = pymupdf.Rect(t.rect_apagar)
        if fill:   # escaneado: o texto antigo está na imagem -> cobre com folga
            folga = r.height * 0.15
            pagina.add_redact_annot(pymupdf.Rect(r.x0 - folga, r.y0 - folga, r.x1 + folga, r.y1 + folga), fill=fill)
            continue
        encolhe = r.height * 0.2  # não atingir linhas vizinhas
        pagina.add_redact_annot(pymupdf.Rect(r.x0, r.y0 + encolhe, r.x1, r.y1 - encolhe), fill=fill)
    pagina.apply_redactions(images=imagens, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
    for t in trocas:
        if not t.texto:
            continue
        tam = t.tamanho
        larg = pymupdf.get_text_length(t.texto, fontname=t.fonte, fontsize=tam)
        if larg > t.largura_max > 0:
            tam *= t.largura_max / larg
            larg = t.largura_max
        x = t.rect_apagar.x1 - larg if t.direita else t.origem.x
        pagina.insert_text((x, t.origem.y), t.texto, fontsize=tam, fontname=t.fonte, color=t.cor)
        if destacar:
            r = pymupdf.Rect(x, t.origem.y - tam * 0.95, x + larg, t.origem.y + tam * 0.25)
            a = pagina.add_highlight_annot(r)
            a.set_colors(stroke=DESTAQUE)
            a.set_info(title="GoDocs", content="Corrigido")
            a.update()


# ------------------------------------------------------------------ 1) correção por referência

class _Diff:
    def __init__(self, pa, pb):
        import difflib
        self.palavras_a, self.palavras_b = pa, pb
        self.opcodes = difflib.SequenceMatcher(None, [p.texto for p in pa], [p.texto for p in pb],
                                               autojunk=False).get_opcodes()


def _palavras_pagina(pagina: pymupdf.Page) -> list:
    out = []
    for x0, y0, x1, y1, t, b, l, _ in pagina.get_text("words", sort=True):
        out.extend(core.dividir_palavra(pagina.number, pymupdf.Rect(x0, y0, x1, y1), t, b, l))
    return out


def _corrigir_por_referencia(doc: pymupdf.Document, pa: list, pb: list, destacar: bool) -> list[Correcao]:
    """pa = palavras da referência, pb = palavras do documento a corrigir (páginas de `doc`)."""
    res = _Diff(pa, pb)
    if not any(op != "equal" for op, *_ in res.opcodes):
        return []

    def chave(p: core.Palavra):
        return (p.pagina, p.bloco, p.linha)

    textos_linha: dict[tuple, list] = {}
    palavras_linha: dict[tuple, list[core.Palavra]] = {}
    for p in pb:
        palavras_linha.setdefault(chave(p), []).append(p)
    sujas: set[tuple] = set()

    for op, i1, i2, j1, j2 in res.opcodes:
        if op == "equal":
            for k in range(i2 - i1):
                textos_linha.setdefault(chave(pb[j1 + k]), []).append(pa[i1 + k])
        elif op == "replace":
            textos_linha.setdefault(chave(pb[j1]), []).extend(pa[i1:i2])
            sujas.update(chave(p) for p in pb[j1:j2])
        elif op == "delete":
            if not pb:
                continue
            alvo = pb[j1 - 1] if j1 > 0 else pb[j1]
            textos_linha.setdefault(chave(alvo), []).extend(pa[i1:i2])
            sujas.add(chave(alvo))
        elif op == "insert":
            sujas.update(chave(p) for p in pb[j1:j2])

    correcoes: list[Correcao] = []
    por_pagina: dict[int, list[_Troca]] = {}
    dicts: dict[int, dict] = {}
    for k in sorted(sujas):
        num = k[0]
        pal = palavras_linha[k]
        antes = core.juntar(pal)
        depois = core.juntar(textos_linha.get(k, []))
        if antes == depois:
            continue
        pagina = doc[num]
        if num not in dicts:
            dicts[num] = pagina.get_text("dict")
        r = pymupdf.Rect(pal[0].rect)
        for p in pal[1:]:
            r.include_rect(p.rect)
        span = _span_em(dicts[num], pymupdf.Point(pal[0].rect.x0 + 1, (pal[0].rect.y0 + pal[0].rect.y1) / 2))
        tamanho = span["size"] if span else r.height * 0.8
        base_y = span["origin"][1] if span else r.y1 - r.height * 0.2
        por_pagina.setdefault(num, []).append(_Troca(
            rect_apagar=r, origem=pymupdf.Point(r.x0, base_y), texto=depois, tamanho=tamanho,
            cor=_cor_int(span["color"]) if span else (0, 0, 0),
            fonte=_fonte_base14(span["font"], span["flags"]) if span else "helv",
            largura_max=max(r.width, pagina.rect.width - r.x0 - 36)))
        correcoes.append(Correcao("referência", num + 1, antes, depois))

    for num, trocas in por_pagina.items():
        _aplicar_trocas(doc[num], trocas, destacar)
    return correcoes


# ------------------------------------------------------------------ 2) correção de cálculos

_NUM = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?"
_OP = r"[-+x×X*/÷:]"
_RE_CONTA = re.compile(rf"(?<![\w.,])((?:{_NUM})(?:\s*{_OP}\s*(?:{_NUM}))+)\s*=\s*(-?(?:{_NUM}))(?![\w])")
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def _para_numero(txt: str) -> float:
    if "," in txt:
        txt = txt.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", txt):
        txt = txt.replace(".", "")
    return float(txt)


def _avaliar(expr: str) -> float | None:
    partes = re.findall(rf"{_NUM}|{_OP}", expr)
    py = []
    for t in partes:
        if re.fullmatch(_NUM, t):
            py.append(repr(_para_numero(t)))
        else:
            py.append({"x": "*", "X": "*", "×": "*", "÷": "/", ":": "/"}.get(t, t))
    try:
        arv = ast.parse(" ".join(py), mode="eval")
    except SyntaxError:
        return None

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        raise ValueError
    try:
        return ev(arv)
    except (ValueError, ZeroDivisionError):
        return None


def _formatar(valor: float, modelo_expr: str, modelo_res: str) -> str:
    # Padrão brasileiro (vírgula), a menos que o texto já use ponto como decimal (ex.: 2.5)
    sem_milhar = re.sub(r"\d{1,3}(?:\.\d{3})+", "0", modelo_expr + " " + modelo_res)
    usa_virgula = "," in modelo_expr or "," in modelo_res or not re.search(r"\d\.\d", sem_milhar)
    casas = 0
    for n in re.findall(_NUM, modelo_expr + " " + modelo_res):
        m = re.search(r"[.,](\d+)$", n)
        if m and not re.fullmatch(r"\d{1,3}(?:\.\d{3})+", n):
            casas = max(casas, len(m.group(1)))
    if abs(valor - round(valor)) < 1e-9 and casas == 0:
        txt = str(int(round(valor)))
    else:
        txt = f"{valor:.4f}".rstrip("0").rstrip(".") if casas == 0 else f"{valor:.{casas}f}"
        if usa_virgula:
            txt = txt.replace(".", ",")
    if re.search(r"\d\.\d{3}(?!\d)", modelo_expr) and usa_virgula:  # milhar no padrão BR
        inteiro, _, dec = txt.partition(",")
        neg = inteiro.startswith("-")
        inteiro = f"{int(inteiro.lstrip('-')):,}".replace(",", ".")
        txt = ("-" if neg else "") + inteiro + ("," + dec if dec else "")
    return txt


def _corrigir_calculos(doc: pymupdf.Document, destacar: bool) -> list[Correcao]:
    correcoes: list[Correcao] = []
    for pagina in doc:
        trocas: list[_Troca] = []
        for b in pagina.get_text("rawdict")["blocks"]:
            for l in b.get("lines", []):
                chars = [(c, s) for s in l["spans"] for c in s["chars"]]
                texto = "".join(c["c"] for c, _ in chars)
                for m in _RE_CONTA.finditer(texto):
                    expr, escrito = m.group(1), m.group(2)
                    certo = _avaliar(expr)
                    if certo is None:
                        continue
                    try:
                        if abs(_para_numero(escrito.lstrip("-")) * (-1 if escrito.startswith("-") else 1) - certo) < 1e-9:
                            continue
                    except ValueError:
                        continue
                    novo = _formatar(certo, expr, escrito)
                    ini, fim = m.start(2), m.end(2)
                    r = pymupdf.Rect(chars[ini][0]["bbox"])
                    for c, _ in chars[ini + 1:fim]:
                        r.include_rect(c["bbox"])
                    span = chars[ini][1]
                    trocas.append(_Troca(
                        rect_apagar=r, origem=pymupdf.Point(chars[ini][0]["origin"]), texto=novo,
                        tamanho=span["size"], cor=_cor_int(span["color"]),
                        fonte=_fonte_base14(span["font"], span["flags"]),
                        largura_max=max(r.width, pagina.rect.width - r.x0 - 36)))
                    correcoes.append(Correcao("cálculo", pagina.number + 1, m.group(0),
                                              f"{expr} = {novo}"))
        _aplicar_trocas(pagina, trocas, destacar)
    return correcoes


# ------------------------------------------------------------------ API

def corrigir(caminho_alvo: str, caminho_ref: str | None = None, corrigir_contas: bool = True,
             destacar: bool = False, incluir_faltantes: bool = True,
             remover_sobras: bool = False) -> tuple[pymupdf.Document, list[Correcao]]:
    """Devolve (documento corrigido em memória, lista de correções).

    Com referência: as páginas são alinhadas; o texto é corrigido página com página, as páginas que
    faltam no alvo são inseridas na posição certa e (opcional) as que só existem no alvo são removidas.
    """
    import paginas

    doc = pymupdf.open(caminho_alvo)
    correcoes: list[Correcao] = []
    pares = []
    if caminho_ref:
        pares = paginas.alinhar(caminho_ref, caminho_alvo)
        with pymupdf.open(caminho_ref) as ref:
            for p in pares:
                if p.tipo == "alterada":
                    correcoes += _corrigir_por_referencia(doc, _palavras_pagina(ref[p.a]),
                                                          _palavras_pagina(doc[p.b]), destacar)
    if corrigir_contas:
        correcoes += _corrigir_calculos(doc, destacar)

    precisa_montar = any((p.tipo == "falta_no_b" and incluir_faltantes) or (p.tipo == "so_no_b" and remover_sobras)
                         for p in pares)
    if precisa_montar:
        novo = pymupdf.open()
        with pymupdf.open(caminho_ref) as ref:
            for p in pares:
                if p.b is not None:
                    if p.tipo == "so_no_b" and remover_sobras:
                        correcoes.append(Correcao("página removida", p.b + 1,
                                                  "página que não existe na referência", "(removida)"))
                        continue
                    novo.insert_pdf(doc, from_page=p.b, to_page=p.b)
                elif incluir_faltantes:
                    novo.insert_pdf(ref, from_page=p.a, to_page=p.a)
                    pg = novo[novo.page_count - 1]
                    if destacar:
                        r = pymupdf.Rect(pg.rect.x0 + 10, pg.rect.y0 + 6, pg.rect.x0 + 330, pg.rect.y0 + 22)
                        a = pg.add_freetext_annot(r, f"Página incluída: faltava (página {p.a + 1} da referência)",
                                                  fontsize=9, text_color=(0, 0.35, 0), fill_color=DESTAQUE)
                        a.update()
                    correcoes.append(Correcao("página incluída", novo.page_count, "(página faltando)",
                                              f"página {p.a + 1} da referência"))
        doc.close()
        doc = novo
    return doc, correcoes


def salvar_pdf(doc: pymupdf.Document, caminho: str) -> None:
    doc.save(caminho, garbage=3, deflate=True)


def salvar_docx(doc: pymupdf.Document, caminho: str) -> None:
    """Texto do documento corrigido em Word (um parágrafo por bloco, quebra de página entre páginas)."""
    from docx import Document
    from docx.enum.text import WD_BREAK
    from docx.shared import Pt

    w = Document()
    w.styles["Normal"].font.name = "Arial"
    w.styles["Normal"].font.size = Pt(11)
    for i, pagina in enumerate(doc):
        if i:
            w.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        # Agrupa palavras pela linha visual (o texto corrigido pode estar guardado fora de ordem no PDF)
        linhas: list[list] = []
        for wd in sorted(pagina.get_text("words"), key=lambda x: ((x[1] + x[3]) / 2, x[0])):
            meio = (wd[1] + wd[3]) / 2
            if linhas and abs(linhas[-1][0] - meio) < (wd[3] - wd[1]) * 0.5:
                linhas[-1][1].append(wd)
            else:
                linhas.append([meio, [wd]])
        for _, ws in linhas:
            w.add_paragraph(" ".join(x[4] for x in sorted(ws, key=lambda x: x[0])))
    w.save(caminho)


def salvar_xlsx_correcoes(correcoes: list[Correcao], caminho: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Correções"
    ws.append(("#", "Tipo", "Página", "Antes (errado)", "Depois (corrigido)"))
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="2F5597")
    for n, c in enumerate(correcoes, 1):
        ws.append((n, c.tipo.capitalize(), c.pagina, c.antes, c.depois))
        for cel in ws[ws.max_row]:
            cel.alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(ws.max_row, 4).fill = PatternFill("solid", fgColor="FBD9D9")
        ws.cell(ws.max_row, 5).fill = PatternFill("solid", fgColor="D6F5DC")
    for col, larg in zip("ABCDE", (6, 14, 9, 55, 55)):
        ws.column_dimensions[col].width = larg
    ws.freeze_panes = "A2"
    wb.save(caminho)
