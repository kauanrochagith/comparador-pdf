"""GoDocs — interface desktop (Tkinter)."""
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
import catalogo_extra  # noqa: F401 — registra as funções novas no catálogo
import espaco
import notificacoes
import recursos
import ui_desktop
import ui_ferramentas
from ui_alocacao import PainelAlocacao
from ui_inicio import CORES as CORES_INICIO, DESCRICOES, TITULOS, TelaInicial
from ui_pedidos import PainelPedidos

TITULO = "GoDocs"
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
        self.geometry("1180x840")
        self.minsize(820, 620)
        recursos.aplicar_icone(self)
        self.abertas: list[str] = []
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

        self._pedir_senhas()
        import experiencia
        experiencia.aplicar_aparencia(self)
        experiencia.aplicar_modulos()
        experiencia.instalar_registro(self)
        self._montar()
        # Menu do botão direito: GoDocs.exe --abrir <ferramenta> <arquivo>
        if "--abrir" in sys.argv and len(sys.argv) > sys.argv.index("--abrir") + 1:
            k = sys.argv.index("--abrir")
            chave = sys.argv[k + 1]
            arquivo = sys.argv[k + 2] if len(sys.argv) > k + 2 else ""
            try:
                self.abrir(chave)
                if arquivo:
                    self._precarregar(chave, arquivo)
            except Exception:  # noqa: BLE001 — ferramenta desconhecida: volta à área de trabalho
                self.abrir("area_trabalho")
        # Permite abrir já com dois arquivos: GoDocs.exe a.pdf b.pdf
        elif len(sys.argv) >= 3:
            self.var_a.set(sys.argv[1])
            self.var_b.set(sys.argv[2])
            self.abrir("comparar")
        else:
            self.abrir("area_trabalho")
        self.bind_all("<F1>", lambda e: self.mostrar_ajuda(self.atual or "area_trabalho"), add="+")
        self.bind_all("<Escape>", lambda e: self.fechar_popups(), add="+")
        self.after(2500, self._verificar_notificacoes)
        self.after(3000, self._instalar_trava)
        self.after(600, lambda: setattr(self, "soltar", experiencia.ligar_soltar(self)))
        if experiencia.precisa_assistente():
            self.after(1500, lambda: experiencia.assistente(self))
        self.after(8000, lambda: __import__("atualizacao").confirmar_ok())
        try:   # fecha a tela de abertura do .exe (PyInstaller --splash)
            if os.environ.get("_PYI_SPLASH_IPC"):
                import pyi_splash  # type: ignore
                pyi_splash.close()
        except Exception:  # noqa: BLE001 — sem tela de abertura (código-fonte ou versão em pasta)
            pass

    def _precarregar(self, chave: str, arquivo: str) -> None:
        if chave == "comparar":
            (self.var_b if self.var_a.get() else self.var_a).set(arquivo)
        elif chave == "pedidos":
            self.painel_pedidos.var_b.set(arquivo)
        elif chave == "alocacao":
            self.painel_alocacao.var_2.set(arquivo)
        elif hasattr(self.paginas[chave], "precarregar"):
            self.paginas[chave].precarregar(arquivo)
        self.var_status.set(f"Arquivo carregado: {os.path.basename(arquivo)}")

    # ------------------------------------------------------------------ navegação
    def _montar_navegacao(self) -> None:
        self.barra_tarefas = ui_desktop.BarraTarefas(self, self)
        self.barra_tarefas.pack(fill="x", side="bottom")
        self.barra = tk.Frame(self, bg="#ffffff", highlightthickness=1, highlightbackground="#e5e7eb")
        self.btn_inicio = ttk.Button(self.barra, text="⌂  Área de trabalho", command=lambda: self.abrir("area_trabalho"))
        self.btn_inicio.pack(side="left", padx=(10, 4), pady=8)
        self.btn_todas = ttk.Button(self.barra, text="⊞  Todas as funções", command=lambda: self.abrir("inicio"))
        self.btn_todas.pack(side="left", padx=(0, 4), pady=8)
        self.faixa = tk.Frame(self.barra, width=5, height=34, bg="#2563eb")
        self.faixa.pack(side="left", padx=(8, 8))
        textos = tk.Frame(self.barra, bg="#ffffff")
        textos.pack(side="left", fill="x", expand=True)
        self.lbl_titulo = tk.Label(textos, text="", bg="#ffffff", fg="#111827", font=("Segoe UI", 14, "bold"),
                                   anchor="w")
        self.lbl_titulo.pack(fill="x")
        self.lbl_subtitulo = tk.Label(textos, text="", bg="#ffffff", fg="#6b7280", font=("Segoe UI", 9), anchor="w")
        self.lbl_subtitulo.pack(fill="x")
        self.btn_ajuda = ttk.Button(self.barra, text="?  Como usar", style="Grande.TButton",
                                    command=lambda: self.mostrar_ajuda(self.atual))
        self.btn_ajuda.pack(side="right", padx=(4, 10))
        ui_desktop.Dica(self.btn_ajuda, "Explicação detalhada desta função e de cada parte da tela (tecla F1)")
        self.btn_fav = ttk.Button(self.barra, text="☆", width=3, command=self._favoritar)
        self.btn_fav.pack(side="right")
        ui_desktop.Dica(self.btn_fav, lambda: "Tirar da área de trabalho" if self._eh_favorita()
                        else "Colocar na área de trabalho (favoritos)")
        self.area = ttk.Frame(self)
        self.area.pack(fill="both", expand=True)
        self.area_trabalho = ui_desktop.AreaTrabalho(self.area, self)
        self.paginas: dict[str, tk.Widget] = {"inicio": TelaInicial(self.area, self.abrir),
                                              "area_trabalho": self.area_trabalho}
        self.atual: str | None = None
        self.menu_iniciar = ui_desktop.MenuIniciar(self, self)
        self.painel_notif = ui_desktop.PainelNotificacoes(self, self)

    def _eh_favorita(self) -> bool:
        return bool(self.atual) and espaco.esta_na_area("funcao", self.atual)

    def _favoritar(self) -> None:
        c = self.atual
        if not c or c == "area_trabalho":
            return
        if self._eh_favorita():
            for i in espaco.ler()["icones"]:
                if i["tipo"] == "funcao" and i["alvo"] == c:
                    espaco.remover_icone(i["id"])
            self.var_status.set(f"«{TITULOS.get(c, c)}» saiu da área de trabalho.")
        else:
            espaco.adicionar_icone("funcao", c, TITULOS.get(c, c), ui_desktop.LINHAS)
            self.var_status.set(f"«{TITULOS.get(c, c)}» está na sua área de trabalho.")
        self.btn_fav.configure(text="★" if self._eh_favorita() else "☆")
        self.area_trabalho.redesenhar()

    def abrir(self, chave: str) -> None:
        self.fechar_popups()
        if not self._liberada(chave):
            return
        if chave not in self.paginas:
            self.paginas[chave] = ui_ferramentas.criar_pagina(chave, self.area, self.var_status)
            try:
                import recuperacao
                recuperacao.ligar(chave, self.paginas[chave])
            except Exception:  # noqa: BLE001
                pass
        if self.atual and self.atual in self.paginas:
            self.paginas[self.atual].pack_forget()
        self.paginas[chave].pack(fill="both", expand=True)
        self.atual = chave
        if chave == "area_trabalho":
            self.barra.pack_forget()
            self.title(TITULO)
            self.var_status.set("Área de trabalho. Dois cliques num ícone para abrir; Iniciar para ver todas as funções.")
        else:
            if chave not in self.abertas and chave != "inicio":
                self.abertas.append(chave)
            self.barra.pack(fill="x", before=self.area)
            self.lbl_titulo.configure(text=TITULOS.get(chave, chave))
            self.lbl_subtitulo.configure(text=DESCRICOES.get(chave, ""))
            self.faixa.configure(bg=CORES_INICIO.get(chave, "#2563eb"))
            self.btn_fav.configure(text="★" if self._eh_favorita() else "☆")
            self.title(f"{TITULOS.get(chave, chave)} — {TITULO}")
            self.var_status.set("Pronto. Dúvidas? Clique em «? Como usar» (ou tecle F1).")
            try:
                espaco.registrar_uso(chave)
            except OSError:
                pass
        self.barra_tarefas.atualizar()

    def _pedir_senhas(self) -> None:
        """Dados protegidos por senha (e senha não lembrada): pede antes de montar as telas."""
        import config
        import cripto
        trancadas = []
        for p in dict.fromkeys([config.pasta_dados(), config.pasta_config()]):
            try:
                cripto.chave(p)
            except cripto.PrecisaSenha:
                trancadas.append(p)
            except OSError:
                pass
        if not trancadas:
            return
        import ui_seguranca
        self.withdraw()
        for p in trancadas:
            if not ui_seguranca.pedir_senha(self, p):
                self.destroy()
                sys.exit(0)
        self.deiconify()

    def _instalar_trava(self) -> None:
        try:
            import fila
            if fila.recuperar_interrompidas():
                self.var_status.set("Tarefas da fila que pararam no meio voltaram para a fila.")
            fila.garantir()
        except Exception:  # noqa: BLE001
            pass
        try:
            import ui_seguranca
            if getattr(self, "trava", None) is None:
                self.trava = ui_seguranca.Trava(self)
        except Exception:  # noqa: BLE001
            pass

    def _liberada(self, chave: str) -> bool:
        """Modo «só conferir»: função bloqueada pede a senha."""
        import acesso
        import licenca
        import usuarios
        if not licenca.permitido(chave):
            messagebox.showinfo(TITULO, f"{licenca.estado()['texto']}\nPara usar «{TITULOS.get(chave, chave)}», ative a licença em "
                                "«Licença».", parent=self)
            return False
        try:
            pode = usuarios.permitido(chave)
        except Exception:  # noqa: BLE001 — pasta de dados fora do ar: não trava o app
            pode = True
        if not pode:
            messagebox.showinfo(TITULO, f"«{TITULOS.get(chave, chave)}» não está liberada para o seu perfil "
                                f"({usuarios.perfil_atual()}).\nPeça a um administrador em «Usuários e permissões».", parent=self)
            return False
        if acesso.permitido(chave):
            return True
        from tkinter import simpledialog
        s = simpledialog.askstring(TITULO, f"«{TITULOS.get(chave, chave)}» está bloqueada pelo modo só conferir.\n"
                                   "Digite a senha para liberar tudo até fechar o app:", show="•", parent=self)
        if s and acesso.liberar(s):
            return True
        if s:
            messagebox.showwarning(TITULO, "Senha incorreta.")
        return False

    def fechar(self, chave: str) -> None:
        """Fecha a função (some da barra de tarefas). Telas com trabalho não salvo perguntam antes."""
        pag = self.paginas.get(chave)
        if pag is not None and hasattr(pag, "pode_fechar") and not pag.pode_fechar():
            return
        if chave in self.abertas:
            self.abertas.remove(chave)
        if chave not in ("comparar", "pedidos", "alocacao", "inicio", "area_trabalho") and pag is not None:
            pag.destroy()
            del self.paginas[chave]
        if self.atual == chave:
            self.atual = None
            self.abrir(self.abertas[-1] if self.abertas else "area_trabalho")
        else:
            self.barra_tarefas.atualizar()

    def abrir_arquivo(self, caminho: str) -> None:
        """Abre um arquivo da área de trabalho: no editor do app quando houver, senão no programa do Windows."""
        ext = os.path.splitext(caminho)[1].lower()
        destino = {".docx": "editor_texto", ".txt": "editor_texto", ".xlsx": "planilha", ".csv": "planilha",
                   ".pptx": "apresentacao", ".pdf": "leitor_pdf"}.get(ext)
        if destino and destino in TITULOS:
            self.abrir(destino)
            pag = self.paginas[destino]
            if hasattr(pag, "abrir_arquivo"):
                pag.abrir_arquivo(caminho)
                return
        os.startfile(caminho)  # noqa: S606

    # ------------------------------------------------------------------ menu Iniciar e notificações
    def _posicionar(self, w, lado: str, largura: int) -> None:
        altura = min(620, self.winfo_height() - self.barra_tarefas.winfo_height() - 30)
        y = self.winfo_height() - self.barra_tarefas.winfo_height() - altura - 4
        x = 4 if lado == "esq" else self.winfo_width() - largura - 4
        w.place(x=x, y=y, width=largura, height=altura)
        w.lift()

    def abrir_menu_iniciar(self, termo: str = "") -> None:
        self.painel_notif.place_forget()
        self._posicionar(self.menu_iniciar, "esq", 560)
        self.menu_iniciar.mostrar(termo)

    def alternar_menu_iniciar(self) -> None:
        if self.menu_iniciar.winfo_ismapped():
            self.fechar_popups()
        else:
            self.abrir_menu_iniciar()

    def alternar_notificacoes(self) -> None:
        if self.painel_notif.winfo_ismapped():
            self.fechar_popups()
            return
        self.menu_iniciar.place_forget()
        self._posicionar(self.painel_notif, "dir", 400)
        self.painel_notif.montar()

    def fechar_popups(self) -> None:
        mostrava = self.menu_iniciar.winfo_ismapped()
        self.menu_iniciar.place_forget()
        self.painel_notif.place_forget()
        if mostrava:
            self.barra_tarefas.resetar_busca()

    def atualizar_notificacoes(self) -> None:
        self.barra_tarefas.atualizar_badge(notificacoes.nao_lidas())
        if self.painel_notif.winfo_ismapped():
            self.painel_notif.montar()

    def _verificar_notificacoes(self) -> None:
        def trabalho():
            try:
                notificacoes.verificar()
            except Exception:  # noqa: BLE001
                pass
            try:
                self.after(0, self.atualizar_notificacoes)
            except RuntimeError:
                pass
        threading.Thread(target=trabalho, daemon=True).start()
        self.after(notificacoes.preferencias()["intervalo_min"] * 60_000, self._verificar_notificacoes)

    def mostrar_ajuda(self, chave: str | None, abrir_tela: bool = False) -> None:
        import ajuda
        chave = chave or "area_trabalho"
        if abrir_tela and self.atual != chave:
            self.abrir(chave)
        self.fechar_popups()
        ajuda.abrir(self, chave, TITULOS.get(chave, chave), DESCRICOES.get(chave, ""), self.paginas.get(chave))

    # ------------------------------------------------------------------ layout
    def _montar(self) -> None:
        self._montar_navegacao()
        ttk.Label(self, textvariable=self.var_status, relief="sunken", padding=(8, 3)).pack(
            fill="x", side="bottom", before=self.area)
        self.painel_pedidos = PainelPedidos(self.area, self.var_status)
        self.painel_alocacao = PainelAlocacao(self.area, self.var_status)
        pai = ttk.Frame(self.area)
        self.paginas.update({"pedidos": self.painel_pedidos, "alocacao": self.painel_alocacao, "comparar": pai})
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
        self.btn_revisar = ttk.Button(botoes, text="Revisar na tela…", command=self._revisar)
        self.btn_revisar.pack(side="left")
        ui_desktop.Dica(self.btn_revisar, "Uma diferença de cada vez: aceitar, rejeitar ou comentar, com relatório")
        self.progresso = ttk.Progressbar(botoes, mode="indeterminate", length=160)   # aparece só trabalhando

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
    def _revisar(self) -> None:
        a, b = self.var_a.get().strip().strip('"'), self.var_b.get().strip().strip('"')
        self.abrir("revisar")
        pag = self.paginas.get("revisar")
        if pag is not None and hasattr(pag, "abrir_par"):
            pag.abrir_par(a, b, comparar=bool(a and b and os.path.isfile(a) and os.path.isfile(b)))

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
            self.progresso.pack(side="right")
            self.progresso.start(12)
        else:
            self.progresso.stop()
            self.progresso.pack_forget()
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
        import historico
        historico.registrar("Comparar documentos", [self.var_a.get().strip('" '), self.var_b.get().strip('" ')],
                            det.splitlines()[0], [dif, corr], len(correcoes))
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


def _lote_cli(pasta_a: str, pasta_b: str, destino: str) -> str:
    import lote
    r = lote.conferir_pastas(pasta_a, pasta_b)
    lote.gerar_corrigidos(r, os.path.join(os.path.dirname(os.path.abspath(destino)), "Corrigidos"))
    lote.gerar_excel(r, destino)
    return lote.resumo_texto(r)


def modo_linha_de_comando(args: list[str]) -> int:
    """GoDocs.exe original.pdf nova.pdf --saida resultado.(pdf|docx|xlsx) [--anotado]"""
    for fluxo in (sys.stdout, sys.stderr):  # resumos têm "•", "×", aspas curvas: não quebrar no console cp1252
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    i = args.index("--saida")
    destino = args[i + 1]
    if "--ferramenta" in args:
        # GoDocs.exe entrada [entrada2 ...] --ferramenta <nome> --saida <arquivo ou pasta>
        import ferramentas_pdf as fp
        nome = args[args.index("--ferramenta") + 1]
        ents = [x for x in args[:min(i, args.index("--ferramenta"))] if not x.startswith("--")]
        e = ents[0] if ents else ""
        acoes = {
            "juntar": lambda: fp.juntar(ents, destino), "comprimir": lambda: str(fp.comprimir(e, destino)),
            "ocr": lambda: fp.ocr_pdf(e, destino), "office_pdf": lambda: fp.office_para_pdf(e, destino),
            "html_pdf": lambda: fp.html_para_pdf(e, destino), "pdf_word": lambda: fp.pdf_para_word(e, destino),
            "pdf_excel": lambda: fp.pdf_para_excel(e, destino), "pdf_ppt": lambda: fp.pdf_para_powerpoint(e, destino),
            "pdf_pdfa": lambda: fp.pdf_para_pdfa(e, destino), "pdf_jpg": lambda: str(len(fp.pdf_para_imagens(e, destino))),
            "imagens_pdf": lambda: fp.imagens_para_pdf(ents, destino, "a4", 0, True),
            "numeros": lambda: fp.numeros_pagina(e, destino), "marca": lambda: fp.marca_dagua(e, destino, "CONFIDENCIAL"),
            "reparar": lambda: fp.reparar(e, destino),
            "cpf": lambda: __import__("dados").validar_documentos(e, destino),
            "somas": lambda: __import__("dados").conferir_somas(e, destino),
            "juntar_tabelas": lambda: __import__("dados").juntar_tabelas(ents, destino),
            "nfe": lambda: __import__("nfe").para_xlsx(__import__("nfe").ler(e), destino),
            "visual": lambda: __import__("comparacao_visual").comparar(ents[0], ents[1], destino),
            "lote": lambda: _lote_cli(ents[0], ents[1], destino),
            "impostos": lambda: __import__("fiscal").conferir_impostos(ents, destino),
            "fiscais_excel": lambda: __import__("fiscal").documentos_para_excel(ents, destino),
            "sped": lambda: __import__("fiscal").conferir_sped(ents[0], ents[1], destino),
            "boletos": lambda: __import__("fiscal").conferir_boletos(ents, destino),
            "conciliacao": lambda: __import__("conciliacao").conciliar_arquivos(ents[0], ents[1:], destino),
            "contratos": lambda: __import__("contratos").comparar_contratos(ents[0], ents[1], destino),
            "lgpd": lambda: __import__("dados").mapa_lgpd(__import__("dados").arquivos_da_pasta(e), destino),
            "receita": lambda: __import__("receita").consultar_documento(e, destino)[0],
            "painel": lambda: __import__("painel").exportar(__import__("historico").listar(), destino),
            "verificar_assinaturas": lambda: "\n".join(f"{s.assinante} | {s.data} | {s.detalhe}" for s in
                                                       __import__("assinatura_digital").verificar(e)) or "sem assinaturas",
        }
        if nome not in acoes:
            print("Ferramentas: " + ", ".join(acoes))
            return 2
        print(acoes[nome]())
        return 0
    arquivos = [x for x in args[:i] if not x.startswith("--")]
    ext = os.path.splitext(destino)[1].lower()
    if "--alocacao" in args:
        # GoDocs.exe modelo.pdf informacoes.pdf --alocacao --saida organizado.(pdf|docx|xlsx) [--layout arquivo1|arquivo2|nenhum]
        import alocacao as al
        import alocacao_export as ax
        conf = al.conferir(arquivos[0], arquivos[1])
        layout = args[args.index("--layout") + 1] if "--layout" in args else "arquivo1"
        {".docx": ax.gerar_docx, ".xlsx": ax.gerar_excel}.get(ext, ax.gerar_pdf)(conf, destino, layout)
        return 0
    if "--conferir" in args:
        # GoDocs.exe referencia.pdf documento.pdf --conferir --saida conferencia.xlsx [--corrigido b_corrigido.pdf] [--precos]
        import pedidos_conferencia as pc
        import pedidos_extracao as px
        conf = pc.conferir(px.extrair(arquivos[0]), px.extrair(arquivos[1]),
                           "precos" if "--precos" in args else "completo")
        pc.gerar_excel_conferencia(conf, destino)
        if "--corrigido" in args:
            pc.gerar_corrigido(conf, args[args.index("--corrigido") + 1])
        return 0
    if "--corrigir" in args:
        # GoDocs.exe a_corrigir.pdf [referencia.pdf] --corrigir --saida saida.pdf [--sem-contas] [--destacar]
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


def _desinstalar_interativo() -> int:
    import tkinter as tk
    from tkinter import messagebox

    import instalador
    r = tk.Tk()
    r.withdraw()
    if messagebox.askyesno(TITULO, "Desinstalar o GoDocs deste computador?\n"
                                   "(Histórico e modelos de fornecedor são mantidos.)"):
        instalador.desinstalar()
        messagebox.showinfo(TITULO, "Desinstalado.")
    r.destroy()
    return 0


if __name__ == "__main__":
    if {"--desinstalar", "--agendado", "--funcao", "--saida"} & set(sys.argv):
        try:   # sem janela principal: a tela de abertura sai logo
            if os.environ.get("_PYI_SPLASH_IPC"):
                import pyi_splash  # type: ignore
                pyi_splash.close()
        except Exception:  # noqa: BLE001 — sem tela de abertura (código-fonte ou versão em pasta)
            pass
    if "--desinstalar" in sys.argv:
        sys.exit(_desinstalar_interativo())
    if "--agendado" in sys.argv or "--funcao" in sys.argv:
        import agendamentos
        try:
            if "--agendado" in sys.argv:
                agendamentos.executar(sys.argv[sys.argv.index("--agendado") + 1])
                sys.exit(0)
            sys.exit(agendamentos.linha_de_comando(sys.argv[1:]))
        except Exception as ex:  # noqa: BLE001
            if sys.stderr:
                print(f"ERRO: {ex}", file=sys.stderr)
            sys.exit(1)
    if "--saida" in sys.argv:
        try:  # em linha de comando, erro vai para a saída (sem janela que trava scripts)
            sys.exit(modo_linha_de_comando(sys.argv[1:]))
        except Exception as ex:  # noqa: BLE001
            if sys.stderr:
                print(f"ERRO: {ex}", file=sys.stderr)
            sys.exit(1)
    try:  # texto nítido em telas com escala (125%, 150%…)
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    import atualizacao
    if getattr(sys, "frozen", False):
        restaurado = atualizacao.conferir_inicio()
        if restaurado:
            os.startfile(restaurado)
            sys.exit(0)
    atualizacao.limpar_antigo()
    App().mainloop()
