"""Organizar documentos: identificar o tipo (nota, boleto, comprovante…), separar um PDF com vários documentos,
montar o dossiê de cada compra (pedido + nota + boleto + comprovante) e endireitar/limpar páginas escaneadas."""
from __future__ import annotations

import io
import os
import re
import shutil
import unicodedata

import ferramenta_simples as F
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado

# (tipo, [(palavra, peso)]) — o tipo com mais pontos ganha
TIPOS = [
    ("Nota fiscal", [("danfe", 5), ("nota fiscal", 4), ("nf-e", 3), ("nfs-e", 4), ("chave de acesso", 3), ("documento auxiliar", 2),
                     ("prestador de servicos", 2), ("natureza da operacao", 2)]),
    ("Boleto", [("linha digitavel", 3), ("beneficiario", 2), ("recibo do pagador", 4), ("ficha de compensacao", 4), ("nosso numero", 3),
                ("local de pagamento", 3), ("sacado", 1), ("boleto", 2)]),
    ("Comprovante de pagamento", [("comprovante de pagamento", 5), ("comprovante de transferencia", 5), ("comprovante pix", 5),
                                  ("autenticacao", 2), ("pagamento efetuado", 4), ("transacao efetuada", 3), ("id da transacao", 3),
                                  ("favorecido", 2), ("comprovante", 2)]),
    ("Pedido de compra", [("pedido de compra", 5), ("ordem de compra", 5), ("pedido n", 2), ("pedido", 1), ("solicitante", 1)]),
    ("Orçamento", [("orcamento", 4), ("proposta comercial", 4), ("validade da proposta", 3), ("cotacao", 3)]),
    ("Contrato", [("contrato", 3), ("contratante", 3), ("contratada", 3), ("clausula", 3), ("foro", 1), ("rescisao", 2)]),
    ("Recibo", [("recibo", 3), ("recebi de", 4), ("recebemos de", 4), ("a importancia de", 3)]),
    ("Guia de imposto", [("darf", 5), ("gnre", 5), ("documento de arrecadacao", 4), ("das ", 2), ("simples nacional", 2),
                         ("codigo da receita", 3), ("gps", 2), ("guia", 2)]),
    ("Extrato bancário", [("extrato", 4), ("saldo anterior", 4), ("saldo do dia", 3), ("lancamentos", 2), ("agencia", 1)]),
    ("Holerite", [("holerite", 5), ("contracheque", 5), ("recibo de pagamento de salario", 5), ("salario base", 3), ("inss", 1),
                  ("fgts do mes", 3), ("proventos", 3), ("descontos", 1)]),
    ("Certidão", [("certidao", 5), ("negativa de debitos", 4), ("regularidade", 3), ("crf", 2), ("fgts", 1), ("valida ate", 2)]),
    ("Conhecimento de transporte", [("dacte", 5), ("conhecimento de transporte", 5), ("ct-e", 3), ("remetente", 1), ("tomador", 1)]),
    ("Fatura", [("fatura", 4), ("duplicata", 3), ("vencimento da fatura", 3)]),
    ("Tabela de preços", [("tabela de precos", 5), ("lista de precos", 5)]),
]


def _plano(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").lower()


def tipo_do_texto(texto: str) -> tuple[str, int]:
    p = _plano(texto)
    melhor, pts = "Outro", 0
    for tipo, chaves in TIPOS:
        s = sum(peso for k, peso in chaves if k in p)
        if s > pts:
            melhor, pts = tipo, s
    return (melhor, pts) if pts >= 3 else ("Outro", pts)


def _texto_paginas(arquivo: str, maximo: int | None = None) -> list[str]:
    import pymupdf

    import dados
    with pymupdf.open(dados.texto_pdf(arquivo)) as d:
        n = d.page_count if maximo is None else min(maximo, d.page_count)
        return [d[i].get_text() for i in range(n)]


def tipo(arquivo: str) -> str:
    if arquivo.lower().endswith(".xml"):
        import leitura
        cab = leitura.cabecalho_xml(arquivo)
        return "Conhecimento de transporte" if "infCte" in cab else "Nota fiscal"
    return tipo_do_texto("\n".join(_texto_paginas(arquivo, 2)))[0]


def _confianca(pts: int) -> str:
    return "alta" if pts >= 8 else "média" if pts >= 5 else "baixa"


def _valor(t) -> float | None:
    import leitura
    return leitura.num(t) if t not in (None, "") else None


def info(arquivo: str) -> dict:
    import dados
    import leitura
    if arquivo.lower().endswith(".xml"):
        n = leitura.nota(arquivo, itens=False)
        return {"tipo": tipo(arquivo), "pontos": 10, "numero": n.numero, "empresa": n.emitente, "cnpj": n.cnpj, "valor": n.total,
                "data": n.data, "texto": ""}
    txt = "\n".join(_texto_paginas(arquivo, 3))
    t, pts = tipo_do_texto(txt)
    i = dados.ler_info(arquivo)
    valor = _valor(i.valor)
    if valor is None:
        m = re.search(r"(?:valor\s*(?:do\s*documento|cobrado|pago|total)?|total)\s*:?\s*R?\$?\s*(\d{1,3}(?:\.\d{3})*,\d{2})", txt, re.I)
        valor = _valor(m.group(1)) if m else None
    import datetime as dt
    data = None
    if i.data:
        try:
            data = dt.date.fromisoformat(i.data)
        except ValueError:
            pass
    return {"tipo": t, "pontos": pts, "numero": i.numero, "empresa": i.empresa, "cnpj": i.cnpj, "valor": valor, "data": data, "texto": txt}


# ------------------------------------------------------------------ 26. identificar tipo
def classificar_docs(v: dict) -> Resultado:
    a = Aba("Documentos", ["Arquivo", "Tipo", "Certeza", "Número", "Empresa", "CNPJ", "Valor", "Data", "Copiado para"], [])
    por = {}
    pasta = v.get("pasta") or ""
    for arq in v["arquivos"]:
        try:
            d = info(arq)
        except Exception as e:  # noqa: BLE001
            a.add([os.path.basename(arq), "Não deu para ler", "", "", "", "", None, None, str(e)[:80]], "erro")
            continue
        destino = ""
        if pasta:
            sub = os.path.join(pasta, d["tipo"])
            os.makedirs(sub, exist_ok=True)
            destino = os.path.join(sub, os.path.basename(arq))
            k = 2
            while os.path.exists(destino):
                b, e = os.path.splitext(os.path.basename(arq))
                destino = os.path.join(sub, f"{b} ({k}){e}")
                k += 1
            shutil.copy2(arq, destino)
        if v.get("etiquetar"):
            import etiquetas
            etiquetas.marcar([arq], [d["tipo"]])
        por[d["tipo"]] = por.get(d["tipo"], 0) + 1
        a.add([os.path.basename(arq), d["tipo"], _confianca(d["pontos"]), d["numero"], d["empresa"], d["cnpj"], d["valor"], d["data"],
               os.path.relpath(destino, pasta) if destino else ""], "aviso" if d["tipo"] == "Outro" or d["pontos"] < 5 else None)
    resumo = f"{len(a.linhas)} documentos: " + ", ".join(f"{n} {t.lower()}" for t, n in sorted(por.items(), key=lambda x: -x[1]))
    if pasta:
        resumo += f"\nCópias separadas por tipo em {pasta}"
    return Resultado(resumo, [a], grafico=("pizza", list(por), [("Documentos", list(por.values()))], "Tipos de documento") if por else None,
                     problemas=por.get("Outro", 0))


# ------------------------------------------------------------------ 25. separar PDF com vários documentos
_RE_CHAVE = re.compile(r"(?:\d{4}\s?){11}")
_RE_PRIMEIRA = re.compile(r"(?i)(folha|p[aá]gina|fl\.?)\s*0?1\s*(/|de)\s*\d+")
_RE_CONTINUA = re.compile(r"(?i)(folha|p[aá]gina|fl\.?)\s*0?([2-9]|\d{2,})\s*(/|de)\s*\d+|continua[cç][aã]o")


def _assinatura(txt: str) -> dict:
    import dados
    import fiscal
    import leitura
    s = {"chave": "", "tipo": "Outro", "pts": 0, "numero": "", "primeira": bool(_RE_PRIMEIRA.search(txt)),
         "continua": bool(_RE_CONTINUA.search(txt))}
    for m in _RE_CHAVE.finditer(txt):
        c = leitura.digitos(m.group(0))
        if fiscal.chave_valida(c):
            s["chave"] = c
            break
    s["tipo"], s["pts"] = tipo_do_texto(txt[:1500])
    m = dados._RE_NUMERO.search(txt)
    if m:
        s["numero"] = m.group(1).strip(".-/")
    return s


def limites(textos: list[str]) -> list[tuple[int, int]]:
    """[(primeira, última)] de cada documento dentro do PDF (0-based)."""
    if not textos:
        return []
    ini, atual, out = 0, _assinatura(textos[0]), []
    for i in range(1, len(textos)):
        s = _assinatura(textos[i])
        novo = False
        if s["continua"] or not textos[i].strip():
            novo = False
        elif s["chave"] and atual["chave"]:
            novo = s["chave"] != atual["chave"]
        elif s["primeira"]:
            novo = True
        elif s["pts"] >= 5 and (s["tipo"] != atual["tipo"] or (s["numero"] and atual["numero"] and s["numero"] != atual["numero"])):
            novo = True
        elif s["chave"] and not atual["chave"] and atual["pts"] >= 5:
            novo = True
        if novo:
            out.append((ini, i - 1))
            ini, atual = i, s
        elif s["chave"] and not atual["chave"]:
            atual = dict(atual, chave=s["chave"])
    out.append((ini, len(textos) - 1))
    return out


def separar(v: dict) -> Resultado:
    import pymupdf

    import dados
    arq, pasta = v["arquivo"], v["pasta"]
    if not pasta:
        raise ErroFuncao("Escolha a pasta onde salvar os documentos separados.")
    os.makedirs(pasta, exist_ok=True)
    pdf = dados.texto_pdf(arq)
    with pymupdf.open(pdf) as d:
        textos = [p.get_text() for p in d]
        partes = limites(textos)
        a = Aba("Documentos separados", ["Arquivo criado", "Páginas", "Tipo", "Número", "Empresa", "Valor"], [])
        saidas, usados = [], set()
        for n, (i, j) in enumerate(partes, 1):
            novo = pymupdf.open()
            novo.insert_pdf(d, from_page=i, to_page=j)
            txt = "\n".join(textos[i:j + 1])
            t, _ = tipo_do_texto(txt)
            tmp = os.path.join(pasta, f"_parte{n}.pdf")
            novo.save(tmp)
            novo.close()
            inf = dados.ler_info(tmp)
            nome = dados.nome_por_modelo(dados.InfoDoc(t if t != "Outro" else "Documento", inf.numero, inf.empresa, inf.data, inf.cnpj,
                                                       inf.valor), "{tipo} {numero} - {empresa}", f"Documento {n}")
            base, k = nome, 2
            while nome.casefold() in usados:
                nome = f"{base} ({k})"
                k += 1
            usados.add(nome.casefold())
            destino = os.path.join(pasta, nome + ".pdf")
            if os.path.exists(destino):
                os.remove(destino)
            os.replace(tmp, destino)
            saidas.append(destino)
            a.add([os.path.basename(destino), f"{i + 1}" if i == j else f"{i + 1} a {j + 1}", t, inf.numero, inf.empresa, _valor(inf.valor)])
    return Resultado(f"{len(partes)} documentos separados de «{os.path.basename(arq)}» ({len(textos)} páginas).\nConfira na lista: "
                     "se algum ficou junto ou partido, use «Dividir PDF» para ajustar.", [a], arquivos=saidas)


# ------------------------------------------------------------------ 27. dossiê da compra
def _digs(t) -> str:
    return re.sub(r"\D", "", str(t or ""))


def _pontos(doc: dict, nota: dict) -> int:
    p = 0
    num = (nota.get("numero") or "").lstrip("0")
    if num and len(num) >= 3 and re.search(rf"(?<!\d)0*{re.escape(num)}(?!\d)", doc.get("texto") or ""):
        p += 3
    if _digs(doc.get("cnpj")) and _digs(doc.get("cnpj")) == _digs(nota.get("cnpj")):
        p += 2
    if doc.get("valor") is not None and nota.get("valor") is not None and abs(doc["valor"] - nota["valor"]) < 0.01:
        p += 2
    if nota.get("cnpj") and _digs(nota["cnpj"]) and _digs(nota["cnpj"]) in _digs(doc.get("texto")):
        p += 1
    return p


def dossie(v: dict) -> Resultado:
    import pymupdf

    import dados
    pasta = v["pasta"]
    if not pasta:
        raise ErroFuncao("Escolha a pasta onde salvar os dossiês.")
    os.makedirs(pasta, exist_ok=True)
    docs = []
    for arq in v["arquivos"]:
        try:
            d = info(arq)
        except Exception as e:  # noqa: BLE001
            d = {"tipo": "Outro", "erro": str(e), "texto": "", "valor": None, "cnpj": "", "numero": ""}
        d["arquivo"] = arq
        docs.append(d)
    notas = [d for d in docs if d["tipo"] == "Nota fiscal"]
    if not notas:
        raise ErroFuncao("Não encontrei nenhuma nota fiscal entre os arquivos. O dossiê é montado em volta de cada nota.")
    grupos = {id(n): {"nota": n, "outros": []} for n in notas}
    soltos = []
    for d in docs:
        if d["tipo"] == "Nota fiscal":
            continue
        melhor = max(notas, key=lambda n: _pontos(d, n))
        if _pontos(d, melhor) >= 2:
            grupos[id(melhor)]["outros"].append(d)
        else:
            soltos.append(d)
    a = Aba("Dossiês", ["Nota", "Fornecedor", "Valor da nota", "Pedido", "Boleto", "Comprovante", "Outros", "Situação", "Arquivo"], [])
    saidas = []
    for g in grupos.values():
        n = g["nota"]
        tem = {t: [d for d in g["outros"] if d["tipo"] == t] for t in ("Pedido de compra", "Boleto", "Comprovante de pagamento")}
        outros = [d for d in g["outros"] if d["tipo"] not in tem]
        problemas = [f"falta {t.split()[0].lower()}" for t, lst in tem.items() if not lst]
        for t in ("Boleto", "Comprovante de pagamento"):
            for d in tem[t]:
                if d.get("valor") is not None and n.get("valor") is not None and abs(d["valor"] - n["valor"]) >= 0.01:
                    problemas.append(f"{t.split()[0].lower()} de R$ {F.br(d['valor'])} ≠ nota R$ {F.br(n['valor'])}")
        nome = dados.nome_por_modelo(dados.InfoDoc("Dossiê nota", n.get("numero", ""), n.get("empresa", "")), "{tipo} {numero} - {empresa}",
                                     "Dossie")
        destino = os.path.join(pasta, nome + ".pdf")
        out = pymupdf.open()
        capa = out.new_page(width=595, height=842)
        capa.draw_rect(pymupdf.Rect(0, 0, 595, 80), color=None, fill=(0.06, 0.46, 0.43))
        capa.insert_text((40, 50), f"Dossiê da nota {n.get('numero') or ''}", fontsize=20, color=(1, 1, 1), fontname="hebo")
        y = 115
        linhas = [("Fornecedor", n.get("empresa") or ""), ("CNPJ", n.get("cnpj") or ""),
                  ("Valor da nota", f"R$ {F.br(n['valor'])}" if n.get("valor") is not None else "—"),
                  ("Situação", "Completo e conferido" if not problemas else "; ".join(problemas))]
        for rot, val in linhas:
            capa.insert_text((40, y), rot + ":", fontsize=11, fontname="hebo")
            capa.insert_textbox(pymupdf.Rect(160, y - 11, 560, y + 30), val, fontsize=11, fontname="helv",
                                color=(0.7, 0.1, 0.1) if rot == "Situação" and problemas else (0, 0, 0))
            y += 24
        y += 10
        capa.insert_text((40, y), "Documentos neste dossiê:", fontsize=11, fontname="hebo")
        y += 20
        for d in [n] + g["outros"]:
            capa.insert_text((50, y), f"• {d['tipo']}: {os.path.basename(d['arquivo'])}"
                             + (f"  (R$ {F.br(d['valor'])})" if d.get("valor") is not None else ""), fontsize=10, fontname="helv")
            y += 16
        for d in [n] + g["outros"]:
            try:
                with pymupdf.open(dados.texto_pdf(d["arquivo"])) as src:
                    out.insert_pdf(src)
            except Exception:  # noqa: BLE001
                pass
        out.set_metadata({"title": nome, "producer": "GoDocs", "creator": "GoDocs"})
        out.save(destino)
        out.close()
        saidas.append(destino)

        def nomes(lst):
            return ", ".join(os.path.basename(d["arquivo"]) for d in lst)
        a.add([n.get("numero"), n.get("empresa"), n.get("valor"), nomes(tem["Pedido de compra"]), nomes(tem["Boleto"]),
               nomes(tem["Comprovante de pagamento"]), nomes(outros), "Completo" if not problemas else "; ".join(problemas),
               os.path.basename(destino)], "ok" if not problemas else "erro")
    abas = [a]
    if soltos:
        b = Aba("Sem nota correspondente", ["Arquivo", "Tipo", "Valor", "CNPJ"], [])
        for d in soltos:
            b.add([os.path.basename(d["arquivo"]), d["tipo"], d.get("valor"), d.get("cnpj")], "aviso")
        abas.append(b)
    comp = sum(1 for c in a.cores if c == "ok")
    return Resultado(f"{len(grupos)} dossiês montados: {comp} completos, {len(grupos) - comp} com pendência"
                     + (f" • {len(soltos)} documentos sem nota correspondente" if soltos else ""), abas, arquivos=saidas,
                     problemas=len(grupos) - comp + len(soltos))


# ------------------------------------------------------------------ 23. endireitar e limpar escaneados
def _angulo(img) -> float:
    import numpy as np
    from PIL import Image
    g = img.convert("L")
    g.thumbnail((900, 900))
    a = np.asarray(g, dtype=np.uint8)
    limiar = min(160, int(a.mean() * 0.8))
    binar = Image.fromarray(((a < limiar) * 255).astype(np.uint8))
    melhor, mv = 0.0, -1.0
    for passo, faixa in ((1.0, [x * 1.0 for x in range(-8, 9)]), (0.2, None)):
        if faixa is None:
            faixa = [melhor + x * passo for x in range(-5, 6)]
        for ang in faixa:
            r = np.asarray(binar.rotate(ang, resample=Image.NEAREST, fillcolor=0), dtype=np.float32)
            v = float(np.var(r.sum(axis=1)))
            if v > mv:
                melhor, mv = ang, v
    return melhor


def _tirar_bordas(g):
    """Sombras escuras grudadas nas bordas (tampa do scanner): linhas/colunas quase todas escuras viram branco."""
    import numpy as np
    from PIL import Image
    a = np.asarray(g).copy()
    h, w = a.shape
    escuro = a < 90
    lim_h, lim_w = max(1, h // 10), max(1, w // 10)
    for i in range(lim_h):
        if escuro[i].mean() <= 0.5:
            break
        a[i] = 255
    for i in range(1, lim_h + 1):
        if escuro[-i].mean() <= 0.5:
            break
        a[-i] = 255
    for j in range(lim_w):
        if escuro[:, j].mean() <= 0.5:
            break
        a[:, j] = 255
    for j in range(1, lim_w + 1):
        if escuro[:, -j].mean() <= 0.5:
            break
        a[:, -j] = 255
    return Image.fromarray(a)


def endireitar_imagem(img, limpar: bool = True):
    from PIL import Image, ImageFilter, ImageOps
    g = img.convert("L")
    if limpar:
        g = _tirar_bordas(g)          # antes de girar: a sombra acompanha a borda do scanner
    ang = _angulo(g)
    if abs(ang) >= 0.2:
        g = g.rotate(ang, resample=Image.BICUBIC, expand=False, fillcolor=255)
    if limpar:
        g = ImageOps.autocontrast(g, cutoff=1)
        g = g.filter(ImageFilter.MedianFilter(3))
        g = g.point(lambda p: 255 if p > 200 else p)          # fundo branco
    return g, ang


def endireitar(v: dict) -> Resultado:
    import pymupdf
    from PIL import Image
    arq = v["arquivo"]
    pasta = v.get("pasta") or os.path.dirname(os.path.abspath(arq))
    os.makedirs(pasta, exist_ok=True)
    destino = os.path.join(pasta, os.path.splitext(os.path.basename(arq))[0] + " (arrumado).pdf")
    dpi = 200
    a = Aba("Páginas", ["Página", "Inclinação corrigida (graus)", "Tinha texto?"], [])
    out = pymupdf.open()
    with pymupdf.open(arq) as d:
        for pg in d:
            tem_txt = bool(pg.get_text().strip()) and not pg.get_images()
            if tem_txt and not v.get("todas"):
                out.insert_pdf(d, from_page=pg.number, to_page=pg.number)
                a.add([pg.number + 1, 0.0, "sim (mantida como está)"])
                continue
            pix = pg.get_pixmap(dpi=dpi)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            g, ang = endireitar_imagem(img, v.get("limpar", True))
            buf = io.BytesIO()
            g.save(buf, "PNG", optimize=True)
            nova = out.new_page(width=pg.rect.width, height=pg.rect.height)
            nova.insert_image(nova.rect, stream=buf.getvalue())
            a.add([pg.number + 1, round(-ang, 1), "não"], "ok" if abs(ang) >= 0.2 else None)
    extra = ""
    if v.get("ocr"):
        import ocr
        if ocr.disponivel():
            inf = ocr.ocr_documento(out, so_sem_texto=True)
            ocr._marcar(out, inf)
            extra = f" OCR: {inf['palavras']} palavras."
    out.save(destino, garbage=3, deflate=True)
    out.close()
    n = sum(1 for l in a.linhas if l[1])
    return Resultado(f"{len(a.linhas)} páginas processadas, {n} endireitadas.{extra}", [a], arquivos=[destino])


# ------------------------------------------------------------------ telas
T_DOCS = [("Documentos", "*.pdf *.xml *.jpg *.jpeg *.png *.docx *.xlsx")]
F_CLASS = Ferr("classificar_docs", "Descobre o tipo de cada documento (nota, boleto, comprovante, contrato, guia, holerite, certidão…) e "
               "pode separar cópias em pastas por tipo.",
               ["Adicione os documentos (ou uma pasta inteira).", "Se quiser, escolha uma pasta para separar as cópias por tipo.",
                "Clique em «Identificar»."], "Identificar", [
                   C("arquivos", "arquivos", "Documentos:", "PDF, XML ou imagens (escaneados passam por OCR).", obrigatorio=True,
                     tipos=T_DOCS),
                   C("pasta", "pasta", "Separar cópias em (opcional):", "Cria uma subpasta para cada tipo. Os originais ficam onde estão."),
                   C("marcar", "etiquetar", "Etiquetar cada documento com o tipo", "Aparece em «Etiquetas e observações».", False)],
               classificar_docs, ["«Certeza baixa» em amarelo: confira o tipo à mão.",
                                  "As listas de verificação usam este reconhecimento para sugerir a lista certa."], "tipos_documentos",
               "Identificar documentos")
F_SEP = Ferr("separar_notas", "Separa um PDF com vários documentos escaneados juntos (várias notas, boletos, comprovantes) em um "
             "arquivo para cada documento, já com nome pelo conteúdo.",
             ["Escolha o PDF com vários documentos.", "Escolha a pasta de saída.", "Clique em «Separar documentos»."],
             "Separar documentos", [
                 C("arquivo", "arquivo", "PDF com vários documentos:", "Ex.: o lote do scanner com 20 notas.", obrigatorio=True,
                   tipos=[("PDF", "*.pdf")]),
                 C("pasta", "pasta", "Salvar em:", "Um PDF por documento.", obrigatorio=True)],
             separar, ["O app usa a chave de acesso da nota, o tipo de documento, o número e marcas como «Folha 1/2» para "
                       "saber onde cada documento começa.", "Notas com várias folhas ficam juntas."], "documentos_separados",
             "Separar documentos")
F_DOS = Ferr("dossie", "Junta, para cada nota fiscal, o pedido, o boleto e o comprovante de pagamento num único PDF com capa, e "
             "avisa o que está faltando ou com valor diferente.",
             ["Adicione todos os documentos do período (pedidos, notas, boletos, comprovantes), misturados.",
              "Escolha a pasta dos dossiês.", "Clique em «Montar dossiês»."], "Montar dossiês", [
                 C("arquivos", "arquivos", "Documentos:", "Tudo misturado: o app descobre o que é cada um.", obrigatorio=True, tipos=T_DOCS),
                 C("pasta", "pasta", "Salvar dossiês em:", "Um PDF por nota.", obrigatorio=True)],
             dossie, ["Os documentos são ligados à nota pelo número da nota citado, CNPJ e valor.",
                      "Bom para auditoria e para o contador: cada compra com tudo junto."], "dossies", "Dossiê da compra")
F_END = Ferr("endireitar", "Endireita páginas escaneadas tortas, deixa o fundo branco, tira sombras das bordas e pode reconhecer o "
             "texto (OCR).",
             ["Escolha o PDF escaneado.", "Escolha onde salvar.", "Clique em «Endireitar e limpar»."], "Endireitar e limpar", [
                 C("arquivo", "arquivo", "PDF escaneado:", "Páginas que são imagens (scanner ou foto).", obrigatorio=True,
                   tipos=[("PDF", "*.pdf")]),
                 C("pasta", "pasta", "Salvar na pasta:", "O novo PDF termina com «(arrumado)». Em branco: na mesma pasta do original."),
                 C("marcar", "limpar", "Limpar (fundo branco, contraste, sem sombra nas bordas)", "", True),
                 C("marcar", "ocr", "Reconhecer texto (OCR)", "Deixa o PDF pesquisável.", True),
                 C("marcar", "todas", "Processar também páginas que já têm texto", "Normalmente elas ficam como estão.", False)],
             endireitar, ["Corrige inclinações de até 8 graus.", "Para fotos tiradas com o celular, use «Digitalizar para PDF»."],
             "escaneado_arrumado", agendar=False)

FERRS = [F_CLASS, F_SEP, F_DOS, F_END]
tela_classificar, tela_separar, tela_dossie, tela_endireitar = map(F.tela, FERRS)
AJUDA = F.ajuda(FERRS)
