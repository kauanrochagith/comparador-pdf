"""QR Codes: lê os de notas (NFC-e), Pix e links em PDFs e imagens; e cria QR de Pix, link, texto e Wi-Fi."""
from __future__ import annotations

import datetime as dt
import os
import re
import unicodedata
import urllib.parse

import ferramenta_simples as F
import leitura
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado, br

T_QR = [("PDF ou imagens", "*.pdf *.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp")]


# ------------------------------------------------------------------ leitura
def _ler_matriz(img) -> list[str]:
    import cv2
    det = cv2.QRCodeDetector()
    achados: list[str] = []

    def tentar(im):
        try:
            ok, textos, _, _ = det.detectAndDecodeMulti(im)
            if ok:
                achados.extend(t for t in textos if t and t not in achados)
        except cv2.error:
            pass
        return bool(achados)
    cinza = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    for im in (img, cinza):
        if tentar(im):
            return achados
    for esc in (2.0, 0.5):         # QR pequeno demais ou foto grande demais
        g = cv2.resize(cinza, None, fx=esc, fy=esc, interpolation=cv2.INTER_CUBIC if esc > 1 else cv2.INTER_AREA)
        if max(g.shape) < 9000 and tentar(g):
            return achados
    _, pb = cv2.threshold(cinza, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    tentar(pb)
    return achados


def ler_arquivo(caminho: str) -> list[tuple[int, str]]:
    """[(página, conteúdo)]"""
    import cv2
    import numpy as np
    if caminho.lower().endswith(".pdf"):
        import pymupdf
        out = []
        with pymupdf.open(caminho) as d:
            if d.needs_pass:
                raise ErroFuncao("PDF com senha: desbloqueie antes.")
            for pg in d:
                for dpi in (200, 350):
                    px = pg.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
                    im = np.frombuffer(px.samples, np.uint8).reshape(px.height, px.stride)[:, :px.width * 3]
                    im = im.reshape(px.height, px.width, 3)[:, :, ::-1].copy()
                    r = _ler_matriz(im)
                    if r:
                        out += [(pg.number + 1, t) for t in r]
                        break
        return out
    im = cv2.imdecode(np.fromfile(caminho, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        raise ErroFuncao("Não consegui abrir a imagem.")
    return [(1, t) for t in _ler_matriz(im)]


# ------------------------------------------------------------------ Pix (padrão BR Code / EMV)
def crc16(s: str) -> str:
    c = 0xFFFF
    for b in s.encode("utf-8"):
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021 if c & 0x8000 else c << 1) & 0xFFFF
    return f"{c:04X}"


def _tlv(s: str) -> dict[str, str]:
    d, i = {}, 0
    while i + 4 <= len(s) and s[i:i + 4].isdigit():
        n = int(s[i + 2:i + 4])
        d[s[i:i + 2]] = s[i + 4:i + 4 + n]
        i += 4 + n
    return d


def analisar_pix(t: str) -> dict | None:
    """Dados do Pix copia e cola, ou None se não for um."""
    t = t.strip()
    if not t.startswith("000201"):
        return None
    d = _tlv(t)
    conta = next((c for k, v in d.items() if k.isdigit() and 26 <= int(k) <= 51
                  for c in [_tlv(v)] if c.get("00", "").lower() == "br.gov.bcb.pix"), None)
    if conta is None:
        return None
    try:
        valor = float(d["54"]) if d.get("54") else None
    except ValueError:
        valor = None
    return {"chave": conta.get("01", ""), "url": conta.get("25", ""), "descricao": conta.get("02", ""), "valor": valor,
            "nome": d.get("59", ""), "cidade": d.get("60", ""), "id": _tlv(d.get("62", "")).get("05", ""),
            "valido": len(t) > 8 and t[-8:-4] == "6304" and crc16(t[:-4]) == t[-4:].upper()}


def _limpo(s: str, n: int) -> str:
    s = unicodedata.normalize("NFD", s or "")
    return re.sub(r"[^A-Za-z0-9 .,$%*+\-/:@]", "", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()[:n]


def chave_pix(k: str) -> str:
    """Normaliza e valida a chave: CPF, CNPJ, e-mail, celular (+55…) ou aleatória."""
    import dados
    k = k.strip()
    if "@" in k:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", k):
            raise ErroFuncao("A chave Pix de e-mail está incompleta.")
        return k.lower()
    if re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", k):
        return k.lower()
    n = leitura.digitos(k)
    if k.startswith("+"):
        return "+" + n
    if len(n) == 14 and dados.cnpj_valido(n) or (
            len(n) == 11 and dados.cpf_valido(n) and not re.match(r"\(?\d{2}\)?[ -]+9\d{4}", k)):
        return n
    if len(n) == 11 and n[2] == "9":
        return "+55" + n
    raise ErroFuncao("Não reconheci a chave Pix. Use CPF, CNPJ, e-mail, celular com DDD (ex.: 45 99999-0000) "
                     "ou a chave aleatória completa.")


def criar_pix(chave: str, nome: str, cidade: str, valor: float | None = None, ident: str = "", descricao: str = "") -> str:
    def c(k, v):
        return f"{k}{len(v):02d}{v}"
    nome, cidade = _limpo(nome, 25), _limpo(cidade, 15)
    if not nome or not cidade:
        raise ErroFuncao("O Pix precisa do nome de quem recebe e da cidade.")
    chave = chave_pix(chave)
    conta = c("00", "br.gov.bcb.pix") + c("01", chave)
    d = _limpo(descricao, 72)
    if d and len(conta) + 4 + len(d) <= 99:
        conta += c("02", d)
    t = c("00", "01") + c("26", conta) + c("52", "0000") + c("53", "986")
    if valor:
        t += c("54", f"{valor:.2f}")
    t += c("58", "BR") + c("59", nome) + c("60", cidade)
    t += c("62", c("05", re.sub(r"[^A-Za-z0-9]", "", ident)[:25] or "***")) + "6304"
    return t + crc16(t)


# ------------------------------------------------------------------ interpretação
def interpretar(t: str) -> dict:
    p = analisar_pix(t)
    if p:
        obs = [] if p["valido"] else ["Código danificado ou alterado: o dígito de controle não confere. NÃO PAGUE"]
        if p["url"]:
            obs.append("Pix dinâmico: o valor final aparece no banco")
        return {"tipo": "Pix", "quem": p["nome"], "numero": p["id"].strip("*"), "valor": p["valor"], "data": None,
                "detalhe": p["chave"] or p["url"], "obs": "; ".join(obs), "cor": "ok" if p["valido"] else "erro"}
    m = re.search(r"(?<!\d)(\d{44})(?!\d)", t)
    if m and ("nfce" in t.lower() or "nfe" in t.lower() or "p=" in t or "chNFe" in t):
        import dados
        import fiscal
        ch = m.group(1)
        d = fiscal.decompor_chave(ch)
        ok = fiscal.chave_valida(ch)
        valor = None
        q = urllib.parse.parse_qs(urllib.parse.urlparse(t).query)
        partes = (q.get("p") or [""])[0].split("|")
        if q.get("vNF"):
            valor = leitura.num(q["vNF"][0].replace(".", ","))
        elif len(partes) >= 8:               # emitida em contingência: traz dia e valor
            try:
                valor = float(partes[4])
            except ValueError:
                pass
        try:
            data = dt.date(2000 + int(d["aamm"][:2]), int(d["aamm"][2:]), 1)
        except ValueError:
            data = None
        return {"tipo": "NFC-e" if d["modelo"] == "65" else "NF-e", "quem": dados.formatar_cnpj(d["cnpj"]),
                "numero": str(int(d["numero"])), "valor": valor, "data": data, "detalhe": ch,
                "obs": ("" if ok else "Chave de acesso inválida. ") + ("Valor não vem no QR: consulte o link" if valor is None
                                                                      else ""), "cor": "ok" if ok else "erro", "link": t}
    if re.match(r"(?i)https?://", t):
        dom = urllib.parse.urlparse(t).hostname or ""
        return {"tipo": "Link", "quem": dom, "numero": "", "valor": None, "data": None, "detalhe": t,
                "obs": "Confira o endereço antes de abrir", "cor": "info"}
    return {"tipo": "Texto", "quem": "", "numero": "", "valor": None, "data": None, "detalhe": t, "obs": "", "cor": None}


def ler_qr(v: dict) -> Resultado:
    ab = Aba("QR Codes", ["Arquivo", "Página", "Tipo", "Quem (nome, CNPJ ou site)", "Número", "Valor (R$)", "Mês/data",
                          "Conteúdo", "Observação"], [])
    sem, soma, n, ruins = [], 0.0, 0, 0
    for a in v["arquivos"]:
        nome = os.path.basename(a)
        try:
            qs = ler_arquivo(a)
        except Exception as e:  # noqa: BLE001
            sem.append([nome, str(e).splitlines()[0]])
            continue
        if not qs:
            sem.append([nome, "Nenhum QR Code encontrado"])
        for pg, t in qs:
            d = interpretar(t)
            n += 1
            ruins += d["cor"] == "erro"
            soma += d["valor"] or 0
            ab.add([nome, pg, d["tipo"], d["quem"], d["numero"], d["valor"],
                    d["data"].strftime("%m/%Y") if d["data"] else "", d["detalhe"], d["obs"]], d["cor"])
    abas = [ab] + ([Aba("Sem QR Code", ["Arquivo", "Motivo"], sem)] if sem else [])
    r = f"{n} QR Code(s) em {len(v['arquivos'])} arquivo(s). Soma dos valores: R$ {br(soma)}."
    if ruins:
        r += f"\nATENÇÃO: {ruins} código(s) com erro de controle. Não pague sem confirmar com quem enviou."
    return Resultado(r, abas, problemas=ruins)


# ------------------------------------------------------------------ criação
def imagem_qr(texto: str, lado: int = 600):
    import cv2
    from PIL import Image
    if not texto:
        raise ErroFuncao("Escreva o conteúdo do QR Code.")
    if len(texto.encode("utf-8")) > 1200:
        raise ErroFuncao("Texto longo demais para um QR Code (máximo perto de 1.200 letras).")
    p = cv2.QRCodeEncoder_Params()
    p.correction_level = cv2.QRCODE_ENCODER_CORRECT_LEVEL_M
    m = cv2.QRCodeEncoder_create(p).encode(texto)
    im = Image.fromarray(m).convert("L")
    if im.getpixel((0, 0)) < 128:        # garante a margem branca exigida pelo padrão
        b = Image.new("L", (im.width + 8, im.height + 8), 255)
        b.paste(im, (4, 4))
        im = b
    k = max(lado // im.width, 1)
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


def conteudo_qr(tipo: str, v: dict) -> str:
    if tipo == "Pix":
        val = F.numero(v["valor"], "Valor") if v.get("valor") else None
        return criar_pix(v["principal"], v.get("nome", ""), v.get("cidade", ""), val, v.get("ident", ""))
    t = v["principal"].strip()
    if not t:
        raise ErroFuncao("Preencha o conteúdo do QR Code.")
    if tipo == "Link":
        return t if re.match(r"(?i)[a-z]+:", t) else "https://" + t
    if tipo == "Wi-Fi":
        def e(s):
            return re.sub(r'([\\;,:"])', r"\\\1", s)
        s = v.get("nome", "")
        return f"WIFI:T:{'WPA' if s else 'nopass'};S:{e(t)};" + (f"P:{e(s)};" if s else "") + ";"
    if tipo == "WhatsApp":
        n = leitura.digitos(t)
        if len(n) in (10, 11):
            n = "55" + n
        if len(n) < 12:
            raise ErroFuncao("Digite o telefone com DDD, por exemplo 45 99999-0000.")
        m = v.get("nome", "").strip()
        return f"https://wa.me/{n}" + (f"?text={urllib.parse.quote(m)}" if m else "")
    return t


def salvar_qr(texto: str, destino: str, legenda: str = "") -> str:
    from PIL import Image, ImageDraw
    import graficos
    im = imagem_qr(texto, 900)
    if legenda:
        f = graficos._fonte(40, True)
        b = Image.new("L", (im.width, im.height + 80), 255)
        b.paste(im, (0, 0))
        d = ImageDraw.Draw(b)
        while d.textlength(legenda, font=f) > im.width - 30 and len(legenda) > 4:
            legenda = legenda[:-2].rstrip() + "…"
        d.text(((im.width - d.textlength(legenda, font=f)) / 2, im.height), legenda, fill=0, font=f)
        im = b
    if destino.lower().endswith(".pdf"):
        im.convert("RGB").save(destino, "PDF", resolution=200)
    else:
        im.save(destino)
    return "QR Code salvo."


F_LER = Ferr("ler_qr", "Lê os QR Codes de cupons (NFC-e), cobranças Pix e links dentro de PDFs, fotos e prints, e mostra para "
             "quem vai e quanto é antes de pagar.",
             ["Adicione os PDFs ou as fotos.", "Clique em Ler QR Codes.",
              "No Pix, confira o nome de quem recebe. Linha vermelha quer dizer código alterado ou danificado."],
             "Ler QR Codes", [C("arquivos", "arquivos", "PDFs ou imagens:", "Notas, cupons, boletos com Pix, fotos ou prints.",
                                tipos=T_QR, obrigatorio=True)],
             ler_qr, ["O cupom fiscal traz no QR a chave e o CNPJ da loja; o valor só vem quando a nota foi emitida sem internet.",
                      "Nada é pago nem aberto na internet por esta função.", "Dê dois cliques numa linha para ver o conteúdo inteiro."],
             "qr_codes", "Leitura de QR Code")
tela_ler = F.tela(F_LER)

AJUDA = F.ajuda([F_LER]) + """
@criar_qr
P: Cria um QR Code para receber Pix, abrir um link, conversar no WhatsApp, conectar no Wi-Fi ou mostrar um texto.
1. Escolha o tipo em «Tipo».
2. Preencha os campos; a imagem muda na hora.
3. Clique em Salvar imagem, ou em Copiar texto no caso do Pix copia e cola.
D: Teste com a câmera do celular antes de imprimir. No Pix, confira o nome que o banco mostra.
D: O QR funciona para sempre: ele é só o texto em forma de imagem, sem passar por nenhum site.
- Tipo: Escolhe o que o QR vai fazer quando for lido pelo celular.
- Salvar imagem: Grava o QR em PNG (para cartaz, etiqueta, site) ou PDF.
- Copiar texto: Copia o conteúdo. No Pix é o «copia e cola» que o cliente cola no banco.
- Legenda: Frase impressa embaixo do QR, por exemplo «Pague aqui com Pix».
"""


def criar_tela(pai, status):
    """Tela com prévia ao vivo."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from PIL import ImageTk
    from ui_ferramentas import TITULO
    ROT = {"Pix": [("principal", "Chave Pix:"), ("nome", "Nome de quem recebe:"), ("cidade", "Cidade:"),
                   ("valor", "Valor (vazio = quem paga digita):"), ("ident", "Identificação (opcional):")],
           "Link": [("principal", "Endereço (link):")],
           "WhatsApp": [("principal", "Telefone com DDD:"), ("nome", "Mensagem pronta (opcional):")],
           "Wi-Fi": [("principal", "Nome da rede:"), ("nome", "Senha da rede:")],
           "Texto": [("principal", "Texto:")]}
    pg = ttk.Frame(pai, padding=20)
    pg.status = status
    esq = ttk.Frame(pg)
    esq.pack(side="left", anchor="n", padx=(0, 30))
    dr = ttk.Frame(pg)
    dr.pack(side="left", fill="both", expand=True)
    tipo, leg = tk.StringVar(value="Pix"), tk.StringVar()
    vs = {k: tk.StringVar() for k in ("principal", "nome", "cidade", "valor", "ident")}
    ttk.Label(esq, text="Tipo:").grid(row=0, column=0, sticky="w")
    cb = ttk.Combobox(esq, textvariable=tipo, values=list(ROT), state="readonly", width=34)
    cb.grid(row=0, column=1, pady=6, sticky="w")
    campos = ttk.Frame(esq)
    campos.grid(row=1, column=0, columnspan=2, sticky="w")
    ttk.Label(esq, text="Legenda:").grid(row=2, column=0, sticky="w")
    ttk.Entry(esq, textvariable=leg, width=37).grid(row=2, column=1, pady=6, sticky="w")
    bt = ttk.Frame(esq)
    bt.grid(row=3, column=0, columnspan=2, sticky="w", pady=12)
    img = tk.Label(dr, bg="#ffffff", width=1)
    img.pack(anchor="n")
    txt = tk.Label(dr, fg="#475569", wraplength=420, justify="left", font=("Segoe UI", 9))
    txt.pack(anchor="n", pady=8)
    pg.texto = ""

    def atualizar(*_):
        pg.texto = ""
        try:
            pg.texto = conteudo_qr(tipo.get(), {k: v.get() for k, v in vs.items()})
            im = imagem_qr(pg.texto, 400)
            pg.foto = ImageTk.PhotoImage(im)
            img.configure(image=pg.foto, text="", width=im.width, height=im.height)
            txt.configure(text=pg.texto[:400], fg="#475569")
        except ErroFuncao as e:
            img.configure(image="", width=1, height=1)
            txt.configure(text=str(e) if vs["principal"].get() else "Preencha os campos ao lado: o QR Code aparece aqui.",
                          fg="#b45309")

    def montar(*_):
        for w in campos.winfo_children():
            w.destroy()
        for i, (k, r) in enumerate(ROT[tipo.get()]):
            ttk.Label(campos, text=r).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 8))
            ttk.Entry(campos, textvariable=vs[k], width=34).grid(row=i, column=1, sticky="w")
        atualizar()

    def salvar():
        if not pg.texto:
            messagebox.showinfo(TITULO, "Preencha os campos primeiro.")
            return
        d = filedialog.asksaveasfilename(title="Salvar QR Code", defaultextension=".png", initialfile="qrcode.png",
                                         filetypes=[("Imagem PNG", "*.png"), ("PDF", "*.pdf")])
        if d:
            import dois_arquivos
            try:
                real, _m = dois_arquivos.gravar(lambda x: salvar_qr(pg.texto, x, leg.get().strip()), d)
            except Exception as e:  # noqa: BLE001
                messagebox.showerror(TITULO, f"Não foi possível salvar:\n{e}")
                return
            status.set(f"QR Code salvo em: {real}")

    def copiar():
        if pg.texto:
            pg.clipboard_clear()
            pg.clipboard_append(pg.texto)
            status.set("Texto copiado.")
    ttk.Button(bt, text="Salvar imagem…", style="Grande.TButton", command=salvar).pack(side="left")
    ttk.Button(bt, text="Copiar texto", command=copiar).pack(side="left", padx=8)
    for v in vs.values():
        v.trace_add("write", atualizar)
    cb.bind("<<ComboboxSelected>>", montar)
    pg.tipo, pg.vs, pg.montar, pg.salvar = tipo, vs, montar, salvar
    montar()
    return pg
