"""Número e valor em reais por extenso (para recibos, contratos, propostas)."""
from __future__ import annotations

_UN = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze",
       "treze", "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
_DZ = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
_CT = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos",
       "oitocentos", "novecentos"]
_ESCALAS = [("", ""), ("mil", "mil"), ("milhão", "milhões"), ("bilhão", "bilhões"), ("trilhão", "trilhões")]


def _ate_mil(n: int) -> str:
    if n == 100:
        return "cem"
    c, r = divmod(n, 100)
    partes = []
    if c:
        partes.append(_CT[c])
    if r:
        if r < 20:
            partes.append(_UN[r])
        else:
            d, u = divmod(r, 10)
            partes.append(_DZ[d] + (f" e {_UN[u]}" if u else ""))
    return " e ".join(partes)


def numero(n: int) -> str:
    """1234 -> 'mil duzentos e trinta e quatro'."""
    if n == 0:
        return "zero"
    if n < 0:
        return "menos " + numero(-n)
    grupos = []
    while n:
        n, g = divmod(n, 1000)
        grupos.append(g)
    partes = []
    for i in range(len(grupos) - 1, -1, -1):
        g = grupos[i]
        if not g:
            continue
        sing, plur = _ESCALAS[i]
        if i == 1:
            txt = "mil" if g == 1 else f"{_ate_mil(g)} mil"
        elif i > 1:
            txt = f"{_ate_mil(g)} {sing if g == 1 else plur}"
        else:
            txt = _ate_mil(g)
        partes.append((txt, g, i))
    # conector "e": antes do último grupo se ele for < 100 ou centena redonda
    out = ""
    for k, (txt, g, i) in enumerate(partes):
        if k == 0:
            out = txt
        elif k == len(partes) - 1 and (g < 100 or g % 100 == 0):
            out += " e " + txt
        else:
            out += (", " if i > 0 else " ") + txt
    return out


def reais(valor: float) -> str:
    """1234.5 -> 'mil duzentos e trinta e quatro reais e cinquenta centavos'."""
    centavos_total = round(abs(valor) * 100)
    inteiro, cent = divmod(centavos_total, 100)
    partes = []
    if inteiro:
        t = numero(inteiro)
        # "um milhão de reais", "dois milhões de reais"
        de = " de" if inteiro >= 1_000_000 and inteiro % 1_000_000 == 0 else ""
        partes.append(f"{t}{de} {'real' if inteiro == 1 else 'reais'}")
    if cent:
        partes.append(f"{numero(cent)} {'centavo' if cent == 1 else 'centavos'}")
    if not partes:
        return "zero real"
    txt = " e ".join(partes)
    return ("menos " if valor < 0 else "") + txt
