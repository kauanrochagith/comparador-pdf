"""Modelo da planilha (abas, células, formatos, gráficos), cálculo das fórmulas e leitura/gravação
em Excel (.xlsx), CSV, PDF e ODS (LibreOffice, se instalado)."""
from __future__ import annotations

import csv
import datetime as dt
import io
import os
import re
import tempfile

import formulas as F

LARGURA_PADRAO = 100
MAX_LINHAS = 100000
MAX_COLUNAS = 702          # até ZZ


class Aba:
    def __init__(self, nome: str):
        self.nome = nome
        self.cel: dict[tuple[int, int], str] = {}          # (linha, coluna) -> entrada digitada
        self.fmt: dict[tuple[int, int], dict] = {}         # (linha, coluna) -> formato
        self.larg: dict[int, int] = {}
        self.congelar = False
        self.graficos: list[dict] = []

    def usado(self) -> tuple[int, int]:
        chaves = list(self.cel) + list(self.fmt)
        if not chaves:
            return 0, 0
        return max(l for l, _ in chaves), max(c for _, c in chaves)


class Pasta:
    def __init__(self, abas: list[Aba] | None = None):
        self.abas = abas or [Aba("Planilha1")]
        self._cache: dict = {}
        self._calculando: set = set()

    # ------------------------------------------------------------------ acesso
    def aba(self, nome: str | None) -> Aba:
        if nome is None:
            return self.abas[0]
        for a in self.abas:
            if a.nome.lower() == nome.lower():
                return a
        raise KeyError(nome)

    def nova_aba(self, nome: str | None = None) -> Aba:
        n = len(self.abas) + 1
        nome = nome or f"Planilha{n}"
        while any(a.nome.lower() == nome.lower() for a in self.abas):
            n += 1
            nome = f"Planilha{n}"
        a = Aba(nome)
        self.abas.append(a)
        return a

    def invalidar(self) -> None:
        self._cache.clear()

    def definir(self, aba: Aba, l: int, c: int, entrada: str | None, auto_formato: bool = True) -> None:
        if entrada is None or entrada == "":
            aba.cel.pop((l, c), None)
        else:
            aba.cel[(l, c)] = entrada
            if auto_formato and not entrada.startswith(("=", "'")) and not aba.fmt.get((l, c), {}).get("num"):
                s = entrada.strip()
                v = interpretar(s)
                novo = None
                if isinstance(v, float) and s.endswith("%"):
                    novo = {"num": "pct", "casas": max(len(s.rstrip("%").split(",")[1]) - 0, 0) if "," in s else 0}
                elif isinstance(v, float) and s.upper().startswith("R$"):
                    novo = {"num": "moeda", "casas": 2}
                elif isinstance(v, dt.date):
                    novo = {"num": "data", "casas": 0}
                if novo:                       # como o Excel: "12,5%" já vira porcentagem
                    aba.fmt[(l, c)] = dict(aba.fmt.get((l, c), {}), **novo)
        self.invalidar()

    # ------------------------------------------------------------------ cálculo
    def valor(self, aba: Aba, l: int, c: int):
        chave = (aba.nome, l, c)
        if chave in self._cache:
            return self._cache[chave]
        entrada = aba.cel.get((l, c))
        if entrada is None:
            return None
        if chave in self._calculando:
            return F.Erro("#CIRC!")
        if entrada.startswith("=") and len(entrada) > 1:
            self._calculando.add(chave)
            try:
                v = F.avaliar(entrada[1:], lambda r: self._ref(aba, r), lambda a, b: self._intervalo(aba, a, b))
            finally:
                self._calculando.discard(chave)
            if isinstance(v, F.Intervalo):
                v = v.linhas[0][0] if v.linhas and v.linhas[0] else None
        else:
            v = interpretar(entrada, aba.fmt.get((l, c), {}).get("num"))
        self._cache[chave] = v
        return v

    def _aba_de(self, aba: Aba, ref: str) -> Aba:
        nome, _, _ = F.parse_ref(ref)
        if nome is None:
            return aba
        try:
            return self.aba(nome)
        except KeyError:
            raise F.ErroFormula("#REF!", f"A aba «{nome}» não existe") from None

    def _ref(self, aba: Aba, ref: str):
        alvo = self._aba_de(aba, ref)
        _, l, c = F.parse_ref(ref)
        v = self.valor(alvo, l, c)
        return v

    def _intervalo(self, aba: Aba, a: str, b: str) -> F.Intervalo:
        alvo = self._aba_de(aba, a)
        _, l1, c1 = F.parse_ref(a)
        _, l2, c2 = F.parse_ref(b)
        l1, l2 = sorted((l1, l2))
        c1, c2 = sorted((c1, c2))
        ul, uc = alvo.usado()
        l2, c2 = min(l2, max(ul, l1)), min(c2, max(uc, c1))     # não percorre milhares de células vazias
        if (l2 - l1 + 1) * (c2 - c1 + 1) > 2_000_000:
            raise F.ErroFormula("#NÚM!", "Intervalo grande demais")
        return F.Intervalo([[self.valor(alvo, l, c) for c in range(c1, c2 + 1)] for l in range(l1, l2 + 1)])

    def texto(self, aba: Aba, l: int, c: int) -> str:
        return exibir(self.valor(aba, l, c), aba.fmt.get((l, c)))

    # ------------------------------------------------------------------ inserir/excluir linhas e colunas
    def inserir(self, aba: Aba, eixo: str, indice: int, qtd: int = 1) -> None:
        self._deslocar(aba, eixo, indice, qtd)

    def excluir(self, aba: Aba, eixo: str, indice: int, qtd: int = 1) -> None:
        self._deslocar(aba, eixo, indice, -qtd)

    def _deslocar(self, aba: Aba, eixo: str, indice: int, delta: int) -> None:
        def nova_pos(l, c):
            p = l if eixo == "linha" else c
            if delta < 0 and indice <= p < indice - delta:
                return None
            if p >= indice:
                p += delta
            return (p, c) if eixo == "linha" else (l, p)
        for dic in (aba.cel, aba.fmt):
            novo = {}
            for (l, c), v in dic.items():
                np_ = nova_pos(l, c)
                if np_:
                    novo[np_] = v
            dic.clear()
            dic.update(novo)
        if eixo == "coluna":
            larg = {}
            for c, w in aba.larg.items():
                np_ = nova_pos(1, c)
                if np_:
                    larg[np_[1]] = w
            aba.larg = larg
        for outra in self.abas:
            for k, e in list(outra.cel.items()):
                if e.startswith("="):
                    outra.cel[k] = "=" + ajustar_refs(e[1:], outra is aba, aba.nome, eixo, indice, delta)
        self.invalidar()


# ====================================================================== valores e formatos
_NUM_BR = re.compile(r"^[-+]?(R\$\s*)?\d{1,3}(\.\d{3})*(,\d+)?%?$|^[-+]?(R\$\s*)?\d+(,\d+)?%?$")
_NUM_PONTO = re.compile(r"^[-+]?\d+\.\d+$")


def interpretar(entrada: str, formato: str | None = None):
    """Texto digitado -> valor (número, data, booleano ou texto), como o Excel em português."""
    s = entrada.strip()
    if formato == "texto" or entrada.startswith("'"):
        return entrada[1:] if entrada.startswith("'") else entrada
    if not s:
        return None
    if _NUM_BR.match(s.replace(" ", "")) or _NUM_PONTO.match(s):
        try:
            return F.numero(s)
        except F.ErroFormula:
            pass
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", s)
    if m:
        d, mes, a = (int(x) for x in m.groups())
        if a < 100:
            a += 2000
        try:
            return dt.date(a, mes, d)
        except ValueError:
            return entrada
    u = F.sem_acento(s).upper()
    if u in ("VERDADEIRO", "FALSO"):
        return u == "VERDADEIRO"
    return entrada


def exibir(v, fmt: dict | None = None) -> str:
    fmt = fmt or {}
    num = fmt.get("num", "geral")
    casas = fmt.get("casas", 2)
    if v is None:
        return ""
    if isinstance(v, F.Erro):
        return v.codigo
    if isinstance(v, bool):
        return "VERDADEIRO" if v else "FALSO"
    if isinstance(v, dt.datetime):
        return v.strftime("%d/%m/%Y %H:%M")
    if isinstance(v, dt.date):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, (int, float)):
        v = float(v)
        if num == "moeda":
            return ("-" if v < 0 else "") + "R$ " + F.formatar_numero(abs(v), casas)
        if num == "pct":
            return F.formatar_numero(v * 100, casas) + "%"
        if num == "numero":
            return F.formatar_numero(v, casas)
        if num == "data":
            try:
                return (dt.date(1899, 12, 30) + dt.timedelta(days=int(v))).strftime("%d/%m/%Y")
            except OverflowError:
                return "#####"
        if abs(v) >= 1e12 or (v and abs(v) < 1e-6):
            return f"{v:.4E}".replace(".", ",")
        return F.formatar_numero(round(v, 10), None)
    return str(v)


def numero_para_entrada(v: float) -> str:
    return F.formatar_numero(v, None)


# ====================================================================== referências ao inserir/excluir
def ajustar_refs(formula: str, mesma_aba: bool, nome_aba: str, eixo: str, indice: int, delta: int) -> str:
    try:
        toks = F.tokens(formula)
    except F.ErroFormula:
        return formula
    out = []
    for tipo, val in toks:
        if tipo != "ref":
            out.append(val)
            continue
        partes = val.split(":")
        novas = []
        aba_pref = None
        for i, p in enumerate(partes):
            aba = None
            ref = p
            if "!" in p:
                aba, ref = p.rsplit("!", 1)
                aba_pref = aba
            elif i == 1:
                aba = aba_pref
            alvo_eh = (aba.strip("'").lower() == nome_aba.lower()) if aba else mesma_aba
            m = re.fullmatch(r"(\$?)([A-Za-z]{1,3})(\$?)(\d+)", ref)
            cf, letras, lf, num = m.groups()
            col, lin = F.col_numero(letras), int(num)
            if alvo_eh:
                pos = lin if eixo == "linha" else col
                if delta < 0 and indice <= pos < indice - delta:
                    if len(partes) == 1:
                        out.append("#REF!")
                        break
                    pos = indice if i == 0 else indice - 1     # intervalo encolhe
                elif pos >= indice:
                    pos += delta
                if eixo == "linha":
                    lin = max(pos, 1)
                else:
                    col = max(pos, 1)
            prefixo = (aba + "!") if "!" in p else ""
            novas.append(f"{prefixo}{cf}{F.col_letras(col)}{lf}{lin}")
        else:
            out.append(":".join(novas))
    return "".join(out)


# ====================================================================== Excel (.xlsx)
_NUM_EXCEL = {"numero": "#,##0.{c}", "moeda": '"R$" #,##0.{c}', "pct": "0.{c}%", "data": "dd/mm/yyyy", "texto": "@"}


def _formato_excel(fmt: dict) -> str | None:
    n = fmt.get("num")
    if n not in _NUM_EXCEL:
        return None
    c = int(fmt.get("casas", 2))
    padrao = _NUM_EXCEL[n]
    return padrao.replace(".{c}", ("." + "0" * c) if c else "")


def salvar_xlsx(pasta: Pasta, destino: str) -> None:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, PieChart, Reference
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = Workbook()
    wb.remove(wb.active)
    fino = Side(style="thin", color="555555")
    for aba in pasta.abas:
        ws = wb.create_sheet(aba.nome[:31])
        for (l, c), e in aba.cel.items():
            cel = ws.cell(row=l, column=c)
            if e.startswith("=") and len(e) > 1:
                try:
                    cel.value = "=" + F.para_excel(e[1:])
                except F.ErroFormula:
                    cel.value = e
            else:
                v = pasta.valor(aba, l, c)
                cel.value = v if not isinstance(v, F.Erro) else e
        for (l, c), f in aba.fmt.items():
            cel = ws.cell(row=l, column=c)
            if f.get("b") or f.get("i") or f.get("u") or f.get("cor"):
                cel.font = Font(bold=f.get("b", False), italic=f.get("i", False),
                                underline="single" if f.get("u") else None,
                                color=f["cor"].lstrip("#").upper() if f.get("cor") else None)
            if f.get("fundo"):
                cor = f["fundo"].lstrip("#").upper()
                cel.fill = PatternFill("solid", start_color=cor, end_color=cor)
            if f.get("al"):
                cel.alignment = Alignment(horizontal=f["al"])
            nf = _formato_excel(f)
            if nf:
                cel.number_format = nf
            if f.get("borda"):
                cel.border = Border(left=fino, right=fino, top=fino, bottom=fino)
        for c, w in aba.larg.items():
            ws.column_dimensions[F.col_letras(c)].width = round(w / 7.0, 1)
        if aba.congelar:
            ws.freeze_panes = "A2"
        for g in aba.graficos:
            try:
                tipo = g.get("tipo", "colunas")
                ch = {"colunas": BarChart, "barras": BarChart, "linhas": LineChart, "pizza": PieChart}[tipo]()
                if tipo == "barras":
                    ch.type = "bar"
                elif tipo == "colunas":
                    ch.type = "col"
                ch.title = g.get("titulo") or None
                l1, c1, l2, c2 = g["intervalo"]
                dados = Reference(ws, min_col=c1 + 1, min_row=l1, max_col=c2, max_row=l2)
                cats = Reference(ws, min_col=c1, min_row=l1 + 1, max_row=l2)
                ch.add_data(dados, titles_from_data=True)
                ch.set_categories(cats)
                ch.width, ch.height = 16, 8
                ws.add_chart(ch, g.get("ancora") or f"{F.col_letras(c2 + 2)}{l1}")
            except Exception:  # noqa: BLE001 — gráfico inválido não impede salvar os dados
                continue
    if not wb.sheetnames:
        wb.create_sheet("Planilha1")
    wb.save(destino)


def _num_de_excel(nf: str) -> tuple[str | None, int]:
    if not nf or nf == "General":
        return None, 2
    casas = len(nf.split(".")[1].rstrip("%").split(";")[0].split(" ")[0].replace('"', "")) if "." in nf else 0
    casas = min(casas, 10)
    if "%" in nf:
        return "pct", casas
    if "R$" in nf or "$" in nf:
        return "moeda", casas
    if "y" in nf.lower() and "d" in nf.lower():
        return "data", 0
    if nf == "@":
        return "texto", 0
    if "0" in nf:
        return "numero", casas
    return None, 2


def ler_xlsx(caminho: str) -> Pasta:
    from openpyxl import load_workbook
    wb = load_workbook(caminho, data_only=False)
    abas = []
    for ws in wb.worksheets:
        a = Aba(ws.title)
        for linha in ws.iter_rows():
            for cel in linha:
                v = cel.value
                if v is None:
                    continue
                l, c = cel.row, cel.column
                if isinstance(v, str) and v.startswith("=") and len(v) > 1:
                    try:
                        a.cel[(l, c)] = "=" + F.de_excel(v[1:])
                    except F.ErroFormula:
                        a.cel[(l, c)] = v
                elif isinstance(v, bool):
                    a.cel[(l, c)] = "VERDADEIRO" if v else "FALSO"
                elif isinstance(v, (int, float)):
                    a.cel[(l, c)] = numero_para_entrada(float(v))
                elif isinstance(v, dt.datetime):
                    a.cel[(l, c)] = v.strftime("%d/%m/%Y")
                elif isinstance(v, dt.date):
                    a.cel[(l, c)] = v.strftime("%d/%m/%Y")
                else:
                    s = str(v)
                    a.cel[(l, c)] = ("'" + s) if not isinstance(interpretar(s), str) else s
                f = {}
                if cel.font is not None:
                    if cel.font.bold:
                        f["b"] = True
                    if cel.font.italic:
                        f["i"] = True
                    if cel.font.underline:
                        f["u"] = True
                    try:
                        rgb = cel.font.color.rgb if cel.font.color is not None else None
                        if isinstance(rgb, str) and len(rgb) >= 6 and rgb[-6:].upper() != "000000":
                            f["cor"] = "#" + rgb[-6:].lower()
                    except AttributeError:
                        pass
                try:
                    if cel.fill is not None and cel.fill.fill_type == "solid":
                        rgb = cel.fill.start_color.rgb
                        if isinstance(rgb, str) and len(rgb) >= 6 and rgb[-6:].upper() not in ("FFFFFF", "000000"):
                            f["fundo"] = "#" + rgb[-6:].lower()
                except AttributeError:
                    pass
                if cel.alignment is not None and cel.alignment.horizontal in ("left", "center", "right"):
                    f["al"] = cel.alignment.horizontal
                n, casas = _num_de_excel(cel.number_format)
                if n:
                    f["num"], f["casas"] = n, casas
                if cel.border is not None and cel.border.left is not None and cel.border.left.style:
                    f["borda"] = True
                if f:
                    a.fmt[(l, c)] = f
        for letra, dim in ws.column_dimensions.items():
            if dim.width:
                try:
                    a.larg[F.col_numero(letra)] = int(dim.width * 7)
                except (ValueError, TypeError):
                    pass
        a.congelar = bool(ws.freeze_panes)
        abas.append(a)
    return Pasta(abas or [Aba("Planilha1")])


# ====================================================================== CSV
def ler_csv(caminho: str) -> Pasta:
    bruto = open(caminho, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = bruto.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    amostra = texto[:4000]
    sep = ";" if amostra.count(";") >= amostra.count(",") else ","
    if amostra.count("\t") > max(amostra.count(";"), amostra.count(",")):
        sep = "\t"
    a = Aba(os.path.splitext(os.path.basename(caminho))[0][:31] or "Planilha1")
    for l, linha in enumerate(csv.reader(io.StringIO(texto), delimiter=sep), start=1):
        for c, v in enumerate(linha, start=1):
            if v != "":
                if sep == "," and _NUM_PONTO.match(v.strip()):
                    v = v.strip().replace(".", ",")
                a.cel[(l, c)] = v
    return Pasta([a])


def salvar_csv(pasta: Pasta, aba: Aba, destino: str) -> None:
    ul, uc = aba.usado()
    with open(destino, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        for l in range(1, ul + 1):
            w.writerow([pasta.texto(aba, l, c) for c in range(1, uc + 1)])


# ====================================================================== PDF
def salvar_pdf(pasta: Pasta, destino: str, abas: list[Aba] | None = None) -> int:
    import html

    import fitz
    buf = io.BytesIO()
    escritor = fitz.DocumentWriter(buf)
    for aba in abas or pasta.abas:
        ul, uc = aba.usado()
        if not ul:
            continue
        larguras = [aba.larg.get(c, LARGURA_PADRAO) for c in range(1, uc + 1)]
        paisagem = sum(larguras) > 700
        pagina = fitz.paper_rect("a4-l" if paisagem else "a4")
        area = pagina + (36, 40, -36, -40)
        linhas = []
        for l in range(1, ul + 1):
            cels = []
            for c in range(1, uc + 1):
                f = aba.fmt.get((l, c), {})
                v = pasta.valor(aba, l, c)
                al = f.get("al") or ("right" if isinstance(v, (int, float)) and not isinstance(v, bool) else "left")
                css = [f"text-align:{al}", "padding:2px 4px", "border:0.5px solid #bbb"]
                if f.get("b"):
                    css.append("font-weight:bold")
                if f.get("i"):
                    css.append("font-style:italic")
                if f.get("cor"):
                    css.append(f"color:{f['cor']}")
                if f.get("fundo"):
                    css.append(f"background-color:{f['fundo']}")
                cels.append(f'<td style="{";".join(css)}">{html.escape(pasta.texto(aba, l, c)) or "&nbsp;"}</td>')
            linhas.append("<tr>" + "".join(cels) + "</tr>")
        titulo = f'<p style="font-family:sans-serif;font-size:11pt;font-weight:bold">{html.escape(aba.nome)}</p>'
        corpo = (f'{titulo}<table style="border-collapse:collapse;font-family:sans-serif;font-size:8pt">'
                 f'{"".join(linhas)}</table>')
        historia = fitz.Story(html=corpo)
        mais = True
        while mais:
            dev = escritor.begin_page(pagina)
            mais, _ = historia.place(area)
            historia.draw(dev)
            escritor.end_page()
    escritor.close()
    dados = buf.getvalue()
    if not dados:
        with fitz.open() as d:
            d.new_page()
            d.save(destino)
        return 1
    with fitz.open("pdf", dados) as d:
        n = d.page_count
        for i, pg in enumerate(d):
            pg.insert_text((pg.rect.width - 90, pg.rect.height - 20), f"Página {i + 1} de {n}", fontsize=8,
                           color=(0.4, 0.4, 0.4))
        d.save(destino, garbage=3, deflate=True)
    return n


def salvar(pasta: Pasta, destino: str, aba: Aba | None = None) -> None:
    ext = os.path.splitext(destino)[1].lower()
    if ext == ".xlsx":
        salvar_xlsx(pasta, destino)
    elif ext == ".csv":
        salvar_csv(pasta, aba or pasta.abas[0], destino)
    elif ext == ".pdf":
        salvar_pdf(pasta, destino)
    elif ext == ".ods":
        import documento_texto as D
        with tempfile.TemporaryDirectory() as tmp:
            t = os.path.join(tmp, "planilha.xlsx")
            salvar_xlsx(pasta, t)
            D.converter_libreoffice(t, "ods", destino)
    else:
        raise ValueError(f"Formato não suportado: {ext}")


def abrir(caminho: str) -> Pasta:
    ext = os.path.splitext(caminho)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        return ler_xlsx(caminho)
    if ext in (".csv", ".txt"):
        return ler_csv(caminho)
    if ext in (".ods", ".xls"):
        import documento_texto as D
        with tempfile.TemporaryDirectory() as tmp:
            t = os.path.join(tmp, "convertido.xlsx")
            if ext == ".xls":
                try:
                    import pythoncom
                    import win32com.client
                    pythoncom.CoInitialize()
                    xl = win32com.client.DispatchEx("Excel.Application")
                    try:
                        xl.Visible = False
                        xl.DisplayAlerts = False
                        wb = xl.Workbooks.Open(os.path.abspath(caminho), ReadOnly=True)
                        wb.SaveAs(t, FileFormat=51)
                        wb.Close(False)
                    finally:
                        xl.Quit()
                    return ler_xlsx(t)
                except Exception:  # noqa: BLE001
                    pass
            D.converter_libreoffice(caminho, "xlsx", t)
            return ler_xlsx(t)
    raise ValueError("Abra arquivos .xlsx, .csv, .xls (com Excel) ou .ods (com LibreOffice).")
