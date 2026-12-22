"""Extrai itens de pedidos / notas / tabelas de preço de PDF, Excel ou CSV, em layouts variados.

Estratégias para PDF (usa a que encontrar mais itens):
  1. Tabelas com linhas (pymupdf find_tables) + cabeçalho reconhecido.
  2. Colunas ancoradas no cabeçalho (tabelas sem bordas, estilo nota fiscal).
  3. Linha a linha (sem cabeçalho): "CÓDIGO descrição ... qtd unit total".
"""
from __future__ import annotations

import csv
import os
import re
import unicodedata
from dataclasses import dataclass, field

import pymupdf

CAMPOS = ("codigo", "descricao", "marca", "modelo", "unidade", "qtd", "unit", "total")
NOMES_CAMPOS = {
    "codigo": "Código", "descricao": "Descrição", "marca": "Marca", "modelo": "Modelo",
    "unidade": "Unidade", "qtd": "Quantidade", "unit": "Valor unitário", "total": "Valor total",
}
NUMERICOS = ("qtd", "unit", "total")


@dataclass
class Item:
    codigo: str = ""
    descricao: str = ""
    marca: str = ""
    modelo: str = ""
    unidade: str = ""
    qtd: float | None = None
    unit: float | None = None
    total: float | None = None
    texto: dict = field(default_factory=dict)   # campo -> texto original (para manter o formato ao corrigir)
    origem: dict = field(default_factory=dict)  # campo -> ("pdf", pagina, Rect) | ("xlsx", aba, linha, coluna) | ("csv", linha, coluna)
    pagina: int = 0                              # 1-based (PDF) ou linha (planilha)
    total_calculado: bool = False                # total veio de qtd x unit (célula com fórmula sem valor salvo)


@dataclass
class Documento:
    caminho: str
    tipo: str                       # "pdf" | "xlsx" | "csv"
    itens: list[Item]
    metodo: str = ""
    colunas: dict = field(default_factory=dict)       # campo -> nome do cabeçalho original
    cabecalhos: list[str] = field(default_factory=list)
    total_informado: float | None = None
    total_texto: str | None = None
    total_origem: tuple | None = None
    avisos: list[str] = field(default_factory=list)
    caminho_original: str | None = None    # quando o arquivo foi convertido (ex.: Word lido como PDF)

    @property
    def nome(self) -> str:
        return os.path.basename(self.caminho_original or self.caminho)

    @property
    def soma_itens(self) -> float:
        return round(sum((i.total if i.total is not None else (i.qtd or 0) * (i.unit or 0)) for i in self.itens), 2)


# ------------------------------------------------------------------ texto / números

def normalizar(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode()
    txt = re.sub(r"[^a-z0-9]+", " ", txt.lower())
    return " ".join(txt.split())


_RE_NUM = re.compile(r"^-?(?:R\$)?\s*-?\d[\d.,]*$")


def para_numero(valor) -> float | None:
    """Converte '1.234,56', 'R$ 12,50', '10', 12.5 em float (padrão brasileiro). None se não for número."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    t = str(valor).strip().replace("R$", "").replace(" ", "").replace(" ", "")
    negativo = t.startswith("-") or (t.startswith("(") and t.endswith(")"))
    t = t.strip("-()")
    if not t or not re.fullmatch(r"\d[\d.,]*", t):
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t):
        t = t.replace(".", "")
    elif t.count(".") > 1:
        return None
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if negativo else v


def parece_numero(txt: str) -> bool:
    return para_numero(txt) is not None


def formatar_como(valor: float, modelo: str | None, campo: str = "unit") -> str:
    """Escreve o valor no mesmo estilo do texto original (R$, casas decimais, milhar)."""
    modelo = (modelo or "").strip()
    casas = 2 if campo in ("unit", "total") else 0
    m = re.search(r"[,](\d+)\s*$", modelo)
    if m:
        casas = len(m.group(1))
    elif campo == "qtd" and abs(valor - round(valor)) > 1e-9:
        casas = 3
    txt = f"{abs(valor):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if modelo and "." not in modelo.split(",")[0] and campo == "qtd":
        txt = txt.replace(".", "")
    if valor < 0:
        txt = "-" + txt
    if modelo.upper().startswith("R$"):
        txt = ("R$ " if "R$ " in modelo else "R$") + txt
    return txt


# ------------------------------------------------------------------ cabeçalhos

def classificar_cabecalho(txt: str) -> str | None:
    h = normalizar(txt)
    if not h:
        return None
    import modelos   # colunas ensinadas para o fornecedor deste documento
    proprio = modelos.campo_personalizado(h)
    if proprio:
        return None if proprio == "ignorar" else proprio
    pal = h.split()
    if any(p in ("cod", "codigo", "sku", "ref", "referencia", "ean", "gtin", "pn", "partnumber") for p in pal) \
            or h.startswith("cod") or "part number" in h:
        return "codigo"
    if "total" in pal or h.startswith("total") or h.startswith("subtotal") or "vl total" in h or "vlr total" in h:
        return "total"
    if any(p.startswith("unit") for p in pal) or pal[0] in ("preco", "precos") or "preco" in pal \
            or h in ("vl un", "vlr un", "v un", "valor un", "pr unit"):
        return "unit"
    if pal[0].startswith("qt") or pal[0].startswith("quant"):
        return "qtd"
    if pal[0] in ("un", "und", "unid", "unidade", "um", "u") or h == "u m" or h == "medida":
        return "unidade"
    if "marca" in pal or pal[0].startswith("fabric"):
        return "marca"
    if "modelo" in pal:
        return "modelo"
    if pal[0].startswith("descr") or pal[0] in ("produto", "produtos", "mercadoria", "nome", "especificacao",
                                                  "material", "servico", "artigo") or "descricao" in pal:
        return "descricao"
    if pal[0] in ("valor", "vl", "vlr"):
        return "valor"   # ambíguo: resolvido depois (unitário ou total)
    return None


def mapear_colunas(cabecalhos: list[str]) -> dict[str, int]:
    """campo -> índice da coluna. Resolve 'valor' ambíguo."""
    mapa: dict[str, int] = {}
    ambiguos: list[int] = []
    for i, c in enumerate(cabecalhos):
        campo = classificar_cabecalho(c or "")
        if campo == "valor":
            ambiguos.append(i)
        elif campo and campo not in mapa:
            mapa[campo] = i
    for i in ambiguos:
        if "unit" not in mapa and ("total" in mapa or len(ambiguos) > 1):
            mapa["unit"] = i
        elif "total" not in mapa:
            mapa["total"] = i
    return mapa


def mapa_valido(mapa: dict) -> bool:
    return ("codigo" in mapa or "descricao" in mapa) and any(c in mapa for c in NUMERICOS)


_RE_TOTAL_DOC = re.compile(
    r"total\s*(?:geral|do pedido|da nota|dos produtos|da compra|a pagar|liquido|líquido|do orcamento|do orçamento)?"
    r"[^0-9]{0,25}?(R\$\s*)?(\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2})", re.IGNORECASE)


# ------------------------------------------------------------------ PDF

@dataclass
class _Palavra:
    x0: float
    y0: float
    x1: float
    y1: float
    t: str
    pag: int

    @property
    def rect(self):
        return pymupdf.Rect(self.x0, self.y0, self.x1, self.y1)

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2


def _linhas_visuais(doc: pymupdf.Document) -> list[list[_Palavra]]:
    linhas: list[list[_Palavra]] = []
    for pagina in doc:
        ws = [_Palavra(*w[:5], pagina.number) for w in pagina.get_text("words")]
        ws.sort(key=lambda w: ((w.y0 + w.y1) / 2, w.x0))
        atual: list[_Palavra] = []
        for w in ws:
            meio = (w.y0 + w.y1) / 2
            if atual:
                m_ant = sum((a.y0 + a.y1) / 2 for a in atual) / len(atual)
                if abs(meio - m_ant) < (w.y1 - w.y0) * 0.5:
                    atual.append(w)
                    continue
                linhas.append(sorted(atual, key=lambda a: a.x0))
            atual = [w]
        if atual:
            linhas.append(sorted(atual, key=lambda a: a.x0))
    return linhas


def _frases(linha: list[_Palavra]) -> list[list[_Palavra]]:
    """Agrupa palavras próximas (ex.: 'VALOR UNIT.') em frases."""
    grupos: list[list[_Palavra]] = []
    for w in linha:
        if grupos and w.x0 - grupos[-1][-1].x1 < (w.y1 - w.y0) * 0.55:
            grupos[-1].append(w)
        else:
            grupos.append([w])
    # Separa cabeçalhos colados, ex.: "QUANT. VALOR UNIT." -> "QUANT." + "VALOR UNIT."
    prefixos_ok = {"qtd", "unidade", "codigo", "marca", "modelo", "descricao"}
    sufixos_ok = {"qtd", "unit", "total", "valor", "unidade", "marca", "modelo"}
    resultado: list[list[_Palavra]] = []
    fila = list(grupos)
    while fila:
        g = fila.pop(0)
        for k in range(1, len(g)):
            pre = classificar_cabecalho(" ".join(p.t for p in g[:k]))
            suf = classificar_cabecalho(" ".join(p.t for p in g[k:]))
            if pre in prefixos_ok and suf in sufixos_ok and pre != suf:
                resultado.append(g[:k])
                fila.insert(0, g[k:])
                break
        else:
            resultado.append(g)
    return resultado


def _definir_campo(item: Item, campo: str, palavras: list[_Palavra]) -> None:
    if not palavras:
        return
    txt = " ".join(p.t for p in palavras).strip()
    if not txt:
        return
    r = palavras[0].rect
    for p in palavras[1:]:
        r.include_rect(p.rect)
    if campo in NUMERICOS:
        # pega o último token numérico (ignora 'R$', 'un' etc.)
        nums = [p for p in palavras if parece_numero(p.t)]
        if not nums:
            return
        p = nums[-1]
        prefixo = "R$ " if any(q.t.upper() == "R$" for q in palavras) else ""
        setattr(item, campo, para_numero(p.t))
        item.texto[campo] = prefixo + p.t
        item.origem[campo] = ("pdf", p.pag, p.rect)
    else:
        setattr(item, campo, txt)
        item.texto[campo] = txt
        item.origem[campo] = ("pdf", palavras[0].pag, r)


def _item_util(it: Item) -> bool:
    tem_id = bool(it.codigo.strip()) or bool(it.descricao.strip())
    tem_num = any(getattr(it, c) is not None for c in NUMERICOS)
    linha = normalizar(f"{it.codigo} {it.descricao}")
    if linha.startswith("total") or linha.startswith("subtotal"):
        return False
    return tem_id and tem_num


def _extrair_tabelas(doc: pymupdf.Document) -> tuple[list[Item], dict, list[str]]:
    itens: list[Item] = []
    mapa_ant, ncols_ant, cab_ant = None, None, []
    colunas: dict = {}
    for pagina in doc:
        try:
            tabelas = pagina.find_tables().tables
        except Exception:  # noqa: BLE001
            continue
        if not tabelas:
            continue
        palavras = [_Palavra(*w[:5], pagina.number) for w in pagina.get_text("words")]
        for tab in tabelas:
            linhas = tab.extract()
            if not linhas:
                continue
            ini, mapa = None, None
            for k in range(min(3, len(linhas))):
                m = mapear_colunas([(c or "").replace("\n", " ") for c in linhas[k]])
                if mapa_valido(m):
                    ini, mapa = k + 1, m
                    cab_ant = [(c or "").replace("\n", " ") for c in linhas[k]]
                    break
            if mapa is None and mapa_ant and tab.col_count == ncols_ant:
                ini, mapa = 0, mapa_ant     # continuação da tabela na página seguinte
            if mapa is None:
                continue
            mapa_ant, ncols_ant = mapa, tab.col_count
            colunas = {c: cab_ant[i] for c, i in mapa.items() if i < len(cab_ant)}
            for r_idx in range(ini, len(linhas)):
                celulas = tab.rows[r_idx].cells
                it = Item(pagina=pagina.number + 1)
                for campo, ci in mapa.items():
                    if ci >= len(celulas) or celulas[ci] is None:
                        continue
                    rc = pymupdf.Rect(celulas[ci])
                    dentro = [p for p in palavras if rc.contains(pymupdf.Point(p.cx, (p.y0 + p.y1) / 2))]
                    dentro.sort(key=lambda p: (round(p.y0), p.x0))
                    _definir_campo(it, campo, dentro)
                if _item_util(it):
                    itens.append(it)
    return itens, colunas, cab_ant


def _extrair_por_cabecalho(linhas: list[list[_Palavra]]) -> tuple[list[Item], dict, list[str]]:
    itens: list[Item] = []
    layout = None        # lista de (campo, x_ini, x_fim)
    colunas: dict = {}
    cabecalhos: list[str] = []
    pag_layout = -1
    for linha in linhas:
        frases = _frases(linha)
        nomes = [" ".join(p.t for p in f) for f in frases]
        mapa = mapear_colunas(nomes)
        if len(mapa) >= 3 and mapa_valido(mapa) and not any(parece_numero(n) for n in nomes):
            # Novo cabeçalho: limites das colunas = pontos médios entre as frases do cabeçalho
            pos = sorted(((min(p.x0 for p in frases[i]), max(p.x1 for p in frases[i]), campo)
                          for campo, i in mapa.items()), key=lambda t: t[0])
            todas = sorted((min(p.x0 for p in f), max(p.x1 for p in f)) for f in frases)
            layout = []
            for x0, x1, campo in pos:
                esq = max([b for a, b in todas if b <= x0], default=-1e9)
                dir_ = min([a for a, b in todas if a >= x1], default=1e9)
                layout.append((campo, (esq + x0) / 2 if esq > -1e9 else -1e9,
                               (x1 + dir_) / 2 if dir_ < 1e9 else 1e9))
            colunas = {campo: nomes[i] for campo, i in mapa.items()}
            cabecalhos = nomes
            pag_layout = linha[0].pag
            continue
        if layout is None:
            continue
        por_campo: dict[str, list[_Palavra]] = {}
        for p in linha:
            for campo, a, b in layout:
                if a <= p.cx < b:
                    por_campo.setdefault(campo, []).append(p)
                    break
        it = Item(pagina=linha[0].pag + 1)
        for campo, ps in por_campo.items():
            _definir_campo(it, campo, ps)
        if _item_util(it):
            itens.append(it)
        elif itens and set(por_campo) == {"descricao"} and linha[0].pag == itens[-1].pagina - 1 \
                and not _RE_TOTAL_DOC.search(" ".join(p.t for p in linha)):
            itens[-1].descricao += " " + " ".join(p.t for p in por_campo["descricao"])  # descrição em 2 linhas
        _ = pag_layout
    return itens, colunas, cabecalhos


_RE_COD = re.compile(r"^(?=.*\d)[A-Za-z0-9][A-Za-z0-9.\-/_]{2,}$")
_UNIDADES = {"un", "und", "unid", "pc", "pç", "pcs", "cx", "kg", "g", "m", "m2", "m²", "l", "lt", "par", "jg", "rl", "fd", "x"}


def _extrair_linha_a_linha(linhas: list[list[_Palavra]]) -> list[Item]:
    itens: list[Item] = []
    for linha in linhas:
        ws = [p for p in linha if p.t not in ("-", "–", "=", "|")]
        if len(ws) < 3 or not _RE_COD.match(ws[0].t) or parece_numero(ws[0].t) and len(ws[0].t) < 3:
            continue
        nums = [p for p in ws[1:] if parece_numero(p.t)]
        if len(nums) < 2:
            continue
        # números do fim da linha (após a descrição)
        idx_primeiro = ws.index(nums[-min(3, len(nums))])
        desc = [p for p in ws[1:idx_primeiro] if p.t.upper() != "R$"]
        if not desc:
            continue
        cauda = nums[-3:]
        it = Item(pagina=ws[0].pag + 1)
        _definir_campo(it, "codigo", [ws[0]])
        _definir_campo(it, "descricao", desc)
        if len(cauda) == 3:
            for campo, p in zip(("qtd", "unit", "total"), cauda):
                _definir_campo(it, campo, [p])
        else:
            for campo, p in zip(("qtd", "unit"), cauda):
                _definir_campo(it, campo, [p])
        un = [p for p in ws if p.t.lower().strip(".") in _UNIDADES and p.t.lower() != "x"]
        if un:
            it.unidade = un[0].t
        itens.append(it)
    return itens


def _total_documento(linhas: list[list[_Palavra]]):
    """Retorna (valor, texto, origem) do total geral do documento, ou (None, None, None)."""
    achado = (None, None, None)
    for linha in linhas:
        txt = " ".join(p.t for p in linha)
        m = None
        for m in _RE_TOTAL_DOC.finditer(txt):
            pass
        if m and "unit" not in txt.lower():
            palavra = next((p for p in reversed(linha) if p.t == m.group(2)), None)
            prefixo = "R$ " if m.group(1) else ""
            origem = ("pdf", palavra.pag, palavra.rect) if palavra else None
            achado = (para_numero(m.group(2)), prefixo + m.group(2), origem)
    return achado


def _qualidade(itens: list[Item]) -> float:
    """Pontua uma leitura: campos numéricos lidos + contas que fecham (qtd x unit = total)."""
    pontos = 0.0
    for it in itens:
        pontos += 1 + sum(getattr(it, c) is not None for c in NUMERICOS)
        if it.qtd is not None and it.unit is not None and it.total is not None:
            pontos += 2 if abs(it.qtd * it.unit - it.total) < 0.02 + abs(it.total) * 0.001 else 0.5
    return pontos


def extrair_pdf(caminho: str, metodo: str | None = None) -> Documento:
    with pymupdf.open(caminho) as doc:
        linhas = _linhas_visuais(doc)
        if not linhas:
            d = Documento(caminho, "pdf", [], "nenhum")
            d.avisos.append("O PDF não tem texto selecionável (parece escaneado/imagem).")
            return d
        candidatos = []
        if metodo in (None, "tabela"):
            i, c, h = _extrair_tabelas(doc)
            candidatos.append(("tabela", i, c, h))
        if metodo in (None, "colunas"):
            i, c, h = _extrair_por_cabecalho(linhas)
            candidatos.append(("colunas", i, c, h))
    escolhido = max(candidatos, key=lambda t: (_qualidade(t[1]), t[0] == "tabela")) if candidatos else None
    d = Documento(caminho, "pdf", [], "")
    if escolhido and escolhido[1]:
        d.metodo, d.itens, d.colunas, d.cabecalhos = escolhido
    else:
        d.itens = _extrair_linha_a_linha(linhas)
        d.metodo = "linhas"
        if d.itens:
            d.avisos.append("Cabeçalho da tabela não encontrado: itens lidos linha a linha (confira o resultado).")
            d.colunas = {"codigo": "(1ª palavra)", "descricao": "(texto)", "qtd": "(penúltimos números)",
                         "unit": "", "total": "(último número)"}
    d.total_informado, d.total_texto, d.total_origem = _total_documento(linhas)
    # frase solta lida como item (ex.: "Itens incluídos ... (1 item)"): código sem dígito e sem preço
    d.itens = [i for i in d.itens
               if any(ch.isdigit() for ch in (i.codigo or "")) or i.unit is not None or i.total is not None]
    _completar_totais(d)
    if not d.itens:
        d.avisos.append("Nenhum item encontrado. Use 'Ajustar colunas' ou envie a planilha em Excel.")
    return d


def _completar_totais(d: Documento) -> None:
    for it in d.itens:
        if it.total is None and it.qtd is not None and it.unit is not None and "total" not in d.colunas:
            pass  # documento não tem coluna total: não inventar
        elif it.total is None and it.qtd is not None and it.unit is not None:
            it.total = round(it.qtd * it.unit, 2)
            it.total_calculado = True


# ------------------------------------------------------------------ Excel / CSV

def _ler_grade_xlsx(caminho: str):
    from openpyxl import load_workbook
    wb = load_workbook(caminho, data_only=True, read_only=False)
    for ws in wb.worksheets:
        grade = [[c.value for c in linha] for linha in ws.iter_rows(max_row=min(ws.max_row, 20000))]
        yield ws.title, grade


def _ler_grade_csv(caminho: str):
    with open(caminho, "rb") as f:
        bruto = f.read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            txt = bruto.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialeto = csv.Sniffer().sniff(txt[:5000], delimiters=";,\t|")
    except csv.Error:
        dialeto = csv.excel
        dialeto.delimiter = ";"
    yield "", list(csv.reader(txt.splitlines(), dialeto))


def extrair_planilha(caminho: str, mapa_forcado: dict | None = None) -> Documento:
    low = caminho.lower()
    tipo = "csv" if low.endswith((".csv", ".txt")) else ("docx" if low.endswith(".docx") else "xlsx")
    if tipo == "docx":
        import entradas
        grades = entradas.grades_docx(caminho)
    else:
        grades = _ler_grade_csv(caminho) if tipo == "csv" else _ler_grade_xlsx(caminho)
    melhor: Documento | None = None
    for n_aba, (aba, grade) in enumerate(grades):
        cab_idx, mapa = None, None
        for r in range(min(30, len(grade))):
            cabs = ["" if v is None else str(v) for v in grade[r]]
            m = mapa_forcado if (mapa_forcado and r == mapa_forcado.get("_linha")) else mapear_colunas(cabs)
            if mapa_valido(m):
                cab_idx, mapa = r, {k: v for k, v in m.items() if not k.startswith("_")}
                break
        if mapa is None:
            continue
        cabs = ["" if v is None else str(v) for v in grade[cab_idx]]
        d = Documento(caminho, tipo, [], "planilha", {c: cabs[i] for c, i in mapa.items()}, cabs)
        vazias = 0
        for r in range(cab_idx + 1, len(grade)):
            linha = grade[r]
            if not any(v not in (None, "") for v in linha):
                vazias += 1
                if vazias >= 5:
                    break
                continue
            vazias = 0
            it = Item(pagina=r + 1)
            for campo, ci in mapa.items():
                v = linha[ci] if ci < len(linha) else None
                if v in (None, ""):
                    continue
                orig = {"csv": ("csv", r, ci), "docx": ("docx", n_aba, r, ci)}.get(tipo, ("xlsx", aba, r + 1, ci + 1))
                if campo in NUMERICOS:
                    n = para_numero(v)
                    if n is None:
                        continue
                    setattr(it, campo, n)
                else:
                    if isinstance(v, float) and v.is_integer():
                        v = int(v)
                    setattr(it, campo, str(v).strip())
                it.texto[campo] = str(v)
                it.origem[campo] = orig
            if _item_util(it):
                d.itens.append(it)
            elif normalizar(" ".join(str(v) for v in linha if v is not None)).startswith("total"):
                nums = [para_numero(v) for v in linha if para_numero(v) is not None]
                if nums:
                    d.total_informado = nums[-1]
        if melhor is None or len(d.itens) > len(melhor.itens):
            melhor = d
    if melhor is None:
        melhor = Documento(caminho, tipo, [], "planilha")
        melhor.avisos.append("Não encontrei uma linha de cabeçalho (Código, Descrição, Qtd, Valor…).")
    if any(it.total is None for it in melhor.itens) and "total" in melhor.colunas:
        melhor.avisos.append("Algumas células de total são fórmulas sem valor salvo: total recalculado (qtd x unit).")
    _completar_totais(melhor)
    return melhor


def _total_docx(d: Documento) -> None:
    """Procura 'Total do pedido: R$ ...' nos parágrafos do Word (fora das tabelas)."""
    from docx import Document as _Docx
    for i, p in enumerate(_Docx(d.caminho).paragraphs):
        m = None
        for m in _RE_TOTAL_DOC.finditer(p.text):
            pass
        if m and "unit" not in p.text.lower():
            d.total_informado = para_numero(m.group(2))
            d.total_texto = ("R$ " if m.group(1) else "") + m.group(2)
            d.total_origem = ("docxp", i, m.group(2))


def extrair(caminho: str, modelo=None) -> Documento:
    """Lê os itens do arquivo. Se houver um modelo de fornecedor que reconheça o documento, usa os
    nomes de colunas ensinados nele (modelo=False desliga; modelo=Modelo força um)."""
    import modelos
    if modelo is None:
        modelo = modelos.para_arquivo(caminho)
    with modelos.usar(modelo or None):
        d = _extrair(caminho)
    if modelo:
        d.avisos.append(f"Modelo de colunas do fornecedor “{modelo.nome}” aplicado.")
    return d


def _extrair(caminho: str) -> Documento:
    import entradas
    entradas.verificar(caminho)
    ext = os.path.splitext(caminho)[1].lower()
    if ext == ".pdf":
        import ocr
        lido = ocr.garantir_texto(caminho)    # PDF escaneado -> cópia com OCR
        if lido == caminho:
            return extrair_pdf(caminho)
        doc = extrair_pdf(lido)
        doc.caminho_original = caminho
        doc.avisos.append("PDF escaneado: o texto foi lido por OCR. Confira os valores com atenção.")
        return doc
    if ext == ".xml":
        import nfe
        return nfe.extrair(caminho)
    if ext == ".docx":
        d = extrair_planilha(caminho)
        if d.itens:
            if d.total_informado is None:
                _total_docx(d)
            d.avisos = [a for a in d.avisos if "cabeçalho" not in a]
            return d
        # Sem tabela reconhecível: lê o texto do Word como se fosse um PDF
        d = extrair_pdf(entradas.como_pdf(caminho))
        d.caminho_original = caminho
        d.avisos.append("O Word não tem tabela de itens: lido como texto. O corrigido sairá em PDF.")
        return d
    return extrair_planilha(caminho)
