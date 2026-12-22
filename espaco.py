"""Espaço pessoal do usuário: ícones da área de trabalho, fixados na barra, papel de parede, notas, tarefas,
funções mais usadas. Fica em %APPDATA%\\ComparadorPDF\\espaco.json (só deste usuário, neste computador)."""
from __future__ import annotations

import copy
import json
import os
import threading
import time
import uuid

import config

_trava = threading.Lock()

ICONES_PADRAO = [
    ("funcao", "inicio", "Todas as funções"), ("funcao", "correio", "Correio"),
    ("funcao", "editor_texto", "Documento de texto"), ("funcao", "planilha", "Planilha"),
    ("funcao", "apresentacao", "Apresentação"), ("funcao", "calculadora", "Calculadora"),
    ("funcao", "comparar", "Comparar documentos"), ("funcao", "pedidos", "Conferir pedidos e notas"),
    ("funcao", "vencimentos", "Agenda de vencimentos"), ("funcao", "meu_espaco", "Meu espaço"),
]

PADRAO = {
    "nome": "",
    "papel_parede": "capa",          # "capa", caminho de imagem ou cor "#rrggbb"
    "cor_destaque": "#6d28d9",
    "tamanho_icone": 56,
    "clique_simples": False,         # abrir ícones com um clique em vez de dois
    "icones": [],
    "fixados": ["correio", "editor_texto", "planilha", "calculadora"],
    "widgets": {"relogio": True, "vencimentos": True, "tarefas": True},
    "notas": [],
    "tarefas": [],
    "uso": {},                       # chave -> [quantidade, último uso]
    "arquivos_recentes": [],
    "dicas_vistas": False,
}


def _arq() -> str:
    return os.path.join(config.pasta_config(), "espaco.json")


def _novo_id() -> str:
    return uuid.uuid4().hex[:10]


def _padrao() -> dict:
    d = copy.deepcopy(PADRAO)
    d["nome"] = os.environ.get("USERNAME", "")
    col = 0
    for i, (tipo, alvo, nome) in enumerate(ICONES_PADRAO):
        d["icones"].append({"id": _novo_id(), "tipo": tipo, "alvo": alvo, "nome": nome,
                            "col": col, "lin": i % 7})
        if i % 7 == 6:
            col += 1
    return d


def ler() -> dict:
    with _trava:
        try:
            with open(_arq(), encoding="utf-8") as f:
                d = json.load(f)
            if not isinstance(d, dict):
                raise ValueError
        except (OSError, ValueError):
            d = None
    if d is None:       # primeira vez (ou arquivo estragado): grava o padrão para os ids ficarem fixos
        d = _padrao()
        try:
            gravar(d)
        except OSError:
            pass
        return d
    base = _padrao() if "icones" not in d else copy.deepcopy(PADRAO)
    base.update(d)
    for k, v in PADRAO["widgets"].items():
        base["widgets"].setdefault(k, v)
    return base


def gravar(d: dict) -> None:
    with _trava:
        tmp = _arq() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _arq())


def alterar(**valores) -> dict:
    d = ler()
    d.update(valores)
    gravar(d)
    return d


# ------------------------------------------------------------------ ícones da área de trabalho
def _vaga(icones: list, linhas: int = 7) -> tuple[int, int]:
    ocup = {(i.get("col", 0), i.get("lin", 0)) for i in icones}
    col = 0
    while True:
        for lin in range(linhas):
            if (col, lin) not in ocup:
                return col, lin
        col += 1


def adicionar_icone(tipo: str, alvo: str, nome: str, linhas: int = 7) -> dict:
    d = ler()
    for i in d["icones"]:
        if i["tipo"] == tipo and i["alvo"] == alvo:
            return i
    col, lin = _vaga(d["icones"], linhas)
    ic = {"id": _novo_id(), "tipo": tipo, "alvo": alvo, "nome": nome, "col": col, "lin": lin}
    d["icones"].append(ic)
    gravar(d)
    return ic


def remover_icone(ident: str) -> None:
    d = ler()
    d["icones"] = [i for i in d["icones"] if i["id"] != ident]
    gravar(d)


def alterar_icone(ident: str, **valores) -> None:
    d = ler()
    for i in d["icones"]:
        if i["id"] == ident:
            if "col" in valores and "lin" in valores:     # posição ocupada: troca de lugar
                for o in d["icones"]:
                    if o is not i and o.get("col") == valores["col"] and o.get("lin") == valores["lin"]:
                        o["col"], o["lin"] = i.get("col", 0), i.get("lin", 0)
            i.update(valores)
    gravar(d)


def organizar_icones(linhas: int = 7, por: str = "nome") -> None:
    d = ler()
    chave = (lambda i: i["nome"].lower()) if por == "nome" else (lambda i: (i["tipo"], i["nome"].lower()))
    for n, i in enumerate(sorted(d["icones"], key=chave)):
        i["col"], i["lin"] = n // linhas, n % linhas
    gravar(d)


def esta_na_area(tipo: str, alvo: str) -> bool:
    return any(i["tipo"] == tipo and i["alvo"] == alvo for i in ler()["icones"])


# ------------------------------------------------------------------ barra de tarefas
def fixar(chave: str, sim: bool = True) -> None:
    d = ler()
    if sim and chave not in d["fixados"]:
        d["fixados"].append(chave)
    elif not sim and chave in d["fixados"]:
        d["fixados"].remove(chave)
    gravar(d)


# ------------------------------------------------------------------ uso (mais usadas / recentes)
def registrar_uso(chave: str) -> None:
    if chave in ("area_trabalho",):
        return
    d = ler()
    n, _ = d["uso"].get(chave, [0, 0])
    d["uso"][chave] = [n + 1, time.time()]
    gravar(d)


def mais_usadas(n: int = 8) -> list[str]:
    uso = ler()["uso"]
    return [k for k, _ in sorted(uso.items(), key=lambda kv: (-kv[1][0], -kv[1][1]))][:n]


def recentes(n: int = 8) -> list[str]:
    uso = ler()["uso"]
    return [k for k, _ in sorted(uso.items(), key=lambda kv: -kv[1][1])][:n]


def arquivo_recente(caminho: str) -> None:
    d = ler()
    lst = [c for c in d["arquivos_recentes"] if c != caminho]
    d["arquivos_recentes"] = [caminho] + lst[:19]
    gravar(d)


# ------------------------------------------------------------------ tarefas e notas
def adicionar_tarefa(texto: str, prazo: str = "") -> dict:
    d = ler()
    t = {"id": _novo_id(), "texto": texto, "feita": False, "prazo": prazo, "criada": time.strftime("%Y-%m-%d")}
    d["tarefas"].append(t)
    gravar(d)
    return t


def alterar_tarefa(ident: str, **valores) -> None:
    d = ler()
    for t in d["tarefas"]:
        if t["id"] == ident:
            t.update(valores)
    gravar(d)


def remover_tarefa(ident: str) -> None:
    d = ler()
    d["tarefas"] = [t for t in d["tarefas"] if t["id"] != ident]
    gravar(d)


CORES_NOTA = ["#fef08a", "#bbf7d0", "#bfdbfe", "#fbcfe8", "#fed7aa"]


def adicionar_nota(texto: str = "", x: int = 300, y: int = 120) -> dict:
    d = ler()
    n = {"id": _novo_id(), "texto": texto, "cor": CORES_NOTA[len(d["notas"]) % len(CORES_NOTA)], "x": x, "y": y}
    d["notas"].append(n)
    gravar(d)
    return n


def alterar_nota(ident: str, **valores) -> None:
    d = ler()
    for n in d["notas"]:
        if n["id"] == ident:
            n.update(valores)
    gravar(d)


def remover_nota(ident: str) -> None:
    d = ler()
    d["notas"] = [n for n in d["notas"] if n["id"] != ident]
    gravar(d)
