"""Tela única para todos os cadastros: lista com busca, quadro (arrastar cartões) e ficha."""
from __future__ import annotations

import datetime as dt
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cadastros as D
from ferramenta_simples import CORES, ErroFuncao, br
from ui_desktop import Dica
from ui_ferramentas import TITULO


def _ajuda() -> str:
    out = []
    for c in D.CADASTROS.values():
        out += [f"@{c.chave}", f"P: {c.para}", f"1. Clique em «+ Novo» e preencha a ficha. Só «{next(k.rotulo for k in c.campos if k.obrigatorio)}» "
                "é obrigatório.", "2. Use a lista para procurar e o quadro para ver tudo por etapa.",
                "3. Dois cliques num item abrem a ficha para mudar."]
        out += [f"D: {d}" for d in c.dicas]
        out += ["D: Já tem isso numa planilha? Use «Importar»: o app acha as colunas pelo título.",
                "D: Com a pasta da equipe («Trabalhar em equipe»), todos veem e atualizam o mesmo cadastro."]
        if c.prazo:
            out.append("D: As datas geram avisos no sino do app.")
        out += [f"- {k.rotulo}: {k.ajuda}" for k in c.campos if k.ajuda]
        out += ["- + Novo: Abre uma ficha em branco.", "- Editar: Abre a ficha do item selecionado.",
                "- Excluir: Apaga os itens selecionados, depois de confirmar.",
                "- Importar: Traz registros de uma planilha Excel ou CSV. Repetidos são ignorados.",
                "- Exportar: Salva o que está na tela em Excel ou PDF.", "- Lista: Mostra em tabela; clique no título da coluna para "
                "ordenar.", "- Quadro: Mostra em colunas por etapa; arraste o cartão para mudar de etapa.",
                "- Buscar: Procura em todos os campos, até nas anotações.", "- Mostrar: Filtra por uma etapa ou situação.", ""]
    return "\n".join(out)


AJUDA = _ajuda()


class PaginaCadastro(ttk.Frame):
    def __init__(self, pai, status, cad: D.Cad):
        super().__init__(pai, padding=(12, 8))
        self.status, self.cad = status, cad
        self.modo = "lista"
        self.ordem: tuple[str, bool] | None = None
        topo = ttk.Frame(self)
        topo.pack(fill="x")
        for i, (t, f, d) in enumerate((("+ Novo", lambda: self.editar({}), f"Cadastrar: {cad.um.lower()}"),
                                       ("Editar", self.editar_sel, "Abrir a ficha selecionada"),
                                       ("Excluir", self.excluir, "Apagar os selecionados"),
                                       ("Importar…", self.importar, "Trazer de uma planilha"),
                                       ("Exportar…", self.exportar, "Salvar em Excel ou PDF"))):
            b = ttk.Button(topo, text=t, command=f, style="Grande.TButton" if not i else "TButton")
            b.pack(side="left", padx=(0, 5))
            Dica(b, d)
        if cad.acoes:
            ttk.Separator(topo, orient="vertical").pack(side="left", fill="y", padx=8)
            for t, alvo, d in cad.acoes:
                b = ttk.Button(topo, text=t, command=lambda alvo=alvo: self.acao(alvo))
                b.pack(side="left", padx=(0, 5))
                Dica(b, d)
        self.b_modo = {}
        if cad.situacao:
            ttk.Separator(topo, orient="vertical").pack(side="left", fill="y", padx=8)
            for m, t in (("lista", "Lista"), ("quadro", "Quadro")):
                self.b_modo[m] = ttk.Button(topo, text=t, command=lambda m=m: self.trocar(m))
                self.b_modo[m].pack(side="left", padx=2)
        fl = ttk.Frame(self)
        fl.pack(fill="x", pady=8)
        self.v_busca, self.v_sit = tk.StringVar(), tk.StringVar(value="Todos")
        ttk.Label(fl, text="Buscar:").pack(side="left")
        ttk.Entry(fl, textvariable=self.v_busca, width=34).pack(side="left", padx=(4, 14))
        self.v_busca.trace_add("write", lambda *_: self.atualizar())
        if cad.situacao:
            ttk.Label(fl, text="Mostrar:").pack(side="left")
            cb = ttk.Combobox(fl, textvariable=self.v_sit, state="readonly", width=18, values=["Todos", *self._ops()])
            cb.pack(side="left", padx=4)
            cb.bind("<<ComboboxSelected>>", lambda e: self.atualizar())
        self.lbl = tk.Label(fl, fg="#475569", font=("Segoe UI", 9, "bold"))
        self.lbl.pack(side="right")
        self.area = ttk.Frame(self)
        self.area.pack(fill="both", expand=True)
        self._montar_lista()
        self.cv = tk.Canvas(self.area, bg="#f1f5f9", highlightthickness=0)
        self.sb_q = ttk.Scrollbar(self.area, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=self.sb_q.set)
        self.cv.bind("<Configure>", lambda e: self.desenhar_quadro() if self.modo == "quadro" else None)
        self.cv.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
                     if self.cv.bbox("all") and self.cv.bbox("all")[3] > self.cv.winfo_height() else None)
        self.cv.bind("<ButtonPress-1>", self._pegar)
        self.cv.bind("<B1-Motion>", self._arrastar)
        self.cv.bind("<ButtonRelease-1>", self._soltar)
        self.cv.bind("<Double-1>", lambda e: self._abrir_cartao(e))
        self._drag = None
        self.trocar("lista")
        self.bind("<Map>", lambda e: self.atualizar() if e.widget is self else None)

    def _ops(self):
        return next((k.opcoes for k in self.cad.campos if k.chave == self.cad.situacao), [])

    # ------------------------------------------------------------ lista
    def _montar_lista(self):
        self.f_lista = ttk.Frame(self.area)
        cols = [k for k in self.cad.campos if k.lista]
        self.tv = ttk.Treeview(self.f_lista, columns=[k.chave for k in cols], show="headings", selectmode="extended")
        for k in cols:
            self.tv.heading(k.chave, text=k.rotulo, command=lambda c=k.chave: self._ordenar(c))
            self.tv.column(k.chave, width=k.largura, minwidth=50, stretch=k is cols[0] or k.largura >= 190,
                           anchor="e" if k.tipo in ("valor", "numero") else "w")
        for n, c in CORES.items():
            self.tv.tag_configure(n, background="#f8fafc" if n == "info" else c, foreground="#94a3b8" if n == "info" else "#0f172a")
        sy = ttk.Scrollbar(self.f_lista, orient="vertical", command=self.tv.yview)
        sx = ttk.Scrollbar(self.f_lista, orient="horizontal", command=self.tv.xview)
        self.tv.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<Double-1>", lambda e: self.editar_sel() if self.tv.identify_row(e.y) else None)
        self.tv.bind("<Delete>", lambda e: self.excluir())
        self.vazio = tk.Label(self.f_lista, bg="#ffffff", fg="#64748b", font=("Segoe UI", 11), justify="center")

    def _ordenar(self, c):
        self.ordem = (c, not self.ordem[1] if self.ordem and self.ordem[0] == c else False)
        self.atualizar()

    def trocar(self, modo):
        self.modo = modo
        for m, b in self.b_modo.items():
            b.state(["pressed" if m == modo else "!pressed"])
        self.f_lista.pack_forget()
        self.cv.pack_forget()
        self.sb_q.pack_forget()
        if modo == "lista":
            self.f_lista.pack(fill="both", expand=True)
        else:
            self.sb_q.pack(side="right", fill="y")
            self.cv.pack(fill="both", expand=True)
        self.atualizar()

    def itens(self):
        sit = "" if self.v_sit.get() == "Todos" or self.modo == "quadro" else self.v_sit.get()
        its = D.filtrar(self.cad, self.v_busca.get(), sit)
        if self.ordem:
            c, inv = self.ordem
            cheios = [x for x in its if x.get(c) not in (None, "")]
            its = sorted(cheios, key=lambda x: x[c].lower() if isinstance(x[c], str) else x[c], reverse=inv) + [
                x for x in its if x.get(c) in (None, "")]
        return its

    def atualizar(self):
        its = self.itens()
        t = f"{len(its)} registro(s)"
        if self.cad.somar:
            ab = [x for x in its if x.get(self.cad.situacao) not in self.cad.fim]
            t += f"   •   em andamento: R$ {br(sum(x.get(self.cad.somar) or 0 for x in ab))}"
        self.lbl.configure(text=t)
        if self.modo == "quadro":
            self.desenhar_quadro()
            return
        sel = self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        cols = [k for k in self.cad.campos if k.lista]
        for x in its:
            c = D.cor(self.cad, x)
            self.tv.insert("", "end", iid=x["id"], values=[D.texto(k, x.get(k.chave)) for k in cols], tags=(c,) if c else ())
        self.tv.selection_set([i for i in sel if self.tv.exists(i)])
        if its:
            self.vazio.place_forget()
        else:
            filtro = self.v_busca.get() or self.v_sit.get() != "Todos"
            self.vazio.configure(text="Nada encontrado com esse filtro." if filtro else
                                 f"Nenhum registro ainda.\n\nClique em «+ Novo» para começar\nou em «Importar…» para trazer de uma planilha.")
            self.vazio.place(relx=.5, rely=.42, anchor="center")

    # ------------------------------------------------------------ quadro
    def desenhar_quadro(self):
        cv = self.cv
        cv.delete("all")
        ops = self._ops()
        w = max(cv.winfo_width(), 400)
        lw = w / len(ops)
        self._larg, self._cart = lw, {}
        its = D.filtrar(self.cad, self.v_busca.get())
        prim = next(k for k in self.cad.campos if k.obrigatorio)
        fundo = 0
        desenho = []
        for i, o in enumerate(ops):
            meus = [x for x in its if x.get(self.cad.situacao) == o]
            soma = sum(x.get(self.cad.somar) or 0 for x in meus) if self.cad.somar else 0
            x0 = i * lw + 5
            cv.create_text(x0 + 6, 14, anchor="w", text=f"{o} ({len(meus)})", font=("Segoe UI", 10, "bold"), fill="#1e3a5f", width=lw - 20)
            if soma:
                cv.create_text(x0 + 6, 32, anchor="w", text=f"R$ {br(soma)}", font=("Segoe UI", 8), fill="#64748b")
            y = 48
            for x in meus:
                t1 = cv.create_text(x0 + 14, y + 8, anchor="nw", width=lw - 34, text=str(x[prim.chave])[:90], font=("Segoe UI", 9, "bold"),
                                    fill="#0f172a")
                y1 = cv.bbox(t1)[3] + 2
                sub = []
                for k in self.cad.campos:
                    if k.chave in (prim.chave, self.cad.situacao) or x.get(k.chave) in (None, "") or not k.lista:
                        continue
                    sub.append(("R$ " if k.tipo == "valor" else "") + D.texto(k, x[k.chave]))
                    if len(sub) == 3:
                        break
                t2 = cv.create_text(x0 + 14, y1, anchor="nw", width=lw - 34, text="\n".join(sub), font=("Segoe UI", 8), fill="#475569")
                y2 = (cv.bbox(t2)[3] if sub else y1) + 8
                c = {"erro": "#dc2626", "aviso": "#f59e0b"}.get(D.cor(self.cad, x), "#2563eb")
                r = cv.create_rectangle(x0 + 3, y, x0 + lw - 13, y2, fill="#ffffff", outline="#cbd5e1")
                b = cv.create_rectangle(x0 + 3, y, x0 + 8, y2, fill=c, outline="")
                cv.tag_lower(b, t1)
                cv.tag_lower(r, b)
                self._cart[x["id"]] = (x0 + 3, y, x0 + lw - 13, y2, (r, b, t1, t2))
                y = y2 + 8
            fundo = max(fundo, y)
            desenho.append(x0)
        alt = max(fundo + 20, cv.winfo_height())
        for x0 in desenho:
            f = cv.create_rectangle(x0, 2, x0 + lw - 8, alt - 6, fill="#e2e8f0", outline="")
            cv.tag_lower(f)
        cv.configure(scrollregion=(0, 0, w, alt))
        if not its:
            cv.create_text(w / 2, 150, text="Nenhum registro. Clique em «+ Novo» para começar.", fill="#64748b", font=("Segoe UI", 11))

    def _em(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        return next((i for i, (a, b, c, d, _) in self._cart.items() if a <= x <= c and b <= y <= d), None), x, y

    def _pegar(self, e):
        i, x, y = self._em(e)
        self._drag = (i, x, y, False) if i else None

    def _arrastar(self, e):
        if not self._drag:
            return
        i, x0, y0, mexeu = self._drag
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        if not mexeu and abs(x - x0) + abs(y - y0) < 6:
            return
        for t in self._cart[i][4]:
            self.cv.move(t, x - x0, y - y0)
            self.cv.tag_raise(t)
        self.cv.configure(cursor="fleur")
        self._drag = (i, x, y, True)

    def _soltar(self, e):
        self.cv.configure(cursor="")
        d, self._drag = self._drag, None
        if d and d[3]:
            ops = self._ops()
            o = ops[min(max(int(self.cv.canvasx(e.x) // self._larg), 0), len(ops) - 1)]
            D.mover(self.cad, d[0], o)
            self.atualizar()
            self.status.set(f"Movido para «{o}».")

    def _abrir_cartao(self, e):
        i, *_ = self._em(e)
        if i:
            self.editar(next(x for x in D.listar(self.cad) if x["id"] == i))

    # ------------------------------------------------------------ ações
    def editar_sel(self):
        s = self.tv.selection() if self.modo == "lista" else ()
        if not s:
            messagebox.showinfo(TITULO, "Clique primeiro num item da lista." if self.modo == "lista" else "No quadro, dê dois cliques no cartão.")
            return
        self.editar(next(x for x in D.listar(self.cad) if x["id"] == s[0]))

    def selecionado(self):
        s = self.tv.selection() if self.modo == "lista" else ()
        return next((x for x in D.listar(self.cad) if s and x["id"] == s[0]), None)

    def acao(self, alvo: str):
        import importlib
        mod, func = alvo.split(":")
        return getattr(importlib.import_module(mod), func)(self, self.selecionado())

    def editar(self, x):
        return Ficha(self, x)

    def excluir(self):
        s = self.tv.selection() if self.modo == "lista" else ()
        if not s:
            messagebox.showinfo(TITULO, "Selecione na lista o que quer excluir.")
            return
        if messagebox.askyesno(TITULO, f"Excluir {len(s)} registro(s)?\n\nEles ficam na Lixeira por 90 dias, caso precise recuperar."):
            D.remover(self.cad, s)
            self.atualizar()

    def importar(self):
        a = filedialog.askopenfilename(title="Planilha para importar", filetypes=[("Planilha", "*.xlsx *.csv")])
        if not a:
            return
        try:
            n, r, av = D.importar(self.cad, a)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não consegui importar:\n\n{e}")
            return
        self.atualizar()
        messagebox.showinfo(TITULO, f"{n} registro(s) importados." + (f"\n{r} já existiam e foram ignorados." if r else "")
                            + ("\n\nLinhas com problema:\n" + "\n".join(av[:10]) if av else ""))

    def exportar(self):
        d = filedialog.asksaveasfilename(title="Salvar", defaultextension=".xlsx", initialfile=f"{self.cad.chave}.xlsx",
                                         filetypes=[("Excel", "*.xlsx"), ("PDF", "*.pdf")])
        if d:
            import dois_arquivos
            try:
                real, _ = dois_arquivos.gravar(lambda x: D.exportar(self.cad, x, self.itens()), d)
            except Exception as e:  # noqa: BLE001
                messagebox.showerror(TITULO, f"Não foi possível salvar:\n{e}")
                return
            dois_arquivos.arquivo_pronto(d, real, "Pronto!")


class Ficha(tk.Toplevel):
    def __init__(self, pag: PaginaCadastro, x: dict):
        super().__init__(pag)
        self.pag, self.x = pag, x
        self.title(("Editar — " if x.get("id") else "Novo — ") + pag.cad.um)
        self.resizable(False, False)
        self.transient(pag.winfo_toplevel())
        self.original, self.chave_uso = None, ""
        if x.get("id"):
            import em_uso
            self.chave_uso = f"{pag.cad.chave}:{x['id']}"
            if outros := em_uso.pegar(self.chave_uso):
                tk.Label(self, text=em_uso.aviso(outros), fg="#9a3412", bg="#ffedd5", wraplength=560, justify="left", anchor="w",
                         padx=10, pady=6).pack(fill="x")
            self.bind("<Destroy>", lambda e: em_uso.soltar(self.chave_uso) if e.widget is self else None)
        f = ttk.Frame(self, padding=16)
        f.pack()
        self.v = {}
        todos = D.listar(pag.cad)
        self.original = next((t for t in todos if x.get("id") and t["id"] == x["id"]), None)
        for i, k in enumerate(pag.cad.campos):
            rot = ttk.Label(f, text=k.rotulo + (" *" if k.obrigatorio else "") + ":")
            rot.grid(row=i, column=0, sticky="nw", pady=4, padx=(0, 10))
            if k.tipo == "memo":
                w = tk.Text(f, width=50, height=5, font=("Segoe UI", 9), wrap="word", relief="solid", bd=1)
                w.insert("1.0", x.get(k.chave) or "")
                self.v[k.chave] = w
            else:
                v = self.v[k.chave] = tk.StringVar(value=str(x.get(k.chave) or "") if k.tipo == "nota" else D.texto(k, x.get(k.chave)))
                if k.tipo == "opcao":
                    if not v.get() and k.chave == pag.cad.situacao:
                        v.set(k.opcoes[0])
                    w = ttk.Combobox(f, textvariable=v, values=k.opcoes, width=30, state="readonly" if k.chave == pag.cad.situacao else "normal")
                elif k.tipo == "nota":
                    w = ttk.Combobox(f, textvariable=v, values=["", "1", "2", "3", "4", "5"], state="readonly", width=5)
                elif k.tipo == "arquivo":
                    w = ttk.Frame(f)
                    ttk.Entry(w, textvariable=v, width=38).pack(side="left")
                    ttk.Button(w, text="Procurar…", command=lambda v=v: v.set(filedialog.askopenfilename(parent=self) or v.get())).pack(
                        side="left", padx=3)
                    ttk.Button(w, text="Abrir", command=lambda v=v: os.startfile(v.get()) if os.path.isfile(v.get()) else None).pack(side="left")
                elif k.tipo == "texto" and not k.obrigatorio:       # sugere o que já foi digitado antes
                    w = ttk.Combobox(f, textvariable=v, values=sorted({str(t.get(k.chave)) for t in todos if t.get(k.chave)})[:200], width=47)
                else:
                    w = ttk.Entry(f, textvariable=v, width=50 if k.tipo in ("texto", "email") else 22)
            w.grid(row=i, column=1, sticky="w", pady=2)
            if k.ajuda:
                Dica(w, k.ajuda)
                Dica(rot, k.ajuda)
            if not i or k.obrigatorio:
                self.after(60, w.focus_set)
        b = ttk.Frame(f)
        b.grid(row=99, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Label(b, text="* obrigatório   •   datas: dia/mês/ano", foreground="#94a3b8").pack(side="left")
        ttk.Button(b, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(b, text="Salvar", style="Grande.TButton", command=self.salvar).pack(side="right", padx=6)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Control-Return>", lambda e: self.salvar())

    def salvar(self):
        d = dict(self.x)
        for k, v in self.v.items():
            d[k] = v.get("1.0", "end").strip() if isinstance(v, tk.Text) else v.get()
        if self.original is not None:
            agora = next((t for t in D.listar(self.pag.cad) if t["id"] == self.original["id"]), None)
            if agora is not None and agora != self.original and not messagebox.askyesno(
                    TITULO, "Outra pessoa mudou esta ficha enquanto você editava.\n\nSalvar mesmo assim (as mudanças dela serão "
                    "substituídas pelas suas)?", parent=self):
                return
        try:
            D.salvar(self.pag.cad, d)
        except ErroFuncao as e:
            messagebox.showwarning(TITULO, str(e), parent=self)
            return
        self.destroy()
        self.pag.atualizar()


def _fab(chave):
    return lambda pai, status: PaginaCadastro(pai, status, D.CADASTROS[chave])


for _c in D.CADASTROS:
    globals()["tela_" + _c] = _fab(_c)
assert dt
