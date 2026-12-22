"""Gráficos simples desenhados como imagem (colunas, barras, linhas, pizza) — usados pela planilha,
pela apresentação e pelos relatórios. Não depende do matplotlib."""
from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFont

PALETA = ["#2563eb", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16", "#64748b",
          "#f97316"]
TIPOS = {"colunas": "Colunas", "barras": "Barras", "linhas": "Linhas", "pizza": "Pizza"}


def _fonte(tam: int, negrito: bool = False):
    pasta = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for nome in (("segoeuib.ttf", "arialbd.ttf") if negrito else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(os.path.join(pasta, nome), tam)
        except OSError:
            continue
    return ImageFont.load_default()


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _fmt(v: float) -> str:
    if abs(v) >= 1_000_000:
        return f"{v / 1_000_000:.1f} mi".replace(".", ",")
    if abs(v) >= 10_000:
        return f"{v / 1000:.0f} mil"
    if v == int(v):
        return f"{int(v):,}".replace(",", ".")
    return f"{v:.2f}".replace(".", ",")


def _passo_redondo(bruto: float) -> float:
    """Passo "bonito" para o eixo: 1, 2, 2,5 ou 5 vezes uma potência de 10."""
    base = 10 ** math.floor(math.log10(bruto))
    return next((m * base for m in (1, 2, 2.5, 5) if m * base >= bruto), 10 * base)


def desenhar(tipo: str, categorias: list[str], series: list[tuple[str, list[float]]], titulo: str = "",
             tamanho: tuple[int, int] = (900, 520), fundo: str = "#ffffff") -> Image.Image:
    """series = [(nome, [valores por categoria])]."""
    w, h = tamanho
    im = Image.new("RGB", (w, h), _rgb(fundo))
    d = ImageDraw.Draw(im)
    f_tit, f_txt, f_peq = _fonte(max(h // 22, 14), True), _fonte(max(h // 38, 10)), _fonte(max(h // 44, 9))
    topo = 14
    if titulo:
        tw = d.textlength(titulo, font=f_tit)
        d.text(((w - tw) / 2, 10), titulo, fill=(17, 24, 39), font=f_tit)
        topo += f_tit.size + 10
    if not categorias or not series:
        d.text((20, h / 2), "Sem dados para o gráfico.", fill=(100, 100, 100), font=f_txt)
        return im
    # legenda
    if len(series) > 1 or tipo == "pizza":
        itens = [(n, PALETA[i % len(PALETA)]) for i, (n, _) in enumerate(series)] if tipo != "pizza" else \
            [(c, PALETA[i % len(PALETA)]) for i, c in enumerate(categorias)]
        x = 20
        for nome, cor in itens[:12]:
            d.rectangle([x, topo, x + 12, topo + 12], fill=_rgb(cor))
            d.text((x + 16, topo - 2), str(nome)[:22], fill=(55, 65, 81), font=f_peq)
            x += 40 + d.textlength(str(nome)[:22], font=f_peq)
            if x > w - 120:
                break
        topo += 26
    if tipo == "pizza":
        valores = [max(v, 0) for v in series[0][1]]
        total = sum(valores) or 1
        r = min(w, h - topo) / 2 - 30
        cx, cy = w / 2, topo + (h - topo) / 2
        ang = -90.0
        for i, v in enumerate(valores):
            fatia = v / total * 360
            if fatia > 0:
                d.pieslice([cx - r, cy - r, cx + r, cy + r], ang, ang + fatia, fill=_rgb(PALETA[i % len(PALETA)]),
                           outline=(255, 255, 255), width=2)
                meio = math.radians(ang + fatia / 2)
                if fatia > 12:
                    txt = f"{v / total * 100:.0f}%"
                    tx, ty = cx + math.cos(meio) * r * 0.65, cy + math.sin(meio) * r * 0.65
                    d.text((tx - d.textlength(txt, font=f_txt) / 2, ty - 8), txt, fill="white", font=f_txt)
            ang += fatia
        return im
    todos = [v for _, vs in series for v in vs] or [0]
    vmax, vmin = max(max(todos), 0), min(min(todos), 0)
    if vmax == vmin:
        vmax = vmin + 1
    passo = _passo_redondo((vmax - vmin) / 5)
    vmin, vmax = math.floor(vmin / passo + 1e-9) * passo, math.ceil(vmax / passo - 1e-9) * passo
    marcas = [vmin + passo * k for k in range(int(round((vmax - vmin) / passo)) + 1)]
    esq, dirt, base = 70, w - 20, h - 46
    if tipo == "barras":
        esq = 20 + min(max(d.textlength(str(c)[:18], font=f_peq) for c in categorias), 160)
    alt_util = base - topo - 6
    # grade
    for v in marcas:
        frac = (v - vmin) / (vmax - vmin)
        if tipo == "barras":
            x = esq + (dirt - esq) * frac
            d.line([x, topo, x, base], fill=(229, 231, 235))
            t = _fmt(v)
            d.text((x - d.textlength(t, font=f_peq) / 2, base + 4), t, fill=(107, 114, 128), font=f_peq)
        else:
            y = base - alt_util * frac
            d.line([esq, y, dirt, y], fill=(229, 231, 235))
            t = _fmt(v)
            d.text((esq - 8 - d.textlength(t, font=f_peq), y - 7), t, fill=(107, 114, 128), font=f_peq)
    n, ns = len(categorias), len(series)

    def y_de(v):
        return base - (v - vmin) / (vmax - vmin) * alt_util

    def x_de(v):
        return esq + (v - vmin) / (vmax - vmin) * (dirt - esq)
    if tipo == "barras":
        faixa = (base - topo) / n
        for i, c in enumerate(categorias):
            y0 = topo + i * faixa + faixa * 0.15
            hb = faixa * 0.7 / ns
            for s, (_, vs) in enumerate(series):
                v = vs[i] if i < len(vs) else 0
                d.rectangle([x_de(min(v, 0)), y0 + s * hb, x_de(max(v, 0)), y0 + (s + 1) * hb - 1],
                            fill=_rgb(PALETA[s % len(PALETA)]))
            t = str(c)[:18]
            d.text((esq - 6 - d.textlength(t, font=f_peq), y0 + faixa * 0.35 - 7), t, fill=(55, 65, 81), font=f_peq)
        return im
    faixa = (dirt - esq) / n
    for i, c in enumerate(categorias):
        t = str(c)[:14]
        d.text((esq + faixa * (i + 0.5) - d.textlength(t, font=f_peq) / 2, base + 6), t, fill=(55, 65, 81),
               font=f_peq)
    if tipo == "linhas":
        for s, (_, vs) in enumerate(series):
            pts = [(esq + faixa * (i + 0.5), y_de(vs[i] if i < len(vs) else 0)) for i in range(n)]
            cor = _rgb(PALETA[s % len(PALETA)])
            if len(pts) > 1:
                d.line(pts, fill=cor, width=3)
            for x, y in pts:
                d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=cor)
    else:
        for i in range(n):
            x0 = esq + faixa * i + faixa * 0.15
            wb = faixa * 0.7 / ns
            for s, (_, vs) in enumerate(series):
                v = vs[i] if i < len(vs) else 0
                d.rectangle([x0 + s * wb, y_de(max(v, 0)), x0 + (s + 1) * wb - 1, y_de(min(v, 0))],
                            fill=_rgb(PALETA[s % len(PALETA)]))
    d.line([esq, y_de(0), dirt, y_de(0)], fill=(107, 114, 128))
    return im


def dados_de_tabela(linhas: list[list]) -> tuple[list[str], list[tuple[str, list[float]]]]:
    """Tabela (1ª linha = nomes das séries, 1ª coluna = categorias) -> (categorias, séries)."""
    if not linhas:
        return [], []

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    cab = linhas[0]
    tem_cab = any(num(v) is None and v not in (None, "") for v in cab[1:]) or (len(linhas) > 1 and all(
        num(v) is None for v in cab))
    corpo = linhas[1:] if tem_cab else linhas
    ncol = max(len(l) for l in linhas)
    categorias = [str(l[0]) if l and l[0] is not None else "" for l in corpo]
    series = []
    for c in range(1, ncol):
        nome = str(cab[c]) if tem_cab and c < len(cab) and cab[c] is not None else f"Série {c}"
        series.append((nome, [num(l[c]) or 0.0 if c < len(l) else 0.0 for l in corpo]))
    if not series:          # uma coluna só: os próprios valores
        series = [("Valores", [num(l[0]) or 0.0 for l in corpo])]
        categorias = [str(i + 1) for i in range(len(corpo))]
    return categorias, series
