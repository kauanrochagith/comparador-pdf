"""Motor de fórmulas seguro (não executa código Python), no padrão brasileiro do Excel:
vírgula decimal (1,5), ponto e vírgula entre argumentos (SOMA(A1;B2)), funções em português ou inglês.

Usado pela calculadora (sem referências) e pela planilha (com referências A1, intervalos A1:B3 e Aba!A1).
"""
from __future__ import annotations

import datetime as dt
import math
import re
import unicodedata


class ErroFormula(Exception):
    def __init__(self, codigo: str, msg: str = ""):
        super().__init__(msg or codigo)
        self.codigo = codigo


class Erro:
    """Valor de erro dentro da planilha (#DIV/0!, #VALOR!, …) — propaga pelas contas como no Excel."""

    def __init__(self, codigo: str):
        self.codigo = codigo

    def __repr__(self):
        return self.codigo

    def __eq__(self, o):
        return isinstance(o, Erro) and o.codigo == self.codigo

    def __hash__(self):
        return hash(self.codigo)


class Intervalo:
    def __init__(self, linhas: list[list]):
        self.linhas = linhas

    def valores(self):
        return [v for lin in self.linhas for v in lin]


# ------------------------------------------------------------------ tokenizador
_TOKEN = re.compile(r"""
    (?P<espaco>\s+)
  | (?P<texto>"(?:[^"]|"")*")
  | (?P<ref>(?:(?:'[^']+'|[A-Za-zÀ-ÿ_][\wÀ-ÿ.]*)!)?\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?(?![\w(]))
  | (?P<num>\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?)
  | (?P<nome>[A-Za-zÀ-ÿ_][\wÀ-ÿ.]*)
  | (?P<op><>|<=|>=|[-+*/^&=<>%()])
  | (?P<sep>[;,])
""", re.X)


_TOKEN_EXCEL = re.compile(_TOKEN.pattern.replace("(?:[.,]\\d+)?(?:[eE]", "(?:\\.\\d+)?(?:[eE]"), re.X)


def tokens(texto: str, excel: bool = False) -> list[tuple[str, str]]:
    """excel=True: fórmula em inglês (ponto decimal, vírgula separa argumentos)."""
    rx = _TOKEN_EXCEL if excel else _TOKEN
    out, pos = [], 0
    while pos < len(texto):
        m = rx.match(texto, pos)
        if not m:
            raise ErroFormula("#NOME?", f"Não entendi «{texto[pos:pos + 10]}»")
        pos = m.end()
        tipo = m.lastgroup
        if tipo != "espaco":
            out.append((tipo, m.group()))
    return out


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def col_numero(letras: str) -> int:
    n = 0
    for c in letras.upper():
        n = n * 26 + (ord(c) - 64)
    return n


def col_letras(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def parse_ref(ref: str) -> tuple[str | None, int, int]:
    """'Aba'!$B$3 -> ('Aba', linha 3, coluna 2)."""
    aba = None
    if "!" in ref:
        aba, ref = ref.rsplit("!", 1)
        aba = aba.strip("'")
    m = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?(\d+)", ref)
    return aba, int(m.group(2)), col_numero(m.group(1))


# ------------------------------------------------------------------ conversões
def numero(v):
    if isinstance(v, Erro):
        raise ErroFormula(v.codigo)
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dt.datetime):
        v = v.date()
    if isinstance(v, dt.date):
        return float((v - dt.date(1899, 12, 30)).days)
    if v is None or v == "":
        return 0.0
    if isinstance(v, str):
        s = v.strip().replace("R$", "").replace(" ", "")
        try:
            if "," in s:
                s = s.replace(".", "").replace(",", ".")
            if s.endswith("%"):
                return float(s[:-1]) / 100
            return float(s)
        except ValueError:
            raise ErroFormula("#VALOR!", f"«{v}» não é número") from None
    raise ErroFormula("#VALOR!")


def texto(v) -> str:
    if isinstance(v, Erro):
        raise ErroFormula(v.codigo)
    if v is None:
        return ""
    if isinstance(v, bool):
        return "VERDADEIRO" if v else "FALSO"
    if isinstance(v, float):
        return formatar_numero(v)
    if isinstance(v, dt.date):
        return v.strftime("%d/%m/%Y")
    return str(v)


def booleano(v) -> bool:
    if isinstance(v, str):
        s = sem_acento(v).upper()
        if s in ("VERDADEIRO", "TRUE"):
            return True
        if s in ("FALSO", "FALSE", ""):
            return False
    return numero(v) != 0


def formatar_numero(v: float, casas: int | None = None) -> str:
    if casas is None:
        if v == int(v) and abs(v) < 1e15:
            return str(int(v))
        s = f"{v:.10g}"
        return s.replace(".", ",")
    s = f"{v:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _numeros(args, ignorar_texto=True):
    out = []
    for a in args:
        if isinstance(a, Intervalo):
            for v in a.valores():
                if isinstance(v, Erro):
                    raise ErroFormula(v.codigo)
                if isinstance(v, bool) or (isinstance(v, (int, float)) and not isinstance(v, bool)):
                    out.append(float(v))
                elif isinstance(v, dt.date):
                    out.append(numero(v))
                elif isinstance(v, str) and not ignorar_texto and v.strip():
                    out.append(numero(v))
        else:
            out.append(numero(a))
    return out


def _criterio(crit):
    """Critério do CONT.SE/SOMASE: ">10", "<>0", "=abc", "abc", 5."""
    if isinstance(crit, (int, float)) and not isinstance(crit, bool):
        return lambda v: _igual(v, crit)
    s = texto(crit)
    m = re.match(r"^(<>|<=|>=|<|>|=)?(.*)$", s)
    op, alvo = m.group(1) or "=", m.group(2)
    try:
        alvo_v = numero(alvo) if alvo.strip() else alvo
    except ErroFormula:
        alvo_v = alvo

    numerico = isinstance(alvo_v, float)

    def f(v):
        if numerico and op not in ("=", "<>") and not (isinstance(v, (int, float, dt.date))
                                                        and not isinstance(v, bool)):
            return False          # como no Excel: ">15" só conta números
        try:
            return _comparar(op, v, alvo_v)
        except ErroFormula:
            return False
    return f


def _igual(a, b):
    try:
        return _comparar("=", a, b)
    except ErroFormula:
        return False


def _comparar(op, a, b):
    if isinstance(a, Erro) or isinstance(b, Erro):
        raise ErroFormula((a if isinstance(a, Erro) else b).codigo)
    num_a = isinstance(a, (int, float, dt.date)) and not isinstance(a, bool)
    num_b = isinstance(b, (int, float, dt.date)) and not isinstance(b, bool)
    if num_a and num_b:
        x, y = numero(a), numero(b)
    elif num_a or num_b:
        if op in ("=", "<>"):
            return (op == "<>")
        x, y = (0, 1) if num_a else (1, 0)       # no Excel, número < texto
    else:
        x, y = sem_acento(texto(a)).lower(), sem_acento(texto(b)).lower()
    return {"=": x == y, "<>": x != y, "<": x < y, ">": x > y, "<=": x <= y, ">=": x >= y}[op]


def _data(v) -> dt.date:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, str):
        for f in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y"):
            try:
                return dt.datetime.strptime(v.strip(), f).date()
            except ValueError:
                pass
    return dt.date(1899, 12, 30) + dt.timedelta(days=int(numero(v)))


def _procv(valor, tabela, coluna, aproximado=True):
    if not isinstance(tabela, Intervalo):
        raise ErroFormula("#VALOR!")
    col = int(numero(coluna))
    if col < 1 or col > max(len(r) for r in tabela.linhas):
        raise ErroFormula("#REF!")
    aprox = booleano(aproximado) if aproximado is not None else True
    melhor = None
    for lin in tabela.linhas:
        if not lin:
            continue
        if _igual(lin[0], valor):
            return lin[col - 1] if col - 1 < len(lin) else None
        if aprox:
            try:
                if _comparar("<=", lin[0], valor):
                    melhor = lin
            except ErroFormula:
                pass
    if aprox and melhor is not None:
        return melhor[col - 1]
    raise ErroFormula("#N/D", "Valor não encontrado")


def _pgto(taxa, nper, vp, vf=0, tipo=0):
    taxa, nper, vp, vf, tipo = numero(taxa), numero(nper), numero(vp), numero(vf), numero(tipo)
    if taxa == 0:
        return -(vp + vf) / nper
    f = (1 + taxa) ** nper
    return -(taxa * (vp * f + vf)) / ((1 + taxa * tipo) * (f - 1))


def _vf(taxa, nper, pgto, vp=0, tipo=0):
    taxa, nper, pgto, vp, tipo = numero(taxa), numero(nper), numero(pgto), numero(vp), numero(tipo)
    if taxa == 0:
        return -(vp + pgto * nper)
    f = (1 + taxa) ** nper
    return -(vp * f + pgto * (1 + taxa * tipo) * (f - 1) / taxa)


def _vp(taxa, nper, pgto, vf=0, tipo=0):
    taxa, nper, pgto, vf, tipo = numero(taxa), numero(nper), numero(pgto), numero(vf), numero(tipo)
    if taxa == 0:
        return -(vf + pgto * nper)
    f = (1 + taxa) ** nper
    return -(vf + pgto * (1 + taxa * tipo) * (f - 1) / taxa) / f


def _arred(v, casas=0, modo="normal"):
    v, casas = numero(v), int(numero(casas))
    fator = 10 ** casas
    if modo == "cima":
        return math.ceil(abs(v) * fator - 1e-9) / fator * (1 if v >= 0 else -1)
    if modo == "baixo":
        return math.floor(abs(v) * fator + 1e-9) / fator * (1 if v >= 0 else -1)
    return math.floor(abs(v) * fator + 0.5 + 1e-9) / fator * (1 if v >= 0 else -1)


def _mediana(*a):
    n = sorted(_numeros(a))
    if not n:
        raise ErroFormula("#NÚM!")
    m = len(n) // 2
    return n[m] if len(n) % 2 else (n[m - 1] + n[m]) / 2


def _media(*a):
    n = _numeros(a)
    if not n:
        raise ErroFormula("#DIV/0!")
    return sum(n) / len(n)


def _cont_valores(*a):
    c = 0
    for x in a:
        if isinstance(x, Intervalo):
            c += sum(1 for v in x.valores() if v not in (None, ""))
        elif x not in (None, ""):
            c += 1
    return float(c)


def _cont_se(intervalo, crit):
    f = _criterio(crit)
    return float(sum(1 for v in intervalo.valores() if f(v)))


def _soma_se(intervalo, crit, soma=None):
    f = _criterio(crit)
    vals = intervalo.valores()
    alvo = soma.valores() if isinstance(soma, Intervalo) else vals
    return sum(numero(alvo[i]) for i, v in enumerate(vals) if i < len(alvo) and f(v)
               and isinstance(alvo[i], (int, float)))


def _dias_uteis(ini, fim, feriados=None):
    a, b = _data(ini), _data(fim)
    fer = set()
    if isinstance(feriados, Intervalo):
        fer = {_data(v) for v in feriados.valores() if v not in (None, "")}
    passo = 1 if b >= a else -1
    n, d = 0, a
    while True:
        if d.weekday() < 5 and d not in fer:
            n += 1
        if d == b:
            break
        d += dt.timedelta(days=passo)
    return float(n * passo)


def _grade(x) -> list[list]:
    return x.linhas if isinstance(x, Intervalo) else [[x]]


def _lista(x) -> list:
    return x.valores() if isinstance(x, Intervalo) else [x]


def _filtro_multiplo(pares) -> list[bool]:
    """Pares (intervalo, critério): quais posições atendem a todos."""
    if not pares or len(pares) % 2:
        raise ErroFormula("#VALOR!", "Informe intervalo e critério em pares")
    testes = [(_lista(pares[i]), _criterio(pares[i + 1])) for i in range(0, len(pares), 2)]
    n = min(len(v) for v, _ in testes)
    return [all(f(v[i]) for v, f in testes) for i in range(n)]


def _soma_ses(soma, *pares):
    vals = _lista(soma)
    return float(sum(vals[i] for i, ok in enumerate(_filtro_multiplo(pares)) if ok and i < len(vals)
                     and isinstance(vals[i], (int, float)) and not isinstance(vals[i], bool)))


def _media_se(intervalo, crit, soma=None):
    f, vals = _criterio(crit), _lista(intervalo)
    alvo = _lista(soma) if soma is not None else vals
    xs = [alvo[i] for i, v in enumerate(vals) if i < len(alvo) and f(v) and isinstance(alvo[i], (int, float))]
    if not xs:
        raise ErroFormula("#DIV/0!", "Nenhum valor atende ao critério")
    return sum(xs) / len(xs)


def _indice(tabela, linha=1, coluna=None):
    g = _grade(tabela)
    l, c = int(numero(linha or 1)), int(numero(coluna)) if coluna is not None else None
    if c is None:                                   # uma linha só: o número é a coluna, como no Excel
        l, c = (1, l) if len(g) == 1 else (l, 1)
    if l < 1 or c < 1 or l > len(g) or c > len(g[l - 1]):
        raise ErroFormula("#REF!", "Posição fora da tabela")
    return g[l - 1][c - 1]


def _corresp(valor, intervalo, tipo=1):
    t = int(numero(tipo if tipo is not None else 1))
    achou = None
    for i, v in enumerate(_lista(intervalo), 1):
        if v in (None, ""):
            continue
        if t == 0:
            if _igual(v, valor):
                return float(i)
            continue
        try:
            if _comparar("<=" if t > 0 else ">=", v, valor):
                achou = i
            else:
                break
        except ErroFormula:
            continue
    if achou is None:
        raise ErroFormula("#N/D", "Valor não encontrado")
    return float(achou)


def _soma_produto(*a):
    listas = [_lista(x) for x in a]
    if len({len(x) for x in listas}) != 1:
        raise ErroFormula("#VALOR!", "Os intervalos precisam ter o mesmo tamanho")
    tot = 0.0
    for vs in zip(*listas):
        erro = next((v for v in vs if isinstance(v, Erro)), None)
        if erro:
            raise ErroFormula(erro.codigo)
        p = 1.0
        for v in vs:
            p *= float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0
        tot += p
    return tot


def _k_esimo(intervalo, k, maior):
    xs = sorted(_numeros([intervalo]), reverse=maior)
    k = int(numero(k))
    if not 1 <= k <= len(xs):
        raise ErroFormula("#NÚM!", "Posição fora da lista")
    return xs[k - 1]


def _fim_mes(data, meses=0):
    d = _data(data)
    m = d.year * 12 + d.month + int(numero(meses))          # primeiro dia do mês seguinte ao alvo
    return dt.date(m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)


def _data_mais_meses(data, meses):
    d = _data(data)
    fim = _fim_mes(d, meses)
    return fim.replace(day=min(d.day, fim.day))


# nome (sem acento, maiúsculo) -> (função, recebe_intervalo_cru)
FUNCOES: dict[str, callable] = {
    "SOMA": lambda *a: sum(_numeros(a)), "SUM": lambda *a: sum(_numeros(a)),
    "MEDIA": _media, "AVERAGE": _media,
    "MINIMO": lambda *a: min(_numeros(a) or [0.0]), "MIN": lambda *a: min(_numeros(a) or [0.0]),
    "MAXIMO": lambda *a: max(_numeros(a) or [0.0]), "MAX": lambda *a: max(_numeros(a) or [0.0]),
    "MED": _mediana, "MEDIAN": _mediana,
    "CONT.NUM": lambda *a: float(len(_numeros(a))), "COUNT": lambda *a: float(len(_numeros(a))),
    "CONT.VALORES": _cont_valores, "COUNTA": _cont_valores,
    "CONT.SE": _cont_se, "COUNTIF": _cont_se,
    "SOMASE": _soma_se, "SUMIF": _soma_se,
    "ABS": lambda v: abs(numero(v)), "RAIZ": lambda v: math.sqrt(numero(v)), "SQRT": lambda v: math.sqrt(numero(v)),
    "POTENCIA": lambda a, b: numero(a) ** numero(b), "POWER": lambda a, b: numero(a) ** numero(b),
    "MOD": lambda a, b: numero(a) % numero(b) if numero(b) else (_ for _ in ()).throw(ErroFormula("#DIV/0!")),
    "INT": lambda v: float(math.floor(numero(v))),
    "ARRED": lambda v, c=0: _arred(v, c), "ROUND": lambda v, c=0: _arred(v, c),
    "ARREDONDAR.PARA.CIMA": lambda v, c=0: _arred(v, c, "cima"), "ROUNDUP": lambda v, c=0: _arred(v, c, "cima"),
    "ARREDONDAR.PARA.BAIXO": lambda v, c=0: _arred(v, c, "baixo"),
    "ROUNDDOWN": lambda v, c=0: _arred(v, c, "baixo"),
    "PI": lambda: math.pi,
    "E": lambda *a: all(booleano(v) for x in a for v in (x.valores() if isinstance(x, Intervalo) else [x])),
    "AND": lambda *a: all(booleano(v) for x in a for v in (x.valores() if isinstance(x, Intervalo) else [x])),
    "OU": lambda *a: any(booleano(v) for x in a for v in (x.valores() if isinstance(x, Intervalo) else [x])),
    "OR": lambda *a: any(booleano(v) for x in a for v in (x.valores() if isinstance(x, Intervalo) else [x])),
    "NAO": lambda v: not booleano(v), "NOT": lambda v: not booleano(v),
    "VERDADEIRO": lambda: True, "TRUE": lambda: True, "FALSO": lambda: False, "FALSE": lambda: False,
    "HOJE": lambda: dt.date.today(), "TODAY": lambda: dt.date.today(),
    "AGORA": lambda: dt.datetime.now(), "NOW": lambda: dt.datetime.now(),
    "ANO": lambda v: float(_data(v).year), "YEAR": lambda v: float(_data(v).year),
    "MES": lambda v: float(_data(v).month), "MONTH": lambda v: float(_data(v).month),
    "DIA": lambda v: float(_data(v).day), "DAY": lambda v: float(_data(v).day),
    "DATA": lambda a, m, d: dt.date(int(numero(a)), int(numero(m)), int(numero(d))),
    "DATE": lambda a, m, d: dt.date(int(numero(a)), int(numero(m)), int(numero(d))),
    "DIATRABALHOTOTAL": _dias_uteis, "NETWORKDAYS": _dias_uteis,
    "CONCATENAR": lambda *a: "".join(texto(v) for x in a for v in (x.valores() if isinstance(x, Intervalo) else [x])),
    "CONCAT": lambda *a: "".join(texto(v) for x in a for v in (x.valores() if isinstance(x, Intervalo) else [x])),
    "ESQUERDA": lambda t, n=1: texto(t)[:int(numero(n))], "LEFT": lambda t, n=1: texto(t)[:int(numero(n))],
    "DIREITA": lambda t, n=1: texto(t)[-int(numero(n)):] if int(numero(n)) else "",
    "RIGHT": lambda t, n=1: texto(t)[-int(numero(n)):] if int(numero(n)) else "",
    "EXT.TEXTO": lambda t, i, n: texto(t)[int(numero(i)) - 1:int(numero(i)) - 1 + int(numero(n))],
    "MID": lambda t, i, n: texto(t)[int(numero(i)) - 1:int(numero(i)) - 1 + int(numero(n))],
    "NUM.CARACT": lambda t: float(len(texto(t))), "LEN": lambda t: float(len(texto(t))),
    "MAIUSCULA": lambda t: texto(t).upper(), "UPPER": lambda t: texto(t).upper(),
    "MINUSCULA": lambda t: texto(t).lower(), "LOWER": lambda t: texto(t).lower(),
    "ARRUMAR": lambda t: " ".join(texto(t).split()), "TRIM": lambda t: " ".join(texto(t).split()),
    "PROCV": _procv, "VLOOKUP": _procv,
    **{n: f for ns, f in (
        (("INDICE", "INDEX"), _indice), (("CORRESP", "MATCH"), _corresp),
        (("SOMARPRODUTO", "SUMPRODUCT"), _soma_produto), (("SOMASES", "SUMIFS"), _soma_ses),
        (("CONT.SES", "COUNTIFS"), lambda *p: float(sum(_filtro_multiplo(p)))),
        (("MEDIASE", "AVERAGEIF"), _media_se),
        (("CONTAR.VAZIO", "COUNTBLANK"), lambda a: float(sum(1 for v in _lista(a) if v in (None, "")))),
        (("MAIOR", "LARGE"), lambda a, k: _k_esimo(a, k, True)),
        (("MENOR", "SMALL"), lambda a, k: _k_esimo(a, k, False)),
        (("SUBSTITUIR", "SUBSTITUTE"), lambda t, a, b: texto(t).replace(texto(a), texto(b)) if texto(a) else texto(t)),
        (("PRI.MAIUSCULA", "PROPER"), lambda t: texto(t).title()),
        (("FIMMES", "EOMONTH"), _fim_mes), (("DATAM", "EDATE"), _data_mais_meses),
        (("DIA.DA.SEMANA", "WEEKDAY"), lambda d, t=1: float(
            (_data(d).weekday() + 1) % 7 + 1 if int(numero(t)) == 1 else _data(d).weekday() + 1)),
        (("E.CEL.VAZIA", "ISBLANK"), lambda v: v is None),
    ) for n in ns},
    "PGTO": _pgto, "PMT": _pgto, "VF": _vf, "FV": _vf, "VP": _vp, "PV": _vp,
}
PREGUICOSAS = {"SE", "IF", "SEERRO", "IFERROR"}
NOMES_EXCEL = {  # português -> nome do Excel em inglês (para salvar .xlsx que abre em qualquer Excel)
    "SOMA": "SUM", "MEDIA": "AVERAGE", "MINIMO": "MIN", "MAXIMO": "MAX", "MED": "MEDIAN", "CONT.NUM": "COUNT",
    "CONT.VALORES": "COUNTA", "CONT.SE": "COUNTIF", "SOMASE": "SUMIF", "RAIZ": "SQRT", "POTENCIA": "POWER",
    "ARRED": "ROUND", "ARREDONDAR.PARA.CIMA": "ROUNDUP", "ARREDONDAR.PARA.BAIXO": "ROUNDDOWN", "E": "AND",
    "OU": "OR", "NAO": "NOT", "VERDADEIRO": "TRUE", "FALSO": "FALSE", "HOJE": "TODAY", "AGORA": "NOW",
    "ANO": "YEAR", "MES": "MONTH", "DIA": "DAY", "DATA": "DATE", "DIATRABALHOTOTAL": "NETWORKDAYS",
    "CONCATENAR": "CONCATENATE", "ESQUERDA": "LEFT", "DIREITA": "RIGHT", "EXT.TEXTO": "MID", "NUM.CARACT": "LEN",
    "MAIUSCULA": "UPPER", "MINUSCULA": "LOWER", "ARRUMAR": "TRIM", "PROCV": "VLOOKUP", "PGTO": "PMT", "VF": "FV",
    "VP": "PV", "SE": "IF", "SEERRO": "IFERROR", "INDICE": "INDEX", "CORRESP": "MATCH",
    "SOMARPRODUTO": "SUMPRODUCT", "SOMASES": "SUMIFS", "CONT.SES": "COUNTIFS", "MEDIASE": "AVERAGEIF",
    "CONTAR.VAZIO": "COUNTBLANK", "MAIOR": "LARGE", "MENOR": "SMALL", "SUBSTITUIR": "SUBSTITUTE",
    "PRI.MAIUSCULA": "PROPER", "FIMMES": "EOMONTH", "DATAM": "EDATE", "DIA.DA.SEMANA": "WEEKDAY",
    "E.CEL.VAZIA": "ISBLANK",
}
NOMES_PT = {v: k for k, v in NOMES_EXCEL.items()}
NOMES_PT["CONCAT"] = "CONCATENAR"
LISTA_FUNCOES = sorted({k for k in FUNCOES if k not in NOMES_PT} | {"SE", "SEERRO"})


# ------------------------------------------------------------------ analisador (precedência do Excel)
class _Parser:
    def __init__(self, toks, ref, rng):
        self.t, self.i, self.ref, self.rng = toks, 0, ref, rng

    def ver(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def comer(self, valor=None):
        tok = self.ver()
        if valor is not None and tok[1] != valor:
            raise ErroFormula("#VALOR!", f"Esperava «{valor}»")
        self.i += 1
        return tok

    # níveis: comparação < & < +- < */ < ^ < unário < %
    def expr(self):
        return self.comparacao()

    def comparacao(self):
        esq = self.concat()
        while self.ver()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.comer()[1]
            dirt = self.concat()
            esq = (lambda o, a, b: lambda: _comparar(o, a(), b()))(op, esq, dirt)
        return esq

    def concat(self):
        esq = self.soma()
        while self.ver()[1] == "&":
            self.comer()
            dirt = self.soma()
            esq = (lambda a, b: lambda: texto(a()) + texto(b()))(esq, dirt)
        return esq

    def soma(self):
        esq = self.produto()
        while self.ver()[1] in ("+", "-"):
            op = self.comer()[1]
            dirt = self.produto()
            esq = (lambda o, a, b: lambda: _aritm(o, a(), b()))(op, esq, dirt)
        return esq

    def produto(self):
        esq = self.potencia()
        while self.ver()[1] in ("*", "/"):
            op = self.comer()[1]
            dirt = self.potencia()
            esq = (lambda o, a, b: lambda: _aritm(o, a(), b()))(op, esq, dirt)
        return esq

    def potencia(self):
        esq = self.unario()
        while self.ver()[1] == "^":
            self.comer()
            dirt = self.unario()
            esq = (lambda a, b: lambda: numero(a()) ** numero(b()))(esq, dirt)
        return esq

    def unario(self):
        if self.ver()[1] in ("-", "+"):
            op = self.comer()[1]
            v = self.unario()
            return (lambda f: lambda: -numero(f()))(v) if op == "-" else (lambda f: lambda: numero(f()))(v)
        return self.percentual()

    def percentual(self):
        v = self.atomo()
        while self.ver()[1] == "%":
            self.comer()
            v = (lambda f: lambda: numero(f()) / 100)(v)
        return v

    def atomo(self):
        tipo, val = self.ver()
        if tipo is None:
            raise ErroFormula("#VALOR!", "Fórmula incompleta")
        if tipo == "num":
            self.comer()
            n = float(val.replace(",", "."))
            return lambda: n
        if tipo == "texto":
            self.comer()
            s = val[1:-1].replace('""', '"')
            return lambda: s
        if tipo == "ref":
            self.comer()
            if ":" in val:
                a, b = val.split(":")
                aba = a.rsplit("!", 1)[0] + "!" if "!" in a else ""
                if self.rng is None:
                    raise ErroFormula("#REF!")
                return lambda: self.rng(a, aba + b if "!" not in b else b)
            if self.ref is None:
                raise ErroFormula("#NOME?", f"«{val}» não é conhecido aqui")
            return lambda: self.ref(val)
        if val == "(":
            self.comer()
            v = self.expr()
            self.comer(")")
            return v
        if tipo == "nome":
            self.comer()
            nome = sem_acento(val).upper()
            if self.ver()[1] != "(":
                if nome in ("VERDADEIRO", "TRUE"):
                    return lambda: True
                if nome in ("FALSO", "FALSE"):
                    return lambda: False
                raise ErroFormula("#NOME?", f"«{val}» não é conhecido")
            self.comer("(")
            args = []
            if self.ver()[1] != ")":
                while True:
                    if self.ver()[0] == "sep" or self.ver()[1] == ")":
                        args.append(lambda: None)
                    else:
                        args.append(self.expr())
                    if self.ver()[0] == "sep":
                        self.comer()
                        continue
                    break
            self.comer(")")
            return self._funcao(nome, val, args)
        raise ErroFormula("#VALOR!", f"Não esperava «{val}»")

    def _funcao(self, nome, original, args):
        if nome in ("SE", "IF"):
            def se():
                cond = booleano(args[0]())
                if cond:
                    return args[1]() if len(args) > 1 else True
                return args[2]() if len(args) > 2 else False
            return se
        if nome in ("SEERRO", "IFERROR"):
            def seerro():
                try:
                    v = args[0]()
                    if isinstance(v, Erro):
                        raise ErroFormula(v.codigo)
                    return v
                except (ErroFormula, ZeroDivisionError, ValueError, OverflowError):
                    return args[1]() if len(args) > 1 else ""
            return seerro
        f = FUNCOES.get(nome)
        if f is None:
            raise ErroFormula("#NOME?", f"Função «{original}» não existe")

        def chamar():
            try:
                return f(*[a() for a in args])
            except TypeError:
                raise ErroFormula("#VALOR!", f"Número de argumentos errado em {original}") from None
        return chamar


def _aritm(op, a, b):
    if op in ("+", "-") and isinstance(a, dt.date) and not isinstance(b, dt.date):
        d = dt.timedelta(days=numero(b))
        return a + d if op == "+" else a - d
    if op == "-" and isinstance(a, dt.date) and isinstance(b, dt.date):
        return float((_data(a) - _data(b)).days)
    x, y = numero(a), numero(b)
    if op == "+":
        return x + y
    if op == "-":
        return x - y
    if op == "*":
        return x * y
    if y == 0:
        raise ErroFormula("#DIV/0!", "Divisão por zero")
    return x / y


def compilar(formula: str, ref=None, rng=None):
    """Devolve uma função sem argumentos que calcula a fórmula (sem o '=' inicial)."""
    toks = tokens(formula)
    p = _Parser(toks, ref, rng)
    f = p.expr()
    if p.i != len(toks):
        raise ErroFormula("#VALOR!", f"Sobrou «{toks[p.i][1]}» na fórmula")
    return f


def avaliar(formula: str, ref=None, rng=None):
    """Calcula. Erros viram Erro('#...') (como na planilha) em vez de exceção."""
    try:
        v = compilar(formula, ref, rng)()
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return Erro("#NÚM!")
        return v
    except ErroFormula as e:
        return Erro(e.codigo)
    except ZeroDivisionError:
        return Erro("#DIV/0!")
    except (ValueError, OverflowError):
        return Erro("#NÚM!")
    except RecursionError:
        return Erro("#CIRC!")


def referencias(formula: str) -> list[str]:
    try:
        return [v for t, v in tokens(formula) if t == "ref"]
    except ErroFormula:
        return []


# ------------------------------------------------------------------ tradução para/do Excel
def para_excel(formula: str) -> str:
    """'SOMA(A1;2,5)' -> 'SUM(A1,2.5)' (fórmulas gravadas no .xlsx ficam em inglês com ponto decimal)."""
    out = []
    for tipo, val in tokens(formula):
        if tipo == "num":
            out.append(val.replace(",", "."))
        elif tipo == "sep":
            out.append(",")
        elif tipo == "nome":
            n = sem_acento(val).upper()
            out.append(NOMES_EXCEL.get(n, n))
        else:
            out.append(val)
    return "".join(out)


def de_excel(formula: str) -> str:
    """Fórmula lida do .xlsx (inglês) -> português com ; e vírgula decimal."""
    out = []
    for tipo, val in tokens(formula, excel=True):
        if tipo == "num":
            out.append(val.replace(".", ","))
        elif tipo == "sep":
            out.append(";")
        elif tipo == "nome":
            n = val.upper()
            out.append(NOMES_PT.get(n, n))
        else:
            out.append(val)
    return "".join(out)


def deslocar(formula: str, dl: int, dc: int) -> str:
    """Copia a fórmula para outra célula ajustando as referências relativas (como o Excel ao colar/arrastar)."""
    def ajusta(ref):
        aba = ""
        if "!" in ref:
            aba, ref = ref.rsplit("!", 1)
            aba += "!"
        m = re.fullmatch(r"(\$?)([A-Za-z]{1,3})(\$?)(\d+)", ref)
        c_fix, letras, l_fix, num = m.groups()
        col = col_numero(letras) + (0 if c_fix else dc)
        lin = int(num) + (0 if l_fix else dl)
        if col < 1 or lin < 1:
            return "#REF!"
        return f"{aba}{c_fix}{col_letras(col)}{l_fix}{lin}"
    out = []
    for tipo, val in tokens(formula):
        if tipo == "ref":
            out.append(":".join(ajusta(p) if i == 0 or "!" not in p else ajusta(p) for i, p in enumerate(val.split(":"))))
        elif tipo == "texto":
            out.append(val)
        else:
            out.append(val)
    # reconstrói com espaço mínimo entre nomes/números que precisam
    return "".join(out)
