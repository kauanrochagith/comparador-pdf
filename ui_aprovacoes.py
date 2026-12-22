"""Tela do fluxo de aprovação."""
from __future__ import annotations

import datetime as dt
import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import aprovacoes as A
from ferramenta_simples import CORES, ErroFuncao, br, data, numero
from ui_desktop import Dica
from ui_ferramentas import TITULO

AJUDA = """
@aprovacoes
P: Substitui o «imprime, assina e devolve»: você envia um documento, as pessoas certas aprovam ou recusam, e tudo fica registrado com data e hora.
1. Clique em «Pedir aprovação», escolha o documento e quem precisa aprovar.
2. Cada pessoa recebe o aviso no sino do app dela e vê o pedido em «Para eu decidir».
3. Ela abre o documento, lê e clica em Aprovar ou Recusar.
4. No fim, «Salvar comprovante» gera um PDF com o documento e a lista de quem aprovou.
D: Para funcionar entre computadores, todos precisam usar a mesma pasta em «Trabalhar em equipe».
D: Se o documento for alterado depois do envio, o app bloqueia a aprovação.
D: É um controle interno. Para valor legal, use também a assinatura digital.
- Pedir aprovação: Envia um documento para uma ou mais pessoas.
- Abrir documento: Abre a cópia guardada com o pedido.
- Aprovar: Registra a sua aprovação, com comentário se quiser.
- Recusar: Registra a recusa. O motivo é obrigatório.
- Salvar comprovante: Gera o PDF com o documento e a folha de aprovações.
- Cancelar pedido: Desiste de um pedido que você enviou e que ainda está em análise.
- Meu nome: Como você aparece para os outros. Precisa ser igual ao que eles escolhem ao pedir aprovação.
- Mostrar: Para eu decidir, os que eu enviei ou todos.
"""


class PaginaAprovacoes(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai, padding=(12, 8))
        self.status = status
        t = ttk.Frame(self)
        t.pack(fill="x")
        b = ttk.Button(t, text="+ Pedir aprovação", style="Grande.TButton", command=self.novo)
        b.pack(side="left")
        Dica(b, "Enviar um documento para alguém aprovar")
        ttk.Label(t, text="Mostrar:").pack(side="left", padx=(16, 4))
        self.v = tk.StringVar(value="Para eu decidir")
        cb = ttk.Combobox(t, textvariable=self.v, values=["Para eu decidir", "Que eu enviei", "Todos"], state="readonly", width=17)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.atualizar())
        b = ttk.Button(t, text="Atualizar", command=self.atualizar)
        b.pack(side="left", padx=6)
        self.b_nome = ttk.Button(t, command=self.nome)
        self.b_nome.pack(side="right")
        Dica(self.b_nome, "Como você aparece para os outros")
        p = ttk.PanedWindow(self, orient="horizontal")
        p.pack(fill="both", expand=True, pady=8)
        f = ttk.Frame(p)
        p.add(f, weight=3)
        cols = (("q", "Enviado", 118), ("a", "Assunto", 220), ("d", "De", 110), ("v", "Valor", 85), ("s", "Situação", 90), ("c", "Agora com", 130))
        self.tv = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings")
        for c, r, w in cols:
            self.tv.heading(c, text=r)
            self.tv.column(c, width=w, stretch=c == "a", anchor="e" if c == "v" else "w")
        for n, c in CORES.items():
            self.tv.tag_configure(n, background=c)
        self.tv.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tv.yview)
        sb.pack(side="right", fill="y")
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self.detalhe())
        self.vazio = tk.Label(f, bg="#ffffff", fg="#64748b", font=("Segoe UI", 11), justify="center")
        d = ttk.Frame(p, padding=(10, 0))
        p.add(d, weight=2)
        bs = ttk.Frame(d)
        bs.pack(side="bottom", fill="x", pady=(8, 0))
        self.bts = {}
        for i, (k, r, c) in enumerate((("abrir", "Abrir documento", self.abrir), ("ok", "✔ Aprovar", lambda: self.decidir(True)),
                                       ("nao", "✖ Recusar", lambda: self.decidir(False)), ("comp", "Salvar comprovante…", self.comprovante),
                                       ("canc", "Cancelar pedido", self.cancelar))):
            self.bts[k] = ttk.Button(bs, text=r, command=c, state="disabled")
            self.bts[k].grid(row=i // 3, column=i % 3, padx=2, pady=2, sticky="ew")
            bs.columnconfigure(i % 3, weight=1)
        self.det = tk.Text(d, wrap="word", font=("Segoe UI", 10), relief="flat", bg="#f8fafc", padx=12, pady=10, width=40, state="disabled")
        self.det.pack(fill="both", expand=True)
        self.det.tag_configure("h", font=("Segoe UI", 12, "bold"), foreground="#1e3a5f", spacing3=6)
        self.det.tag_configure("ok", foreground="#15803d", font=("Segoe UI", 10, "bold"))
        self.det.tag_configure("nao", foreground="#b91c1c", font=("Segoe UI", 10, "bold"))
        self.bind("<Map>", lambda e: self.atualizar() if e.widget is self else None)
        self.atualizar()

    def atualizar(self):
        self.b_nome.configure(text=f"Meu nome: {A.eu()}")
        sel = self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        m, qual = A.eu(), self.v.get()
        self.ps = {}
        for p in A.listar():
            meu = any(A._igual(q, m) for q in A.da_vez(p))
            if qual == "Para eu decidir" and not meu or qual == "Que eu enviei" and not A._igual(p["de"], m):
                continue
            self.ps[p["id"]] = p
            e = A.estado(p)
            self.tv.insert("", "end", iid=p["id"], tags=({"Aprovado": "ok", "Recusado": "erro", "Em análise": "aviso"}.get(e, "total"),), values=(
                A._q(p["quando"]), p["assunto"], p["de"], br(p["valor"]) if p["valor"] else "", e, ", ".join(A.da_vez(p))))
        self.tv.selection_set([i for i in sel if self.tv.exists(i)] or list(self.ps)[:1])
        if self.ps:
            self.vazio.place_forget()
        else:
            self.vazio.configure(text={"Para eu decidir": "Nada esperando a sua decisão.", "Que eu enviei": "Você ainda não enviou pedidos."}.get(
                qual, "Nenhum pedido ainda."))
            self.vazio.place(relx=.5, rely=.4, anchor="center")
        self.detalhe()

    def _p(self):
        s = self.tv.selection()
        return self.ps.get(s[0]) if s else None

    def detalhe(self):
        p = self._p()
        t = self.det
        t.configure(state="normal")
        t.delete("1.0", "end")
        m = A.eu()
        if p:
            t.insert("end", p["assunto"] + "\n", "h")
            t.insert("end", f"Documento: {p['arquivo']}\nDe: {p['de']}, {A._q(p['quando'])}\n")
            if p["valor"]:
                t.insert("end", f"Valor: R$ {br(p['valor'])}\n")
            if p["prazo"]:
                d = dt.date.fromisoformat(p["prazo"])
                t.insert("end", f"Responder até: {d:%d/%m/%Y}" + (" (passou do prazo)" if d < dt.date.today() and A.da_vez(p) else "") + "\n")
            if p["recado"]:
                t.insert("end", f"\n«{p['recado']}»\n")
            t.insert("end", "\nAndamento" + (" (um de cada vez)" if p["em_ordem"] and len(p["passos"]) > 1 else "") + "\n", "h")
            for s in p["passos"]:
                tag = {"aprovado": "ok", "recusado": "nao"}.get(s["decisao"], "")
                t.insert("end", {"aprovado": "✔ ", "recusado": "✖ "}.get(s["decisao"], "○ ") + s["quem"], tag)
                t.insert("end", f" — {s['decisao'] or 'esperando'} {A._q(s['quando'])}\n" + (f"     {s['recado']}\n" if s["recado"] else ""))
        else:
            t.insert("end", "Selecione um pedido para ver os detalhes.")
        t.configure(state="disabled")
        meu = bool(p) and any(A._igual(q, m) for q in A.da_vez(p))
        for k, ok in (("abrir", p), ("ok", meu), ("nao", meu), ("comp", p and A.estado(p) != "Em análise"),
                      ("canc", p and A._igual(p["de"], m) and A.estado(p) == "Em análise")):
            self.bts[k].configure(state="normal" if ok else "disabled")

    def _tentar(self, f):
        try:
            f()
        except (ErroFuncao, TimeoutError, OSError) as e:
            messagebox.showwarning(TITULO, str(e))
        self.atualizar()

    def abrir(self):
        p = self._p()
        if p:
            os.startfile(A.documento(p))  # noqa: S606

    def decidir(self, sim):
        p = self._p()
        if not p:
            return
        r = simpledialog.askstring(TITULO, "Comentário (opcional):" if sim else "Motivo da recusa:", parent=self)
        if r is None:
            return
        self._tentar(lambda: A.decidir(p["id"], sim, r))
        self.status.set("Decisão registrada.")

    def cancelar(self):
        p = self._p()
        if p and messagebox.askyesno(TITULO, f"Cancelar o pedido «{p['assunto']}»?"):
            self._tentar(lambda: A.cancelar(p["id"]))

    def comprovante(self):
        p = self._p()
        d = p and filedialog.asksaveasfilename(title="Salvar comprovante", defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                               initialfile=f"aprovacao_{os.path.splitext(p['arquivo'])[0]}.pdf")
        if d:
            import dois_arquivos
            real, _ = dois_arquivos.gravar(lambda x: A.comprovante(p, x), d)
            dois_arquivos.arquivo_pronto(d, real, "Comprovante salvo.")

    def nome(self):
        n = simpledialog.askstring(TITULO, "Seu nome, como os outros vão procurar:", initialvalue=A.eu(), parent=self)
        if n:
            self._tentar(lambda: A.definir_nome(n))

    def novo(self, arquivo=""):
        return Novo(self, arquivo)

    def precarregar(self, c):
        self.novo(c)


class Novo(tk.Toplevel):
    def __init__(self, pag, arquivo=""):
        super().__init__(pag)
        self.pag = pag
        self.title("Pedir aprovação")
        self.resizable(False, False)
        self.transient(pag.winfo_toplevel())
        f = ttk.Frame(self, padding=16)
        f.pack()
        self.v = {k: tk.StringVar() for k in ("arquivo", "assunto", "valor", "prazo", "quem")}
        self.v["arquivo"].set(arquivo)
        self.ordem = tk.BooleanVar(value=True)
        for i, (k, r, w) in enumerate((("arquivo", "Documento:", 42), ("assunto", "Assunto:", 52), ("valor", "Valor (opcional):", 16),
                                       ("prazo", "Responder até (opcional):", 16))):
            ttk.Label(f, text=r).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 10))
            e = ttk.Frame(f)
            e.grid(row=i, column=1, sticky="w")
            ttk.Entry(e, textvariable=self.v[k], width=w).pack(side="left")
            if k == "arquivo":
                ttk.Button(e, text="Procurar…", command=lambda: self.v["arquivo"].set(
                    filedialog.askopenfilename(parent=self) or self.v["arquivo"].get())).pack(side="left", padx=4)
        ttk.Label(f, text="Quem aprova:").grid(row=5, column=0, sticky="nw", pady=4)
        q = ttk.Frame(f)
        q.grid(row=5, column=1, sticky="w")
        l = ttk.Frame(q)
        l.pack(anchor="w")
        cb = ttk.Combobox(l, textvariable=self.v["quem"], values=[p for p in A.pessoas() if not A._igual(p, A.eu())], width=30)
        cb.pack(side="left")
        cb.bind("<Return>", lambda e: (self.add(), "break")[1])
        ttk.Button(l, text="Adicionar", command=self.add).pack(side="left", padx=4)
        ttk.Button(l, text="Remover", command=lambda: [self.lb.delete(i) for i in self.lb.curselection()]).pack(side="left")
        self.lb = tk.Listbox(q, height=4, width=52, activestyle="none")
        self.lb.pack(anchor="w", pady=4)
        ttk.Checkbutton(f, text="Um de cada vez, na ordem da lista", variable=self.ordem).grid(row=6, column=1, sticky="w")
        ttk.Label(f, text="Recado:").grid(row=7, column=0, sticky="nw", pady=4)
        self.txt = tk.Text(f, height=4, width=52, font=("Segoe UI", 9), relief="solid", bd=1, wrap="word")
        self.txt.grid(row=7, column=1, sticky="w", pady=4)
        import config
        if not config.compartilhada():
            tk.Label(f, text="Atenção: este app ainda usa só este computador. Para outras pessoas receberem o pedido, configure a pasta em "
                     "«Trabalhar em equipe».", fg="#b45309", wraplength=470, justify="left").grid(row=8, column=0, columnspan=2, sticky="w")
        b = ttk.Frame(f)
        b.grid(row=9, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(b, text="Enviar", style="Grande.TButton", command=self.enviar).pack(side="left", padx=6)
        ttk.Button(b, text="Cancelar", command=self.destroy).pack(side="left")
        self.bind("<Escape>", lambda e: self.destroy())

    def add(self):
        n = self.v["quem"].get().strip()
        if n and n not in self.lb.get(0, "end"):
            self.lb.insert("end", n)
        self.v["quem"].set("")

    def enviar(self):
        self.add()
        try:
            v = {k: x.get().strip() for k, x in self.v.items()}
            A.enviar(v["arquivo"].strip('"'), list(self.lb.get(0, "end")), v["assunto"], self.txt.get("1.0", "end"), self.ordem.get(),
                     data(v["prazo"]).isoformat() if v["prazo"] else "", numero(v["valor"]) if v["valor"] else None)
        except (ErroFuncao, OSError) as e:
            messagebox.showwarning(TITULO, str(e), parent=self)
            return
        self.destroy()
        self.pag.v.set("Que eu enviei")
        self.pag.atualizar()
        self.pag.status.set("Pedido enviado.")
