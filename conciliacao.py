"""Conciliação bancária: extrato (OFX, CSV, Excel ou PDF) × documentos (NF-e XML com duplicatas, boletos,
notas/pedidos em PDF, planilha de contas a pagar/receber). Casa por valor e data mais próxima."""
from __future__ import annotations

import csv
import datetime as dt
import os
import re
from dataclasses import dataclass

JANELA_DIAS = 7


class ErroConciliacao(ValueError):
    pass


@dataclass
class Lancamento:
    data: dt.date | None
    valor: float              # negativo = saída
    descricao: str
    origem: str


@dataclass
class Documento:
    data: dt.date | None      # vencimento (ou emissão)
    valor: float
    descricao: str
    arquivo: str


def _br(v) -> str:
    return "" if v is None else f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _data(t) -> dt.date | None:
    if isinstance(t, dt.datetime):
        return t.date()
    if isinstance(t, dt.date):
        return t
    t = str(t or "").strip()
    for rx, fmt in ((r"\d{8}", "%Y%m%d"), (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"), (r"\d{2}/\d{2}/\d{4}", "%d/%m/%Y"),
                    (r"\d{2}/\d{2}/\d{2}", "%d/%m/%y"), (r"\d{2}-\d{2}-\d{4}", "%d-%m-%Y")):
        m = re.match(rx, t)
        if m:
            try:
                return dt.datetime.strptime(m.group(0), fmt).date()
            except ValueError:
                pass
    return None


def _valor(t) -> float | None:
    if isinstance(t, (int, float)):
        return float(t)
    t = str(t or "").strip().replace("R$", "").replace(" ", "")
    if not t:
        return None
    neg = t.startswith("-") or t.endswith("-") or t.upper().endswith("D") or (t.startswith("(") and t.endswith(")"))
    t = re.sub(r"[^\d,.]", "", t)
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") > 1:
        t = t.replace(".", "")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


# ============================================================================ extrato

def ler_ofx(caminho: str) -> list[Lancamento]:
    txt = open(caminho, encoding="latin-1", errors="replace").read()
    out = []
    for bloco in re.findall(r"<STMTTRN>(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|</BANKTRANLIST>)", txt, re.S | re.I):
        def campo(n):
            m = re.search(rf"<{n}>([^<\r\n]*)", bloco, re.I)
            return m.group(1).strip() if m else ""
        v = _valor(campo("TRNAMT").replace(".", ",") if "," not in campo("TRNAMT") else campo("TRNAMT"))
        if v is None:
            continue
        out.append(Lancamento(_data(campo("DTPOSTED")[:8]), v, campo("MEMO") or campo("NAME"), "OFX"))
    return out


def _de_grade(linhas: list[list], origem: str) -> list[Lancamento]:
    """Acha as colunas data / descrição / valor (ou débito + crédito) e lê os lançamentos."""
    cab_i, cols = None, {}
    for i, l in enumerate(linhas[:20]):
        nomes = [str(c or "").strip().lower() for c in l]
        c = {}
        for j, n in enumerate(nomes):
            if "data" in n and "data" not in c:
                c["data"] = j
            elif any(k in n for k in ("hist", "descri", "lançamento", "lancamento", "memo")) and "desc" not in c:
                c["desc"] = j
            elif "déb" in n or "deb" in n or "saída" in n or "saida" in n:
                c["deb"] = j
            elif "créd" in n or "cred" in n or "entrada" in n:
                c["cred"] = j
            elif "valor" in n and "valor" not in c:
                c["valor"] = j
        if "data" in c and ("valor" in c or "deb" in c):
            cab_i, cols = i, c
            break
    if cab_i is None:
        raise ErroConciliacao("Não encontrei as colunas de data e valor no extrato.")
    out = []
    for l in linhas[cab_i + 1:]:
        g = lambda k: l[cols[k]] if k in cols and cols[k] < len(l) else None  # noqa: E731
        d = _data(g("data"))
        if not d:
            continue
        if "valor" in cols:
            v = _valor(g("valor"))
        else:
            deb, cred = _valor(g("deb")), _valor(g("cred"))
            v = (cred or 0) - abs(deb or 0) if (deb or cred) else None
        if v is None or abs(v) < 0.005:
            continue
        out.append(Lancamento(d, v, str(g("desc") or ""), origem))
    return out


def ler_extrato(caminho: str) -> list[Lancamento]:
    ext = os.path.splitext(caminho)[1].lower()
    if ext == ".ofx":
        return ler_ofx(caminho)
    if ext == ".csv":
        with open(caminho, encoding="utf-8-sig", errors="replace") as f:
            amostra = f.read(2048)
            f.seek(0)
            return _de_grade(list(csv.reader(f, delimiter=";" if amostra.count(";") > amostra.count(",") else ",")),
                             "CSV")
    if ext in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        ws = load_workbook(caminho, data_only=True).active
        return _de_grade([list(r) for r in ws.iter_rows(values_only=True)], "Excel")
    if ext == ".pdf":
        import pymupdf

        import dados
        out = []
        rx = re.compile(r"^(\d{2}/\d{2}(?:/\d{2,4})?)\s+(.*?)\s+(-?[\d.]+,\d{2}\s*-?[DC]?)\s*(?:[\d.]+,\d{2}\s*[DC]?)?$")
        ano = dt.date.today().year
        with pymupdf.open(dados.texto_pdf(caminho)) as doc:
            for pg in doc:
                for linha in pg.get_text().splitlines():
                    m = rx.match(" ".join(linha.split()))
                    if not m:
                        continue
                    d = m.group(1) if len(m.group(1)) > 5 else f"{m.group(1)}/{ano}"
                    v = _valor(m.group(3))
                    if v is not None and _data(d):
                        out.append(Lancamento(_data(d), v, m.group(2), "PDF"))
        if not out:
            raise ErroConciliacao("Não encontrei lançamentos no extrato em PDF (linhas com data, histórico e valor). "
                                  "Se possível, exporte o extrato em OFX ou Excel pelo banco.")
        return out
    raise ErroConciliacao("Extrato em formato não suportado (use OFX, CSV, Excel ou PDF).")


# ============================================================================ documentos

def documentos_de(caminho: str) -> list[Documento]:
    nome = os.path.basename(caminho)
    ext = os.path.splitext(caminho)[1].lower()
    if ext == ".xml":
        import xml.etree.ElementTree as ET

        import nfe
        if "infCte" in open(caminho, "rb").read(8000).decode("utf-8", "ignore"):
            import fiscal
            c = fiscal.ler_cte(caminho)
            return [Documento(_data(c.emissao), c.valor_receber or c.valor_prestacao or 0,
                              f"CT-e {c.numero} — {c.emitente}", nome)]
        n = nfe.ler(caminho)
        raiz = ET.parse(caminho).getroot()
        dups = [e for e in raiz.iter() if nfe._local(e.tag) == "dup"]
        if dups:     # duplicatas = parcelas com vencimento
            return [Documento(_data(nfe._txt(d, "dVenc")), nfe._num(d, "vDup") or 0,
                              f"NF-e {n.numero} parc. {nfe._txt(d, 'nDup')} — {n.emitente}", nome) for d in dups]
        return [Documento(_data(n.emissao), n.total or 0, f"NF-e {n.numero} — {n.emitente}", nome)]
    if ext in (".xlsx", ".xlsm", ".csv"):        # lista de contas a pagar/receber?
        try:
            lan = ler_extrato(caminho)
            if lan:
                return [Documento(l.data, abs(l.valor), l.descricao or "(conta)", nome) for l in lan]
        except ErroConciliacao:
            pass
    if ext == ".pdf":
        import pymupdf

        import dados
        import fiscal
        with pymupdf.open(dados.texto_pdf(caminho)) as d:
            texto = "\n".join(p.get_text() for p in d)
        linhas = fiscal.boletos_do_texto(texto)
        if linhas:
            out = []
            for l in dict.fromkeys(linhas):
                b = fiscal.analisar_linha(l)
                if b.valor:
                    out.append(Documento(b.vencimento, b.valor, f"Boleto {b.banco}", nome))
            if out:
                return out
    import dados
    import pedidos_extracao as px
    d = px.extrair(caminho)
    total = d.total_informado if d.total_informado is not None else d.soma_itens
    info = dados.ler_info(caminho)
    if not total:
        raise ErroConciliacao(f"{nome}: não encontrei o valor do documento.")
    return [Documento(_data(info.data), total, " ".join(x for x in (info.tipo, info.numero, info.empresa) if x) or nome,
                      nome)]


# ============================================================================ casamento

@dataclass
class Par:
    lanc: Lancamento
    doc: Documento
    dias: int | None


def conciliar(lancs: list[Lancamento], docs: list[Documento], janela: int = JANELA_DIAS):
    """Casa cada documento com um lançamento de MESMO valor (absoluto) e data mais próxima (dentro da janela)."""
    livres = list(range(len(lancs)))
    pares, sem_lanc = [], []
    for doc in sorted(docs, key=lambda d: (d.data or dt.date.max)):
        cands = []
        for i in livres:
            l = lancs[i]
            if abs(abs(l.valor) - abs(doc.valor)) > 0.005:
                continue
            dias = abs((l.data - doc.data).days) if l.data and doc.data else None
            if dias is not None and dias > janela:
                continue
            cands.append((dias if dias is not None else janela + 1, i))
        if cands:
            dias, i = min(cands)
            livres.remove(i)
            pares.append(Par(lancs[i], doc, None if dias == janela + 1 else dias))
        else:
            sem_lanc.append(doc)
    # 2ª passada: valor idêntico e único, mesmo fora da janela (pagamento antecipado/atrasado)
    for doc in list(sem_lanc):
        iguais = [i for i in livres if abs(abs(lancs[i].valor) - abs(doc.valor)) <= 0.005]
        docs_iguais = [d for d in sem_lanc if abs(d.valor - doc.valor) <= 0.005]
        if len(iguais) == 1 and len(docs_iguais) == 1:
            i = iguais[0]
            livres.remove(i)
            sem_lanc.remove(doc)
            dias = abs((lancs[i].data - doc.data).days) if lancs[i].data and doc.data else None
            pares.append(Par(lancs[i], doc, dias))
    return pares, [lancs[i] for i in livres], sem_lanc


def conciliar_arquivos(extrato: str, documentos: list[str], destino: str, janela: int = JANELA_DIAS,
                       so_saidas: bool = False) -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    lancs = ler_extrato(extrato)
    if so_saidas:
        lancs = [l for l in lancs if l.valor < 0]
    docs, erros = [], []
    for a in documentos:
        try:
            docs.extend(documentos_de(a))
        except Exception as e:  # noqa: BLE001
            erros.append(f"{os.path.basename(a)}: {e}")
    pares, sobras, faltas = conciliar(lancs, docs, janela)
    wb = Workbook()
    azul = PatternFill("solid", fgColor="DDEBF7")

    def aba(titulo, cab, linhas, cor):
        ws = wb.create_sheet(titulo)
        ws.append(cab)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True), azul
        for l in linhas:
            ws.append(l)
            for c in ws[ws.max_row]:
                if isinstance(c.value, float):
                    c.number_format = "#,##0.00"
            ws.cell(ws.max_row, 1).fill = PatternFill("solid", fgColor=cor)
        for i, w in enumerate((12, 46, 14, 12, 46, 30, 8), 1):
            ws.column_dimensions[chr(64 + i)].width = w
        return ws
    wb.remove(wb.active)
    aba("Conciliados", ["Data extrato", "Histórico", "Valor", "Data doc.", "Documento", "Arquivo", "Dias"],
        [[p.lanc.data, p.lanc.descricao, p.lanc.valor, p.doc.data, p.doc.descricao, p.doc.arquivo,
          p.dias if (p.dias or 0) <= janela else f"{p.dias} (data distante)"] for p in pares], "D6F5DC")
    aba("Extrato sem documento", ["Data", "Histórico", "Valor"],
        [[l.data, l.descricao, l.valor] for l in sorted(sobras, key=lambda l: l.data or dt.date.min)], "FFF2A8")
    aba("Documentos sem pagamento", ["Vencimento", "Documento", "Valor", "", "", "Arquivo"],
        [[d.data, d.descricao, d.valor, None, None, d.arquivo] for d in faltas], "FAD4D4")
    if erros:
        we = wb.create_sheet("Avisos")
        for e in erros:
            we.append([e])
        we.column_dimensions["A"].width = 100
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value, dt.date):
                    c.number_format = "DD/MM/YYYY"
    wb.save(destino)
    return (f"{len(lancs)} lançamento(s) no extrato, {len(docs)} documento(s).\n"
            f"• Conciliados: {len(pares)} (R$ {_br(sum(abs(p.lanc.valor) for p in pares))})\n"
            f"• Documentos sem pagamento no extrato: {len(faltas)} (R$ {_br(sum(d.valor for d in faltas))})\n"
            f"• Lançamentos sem documento: {len(sobras)}"
            + (f"\n• {len(erros)} arquivo(s) não lido(s) (aba Avisos)" if erros else ""))
