"""Aceita Word (.docx), Excel (.xlsx/.xlsm) e CSV como entrada, além de PDF.

Para a comparação de TEXTO, o arquivo é convertido num PDF intermediário (texto + tabelas), guardado
numa pasta temporária. Assim toda a comparação/correção funciona igual para qualquer formato.
"""
from __future__ import annotations

import atexit
import csv
import html
import os
import shutil
import tempfile

import pymupdf

EXTENSOES = (".pdf", ".docx", ".xlsx", ".xlsm", ".csv", ".xml")
TIPOS_DIALOGO = [("PDF, Word, Excel, CSV ou XML da NF-e", "*.pdf *.docx *.xlsx *.xlsm *.csv *.xml"), ("PDF", "*.pdf"),
                 ("Word", "*.docx"), ("Excel", "*.xlsx *.xlsm"), ("CSV", "*.csv"), ("XML da NF-e", "*.xml")]

_pasta_tmp: str | None = None
_cache: dict[tuple, str] = {}


def _tmp() -> str:
    global _pasta_tmp
    if _pasta_tmp is None:
        _pasta_tmp = tempfile.mkdtemp(prefix="comparadorpdf_")
        atexit.register(shutil.rmtree, _pasta_tmp, True)
    return _pasta_tmp


def verificar(caminho: str) -> None:
    ext = os.path.splitext(caminho)[1].lower()
    if ext == ".doc":
        raise ValueError("Arquivos .doc (Word antigo) não são suportados. Abra no Word e salve como .docx.")
    if ext == ".xls":
        raise ValueError("Arquivos .xls (Excel antigo) não são suportados. Abra no Excel e salve como .xlsx.")
    if ext not in EXTENSOES:
        raise ValueError(f"Formato não suportado: {ext or '(sem extensão)'}. Use PDF, Word (.docx), Excel (.xlsx), CSV ou XML da NF-e.")


# ------------------------------------------------------------------ leitura em ordem (Word)

def blocos_docx(caminho: str):
    """Percorre o .docx na ordem do documento: ('p', texto, é_titulo) ou ('t', grade)."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = Document(caminho)
    for el in d.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(el, d)
            txt = p.text.strip()
            if not txt:
                continue
            estilo = (p.style.name or "").lower() if p.style is not None else ""
            runs = [r for r in p.runs if r.text.strip()]
            negrito = bool(runs) and all(r.bold or (r.style is not None and r.style.font.bold) for r in runs)
            titulo = estilo.startswith(("heading", "título", "titulo", "title")) or (negrito and len(txt) < 80)
            yield ("p", txt, titulo)
        elif tag == "tbl":
            t = Table(el, d)
            grade = []
            for row in t.rows:
                vistos, linha = set(), []
                for cel in row.cells:
                    # células mescladas aparecem repetidas: manter só a primeira ocorrência
                    chave = id(cel._tc)
                    linha.append("" if chave in vistos else cel.text.strip())
                    vistos.add(chave)
                grade.append(linha)
            yield ("t", grade)


def grades_docx(caminho: str):
    """Tabelas do Word como grades (para pedidos)."""
    n = 0
    for b in blocos_docx(caminho):
        if b[0] == "t":
            yield f"Tabela {n + 1}", b[1]
            n += 1


# ------------------------------------------------------------------ conversão para PDF (comparação de texto)

_CSS = """
* { font-family: sans-serif; font-size: 10px; }
h3 { font-size: 12px; margin: 8px 0 2px 0; }
p { margin: 0 0 4px 0; }
table { border-collapse: collapse; margin: 4px 0 8px 0; }
td { border: 1px solid #999999; padding: 2px 4px; }
"""


def _html_tabela(grade) -> str:
    e = html.escape
    linhas = ["<table>"]
    for l in grade:
        if any(str(c).strip() for c in l):
            linhas.append("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in l) + "</tr>")
    linhas.append("</table>")
    return "".join(linhas)


def _html_docx(caminho: str) -> str:
    partes = []
    for b in blocos_docx(caminho):
        if b[0] == "p":
            partes.append(f"<h3>{html.escape(b[1])}</h3>" if b[2] else f"<p>{html.escape(b[1])}</p>")
        else:
            partes.append(_html_tabela(b[1]))
    return "".join(partes)


def _grades_planilha(caminho: str):
    if caminho.lower().endswith(".csv"):
        with open(caminho, "rb") as f:
            bruto = f.read()
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                txt = bruto.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        try:
            dial = csv.Sniffer().sniff(txt[:5000], delimiters=";,\t|")
        except csv.Error:
            dial = csv.excel
            dial.delimiter = ";"
        yield "", list(csv.reader(txt.splitlines(), dial))
        return
    from openpyxl import load_workbook
    wb = load_workbook(caminho, data_only=True)
    for ws in wb.worksheets:
        grade = []
        for row in ws.iter_rows():
            vals = []
            for c in row:
                v = c.value
                if isinstance(v, float) and v.is_integer():
                    v = int(v)
                elif isinstance(v, float):
                    v = f"{v:.2f}".replace(".", ",")
                vals.append("" if v is None else str(v))
            grade.append(vals)
        # remove colunas vazias à direita
        largura = max((max((i + 1 for i, c in enumerate(l) if c), default=0) for l in grade), default=0)
        yield ws.title, [l[:largura] for l in grade]


def _html_planilha(caminho: str) -> str:
    partes = []
    for nome, grade in _grades_planilha(caminho):
        if nome:
            partes.append(f"<h3>{html.escape(nome)}</h3>")
        partes.append(_html_tabela(grade))
    return "".join(partes)


def como_pdf(caminho: str) -> str:
    """Devolve um caminho de PDF com o conteúdo do arquivo (o próprio, se já for PDF)."""
    verificar(caminho)
    ext = os.path.splitext(caminho)[1].lower()
    if ext == ".pdf":
        import ocr
        return ocr.garantir_texto(caminho)   # PDF escaneado -> cópia com OCR
    chave = (os.path.abspath(caminho), os.path.getmtime(caminho))
    if chave in _cache and os.path.exists(_cache[chave]):
        return _cache[chave]
    if ext == ".xml":
        import nfe
        sub = os.path.join(_tmp(), f"x{len(_cache)}")
        os.makedirs(sub, exist_ok=True)
        planilha = nfe.para_xlsx(nfe.ler(caminho), os.path.join(sub, nome_base(caminho) + ".xlsx"))
        corpo = _html_planilha(planilha)
    else:
        corpo = _html_docx(caminho) if ext == ".docx" else _html_planilha(caminho)
    base = os.path.splitext(os.path.basename(caminho))[0]
    sub = os.path.join(_tmp(), str(len(_cache)))
    os.makedirs(sub, exist_ok=True)
    destino = os.path.join(sub, f"{base} ({ext[1:].upper()}).pdf")
    caixa = pymupdf.paper_rect("a4")
    story = pymupdf.Story(html=corpo or "<p>(arquivo sem texto)</p>", user_css=_CSS)
    escritor = pymupdf.DocumentWriter(destino)
    mais = 1
    while mais:
        disp = escritor.begin_page(caixa)
        mais, _ = story.place(caixa + (40, 40, -40, -40))
        story.draw(disp)
        escritor.end_page()
    escritor.close()
    _cache[chave] = destino
    return destino


def nome_base(caminho: str) -> str:
    """Nome do arquivo original sem extensão (para sugerir nomes de saída)."""
    return os.path.splitext(os.path.basename(caminho))[0]
