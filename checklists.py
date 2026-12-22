"""Listas de verificação por tipo de documento (nota, boleto, contrato…): o que sempre conferir antes de aprovar.

A empresa edita as listas; ao conferir, cada item é marcado e o resultado vai para o histórico (quem, quando, o que faltou).
"""
from __future__ import annotations

import guardados
from ferramenta_simples import ErroFuncao

ARQ = "listas_verificacao"
PADRAO = {
    "Nota fiscal": ["CNPJ do emitente é o do fornecedor cadastrado", "CNPJ do destinatário é o da nossa empresa",
                    "Quantidades batem com o pedido", "Preços unitários batem com o pedido ou a tabela",
                    "Impostos destacados conferem (ICMS, IPI, retenções)", "Vencimento e forma de pagamento conferem",
                    "Mercadoria foi recebida (canhoto/recebimento)"],
    "Boleto": ["Beneficiário é o fornecedor da nota", "Valor igual ao da nota (ou da parcela)", "Vencimento confere",
               "Linha digitável confere com o código de barras", "Não foi pago antes (nota/boleto duplicado)"],
    "Contrato": ["Partes e CNPJs corretos", "Objeto e valores conferem com a proposta", "Prazo de vigência e reajuste",
                 "Multas e rescisão aceitáveis", "Assinaturas e testemunhas", "Comparado com a versão anterior (sem mudanças escondidas)"],
    "Pedido de compra": ["Aprovado por quem pode aprovar", "Centro de custo informado", "Pelo menos 3 orçamentos (se exigido)",
                         "Prazo de entrega combinado", "Condição de pagamento combinada"],
    "Comprovante de pagamento": ["Favorecido é o fornecedor certo", "Valor igual ao boleto/nota", "Data dentro do vencimento",
                                 "Conta/Pix do fornecedor é a cadastrada"],
}


def listas() -> dict[str, list[str]]:
    d = guardados.ler(ARQ, {})
    return d if d else {k: list(v) for k, v in PADRAO.items()}


def tipos() -> list[str]:
    return list(listas())


def salvar(tipo: str, itens: list[str], antigo: str = "") -> None:
    tipo = (tipo or "").strip()
    itens = [i.strip() for i in itens if i and i.strip()]
    if not tipo:
        raise ErroFuncao("Dê um nome ao tipo de documento.")
    if not itens:
        raise ErroFuncao("Escreva pelo menos um item para conferir.")

    def f(d):
        if not d:
            d.update({k: list(v) for k, v in PADRAO.items()})
        if antigo and antigo != tipo:
            d.pop(antigo, None)
        d[tipo] = itens
    guardados.mudar(ARQ, f, {})


def apagar(tipo: str) -> None:
    def f(d):
        if not d:
            d.update({k: list(v) for k, v in PADRAO.items()})
        d.pop(tipo, None)
        if not d:
            raise ErroFuncao("Precisa sobrar pelo menos uma lista.")
    guardados.mudar(ARQ, f, {})


def sugerir_tipo(arquivo: str) -> str:
    """Tenta adivinhar pelo conteúdo (usa o classificador de documentos se houver)."""
    try:
        import classificar
        t = classificar.tipo(arquivo)
        return t if t in listas() else ""
    except Exception:  # noqa: BLE001
        return ""


def registrar(tipo: str, arquivo: str, marcados: dict[str, bool], obs: str = "") -> dict:
    import historico
    faltam = [i for i, ok in marcados.items() if not ok]
    res = f"Lista «{tipo}»: {len(marcados) - len(faltam)} de {len(marcados)} itens conferidos"
    historico.registrar("Lista de verificação", [arquivo] if arquivo else [], res, [], len(faltam),
                        {"tipo": tipo, "itens": marcados, "obs": obs})
    return {"resumo": res, "faltam": faltam}


# ------------------------------------------------------------------ telas
def dialogo(pai, arquivo: str = "", tipo: str = ""):
    """Janela «Conferir com a lista»: marca item por item e grava no histórico."""
    import os
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    j = tk.Toplevel(pai)
    j.title("Lista de verificação")
    j.transient(pai.winfo_toplevel())
    j.resizable(False, False)
    f = ttk.Frame(j, padding=14)
    f.pack(fill="both")
    v_arq, v_tipo = tk.StringVar(value=arquivo), tk.StringVar(value=tipo or sugerir_tipo(arquivo) or tipos()[0])
    l = ttk.Frame(f)
    l.pack(fill="x")
    ttk.Label(l, text="Documento:").pack(side="left")
    ttk.Entry(l, textvariable=v_arq, width=48).pack(side="left", padx=4)
    ttk.Button(l, text="Procurar…", command=lambda: v_arq.set(filedialog.askopenfilename(parent=j) or v_arq.get())).pack(side="left")
    l2 = ttk.Frame(f)
    l2.pack(fill="x", pady=(8, 4))
    ttk.Label(l2, text="Tipo:").pack(side="left")
    cb = ttk.Combobox(l2, textvariable=v_tipo, values=tipos(), state="readonly", width=30)
    cb.pack(side="left", padx=4)
    caixa = ttk.LabelFrame(f, text="Confira e marque", padding=8)
    caixa.pack(fill="x", pady=(4, 0))
    vs: dict[str, tk.BooleanVar] = {}
    cont = ttk.Label(f, foreground="#475569")

    def contar(*_):
        n = sum(v.get() for v in vs.values())
        cont.config(text=f"{n} de {len(vs)} conferidos" + ("  ✔" if n == len(vs) else ""))

    def montar(*_):
        for w in caixa.winfo_children():
            w.destroy()
        vs.clear()
        for it in listas().get(v_tipo.get(), []):
            vs[it] = tk.BooleanVar(value=False)
            ttk.Checkbutton(caixa, text=it, variable=vs[it], command=contar).pack(anchor="w", pady=1)
        contar()
    cb.bind("<<ComboboxSelected>>", montar)
    cont.pack(anchor="w", pady=(6, 0))
    ttk.Label(f, text="Observação:").pack(anchor="w", pady=(8, 0))
    obs = tk.Text(f, height=3, width=60, font=("Segoe UI", 9), relief="solid", bd=1)
    obs.pack(fill="x")

    def ok():
        marc = {k: v.get() for k, v in vs.items()}
        r = registrar(v_tipo.get(), v_arq.get(), marc, obs.get("1.0", "end").strip())
        j.resultado = r
        j.destroy()
        txt = r["resumo"] + (".\n\nFicou faltando:\n" + "\n".join("• " + i for i in r["faltam"]) if r["faltam"] else ". Tudo certo!")
        messagebox.showinfo("GoDocs", txt + "\n\nRegistrado no histórico.", parent=pai)
        if r["faltam"] and messagebox.askyesno("GoDocs", "Registrar uma divergência para acompanhar o que faltou?", parent=pai):
            import divergencias
            divergencias.registrar_na_tela(pai, divergencias.ficha_de(
                f"Lista de verificação ({v_tipo.get()})", v_arq.get(),
                f"{os.path.basename(v_arq.get()) or 'Documento'}: faltou conferir " + "; ".join(r["faltam"])))
    b = ttk.Frame(f)
    b.pack(fill="x", pady=(10, 0))
    ttk.Button(b, text="Registrar conferência", style="Grande.TButton", command=ok).pack(side="right")
    ttk.Button(b, text="Cancelar", command=j.destroy).pack(side="right", padx=6)
    ttk.Button(b, text="Marcar todos", command=lambda: ([v.set(True) for v in vs.values()], contar())).pack(side="left")
    montar()
    j.vs, j.v_tipo, j.v_arq, j.ok, j.montar = vs, v_tipo, v_arq, ok, montar
    pai.janela_lista = j
    return j


def tela(pai, status):
    import tkinter as tk
    from tkinter import messagebox, ttk
    pg = ttk.Frame(pai, padding=14)
    tk.Label(pg, text="Listas de verificação", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    tk.Label(pg, text="O que sempre conferir em cada tipo de documento. Edite as listas da empresa e use «Conferir um documento…» "
             "(também nas telas de conferência).", fg="#475569", anchor="w", wraplength=1000, justify="left").pack(fill="x", pady=(0, 8))
    corpo = ttk.Frame(pg)
    corpo.pack(fill="both", expand=True)
    lb = tk.Listbox(corpo, width=32, font=("Segoe UI", 10), activestyle="none", exportselection=False)
    lb.pack(side="left", fill="y")
    dir_ = ttk.Frame(corpo, padding=(12, 0))
    dir_.pack(side="left", fill="both", expand=True)
    v_nome = tk.StringVar()
    l = ttk.Frame(dir_)
    l.pack(fill="x")
    ttk.Label(l, text="Tipo de documento:").pack(side="left")
    ttk.Entry(l, textvariable=v_nome, width=36).pack(side="left", padx=6)
    ttk.Label(dir_, text="Itens (um por linha):").pack(anchor="w", pady=(8, 2))
    txt = tk.Text(dir_, height=14, font=("Segoe UI", 10), wrap="word", relief="solid", bd=1)
    txt.pack(fill="both", expand=True)
    atual = {"tipo": ""}

    def recarregar(sel=""):
        lb.delete(0, "end")
        for t in tipos():
            lb.insert("end", t)
        ts = tipos()
        i = ts.index(sel) if sel in ts else 0
        lb.selection_set(i)
        mostrar()

    def mostrar(_=None):
        s = lb.curselection()
        if not s:
            return
        t = lb.get(s[0])
        atual["tipo"] = t
        v_nome.set(t)
        txt.delete("1.0", "end")
        txt.insert("1.0", "\n".join(listas()[t]))
    lb.bind("<<ListboxSelect>>", mostrar)

    def salvar_():
        try:
            salvar(v_nome.get(), txt.get("1.0", "end").splitlines(), atual["tipo"])
        except ErroFuncao as e:
            messagebox.showwarning("GoDocs", str(e), parent=pg)
            return
        status.set(f"Lista «{v_nome.get().strip()}» salva.")
        recarregar(v_nome.get().strip())

    def nova():
        atual["tipo"] = ""
        lb.selection_clear(0, "end")
        v_nome.set("")
        txt.delete("1.0", "end")

    def apagar_():
        if atual["tipo"] and messagebox.askyesno("GoDocs", f"Apagar a lista «{atual['tipo']}»?", parent=pg):
            try:
                apagar(atual["tipo"])
            except ErroFuncao as e:
                messagebox.showwarning("GoDocs", str(e), parent=pg)
                return
            recarregar()
    b = ttk.Frame(pg)
    b.pack(fill="x", pady=(8, 0))
    ttk.Button(b, text="Conferir um documento…", style="Grande.TButton", command=lambda: dialogo(pg, tipo=atual["tipo"])).pack(side="left")
    ttk.Button(b, text="Salvar lista", command=salvar_).pack(side="left", padx=6)
    ttk.Button(b, text="Nova lista", command=nova).pack(side="left")
    ttk.Button(b, text="Apagar lista", command=apagar_).pack(side="left", padx=6)
    pg.v_nome, pg.txt, pg.salvar, pg.nova, pg.apagar, pg.lb = v_nome, txt, salvar_, nova, apagar_, lb
    recarregar()
    return pg


AJUDA = """
@listas_verificacao
P: Lista do que sempre conferir em cada tipo de documento (nota, boleto, contrato, pedido, comprovante). Ninguém esquece um passo, e fica registrado quem conferiu.
1. Escolha um tipo à esquerda e ajuste os itens (um por linha). Clique em «Salvar lista».
2. Para conferir, clique em «Conferir um documento…», escolha o arquivo, marque os itens e clique em «Registrar conferência».
D: O resultado vai para o histórico, com o que ficou faltando. Se faltou algo, o app oferece registrar uma divergência.
D: As listas ficam na pasta de dados: com a pasta da equipe, todos usam as mesmas.
D: Nas telas de conferência e em «Revisar diferenças» também há o botão «Lista de verificação…».
- Tipo de documento: Nome da lista (ex.: Nota fiscal de serviço).
- Itens: O que conferir, um por linha.
- Conferir um documento…: Abre a lista para marcar item por item.
- Nova lista: Começa uma lista para outro tipo de documento.
- Apagar lista: Remove a lista escolhida.
"""
