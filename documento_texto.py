"""Documento de texto: representação simples + leitura/gravação em Word (.docx), PDF, HTML, TXT e ODT.

Representação:
    {"config": {...}, "blocos": [
        {"tipo": "par", "estilo": "normal|titulo|t1|t2|t3|citacao", "al": "left|center|right|justify",
         "lista": None|"marcador"|"numero", "recuo": 0, "runs": [{"t": "texto", "b": bool, "i": bool, "u": bool,
         "s": bool, "sup": bool, "sub": bool, "fam": str|None, "tam": float|None, "cor": "#rrggbb"|None,
         "marca": "#rrggbb"|None}]},
        {"tipo": "tabela", "linhas": [[str]], "cabecalho": bool},
        {"tipo": "imagem", "dados": bytes, "largura_cm": float},
        {"tipo": "quebra"}]}
"""
from __future__ import annotations

import html
import io
import os
import shutil
import subprocess
import tempfile

TAMANHOS = {"A4": (21.0, 29.7), "Carta": (21.59, 27.94), "Ofício": (21.59, 35.56)}
ESTILOS = {  # estilo: (fonte, tamanho, negrito, itálico, cor, espaço antes, espaço depois)
    "normal": ("Calibri", 11, False, False, "#000000", 0, 6),
    "titulo": ("Calibri Light", 26, False, False, "#111827", 0, 10),
    "t1": ("Calibri Light", 16, True, False, "#1e3a8a", 14, 4),
    "t2": ("Calibri Light", 13, True, False, "#1e40af", 10, 3),
    "t3": ("Calibri", 12, True, False, "#1e40af", 8, 2),
    "citacao": ("Calibri", 11, False, True, "#4b5563", 6, 6),
}
NOMES_ESTILO = {"normal": "Normal", "titulo": "Título", "t1": "Título 1", "t2": "Título 2", "t3": "Título 3",
                "citacao": "Citação"}
_DOCX_ESTILO = {"normal": "Normal", "titulo": "Title", "t1": "Heading 1", "t2": "Heading 2", "t3": "Heading 3",
                "citacao": "Quote"}


def config_padrao() -> dict:
    return {"tamanho": "A4", "orientacao": "retrato", "margens": [2.5, 2.5, 3.0, 2.0], "cabecalho": "",
            "rodape": "", "numerar": True}


def novo() -> dict:
    return {"config": config_padrao(), "blocos": [paragrafo("")]}


def paragrafo(texto: str = "", estilo: str = "normal", al: str = "left", lista=None, recuo: int = 0,
              **fmt) -> dict:
    return {"tipo": "par", "estilo": estilo, "al": al, "lista": lista, "recuo": recuo,
            "runs": [run(texto, **fmt)] if texto else []}


def run(t: str, **fmt) -> dict:
    r = {"t": t, "b": False, "i": False, "u": False, "s": False, "sup": False, "sub": False, "fam": None,
         "tam": None, "cor": None, "marca": None}
    r.update(fmt)
    return r


def tamanho_pagina(cfg: dict) -> tuple[float, float]:
    w, h = TAMANHOS.get(cfg.get("tamanho", "A4"), TAMANHOS["A4"])
    return (h, w) if cfg.get("orientacao") == "paisagem" else (w, h)


def texto_puro(doc: dict) -> str:
    linhas = []
    num = 0
    for b in doc["blocos"]:
        if b["tipo"] == "par":
            t = "".join(r["t"] for r in b["runs"])
            if b.get("lista") == "numero":
                num += 1
                t = f"{num}. {t}"
            else:
                num = 0
                if b.get("lista") == "marcador":
                    t = f"• {t}"
            linhas.append("    " * b.get("recuo", 0) + t)
        elif b["tipo"] == "tabela":
            num = 0
            linhas += ["\t".join(l) for l in b["linhas"]]
        elif b["tipo"] == "quebra":
            linhas.append("\f")
    return "\n".join(linhas)


# ====================================================================== Word (.docx)
_MARCAS = {  # cor do marca-texto -> índice do Word (o Word só aceita uma paleta fixa)
    "YELLOW": (255, 255, 0), "BRIGHT_GREEN": (0, 255, 0), "TURQUOISE": (0, 255, 255), "PINK": (255, 0, 255),
    "BLUE": (0, 0, 255), "RED": (255, 0, 0), "DARK_BLUE": (0, 0, 128), "TEAL": (0, 128, 128),
    "GREEN": (0, 128, 0), "VIOLET": (128, 0, 128), "DARK_RED": (128, 0, 0), "DARK_YELLOW": (128, 128, 0),
    "GRAY_50": (128, 128, 128), "GRAY_25": (192, 192, 192), "BLACK": (0, 0, 0),
}


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _marca_word(cor: str):
    from docx.enum.text import WD_COLOR_INDEX
    r, g, b = _rgb(cor)
    nome = min(_MARCAS, key=lambda k: sum((x - y) ** 2 for x, y in zip(_MARCAS[k], (r, g, b))))
    return getattr(WD_COLOR_INDEX, nome)


def _campo_pagina(par):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    for tipo, texto in (("begin", None), (None, "PAGE"), ("end", None)):
        r = OxmlElement("w:r")
        if tipo:
            f = OxmlElement("w:fldChar")
            f.set(qn("w:fldCharType"), tipo)
            r.append(f)
        else:
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = texto
            r.append(it)
        par._p.append(r)


def salvar_docx(doc: dict, destino: str) -> None:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    cfg = doc.get("config") or config_padrao()
    d = Document()
    sec = d.sections[0]
    w, h = tamanho_pagina(cfg)
    sec.orientation = WD_ORIENT.LANDSCAPE if cfg.get("orientacao") == "paisagem" else WD_ORIENT.PORTRAIT
    sec.page_width, sec.page_height = Cm(w), Cm(h)
    sup, inf, esq, dir_ = cfg.get("margens", [2.5, 2.5, 3, 2])
    sec.top_margin, sec.bottom_margin, sec.left_margin, sec.right_margin = Cm(sup), Cm(inf), Cm(esq), Cm(dir_)
    if cfg.get("cabecalho"):
        sec.header.paragraphs[0].text = cfg["cabecalho"]
    if cfg.get("rodape") or cfg.get("numerar"):
        p = sec.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if cfg.get("rodape"):
            p.add_run(cfg["rodape"] + ("   ·   Página " if cfg.get("numerar") else ""))
        elif cfg.get("numerar"):
            p.add_run("Página ")
        if cfg.get("numerar"):
            _campo_pagina(p)
    al = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT,
          "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}
    primeiro = True
    for b in doc["blocos"]:
        if b["tipo"] == "par":
            estilo = _DOCX_ESTILO.get(b.get("estilo", "normal"), "Normal")
            if b.get("lista") == "marcador":
                estilo = "List Bullet"
            elif b.get("lista") == "numero":
                estilo = "List Number"
            if primeiro and not b["runs"] and len(doc["blocos"]) > 1:
                pass
            p = d.add_paragraph(style=estilo)
            p.alignment = al.get(b.get("al", "left"))
            if b.get("recuo"):
                p.paragraph_format.left_indent = Cm(1.25 * b["recuo"] + (0.63 if b.get("lista") else 0))
            for r in b["runs"]:
                if not r["t"]:
                    continue
                rr = p.add_run(r["t"])
                f = rr.font
                f.bold = r.get("b") or None
                f.italic = r.get("i") or None
                f.underline = r.get("u") or None
                f.strike = r.get("s") or None
                f.superscript = r.get("sup") or None
                f.subscript = r.get("sub") or None
                if r.get("fam"):
                    f.name = r["fam"]
                if r.get("tam"):
                    f.size = Pt(float(r["tam"]))
                if r.get("cor"):
                    f.color.rgb = RGBColor(*_rgb(r["cor"]))
                if r.get("marca"):
                    f.highlight_color = _marca_word(r["marca"])
        elif b["tipo"] == "tabela":
            linhas = b["linhas"] or [[""]]
            ncol = max(len(l) for l in linhas)
            t = d.add_table(rows=len(linhas), cols=ncol)
            t.style = "Table Grid"
            for i, l in enumerate(linhas):
                for j in range(ncol):
                    cel = t.cell(i, j)
                    cel.text = l[j] if j < len(l) else ""
                    if i == 0 and b.get("cabecalho", True):
                        for rr in cel.paragraphs[0].runs:
                            rr.font.bold = True
        elif b["tipo"] == "imagem":
            d.add_picture(io.BytesIO(b["dados"]), width=Cm(b.get("largura_cm", 10)))
        elif b["tipo"] == "quebra":
            d.add_page_break()
        primeiro = False
    d.save(destino)


def ler_docx(caminho: str) -> dict:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = Document(caminho)
    cfg = config_padrao()
    try:
        sec = d.sections[0]
        cfg["orientacao"] = "paisagem" if sec.page_width > sec.page_height else "retrato"
        w = min(sec.page_width, sec.page_height).cm
        h = max(sec.page_width, sec.page_height).cm
        cfg["tamanho"] = min(TAMANHOS, key=lambda k: abs(TAMANHOS[k][0] - w) + abs(TAMANHOS[k][1] - h))
        cfg["margens"] = [round(x.cm, 2) for x in (sec.top_margin, sec.bottom_margin, sec.left_margin,
                                                    sec.right_margin)]
        cfg["cabecalho"] = "\n".join(p.text for p in sec.header.paragraphs if p.text).strip()
        rod = "\n".join(p.text for p in sec.footer.paragraphs if p.text).strip()
        cfg["numerar"] = "PAGE" in sec.footer._element.xml
        cfg["rodape"] = rod.replace("Página", "").strip(" ·") if cfg["numerar"] else rod
    except Exception:  # noqa: BLE001
        pass
    al = {WD_ALIGN_PARAGRAPH.CENTER: "center", WD_ALIGN_PARAGRAPH.RIGHT: "right",
          WD_ALIGN_PARAGRAPH.JUSTIFY: "justify"}
    estilo_de = {"title": "titulo", "heading 1": "t1", "heading 2": "t2", "heading 3": "t3", "quote": "citacao",
                 "título": "titulo", "título 1": "t1", "título 2": "t2", "título 3": "t3", "citação": "citacao"}
    blocos = []
    for el in d.element.body.iterchildren():
        if el.tag == qn("w:tbl"):
            t = Table(el, d)
            blocos.append({"tipo": "tabela", "cabecalho": True,
                           "linhas": [[c.text for c in r.cells] for r in t.rows]})
            continue
        if el.tag != qn("w:p"):
            continue
        p = Paragraph(el, d)
        nome = (p.style.name if p.style is not None else "Normal").lower()
        lista = "numero" if "list number" in nome else ("marcador" if "list" in nome or
                                                        el.find(".//" + qn("w:numPr")) is not None else None)
        recuo = 0
        if p.paragraph_format.left_indent:
            recuo = max(int(round((p.paragraph_format.left_indent.cm - (0.63 if lista else 0)) / 1.25)), 0)
        bloco = {"tipo": "par", "estilo": estilo_de.get(nome, "normal"), "al": al.get(p.alignment, "left"),
                 "lista": lista, "recuo": recuo, "runs": []}
        for r in p.runs:
            fotos = r._element.findall(".//" + qn("a:blip"))
            quebra = any(br.get(qn("w:type")) == "page" for br in r._element.findall(qn("w:br")))
            if r.text:
                f = r.font
                cor = None
                try:
                    if f.color is not None and f.color.type is not None and f.color.rgb is not None:
                        cor = "#" + str(f.color.rgb).lower()
                except (AttributeError, ValueError):
                    cor = None
                marca = None
                if f.highlight_color is not None:
                    nome_m = str(f.highlight_color).split(".")[-1].split(" ")[0]
                    if nome_m in _MARCAS:
                        marca = "#%02x%02x%02x" % _MARCAS[nome_m]
                bloco["runs"].append(run(r.text, b=bool(f.bold), i=bool(f.italic), u=bool(f.underline),
                                         s=bool(f.strike), sup=bool(f.superscript), sub=bool(f.subscript),
                                         fam=f.name, tam=f.size.pt if f.size else None, cor=cor, marca=marca))
            for blip in fotos:
                rid = blip.get(qn("r:embed"))
                try:
                    dados = d.part.related_parts[rid].blob
                except KeyError:
                    continue
                if bloco["runs"]:
                    blocos.append(bloco)
                    bloco = dict(bloco, runs=[])
                larg = 10.0
                ext = r._element.find(".//" + qn("wp:extent"))
                if ext is not None:
                    larg = int(ext.get("cx")) / 360000
                blocos.append({"tipo": "imagem", "dados": dados, "largura_cm": round(larg, 2)})
            if quebra:
                if bloco["runs"]:
                    blocos.append(bloco)
                    bloco = dict(bloco, runs=[])
                blocos.append({"tipo": "quebra"})
        if bloco["runs"] or not (blocos and blocos[-1]["tipo"] in ("imagem", "quebra")):
            blocos.append(bloco)
    return {"config": cfg, "blocos": blocos or [paragrafo("")]}


def ler_txt(caminho: str) -> dict:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(caminho, encoding=enc) as f:
                texto = f.read()
            break
        except UnicodeDecodeError:
            continue
    blocos = []
    for parte in texto.split("\f"):
        if blocos:
            blocos.append({"tipo": "quebra"})
        blocos += [paragrafo(l) for l in parte.split("\n")]
    return {"config": config_padrao(), "blocos": blocos or [paragrafo("")]}


def salvar_txt(doc: dict, destino: str) -> None:
    with open(destino, "w", encoding="utf-8-sig") as f:
        f.write(texto_puro(doc))


# ====================================================================== HTML e PDF
def _familia_css(fam: str | None) -> str:
    f = (fam or "").lower()
    if any(x in f for x in ("times", "georgia", "cambria", "garamond", "book")):
        return "serif"
    if any(x in f for x in ("courier", "consolas", "mono")):
        return "monospace"
    return "sans-serif"


def _run_html(r: dict, base_fam: str) -> str:
    t = html.escape(r["t"]).replace("\t", "&nbsp;&nbsp;&nbsp;&nbsp;")
    estilo = []
    if r.get("fam") and _familia_css(r["fam"]) != _familia_css(base_fam):
        estilo.append(f"font-family:{_familia_css(r['fam'])}")
    if r.get("tam"):
        estilo.append(f"font-size:{float(r['tam']):.1f}pt")
    if r.get("cor"):
        estilo.append(f"color:{r['cor']}")
    if r.get("marca"):
        estilo.append(f"background-color:{r['marca']}")
    dec = [x for x, k in (("underline", "u"), ("line-through", "s")) if r.get(k)]
    if dec:
        estilo.append("text-decoration:" + " ".join(dec))
    if r.get("b"):
        t = f"<b>{t}</b>"
    if r.get("i"):
        t = f"<i>{t}</i>"
    if r.get("sup"):
        t = f"<sup>{t}</sup>"
    if r.get("sub"):
        t = f"<sub>{t}</sub>"
    return f'<span style="{";".join(estilo)}">{t}</span>' if estilo else t


def blocos_html(blocos: list, imagens: dict | None = None, largura_util_cm: float = 16.0) -> str:
    """HTML (para exportar e para gerar o PDF). imagens recebe {nome: bytes} das figuras."""
    partes = []
    num = 0
    for k, b in enumerate(blocos):
        if b["tipo"] == "par":
            fam, tam, neg, ita, cor, antes, depois = ESTILOS.get(b.get("estilo", "normal"), ESTILOS["normal"])
            css = [f"font-family:{_familia_css(fam)}", f"font-size:{tam}pt", f"color:{cor}",
                   f"margin-top:{antes}pt", f"margin-bottom:{depois}pt",
                   f"text-align:{b.get('al', 'left')}"]
            if neg:
                css.append("font-weight:bold")
            if ita:
                css.append("font-style:italic")
            recuo = b.get("recuo", 0) * 1.25 + (0.63 if b.get("lista") else 0) + \
                (1.0 if b.get("estilo") == "citacao" else 0)
            if recuo:
                css.append(f"margin-left:{recuo:.2f}cm")
            prefixo = ""
            if b.get("lista") == "numero":
                num += 1
                prefixo = f"{num}.&nbsp;&nbsp;"
            else:
                num = 0
                if b.get("lista") == "marcador":
                    prefixo = "•&nbsp;&nbsp;"
            corpo = "".join(_run_html(r, fam) for r in b["runs"]) or "&nbsp;"
            partes.append(f'<p style="{";".join(css)}">{prefixo}{corpo}</p>')
        elif b["tipo"] == "tabela":
            num = 0
            linhas = []
            for i, l in enumerate(b["linhas"]):
                tag = "th" if i == 0 and b.get("cabecalho", True) else "td"
                cels = "".join(f'<{tag} style="border:1px solid #444;padding:3px 6px;text-align:left">'
                               f"{html.escape(c) or '&nbsp;'}</{tag}>" for c in l)
                linhas.append(f"<tr>{cels}</tr>")
            partes.append('<table style="border-collapse:collapse;width:100%;margin:6pt 0;font-family:sans-serif;'
                          f'font-size:10pt">{"".join(linhas)}</table>')
        elif b["tipo"] == "imagem":
            nome = f"img{k}.png"
            if imagens is not None:
                imagens[nome] = b["dados"]
            larg = min(b.get("largura_cm", 10), largura_util_cm)
            partes.append(f'<p style="margin:4pt 0"><img src="{nome}" width="{larg / 2.54 * 72:.0f}"/></p>')
        elif b["tipo"] == "quebra":
            partes.append("<!--QUEBRA-->")
    return "\n".join(partes)


def salvar_html(doc: dict, destino: str) -> None:
    import base64
    imagens: dict = {}
    corpo = blocos_html(doc["blocos"], imagens)
    for nome, dados in imagens.items():
        corpo = corpo.replace(f'src="{nome}"', f'src="data:image/png;base64,{base64.b64encode(dados).decode()}"')
    corpo = corpo.replace("<!--QUEBRA-->", '<div style="page-break-after:always"></div>')
    with open(destino, "w", encoding="utf-8") as f:
        f.write(f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Documento</title></head>'
                f'<body style="max-width:21cm;margin:2cm auto;font-family:Calibri,Arial,sans-serif">{corpo}'
                f"</body></html>")


def _png(dados: bytes) -> bytes:
    """Garante PNG (o PDF aceita qualquer formato do Pillow)."""
    from PIL import Image
    im = Image.open(io.BytesIO(dados))
    if im.format == "PNG":
        return dados
    out = io.BytesIO()
    im.convert("RGBA" if im.mode in ("RGBA", "P", "LA") else "RGB").save(out, "PNG")
    return out.getvalue()


def salvar_pdf(doc: dict, destino: str) -> int:
    """Gera o PDF (cabeçalho, rodapé e números de página inclusos). Devolve o número de páginas."""
    import fitz
    cfg = doc.get("config") or config_padrao()
    w, h = (x / 2.54 * 72 for x in tamanho_pagina(cfg))
    sup, inf, esq, dir_ = (x / 2.54 * 72 for x in cfg.get("margens", [2.5, 2.5, 3, 2]))
    pagina = fitz.Rect(0, 0, w, h)
    area = fitz.Rect(esq, sup, w - dir_, h - inf)
    # cada quebra de página começa uma "história" nova
    grupos, atual = [], []
    for b in doc["blocos"]:
        if b["tipo"] == "quebra":
            grupos.append(atual)
            atual = []
        else:
            atual.append(b)
    grupos.append(atual)
    buf = io.BytesIO()
    escritor = fitz.DocumentWriter(buf)
    for grupo in grupos:
        imagens: dict = {}
        corpo = blocos_html(grupo, imagens, (area.width / 72 * 2.54)) or "<p>&nbsp;</p>"
        arq = fitz.Archive()
        for nome, dados in imagens.items():
            arq.add(_png(dados), nome)
        historia = fitz.Story(html=f"<body>{corpo}</body>", archive=arq)
        mais = True
        while mais:
            dev = escritor.begin_page(pagina)
            mais, _ = historia.place(area)
            historia.draw(dev)
            escritor.end_page()
    escritor.close()
    pdf = fitz.open("pdf", buf.getvalue())
    total = pdf.page_count
    arial = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")
    fonte = {"fontname": "arial", "fontfile": arial} if os.path.exists(arial) else {"fontname": "helv"}
    for i, pg in enumerate(pdf):
        if cfg.get("cabecalho"):
            pg.insert_textbox(fitz.Rect(esq, sup / 2 - 8, w - dir_, sup / 2 + 14), cfg["cabecalho"], fontsize=9,
                              color=(0.35, 0.35, 0.35), align=fitz.TEXT_ALIGN_CENTER, **fonte)
        rod = cfg.get("rodape", "")
        if cfg.get("numerar"):
            rod = (rod + "   ·   " if rod else "") + f"Página {i + 1} de {total}"
        if rod:
            pg.insert_textbox(fitz.Rect(esq, h - inf / 2 - 8, w - dir_, h - inf / 2 + 14), rod, fontsize=9,
                              color=(0.35, 0.35, 0.35), align=fitz.TEXT_ALIGN_CENTER, **fonte)
    pdf.save(destino, garbage=3, deflate=True)
    pdf.close()
    return total


# ====================================================================== LibreOffice (ODT) — só se instalado
def soffice() -> str | None:
    for p in (r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        if os.path.exists(p):
            return p
    return shutil.which("soffice")


def converter_libreoffice(origem: str, formato: str, destino: str) -> None:
    exe = soffice()
    if not exe:
        raise RuntimeError("O LibreOffice não está instalado neste computador (necessário para ODT/ODS/ODP).")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([exe, "--headless", "--convert-to", formato, "--outdir", tmp, origem], check=True,
                       timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        gerado = os.path.join(tmp, os.path.splitext(os.path.basename(origem))[0] + "." + formato.split(":")[0])
        shutil.move(gerado, destino)


def _word_para_docx(caminho: str) -> str:
    """Converte .doc/.rtf em .docx com o Microsoft Word instalado (arquivo temporário)."""
    import pythoncom
    import win32com.client
    destino = os.path.join(tempfile.mkdtemp(), "convertido.docx")
    pythoncom.CoInitialize()
    word = win32com.client.DispatchEx("Word.Application")
    try:
        word.Visible = False
        d = word.Documents.Open(os.path.abspath(caminho), ReadOnly=True)
        d.SaveAs2(destino, FileFormat=16)
        d.Close(False)
    finally:
        word.Quit()
    return destino


def salvar(doc: dict, destino: str) -> None:
    ext = os.path.splitext(destino)[1].lower()
    if ext == ".docx":
        salvar_docx(doc, destino)
    elif ext == ".pdf":
        salvar_pdf(doc, destino)
    elif ext in (".html", ".htm"):
        salvar_html(doc, destino)
    elif ext == ".txt":
        salvar_txt(doc, destino)
    elif ext == ".odt":
        with tempfile.TemporaryDirectory() as tmp:
            temp = os.path.join(tmp, "documento.docx")
            salvar_docx(doc, temp)
            converter_libreoffice(temp, "odt", destino)
    else:
        raise ValueError(f"Formato não suportado: {ext}")


def abrir(caminho: str) -> dict:
    ext = os.path.splitext(caminho)[1].lower()
    if ext == ".docx":
        return ler_docx(caminho)
    if ext in (".txt", ".csv", ".md"):
        return ler_txt(caminho)
    if ext in (".odt", ".doc", ".rtf"):
        if ext in (".doc", ".rtf"):
            try:
                return ler_docx(_word_para_docx(caminho))
            except Exception:  # noqa: BLE001 — sem Word: tenta o LibreOffice
                pass
        with tempfile.TemporaryDirectory() as tmp:
            destino = os.path.join(tmp, "convertido.docx")
            converter_libreoffice(caminho, "docx:MS Word 2007 XML", destino)
            return ler_docx(destino)
    raise ValueError("Abra arquivos .docx, .txt ou .odt (com LibreOffice instalado).")
