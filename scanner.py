"""Digitalizar direto do scanner (Windows WIA): página por página, endireitar/limpar e salvar em PDF com OCR."""
from __future__ import annotations

import os
import tempfile

from ferramenta_simples import ErroFuncao

WIA_FORMATO_PNG = "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}"


class SemScanner(ErroFuncao):
    pass


def _erro_wia(e) -> str:
    t = str(e)
    if "0x80210015" in t.lower() or "-2145320939" in t:
        return "Nenhum scanner encontrado. Confira se ele está ligado e conectado (e com o driver instalado)."
    if "0x80210006" in t.lower() or "-2145320954" in t:
        return "O scanner está ocupado. Espere ele terminar e tente de novo."
    return f"O Windows não conseguiu usar o scanner ({t.splitlines()[0][:120]})."


def digitalizar_pagina(pasta: str, n: int) -> str | None:
    """Abre a janela do scanner do Windows e devolve a imagem (None se a pessoa cancelar)."""
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        raise SemScanner("Este computador não tem o componente do Windows para scanner.") from None
    pythoncom.CoInitialize()
    try:
        dlg = win32com.client.Dispatch("WIA.CommonDialog")
        img = dlg.ShowAcquireImage(1, 1, 131072, WIA_FORMATO_PNG, False, True, False)
    except Exception as e:  # noqa: BLE001
        raise SemScanner(_erro_wia(e)) from None
    if img is None:
        return None
    destino = os.path.join(pasta, f"pagina_{n:03d}.{(img.FileExtension or 'png').lower()}")
    if os.path.exists(destino):
        os.remove(destino)
    img.SaveFile(destino)
    return destino


def montar_pdf(imagens: list[str], destino: str, arrumar: bool = True, aplicar_ocr: bool = True) -> str:
    import io

    import pymupdf
    from PIL import Image
    if not imagens:
        raise ErroFuncao("Digitalize pelo menos uma página.")
    doc = pymupdf.open()
    for c in imagens:
        img = Image.open(c)
        if arrumar:
            import classificar
            img, _ = classificar.endireitar_imagem(img, True)
        buf = io.BytesIO()
        img.convert("L" if arrumar else "RGB").save(buf, "PNG", optimize=True)
        dpi = (img.info.get("dpi") or (200, 200))[0] or 200
        w, h = img.size[0] * 72 / dpi, img.size[1] * 72 / dpi
        pg = doc.new_page(width=w, height=h)
        pg.insert_image(pg.rect, stream=buf.getvalue())
    extra = ""
    if aplicar_ocr:
        import ocr
        if ocr.disponivel():
            inf = ocr.ocr_documento(doc, so_sem_texto=False)
            ocr._marcar(doc, inf)
            extra = f" OCR: {inf['palavras']} palavras."
    doc.save(destino, garbage=3, deflate=True)
    n = doc.page_count
    doc.close()
    return f"PDF com {n} página(s) salvo.{extra}"


def tela(pai, status):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from PIL import Image, ImageTk
    pg = ttk.Frame(pai, padding=14)
    tk.Label(pg, text="Digitalizar do scanner", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    tk.Label(pg, text="Coloque a folha no scanner e clique em «Digitalizar página». Repita para cada folha e, no fim, salve tudo "
             "num PDF (endireitado, limpo e pesquisável).", fg="#475569", anchor="w", wraplength=1000, justify="left").pack(fill="x")
    pasta = tempfile.mkdtemp(prefix="GoDocs-scanner-")
    paginas: list[str] = []
    v_arrumar, v_ocr = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
    op = ttk.Frame(pg)
    op.pack(fill="x", pady=(8, 4))
    ttk.Checkbutton(op, text="Endireitar e limpar", variable=v_arrumar).pack(side="left")
    ttk.Checkbutton(op, text="Reconhecer texto (OCR)", variable=v_ocr).pack(side="left", padx=12)
    cont = ttk.Label(op, foreground="#475569")
    cont.pack(side="right")
    cv = tk.Canvas(pg, bg="#e2e8f0", highlightthickness=0, height=420)
    cv.pack(fill="both", expand=True)
    fotos: list = []

    def desenhar():
        cv.delete("all")
        fotos.clear()
        x = 12
        for i, c in enumerate(paginas):
            try:
                im = Image.open(c)
                im.thumbnail((220, 300))
                ph = ImageTk.PhotoImage(im)
            except OSError:
                continue
            fotos.append(ph)
            cv.create_rectangle(x - 2, 10, x + ph.width() + 2, 14 + ph.height(), fill="#ffffff", outline="#94a3b8")
            cv.create_image(x, 12, image=ph, anchor="nw")
            cv.create_text(x + ph.width() // 2, 26 + ph.height(), text=f"Página {i + 1}", fill="#334155")
            x += ph.width() + 18
        if not paginas:
            cv.create_text(20, 20, anchor="nw", fill="#475569", text="Nenhuma página ainda.")
        cont.config(text=f"{len(paginas)} página(s)")

    def escanear():
        status.set("Aguardando o scanner…")
        try:
            c = digitalizar_pagina(pasta, len(paginas) + 1)
        except SemScanner as e:
            messagebox.showwarning("GoDocs", f"{e}\n\nSem scanner? Use «Digitalizar para PDF» com fotos do celular.", parent=pg)
            status.set("Scanner não disponível.")
            return
        if c:
            paginas.append(c)
            status.set(f"Página {len(paginas)} digitalizada.")
        desenhar()

    def adicionar_imagens():
        for c in filedialog.askopenfilenames(parent=pg, title="Imagens já digitalizadas",
                                             filetypes=[("Imagens", "*.png *.jpg *.jpeg *.tif *.tiff *.bmp")]):
            paginas.append(c)
        desenhar()

    def tirar_ultima():
        if paginas:
            paginas.pop()
            desenhar()

    def salvar():
        if not paginas:
            messagebox.showinfo("GoDocs", "Digitalize pelo menos uma página.", parent=pg)
            return
        destino = filedialog.asksaveasfilename(parent=pg, title="Salvar PDF", defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                               initialfile="Digitalizado.pdf")
        if not destino:
            return
        try:
            msg = montar_pdf(paginas, destino, v_arrumar.get(), v_ocr.get())
        except (ErroFuncao, OSError) as e:
            messagebox.showwarning("GoDocs", str(e), parent=pg)
            return
        status.set(msg)
        if messagebox.askyesno("GoDocs", f"{msg}\n\nAbrir o PDF agora?", parent=pg):
            os.startfile(destino)  # noqa: S606
        paginas.clear()
        desenhar()

    b = ttk.Frame(pg)
    b.pack(fill="x", pady=(8, 0))
    ttk.Button(b, text="Digitalizar página", style="Grande.TButton", command=escanear).pack(side="left")
    ttk.Button(b, text="Adicionar imagens…", command=adicionar_imagens).pack(side="left", padx=6)
    ttk.Button(b, text="Tirar a última", command=tirar_ultima).pack(side="left")
    ttk.Button(b, text="Salvar PDF…", style="Grande.TButton", command=salvar).pack(side="right")
    pg.paginas, pg.escanear, pg.salvar, pg.desenhar, pg.adicionar_imagens = paginas, escanear, salvar, desenhar, adicionar_imagens
    desenhar()
    return pg


AJUDA = """
@scanner
P: Digitaliza direto do scanner do computador, página por página, e salva tudo num PDF endireitado, limpo e pesquisável.
1. Coloque a folha no scanner e clique em «Digitalizar página». A janela do Windows abre: escolha o scanner e clique em Digitalizar.
2. Repita para cada folha. As páginas aparecem na tela, na ordem.
3. Clique em «Salvar PDF…».
D: Funciona com scanners e multifuncionais que o Windows reconhece (WIA). Sem scanner, use «Digitalizar para PDF» com fotos do celular.
D: «Endireitar e limpar» corrige folhas tortas e deixa o fundo branco.
- Digitalizar página: Abre o scanner do Windows e acrescenta a página.
- Adicionar imagens…: Usa imagens que já foram digitalizadas antes.
- Tirar a última: Remove a última página da lista.
- Endireitar e limpar: Corrige inclinação, contraste e sombras.
- Reconhecer texto (OCR): Deixa o PDF pesquisável.
- Salvar PDF…: Junta as páginas num PDF.
"""
