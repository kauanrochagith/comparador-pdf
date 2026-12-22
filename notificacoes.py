"""Central de notificações (somente dentro do app — nada é enviado para fora nem aparece no Windows).

Cada parte do app registra um verificador: uma função que devolve avisos
[{"tipo", "titulo", "texto", "chave" (tela a abrir), "arg", "urgente", "id_unico"}].
O id_unico evita repetir o mesmo aviso (ex.: "boleto 123 vence em 3 dias" aparece uma vez por dia-limite).
Arquivo: %APPDATA%\\ComparadorPDF\\notificacoes.json
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
import uuid

import config

_trava = threading.Lock()
_verificadores: dict[str, callable] = {}

TIPOS = {
    "vencimento": ("Vencimentos de boletos e contas", "▥"),
    "certificado": ("Certificado digital perto de vencer", "⚿"),
    "tarefa": ("Tarefas com prazo e tarefas agendadas", "☑"),
    "prazo": ("Prazos de clientes, contratos e outros cadastros", "⏰"),
    "correio": ("Mensagens novas no correio", "✉"),
    "aprovacao": ("Documentos aguardando aprovação", "✔"),
    "relatorio": ("Relatório mensal pronto", "▲"),
    "atualizacao": ("Nova versão do app", "⟳"),
    "preco": ("Reajuste de preço detectado", "↑"),
    "sistema": ("Avisos do app", "ℹ"),
}


def _arq() -> str:
    return os.path.join(config.pasta_config(), "notificacoes.json")


def _ler() -> dict:
    try:
        with open(_arq(), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d.setdefault("itens", [])
            d.setdefault("vistos", [])
            return d
    except (OSError, ValueError):
        pass
    return {"itens": [], "vistos": []}


def _gravar(d: dict) -> None:
    d["vistos"] = d["vistos"][-3000:]
    d["itens"] = d["itens"][-500:]
    tmp = _arq() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _arq())


def preferencias() -> dict:
    c = config.ler()
    tipos = {t: True for t in TIPOS}
    tipos.update(c.get("notif_tipos", {}))
    return {"tipos": tipos, "dias": int(c.get("notif_dias", 5)), "intervalo_min": int(c.get("notif_intervalo", 10))}


def gravar_preferencias(tipos: dict | None = None, dias: int | None = None, intervalo_min: int | None = None) -> None:
    kw = {}
    if tipos is not None:
        kw["notif_tipos"] = tipos
    if dias is not None:
        kw["notif_dias"] = int(dias)
    if intervalo_min is not None:
        kw["notif_intervalo"] = int(intervalo_min)
    config.gravar(**kw)


def adicionar(tipo: str, titulo: str, texto: str = "", chave: str | None = None, arg: str | None = None,
              urgente: bool = False, id_unico: str | None = None) -> bool:
    """Cria a notificação. Devolve False se já existia (mesmo id_unico) ou se o tipo está desligado."""
    if not preferencias()["tipos"].get(tipo, True):
        return False
    with _trava:
        d = _ler()
        if id_unico and id_unico in d["vistos"]:
            return False
        d["itens"].append({"id": uuid.uuid4().hex[:10], "quando": dt.datetime.now().isoformat(timespec="seconds"),
                           "tipo": tipo, "titulo": titulo, "texto": texto, "chave": chave, "arg": arg,
                           "urgente": bool(urgente), "lida": False})
        if id_unico:
            d["vistos"].append(id_unico)
        _gravar(d)
    return True


def listar(somente_nao_lidas: bool = False) -> list[dict]:
    with _trava:
        itens = _ler()["itens"]
    if somente_nao_lidas:
        itens = [i for i in itens if not i["lida"]]
    return sorted(itens, key=lambda i: i["quando"], reverse=True)


def nao_lidas() -> int:
    return sum(1 for i in listar() if not i["lida"])


def _mudar(func) -> None:
    with _trava:
        d = _ler()
        func(d)
        _gravar(d)


def marcar_lida(ident: str, lida: bool = True) -> None:
    def f(d):
        for i in d["itens"]:
            if i["id"] == ident:
                i["lida"] = lida
    _mudar(f)


def marcar_todas() -> None:
    _mudar(lambda d: [i.update(lida=True) for i in d["itens"]])


def remover(ident: str) -> None:
    _mudar(lambda d: d.update(itens=[i for i in d["itens"] if i["id"] != ident]))


def limpar_lidas() -> None:
    _mudar(lambda d: d.update(itens=[i for i in d["itens"] if not i["lida"]]))


# ------------------------------------------------------------------ verificadores
def registrar_verificador(nome: str, func) -> None:
    _verificadores[nome] = func


def verificar() -> int:
    """Roda todos os verificadores (em segundo plano). Devolve quantas notificações novas surgiram."""
    _carregar_padrao()
    novas = 0
    for nome, func in list(_verificadores.items()):
        try:
            for a in func() or []:
                if adicionar(a.get("tipo", "sistema"), a["titulo"], a.get("texto", ""), a.get("chave"),
                             a.get("arg"), a.get("urgente", False), a.get("id_unico")):
                    novas += 1
        except Exception:  # noqa: BLE001 — um verificador com problema não pode parar os outros
            continue
    return novas


def _dias_ate(data_iso: str) -> int | None:
    try:
        return (dt.date.fromisoformat(data_iso[:10]) - dt.date.today()).days
    except ValueError:
        return None


def texto_prazo(dias: int) -> str:
    if dias < 0:
        return f"venceu há {-dias} dia(s)"
    return {0: "vence HOJE", 1: "vence amanhã"}.get(dias, f"vence em {dias} dias")


def _tarefas() -> list[dict]:
    import espaco
    lim = preferencias()["dias"]
    out = []
    for t in espaco.ler()["tarefas"]:
        if t.get("feita") or not t.get("prazo"):
            continue
        dias = _dias_ate(t["prazo"])
        if dias is None or dias > lim:
            continue
        marco = "atrasada" if dias < 0 else ("hoje" if dias == 0 else f"{dias}")
        out.append({"tipo": "tarefa", "titulo": f"Tarefa: {texto_prazo(dias)}",
                    "texto": t["texto"], "chave": "meu_espaco", "urgente": dias <= 1,
                    "id_unico": f"tarefa:{t['id']}:{marco}"})
    return out


_cache_cert = {"quando": 0.0, "dados": []}


def _certificados() -> list[dict]:
    """Certificados do Windows (A1 instalado ou A3) que vencem em até 30 dias."""
    if time.time() - _cache_cert["quando"] > 6 * 3600:
        import assinatura_digital
        _cache_cert["dados"] = assinatura_digital.certificados_windows()
        _cache_cert["quando"] = time.time()
    out = []
    for c in _cache_cert["dados"]:
        try:
            venc = dt.datetime.strptime(c["valido_ate"][:10], "%d/%m/%Y").date() \
                if "/" in c["valido_ate"][:10] else dt.date.fromisoformat(c["valido_ate"][:10])
        except ValueError:
            continue
        dias = (venc - dt.date.today()).days
        if dias <= 30:
            faixa = "vencido" if dias < 0 else ("7" if dias <= 7 else "30")
            nome = c["titular"].split(",")[0].replace("CN=", "")
            out.append({"tipo": "certificado", "titulo": f"Certificado digital {texto_prazo(dias)}",
                        "texto": f"{nome} — válido até {venc.strftime('%d/%m/%Y')}. Providencie a renovação.",
                        "chave": "assinar_digital", "urgente": dias <= 7,
                        "id_unico": f"cert:{c['thumbprint']}:{faixa}"})
    return out


_padrao_ok = False


def _carregar_padrao() -> None:
    global _padrao_ok
    if _padrao_ok:
        return
    _padrao_ok = True
    _verificadores.setdefault("tarefas", _tarefas)
    _verificadores.setdefault("certificados", _certificados)
    import importlib
    for mod in ("vencimentos", "correio", "aprovacoes", "relatorio_mensal", "atualizacao", "precos",
                "cadastros", "backup", "recuperacao"):
        try:   # cada módulo registra o seu verificador ao ser importado
            importlib.import_module(mod)
        except ImportError:
            pass
