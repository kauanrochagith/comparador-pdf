"""Modo «só conferir»: com senha, deixa abertas só as funções escolhidas (bom para computador compartilhado).

Protege contra uso por engano; não é uma barreira contra alguém com acesso total ao computador.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

import config
from ferramenta_simples import ErroFuncao

SEMPRE = {"area_trabalho", "inicio", "modo_conferir"}
_sessao = {"liberado": False}


def _h(senha: str, sal: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(sal), 200_000).hex()


def _cfg() -> dict:
    return config.ler().get("acesso") or {}


def ligado() -> bool:
    return bool(_cfg().get("ligado"))


def padrao() -> set[str]:
    """Funções que só leem e conferem, sem mudar documento nem configuração."""
    import ui_inicio as U
    cats = {"Comparar e conferir", "Fiscal e financeiro", "Compras"}
    return {i[0] for c, _, it in U.CATALOGO if c in cats for i in it} | {"leitor_pdf", "calculadora", "verificar_assinaturas", "busca", "ler_qr"}


def permitidas() -> set[str]:
    p = _cfg().get("permitidas")
    return set(p) if p is not None else padrao()


def permitido(chave: str) -> bool:
    return not ligado() or _sessao["liberado"] or chave in SEMPRE or chave in permitidas()


def confere(senha: str) -> bool:
    c = _cfg()
    return bool(c.get("hash")) and hmac.compare_digest(_h(senha, c["sal"]), c["hash"])


def liberar(senha: str) -> bool:
    """Libera tudo até fechar o app (ou até «bloquear»)."""
    if confere(senha):
        _sessao["liberado"] = True
        return True
    return False


def bloquear() -> None:
    _sessao["liberado"] = False


def ligar(senha: str, repetir: str, permitidas_: set[str]) -> None:
    if len(senha) < 4:
        raise ErroFuncao("Use uma senha com pelo menos 4 caracteres.")
    if senha != repetir:
        raise ErroFuncao("As duas senhas estão diferentes.")
    if not permitidas_:
        raise ErroFuncao("Deixe pelo menos uma função liberada.")
    sal = secrets.token_hex(16)
    config.gravar(acesso={"ligado": True, "sal": sal, "hash": _h(senha, sal), "permitidas": sorted(permitidas_)})
    bloquear()


def desligar(senha: str) -> None:
    if not confere(senha):
        raise ErroFuncao("Senha incorreta.")
    config.gravar(acesso={})
    bloquear()


AJUDA = """
@modo_conferir
P: Deixa disponíveis só as funções que você marcar. As outras pedem senha. Serve para computador compartilhado, estagiário ou balcão.
1. Marque as funções que ficam liberadas.
2. Crie uma senha, repita e clique em «Ligar modo só conferir».
3. Para usar tudo de novo por um tempo, clique em «Liberar com senha». Para acabar com o bloqueio, clique em «Desligar».
D: Guarde a senha: o app não consegue mostrá-la depois.
D: É uma proteção contra uso por engano, não contra alguém com acesso total ao computador.
- Marcar só as de conferência: Volta para a sugestão do app: conferir e ler, sem editar documentos nem mudar configurações.
- Ligar modo só conferir: Começa a bloquear as funções desmarcadas.
- Liberar com senha: Libera tudo até o app ser fechado.
- Bloquear agora: Volta a bloquear sem precisar fechar o app.
- Desligar: Remove o bloqueio e a senha.
"""


def tela(pai, status):
    import tkinter as tk
    from tkinter import messagebox, simpledialog, ttk

    import ui_inicio as U
    from ui_ferramentas import TITULO
    pg = ttk.Frame(pai, padding=14)

    def montar():
        for w in pg.winfo_children():
            w.destroy()
        lig = ligado()
        tk.Label(pg, anchor="w", font=("Segoe UI", 12, "bold"), fg="#b45309" if lig else "#475569",
                 text=("● Modo só conferir LIGADO" + (" (liberado até fechar o app)" if _sessao["liberado"] else "")) if lig else
                 "○ Modo só conferir desligado: todas as funções estão liberadas").pack(fill="x")
        r = ttk.Frame(pg)
        r.pack(side="bottom", fill="x", pady=(8, 0))
        if lig:
            def pede(f, msg):
                s = simpledialog.askstring(TITULO, "Senha:", show="•", parent=pg)
                if s is None:
                    return
                try:
                    if f(s) is False:
                        raise ErroFuncao("Senha incorreta.")
                except ErroFuncao as e:
                    messagebox.showwarning(TITULO, str(e))
                    return
                status.set(msg)
                montar()
            if _sessao["liberado"]:
                ttk.Button(r, text="Bloquear agora", command=lambda: (bloquear(), montar())).pack(side="left")
            else:
                ttk.Button(r, text="Liberar com senha…", style="Grande.TButton", command=lambda: pede(
                    liberar, "Tudo liberado até fechar o app.")).pack(side="left")
            ttk.Button(r, text="Desligar…", command=lambda: pede(desligar, "Modo só conferir desligado.")).pack(side="left", padx=8)
            ttk.Label(pg, text="Funções liberadas sem senha:").pack(anchor="w", pady=(10, 4))
            ls = sorted(U.TITULOS.get(k, k) for k in permitidas())
            tk.Label(pg, text="   •   ".join(ls), wraplength=1000, justify="left", anchor="w", fg="#0f172a").pack(fill="x")
            return
        ttk.Label(pg, text="Marque o que fica liberado sem senha:").pack(anchor="w", pady=(8, 2))
        s1, s2 = tk.StringVar(), tk.StringVar()
        for t, v in (("Senha:", s1), ("Repita:", s2)):
            ttk.Label(r, text=t).pack(side="left")
            ttk.Entry(r, textvariable=v, show="•", width=14).pack(side="left", padx=(4, 10))
        cv = tk.Canvas(pg, highlightthickness=0)
        sb = ttk.Scrollbar(pg, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(fill="both", expand=True)
        f = ttk.Frame(cv)
        cv.create_window(0, 0, window=f, anchor="nw")
        f.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind_all("<MouseWheel>", lambda e: cv.yview_scroll(-e.delta // 120, "units") if cv.winfo_exists() and cv.winfo_viewable() and str(
            e.widget).startswith(str(cv)) else None, add="+")
        marc = padrao()
        vs = {}
        for c, _, itens in U.CATALOGO:
            lf = ttk.LabelFrame(f, text=c, padding=6)
            lf.pack(fill="x", pady=3, padx=(0, 10))
            for i, it in enumerate(x for x in itens if x[0] not in SEMPRE):
                vs[it[0]] = tk.BooleanVar(value=it[0] in marc)
                ttk.Checkbutton(lf, text=it[1], variable=vs[it[0]]).grid(row=i // 4, column=i % 4, sticky="w", padx=(0, 14))
            for k in range(4):
                lf.columnconfigure(k, minsize=235)

        def ok():
            try:
                ligar(s1.get(), s2.get(), {k for k, v in vs.items() if v.get()})
            except ErroFuncao as e:
                messagebox.showwarning(TITULO, str(e))
                return
            status.set("Modo só conferir ligado.")
            montar()
        ttk.Button(r, text="Ligar modo só conferir", style="Grande.TButton", command=ok).pack(side="left")
        ttk.Button(r, text="Marcar só as de conferência", command=lambda: [v.set(k in marc) for k, v in vs.items()]).pack(side="left", padx=8)
        pg.s1, pg.s2, pg.ok = s1, s2, ok
    pg.montar = montar
    montar()
    return pg
