"""Alocação de pessoas em tópicos (setores, áreas, equipes...).

PDF1 = MODELO: quais tópicos existem e quem deve estar em cada um.
PDF2 = DOCUMENTO com as informações das pessoas (alocação incompleta/errada).
Resultado: as informações do PDF2 reorganizadas na estrutura do modelo + conferência.

Formatos reconhecidos (PDF, Excel ou CSV):
  1. Seções: título do tópico seguido de lista/tabela de pessoas.
  2. Tabela com coluna de tópico ("Setor": "Alimentos / Logística").
  3. Matriz: pessoas nas linhas, tópicos nas colunas marcados com X.
"""
from __future__ import annotations

import csv
import difflib
import os
import re
import statistics
from dataclasses import dataclass, field

import pymupdf

from pedidos_extracao import normalizar

NOME_KW = {"nome", "nomes", "funcionario", "funcionaria", "funcionarios", "colaborador", "colaboradora",
           "colaboradores", "servidor", "servidora", "servidores", "pessoa", "pessoas", "responsavel",
           "integrante", "integrantes", "membro", "membros", "empregado", "participante", "participantes",
           "profissional", "agente"}
TOPICO_KW = {"setor", "setores", "topico", "topicos", "area", "areas", "departamento", "departamentos", "depto",
             "equipe", "equipes", "lotacao", "local", "locais", "posto", "categoria", "grupo", "grupos", "secao",
             "divisao", "atividade", "atividades", "funcao", "funcoes", "alocacao", "frente", "nucleo"}
PALAVRAS_VAZIAS_TOPICO = TOPICO_KW | {"de", "do", "da", "dos", "das", "e"}
PALAVRAS_VAZIAS_NOME = {"de", "do", "da", "dos", "das", "e"}
MARCAS = {"x", "✓", "✔", "sim", "s", "•", "1", "ok", "☑", "■", "●", "*", "◉", "v"}
RODAPE = re.compile(r"^(p[aá]gina|pag\.?|total|assinatura|emitido|gerado|data:)\b", re.IGNORECASE)


# ------------------------------------------------------------------ estrutura intermediária

@dataclass
class Titulo:
    texto: str


@dataclass
class Tabela:
    cabecalho: list[str]
    linhas: list[list[str]]


@dataclass
class ItemLista:
    texto: str


@dataclass
class Pessoa:
    nome: str
    campos: dict = field(default_factory=dict)      # rótulo -> valor (ordem preservada)
    topicos: list[str] = field(default_factory=list)


@dataclass
class Leitura:
    caminho: str
    topicos: list[str]                               # na ordem em que aparecem
    pessoas: dict                                    # chave_nome -> Pessoa (ordem de aparição)
    rotulos: list[str]                               # rótulos dos campos (colunas de informação)
    formato: str = ""
    avisos: list[str] = field(default_factory=list)

    @property
    def nome(self) -> str:
        return os.path.basename(self.caminho)

    def membros(self, topico: str) -> list[Pessoa]:
        return [p for p in self.pessoas.values() if topico in p.topicos]


# ------------------------------------------------------------------ chaves / comparação de nomes

def chave_nome(nome: str) -> str:
    return " ".join(p for p in normalizar(nome).split() if p not in PALAVRAS_VAZIAS_NOME)


def chave_topico(t: str) -> str:
    pal = normalizar(t).split()
    while pal and pal[0] in PALAVRAS_VAZIAS_TOPICO:
        pal.pop(0)
    return " ".join(pal) or normalizar(t)


def mesmo_nome(a: str, b: str) -> bool:
    ka, kb = chave_nome(a), chave_nome(b)
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    ta, tb = ka.split(), kb.split()
    if len(ta) >= 2 and len(tb) >= 2 and ta[0] == tb[0] and ta[-1] == tb[-1] and (set(ta) <= set(tb) or set(tb) <= set(ta)):
        return True
    return difflib.SequenceMatcher(None, ka, kb).ratio() >= 0.92


def mesmo_topico(a: str, b: str) -> bool:
    ka, kb = chave_topico(a), chave_topico(b)
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    if re.search(rf"\b{re.escape(ka)}\b", kb) or re.search(rf"\b{re.escape(kb)}\b", ka):
        return True
    return difflib.SequenceMatcher(None, ka, kb).ratio() >= 0.85


def _tipo_cabecalho(txt: str) -> str | None:
    pal = normalizar(txt).split()
    if not pal:
        return None
    if any(p in NOME_KW for p in pal):
        return "nome"
    if pal[0] in TOPICO_KW:
        return "topico"
    return None


def _e_marca(v: str) -> bool:
    return v.strip().lower().strip(".") in MARCAS


def _parece_nome(v: str) -> bool:
    v = v.strip()
    letras = sum(ch.isalpha() for ch in v)
    return len(v.split()) >= 2 and letras >= 0.8 * len(v.replace(" ", "")) and not RODAPE.match(v)


def _limpar_titulo(t: str) -> str:
    t = re.sub(r"^\s*(\d+[\.\)\-]|[a-zA-Z][\)\.]|[-•▪●■]\s)\s*", "", t.strip())
    t = re.sub(r"^(t[oó]pico|setor|[aá]rea|equipe|grupo|departamento)\s*[:\-–]\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*\(\s*\d+\s*(pessoas?|integrantes?|membros?)?\s*\)\s*$", "", t, flags=re.IGNORECASE)
    return t.strip(" :-–")


# ------------------------------------------------------------------ PDF -> blocos

@dataclass
class _P:
    x0: float
    y0: float
    x1: float
    y1: float
    t: str
    pag: int
    negrito: bool
    tam: float

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2


def _linhas_pdf(caminho: str) -> list[list[_P]]:
    linhas: list[list[_P]] = []
    with pymupdf.open(caminho) as doc:
        for pg in doc:
            spans = []
            for b in pg.get_text("dict")["blocks"]:
                for l in b.get("lines", []):
                    for s in l["spans"]:
                        spans.append((pymupdf.Rect(s["bbox"]),
                                      bool(s["flags"] & 16) or "bold" in s["font"].lower() or "black" in s["font"].lower(),
                                      s["size"]))
            ws = []
            for w in pg.get_text("words"):
                c = pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
                neg, tam = next(((n, t) for r, n, t in spans if c in r), (False, w[3] - w[1]))
                ws.append(_P(w[0], w[1], w[2], w[3], w[4], pg.number, neg, tam))
            ws.sort(key=lambda w: ((w.y0 + w.y1) / 2, w.x0))
            atual: list[_P] = []
            for w in ws:
                meio = (w.y0 + w.y1) / 2
                if atual and abs(meio - sum((a.y0 + a.y1) / 2 for a in atual) / len(atual)) < (w.y1 - w.y0) * 0.5:
                    atual.append(w)
                    continue
                if atual:
                    linhas.append(sorted(atual, key=lambda a: a.x0))
                atual = [w]
            if atual:
                linhas.append(sorted(atual, key=lambda a: a.x0))
    return linhas


def _frases(linha: list[_P]) -> list[list[_P]]:
    grupos: list[list[_P]] = []
    for w in linha:
        if grupos and w.x0 - grupos[-1][-1].x1 < (w.y1 - w.y0) * 0.6:
            grupos[-1].append(w)
        else:
            grupos.append([w])
    return grupos


def _texto(ps) -> str:
    return " ".join(p.t for p in ps)


def blocos_pdf(caminho: str, topicos_conhecidos: list[str] | None = None) -> list:
    linhas = _linhas_pdf(caminho)
    if not linhas:
        return []
    tam_corpo = statistics.median(p.tam for l in linhas for p in l)
    algum_destaque = any(p.negrito or p.tam > tam_corpo * 1.15 for l in linhas for p in l)
    blocos: list = []
    layout = None          # lista de (x_ini, x_fim) das colunas
    tabela: Tabela | None = None
    y_ant, pag_ant = None, None

    def e_titulo(linha, frases) -> bool:
        txt = _texto(linha)
        if len(linha) > 12 or len(frases) > 1 or RODAPE.match(txt):
            return False
        if topicos_conhecidos and any(mesmo_topico(_limpar_titulo(txt), t) for t in topicos_conhecidos):
            return True
        destaque = all(p.negrito for p in linha) or max(p.tam for p in linha) > tam_corpo * 1.15
        if destaque:
            return True
        if txt.rstrip().endswith(":"):
            return True
        return not algum_destaque and txt.isupper() and layout is None and len(txt) > 3

    for linha in linhas:
        frases = _frases(linha)
        nomes = [_texto(f) for f in frases]
        tipos = [_tipo_cabecalho(n) for n in nomes]
        txt = _texto(linha)
        altura = linha[0].y1 - linha[0].y0
        salto = (pag_ant == linha[0].pag and y_ant is not None and linha[0].y0 - y_ant > altura * 3)
        y_ant, pag_ant = linha[0].y1, linha[0].pag

        # Cabeçalho de tabela: tem coluna de nome e pelo menos outra coluna
        if "nome" in tipos and len(frases) >= 2 and not any(ch.isdigit() for ch in txt):
            bordas = [(min(p.x0 for p in f), max(p.x1 for p in f)) for f in frases]
            layout = []
            for i, (x0, x1) in enumerate(bordas):
                esq = (bordas[i - 1][1] + x0) / 2 if i else -1e9
                dir_ = (x1 + bordas[i + 1][0]) / 2 if i + 1 < len(bordas) else 1e9
                layout.append((esq, dir_))
            tabela = Tabela(nomes, [])
            blocos.append(tabela)
            continue

        if e_titulo(linha, frases):
            blocos.append(Titulo(_limpar_titulo(txt)))
            tabela = None if layout is None else Tabela(blocos_ultima_tabela_cab(blocos), [])
            if tabela:
                blocos.append(tabela)
            continue

        if layout is not None and tabela is not None and not salto:
            celulas = [[] for _ in layout]
            for p in linha:
                for i, (a, b) in enumerate(layout):
                    if a <= p.cx < b:
                        celulas[i].append(p.t)
                        break
            cel = [" ".join(c) for c in celulas]
            if RODAPE.match(txt):
                continue
            if tabela.linhas and not cel[_indice_nome(tabela.cabecalho)].strip():
                # continuação de célula (texto quebrado em 2 linhas)
                for i, v in enumerate(cel):
                    if v:
                        tabela.linhas[-1][i] = (tabela.linhas[-1][i] + " " + v).strip()
                continue
            tabela.linhas.append(cel)
            continue

        if salto:
            layout, tabela = None, None
        if not RODAPE.match(txt) and len(linha) <= 14:
            blocos.append(ItemLista(txt))
    return blocos


def blocos_ultima_tabela_cab(blocos) -> list[str]:
    for b in reversed(blocos):
        if isinstance(b, Tabela):
            return b.cabecalho
    return []


def _indice_nome(cab: list[str]) -> int:
    for i, c in enumerate(cab):
        if _tipo_cabecalho(c) == "nome":
            return i
    return 0


# ------------------------------------------------------------------ Excel / CSV -> blocos

def blocos_planilha(caminho: str) -> list:
    folhas = []
    if caminho.lower().endswith(".csv"):
        with open(caminho, "rb") as f:
            bruto = f.read()
        txt = next((bruto.decode(e) for e in ("utf-8-sig", "cp1252") if _decodifica(bruto, e)), bruto.decode("latin-1"))
        try:
            dial = csv.Sniffer().sniff(txt[:5000], delimiters=";,\t|")
        except csv.Error:
            dial = csv.excel
            dial.delimiter = ";"
        grade = [[c.strip() for c in l] for l in csv.reader(txt.splitlines(), dial)]
        folhas.append(("", grade, [[False] * len(l) for l in grade]))
    else:
        from openpyxl import load_workbook
        wb = load_workbook(caminho, data_only=True)
        for ws in wb.worksheets:
            grade, negr = [], []
            for row in ws.iter_rows():
                grade.append(["" if c.value is None else str(c.value).strip() for c in row])
                negr.append([bool(c.font and c.font.b) for c in row])
            folhas.append((ws.title, grade, negr))
    com_dados = [f for f in folhas if any(any(c for c in l) for l in f[1])]
    blocos: list = []
    for titulo_aba, grade, negr in com_dados:
        if len(com_dados) > 1 and not re.match(r"^(planilha|sheet|plan)\s*\d*$", titulo_aba, re.IGNORECASE):
            blocos.append(Titulo(titulo_aba))
        _blocos_grade(grade, negr, blocos)
    return blocos


def _blocos_grade(grade, negr, blocos: list) -> None:
    tabela = None
    for r, linha in enumerate(grade):
        preench = [i for i, c in enumerate(linha) if c]
        if not preench:
            continue
        tipos = [_tipo_cabecalho(c) for c in linha]
        if "nome" in tipos and len(preench) >= 2:
            tabela = Tabela(linha, [])
            blocos.append(tabela)
            continue
        if len(preench) == 1 and (tabela is None or negr[r][preench[0]] or not _parece_nome(linha[preench[0]])):
            v = linha[preench[0]]
            if tabela is None and _parece_nome(v) and not negr[r][preench[0]]:
                blocos.append(ItemLista(v))
            else:
                blocos.append(Titulo(_limpar_titulo(v)))
                if tabela:
                    tabela = Tabela(tabela.cabecalho, [])
                    blocos.append(tabela)
            continue
        if tabela is not None:
            tabela.linhas.append(linha + [""] * (len(tabela.cabecalho) - len(linha)))
        else:
            blocos.append(ItemLista(" ".join(linha[i] for i in preench)))


def blocos_docx(caminho: str) -> list:
    import entradas
    blocos: list = []
    for b in entradas.blocos_docx(caminho):
        if b[0] == 'p':
            blocos.append(Titulo(_limpar_titulo(b[1])) if b[2] else ItemLista(b[1]))
        else:
            _blocos_grade(b[1], [[False] * len(l) for l in b[1]], blocos)
    return blocos


def _decodifica(b: bytes, enc: str) -> bool:
    try:
        b.decode(enc)
        return True
    except UnicodeDecodeError:
        return False


# ------------------------------------------------------------------ blocos -> pessoas/tópicos

def _dividir_topicos(v: str, conhecidos: list[str]) -> list[str]:
    partes = [p.strip() for p in re.split(r"\s*[,;/|\n+]\s*", v) if p.strip()]
    final = []
    for p in partes:
        sub = re.split(r"\s+e\s+", p)
        if len(sub) > 1 and conhecidos and all(any(mesmo_topico(s, k) for k in conhecidos) for s in sub):
            final += sub
        else:
            final.append(p)
    return [_limpar_titulo(x) for x in final if _limpar_titulo(x)]


def interpretar(caminho: str, blocos: list, conhecidos: list[str] | None = None) -> Leitura:
    conhecidos = conhecidos or []
    leit = Leitura(caminho, [], {}, [])
    atual: str | None = None
    formatos = set()

    def add_topico(t):
        for k in leit.topicos:
            if mesmo_topico(k, t):
                return k
        leit.topicos.append(t)
        return t

    def add_pessoa(nome, campos, topicos):
        nome = " ".join(nome.split())
        if not nome or RODAPE.match(nome) or not any(ch.isalpha() for ch in nome):
            return
        alvo = None
        for k, p in leit.pessoas.items():
            if mesmo_nome(p.nome, nome):
                alvo = p
                break
        if alvo is None:
            alvo = Pessoa(nome)
            leit.pessoas[chave_nome(nome) or nome] = alvo
        for k, v in campos.items():
            if v and not alvo.campos.get(k):
                alvo.campos[k] = v
            elif k not in alvo.campos:
                alvo.campos[k] = v
            if k not in leit.rotulos:
                leit.rotulos.append(k)
        for t in topicos:
            t = add_topico(t)
            if t not in alvo.topicos:
                alvo.topicos.append(t)

    for b in blocos:
        if isinstance(b, Titulo):
            if b.texto:
                atual = add_topico(b.texto)
                formatos.add("seções")
        elif isinstance(b, ItemLista):
            txt = re.sub(r"^\s*(\d+[\.\)\-]|[-•▪●■])\s*", "", b.texto)
            nome = re.split(r"\s+[-–|]\s+|\s*[;(]\s*", txt)[0]
            if atual and _parece_nome(nome):
                resto = txt[len(nome):].strip(" -–|;()")
                add_pessoa(nome, {"Informações": resto} if resto else {}, [atual])
                formatos.add("lista")
        elif isinstance(b, Tabela):
            cab = [c.strip() or f"Coluna {i + 1}" for i, c in enumerate(b.cabecalho)]
            if not b.linhas:
                continue
            i_nome = next((i for i, c in enumerate(cab) if _tipo_cabecalho(c) == "nome"), None)
            if i_nome is None:
                contagem = [sum(_parece_nome(l[i]) for l in b.linhas if i < len(l)) for i in range(len(cab))]
                i_nome = max(range(len(cab)), key=lambda i: contagem[i])
            marcas = []
            for i in range(len(cab)):
                if i == i_nome:
                    continue
                vals = [l[i] for l in b.linhas if i < len(l) and l[i].strip()]
                if vals and sum(_e_marca(v) for v in vals) >= 0.8 * len(vals):
                    marcas.append(i)
            i_top = next((i for i, c in enumerate(cab) if _tipo_cabecalho(c) == "topico" and i not in marcas), None)
            if i_top is not None:
                formatos.add("coluna de tópico")
            if marcas:
                formatos.add("matriz")
            for l in b.linhas:
                l = l + [""] * (len(cab) - len(l))
                nome = l[i_nome]
                tops = []
                if i_top is not None and l[i_top].strip():
                    tops += _dividir_topicos(l[i_top], conhecidos)
                tops += [_limpar_titulo(cab[i]) for i in marcas if _e_marca(l[i])]
                if not tops and atual and i_top is None and not marcas:
                    tops = [atual]
                    formatos.add("seções")
                campos = {cab[i]: l[i] for i in range(len(cab)) if i not in (i_nome, i_top) and i not in marcas}
                add_pessoa(nome, campos, tops)
    # Títulos sem ninguém (ex.: título do documento) não são tópicos
    leit.topicos = [t for t in leit.topicos if any(t in p.topicos for p in leit.pessoas.values())]
    if "matriz" in formatos or "coluna de tópico" in formatos:
        formatos.discard("seções")
    leit.formato = ", ".join(sorted(formatos)) or "não reconhecido"
    if not leit.pessoas:
        leit.avisos.append("Nenhuma pessoa encontrada. Verifique se há uma coluna 'Nome' ou listas sob títulos de tópicos.")
    if not leit.topicos:
        leit.avisos.append("Nenhum tópico encontrado (títulos de seção, coluna 'Setor' ou colunas com X).")
    return leit


def ler(caminho: str, conhecidos: list[str] | None = None) -> Leitura:
    import entradas
    entradas.verificar(caminho)
    ext = os.path.splitext(caminho)[1].lower()
    if ext == ".pdf":
        import ocr
        blocos = blocos_pdf(ocr.garantir_texto(caminho), conhecidos)   # escaneado -> OCR
        if not blocos:
            l = Leitura(caminho, [], {}, [])
            l.avisos.append("O PDF não tem texto selecionável (parece escaneado).")
            return l
    elif ext in (".xlsx", ".xlsm", ".csv"):
        blocos = blocos_planilha(caminho)
    elif ext == ".docx":
        blocos = blocos_docx(caminho)
    else:
        raise ValueError(f"Formato não suportado: {ext}")
    return interpretar(caminho, blocos, conhecidos)


# ------------------------------------------------------------------ conferência

ST_OK, ST_AJUSTAR, ST_SEM_INFO, ST_FORA = "OK", "Ajustar", "Não está no PDF2", "Não está no modelo"


@dataclass
class LinhaPessoa:
    nome: str
    status: str
    no_modelo: list[str]
    no_doc: list[str]
    faltava: list[str]
    sobrava: list[str]
    pessoa_doc: Pessoa | None
    pessoa_modelo: Pessoa | None


@dataclass
class ConferenciaAlocacao:
    modelo: Leitura
    doc: Leitura
    linhas: list[LinhaPessoa]
    rotulos: list[str]

    def contagem(self) -> dict:
        c = {ST_OK: 0, ST_AJUSTAR: 0, ST_SEM_INFO: 0, ST_FORA: 0}
        for l in self.linhas:
            c[l.status] += 1
        return c

    def pessoas_do_topico(self, topico: str) -> list[LinhaPessoa]:
        return [l for l in self.linhas if topico in l.no_modelo]

    def info(self, l: LinhaPessoa) -> dict:
        """Informações da pessoa: PDF2 primeiro, completando com o modelo."""
        d = {}
        for r in self.rotulos:
            v = (l.pessoa_doc.campos.get(r) if l.pessoa_doc else "") or \
                (l.pessoa_modelo.campos.get(r) if l.pessoa_modelo else "") or ""
            d[r] = v
        return d


def _mapear_topico(t: str, modelo: list[str]) -> str:
    return next((m for m in modelo if mesmo_topico(m, t)), t)


def conferir(caminho_modelo: str, caminho_doc: str) -> ConferenciaAlocacao:
    modelo = ler(caminho_modelo)
    doc = ler(caminho_doc, modelo.topicos)
    linhas: list[LinhaPessoa] = []
    usados: set[int] = set()
    docs = list(doc.pessoas.values())
    for pm in modelo.pessoas.values():
        pd = next((p for i, p in enumerate(docs) if i not in usados and mesmo_nome(pm.nome, p.nome)), None)
        if pd is not None:
            usados.add(docs.index(pd))
        no_doc = [_mapear_topico(t, modelo.topicos) for t in (pd.topicos if pd else [])]
        faltava = [t for t in pm.topicos if t not in no_doc]
        sobrava = [t for t in no_doc if t not in pm.topicos]
        st = ST_SEM_INFO if pd is None else (ST_AJUSTAR if faltava or sobrava else ST_OK)
        linhas.append(LinhaPessoa(pd.nome if pd else pm.nome, st, list(pm.topicos), no_doc, faltava, sobrava, pd, pm))
    for i, pd in enumerate(docs):
        if i not in usados:
            linhas.append(LinhaPessoa(pd.nome, ST_FORA, [], [_mapear_topico(t, modelo.topicos) for t in pd.topicos],
                                      [], [], pd, None))
    rotulos = list(doc.rotulos)
    for r in modelo.rotulos:
        if r not in rotulos and r != "Informações":
            rotulos.append(r)
    # Não repetir colunas que só têm marcas/tópicos
    rotulos = [r for r in rotulos if not any(mesmo_topico(r, t) for t in modelo.topicos)]
    return ConferenciaAlocacao(modelo, doc, linhas, rotulos)
