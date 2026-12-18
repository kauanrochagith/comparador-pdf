"""Gerador de relatórios comum (PDF e Word) a partir de seções com tabelas coloridas."""
from __future__ import annotations

import html
from dataclasses import dataclass, field

import pymupdf

VERDE, AMARELO, LILAS, VERMELHO, CINZA = "D6F5DC", "FFF1C2", "DDE7FF", "FBD9D9", "EEEEEE"


@dataclass
class LinhaOut:
    valores: list
    cor: str | None = None
    cores_celula: dict = field(default_factory=dict)


@dataclass
class Secao:
    titulo: str | None
    cabecalho: list[str]
    linhas: list[LinhaOut]
    contar_pessoas: bool = False
    colunas_x: list[int] = field(default_factory=list)
    alerta: bool = False
    rotulo_total: str = "pessoa"          # "pessoa" -> "(3 pessoas)"; "item" -> "(3 itens)"
    texto: str | None = None              # parágrafo opcional antes da tabela


def _plural(n: int, rot: str) -> str:
    if rot == "item":
        return f"{n} {'item' if n == 1 else 'itens'}"
    return f"{n} {rot}{'' if n == 1 else 's'}"


_CSS = """
* { font-family: sans-serif; }
h1 { font-size: 17px; margin: 0 0 4px 0; }
h2 { font-size: 13px; color: #ffffff; background-color: #2F5597; padding: 4px 6px; margin: 14px 0 0 0; }
h2.alerta { background-color: #9C0006; }
h2.simples { color: #000000; background-color: #ffffff; padding: 0; }
.sub { font-size: 9px; color: #555555; margin: 0 0 2px 0; }
.txt { font-size: 9px; margin: 4px 0 0 0; }
table { border-collapse: collapse; width: 100%; font-size: 9px; margin-top: 4px; }
th { background-color: #D9E2F3; text-align: left; padding: 3px; border: 1px solid #BFBFBF; }
th.simples { background-color: #ffffff; }
td { padding: 3px; border: 1px solid #BFBFBF; }
td.x, th.x { text-align: center; }
.tot { font-size: 9px; font-weight: bold; margin: 2px 0 0 0; }
"""


def _html(titulo: str, subtitulo: list[str], secoes: list[Secao], simples: bool) -> str:
    e = html.escape
    partes = [f"<h1>{e(titulo)}</h1>"] + [f"<p class='sub'>{e(s)}</p>" for s in subtitulo if s]
    for s in secoes:
        if s.titulo:
            cls = "simples" if simples else ("alerta" if s.alerta else "")
            qtd = f" ({_plural(len(s.linhas), s.rotulo_total)})" if s.contar_pessoas else ""
            partes.append(f"<h2 class='{cls}'>{e(s.titulo)}{qtd}</h2>")
        if s.texto:
            partes.append(f"<p class='txt'>{e(s.texto)}</p>")
        if not s.cabecalho:
            continue
        ths = "".join(f"<th class='{'x' if i in s.colunas_x else ''}{' simples' if simples else ''}'>{e(h)}</th>"
                      for i, h in enumerate(s.cabecalho))
        partes.append(f"<table><tr>{ths}</tr>")
        for lo in s.linhas:
            tds = []
            for i, v in enumerate(lo.valores):
                cor = None if simples else (lo.cores_celula.get(i) or lo.cor)
                st = f" style='background-color: #{cor}'" if cor else ""
                tds.append(f"<td class='{'x' if i in s.colunas_x else ''}'{st}>{e('' if v is None else str(v))}</td>")
            partes.append("<tr>" + "".join(tds) + "</tr>")
        partes.append("</table>")
        if s.colunas_x:
            tot = ", ".join(f"{s.cabecalho[i]}: {sum(1 for lo in s.linhas if lo.valores[i] == 'X')}" for i in s.colunas_x)
            partes.append(f"<p class='tot'>Pessoas por tópico — {e(tot)}</p>")
        elif s.contar_pessoas and not s.titulo:
            partes.append(f"<p class='tot'>Total: {_plural(len(s.linhas), s.rotulo_total)}</p>")
    return "".join(partes)


def gerar_pdf(destino: str, titulo: str, subtitulo: list[str], secoes: list[Secao], simples: bool = False) -> None:
    ncols = max([len(s.cabecalho) for s in secoes] + [1])
    caixa = pymupdf.paper_rect("a4-l" if ncols > 5 else "a4")
    area = caixa + (36, 36, -36, -40)
    story = pymupdf.Story(html=_html(titulo, subtitulo, secoes, simples), user_css=_CSS)
    escritor = pymupdf.DocumentWriter(destino)
    mais = 1
    while mais:
        disp = escritor.begin_page(caixa)
        mais, _ = story.place(area)
        story.draw(disp)
        escritor.end_page()
    escritor.close()
    doc = pymupdf.open(destino)
    for i, pg in enumerate(doc, 1):
        pg.insert_text((pg.rect.width - 90, pg.rect.height - 18), f"Página {i} de {doc.page_count}",
                       fontsize=8, color=(0.4, 0.4, 0.4))
    doc.saveIncr()
    doc.close()


def gerar_docx(destino: str, titulo: str, subtitulo: list[str], secoes: list[Secao], simples: bool = False) -> None:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    def sombrear(cel, cor):
        pr = cel._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), cor)
        pr.append(shd)

    d = Document()
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(10)
    sec = d.sections[0]
    if max([len(s.cabecalho) for s in secoes] + [1]) > 5:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = sec.page_height, sec.page_width
    sec.left_margin = sec.right_margin = Cm(1.8)
    d.add_heading(titulo, level=0)
    p = d.add_paragraph("\n".join(s for s in subtitulo if s))
    for run in p.runs:
        run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        run.font.size = Pt(9)
    for s in secoes:
        if s.titulo:
            qtd = f"  ({_plural(len(s.linhas), s.rotulo_total)})" if s.contar_pessoas else ""
            h = d.add_heading(s.titulo + qtd, level=1)
            if s.alerta and not simples:
                for run in h.runs:
                    run.font.color.rgb = RGBColor(0x9C, 0x00, 0x06)
        if s.texto:
            d.add_paragraph(s.texto)
        if not s.cabecalho:
            continue
        t = d.add_table(rows=1, cols=len(s.cabecalho))
        t.style = "Table Grid"
        for i, (cel, txt) in enumerate(zip(t.rows[0].cells, s.cabecalho)):
            cel.text = txt
            cel.paragraphs[0].runs[0].bold = True
            if not simples:
                sombrear(cel, "D9E2F3")
            if i in s.colunas_x:
                cel.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        for lo in s.linhas:
            cels = t.add_row().cells
            for i, (cel, v) in enumerate(zip(cels, lo.valores)):
                cel.text = "" if v is None else str(v)
                cor = lo.cores_celula.get(i) or lo.cor
                if cor and not simples:
                    sombrear(cel, cor)
                if i in s.colunas_x:
                    cel.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        if s.colunas_x:
            tot = ", ".join(f"{s.cabecalho[i]}: {sum(1 for lo in s.linhas if lo.valores[i] == 'X')}" for i in s.colunas_x)
            d.add_paragraph(f"Pessoas por tópico — {tot}").runs[0].bold = True
        elif s.contar_pessoas and not s.titulo:
            d.add_paragraph(f"Total: {_plural(len(s.linhas), s.rotulo_total)}").runs[0].bold = True
    d.save(destino)


def gerar_xlsx_simples(destino: str, titulo: str, subtitulo: list[str], secoes: list[Secao]) -> None:
    """Excel genérico (uma aba) a partir das seções — usado quando não há planilha específica."""
    from openpyxl import Workbook
    from openpyxl.styles import Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as L

    fino = Side(style="thin", color="BFBFBF")
    borda = Border(left=fino, right=fino, top=fino, bottom=fino)
    wb = Workbook()
    ws = wb.active
    ws.title = "Relatório"
    ws.cell(1, 1, titulo).font = Font(size=15, bold=True)
    r = 2
    for s in subtitulo:
        ws.cell(r, 1, s).font = Font(color="666666")
        r += 1
    r += 1
    larg: dict[int, int] = {}
    for s in secoes:
        if s.titulo:
            ws.cell(r, 1, s.titulo).font = Font(bold=True, color="9C0006" if s.alerta else "2F5597", size=12)
            r += 1
        if s.texto:
            ws.cell(r, 1, s.texto)
            r += 1
        if not s.cabecalho:
            continue
        for c, h in enumerate(s.cabecalho, 1):
            cel = ws.cell(r, c, h)
            cel.font, cel.fill, cel.border = Font(bold=True), PatternFill("solid", fgColor="D9E2F3"), borda
            larg[c] = max(larg.get(c, 0), len(h) + 4)
        r += 1
        for lo in s.linhas:
            for c, v in enumerate(lo.valores, 1):
                cel = ws.cell(r, c, v)
                cel.border = borda
                cor = lo.cores_celula.get(c - 1) or lo.cor
                if cor:
                    cel.fill = PatternFill("solid", fgColor=cor)
                larg[c] = max(larg.get(c, 0), min(len(str(v or "")) + 3, 60))
            r += 1
        r += 1
    for c, w in larg.items():
        ws.column_dimensions[L(c)].width = max(w, 10)
    wb.save(destino)
