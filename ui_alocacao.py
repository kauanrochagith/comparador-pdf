"""Aba 'Alocação': modelo (arquivo 1) x documento com informações (arquivo 2)."""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import alocacao as al
import alocacao_export as ax
import dois_arquivos
import entradas

TITULO = "GoDocs"
CORES = {al.ST_OK: "#d6f5dc", al.ST_AJUSTAR: "#fff1c2", al.ST_SEM_INFO: "#fbd9d9", al.ST_FORA: "#dde7ff"}
FORMATOS = {"pdf": ("Arquivo PDF", ".pdf"), "docx": ("Documento do Word", ".docx"), "xlsx": ("Planilha do Excel", ".xlsx")}


class PainelAlocacao(ttk.Frame):
    def __init__(self, pai, status: tk.StringVar) -> None:
        super().__init__(pai)
        self.status = status
        self.conf: al.ConferenciaAlocacao | None = None
        self.var_1 = tk.StringVar()
        self.var_2 = tk.StringVar()
        self.var_layout = tk.StringVar(value="arquivo1")
        self.var_formato = tk.StringVar(value="pdf")
        self._montar()

    def _montar(self) -> None:
        topo = ttk.Frame(self, padding=12)
        topo.pack(fill="x")
        topo.columnconfigure(1, weight=1)
        for lin, (rot, var) in enumerate((("Arquivo 1 — MODELO (como deve ficar):", self.var_1),
                                           ("Arquivo 2 — documento com as informações:", self.var_2))):
            ttk.Label(topo, text=rot).grid(row=lin, column=0, sticky="w", pady=3)
            ttk.Entry(topo, textvariable=var).grid(row=lin, column=1, sticky="ew", padx=6)
            ttk.Button(topo, text="Procurar…", command=lambda v=var: self._escolher(v)).grid(row=lin, column=2)
        ttk.Label(topo, text="O modelo diz em quais tópicos (setores, áreas…) cada pessoa deve estar. "
                             "O arquivo 2 traz os dados das pessoas.", foreground="#666").grid(row=2, column=1, sticky="w", padx=6)

        saida = ttk.LabelFrame(self, text="Documento final", padding=(12, 6))
        saida.pack(fill="x", padx=12)
        ttk.Label(saida, text="Layout:").grid(row=0, column=0, sticky="nw")
        self.rb_layout = {}
        for i, (val, txt) in enumerate((("arquivo1", "Layout do arquivo 1 (modelo)"),
                                        ("arquivo2", "Layout do arquivo 2"),
                                        ("nenhum", "Nenhum layout (lista simples: uma linha por pessoa)"))):
            rb = ttk.Radiobutton(saida, text=txt, value=val, variable=self.var_layout)
            rb.grid(row=i, column=1, columnspan=3, sticky="w")
            self.rb_layout[val] = (rb, txt)
        ttk.Label(saida, text="Formato:").grid(row=3, column=0, sticky="w", pady=(6, 0))
        for col, (val, txt) in enumerate((("pdf", "PDF"), ("docx", "Word (.docx)"), ("xlsx", "Excel (.xlsx, com fórmulas)")),
                                         start=1):
            ttk.Radiobutton(saida, text=txt, value=val, variable=self.var_formato).grid(
                row=3, column=col, sticky="w", pady=(6, 0), padx=(0, 14))

        botoes = ttk.Frame(self, padding=12)
        botoes.pack(fill="x")
        self.btn_conferir = ttk.Button(botoes, text="Conferir", style="Grande.TButton", command=self._conferir)
        self.btn_conferir.pack(side="left")
        self.btn_gerar = ttk.Button(botoes, text="Gerar os 2 arquivos (diferenças + organizado)…",
                                    style="Grande.TButton", command=self._gerar_dois, state="disabled")
        self.btn_gerar.pack(side="left", padx=8)
        self.btn_lido = ttk.Button(botoes, text="Ver o que foi lido", command=self._ver_lido, state="disabled")
        self.btn_lido.pack(side="left")
        self.progresso = ttk.Progressbar(botoes, mode="indeterminate", length=120)   # aparece só trabalhando

        self.lbl_resumo = ttk.Label(self, text="", font=("Segoe UI", 10, "bold"), padding=(12, 0))
        self.lbl_resumo.pack(fill="x")
        self.lbl_alerta = ttk.Label(self, text="", foreground="#9c0006", padding=(12, 0), wraplength=900)
        self.lbl_alerta.pack(fill="x")

        quadro = ttk.Frame(self, padding=12)
        quadro.pack(fill="both", expand=True)
        cols = (("nome", "Nome", 170), ("st", "Status", 120), ("mod", "Tópicos no modelo", 230),
                ("doc", "Tópicos no arquivo 2", 200), ("inc", "Incluir em", 160), ("ret", "Retirar de", 120))
        self.tabela = ttk.Treeview(quadro, columns=[c[0] for c in cols], show="headings")
        for c, t, w in cols:
            self.tabela.heading(c, text=t)
            self.tabela.column(c, width=w, stretch=True)
        for st, cor in CORES.items():
            self.tabela.tag_configure(st, background=cor)
        sb = ttk.Scrollbar(quadro, orient="vertical", command=self.tabela.yview)
        self.tabela.configure(yscrollcommand=sb.set)
        self.tabela.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    # ------------------------------------------------------------------ ações
    def _escolher(self, var):
        c = filedialog.askopenfilename(title="Escolher arquivo", filetypes=entradas.TIPOS_DIALOGO)
        if c:
            var.set(c)

    def _ocupado(self, sim, msg):
        self.status.set(msg)
        self.btn_conferir.configure(state="disabled" if sim else "normal")
        for b in (self.btn_gerar, self.btn_lido):
            b.configure(state="normal" if (self.conf and not sim) else "disabled")
        if sim:
            self.progresso.pack(side="right")
            self.progresso.start(12)
        else:
            self.progresso.stop()
            self.progresso.pack_forget()

    def _rodar(self, msg, trabalho, fim):
        self._ocupado(True, msg)

        def alvo():
            try:
                r = trabalho()
                self.after(0, fim, r)
            except Exception as e:  # noqa: BLE001
                self.after(0, self._erro, e)

        threading.Thread(target=alvo, daemon=True).start()

    def _erro(self, e):
        self._ocupado(False, "Erro.")
        messagebox.showerror(TITULO, f"Não foi possível concluir:\n\n{e}")

    def _conferir(self):
        a, b = self.var_1.get().strip().strip('"'), self.var_2.get().strip().strip('"')
        for rot, c in (("o arquivo 1 (modelo)", a), ("o arquivo 2 (informações)", b)):
            if not c or not os.path.isfile(c):
                messagebox.showwarning(TITULO, f"Escolha um arquivo válido para {rot}.")
                return
        self.conf = None
        self.tabela.delete(*self.tabela.get_children())
        self._rodar("Lendo os arquivos e conferindo…", lambda: al.conferir(a, b), self._mostrar)

    def _mostrar(self, conf: al.ConferenciaAlocacao):
        self.conf = conf
        for val, est in (("arquivo1", ax.estilo_de(conf.modelo)), ("arquivo2", ax.estilo_de(conf.doc))):
            rb, txt = self.rb_layout[val]
            rb.configure(text=f"{txt} — detectado: {ax.NOMES_ESTILO[est]}")
        c = conf.contagem()
        self.lbl_resumo.configure(text=(
            f"{len(conf.modelo.topicos)} tópicos no modelo  •  {c[al.ST_OK]} pessoa(s) já corretas, "
            f"{c[al.ST_AJUSTAR]} para ajustar, {c[al.ST_SEM_INFO]} sem dados no arquivo 2, "
            f"{c[al.ST_FORA]} fora do modelo"))
        alertas = [f"Arquivo 1: {a}" for a in conf.modelo.avisos] + [f"Arquivo 2: {a}" for a in conf.doc.avisos]
        sem_par = [t for t in {t for l in conf.linhas for t in l.no_doc} if t not in conf.modelo.topicos]
        if sem_par:
            alertas.append("Tópicos do arquivo 2 que não existem no modelo: " + ", ".join(sorted(sem_par)))
        self.lbl_alerta.configure(text="\n".join("⚠ " + a for a in alertas))
        ordem = {al.ST_AJUSTAR: 0, al.ST_SEM_INFO: 1, al.ST_FORA: 2, al.ST_OK: 3}
        for l in sorted(conf.linhas, key=lambda l: ordem[l.status]):
            self.tabela.insert("", "end", tags=(l.status,), values=(
                l.nome, l.status, ", ".join(l.no_modelo), ", ".join(l.no_doc),
                ", ".join(l.faltava), ", ".join(l.sobrava)))
        self._ocupado(False, "Conferência pronta. Escolha o layout e o formato e clique em 'Gerar os 2 arquivos'.")

    def _gerar(self):
        fmt = self.var_formato.get()
        nome_tipo, ext = FORMATOS[fmt]
        base = os.path.splitext(os.path.basename(self.conf.doc.caminho))[0]
        destino = filedialog.asksaveasfilename(
            title="Salvar documento organizado", defaultextension=ext,
            initialdir=os.path.dirname(self.conf.doc.caminho), initialfile=f"{base}_organizado{ext}",
            filetypes=[(nome_tipo, f"*{ext}")])
        if not destino:
            return
        if os.path.abspath(destino) in (os.path.abspath(self.conf.modelo.caminho), os.path.abspath(self.conf.doc.caminho)):
            messagebox.showwarning(TITULO, "Escolha outro nome: não é possível sobrescrever um arquivo de entrada.")
            return
        conf, layout = self.conf, self.var_layout.get()
        funcao = {"pdf": ax.gerar_pdf, "docx": ax.gerar_docx, "xlsx": ax.gerar_excel}[fmt]
        self._rodar("Gerando documento…",
                    lambda: dois_arquivos.gravar(lambda d: funcao(conf, d, layout), destino)[0],
                    lambda real: self._pronto(destino, real))

    def _gerar_dois(self):
        conf, layout, fmt = self.conf, self.var_layout.get(), self.var_formato.get()
        ext = FORMATOS[fmt][1]
        destinos = dois_arquivos.pedir_destinos(conf.doc.caminho, ext, ext,
                                                [conf.modelo.caminho, conf.doc.caminho], sufixo_corr="organizado")
        if not destinos:
            return
        dif, corr = destinos
        funcao = {"pdf": ax.gerar_pdf, "docx": ax.gerar_docx, "xlsx": ax.gerar_excel}[fmt]

        def trabalho():
            dif_real, _ = dois_arquivos.gravar(lambda d: ax.gerar_diferencas(conf, d), dif)
            corr_real, _ = dois_arquivos.gravar(lambda d: funcao(conf, d, layout), corr)
            return dif_real, corr_real

        def fim(r):
            dif_real, corr_real = r
            self._ocupado(False, f"Arquivos salvos em: {os.path.dirname(dif_real)}")
            c = conf.contagem()
            det = (f"{c[al.ST_AJUSTAR]} pessoa(s) ajustada(s); {c[al.ST_SEM_INFO]} do modelo sem dados no arquivo 2 "
                   f"(entram no organizado só com o nome).")
            import historico
            historico.registrar("Organizar alocação", [conf.modelo.caminho, conf.doc.caminho], det.split(";")[0],
                                [dif_real, corr_real], c[al.ST_AJUSTAR])
            dois_arquivos.concluir(dif_real, corr_real, det, (dif, corr))

        self._rodar("Gerando os 2 arquivos…", trabalho, fim)

    def _pronto(self, destino, real):
        self._ocupado(False, f"Arquivo salvo em: {real}")
        dois_arquivos.arquivo_pronto(destino, real, "Documento organizado gerado!")

    def _ver_lido(self):
        jan = tk.Toplevel(self)
        jan.title("O que foi lido de cada arquivo")
        jan.geometry("900x520")
        abas = ttk.Notebook(jan)
        abas.pack(fill="both", expand=True, padx=8, pady=8)
        for leit, rot in ((self.conf.modelo, "Arquivo 1 (modelo)"), (self.conf.doc, "Arquivo 2 (informações)")):
            f = ttk.Frame(abas, padding=8)
            abas.add(f, text=f"{rot}: {leit.nome}")
            ttk.Label(f, text=f"Formato reconhecido: {leit.formato}   •   {len(leit.pessoas)} pessoas   •   "
                              f"Tópicos: {', '.join(leit.topicos) or 'nenhum'}\n"
                              f"Informações (colunas): {', '.join(leit.rotulos) or 'nenhuma'}",
                      wraplength=860).pack(anchor="w")
            for a in leit.avisos:
                ttk.Label(f, text="⚠ " + a, foreground="#9c0006").pack(anchor="w")
            tv = ttk.Treeview(f, columns=("nome", "top", "info"), show="headings")
            for c, t, w in (("nome", "Nome", 180), ("top", "Tópicos", 300), ("info", "Informações", 360)):
                tv.heading(c, text=t)
                tv.column(c, width=w)
            for p in leit.pessoas.values():
                tv.insert("", "end", values=(p.nome, ", ".join(p.topicos),
                                             "  |  ".join(f"{k}: {v}" for k, v in p.campos.items() if v)))
            tv.pack(fill="both", expand=True, pady=(6, 0))
