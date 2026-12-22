"""Ajuda de cada função: resumo, passo a passo, dicas e explicação de CADA parte da tela.

As partes são descobertas lendo a própria tela (campos, opções, botões, tabelas), então nenhuma fica de fora;
quando existe um texto específico (ajuda_textos), ele é usado; senão, uma explicação pelo tipo do controle.
Clicar numa parte destaca o controle na janela principal.
"""
from __future__ import annotations

import tkinter as tk
import unicodedata
from tkinter import ttk

_TEXTOS: dict[str, dict] = {}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.replace("…", "").replace(":", "").replace("&", "").split())


def registrar(texto: str) -> None:
    """Formato:
    @chave
    P: para que serve (pode repetir em várias linhas P:)
    1. passo
    D: dica
    - Nome da parte: explicação
    """
    atual = None
    for linha in texto.strip().splitlines():
        s = linha.strip()
        if not s:
            continue
        if s.startswith("@"):
            atual = _TEXTOS.setdefault(s[1:].strip(), {"para_que": [], "passos": [], "dicas": [], "partes": {}})
        elif atual is None:
            continue
        elif s.startswith("P:"):
            atual["para_que"].append(s[2:].strip())
        elif s.startswith("D:"):
            atual["dicas"].append(s[2:].strip())
        elif s[:1].isdigit() and "." in s[:3]:
            atual["passos"].append(s.split(".", 1)[1].strip())
        elif s.startswith("- ") and ":" in s:
            nome, exp = s[2:].split(":", 1)
            atual["partes"][_norm(nome)] = exp.strip()
        elif atual["para_que"]:
            atual["para_que"][-1] += " " + s


def textos(chave: str) -> dict:
    _carregar()
    return _TEXTOS.get(chave, {"para_que": [], "passos": [], "dicas": [], "partes": {}})


_carregado = False


def _carregar() -> None:
    global _carregado
    if not _carregado:
        _carregado = True
        import importlib

        import ajuda_textos  # noqa: F401 — registra os textos ao importar
        import recursos
        for mod in sorted({alvo.split(":")[0] for alvo in recursos.PAGINAS.values()}):
            try:   # cada módulo novo traz o seu texto de ajuda em AJUDA
                texto = getattr(importlib.import_module(mod), "AJUDA", "")
            except Exception:  # noqa: BLE001
                continue
            if texto:
                registrar(texto)


# ------------------------------------------------------------------ explicações genéricas de controles comuns
GENERICAS = {
    "divergencia": "Anota um problema encontrado nesta conferência em «Divergências», já preenchido, para acompanhar até resolver "
                   "(responsável, prazo, contestação ao fornecedor e valor recuperado).",
    "☑ lista": "Abre a lista de verificação do tipo de documento: marque o que foi conferido; o resultado vai para o histórico.",
    "por na fila": "Coloca esta conferência na «Fila de processamento» para rodar depois, uma de cada vez, sem você esperar.",
    "procurar": "Abre a janela do Windows para você escolher o arquivo (ou pasta) no computador.",
    "adicionar": "Acrescenta arquivos à lista. Pode escolher vários de uma vez segurando Ctrl.",
    "remover": "Tira da lista o item selecionado (o arquivo no computador não é apagado).",
    "subir": "Move o item selecionado uma posição para cima — a ordem da lista é a ordem usada no resultado.",
    "descer": "Move o item selecionado uma posição para baixo.",
    "ordenar a-z": "Coloca a lista em ordem alfabética pelo nome do arquivo.",
    "limpar": "Esvazia a lista para começar de novo.",
    "formato": "Escolhe o tipo do arquivo que será gerado (PDF, Word ou Excel).",
    "salvar": "Grava o resultado num arquivo; o app pergunta onde salvar.",
    "senha": "Senha usada pela função. Ela não é guardada pelo app.",
    "paginas": "Quais páginas usar. Exemplos: 1-3 (da 1 à 3), 1,4,7 (só essas), 2- (da 2 até o fim). Vazio = todas.",
    "atualizar": "Recarrega as informações mostradas na tela.",
    "exportar": "Gera um arquivo (geralmente Excel) com o que está na tela.",
    "abrir": "Abre o arquivo ou a pasta no programa padrão do Windows.",
    "inicio": "Volta para a tela com todas as funções.",
    "area de trabalho": "Volta para a sua área de trabalho (ícones, notas e tarefas).",
}

_TIPO = {
    "TCheckbutton": "Opção liga/desliga: marque para ativar «{t}».",
    "Checkbutton": "Opção liga/desliga: marque para ativar «{t}».",
    "TRadiobutton": "Alternativa de um grupo (só uma fica marcada): «{t}».",
    "Radiobutton": "Alternativa de um grupo (só uma fica marcada): «{t}».",
    "TButton": "Botão: clique para «{t}».",
    "Button": "Botão: clique para «{t}».",
    "TEntry": "Campo para digitar «{t}».",
    "Entry": "Campo para digitar «{t}».",
    "TCombobox": "Lista de escolha: clique na seta e escolha «{t}» (em algumas, também dá para digitar).",
    "TSpinbox": "Número «{t}»: digite ou use as setinhas para aumentar e diminuir.",
    "Spinbox": "Número «{t}»: digite ou use as setinhas para aumentar e diminuir.",
    "Treeview": "Tabela de resultados. Colunas: {t}. Clique no cabeçalho para ver melhor; role para ver tudo.",
    "Listbox": "Lista de itens. Clique para selecionar; use os botões ao lado para mudar a lista.",
    "Text": "Área de texto: mostra ou recebe um texto mais longo.",
    "TLabelframe": "Grupo «{t}»: reúne opções relacionadas.",
    "Labelframe": "Grupo «{t}»: reúne opções relacionadas.",
    "TScale": "Controle deslizante: arraste para ajustar «{t}».",
}

_ENTRADAS = ("TEntry", "Entry", "TCombobox", "TSpinbox", "Spinbox")


def _texto(w) -> str:
    try:
        return str(w.cget("text")).strip()
    except tk.TclError:
        return ""


def partes_da_tela(pagina, chave: str) -> list[tuple[str, str, list]]:
    """[(nome, explicação, [widgets para destacar])] na ordem em que aparecem."""
    especificas = textos(chave)["partes"]
    out: list[tuple[str, str, list]] = []
    vistos: set[str] = set()

    def explicar(nome: str, classe: str, extra: str = "") -> str:
        n = _norm(nome)
        for k, v in especificas.items():
            if n == k or (k and n.startswith(k)):
                return v
        for k, v in GENERICAS.items():
            if n == k or n.startswith(k):
                return v
        modelo = _TIPO.get(classe, "Parte da tela: «{t}».")
        return modelo.format(t=extra or nome)

    def add(nome, classe, ws, extra=""):
        chave_vista = f"{_norm(nome)}|{classe}"
        if not nome or chave_vista in vistos or len(out) >= 80:
            return
        exp = explicar(nome, classe, extra)
        if len(nome.strip()) <= 2 and classe in ("TButton", "Button") and exp == _TIPO[classe].format(t=nome):
            return       # teclas como "7", "(" não precisam de explicação própria
        vistos.add(chave_vista)
        out.append((nome, exp, ws))

    def andar(w, primeiro_rotulo=[True]):  # noqa: B006 — marca a descrição do topo (não é "parte")
        filhos = w.winfo_children()
        for i, f in enumerate(filhos):
            c = f.winfo_class()
            t = _texto(f) if c not in ("TEntry", "Entry", "Text", "Canvas", "Treeview") else ""
            if c in ("TLabel", "Label"):
                if t.endswith(":") and len(t) < 60:
                    par = next((g for g in filhos[i + 1:i + 3] if g.winfo_class() in _ENTRADAS), None)
                    add(t.rstrip(":"), par.winfo_class() if par else "TEntry", [f] + ([par] if par else []))
            elif c in ("TCheckbutton", "Checkbutton", "TRadiobutton", "Radiobutton", "TButton", "Button"):
                if t and t not in ("×", "x", "▲", "▼") or c in ("TRadiobutton", "Radiobutton"):
                    add(t, c, [f])
            elif c in ("TLabelframe", "Labelframe"):
                add(t, c, [f])
            elif c == "Treeview":
                try:
                    cols = [f.heading(col, "text") for col in f["columns"]]
                    cols = [x for x in cols if x]
                except tk.TclError:
                    cols = []
                add("Tabela" + (f" ({cols[0]}…)" if cols else ""), c, [f], ", ".join(cols[:10]))
            elif c in ("Listbox", "TScale", "Text"):
                add({"Listbox": "Lista", "TScale": "Ajuste", "Text": "Área de texto"}[c], c, [f])
            andar(f)

    try:
        andar(pagina)
    except tk.TclError:
        pass
    return out


# ------------------------------------------------------------------ destaque na tela
def destacar(widgets: list, raiz, vezes: int = 6) -> None:
    ws = [w for w in widgets if w and w.winfo_exists() and w.winfo_ismapped()]
    if not ws:
        return
    x0 = min(w.winfo_rootx() for w in ws) - raiz.winfo_rootx() - 4
    y0 = min(w.winfo_rooty() for w in ws) - raiz.winfo_rooty() - 4
    x1 = max(w.winfo_rootx() + w.winfo_width() for w in ws) - raiz.winfo_rootx() + 4
    y1 = max(w.winfo_rooty() + w.winfo_height() for w in ws) - raiz.winfo_rooty() + 4
    barras = [tk.Frame(raiz, bg="#f43f5e") for _ in range(4)]
    geo = [(x0, y0, x1 - x0, 3), (x0, y1 - 3, x1 - x0, 3), (x0, y0, 3, y1 - y0), (x1 - 3, y0, 3, y1 - y0)]

    def piscar(n):
        for b, (x, y, w, h) in zip(barras, geo):
            if n % 2 == 0:
                b.place(x=x, y=y, width=w, height=h)
                b.lift()
            else:
                b.place_forget()
        if n < vezes:
            raiz.after(280, piscar, n + 1)
        else:
            for b in barras:
                b.destroy()
    piscar(0)


# ------------------------------------------------------------------ janela de ajuda
def abrir(raiz, chave: str, titulo: str, resumo: str, pagina=None) -> tk.Toplevel:
    tx = textos(chave)
    j = tk.Toplevel(raiz)
    j.title(f"Como usar: {titulo}")
    j.geometry("780x680")
    j.transient(raiz)
    j.configure(bg="#ffffff")
    topo = tk.Frame(j, bg="#4c1d95", padx=18, pady=12)
    topo.pack(fill="x")
    tk.Label(topo, text=f"?  {titulo}", bg="#4c1d95", fg="white", font=("Segoe UI", 15, "bold")).pack(anchor="w")
    if resumo:
        tk.Label(topo, text=resumo, bg="#4c1d95", fg="#ddd6fe", font=("Segoe UI", 10), wraplength=720,
                 justify="left").pack(anchor="w", pady=(2, 0))

    nb = ttk.Notebook(j)
    nb.pack(fill="both", expand=True, padx=10, pady=10)

    # aba 1: guia
    f1 = ttk.Frame(nb)
    nb.add(f1, text="  Guia rápido  ")
    txt = tk.Text(f1, wrap="word", relief="flat", padx=14, pady=10, font=("Segoe UI", 10), bg="#ffffff",
                  spacing1=2, spacing3=4)
    sb = ttk.Scrollbar(f1, command=txt.yview)
    txt.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    txt.pack(fill="both", expand=True)
    txt.tag_configure("h", font=("Segoe UI", 12, "bold"), foreground="#4c1d95", spacing1=10)
    txt.tag_configure("n", lmargin1=10, lmargin2=30)
    txt.tag_configure("dica", lmargin1=10, lmargin2=26, foreground="#065f46")
    txt.insert("end", "Para que serve\n", "h")
    txt.insert("end", ("\n".join(tx["para_que"]) or resumo or "Veja as partes da tela na outra aba.") + "\n")
    if tx["passos"]:
        txt.insert("end", "Passo a passo\n", "h")
        for i, p in enumerate(tx["passos"], 1):
            txt.insert("end", f"{i}.  {p}\n", "n")
    if tx["dicas"]:
        txt.insert("end", "Dicas\n", "h")
        for d in tx["dicas"]:
            txt.insert("end", f"✓  {d}\n", "dica")
    txt.insert("end", "\nNa aba «Cada parte da tela» está a explicação de todos os campos, opções e botões. "
                      "Clique numa parte para ela piscar na janela.\n")
    txt.configure(state="disabled")

    # aba 2: cada parte
    f2 = ttk.Frame(nb)
    nb.add(f2, text="  Cada parte da tela  ")
    partes = partes_da_tela(pagina, chave) if pagina is not None else []
    ttk.Label(f2, text="Clique numa parte para ver onde ela fica (ela pisca em vermelho na janela).",
              foreground="#555", padding=(4, 6)).pack(fill="x")
    tv = ttk.Treeview(f2, columns=("parte", "exp"), show="headings")
    tv.heading("parte", text="Parte")
    tv.heading("exp", text="O que é / como usar")
    tv.column("parte", width=210, stretch=False)
    tv.column("exp", width=520)
    sb2 = ttk.Scrollbar(f2, command=tv.yview)
    tv.configure(yscrollcommand=sb2.set)
    sb2.pack(side="right", fill="y")
    tv.pack(fill="both", expand=True)
    detalhe = tk.Label(j, text="", bg="#f5f3ff", fg="#1f2937", wraplength=740, justify="left", anchor="w",
                       font=("Segoe UI", 10), padx=12, pady=8)
    detalhe.pack(fill="x", padx=10, pady=(0, 10))
    mapa = {}
    for nome, exp, ws in partes:
        iid = tv.insert("", "end", values=(nome, exp))
        mapa[iid] = (nome, exp, ws)
    if not partes:
        tv.insert("", "end", values=("—", "Esta tela não tem campos para explicar."))

    def escolher(_=None):
        sel = tv.selection()
        if sel and sel[0] in mapa:
            nome, exp, ws = mapa[sel[0]]
            detalhe.configure(text=f"{nome}: {exp}")
            destacar(ws, raiz)
    tv.bind("<<TreeviewSelect>>", escolher)
    j.partes = partes          # usado nos testes
    j.arvore = tv
    j.bind("<Escape>", lambda e: j.destroy())
    return j
