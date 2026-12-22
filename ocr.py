"""OCR com o motor embutido no Windows 10/11 (Windows.Media.Ocr) — não precisa instalar nada.

Usa o idioma do perfil do usuário (ex.: pt-BR). O resultado é um PDF "pesquisável": a página
continua igual (imagem) e recebe uma camada de texto invisível sobre as palavras reconhecidas.
"""
from __future__ import annotations

import asyncio
import os
import tempfile
from dataclasses import dataclass

import pymupdf

DPI_PADRAO = 300
_MIN_CARACTERES = 25          # página com menos texto que isso (e com imagem) é tratada como escaneada


MARCA = "cpdf-ocr"            # vai nas palavras-chave do PDF que recebeu camada de OCR


def eh_escaneado(doc: pymupdf.Document) -> bool:
    return MARCA in (doc.metadata or {}).get("keywords", "")


def opcoes_redacao(doc: pymupdf.Document) -> tuple:
    """(fill, images) para apagar texto: em página escaneada o texto está na imagem, então cobre de branco."""
    if eh_escaneado(doc):
        return (1, 1, 1), pymupdf.PDF_REDACT_IMAGE_PIXELS
    return False, pymupdf.PDF_REDACT_IMAGE_NONE


class OcrIndisponivel(RuntimeError):
    pass


@dataclass
class Palavra:
    texto: str
    x0: float
    y0: float
    x1: float
    y1: float


def _motor(idioma: str | None = None):
    try:
        from winrt.windows.media.ocr import OcrEngine
    except Exception as e:  # noqa: BLE001
        raise OcrIndisponivel("O OCR do Windows não está disponível neste computador.") from e
    motor = None
    if idioma:
        from winrt.windows.globalization import Language
        lang = Language(idioma)
        if OcrEngine.is_language_supported(lang):
            motor = OcrEngine.try_create_from_language(lang)
    if motor is None:
        motor = OcrEngine.try_create_from_user_profile_languages()
    if motor is None:
        raise OcrIndisponivel("Nenhum idioma de OCR instalado no Windows. Instale o pacote de idioma "
                              "Português (Brasil) em Configurações > Hora e idioma > Idioma.")
    return motor


def idiomas_disponiveis() -> list[str]:
    try:
        from winrt.windows.media.ocr import OcrEngine
        return [l.language_tag for l in OcrEngine.available_recognizer_languages]
    except Exception:  # noqa: BLE001
        return []


def disponivel() -> bool:
    return bool(idiomas_disponiveis())


async def _reconhecer_png(png: bytes, idioma: str | None):
    from winrt.windows.graphics.imaging import BitmapDecoder, BitmapPixelFormat, BitmapAlphaMode, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    stream = InMemoryRandomAccessStream()
    escritor = DataWriter(stream)
    escritor.write_bytes(list(png) if not isinstance(png, (bytes, bytearray)) else png)
    await escritor.store_async()
    await escritor.flush_async()
    escritor.detach_stream()
    stream.seek(0)
    dec = await BitmapDecoder.create_async(stream)
    bmp = await dec.get_software_bitmap_async()
    if bmp.bitmap_pixel_format != BitmapPixelFormat.BGRA8:
        bmp = SoftwareBitmap.convert(bmp, BitmapPixelFormat.BGRA8, BitmapAlphaMode.PREMULTIPLIED)
    res = await _motor(idioma).recognize_async(bmp)
    linhas = []
    for linha in res.lines:
        pals = []
        for w in linha.words:
            r = w.bounding_rect
            pals.append(Palavra(w.text, r.x, r.y, r.x + r.width, r.y + r.height))
        if pals:
            linhas.append(pals)
    return linhas


def reconhecer_pixmap(pix: pymupdf.Pixmap, idioma: str | None = None) -> list[list[Palavra]]:
    """Linhas de palavras (coordenadas em pixels da imagem)."""
    if pix.alpha or pix.n not in (1, 3):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix, 0)
    return asyncio.run(_reconhecer_png(pix.tobytes("png"), idioma))


def _area_imagens(pagina: pymupdf.Page) -> float:
    """Fração da página coberta por imagens."""
    area = abs(pagina.rect)
    tot = 0.0
    for info in pagina.get_image_info():
        r = pymupdf.Rect(info["bbox"]) & pagina.rect
        tot += abs(r)
    return min(tot / area, 1.0) if area else 0.0


def pagina_precisa_ocr(pagina: pymupdf.Page) -> bool:
    """Escaneada = sem texto (com imagem/desenho), ou quase sem texto e com imagem cobrindo a página."""
    texto = pagina.get_text("text").strip()
    if not texto:
        return bool(pagina.get_images(full=False)) or bool(pagina.get_drawings())
    if len(texto) >= _MIN_CARACTERES:
        return False
    return _area_imagens(pagina) >= 0.5


def precisa_ocr(caminho: str) -> bool:
    with pymupdf.open(caminho) as doc:
        return any(pagina_precisa_ocr(p) for p in doc)


def _escrever_camada(pagina: pymupdf.Page, linhas: list[list[Palavra]], escala: float) -> int:
    """Insere o texto reconhecido invisível (render_mode=3) sobre as palavras. Devolve nº de palavras."""
    n = 0
    rot = pagina.rotation
    mat = pagina.rotation_matrix if rot else None     # pixmap é da página já girada
    for pals in linhas:
        for k, p in enumerate(pals):
            if not p.texto.strip():
                continue
            r = pymupdf.Rect(p.x0 / escala, p.y0 / escala, p.x1 / escala, p.y1 / escala)
            if mat is not None:
                r = r * ~mat
                r.normalize()
            txt = p.texto + (" " if k < len(pals) - 1 else "")   # espaço real entre palavras da linha
            fs = max(r.height * 0.95, 1)
            larg = pymupdf.get_text_length(p.texto, "helv", fs) or 1
            sx = r.width / larg                       # estica/encolhe na horizontal p/ caber na caixa
            base = pymupdf.Point(r.x0, r.y1 - r.height * 0.2)
            try:
                if rot:
                    pagina.insert_text(base, txt, fontname="helv", fontsize=fs, render_mode=3, rotate=rot)
                else:
                    pagina.insert_text(base, txt, fontname="helv", fontsize=fs, render_mode=3,
                                       morph=(base, pymupdf.Matrix(sx, 1)))
                n += 1
            except Exception:  # noqa: BLE001  (caractere fora da fonte etc.)
                continue
    return n


def ocr_documento(doc: pymupdf.Document, dpi: int = DPI_PADRAO, idioma: str | None = None,
                  so_sem_texto: bool = True, progresso=None) -> dict:
    """Aplica OCR no documento aberto (in-place). Devolve {'paginas': n_processadas, 'palavras': n}."""
    escala = dpi / 72
    tot_pag = tot_pal = 0
    for i, pagina in enumerate(doc):
        if progresso:
            progresso(i + 1, len(doc))
        if so_sem_texto and not pagina_precisa_ocr(pagina):
            continue
        # limita ao máximo aceito pelo motor do Windows
        lado = max(pagina.rect.width, pagina.rect.height) * escala
        esc = escala if lado <= 9800 else escala * 9800 / lado
        pix = pagina.get_pixmap(matrix=pymupdf.Matrix(esc, esc), alpha=False)
        linhas = reconhecer_pixmap(pix, idioma)
        tot_pal += _escrever_camada(pagina, linhas, esc)
        tot_pag += 1
    return {"paginas": tot_pag, "palavras": tot_pal}


def _marcar(doc: pymupdf.Document, info: dict) -> None:
    if info["paginas"]:
        meta = dict(doc.metadata or {})
        kw = meta.get("keywords") or ""
        if MARCA not in kw:
            meta["keywords"] = (kw + " " + MARCA).strip()
            doc.set_metadata(meta)


def pdf_pesquisavel(entrada: str, saida: str, dpi: int = DPI_PADRAO, idioma: str | None = None,
                    so_sem_texto: bool = True, progresso=None) -> dict:
    doc = pymupdf.open(entrada)
    try:
        info = ocr_documento(doc, dpi, idioma, so_sem_texto, progresso)
        _marcar(doc, info)
        doc.save(saida, garbage=3, deflate=True)
    finally:
        doc.close()
    return info


def imagens_para_pdf_pesquisavel(imagens: list[str], saida: str, idioma: str | None = None) -> dict:
    doc = pymupdf.open()
    for img in imagens:
        with pymupdf.open(img) as im:
            pdfbytes = im.convert_to_pdf()
        with pymupdf.open("pdf", pdfbytes) as p:
            doc.insert_pdf(p)
    info = ocr_documento(doc, idioma=idioma, so_sem_texto=False)
    _marcar(doc, info)
    doc.save(saida, garbage=3, deflate=True)
    doc.close()
    return info


def texto_de_imagem(caminho: str, idioma: str | None = None) -> str:
    pix = pymupdf.Pixmap(caminho)
    return "\n".join(" ".join(p.texto for p in l) for l in reconhecer_pixmap(pix, idioma))


# ---------------------------------------------------------------- uso automático nas comparações
_cache: dict = {}


def garantir_texto(caminho: str) -> str:
    """Se o PDF for escaneado (páginas sem texto), devolve uma cópia temporária com OCR; senão, o próprio."""
    if not caminho.lower().endswith(".pdf") or not disponivel():
        return caminho
    chave = (os.path.abspath(caminho), os.path.getmtime(caminho))
    if chave in _cache and os.path.exists(_cache[chave]):
        return _cache[chave]
    try:
        if not precisa_ocr(caminho):
            return caminho
        pasta = tempfile.mkdtemp(prefix="cpdf_ocr_")
        destino = os.path.join(pasta, os.path.basename(caminho))
        pdf_pesquisavel(caminho, destino)
    except OcrIndisponivel:
        return caminho
    _cache[chave] = destino
    return destino
