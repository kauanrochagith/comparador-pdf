"""Aba 'Pedidos e notas': conferência item a item."""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import dois_arquivos
import entradas
import pedidos_conferencia as pc
import pedidos_extracao as px

TITULO = "GoDocs"
CORES = {pc.ST_OK: "#d6f5dc", pc.ST_DIV: "#fff1c2", pc.ST_FALTA: "#fbd9d9", pc.ST_SOBRA: "#dde7ff"}


def _br(v, casas=2):
    return "" if v is None else pc._br(v, casas)


def _q(v):
    return "" if v is None else pc._qtd(v)


def _detalhes(conf) -> dict | None:
    try:
        import painel
        return painel.detalhes_conferencia(conf)
    except Exception:  # noqa: BLE001
        return None


class PainelPedidos(ttk.Frame):
    def __init__(self, pai, status: tk.StringVar) -> None:
        super().__init__(pai)
        self.status = status
        self.conf: pc.Conferencia | None = None
        self.var_a = tk.StringVar()
        self.var_b = tk.StringVar()
        self.var_modo = tk.StringVar(value="completo")
        self.var_destacar = tk.BooleanVar(value=True)
        self.var_fmt_dif = tk.StringVar(value="xlsx")
        self.var_incluir = tk.BooleanVar(value=True)
        self.var_remover = tk.BooleanVar(value=False)
        self._montar()

    def _montar(self) -> None:
        topo = ttk.Frame(self, padding=12)
        topo.pack(fill="x")
        topo.columnconfigure(1, weight=1)
        for lin, (rot, var) in enumerate((("Referência (A) — o que está CERTO:", self.var_a),
                                           ("Documento a conferir (B):", self.var_b))):
            ttk.Label(topo, text=rot).grid(row=lin, column=0, sticky="w", pady=3)
            ttk.Entry(topo, textvariable=var).grid(row=lin, column=1, sticky="ew", padx=6)
            ttk.Button(topo, text="Procurar…", command=lambda v=var: self._escolher(v)).grid(row=lin, column=2)
        ttk.Label(topo, text="Aceita PDF, Word (.docx), Excel (.xlsx) e CSV. Ex.: A = pedido, B = nota fiscal.",
                  foreground="#666").grid(row=2, column=1, sticky="w", padx=6)

        tipo = ttk.LabelFrame(self, text="Tipo de conferência", padding=(12, 6))
        tipo.pack(fill="x", padx=12)
        ttk.Radiobutton(tipo, text="Completa: quantidades, preços, totais, itens faltando/sobrando",
                        value="completo", variable=self.var_modo).pack(anchor="w")
        ttk.Radiobutton(tipo, text="Só preços: A é a tabela de preços, confere o valor unitário de cada item do B",
                        value="precos", variable=self.var_modo).pack(anchor="w")

        saida = ttk.LabelFrame(self, text="Os 2 arquivos gerados", padding=(12, 6))
        saida.pack(fill="x", padx=12, pady=(8, 0))
        ttk.Label(saida, text="Diferenças em:").grid(row=0, column=0, sticky="w")
        for col, (v, t) in enumerate((("xlsx", "Excel (com fórmulas)"), ("pdf", "PDF"), ("docx", "Word")), start=1):
            ttk.Radiobutton(saida, text=t, value=v, variable=self.var_fmt_dif).grid(row=0, column=col, sticky="w",
                                                                                    padx=(0, 12))
        ttk.Label(saida, text="Corrigido: no mesmo formato do B (PDF, Word, Excel ou CSV)", foreground="#666").grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(2, 0))
        ttk.Checkbutton(saida, text="Incluir itens que faltam no B", variable=self.var_incluir).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Checkbutton(saida, text="Remover itens a mais no B", variable=self.var_remover).grid(
            row=2, column=2, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Checkbutton(saida, text="Destacar correções", variable=self.var_destacar).grid(
            row=2, column=4, sticky="w", pady=(4, 0))

        botoes = ttk.Frame(self, padding=12)
        botoes.pack(fill="x")
        self.btn_conferir = ttk.Button(botoes, text="Conferir", style="Grande.TButton", command=self._conferir)
        self.btn_conferir.pack(side="left")
        self.btn_dois = ttk.Button(botoes, text="Gerar os 2 arquivos (diferenças + corrigido)…",
                                   style="Grande.TButton", command=self._gerar_dois, state="disabled")
        self.btn_dois.pack(side="left", padx=8)
        self.btn_itens = ttk.Button(botoes, text="Ver itens lidos", command=self._ver_itens, state="disabled")
        self.btn_itens.pack(side="left")
        self.progresso = ttk.Progressbar(botoes, mode="indeterminate", length=120)   # aparece só trabalhando

        self.lbl_resumo = ttk.Label(self, text="", font=("Segoe UI", 10, "bold"), padding=(12, 0))
        self.lbl_resumo.pack(fill="x")
        self.lbl_alerta = ttk.Label(self, text="", foreground="#9c0006", padding=(12, 0), wraplength=880)
        self.lbl_alerta.pack(fill="x")

        quadro = ttk.Frame(self, padding=12)
        quadro.pack(fill="both", expand=True)
        cols = (("status", "Status", 100), ("cod", "Código", 70), ("desc", "Descrição", 200),
                ("qa", "Qtd A", 55), ("qb", "Qtd B", 55), ("ua", "Unit. A", 75), ("ub", "Unit. B", 75),
                ("ta", "Total A", 85), ("tb", "Total B", 85), ("obs", "Observações", 320))
        self.tabela = ttk.Treeview(quadro, columns=[c[0] for c in cols], show="headings")
        for c, t, w in cols:
            self.tabela.heading(c, text=t)
            self.tabela.column(c, width=w, stretch=c in ("desc", "obs"),
                               anchor="e" if c in ("qa", "qb", "ua", "ub", "ta", "tb") else "w")
        for st, cor in CORES.items():
            self.tabela.tag_configure(st, background=cor)
        sy = ttk.Scrollbar(quadro, orient="vertical", command=self.tabela.yview)
        sx = ttk.Scrollbar(quadro, orient="horizontal", command=self.tabela.xview)
        self.tabela.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.tabela.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        quadro.rowconfigure(0, weight=1)
        quadro.columnconfigure(0, weight=1)

    # ------------------------------------------------------------------ ações
    def _escolher(self, var: tk.StringVar) -> None:
        c = filedialog.askopenfilename(title="Escolher arquivo", filetypes=entradas.TIPOS_DIALOGO)
        if c:
            var.set(c)

    def _ocupado(self, sim: bool, msg: str) -> None:
        self.status.set(msg)
        estado_fim = "normal" if (self.conf and not sim) else "disabled"
        self.btn_conferir.configure(state="disabled" if sim else "normal")
        for b in (self.btn_dois, self.btn_itens):
            b.configure(state=estado_fim)
        if sim:
            self.progresso.pack(side="right")
            self.progresso.start(12)
        else:
            self.progresso.stop()
            self.progresso.pack_forget()

    def _rodar(self, msg, trabalho, ao_terminar) -> None:
        self._ocupado(True, msg)

        def alvo():
            try:
                r = trabalho()
                self.after(0, ao_terminar, r)
            except Exception as e:  # noqa: BLE001
                self.after(0, self._erro, e)

        threading.Thread(target=alvo, daemon=True).start()

    def _erro(self, e: Exception) -> None:
        self._ocupado(False, "Erro.")
        messagebox.showerror(TITULO, f"Não foi possível concluir:\n\n{e}")

    def _conferir(self) -> None:
        a, b = self.var_a.get().strip().strip('"'), self.var_b.get().strip().strip('"')
        for rot, c in (("a referência (A)", a), ("o documento a conferir (B)", b)):
            if not c or not os.path.isfile(c):
                messagebox.showwarning(TITULO, f"Escolha um arquivo válido para {rot}.")
                return
        self.conf = None
        self.tabela.delete(*self.tabela.get_children())
        self.lbl_resumo.configure(text="")
        self.lbl_alerta.configure(text="")
        modo = self.var_modo.get()
        self._rodar("Lendo os itens e conferindo…",
                    lambda: pc.conferir(px.extrair(a), px.extrair(b), modo), self._mostrar)

    def _mostrar(self, conf: pc.Conferencia) -> None:
        self.conf = conf
        c = conf.contagem()
        self.lbl_resumo.configure(text=(
            f"A: {len(conf.doc_a.itens)} itens  •  B: {len(conf.doc_b.itens)} itens   →   "
            f"{c[pc.ST_OK]} OK, {c[pc.ST_DIV]} divergente(s), {c[pc.ST_FALTA]} faltando no B, "
            f"{c[pc.ST_SOBRA]} a mais no B"))
        alertas = list(conf.obs_gerais)
        if not conf.doc_a.itens or not conf.doc_b.itens:
            alertas.insert(0, "Não consegui ler itens de um dos arquivos. Clique em 'Ver itens lidos'.")
        self.lbl_alerta.configure(text="\n".join("⚠ " + a for a in alertas))
        ordem = {pc.ST_DIV: 0, pc.ST_FALTA: 1, pc.ST_SOBRA: 2, pc.ST_OK: 3}
        for l in sorted(conf.linhas, key=lambda l: ordem[l.status]):
            a, b = l.a, l.b
            self.tabela.insert("", "end", tags=(l.status,), values=(
                l.status, l.codigo, l.descricao,
                _q(a.qtd) if a else "", _q(b.qtd) if b else "",
                _br(a.unit) if a else "", _br(b.unit) if b else "",
                _br(a.total) if a else "", _br(b.total) if b else "", " • ".join(l.obs)))
        problemas = c[pc.ST_DIV] + c[pc.ST_FALTA] + c[pc.ST_SOBRA]
        self._ocupado(False, "Tudo confere!" if not problemas and not conf.obs_gerais
                      else f"{problemas} item(ns) com problema. Clique em 'Gerar os 2 arquivos'.")

    def _gerar_dois(self) -> None:
        conf = self.conf
        b = conf.doc_b
        ext_corr = os.path.splitext(b.caminho)[1].lower()
        ext_dif = "." + self.var_fmt_dif.get()
        orig_a = conf.doc_a.caminho_original or conf.doc_a.caminho
        orig_b = b.caminho_original or b.caminho
        destinos = dois_arquivos.pedir_destinos(orig_b, ext_dif, ext_corr, [orig_a, orig_b])
        if not destinos:
            return
        dif, corr = destinos
        opts = dict(destacar=self.var_destacar.get(), incluir_faltantes=self.var_incluir.get(),
                    remover_sobras=self.var_remover.get())

        def trabalho():
            dif_real, _ = dois_arquivos.gravar(lambda d: pc.gerar_diferencas(conf, d), dif)
            corr_real, n = dois_arquivos.gravar(lambda d: pc.gerar_corrigido(conf, d, **opts), corr)
            return dif_real, corr_real, n

        def fim(r):
            dif_real, corr_real, n = r
            self._ocupado(False, f"Arquivos salvos em: {os.path.dirname(dif_real)}")
            c = conf.contagem()
            det = f"{n} alteração(ões) aplicada(s) no corrigido."
            if c[pc.ST_FALTA] and not opts["incluir_faltantes"]:
                det += f"\n{c[pc.ST_FALTA]} item(ns) faltando NÃO foram incluídos (opção desmarcada)."
            if c[pc.ST_SOBRA] and not opts["remover_sobras"]:
                det += f"\n{c[pc.ST_SOBRA]} item(ns) a mais foram mantidos (veja o arquivo de diferenças)."
            if b.tipo == "pdf" and c[pc.ST_FALTA] and opts["incluir_faltantes"]:
                det += "\nNo PDF, os itens que faltavam foram incluídos numa página anexa no final."
            import historico
            historico.registrar("Conferir pedidos e notas", [orig_a, orig_b],
                                f"OK {c[pc.ST_OK]} • divergentes {c[pc.ST_DIV]} • faltando {c[pc.ST_FALTA]} • "
                                f"a mais {c[pc.ST_SOBRA]}", [dif_real, corr_real],
                                c[pc.ST_DIV] + c[pc.ST_FALTA] + c[pc.ST_SOBRA], _detalhes(conf))
            dois_arquivos.concluir(dif_real, corr_real, det, (dif, corr))

        self._rodar("Gerando os 2 arquivos…", trabalho, fim)

    def _ver_itens(self) -> None:
        if not self.conf:
            return
        jan = tk.Toplevel(self)
        jan.title("Itens lidos de cada arquivo")
        jan.geometry("980x560")
        abas = ttk.Notebook(jan)
        abas.pack(fill="both", expand=True, padx=8, pady=8)
        for d, rot in ((self.conf.doc_a, "A (referência)"), (self.conf.doc_b, "B (conferido)")):
            f = ttk.Frame(abas, padding=8)
            abas.add(f, text=f"{rot}: {d.nome}")
            mapa = ", ".join(f"{px.NOMES_CAMPOS[c]} ← “{h}”" for c, h in d.colunas.items() if h) or "nenhuma"
            info = (f"Itens: {len(d.itens)}   •   Leitura: {d.metodo}   •   Soma dos itens: R$ {_br(d.soma_itens)}"
                    + (f"   •   Total informado: R$ {_br(d.total_informado)}" if d.total_informado is not None else "")
                    + f"\nColunas reconhecidas: {mapa}")
            ttk.Label(f, text=info, wraplength=940).pack(anchor="w")
            for a in d.avisos:
                ttk.Label(f, text="⚠ " + a, foreground="#9c0006").pack(anchor="w")
            cols = ("pag", "cod", "desc", "marca", "un", "qtd", "unit", "total")
            tv = ttk.Treeview(f, columns=cols, show="headings")
            for c, t, w in (("pag", "Pág./linha", 70), ("cod", "Código", 80), ("desc", "Descrição", 300),
                            ("marca", "Marca", 100), ("un", "Un.", 45), ("qtd", "Qtd", 60),
                            ("unit", "Unit.", 80), ("total", "Total", 90)):
                tv.heading(c, text=t)
                tv.column(c, width=w, anchor="e" if c in ("qtd", "unit", "total") else "w")
            for it in d.itens:
                tv.insert("", "end", values=(it.pagina, it.codigo, it.descricao, it.marca, it.unidade,
                                             _q(it.qtd), _br(it.unit), _br(it.total)))
            tv.pack(fill="both", expand=True, pady=(6, 0))
        ttk.Label(jan, text="Se algo foi lido errado, o mais confiável é exportar o documento para Excel no sistema "
                            "de origem e usar a planilha no lugar do PDF.", foreground="#666").pack(pady=(0, 8))
