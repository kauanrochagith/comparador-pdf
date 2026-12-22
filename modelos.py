"""Modelos de colunas por fornecedor: ensina ao app como se chamam as colunas no layout de um
fornecedor (ex.: "Ref. Fab." = código, "Qde" = quantidade, "Pç Líq." = valor unitário).

O modelo é reconhecido pelo CNPJ ou por uma palavra que aparece no documento e passa a valer
automaticamente nas conferências. Fica em %APPDATA%\\ComparadorPDF\\modelos.json.
"""
from __future__ import annotations

import contextlib
import os
import re
import threading
from dataclasses import asdict, dataclass, field

CAMPOS_MODELO = ("codigo", "descricao", "marca", "modelo", "unidade", "qtd", "unit", "total", "ignorar")
_local = threading.local()


@dataclass
class Modelo:
    nome: str
    identificadores: list[str] = field(default_factory=list)   # CNPJ ou palavras do documento
    colunas: dict[str, list[str]] = field(default_factory=dict)  # campo -> cabeçalhos desse fornecedor

    def mapa(self) -> dict[str, str]:
        from pedidos_extracao import normalizar
        return {normalizar(h): campo for campo, hs in self.colunas.items() for h in hs if normalizar(h)}


def _arquivo() -> str:
    if os.environ.get("COMPARADOR_MODELOS"):
        return os.environ["COMPARADOR_MODELOS"]
    import config
    return os.path.join(config.pasta_dados(), "modelos.json")


def carregar() -> list[Modelo]:
    import cripto
    try:
        return [Modelo(m["nome"], list(m.get("identificadores", [])), dict(m.get("colunas", {})))
                for m in cripto.ler_json(_arquivo(), [])]
    except cripto.PrecisaSenha:
        raise
    except (OSError, ValueError, KeyError, TypeError):
        return []


def gravar(modelos: list[Modelo]) -> None:
    import config
    with config.trava("modelos"):
        import cripto
        cripto.gravar_json(_arquivo(), [asdict(m) for m in modelos])


def salvar_modelo(novo: Modelo) -> None:
    ms = [m for m in carregar() if m.nome.lower() != novo.nome.lower()]
    ms.append(novo)
    gravar(ms)


def excluir(nome: str) -> None:
    gravar([m for m in carregar() if m.nome.lower() != nome.lower()])


def _so_digitos(t: str) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", t).upper()


def texto_inicial(caminho: str, paginas: int = 2) -> str:
    """Texto do começo do arquivo (para reconhecer o fornecedor)."""
    import pymupdf

    import entradas
    try:
        with pymupdf.open(entradas.como_pdf(caminho)) as d:
            return "\n".join(p.get_text() for p in d.pages(0, min(paginas, d.page_count)))
    except Exception:  # noqa: BLE001
        return ""


def identificar(texto: str, modelos: list[Modelo] | None = None) -> Modelo | None:
    from pedidos_extracao import normalizar
    if not texto:
        return None
    norm = normalizar(texto)
    compacto = _so_digitos(texto)
    for m in (modelos if modelos is not None else carregar()):
        for ident in m.identificadores:
            ident = ident.strip()
            if not ident:
                continue
            dig = _so_digitos(ident)
            if len(dig) >= 11 and dig.isalnum() and sum(c.isdigit() for c in dig) >= 8:
                if dig in compacto:
                    return m
            elif normalizar(ident) and normalizar(ident) in norm:
                return m
    return None


def para_arquivo(caminho: str) -> Modelo | None:
    ms = carregar()
    if not ms:
        return None
    return identificar(texto_inicial(caminho), ms)


@contextlib.contextmanager
def usar(modelo: Modelo | None):
    antigo = getattr(_local, "mapa", None)
    _local.mapa = modelo.mapa() if modelo else None
    try:
        yield
    finally:
        _local.mapa = antigo


def campo_personalizado(cabecalho_normalizado: str) -> str | None:
    """'' = sem regra; 'ignorar' = coluna que não deve ser usada; senão o campo."""
    mapa = getattr(_local, "mapa", None)
    if not mapa or not cabecalho_normalizado:
        return ""
    if cabecalho_normalizado in mapa:
        return mapa[cabecalho_normalizado]
    return ""


def cabecalhos_candidatos(caminho: str, limite: int = 60) -> list[list[str]]:
    """Linhas do começo do arquivo divididas em células/frases, para o usuário apontar o cabeçalho."""
    import entradas
    import pedidos_extracao as px
    ext = os.path.splitext(caminho)[1].lower()
    if ext in (".xlsx", ".xlsm", ".csv"):
        grades = px._ler_grade_csv(caminho) if ext == ".csv" else px._ler_grade_xlsx(caminho)
        out = []
        for _aba, grade in grades:
            for linha in grade[:limite]:
                cel = ["" if v is None else str(v).strip() for v in linha]
                if sum(1 for c in cel if c) >= 2:
                    out.append(cel)
        return out[:limite]
    import pymupdf
    with pymupdf.open(entradas.como_pdf(caminho)) as d:
        linhas = px._linhas_visuais(d)
    out = []
    for l in linhas[:limite * 2]:
        frases = [" ".join(p.t for p in f) for f in px._frases(l)]
        if len(frases) >= 2:
            out.append(frases)
        if len(out) >= limite:
            break
    return out


def sugerir_identificador(caminho: str) -> str:
    """CNPJ do emitente/fornecedor, se aparecer no documento."""
    if caminho.lower().endswith(".xml"):
        import nfe
        try:
            return nfe.ler(caminho).cnpj_emitente
        except Exception:  # noqa: BLE001
            return ""
    m = re.search(r"\b[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}-\d{2}\b", texto_inicial(caminho))
    return m.group(0) if m else ""
