"""Revisão das diferenças na tela: aceitar, rejeitar ou comentar cada mudança, com registro de quem decidiu.

Também: áreas ignoradas por fornecedor, trecho de páginas, só números e datas, texto que mudou de lugar,
diferenças de imagem e de formatação, leituras duvidosas do OCR (com correção), selo de integridade,
resumo em linguagem simples, revisão salva para continuar depois e relatório (PDF ou Excel).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, field

import pymupdf

import comparador_core as core
import guardados
from comparador_core import Diferenca, Palavra

ARQ_REVISOES = "revisoes"
ARQ_AREAS = "areas_ignoradas"
ESTADOS = ("pendente", "aceita", "rejeitada")
CATEGORIAS = {"texto": "Texto", "numero": "Número ou data", "movido": "Mudou de lugar", "imagem": "Imagem",
              "formatacao": "Formatação"}


class ErroRevisao(ValueError):
    pass


@dataclass
class Opcoes:
    maiusculas: bool = False         # ignorar maiúsculas/minúsculas
    pontuacao: bool = False          # ignorar pontuação
    so_numeros: bool = False         # só valores, datas e outros números
    movidos: bool = True             # reconhecer texto que só mudou de lugar
    imagens: bool = True             # comparar as imagens das páginas
    formatacao: bool = False         # fonte, tamanho e negrito do texto igual
    perfil: str = ""                 # áreas ignoradas (nome do perfil, ex.: fornecedor)
    paginas_a: str = ""              # trecho: "1-3, 5" (vazio = todas)
    paginas_b: str = ""
    correcoes: dict = field(default_factory=dict)   # leituras do OCR corrigidas: "lado|pág|x|y" -> texto


# ------------------------------------------------------------------ trecho de páginas

def paginas(txt: str, total: int) -> set[int] | None:
    """'1-3, 5' -> {0, 1, 2, 4} (índices). Vazio -> None (todas)."""
    txt = (txt or "").strip()
    if not txt:
        return None
    out: set[int] = set()
    for parte in re.split(r"[;,]", txt):
        parte = parte.strip()
        if not parte:
            continue
        m = re.fullmatch(r"(\d+)\s*(?:-|a|até)\s*(\d+|fim)", parte, re.I)
        if m:
            ini, fim = int(m.group(1)), total if m.group(2).lower() == "fim" else int(m.group(2))
        elif parte.isdigit():
            ini = fim = int(parte)
        else:
            raise ErroRevisao(f"«{parte}» não é um trecho de páginas. Use, por exemplo: 1-3, 5")
        if ini < 1 or fim < ini:
            raise ErroRevisao(f"Trecho «{parte}» inválido: a primeira página é 1 e o fim vem depois do começo.")
        if ini > total:
            raise ErroRevisao(f"O documento só tem {total} página(s); «{parte}» está fora.")
        out.update(range(ini - 1, min(fim, total)))
    return out


# ------------------------------------------------------------------ áreas ignoradas (perfis)

def perfis() -> list[dict]:
    return guardados.ler(ARQ_AREAS, [])


def perfil(nome: str) -> dict | None:
    return next((p for p in perfis() if p["nome"].casefold() == (nome or "").casefold()), None)


def salvar_perfil(nome: str, areas: list[dict]) -> dict:
    """areas: [{"pagina": None (todas) ou nº, "x0", "y0", "x1", "y1"}] em frações da página (0 a 1)."""
    nome = (nome or "").strip()
    if not nome:
        raise ErroRevisao("Dê um nome ao perfil (por exemplo, o nome do fornecedor).")
    limpas = []
    for a in areas:
        x0, x1 = sorted((float(a["x0"]), float(a["x1"])))
        y0, y1 = sorted((float(a["y0"]), float(a["y1"])))
        x0, y0, x1, y1 = (max(0.0, min(1.0, v)) for v in (x0, y0, x1, y1))
        if x1 - x0 < 0.005 or y1 - y0 < 0.005:
            continue
        limpas.append({"pagina": a.get("pagina") or None, "x0": round(x0, 4), "y0": round(y0, 4), "x1": round(x1, 4),
                       "y1": round(y1, 4), "nome": (a.get("nome") or "").strip()})
    novo = {"nome": nome, "areas": limpas, "atualizado": dt.datetime.now().isoformat(timespec="seconds")}

    def mudar(lst):
        lst[:] = [p for p in lst if p["nome"].casefold() != nome.casefold()] + [novo]
    guardados.mudar(ARQ_AREAS, mudar, [])
    return novo


def apagar_perfil(nome: str) -> None:
    guardados.mudar(ARQ_AREAS, lambda lst: lst.__setitem__(slice(None), [p for p in lst if p["nome"] != nome]), [])


def _dentro(p: Palavra, tam: pymupdf.Rect, areas: list[dict]) -> bool:
    cx = ((p.rect.x0 + p.rect.x1) / 2 - tam.x0) / max(tam.width, 1)
    cy = ((p.rect.y0 + p.rect.y1) / 2 - tam.y0) / max(tam.height, 1)
    return any((a["pagina"] in (None, p.pagina + 1)) and a["x0"] <= cx <= a["x1"] and a["y0"] <= cy <= a["y1"]
               for a in areas)


# ------------------------------------------------------------------ OCR: leituras duvidosas

_RE_SUSPEITA = re.compile(
    r"^(?=.*\d)(?=.*[OoIlSBZ|¢§])[\dOoIlSBZ|¢§.,/:\-R$%]+$"     # número com letra parecida (0/O, 1/l, 5/S, 8/B, 2/Z)
    r"|^\d+[.,]\d*[.,]\d*[.,]\d+[.,]?\d*$"                     # separadores demais (1.2,3.4,5)
    r"|^\d[\d.,]*[^\w\s.,/%$:\-()]+[\d.,]*$")                   # símbolo estranho colado no número


def duvidosa(txt: str) -> bool:
    t = txt.strip("()[]{};:")
    if len(t) < 2:
        return False
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2,4}|R\$|\d{1,3}(?:\.\d{3})+(?:,\d+)?%?|\d+(?:[.,]\d+)?%?", t):
        return False
    return bool(_RE_SUSPEITA.match(t))


def lidas_por_ocr(caminho_pdf: str) -> bool:
    try:
        with pymupdf.open(caminho_pdf) as d:
            m = d.metadata or {}
            return "ocr" in (m.get("keywords") or "").lower() or "ocr" in (m.get("producer") or "").lower()
    except Exception:  # noqa: BLE001
        return False


def chave_palavra(lado: str, p: Palavra) -> str:
    return f"{lado}|{p.pagina + 1}|{round(p.rect.x0)}|{round(p.rect.y0)}"


def suspeitas(pdf_a: str, pdf_b: str, so_ocr: bool = True) -> list[tuple[str, Palavra]]:
    """Palavras com cara de leitura errada do OCR (ex.: 1O0,00 com letra O). Só nos documentos lidos por OCR,
    a não ser que so_ocr=False."""
    out = []
    for lado, c in (("a", pdf_a), ("b", pdf_b)):
        if so_ocr and not lidas_por_ocr(c):
            continue
        with pymupdf.open(c) as d:
            for p in core.extrair_palavras(d):
                if duvidosa(p.texto):
                    out.append((lado, p))
    return out


# ------------------------------------------------------------------ estilo (formatação) e imagens

def _estilos(doc: pymupdf.Document) -> dict[int, list[tuple[pymupdf.Rect, str, int, bool]]]:
    out: dict[int, list] = {}
    for n, pg in enumerate(doc):
        lst = []
        for b in pg.get_text("dict").get("blocks", []):
            for ln in b.get("lines", []):
                for sp in ln.get("spans", []):
                    fonte = re.sub(r"^[A-Z]{6}\+", "", sp.get("font", ""))
                    negrito = bool(sp.get("flags", 0) & 16) or "bold" in fonte.lower()
                    lst.append((pymupdf.Rect(sp["bbox"]), fonte.split("-")[0].split(",")[0], round(sp.get("size", 0)), negrito))
        out[n] = lst
    return out


def _estilo_de(p: Palavra, estilos) -> tuple | None:
    c = pymupdf.Point((p.rect.x0 + p.rect.x1) / 2, (p.rect.y0 + p.rect.y1) / 2)
    for r, fonte, tam, neg in estilos.get(p.pagina, []):
        if c in r:
            return fonte, tam, neg
    return None


def _desc_estilo(e) -> str:
    return f"{e[0]} {e[1]} pt{' negrito' if e[2] else ''}" if e else "?"


def diferencas_formatacao(res: core.Resultado, pdf_a: str, pdf_b: str) -> list[Diferenca]:
    """Texto igual nos dois, mas com fonte, tamanho ou negrito diferente."""
    with pymupdf.open(pdf_a) as da, pymupdf.open(pdf_b) as db:
        ea, eb = _estilos(da), _estilos(db)
    out: list[Diferenca] = []
    grupo_a: list[Palavra] = []
    grupo_b: list[Palavra] = []
    detalhe = ""

    def fechar():
        nonlocal grupo_a, grupo_b
        if grupo_a:
            d = Diferenca("alterado", core.juntar(grupo_a), core.juntar(grupo_b), sorted({p.pagina + 1 for p in grupo_a}),
                          sorted({p.pagina + 1 for p in grupo_b}), grupo_a, grupo_b)
            d.categoria, d.detalhe = "formatacao", detalhe
            out.append(d)
        grupo_a, grupo_b = [], []

    for op, i1, i2, j1, j2 in res.opcodes:
        if op != "equal":
            fechar()
            continue
        for pa, pb in zip(res.palavras_a[i1:i2], res.palavras_b[j1:j2]):
            sa, sb = _estilo_de(pa, ea), _estilo_de(pb, eb)
            if sa and sb and sa != sb:
                d_atual = f"{_desc_estilo(sa)} → {_desc_estilo(sb)}"
                if grupo_a and (d_atual != detalhe or pa.linha != grupo_a[-1].linha):
                    fechar()
                detalhe = d_atual
                grupo_a.append(pa)
                grupo_b.append(pb)
            else:
                fechar()
        fechar()
    return out[:300]


def diferencas_imagens(res: core.Resultado, pdf_a: str, pdf_b: str) -> list[Diferenca]:
    """Imagens trocadas, retiradas ou incluídas em cada par de páginas (pela impressão digital da imagem)."""
    out: list[Diferenca] = []
    with pymupdf.open(pdf_a) as da, pymupdf.open(pdf_b) as db:
        pares = [(p.a, p.b) for p in res.paginas] if res.paginas else \
            [(i if i < da.page_count else None, i if i < db.page_count else None) for i in range(max(da.page_count, db.page_count))]
        for ia, ib in pares:
            if ia is None or ib is None:
                continue
            def imgs(doc, i):
                lst = []
                for x in doc[i].get_image_info(hashes=True):
                    r = pymupdf.Rect(x["bbox"])
                    if r.width > 12 and r.height > 12 and r.is_valid:
                        lst.append((x.get("digest", b"").hex() if isinstance(x.get("digest"), bytes) else str(x.get("digest")), r))
                return lst
            la, lb = imgs(da, ia), imgs(db, ib)
            dig_b = [d for d, _ in lb]
            dig_a = [d for d, _ in la]
            sobra_a = [(d, r) for d, r in la if d not in dig_b]
            sobra_b = [(d, r) for d, r in lb if d not in dig_a]
            usados = set()
            for d, r in sobra_a:
                # imagem na mesma posição com outra imagem = trocada
                par = next((k for k, (_, r2) in enumerate(sobra_b) if k not in usados and abs(r2.x0 - r.x0) < 25 and abs(r2.y0 - r.y0) < 25), None)
                pa = Palavra(ia, r, "[imagem]", -1, -1)
                if par is not None:
                    usados.add(par)
                    pb = Palavra(ib, sobra_b[par][1], "[imagem]", -1, -1)
                    dd = Diferenca("alterado", "[imagem]", "[outra imagem]", [ia + 1], [ib + 1], [pa], [pb])
                else:
                    dd = Diferenca("removido", "[imagem]", "", [ia + 1], [ib + 1], [pa], [],
                                   (ib, pymupdf.Point(r.x0, r.y0)))
                dd.categoria, dd.detalhe = "imagem", ""
                out.append(dd)
            for k, (d, r) in enumerate(sobra_b):
                if k in usados:
                    continue
                dd = Diferenca("adicionado", "", "[imagem]", [ia + 1], [ib + 1], [], [Palavra(ib, r, "[imagem]", -1, -1)])
                dd.categoria, dd.detalhe = "imagem", ""
                out.append(dd)
    return out


# ------------------------------------------------------------------ comparar

def _categoria(d: Diferenca) -> str:
    if d.tipo == "movido":
        return "movido"
    return "numero" if re.search(r"\d", d.texto_a + d.texto_b) else "texto"


def assinatura(d: Diferenca, n: int) -> str:
    base = f"{getattr(d, 'categoria', '')}|{d.tipo}|{d.texto_a}|{d.texto_b}"
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:16] + f"#{n}"


def comparar(pdf_a: str, pdf_b: str, op: Opcoes) -> core.Resultado:
    with pymupdf.open(pdf_a) as da, pymupdf.open(pdf_b) as db:
        tam_a = [p.rect for p in da]
        tam_b = [p.rect for p in db]
        pg_a, pg_b = paginas(op.paginas_a, da.page_count), paginas(op.paginas_b, db.page_count)
    areas = (perfil(op.perfil) or {}).get("areas", []) if op.perfil else []
    if op.perfil and not perfil(op.perfil):
        raise ErroRevisao(f"O perfil de áreas «{op.perfil}» não existe mais. Escolha outro ou nenhum.")
    corr = dict(op.correcoes or {})

    def filtro(p: Palavra, lado: str) -> bool:
        pgs, tams = (pg_a, tam_a) if lado == "a" else (pg_b, tam_b)
        if pgs is not None and p.pagina not in pgs:
            return False
        if areas and _dentro(p, tams[p.pagina], areas):
            return False
        k = chave_palavra(lado, p)
        if k in corr:                    # leitura do OCR corrigida pelo usuário
            p.texto = corr[k]
            return bool(p.texto.strip())
        return True

    usar = filtro if (areas or pg_a is not None or pg_b is not None or corr) else None
    res = core.comparar(pdf_a, pdf_b, op.maiusculas, op.pontuacao, filtro=usar, so_numeros=op.so_numeros)
    if pg_a is not None or pg_b is not None:     # trecho escolhido: alinhamento de páginas só dentro dele
        res.paginas = [p for p in res.paginas if (p.a is None or pg_a is None or p.a in pg_a) and (p.b is None or pg_b is None or p.b in pg_b)]
    if op.movidos:
        core.marcar_movidos(res)
    for d in res.diferencas:
        d.categoria, d.detalhe = _categoria(d), ""
    extras = []
    if op.imagens and not op.so_numeros:
        extras += [d for d in diferencas_imagens(res, pdf_a, pdf_b)
                   if (pg_a is None or d.palavras_a == [] or d.palavras_a[0].pagina in pg_a)
                   and (pg_b is None or d.palavras_b == [] or d.palavras_b[0].pagina in pg_b)]
    if op.formatacao and not op.so_numeros:
        extras += diferencas_formatacao(res, pdf_a, pdf_b)
    if extras:
        def pos(d):
            p = (d.palavras_b or d.palavras_a)
            return (p[0].pagina, p[0].rect.y0, p[0].rect.x0) if p else (10 ** 6, 0, 0)
        res.diferencas = sorted(res.diferencas + extras, key=pos)
    vistos: dict[str, int] = {}
    for d in res.diferencas:
        base = assinatura(d, 0).split("#")[0]
        vistos[base] = vistos.get(base, 0) + 1
        d.id = f"{base}#{vistos[base]}"
    return res


# ------------------------------------------------------------------ selo de integridade

def sha256(caminho: str) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _codigo(dados: dict) -> str:
    base = json.dumps({k: dados[k] for k in ("arquivo_a", "sha_a", "arquivo_b", "sha_b", "quando", "quem")},
                      sort_keys=True, ensure_ascii=False)
    h = hashlib.sha256(base.encode("utf-8")).hexdigest().upper()
    return "-".join(h[i:i + 4] for i in range(0, 16, 4))


def selo(arquivo_a: str, arquivo_b: str, quem: str) -> dict:
    d = {"arquivo_a": os.path.basename(arquivo_a), "sha_a": sha256(arquivo_a), "arquivo_b": os.path.basename(arquivo_b),
         "sha_b": sha256(arquivo_b), "quando": dt.datetime.now().isoformat(timespec="seconds"), "quem": quem or "(sem nome)"}
    d["codigo"] = _codigo(d)
    return d


PREFIXO_SELO = "GoDocsSelo:"


def ler_selo(relatorio_pdf: str) -> dict | None:
    with pymupdf.open(relatorio_pdf) as d:
        k = (d.metadata or {}).get("keywords", "") or ""
    if PREFIXO_SELO not in k:
        return None
    try:
        return json.loads(k.split(PREFIXO_SELO, 1)[1])
    except ValueError:
        return None


def verificar_selo(relatorio_pdf: str, arquivos: list[str]) -> tuple[bool, list[str]]:
    """Confere se os arquivos são exatamente os que foram comparados no relatório."""
    s = ler_selo(relatorio_pdf)
    if not s:
        return False, ["Este PDF não tem selo do GoDocs (não é um relatório de revisão, ou foi refeito por outro programa)."]
    msgs, ok = [], True
    if _codigo(s) != s.get("codigo"):
        ok = False
        msgs.append("O selo foi ALTERADO: os dados não batem com o código de verificação.")
    else:
        msgs.append(f"Selo {s['codigo']} íntegro: comparação feita por {s['quem']} em "
                    f"{dt.datetime.fromisoformat(s['quando']):%d/%m/%Y %H:%M}.")
    impressoes = {sha256(a): a for a in arquivos}
    for lado, rot in (("a", "Original (A)"), ("b", "Nova versão (B)")):
        achado = impressoes.get(s[f"sha_{lado}"])
        if achado:
            msgs.append(f"✔ {rot}: «{os.path.basename(achado)}» é exatamente o arquivo comparado.")
        else:
            ok = False if arquivos else ok
            msgs.append(f"✖ {rot}: nenhum dos arquivos informados é o «{s[f'arquivo_{lado}']}» comparado"
                        + (" (foi alterado ou é outro arquivo)." if arquivos else "."))
    return ok, msgs


# ------------------------------------------------------------------ resumo em linguagem simples

_RE_NUM = re.compile(r"-?\d{1,3}(?:\.\d{3})*(?:,\d+)?|-?\d+(?:[.,]\d+)?")
_RE_DATA = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")


def _valor(txt: str) -> float | None:
    m = _RE_NUM.search(txt.replace("R$", ""))
    if not m:
        return None
    s = m.group(0)
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1 or re.fullmatch(r"-?\d{1,3}\.\d{3}", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _contexto(res: core.Resultado, d: Diferenca, n: int = 7) -> str:
    """Palavras que vêm logo antes da diferença no original (ex.: «prazo de»)."""
    if not d.palavras_a and not d.palavras_b:
        return ""
    lista, alvo = (res.palavras_a, d.palavras_a[0]) if d.palavras_a else (res.palavras_b, d.palavras_b[0])
    try:
        i = next(k for k, p in enumerate(lista) if p is alvo)
    except StopIteration:
        return ""
    antes = [p for p in lista[max(0, i - n):i] if (p.pagina, p.bloco, p.linha) == (alvo.pagina, alvo.bloco, alvo.linha)]
    txt = core.juntar(antes)
    txt = re.split(r"(?<=[.;:!?])\s+", txt)[-1]          # só a frase em que a mudança está
    return txt.strip(" :;,-")


def _curto(t: str, n: int = 70) -> str:
    t = " ".join(t.split())
    return t if len(t) <= n else t[:n - 1] + "…"


def resumo_simples(res: core.Resultado, maximo: int = 15) -> list[str]:
    """Frases curtas sobre o que mudou, valores e datas primeiro. Feito no próprio computador, sem internet."""
    frases: list[tuple[int, str]] = []
    vistos_mov = set()
    for d in res.diferencas:
        cat = getattr(d, "categoria", "texto")
        ctx = _contexto(res, d)
        onde = f"«{ctx}…»" if ctx else "o trecho"
        if cat == "formatacao":
            continue
        if cat == "imagem":
            frases.append((3, {"alterado": f"Uma imagem foi trocada (página {','.join(map(str, d.paginas_b))}).",
                               "removido": f"Uma imagem foi retirada (página {','.join(map(str, d.paginas_a))} do original).",
                               "adicionado": f"Foi incluída uma imagem (página {','.join(map(str, d.paginas_b))})."}[d.tipo]))
            continue
        if d.tipo == "movido":
            par = getattr(d, "par", None)
            if id(d) in vistos_mov or not d.palavras_a:
                continue
            vistos_mov.add(id(par))
            frases.append((4, f"O trecho «{_curto(d.texto_a, 50)}» só mudou de lugar"
                              + ((" (na mesma página)." if d.paginas_a[0] == par.paginas_b[0] else
                                  f" (da página {d.paginas_a[0]} para a {par.paginas_b[0]}).") if par and par.paginas_b and d.paginas_a else ".")))
            continue
        if d.tipo == "alterado":
            da, db = _RE_DATA.findall(d.texto_a), _RE_DATA.findall(d.texto_b)
            if da and db and da != db:
                frases.append((0, f"{onde}: a data mudou de {da[0]} para {db[0]}."))
                continue
            va, vb = _valor(d.texto_a), _valor(d.texto_b)
            if va is not None and vb is not None and va != vb and len(d.texto_a) < 40 and len(d.texto_b) < 40:
                verbo = "subiu" if vb > va else "caiu"
                pct = f" ({(vb - va) / abs(va) * 100:+.0f}%)" if va else ""
                frases.append((0, f"{onde}: {verbo} de {d.texto_a.strip()} para {d.texto_b.strip()}{pct}."))
                continue
            frases.append((2, f"Em {onde}, «{_curto(d.texto_a, 45)}» virou «{_curto(d.texto_b, 45)}»."))
        elif d.tipo == "adicionado":
            frases.append((1 if re.search(r"\d", d.texto_b) else 2, f"Foi incluído: «{_curto(d.texto_b)}»."))
        elif d.tipo == "removido":
            frases.append((1 if re.search(r"\d", d.texto_a) else 2, f"Foi retirado: «{_curto(d.texto_a)}»."))
    for txt, cor in core.resumo_paginas(res)[1:]:
        frases.append((0, txt[0] + txt[1:].lower() + "."))
    frases.sort(key=lambda x: x[0])
    out = [f for _, f in frases[:maximo]]
    if len(frases) > maximo:
        out.append(f"… e mais {len(frases) - maximo} mudança(s) menores (veja a lista completa).")
    return out or ["Os dois documentos dizem a mesma coisa: nenhuma mudança encontrada."]


# ------------------------------------------------------------------ revisão salva

def quem_sou() -> str:
    try:
        import aprovacoes
        return aprovacoes.eu() or ""
    except Exception:  # noqa: BLE001
        return ""


def nova(arquivo_a: str, arquivo_b: str, op: Opcoes) -> dict:
    return {"id": guardados.novo_id(), "a": os.path.abspath(arquivo_a), "b": os.path.abspath(arquivo_b),
            "sha_a": sha256(arquivo_a), "sha_b": sha256(arquivo_b), "opcoes": asdict(op), "decisoes": {},
            "criada": dt.datetime.now().isoformat(timespec="seconds"), "atualizada": "", "titulo": "",
            "quem": quem_sou()}


def opcoes_de(rev: dict) -> Opcoes:
    campos = Opcoes.__dataclass_fields__
    return Opcoes(**{k: v for k, v in (rev.get("opcoes") or {}).items() if k in campos})


def decidir(rev: dict, d: Diferenca, estado: str, comentario: str | None = None, quem: str | None = None) -> dict:
    if estado not in ESTADOS:
        raise ErroRevisao(f"Estado inválido: {estado}")
    atual = rev["decisoes"].get(d.id, {})
    if estado == "rejeitada" and not (comentario if comentario is not None else atual.get("comentario", "")).strip():
        pass   # rejeitar sem comentário é permitido; o relatório mostra "(sem comentário)"
    novo = dict(atual, estado=estado, quem=(quem if quem is not None else quem_sou()) or "(sem nome)",
                quando=dt.datetime.now().isoformat(timespec="seconds"))
    if comentario is not None:
        novo["comentario"] = comentario.strip()
    rev["decisoes"][d.id] = novo
    return novo


def comentar(rev: dict, d: Diferenca, texto: str, quem: str | None = None) -> None:
    atual = rev["decisoes"].get(d.id, {"estado": "pendente"})
    rev["decisoes"][d.id] = dict(atual, comentario=texto.strip(), quem=(quem if quem is not None else quem_sou()) or "(sem nome)",
                                 quando=dt.datetime.now().isoformat(timespec="seconds"))


def estado(rev: dict, d: Diferenca) -> str:
    return rev["decisoes"].get(d.id, {}).get("estado", "pendente")


def contagem(rev: dict, res: core.Resultado) -> dict[str, int]:
    c = {e: 0 for e in ESTADOS}
    for d in res.diferencas:
        c[estado(rev, d)] += 1
    return c


def guardar(rev: dict) -> None:
    rev["atualizada"] = dt.datetime.now().isoformat(timespec="seconds")

    def mudar(lst):
        lst[:] = [r for r in lst if r["id"] != rev["id"]] + [json.loads(json.dumps(rev, ensure_ascii=False))]
        lst[:] = lst[-200:]
    guardados.mudar(ARQ_REVISOES, mudar, [])


def revisoes() -> list[dict]:
    return sorted(guardados.ler(ARQ_REVISOES, []), key=lambda r: r.get("atualizada") or r["criada"], reverse=True)


def apagar(ident: str) -> None:
    guardados.mudar(ARQ_REVISOES, lambda lst: lst.__setitem__(slice(None), [r for r in lst if r["id"] != ident]), [])


def conferir_arquivos(rev: dict) -> list[str]:
    """Avisos se os arquivos sumiram ou mudaram desde que a revisão começou."""
    av = []
    for lado, rot in (("a", "original (A)"), ("b", "nova versão (B)")):
        c = rev[lado]
        if not os.path.isfile(c):
            av.append(f"O arquivo {rot} não está mais em {c}.")
        elif sha256(c) != rev[f"sha_{lado}"]:
            av.append(f"O arquivo {rot} foi ALTERADO depois que a revisão começou; as decisões das partes que mudaram "
                      "voltam para pendente.")
    return av


# ------------------------------------------------------------------ relatório

NOME_ESTADO = {"pendente": "Pendente", "aceita": "Aceita", "rejeitada": "Rejeitada"}
COR_ESTADO = {"pendente": (0.45, 0.45, 0.45), "aceita": (0.08, 0.5, 0.2), "rejeitada": (0.8, 0.1, 0.1)}


def _br(iso: str) -> str:
    try:
        return dt.datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return ""


def linhas_relatorio(rev: dict, res: core.Resultado) -> list[list]:
    out = []
    for n, d in enumerate(res.diferencas, 1):
        x = rev["decisoes"].get(d.id, {})
        out.append([n, CATEGORIAS.get(getattr(d, "categoria", "texto"), "Texto"), d.tipo.capitalize(),
                    ",".join(map(str, d.paginas_a)) or "-", ",".join(map(str, d.paginas_b)) or "-",
                    d.texto_a + (f" ({d.detalhe})" if getattr(d, "detalhe", "") else ""), d.texto_b,
                    NOME_ESTADO[x.get("estado", "pendente")], x.get("quem", "") if x.get("estado", "pendente") != "pendente" or x.get("comentario") else "",
                    _br(x.get("quando", "")) if x else "", x.get("comentario", "")])
    return out


COLUNAS = ["#", "Tipo de mudança", "O que houve", "Pág. A", "Pág. B", "Original (A)", "Nova versão (B)", "Decisão", "Quem",
           "Quando", "Comentário"]


def relatorio(rev: dict, res: core.Resultado, destino: str, incluir_paginas: bool = True) -> dict:
    """PDF (com selo e as páginas marcadas) ou Excel. Devolve o selo."""
    s = selo(rev["a"], rev["b"], quem_sou() or rev.get("quem", ""))
    if destino.lower().endswith(".xlsx"):
        _relatorio_xlsx(rev, res, destino, s)
    else:
        _relatorio_pdf(rev, res, destino, s, incluir_paginas)
    return s


def _relatorio_xlsx(rev, res, destino, s) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Revisão"
    ws.append(COLUNAS)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="334155")
    cores = {"Aceita": "D6F5DC", "Rejeitada": "FBD9D9", "Pendente": "F1F5F9"}
    for lin in linhas_relatorio(rev, res):
        ws.append(lin)
        for c in ws[ws.max_row]:
            c.fill = PatternFill("solid", fgColor=cores[lin[7]])
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for col, larg in zip("ABCDEFGHIJK", (5, 16, 12, 8, 8, 45, 45, 11, 16, 16, 40)):
        ws.column_dimensions[col].width = larg
    ws.freeze_panes = "A2"
    r = wb.create_sheet("Resumo")
    c = contagem(rev, res)
    for lin in (["Original (A)", s["arquivo_a"]], ["Nova versão (B)", s["arquivo_b"]],
                ["Diferenças", len(res.diferencas)], ["Aceitas", c["aceita"]], ["Rejeitadas", c["rejeitada"]],
                ["Pendentes", c["pendente"]], [], ["Resumo em linguagem simples"], *[[f] for f in resumo_simples(res)], [],
                ["Selo de integridade", s["codigo"]], ["SHA-256 do original", s["sha_a"]], ["SHA-256 da nova versão", s["sha_b"]],
                ["Gerado por", s["quem"]], ["Em", _br(s["quando"])]):
        r.append(lin)
    r.column_dimensions["A"].width = 30
    r.column_dimensions["B"].width = 70
    wb.save(destino)


def _relatorio_pdf(rev, res, destino, s, incluir_paginas) -> None:
    saida = pymupdf.open()
    larg, alt = pymupdf.paper_size("a4")
    m = 40
    pag = None
    y = 0.0

    def nova():
        nonlocal pag, y
        pag = saida.new_page(width=larg, height=alt)
        y = m

    def texto(t, tam=9.5, cor=(0, 0, 0), neg=False, x=m, largura=None):
        nonlocal y
        caixa = pymupdf.Rect(x, y, x + (largura or larg - 2 * m - (x - m)), alt - m)
        sobra = pag.insert_textbox(caixa, t, fontsize=tam, fontname="hebo" if neg else "helv", color=cor)
        usado = caixa.height - sobra if sobra >= 0 else caixa.height
        if sobra < 0:      # não coube: nova página e tenta de novo
            nova()
            return texto(t, tam, cor, neg, x, largura)
        y += usado + 3

    nova()
    texto("Relatório de revisão das diferenças", 17, neg=True)
    c = contagem(rev, res)
    texto(f"Original (A): {s['arquivo_a']}\nNova versão (B): {s['arquivo_b']}", 10)
    texto(f"{len(res.diferencas)} diferença(s): {c['aceita']} aceita(s), {c['rejeitada']} rejeitada(s), "
          f"{c['pendente']} pendente(s).", 11, neg=True,
          cor=(0.8, 0.1, 0.1) if c["rejeitada"] else ((0.6, 0.4, 0) if c["pendente"] else (0.08, 0.5, 0.2)))
    y += 4
    texto("O que mudou, em poucas palavras", 12, neg=True)
    for f in resumo_simples(res):
        texto("• " + f, 9.5)
    y += 4
    texto("Decisões", 12, neg=True)
    for lin in linhas_relatorio(rev, res):
        n, cat, tipo, pa, pb, ta, tb, est, quem, quando, com = lin
        if y > alt - m - 60:
            nova()
        chave = next(k for k, v in NOME_ESTADO.items() if v == est)
        texto(f"{n}. {cat} — {tipo} (pág. A {pa} | B {pb}) — {est.upper()}"
              + (f" por {quem} em {quando}" if quem and est != "Pendente" else ""), 9, COR_ESTADO[chave], neg=True)
        if ta:
            texto(f"antes: {_curto(ta, 400)}", 8.5, (0.3, 0.3, 0.3), x=m + 12)
        if tb:
            texto(f"depois: {_curto(tb, 400)}", 8.5, (0.3, 0.3, 0.3), x=m + 12)
        if com:
            texto(f"comentário: {com}", 8.5, (0.1, 0.25, 0.6), x=m + 12)
    y += 6
    if y > alt - m - 110:
        nova()
    pag.draw_rect(pymupdf.Rect(m, y, larg - m, y + 92), color=(0.2, 0.3, 0.5), width=0.8)
    y += 6
    texto("Selo de integridade", 10, neg=True, x=m + 8)
    texto(f"Código de verificação: {s['codigo']}   •   gerado por {s['quem']} em {_br(s['quando'])}", 8.5, x=m + 8)
    texto(f"SHA-256 do original: {s['sha_a']}\nSHA-256 da nova versão: {s['sha_b']}", 7.5, (0.3, 0.3, 0.3), x=m + 8)
    texto("Para provar quais arquivos foram comparados, use «Conferir selo» no GoDocs com este PDF e os arquivos.",
          7.5, (0.4, 0.4, 0.4), x=m + 8)
    if incluir_paginas and res.diferencas:
        core._gerar_lado_a_lado(saida, res)
    saida.set_metadata({"title": "Revisão das diferenças", "creator": "GoDocs", "producer": "GoDocs",
                        "keywords": PREFIXO_SELO + json.dumps(s, ensure_ascii=False)})
    saida.save(destino, garbage=3, deflate=True)
    saida.close()
