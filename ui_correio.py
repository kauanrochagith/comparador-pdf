"""Tela do correio: e-mail (Gmail e outros) e correio interno da equipe, com pastas, favoritos, contatos frequentes,
histórico por pessoa, busca, rascunhos e lixeira. O trabalho de rede fica em correio.py, sempre em segundo plano."""
from __future__ import annotations

import datetime as dt
import os
import re
import tempfile
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, simpledialog, ttk

import correio as K
import correio_interno
import ui_comum

TITULO = "GoDocs"
EMOJI = ("Segoe UI Emoji", 9)
PERIGOSOS = {".exe", ".bat", ".cmd", ".com", ".scr", ".js", ".jse", ".vbs", ".vbe", ".wsf", ".ps1", ".msi", ".hta", ".lnk",
             ".jar", ".reg", ".iso", ".img", ".pif", ".cpl", ".url", ".docm", ".xlsm"}
URL = "https://console.cloud.google.com/apis/credentials"

AJUDA = """
@correio
P: Receba e envie mensagens sem sair do app: conecte seu Gmail (ou outro e-mail) e crie seu endereço no correio interno para falar com os colegas que também usam o aplicativo.
1. Na primeira vez, escolha «Conectar Gmail», «Outro e-mail» ou «Correio interno».
2. Clique numa pasta à esquerda (Entrada, Enviados, Lixeira…) e depois numa mensagem para ler.
3. Clique em «Escrever» para enviar uma mensagem nova, ou em «Responder» na mensagem aberta.
4. Clique na estrela para marcar mensagens importantes; elas ficam em «Favoritas».
5. Use «Contatos» para ver os favoritos, com quem você fala mais e o histórico de cada pessoa.
D: Gmail, jeito 1 (sem senha no app): o botão abre a página do Google no navegador, você entra lá e autoriza. O app nunca vê sua senha. O Google exige uma «credencial de aplicativo» gratuita, criada uma única vez por quem administra o app; o passo a passo aparece na tela.
D: Gmail, jeito 2 (senha de app): com a verificação em duas etapas ligada, crie uma senha de 16 letras em myaccount.google.com/apppasswords e use em «Outro e-mail». Contas de escola ou empresa podem ter essa opção bloqueada pelo administrador.
D: Outlook.com, Hotmail e Microsoft 365 não aceitam mais senha por este caminho; por enquanto não dá para conectar esses endereços aqui.
D: As senhas e autorizações ficam cifradas pelo Windows e só funcionam no seu usuário, neste computador. Para retirar o acesso, use «Contas» e «Remover», ou a página de segurança da sua conta Google.
D: O correio interno funciona pela «Pasta da equipe». Quem tem acesso a essa pasta no Windows consegue abrir os arquivos; não use para senhas ou assuntos sigilosos.
D: Por segurança, as mensagens aparecem como texto e os links mostram o endereço verdadeiro. Imagens de fora não são carregadas.
- Conectar Gmail: Abre a página do Google no navegador; você entra e autoriza. O app nunca vê sua senha.
- Conectar outro e-mail: Para e-mail da empresa, Yahoo, iCloud ou Gmail com senha de app. Pede servidor, usuário e senha (o app sugere os servidores dos provedores conhecidos).
- Criar correio interno: Cria um endereço só seu para conversar com colegas que usam o app, pela pasta da equipe. Não precisa de internet.
- Conta: Escolhe qual caixa você está vendo.
- Escrever: Nova mensagem.
- Atualizar: Busca mensagens novas agora (o app também confere sozinho e avisa no sino).
- Responder: Responde para quem enviou.
- Responder a todos: Responde para todos os que receberam.
- Encaminhar: Manda a mensagem, com os anexos, para outra pessoa.
- Lida / não lida: Troca a marca de leitura.
- ★ Favorita: Marca ou desmarca como importante.
- Arquivar: Tira da Entrada sem apagar.
- Mover para: Leva para outra pasta (por exemplo, tirar do Spam).
- Excluir: Manda para a Lixeira. Dentro da Lixeira, apaga de vez (o app pergunta antes).
- Contatos: Favoritos, mais falados e histórico de conversas.
- Contas: Conectar outra conta, mudar assinatura ou remover.
- Buscar: Procura por pessoa, assunto ou texto. Enter procura também no servidor.
- Ver no navegador: Abre a mensagem com o visual original, sem scripts e sem imagens de fora.
- Salvar anexos: Guarda todos os anexos numa pasta.
"""


def quando(iso: str) -> str:
    try:
        d = dt.datetime.fromisoformat(iso)
    except ValueError:
        return ""
    h = dt.date.today()
    if d.date() == h:
        return d.strftime("%H:%M")
    return d.strftime("%d/%m") if d.year == h.year else d.strftime("%d/%m/%y")


class PaginaCorreio(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai)
        self.status = status
        self.conta = None
        self.pasta, self.itens, self.msg, self.aberta = "entrada", {}, None, None
        self.contato = ""
        self.compositores: list[Compositor] = []
        self._pedido = 0
        self.corpo = ttk.Frame(self)
        self.corpo.pack(fill="both", expand=True)
        self.recarregar()

    # ================================================================== apoio
    def fazer(self, trabalho, fim=None, aviso="", erro=None):
        """Roda trabalho() em segundo plano e entrega o resultado na tela."""
        if aviso:
            self.status.set(aviso)

        def alvo():
            try:
                r, e = trabalho(), None
            except Exception as ex:  # noqa: BLE001
                r, e = None, ex

            def volta():
                if not self.winfo_exists():
                    return
                if e is not None:
                    self.status.set("Não deu certo.")
                    (erro or self._erro)(e)
                elif fim:
                    fim(r)
            try:
                self.after(0, volta)
            except (RuntimeError, tk.TclError):
                pass                      # o app foi fechado enquanto trabalhava
        threading.Thread(target=alvo, daemon=True).start()

    def _erro(self, e):
        messagebox.showerror(TITULO, str(e) if isinstance(e, K.ErroCorreio) else f"Algo deu errado:\n{e}", parent=self)

    @property
    def motor(self):
        return K.motor(self.conta)

    def pode_fechar(self):
        for c in list(self.compositores):
            if not c.fechar():
                return False
        return True

    # ================================================================== montagem
    def recarregar(self, ident=None):
        for w in self.corpo.winfo_children():
            w.destroy()
        cs = K.contas()
        if not cs:
            self.conta = None
            self._boas_vindas()
            return
        alvo = ident or (self.conta or {}).get("id")
        self.conta = next((c for c in cs if c["id"] == alvo), cs[0])
        self._caixa(cs)
        self.abrir_pasta("entrada")
        self.atualizar()

    def _boas_vindas(self):
        f = tk.Frame(self.corpo, bg="white")
        f.pack(fill="both", expand=True, padx=8, pady=8)
        tk.Label(f, text="Seu correio dentro do app", bg="white", fg="#1f2937", font=("Segoe UI", 18, "bold")).pack(pady=(40, 4))
        tk.Label(f, text="Escolha como começar. Dá para ter mais de uma conta ao mesmo tempo.", bg="white", fg="#6b7280",
                 font=("Segoe UI", 10)).pack(pady=(0, 24))
        lin = tk.Frame(f, bg="white")
        lin.pack()
        for tit, bot, txt, cor, cmd in (
                ("Conectar Gmail", "Conectar Gmail", "Você entra na página do Google e autoriza. Sua senha não passa pelo app.", "#dc2626",
                 self.conectar_gmail),
                ("Outro e-mail", "Conectar outro e-mail", "E-mail da empresa, Yahoo, iCloud ou Gmail com senha de app.", "#2563eb", self.conectar_outro),
                ("Correio interno", "Criar correio interno", "Um endereço só seu para falar com colegas que usam o app. Não precisa de internet.",
                 "#6d28d9", self.criar_interno)):
            c = tk.Frame(lin, bg="#f8fafc", highlightthickness=1, highlightbackground="#e2e8f0", width=270, height=190)
            c.pack(side="left", padx=10)
            c.pack_propagate(False)
            tk.Frame(c, bg=cor, height=5).pack(fill="x")
            tk.Label(c, text=tit, bg="#f8fafc", font=("Segoe UI", 13, "bold")).pack(pady=(18, 6))
            tk.Label(c, text=txt, bg="#f8fafc", fg="#475569", wraplength=230, font=("Segoe UI", 9)).pack()
            tk.Button(c, text=bot, command=cmd, bg=cor, fg="white", relief="flat", padx=16, pady=4, cursor="hand2",
                      font=("Segoe UI", 9, "bold")).pack(side="bottom", pady=14)

    def _caixa(self, cs):
        B = ui_comum.botao
        topo = ui_comum.Fluxo(self.corpo)
        topo.pack(fill="x", padx=8, pady=(6, 2))
        g = ui_comum.grupo(topo, "Conta")
        self.var_conta = tk.StringVar(value=self._nome(self.conta))
        cb = ttk.Combobox(g, textvariable=self.var_conta, values=[self._nome(c) for c in cs], state="readonly", width=28)
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.recarregar(next(
            c["id"] for c in cs if self._nome(c) == self.var_conta.get())))
        B(g, "Contas", self.contas, "Conectar, assinatura, remover")
        B(g, "Contatos", self.contatos, "Favoritos, mais falados e histórico")
        g = ui_comum.grupo(topo, "Mensagens")
        B(g, "✏ Escrever", self.escrever, "Nova mensagem", ("Segoe UI", 9, "bold"))
        B(g, "⟳ Atualizar", self.atualizar, "Buscar mensagens novas")
        g = ui_comum.grupo(topo, "Mensagem aberta")
        B(g, "Responder", self.responder, "Para quem enviou")
        B(g, "Responder a todos", lambda: self.responder(True), "Para todos")
        B(g, "Encaminhar", self.encaminhar, "Mandar para outra pessoa")
        g = ui_comum.grupo(topo, "Selecionadas")
        B(g, "Lida / não lida", self.trocar_lida, "Marca de leitura")
        B(g, "★ Favorita", self.trocar_estrela, "Marcar como importante")
        B(g, "Arquivar", lambda: self.mover("arquivo"), "Tirar da Entrada sem apagar")
        B(g, "Mover para ▾", self._menu_mover, "Outra pasta")
        B(g, "Excluir", self.excluir, "Mandar para a Lixeira")

        pw = ttk.PanedWindow(self.corpo, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        esq = tk.Frame(pw, bg="#f1f5f9", width=180)
        pw.add(esq, weight=0)
        self.lb = tk.Listbox(esq, width=21, relief="flat", bg="#f1f5f9", font=("Segoe UI", 10), activestyle="none",
                             highlightthickness=0, selectbackground="#c7d2fe", selectforeground="#1e1b4b", exportselection=False)
        self.lb.pack(fill="both", expand=True, pady=6)
        self.lb.bind("<<ListboxSelect>>", self._escolheu_pasta)
        meio = ttk.Frame(pw)
        pw.add(meio, weight=2)
        bf = ttk.Frame(meio)
        bf.pack(fill="x", pady=(0, 3))
        ttk.Label(bf, text="Buscar:").pack(side="left")
        self.var_busca = tk.StringVar()
        e = ttk.Entry(bf, textvariable=self.var_busca)
        e.pack(side="left", fill="x", expand=True, padx=4)
        e.bind("<KeyRelease>", lambda ev: ev.keysym != "Return" and self.listar())
        e.bind("<Return>", lambda ev: self.buscar())
        self.b_mais = ttk.Button(bf, text="Mais antigas", command=self.mais)
        self.b_mais.pack(side="right")
        tv = self.tv = ttk.Treeview(meio, columns=("quem", "assunto", "data"), show="headings", selectmode="extended")
        for c, t, w, s in (("quem", "De / Para", 130, False), ("assunto", "Assunto", 150, True), ("data", "Data", 62, False)):
            tv.heading(c, text=t)
            tv.column(c, width=w, stretch=s)
        tv.tag_configure("nova", font=("Segoe UI", 9, "bold"))
        sb = ttk.Scrollbar(meio, command=tv.yview)
        sb.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        tv.configure(yscrollcommand=sb.set)
        tv.bind("<<TreeviewSelect>>", lambda e: self._selecionou())
        tv.bind("<Double-1>", lambda e: self._duplo())
        tv.bind("<Delete>", lambda e: self.excluir())
        dr = tk.Frame(pw, bg="white")
        pw.add(dr, weight=3)
        self.cab = tk.Text(dr, height=5, relief="flat", bg="#f8fafc", font=("Segoe UI", 9), wrap="word", padx=10, pady=6,
                           state="disabled", cursor="arrow")
        self.cab.tag_configure("t", font=("Segoe UI", 12, "bold"))
        self.cab.pack(fill="x")
        self.f_anexos = ui_comum.Fluxo(dr)
        self.f_anexos.pack(fill="x")
        sb2 = ttk.Scrollbar(dr)
        sb2.pack(side="right", fill="y")
        self.txt = tk.Text(dr, relief="flat", font=("Segoe UI", 10), wrap="word", padx=12, pady=8, state="disabled",
                           yscrollcommand=sb2.set)
        self.txt.pack(fill="both", expand=True)
        sb2.configure(command=self.txt.yview)
        self.txt.tag_configure("link", foreground="#1d4ed8", underline=True)
        self.txt.tag_configure("cit", foreground="#6b7280")
        self.txt.tag_bind("link", "<Button-1>", self._link)
        self.txt.tag_bind("link", "<Enter>", lambda e: self.txt.configure(cursor="hand2"))
        self.txt.tag_bind("link", "<Leave>", lambda e: self.txt.configure(cursor=""))

    @staticmethod
    def _nome(c):
        return f"{c['email']}" + ("  (interno)" if c["tipo"] == "interno" else "")

    # ================================================================== pastas e lista
    def _pintar_pastas(self):
        ps = [p for p in self.motor.pastas()]
        self._chaves = [ps[0], "favoritas"] + ps[1:]
        self.lb.delete(0, "end")
        n = sum(1 for x in self.motor.listar("entrada") if not x["lida"])
        ic = {"entrada": "▼", "favoritas": "★", "enviados": "▲", "rascunhos": "✎", "arquivo": "▣", "spam": "⊘", "lixeira": "✕"}
        for p in self._chaves:
            nome = "Favoritas" if p == "favoritas" else K.PASTAS[p]
            self.lb.insert("end", f"  {ic[p]}  {nome}" + (f"  ({n})" if p == "entrada" and n else ""))
        fav = [c for c in K.contatos() if c.get("favorito") and (c["email"].endswith("@" + correio_interno.DOMINIO)) ==
               (self.conta["tipo"] == "interno")][:12]
        if fav:
            self.lb.insert("end", "", "  Contatos favoritos")
            self.lb.itemconfigure("end", foreground="#6b7280")
            self._chaves += [None, None]
            for c in fav:
                self.lb.insert("end", f"  ☆ {c.get('nome') or c['email']}")
                self._chaves.append(("contato", c["email"]))
        alvo = ("contato", self.contato) if self.contato else self.pasta
        if alvo in self._chaves:
            self.lb.selection_set(self._chaves.index(alvo))

    def _escolheu_pasta(self, _):
        s = self.lb.curselection()
        k = self._chaves[s[0]] if s else None
        if isinstance(k, tuple):
            self.historico(k[1])
        elif k:
            self.abrir_pasta(k)

    def abrir_pasta(self, p):
        self.pasta, self.contato = p, ""
        self.limpar_leitura()
        self.listar()
        if p != "favoritas":
            self._sincronizar(p)

    def historico(self, email):
        """Todas as mensagens trocadas com a pessoa, de todas as pastas."""
        self.contato = email
        self.limpar_leitura()
        self.listar()
        self.status.set(f"Histórico com {email}: {len(self.itens)} mensagem(ns) já baixadas.")

    def listar(self):
        t = self.var_busca.get().strip()
        m = self.motor
        if self.contato:
            l = [x for x in m.listar("", t, contato=self.contato)]
        elif self.pasta == "favoritas":
            l = m.listar("", t, so_estrela=True)
        else:
            l = m.listar(self.pasta, t)
        sel = set(self.tv.selection())
        self.itens = {f"{x['pasta']}|{x['uid']}": x for x in l}
        self.tv.delete(*self.tv.get_children())
        for k, x in self.itens.items():
            para = x["pasta"] in ("enviados", "rascunhos")
            quem = "Para: " + (x["para"] or "(sem destinatário)") if para else x["de_nome"] or x["de"]
            ass = ("★ " if x["estrela"] else "") + ("⊕ " if x["anexo"] else "") + (x["assunto"] or "(sem assunto)")
            self.tv.insert("", "end", iid=k, values=(quem, ass, quando(x["data"])), tags=() if x["lida"] else ("nova",))
        fica = [k for k in sel if k in self.itens]
        if fica:
            self._quieto = True
            self.tv.selection_set(fica)
        self._pintar_pastas()

    _limite = 150

    def _sincronizar(self, p, limite=None):
        m, ident = self.motor, self.conta["id"]

        def fim(n):
            if self.conta and self.conta["id"] == ident:
                self.listar()
                self.status.set(f"{n} mensagem(ns) nova(s)." if n else "Tudo em dia.")
        self.fazer(lambda: m.sincronizar(p, limite or self._limite), fim, f"Atualizando {K.PASTAS[p]}…",
                   lambda e: self.status.set(str(e).split("\n")[0]))

    def atualizar(self):
        self._sincronizar("entrada" if self.pasta == "favoritas" else self.pasta)

    def mais(self):
        self._limite += 300
        self.atualizar()

    def buscar(self):
        t = self.var_busca.get().strip()
        if t and self.pasta != "favoritas" and not self.contato:
            m, p = self.motor, self.pasta
            self.fazer(lambda: m.buscar_servidor(p, t), lambda n: (self.listar(), self.status.set(
                f"{len(self.itens)} mensagem(ns) com «{t}».")), "Procurando no servidor…")
        else:
            self.listar()

    # ================================================================== leitura
    def limpar_leitura(self):
        self.msg = self.aberta = None
        for w in (self.cab, self.txt):
            w.configure(state="normal")
            w.delete("1.0", "end")
            w.configure(state="disabled")
        self._anexos([])

    def _selecionou(self):
        if getattr(self, "_quieto", False):
            self._quieto = False
            return
        s = self.tv.selection()
        if len(s) != 1 or s[0] == self.aberta:
            return
        x = self.itens[s[0]]
        self._pedido += 1
        n, m = self._pedido, self.motor

        def fim(d):
            if n == self._pedido:          # a pessoa pode já ter clicado em outra
                self._mostrar(s[0], d)
                if not x["lida"]:
                    self._acao(lambda: m.marcar(x["pasta"], [x["uid"]], lida=True), "")
        self.fazer(lambda: m.abrir(x["pasta"], x["uid"]), fim, "Abrindo…")

    def _duplo(self):
        s = self.tv.selection()
        if s and self.itens[s[0]]["pasta"] == "rascunhos":
            x, m = self.itens[s[0]], self.motor
            self.fazer(lambda: m.abrir("rascunhos", x["uid"]), lambda d: Compositor(
                self, para=d["para"], cc=d["cc"], assunto=d["assunto"], texto=d["texto"], rascunho=x["uid"], assinar=False,
                anexos=[(a["nome"], a["dados"]) for a in d["anexos"]]), "Abrindo rascunho…")

    def _mostrar(self, chave, d):
        self.aberta, self.msg = chave, d
        self.cab.configure(state="normal")
        self.cab.delete("1.0", "end")
        self.cab.insert("end", (d["assunto"] or "(sem assunto)") + "\n", "t")
        q = dt.datetime.fromisoformat(d["data"]).strftime("%d/%m/%Y %H:%M")
        self.cab.insert("end", f"De: {d['de']}    {q}\nPara: {d['para']}" + (f"\nCc: {d['cc']}" if d["cc"] else ""))
        self.cab.configure(state="disabled")
        t = self.txt
        t.configure(state="normal")
        t.delete("1.0", "end")
        for lin in d["texto"].split("\n"):
            base = ("cit",) if lin.startswith(">") else ()
            pos = 0
            for m in re.finditer(r"https?://[^\s<>\"]+", lin):
                t.insert("end", lin[pos:m.start()], base)
                t.insert("end", m.group(), base + ("link",))
                pos = m.end()
            t.insert("end", lin[pos:] + "\n", base)
        t.configure(state="disabled")
        self._anexos(d["anexos"], bool(d["html"]))
        self.status.set("")

    def _anexos(self, lst, tem_html=False):
        for w in list(self.f_anexos.itens):
            w.destroy()
        self.f_anexos.itens.clear()
        if tem_html or lst:
            g = ui_comum.grupo(self.f_anexos, f"{len(lst)} anexo(s) — clique para abrir" if lst else "Visual original")
            for a in lst:
                kb = len(a["dados"]) / 1024
                tam = f"{kb / 1024:.1f} MB".replace(".", ",") if kb > 1024 else f"{max(kb, 1):.0f} KB"
                ui_comum.botao(g, f"⊕ {a['nome'][:34]} ({tam})", lambda a=a: self.abrir_anexo(a), a["nome"])
            if lst:
                ui_comum.botao(g, "Salvar anexos", self.salvar_anexos, "Todos, numa pasta", ("Segoe UI", 9, "bold"))
            if tem_html:
                ui_comum.botao(g, "Ver no navegador", self.ver_navegador, "Visual original, sem scripts")
        self.f_anexos.organizar()

    def _link(self, e):
        r = self.txt.tag_prevrange("link", f"@{e.x},{e.y}+1c")
        if r:
            u = self.txt.get(*r)
            if messagebox.askyesno(TITULO, f"Abrir este endereço no navegador?\n\n{u}\n\nConfira se é mesmo o site esperado. "
                                           "Bancos e órgãos públicos não pedem senha por mensagem.", parent=self):
                webbrowser.open(u)

    def ver_navegador(self):
        if self.msg:
            c = os.path.join(tempfile.mkdtemp(), "mensagem.html")
            with open(c, "w", encoding="utf-8") as f:
                f.write(K.pagina_html(self.msg))
            webbrowser.open("file:///" + c.replace("\\", "/"))

    def abrir_anexo(self, a):
        ext = os.path.splitext(a["nome"])[1].lower()
        if ext in PERIGOSOS:
            messagebox.showwarning(TITULO, f"«{a['nome']}» é um tipo de arquivo que pode instalar programas. Por segurança o app "
                                           "não abre direto. Se você confia em quem enviou, use «Salvar anexos».", parent=self)
            return
        c = os.path.join(tempfile.mkdtemp(), a["nome"])
        with open(c, "wb") as f:
            f.write(a["dados"])
        app = self.winfo_toplevel()
        if ext == ".pdf" and hasattr(app, "abrir"):
            app.abrir("leitor_pdf")
            app.paginas["leitor_pdf"].abrir_arquivo(c)
        elif hasattr(app, "abrir_arquivo"):
            app.abrir_arquivo(c)
        else:
            os.startfile(c)  # noqa: S606

    def salvar_anexos(self):
        if not self.msg or not self.msg["anexos"]:
            return
        p = filedialog.askdirectory(title="Pasta para os anexos", parent=self)
        if not p:
            return
        for a in self.msg["anexos"]:
            base, ext = os.path.splitext(a["nome"])
            c, k = os.path.join(p, a["nome"]), 2
            while os.path.exists(c):                  # nunca sobrescreve
                c, k = os.path.join(p, f"{base} ({k}){ext}"), k + 1
            with open(c, "wb") as f:
                f.write(a["dados"])
        self.status.set(f"{len(self.msg['anexos'])} anexo(s) salvo(s) em {p}")

    # ================================================================== ações
    def _selecionadas(self):
        """{pasta: [ids]} das mensagens selecionadas."""
        out = {}
        for k in self.tv.selection():
            x = self.itens[k]
            out.setdefault(x["pasta"], []).append(x["uid"])
        if not out:
            self.status.set("Selecione uma mensagem na lista.")
        return out

    def _acao(self, f, aviso):
        self.fazer(f, lambda _: (self.listar(), aviso and self.status.set(aviso)))

    def _cada(self, f, aviso):
        s, m = self._selecionadas(), self.motor
        if s:
            self._acao(lambda: [f(m, p, ids) for p, ids in s.items()], aviso)

    def trocar_lida(self):
        v = any(not self.itens[k]["lida"] for k in self.tv.selection())
        self._cada(lambda m, p, i: m.marcar(p, i, lida=v), "Marcada como lida." if v else "Marcada como não lida.")

    def trocar_estrela(self):
        v = any(not self.itens[k]["estrela"] for k in self.tv.selection())
        self._cada(lambda m, p, i: m.marcar(p, i, estrela=v), "Marcada como favorita." if v else "Retirada das favoritas.")

    def mover(self, destino):
        if self._selecionadas():
            self._cada(lambda m, p, i: p != destino and m.mover(p, i, destino), f"Movida para {K.PASTAS[destino]}.")
            self.limpar_leitura()

    def _menu_mover(self):
        m = tk.Menu(self, tearoff=0)
        for p in self.motor.pastas():
            if p not in ("enviados", "rascunhos"):
                m.add_command(label=K.PASTAS[p], command=lambda p=p: self.mover(p))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def excluir(self):
        s = self._selecionadas()
        n = sum(len(v) for p, v in s.items() if p in ("lixeira", "rascunhos"))
        if not s or n and not messagebox.askyesno(TITULO, f"Apagar {n} mensagem(ns) para sempre?", parent=self):
            return
        self._cada(lambda m, p, i: m.excluir(p, i), "Apagada." if n else "Movida para a Lixeira.")
        self.limpar_leitura()

    # ================================================================== escrever
    def escrever(self, para="", assunto="", texto="", anexos=()):
        if not self.conta:
            messagebox.showinfo(TITULO, "Conecte uma conta primeiro.", parent=self)
            return None
        return Compositor(self, para=para, assunto=assunto, texto=texto, anexos=anexos)

    def responder(self, todos=False):
        d = self.msg
        if not d:
            self.status.set("Abra uma mensagem primeiro.")
            return None
        eu = self.conta["email"].lower()
        meu = dict((e, n) for n, e in K.enderecos(d["de"])).get(eu) is not None
        para = d["para"] if meu else d["responder"]          # respondendo algo que eu mesmo enviei
        cc = ""
        if todos:
            ja = {eu} | {e for _, e in K.enderecos(para)}
            cc = ", ".join(e for _, e in K.enderecos(f"{d['para']},{d['cc']}") if e not in ja)
        ass = d["assunto"] if re.match(r"(?i)re:", d["assunto"]) else "Re: " + d["assunto"]
        return Compositor(self, para=para, cc=cc, assunto=ass, texto=K.citar(d), resposta=d)

    def encaminhar(self):
        d = self.msg
        if not d:
            self.status.set("Abra uma mensagem primeiro.")
            return None
        ass = d["assunto"] if re.match(r"(?i)(fwd?|enc):", d["assunto"]) else "Enc: " + d["assunto"]
        return Compositor(self, assunto=ass, texto=K.citar(d, True), anexos=[(a["nome"], a["dados"]) for a in d["anexos"]])

    # ================================================================== contas
    def _janela(self, titulo, largura=520):
        j = tk.Toplevel(self)
        j.title(titulo)
        j.transient(self.winfo_toplevel())
        j.resizable(False, False)
        f = ttk.Frame(j, padding=14)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1, minsize=largura - 190)
        return j, f

    def conectar_gmail(self):
        import config
        j, f = self._janela("Conectar Gmail")
        txt = ("O Google só deixa programas lerem o Gmail com uma «credencial de aplicativo» gratuita. Ela é criada uma única vez "
               "(por você ou pelo pessoal de TI) e pode ser usada por todos da equipe:\n\n"
               "1. Abra o Google Cloud (botão abaixo), crie um projeto e ative a «Gmail API».\n"
               "2. Em «Tela de permissão OAuth», escolha «Externo» e adicione seu e-mail em «Usuários de teste».\n"
               "3. Em «Credenciais», crie «ID do cliente OAuth», tipo «App para computador», e baixe o arquivo .json.\n"
               "4. Escolha o arquivo aqui e clique em «Entrar com o Google».\n\n"
               "Enquanto o projeto estiver «em teste», o Google pede para autorizar de novo a cada 7 dias.")
        ttk.Label(f, text=txt, wraplength=540, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Button(f, text="Abrir o Google Cloud", command=lambda: webbrowser.open(URL)).grid(row=1, column=0, sticky="w", pady=8)
        v = tk.StringVar(value=config.ler().get("google_credencial", ""))
        ttk.Label(f, text="Arquivo .json:").grid(row=2, column=0, sticky="w")
        ttk.Entry(f, textvariable=v).grid(row=2, column=1, sticky="ew", padx=4)
        ttk.Button(f, text="Procurar…", command=lambda: v.set(filedialog.askopenfilename(
            parent=j, filetypes=[("Credencial", "*.json")]) or v.get())).grid(row=2, column=2)
        lbl = ttk.Label(f, text="Sem a credencial? Use «Outro e-mail» com uma senha de app do Google.", foreground="#6b7280")
        lbl.grid(row=3, column=0, columnspan=3, sticky="w", pady=6)
        parar = threading.Event()

        def ir():
            try:
                cred = K.ler_credencial_google(v.get())
            except K.ErroCorreio as e:
                messagebox.showwarning(TITULO, str(e), parent=j)
                return
            config.gravar(google_credencial=v.get())
            b.configure(state="disabled")
            lbl.configure(text="Continue no navegador: entre na sua conta e clique em «Permitir». Esta janela espera você.")

            def deu(c):
                j.destroy()
                K.esquecer_motor(c["id"])
                self.recarregar(c["id"])

            def falhou(e):
                if j.winfo_exists():
                    b.configure(state="normal")
                    lbl.configure(text=str(e))
            self.fazer(lambda: K.conectar_google(cred, cancelar=parar), deu, "Aguardando autorização no navegador…", falhou)
        b = ttk.Button(f, text="Entrar com o Google", style="Grande.TButton", command=ir)
        b.grid(row=4, column=2, sticky="e")
        j.bind("<Destroy>", lambda e: parar.set())
        j.var, j.ir, j.lbl = v, ir, lbl
        return j

    def conectar_outro(self, atual=None):
        a = atual or {}
        j, f = self._janela("Conectar e-mail")
        nomes = list(K.PROVEDORES)
        v = {k: tk.StringVar(value=str(a.get(k, p))) for k, p in (("email", ""), ("nome", ""), ("imap", K.PROVEDORES[nomes[0]][0]),
             ("imap_porta", 993), ("smtp", K.PROVEDORES[nomes[0]][2]), ("smtp_porta", 465), ("usuario", ""))}
        v["senha"] = tk.StringVar()
        v["prov"] = tk.StringVar(value=nomes[-1] if atual else nomes[0])
        dica = ttk.Label(f, foreground="#6b7280", wraplength=500, justify="left")

        def trocou(*_):
            i, ip, s, sp = K.PROVEDORES[v["prov"].get()]
            for k, x in (("imap", i), ("imap_porta", ip), ("smtp", s), ("smtp_porta", sp)):
                v[k].set(x)
            dica.configure(text={
                nomes[0]: "Crie a senha em myaccount.google.com/apppasswords (precisa da verificação em duas etapas ligada). A senha "
                          "normal da conta não funciona.",
                nomes[-1]: "Os endereços dos servidores estão na página de ajuda do seu provedor, em «configurar IMAP». Outlook, "
                           "Hotmail e Microsoft 365 não aceitam senha por este caminho."}.get(
                v["prov"].get(), "Crie uma «senha de app» na página de segurança da sua conta."))
        for n, (rot, k) in enumerate((("Provedor:", "prov"), ("Seu nome:", "nome"), ("E-mail:", "email"), ("Senha:", "senha"),
                                      ("Servidor de entrada (IMAP):", "imap"), ("Porta:", "imap_porta"),
                                      ("Servidor de saída (SMTP):", "smtp"), ("Porta:", "smtp_porta"),
                                      ("Usuário (se for diferente):", "usuario"))):
            ttk.Label(f, text=rot).grid(row=n, column=0, sticky="w", pady=2)
            if k == "prov":
                w = ttk.Combobox(f, textvariable=v[k], values=nomes, state="readonly")
                w.bind("<<ComboboxSelected>>", trocou)
            else:
                w = ttk.Entry(f, textvariable=v[k], show="•" if k == "senha" else "")
            w.grid(row=n, column=1, sticky="ew", padx=(6, 0))
        dica.grid(row=20, column=0, columnspan=2, sticky="w", pady=8)
        if not atual:
            trocou()

        def ir():
            d = {k: x.get().strip() for k, x in v.items() if k not in ("prov", "senha")}
            if not K.enderecos(d["email"]) or not d["imap"] or not d["smtp"] or not v["senha"].get():
                messagebox.showwarning(TITULO, "Preencha e-mail, senha e os dois servidores.", parent=j)
                return
            try:
                d["imap_porta"], d["smtp_porta"] = int(d["imap_porta"]), int(d["smtp_porta"])
            except ValueError:
                messagebox.showwarning(TITULO, "As portas são números (normalmente 993 e 465).", parent=j)
                return
            senha = v["senha"].get()
            if "gmail" in d["imap"]:
                senha = senha.replace(" ", "")           # o Google mostra a senha de app com espaços
            import cofre
            prova = {**a, **d, "tipo": "imap", "id": a.get("id", "prova"), "senha_cifrada": cofre.proteger(senha)}
            b.configure(state="disabled")

            def testar():
                m = K.ContaImap(prova)
                m.conectar()                              # só grava a conta se o servidor aceitar
                m.desconectar()

            def deu(_):
                if not atual:
                    prova.pop("id")
                c = K.salvar_conta(prova)
                K.esquecer_motor(c["id"])
                j.destroy()
                self.recarregar(c["id"])
            self.fazer(testar, deu, "Conferindo com o servidor…", lambda e: (
                j.winfo_exists() and b.configure(state="normal"), self._erro(e)))
        b = ttk.Button(f, text="Conectar", style="Grande.TButton", command=ir)
        b.grid(row=21, column=1, sticky="e")
        j.v, j.ir, j.b = v, ir, b
        return j

    def criar_interno(self):
        import config
        j, f = self._janela("Correio interno")
        comp = config.compartilhada()
        ttk.Label(f, wraplength=500, justify="left", text=(
            "Você ganha um endereço, como «ana.souza@equipe», e conversa com os colegas que também usam o app.\n\n" + (
                f"As mensagens ficam na pasta da equipe:\n{config.pasta_dados()}\nQuem tem acesso a essa pasta no Windows consegue "
                "abrir os arquivos: não use para senhas ou assuntos sigilosos." if comp else
                "Atenção: a «Pasta da equipe» ainda não foi configurada. Sem ela, o correio funciona só neste computador. Configure "
                "em «Pasta da equipe», com a mesma pasta de rede em todos os computadores."))).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        vn, vs = tk.StringVar(value=os.environ.get("USERNAME", "").replace(".", " ").title()), tk.StringVar()
        ttk.Label(f, text="Seu nome:").grid(row=1, column=0, sticky="w")
        ttk.Entry(f, textvariable=vn).grid(row=1, column=1, sticky="ew", pady=2)
        ttk.Label(f, text="Setor (opcional):").grid(row=2, column=0, sticky="w")
        ttk.Combobox(f, textvariable=vs, values=["Compras", "Vendas", "Financeiro", "Marketing", "Administrativo", "RH", "TI"]).grid(
            row=2, column=1, sticky="ew", pady=2)
        lbl = ttk.Label(f, foreground="#6d28d9")
        lbl.grid(row=3, column=1, sticky="w")

        def mostra(*_):
            lbl.configure(text=f"Seu endereço: {correio_interno.login_de(vn.get())}@{correio_interno.DOMINIO}")
        vn.trace_add("write", mostra)
        mostra()

        def ir():
            try:
                c = correio_interno.criar(vn.get(), vs.get())
            except (K.ErroCorreio, OSError, TimeoutError) as e:
                messagebox.showwarning(TITULO, str(e), parent=j)
                return
            j.destroy()
            K.esquecer_motor(c["id"])
            self.recarregar(c["id"])
        ttk.Button(f, text="Criar meu endereço", style="Grande.TButton", command=ir).grid(row=4, column=1, sticky="e", pady=8)
        j.vn, j.vs, j.ir = vn, vs, ir
        return j

    def contas(self):
        j, f = self._janela("Contas de correio")
        tv = ttk.Treeview(f, columns=("t",), show="tree headings", height=6)
        tv.heading("#0", text="Endereço")
        tv.heading("t", text="Tipo")
        tv.column("#0", width=280)
        tv.grid(row=0, column=0, columnspan=2, sticky="ew")
        tipos = {"google": "Gmail (autorizado no Google)", "imap": "IMAP / SMTP", "interno": "Correio interno"}

        def encher():
            tv.delete(*tv.get_children())
            for c in K.contas():
                tv.insert("", "end", iid=c["id"], text=c["email"], values=(tipos[c["tipo"]],))
            if self.conta and tv.exists(self.conta["id"]):
                tv.selection_set(self.conta["id"])
        ttk.Label(f, text="Assinatura (vai no fim das mensagens desta conta):").grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))
        t = tk.Text(f, height=4, width=60, font=("Segoe UI", 9))
        t.grid(row=2, column=0, columnspan=2, sticky="ew")
        va = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Avisar no sino quando chegar mensagem nova", variable=va).grid(row=3, column=0, columnspan=2, sticky="w", pady=4)

        def atual():
            s = tv.selection()
            return next((c for c in K.contas() if s and c["id"] == s[0]), None)

        def mostrar(*_):
            c = atual()
            t.delete("1.0", "end")
            if c:
                t.insert("1.0", c.get("assinatura", ""))
                va.set(c.get("avisar", True))

        def salvar():
            c = atual()
            if c:
                K.salvar_conta({**c, "assinatura": t.get("1.0", "end").strip(), "avisar": va.get()})
                if self.conta and c["id"] == self.conta["id"]:
                    self.conta = atual()
                self.status.set("Conta atualizada.")

        def remover():
            c = atual()
            if c and messagebox.askyesno(TITULO, f"Remover {c['email']} deste app?\n\nAs mensagens continuam no servidor; só a cópia "
                                                 "deste computador e a senha guardada são apagadas.", parent=j):
                K.remover_conta(c["id"])
                j.destroy()
                self.recarregar()

        def nova(g):
            j.destroy()
            g()

        def senha():
            c = atual()
            if c and c["tipo"] == "imap":
                nova(lambda: self.conectar_outro(c))
            elif c and c["tipo"] == "google":
                nova(self.conectar_gmail)
        tv.bind("<<TreeviewSelect>>", mostrar)
        r = ttk.Frame(f)
        r.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        for x, c in (("+ Gmail", lambda: nova(self.conectar_gmail)), ("+ Outro e-mail", lambda: nova(self.conectar_outro)),
                     ("+ Correio interno", lambda: nova(self.criar_interno)), ("Entrar de novo", senha), ("Remover", remover)):
            ttk.Button(r, text=x, command=c).pack(side="left", padx=(0, 4))
        ttk.Button(r, text="Salvar", command=salvar, style="Grande.TButton").pack(side="right")
        encher()
        mostrar()
        j.txt, j.salvar, j.remover = t, salvar, remover
        return j

    # ================================================================== contatos
    def contatos(self, escolher=None):
        j, f = self._janela("Contatos", 600)
        interno = self.conta["tipo"] == "interno"
        tv = ttk.Treeview(f, columns=("e", "v", "u"), show="tree headings", height=14, selectmode="extended" if escolher else "browse")
        for c, t, w in (("#0", "Nome", 190), ("e", "Endereço", 220), ("v", "Mensagens", 80), ("u", "Última", 80)):
            tv.heading(c, text=t)
            tv.column(c, width=w)
        vb = tk.StringVar()
        ttk.Label(f, text="Favoritos primeiro, depois com quem você mais fala. Procurar:").grid(row=0, column=0, sticky="w")
        ttk.Entry(f, textvariable=vb).grid(row=0, column=1, sticky="ew")
        tv.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=6)

        def encher(*_):
            tv.delete(*tv.get_children())
            lst = [c for c in K.contatos() if c["email"].endswith("@" + correio_interno.DOMINIO) == interno]
            if interno:                        # no correio interno, todos os colegas aparecem
                ja = {c["email"] for c in lst}
                lst += [{"email": f"{u['login']}@{correio_interno.DOMINIO}", "nome": f"{u['nome']}" + (
                    f" ({u['setor']})" if u.get("setor") else "")} for u in correio_interno.usuarios()
                    if f"{u['login']}@{correio_interno.DOMINIO}" not in ja]
            for c in lst:
                if vb.get().lower() in (c["email"] + c.get("nome", "")).lower():
                    tv.insert("", "end", iid=c["email"], text=("★ " if c.get("favorito") else "") + (c.get("nome") or ""),
                              values=(c["email"], c.get("vezes", 0), quando(c.get("ultima", ""))))
        vb.trace_add("write", encher)

        def sel():
            return list(tv.selection())

        def favorito():
            for e in sel():
                c = next((x for x in K.contatos() if x["email"] == e), {})
                K.alterar_contato(e, favorito=not c.get("favorito"), nome=c.get("nome") or tv.item(e, "text"))
            encher()
            self._pintar_pastas()

        def novo():
            e = simpledialog.askstring(TITULO, "Endereço do contato (pode ser «Nome <endereço>»):", parent=j)
            for n, x in K.enderecos(e or ""):
                K.alterar_contato(x, nome=n)
            encher()

        def apagar():
            for e in sel():
                K.remover_contato(e)
            encher()
            self._pintar_pastas()

        def usar():
            s = sel()
            if s:
                j.destroy()
                escolher(", ".join(s)) if escolher else self.escrever(para=", ".join(s))

        def hist():
            if sel():
                e = sel()[0]
                j.destroy()
                self.historico(e)
        r = ttk.Frame(f)
        r.grid(row=2, column=0, columnspan=2, sticky="ew")
        bot = [("★ Favorito", favorito), ("Novo contato", novo), ("Remover", apagar)] + ([] if escolher else [("Histórico", hist)])
        for x, c in bot:
            ttk.Button(r, text=x, command=c).pack(side="left", padx=(0, 4))
        ttk.Button(r, text="Usar" if escolher else "Escrever", command=usar, style="Grande.TButton").pack(side="right")
        tv.bind("<Double-1>", lambda e: usar())
        encher()
        j.tv, j.favorito, j.hist, j.usar = tv, favorito, hist, usar
        return j


class Compositor(tk.Toplevel):
    """Janela para escrever. anexos: caminhos ou (nome, bytes)."""

    def __init__(self, pag: PaginaCorreio, para="", cc="", assunto="", texto="", anexos=(), resposta=None, rascunho=None,
                 assinar=True):
        super().__init__(pag)
        self.pag, self.conta, self.resposta, self.rascunho = pag, pag.conta, resposta, rascunho
        self.anexos = list(anexos)
        self.title("Nova mensagem")
        self.geometry("760x580")
        pag.compositores.append(self)
        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text=f"De: {self.conta['email']}", foreground="#6b7280").grid(row=0, column=0, columnspan=3, sticky="w")
        self.v = {}
        interno = self.conta["tipo"] == "interno"
        sug = [c["email"] for c in K.contatos() if c["email"].endswith("@equipe") == interno]
        if interno:
            sug = list(dict.fromkeys(sug + [f"{u['login']}@equipe" for u in correio_interno.usuarios()] + ["todos"]))
        for n, (k, rot, val) in enumerate((("para", "Para:", para), ("cc", "Cc:", cc), ("cco", "Cco (oculto):", ""),
                                           ("assunto", "Assunto:", assunto)), 1):
            ttk.Label(f, text=rot).grid(row=n, column=0, sticky="w", pady=2)
            self.v[k] = tk.StringVar(value=val)
            if k == "assunto":
                w = ttk.Entry(f, textvariable=self.v[k])
            else:
                w = ttk.Combobox(f, textvariable=self.v[k], values=sug)
                w.bind("<KeyRelease>", lambda e, k=k, w=w: self._sugerir(e, k, w, sug))
                w.bind("<<ComboboxSelected>>", lambda e, k=k: self._juntar(k))
                w.configure(postcommand=lambda k=k: setattr(self, "_antes", self.v[k].get()))
                ttk.Button(f, text="Contatos", command=lambda k=k: pag.contatos(lambda s, k=k: self._por(k, s))).grid(
                    row=n, column=2, padx=(4, 0))
            w.grid(row=n, column=1, sticky="ew")
        self._antes = ""
        rod = ttk.Frame(f)
        rod.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        self.b = ttk.Button(rod, text="Enviar", style="Grande.TButton", command=self.enviar)
        self.b.pack(side="right")
        ttk.Button(rod, text="Salvar rascunho", command=self.salvar).pack(side="right", padx=6)
        ttk.Button(rod, text="⊕ Anexar…", command=self.anexar).pack(side="left")
        self.cb_anexos = tk.Listbox(f, height=0, relief="flat", bg="#f8fafc", font=("Segoe UI", 9))
        self.cb_anexos.bind("<Double-1>", lambda e: self._tirar())
        self.cb_anexos.bind("<Delete>", lambda e: self._tirar())
        self.txt = tk.Text(f, font=("Segoe UI", 10), wrap="word", undo=True, padx=8, pady=6)
        self.txt.grid(row=5, column=0, columnspan=3, sticky="nsew", pady=(6, 0))
        f.rowconfigure(5, weight=1)
        ass = self.conta.get("assinatura", "") if assinar else ""
        self.txt.insert("1.0", ("\n\n--\n" + ass if ass else "") + texto)
        self.txt.mark_set("insert", "1.0")
        self._pintar_anexos()
        self._base = self._estado()
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.bind("<Control-Return>", lambda e: (self.enviar(), "break")[1])
        self.txt.focus_set() if para else None

    def _estado(self):
        return [x.get() for x in self.v.values()] + [self.txt.get("1.0", "end-1c"), len(self.anexos)]

    def _por(self, k, s):
        a = self.v[k].get().strip().rstrip(",;")
        self.v[k].set(f"{a}, {s}" if a else s)
        self.lift()

    def _juntar(self, k):
        """Escolher na lista acrescenta ao que já estava digitado."""
        partes = re.split(r"[,;]\s*", self._antes)
        novo = self.v[k].get()
        fixos = [p for p in partes[:-1] if p.strip()]
        if partes[-1].strip() and K.enderecos(partes[-1]) and partes[-1].strip() != novo:
            fixos.append(partes[-1].strip())
        self.v[k].set(", ".join(fixos + [novo]))

    def _sugerir(self, e, k, w, sug):
        t = re.split(r"[,;]\s*", self.v[k].get())[-1].lower().strip()
        w["values"] = [s for s in sug if t in s.lower()] or sug

    def anexar(self, caminhos=None):
        cs = caminhos or filedialog.askopenfilenames(title="Anexar", parent=self)
        self.anexos += list(cs)
        self._pintar_anexos()

    def _tirar(self):
        for i in reversed(self.cb_anexos.curselection()):
            del self.anexos[i]
        self._pintar_anexos()

    def _pintar_anexos(self):
        lb = self.cb_anexos
        lb.delete(0, "end")
        for a in self.anexos:
            lb.insert("end", f" ⊕ {os.path.basename(a) if isinstance(a, str) else a[0]}     (dois cliques retira)")
        if self.anexos:
            lb.configure(height=min(len(self.anexos), 4))
            lb.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        else:
            lb.grid_remove()

    def _dados(self):
        d = {k: x.get().strip() for k, x in self.v.items()}
        return d["para"], d["assunto"], self.txt.get("1.0", "end-1c"), d["cc"], d["cco"], list(self.anexos), self.resposta

    def enviar(self):
        para, ass, txt, cc, cco, anexos, resp = self._dados()
        if not anexos and re.search(r"(?i)\b(em anexo|anexei|segue(m)? anexo|anexado)", txt.split("\n>")[0].split("---------- Mensagem")[0]):
            if not messagebox.askyesno(TITULO, "Você escreveu sobre um anexo, mas não anexou nada. Enviar assim mesmo?", parent=self):
                return
        if not ass and not messagebox.askyesno(TITULO, "Enviar sem assunto?", parent=self):
            return
        m, rasc = K.motor(self.conta), self.rascunho
        self.b.configure(state="disabled", text="Enviando…")

        def trab():
            r = m.enviar(para, ass, txt, cc, cco, anexos, resp)
            if rasc:
                try:
                    m.excluir("rascunhos", [rasc])
                except K.ErroCorreio:
                    pass
            return r

        def deu(aviso):
            self._sair()
            self.pag.status.set("Mensagem enviada.")
            self.pag.conta and self.pag.listar()
            if aviso:
                messagebox.showwarning(TITULO, aviso, parent=self.pag)

        def falhou(e):
            if self.winfo_exists():                 # o texto continua na tela: nada se perde
                self.b.configure(state="normal", text="Enviar")
            self.pag._erro(e)
        self.pag.fazer(trab, deu, "Enviando…", falhou)

    def salvar(self, depois=None):
        para, ass, txt, cc, cco, anexos, resp = self._dados()
        m, ant = K.motor(self.conta), self.rascunho

        def deu(_):
            self._sair()
            self.pag.status.set("Rascunho salvo.")
            self.pag.conta and self.pag.listar()
        self.pag.fazer(lambda: m.salvar_rascunho(para, ass, txt, cc, cco, anexos, resp, ant), deu, "Salvando rascunho…")

    def fechar(self) -> bool:
        """Fecha a janela; se há texto novo, pergunta. Devolve False se a pessoa desistiu de fechar."""
        if self._estado() != self._base:
            r = messagebox.askyesnocancel(TITULO, "Guardar esta mensagem em Rascunhos?", parent=self)
            if r is None:
                return False
            if r:
                self.salvar()
                return False                    # fecha sozinha quando o rascunho estiver salvo
        self._sair()
        return True

    def _sair(self):
        if self in self.pag.compositores:
            self.pag.compositores.remove(self)
        if self.winfo_exists():
            self.destroy()
