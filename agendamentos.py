"""Tarefas agendadas (Agendador de Tarefas do Windows) e execução das funções pela linha de comando.

  GoDocs.exe --funcao <chave> campo=valor … --saida resultado.xlsx [--email pessoa@empresa.com]
  GoDocs.exe --agendado <id>
Campos de vários arquivos aceitam uma pasta, um curinga (C:\\notas\\*.xml) ou vários caminhos separados por «|».
"""
from __future__ import annotations

import datetime as dt
import glob
import os
import subprocess
import sys

import ferramenta_simples as F
import guardados
import notificacoes
from ferramenta_simples import ErroFuncao

DIAS = {"segunda": "MON", "terça": "TUE", "quarta": "WED", "quinta": "THU", "sexta": "FRI", "sábado": "SAT", "domingo": "SUN"}
PASTA_WIN = "GoDocs"


def ferr(chave: str) -> F.Ferr:
    import catalogo_extra  # noqa: F401 — registra as telas
    import recursos
    if chave not in recursos.PAGINAS:
        raise ErroFuncao(f"Não existe a função «{chave}».")
    f = getattr(recursos.fabrica(chave), "ferr", None)
    if f is None:
        raise ErroFuncao(f"A função «{chave}» só funciona na tela do app.")
    return f


def funcoes() -> list[str]:
    import catalogo_extra  # noqa: F401
    import recursos
    return [k for k in recursos.PAGINAS if getattr(recursos.fabrica(k), "ferr", None)]


def expandir(v: str, tipos) -> list[str]:
    exts = tuple(e.strip("*").lower() for _, g in (tipos or F.T_TUDO)[:1] for e in g.split())
    out = []
    for p in str(v).split("|"):
        p = p.strip().strip('"')
        if os.path.isdir(p):
            out += [os.path.join(r, n) for r, _, ns in os.walk(p) for n in sorted(ns) if n.lower().endswith(exts) and not n.startswith("~$")]
        elif any(c in p for c in "*?"):
            out += sorted(glob.glob(p, recursive=True))
        elif p:
            if not os.path.isfile(p):
                raise ErroFuncao(f"Arquivo não encontrado: {p}")
            out.append(p)
    return out


def valores(f: F.Ferr, dados: dict) -> dict:
    """Completa com os padrões e converte os textos da linha de comando."""
    sobra = set(dados) - {c.chave for c in f.campos}
    if sobra:
        raise ErroFuncao(f"Campo(s) desconhecido(s): {', '.join(sorted(sobra))}. Use: {', '.join(c.chave for c in f.campos)}.")
    out = {}
    for c in f.campos:
        v = dados.get(c.chave, c.padrao if c.padrao is not None else "")
        if c.tipo == "arquivos":
            v = expandir(v, c.tipos) if isinstance(v, str) else list(v or [])
        elif c.tipo == "marcar":
            v = v if isinstance(v, bool) else str(v).strip().lower() in ("1", "sim", "s", "true", "verdadeiro")
        elif c.tipo == "numero":
            v = F.numero(v or 0, c.rotulo)
        elif c.tipo == "escolha" and c.opcoes and v not in c.opcoes:
            raise ErroFuncao(f"«{v}» não serve para {c.chave}. Opções: {', '.join(c.opcoes)}.")
        if c.tipo in ("arquivo", "pasta") and v and not os.path.exists(v):
            raise ErroFuncao(f"Não encontrei {c.chave}: {v}")
        if c.obrigatorio and not v:
            raise ErroFuncao(f"Falta o campo {c.chave} ({c.rotulo.rstrip(':')})" + (": nenhum arquivo na pasta." if c.tipo == "arquivos" else "."))
        out[c.chave] = v
    return out


def rodar(chave: str, dados: dict, saida: str = "", email: str = "") -> F.Resultado:
    """Executa a função, grava a saída (.xlsx ou .pdf) e, se pedido, envia por e-mail com a conta do Correio."""
    import historico
    from ui_inicio import TITULOS
    f = ferr(chave)
    v = valores(f, dados)
    r = f.func(v)
    tit = TITULOS.get(chave, chave)
    if saida:
        os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
        (F.para_pdf if saida.lower().endswith(".pdf") else F.para_excel)(r, saida, tit)
        r.arquivos = r.arquivos + [saida]
    if f.historico:
        arqs = [a for c in f.campos if c.tipo in ("arquivos", "arquivo") for a in (v[c.chave] if c.tipo == "arquivos" else [v[c.chave]]) if a]
        historico.registrar(f.historico, arqs, r.resumo.splitlines()[0], r.arquivos, r.problemas)
    if email:
        import correio
        anexos = [a for a in r.arquivos if os.path.getsize(a) < 15_000_000][:5]
        correio.enviar_por(None, email, f"{tit} — {dt.date.today():%d/%m/%Y}", r.resumo + "\n\nEnviado pelo GoDocs.", anexos)
    return r


def linha_de_comando(args: list[str]) -> int:
    """--funcao chave campo=valor … [--saida x] [--email y]"""
    k = args.index("--funcao")
    if len(args) <= k + 1 or args[k + 1].startswith("--"):
        print("Funções: " + ", ".join(funcoes()))
        return 2
    chave, resto = args[k + 1], args[:k] + args[k + 2:]
    ops = {}
    for op in ("--saida", "--email"):
        if op in resto:
            i = resto.index(op)
            if i + 1 >= len(resto):
                raise ErroFuncao(f"Falta o valor de {op}.")
            ops[op] = resto[i + 1]
            del resto[i:i + 2]
    if "--ajuda" in resto:
        f = ferr(chave)
        print(f.para)
        for c in f.campos:
            print(f"  {c.chave}= ({c.tipo}{', obrigatório' if c.obrigatorio else ''}) {c.ajuda}"
                  + (f" Padrão: {c.padrao}." if c.padrao not in (None, "") else "") + (f" Opções: {', '.join(c.opcoes)}." if c.opcoes else ""))
        return 0
    ruim = [a for a in resto if "=" not in a]
    if ruim:
        raise ErroFuncao(f"Não entendi «{ruim[0]}». Escreva campo=valor.")
    r = rodar(chave, dict(a.split("=", 1) for a in resto), ops.get("--saida", ""), ops.get("--email", ""))
    print(r.resumo)
    return 1 if r.problemas else 0


# ------------------------------------------------------------------ agendamentos
def listar() -> list[dict]:
    return guardados.ler("agendamentos", local=True)


def comando(ident: str) -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --agendado {ident}'
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{exe}" "{os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")}" --agendado {ident}'


def _schtasks(*a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["schtasks", *a], capture_output=True, text=True, encoding="oem", errors="replace",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def criar(chave: str, dados: dict, pasta: str, quando: str, hora: str, dia: str = "", formato: str = ".xlsx", email: str = "",
          nome: str = "") -> dict:
    """quando: «Todo dia», «Dias úteis», «Toda semana» (dia=segunda…) ou «Todo mês» (dia=1..28)."""
    try:
        h = dt.datetime.strptime(hora.strip(), "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ErroFuncao("Escreva a hora assim: 08:00") from None
    if not os.path.isdir(pasta):
        raise ErroFuncao("Escolha a pasta onde os resultados serão salvos.")
    if email and "@" not in email:
        raise ErroFuncao("O e-mail está incompleto.")
    f = ferr(chave)
    for c in f.campos:
        if c.tipo == "senha" and dados.get(c.chave):
            raise ErroFuncao("Esta função usa senha, e o app não guarda senhas. Ela não pode ser agendada com a senha preenchida.")
    valores(f, dados)                        # confere agora, para não falhar sozinho de madrugada
    sc = {"Todo dia": ["/SC", "DAILY"], "Dias úteis": ["/SC", "WEEKLY", "/D", "MON,TUE,WED,THU,FRI"],
          "Toda semana": ["/SC", "WEEKLY", "/D", DIAS.get(dia, "MON")], "Todo mês": ["/SC", "MONTHLY", "/D", str(dia or 1)]}[quando]
    if quando == "Todo mês" and not (str(dia or 1).isdigit() and 1 <= int(dia or 1) <= 28):
        raise ErroFuncao("O dia do mês vai de 1 a 28.")
    a = {"id": guardados.novo_id(), "nome": nome.strip() or chave, "chave": chave, "dados": dados, "pasta": pasta, "quando": quando,
         "dia": str(dia), "hora": h, "formato": formato, "email": email, "ultima": "", "resultado": ""}
    r = _schtasks("/Create", "/F", "/TN", f"{PASTA_WIN}\\{a['id']}", "/TR", comando(a["id"]), "/ST", h, *sc)
    if r.returncode:
        raise ErroFuncao("O Windows não aceitou o agendamento:\n" + (r.stderr or r.stdout).strip())
    guardados.mudar("agendamentos", lambda lst: lst.append(a), local=True)
    return a


def remover(ident: str) -> None:
    _schtasks("/Delete", "/F", "/TN", f"{PASTA_WIN}\\{ident}")
    guardados.mudar("agendamentos", lambda lst: lst.__setitem__(slice(None), [x for x in lst if x["id"] != ident]), local=True)


def executar(ident: str) -> F.Resultado | None:
    """Chamado pelo Windows. O resultado aparece no sino do app; erros também."""
    a = next((x for x in listar() if x["id"] == ident), None)
    if a is None:
        _schtasks("/Delete", "/F", "/TN", f"{PASTA_WIN}\\{ident}")      # tarefa órfã
        return None
    agora = dt.datetime.now()
    r, erro = None, ""
    try:
        r = rodar(a["chave"], a["dados"], os.path.join(a["pasta"], f"{a['chave']}_{agora:%Y-%m-%d_%Hh%M}{a['formato']}"), a["email"])
    except Exception as e:  # noqa: BLE001
        erro = str(e).splitlines()[0] if str(e) else type(e).__name__
    res = r.resumo.splitlines()[0] if r else "ERRO: " + erro

    def f(lst):
        for x in lst:
            if x["id"] == ident:
                x.update(ultima=agora.isoformat(timespec="minutes"), resultado=res)
    guardados.mudar("agendamentos", f, local=True)
    notificacoes.adicionar("tarefa", f"Tarefa agendada: {a['nome']}", res, "agendamentos", ident, bool(erro or r and r.problemas),
                           f"agenda:{ident}:{agora:%Y%m%d%H%M}")
    return r


def texto_quando(a: dict) -> str:
    return {"Toda semana": f"Toda {a['dia']}", "Todo mês": f"Todo dia {a['dia'] or 1} do mês"}.get(a["quando"], a["quando"]) + f", às {a['hora']}"


# ------------------------------------------------------------------ telas
AJUDA = """
@agendamentos
P: Faz o Windows rodar as conferências sozinho, no horário que você escolher, salvando o resultado numa pasta e, se quiser, enviando por e-mail.
1. Abra a função que quer automatizar (por exemplo «Nota duplicada»), preencha e clique em «Agendar…» no rodapé.
2. Escolha o dia e a hora. Para pegar sempre os arquivos novos, escolha a opção de usar tudo que estiver na pasta.
3. Acompanhe aqui o último resultado de cada tarefa.
D: O computador precisa estar ligado e com o seu usuário conectado na hora marcada. O app não precisa estar aberto.
D: Funções que usam senha não podem ser agendadas, porque o app não guarda senhas.
D: O envio por e-mail usa a conta conectada em «Correio».
D: Para quem cuida dos computadores: todas as funções deste tipo também funcionam por linha de comando; veja a parte de baixo da tela.
- Executar agora: Roda a tarefa selecionada na hora, para testar.
- Remover: Apaga a tarefa também do Agendador do Windows.
- Abrir pasta: Mostra os resultados já gerados.
- Função: Escolha uma função para ver como chamá-la por comando.
- Copiar comando: Copia o exemplo para colar num arquivo .bat ou no Prompt.
"""


def tela_agendamentos(pai, status):
    import threading
    import tkinter as tk
    from tkinter import messagebox, ttk

    from ui_desktop import Dica
    from ui_ferramentas import TITULO
    from ui_inicio import TITULOS
    pg = ttk.Frame(pai, padding=12)
    bar = ttk.Frame(pg)
    bar.pack(fill="x")
    ttk.Label(pg, text="Para criar uma tarefa, abra a função, preencha e clique em «Agendar…» no rodapé.", foreground="#475569").pack(
        anchor="w", pady=(6, 4))
    tv = F.arvore(pg, ["Tarefa", "Quando", "Última vez", "Resultado", "Enviar para"], {0: 220, 1: 210, 2: 125, 3: 420, 4: 160}, 8)
    cx = ttk.LabelFrame(pg, text="Uso por linha de comando (opcional, para quem cuida dos computadores)", padding=8)
    cx.pack(fill="x", pady=(10, 0))
    l = ttk.Frame(cx)
    l.pack(fill="x")
    v = tk.StringVar()
    ttk.Label(l, text="Função:").pack(side="left")
    cb = ttk.Combobox(l, textvariable=v, state="readonly", width=44)
    cb.pack(side="left", padx=6)
    ttk.Button(l, text="Copiar comando", command=lambda: (pg.clipboard_clear(), pg.clipboard_append(txt.get("1.0", "2.0").strip()),
                                                          status.set("Comando copiado."))).pack(side="left")
    txt = tk.Text(cx, height=9, font=("Consolas", 9), wrap="word", bg="#f8fafc", relief="flat", padx=8, pady=6)
    txt.pack(fill="x", pady=(6, 0))

    def mostrar_cmd(*_):
        k = pg.mapa[v.get()]
        f = ferr(k)
        exe = sys.executable if getattr(sys, "frozen", False) else "GoDocs.exe"
        ex = {"arquivos": r"C:\notas", "arquivo": r"C:\arquivo.xlsx", "pasta": r"C:\saida"}
        pars = " ".join(f'"{c.chave}={ex.get(c.tipo, "texto")}"' for c in f.campos if c.obrigatorio)
        txt.delete("1.0", "end")
        txt.insert("1.0", f'"{exe}" --funcao {k} {pars} --saida "C:\\saida\\resultado.xlsx"\n\n'
                   + "\n".join(f"{c.chave}: {c.ajuda or c.rotulo}" + (f" [padrão: {c.padrao}]" if c.padrao not in (None, "") else "")
                               for c in f.campos)
                   + "\n\nAcrescente --email pessoa@empresa.com para enviar. Código de saída: 0 sem problemas, 1 com problemas ou erro.")
    cb.bind("<<ComboboxSelected>>", mostrar_cmd)

    def atualizar():
        tv.delete(*tv.get_children())
        for a in listar():
            u = dt.datetime.fromisoformat(a["ultima"]).strftime("%d/%m/%Y %H:%M") if a["ultima"] else "ainda não rodou"
            tv.insert("", "end", iid=a["id"], values=(a["nome"], texto_quando(a), u, a["resultado"], a["email"]),
                      tags=("erro",) if a["resultado"].startswith("ERRO") else ())
        if not tv.get_children():
            status.set("Nenhuma tarefa agendada ainda.")

    def sel():
        s = tv.selection()
        if not s:
            messagebox.showinfo(TITULO, "Selecione uma tarefa na lista.")
        return next((a for a in listar() if s and a["id"] == s[0]), None)

    def agora():
        a = sel()
        if not a:
            return
        status.set(f"Rodando «{a['nome']}»…")

        def t():
            executar(a["id"])
            try:
                pg.after(0, lambda: (atualizar(), status.set("Tarefa concluída. Veja o resultado na lista.")))
            except RuntimeError:
                pass
        threading.Thread(target=t, daemon=True).start()

    def apagar():
        a = sel()
        if a and messagebox.askyesno(TITULO, f"Remover a tarefa «{a['nome']}»?"):
            remover(a["id"])
            atualizar()
    for t, c, d in (("Executar agora", agora, "Testar a tarefa selecionada"), ("Remover", apagar, "Apagar a tarefa"),
                    ("Abrir pasta", lambda: (lambda a: a and os.startfile(a["pasta"]))(sel()), "Ver os resultados"),
                    ("Atualizar", atualizar, "Recarregar a lista")):
        b = ttk.Button(bar, text=t, command=c)
        b.pack(side="left", padx=(0, 5))
        Dica(b, d)
    pg.mapa = {TITULOS.get(k, k): k for k in funcoes()}
    cb.configure(values=sorted(pg.mapa))
    v.set(sorted(pg.mapa)[0])
    mostrar_cmd()
    pg.atualizar, pg.tv = atualizar, tv
    pg.bind("<Map>", lambda e: atualizar() if e.widget is pg else None)
    atualizar()
    return pg


def dialogo(pag) -> None:
    """Aberto pelo botão «Agendar…» de qualquer função."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from ui_ferramentas import TITULO
    from ui_inicio import TITULOS
    try:
        vals = pag.valores()
    except ErroFuncao as e:
        messagebox.showwarning(TITULO, f"Preencha a função antes de agendar.\n\n{e}")
        return
    j = tk.Toplevel(pag)
    j.title("Agendar — " + TITULOS.get(pag.f.chave, pag.f.chave))
    j.resizable(False, False)
    j.transient(pag.winfo_toplevel())
    f = ttk.Frame(j, padding=16)
    f.pack()
    v = {k: tk.StringVar(value=x) for k, x in (("nome", TITULOS.get(pag.f.chave, pag.f.chave)), ("quando", "Todo dia"), ("dia", ""),
                                              ("hora", "08:00"), ("pasta", ""), ("formato", "Excel"), ("email", ""))}
    ttk.Label(f, text="Nome da tarefa:").grid(row=0, column=0, sticky="w", pady=4)
    ttk.Entry(f, textvariable=v["nome"], width=46).grid(row=0, column=1, sticky="w")
    ttk.Label(f, text="Quando:").grid(row=1, column=0, sticky="w", pady=4)
    q = ttk.Frame(f)
    q.grid(row=1, column=1, sticky="w")
    c1 = ttk.Combobox(q, textvariable=v["quando"], values=["Todo dia", "Dias úteis", "Toda semana", "Todo mês"], state="readonly", width=13)
    c1.pack(side="left")
    c2 = ttk.Combobox(q, textvariable=v["dia"], state="disabled", width=9)
    c2.pack(side="left", padx=5)
    ttk.Label(q, text="às").pack(side="left")
    ttk.Entry(q, textvariable=v["hora"], width=6).pack(side="left", padx=5)

    def mudou(*_):
        o = {"Toda semana": list(DIAS), "Todo mês": [str(i) for i in range(1, 29)]}.get(v["quando"].get(), [])
        c2.configure(values=o, state="readonly" if o else "disabled")
        v["dia"].set(o[0] if o else "")
    c1.bind("<<ComboboxSelected>>", mudou)
    modos = {}
    lin = 2
    for c in pag.f.campos:
        if c.tipo != "arquivos" or not vals[c.chave]:
            continue
        pasta = os.path.commonpath([os.path.dirname(os.path.abspath(a)) for a in vals[c.chave]]) if len(
            {os.path.splitdrive(os.path.abspath(a))[0].lower() for a in vals[c.chave]}) == 1 else ""
        m = modos[c.chave] = (tk.StringVar(value="pasta" if pasta else "mesmos"), pasta)
        ttk.Label(f, text=c.rotulo).grid(row=lin, column=0, sticky="nw", pady=4)
        fr = ttk.Frame(f)
        fr.grid(row=lin, column=1, sticky="w")
        if pasta:
            ttk.Radiobutton(fr, text=f"Tudo que estiver na pasta {pasta[-52:]}", variable=m[0], value="pasta").pack(anchor="w")
        ttk.Radiobutton(fr, text=f"Sempre estes {len(vals[c.chave])} arquivo(s)", variable=m[0], value="mesmos").pack(anchor="w")
        lin += 1
    ttk.Label(f, text="Salvar resultados em:").grid(row=20, column=0, sticky="w", pady=4)
    p = ttk.Frame(f)
    p.grid(row=20, column=1, sticky="w")
    ttk.Entry(p, textvariable=v["pasta"], width=36).pack(side="left")
    ttk.Button(p, text="Pasta…", command=lambda: v["pasta"].set(filedialog.askdirectory(parent=j) or v["pasta"].get())).pack(side="left", padx=4)
    ttk.Label(f, text="Formato:").grid(row=21, column=0, sticky="w", pady=4)
    ttk.Combobox(f, textvariable=v["formato"], values=["Excel", "PDF"], state="readonly", width=8).grid(row=21, column=1, sticky="w")
    ttk.Label(f, text="Enviar por e-mail (opcional):").grid(row=22, column=0, sticky="w", pady=4, padx=(0, 8))
    ttk.Entry(f, textvariable=v["email"], width=46).grid(row=22, column=1, sticky="w")
    ttk.Label(f, text="O computador precisa estar ligado e com o seu usuário conectado nesse horário.", foreground="#64748b").grid(
        row=23, column=0, columnspan=2, sticky="w", pady=(6, 0))

    def ok():
        d = dict(vals)
        for k, (m, pasta) in modos.items():
            d[k] = pasta if m.get() == "pasta" else "|".join(vals[k])
        try:
            criar(pag.f.chave, d, v["pasta"].get().strip(), v["quando"].get(), v["hora"].get(), v["dia"].get(),
                  ".pdf" if v["formato"].get() == "PDF" else ".xlsx", v["email"].get().strip(), v["nome"].get())
        except ErroFuncao as e:
            messagebox.showwarning(TITULO, str(e), parent=j)
            return
        j.destroy()
        pag.status.set("Tarefa agendada. Acompanhe em «Tarefas agendadas».")
    b = ttk.Frame(f)
    b.grid(row=24, column=0, columnspan=2, sticky="e", pady=(10, 0))
    ttk.Button(b, text="Agendar", style="Grande.TButton", command=ok).pack(side="left", padx=6)
    ttk.Button(b, text="Cancelar", command=j.destroy).pack(side="left")
    j.v, j.ok, j.mudou = v, ok, mudou
    pag.janela_agendar = j
