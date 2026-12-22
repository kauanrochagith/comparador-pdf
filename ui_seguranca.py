"""Telas de proteção dos dados: Cópia de segurança, Lixeira, Segurança (senha dos dados e bloqueio) e Usuários.
Também a trava de inatividade e o pedido de senha ao abrir o app."""
from __future__ import annotations

import datetime as dt
import os
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import backup
import bloqueio
import cadastros
import config
import cripto
import ferramenta_simples as F
import usuarios
from ferramenta_simples import ErroFuncao

TITULO = "GoDocs"
AZUL = "#2563eb"


def _quando(iso: str) -> str:
    try:
        return dt.datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return iso or ""


def _tamanho(n) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return ""
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}".replace(".", ",")
        n /= 1024
    return ""


def _titulo(pg, texto, sub=""):
    tk.Label(pg, text=texto, font=("Segoe UI", 13, "bold"), anchor="w", fg="#0f172a").pack(fill="x")
    if sub:
        tk.Label(pg, text=sub, anchor="w", justify="left", fg="#475569", wraplength=1050).pack(fill="x", pady=(0, 8))


def _aviso(e):
    messagebox.showwarning(TITULO, str(e))


# ================================================================== cópia de segurança
def tela_copia(pai, status):
    pg = ttk.Frame(pai, padding=14)
    _titulo(pg, "Cópia de segurança", "Guarda tudo o que o app sabe (histórico, cadastros, regras, revisões, preços, e-mails guardados) "
            "num arquivo .zip. Escolha um pendrive, a rede ou uma pasta sincronizada com a nuvem.")
    p = backup.preferencias()
    lf = ttk.LabelFrame(pg, text="Cópia automática", padding=8)
    lf.pack(fill="x")
    v_pasta, v_freq, v_manter = tk.StringVar(value=p["pasta"]), tk.StringVar(value=p["frequencia"]), tk.StringVar(value=str(p["manter"]))
    ttk.Label(lf, text="Pasta das cópias:").grid(row=0, column=0, sticky="w")
    ttk.Entry(lf, textvariable=v_pasta, width=70).grid(row=0, column=1, sticky="we", padx=6)
    ttk.Button(lf, text="Escolher…", command=lambda: v_pasta.set(filedialog.askdirectory(parent=pg) or v_pasta.get())).grid(row=0, column=2)
    ttk.Label(lf, text="Fazer sozinho:").grid(row=1, column=0, sticky="w", pady=(6, 0))
    l = ttk.Frame(lf)
    l.grid(row=1, column=1, sticky="w", padx=6, pady=(6, 0))
    ttk.Combobox(l, textvariable=v_freq, values=list(backup.FREQUENCIAS), state="readonly", width=12).pack(side="left")
    ttk.Label(l, text="   Guardar as últimas").pack(side="left")
    ttk.Spinbox(l, from_=1, to=365, textvariable=v_manter, width=5).pack(side="left", padx=4)
    ttk.Label(l, text="cópias").pack(side="left")
    info = ttk.Label(lf, foreground="#475569")
    info.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))
    lf.columnconfigure(1, weight=1)

    def mostrar_info():
        q = backup.preferencias()
        info.config(text=("Última cópia automática: " + _quando(q["ultima"])) if q["ultima"] else
                    "A cópia automática é feita quando o app é aberto e chegou a hora.")

    def salvar_pref():
        try:
            backup.gravar_preferencias(pasta=v_pasta.get().strip(), frequencia=v_freq.get(), manter=v_manter.get())
        except backup.ErroCopia as e:
            _aviso(e)
            return False
        status.set("Preferências da cópia de segurança salvas.")
        atualizar()
        return True

    tv_fr = ttk.LabelFrame(pg, text="Cópias guardadas nesta pasta", padding=6)
    tv_fr.pack(fill="both", expand=True, pady=(10, 0))
    tv = F.arvore(tv_fr, ["Data", "Motivo", "Arquivos", "Tamanho", "Computador", "Arquivo"],
                  {0: 130, 1: 140, 2: 80, 3: 90, 4: 130, 5: 330}, 8)
    pg.tv = tv

    def atualizar():
        mostrar_info()
        tv.delete(*tv.get_children())
        for c in backup.copias(v_pasta.get().strip()):
            tv.insert("", "end", iid=c["arquivo"], values=(_quando(c.get("quando")), c.get("motivo", ""), c.get("arquivos", ""),
                                                           _tamanho(c.get("tamanho")), c.get("computador", ""), c["nome"]))

    def agora():
        pasta = v_pasta.get().strip()
        if not pasta:
            pasta = filedialog.askdirectory(parent=pg, title="Onde guardar a cópia?")
            if not pasta:
                return
            v_pasta.set(pasta)
        try:
            c = backup.fazer(pasta, int(v_manter.get() or 10))
        except (backup.ErroCopia, OSError, ValueError) as e:
            _aviso(e)
            return
        status.set(f"Cópia feita: {os.path.basename(c)}")
        atualizar()

    def restaurar():
        sel = tv.selection()
        if not sel:
            arq = filedialog.askopenfilename(parent=pg, title="Escolha a cópia", filetypes=[("Cópia do GoDocs", "*.zip")])
            if not arq:
                return
        else:
            arq = sel[0]
        equipe = False
        if len(backup._origens()) > 1:
            equipe = messagebox.askyesno(TITULO, "Também devolver os dados da PASTA DA EQUIPE?\n\nIsso muda os dados de todos que usam "
                                         "a pasta. Responda «Não» para devolver só os dados deste computador.", parent=pg)
        if not messagebox.askyesno(TITULO, "Os dados atuais serão trocados pelos da cópia escolhida.\n\nAntes, o app guarda uma cópia do "
                                   "estado atual («antes de restaurar»), para você poder desfazer.\n\nContinuar?", parent=pg):
            return
        try:
            r = backup.restaurar(arq, equipe=equipe, pasta_seguranca=v_pasta.get().strip())
        except (backup.ErroCopia, OSError) as e:
            _aviso(e)
            return
        messagebox.showinfo(TITULO, f"Pronto: {r['arquivos']} arquivos devolvidos.\nFeche e abra o app para ver tudo atualizado.\n\n"
                            f"O estado anterior ficou em:\n{r['antes']}", parent=pg)
        status.set("Dados restaurados.")
        atualizar()

    def verificar():
        cons = cripto.verificar([config.pasta_config(), config.pasta_dados()])
        todos = list(dict.fromkeys(cons + cripto.problemas))
        cripto.problemas.clear()
        messagebox.showinfo(TITULO, "Dados conferidos: tudo certo." if not todos else
                            "Encontrei e consertei:\n\n" + "\n".join("• " + t for t in todos), parent=pg)

    bar = ttk.Frame(pg)
    bar.pack(fill="x", pady=(8, 0))
    ttk.Button(bar, text="Fazer cópia agora", style="Grande.TButton", command=agora).pack(side="left")
    ttk.Button(bar, text="Restaurar…", command=restaurar).pack(side="left", padx=6)
    ttk.Button(bar, text="Salvar preferências", command=salvar_pref).pack(side="left")
    ttk.Button(bar, text="Abrir pasta", command=lambda: os.startfile(v_pasta.get()) if os.path.isdir(v_pasta.get()) else None).pack(
        side="left", padx=6)
    ttk.Button(bar, text="Verificar dados agora", command=verificar).pack(side="right")
    v_pasta.trace_add("write", lambda *_: atualizar())
    pg.agora, pg.restaurar, pg.salvar_pref, pg.verificar, pg.atualizar = agora, restaurar, salvar_pref, verificar, atualizar
    pg.v_pasta, pg.v_freq, pg.v_manter = v_pasta, v_freq, v_manter
    atualizar()
    return pg


# ================================================================== lixeira
def _descreve(x: dict) -> str:
    it = x.get("item") or {}
    if "registros" in it:
        return f"{len(it['registros'])} registros do histórico"
    return str(it.get("nome") or it.get("titulo") or it.get("descricao") or it.get("id", ""))


def tela_lixeira(pai, status):
    pg = ttk.Frame(pai, padding=14)
    _titulo(pg, "Lixeira", "O que foi excluído dos cadastros e do histórico fica aqui por 90 dias. Selecione e clique em «Recuperar».")
    tv = F.arvore(pg, ["Excluído em", "De onde", "Item", "Por quem"], {0: 130, 1: 220, 2: 440, 3: 140}, 16)
    tv.configure(selectmode="extended")
    cont = ttk.Label(pg, foreground="#475569")
    cont.pack(anchor="w", pady=(4, 0))

    def atualizar():
        tv.delete(*tv.get_children())
        lst = cadastros.lixeira()
        for x in lst:
            tv.insert("", "end", iid=x["id"], values=(_quando(x["quando"]), x.get("nome_origem", ""), _descreve(x), x.get("quem", "")))
        cont.config(text=f"{len(lst)} itens na lixeira." if lst else "A lixeira está vazia.")

    def recuperar():
        sel = tv.selection()
        if not sel:
            messagebox.showinfo(TITULO, "Selecione o que quer recuperar.", parent=pg)
            return
        avisos = cadastros.restaurar(sel)
        status.set(f"{len(sel) - len(avisos)} itens recuperados.")
        if avisos:
            messagebox.showwarning(TITULO, "\n".join(avisos), parent=pg)
        atualizar()

    def apagar(tudo=False):
        sel = None if tudo else tv.selection()
        if not tudo and not sel:
            return
        if not messagebox.askyesno(TITULO, ("Apagar DE VEZ tudo o que está na lixeira?" if tudo else
                                            f"Apagar de vez {len(sel)} itens?") + "\n\nDepois não dá para recuperar.", parent=pg):
            return
        cadastros.esvaziar_lixeira(sel)
        status.set("Lixeira esvaziada." if tudo else "Itens apagados de vez.")
        atualizar()

    bar = ttk.Frame(pg)
    bar.pack(fill="x", pady=(8, 0))
    ttk.Button(bar, text="Recuperar", style="Grande.TButton", command=recuperar).pack(side="left")
    ttk.Button(bar, text="Apagar de vez", command=apagar).pack(side="left", padx=6)
    ttk.Button(bar, text="Esvaziar lixeira", command=lambda: apagar(True)).pack(side="right")
    ttk.Button(bar, text="Atualizar", command=atualizar).pack(side="right", padx=6)
    pg.tv, pg.atualizar, pg.recuperar, pg.apagar = tv, atualizar, recuperar, apagar
    pg.bind("<Map>", lambda e: atualizar() if e.widget is pg else None)
    atualizar()
    return pg


# ================================================================== segurança
def tela_seguranca(pai, status):
    pg = ttk.Frame(pai, padding=14)
    _titulo(pg, "Segurança", "Proteja os dados do app com senha e bloqueie a tela quando ninguém estiver usando.")
    corpo = ttk.Frame(pg)
    corpo.pack(fill="both", expand=True)

    def montar():
        for w in corpo.winfo_children():
            w.destroy()
        pasta = config.pasta_dados()
        prot = cripto.protegida(pasta)
        lf = ttk.LabelFrame(corpo, text="Senha dos dados (criptografia)", padding=10)
        lf.pack(fill="x")
        tk.Label(lf, anchor="w", font=("Segoe UI", 11, "bold"), fg="#15803d" if prot else "#b45309",
                 text=("● Dados protegidos por senha" if prot else "○ Dados sem senha") + f"   —   {pasta}").pack(fill="x")
        tk.Label(lf, anchor="w", justify="left", wraplength=1000, fg="#475569", text=(
            "Os arquivos do histórico, cadastros, regras e revisões ficam embaralhados (AES-256). Sem a senha, ninguém consegue lê-los, "
            "nem abrindo a pasta. Se a pasta for da equipe, todos usam a mesma senha.\n"
            "ATENÇÃO: se a senha for esquecida, os dados não podem ser recuperados. Guarde-a num lugar seguro.")).pack(fill="x", pady=(2, 8))
        l = ttk.Frame(lf)
        l.pack(fill="x")
        s1, s2, lem = tk.StringVar(), tk.StringVar(), tk.BooleanVar(value=False)
        if not prot:
            for t, v in (("Senha:", s1), ("Repita:", s2)):
                ttk.Label(l, text=t).pack(side="left")
                ttk.Entry(l, textvariable=v, show="•", width=18).pack(side="left", padx=(4, 10))
            ttk.Checkbutton(l, text="Lembrar neste computador", variable=lem).pack(side="left")

            def proteger():
                try:
                    n = cripto.ligar(pasta, s1.get(), s2.get(), lem.get())
                except (ValueError, OSError) as e:
                    _aviso(e)
                    return
                status.set(f"Dados protegidos: {n} arquivos cifrados.")
                montar()
            ttk.Button(l, text="Proteger com senha", style="Grande.TButton", command=proteger).pack(side="left", padx=10)
            pg.s1, pg.s2, pg.proteger = s1, s2, proteger
        else:
            def tirar():
                s = _pedir(pg, "Senha atual dos dados:")
                if s is None:
                    return
                try:
                    n = cripto.desligar(pasta, s)
                except (cripto.SenhaErrada, ValueError, OSError) as e:
                    _aviso(e)
                    return
                status.set(f"Senha removida: {n} arquivos voltaram ao normal.")
                montar()
            ttk.Button(l, text="Tirar a senha…", command=tirar).pack(side="left")
            ttk.Button(l, text="Esquecer a senha neste computador", command=lambda: (cripto._lembrar(pasta, None), status.set(
                "Na próxima vez o app vai pedir a senha."))).pack(side="left", padx=8)
            pg.tirar = tirar

        lb = ttk.LabelFrame(corpo, text="Bloquear a tela sem uso", padding=10)
        lb.pack(fill="x", pady=(12, 0))
        p = bloqueio.preferencias()
        nome_min = next((k for k, v in bloqueio.OPCOES.items() if v == p["minutos"]), "Desligado")
        vm, b1, b2 = tk.StringVar(value=nome_min), tk.StringVar(), tk.StringVar()
        r = ttk.Frame(lb)
        r.pack(fill="x")
        ttk.Label(r, text="Bloquear depois de:").pack(side="left")
        ttk.Combobox(r, textvariable=vm, values=list(bloqueio.OPCOES), state="readonly", width=12).pack(side="left", padx=6)
        if bloqueio.usa_senha_dos_dados():
            ttk.Label(r, text="Para desbloquear: a senha dos dados.", foreground="#475569").pack(side="left", padx=10)
        else:
            ttk.Label(r, text="Senha de desbloqueio:").pack(side="left", padx=(10, 0))
            ttk.Entry(r, textvariable=b1, show="•", width=14).pack(side="left", padx=4)
            ttk.Label(r, text="Repita:").pack(side="left")
            ttk.Entry(r, textvariable=b2, show="•", width=14).pack(side="left", padx=4)
            if p["hash"]:
                ttk.Label(r, text="(deixe em branco para manter a atual)", foreground="#475569").pack(side="left")

        def salvar_bloqueio():
            try:
                bloqueio.configurar(bloqueio.OPCOES[vm.get()], b1.get(), b2.get())
            except ErroFuncao as e:
                _aviso(e)
                return
            status.set("Bloqueio por inatividade: " + vm.get().lower() + ".")
            montar()
        r2 = ttk.Frame(lb)
        r2.pack(fill="x", pady=(8, 0))
        ttk.Button(r2, text="Salvar", command=salvar_bloqueio).pack(side="left")
        ttk.Button(r2, text="Bloquear agora", command=lambda: travar(pg.winfo_toplevel()) if bloqueio.pode_bloquear() else
                   messagebox.showinfo(TITULO, "Crie primeiro uma senha de desbloqueio.", parent=pg)).pack(side="left", padx=8)
        pg.vm, pg.b1, pg.b2, pg.salvar_bloqueio = vm, b1, b2, salvar_bloqueio
    pg.montar = montar
    pg.bind("<Map>", lambda e: montar() if e.widget is pg else None)
    montar()
    return pg


def _pedir(pai, texto: str) -> str | None:
    from tkinter import simpledialog
    return simpledialog.askstring(TITULO, texto, show="•", parent=pai)


# ================================================================== usuários
def tela_usuarios(pai, status):
    import ui_inicio as U
    pg = ttk.Frame(pai, padding=14)
    _titulo(pg, "Usuários e permissões", "Cada pessoa é reconhecida pelo usuário do Windows. Escolha o perfil de cada uma: o que ela "
            "não puder usar fica bloqueado. Vale para todos que usam a mesma pasta de dados.")
    topo = tk.Label(pg, anchor="w", font=("Segoe UI", 10, "bold"))
    topo.pack(fill="x")
    tv = F.arvore(pg, ["Nome", "Usuário do Windows", "Perfil", "Setor"], {0: 220, 1: 170, 2: 140, 3: 160}, 9)
    f = ttk.LabelFrame(pg, text="Pessoa", padding=8)
    f.pack(fill="x", pady=(8, 0))
    v = {k: tk.StringVar() for k in ("login", "nome", "perfil", "setor")}
    v["perfil"].set("Conferente")
    escolhidas: set[str] = set()
    for i, (k, t) in enumerate((("login", "Usuário do Windows:"), ("nome", "Nome:"), ("setor", "Setor:"))):
        ttk.Label(f, text=t).grid(row=0, column=i * 2, sticky="w")
        ttk.Entry(f, textvariable=v[k], width=22).grid(row=0, column=i * 2 + 1, sticky="w", padx=(4, 14))
    ttk.Label(f, text="Perfil:").grid(row=1, column=0, sticky="w", pady=(6, 0))
    ttk.Combobox(f, textvariable=v["perfil"], values=usuarios.PERFIS, state="readonly", width=20).grid(row=1, column=1, sticky="w",
                                                                                                    padx=4, pady=(6, 0))
    expl = ttk.Label(f, foreground="#475569")
    expl.grid(row=1, column=2, columnspan=3, sticky="w", pady=(6, 0))
    btn_func = ttk.Button(f, text="Funções…")
    btn_func.grid(row=1, column=5, sticky="w", pady=(6, 0))
    v["perfil"].trace_add("write", lambda *_: (expl.config(text=usuarios.EXPLICA.get(v["perfil"].get(), "")),
                                               btn_func.state(["!disabled"] if v["perfil"].get() == "Personalizado" else ["disabled"])))
    v["perfil"].set("Conferente")
    atual = {"id": None}

    def funcoes():
        j = tk.Toplevel(pg)
        j.title("Funções liberadas")
        j.transient(pg.winfo_toplevel())
        cv = tk.Canvas(j, width=980, height=520, highlightthickness=0)
        sb = ttk.Scrollbar(j, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(fill="both", expand=True)
        fr = ttk.Frame(cv, padding=8)
        cv.create_window(0, 0, window=fr, anchor="nw")
        fr.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        vs = {}
        for c, _, itens in U.CATALOGO:
            lf = ttk.LabelFrame(fr, text=c, padding=4)
            lf.pack(fill="x", pady=2)
            for i, it in enumerate(x for x in itens if x[0] not in usuarios.SEMPRE):
                vs[it[0]] = tk.BooleanVar(value=it[0] in escolhidas)
                ttk.Checkbutton(lf, text=it[1], variable=vs[it[0]]).grid(row=i // 4, column=i % 4, sticky="w", padx=(0, 12))
            for k in range(4):
                lf.columnconfigure(k, minsize=230)

        def ok():
            escolhidas.clear()
            escolhidas.update(k for k, b in vs.items() if b.get())
            j.destroy()
        b = ttk.Frame(j, padding=6)
        b.pack(fill="x", side="bottom")
        ttk.Button(b, text="OK", command=ok).pack(side="right")
        j.vs, j.ok = vs, ok
        pg.janela_funcoes = j
    btn_func.config(command=funcoes)

    def montar():
        d = usuarios._dados()
        eu = usuarios.atual()
        topo.config(fg="#15803d" if d["ativo"] else "#475569", text=(
            ("● Permissões LIGADAS" if d["ativo"] else "○ Permissões desligadas: todos podem usar tudo")
            + f"   —   você: {usuarios.login()} ({usuarios.perfil_atual() if eu or d['ativo'] else 'sem cadastro'})"))
        tv.delete(*tv.get_children())
        for u in d["lista"]:
            tv.insert("", "end", iid=u["id"], values=(u.get("nome", ""), u["login"], u["perfil"], u.get("setor", "")))
        btn_lig.config(text="Desligar permissões" if d["ativo"] else "Ligar permissões")
        v_vis.set(d["visitante"])

    def escolher(_=None):
        sel = tv.selection()
        u = next((x for x in usuarios.lista() if sel and x["id"] == sel[0]), None)
        if not u:
            return
        atual["id"] = u["id"]
        for k in v:
            v[k].set(u.get(k, ""))
        escolhidas.clear()
        escolhidas.update(u.get("permitidas") or [])
    tv.bind("<<TreeviewSelect>>", escolher)

    def novo():
        atual["id"] = None
        for k in ("login", "nome", "setor"):
            v[k].set("")
        v["perfil"].set("Conferente")
        escolhidas.clear()
        tv.selection_remove(tv.selection())

    def salvar():
        u = {k: x.get() for k, x in v.items()}
        if atual["id"]:
            u["id"] = atual["id"]
        if u["perfil"] == "Personalizado":
            u["permitidas"] = sorted(escolhidas)
        try:
            usuarios.salvar(u)
        except ErroFuncao as e:
            _aviso(e)
            return
        status.set(f"{u['nome'] or u['login']} salvo.")
        montar()

    def remover():
        if not atual["id"]:
            return
        if not messagebox.askyesno(TITULO, f"Remover {v['nome'].get() or v['login'].get()} da lista?", parent=pg):
            return
        try:
            usuarios.remover(atual["id"])
        except ErroFuncao as e:
            _aviso(e)
            return
        novo()
        montar()

    def eu_mesmo():
        novo()
        v["login"].set(usuarios.login())
        v["nome"].set(usuarios.nome_atual())
        v["perfil"].set("Administrador")

    def ligar_desligar():
        try:
            if usuarios.ativo():
                usuarios.desligar()
                status.set("Permissões desligadas.")
            else:
                usuarios.ligar(v_vis.get())
                status.set("Permissões ligadas.")
        except ErroFuncao as e:
            _aviso(e)
        montar()

    bar = ttk.Frame(f)
    bar.grid(row=2, column=0, columnspan=6, sticky="w", pady=(10, 0))
    ttk.Button(bar, text="Salvar pessoa", style="Grande.TButton", command=salvar).pack(side="left")
    ttk.Button(bar, text="Nova pessoa", command=novo).pack(side="left", padx=6)
    ttk.Button(bar, text="Remover", command=remover).pack(side="left")
    ttk.Button(bar, text="Cadastrar eu mesmo como administrador", command=eu_mesmo).pack(side="left", padx=6)
    rod = ttk.Frame(pg)
    rod.pack(fill="x", pady=(10, 0))
    ttk.Label(rod, text="Quem não está na lista entra como:").pack(side="left")
    v_vis = tk.StringVar(value="Somente leitura")
    ttk.Combobox(rod, textvariable=v_vis, values=usuarios.PERFIS[1:4], state="readonly", width=16).pack(side="left", padx=6)
    btn_lig = ttk.Button(rod, text="Ligar permissões", command=ligar_desligar)
    btn_lig.pack(side="left", padx=6)
    tk.Label(rod, text="Proteção contra uso por engano, não contra quem tem acesso total ao computador.", fg="#64748b").pack(side="right")
    pg.v, pg.tv, pg.salvar, pg.novo, pg.remover, pg.eu_mesmo, pg.ligar_desligar, pg.funcoes = (v, tv, salvar, novo, remover, eu_mesmo,
                                                                                               ligar_desligar, funcoes)
    pg.escolhidas, pg.montar = escolhidas, montar
    montar()
    return pg


# ================================================================== trava de tela
class Trava:
    """Cobre a janela do app com um painel de senha. Instalada pelo App."""

    def __init__(self, app):
        self.app, self.ultimo, self.painel, self.escondidas = app, time.monotonic(), None, []
        for ev in ("<KeyPress>", "<Motion>", "<ButtonPress>", "<MouseWheel>"):
            app.bind_all(ev, self._mexeu, add="+")
        app.after(15_000, self._conferir)

    def _mexeu(self, _=None):
        self.ultimo = time.monotonic()

    def _conferir(self):
        try:
            m = bloqueio.minutos()
            if m and self.painel is None and bloqueio.pode_bloquear() and time.monotonic() - self.ultimo >= m * 60:
                self.travar()
        except Exception:  # noqa: BLE001 — nunca derruba o app
            pass
        try:
            self.app.after(15_000, self._conferir)
        except tk.TclError:
            pass

    def travar(self):
        if self.painel is not None:
            return
        app = self.app
        self.escondidas = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_viewable()]
        for w in self.escondidas:
            w.withdraw()
        p = tk.Frame(app, bg="#0f172a")
        p.place(x=0, y=0, relwidth=1, relheight=1)
        p.lift()
        caixa = tk.Frame(p, bg="#ffffff", padx=30, pady=24)
        caixa.place(relx=0.5, rely=0.45, anchor="center")
        tk.Label(caixa, text="🔒  GoDocs bloqueado", font=("Segoe UI", 16, "bold"), bg="#ffffff", fg="#0f172a").pack()
        tk.Label(caixa, text=("Digite a senha dos dados para continuar." if bloqueio.usa_senha_dos_dados() else
                              "Digite a senha de desbloqueio para continuar."), bg="#ffffff", fg="#475569").pack(pady=(6, 10))
        sv = tk.StringVar()
        e = ttk.Entry(caixa, textvariable=sv, show="•", width=28, font=("Segoe UI", 11))
        e.pack()
        msg = tk.Label(caixa, text="", bg="#ffffff", fg="#b91c1c")
        msg.pack(pady=(6, 0))

        def ok(_=None):
            if bloqueio.confere(sv.get()):
                self.destravar()
            else:
                sv.set("")
                msg.config(text="Senha incorreta.")
        e.bind("<Return>", ok)
        ttk.Button(caixa, text="Desbloquear", command=ok).pack(pady=(8, 0))
        self.painel, self.sv, self.ok = p, sv, ok
        app.after(50, e.focus_set)

    def destravar(self):
        if self.painel is not None:
            self.painel.destroy()
            self.painel = None
        for w in self.escondidas:
            try:
                w.deiconify()
            except tk.TclError:
                pass
        self.escondidas = []
        self._mexeu()


def travar(app):
    t = getattr(app, "trava", None)
    if t is None:
        t = app.trava = Trava(app)
    t.travar()


# ================================================================== senha ao abrir
def pastas_trancadas() -> list[str]:
    out = []
    for p in dict.fromkeys([config.pasta_dados(), config.pasta_config()]):
        try:
            cripto.chave(p)
        except cripto.PrecisaSenha:
            out.append(p)
        except OSError:
            pass
    return out


def pedir_senha(app, pasta: str) -> bool:
    """Janela que pede a senha da pasta protegida. True se desbloqueou."""
    j = tk.Toplevel(app)
    j.title(TITULO)
    j.resizable(False, False)
    j.attributes("-topmost", True)
    fr = ttk.Frame(j, padding=20)
    fr.pack()
    tk.Label(fr, text="🔒  Dados protegidos por senha", font=("Segoe UI", 13, "bold")).pack(anchor="w")
    tk.Label(fr, text=f"Pasta: {pasta}", fg="#475569").pack(anchor="w", pady=(2, 10))
    sv, lem = tk.StringVar(), tk.BooleanVar(value=False)
    e = ttk.Entry(fr, textvariable=sv, show="•", width=40)
    e.pack(fill="x")
    ttk.Checkbutton(fr, text="Lembrar neste computador (não pedir de novo)", variable=lem).pack(anchor="w", pady=(6, 0))
    msg = tk.Label(fr, text="", fg="#b91c1c")
    msg.pack(anchor="w")
    res = {"ok": False}

    def ok(_=None):
        try:
            cripto.desbloquear(pasta, sv.get(), lem.get())
        except cripto.SenhaErrada:
            msg.config(text="Senha incorreta. Tente de novo.")
            sv.set("")
            return
        res["ok"] = True
        j.destroy()
    b = ttk.Frame(fr)
    b.pack(fill="x", pady=(10, 0))
    ttk.Button(b, text="Entrar", style="Grande.TButton", command=ok).pack(side="right")
    ttk.Button(b, text="Sair", command=j.destroy).pack(side="right", padx=6)
    e.bind("<Return>", ok)
    j.protocol("WM_DELETE_WINDOW", j.destroy)
    j.sv, j.ok = sv, ok
    app.janela_senha = j
    j.after(50, e.focus_force)
    j.grab_set()
    app.wait_window(j)
    return res["ok"]


AJUDA = """
@copia_seguranca
P: Guarda uma cópia de tudo o que o app sabe (histórico, cadastros, regras, revisões, preços, e-mails guardados), para nada se perder se o computador quebrar.
1. Escolha a pasta das cópias: um pendrive, a rede ou uma pasta do OneDrive/Google Drive.
2. Clique em «Fazer cópia agora». Para não precisar lembrar, escolha «Diária» ou «Semanal» e clique em «Salvar preferências».
3. Para voltar no tempo, selecione uma cópia e clique em «Restaurar…».
D: A cópia automática é feita quando o app é aberto e já passou o tempo escolhido. Se a pasta não estiver disponível, o sino avisa.
D: Antes de restaurar, o app guarda o estado atual («antes de restaurar»): dá para desfazer.
D: Dados protegidos por senha continuam protegidos dentro da cópia.
- Pasta das cópias: Onde os arquivos .zip ficam. Não pode ser dentro da pasta de dados do próprio app.
- Fazer sozinho: Diária, Semanal ou Desligada.
- Guardar as últimas: Quantas cópias manter; as mais antigas são apagadas (a «antes de restaurar» fica).
- Fazer cópia agora: Cria uma cópia na hora.
- Restaurar…: Troca os dados atuais pelos da cópia selecionada. Com pasta da equipe, pergunta se também devolve os dados dela.
- Verificar dados agora: Confere se algum arquivo de dados está danificado (por exemplo, depois de uma queda de energia) e conserta pela última versão boa.

@lixeira
P: Tudo o que foi excluído dos cadastros (clientes, fornecedores, contratos, divergências…) e o histórico apagado ficam aqui por 90 dias.
1. Selecione um ou mais itens (Ctrl+clique para vários).
2. Clique em «Recuperar»: eles voltam para onde estavam.
D: Itens com mais de 90 dias somem sozinhos.
- Recuperar: Devolve os itens selecionados ao lugar de origem.
- Apagar de vez: Remove os selecionados para sempre.
- Esvaziar lixeira: Remove tudo para sempre.

@seguranca
P: Protege os dados do app com senha (criptografia) e bloqueia a tela quando ninguém está usando.
1. Em «Senha dos dados», digite uma senha (pelo menos 8 caracteres; uma frase curta é ótima), repita e clique em «Proteger com senha».
2. Em «Bloquear a tela sem uso», escolha o tempo e clique em «Salvar».
D: Se a senha dos dados for esquecida, NÃO há como recuperar os dados. Guarde-a num lugar seguro.
D: Com a pasta da equipe, todos usam a mesma senha. Quem marcar «Lembrar neste computador» não precisa digitar de novo (fica guardada pelo Windows, só para esse usuário).
- Proteger com senha: Embaralha (AES-256) histórico, cadastros, regras, revisões e e-mails do correio interno.
- Tirar a senha…: Volta os arquivos ao normal (pede a senha atual).
- Esquecer a senha neste computador: Na próxima vez o app pede a senha.
- Bloquear depois de: Tempo sem mexer no mouse ou teclado até a tela do app ser coberta.
- Senha de desbloqueio: Usada para destravar a tela quando os dados não têm senha.
- Bloquear agora: Cobre a tela na hora (bom para sair da mesa).

@usuarios
P: Define o que cada pessoa da equipe pode usar no app, pelo usuário do Windows.
1. Clique em «Cadastrar eu mesmo como administrador» e em «Salvar pessoa».
2. Cadastre as outras pessoas: usuário do Windows, nome, setor e perfil.
3. Escolha como entra quem não está na lista e clique em «Ligar permissões».
D: Só administradores mudam esta tela quando as permissões estão ligadas. Sempre sobra pelo menos um administrador.
D: O setor de cada pessoa aparece no histórico e nos relatórios por setor.
D: É uma proteção contra uso por engano, não contra quem tem acesso total ao computador.
- Usuário do Windows: O nome com que a pessoa entra no computador (aparece em Iniciar > foto do usuário).
- Perfil: Administrador (tudo), Gestor (tudo menos usuários e segurança), Conferente (conferir e ler), Somente leitura, Personalizado.
- Funções…: No perfil Personalizado, marque o que a pessoa pode usar.
- Quem não está na lista entra como: Perfil de quem usa o app sem estar cadastrado.
- Ligar permissões: Começa a valer. Precisa que você esteja cadastrado como administrador.
"""
