"""Ferramentas de PDF (sem interface): organizar, otimizar, converter, editar e segurança.

Cada função recebe caminhos de entrada/saída e devolve um resumo (texto ou dict) do que fez.
"""
from __future__ import annotations

import datetime as _dt
import io
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request

import pymupdf

import ocr

MM = 72 / 25.4
IMAGENS = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".gif", ".webp")
OFFICE_WORD = (".docx", ".doc", ".rtf", ".odt")
OFFICE_EXCEL = (".xlsx", ".xlsm", ".xls", ".ods", ".csv")
OFFICE_PPT = (".pptx", ".ppt", ".odp")


class ErroFerramenta(Exception):
    pass


# ====================================================================== utilidades

def abrir(caminho: str, senha: str | None = None) -> pymupdf.Document:
    doc = pymupdf.open(caminho)
    if doc.needs_pass:   # (não ler needs_pass de novo depois de autenticar)
        if not senha or not doc.authenticate(senha):
            doc.close()
            raise ErroFerramenta(f"O PDF '{os.path.basename(caminho)}' tem senha. Use 'Desbloquear PDF' primeiro.")
    return doc


def salvar(doc: pymupdf.Document, saida: str, **extra) -> None:
    op = dict(garbage=3, deflate=True)
    op.update(extra)
    doc.save(saida, **op)


def paginas_de(spec: str | None, total: int) -> list[int]:
    """'1-3, 5, 8-' / 'todas' / 'última' -> índices 0-based (na ordem e sem repetir)."""
    spec = (spec or "").strip().lower()
    if spec in ("", "todas", "tudo", "*"):
        return list(range(total))
    out: list[int] = []
    for parte in re.split(r"[;,\s]+", spec):
        if not parte:
            continue
        parte = parte.replace("última", str(total)).replace("ultima", str(total)).replace("fim", str(total))
        m = re.fullmatch(r"(\d*)\s*-\s*(\d*)", parte)
        if m:
            ini = int(m.group(1) or 1)
            fim = int(m.group(2) or total)
            if ini <= total < fim:      # "4-6" num PDF de 5 páginas = 4-5
                fim = total
            passo = 1 if fim >= ini else -1
            rng = range(ini, fim + passo, passo)
        elif parte.isdigit():
            rng = [int(parte)]
        else:
            raise ErroFerramenta(f"Não entendi as páginas '{parte}'. Use, por exemplo: 1-3, 5, 8-10")
        for n in rng:
            if not 1 <= n <= total:
                raise ErroFerramenta(f"A página {n} não existe (o documento tem {total}).")
            if n - 1 not in out:
                out.append(n - 1)
    if not out:
        raise ErroFerramenta("Nenhuma página selecionada.")
    return out


def tamanho_legivel(n: int) -> str:
    for un in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or un == "GB":
            return f"{n:.0f} {un}" if un == "bytes" else f"{n:.1f} {un}".replace(".", ",")
        n /= 1024
    return str(n)


# ====================================================================== ORGANIZAR

def juntar(arquivos: list[str], saida: str) -> str:
    """Junta PDFs (e imagens) na ordem dada."""
    if len(arquivos) < 2:
        raise ErroFerramenta("Escolha pelo menos 2 arquivos para juntar.")
    final = pymupdf.open()
    for c in arquivos:
        if c.lower().endswith(IMAGENS):
            with pymupdf.open(c) as im:
                with pymupdf.open("pdf", im.convert_to_pdf()) as p:
                    final.insert_pdf(p)
        else:
            with abrir(c) as d:
                final.insert_pdf(d)
    n = final.page_count
    salvar(final, saida)
    final.close()
    return f"{len(arquivos)} arquivos juntados ({n} páginas)."


def dividir(entrada: str, pasta: str, modo: str = "intervalos", intervalos: str = "", a_cada: int = 1) -> list[str]:
    """modo: 'intervalos' ('1-3, 4-6'), 'a_cada' (N páginas por arquivo) ou 'todas' (uma por arquivo)."""
    doc = abrir(entrada)
    total = doc.page_count
    grupos: list[list[int]] = []
    if modo == "todas":
        grupos = [[i] for i in range(total)]
    elif modo == "a_cada":
        n = max(int(a_cada), 1)
        grupos = [list(range(i, min(i + n, total))) for i in range(0, total, n)]
    else:
        for parte in re.split(r"[;,]+", intervalos or ""):
            if parte.strip():
                grupos.append(paginas_de(parte, total))
        if not grupos:
            raise ErroFerramenta("Informe os intervalos, por exemplo: 1-3, 4-6, 7")
    base = os.path.splitext(os.path.basename(entrada))[0]
    criados = []
    for g in grupos:
        novo = pymupdf.open()
        for i in g:
            novo.insert_pdf(doc, from_page=i, to_page=i)
        rot = f"{g[0] + 1}" if len(g) == 1 else f"{g[0] + 1}-{g[-1] + 1}"
        destino = os.path.join(pasta, f"{base}_pag_{rot}.pdf")
        salvar(novo, destino)
        novo.close()
        criados.append(destino)
    doc.close()
    return criados


def remover_paginas(entrada: str, saida: str, spec: str) -> str:
    doc = abrir(entrada)
    tirar = paginas_de(spec, doc.page_count)
    if len(tirar) >= doc.page_count:
        raise ErroFerramenta("Não é possível remover todas as páginas.")
    doc.delete_pages(sorted(tirar))
    n = doc.page_count
    salvar(doc, saida)
    doc.close()
    return f"{len(tirar)} página(s) removida(s); ficaram {n}."


def extrair_paginas(entrada: str, saida: str, spec: str) -> str:
    doc = abrir(entrada)
    pegar = paginas_de(spec, doc.page_count)
    novo = pymupdf.open()
    for i in pegar:
        novo.insert_pdf(doc, from_page=i, to_page=i)
    salvar(novo, saida)
    novo.close()
    doc.close()
    return f"{len(pegar)} página(s) extraída(s)."


def girar(entrada: str, saida: str, graus: int, spec: str = "todas") -> str:
    doc = abrir(entrada)
    sel = paginas_de(spec, doc.page_count)
    for i in sel:
        doc[i].set_rotation((doc[i].rotation + graus) % 360)
    salvar(doc, saida)
    doc.close()
    return f"{len(sel)} página(s) girada(s) {graus}°."


def organizar(entrada: str, saida: str, plano: list[tuple[int | None, int]]) -> str:
    """plano = [(índice_original ou None p/ página em branco, rotação_extra), ...] na nova ordem."""
    doc = abrir(entrada)
    novo = pymupdf.open()
    for idx, rot in plano:
        if idx is None:
            ref = doc[0].rect if doc.page_count else pymupdf.paper_rect("a4")
            pg = novo.new_page(width=ref.width, height=ref.height)
        else:
            novo.insert_pdf(doc, from_page=idx, to_page=idx)
            pg = novo[-1]
        if rot:
            pg.set_rotation((pg.rotation + rot) % 360)
    salvar(novo, saida)
    novo.close()
    doc.close()
    return f"Documento reorganizado: {len(plano)} página(s)."


# ====================================================================== OTIMIZAR

NIVEIS_COMPRESSAO = {
    "baixa": None,                       # sem perda: só limpa e recomprime a estrutura
    "recomendada": (150, 75),            # imagens até 150 dpi, JPEG qualidade 75
    "extrema": (96, 50),
}


def comprimir(entrada: str, saida: str, nivel: str = "recomendada") -> dict:
    antes = os.path.getsize(entrada)
    doc = abrir(entrada)
    cfg = NIVEIS_COMPRESSAO.get(nivel)
    if cfg:
        dpi, qualidade = cfg
        doc.rewrite_images(dpi_threshold=dpi + 10, dpi_target=dpi, quality=qualidade)
    try:
        doc.subset_fonts()
    except Exception:  # noqa: BLE001
        pass
    doc.scrub(metadata=False, xml_metadata=False, javascript=False, attached_files=False,
              embedded_files=False, thumbnails=True, reset_fields=False, reset_responses=False,
              remove_links=False, clean_pages=True, hidden_text=False, redactions=False, redact_images=0)
    salvar(doc, saida, garbage=4, clean=True, use_objstms=1)
    doc.close()
    depois = os.path.getsize(saida)
    if depois >= antes:      # não piora o arquivo
        shutil.copyfile(entrada, saida)
        depois = antes
    return {"antes": antes, "depois": depois, "reducao": 0 if not antes else 100 * (antes - depois) / antes}


def reparar(entrada: str, saida: str) -> str:
    try:
        doc = pymupdf.open(entrada)
    except Exception as e:  # noqa: BLE001
        raise ErroFerramenta(f"O arquivo está danificado demais para ser aberto: {e}") from e
    reparado = doc.is_repaired
    n = doc.page_count
    if doc.needs_pass:
        raise ErroFerramenta("O PDF tem senha. Use 'Desbloquear PDF' primeiro.")
    salvar(doc, saida, garbage=4, clean=True)
    doc.close()
    with pymupdf.open(saida) as teste:
        ok = teste.page_count == n
    msg = "Foram encontrados e corrigidos erros na estrutura do arquivo." if reparado else \
        "A estrutura do arquivo foi reconstruída (nenhum erro grave encontrado)."
    return msg + f" {n} página(s)." + ("" if ok else " Atenção: nem todas as páginas puderam ser recuperadas.")


def ocr_pdf(entrada: str, saida: str, todas: bool = False, progresso=None) -> str:
    if not ocr.disponivel():
        raise ErroFerramenta("O OCR do Windows não está disponível (instale o idioma Português em "
                             "Configurações > Hora e idioma > Idioma).")
    with abrir(entrada):
        pass
    info = ocr.pdf_pesquisavel(entrada, saida, so_sem_texto=not todas, progresso=progresso)
    if not info["paginas"]:
        return "Todas as páginas já tinham texto pesquisável; nada a fazer. (Marque 'todas as páginas' para forçar.)"
    return f"OCR aplicado em {info['paginas']} página(s): {info['palavras']} palavras reconhecidas."


# ====================================================================== CONVERTER PARA PDF

def imagens_para_pdf(imagens: list[str], saida: str, pagina: str = "original", margem_mm: float = 0,
                     aplicar_ocr: bool = False, melhorar: bool = False) -> str:
    """pagina: 'original' (tamanho da imagem), 'a4' ou 'carta'. melhorar = escala de cinza + contraste
    (modo 'digitalizar')."""
    if not imagens:
        raise ErroFerramenta("Escolha pelo menos uma imagem.")
    doc = pymupdf.open()
    for c in imagens:
        dados = _imagem_preparada(c, melhorar)
        pix = pymupdf.Pixmap(dados)
        larg, alt = pix.width * 72 / (pix.xres or 96), pix.height * 72 / (pix.yres or 96)
        if pagina in ("a4", "carta"):
            r = pymupdf.paper_rect("a4" if pagina == "a4" else "letter")
            if larg > alt:
                r = pymupdf.Rect(0, 0, r.height, r.width)
        else:
            r = pymupdf.Rect(0, 0, larg + 2 * margem_mm * MM, alt + 2 * margem_mm * MM)
        pg = doc.new_page(width=r.width, height=r.height)
        area = pg.rect + (margem_mm * MM, margem_mm * MM, -margem_mm * MM, -margem_mm * MM)
        pg.insert_image(area, stream=dados, keep_proportion=True)
    extra = ""
    if aplicar_ocr and ocr.disponivel():
        info = ocr.ocr_documento(doc, so_sem_texto=False)
        ocr._marcar(doc, info)
        extra = f" OCR: {info['palavras']} palavras reconhecidas."
    salvar(doc, saida)
    n = doc.page_count
    doc.close()
    return f"PDF criado com {n} página(s).{extra}"


def _imagem_preparada(caminho: str, melhorar: bool) -> bytes:
    from PIL import Image, ImageOps, ImageEnhance
    with Image.open(caminho) as im:
        im = ImageOps.exif_transpose(im)
        if melhorar:
            im = ImageOps.grayscale(im)
            im = ImageOps.autocontrast(im, cutoff=1)
            im = ImageEnhance.Sharpness(im).enhance(1.5)
        elif im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        buf = io.BytesIO()
        if im.mode == "L" and melhorar:
            im.save(buf, "PNG", optimize=True)
        else:
            im.save(buf, "JPEG", quality=90)
        return buf.getvalue()


def _com(aplicativo: str):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        return win32com.client.DispatchEx(aplicativo)
    except Exception as e:  # noqa: BLE001
        raise ErroFerramenta(f"O Microsoft Office ({aplicativo.split('.')[0]}) não está instalado neste "
                             "computador.") from e


def office_para_pdf(entrada: str, saida: str) -> str:
    """Word/Excel/PowerPoint -> PDF usando o próprio Office (fidelidade total). Sem Office: conversão simples."""
    ext = os.path.splitext(entrada)[1].lower()
    entrada, saida = os.path.abspath(entrada), os.path.abspath(saida)
    try:
        if ext in OFFICE_WORD:
            app = _com("Word.Application")
            app.Visible = False
            app.DisplayAlerts = 0
            try:
                d = app.Documents.Open(entrada, ReadOnly=True, AddToRecentFiles=False)
                d.ExportAsFixedFormat(saida, 17)
                d.Close(False)
            finally:
                app.Quit()
        elif ext in OFFICE_EXCEL:
            app = _com("Excel.Application")
            app.Visible = False
            app.DisplayAlerts = False
            try:
                wb = app.Workbooks.Open(entrada, ReadOnly=True, AddToMru=False)
                wb.ExportAsFixedFormat(0, saida)
                wb.Close(False)
            finally:
                app.Quit()
        elif ext in OFFICE_PPT:
            app = _com("PowerPoint.Application")
            try:
                p = app.Presentations.Open(entrada, True, False, False)   # ReadOnly, Untitled, WithWindow
                p.SaveAs(saida, 32)
                p.Close()
            finally:
                app.Quit()
        else:
            raise ErroFerramenta(f"Formato não suportado: {ext}")
        return "Convertido com o Microsoft Office."
    except ErroFerramenta as e:
        if "não está instalado" not in str(e):
            raise
        if ext in (".docx", ".xlsx", ".xlsm", ".csv"):
            import entradas
            shutil.copyfile(entradas.como_pdf(entrada), saida)
            return "Office não encontrado: conversão simplificada (só texto e tabelas, sem a formatação original)."
        if ext == ".pptx":
            _pptx_simples(entrada, saida)
            return "Office não encontrado: conversão simplificada (só o texto de cada slide)."
        raise


def _pptx_simples(entrada: str, saida: str) -> None:
    from pptx import Presentation
    import html
    pres = Presentation(entrada)
    partes = []
    for n, s in enumerate(pres.slides, 1):
        textos = [html.escape(sh.text_frame.text) for sh in s.shapes if sh.has_text_frame and sh.text_frame.text]
        partes.append(f"<h2>Slide {n}</h2>" + "".join(f"<p>{t}</p>" for t in textos))
    _html_story("".join(partes), saida)


def _html_story(html_txt: str, saida: str) -> None:
    caixa = pymupdf.paper_rect("a4")
    story = pymupdf.Story(html=html_txt)
    w = pymupdf.DocumentWriter(saida)
    mais = 1
    while mais:
        disp = w.begin_page(caixa)
        mais, _ = story.place(caixa + (40, 40, -40, -40))
        story.draw(disp)
        w.end_page()
    w.close()


def _edge() -> str | None:
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            c = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.isfile(c):
                return c
    return None


def html_para_pdf(fonte: str, saida: str) -> str:
    """fonte = caminho de .html ou endereço (https://...). Usa o Edge do Windows; sem ele, conversão simples."""
    fonte = fonte.strip()
    eh_url = bool(re.match(r"https?://", fonte, re.I))
    if not eh_url and not os.path.isfile(fonte):
        if re.match(r"[\w-]+(\.[\w-]+)+(/.*)?$", fonte):
            fonte, eh_url = "https://" + fonte, True
        else:
            raise ErroFerramenta("Informe um endereço (https://...) ou escolha um arquivo .html.")
    edge = _edge()
    if edge:
        import pathlib
        alvo = fonte if eh_url else pathlib.Path(os.path.abspath(fonte)).as_uri()
        perfil = tempfile.mkdtemp(prefix="cpdf_edge_")
        try:
            subprocess.run([edge, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
                            f"--user-data-dir={perfil}", f"--print-to-pdf={os.path.abspath(saida)}", alvo],
                           timeout=120, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as e:
            raise ErroFerramenta("A página demorou demais para carregar.") from e
        finally:
            shutil.rmtree(perfil, ignore_errors=True)
        if os.path.isfile(saida) and os.path.getsize(saida) > 0:
            return "Página convertida com o Microsoft Edge."
    # fallback: só HTML simples
    if eh_url:
        req = urllib.request.Request(fonte, headers={"User-Agent": "Mozilla/5.0 (GoDocs)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            html_txt = r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")
    else:
        with open(fonte, encoding="utf-8", errors="replace") as f:
            html_txt = f.read()
    _html_story(html_txt, saida)
    return "Conversão simplificada (sem o Edge): estilos complexos podem não aparecer."


# ====================================================================== CONVERTER DE PDF

def pdf_para_imagens(entrada: str, pasta: str, formato: str = "jpg", dpi: int = 150,
                     modo: str = "paginas", spec: str = "todas") -> list[str]:
    """modo 'paginas' = cada página vira imagem; 'extrair' = salva as imagens contidas no PDF."""
    doc = abrir(entrada)
    base = os.path.splitext(os.path.basename(entrada))[0]
    criados = []
    if modo == "extrair":
        vistos = set()
        for i in paginas_de(spec, doc.page_count):
            for img in doc.get_page_images(i):
                xref = img[0]
                if xref in vistos:
                    continue
                vistos.add(xref)
                info = doc.extract_image(xref)
                if not info or info.get("width", 0) < 32:
                    continue
                destino = os.path.join(pasta, f"{base}_img{len(criados) + 1:03d}.{info['ext']}")
                with open(destino, "wb") as f:
                    f.write(info["image"])
                criados.append(destino)
        if not criados:
            raise ErroFerramenta("O PDF não contém imagens para extrair.")
    else:
        for i in paginas_de(spec, doc.page_count):
            pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
            destino = os.path.join(pasta, f"{base}_pag{i + 1:03d}.{formato}")
            if formato == "jpg":
                pix.save(destino, jpg_quality=90)
            else:
                pix.save(destino)
            criados.append(destino)
    doc.close()
    return criados


def _com_texto(entrada: str) -> str:
    """PDF escaneado -> cópia com OCR (para as conversões terem texto)."""
    return ocr.garantir_texto(entrada)


def pdf_para_word(entrada: str, saida: str) -> str:
    from pdf2docx import Converter
    with abrir(entrada):
        pass
    fonte = _com_texto(entrada)
    import logging
    logging.getLogger().setLevel(logging.ERROR)
    cv = Converter(fonte)
    try:
        cv.convert(saida, multi_processing=False)
    finally:
        cv.close()
    return "Convertido para Word (texto, tabelas e imagens editáveis)." + \
        (" O PDF era escaneado: o texto foi lido por OCR." if fonte != entrada else "")


def pdf_para_excel(entrada: str, saida: str) -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    import pedidos_extracao as px
    fonte = _com_texto(entrada)
    doc = abrir(fonte)
    wb = Workbook()
    wb.remove(wb.active)
    n_tab = 0
    for i, pg in enumerate(doc):
        try:
            tabelas = pg.find_tables().tables
        except Exception:  # noqa: BLE001
            tabelas = []
        palavras_pg = {w[4] for w in pg.get_text("words")}
        for t in tabelas:
            linhas = t.extract()
            if not linhas or len(linhas) < 2 or not _tabela_legivel(linhas, palavras_pg):
                continue
            n_tab += 1
            ws = wb.create_sheet(f"Pág{i + 1}_Tab{n_tab}"[:31])
            for r, linha in enumerate(linhas, 1):
                for c, v in enumerate(linha, 1):
                    _celula(ws, r, c, v, px)
                if r == 1:
                    for c in range(1, len(linha) + 1):
                        ws.cell(1, c).font = Font(bold=True)
                        ws.cell(1, c).fill = PatternFill("solid", fgColor="DDEBF7")
            _ajustar_larguras(ws)
    if not n_tab:   # sem tabelas desenhadas: colunas pelo alinhamento do texto
        ws = wb.create_sheet("Texto")
        r = 1
        for pg in doc:
            for linha in _linhas_em_colunas(pg):
                for c, v in enumerate(linha, 1):
                    _celula(ws, r, c, v, px)
                r += 1
        _ajustar_larguras(ws)
    doc.close()
    wb.save(saida)
    return (f"{n_tab} tabela(s) exportada(s), uma por aba." if n_tab else
            "Nenhuma tabela com linhas encontrada: o texto foi separado em colunas pela posição.")


def _tabela_legivel(linhas, palavras_pg: set) -> bool:
    """Rejeita tabela detectada com texto deformado (palavras grudadas, números quebrados)."""
    toks = [t for l in linhas for c in l if c for t in str(c).split()]
    if not toks:
        return False
    return sum(t in palavras_pg for t in toks) / len(toks) >= 0.8


def _celula(ws, r, c, v, px) -> None:
    v = "" if v is None else str(v).strip()
    num = px.para_numero(v) if re.fullmatch(r"-?R?\$?\s*[\d.,]+%?", v or "x") else None
    cel = ws.cell(r, c, num if num is not None else v)
    if num is not None:
        cel.number_format = "#,##0.00" if ("," in v or "." in v) else "0"


def _ajustar_larguras(ws) -> None:
    from openpyxl.utils import get_column_letter
    for col in ws.columns:
        larg = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(larg + 2, 8), 60)


def _linhas_em_colunas(pg: pymupdf.Page) -> list[list[str]]:
    linhas: dict[int, list] = {}
    for w in pg.get_text("words", sort=True):
        chave = round((w[1] + w[3]) / 2 / 3)
        linhas.setdefault(chave, []).append(w)
    out = []
    for k in sorted(linhas):
        ws = sorted(linhas[k], key=lambda w: w[0])
        celulas, atual, fim = [], [], None
        for w in ws:
            if fim is not None and w[0] - fim > 12:
                celulas.append(" ".join(atual))
                atual = []
            atual.append(w[4])
            fim = w[2]
        celulas.append(" ".join(atual))
        out.append(celulas)
    return out


def pdf_para_powerpoint(entrada: str, saida: str, dpi: int = 150) -> str:
    from pptx import Presentation
    from pptx.util import Emu
    doc = abrir(entrada)
    pres = Presentation()
    r0 = doc[0].rect
    pres.slide_width, pres.slide_height = Emu(int(r0.width * 12700)), Emu(int(r0.height * 12700))
    for pg in doc:
        slide = pres.slides.add_slide(pres.slide_layouts[6])
        png = pg.get_pixmap(dpi=dpi, alpha=False).tobytes("png")
        slide.shapes.add_picture(io.BytesIO(png), 0, 0, pres.slide_width, pres.slide_height)
        notas = pg.get_text().strip()
        if notas:
            slide.notes_slide.notes_text_frame.text = notas[:5000]
    n = doc.page_count
    doc.close()
    pres.save(saida)
    return f"{n} slide(s) criado(s): cada página vira um slide (o texto da página vai nas anotações)."


def pdf_para_pdfa(entrada: str, saida: str) -> str:
    """PDF/A-2B básico: perfil de cor sRGB, metadados XMP de arquivamento, sem JavaScript/anexos/criptografia."""
    from PIL import ImageCms
    doc = abrir(entrada)
    doc.scrub(metadata=False, xml_metadata=True, javascript=True, attached_files=True, embedded_files=True,
              thumbnails=False, reset_fields=False, reset_responses=False, remove_links=False,
              clean_pages=False, hidden_text=False, redactions=False, redact_images=0)
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    x_icc = doc.get_new_xref()
    doc.update_object(x_icc, "<< /N 3 >>")
    doc.update_stream(x_icc, icc, new=True)
    x_oi = doc.get_new_xref()
    doc.update_object(x_oi, f"<< /Type /OutputIntent /S /GTS_PDFA1 /OutputConditionIdentifier (sRGB) "
                            f"/Info (sRGB IEC61966-2.1) /DestOutputProfile {x_icc} 0 R >>")
    doc.xref_set_key(doc.pdf_catalog(), "OutputIntents", f"[{x_oi} 0 R]")
    meta = doc.metadata or {}
    agora = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
    esc = lambda s: (s or "").replace("&", "&amp;").replace("<", "&lt;")  # noqa: E731
    titulo = esc(meta.get("title") or os.path.splitext(os.path.basename(entrada))[0])
    doc.set_xml_metadata(f"""<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/" xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmlns:pdf="http://ns.adobe.com/pdf/1.3/">
<pdfaid:part>2</pdfaid:part><pdfaid:conformance>B</pdfaid:conformance>
<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{titulo}</rdf:li></rdf:Alt></dc:title>
<xmp:CreateDate>{agora}</xmp:CreateDate><xmp:ModifyDate>{agora}</xmp:ModifyDate>
<xmp:CreatorTool>GoDocs</xmp:CreatorTool><pdf:Producer>GoDocs</pdf:Producer>
</rdf:Description></rdf:RDF></x:xmpmeta>
<?xpacket end="w"?>""")
    meta["title"] = titulo
    meta["producer"] = "GoDocs"
    meta["creator"] = "GoDocs"
    doc.set_metadata(meta)
    sem_embutir = sorted({f[3] for i in range(doc.page_count) for f in doc.get_page_fonts(i) if f[1] == "n/a"})
    salvar(doc, saida, garbage=4, encryption=pymupdf.PDF_ENCRYPT_NONE)
    doc.close()
    msg = "Convertido para PDF/A-2B (arquivamento): perfil de cor e metadados incluídos."
    if sem_embutir:
        msg += (" Atenção: estas fontes não estão embutidas no original e podem impedir a validação oficial: "
                + ", ".join(sem_embutir[:6]))
    return msg


# ====================================================================== EDITAR

POSICOES = {"inferior_centro": ("b", "c"), "inferior_direita": ("b", "r"), "inferior_esquerda": ("b", "l"),
            "superior_centro": ("t", "c"), "superior_direita": ("t", "r"), "superior_esquerda": ("t", "l")}


def numeros_pagina(entrada: str, saida: str, posicao: str = "inferior_centro", modelo: str = "{n}",
                   inicio: int = 1, tamanho: float = 10, margem_mm: float = 10, spec: str = "todas",
                   cor=(0, 0, 0)) -> str:
    """modelo: '{n}', 'Página {n} de {total}', '{n}/{total}'..."""
    doc = abrir(entrada)
    sel = paginas_de(spec, doc.page_count)
    total = len(sel) + inicio - 1
    v, h = POSICOES.get(posicao, ("b", "c"))
    for k, i in enumerate(sel):
        pg = doc[i]
        txt = modelo.replace("{n}", str(k + inicio)).replace("{total}", str(total))
        r = pg.rect                      # coordenadas visuais (já consideram rotação)
        larg = pymupdf.get_text_length(txt, "helv", tamanho)
        m = margem_mm * MM
        x = {"l": m, "c": (r.width - larg) / 2, "r": r.width - m - larg}[h]
        y = m + tamanho if v == "t" else r.height - m
        ponto = pymupdf.Point(x, y) * pg.derotation_matrix
        pg.insert_text(ponto, txt, fontname="helv", fontsize=tamanho, color=cor, rotate=pg.rotation)
    salvar(doc, saida)
    doc.close()
    return f"Números inseridos em {len(sel)} página(s)."


def marca_dagua(entrada: str, saida: str, texto: str = "", imagem: str | None = None, opacidade: float = 0.3,
                angulo: float = 45, tamanho: float = 60, cor=(0.6, 0.6, 0.6), mosaico: bool = False,
                atras: bool = False, spec: str = "todas") -> str:
    if not texto and not imagem:
        raise ErroFerramenta("Informe o texto ou escolha uma imagem para a marca d'água.")
    doc = abrir(entrada)
    sel = paginas_de(spec, doc.page_count)
    png = _imagem_transparente(imagem, opacidade) if imagem else None
    for i in sel:
        pg = doc[i]
        r = pg.rect
        centros = [r.tl + (r.br - r.tl) / 2]
        if mosaico:
            centros = [pymupdf.Point(x, y) for y in (r.height * .2, r.height * .5, r.height * .8)
                       for x in (r.width * .25, r.width * .75)]
        for c in centros:
            cd = c * pg.derotation_matrix
            if png:
                with pymupdf.open(stream=png) as im:
                    iw, ih = im[0].rect.width, im[0].rect.height
                esc = min(r.width * (0.35 if mosaico else 0.6) / iw, r.height * 0.6 / ih)
                caixa = pymupdf.Rect(cd.x - iw * esc / 2, cd.y - ih * esc / 2, cd.x + iw * esc / 2, cd.y + ih * esc / 2)
                pg.insert_image(caixa, stream=png, overlay=not atras, rotate=pg.rotation)
            else:
                tam = tamanho * (0.55 if mosaico else 1)
                larg = pymupdf.get_text_length(texto, "helv", tam)
                inicio = pymupdf.Point(cd.x - larg / 2, cd.y + tam * 0.35)
                mat = pymupdf.Matrix(angulo + pg.rotation)
                pg.insert_text(inicio, texto, fontname="helv", fontsize=tam, color=cor, fill_opacity=opacidade,
                               stroke_opacity=opacidade, overlay=not atras, morph=(cd, mat))
    salvar(doc, saida)
    doc.close()
    return f"Marca d'água aplicada em {len(sel)} página(s)."


def _imagem_transparente(caminho: str, opacidade: float) -> bytes:
    from PIL import Image
    with Image.open(caminho) as im:
        im = im.convert("RGBA")
        a = im.getchannel("A").point(lambda v: int(v * max(min(opacidade, 1), 0.02)))
        im.putalpha(a)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()


def recortar(entrada: str, saida: str, margens_mm: tuple[float, float, float, float] | None = None,
             retangulo: pymupdf.Rect | None = None, spec: str = "todas") -> str:
    """margens_mm = (superior, direita, inferior, esquerda) ou retangulo (coordenadas visuais da página)."""
    doc = abrir(entrada)
    sel = paginas_de(spec, doc.page_count)
    for i in sel:
        pg = doc[i]
        vis = pg.rect
        if retangulo is not None:
            alvo = pymupdf.Rect(retangulo) & vis
        else:
            s, d, inf, e = (m * MM for m in margens_mm or (0, 0, 0, 0))
            alvo = pymupdf.Rect(vis.x0 + e, vis.y0 + s, vis.x1 - d, vis.y1 - inf)
        if alvo.is_empty or alvo.width < 20 or alvo.height < 20:
            raise ErroFerramenta("A área de recorte ficou pequena demais.")
        caixa = (alvo * pg.derotation_matrix)
        caixa.normalize()
        mb = pg.mediabox
        pg.set_cropbox(pymupdf.Rect(caixa.x0 + mb.x0, caixa.y0 + mb.y0, caixa.x1 + mb.x0, caixa.y1 + mb.y0) & mb)
    salvar(doc, saida)
    doc.close()
    return f"{len(sel)} página(s) recortada(s)."


def editar(entrada: str, saida: str, operacoes: list[dict]) -> str:
    """operacoes: {'tipo': 'texto'|'retangulo'|'realce'|'imagem'|'cobrir', 'pagina': i, 'rect' ou 'ponto',
    'texto', 'tamanho', 'cor', 'imagem'} — coordenadas visuais da página."""
    doc = abrir(entrada)
    for op in operacoes:
        pg = doc[op["pagina"]]
        der = pg.derotation_matrix
        cor = op.get("cor", (0, 0, 0))
        t = op["tipo"]
        if t == "texto":
            tam = op.get("tamanho", 12)
            for k, linha in enumerate(op["texto"].splitlines() or [""]):
                p = (pymupdf.Point(op["ponto"]) + (0, k * tam * 1.25)) * der   # linha k, em coords. visuais
                pg.insert_text(p, linha, fontname=op.get("fonte", "helv"), fontsize=tam, color=cor,
                               rotate=pg.rotation)
        else:
            r = pymupdf.Rect(op["rect"]) * der
            r.normalize()
            if t == "cobrir":
                pg.draw_rect(r, color=None, fill=(1, 1, 1), overlay=True)
            elif t == "retangulo":
                pg.draw_rect(r, color=cor, width=op.get("espessura", 1.5), overlay=True)
            elif t == "realce":
                a = pg.add_highlight_annot(r)
                a.set_colors(stroke=op.get("cor", (1, 0.9, 0)))
                a.update()
            elif t == "imagem":
                pg.insert_image(r, filename=op["imagem"], keep_proportion=True, rotate=pg.rotation)
    salvar(doc, saida)
    doc.close()
    return f"{len(operacoes)} edição(ões) aplicada(s)."


# ====================================================================== SEGURANÇA

def proteger(entrada: str, saida: str, senha: str, permitir_imprimir: bool = True, permitir_copiar: bool = False,
             permitir_editar: bool = False) -> str:
    if not senha or len(senha) < 4:
        raise ErroFerramenta("Use uma senha com pelo menos 4 caracteres.")
    doc = abrir(entrada)
    perm = pymupdf.PDF_PERM_ACCESSIBILITY
    if permitir_imprimir:
        perm |= pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ
    if permitir_copiar:
        perm |= pymupdf.PDF_PERM_COPY
    if permitir_editar:
        perm |= pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM | pymupdf.PDF_PERM_ASSEMBLE
    import secrets
    salvar(doc, saida, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=senha,
           owner_pw=secrets.token_urlsafe(24), permissions=perm)
    doc.close()
    return "PDF protegido com senha (criptografia AES-256)."


def desbloquear(entrada: str, saida: str, senha: str = "") -> str:
    doc = pymupdf.open(entrada)
    # ATENÇÃO: ler needs_pass/is_encrypted só ANTES de autenticar (depois, o PyMuPDF perde a decifragem
    # e o arquivo sai com páginas vazias).
    tinha = bool(doc.is_encrypted or doc.needs_pass)
    if doc.needs_pass and not doc.authenticate(senha or ""):
        doc.close()
        raise ErroFerramenta("Senha incorreta.")
    salvar(doc, saida, encryption=pymupdf.PDF_ENCRYPT_NONE)
    doc.close()
    return "Senha e restrições removidas." if tinha else "O PDF não tinha senha; foi salvo uma cópia sem restrições."


PADROES_SENSIVEIS = {
    "CPF": r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b",
    "CNPJ": r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b",
    "E-mail": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "Telefone": r"\(?\b\d{2}\)?\s?9?\d{4}-?\d{4}\b",
    "RG": r"\b\d{1,2}\.?\d{3}\.?\d{3}-?[\dxX]\b",
    "CEP": r"\b\d{5}-\d{3}\b",
}


def ocultar(entrada: str, saida: str, termos: list[str] | None = None, padroes: list[str] | None = None,
            areas: list[tuple[int, tuple]] | None = None, cor=(0, 0, 0)) -> dict:
    """Remove DE VERDADE (não só cobre) o texto/imagem nas áreas: termos, padrões (CPF, e-mail...) e áreas
    marcadas [(página, rect visual)]."""
    fonte = _com_texto(entrada)
    doc = abrir(fonte)
    cont = {"termos": 0, "padroes": 0, "areas": 0}
    regexes = [re.compile(PADROES_SENSIVEIS[p]) for p in (padroes or []) if p in PADROES_SENSIVEIS]
    for pg in doc:
        for t in (termos or []):
            t = t.strip()
            if t:
                for r in pg.search_for(t):
                    pg.add_redact_annot(r, fill=cor)
                    cont["termos"] += 1
        if regexes:
            texto = pg.get_text("text")
            achados = {m.group(0) for rx in regexes for m in rx.finditer(texto)}
            for a in achados:
                for r in pg.search_for(a):
                    pg.add_redact_annot(r, fill=cor)
                    cont["padroes"] += 1
    for num, rect in areas or []:
        pg = doc[num]
        r = pymupdf.Rect(rect) * pg.derotation_matrix
        r.normalize()
        pg.add_redact_annot(r, fill=cor)
        cont["areas"] += 1
    for pg in doc:
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
    doc.scrub(metadata=True, xml_metadata=True)
    salvar(doc, saida, garbage=4)
    doc.close()
    return cont


def assinar(entrada: str, saida: str, assinatura_png: bytes, posicoes: list[tuple[int, tuple]]) -> str:
    """Insere a imagem da assinatura em [(página, rect visual)]."""
    if not posicoes:
        raise ErroFerramenta("Clique no documento para posicionar a assinatura.")
    doc = abrir(entrada)
    for num, rect in posicoes:
        pg = doc[num]
        r = pymupdf.Rect(rect) * pg.derotation_matrix
        r.normalize()
        pg.insert_image(r, stream=assinatura_png, keep_proportion=True, rotate=pg.rotation)
    salvar(doc, saida)
    doc.close()
    return f"Assinatura aplicada em {len(posicoes)} lugar(es)."


def assinatura_digitada(nome: str, fonte: str = "segoesc.ttf", cor=(20, 40, 120)) -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    caminho = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", fonte)
    try:
        f = ImageFont.truetype(caminho, 120)
    except OSError:
        f = ImageFont.load_default()
    x0, y0, x1, y1 = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), nome, font=f)
    im = Image.new("RGBA", (x1 - x0 + 40, y1 - y0 + 40), (255, 255, 255, 0))
    ImageDraw.Draw(im).text((20 - x0, 20 - y0), nome, font=f, fill=cor + (255,))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def assinatura_desenhada(tracos: list[list[tuple[float, float]]], largura: int, altura: int,
                         cor=(20, 40, 120)) -> bytes:
    from PIL import Image, ImageDraw
    esc = 3
    im = Image.new("RGBA", (largura * esc, altura * esc), (255, 255, 255, 0))
    d = ImageDraw.Draw(im)
    for t in tracos:
        pts = [(x * esc, y * esc) for x, y in t]
        if len(pts) > 1:
            d.line(pts, fill=cor + (255,), width=3 * esc, joint="curve")
        elif pts:
            x, y = pts[0]
            d.ellipse((x - esc * 2, y - esc * 2, x + esc * 2, y + esc * 2), fill=cor + (255,))
    caixa = im.getbbox()
    if not caixa:
        raise ErroFerramenta("Desenhe a assinatura antes de continuar.")
    im = im.crop((max(caixa[0] - 10, 0), max(caixa[1] - 10, 0), caixa[2] + 10, caixa[3] + 10))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()
