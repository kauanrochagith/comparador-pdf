"""Tela da agenda de vencimentos: cartões com totais, calendário do mês e lista de contas."""
from __future__ import annotations

import calendar
import datetime as dt
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import vencimentos as V
from ferramenta_simples import CORES, ErroFuncao, br, data, numero
from ui_desktop import Dica
from ui_ferramentas import TITULO, PaginaBase

AJUDA = """
@vencimentos
P: Guarda tudo o que tem data para pagar, receber ou lembrar, e avisa no sino do app antes de vencer. Os boletos e as notas podem ser lidos direto do arquivo, sem digitar.
1. Clique em «Importar boletos e notas» e escolha os PDFs dos boletos ou os XMLs das notas; confira a lista e confirme. Ou clique em «Nova conta» para digitar.
2. Veja no calendário os dias com contas; clique num dia para ver só as contas dele.
3. Quando pagar, selecione a conta e clique em «Marcar como paga».
D: Os avisos aparecem só dentro do app, no sino. Em «Meu espaço» você escolhe com quantos dias de antecedência quer ser avisado.
D: Conta que se repete (aluguel, internet) cria sozinha a próxima quando você marca a atual como paga.
D: Usando uma pasta da equipe («Trabalhar em equipe»), todos veem a mesma agenda.
D: Boleto que vence em sábado, domingo ou feriado normalmente pode ser pago no próximo dia útil; a lista mostra esse dia. Para impostos a regra pode ser outra: confirme com o contador.
- Nova conta: Abre o formulário para digitar uma conta a pagar, a receber ou um lembrete.
- Importar boletos e notas: Lê a linha digitável dos boletos em PDF, as parcelas das notas em XML e planilhas com data e valor. Mostra o que encontrou antes de gravar e ignora o que já está na agenda.
- Marcar como paga: Dá baixa nas contas selecionadas. Se a conta se repete, a próxima é criada.
- Editar: Abre a conta selecionada para mudar qualquer informação. Dois cliques na conta fazem o mesmo.
- Excluir: Apaga as contas selecionadas da agenda. O arquivo do boleto não é apagado.
- Copiar código do boleto: Copia a linha digitável para colar no aplicativo do banco.
- Abrir arquivo: Abre o boleto ou a nota de onde a conta veio.
- Exportar: Salva a lista que está na tela em Excel ou PDF.
- Mostrar: Escolhe se a lista mostra só o que está em aberto, o que já foi pago ou tudo.
- Tipo: Filtra por contas a pagar, a receber ou lembretes.
- Buscar: Mostra só as contas que têm esse texto na descrição, categoria, centro de custo ou contato.
- Mês anterior: Mostra o mês anterior no calendário.
- Próximo mês: Mostra o mês seguinte no calendário.
- Hoje: Volta o calendário para o mês atual e mostra todas as contas.
"""

MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]


class PaginaVencimentos(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai, padding=(12, 8))
        self.status = status
        hoje = dt.date.today()
        self.mes = hoje.replace(day=1)
        self.dia: dt.date | None = None
        topo = ttk.Frame(self)
        topo.pack(fill="x")
        bts = (("+ Nova conta", lambda: self.editar({}), "Digitar uma conta, um recebimento ou um lembrete"),
               ("Importar boletos e notas…", self.importar, "Ler boletos em PDF, notas em XML ou planilhas"),
               ("✔ Marcar como paga", self.pagar, "Dar baixa nas contas selecionadas"),
               ("Editar", self.editar_sel, "Mudar a conta selecionada"),
               ("Excluir", self.excluir, "Apagar da agenda as contas selecionadas"),
               ("Copiar código do boleto", self.copiar, "Copia a linha digitável para colar no banco"),
               ("Abrir arquivo", self.abrir_arq, "Abre o boleto ou a nota de origem"),
               ("Exportar…", self.exportar, "Salvar a lista em Excel ou PDF"))
        for i, (t, f, d) in enumerate(bts):
            b = ttk.Button(topo, text=t, command=f, style="Grande.TButton" if i < 2 else "TButton")
            b.pack(side="left", padx=(0, 5))
            Dica(b, d)
        self.cartoes = tk.Frame(self)
        self.cartoes.pack(fill="x", pady=8)
        meio = ttk.Frame(self)
        meio.pack(fill="both", expand=True)
        esq = ttk.Frame(meio)
        esq.pack(side="left", fill="y", padx=(0, 10))
        cab = ttk.Frame(esq)
        cab.pack(fill="x")
        b1 = ttk.Button(cab, text="◀", width=3, command=lambda: self._mudar_mes(-1))
        b1.pack(side="left")
        Dica(b1, "Mês anterior")
        self.lbl_mes = tk.Label(cab, font=("Segoe UI", 11, "bold"), fg="#1e3a5f", width=17)
        self.lbl_mes.pack(side="left", expand=True)
        b2 = ttk.Button(cab, text="▶", width=3, command=lambda: self._mudar_mes(1))
        b2.pack(side="left")
        Dica(b2, "Próximo mês")
        b3 = ttk.Button(cab, text="Hoje", width=6, command=self._hoje)
        b3.pack(side="left", padx=(4, 0))
        self.cal = tk.Canvas(esq, width=334, height=312, bg="#ffffff", highlightthickness=1,
                             highlightbackground="#cbd5e1", cursor="hand2")
        self.cal.pack(pady=6)
        self.cal.bind("<Button-1>", self._clicou_dia)
        tk.Label(esq, text="Vermelho: a pagar   Verde: a receber   Azul: lembrete", fg="#64748b",
                 font=("Segoe UI", 8)).pack(anchor="w")
        dr = ttk.Frame(meio)
        dr.pack(side="left", fill="both", expand=True)
        fl = ttk.Frame(dr)
        fl.pack(fill="x")
        self.v_sit = tk.StringVar(value="Em aberto")
        self.v_tipo = tk.StringVar(value="Todos")
        self.v_busca = tk.StringVar()
        for rot, v, ops in (("Mostrar:", self.v_sit, ["Em aberto", "Pagas", "Todas"]),
                            ("Tipo:", self.v_tipo, ["Todos", *V.TIPOS.values()])):
            ttk.Label(fl, text=rot).pack(side="left")
            cb = ttk.Combobox(fl, textvariable=v, values=ops, state="readonly", width=11)
            cb.pack(side="left", padx=(4, 10))
            cb.bind("<<ComboboxSelected>>", lambda e: self.listar())
        ttk.Label(fl, text="Buscar:").pack(side="left")
        ttk.Entry(fl, textvariable=self.v_busca, width=22).pack(side="left", padx=4)
        self.v_busca.trace_add("write", lambda *_: self.listar())
        self.lbl = tk.Label(dr, fg="#475569", anchor="w", font=("Segoe UI", 9, "bold"))
        self.lbl.pack(fill="x", pady=(6, 2))
        f = ttk.Frame(dr)
        f.pack(fill="both", expand=True)
        cols = (("data", "Vencimento", 100), ("desc", "Descrição", 250), ("valor", "Valor", 95), ("sit", "Situação", 118),
                ("cat", "Categoria", 95), ("centro", "Centro de custo", 125))
        self.tv = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings", selectmode="extended")
        for c, t, w in cols:
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, stretch=c == "desc", anchor="e" if c == "valor" else "w")
        for n, c in CORES.items():
            self.tv.tag_configure(n, background=c)
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(side="left", fill="both", expand=True)
        self.tv.bind("<Double-1>", lambda e: self.editar_sel() if self.tv.identify_row(e.y) else None)
        self.tv.bind("<Delete>", lambda e: self.excluir())
        self.vazio = tk.Label(f, bg="#ffffff", fg="#64748b", font=("Segoe UI", 11), justify="center",
                              text="Nenhuma conta aqui.\n\nImporte os boletos (PDF) e as notas (XML)\nou clique em "
                                   "«+ Nova conta».")
        self.bind("<Map>", lambda e: self.atualizar() if e.widget is self else None)
        self.atualizar()

    # ---------------------------------------------------------------- desenho
    def atualizar(self):
        for w in self.cartoes.winfo_children():
            w.destroy()
        t, rec = V.totais("pagar"), V.totais("receber")
        for rot, k, cor in (("Vencidas", "vencidas", "#dc2626"), ("Vencem hoje", "hoje", "#ea580c"),
                            ("Próximos 7 dias", "7", "#ca8a04"), ("Próximos 30 dias", "30", "#2563eb")):
            self._cartao(rot, t[k][1], f"{t[k][0]} conta(s) a pagar", cor)
        self._cartao("A receber em 30 dias", rec["30"][1], f"{rec['30'][0]} conta(s)", "#16a34a")
        self.calendario()
        self.listar()

    def _cartao(self, rot, valor, sub, cor):
        c = tk.Frame(self.cartoes, bg="#ffffff", highlightthickness=1, highlightbackground="#e2e8f0")
        c.pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Frame(c, bg=cor, width=5).pack(side="left", fill="y")
        d = tk.Frame(c, bg="#ffffff", padx=10, pady=6)
        d.pack(side="left")
        tk.Label(d, text=rot, bg="#ffffff", fg="#64748b", font=("Segoe UI", 9)).pack(anchor="w")
        tk.Label(d, text=f"R$ {br(valor)}", bg="#ffffff", fg=cor, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        tk.Label(d, text=sub, bg="#ffffff", fg="#94a3b8", font=("Segoe UI", 8)).pack(anchor="w")

    def calendario(self):
        cv = self.cal
        cv.delete("all")
        self.lbl_mes.configure(text=f"{MESES[self.mes.month - 1]} {self.mes.year}")
        import calculadora
        fer = calculadora.feriados(self.mes.year)
        por_dia: dict[str, list] = {}
        for x in V.listar():
            if V.aberto(x):
                por_dia.setdefault(x["data"], []).append(x)
        lw, lh = 47, 47
        for i, n in enumerate(("seg", "ter", "qua", "qui", "sex", "sáb", "dom")):
            cv.create_text(i * lw + lw / 2 + 2, 13, text=n, fill="#64748b", font=("Segoe UI", 8, "bold"))
        self._dias = {}
        for l, semana in enumerate(calendar.Calendar().monthdatescalendar(self.mes.year, self.mes.month)):
            for c, d in enumerate(semana):
                if d.month != self.mes.month:
                    continue
                x0, y0 = c * lw + 3, l * lh + 25
                cts = por_dia.get(d.isoformat(), [])
                fundo = "#dbeafe" if d == self.dia else "#f1f5f9" if c >= 5 or d in fer else "#ffffff"
                cv.create_rectangle(x0, y0, x0 + lw - 3, y0 + lh - 3, fill=fundo,
                                    outline="#2563eb" if d == dt.date.today() else "#e2e8f0",
                                    width=2 if d == dt.date.today() else 1)
                cv.create_text(x0 + 5, y0 + 4, text=str(d.day), anchor="nw", font=("Segoe UI", 9),
                               fill="#b91c1c" if d in fer else "#0f172a")
                x = x0 + 8
                for t, cor in (("pagar", "#dc2626"), ("receber", "#16a34a"), ("lembrete", "#2563eb")):
                    n = sum(1 for k in cts if k["tipo"] == t)
                    if n:
                        cv.create_oval(x - 6, y0 + 26, x + 8, y0 + 40, fill=cor, outline="")
                        cv.create_text(x + 1, y0 + 33, text=str(n) if n < 10 else "+", fill="#ffffff",
                                       font=("Segoe UI", 7, "bold"))
                        x += 14
                self._dias[(c, l)] = d

    def _clicou_dia(self, e):
        d = self._dias.get(((e.x - 3) // 47, (e.y - 25) // 47))
        self.dia = None if d == self.dia else d
        self.calendario()
        self.listar()

    def _mudar_mes(self, n):
        self.mes, self.dia = V.somar_meses(self.mes, n), None
        self.calendario()
        self.listar()

    def _hoje(self):
        self.mes, self.dia = dt.date.today().replace(day=1), None
        self.calendario()
        self.listar()

    def visiveis(self) -> list[dict]:
        sit, tipo, b = self.v_sit.get(), self.v_tipo.get(), self.v_busca.get().lower().strip()
        out = []
        for x in V.listar():
            if self.dia and x["data"] != self.dia.isoformat():
                continue
            if sit == "Em aberto" and x["pago"] or sit == "Pagas" and not x["pago"]:
                continue
            if tipo != "Todos" and V.TIPOS[x["tipo"]] != tipo:
                continue
            if b and b not in " ".join((x["descricao"], x["categoria"], x["centro"], x["contato"])).lower():
                continue
            out.append(x)
        return sorted(out, key=lambda x: (x["data"], x["descricao"]), reverse=sit == "Pagas")

    def listar(self):
        import calculadora
        sel = set(self.tv.selection())
        self.tv.delete(*self.tv.get_children())
        itens = self.visiveis()
        for x in itens:
            s, cor = V.situacao(x)
            d = V._data(x["data"])
            if not x["pago"] and x["linha"] and not calculadora.dia_util(d) and V.dias(x) >= 0:
                s += f" (útil: {calculadora.proximo_dia_util(d):%d/%m})"
            self.tv.insert("", "end", iid=x["id"], tags=(cor,) if cor else (), values=(
                d.strftime("%d/%m/%Y"), x["descricao"], V.texto_valor(x["valor"]), s, x["categoria"], x["centro"]))
        self.tv.selection_set([i for i in sel if self.tv.exists(i)])
        pagar = sum(x["valor"] or 0 for x in itens if x["tipo"] == "pagar")
        rec = sum(x["valor"] or 0 for x in itens if x["tipo"] == "receber")
        onde = f"Dia {self.dia:%d/%m/%Y}" if self.dia else "Todas as datas"
        self.lbl.configure(text=f"{onde}: {len(itens)} item(ns)   •   a pagar R$ {br(pagar)}"
                                + (f"   •   a receber R$ {br(rec)}" if rec else ""))
        if itens:
            self.vazio.place_forget()
        else:
            self.vazio.place(relx=.5, rely=.45, anchor="center")

    # ---------------------------------------------------------------- ações
    def _sel(self, um=False):
        ids = self.tv.selection()
        if not ids:
            messagebox.showinfo(TITULO, "Clique primeiro numa conta da lista.")
            return []
        m = {x["id"]: x for x in V.listar()}
        return [m[i] for i in (ids[:1] if um else ids) if i in m]

    def pagar(self):
        cs = self._sel()
        if not cs:
            return
        if all(x["pago"] for x in cs):
            V.reabrir([x["id"] for x in cs])
            self.status.set(f"{len(cs)} conta(s) voltaram a ficar em aberto.")
        else:
            n = V.pagar([x["id"] for x in cs])
            self.status.set(f"{len(cs)} conta(s) com baixa." + (f" {n} próxima(s) criada(s)." if n else ""))
        self.atualizar()

    def excluir(self):
        cs = self._sel()
        if cs and messagebox.askyesno(TITULO, f"Excluir {len(cs)} conta(s) da agenda?\n\n"
                                      + "\n".join(x["descricao"] for x in cs[:6])):
            V.remover([x["id"] for x in cs])
            self.atualizar()

    def copiar(self):
        cs = self._sel(True)
        if not cs:
            return
        if not cs[0]["linha"]:
            messagebox.showinfo(TITULO, "Esta conta não tem o código do boleto guardado.")
            return
        self.clipboard_clear()
        self.clipboard_append(cs[0]["linha"])
        self.status.set("Código do boleto copiado. Cole no aplicativo do banco e confira valor e favorecido.")

    def abrir_arq(self):
        cs = self._sel(True)
        if cs:
            if cs[0]["arquivo"] and os.path.isfile(cs[0]["arquivo"]):
                os.startfile(cs[0]["arquivo"])  # noqa: S606
            else:
                messagebox.showinfo(TITULO, "Não há arquivo ligado a esta conta (ou ele foi movido).")

    def editar_sel(self):
        cs = self._sel(True)
        if cs:
            self.editar(cs[0])

    def editar(self, c):
        Editor(self, c)

    def importar(self, arquivos=None):
        arqs = arquivos or filedialog.askopenfilenames(
            title="Boletos, notas ou planilhas",
            filetypes=[("Boletos, notas e planilhas", "*.pdf *.xml *.xlsx *.csv *.ofx")])
        if arqs:
            Importador(self, list(arqs))

    precarregar = lambda self, c: self.importar([c])  # noqa: E731

    def exportar(self):
        d = filedialog.asksaveasfilename(title="Salvar lista", defaultextension=".xlsx", initialfile="vencimentos.xlsx",
                                         filetypes=[("Excel", "*.xlsx"), ("PDF", "*.pdf")])
        if d:
            import dois_arquivos
            try:
                real, _ = dois_arquivos.gravar(lambda x: V.exportar(x, self.visiveis()), d)
            except Exception as e:  # noqa: BLE001
                messagebox.showerror(TITULO, f"Não foi possível salvar:\n{e}")
                return
            self.status.set(f"Arquivo salvo em: {real}")
            dois_arquivos.arquivo_pronto(d, real, "Lista salva.")


class Editor(tk.Toplevel):
    """Formulário de uma conta."""

    def __init__(self, pag, c):
        super().__init__(pag)
        self.pag, self.c = pag, c
        self.title("Editar conta" if c.get("id") else "Nova conta")
        self.resizable(False, False)
        self.transient(pag.winfo_toplevel())
        f = ttk.Frame(self, padding=16)
        f.pack()
        todas = V.listar()

        def usados(k):
            return sorted({x[k] for x in todas if x[k]})
        d = V._data(c["data"]) if c.get("data") else (pag.dia or dt.date.today())
        self.v = {}
        campos = (("tipo", "Tipo:", V.TIPOS[c.get("tipo", "pagar")], list(V.TIPOS.values()), "readonly"),
                  ("descricao", "Descrição:", c.get("descricao", ""), None, ""),
                  ("valor", "Valor (R$):", br(c["valor"]) if c.get("valor") is not None else "", None, ""),
                  ("data", "Vencimento:", d.strftime("%d/%m/%Y"), None, ""),
                  ("repetir", "Repetir:", V.REPETIR[c.get("repetir", "")], list(V.REPETIR.values()), "readonly"),
                  ("contato", "Fornecedor ou cliente:", c.get("contato", ""), usados("contato"), ""),
                  ("categoria", "Categoria:", c.get("categoria", ""), usados("categoria") or [
                      "Fornecedores", "Aluguel", "Impostos", "Folha", "Energia e internet", "Serviços"], ""),
                  ("centro", "Centro de custo:", c.get("centro", ""), usados("centro"), ""),
                  ("linha", "Código do boleto:", c.get("linha", ""), None, ""),
                  ("obs", "Observação:", c.get("obs", ""), None, ""))
        for i, (k, rot, val, ops, est) in enumerate(campos):
            ttk.Label(f, text=rot).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 10))
            self.v[k] = tk.StringVar(value=val)
            if ops is not None:
                w = ttk.Combobox(f, textvariable=self.v[k], values=ops, state=est or "normal", width=44)
            else:
                w = ttk.Entry(f, textvariable=self.v[k], width=47)
            w.grid(row=i, column=1, sticky="w")
            if k == "descricao":
                w.focus_set()
        ttk.Label(f, text="Data: dia/mês/ano. Lembrete não precisa de valor.", foreground="#64748b").grid(
            row=20, column=1, sticky="w")
        b = ttk.Frame(f)
        b.grid(row=21, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(b, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(b, text="Salvar", style="Grande.TButton", command=self.salvar).pack(side="right", padx=6)
        self.bind("<Return>", lambda e: self.salvar())
        self.bind("<Escape>", lambda e: self.destroy())

    def salvar(self):
        g = {k: v.get().strip() for k, v in self.v.items()}
        inv = lambda d, t: next(k for k, v in d.items() if v == t)  # noqa: E731
        try:
            nova = data(g["data"], "Vencimento")
            c = dict(self.c, **g)
            c.update(tipo=inv(V.TIPOS, g["tipo"]), repetir=inv(V.REPETIR, g["repetir"]), data=nova,
                     valor=numero(g["valor"], "Valor") if g["valor"] else None)
            if str(self.c.get("data", "")) != nova.isoformat():
                c["dia_base"] = nova.day
            import leitura
            if c["linha"]:
                import fiscal
                b = fiscal.analisar_linha(c["linha"])
                c["linha"] = leitura.digitos(c["linha"])
                if not b.valido and not messagebox.askyesno(
                        TITULO, f"O código do boleto parece errado: {b.problemas[0]}.\n\nSalvar mesmo assim?", parent=self):
                    return
            V.salvar(c)
        except (ErroFuncao, V.ErroVencimento) as e:
            messagebox.showwarning(TITULO, str(e), parent=self)
            return
        self.destroy()
        self.pag.atualizar()


class Importador(tk.Toplevel):
    """Mostra o que foi lido dos arquivos antes de gravar."""

    def __init__(self, pag, arquivos):
        super().__init__(pag)
        self.pag, self.arquivos, self.contas = pag, arquivos, []
        self.title("Importar boletos e notas")
        self.geometry("860x520")
        self.transient(pag.winfo_toplevel())
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        op = ttk.Frame(f)
        op.pack(fill="x")
        self.v_tipo, self.v_cat, self.v_cc = tk.StringVar(value="A pagar"), tk.StringVar(), tk.StringVar()
        ttk.Label(op, text="São contas:").pack(side="left")
        ttk.Combobox(op, textvariable=self.v_tipo, values=["A pagar", "A receber"], state="readonly", width=11).pack(
            side="left", padx=(4, 12))
        for rot, v, k in (("Categoria:", self.v_cat, "categoria"), ("Centro de custo:", self.v_cc, "centro")):
            ttk.Label(op, text=rot).pack(side="left")
            ttk.Combobox(op, textvariable=v, values=sorted({x[k] for x in V.listar() if x[k]}), width=18).pack(
                side="left", padx=(4, 12))
        b = ttk.Frame(f)
        b.pack(side="bottom", fill="x", pady=(8, 0))
        self.bt = ttk.Button(b, text="Colocar na agenda", style="Grande.TButton", command=self.gravar, state="disabled")
        self.bt.pack(side="right")
        ttk.Button(b, text="Cancelar", command=self.destroy).pack(side="right", padx=6)
        self.lbl = tk.Label(b, text="Lendo os arquivos…", fg="#1e3a5f", anchor="w", font=("Segoe UI", 9, "bold"))
        self.lbl.pack(side="left")
        self.avisos = tk.Text(f, height=5, wrap="word", font=("Segoe UI", 9), bg="#fffbeb", relief="flat", state="disabled")
        self.avisos.pack(side="bottom", fill="x", pady=(6, 0))
        import ferramenta_simples as F
        self.tv = F.arvore(f, ["Vencimento", "Descrição", "Valor", "Arquivo"], {0: 90, 1: 400, 2: 100, 3: 190})
        import threading
        threading.Thread(target=self._ler, daemon=True).start()

    def _ler(self):
        r = V.ler_documentos(self.arquivos)
        try:
            self.after(0, self._mostrar, *r)
        except (RuntimeError, tk.TclError):
            pass

    def _mostrar(self, contas, avisos):
        if not self.winfo_exists():
            return
        self.contas = contas
        for c in contas:
            self.tv.insert("", "end", values=(V._data(c["data"]).strftime("%d/%m/%Y"), c["descricao"],
                                              V.texto_valor(c["valor"]), os.path.basename(c["arquivo"])))
        self.lbl.configure(text=f"{len(contas)} conta(s) encontradas, soma R$ {br(sum(c['valor'] for c in contas))}.")
        self.avisos.configure(state="normal")
        self.avisos.insert("1.0", "\n".join(avisos) or "Nenhum aviso.")
        self.avisos.configure(state="disabled")
        self.bt.configure(state="normal" if contas else "disabled")

    def gravar(self):
        tipo = "pagar" if self.v_tipo.get() == "A pagar" else "receber"
        if tipo == "receber":       # nas vendas o contato é o cliente, não o emitente
            contas, _ = V.ler_documentos(self.arquivos, tipo)
        else:
            contas = self.contas
        for c in contas:
            c.update(categoria=self.v_cat.get().strip(), centro=self.v_cc.get().strip())
        n, rep = V.salvar_varias(contas)
        self.destroy()
        self.pag.atualizar()
        self.pag.status.set(f"{n} conta(s) na agenda." + (f" {rep} já estavam lá e foram ignoradas." if rep else ""))


assert PaginaBase        # a tela não usa a base comum, mas depende do mesmo módulo de interface
