"""Usuários e perfis de permissão da equipe (guardados na pasta de dados, valem para todos que a usam).

Cada pessoa é reconhecida pelo usuário do Windows. Quem não está na lista entra com o perfil de visitante.
É uma proteção contra uso por engano dentro da equipe, não contra quem tem acesso total ao computador ou à pasta.
"""
from __future__ import annotations

import os

import config
import guardados
from ferramenta_simples import ErroFuncao

ARQ = "usuarios"
PERFIS = ("Administrador", "Gestor", "Conferente", "Somente leitura", "Personalizado")
EXPLICA = {
    "Administrador": "Tudo, inclusive usuários, segurança e cópias de segurança.",
    "Gestor": "Todas as funções, menos usuários e segurança.",
    "Conferente": "Conferir, comparar e ler; não muda configurações nem documentos da empresa.",
    "Somente leitura": "Só ler, buscar e ver relatórios.",
    "Personalizado": "Só as funções que você marcar.",
}
SO_ADMIN = {"usuarios", "seguranca", "copia_seguranca", "lixeira", "modo_conferir", "atualizar", "agendamentos", "regras", "dados"}
SEMPRE = {"area_trabalho", "inicio", "meu_espaco", "calculadora"}
LEITURA = {"leitor_pdf", "busca", "historico", "relatorio_mensal", "indicadores", "ler_qr", "verificar_assinaturas"}


def _dados() -> dict:
    d = guardados.ler(ARQ, {}) or {}
    d.setdefault("ativo", False)
    d.setdefault("lista", [])
    d.setdefault("visitante", "Somente leitura")
    return d


def login() -> str:
    return os.environ.get("USERNAME", "").strip()


def lista() -> list[dict]:
    return _dados()["lista"]


def ativo() -> bool:
    return bool(_dados()["ativo"])


def atual() -> dict | None:
    eu = login().casefold()
    return next((u for u in lista() if u.get("login", "").casefold() == eu), None)


def perfil_atual() -> str:
    if not ativo():
        return "Administrador"
    u = atual()
    return u["perfil"] if u else _dados()["visitante"]


def setor_atual() -> str:
    u = atual()
    return (u or {}).get("setor") or config.ler().get("setor", "") or ""


def nome_atual() -> str:
    u = atual()
    return (u or {}).get("nome") or login()


def funcoes(perfil: str, personalizadas=None) -> set[str] | None:
    """Conjunto liberado (None = tudo)."""
    if perfil == "Administrador":
        return None
    if perfil == "Gestor":
        import ui_inicio as U
        return {i[0] for _, _, it in U.CATALOGO for i in it} - SO_ADMIN
    if perfil == "Conferente":
        import acesso
        return acesso.padrao() | LEITURA | {"revisar"}
    if perfil == "Somente leitura":
        return set(LEITURA)
    return set(personalizadas or [])


def permitido(chave: str) -> bool:
    d = _dados()
    if not d["ativo"] or chave in SEMPRE:
        return True
    u = atual()
    perfil = u["perfil"] if u else d["visitante"]
    f = funcoes(perfil, (u or {}).get("permitidas"))
    return f is None or chave in f


def sou_admin() -> bool:
    return perfil_atual() == "Administrador"


def _validar(u: dict) -> dict:
    u = {k: (v.strip() if isinstance(v, str) else v) for k, v in u.items()}
    if not u.get("login"):
        raise ErroFuncao("Informe o usuário do Windows da pessoa (o nome com que ela entra no computador).")
    if u.get("perfil") not in PERFIS:
        raise ErroFuncao("Escolha um perfil.")
    if u["perfil"] == "Personalizado" and not u.get("permitidas"):
        raise ErroFuncao("No perfil Personalizado, marque pelo menos uma função.")
    u.setdefault("nome", u["login"])
    u["nome"] = u["nome"] or u["login"]
    return u


def _exigir_admin() -> None:
    if ativo() and not sou_admin():
        raise ErroFuncao("Só um administrador pode mudar usuários e permissões.")


def salvar(u: dict) -> dict:
    _exigir_admin()
    u = _validar(u)

    def f(d):
        d.setdefault("lista", [])
        d.setdefault("ativo", False)
        lst = d["lista"]
        alvo = u["login"].casefold()
        for i, x in enumerate(lst):
            if x.get("id") == u.get("id") or x.get("login", "").casefold() == alvo:
                novo = dict(x, **u)
                novo["id"] = x.get("id") or guardados.novo_id()
                lst[i] = novo
                break
        else:
            lst.append(dict(u, id=u.get("id") or guardados.novo_id()))
        _sobra_admin(d)
    guardados.mudar(ARQ, f, {})
    return next(x for x in lista() if x["login"].casefold() == u["login"].casefold())


def _sobra_admin(d: dict) -> None:
    if d.get("ativo") and not any(x.get("perfil") == "Administrador" for x in d["lista"]):
        raise ErroFuncao("Precisa sobrar pelo menos um administrador.")


def remover(uid: str) -> None:
    _exigir_admin()

    def f(d):
        saiu = [x for x in d.get("lista", []) if x.get("id") == uid]
        if saiu and saiu[0].get("login", "").casefold() == login().casefold() and d.get("ativo"):
            raise ErroFuncao("Você não pode remover a si mesmo enquanto as permissões estão ligadas.")
        d["lista"] = [x for x in d.get("lista", []) if x.get("id") != uid]
        _sobra_admin(d)
    guardados.mudar(ARQ, f, {})


def ligar(visitante: str = "Somente leitura") -> None:
    """Começa a valer. Quem liga precisa estar na lista como administrador (para ninguém ficar trancado para fora)."""
    _exigir_admin()
    if visitante not in PERFIS[1:4]:
        raise ErroFuncao("Perfil de visitante inválido.")
    u = atual()
    if not u or u["perfil"] != "Administrador":
        raise ErroFuncao(f"Antes de ligar, cadastre você mesmo ({login()}) como Administrador.")

    def f(d):
        d["ativo"], d["visitante"] = True, visitante
        d.setdefault("lista", [])
    guardados.mudar(ARQ, f, {})


def desligar() -> None:
    _exigir_admin()
    guardados.mudar(ARQ, lambda d: d.__setitem__("ativo", False), {})


def visitante() -> str:
    return _dados()["visitante"]
