"""Comparador de PDFs — interface desktop (Tkinter)."""
from __future__ import annotations

import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import comparador_core as core
import corretor
import dois_arquivos
import entradas
import exportadores
from ui_alocacao import PainelAlocacao
from ui_pedidos import PainelPedidos

TITULO = "Comparador de PDFs"
FORMATOS_UI = (("pdf", "PDF"), ("docx", "Word (.docx)"), ("xlsx", "Excel (.xlsx)"))
FORMATOS = {
    "pdf": ("Arquivo PDF", ".pdf"),
    "docx": ("Documento do Word", ".docx"),
    "xlsx": ("Planilha do Excel", ".xlsx"),
}


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(TITULO)
        self.geometry("1040x800")
        self.minsize(760, 620)
        self.resultado: core.Resultado | None = None

        self.var_a = tk.StringVar()
        self.var_b = tk.StringVar()
        self.var_maiusc = tk.BooleanVar(value=False)
        self.var_pont = tk.BooleanVar(value=False)
        self.var_modo = tk.StringVar(value="lado_a_lado")
        self.var_formato = tk.StringVar(value="pdf")
        self.var_alvo = tk.StringVar(value="b")
        self.var_usar_ref = tk.BooleanVar(value=True)
        self.var_contas = tk.BooleanVar(value=True)
        self.var_destacar = tk.BooleanVar(value=False)
        self.var_incluir_pag = tk.BooleanVar(value=True)
        self.var_remover_pag = tk.BooleanVar(value=False)
        self.var_status = tk.StringVar(value="Escolha os arquivos para comparar.")

        estilo = ttk.Style(self)
        if "vista" in estilo.theme_names():
            estilo.theme_use("vista")
        estilo.configure("Grande.TButton", font=("Segoe UI", 10, "bold"), padding=6)

        self._montar()
        # Permite abrir já com dois arquivos: ComparadorPDF.exe a.pdf b.pdf
        if len(sys.argv) >= 3:
            self.var_a.set(sys.argv[1])
            self.var_b.set(sys.argv[2])

    # ------------------------------------------------------------------ layout
    def _montar(self) -> None:
        ttk.Label(self, textvariable=self.var_status, relief="sunken", padding=(8, 3)).pack(fill="x", side="bottom")
        abas = ttk.Notebook(self)
        abas.pack(fill="both", expand=True, padx=6, pady=6)
        self.painel_pedidos = PainelPedidos(abas, self.var_status)
        abas.add(self.painel_pedidos, text="  Pedidos e notas (itens, valores)  ")
        self.painel_alocacao = PainelAlocacao(abas, self.var_status)
        abas.add(self.painel_alocacao, text="  Alocação (pessoas × tópicos)  ")
        pai = ttk.Frame(abas)
        abas.add(pai, text="  Documentos (texto)  ")
        topo = ttk.Frame(pai, padding=12)
        topo.pack(fill="x")
        topo.columnconfigure(1, weight=1)

        for lin, (rotulo, var) in enumerate((("PDF Original (A):", self.var_a),
                                              ("Nova Versão (B):", self.var_b))):
            ttk.Label(topo, text=rotulo).grid(row=lin, column=0, sticky="w", pady=3)
            ttk.Entry(topo, textvariable=var).grid(row=lin, column=1, sticky="ew", padx=6)
            ttk.Button(topo, text="Procurar…", command=lambda v=var: self._escolher(v)).grid(row=lin, column=2)

        opcoes = ttk.LabelFrame(pai, text="Opções", padding=(12, 6))
        opcoes.pack(fill="x", padx=12)
        ttk.Checkbutton(opcoes, text="Ignorar maiúsculas/minúsculas", variable=self.var_maiusc).pack(side="left")
        ttk.Checkbutton(opcoes, text="Ignorar pontuação", variable=self.var_pont).pack(side="left", padx=16)

        saida = ttk.LabelFrame(pai, text="Arquivo de saída", padding=(12, 6))
        saida.pack(fill="x", padx=12, pady=(8, 0))
        ttk.Label(saida, text="Formato:").grid(row=0, column=0, sticky="w")
        for col, (val, txt) in enumerate(FORMATOS_UI, start=1):
            ttk.Radiobutton(saida, text=txt, value=val, variable=self.var_formato,
                            command=self._formato_mudou).grid(row=0, column=col, sticky="w", padx=(0, 14))
        ttk.Label(saida, text="Estilo do PDF:").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.radios_pdf = [
            ttk.Radiobutton(saida, text="Lado a lado", value="lado_a_lado", variable=self.var_modo),
            ttk.Radiobutton(saida, text="Nova versão anotada", value="anotado", variable=self.var_modo),
        ]
        for col, rb in enumerate(self.radios_pdf, start=1):
            rb.grid(row=1, column=col, sticky="w", pady=(4, 0))

        corr = ttk.LabelFrame(pai, text="Correção (gerar documento corrigido)", padding=(12, 6))
        corr.pack(fill="x", padx=12, pady=(8, 0))
        ttk.Label(corr, text="Corrigir qual PDF?").grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(corr, text="Nova versão (B)", value="b", variable=self.var_alvo).grid(row=0, column=1, sticky="w")
        ttk.Radiobutton(corr, text="Original (A)", value="a", variable=self.var_alvo).grid(
            row=0, column=2, sticky="w", padx=(14, 0))
        ttk.Checkbutton(corr, text="Usar o outro PDF como referência (copiar o texto dele onde for diferente)",
                        variable=self.var_usar_ref).grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Checkbutton(corr, text="Corrigir contas erradas (ex.: 1 + 1 = 3 vira 1 + 1 = 2)",
                        variable=self.var_contas).grid(row=2, column=0, columnspan=4, sticky="w")
        ttk.Checkbutton(corr, text="Destacar em verde o que foi corrigido",
                        variable=self.var_destacar).grid(row=3, column=0, columnspan=4, sticky="w")
        ttk.Checkbutton(corr, text="Incluir páginas que faltam (copiadas do outro PDF, na posição certa)",
                        variable=self.var_incluir_pag).grid(row=4, column=0, columnspan=4, sticky="w")
        ttk.Checkbutton(corr, text="Remover páginas que só existem no PDF corrigido",
                        variable=self.var_remover_pag).grid(row=5, column=0, columnspan=4, sticky="w")

        botoes = ttk.Frame(pai, padding=12)
        botoes.pack(fill="x")
        self.btn_comparar = ttk.Button(botoes, text="Comparar", style="Grande.TButton", command=self._comparar)
        self.btn_comparar.pack(side="left")
        self.btn_dois = ttk.Button(botoes, text="Gerar os 2 arquivos (diferenças + corrigido)…",
                                   style="Grande.TButton", command=self._gerar_dois)
        self.btn_dois.pack(side="left", padx=8)
        self.btn_salvar = ttk.Button(botoes, text="Só diferenças…", command=self._salvar, state="disabled")
        self.btn_salvar.pack(side="left")
        self.btn_corrigir = ttk.Button(botoes, text="Só corrigido…", command=self._corrigir)
        self.btn_corrigir.pack(side="left", padx=8)
        self.progresso = ttk.Progressbar(botoes, mode="indeterminate", length=160)
        self.progresso.pack(side="right")

        self.lbl_resumo = ttk.Label(pai, text="", font=("Segoe UI", 10, "bold"), padding=(12, 0))
        self.lbl_resumo.pack(fill="x")

        quadro = ttk.Frame(pai, padding=12)
        quadro.pack(fill="both", expand=True)
        colunas = ("n", "tipo", "pag_a", "pag_b", "antes", "depois")
        self.tabela = ttk.Treeview(quadro, columns=colunas, show="headings")
        for col, txt, larg, est in (("n", "#", 40, False), ("tipo", "Tipo", 90, False),
                                    ("pag_a", "Pág. Original (A)", 105, False),
                                    ("pag_b", "Pág. Nova Versão (B)", 120, False),
                                    ("antes", "PDF Original (A)", 270, True), ("depois", "Nova Versão (B)", 270, True)):
            self.tabela.heading(col, text=txt)
            self.tabela.column(col, width=larg, stretch=est, anchor="w" if est else "center")
        self.tabela.tag_configure("adicionado", background="#d6f5dc")
        self.tabela.tag_configure("removido", background="#fbd9d9")
        self.tabela.tag_configure("alterado", background="#fff1c2")
        barra = ttk.Scrollbar(quadro, orient="vertical", command=self.tabela.yview)
        self.tabela.configure(yscrollcommand=barra.set)
        self.tabela.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")


    # ------------------------------------------------------------------ ações
    def _escolher(self, var: tk.StringVar) -> None:
        caminho = filedialog.askopenfilename(title="Escolher arquivo", filetypes=entradas.TIPOS_DIALOGO)
        if caminho:
            var.set(caminho)

    def _ocupado(self, sim: bool, msg: str) -> None:
        self.var_status.set(msg)
        self.btn_comparar.configure(state="disabled" if sim else "normal")
        self.btn_corrigir.configure(state="disabled" if sim else "normal")
        self.btn_dois.configure(state="disabled" if sim else "normal")
        if sim:
            self.btn_salvar.configure(state="disabled")
            self.progresso.start(12)
        else:
            self.progresso.stop()
            self.btn_salvar.configure(state="normal" if self.resultado else "disabled")

    def _comparar(self) -> None:
        a, b = self.var_a.get().strip().strip('"'), self.var_b.get().strip().strip('"')
        for rot, c in (("original (A)", a), ("nova versão (B)", b)):
            if not c or not os.path.isfile(c):
                messagebox.showwarning(TITULO, f"Escolha um arquivo válido (PDF, Word ou Excel) para o {rot}.")
                return
        self.resultado = None
        self.tabela.delete(*self.tabela.get_children())
        self.lbl_resumo.configure(text="")
        self._ocupado(True, "Comparando…")
        opts = (self.var_maiusc.get(), self.var_pont.get())

        def trabalho():
            try:
                res = core.comparar(entradas.como_pdf(a), entradas.como_pdf(b), *opts)
                self.after(0, self._mostrar, res)
            except Exception as e:  # noqa: BLE001
                self.after(0, self._erro, e)

        threading.Thread(target=trabalho, daemon=True).start()

    def _erro(self, e: Exception) -> None:
        self._ocupado(False, "Erro.")
        messagebox.showerror(TITULO, f"Não foi possível concluir:\n\n{e}")

    def _mostrar(self, res: core.Resultado) -> None:
        self.resultado = res
        c = res.contagem
        self.lbl_resumo.configure(
            text=f"Similaridade {res.similaridade:.1f}%  •  {len(res.diferencas)} diferença(s): "
                 f"{c['adicionado']} adicionada(s), {c['removido']} removida(s), {c['alterado']} alterada(s)")
        for n, d in enumerate(res.diferencas, 1):
            self.tabela.insert("", "end", tags=(d.tipo,), values=(
                n, d.tipo.capitalize(), ",".join(map(str, d.paginas_a)) or "-",
                ",".join(map(str, d.paginas_b)) or "-", d.texto_a, d.texto_b))
        msg = "Nenhuma diferença encontrada." if not res.diferencas else "Comparação concluída. Salve o PDF com as diferenças."
        self._ocupado(False, msg)

    def _salvar(self) -> None:
        if not self.resultado:
            return
        fmt = self.var_formato.get()
        nome_tipo, ext = FORMATOS[fmt]
        orig_b = self.var_b.get().strip().strip('"') or self.resultado.caminho_b
        base = entradas.nome_base(orig_b)
        destino = filedialog.asksaveasfilename(
            title="Salvar resultado da comparação", defaultextension=ext,
            initialdir=os.path.dirname(orig_b),
            initialfile=f"{base}_comparado{ext}", filetypes=[(nome_tipo, f"*{ext}")])
        if not destino:
            return
        res, modo = self.resultado, self.var_modo.get()
        self._ocupado(True, f"Gerando {nome_tipo.lower()}…")

        def trabalho():
            try:
                funcao = {"docx": exportadores.gerar_docx, "xlsx": exportadores.gerar_xlsx}.get(
                    fmt, lambda r, d: core.gerar_pdf(r, d, modo))
                real, _ = dois_arquivos.gravar(funcao, destino, res)
                self.after(0, self._salvo, destino, real)
            except Exception as e:  # noqa: BLE001
                self.after(0, self._erro, e)

        threading.Thread(target=trabalho, daemon=True).start()

    def _corrigir(self) -> None:
        a, b = self.var_a.get().strip().strip('"'), self.var_b.get().strip().strip('"')
        alvo, ref = (b, a) if self.var_alvo.get() == "b" else (a, b)
        nome_alvo = "nova versão (B)" if self.var_alvo.get() == "b" else "original (A)"
        if not alvo or not os.path.isfile(alvo):
            messagebox.showwarning(TITULO, f"Escolha um arquivo válido (PDF, Word ou Excel) para o {nome_alvo}.")
            return
        usar_ref = self.var_usar_ref.get()
        if usar_ref and (not ref or not os.path.isfile(ref)):
            messagebox.showwarning(TITULO, "Para usar o outro PDF como referência, escolha os dois arquivos.\n"
                                           "(Ou desmarque essa opção para corrigir só as contas.)")
            return
        if not usar_ref and not self.var_contas.get():
            messagebox.showwarning(TITULO, "Marque pelo menos um tipo de correção.")
            return

        fmt = self.var_formato.get()
        rotulos = {"pdf": ("Arquivo PDF", ".pdf"), "docx": ("Documento do Word", ".docx"),
                   "xlsx": ("Planilha do Excel (lista de correções)", ".xlsx")}
        nome_tipo, ext = rotulos[fmt]
        base = entradas.nome_base(alvo)
        destino = filedialog.asksaveasfilename(
            title="Salvar documento corrigido", defaultextension=ext, initialdir=os.path.dirname(alvo),
            initialfile=f"{base}_corrigido{ext}", filetypes=[(nome_tipo, f"*{ext}")])
        if not destino:
            return
        if os.path.abspath(destino) in (os.path.abspath(alvo), os.path.abspath(ref or "")):
            messagebox.showwarning(TITULO, "Escolha outro nome: não é possível sobrescrever um arquivo de entrada.")
            return
        flags = (self.var_contas.get(), self.var_destacar.get(), self.var_incluir_pag.get(), self.var_remover_pag.get())
        self._ocupado(True, "Corrigindo…")

        def trabalho():
            try:
                doc, correcoes = corretor.corrigir(entradas.como_pdf(alvo),
                                                   entradas.como_pdf(ref) if usar_ref else None, *flags)
                try:
                    real, _ = dois_arquivos.gravar(self._salvador(fmt, correcoes), destino, doc)
                finally:
                    doc.close()
                self.after(0, self._corrigido, destino, real, correcoes)
            except Exception as e:  # noqa: BLE001
                self.after(0, self._erro, e)

        threading.Thread(target=trabalho, daemon=True).start()

    def _gerar_dois(self) -> None:
        a, b = self.var_a.get().strip().strip('"'), self.var_b.get().strip().strip('"')
        for rot, c in (("original (A)", a), ("nova versão (B)", b)):
            if not c or not os.path.isfile(c):
                messagebox.showwarning(TITULO, f"Escolha um arquivo válido (PDF, Word ou Excel) para o {rot}.")
                return
        alvo, ref = (b, a) if self.var_alvo.get() == "b" else (a, b)
        fmt = self.var_formato.get()
        ext = FORMATOS[fmt][1]
        destinos = dois_arquivos.pedir_destinos(alvo, ext, ext, [a, b])
        if not destinos:
            return
        dif, corr = destinos
        flags = (self.var_maiusc.get(), self.var_pont.get())
        modo = self.var_modo.get()
        usar_ref = self.var_usar_ref.get()
        flags_corr = (self.var_contas.get(), self.var_destacar.get(), self.var_incluir_pag.get(),
                      self.var_remover_pag.get())
        self._ocupado(True, "Gerando os 2 arquivos…")

        def trabalho():
            try:
                pa, pb = entradas.como_pdf(ref), entradas.como_pdf(alvo)
                res = core.comparar(pa, pb, *flags)          # diferenças: referência x documento corrigido
                dif_real, _ = dois_arquivos.gravar(
                    {"docx": exportadores.gerar_docx, "xlsx": exportadores.gerar_xlsx}.get(
                        fmt, lambda r, d: core.gerar_pdf(r, d, modo)), dif, res)
                doc, correcoes = corretor.corrigir(pb, pa if usar_ref else None, *flags_corr)
                try:
                    corr_real, _ = dois_arquivos.gravar(self._salvador(fmt, correcoes), corr, doc)
                finally:
                    doc.close()
                self.after(0, self._mostrar, res)
                self.after(10, self._dois_prontos, (dif, corr), dif_real, corr_real, correcoes)
            except Exception as e:  # noqa: BLE001
                self.after(0, self._erro, e)

        threading.Thread(target=trabalho, daemon=True).start()

    def _dois_prontos(self, pedidos: tuple, dif: str, corr: str, correcoes: list) -> None:
        self._ocupado(False, f"Arquivos salvos em: {os.path.dirname(dif)}")
        tipos = {}
        for c in correcoes:
            tipos[c.tipo] = tipos.get(c.tipo, 0) + 1
        det = ("Correções: " + ", ".join(f"{n} {t}" for t, n in tipos.items())) if tipos else "Nenhuma correção necessária."
        if self.var_formato.get() == "xlsx":
            det += "\n(Em Excel, o 'corrigido' é a lista de correções aplicadas.)"
        dois_arquivos.concluir(dif, corr, det, pedidos)

    @staticmethod
    def _salvador(fmt: str, correcoes: list):
        if fmt == "docx":
            return corretor.salvar_docx
        if fmt == "xlsx":
            return lambda d, p: corretor.salvar_xlsx_correcoes(correcoes, p)
        return corretor.salvar_pdf

    def _corrigido(self, destino: str, real: str, correcoes: list) -> None:
        self.tabela.delete(*self.tabela.get_children())
        for n, c in enumerate(correcoes, 1):
            self.tabela.insert("", "end", tags=("adicionado",), values=(
                n, f"Correção ({c.tipo})", "-", c.pagina, c.antes, c.depois))
        self.lbl_resumo.configure(text=f"Documento corrigido: {len(correcoes)} correção(ões) aplicada(s)")
        self._ocupado(False, f"Arquivo salvo em: {real}")
        msg = ("Nenhum erro encontrado. O arquivo foi salvo sem alterações."
               if not correcoes else f"{len(correcoes)} correção(ões) aplicada(s).")
        dois_arquivos.arquivo_pronto(destino, real, msg)

    def _formato_mudou(self) -> None:
        estado = "normal" if self.var_formato.get() == "pdf" else "disabled"
        for rb in self.radios_pdf:
            rb.configure(state=estado)

    def _salvo(self, destino: str, real: str) -> None:
        self._ocupado(False, f"Arquivo salvo em: {real}")
        dois_arquivos.arquivo_pronto(destino, real, "Arquivo gerado com sucesso!")


def modo_linha_de_comando(args: list[str]) -> int:
    """ComparadorPDF.exe original.pdf nova.pdf --saida resultado.(pdf|docx|xlsx) [--anotado]"""
    i = args.index("--saida")
    destino = args[i + 1]
    arquivos = [x for x in args[:i] if not x.startswith("--")]
    ext = os.path.splitext(destino)[1].lower()
    if "--alocacao" in args:
        # ComparadorPDF.exe modelo.pdf informacoes.pdf --alocacao --saida organizado.(pdf|docx|xlsx) [--layout arquivo1|arquivo2|nenhum]
        import alocacao as al
        import alocacao_export as ax
        conf = al.conferir(arquivos[0], arquivos[1])
        layout = args[args.index("--layout") + 1] if "--layout" in args else "arquivo1"
        {".docx": ax.gerar_docx, ".xlsx": ax.gerar_excel}.get(ext, ax.gerar_pdf)(conf, destino, layout)
        return 0
    if "--conferir" in args:
        # ComparadorPDF.exe referencia.pdf documento.pdf --conferir --saida conferencia.xlsx [--corrigido b_corrigido.pdf] [--precos]
        import pedidos_conferencia as pc
        import pedidos_extracao as px
        conf = pc.conferir(px.extrair(arquivos[0]), px.extrair(arquivos[1]),
                           "precos" if "--precos" in args else "completo")
        pc.gerar_excel_conferencia(conf, destino)
        if "--corrigido" in args:
            pc.gerar_corrigido(conf, args[args.index("--corrigido") + 1])
        return 0
    if "--corrigir" in args:
        # ComparadorPDF.exe a_corrigir.pdf [referencia.pdf] --corrigir --saida saida.pdf [--sem-contas] [--destacar]
        ref = entradas.como_pdf(arquivos[1]) if len(arquivos) > 1 else None
        doc, correcoes = corretor.corrigir(entradas.como_pdf(arquivos[0]), ref, "--sem-contas" not in args, "--destacar" in args)
        if ext == ".docx":
            corretor.salvar_docx(doc, destino)
        elif ext == ".xlsx":
            corretor.salvar_xlsx_correcoes(correcoes, destino)
        else:
            corretor.salvar_pdf(doc, destino)
        return 0
    a, b = arquivos[:2]
    res = core.comparar(entradas.como_pdf(a), entradas.como_pdf(b))
    if ext == ".docx":
        exportadores.gerar_docx(res, destino)
    elif ext == ".xlsx":
        exportadores.gerar_xlsx(res, destino)
    else:
        core.gerar_pdf(res, destino, "anotado" if "--anotado" in args else "lado_a_lado")
    return 0


if __name__ == "__main__":
    if "--saida" in sys.argv:
        sys.exit(modo_linha_de_comando(sys.argv[1:]))
    try:  # texto nítido em telas com escala (125%, 150%…)
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    App().mainloop()
