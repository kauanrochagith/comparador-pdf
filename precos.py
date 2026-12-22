"""Histórico de preços pagos por fornecedor e produto: descobre reajustes escondidos e avisa no sino do app."""
from __future__ import annotations

import datetime as dt

import guardados
import leitura
import notificacoes

NOME = "precos"


def _forn(n: leitura.Nota) -> str:
    return leitura.digitos(n.cnpj)[:8] or leitura.norm(n.emitente) or "?"       # raiz do CNPJ junta as filiais


def _prod(it) -> str:
    import pedidos_conferencia as pc
    return pc._chave_codigo(it.codigo) if it.codigo else leitura.norm(it.descricao)


def analisar(notas: list[leitura.Nota], limite_pct: float = 0.5, gravar: bool = True) -> tuple[list[dict], int]:
    """Compara cada item com o último preço do mesmo fornecedor. Devolve (comparações, preços novos guardados).
    Cada comparação: fornecedor, codigo, descricao, unidade, antes, data_antes, doc_antes, agora, data, doc, pct, qtd, impacto."""
    notas = sorted([n for n in notas if n.itens], key=lambda n: (n.data or dt.date.today(), n.numero))

    def f(d):
        regs = d.setdefault("registros", [])
        hist: dict[tuple, list] = {}
        vistos = set()
        for r in regs:
            hist.setdefault((r["forn"], r["prod"]), []).append(r)
            vistos.add((r["doc_id"], r["prod"]))
        comp, novos = [], 0
        for n in notas:
            forn, quando = _forn(n), (n.data or dt.date.today()).isoformat()
            doc_id = n.chave or f"{forn}:{n.numero}:{quando}" if n.numero or n.chave else f"{n.nome}:{quando}:{n.total}"
            itens: dict[str, list] = {}
            for it in n.itens:
                if it.unit and _prod(it):
                    itens.setdefault(_prod(it), []).append(it)
            for prod, its in itens.items():
                it = max(its, key=lambda i: i.unit)
                antes = [r for r in hist.get((forn, prod), []) if r["data"] <= quando and r["doc_id"] != doc_id]
                novo = {"forn": forn, "nome": n.emitente, "prod": prod, "codigo": it.codigo, "descricao": it.descricao,
                        "unid": it.unidade, "preco": it.unit, "data": quando, "doc": n.numero or n.nome, "doc_id": doc_id}
                if antes:
                    a = max(antes, key=lambda r: r["data"])
                    pct = it.unit / a["preco"] - 1 if a["preco"] else 0
                    qtd = sum(i.qtd or 0 for i in its)
                    comp.append({"fornecedor": n.emitente or a["nome"], "codigo": it.codigo, "descricao": it.descricao,
                                 "unidade": it.unidade, "unid_antes": a["unid"], "antes": a["preco"],
                                 "data_antes": dt.date.fromisoformat(a["data"]), "doc_antes": a["doc"], "agora": it.unit,
                                 "data": dt.date.fromisoformat(quando), "doc": n.numero or n.nome, "pct": pct, "qtd": qtd,
                                 "impacto": round((it.unit - a["preco"]) * qtd, 2), "doc_id": doc_id})
                if (doc_id, prod) not in vistos:
                    vistos.add((doc_id, prod))
                    hist.setdefault((forn, prod), []).append(novo)
                    regs.append(novo)
                    novos += 1
        altas = [c for c in comp if c["pct"] * 100 >= limite_pct]
        al = d.setdefault("alertas", [])
        ja = {a["id"] for a in al}
        for c in altas:
            ident = f"{c['doc_id']}:{c['codigo'] or c['descricao']}"
            if ident not in ja:
                al.append({"id": ident, "data": dt.date.today().isoformat(),
                           "texto": f"{c['descricao'][:60]}: de R$ {c['antes']:.2f} para R$ {c['agora']:.2f} "
                                    f"(+{c['pct'] * 100:.1f}%) — {c['fornecedor']}".replace(".", ",")})
        d["alertas"] = al[-500:]
        return comp, novos
    if gravar:
        return guardados.mudar(NOME, f, {})
    import copy
    return f(copy.deepcopy(guardados.ler(NOME, {})))


def evolucao(produto: str) -> list[dict]:
    """Registros de um produto (código ou parte da descrição), em ordem de data."""
    import pedidos_conferencia as pc
    p, cod = leitura.norm(produto), pc._chave_codigo(produto)
    return sorted([r for r in guardados.ler(NOME, {}).get("registros", [])
                   if r["prod"] == cod or (p and p in leitura.norm(r["descricao"]))], key=lambda r: r["data"])


def _verificar() -> list[dict]:
    lim = (dt.date.today() - dt.timedelta(days=15)).isoformat()
    return [{"tipo": "preco", "titulo": "Preço subiu na nota", "texto": a["texto"], "chave": "reajustes",
             "id_unico": f"preco:{a['id']}"} for a in guardados.ler(NOME, {}).get("alertas", []) if a["data"] >= lim]


notificacoes.registrar_verificador("precos", _verificar)
