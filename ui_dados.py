"""Telas das ferramentas de dados, conferência em lote e automação."""
from __future__ import annotations

import json
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import dados
import dois_arquivos
import ferramentas_pdf as fp
import historico
from ui_ferramentas import TITULO, T_PDF, EntradaArquivo, Opcoes, PaginaBase

T_DOCS = [("PDF, Word, Excel, CSV ou XML", "*.pdf *.docx *.xlsx *.xlsm *.csv *.xml"), ("PDF", "*.pdf")]


def _arvore(pai, colunas: list[tuple[str, str, int]], altura: int = 12) -> ttk.Treeview:
    f = ttk.Frame(pai)
    f.pack(fill="both", expand=True, pady=(6, 0))
    tv = ttk.Treeview(f, columns=[c for c, _, _ in colunas], show="headings", height=altura)
    for c, rot, larg in colunas:
        tv.heading(c, text=rot)
        tv.column(c, width=larg, anchor="w", stretch=c == colunas[-1][0] or larg > 250)
    sb = ttk.Scrollbar(f, orient="vertical", command=tv.yview)
    tv.configure(yscrollcommand=sb.set)
    tv.pack(side="left", fill="both", expand=True)
    sb.pack(side="left", fill="y")
    return tv


class EntradaPasta(ttk.Frame):
    def __init__(self, pai, rotulo: str, var: tk.StringVar | None = None, largura_rotulo: int = 0):
        super().__init__(pai)
        self.var = var or tk.StringVar()
        self.columnconfigure(1, weight=1)
        ttk.Label(self, text=rotulo, width=largura_rotulo or None).grid(row=0, column=0, sticky="w")
        ttk.Entry(self, textvariable=self.var).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(self, text="Pasta…", command=self._procurar).grid(row=0, column=2)

    def _procurar(self):
        p = filedialog.askdirectory(title="Escolher pasta", initialdir=self.get() or None)
        if p:
            self.var.set(os.path.normpath(p))

    def get(self) -> str:
        return self.var.get().strip().strip('"')


def _pasta_ok(p: str, rot: str) -> str:
    if not p or not os.path.isdir(p):
        raise fp.ErroFerramenta(f"Escolha uma pasta válida para {rot}.")
    return p


# ============================================================================ comparação visual

class PaginaComparacaoVisual(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Compare dois PDFs pela APARÊNCIA (pixel a pixel): acha carimbos, assinaturas, "
                                      "logotipos, imagens, cores e mudanças de posição que a comparação de texto não vê "
                                      "— também em PDFs escaneados.", "Comparar visualmente…")
        self.a = EntradaArquivo(self.corpo, "PDF Original (A):", T_PDF)
        self.a.pack(fill="x", pady=2)
        self.b = EntradaArquivo(self.corpo, "Nova Versão (B):  ", T_PDF)
        self.b.pack(fill="x", pady=(2, 8))
        self.opcoes = Opcoes(self.corpo, [
            ("spin", "sens", "Sensibilidade (0-100):", 0, 100, 40),
            ("radio", "dpi", "Precisão:", [("72", "Rápida"), ("100", "Normal"), ("150", "Alta")], "100"),
            ("check", "lado", "Mostrar A e B lado a lado (desmarcado: só o B marcado)", True)])
        self.opcoes.pack(fill="x")

    def precarregar(self, caminho):
        (self.b if self.a.get() else self.a).var.set(caminho)

    def _acionar(self):
        a, b = self.a.get(), self.b.get()
        if not (os.path.isfile(a) and os.path.isfile(b)):
            messagebox.showwarning(TITULO, "Escolha os dois PDFs.")
            return
        op = self.opcoes.valores()
        destino = self.pedir_arquivo_saida(b, "_comparacao_visual", ".pdf", "Arquivo PDF")
        if not destino:
            return
        import comparacao_visual as cv

        def fazer(d):
            msg = cv.comparar(a, b, d, int(op["dpi"]), int(op["sens"]), op["lado"])
            historico.registrar("Comparação visual", [a, b], msg.splitlines()[0], [d])
            return msg
        self.salvar_um("Comparando as páginas…", destino, fazer)


# ============================================================================ busca

class PaginaBusca(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Procure uma palavra, número, CPF, CNPJ, e-mail ou valor em TODOS os arquivos de uma "
                                      "pasta de uma vez: PDFs (inclusive escaneados, com OCR), Word, Excel, CSV e XML. "
                                      "Clique duas vezes num resultado para abrir o arquivo.", "Buscar")
        self.pasta = EntradaPasta(self.corpo, "Pasta:")
        self.pasta.pack(fill="x")
        f = ttk.Frame(self.corpo)
        f.pack(fill="x", pady=6)
        ttk.Label(f, text="Procurar:").pack(side="left")
        self.var_termo = tk.StringVar()
        e = ttk.Entry(f, textvariable=self.var_termo, width=36)
        e.pack(side="left", padx=6)
        e.bind("<Return>", lambda _e: self._acionar())
        self.var_modo = tk.StringVar(value=dados.MODOS_BUSCA["texto"])
        ttk.Combobox(f, values=list(dados.MODOS_BUSCA.values()), textvariable=self.var_modo, state="readonly",
                     width=18).pack(side="left")
        self.var_sub = tk.BooleanVar(value=True)
        self.var_acento = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Incluir subpastas", variable=self.var_sub).pack(side="left", padx=10)
        ttk.Checkbutton(f, text="Ignorar acentos", variable=self.var_acento).pack(side="left")
        self.tv = _arvore(self.corpo, [("arq", "Arquivo", 230), ("pag", "Pág.", 45), ("trecho", "Trecho", 560)])
        self.tv.bind("<Double-1>", lambda _e: self._abrir())
        bt = ttk.Frame(self.corpo)
        bt.pack(fill="x", pady=4)
        ttk.Button(bt, text="Abrir arquivo", command=self._abrir).pack(side="left")
        ttk.Button(bt, text="Abrir pasta do arquivo", command=lambda: self._abrir(True)).pack(side="left", padx=6)
        ttk.Button(bt, text="Exportar resultados para Excel…", command=self._exportar).pack(side="left")
        self.resultados: list[dados.Resultado] = []

    def precarregar(self, caminho):
        self.pasta.var.set(caminho if os.path.isdir(caminho) else os.path.dirname(caminho))

    def _modo(self) -> str:
        return next(k for k, v in dados.MODOS_BUSCA.items() if v == self.var_modo.get())

    def _acionar(self):
        try:
            pasta = _pasta_ok(self.pasta.get(), "a busca")
            modo, termo = self._modo(), self.var_termo.get()
            dados._padrao(termo, modo, True)
        except (fp.ErroFerramenta, dados.ErroDados) as e:
            messagebox.showwarning(TITULO, str(e))
            return
        arquivos = dados.arquivos_da_pasta(pasta, self.var_sub.get())
        if not arquivos:
            messagebox.showinfo(TITULO, "Nenhum PDF, Word, Excel, CSV ou XML nesta pasta.")
            return
        self.tv.delete(*self.tv.get_children())

        def prog(i, n, arq):
            self.after(0, self.status.set, f"Lendo {i + 1}/{n}: {os.path.basename(arq)}…")

        def trabalho():
            return dados.buscar(arquivos, termo, modo, self.var_acento.get(), prog)

        def fim(r):
            self.resultados, erros = r
            for i, x in enumerate(self.resultados):
                self.tv.insert("", "end", iid=str(i), values=(os.path.basename(x.arquivo), x.pagina, x.trecho))
            n_arq = len({x.arquivo for x in self.resultados})
            self.status.set(f"{len(self.resultados)} ocorrência(s) em {n_arq} de {len(arquivos)} arquivo(s)."
                            + (f" {len(erros)} não lido(s)." if erros else ""))
            if erros:
                messagebox.showwarning(TITULO, "Alguns arquivos não puderam ser lidos:\n\n" + "\n".join(erros[:10]))
        self.rodar(f"Procurando em {len(arquivos)} arquivo(s)…", trabalho, fim)

    def _sel(self):
        s = self.tv.selection()
        return self.resultados[int(s[0])] if s else None

    def _abrir(self, pasta=False):
        r = self._sel()
        if r:
            os.startfile(os.path.dirname(r.arquivo) if pasta else r.arquivo)

    def _exportar(self):
        if not self.resultados:
            messagebox.showinfo(TITULO, "Faça uma busca primeiro.")
            return
        d = filedialog.asksaveasfilename(title="Salvar resultados", defaultextension=".xlsx",
                                         initialfile="resultados_busca.xlsx", filetypes=[("Excel", "*.xlsx")])
        if d:
            self.salvar_um("Exportando…", d, lambda x: dados.exportar_busca(self.resultados, self.var_termo.get(), x)
                           or f"{len(self.resultados)} resultado(s) exportado(s).")


# ============================================================================ renomear

class PaginaRenomear(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Dê nomes organizados aos arquivos a partir do CONTEÚDO: tipo do documento, número, "
                                      "empresa e data (ex.: “Nota fiscal 123456 - Distribuidora X - 2026-12-10.pdf”). "
                                      "Por padrão os originais ficam intactos e as cópias renomeadas vão para outra pasta.",
                         "Renomear…")
        self.pasta = EntradaPasta(self.corpo, "Pasta com os arquivos:")
        self.pasta.pack(fill="x")
        f = ttk.Frame(self.corpo)
        f.pack(fill="x", pady=6)
        ttk.Label(f, text="Modelo do nome:").pack(side="left")
        self.var_modelo = tk.StringVar(value=dados.MODELO_PADRAO)
        ttk.Entry(f, textvariable=self.var_modelo, width=46).pack(side="left", padx=6)
        ttk.Button(f, text="Pré-visualizar", command=self._previa).pack(side="left")
        ttk.Label(self.corpo, text="Campos: {tipo} {numero} {empresa} {data} {cnpj} {valor} {nome} (nome atual)",
                  foreground="#777").pack(anchor="w")
        g = ttk.Frame(self.corpo)
        g.pack(fill="x", pady=4)
        self.var_modo = tk.StringVar(value="copiar")
        ttk.Radiobutton(g, text="Copiar para a subpasta “Renomeados” (recomendado)", value="copiar",
                        variable=self.var_modo).pack(side="left")
        ttk.Radiobutton(g, text="Renomear os próprios arquivos", value="mover", variable=self.var_modo).pack(
            side="left", padx=12)
        self.tv = _arvore(self.corpo, [("atual", "Nome atual", 300), ("novo", "Novo nome (duplo clique para editar)", 520)])
        self.tv.bind("<Double-1>", self._editar)
        self.plano: list = []

    def precarregar(self, caminho):
        self.pasta.var.set(caminho if os.path.isdir(caminho) else os.path.dirname(caminho))

    def _arquivos(self):
        pasta = _pasta_ok(self.pasta.get(), "os arquivos")
        arqs = dados.arquivos_da_pasta(pasta, subpastas=False)
        if not arqs:
            raise fp.ErroFerramenta("Nenhum PDF, Word, Excel, CSV ou XML nesta pasta.")
        return arqs

    def _previa(self, depois=None):
        try:
            arqs = self._arquivos()
            dados.nome_por_modelo(dados.InfoDoc(), self.var_modelo.get(), "x.pdf")
        except (fp.ErroFerramenta, dados.ErroDados) as e:
            messagebox.showwarning(TITULO, str(e))
            return

        def fim(plano):
            self.plano = plano
            self.tv.delete(*self.tv.get_children())
            for i, (arq, novo, _) in enumerate(plano):
                self.tv.insert("", "end", iid=str(i), values=(os.path.basename(arq), novo))
            self.status.set(f"{len(plano)} arquivo(s). Confira os nomes e clique em Renomear.")
            if depois:
                depois()
        self.rodar(f"Lendo {len(arqs)} arquivo(s)…", lambda: dados.planejar_renomeacao(arqs, self.var_modelo.get()),
                   fim)

    def _editar(self, _e):
        s = self.tv.selection()
        if not s:
            return
        i = int(s[0])
        arq, novo, info = self.plano[i]
        n = simpledialog.askstring(TITULO, "Novo nome:", initialvalue=novo, parent=self)
        if n and n.strip():
            n = "".join("-" if c in dados._PROIBIDOS else c for c in n.strip())
            ext = os.path.splitext(arq)[1]
            if not n.lower().endswith(ext.lower()):
                n += ext
            self.plano[i] = (arq, n, info)
            self.tv.item(s[0], values=(os.path.basename(arq), n))

    def _acionar(self):
        if not self.plano:
            self._previa(depois=self._confirmar)
            return
        self._confirmar()

    def _confirmar(self):
        mover = self.var_modo.get() == "mover"
        if mover and not messagebox.askyesno(TITULO, f"Renomear {len(self.plano)} arquivo(s) no lugar? "
                                                     "Os nomes antigos não ficam guardados."):
            return
        pasta_saida = None if mover else os.path.join(self.pasta.get(), "Renomeados")
        plano = self.plano

        def fim(feitos):
            self.plano = []
            self.status.set(f"{len(feitos)} arquivo(s) renomeado(s).")
            historico.registrar("Renomear pelo conteúdo", [p[0] for p in plano], f"{len(feitos)} arquivo(s)",
                                feitos[:50])
            if messagebox.askyesno(TITULO, f"{len(feitos)} arquivo(s) renomeado(s).\n\nAbrir a pasta?"):
                os.startfile(pasta_saida or self.pasta.get())
        self.rodar("Renomeando…", lambda: dados.aplicar_renomeacao(plano, pasta_saida, mover), fim)


# ============================================================================ lote

class PaginaLote(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Confira uma PASTA de pedidos contra uma PASTA de notas (ou planilhas) de uma vez. "
                                      "O app descobre sozinho qual nota corresponde a qual pedido pelos códigos dos itens "
                                      "e gera um Excel consolidado com o resumo de cada par e todas as divergências.",
                         "Conferir as pastas…")
        self.a = EntradaPasta(self.corpo, "Pasta de referência (pedidos):", largura_rotulo=28)
        self.a.pack(fill="x", pady=2)
        self.b = EntradaPasta(self.corpo, "Pasta a conferir (notas):", largura_rotulo=28)
        self.b.pack(fill="x", pady=(2, 8))
        self.opcoes = Opcoes(self.corpo, [
            ("radio", "modo", "Conferir:", [("completo", "Tudo (itens, quantidades e valores)"),
                                            ("precos", "Só preços")], "completo"),
            ("check", "corrigidos", "Gerar também o corrigido de cada documento com problema (subpasta “Corrigidos”)",
             True),
            ("check", "sobras", "No corrigido, remover itens que não estão no pedido", False)])
        self.opcoes.pack(fill="x")
        self.tv = _arvore(self.corpo, [("a", "Referência (A)", 220), ("b", "Conferido (B)", 220),
                                       ("sit", "Situação", 130), ("obs", "Detalhe", 300)], altura=10)

    def precarregar(self, caminho):
        p = caminho if os.path.isdir(caminho) else os.path.dirname(caminho)
        (self.b if self.a.get() else self.a).var.set(p)

    def _acionar(self):
        import lote
        try:
            pa, pb = _pasta_ok(self.a.get(), "os pedidos"), _pasta_ok(self.b.get(), "as notas")
        except fp.ErroFerramenta as e:
            messagebox.showwarning(TITULO, str(e))
            return
        op = self.opcoes.valores()
        destino = filedialog.asksaveasfilename(title="Salvar o Excel consolidado", defaultextension=".xlsx",
                                               initialdir=pb, initialfile="conferencia_em_lote.xlsx",
                                               filetypes=[("Excel", "*.xlsx")])
        if not destino:
            return

        def prog(msg):
            self.after(0, self.status.set, msg)

        def trabalho():
            r = lote.conferir_pastas(pa, pb, op["modo"], prog)
            if op["corrigidos"]:
                dois_arquivos.gravar_pasta(lambda p: lote.gerar_corrigidos(r, p, op["sobras"]),
                                           os.path.join(os.path.dirname(destino), "Corrigidos"))
            real, _ = dois_arquivos.gravar(lambda d: lote.gerar_excel(r, d), destino)
            return r, real

        def fim(res):
            r, real = res
            self.tv.delete(*self.tv.get_children())
            for p in r.pares:
                c = p.conf.contagem()
                sit = lote._situacao(c, p.conf)
                det = (f"div. {c['Divergente']} • faltando {c['Faltando no B']} • a mais {c['A mais no B']}"
                       if sit != "Confere" else "")
                self.tv.insert("", "end", values=(p.a.nome, p.b.nome, sit, det))
            for d in r.sem_par_a:
                self.tv.insert("", "end", values=(d.nome, "—", "Sem par", "nenhuma nota corresponde"))
            for d in r.sem_par_b:
                self.tv.insert("", "end", values=("—", d.nome, "Sem par", "nenhum pedido corresponde"))
            txt = lote.resumo_texto(r)
            probl = sum(1 for p in r.pares if lote._situacao(p.conf.contagem(), p.conf) != "Confere")
            import painel
            pares = []
            for p in r.pares:
                try:
                    pares.append({**painel.detalhes_conferencia(p.conf), "a": p.a.nome, "b": p.b.nome})
                except Exception:  # noqa: BLE001
                    pass
            historico.registrar("Conferência em lote", [pa, pb], txt.splitlines()[0],
                                [real] + [p.corrigido for p in r.pares if p.corrigido], probl, {"pares": pares})
            self.status.set(f"Excel salvo em: {real}")
            dois_arquivos.arquivo_pronto(destino, real, txt)
        self.rodar("Lendo os documentos…", trabalho, fim)


# ============================================================================ modelos por fornecedor

class PaginaModelos(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Ensine ao app como se chamam as colunas no layout de um fornecedor (ex.: “Ref. Fab.” "
                                      "é o código, “Qde” é a quantidade). O modelo é reconhecido pelo CNPJ ou por uma "
                                      "palavra do documento e passa a valer sozinho em todas as conferências.",
                         "Salvar modelo")
        import modelos
        self.m = modelos
        lados = ttk.Frame(self.corpo)
        lados.pack(fill="both", expand=True)
        esq = ttk.LabelFrame(lados, text="Modelos salvos", padding=6)
        esq.pack(side="left", fill="y")
        ttk.Button(esq, text="Excluir modelo", command=self._excluir).pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(esq, text="Novo modelo", command=self._novo).pack(side="bottom", fill="x")
        self.lst = tk.Listbox(esq, width=26, activestyle="none", exportselection=False)
        self.lst.pack(fill="y", expand=True)
        self.lst.bind("<<ListboxSelect>>", self._carregar_modelo)
        dir_ = ttk.Frame(lados, padding=(12, 0, 0, 0))
        dir_.pack(side="left", fill="both", expand=True)
        self.arq = EntradaArquivo(dir_, "Arquivo de exemplo:", T_DOCS, ao_mudar=self._ler_exemplo)
        self.arq.pack(fill="x")
        ttk.Label(dir_, text="1) Clique na linha que é o CABEÇALHO da tabela de itens:", foreground="#444").pack(
            anchor="w", pady=(8, 2))
        self.linhas = tk.Listbox(dir_, height=7, activestyle="none", exportselection=False)
        self.linhas.pack(fill="x")
        self.linhas.bind("<<ListboxSelect>>", self._escolher_linha)
        ttk.Label(dir_, text="2) Diga o que é cada coluna:", foreground="#444").pack(anchor="w", pady=(8, 2))
        self.grade = ttk.Frame(dir_)
        self.grade.pack(fill="x")
        f = ttk.Frame(dir_)
        f.pack(fill="x", pady=(10, 0))
        f.columnconfigure(1, weight=1)
        self.var_nome, self.var_ident = tk.StringVar(), tk.StringVar()
        ttk.Label(f, text="Nome do fornecedor:").grid(row=0, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.var_nome).grid(row=0, column=1, sticky="ew", padx=6, pady=2)
        ttk.Label(f, text="Reconhecer por (CNPJ ou palavras, separados por ;):").grid(row=1, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.var_ident).grid(row=1, column=1, sticky="ew", padx=6, pady=2)
        ttk.Button(f, text="Testar leitura", command=self._testar).grid(row=2, column=0, sticky="w", pady=6)
        import pedidos_extracao as px
        self.rotulos = {**{c: px.NOMES_CAMPOS[c] for c in px.CAMPOS}, "ignorar": "(ignorar esta coluna)"}
        self.vars_col: list[tuple[str, tk.StringVar]] = []
        self.colunas_extra: dict[str, list[str]] = {}
        self._cands: list[list[str]] = []
        self._atualizar_lista()

    def precarregar(self, caminho):
        self.arq.var.set(caminho)
        self._ler_exemplo(caminho)

    def _atualizar_lista(self):
        self.lst.delete(0, "end")
        for m in self.m.carregar():
            self.lst.insert("end", m.nome)

    def _novo(self):
        self.lst.selection_clear(0, "end")
        self.var_nome.set("")
        self.var_ident.set("")
        self.colunas_extra = {}
        for w in self.grade.winfo_children():
            w.destroy()
        self.vars_col = []

    def _excluir(self):
        s = self.lst.curselection()
        if s and messagebox.askyesno(TITULO, f"Excluir o modelo “{self.lst.get(s[0])}”?"):
            self.m.excluir(self.lst.get(s[0]))
            self._atualizar_lista()
            self._novo()

    def _carregar_modelo(self, _e=None):
        s = self.lst.curselection()
        if not s:
            return
        m = next((x for x in self.m.carregar() if x.nome == self.lst.get(s[0])), None)
        if not m:
            return
        self.var_nome.set(m.nome)
        self.var_ident.set("; ".join(m.identificadores))
        self.colunas_extra = {c: list(h) for c, h in m.colunas.items()}
        self._montar_grade([h for hs in m.colunas.values() for h in hs],
                           {h: c for c, hs in m.colunas.items() for h in hs})

    def _ler_exemplo(self, caminho):
        def fim(r):
            cands, ident = r
            self._cands = cands
            self.linhas.delete(0, "end")
            for c in cands:
                self.linhas.insert("end", "  |  ".join(x for x in c if x))
            if ident and not self.var_ident.get():
                self.var_ident.set(ident)
            self.status.set("Escolha a linha do cabeçalho." if cands else "Não encontrei linhas com colunas.")
        self.rodar("Lendo o exemplo…", lambda: (self.m.cabecalhos_candidatos(caminho),
                                                self.m.sugerir_identificador(caminho)), fim)

    def _escolher_linha(self, _e=None):
        s = self.linhas.curselection()
        if not s:
            return
        import pedidos_extracao as px
        cabs = [c for c in self._cands[s[0]] if c]
        auto = {}
        with self.m.usar(None):
            for h in cabs:
                c = px.classificar_cabecalho(h)
                if c and c != "valor":
                    auto[h] = c
        self._montar_grade(cabs, auto)

    def _montar_grade(self, cabs, atual: dict):
        for w in self.grade.winfo_children():
            w.destroy()
        self.vars_col = []
        opcoes = ["(automático)"] + list(self.rotulos.values())
        for i, h in enumerate(cabs[:16]):
            ttk.Label(self.grade, text=f"“{h}”", width=28).grid(row=i // 2, column=(i % 2) * 2, sticky="w", pady=1)
            v = tk.StringVar(value=self.rotulos.get(atual.get(h), "(automático)"))
            ttk.Combobox(self.grade, values=opcoes, textvariable=v, state="readonly", width=22).grid(
                row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=(0, 16))
            self.vars_col.append((h, v))

    def _modelo_da_tela(self):
        nome = self.var_nome.get().strip()
        if not nome:
            raise fp.ErroFerramenta("Dê um nome ao modelo (ex.: o nome do fornecedor).")
        idents = [x.strip() for x in self.var_ident.get().split(";") if x.strip()]
        if not idents:
            raise fp.ErroFerramenta("Informe como reconhecer o fornecedor: o CNPJ ou uma palavra que sempre aparece "
                                    "nos documentos dele.")
        inv = {v: k for k, v in self.rotulos.items()}
        colunas: dict[str, list[str]] = {}
        for h, v in self.vars_col:
            campo = inv.get(v.get())
            if campo:
                colunas.setdefault(campo, []).append(h)
        if not colunas:
            raise fp.ErroFerramenta("Escolha o que é pelo menos uma coluna.")
        return self.m.Modelo(nome, idents, colunas)

    def _testar(self):
        try:
            m = self._modelo_da_tela()
        except fp.ErroFerramenta as e:
            messagebox.showwarning(TITULO, str(e))
            return
        arq = self.arq.get()
        if not os.path.isfile(arq):
            messagebox.showwarning(TITULO, "Escolha um arquivo de exemplo.")
            return
        import pedidos_extracao as px

        def fim(d):
            linhas = "\n".join(f"• {i.codigo} {i.descricao[:30]} | qtd {i.qtd} | unit {i.unit} | total {i.total}"
                               for i in d.itens[:8])
            messagebox.showinfo(TITULO, f"Com este modelo: {len(d.itens)} item(ns) lido(s).\n\n{linhas}")
        self.rodar("Testando…", lambda: px.extrair(arq, modelo=m), fim)

    def _acionar(self):
        try:
            m = self._modelo_da_tela()
        except fp.ErroFerramenta as e:
            messagebox.showwarning(TITULO, str(e))
            return
        self.m.salvar_modelo(m)
        self._atualizar_lista()
        self.status.set(f"Modelo “{m.nome}” salvo.")
        messagebox.showinfo(TITULO, f"Modelo “{m.nome}” salvo. Ele será usado sozinho sempre que um documento "
                                    f"tiver: {', '.join(m.identificadores)}.")


# ============================================================================ histórico

class PaginaHistorico(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Tudo o que foi conferido neste computador: quando, quais arquivos, o resultado e os "
                                      "arquivos gerados. Clique duas vezes para abrir o arquivo gerado.",
                         "Exportar para Excel…")
        f = ttk.Frame(self.corpo)
        f.pack(fill="x")
        ttk.Label(f, text="Filtrar:").pack(side="left")
        self.var_filtro = tk.StringVar()
        self.var_filtro.trace_add("write", lambda *_: self.atualizar())
        ttk.Entry(f, textvariable=self.var_filtro, width=30).pack(side="left", padx=6)
        self.var_tipo = tk.StringVar(value="(todos)")
        self.cb_tipo = ttk.Combobox(f, textvariable=self.var_tipo, state="readonly", width=34)
        self.cb_tipo.pack(side="left")
        self.cb_tipo.bind("<<ComboboxSelected>>", lambda _e: self.atualizar())
        ttk.Button(f, text="Atualizar", command=self.atualizar).pack(side="left", padx=6)
        self.tv = _arvore(self.corpo, [("quando", "Data e hora", 130), ("tipo", "Tipo", 170),
                                       ("arqs", "Arquivos", 230), ("res", "Resultado", 380)], altura=14)
        self.tv.bind("<Double-1>", lambda _e: self._abrir())
        bt = ttk.Frame(self.corpo)
        bt.pack(fill="x", pady=4)
        ttk.Button(bt, text="Abrir arquivo gerado", command=self._abrir).pack(side="left")
        ttk.Button(bt, text="Abrir pasta", command=lambda: self._abrir(True)).pack(side="left", padx=6)
        ttk.Button(bt, text="Limpar histórico…", command=self._limpar).pack(side="right")
        ttk.Button(bt, text="Verificar integridade (auditoria)", command=self._auditar).pack(side="left", padx=(18, 6))
        ttk.Button(bt, text="Este arquivo já foi conferido?", command=self._procurar).pack(side="left")
        self.itens: list[dict] = []
        self.bind("<Map>", lambda _e: self.atualizar())
        self.atualizar()

    def atualizar(self):
        todos = historico.listar()
        tipos = sorted({e.get("tipo", "") for e in todos})
        self.cb_tipo.configure(values=["(todos)"] + tipos)
        tipo = "" if self.var_tipo.get() == "(todos)" else self.var_tipo.get()
        self.itens = list(reversed(historico.filtrar(todos, self.var_filtro.get(), tipo)))
        self.tv.delete(*self.tv.get_children())
        for i, e in enumerate(self.itens):
            self.tv.insert("", "end", iid=str(i), values=(
                e.get("quando", "").replace("T", " "), e.get("tipo", ""),
                " × ".join(os.path.basename(a) for a in e.get("arquivos", [])), e.get("resultado", "")))
        self.status.set(f"{len(self.itens)} registro(s).")

    def _abrir(self, pasta=False):
        s = self.tv.selection()
        if not s:
            return
        saidas = [x for x in self.itens[int(s[0])].get("saidas", []) if os.path.exists(x)]
        if not saidas:
            messagebox.showinfo(TITULO, "O arquivo gerado não está mais neste local.")
            return
        os.startfile(os.path.dirname(saidas[0]) if pasta else saidas[-1])

    def _auditar(self):
        probs = historico.verificar_cadeia()
        n = len(historico.listar())
        if not probs:
            messagebox.showinfo(TITULO, f"Trilha de auditoria ÍNTEGRA: {n} registro(s), nenhum alterado ou apagado.")
        else:
            messagebox.showwarning(TITULO, f"ATENÇÃO: {len(probs)} problema(s) na trilha de auditoria:\n\n"
                                   + "\n".join(probs[:12]))

    def _procurar(self):
        c = filedialog.askopenfilename(title="Escolha o arquivo")
        if not c:
            return
        achados = historico.procurar_arquivo(c)
        if not achados:
            messagebox.showinfo(TITULO, "Nenhuma conferência com um arquivo de conteúdo IDÊNTICO a este.\n"
                                        "(Se o arquivo foi alterado, mesmo que um caractere, ele não é encontrado.)")
            return
        messagebox.showinfo(TITULO, f"Este arquivo (exatamente este conteúdo) aparece em {len(achados)} registro(s):\n\n"
                            + "\n".join(f"• {e.get('quando', '').replace('T', ' ')} — {e.get('tipo')} — "
                                         f"{e.get('usuario', '')}: {e.get('resultado', '')[:60]}" for e in achados[-10:]))

    def _limpar(self):
        if messagebox.askyesno(TITULO, "Apagar todo o histórico? (Os arquivos gerados não são apagados.)"):
            historico.limpar()
            self.atualizar()

    def _acionar(self):
        if not self.itens:
            messagebox.showinfo(TITULO, "O histórico está vazio.")
            return
        d = filedialog.asksaveasfilename(title="Exportar histórico", defaultextension=".xlsx",
                                         initialfile="historico_conferencias.xlsx", filetypes=[("Excel", "*.xlsx")])
        if d:
            itens = list(reversed(self.itens))
            self.salvar_um("Exportando…", d, lambda x: historico.exportar_xlsx(itens, x)
                           or f"{len(itens)} registro(s) exportado(s).")


# ============================================================================ pasta automática

def _cfg_arquivo() -> str:
    return os.path.join(historico.pasta_config(), "pasta_automatica.json")


class PaginaPastaAutomatica(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Escolha uma pasta de Entrada e o que fazer: cada arquivo que chegar nela é processado "
                                      "sozinho e o resultado vai para a pasta de Saída (os originais vão para "
                                      "Entrada\\Processados). Funciona enquanto o app estiver aberto.", "▶  Iniciar")
        import pasta_automatica as pa
        self.pa = pa
        cfg = {}
        try:
            with open(_cfg_arquivo(), encoding="utf-8") as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            pass
        self.ent = EntradaPasta(self.corpo, "Pasta de entrada:", largura_rotulo=16)
        self.ent.var.set(cfg.get("entrada", ""))
        self.ent.pack(fill="x", pady=2)
        self.sai = EntradaPasta(self.corpo, "Pasta de saída:", largura_rotulo=16)
        self.sai.var.set(cfg.get("saida", ""))
        self.sai.pack(fill="x", pady=2)
        f = ttk.Frame(self.corpo)
        f.pack(fill="x", pady=6)
        ttk.Label(f, text="O que fazer:", width=16).pack(side="left")
        rot = {k: a.rotulo for k, a in pa.ACOES.items()}
        self.var_acao = tk.StringVar(value=rot.get(cfg.get("acao", "ocr"), rot["ocr"]))
        ttk.Combobox(f, values=list(rot.values()), textvariable=self.var_acao, state="readonly", width=40).pack(
            side="left", padx=6)
        self.var_mover = tk.BooleanVar(value=cfg.get("mover", True))
        ttk.Checkbutton(f, text="Mover os originais para Entrada\\Processados", variable=self.var_mover).pack(
            side="left", padx=10)
        g = ttk.LabelFrame(self.corpo, text="Outlook (opcional)", padding=(10, 4))
        g.pack(fill="x", pady=(4, 0))
        self.var_ol = tk.BooleanVar(value=cfg.get("outlook", False))
        ttk.Checkbutton(g, text="Buscar anexos nos e-mails do Outlook e colocar na pasta de entrada, a cada",
                        variable=self.var_ol).pack(side="left")
        self.var_ol_min = tk.StringVar(value=str(cfg.get("outlook_min", 5)))
        ttk.Spinbox(g, from_=1, to=240, width=4, textvariable=self.var_ol_min).pack(side="left", padx=4)
        ttk.Label(g, text="min.   Só de (remetente contém):").pack(side="left")
        self.var_ol_rem = tk.StringVar(value=cfg.get("outlook_rem", ""))
        ttk.Entry(g, textvariable=self.var_ol_rem, width=22).pack(side="left", padx=4)
        ttk.Label(self.corpo, text="Atividade:").pack(anchor="w", pady=(6, 0))
        self.log = tk.Listbox(self.corpo, height=12, activestyle="none")
        self.log.pack(fill="both", expand=True)
        self.vigia = None

    def precarregar(self, caminho):
        self.ent.var.set(caminho if os.path.isdir(caminho) else os.path.dirname(caminho))

    def _aviso(self, txt):
        import time
        self.after(0, lambda: (self.log.insert("end", f"{time.strftime('%H:%M:%S')}  {txt}"), self.log.see("end")))

    def _acionar(self):
        if self.vigia and self.vigia.ativo:
            self.vigia.parar()
            self.btn.configure(text="▶  Iniciar")
            self.status.set(f"Parado. {self.vigia.processados} arquivo(s) processado(s).")
            return
        ent = self.ent.get()
        sai = self.sai.get() or os.path.join(os.path.dirname(ent.rstrip("\\/")), "Saida")
        acao = next(k for k, a in self.pa.ACOES.items() if a.rotulo == self.var_acao.get())
        try:
            ol = ({"minutos": float(self.var_ol_min.get() or 5), "remetente": self.var_ol_rem.get().strip()}
                  if self.var_ol.get() else None)
            self.vigia = self.pa.Vigia(ent, sai, acao, self.var_mover.get(), aviso=self._aviso, outlook=ol)
        except ValueError as e:
            messagebox.showwarning(TITULO, str(e))
            return
        self.sai.var.set(sai)
        try:
            with open(_cfg_arquivo(), "w", encoding="utf-8") as f:
                json.dump({"entrada": ent, "saida": sai, "acao": acao, "mover": self.var_mover.get(),
                           "outlook": self.var_ol.get(), "outlook_min": self.var_ol_min.get(),
                           "outlook_rem": self.var_ol_rem.get()}, f)
        except OSError:
            pass
        self.vigia.iniciar()
        self.btn.configure(text="■  Parar")
        self.status.set("Pasta automática ligada.")


# ============================================================================ menu do botão direito

class PaginaMenuContexto(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Coloque as ferramentas no menu do botão direito do Windows: clique com o botão direito "
                                      "num PDF → “GoDocs” → ferramenta. No Windows 11 o menu fica em “Mostrar "
                                      "mais opções” (ou Shift + botão direito). Não precisa de administrador e pode ser "
                                      "removido a qualquer momento.", "Instalar no menu")
        import menu_contexto as mc
        self.mc = mc
        ativos = set(mc.instalados())
        padrao = not ativos
        box = ttk.LabelFrame(self.corpo, text="Ferramentas no menu", padding=10)
        box.pack(fill="x")
        self.vars = {}
        for i, (k, (rot, exts)) in enumerate(mc.ITENS.items()):
            v = tk.BooleanVar(value=(k in ativos) or (padrao and k in ("pedidos", "ocr", "comprimir", "pdf_word",
                                                                        "cpf", "somas", "assinar_digital")))
            ttk.Checkbutton(box, text=f"{rot}   ({', '.join(exts)})", variable=v).grid(
                row=i // 2, column=i % 2, sticky="w", padx=(0, 30), pady=2)
            self.vars[k] = v
        bt = ttk.Frame(self.corpo)
        bt.pack(fill="x", pady=10)
        ttk.Button(bt, text="Remover do menu", command=self._remover).pack(side="left")
        self.lbl = ttk.Label(self.corpo, text="", foreground="#444")
        self.lbl.pack(anchor="w")
        self._estado()

    def _estado(self):
        ativos = self.mc.instalados()
        self.lbl.configure(text=("Instalado: " + ", ".join(self.mc.ITENS[k][0] for k in ativos)) if ativos
                           else "Não instalado.")

    def _acionar(self):
        escolhidos = [k for k, v in self.vars.items() if v.get()]
        if not escolhidos:
            messagebox.showwarning(TITULO, "Marque pelo menos uma ferramenta.")
            return
        exts = self.mc.instalar(escolhidos)
        self._estado()
        messagebox.showinfo(TITULO, f"Menu instalado para arquivos {', '.join(exts)}.\n\nSe mover o programa de "
                                    "pasta, instale o menu de novo.")

    def _remover(self):
        self.mc.remover()
        self._estado()
        messagebox.showinfo(TITULO, "Menu removido.")


PAGINAS = {
    "visual": PaginaComparacaoVisual,
    "busca": PaginaBusca,
    "renomear": PaginaRenomear,
    "lote": PaginaLote,
    "modelos": PaginaModelos,
    "historico": PaginaHistorico,
    "pasta_auto": PaginaPastaAutomatica,
    "menu_contexto": PaginaMenuContexto,
}


# ============================================================================ contratos

class PaginaContratos(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Compare duas versões de um contrato e veja primeiro o que importa: cada mudança "
                                      "recebe um nível de risco (ALTO: valor, multa, prazo, reajuste, rescisão, foro…; "
                                      "MÉDIO: obrigações e condições; BAIXO: redação), com a cláusula onde está.",
                         "Comparar contratos…")
        self.a = EntradaArquivo(self.corpo, "Versão anterior (A):", T_DOCS)
        self.a.pack(fill="x", pady=2)
        self.b = EntradaArquivo(self.corpo, "Nova versão (B):     ", T_DOCS)
        self.b.pack(fill="x", pady=2)

    def precarregar(self, caminho):
        (self.b if self.a.get() else self.a).var.set(caminho)

    def _acionar(self):
        a, b = self.a.get(), self.b.get()
        if not (os.path.isfile(a) and os.path.isfile(b)):
            messagebox.showwarning(TITULO, "Escolha as duas versões do contrato.")
            return
        d = self.pedir_arquivo_saida(b, "_mudancas_por_risco", ".pdf", "Arquivo PDF")
        if d:
            import contratos

            def fazer(x):
                msg = contratos.comparar_contratos(a, b, x)
                historico.registrar("Comparar contratos", [a, b], msg.splitlines()[0], [x])
                return msg
            self.salvar_um("Comparando as versões…", d, fazer)


# ============================================================================ SPED

class PaginaSped(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Cruze o SPED Fiscal (EFD ICMS/IPI, arquivo .txt) com a pasta dos XMLs das NF-e: "
                                      "notas escrituradas sem XML, XMLs que não foram escriturados e valores de nota e "
                                      "ICMS diferentes entre o SPED e o XML.", "Cruzar SPED × XMLs…")
        self.sped = EntradaArquivo(self.corpo, "Arquivo do SPED (.txt):", [("SPED EFD", "*.txt")])
        self.sped.pack(fill="x", pady=2)
        self.pasta = EntradaPasta(self.corpo, "Pasta dos XMLs das NF-e:")
        self.pasta.pack(fill="x", pady=2)

    def precarregar(self, caminho):
        if caminho.lower().endswith(".txt"):
            self.sped.var.set(caminho)
        else:
            self.pasta.var.set(caminho if os.path.isdir(caminho) else os.path.dirname(caminho))

    def _acionar(self):
        sp, px_ = self.sped.get(), self.pasta.get()
        if not os.path.isfile(sp) or not os.path.isdir(px_):
            messagebox.showwarning(TITULO, "Escolha o arquivo do SPED e a pasta dos XMLs.")
            return
        d = self.pedir_arquivo_saida(sp, "_x_xmls", ".xlsx", "Planilha do Excel")
        if d:
            import fiscal

            def fazer(x):
                msg = fiscal.conferir_sped(sp, px_, x)
                historico.registrar("SPED × XMLs", [sp, px_], msg.splitlines()[0], [x])
                return msg
            self.salvar_um("Cruzando…", d, fazer)


# ============================================================================ conciliação bancária

class PaginaConciliacao(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Concilie o extrato do banco (OFX, CSV, Excel ou PDF) com os documentos: XML de NF-e "
                                      "(usa as parcelas/duplicatas), CT-e, boletos, notas e pedidos em PDF ou uma planilha "
                                      "de contas a pagar. Sai um Excel com o que foi pago, o que falta pagar e os "
                                      "lançamentos sem documento.", "Conciliar…")
        self.ext = EntradaArquivo(self.corpo, "Extrato do banco:", [("Extrato", "*.ofx *.csv *.xlsx *.pdf")])
        self.ext.pack(fill="x", pady=2)
        ttk.Label(self.corpo, text="Documentos (notas, boletos, CT-e, planilha de contas):").pack(anchor="w", pady=(6, 0))
        from ui_ferramentas import ListaArquivos
        self.lista = ListaArquivos(self.corpo, T_DOCS + [("Extrato/planilha", "*.csv *.xlsx")], altura=7)
        self.lista.pack(fill="both", expand=True, pady=(2, 6))
        self.opcoes = Opcoes(self.corpo, [("spin", "janela", "Tolerância de datas (dias):", 0, 60, 7),
                                          ("check", "saidas", "Só os pagamentos (ignorar entradas do extrato)", True)])
        self.opcoes.pack(fill="x")

    def precarregar(self, caminho):
        if caminho.lower().endswith(".ofx") or not self.ext.get():
            self.ext.var.set(caminho)
        else:
            self.lista.caminhos.append(caminho)
            self.lista._redesenhar()

    def _acionar(self):
        e, docs = self.ext.get(), self.lista.get()
        if not os.path.isfile(e) or not docs:
            messagebox.showwarning(TITULO, "Escolha o extrato e adicione os documentos.")
            return
        op = self.opcoes.valores()
        d = self.pedir_arquivo_saida(e, "_conciliacao", ".xlsx", "Planilha do Excel")
        if d:
            import conciliacao

            def fazer(x):
                msg = conciliacao.conciliar_arquivos(e, docs, x, int(op["janela"]), op["saidas"])
                historico.registrar("Conciliação bancária", [e] + docs, msg.splitlines()[1].strip("• "), [x])
                return msg
            self.salvar_um("Conciliando…", d, fazer)


# ============================================================================ Receita

class PaginaReceita(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Consulte na Receita Federal a situação cadastral (ATIVA, BAIXADA, INAPTA…), razão "
                                      "social, atividade e endereço de CNPJs — digitados ou encontrados num documento "
                                      "(nota, contrato, XML). Precisa de internet: só o número do CNPJ é enviado à "
                                      "BrasilAPI (serviço público e gratuito).", "Consultar")
        f = ttk.Frame(self.corpo)
        f.pack(fill="x")
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="CNPJ(s):").grid(row=0, column=0, sticky="w")
        self.var_cnpj = tk.StringVar()
        e = ttk.Entry(f, textvariable=self.var_cnpj)
        e.grid(row=0, column=1, sticky="ew", padx=6)
        e.bind("<Return>", lambda _e: self._acionar())
        ttk.Label(f, text="vários: separe por espaço ou vírgula", foreground="#777").grid(row=0, column=2)
        self.arq = EntradaArquivo(self.corpo, "Ou um documento:", T_DOCS)
        self.arq.pack(fill="x", pady=6)
        self.tv = _arvore(self.corpo, [("cnpj", "CNPJ", 140), ("nome", "Razão social", 280), ("sit", "Situação", 90),
                                       ("ativ", "Atividade / observação", 380)], altura=12)
        bt = ttk.Frame(self.corpo)
        bt.pack(fill="x", pady=4)
        ttk.Button(bt, text="Exportar para Excel…", command=self._exportar).pack(side="left")
        self.res: list[dict] = []
        self._fonte = None

    def precarregar(self, caminho):
        self.arq.var.set(caminho)

    def _acionar(self):
        import receita
        fonte = self.arq.get() if os.path.isfile(self.arq.get()) else self.var_cnpj.get()
        if not fonte.strip():
            messagebox.showwarning(TITULO, "Digite um CNPJ ou escolha um documento.")
            return
        self._fonte = fonte

        def prog(i, n, c):
            self.after(0, self.status.set, f"Consultando {i + 1}/{n}…")

        def fim(r):
            txt, self.res = r
            self.tv.delete(*self.tv.get_children())
            for x in self.res:
                iid = self.tv.insert("", "end", values=(x.get("cnpj"), x.get("razao_social", ""),
                                                        x.get("situacao", "") or "—",
                                                        x.get("erro") or x.get("atividade", "")))
                if x.get("situacao") and not receita.ativa(x):
                    self.tv.item(iid, tags=("inativo",))
            self.tv.tag_configure("inativo", foreground="#b91c1c")
            self.status.set(txt.splitlines()[0])
            historico.registrar("Consulta de CNPJ", [fonte] if os.path.isfile(fonte) else [], txt.splitlines()[0])
        self.rodar("Consultando a Receita…", lambda: receita.consultar_documento(fonte, None, prog), fim)

    def _exportar(self):
        if not self.res:
            messagebox.showinfo(TITULO, "Faça uma consulta primeiro.")
            return
        d = filedialog.asksaveasfilename(title="Salvar", defaultextension=".xlsx", initialfile="consulta_cnpj.xlsx",
                                         filetypes=[("Excel", "*.xlsx")])
        if d:
            import receita
            cnpjs = [x["cnpj"] for x in self.res]
            self.salvar_um("Exportando…", d, lambda x: receita.consultar_documento(cnpjs, x)[0])


# ============================================================================ painel de resultados

class PaginaPainel(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Quanto as conferências evitaram de pagar a mais, mês a mês, e o ranking dos "
                                      "fornecedores que mais erram (preço, quantidade, itens a mais ou faltando). "
                                      "Calculado a partir do histórico das conferências de pedidos/notas e em lote.",
                         "Exportar relatório Excel (com gráficos)…")
        f = ttk.Frame(self.corpo)
        f.pack(fill="x")
        ttk.Label(f, text="De (AAAA-MM):").pack(side="left")
        self.var_de, self.var_ate = tk.StringVar(), tk.StringVar()
        ttk.Entry(f, textvariable=self.var_de, width=9).pack(side="left", padx=4)
        ttk.Label(f, text="até:").pack(side="left")
        ttk.Entry(f, textvariable=self.var_ate, width=9).pack(side="left", padx=4)
        ttk.Button(f, text="Atualizar", command=self.atualizar).pack(side="left", padx=6)
        self.lbl = tk.Label(self.corpo, text="", font=("Segoe UI", 12, "bold"), fg="#15803d", justify="left",
                            anchor="w")
        self.lbl.pack(fill="x", pady=(10, 4))
        ttk.Label(self.corpo, text="Por mês:").pack(anchor="w")
        self.tv_mes = _arvore(self.corpo, [("mes", "Mês", 90), ("n", "Documentos", 90), ("p", "Com problema", 100),
                                           ("mais", "Cobrado a mais (R$)", 150), ("menos", "Cobrado a menos (R$)", 150),
                                           ("falta", "Não entregue (R$)", 150)], altura=5)
        ttk.Label(self.corpo, text="Ranking de fornecedores (quem mais cobrou a mais):").pack(anchor="w", pady=(8, 0))
        self.tv_f = _arvore(self.corpo, [("pos", "#", 40), ("f", "Fornecedor", 330), ("n", "Documentos", 85),
                                         ("taxa", "% com erro", 85), ("mais", "Cobrado a mais (R$)", 150),
                                         ("falta", "Não entregue (R$)", 140)], altura=7)
        self.bind("<Map>", lambda _e: self.atualizar())

    def atualizar(self):
        import painel
        por_mes, rk = painel.calcular(historico.listar(), self.var_de.get().strip(), self.var_ate.get().strip())
        self.lbl.configure(text=painel.texto_resumo(por_mes, rk))
        self.tv_mes.delete(*self.tv_mes.get_children())
        for l in por_mes:
            self.tv_mes.insert("", "end", values=(l.chave, l.conferencias, l.com_problema, painel._br(l.a_mais),
                                                  painel._br(l.a_menos), painel._br(l.nao_entregue)))
        self.tv_f.delete(*self.tv_f.get_children())
        for i, l in enumerate(rk, 1):
            self.tv_f.insert("", "end", values=(i, painel.nome_fornecedor(l), l.conferencias, f"{l.taxa_erro:.0%}",
                                                painel._br(l.a_mais), painel._br(l.nao_entregue)))

    def _acionar(self):
        import painel
        d = filedialog.asksaveasfilename(title="Salvar relatório", defaultextension=".xlsx",
                                         initialfile="economia_e_fornecedores.xlsx", filetypes=[("Excel", "*.xlsx")])
        if d:
            de, ate = self.var_de.get().strip(), self.var_ate.get().strip()
            self.salvar_um("Gerando relatório…", d, lambda x: painel.exportar(historico.listar(), x, de, ate))


# ============================================================================ instalar / equipe

class PaginaInstalar(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Instale o programa neste computador (sem precisar de administrador): ele vai para "
                                      "a pasta de programas do usuário, ganha atalhos no Menu Iniciar e na Área de "
                                      "Trabalho e aparece em Configurações > Aplicativos, de onde pode ser desinstalado.",
                         "Instalar neste computador")
        import instalador
        self.ins = instalador
        self.var_area = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.corpo, text="Criar atalho na Área de Trabalho", variable=self.var_area).pack(anchor="w")
        self.lbl = ttk.Label(self.corpo, text="", foreground="#444", wraplength=900, justify="left")
        self.lbl.pack(anchor="w", pady=10)
        ttk.Button(self.corpo, text="Desinstalar…", command=self._desinstalar).pack(anchor="w")
        self._estado()

    def _estado(self):
        em = self.ins.instalado_em()
        self.lbl.configure(text=(f"Instalado em: {em}" if em else "Ainda não instalado.")
                           + f"\nPasta de instalação: {self.ins.pasta_padrao()}")

    def _acionar(self):
        try:
            alvo = self.ins.instalar(atalho_area=self.var_area.get())
        except self.ins.ErroInstalacao as e:
            messagebox.showwarning(TITULO, str(e))
            return
        self._estado()
        if messagebox.askyesno(TITULO, f"Instalado em:\n{alvo}\n\nUse o atalho “GoDocs” no Menu Iniciar. "
                                       "Abrir a versão instalada agora (e fechar esta)?"):
            os.startfile(alvo)
            self.winfo_toplevel().destroy()

    def _desinstalar(self):
        if not self.ins.instalado_em():
            messagebox.showinfo(TITULO, "O programa não está instalado neste computador.")
            return
        if messagebox.askyesno(TITULO, "Remover o programa instalado, os atalhos e o menu do botão direito?\n"
                                       "(Histórico e modelos de fornecedor são mantidos.)"):
            self.ins.desinstalar()
            self._estado()
            messagebox.showinfo(TITULO, "Desinstalado.")


class PaginaEquipe(PaginaBase):
    def __init__(self, pai, status):
        super().__init__(pai, status, "Trabalhe em equipe: escolha uma pasta de rede (ex.: \\\\servidor\\Compras\\GoDocs) "
                                      "para guardar o HISTÓRICO e os MODELOS DE FORNECEDOR. Todos que apontarem para a "
                                      "mesma pasta veem as conferências uns dos outros e usam os mesmos modelos.",
                         "Salvar")
        import config
        self.cfg = config
        self.pasta = EntradaPasta(self.corpo, "Pasta compartilhada:")
        self.pasta.var.set(config.ler().get("pasta_dados", ""))
        self.pasta.pack(fill="x")
        self.var_copiar = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.corpo, text="Levar meu histórico e meus modelos para a pasta compartilhada (juntando com "
                                         "os que já estiverem lá)", variable=self.var_copiar).pack(anchor="w", pady=6)
        ttk.Button(self.corpo, text="Voltar a usar só este computador", command=self._local).pack(anchor="w")
        self.lbl = ttk.Label(self.corpo, text="", foreground="#444")
        self.lbl.pack(anchor="w", pady=10)
        self._estado()

    def _estado(self):
        self.lbl.configure(text=f"Dados em uso: {self.cfg.pasta_dados()}"
                                + ("  (compartilhado)" if self.cfg.compartilhada() else "  (só este computador)"))

    def _local(self):
        self.cfg.gravar(pasta_dados="")
        self._estado()

    def _acionar(self):
        import json
        p = self.pasta.get()
        if not p or not os.path.isdir(p):
            messagebox.showwarning(TITULO, "Escolha uma pasta existente (de rede ou sincronizada).")
            return
        origem = self.cfg.pasta_dados()
        self.cfg.gravar(pasta_dados=p)
        if self.var_copiar.get() and os.path.abspath(origem) != os.path.abspath(p):
            import modelos
            for nome in ("historico.json", "modelos.json"):
                a, b = os.path.join(origem, nome), os.path.join(p, nome)
                if not os.path.exists(a):
                    continue
                try:
                    with open(a, encoding="utf-8") as f:
                        meus = json.load(f)
                    if nome == "historico.json":
                        historico.importar(meus)
                    else:
                        existentes = {m.nome.lower() for m in modelos.carregar()}
                        for m in meus:
                            if m["nome"].lower() not in existentes:
                                modelos.salvar_modelo(modelos.Modelo(m["nome"], m.get("identificadores", []),
                                                                     m.get("colunas", {})))
                except (OSError, ValueError, KeyError):
                    pass
        self._estado()
        messagebox.showinfo(TITULO, f"Pronto. Histórico e modelos agora ficam em:\n{p}")


PAGINAS.update({
    "contratos": PaginaContratos, "sped": PaginaSped, "conciliacao": PaginaConciliacao, "receita": PaginaReceita,
    "painel": PaginaPainel, "instalar": PaginaInstalar, "equipe": PaginaEquipe,
})


def _thread_ok():  # usado nos testes
    return threading.active_count()
