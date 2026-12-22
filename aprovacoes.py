"""Fluxo de aprovação de documentos: quem envia escolhe os aprovadores; cada um aprova ou recusa; tudo fica registrado.

Cada pedido é uma pasta em <pasta de dados>/aprovacoes/<id>/ com o documento original e o andamento (pedido.json).
Com a pasta da equipe, funciona entre computadores. A identidade é o usuário do Windows (ou a conta interna do correio).
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil

import config
import guardados
import notificacoes
from ferramenta_simples import ErroFuncao


def raiz() -> str:
    p = os.path.join(config.pasta_dados(), "aprovacoes")
    os.makedirs(p, exist_ok=True)
    return p


def eu() -> str:
    c = config.ler().get("nome_aprovacao")
    if c:
        return c
    try:
        import correio
        x = next((c for c in correio.contas() if c.get("tipo") == "interno"), None)
        if x and x.get("nome"):
            return x["nome"]
    except Exception:  # noqa: BLE001
        pass
    return os.environ.get("USERNAME", "Eu")


def definir_nome(n: str) -> None:
    n = " ".join(n.split())
    if len(n) < 2:
        raise ErroFuncao("Digite seu nome.")
    config.gravar(nome_aprovacao=n)
    _registrar_pessoa(n)


def _registrar_pessoa(n: str) -> None:
    def f(lst):
        if n not in lst:
            lst.append(n)
    guardados.mudar("pessoas", f)


def pessoas() -> list[str]:
    nomes = set(guardados.ler("pessoas"))
    try:
        import correio_interno
        nomes |= {u["nome"] for u in correio_interno.usuarios() if u.get("nome")}
    except Exception:  # noqa: BLE001
        pass
    return sorted(nomes, key=str.lower)


def _igual(a: str, b: str) -> bool:
    import leitura
    return leitura.norm(a) == leitura.norm(b)


def _arq(ident: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{12}", ident):
        raise ErroFuncao("Pedido inválido.")
    return os.path.join(raiz(), ident, "pedido.json")


def ler(ident: str) -> dict:
    import cripto
    try:
        return cripto.ler_json(_arq(ident))
    except cripto.PrecisaSenha:
        raise
    except (OSError, ValueError):
        raise ErroFuncao("Este pedido não existe mais.") from None


def _gravar(p: dict) -> None:
    import cripto
    cripto.gravar_json(_arq(p["id"]), p)


def documento(p: dict) -> str:
    return os.path.join(raiz(), p["id"], os.path.basename(p["arquivo"]))


def enviar(arquivo: str, aprovadores: list[str], assunto: str, recado: str = "", em_ordem: bool = True, prazo: str = "",
           valor: float | None = None) -> dict:
    import historico
    if not os.path.isfile(arquivo):
        raise ErroFuncao("Escolha o documento que precisa de aprovação.")
    ap = list(dict.fromkeys(" ".join(a.split()) for a in aprovadores if a.strip()))
    if not ap:
        raise ErroFuncao("Escolha pelo menos uma pessoa para aprovar.")
    if len(ap) == 1 and _igual(ap[0], eu()):
        raise ErroFuncao("Você não pode ser o único aprovador do seu próprio pedido.")
    ident = guardados.novo_id()
    pasta = os.path.join(raiz(), ident)
    os.makedirs(pasta)
    nome = os.path.basename(arquivo)
    shutil.copy2(arquivo, os.path.join(pasta, nome))
    for a in ap + [eu()]:
        _registrar_pessoa(a)
    p = {"id": ident, "assunto": assunto.strip() or os.path.splitext(nome)[0], "arquivo": nome, "hash": historico.sha256(arquivo),
         "de": eu(), "recado": recado.strip(), "em_ordem": em_ordem, "prazo": prazo, "valor": valor,
         "quando": dt.datetime.now().isoformat(timespec="seconds"), "cancelado": False,
         "passos": [{"quem": a, "decisao": "", "quando": "", "recado": ""} for a in ap]}
    _gravar(p)
    historico.registrar("Aprovação: enviada", [arquivo], f"{p['assunto']} → {', '.join(ap)}")
    return p


def estado(p: dict) -> str:
    if p.get("cancelado"):
        return "Cancelado"
    ds = [s["decisao"] for s in p["passos"]]
    return "Recusado" if "recusado" in ds else "Aprovado" if all(d == "aprovado" for d in ds) else "Em análise"


def da_vez(p: dict) -> list[str]:
    if estado(p) != "Em análise":
        return []
    f = [s["quem"] for s in p["passos"] if not s["decisao"]]
    return f[:1] if p["em_ordem"] else f


def listar() -> list[dict]:
    out = []
    for n in os.listdir(raiz()):
        if re.fullmatch(r"[0-9a-f]{12}", n):
            try:
                out.append(ler(n))
            except ErroFuncao:
                continue
    return sorted(out, key=lambda p: p["quando"], reverse=True)


def decidir(ident: str, aprovar: bool, recado: str = "") -> dict:
    import historico
    with config.trava("aprovacoes"):
        p = ler(ident)
        if not any(_igual(q, eu()) for q in da_vez(p)):
            e = estado(p)
            raise ErroFuncao(f"Este pedido já está como «{e}»." if e != "Em análise" else f"Ainda não é a sua vez. Agora é com "
                             f"{', '.join(da_vez(p))}.")
        if not aprovar and not recado.strip():
            raise ErroFuncao("Para recusar, escreva o motivo: ajuda quem enviou a corrigir.")
        if historico.sha256(documento(p)) != p["hash"]:
            raise ErroFuncao("O documento guardado foi ALTERADO depois do envio. Não aprove: peça um novo envio.")
        s = next(s for s in p["passos"] if not s["decisao"] and _igual(s["quem"], eu()))
        s.update(decisao="aprovado" if aprovar else "recusado", quando=dt.datetime.now().isoformat(timespec="seconds"),
                 recado=recado.strip(), computador=os.environ.get("COMPUTERNAME", ""), usuario=os.environ.get("USERNAME", ""))
        _gravar(p)
    historico.registrar("Aprovação: " + s["decisao"], [documento(p)], f"{p['assunto']} — {eu()}" + (f": {recado}" if recado else ""))
    return p


def cancelar(ident: str) -> None:
    with config.trava("aprovacoes"):
        p = ler(ident)
        if not _igual(p["de"], eu()):
            raise ErroFuncao("Só quem enviou pode cancelar.")
        if estado(p) != "Em análise":
            raise ErroFuncao(f"Este pedido já está como «{estado(p)}».")
        p["cancelado"] = True
        _gravar(p)


def _q(t: str) -> str:
    return dt.datetime.fromisoformat(t).strftime("%d/%m/%Y %H:%M") if t else ""


def comprovante(p: dict, destino: str) -> str:
    """PDF com o documento (se for PDF) + folha final com quem aprovou e quando."""
    import html

    import pymupdf
    e = html.escape
    ls = "".join(f"<tr><td>{e(s['quem'])}</td><td>{ {'aprovado': 'APROVADO', 'recusado': 'RECUSADO'}.get(s['decisao'], 'pendente')}</td>"
                 f"<td>{_q(s['quando'])}</td><td>{e(s['recado'])}</td></tr>" for s in p["passos"])
    h = (f"<h1>Registro de aprovação</h1><p><b>Assunto:</b> {e(p['assunto'])}<br/><b>Documento:</b> {e(p['arquivo'])}<br/>"
         f"<b>Enviado por:</b> {e(p['de'])} em {_q(p['quando'])}<br/><b>Situação:</b> {estado(p).upper()}</p>"
         f"<table><tr><th>Aprovador</th><th>Decisão</th><th>Quando</th><th>Comentário</th></tr>{ls}</table>"
         f"<p class='s'>Código SHA-256 do documento aprovado:<br/>{p['hash']}<br/>Qualquer mudança no documento muda este código. "
         "Registro interno da empresa; não é assinatura digital.</p>")
    css = ("* {font-family:sans-serif;font-size:10px;} h1{font-size:18px;} table{width:100%;border-collapse:collapse;} "
           "td,th{border:1px solid #bbb;padding:5px;text-align:left;} th{background-color:#dbeafe;} .s{color:#555;font-size:8px;margin-top:14px;}")
    d = pymupdf.open()
    if p["arquivo"].lower().endswith(".pdf"):
        with pymupdf.open(documento(p)) as o:
            if not o.needs_pass:
                d.insert_pdf(o)
    pg = d.new_page(width=595, height=842)
    pg.insert_htmlbox(pymupdf.Rect(45, 45, 550, 800), h, css=css)
    d.save(destino, garbage=3, deflate=True)
    return "Comprovante salvo."


def _verificar() -> list[dict]:
    out, m = [], eu()
    for p in listar():
        if any(_igual(q, m) for q in da_vez(p)):
            out.append({"tipo": "aprovacao", "titulo": "Documento esperando a sua aprovação", "texto": f"{p['assunto']} — de {p['de']}",
                        "chave": "aprovacoes", "arg": p["id"], "urgente": True, "id_unico": f"aprov:{p['id']}:vez"})
        if _igual(p["de"], m) and estado(p) in ("Aprovado", "Recusado"):
            out.append({"tipo": "aprovacao", "titulo": f"Seu pedido foi {estado(p).lower()}", "texto": p["assunto"], "chave": "aprovacoes",
                        "arg": p["id"], "id_unico": f"aprov:{p['id']}:{estado(p)}"})
    return out


notificacoes.registrar_verificador("aprovacoes", _verificar)
