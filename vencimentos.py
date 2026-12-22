"""Agenda de vencimentos: contas a pagar, a receber e lembretes (contratos, prazos), com avisos no sino do app."""
from __future__ import annotations

import datetime as dt
import os

import guardados
import notificacoes

NOME = "vencimentos"
TIPOS = {"pagar": "A pagar", "receber": "A receber", "lembrete": "Lembrete"}
REPETIR = {"": "Não repete", "semanal": "Toda semana", "mensal": "Todo mês", "anual": "Todo ano"}


class ErroVencimento(ValueError):
    pass


def listar() -> list[dict]:
    return guardados.ler(NOME)


def _data(v) -> dt.date:
    return v if isinstance(v, dt.date) else dt.date.fromisoformat(str(v)[:10])


def _limpar(c: dict) -> dict:
    if not str(c.get("descricao", "")).strip():
        raise ErroVencimento("Escreva uma descrição para a conta.")
    if c.get("tipo") not in TIPOS:
        raise ErroVencimento("Escolha o tipo: a pagar, a receber ou lembrete.")
    v = c.get("valor")
    if c["tipo"] != "lembrete" and (v is None or v <= 0):
        raise ErroVencimento("Informe um valor maior que zero.")
    return {"id": c.get("id") or guardados.novo_id(), "descricao": str(c["descricao"]).strip(),
            "valor": round(float(v), 2) if v is not None else None, "data": _data(c["data"]).isoformat(),
            "tipo": c["tipo"], "categoria": (c.get("categoria") or "").strip(),
            "centro": (c.get("centro") or "").strip(), "contato": (c.get("contato") or "").strip(),
            "linha": c.get("linha") or "", "arquivo": c.get("arquivo") or "", "pago": c.get("pago") or "",
            "repetir": c.get("repetir") or "", "dia_base": c.get("dia_base") or _data(c["data"]).day,
            "obs": c.get("obs") or "", "avisar": c.get("avisar"), "tela": c.get("tela") or ""}


def _igual(a: dict, b: dict) -> bool:
    if a.get("linha") and b.get("linha"):
        return a["linha"] == b["linha"]
    return (a["data"] == b["data"] and a["valor"] == b["valor"] and a["tipo"] == b["tipo"]
            and a["descricao"].lower() == b["descricao"].lower())


def salvar(c: dict) -> dict:
    c = _limpar(c)

    def f(lst):
        for i, x in enumerate(lst):
            if x["id"] == c["id"]:
                lst[i] = c
                return
        lst.append(c)
    guardados.mudar(NOME, f)
    return c


def salvar_varias(contas: list[dict]) -> tuple[int, int]:
    """(novas, repetidas ignoradas)"""
    novas = [_limpar(c) for c in contas]

    def f(lst):
        n = 0
        for c in novas:
            if not any(_igual(c, x) for x in lst):
                lst.append(c)
                n += 1
        return n
    n = guardados.mudar(NOME, f)
    return n, len(novas) - n


def remover(ids) -> None:
    ids = {ids} if isinstance(ids, str) else set(ids)
    guardados.mudar(NOME, lambda lst: lst.__setitem__(slice(None), [x for x in lst if x["id"] not in ids]))


def somar_meses(d: dt.date, n: int, dia: int | None = None) -> dt.date:
    import calendar
    m = d.month - 1 + n
    ano, mes = d.year + m // 12, m % 12 + 1
    return dt.date(ano, mes, min(dia or d.day, calendar.monthrange(ano, mes)[1]))


def proxima_data(c: dict) -> dt.date | None:
    d = _data(c["data"])
    if c["repetir"] == "semanal":
        return d + dt.timedelta(days=7)
    if c["repetir"] == "mensal":
        return somar_meses(d, 1, c.get("dia_base"))      # dia 31 volta a ser 31 depois de fevereiro
    if c["repetir"] == "anual":
        return somar_meses(d, 12, c.get("dia_base"))
    return None


def pagar(ids, quando: dt.date | None = None) -> int:
    """Marca como paga/recebida/feita. Conta que se repete cria a próxima. Devolve quantas próximas foram criadas."""
    ids = {ids} if isinstance(ids, str) else set(ids)
    q = (quando or dt.date.today()).isoformat()

    def f(lst):
        novas = []
        for x in lst:
            if x["id"] in ids and not x["pago"]:
                x["pago"] = q
                p = proxima_data(x)
                if p:
                    novas.append(dict(x, id=guardados.novo_id(), data=p.isoformat(), pago="", linha="", arquivo=""))
        novas = [n for n in novas if not any(_igual(n, x) for x in lst)]
        lst.extend(novas)
        return len(novas)
    return guardados.mudar(NOME, f)


def reabrir(ids) -> None:
    ids = {ids} if isinstance(ids, str) else set(ids)
    guardados.mudar(NOME, lambda lst: [x.update(pago="") for x in lst if x["id"] in ids])


def aberto(x: dict) -> bool:
    return not x["pago"]


def dias(x: dict) -> int:
    return (_data(x["data"]) - dt.date.today()).days


def texto_valor(v) -> str:
    from ferramenta_simples import br
    return f"R$ {br(v)}" if v is not None else ""


def proximos(n: int = 15) -> list[dict]:
    """Vencidas e a vencer em até n dias (para a área de trabalho)."""
    out = [dict(x, dias=dias(x), data_br=_data(x["data"]).strftime("%d/%m/%Y"), valor_br=texto_valor(x["valor"]))
           for x in listar() if aberto(x) and dias(x) <= n]
    return sorted(out, key=lambda x: (x["dias"], x["descricao"]))


def totais(tipo: str = "pagar") -> dict[str, tuple[int, float]]:
    """Cartões do topo: {"vencidas": (qtd, soma), "hoje", "7", "30"}"""
    r = {"vencidas": [0, 0.0], "hoje": [0, 0.0], "7": [0, 0.0], "30": [0, 0.0]}
    for x in listar():
        if not aberto(x) or x["tipo"] != tipo:
            continue
        d = dias(x)
        k = ["vencidas"] if d < 0 else (["hoje", "7", "30"] if d == 0 else ["7", "30"] if d <= 7 else
                                        ["30"] if d <= 30 else [])
        for kk in k:
            r[kk][0] += 1
            r[kk][1] += x["valor"] or 0
    return {k: (a, round(b, 2)) for k, (a, b) in r.items()}


# ------------------------------------------------------------------ importar boletos, notas e planilhas
def ler_documentos(arquivos: list[str], tipo: str = "pagar", categoria: str = "", centro: str = "") -> tuple[list[dict], list[str]]:
    """(contas encontradas, avisos). Nada é gravado aqui: a tela mostra antes de confirmar."""
    import conciliacao
    import fiscal
    import leitura
    contas, avisos = [], []
    for arq in arquivos:
        nome = os.path.basename(arq)
        ext = os.path.splitext(arq)[1].lower()
        base = {"tipo": tipo, "categoria": categoria, "centro": centro, "arquivo": os.path.abspath(arq)}
        try:
            achou = []
            if ext == ".pdf":
                txt = leitura.texto(arq)
                for l in dict.fromkeys(leitura.digitos(x) for x in fiscal.boletos_do_texto(txt)):
                    b = fiscal.analisar_linha(l)
                    if b.problemas:
                        avisos.append(f"{nome}: boleto com dígito inválido, não importado ({b.problemas[0]}).")
                        continue
                    if not b.valor or not b.vencimento:
                        avisos.append(f"{nome}: boleto sem valor ou vencimento na linha digitável; cadastre à mão.")
                        continue
                    achou.append(dict(base, descricao=f"Boleto {b.banco} — {os.path.splitext(nome)[0]}", valor=b.valor,
                                      data=b.vencimento, linha=l))
                if not achou and not any(a.startswith(nome) for a in avisos):
                    n = leitura.nota(arq, itens=False)
                    m = __import__("re").search(r"vencimento\s*:?\s*(\d{2}/\d{2}/\d{4})", txt, 2)
                    if n.total and m:
                        achou.append(dict(base, descricao=" ".join(x for x in (n.tipo, n.numero, n.emitente) if x),
                                          valor=n.total, data=conciliacao._data(m.group(1)), contato=n.emitente))
                    else:
                        avisos.append(f"{nome}: não achei linha digitável nem vencimento.")
            elif ext == ".xml":
                n = leitura.nota(arq, itens=False)
                if n.erro:
                    raise ErroVencimento(n.erro)
                quem = n.emitente if tipo == "pagar" else n.destinatario
                for venc, val, num in n.parcelas:
                    if venc and val:
                        achou.append(dict(base, descricao=f"{n.tipo} {n.numero} parc. {num or '1'} — {quem}", valor=val,
                                          data=venc, contato=quem))
                if not n.parcelas:
                    avisos.append(f"{nome}: a nota não traz vencimentos (sem duplicatas); cadastre à mão se for a prazo.")
            else:
                for l in conciliacao.ler_extrato(arq):
                    if l.data:
                        achou.append(dict(base, descricao=l.descricao or nome, valor=abs(l.valor), data=l.data))
            contas += achou
        except Exception as e:  # noqa: BLE001
            avisos.append(f"{nome}: {str(e).splitlines()[0]}")
    return [_limpar(c) for c in contas], avisos


def exportar(destino: str, itens: list[dict]) -> str:
    import ferramenta_simples as F
    a = F.Aba("Vencimentos", ["Vencimento", "Tipo", "Descrição", "Valor (R$)", "Situação", "Pago em", "Categoria",
                              "Centro de custo", "Contato", "Linha digitável", "Observação"], [])
    for x in itens:
        sit, cor = situacao(x)
        a.add([_data(x["data"]), TIPOS[x["tipo"]], x["descricao"], x["valor"], sit, _data(x["pago"]) if x["pago"] else None,
               x["categoria"], x["centro"], x["contato"], x["linha"], x["obs"]], cor)
    soma = sum(x["valor"] or 0 for x in itens if x["tipo"] == "pagar" and aberto(x))
    r = F.Resultado(f"{len(itens)} conta(s). A pagar em aberto: R$ {F.br(soma)}.", [a])
    return F.para_pdf(r, destino, "Agenda de vencimentos") if destino.lower().endswith(".pdf") else \
        F.para_excel(r, destino, "Agenda de vencimentos")


def situacao(x: dict) -> tuple[str, str | None]:
    if x["pago"]:
        return {"pagar": "Paga", "receber": "Recebida", "lembrete": "Feito"}[x["tipo"]], "ok"
    d = dias(x)
    if d < 0:
        return f"Vencida há {-d} dia(s)", "erro"
    if d == 0:
        return "Vence HOJE", "erro"
    if d <= 7:
        return "Vence amanhã" if d == 1 else f"Em {d} dias", "aviso"
    return f"Em {d} dias", None


# ------------------------------------------------------------------ avisos no sino
def _verificar() -> list[dict]:
    lim = notificacoes.preferencias()["dias"]
    out = []
    for x in listar():
        if not aberto(x):
            continue
        d = dias(x)
        if d > (x.get("avisar") or lim):
            continue
        marco = "vencida" if d < 0 else str(d)
        rot = {"pagar": "Conta a pagar", "receber": "Conta a receber", "lembrete": "Lembrete"}[x["tipo"]]
        out.append({"tipo": "vencimento", "titulo": f"{rot} {notificacoes.texto_prazo(d)}",
                    "texto": " — ".join(t for t in (x["descricao"], texto_valor(x["valor"]),
                                                    _data(x["data"]).strftime("%d/%m/%Y")) if t),
                    "chave": x.get("tela") or "vencimentos", "arg": x["id"], "urgente": d <= 1 and x["tipo"] != "receber",
                    "id_unico": f"venc:{x['id']}:{x['data']}:{marco}"})
    return out


notificacoes.registrar_verificador("vencimentos", _verificar)
