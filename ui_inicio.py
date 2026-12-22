"""Tela inicial: cartões de todas as funções, agrupados por categoria. Clicar abre a tela da função."""
from __future__ import annotations

import tkinter as tk
import unicodedata
from tkinter import ttk

# (categoria, cor, [(chave, título, descrição, símbolo)])
CATALOGO = [
    ("Meu espaço e escritório", "#6d28d9", [
        ("meu_espaco", "Meu espaço", "Personalize a área de trabalho, favoritos, tarefas, notas e avisos.", "★"),
    ]),
    ("Comparar e conferir", "#2563eb", [
        ("comparar", "Comparar documentos", "Diferenças palavra a palavra entre duas versões e documento corrigido.", "⇄"),
        ("pedidos", "Conferir pedidos e notas", "Códigos, quantidades e valores: pedido × nota, planilha × PDF.", "☑"),
        ("alocacao", "Organizar alocação", "Reorganiza pessoas por tópico/setor seguindo um modelo.", "☷"),
        ("lote", "Conferência em lote", "Pasta de pedidos × pasta de notas: pares automáticos e Excel consolidado.", "▦"),
        ("visual", "Comparação visual", "Pixel a pixel: carimbos, assinaturas, imagens e logotipos alterados.", "◐"),
        ("contratos", "Comparar contratos", "Mudanças por risco: valor, multa, prazo, reajuste, foro…", "§"),
    ]),
    ("Fiscal e financeiro", "#b45309", [
        ("impostos", "Conferir impostos da NF-e", "ICMS, IPI, PIS, COFINS, totais, chave e alíquota por NCM.", "%"),
        ("fiscais_excel", "NF-e, CT-e e NFS-e no Excel", "Vários XMLs fiscais numa planilha, com as contas conferidas.", "⊞"),
        ("sped", "SPED × XMLs", "Notas escrituradas sem XML, XML não escriturado e valores diferentes.", "⇆"),
        ("boletos", "Conferir boletos", "Linha digitável, valor, vencimento e soma × total da nota.", "▥"),
        ("conciliacao", "Conciliação bancária", "Extrato (OFX/Excel/PDF) × notas, boletos e contas a pagar.", "⚖"),
    ]),
    ("Dados e conferência", "#0891b2", [
        ("painel", "Economia e fornecedores", "Quanto foi evitado pagar a mais e quais fornecedores mais erram.", "▲"),
        ("nfe", "NF-e (XML) para Excel", "Itens e dados da nota fiscal eletrônica numa planilha.", "N"),
        ("receita", "Consultar CNPJ na Receita", "Situação cadastral, razão social e atividade (internet).", "⌂"),
        ("lgpd", "Mapa LGPD", "Onde estão CPF, RG, e-mail, telefone e dados de saúde na pasta.", "⚿"),
        ("cpf", "Validar CPF e CNPJ", "Acha todos os CPF/CNPJ e marca os inválidos (CNPJ com letras também).", "✓"),
        ("somas", "Conferir contas", "Quantidade × preço, soma dos itens e contas escritas no texto.", "∑"),
        ("busca", "Buscar em vários arquivos", "Palavra, CPF, valor… em toda a pasta, até escaneados.", "⌕"),
        ("juntar_tabelas", "Juntar tabelas no Excel", "Itens de vários PDFs/planilhas numa única planilha.", "⊟"),
        ("renomear", "Renomear pelo conteúdo", "Nomes como “Nota fiscal 123 - Empresa - data”.", "✎"),
        ("modelos", "Modelos de fornecedor", "Ensine as colunas de cada fornecedor uma única vez.", "⚙"),
        ("historico", "Histórico", "Tudo o que foi conferido, com resultado e arquivos gerados.", "⏲"),
    ]),
    ("Automação", "#4b5563", [
        ("pasta_auto", "Pasta automática", "Processa sozinho cada arquivo que chega numa pasta.", "⟳"),
        ("menu_contexto", "Menu do botão direito", "Ferramentas direto no clique direito do Windows.", "☰"),
        ("equipe", "Trabalhar em equipe", "Histórico e modelos numa pasta de rede compartilhada.", "⚇"),
        ("instalar", "Instalar no computador", "Atalhos no Menu Iniciar e desinstalador, sem administrador.", "⬇"),
    ]),
    ("Organizar PDF", "#ea580c", [
        ("juntar", "Juntar PDF", "Una vários PDFs e imagens num único arquivo.", "⊕"),
        ("dividir", "Dividir PDF", "Separe por intervalos, a cada N páginas ou página a página.", "✂"),
        ("remover", "Remover páginas", "Exclua as páginas que não quer.", "✕"),
        ("extrair", "Extrair páginas", "Crie um PDF só com as páginas escolhidas.", "⇱"),
        ("organizar", "Organizar páginas", "Reordene, gire, exclua e insira páginas vendo as miniaturas.", "⊞"),
        ("girar", "Girar PDF", "Gire todas ou algumas páginas.", "↻"),
    ]),
    ("Otimizar", "#16a34a", [
        ("comprimir", "Comprimir PDF", "Diminua o tamanho do arquivo.", "⇲"),
        ("reparar", "Reparar PDF", "Recupere PDFs danificados.", "✚"),
        ("ocr", "OCR (PDF pesquisável)", "Reconheça o texto de PDFs escaneados, em português.", "⌕"),
    ]),
    ("Converter para PDF", "#ca8a04", [
        ("jpg_pdf", "Imagem para PDF", "JPG, PNG e outras imagens em PDF.", "▣"),
        ("digitalizar", "Digitalizar para PDF", "Fotos de documentos viram PDF limpo e pesquisável.", "⎙"),
        ("word_pdf", "Word para PDF", "Documentos .docx/.doc em PDF.", "W"),
        ("excel_pdf", "Excel para PDF", "Planilhas .xlsx/.xls em PDF.", "X"),
        ("ppt_pdf", "PowerPoint para PDF", "Apresentações .pptx/.ppt em PDF.", "P"),
        ("html_pdf", "HTML para PDF", "Páginas da internet ou arquivos .html em PDF.", "⟨⟩"),
    ]),
    ("Converter de PDF", "#7c3aed", [
        ("pdf_jpg", "PDF para imagem", "Páginas em JPG/PNG ou extração das imagens.", "▣"),
        ("pdf_word", "PDF para Word", "Documento editável, com OCR se for escaneado.", "W"),
        ("pdf_excel", "PDF para Excel", "Tabelas do PDF em planilha, com números.", "X"),
        ("pdf_ppt", "PDF para PowerPoint", "Cada página vira um slide.", "P"),
        ("pdf_pdfa", "PDF para PDF/A", "Formato de arquivamento de longo prazo.", "A"),
    ]),
    ("Editar", "#db2777", [
        ("editar", "Editar PDF", "Adicione texto, imagens, realces; cubra partes.", "✎"),
        ("numeros", "Números de página", "Numere as páginas na posição que quiser.", "#"),
        ("marca", "Marca d'água", "Texto ou imagem por cima ou por trás.", "≋"),
        ("recortar", "Recortar PDF", "Corte margens ou uma área das páginas.", "⛶"),
    ]),
    ("Segurança", "#0f766e", [
        ("proteger", "Proteger PDF", "Senha e permissões (AES-256).", "⚿"),
        ("desbloquear", "Desbloquear PDF", "Remova senha e restrições.", "⚷"),
        ("assinar", "Assinar PDF", "Desenhe, digite ou use a imagem da sua assinatura.", "✍"),
        ("assinar_digital", "Assinatura digital", "Certificado ICP-Brasil A3 (token) ou A1, padrão PAdES.", "✒"),
        ("verificar_assinaturas", "Verificar assinaturas", "Quem assinou e se o PDF foi alterado depois.", "✔"),
        ("ocultar", "Ocultar informações", "Apague de verdade CPF, e-mails e outros dados.", "▬"),
    ]),
]

TITULOS = {c: t for _, _, itens in CATALOGO for c, t, _, _ in itens}
CORES = {c: cor for _, cor, itens in CATALOGO for c, *_ in itens}
DESCRICOES = {c: d for _, _, itens in CATALOGO for c, _, d, _ in itens}
SIMBOLOS = {c: s for _, _, itens in CATALOGO for c, _, _, s in itens}
CATEGORIA = {c: cat for cat, _, itens in CATALOGO for c, *_ in itens}
TITULOS.update({"inicio": "Todas as funções", "area_trabalho": "Área de trabalho"})
DESCRICOES.update({"inicio": "Todas as funções do app, por categoria.",
                   "area_trabalho": "Seus ícones, notas e tarefas."})
SIMBOLOS.update({"inicio": "⊞", "area_trabalho": "⌂"})
CORES.update({"inicio": "#334155", "area_trabalho": "#6d28d9"})


def adicionar_categoria(nome: str, cor: str, itens: list, antes_de: str | None = None) -> None:
    """Usado pelos módulos novos para entrar no catálogo (tela inicial, menu Iniciar e busca)."""
    pos = next((i for i, c in enumerate(CATALOGO) if c[0] == antes_de), len(CATALOGO))
    existente = next((c for c in CATALOGO if c[0] == nome), None)
    if existente:
        chaves = {i[0] for i in existente[2]}
        existente[2].extend(i for i in itens if i[0] not in chaves)
    else:
        CATALOGO.insert(pos, (nome, cor, list(itens)))
    for c, t, d, s in itens:
        TITULOS[c], CORES[c], DESCRICOES[c], SIMBOLOS[c] = t, cor, d, s
        CATEGORIA[c] = nome


def _sem_acento(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(ch) != "Mn")


class Cartao(tk.Frame):
    FUNDO, FUNDO_HOVER = "#ffffff", "#f5f8ff"

    def __init__(self, pai, chave, titulo, desc, simbolo, cor, ao_abrir):
        super().__init__(pai, bg=self.FUNDO, highlightthickness=1, highlightbackground="#dfe3e8",
                         cursor="hand2", padx=12, pady=10)
        self.chave, self.cor, self.ao_abrir = chave, cor, ao_abrir
        self.texto_busca = _sem_acento(f"{titulo} {desc}")
        ic = tk.Canvas(self, width=42, height=42, bg=self.FUNDO, highlightthickness=0)
        ic.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 10))
        _retangulo_arredondado(ic, 1, 1, 41, 41, 9, fill=cor)
        ic.create_text(21, 21, text=simbolo, fill="white",
                       font=("Segoe UI", 15, "bold") if simbolo.isalpha() else ("Segoe UI Symbol", 16, "bold"))
        tk.Label(self, text=titulo, bg=self.FUNDO, fg="#1f2937", font=("Segoe UI", 10, "bold"), anchor="w",
                 justify="left", wraplength=175).grid(row=0, column=1, sticky="w")
        self.desc = tk.Label(self, text=desc, bg=self.FUNDO, fg="#6b7280", font=("Segoe UI", 9), anchor="w",
                             justify="left", wraplength=175)
        self.desc.grid(row=1, column=1, sticky="w")
        self.icone = ic
        for w in (self, ic, *self.winfo_children()):
            w.bind("<Enter>", self._entrar)
            w.bind("<Leave>", self._sair)
            w.bind("<Button-1>", lambda e: self.ao_abrir(self.chave))

    def _cor_fundo(self, c):
        self.configure(bg=c)
        for w in self.winfo_children():
            w.configure(bg=c)

    def _entrar(self, _):
        self.configure(highlightbackground=self.cor, highlightthickness=2)
        self._cor_fundo(self.FUNDO_HOVER)

    def _sair(self, _):
        self.configure(highlightbackground="#dfe3e8", highlightthickness=1)
        self._cor_fundo(self.FUNDO)


def _retangulo_arredondado(cv, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
           x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, **kw)


class TelaInicial(ttk.Frame):
    LARG_CARTAO = 250

    def __init__(self, pai, ao_abrir):
        super().__init__(pai)
        topo = tk.Frame(self, bg="#ffffff", padx=18, pady=12)
        topo.pack(fill="x")
        tk.Label(topo, text="O que você quer fazer?", bg="#ffffff", fg="#111827",
                 font=("Segoe UI", 16, "bold")).pack(side="left")
        self.var_busca = tk.StringVar()
        self.var_busca.trace_add("write", lambda *_: self._organizar())
        busca = ttk.Entry(topo, textvariable=self.var_busca, width=34, font=("Segoe UI", 11))
        busca.pack(side="right")
        tk.Label(topo, text="Buscar:", bg="#ffffff", fg="#6b7280", font=("Segoe UI", 10)).pack(side="right", padx=6)
        self.busca = busca

        quadro = ttk.Frame(self)
        quadro.pack(fill="both", expand=True)
        self.cv = tk.Canvas(quadro, bg="#f3f4f6", highlightthickness=0)
        sb = ttk.Scrollbar(quadro, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.interno = tk.Frame(self.cv, bg="#f3f4f6", padx=16, pady=8)
        self.janela = self.cv.create_window(0, 0, window=self.interno, anchor="nw")
        self.cv.bind("<Configure>", self._redimensionar)
        self.interno.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.bind_all("<MouseWheel>", self._rolar, add="+")

        self.secoes = []
        for nome, cor, itens in CATALOGO:
            cab = tk.Frame(self.interno, bg="#f3f4f6")
            tk.Frame(cab, bg=cor, width=5, height=20).pack(side="left", padx=(0, 8))
            tk.Label(cab, text=nome, bg="#f3f4f6", fg="#111827", font=("Segoe UI", 12, "bold")).pack(side="left")
            grade = tk.Frame(self.interno, bg="#f3f4f6")
            cartoes = [Cartao(grade, c, t, d, s, cor, ao_abrir) for c, t, d, s in itens]
            self.secoes.append((cab, grade, cartoes))
        self.vazio = tk.Label(self.interno, text="Nenhuma função encontrada.", bg="#f3f4f6", fg="#6b7280",
                              font=("Segoe UI", 11))
        self._cols = 0
        self._organizar()

    def _rolar(self, e):
        if self.winfo_ismapped() and str(e.widget).startswith(str(self)):
            self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def _redimensionar(self, e):
        self.cv.itemconfigure(self.janela, width=e.width)
        cols = max((e.width - 40) // self.LARG_CARTAO, 1)
        if cols != self._cols:
            self._cols = cols
            self._organizar()

    def _organizar(self):
        cols = self._cols or 3
        termo = _sem_acento(self.var_busca.get().strip())
        algum = False
        for cab, grade, cartoes in self.secoes:
            cab.pack_forget()
            grade.pack_forget()
            vis = [c for c in cartoes if not termo or termo in c.texto_busca]
            for c in cartoes:
                c.grid_forget()
            if not vis:
                continue
            algum = True
            cab.pack(fill="x", pady=(14, 6))
            grade.pack(fill="x")
            for i in range(cols):
                grade.columnconfigure(i, weight=1, uniform="c")
            for k, c in enumerate(vis):
                c.grid(row=k // cols, column=k % cols, sticky="nsew", padx=5, pady=5)
        if algum:
            self.vazio.pack_forget()
        else:
            self.vazio.pack(pady=30)
        self.cv.yview_moveto(0)
