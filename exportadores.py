"""Exporta o resultado da comparação para Word (.docx) e Excel (.xlsx)."""
from __future__ import annotations

import datetime as _dt
import os

from docx import Document
from docx.enum.text import WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from comparador_core import Resultado, resumo_paginas

FUNDO = {"adicionado": "D6F5DC", "removido": "FBD9D9", "alterado": "FFF1C2"}
COR_TXT_REMOVIDO = RGBColor(0xC0, 0x1E, 0x1E)
COR_TXT_ADICIONADO = RGBColor(0x0E, 0x7A, 0x2C)


def _linhas_resumo(res: Resultado) -> list[tuple[str, str]]:
    c = res.contagem
    return [
        ("Gerado em", f"{_dt.datetime.now():%d/%m/%Y %H:%M}"),
        ("PDF Original (A)", f"{os.path.basename(res.caminho_a)} — {res.paginas_a} pág., {res.total_palavras_a} palavras"),
        ("Nova Versão (B)", f"{os.path.basename(res.caminho_b)} — {res.paginas_b} pág., {res.total_palavras_b} palavras"),
        ("Similaridade", f"{res.similaridade:.1f}%"),
        ("Total de diferenças", str(len(res.diferencas))),
        ("Adicionados", str(c["adicionado"])),
        ("Removidos", str(c["removido"])),
        ("Alterados", str(c["alterado"])),
    ] + [("Páginas" if i == 0 else "Atenção", txt) for i, (txt, _) in enumerate(resumo_paginas(res))]


def _paginas(lst: list[int]) -> str:
    return ",".join(map(str, lst)) or "-"


# ------------------------------------------------------------------ Word

def _sombrear(celula, hex_cor: str) -> None:
    tc_pr = celula._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_cor)
    tc_pr.append(shd)


def gerar_docx(res: Resultado, caminho: str) -> None:
    doc = Document()
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(10.5)
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2)

    doc.add_heading("Relatório de comparação de PDFs", level=0)
    tab = doc.add_table(rows=0, cols=2)
    tab.style = "Light List Accent 1"
    for k, v in _linhas_resumo(res):
        cel = tab.add_row().cells
        cel[0].text, cel[1].text = k, v
        cel[0].paragraphs[0].runs[0].bold = True

    p = doc.add_paragraph()
    p.add_run("\nLegenda: ")
    r = p.add_run("texto removido")
    r.font.strike, r.font.color.rgb = True, COR_TXT_REMOVIDO
    p.add_run("  •  ")
    r = p.add_run("texto adicionado")
    r.font.underline, r.font.color.rgb = True, COR_TXT_ADICIONADO

    # Lista de diferenças
    doc.add_heading("Lista de diferenças", level=1)
    if not res.diferencas:
        doc.add_paragraph("Os documentos têm o mesmo texto. Nenhuma diferença encontrada.")
    else:
        t = doc.add_table(rows=1, cols=6)
        t.style = "Table Grid"
        for cel, txt in zip(t.rows[0].cells, ("#", "Tipo", "Pág. Original (A)", "Pág. Nova Versão (B)", "PDF Original (A)", "Nova Versão (B)")):
            cel.text = txt
            cel.paragraphs[0].runs[0].bold = True
            _sombrear(cel, "D9E2F3")
        for n, d in enumerate(res.diferencas, 1):
            cels = t.add_row().cells
            for cel, txt in zip(cels, (str(n), d.tipo.capitalize(), _paginas(d.paginas_a),
                                       _paginas(d.paginas_b), d.texto_a, d.texto_b)):
                cel.text = txt
                _sombrear(cel, FUNDO.get(d.tipo, "DCE6FB"))
        for i, larg in enumerate((Cm(0.9), Cm(2.2), Cm(1.4), Cm(1.4), Cm(5.6), Cm(5.6))):
            for linha in t.rows:
                linha.cells[i].width = larg

    # Texto completo com marcações (estilo controle de alterações)
    doc.add_page_break()
    doc.add_heading("Texto da nova versão com as alterações marcadas", level=1)
    _texto_marcado(doc, res)
    doc.save(caminho)


def _texto_marcado(doc, res: Resultado) -> None:
    pa, pb = res.palavras_a, res.palavras_b
    # Sequência de (texto, estilo, palavra_b_ou_None)
    tokens: list[tuple[str, str, object]] = []
    for op, i1, i2, j1, j2 in res.opcodes:
        if op in ("delete", "replace"):
            tokens += [(w.texto, "rem", None) for w in pa[i1:i2]]
        if op == "equal":
            tokens += [(w.texto, "eq", w) for w in pb[j1:j2]]
        elif op in ("insert", "replace"):
            tokens += [(w.texto, "add", w) for w in pb[j1:j2]]

    par = None
    chave_ant = None
    pagina_ant = None
    buffer: list[str] = []
    estilo_buf = None

    def descarregar():
        nonlocal buffer
        if buffer and par is not None:
            run = par.add_run(" ".join(buffer) + " ")
            if estilo_buf == "rem":
                run.font.strike, run.font.color.rgb = True, COR_TXT_REMOVIDO
            elif estilo_buf == "add":
                run.font.underline, run.font.color.rgb = True, COR_TXT_ADICIONADO
        buffer = []

    for texto, est, w in tokens:
        if w is not None:
            chave = (w.pagina, w.bloco)
            if chave != chave_ant:
                descarregar()
                if pagina_ant is not None and w.pagina != pagina_ant:
                    par.add_run().add_break(WD_BREAK.PAGE)
                par = doc.add_paragraph()
                chave_ant, pagina_ant = chave, w.pagina
        if par is None:
            par = doc.add_paragraph()
        if est != estilo_buf:
            descarregar()
            estilo_buf = est
        buffer.append(texto)
    descarregar()


# ------------------------------------------------------------------ Excel

def gerar_xlsx(res: Resultado, caminho: str) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    ws["A1"] = "Relatório de comparação de PDFs"
    ws["A1"].font = Font(size=16, bold=True)
    for i, (k, v) in enumerate(_linhas_resumo(res), start=3):
        ws.cell(i, 1, k).font = Font(bold=True)
        ws.cell(i, 2, v)
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 70
    leg = len(_linhas_resumo(res)) + 4
    ws.cell(leg, 1, "Legenda").font = Font(bold=True)
    for k, (tipo, cor) in enumerate(FUNDO.items(), start=1):
        c = ws.cell(leg + k, 1, tipo.capitalize())
        c.fill = PatternFill("solid", fgColor=cor)

    wd = wb.create_sheet("Diferenças")
    cab = ("#", "Tipo", "Pág. Original (A)", "Pág. Nova Versão (B)", "PDF Original (A)", "Nova Versão (B)")
    wd.append(cab)
    for c in wd[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="2F5597")
        c.alignment = Alignment(horizontal="center", vertical="center")
    for n, d in enumerate(res.diferencas, 1):
        wd.append((n, d.tipo.capitalize(), _paginas(d.paginas_a), _paginas(d.paginas_b), d.texto_a, d.texto_b))
        preench = PatternFill("solid", fgColor=FUNDO.get(d.tipo, "DCE6FB"))
        for c in wd[wd.max_row]:
            c.fill = preench
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for i, larg in enumerate((6, 12, 9, 9, 60, 60), start=1):
        wd.column_dimensions[get_column_letter(i)].width = larg
    wd.freeze_panes = "A2"
    wd.auto_filter.ref = f"A1:F{max(wd.max_row, 1)}"
    wb.save(caminho)
