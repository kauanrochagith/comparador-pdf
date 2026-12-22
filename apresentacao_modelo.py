"""Modelo da apresentação de slides: objetos, temas, layouts prontos, desenho em imagem, PowerPoint e PDF.

Apresentação: {"tam": (1280, 720), "tema": str, "slides": [slide]}
Slide: {"fundo": cor ou None (usa o tema), "notas": str, "objs": [objeto]}
Objeto: {"tipo": "texto"|"forma"|"imagem"|"tabela", "x","y","w","h", ...} — medidas em pontos de um slide 1280x720.
O mesmo desenho (desenhar) é usado na edição, nas miniaturas, na tela cheia, no PDF e nas imagens."""
from __future__ import annotations

import copy
import io
import os
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
TEMAS = {
    "Claro": {"fundo": "#ffffff", "titulo": "#1f2937", "texto": "#374151", "destaque": "#2563eb"},
    "Escuro": {"fundo": "#111827", "titulo": "#ffffff", "texto": "#d1d5db", "destaque": "#22d3ee"},
    "Azul corporativo": {"fundo": "#f5f9ff", "titulo": "#1e3a8a", "texto": "#1f2937", "destaque": "#1d4ed8"},
    "Verde": {"fundo": "#f7fdf9", "titulo": "#14532d", "texto": "#1f2937", "destaque": "#16a34a"},
    "Roxo": {"fundo": "#1b1036", "titulo": "#ffffff", "texto": "#ddd6fe", "destaque": "#a855f7"},
    "Laranja": {"fundo": "#fffaf5", "titulo": "#7c2d12", "texto": "#292524", "destaque": "#ea580c"},
}
FORMAS = {"ret": "Retângulo", "arred": "Retângulo arredondado", "elipse": "Círculo", "seta": "Seta", "linha": "Linha"}


# ====================================================================== criação
def texto(t, x, y, w, h, tam=24, papel="texto", **kw):
    """papel: "titulo", "texto" ou "destaque" — a cor acompanha o tema enquanto a pessoa não escolher outra."""
    return dict({"tipo": "texto", "texto": t, "x": x, "y": y, "w": w, "h": h, "tam": tam, "papel": papel, "cor": None,
                 "b": papel == "titulo", "i": False, "al": "left", "lista": False, "fundo": None, "valign": "top"}, **kw)


def forma(f, x, y, w, h, cor=None, **kw):
    return dict({"tipo": "forma", "forma": f, "x": x, "y": y, "w": w, "h": h, "cor": cor, "texto": "", "tam": 22,
                 "cor_texto": "#ffffff"}, **kw)


def imagem(dados: bytes, x, y, w, h, **kw):
    return dict({"tipo": "imagem", "dados": dados, "x": x, "y": y, "w": w, "h": h}, **kw)


def tabela(linhas, x, y, w, h, tam=18):
    return {"tipo": "tabela", "linhas": linhas, "x": x, "y": y, "w": w, "h": h, "tam": tam}


def slide(*objs, notas="", fundo=None):
    return {"fundo": fundo, "notas": notas, "objs": list(objs)}


def _barra():
    return forma("ret", 0, 0, 18, H)


def lay_capa(t="Título da apresentação", s="Subtítulo, autor e data"):
    return slide(forma("ret", 0, 0, W, 24), forma("ret", 110, 430, 160, 8),
                 texto(t, 100, 220, 1080, 200, 60, "titulo", valign="bottom"), texto(s, 100, 460, 1080, 90, 28))


def lay_conteudo(t="Título", c="Primeiro ponto\nSegundo ponto\nTerceiro ponto"):
    return slide(_barra(), texto(t, 70, 44, 1140, 80, 42, "titulo"), texto(c, 70, 160, 1140, 480, 28, lista=True))


def lay_colunas(t="Título", a="Coluna da esquerda", b="Coluna da direita"):
    return slide(_barra(), texto(t, 70, 44, 1140, 80, 42, "titulo"), texto(a, 70, 160, 550, 480, 24, lista=True),
                 texto(b, 660, 160, 550, 480, 24, lista=True))


def lay_secao(t="Nome da seção", s=""):
    return slide(forma("ret", 0, 270, 18, 180), texto(t, 70, 270, 1140, 120, 54, "titulo", valign="middle"),
                 texto(s or "Uma frase sobre esta parte", 70, 390, 1140, 60, 24))


def lay_numeros(t="Resultados", itens=(("R$ 0", "vendas"), ("0%", "crescimento"), ("0", "clientes novos"))):
    objs = [_barra(), texto(t, 70, 44, 1140, 80, 42, "titulo")]
    n = len(itens)
    larg = (1140 - 30 * (n - 1)) // n
    for k, (v, d) in enumerate(itens):
        x = 70 + k * (larg + 30)
        objs += [forma("arred", x, 230, larg, 250),
                 texto(v, x, 270, larg, 100, 52, al="center", cor="#ffffff", b=True),
                 texto(d, x, 380, larg, 60, 24, al="center", cor="#ffffff")]
    return slide(*objs)


def lay_fim(t="Obrigado!", s="contato@empresa.com.br  •  (00) 00000-0000"):
    return slide(forma("ret", 0, 0, W, 24), texto(t, 100, 260, 1080, 110, 64, "titulo", al="center"),
                 texto(s, 100, 390, 1080, 60, 24, al="center"))


def lay_branco():
    return slide()


LAYOUTS = {"Capa": lay_capa, "Título e tópicos": lay_conteudo, "Duas colunas": lay_colunas, "Seção": lay_secao,
           "Números em destaque": lay_numeros, "Encerramento": lay_fim, "Em branco": lay_branco}


def nova(tema="Claro") -> dict:
    return {"tam": (W, H), "tema": tema, "slides": [lay_capa()]}


def _deck(tema, *slides):
    return {"tam": (W, H), "tema": tema, "slides": list(slides)}


def _proposta():
    s = lay_conteudo("Investimento", "")
    s["objs"][2] = tabela([["Item", "Qtd", "Valor"], ["[Produto ou serviço 1]", "1", "R$ 0,00"],
                           ["[Produto ou serviço 2]", "1", "R$ 0,00"], ["Total", "", "R$ 0,00"]], 70, 170, 1140, 300, 24)
    return _deck("Azul corporativo", lay_capa("Proposta comercial", "[Cliente]  •  [Data]"),
                 lay_conteudo("O que entendemos", "[Necessidade do cliente]\n[Problema que precisa resolver]\n[Prazo esperado]"),
                 lay_conteudo("Nossa solução", "[O que vamos entregar]\n[Como funciona]\n[Diferenciais]"), s,
                 lay_conteudo("Próximos passos", "Aprovação da proposta até [data]\nInício em [data]\nEntrega em [data]"),
                 lay_fim())


def _resultados():
    return _deck("Claro", lay_capa("Resultados do mês", "[Mês/Ano]  •  [Setor]"), lay_numeros(),
                 lay_conteudo("O que funcionou", "[Ação 1 e o resultado]\n[Ação 2 e o resultado]"),
                 lay_conteudo("O que precisa melhorar", "[Problema]\n[Causa]\n[Plano de ação, responsável e prazo]"),
                 lay_conteudo("Metas do próximo mês", "[Meta 1]\n[Meta 2]\n[Meta 3]"), lay_fim())


def _treinamento():
    return _deck("Verde", lay_capa("Treinamento", "[Assunto]  •  [Instrutor(a)]"),
                 lay_conteudo("O que você vai aprender", "[Objetivo 1]\n[Objetivo 2]\n[Objetivo 3]"),
                 lay_secao("Parte 1", "[Tema]"), lay_conteudo("Passo a passo", "[Passo 1]\n[Passo 2]\n[Passo 3]"),
                 lay_colunas("Certo e errado", "[O que fazer]", "[O que não fazer]"),
                 lay_conteudo("Para praticar", "[Exercício]"), lay_fim("Dúvidas?"))


def _marketing():
    return _deck("Laranja", lay_capa("Plano de marketing", "[Produto ou campanha]"),
                 lay_conteudo("Público", "[Quem é]\n[O que precisa]\n[Onde encontrar]"),
                 lay_colunas("Mensagem e canais", "[Mensagem principal]\n[Oferta]", "Instagram\nWhatsApp\nE-mail\nLoja"),
                 lay_numeros("Metas", (("[0]", "contatos"), ("[0%]", "conversão"), ("R$ [0]", "investimento"))),
                 lay_conteudo("Cronograma", "[Semana 1: criação]\n[Semana 2: lançamento]\n[Semana 3: ajustes]\n[Semana 4: resultados]"),
                 lay_fim())


MODELOS = {"Proposta comercial": _proposta, "Resultados do mês": _resultados, "Treinamento": _treinamento,
           "Plano de marketing": _marketing}


# ====================================================================== desenho
@lru_cache(maxsize=200)
def _fonte(tam: int, b: bool = False, i: bool = False):
    pasta = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for nome in ({(0, 0): "segoeui", (1, 0): "segoeuib", (0, 1): "segoeuii", (1, 1): "segoeuiz"}[(int(b), int(i))],
                 "arialbd" if b else "arial"):
        try:
            return ImageFont.truetype(os.path.join(pasta, nome + ".ttf"), max(tam, 1))
        except OSError:
            continue
    return ImageFont.load_default()


@lru_cache(maxsize=60)
def _img(dados: bytes):
    return Image.open(io.BytesIO(dados)).convert("RGBA")


def cor_de(o: dict, tema: dict) -> str:
    if o["tipo"] == "texto":
        return o.get("cor") or tema[o.get("papel", "texto")]
    return o.get("cor") or tema["destaque"]


def quebrar(t: str, fonte, larg: float, lista: bool) -> list[tuple[str, bool]]:
    """Linhas do texto já quebradas na largura: (linha, começa_parágrafo)."""
    out = []
    for par in t.split("\n"):
        atual, primeiro = "", True
        for palavra in par.split(" "):
            teste = f"{atual} {palavra}" if atual else palavra
            if not atual or fonte.getlength(teste) <= larg:
                atual = teste
                while fonte.getlength(atual) > larg and len(atual) > 1:      # palavra maior que a caixa
                    k = len(atual) - 1
                    while k > 1 and fonte.getlength(atual[:k]) > larg:
                        k -= 1
                    out.append((atual[:k], primeiro))
                    atual, primeiro = atual[k:], False
            else:
                out.append((atual, primeiro))
                atual, primeiro = palavra, False
        out.append((atual, primeiro))
    return out


def _escrever(d, t, caixa, e, tam, cor, b=False, i=False, al="left", lista=False, valign="top"):
    x, y, w, h = caixa
    fonte = _fonte(round(tam * e), b, i)
    recuo = tam * 1.1 * e if lista else 0
    linhas = quebrar(t, fonte, max(w - 16 * e - recuo, 10), lista)
    alt = tam * 1.35 * e
    total = alt * len(linhas)
    yy = y + 6 * e + {"top": 0, "middle": max((h - 12 * e - total) / 2, 0), "bottom": max(h - 12 * e - total, 0)}[valign]
    for s, ini in linhas:
        lw = fonte.getlength(s)
        xx = x + 8 * e + recuo
        if al == "center":
            xx += (w - 16 * e - recuo - lw) / 2
        elif al == "right":
            xx += w - 16 * e - recuo - lw
        if lista and ini and s.strip():
            r = tam * 0.13 * e
            cy = yy + alt * 0.52
            d.ellipse([xx - recuo * 0.65 - r, cy - r, xx - recuo * 0.65 + r, cy + r], fill=cor)
        d.text((xx, yy), s, font=fonte, fill=cor)
        yy += alt


def desenhar(deck: dict, s: dict, largura: int = W, esconder: int | None = None) -> Image.Image:
    """Desenha o slide. esconder = índice do objeto que está em edição (não aparece)."""
    dw, dh = deck["tam"]
    e = largura / dw
    tema = TEMAS.get(deck["tema"], TEMAS["Claro"])
    im = Image.new("RGB", (largura, max(round(dh * e), 1)), s.get("fundo") or tema["fundo"])
    d = ImageDraw.Draw(im)
    for n, o in enumerate(s["objs"]):
        if n == esconder:
            continue
        x, y, w, h = o["x"] * e, o["y"] * e, max(o["w"] * e, 1), max(o["h"] * e, 1)
        if o["tipo"] == "imagem":
            try:
                fig = _img(o["dados"]).resize((max(round(w), 1), max(round(h), 1)), Image.LANCZOS)
                im.paste(fig, (round(x), round(y)), fig)
            except Exception:  # noqa: BLE001 — figura em formato que o Pillow não lê
                d.rectangle([x, y, x + w, y + h], outline="#9ca3af")
        elif o["tipo"] == "forma":
            cor = cor_de(o, tema)
            if o["forma"] == "ret":
                d.rectangle([x, y, x + w - 1, y + h - 1], fill=cor)
            elif o["forma"] == "arred":
                d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=min(w, h) * 0.1, fill=cor)
            elif o["forma"] == "elipse":
                d.ellipse([x, y, x + w - 1, y + h - 1], fill=cor)
            elif o["forma"] == "linha":
                d.line([x, y + h / 2, x + w, y + h / 2], fill=cor, width=max(round(4 * e), 1))
            else:
                p = min(h * 0.6, w * 0.5)
                d.polygon([(x, y + h * 0.25), (x + w - p, y + h * 0.25), (x + w - p, y), (x + w, y + h / 2),
                           (x + w - p, y + h), (x + w - p, y + h * 0.75), (x, y + h * 0.75)], fill=cor)
            if o.get("texto"):
                _escrever(d, o["texto"], (x, y, w, h), e, o["tam"], o.get("cor_texto") or "#ffffff", True,
                          al="center", valign="middle")
        elif o["tipo"] == "tabela":
            _tabela(d, o, (x, y, w, h), e, tema)
        else:
            if o.get("fundo"):
                d.rectangle([x, y, x + w, y + h], fill=o["fundo"])
            _escrever(d, o["texto"], (x, y, w, h), e, o["tam"], cor_de(o, tema), o.get("b"), o.get("i"), o.get("al"),
                      o.get("lista"), o.get("valign", "top"))
    return im


def _tabela(d, o, caixa, e, tema):
    x, y, w, h = caixa
    nl, nc = len(o["linhas"]), max(len(l) for l in o["linhas"])
    ca, la = h / nl, w / nc
    fonte, fneg = _fonte(round(o["tam"] * e)), _fonte(round(o["tam"] * e), True)
    for i, lin in enumerate(o["linhas"]):
        for j in range(nc):
            bx = [x + j * la, y + i * ca, x + (j + 1) * la, y + (i + 1) * ca]
            d.rectangle(bx, fill=tema["destaque"] if i == 0 else "#ffffff" if i % 2 else "#f1f5f9", outline="#94a3b8")
            f = fneg if i == 0 else fonte
            t = lin[j] if j < len(lin) else ""
            while t and f.getlength(t) > la - 12 * e:
                t = t[:-1]
            d.text((bx[0] + 8 * e, bx[1] + (ca - o["tam"] * 1.35 * e) / 2), t, font=f,
                   fill="#ffffff" if i == 0 else "#1f2937")


# ====================================================================== PowerPoint
def salvar_pptx(deck: dict, destino: str) -> None:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Emu, Pt
    dw, dh = deck["tam"]
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(12192000), Emu(round(12192000 * dh / dw))
    u = 12192000 / dw                             # 1 ponto do slide em EMU (slide de 13,33 polegadas)
    pt = u / 12700
    tema = TEMAS.get(deck["tema"], TEMAS["Claro"])

    def rgb(c):
        return RGBColor.from_string(c.lstrip("#").upper())

    def escrever(tf, t, tam, cor, b=False, i=False, al="left", lista=False, valign="top"):
        tf.word_wrap = True
        tf.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}[valign]
        for k, linha in enumerate(t.split("\n")):
            p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
            p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[al]
            r = p.add_run()
            r.text = linha
            r.font.size, r.font.bold, r.font.italic = Pt(round(tam * pt, 1)), bool(b), bool(i)
            r.font.name, r.font.color.rgb = "Segoe UI", rgb(cor)
            if lista and linha.strip():
                ppr = p._p.get_or_add_pPr()
                rec = str(int(tam * 1.1 * u))
                ppr.set("marL", rec)
                ppr.set("indent", "-" + rec)
                bu = ppr.makeelement(qn("a:buChar"), {"char": "•"})
                ppr.append(bu)
    for s in deck["slides"]:
        sl = prs.slides.add_slide(prs.slide_layouts[6])
        sl.background.fill.solid()
        sl.background.fill.fore_color.rgb = rgb(s.get("fundo") or tema["fundo"])
        for o in s["objs"]:
            cx = [Emu(round(o[k] * u)) for k in ("x", "y", "w", "h")]
            if o["tipo"] == "imagem":
                try:
                    sl.shapes.add_picture(io.BytesIO(o["dados"]), *cx)
                except Exception:  # noqa: BLE001 — formato que o PowerPoint não aceita direto: converte
                    b = io.BytesIO()
                    _img(o["dados"]).save(b, "PNG")
                    sl.shapes.add_picture(io.BytesIO(b.getvalue()), *cx)
            elif o["tipo"] == "forma":
                if o["forma"] == "linha":
                    meio = Emu(round((o["y"] + o["h"] / 2) * u))
                    ln = sl.shapes.add_connector(1, cx[0], meio, Emu(cx[0] + cx[2]), meio)
                    ln.line.color.rgb, ln.line.width = rgb(cor_de(o, tema)), Emu(round(4 * u))
                    continue
                sh = sl.shapes.add_shape({"ret": MSO_SHAPE.RECTANGLE, "arred": MSO_SHAPE.ROUNDED_RECTANGLE,
                                          "elipse": MSO_SHAPE.OVAL, "seta": MSO_SHAPE.RIGHT_ARROW}[o["forma"]], *cx)
                sh.fill.solid()
                sh.fill.fore_color.rgb = rgb(cor_de(o, tema))
                sh.line.fill.background()
                if o.get("texto"):
                    escrever(sh.text_frame, o["texto"], o["tam"], o.get("cor_texto") or "#ffffff", True, al="center",
                             valign="middle")
            elif o["tipo"] == "tabela":
                nl, nc = len(o["linhas"]), max(len(l) for l in o["linhas"])
                tb = sl.shapes.add_table(nl, nc, *cx).table
                for i in range(nl):
                    for j in range(nc):
                        c = tb.cell(i, j)
                        c.fill.solid()
                        c.fill.fore_color.rgb = rgb(tema["destaque"] if i == 0 else "#ffffff" if i % 2 else "#f1f5f9")
                        escrever(c.text_frame, o["linhas"][i][j] if j < len(o["linhas"][i]) else "", o["tam"],
                                 "#ffffff" if i == 0 else "#1f2937", i == 0, valign="middle")
            else:
                tb = sl.shapes.add_textbox(*cx)
                if o.get("fundo"):
                    tb.fill.solid()
                    tb.fill.fore_color.rgb = rgb(o["fundo"])
                tf = tb.text_frame
                tf.margin_left = tf.margin_right = Emu(round(8 * u))
                tf.margin_top = tf.margin_bottom = Emu(round(6 * u))
                escrever(tf, o["texto"], o["tam"], cor_de(o, tema), o.get("b"), o.get("i"), o.get("al", "left"),
                         o.get("lista"), o.get("valign", "top"))
        if s.get("notas"):
            sl.notes_slide.notes_text_frame.text = s["notas"]
    prs.core_properties.category = "tema:" + deck["tema"]       # para reabrir com o mesmo tema
    prs.save(destino)


def abrir_pptx(caminho: str) -> dict:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    prs = Presentation(caminho)
    dw, dh = W, round(W * prs.slide_height / prs.slide_width)
    u = prs.slide_width / dw
    pt = u / 12700
    deck = {"tam": (dw, dh), "tema": "Claro", "slides": []}

    def cor_preench(fill):
        try:
            if fill.type == 1:
                return "#" + str(fill.fore_color.rgb).lower()
        except (AttributeError, TypeError):
            pass
        return None

    def ler_texto(tf):
        pars = [p for p in tf.paragraphs]
        runs = [r for p in pars for r in p.runs]
        r0 = next((r for r in runs if r.text.strip()), None)
        f = {"cor": None, "tam": None, "b": False, "i": False}
        if r0 is not None:
            f["b"], f["i"] = bool(r0.font.bold), bool(r0.font.italic)
            if r0.font.size:
                f["tam"] = round(r0.font.size.pt / pt, 1)
            try:
                f["cor"] = "#" + str(r0.font.color.rgb).lower() if r0.font.color and r0.font.color.type == 1 else None
            except (AttributeError, TypeError):
                pass
        al = {2: "center", 3: "right"}.get(int(pars[0].alignment) if pars and pars[0].alignment else 0, "left")
        ancora = {1: "top", 3: "middle", 4: "bottom"}.get(int(tf.vertical_anchor) if tf.vertical_anchor else 1, "top")
        lista = any(p._p.pPr is not None and any(x.tag.endswith(("buChar", "buAutoNum")) for x in p._p.pPr) for p in pars)
        return "\n".join(p.text.replace("\v", "\n") for p in pars), f, al, ancora, lista

    def formas(colecao, dx=0.0, dy=0.0, ex=1.0, ey=1.0):
        for sh in colecao:
            if sh.width is None or sh.left is None:
                continue
            cx = (dx + sh.left * ex) / u, (dy + sh.top * ey) / u, sh.width * ex / u, sh.height * ey / u
            x, y, w, h = (round(v, 1) for v in cx)
            if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
                g = sh._element.grpSpPr.xfrm
                ch, ce = g.find("{*}chOff"), g.find("{*}chExt")
                if ch is None or ce is None or not int(ce.get("cx")) or not int(ce.get("cy")):
                    continue
                kx, ky = ex * sh.width / int(ce.get("cx")), ey * sh.height / int(ce.get("cy"))
                yield from formas(sh.shapes, dx + sh.left * ex - int(ch.get("x")) * kx,
                                  dy + sh.top * ey - int(ch.get("y")) * ky, kx, ky)
            elif hasattr(sh, "image"):
                try:
                    yield imagem(sh.image.blob, x, y, w, h)
                except Exception:  # noqa: BLE001 — figura vinculada/ausente
                    continue
            elif getattr(sh, "has_table", False) and sh.has_table:
                f = ler_texto(sh.table.cell(0, 0).text_frame)[1]
                yield tabela([[c.text for c in r.cells] for r in sh.table.rows], x, y, w, h, f["tam"] or 18)
            elif sh.shape_type == MSO_SHAPE_TYPE.LINE:
                yield forma("linha", x, y - 10, max(w, 1), max(h, 20))
            elif sh.has_text_frame:
                t, f, al, ancora, lista = ler_texto(sh.text_frame)
                fundo = cor_preench(sh.fill)
                geo = {1: "ret", 5: "arred", 9: "elipse", 33: "seta"}.get(_tipo_auto(sh))
                if geo and fundo:
                    yield forma(geo, x, y, w, h, fundo, texto=t, tam=f["tam"] or 22, cor_texto=f["cor"] or "#ffffff")
                elif t.strip():
                    tit = sh.is_placeholder and int(sh.placeholder_format.type or 0) in (1, 3)
                    corpo = sh.is_placeholder and int(sh.placeholder_format.type or 0) in (2, 7)
                    yield texto(t, x, y, w, h, f["tam"] or (42 if tit else 26), "titulo" if tit else "texto",
                                cor=f["cor"], b=f["b"], i=f["i"], al=al, fundo=fundo, lista=lista or corpo,
                                valign=ancora)
    for sl in prs.slides:
        s = slide(*formas(sl.shapes))
        try:
            s["fundo"] = cor_preench(sl.background.fill) if not sl.follow_master_background else None
        except Exception:  # noqa: BLE001
            pass
        if sl.has_notes_slide and sl.notes_slide.notes_text_frame is not None:
            s["notas"] = sl.notes_slide.notes_text_frame.text
        deck["slides"].append(s)
    if not deck["slides"]:
        deck["slides"].append(lay_branco())
    nome = (prs.core_properties.category or "")[5:]
    if nome in TEMAS and (prs.core_properties.category or "").startswith("tema:"):
        _religar_tema(deck, nome)
    return deck


def _religar_tema(deck, nome):
    """Arquivo feito aqui: cores iguais às do tema voltam a acompanhar o tema."""
    t = TEMAS[nome]
    deck["tema"] = nome
    for s in deck["slides"]:
        if s["fundo"] == t["fundo"]:
            s["fundo"] = None
        for o in s["objs"]:
            if o["tipo"] == "forma" and o["cor"] == t["destaque"] or o["tipo"] == "forma" and o["forma"] == "linha":
                o["cor"] = None
            elif o["tipo"] == "texto":
                papel = next((p for p in ("titulo", "texto", "destaque") if t[p] == o["cor"]), None)
                if papel:
                    o.update(papel=papel, cor=None)


def _tipo_auto(sh):
    try:
        return int(sh.auto_shape_type)
    except (ValueError, AttributeError, TypeError):
        return None


# ====================================================================== PDF e imagens
def textos(s: dict) -> str:
    out = []
    for o in s["objs"]:
        if o["tipo"] == "tabela":
            out += [" ".join(l) for l in o["linhas"]]
        elif o.get("texto"):
            out.append(o["texto"])
    return "\n".join(out)


def salvar_pdf(deck: dict, destino: str, notas: bool = False) -> None:
    """Uma página por slide (imagem nítida + texto invisível, para dar para pesquisar e copiar)."""
    import fitz
    dw, dh = deck["tam"]
    e = 960 / dw
    with fitz.open() as d:
        for s in deck["slides"]:
            extra = 180 if notas and s.get("notas") else 0
            pg = d.new_page(width=960, height=dh * e + extra)
            b = io.BytesIO()
            desenhar(deck, s, 1920).save(b, "JPEG", quality=92)
            pg.insert_image(fitz.Rect(0, 0, 960, dh * e), stream=b.getvalue())
            for o in s["objs"]:
                t = "\n".join("  ".join(l) for l in o["linhas"]) if o["tipo"] == "tabela" else o.get("texto")
                if t:
                    y = o["y"] * e
                    for lin in t.split("\n"):
                        y += o.get("tam", 20) * 1.35 * e
                        pg.insert_text((o["x"] * e + 6, y), lin, fontsize=max(o.get("tam", 20) * e, 4), render_mode=3)
            if extra:
                arq = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")
                pg.insert_textbox(fitz.Rect(30, dh * e + 12, 930, dh * e + extra - 6), "Anotações: " + s["notas"],
                                  fontsize=11, fontname="arialx", fontfile=arq if os.path.exists(arq) else None)
        d.save(destino, garbage=3, deflate=True)


def salvar_imagens(deck: dict, pasta: str, base: str = "slide") -> list[str]:
    out = []
    for i, s in enumerate(deck["slides"], 1):
        c = os.path.join(pasta, f"{base}_{i:02d}.png")
        desenhar(deck, s, 1920).save(c)
        out.append(c)
    return out


def salvar(deck: dict, destino: str) -> None:
    ext = os.path.splitext(destino)[1].lower()
    if ext == ".pptx":
        salvar_pptx(deck, destino)
    elif ext == ".pdf":
        salvar_pdf(deck, destino)
    elif ext == ".odp":
        import tempfile

        import documento_texto as D
        with tempfile.TemporaryDirectory() as tmp:
            t = os.path.join(tmp, "apresentacao.pptx")
            salvar_pptx(deck, t)
            D.converter_libreoffice(t, "odp", destino)
    else:
        raise ValueError(f"Formato não suportado: {ext}")


def copiar(x):
    return copy.deepcopy(x)
