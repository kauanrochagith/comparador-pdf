"""Fila de processamento: várias conferências pesadas rodando uma depois da outra, sem travar o app.
Dá para pausar, cancelar, tentar de novo e ver o resultado. Se o computador desligar, o que estava rodando volta para a fila."""
from __future__ import annotations

import datetime as dt
import os
import threading

import config
import guardados
from ferramenta_simples import ErroFuncao

ARQ = "fila"
_tr = threading.Lock()
_estado = {"thread": None, "rodando": None, "cancelar": set()}
FIM = ("Concluída", "Com problemas", "Erro", "Cancelada")


def _agora() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def pasta_saida() -> str:
    p = config.ler().get("pasta_fila") or os.path.join(os.path.expanduser("~"), "Documents", "GoDocs", "Fila")
    return p


def definir_pasta(p: str) -> None:
    if not p:
        raise ErroFuncao("Escolha uma pasta.")
    os.makedirs(p, exist_ok=True)
    config.gravar(pasta_fila=p)


def listar() -> list[dict]:
    return guardados.ler(ARQ, [], local=True)


def pausada() -> bool:
    return bool(config.ler().get("fila_pausada"))


def adicionar(chave: str, dados: dict, nome: str = "", formato: str = ".xlsx", iniciar: bool = True) -> dict:
    from ui_inicio import TITULOS
    it = {"id": guardados.novo_id(), "chave": chave, "nome": nome or TITULOS.get(chave, chave), "dados": dados, "formato": formato,
          "estado": "Na fila", "criado": _agora(), "inicio": "", "fim": "", "resultado": "", "saida": "", "tentativas": 0}
    guardados.mudar(ARQ, lambda lst: lst.append(it), [], local=True)
    if iniciar:
        garantir()
    return it


def _mudar(ident: str, **kw) -> None:
    def f(lst):
        for x in lst:
            if x["id"] == ident:
                x.update(kw)
    guardados.mudar(ARQ, f, [], local=True)


def recuperar_interrompidas() -> int:
    """Ao abrir o app: o que estava «Rodando» quando o app fechou (ou faltou luz) volta para a fila."""
    n = [0]

    def f(lst):
        for x in lst:
            if x["estado"] == "Rodando":
                x["estado"], x["resultado"] = "Na fila", "Interrompida (o app fechou no meio): vai rodar de novo."
                n[0] += 1
    guardados.mudar(ARQ, f, [], local=True)
    return n[0]


def pausar() -> None:
    config.gravar(fila_pausada=True)


def continuar() -> None:
    config.gravar(fila_pausada=False)
    garantir()


def cancelar(ident: str) -> None:
    it = next((x for x in listar() if x["id"] == ident), None)
    if not it or it["estado"] in FIM:
        return
    if it["estado"] == "Rodando":
        _estado["cancelar"].add(ident)          # termina o passo atual e descarta o resultado
        _mudar(ident, resultado="Cancelando… (termina o passo atual e descarta)")
    else:
        _mudar(ident, estado="Cancelada", fim=_agora(), resultado="Cancelada antes de começar.")


def tentar_de_novo(ident: str) -> None:
    _mudar(ident, estado="Na fila", inicio="", fim="", resultado="", saida="")
    garantir()


def remover(ids) -> None:
    ids = set(ids)
    guardados.mudar(ARQ, lambda lst: lst.__setitem__(slice(None), [x for x in lst if x["id"] not in ids or x["estado"] == "Rodando"]),
                    [], local=True)


def limpar_concluidas() -> None:
    guardados.mudar(ARQ, lambda lst: lst.__setitem__(slice(None), [x for x in lst if x["estado"] not in FIM]), [], local=True)


def rodar_uma() -> dict | None:
    """Pega a próxima da fila e roda (usado pelo trabalhador e nos testes)."""
    import agendamentos
    with _tr:
        prox = next((x for x in listar() if x["estado"] == "Na fila"), None)
        if prox is None:
            return None
        _mudar(prox["id"], estado="Rodando", inicio=_agora(), tentativas=prox.get("tentativas", 0) + 1)
        _estado["rodando"] = prox["id"]
    saida = os.path.join(pasta_saida(), f"{prox['chave']}_{dt.datetime.now():%Y-%m-%d_%H%M%S}_{prox['id'][:4]}{prox['formato']}")
    try:
        r = agendamentos.rodar(prox["chave"], prox["dados"], saida)
        estado = "Com problemas" if r.problemas else "Concluída"
        res, arq = r.resumo.splitlines()[0], saida
    except Exception as e:  # noqa: BLE001
        estado, res, arq = "Erro", str(e).splitlines()[0] if str(e) else type(e).__name__, ""
    if prox["id"] in _estado["cancelar"]:
        _estado["cancelar"].discard(prox["id"])
        if arq and os.path.isfile(arq):
            try:
                os.remove(arq)
            except OSError:
                pass
        estado, res, arq = "Cancelada", "Cancelada durante a execução (resultado descartado).", ""
    _mudar(prox["id"], estado=estado, fim=_agora(), resultado=res, saida=arq)
    _estado["rodando"] = None
    try:
        import notificacoes
        notificacoes.adicionar("tarefa", f"Fila: {prox['nome']}", f"{estado}: {res}", "fila", prox["id"], estado in ("Erro",),
                               f"fila:{prox['id']}:{prox.get('tentativas', 0)}")
    except Exception:  # noqa: BLE001
        pass
    return next((x for x in listar() if x["id"] == prox["id"]), None)


def _trabalhar():
    try:
        while not pausada() and rodar_uma() is not None:
            pass
    finally:
        _estado["thread"] = None


def garantir() -> None:
    """Liga o trabalhador (uma linha de execução só) se houver coisa na fila e ela não estiver pausada."""
    t = _estado["thread"]
    if t is not None and t.is_alive():
        return
    if pausada() or not any(x["estado"] == "Na fila" for x in listar()):
        return
    t = threading.Thread(target=_trabalhar, daemon=True, name="GoDocs-fila")
    _estado["thread"] = t
    t.start()


def ocupada() -> bool:
    t = _estado["thread"]
    return t is not None and t.is_alive()


# ------------------------------------------------------------------ tela
def por_na_fila(pagina) -> None:
    """Botão «Pôr na fila» das telas de função."""
    from tkinter import messagebox
    try:
        v = pagina.valores()
    except ErroFuncao as e:
        messagebox.showwarning("GoDocs", str(e), parent=pagina)
        return
    it = adicionar(pagina.f.chave, v)
    n = sum(1 for x in listar() if x["estado"] in ("Na fila", "Rodando"))
    pagina.status.set(f"«{it['nome']}» entrou na fila ({n} na fila). Acompanhe em «Fila de processamento».")


def tela(pai, status):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    import ferramenta_simples as F
    pg = ttk.Frame(pai, padding=14)
    tk.Label(pg, text="Fila de processamento", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    tk.Label(pg, text="Nas telas de conferência, clique em «Pôr na fila» para rodar depois, uma de cada vez, enquanto você faz outra "
             "coisa. Os resultados vão para a pasta abaixo.", fg="#475569", anchor="w", wraplength=1050, justify="left").pack(fill="x")
    lp = ttk.Frame(pg)
    lp.pack(fill="x", pady=(8, 4))
    v_pasta = tk.StringVar(value=pasta_saida())
    ttk.Label(lp, text="Resultados em:").pack(side="left")
    ttk.Entry(lp, textvariable=v_pasta, width=70, state="readonly").pack(side="left", padx=6)

    def mudar_pasta():
        p = filedialog.askdirectory(parent=pg, title="Pasta dos resultados da fila")
        if p:
            definir_pasta(p)
            v_pasta.set(p)
    ttk.Button(lp, text="Mudar…", command=mudar_pasta).pack(side="left")
    estado_lbl = tk.Label(lp, font=("Segoe UI", 10, "bold"))
    estado_lbl.pack(side="right")
    tv = F.arvore(pg, ["Tarefa", "Situação", "Entrou", "Começou", "Terminou", "Resultado"], {0: 200, 1: 110, 2: 120, 3: 120, 4: 120, 5: 520},
                  14)
    tv.configure(selectmode="extended")
    for n, cor in (("Rodando", "#dbeafe"), ("Erro", "#fee2e2"), ("Com problemas", "#fef3c7"), ("Concluída", "#dcfce7"),
                   ("Cancelada", "#f1f5f9")):
        tv.tag_configure(n, background=cor)

    def hm(iso):
        return iso[5:16].replace("T", " ").replace("-", "/") if iso else ""

    def atualizar():
        sel = set(tv.selection())
        tv.delete(*tv.get_children())
        lst = listar()
        for x in lst:
            tv.insert("", "end", iid=x["id"], tags=(x["estado"],), values=(x["nome"], x["estado"], hm(x["criado"]), hm(x["inicio"]),
                                                                          hm(x["fim"]), x["resultado"]))
        tv.selection_set([i for i in sel if tv.exists(i)])
        na = sum(1 for x in lst if x["estado"] == "Na fila")
        estado_lbl.config(text=("⏸ Pausada" if pausada() else ("▶ Trabalhando" if ocupada() else "● Parada")) + f" — {na} esperando",
                          fg="#b45309" if pausada() else "#15803d" if ocupada() else "#475569")
        btn_p.config(text="Continuar" if pausada() else "Pausar")

    def sel():
        return list(tv.selection())

    def pausar_continuar():
        continuar() if pausada() else pausar()
        atualizar()

    def abrir():
        for i in sel()[:3]:
            x = next((x for x in listar() if x["id"] == i), None)
            if x and x.get("saida") and os.path.isfile(x["saida"]):
                os.startfile(x["saida"])  # noqa: S606
            elif x:
                messagebox.showinfo("GoDocs", f"«{x['nome']}» ainda não tem resultado.", parent=pg)

    b = ttk.Frame(pg)
    b.pack(fill="x", pady=(8, 0))
    btn_p = ttk.Button(b, text="Pausar", command=pausar_continuar, style="Grande.TButton")
    btn_p.pack(side="left")
    ttk.Button(b, text="Cancelar", command=lambda: ([cancelar(i) for i in sel()], atualizar())).pack(side="left", padx=6)
    ttk.Button(b, text="Tentar de novo", command=lambda: ([tentar_de_novo(i) for i in sel()], atualizar())).pack(side="left")
    ttk.Button(b, text="Remover", command=lambda: (remover(sel()), atualizar())).pack(side="left", padx=6)
    ttk.Button(b, text="Abrir resultado", command=abrir).pack(side="right")
    ttk.Button(b, text="Limpar terminadas", command=lambda: (limpar_concluidas(), atualizar())).pack(side="right", padx=6)
    tv.bind("<Double-1>", lambda e: abrir())

    def ciclo():
        if not pg.winfo_exists():
            return
        if pg.winfo_viewable():
            atualizar()
        pg.after(1000, ciclo)
    pg.tv, pg.atualizar, pg.pausar_continuar = tv, atualizar, pausar_continuar
    atualizar()
    pg.after(1000, ciclo)
    return pg


AJUDA = """
@fila
P: Roda várias conferências pesadas (muitas notas, pastas grandes) uma depois da outra, sem você precisar esperar na frente da tela.
1. Abra a função, preencha como sempre e clique em «Pôr na fila» (no rodapé, ao lado de «Agendar…»).
2. Repita para outras conferências. Elas rodam uma de cada vez.
3. Acompanhe aqui. Dois cliques abrem o resultado. O sino avisa quando cada uma termina.
D: Se o app fechar ou faltar luz no meio, o que estava rodando volta para a fila quando o app abrir de novo.
D: «Cancelar» numa tarefa que já está rodando termina o passo atual e descarta o resultado.
- Resultados em: Pasta onde cada resultado é salvo em Excel.
- Pausar: Não começa a próxima (a que está rodando termina). «Continuar» volta a andar.
- Cancelar: Tira da fila as selecionadas.
- Tentar de novo: Põe de volta na fila as que deram erro ou foram canceladas.
- Remover: Apaga as selecionadas da lista (o resultado salvo continua na pasta).
- Limpar terminadas: Tira da lista tudo o que já terminou.
- Abrir resultado: Abre o Excel gerado.
"""
