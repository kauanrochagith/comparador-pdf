"""Leitura de planilhas/tabelas quaisquer (Excel, CSV, PDF, Word) achando as colunas pelo nome, e dados de notas."""
from __future__ import annotations

import datetime as dt
import os
import re
import unicodedata
from dataclasses import dataclass, field

from ferramenta_simples import ErroFuncao


def norm(t) -> str:
    s = unicodedata.normalize("NFD", str(t or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^\w%/ ]", " ", s).split())


def digitos(t) -> str:
    return re.sub(r"\D", "", str(t or ""))


def grades(caminho: str) -> list[tuple[str, list[list]]]:
    """[(nome da aba/página, linhas)]"""
    ext = os.path.splitext(caminho)[1].lower()
    import pedidos_extracao as px
    if ext in (".csv", ".txt"):
        return list(px._ler_grade_csv(caminho))
    if ext in (".xlsx", ".xlsm"):
        return list(px._ler_grade_xlsx(caminho))
    if ext == ".docx":
        import entradas
        return [(a, [list(l) for l in g]) for a, g in entradas.grades_docx(caminho)]
    if ext == ".pdf":
        import pymupdf

        import dados
        import ferramentas_pdf as fp
        out = []
        with pymupdf.open(dados.texto_pdf(caminho)) as d:
            for pg in d:
                tabs = pg.find_tables().tables
                if tabs:
                    for t in tabs:
                        out.append((f"Página {pg.number + 1}", [[c or "" for c in l] for l in t.extract()]))
                else:
                    out.append((f"Página {pg.number + 1}", fp._linhas_em_colunas(pg)))
        return out
    raise ErroFuncao(f"Não sei ler tabelas de «{os.path.basename(caminho)}». Use Excel, CSV, PDF ou Word.")


def tabela(caminho: str, campos: dict[str, list[str]], obrigatorios: tuple = (), exigir_um: tuple = ()) -> list[dict]:
    """Lê a tabela achando cada campo pelo nome da coluna. campos = {"nome": ["nome", "funcionario"], …}
    (cada sinônimo vale se aparecer no começo do título ou como palavra inteira). Junta as páginas/abas iguais."""
    sin = {k: [norm(x) for x in v] for k, v in campos.items()}
    linhas: list[dict] = []
    melhor_cab: list[str] = []

    def mapear(l):
        nomes = [norm(c) for c in l]
        m: dict[str, int] = {}
        for exato in (True, False):            # primeiro os títulos idênticos, depois os parecidos
            for k, ss in sin.items():
                if k in m:
                    continue
                for s in ss:
                    i = next((i for i, n in enumerate(nomes) if i not in m.values() and n and
                              (n == s if exato else re.search(rf"\b{re.escape(s)}", n))), None)
                    if i is not None:
                        m[k] = i
                        break
        return m

    def serve(m):
        return all(o in m for o in obrigatorios) and (not exigir_um or any(o in m for o in exigir_um))
    mapa = None
    for _aba, g in grades(caminho):
        ini = 0
        for r, l in enumerate(g[:40]):
            m = mapear(l)
            if len(m) >= min(2, len(campos)) and serve(m):
                mapa, ini = m, r + 1
                break
            if sum(1 for c in l if c not in (None, "")) > len([c for c in melhor_cab if c]):
                melhor_cab = ["" if c is None else str(c) for c in l]
        if mapa is None:
            continue
        for l in g[ini:]:
            if not any(c not in (None, "") for c in l):
                continue
            linhas.append({k: (l[i] if i < len(l) else None) for k, i in mapa.items()})
    if mapa is None:
        falta = [campos[o][0] for o in obrigatorios] or [campos[o][0] for o in exigir_um]
        raise ErroFuncao(f"{os.path.basename(caminho)}: não encontrei a(s) coluna(s) " + ", ".join(
            f"«{x}»" for x in falta) + ".\nColunas que vi: " + ", ".join(c for c in melhor_cab if c)[:300])
    return linhas


def num(v) -> float | None:
    import conciliacao
    if isinstance(v, bool):
        return None
    if isinstance(v, (dt.time, dt.timedelta)):
        return horas(v)
    return conciliacao._valor(v)


def horas(v) -> float | None:
    """Horas em decimal: «176:30», «176h30», 176,5, hora do Excel ou timedelta."""
    if v is None or v == "":
        return None
    if isinstance(v, dt.timedelta):
        return v.total_seconds() / 3600
    if isinstance(v, dt.datetime):       # Excel guarda 176:30 como data a partir de 1899-12-30/1900-01-01
        base = dt.datetime(1899, 12, 30)
        return (v - base).total_seconds() / 3600
    if isinstance(v, dt.time):
        return v.hour + v.minute / 60 + v.second / 3600
    s = str(v).strip().lower()
    m = re.match(r"^(-?)(\d+)\s*[:h]\s*(\d{1,2})?(?::(\d{2}))?\s*(?:min|m)?$", s)
    if m:
        x = int(m.group(2)) + int(m.group(3) or 0) / 60 + int(m.group(4) or 0) / 3600
        return -x if m.group(1) else x
    return num(v)


def hora_txt(h: float | None) -> str:
    if h is None:
        return ""
    m = round(abs(h) * 60)
    return f"{'-' if h < 0 and m else ''}{m // 60}:{m % 60:02d}"


# ------------------------------------------------------------------ notas (XML ou PDF) num formato só
@dataclass
class Nota:
    caminho: str
    tipo: str = ""
    numero: str = ""
    serie: str = ""
    chave: str = ""
    data: dt.date | None = None
    emitente: str = ""
    cnpj: str = ""
    destinatario: str = ""
    total: float | None = None
    itens: list = field(default_factory=list)       # pedidos_extracao.Item
    parcelas: list = field(default_factory=list)    # [(vencimento, valor, nº)]
    erro: str = ""

    @property
    def nome(self) -> str:
        return os.path.basename(self.caminho)


def _data(v) -> dt.date | None:
    import conciliacao
    return conciliacao._data(v)


def cabecalho_xml(caminho: str) -> str:
    with open(caminho, "rb") as f:
        return f.read(12000).decode("utf-8", "ignore")


def nota(caminho: str, itens: bool = True) -> Nota:
    """Dados da nota/pedido. Nunca levanta erro: o problema fica em .erro."""
    n = Nota(caminho)
    try:
        if caminho.lower().endswith(".xml"):
            ini = cabecalho_xml(caminho)
            import fiscal
            if "infCte" in ini:
                c = fiscal.ler_cte(caminho)
                n.tipo, n.numero, n.emitente, n.cnpj = "CT-e", c.numero, c.emitente, c.cnpj
                n.data, n.total, n.destinatario = _data(c.emissao), c.valor_prestacao, c.destinatario
                raiz = fiscal._raiz(caminho)
                inf = fiscal._busca(raiz, "infCte")
                n.chave = digitos(inf.get("Id")) if inf is not None else ""
            elif "infNFe" in ini:
                import xml.etree.ElementTree as ET

                import nfe
                import pedidos_extracao as px
                x = nfe.ler(caminho)
                n.tipo, n.numero, n.serie, n.chave = "NF-e", x.numero, x.serie, x.chave
                n.emitente, n.cnpj, n.destinatario = x.emitente, x.cnpj_emitente, x.destinatario
                n.data, n.total = _data(x.emissao), x.total
                n.itens = [px.Item(i.codigo, i.descricao, unidade=i.unidade, qtd=i.qtd, unit=i.unit, total=i.total)
                           for i in x.itens] if itens else []
                for d in ET.parse(caminho).getroot().iter():
                    if nfe._local(d.tag) == "dup":
                        n.parcelas.append((_data(nfe._txt(d, "dVenc")), nfe._num(d, "vDup") or 0, nfe._txt(d, "nDup")))
            else:
                s = fiscal.ler_nfse(caminho)
                n.tipo, n.numero, n.emitente, n.cnpj = "NFS-e", s.numero, s.prestador, s.cnpj
                n.data, n.total, n.destinatario = _data(s.emissao), s.valores.get("servicos"), s.tomador
        else:
            import dados
            import pedidos_extracao as px
            info = dados.ler_info(caminho)
            n.tipo, n.numero, n.emitente, n.cnpj = info.tipo or "Documento", info.numero, info.empresa, info.cnpj
            n.data = _data(info.data)
            m = re.search(r"(?:\d{4}\s?){11}", _texto(caminho)) if caminho.lower().endswith(".pdf") else None
            if m:
                import fiscal
                c = digitos(m.group(0))
                if fiscal.chave_valida(c):
                    d = fiscal.decompor_chave(c)
                    n.chave, n.cnpj, n.numero = c, d["cnpj"], str(int(d["numero"]))
                    n.serie = str(int(d["serie"]))
            d = px.extrair(caminho)
            n.itens = d.itens if itens else []
            n.total = d.total_informado if d.total_informado is not None else (d.soma_itens or None)
            if n.total is None:
                import conciliacao
                n.total = conciliacao._valor(info.valor)
    except Exception as e:  # noqa: BLE001
        n.erro = str(e).splitlines()[0][:200] or type(e).__name__
    return n


_textos: dict[str, str] = {}


def _texto(caminho: str) -> str:
    """Texto do PDF (com OCR se for escaneado), guardado em memória."""
    k = f"{caminho}|{os.path.getmtime(caminho)}"
    if k not in _textos:
        import pymupdf

        import dados
        if len(_textos) > 60:
            _textos.clear()
        with pymupdf.open(dados.texto_pdf(caminho)) as d:
            _textos[k] = "\n".join(p.get_text() for p in d)
    return _textos[k]


texto = _texto
