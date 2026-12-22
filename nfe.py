"""Leitura do XML da NF-e (modelo 55/65) e da NFS-e simples.

O XML vira uma planilha temporária (uma linha por item) para reaproveitar toda a
conferência de planilhas; o "corrigido" de uma NF-e sai em Excel, porque o XML
assinado não pode ser alterado sem invalidar a assinatura da SEFAZ.
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field


class ErroNFe(ValueError):
    pass


@dataclass
class ItemNFe:
    codigo: str
    descricao: str
    unidade: str
    qtd: float | None
    unit: float | None
    total: float | None
    ncm: str = ""
    cfop: str = ""
    ean: str = ""


@dataclass
class NFe:
    caminho: str
    chave: str = ""
    numero: str = ""
    serie: str = ""
    emissao: str = ""
    emitente: str = ""
    cnpj_emitente: str = ""
    destinatario: str = ""
    doc_destinatario: str = ""
    total: float | None = None
    total_produtos: float | None = None
    itens: list[ItemNFe] = field(default_factory=list)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _filho(el, *nomes):
    """Primeiro descendente pelo caminho de nomes locais (ignora namespaces)."""
    atual = el
    for nome in nomes:
        if atual is None:
            return None
        atual = next((c for c in atual if _local(c.tag) == nome), None)
    return atual


def _txt(el, *nomes) -> str:
    e = _filho(el, *nomes)
    return (e.text or "").strip() if e is not None else ""


def _num(el, *nomes) -> float | None:
    t = _txt(el, *nomes)
    try:
        return float(t) if t else None
    except ValueError:
        return None


def _busca(raiz, nome):
    return next((e for e in raiz.iter() if _local(e.tag) == nome), None)


def eh_nfe(caminho: str) -> bool:
    try:
        with open(caminho, "rb") as f:
            ini = f.read(4096).decode("utf-8", "ignore")
        return "infNFe" in ini or "nfeProc" in ini or "<NFe" in ini
    except OSError:
        return False


def ler(caminho: str) -> NFe:
    try:
        raiz = ET.parse(caminho).getroot()
    except ET.ParseError as e:
        raise ErroNFe(f"XML inválido: {e}") from None
    inf = _busca(raiz, "infNFe")
    if inf is None:
        raise ErroNFe("Este XML não é uma NF-e (não tem o grupo infNFe).")
    n = NFe(caminho)
    n.chave = (inf.get("Id") or "").removeprefix("NFe")
    if not n.chave:
        n.chave = _txt(_busca(raiz, "infProt") or raiz, "chNFe")
    ide = _filho(inf, "ide")
    n.numero, n.serie = _txt(ide, "nNF"), _txt(ide, "serie")
    n.emissao = (_txt(ide, "dhEmi") or _txt(ide, "dEmi"))[:10]
    emit = _filho(inf, "emit")
    n.emitente = _txt(emit, "xNome")
    n.cnpj_emitente = _txt(emit, "CNPJ") or _txt(emit, "CPF")
    dest = _filho(inf, "dest")
    n.destinatario = _txt(dest, "xNome")
    n.doc_destinatario = _txt(dest, "CNPJ") or _txt(dest, "CPF")
    for det in (c for c in inf if _local(c.tag) == "det"):
        p = _filho(det, "prod")
        if p is None:
            continue
        n.itens.append(ItemNFe(
            codigo=_txt(p, "cProd"), descricao=_txt(p, "xProd"), unidade=_txt(p, "uCom"),
            qtd=_num(p, "qCom"), unit=_num(p, "vUnCom"), total=_num(p, "vProd"),
            ncm=_txt(p, "NCM"), cfop=_txt(p, "CFOP"), ean=_txt(p, "cEAN")))
    tot = _filho(inf, "total", "ICMSTot")
    n.total = _num(tot, "vNF")
    n.total_produtos = _num(tot, "vProd")
    if not n.itens:
        raise ErroNFe("A NF-e não tem itens (grupo det/prod).")
    return n


CABECALHO = ["Código", "Descrição", "Unidade", "Quantidade", "Valor unitário", "Valor total", "NCM", "CFOP"]


def para_xlsx(nota: NFe, destino: str) -> str:
    """Grava os itens da NF-e numa planilha (aba Itens) + aba com os dados da nota."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Itens"
    ws.append(CABECALHO)
    for c in ws[1]:
        c.font = Font(bold=True)
    for it in nota.itens:
        cod = int(it.codigo) if it.codigo.isdigit() and not it.codigo.startswith("0") else it.codigo
        ws.append([cod, it.descricao, it.unidade, it.qtd, it.unit, it.total, it.ncm, it.cfop])
        for c in ws[ws.max_row][4:6]:
            c.number_format = "#,##0.00"
    for col, larg in zip("ABCDEFGH", (12, 42, 9, 12, 15, 15, 11, 7)):
        ws.column_dimensions[col].width = larg
    info = wb.create_sheet("Dados da NF-e")
    for rot, val in (("Número", nota.numero), ("Série", nota.serie), ("Emissão", nota.emissao),
                     ("Chave de acesso", nota.chave), ("Emitente", nota.emitente),
                     ("CNPJ/CPF emitente", nota.cnpj_emitente), ("Destinatário", nota.destinatario),
                     ("CNPJ/CPF destinatário", nota.doc_destinatario),
                     ("Valor dos produtos", nota.total_produtos), ("Valor da nota (vNF)", nota.total),
                     ("Arquivo XML", os.path.basename(nota.caminho))):
        info.append([rot, val])
    info.column_dimensions["A"].width = 24
    info.column_dimensions["B"].width = 50
    wb.save(destino)
    return destino


def extrair(caminho: str):
    """Documento de pedidos_extracao a partir do XML (tipo xlsx, apontando para a planilha temporária)."""
    import entradas
    import pedidos_extracao as px
    nota = ler(caminho)
    base = os.path.splitext(os.path.basename(caminho))[0]
    pasta = os.path.join(entradas._tmp(), f"nfe_{abs(hash(os.path.abspath(caminho))) % 10**8}")
    os.makedirs(pasta, exist_ok=True)
    tmp = para_xlsx(nota, os.path.join(pasta, f"{base}.xlsx"))
    d = px.extrair_planilha(tmp)
    d.caminho_original = caminho
    d.metodo = "XML da NF-e"
    if nota.total is not None:
        d.total_informado = nota.total
        d.total_texto = f"{nota.total:.2f}"
        d.total_origem = None
    d.avisos = [a for a in d.avisos if "total" not in a.lower()]
    d.avisos.append(f"NF-e nº {nota.numero or '?'} de {nota.emitente or 'emitente não informado'} lida do XML. "
                    "O XML assinado não é alterado: o corrigido sai em Excel.")
    return d
