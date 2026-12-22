"""Ferramentas de dados: validar CPF/CNPJ, conferir somas, buscar em muitos arquivos,
renomear pelo conteúdo e juntar tabelas de vários arquivos num Excel."""
from __future__ import annotations

import os
import re
import shutil
import unicodedata
from dataclasses import dataclass, field

import pymupdf

VERDE = (0.13, 0.62, 0.3)
VERMELHO = (0.86, 0.15, 0.15)
AMARELO = (1, 0.85, 0.1)
EXT_DOCS = (".pdf", ".docx", ".xlsx", ".xlsm", ".csv", ".xml")


class ErroDados(ValueError):
    pass


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def _br(v: float | None) -> str:
    if v is None:
        return ""
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _qtd(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else _br(v)


def texto_pdf(caminho: str) -> str:
    """PDF com texto pesquisável do arquivo (OCR se escaneado, conversão se Word/Excel/XML)."""
    import entradas
    return entradas.como_pdf(caminho)


def arquivos_da_pasta(pasta: str, subpastas: bool = True, exts=EXT_DOCS) -> list[str]:
    out = []
    for raiz, dirs, nomes in os.walk(pasta):
        dirs.sort()
        for n in sorted(nomes):
            if n.lower().endswith(exts) and not n.startswith("~$"):
                out.append(os.path.join(raiz, n))
        if not subpastas:
            break
    return out


# ============================================================================ CPF / CNPJ

def _valor_cnpj(c: str) -> int:
    return ord(c.upper()) - 48          # dígitos 0-9 e letras (CNPJ alfanumérico, IN RFB 2.229/2024)


def cpf_valido(txt: str) -> bool:
    d = re.sub(r"\D", "", txt)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        s = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        dv = (s * 10) % 11 % 10
        if dv != int(d[n]):
            return False
    return True


def cnpj_valido(txt: str) -> bool:
    c = re.sub(r"[^0-9A-Za-z]", "", txt).upper()
    if len(c) != 14 or not c[12:].isdigit() or not re.fullmatch(r"[0-9A-Z]{12}\d\d", c) or c == c[0] * 14:
        return False
    for n in (12, 13):
        pesos = list(range(n - 7, 1, -1)) + list(range(9, 1, -1))
        s = sum(_valor_cnpj(c[i]) * pesos[i] for i in range(n))
        r = s % 11
        dv = 0 if r < 2 else 11 - r
        if dv != int(c[n]):
            return False
    return True


def formatar_cpf(d: str) -> str:
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"


def formatar_cnpj(c: str) -> str:
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


_RE_CPF = re.compile(r"(?<![\w./-])(\d{3}\.\d{3}\.\d{3}-\d{2}|\d{11})(?![\w/-])")
_RE_CNPJ = re.compile(r"(?<![\w./-])([0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}-\d{2}|\d{14})(?![\w/-])")


@dataclass
class Achado:
    arquivo: str
    pagina: int          # 1-based
    tipo: str
    texto: str
    valido: bool
    detalhe: str = ""
    rects: list = field(default_factory=list)


def _achados_documento(doc: pymupdf.Document, arquivo: str) -> list[Achado]:
    out = []
    for pg in doc:
        texto = pg.get_text()
        vistos = set()
        for tipo, rx, valida in (("CNPJ", _RE_CNPJ, cnpj_valido), ("CPF", _RE_CPF, cpf_valido)):
            for m in rx.finditer(texto):
                bruto = m.group(1)
                if bruto in vistos:
                    continue
                if tipo == "CPF" and bruto.isdigit() and not cpf_valido(bruto) and len(bruto) == 11:
                    # 11 dígitos sem máscara: só considera se parece CPF (evita telefones/códigos)
                    if not re.search(r"cpf", texto[max(0, m.start() - 40):m.start()], re.I):
                        continue
                if tipo == "CNPJ" and bruto.isdigit() and not cnpj_valido(bruto):
                    if not re.search(r"cnpj", texto[max(0, m.start() - 40):m.start()], re.I):
                        continue
                vistos.add(bruto)
                ok = valida(bruto)
                limpo = re.sub(r"[^0-9A-Za-z]", "", bruto).upper()
                fmt = formatar_cpf(limpo) if tipo == "CPF" else formatar_cnpj(limpo)
                det = "dígitos verificadores corretos" if ok else "dígitos verificadores NÃO conferem"
                out.append(Achado(arquivo, pg.number + 1, tipo, fmt, ok, det, pg.search_for(bruto)))
    return out


def validar_documentos(entrada: str, saida_pdf: str, relatorio_xlsx: bool = True) -> str:
    """Encontra todos os CPF/CNPJ do documento, confere os dígitos e marca no PDF
    (verde = válido, vermelho = inválido). Opcionalmente gera um Excel com a lista."""
    fonte = texto_pdf(entrada)
    doc = pymupdf.open(fonte)
    achados = _achados_documento(doc, os.path.basename(entrada))
    for a in achados:
        pg = doc[a.pagina - 1]
        for r in a.rects:
            an = pg.add_highlight_annot(r)
            an.set_colors(stroke=VERDE if a.valido else VERMELHO)
            an.set_info(title="GoDocs", content=f"{a.tipo} {a.texto}: {a.detalhe}")
            an.update(opacity=0.45)
    doc.save(saida_pdf, garbage=3, deflate=True)
    doc.close()
    if relatorio_xlsx:
        _xlsx_achados(achados, os.path.splitext(saida_pdf)[0] + "_lista.xlsx")
    inval = [a for a in achados if not a.valido]
    if not achados:
        return "Nenhum CPF ou CNPJ encontrado no documento."
    msg = (f"{len(achados)} documento(s) encontrado(s): {len(achados) - len(inval)} válido(s), "
           f"{len(inval)} inválido(s).")
    if inval:
        msg += "\nInválidos: " + ", ".join(f"{a.tipo} {a.texto} (pág. {a.pagina})" for a in inval[:8])
        msg += " …" if len(inval) > 8 else ""
    if relatorio_xlsx:
        msg += "\nA lista completa foi salva em Excel ao lado do PDF (_lista.xlsx)."
    return msg


def _xlsx_achados(achados: list[Achado], destino: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "CPF e CNPJ"
    ws.append(["Arquivo", "Página", "Tipo", "Número", "Situação", "Detalhe"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for a in achados:
        ws.append([a.arquivo, a.pagina, a.tipo, a.texto, "Válido" if a.valido else "INVÁLIDO", a.detalhe])
        ws.cell(ws.max_row, 5).fill = PatternFill("solid", fgColor="D6F5DC" if a.valido else "FAD4D4")
    for col, w in zip("ABCDEF", (36, 8, 7, 22, 11, 38)):
        ws.column_dimensions[col].width = w
    wb.save(destino)


# ============================================================================ conferir somas

@dataclass
class ProblemaSoma:
    pagina: int
    onde: str
    escrito: str
    correto: str
    rect: object = None


def conferir_somas(entrada: str, saida_pdf: str) -> str:
    """Confere as contas de qualquer documento: linha a linha (qtd × unitário = total), a soma dos itens
    contra o total informado e expressões escritas no texto (ex.: 12 x 3 = 36). Marca os erros no PDF."""
    import corretor
    import pedidos_extracao as px
    fonte = texto_pdf(entrada)
    doc = pymupdf.open(fonte)
    probs: list[ProblemaSoma] = []
    contas_ok = 0
    # 1) tabela de itens
    try:
        d = px.extrair_pdf(fonte)
    except Exception:  # noqa: BLE001
        d = None
    if d and d.itens:
        for it in d.itens:
            if it.qtd is None or it.unit is None or it.total is None:
                continue
            certo = round(it.qtd * it.unit, 2)
            o = it.origem.get("total")
            if abs(certo - it.total) > 0.02:
                probs.append(ProblemaSoma((o[1] + 1) if o else 1, f"Item {it.codigo or it.descricao[:30]}",
                                          _br(it.total), f"{_qtd(it.qtd)} × {_br(it.unit)} = {_br(certo)}",
                                          o[2] if o else None))
            else:
                contas_ok += 1
        soma = round(sum(it.total or 0 for it in d.itens), 2)
        if d.total_informado is not None:
            o = d.total_origem
            if abs(soma - d.total_informado) > 0.02:
                rect = None
                if o and o[0] == "pdf":
                    rect = o[2]
                probs.append(ProblemaSoma((o[1] + 1) if o and o[0] == "pdf" else doc.page_count,
                                          "Total do documento", _br(d.total_informado),
                                          f"soma dos {len(d.itens)} itens = {_br(soma)}", rect))
            else:
                contas_ok += 1
    # 2) expressões aritméticas no texto
    for pg in doc:
        texto = pg.get_text()
        for m in corretor._RE_CONTA.finditer(texto):
            expr, escrito = m.group(1), m.group(2)
            certo = corretor._avaliar(expr)
            if certo is None:
                continue
            try:
                val = corretor._para_numero(escrito.lstrip("-")) * (-1 if escrito.startswith("-") else 1)
            except ValueError:
                continue
            if abs(val - certo) < 1e-6:
                contas_ok += 1
                continue
            certo_txt = (str(int(certo)) if float(certo).is_integer() else _br(certo))
            rs = pg.search_for(m.group(0))
            probs.append(ProblemaSoma(pg.number + 1, "Conta no texto", m.group(0), f"{expr} = {certo_txt}",
                                      rs[0] if rs else None))
    for p in probs:
        pg = doc[p.pagina - 1]
        if p.rect is not None:
            r = pymupdf.Rect(p.rect)
            an = pg.add_highlight_annot(r)
            an.set_colors(stroke=VERMELHO)
            an.set_info(title="GoDocs", content=f"{p.onde}: está {p.escrito}; o certo é {p.correto}")
            an.update(opacity=0.45)
            nota = pg.add_text_annot(pymupdf.Point(min(r.x1 + 2, pg.rect.width - 20), r.y0),
                                     f"{p.onde}\nEstá: {p.escrito}\nCerto: {p.correto}", icon="Note")
            nota.set_colors(stroke=VERMELHO)
            nota.update()
    if probs:   # página de resumo no final (mantém a numeração das páginas originais)
        res = doc.new_page(-1)
        y = 60
        res.insert_text((50, y), "Conferência de contas", fontsize=16, fontname="hebo")
        y += 26
        res.insert_text((50, y), f"{len(probs)} erro(s) encontrado(s) • {contas_ok} conta(s) correta(s)",
                        fontsize=10, color=VERMELHO)
        y += 24
        for p in probs:
            if y > res.rect.height - 50:
                break
            res.insert_text((50, y), f"Pág. {p.pagina} — {p.onde}", fontsize=9.5, fontname="hebo")
            y += 13
            res.insert_text((64, y), f"Está: {p.escrito}    Certo: {p.correto}", fontsize=9)
            y += 18
    doc.save(saida_pdf, garbage=3, deflate=True)
    doc.close()
    if not probs:
        return (f"Todas as contas conferem ({contas_ok} verificada(s))." if contas_ok else
                "Nenhuma conta encontrada para conferir (sem tabela de itens nem expressões como 2 + 2 = 4).")
    linhas = "\n".join(f"• Pág. {p.pagina}, {p.onde}: está {p.escrito}, certo {p.correto}" for p in probs[:8])
    return (f"{len(probs)} erro(s) de conta, {contas_ok} conta(s) correta(s). Os erros estão marcados em "
            f"vermelho e listados na última página do PDF.\n{linhas}")


# ============================================================================ busca em muitos arquivos

@dataclass
class Resultado:
    arquivo: str
    pagina: int
    trecho: str


MODOS_BUSCA = {"texto": "Texto", "regex": "Expressão regular", "cpf": "Qualquer CPF", "cnpj": "Qualquer CNPJ",
               "email": "Qualquer e-mail", "valor": "Valor em R$"}


def _padrao(termo: str, modo: str, ignorar_acentos: bool) -> re.Pattern:
    if modo == "cpf":
        return re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
    if modo == "cnpj":
        return re.compile(r"\b[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}-\d{2}\b")
    if modo == "email":
        return re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
    if not termo.strip():
        raise ErroDados("Digite o que procurar.")
    if modo == "valor":
        v = termo.replace("R$", "").strip()
        return re.compile(r"(?<![\d,.])" + re.escape(v) + r"(?![\d]|,\d)")
    if modo == "regex":
        try:
            return re.compile(termo, re.I)
        except re.error as e:
            raise ErroDados(f"Expressão regular inválida: {e}") from None
    t = _sem_acento(termo) if ignorar_acentos else termo
    return re.compile(r"\s+".join(re.escape(p) for p in t.split()), re.I)


def buscar(arquivos: list[str], termo: str, modo: str = "texto", ignorar_acentos: bool = True,
           progresso=None, parar=None) -> tuple[list[Resultado], list[str]]:
    """Procura em PDFs (inclusive escaneados, via OCR), Word, Excel, CSV e XML. Retorna (resultados, erros)."""
    rx = _padrao(termo, modo, ignorar_acentos)
    res, erros = [], []
    for i, arq in enumerate(arquivos):
        if parar and parar():
            break
        if progresso:
            progresso(i, len(arquivos), arq)
        try:
            with pymupdf.open(texto_pdf(arq)) as doc:
                for pg in doc:
                    bruto = " ".join(pg.get_text().split())
                    alvo = _sem_acento(bruto) if (ignorar_acentos and modo == "texto") else bruto
                    for m in rx.finditer(alvo):
                        a, b = max(0, m.start() - 60), min(len(bruto), m.end() + 60)
                        trecho = ("…" if a else "") + bruto[a:b] + ("…" if b < len(bruto) else "")
                        res.append(Resultado(arq, pg.number + 1, trecho))
        except Exception as e:  # noqa: BLE001
            erros.append(f"{os.path.basename(arq)}: {e}")
    return res, erros


def exportar_busca(resultados: list[Resultado], termo: str, destino: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Resultados"
    ws.append([f"Busca: {termo}", f"{len(resultados)} ocorrência(s)"])
    ws.append(["Arquivo", "Página", "Trecho", "Pasta"])
    for c in ws[2]:
        c.font = Font(bold=True)
    for r in resultados:
        ws.append([os.path.basename(r.arquivo), r.pagina, r.trecho, os.path.dirname(r.arquivo)])
        ws.cell(ws.max_row, 1).hyperlink = r.arquivo
    for col, w in zip("ABCD", (36, 8, 100, 50)):
        ws.column_dimensions[col].width = w
    wb.save(destino)


# ============================================================================ renomear pelo conteúdo

TIPOS_DOC = [  # (rótulo, palavras que identificam) — a ordem importa
    ("Nota fiscal", ("nota fiscal", "nf-e", "danfe", "nfs-e")),
    ("Boleto", ("linha digitavel", "beneficiario", "boleto")),
    ("Pedido", ("pedido de compra", "pedido nº", "pedido n", "pedido")),
    ("Orçamento", ("orcamento", "proposta comercial")),
    ("Contrato", ("contrato",)),
    ("Recibo", ("recibo",)),
    ("Fatura", ("fatura", "duplicata")),
    ("Tabela de preços", ("tabela de precos", "lista de precos")),
    ("Relatório", ("relatorio",)),
]
_RE_DATA = re.compile(r"\b(\d{2})[/.-](\d{2})[/.-](\d{4})\b")
_RE_EMPRESA = re.compile(r"([A-ZÀ-Ú][\wÀ-ú&.,' -]{2,60}?\s(?:LTDA|Ltda|ME|EIRELI|Eireli|S\.?A\.?|S/A|MEI|EPP))\b")
_RE_NUMERO = re.compile(r"(?:n[º°o.]|n[uú]mero|nr\.?|#)\s*[:.]?\s*([\d][\d./-]{1,20}\d|\d)", re.I)
_PROIBIDOS = '<>:"/\\|?*'


@dataclass
class InfoDoc:
    tipo: str = ""
    numero: str = ""
    empresa: str = ""
    data: str = ""          # AAAA-MM-DD
    cnpj: str = ""
    valor: str = ""


def ler_info(caminho: str) -> InfoDoc:
    info = InfoDoc()
    if caminho.lower().endswith(".xml"):
        import nfe
        try:
            n = nfe.ler(caminho)
            return InfoDoc("Nota fiscal", n.numero, n.emitente, n.emissao, n.cnpj_emitente,
                           _br(n.total) if n.total is not None else "")
        except Exception:  # noqa: BLE001
            pass
    with pymupdf.open(texto_pdf(caminho)) as doc:
        texto = "\n".join(pg.get_text() for pg in doc.pages(0, min(2, doc.page_count)))
    plano = _sem_acento(texto).lower()
    chave_tipo = None
    for rot, chaves in TIPOS_DOC:
        chave_tipo = next((k for k in chaves if k in plano), None)
        if chave_tipo:
            info.tipo = rot
            break
    m = _RE_NUMERO.search(texto)
    if m:
        info.numero = m.group(1).strip(".-/")
    elif chave_tipo:   # número na mesma linha do tipo (ex.: "NOTA FISCAL ELETRÔNICA 000.123.456")
        lins = texto.splitlines()
        for i, linha in enumerate(lins):
            if chave_tipo in _sem_acento(linha).lower():
                linha = " ".join(lins[i:i + 2])    # OCR pode quebrar a linha logo após o título
                m = re.search(r"(?<![\d/])(\d[\d.\-/]{1,20}\d)(?![\d/])", linha)
                if m and not _RE_DATA.fullmatch(m.group(1)):
                    info.numero = m.group(1)
                    break
    m = _RE_EMPRESA.search(texto)
    if m:
        info.empresa = " ".join(m.group(1).split()).strip(" -,")
        info.empresa = re.sub(r"^.*?:\s*", "", info.empresa)
    m = _RE_DATA.search(texto)
    if m:
        info.data = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    m = _RE_CNPJ.search(texto)
    if m:
        info.cnpj = m.group(1)
    m = (re.search(r"total (?:da nota|do pedido|geral|a pagar|do or[cç]amento|do documento)[^\n\d]{0,20}"
                   r"R?\$?\s*(\d{1,3}(?:\.\d{3})*,\d{2})", texto, re.I)
         or re.search(r"total\s*:?\s*R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})", texto, re.I))
    if m:
        info.valor = m.group(1)
    return info


MODELO_PADRAO = "{tipo} {numero} - {empresa} - {data}"
CAMPOS_MODELO = ("tipo", "numero", "empresa", "data", "cnpj", "valor", "nome")


def nome_por_modelo(info: InfoDoc, modelo: str, nome_atual: str) -> str:
    vals = {k: getattr(info, k) for k in CAMPOS_MODELO if k != "nome"}
    vals["nome"] = os.path.splitext(nome_atual)[0]
    try:
        n = modelo.format(**vals)
    except (KeyError, IndexError, ValueError) as e:
        raise ErroDados(f"Modelo inválido ({e}). Use campos entre chaves: "
                        + ", ".join("{" + c + "}" for c in CAMPOS_MODELO)) from None
    n = "".join("-" if c in _PROIBIDOS else c for c in n)
    n = re.sub(r"\s*-\s*(?:-\s*)+", " - ", n)            # campos vazios: tira separadores sobrando
    n = re.sub(r"\s{2,}", " ", n).strip(" -._")
    return n[:150] or vals["nome"]


def planejar_renomeacao(arquivos: list[str], modelo: str = MODELO_PADRAO) -> list[tuple[str, str, InfoDoc]]:
    """[(caminho, novo_nome_com_extensao, info)] sem repetir nomes."""
    plano, usados = [], set()
    for arq in arquivos:
        try:
            info = ler_info(arq)
        except Exception:  # noqa: BLE001
            info = InfoDoc()
        base = nome_por_modelo(info, modelo, os.path.basename(arq))
        ext = os.path.splitext(arq)[1].lower()
        novo, k = base + ext, 2
        while novo.lower() in usados:
            novo, k = f"{base} ({k}){ext}", k + 1
        usados.add(novo.lower())
        plano.append((arq, novo, info))
    return plano


def aplicar_renomeacao(plano, pasta_saida: str | None, mover: bool = False) -> list[str]:
    """Copia (padrão) para pasta_saida com o novo nome; com mover=True renomeia no lugar."""
    feitos = []
    for arq, novo, _ in plano:
        destino_dir = os.path.dirname(arq) if mover or not pasta_saida else pasta_saida
        os.makedirs(destino_dir, exist_ok=True)
        dest = os.path.join(destino_dir, novo)
        if os.path.abspath(dest) == os.path.abspath(arq):
            continue
        base, ext = os.path.splitext(dest)
        k = 2
        while os.path.exists(dest):
            dest = f"{base} ({k}){ext}"
            k += 1
        if mover:
            os.replace(arq, dest)
        else:
            shutil.copy2(arq, dest)
        feitos.append(dest)
    return feitos


# ============================================================================ juntar tabelas

def juntar_tabelas(arquivos: list[str], saida: str) -> str:
    """Junta as tabelas de itens de vários arquivos num Excel: uma aba 'Todas' (com a coluna Arquivo)
    + uma aba por arquivo. Arquivos sem itens reconhecidos entram com as tabelas brutas."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    import ferramentas_pdf as fp
    import pedidos_extracao as px
    wb = Workbook()
    todas = wb.active
    todas.title = "Todas"
    cab = ["Arquivo"] + [px.NOMES_CAMPOS[c] for c in px.CAMPOS]
    todas.append(cab)
    azul = PatternFill("solid", fgColor="DDEBF7")
    for c in todas[1]:
        c.font, c.fill = Font(bold=True), azul
    resumo, nomes_abas = [], set()
    for arq in arquivos:
        nome = os.path.basename(arq)
        aba = re.sub(r"[\[\]:*?/\\]", "_", os.path.splitext(nome)[0])[:28] or "Arquivo"
        k = 2
        while aba.lower() in nomes_abas:
            aba = f"{aba[:25]}_{k}"
            k += 1
        nomes_abas.add(aba.lower())
        try:
            d = px.extrair(arq)
        except Exception as e:  # noqa: BLE001
            resumo.append(f"• {nome}: erro ({e})")
            continue
        ws = wb.create_sheet(aba)
        if d.itens:
            ws.append([px.NOMES_CAMPOS[c] for c in px.CAMPOS])
            for c in ws[1]:
                c.font, c.fill = Font(bold=True), azul
            for it in d.itens:
                vals = [getattr(it, c) if getattr(it, c) not in ("", None) else None for c in px.CAMPOS]
                ws.append(vals)
                todas.append([nome] + vals)
                for cel in list(ws[ws.max_row])[6:8] + list(todas[todas.max_row])[7:9]:
                    cel.number_format = "#,##0.00"
            if d.total_informado is not None:
                ws.append([])
                ws.append(["Total informado", None, None, None, None, None, None, d.total_informado])
                ws.cell(ws.max_row, 8).number_format = "#,##0.00"
                ws.cell(ws.max_row, 1).font = Font(bold=True)
            resumo.append(f"• {nome}: {len(d.itens)} item(ns)")
        else:   # sem itens: tabelas brutas
            fonte = texto_pdf(arq)
            r = 1
            with pymupdf.open(fonte) as doc:
                for pg in doc:
                    for linha in fp._linhas_em_colunas(pg):
                        for c, v in enumerate(linha, 1):
                            fp._celula(ws, r, c, v, px)
                        r += 1
            resumo.append(f"• {nome}: sem tabela de itens, texto em colunas")
        fp._ajustar_larguras(ws)
    fp._ajustar_larguras(todas)
    todas.auto_filter.ref = todas.dimensions
    todas.freeze_panes = "A2"
    wb.save(saida)
    total = todas.max_row - 1
    return f"{total} linha(s) na aba 'Todas', de {len(arquivos)} arquivo(s):\n" + "\n".join(resumo)


# ============================================================================ mapa LGPD

def _luhn(num: str) -> bool:
    s = 0
    for i, d in enumerate(reversed(num)):
        n = int(d) * (2 if i % 2 else 1)
        s += n - 9 if n > 9 else n
    return s % 10 == 0


def pis_valido(txt: str) -> bool:
    d = re.sub(r"\D", "", txt)
    if len(d) != 11 or d == d[0] * 11:
        return False
    s = sum(int(a) * b for a, b in zip(d[:10], (3, 2, 9, 8, 7, 6, 5, 4, 3, 2)))
    dv = 11 - s % 11
    return (0 if dv >= 10 else dv) == int(d[10])


def mascarar(tipo: str, v: str) -> str:
    if tipo == "E-mail":
        u, _, dom = v.partition("@")
        return (u[:2] + "***@" + dom) if dom else "***"
    if tipo == "Data de nascimento":
        return "**/**/" + v[-4:]
    dig = re.sub(r"\D", "", v)
    if len(dig) <= 4:
        return "***"
    return dig[:3] + "*" * (len(dig) - 5) + dig[-2:]


DADOS_PESSOAIS = {
    "CPF": (re.compile(r"(?<![\d./-])\d{3}\.\d{3}\.\d{3}-\d{2}(?![\d/-])|(?<=cpf)[:\s]*\d{11}\b", re.I), cpf_valido),
    "RG": (re.compile(r"(?<=\brg)[\s:nº°.]*(\d{1,2}\.?\d{3}\.?\d{3}-?[\dxX])", re.I), None),
    "E-mail": (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), None),
    "Telefone": (re.compile(r"\(?\b\d{2}\)?\s?9\d{4}-?\d{4}\b|\(\d{2}\)\s?\d{4}-\d{4}"), None),
    "Cartão de crédito": (re.compile(r"\b(?:\d{4}[ -]){3}\d{4}\b|\b\d{16}\b"), lambda v: _luhn(re.sub(r"\D", "", v))),
    "PIS/NIS": (re.compile(r"(?<=pis|nis)[\s/:nº°.]*(\d{3}\.?\d{5}\.?\d{2}-?\d)", re.I), pis_valido),
    "Data de nascimento": (re.compile(r"(?<=nascimento)[\s:emd]*(\d{2}/\d{2}/\d{4})", re.I), None),
    "Dado de saúde": (re.compile(r"\b(CID[- ]?[A-Z]\d{2}|atestado m[eé]dico|diagn[oó]stico|laudo m[eé]dico)\b", re.I), None),
}
SENSIVEIS = {"Dado de saúde", "Cartão de crédito"}


def mapa_lgpd(arquivos: list[str], destino: str, progresso=None) -> str:
    """Varre os arquivos e mostra onde há dados pessoais (com os valores MASCARADOS no relatório)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    tipos = list(DADOS_PESSOAIS)
    resumo, ocorr, erros = [], [], []
    for i, arq in enumerate(arquivos):
        if progresso:
            progresso(i, len(arquivos), arq)
        cont = dict.fromkeys(tipos, 0)
        try:
            with pymupdf.open(texto_pdf(arq)) as doc:
                for pg in doc:
                    t = pg.get_text()
                    for tipo, (rx, valida) in DADOS_PESSOAIS.items():
                        for m in rx.finditer(t):
                            v = (m.group(1) if m.groups() else m.group(0)).strip()
                            if valida and not valida(v):
                                continue
                            cont[tipo] += 1
                            if len(ocorr) < 20000:
                                ocorr.append([os.path.basename(arq), pg.number + 1, tipo,
                                              v if tipo == "Dado de saúde" else mascarar(tipo, v), os.path.dirname(arq)])
        except Exception as e:  # noqa: BLE001
            erros.append(f"{os.path.basename(arq)}: {e}")
            continue
        total = sum(cont.values())
        risco = ("ALTO" if any(cont[s] for s in SENSIVEIS) or cont["CPF"] >= 10 else
                 "MÉDIO" if total >= 3 else "BAIXO" if total else "—")
        resumo.append([os.path.basename(arq), risco, total] + [cont[t] for t in tipos] + [arq])
    wb = Workbook()
    ws = wb.active
    ws.title = "Por arquivo"
    ws.append(["Arquivo", "Risco", "Total"] + tipos + ["Caminho"])
    cor = {"ALTO": "FAD4D4", "MÉDIO": "FFF2A8", "BAIXO": "D6F5DC"}
    for c in ws[1]:
        c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
    for r in sorted(resumo, key=lambda r: ({"ALTO": 0, "MÉDIO": 1, "BAIXO": 2}.get(r[1], 3), -r[2])):
        ws.append(r)
        if r[1] in cor:
            ws.cell(ws.max_row, 2).fill = PatternFill("solid", fgColor=cor[r[1]])
    for i, w in enumerate([34, 8, 7] + [10] * len(tipos) + [60], 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    wo = wb.create_sheet("Ocorrências")
    wo.append(["Arquivo", "Página", "Tipo", "Valor (mascarado)", "Pasta"])
    for c in wo[1]:
        c.font = Font(bold=True)
    for o in ocorr:
        wo.append(o)
    for col, w in zip("ABCDE", (34, 7, 20, 26, 60)):
        wo.column_dimensions[col].width = w
    if erros:
        we = wb.create_sheet("Não lidos")
        for e in erros:
            we.append([e])
    wb.save(destino)
    com = [r for r in resumo if r[2]]
    altos = [r for r in resumo if r[1] == "ALTO"]
    tot = {t: sum(r[3 + i] for r in resumo) for i, t in enumerate(tipos)}
    return (f"{len(com)} de {len(resumo)} arquivo(s) têm dados pessoais ({len(altos)} de risco alto).\n"
            + " • ".join(f"{t}: {n}" for t, n in tot.items() if n)
            + "\nNo relatório os valores aparecem mascarados (ex.: 529*******25).")
