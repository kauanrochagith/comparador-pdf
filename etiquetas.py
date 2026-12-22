"""Etiquetas e observações em documentos (ex.: «urgente», «aguardando fornecedor», «pago»), com busca por etiqueta.
Guarda o caminho e a impressão digital do arquivo: se ele mudar de pasta, o app ainda reconhece."""
from __future__ import annotations

import datetime as dt
import hashlib
import os

import guardados
from ferramenta_simples import ErroFuncao

ARQ = "etiquetas"
SUGESTOES = ["Urgente", "Conferido", "Com problema", "Aguardando fornecedor", "Pago", "A pagar", "Enviado ao contador", "Arquivar"]


def _sha(caminho: str) -> str:
    try:
        h = hashlib.sha256()
        with open(caminho, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()
    except OSError:
        return ""


def _norm(tags) -> list[str]:
    if isinstance(tags, str):
        tags = tags.split(",")
    out = []
    for t in tags or []:
        t = " ".join(str(t).split()).strip()
        if t and t.casefold() not in {x.casefold() for x in out}:
            out.append(t[:40])
    return out


def listar(etiqueta: str = "", busca: str = "") -> list[dict]:
    lst = guardados.ler(ARQ, [])
    if etiqueta:
        lst = [x for x in lst if etiqueta.casefold() in {t.casefold() for t in x.get("etiquetas", [])}]
    if busca:
        b = busca.casefold()
        lst = [x for x in lst if b in (x.get("nome", "") + " " + x.get("obs", "") + " " + " ".join(x.get("etiquetas", []))).casefold()]
    return sorted(lst, key=lambda x: x.get("quando", ""), reverse=True)


def todas() -> dict[str, int]:
    cont: dict[str, int] = {}
    for x in guardados.ler(ARQ, []):
        for t in x.get("etiquetas", []):
            cont[t] = cont.get(t, 0) + 1
    return dict(sorted(cont.items(), key=lambda kv: (-kv[1], kv[0].casefold())))


def de(caminho: str) -> dict | None:
    lst = guardados.ler(ARQ, [])
    c = os.path.normcase(os.path.abspath(caminho))
    x = next((x for x in lst if os.path.normcase(x["arquivo"]) == c), None)
    if x is None and os.path.isfile(caminho):
        s = _sha(caminho)
        x = next((x for x in lst if s and x.get("sha") == s), None)
    return x


def marcar(arquivos: list[str], etiquetas_, obs: str | None = None, substituir: bool = False) -> int:
    """Acrescenta etiquetas (ou troca, com substituir=True) e a observação aos arquivos."""
    tags = _norm(etiquetas_)
    if not arquivos:
        raise ErroFuncao("Escolha pelo menos um arquivo.")
    if not tags and obs is None and not substituir:
        raise ErroFuncao("Escreva uma etiqueta ou uma observação.")
    import usuarios
    quem = usuarios.nome_atual()
    agora = dt.datetime.now().isoformat(timespec="seconds")
    infos = [(os.path.abspath(a), _sha(a)) for a in arquivos]

    def f(lst):
        for caminho, sha in infos:
            c = os.path.normcase(caminho)
            x = next((x for x in lst if os.path.normcase(x["arquivo"]) == c or (sha and x.get("sha") == sha)), None)
            if x is None:
                x = {"id": guardados.novo_id(), "etiquetas": [], "obs": ""}
                lst.append(x)
            x.update(arquivo=caminho, nome=os.path.basename(caminho), sha=sha or x.get("sha", ""), quando=agora, quem=quem)
            x["etiquetas"] = tags if substituir else _norm(x.get("etiquetas", []) + tags)
            if obs is not None:
                x["obs"] = obs.strip()
        lst[:] = [x for x in lst if x.get("etiquetas") or x.get("obs")]
    guardados.mudar(ARQ, f)
    return len(infos)


def tirar(ids) -> None:
    ids = set(ids)
    guardados.mudar(ARQ, lambda lst: lst.__setitem__(slice(None), [x for x in lst if x["id"] not in ids]))


# ------------------------------------------------------------------ telas
def dialogo(pai, arquivos: list[str], ao_salvar=None):
    import tkinter as tk
    from tkinter import messagebox, ttk
    j = tk.Toplevel(pai)
    j.title("Etiquetas e observação")
    j.transient(pai.winfo_toplevel())
    j.resizable(False, False)
    f = ttk.Frame(j, padding=14)
    f.pack()
    atual = de(arquivos[0]) if len(arquivos) == 1 else None
    ttk.Label(f, text=(os.path.basename(arquivos[0]) if len(arquivos) == 1 else f"{len(arquivos)} arquivos"),
              font=("Segoe UI", 10, "bold")).pack(anchor="w")
    ttk.Label(f, text="Etiquetas (separe por vírgula):").pack(anchor="w", pady=(8, 2))
    v = tk.StringVar(value=", ".join((atual or {}).get("etiquetas", [])))
    ttk.Entry(f, textvariable=v, width=56).pack(fill="x")
    sug = ttk.Frame(f)
    sug.pack(fill="x", pady=(4, 0))
    for i, t in enumerate(list(dict.fromkeys(list(todas()) + SUGESTOES))[:12]):
        ttk.Button(sug, text=t, command=lambda t=t: v.set(", ".join(_norm(v.get().split(",") + [t])))).grid(
            row=i // 4, column=i % 4, sticky="w", padx=(0, 4), pady=1)
    ttk.Label(f, text="Observação:").pack(anchor="w", pady=(8, 2))
    obs = tk.Text(f, width=56, height=4, font=("Segoe UI", 9), relief="solid", bd=1, wrap="word")
    obs.insert("1.0", (atual or {}).get("obs", ""))
    obs.pack(fill="x")

    def ok():
        try:
            marcar(arquivos, v.get(), obs.get("1.0", "end").strip(), substituir=len(arquivos) == 1)
        except ErroFuncao as e:
            messagebox.showwarning("GoDocs", str(e), parent=j)
            return
        j.destroy()
        if ao_salvar:
            ao_salvar()
    b = ttk.Frame(f)
    b.pack(fill="x", pady=(10, 0))
    ttk.Button(b, text="Salvar", style="Grande.TButton", command=ok).pack(side="right")
    ttk.Button(b, text="Cancelar", command=j.destroy).pack(side="right", padx=6)
    j.v, j.obs, j.ok = v, obs, ok
    pai.janela_etiquetas = j
    return j


def tela(pai, status):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    import ferramenta_simples as F
    pg = ttk.Frame(pai, padding=14)
    tk.Label(pg, text="Etiquetas e observações", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    tk.Label(pg, text="Marque documentos com etiquetas (urgente, pago, aguardando fornecedor…) e anotações. Clique numa etiqueta "
             "para ver só os documentos dela.", fg="#475569", anchor="w").pack(fill="x", pady=(0, 8))
    topo = ttk.Frame(pg)
    topo.pack(fill="x")
    v_busca = tk.StringVar()
    ttk.Label(topo, text="Buscar:").pack(side="left")
    ttk.Entry(topo, textvariable=v_busca, width=34).pack(side="left", padx=6)
    corpo = ttk.Frame(pg)
    corpo.pack(fill="both", expand=True, pady=(8, 0))
    lb = tk.Listbox(corpo, width=28, font=("Segoe UI", 10), activestyle="none", exportselection=False)
    lb.pack(side="left", fill="y")
    dir_ = ttk.Frame(corpo)
    dir_.pack(side="left", fill="both", expand=True, padx=(10, 0))
    tv = F.arvore(dir_, ["Documento", "Etiquetas", "Observação", "Pasta", "Quando", "Quem"],
                  {0: 230, 1: 200, 2: 260, 3: 220, 4: 110, 5: 100}, 14)
    tv.configure(selectmode="extended")
    filtro = {"tag": ""}

    def atualizar(*_):
        tags = todas()
        lb.delete(0, "end")
        lb.insert("end", f"Todas ({sum(1 for _ in listar())})")
        for t, n in tags.items():
            lb.insert("end", f"{t} ({n})")
        tv.delete(*tv.get_children())
        for x in listar(filtro["tag"], v_busca.get()):
            tv.insert("", "end", iid=x["id"], values=(x["nome"], ", ".join(x["etiquetas"]), " ".join(x.get("obs", "").split())[:120],
                                                      os.path.dirname(x["arquivo"]), x["quando"][:16].replace("T", " "), x.get("quem", "")))

    def escolher_tag(_=None):
        s = lb.curselection()
        if not s:
            return
        filtro["tag"] = "" if s[0] == 0 else lb.get(s[0]).rsplit(" (", 1)[0]
        atualizar()
        lb.selection_set(s[0])
    lb.bind("<<ListboxSelect>>", escolher_tag)
    v_busca.trace_add("write", atualizar)

    def sel():
        ids = tv.selection()
        return [x for x in listar() if x["id"] in ids]

    def adicionar():
        arqs = filedialog.askopenfilenames(parent=pg, title="Documentos para etiquetar")
        if arqs:
            dialogo(pg, list(arqs), atualizar)

    def editar():
        s = sel()
        if not s:
            messagebox.showinfo("GoDocs", "Selecione um documento na lista.", parent=pg)
            return
        dialogo(pg, [x["arquivo"] for x in s], atualizar)

    def tirar_():
        s = sel()
        if s and messagebox.askyesno("GoDocs", f"Tirar etiquetas e observações de {len(s)} documento(s)?\n(Os arquivos não são apagados.)",
                                     parent=pg):
            tirar([x["id"] for x in s])
            atualizar()

    def abrir(pasta=False):
        for x in sel()[:5]:
            alvo = os.path.dirname(x["arquivo"]) if pasta else x["arquivo"]
            if os.path.exists(alvo):
                os.startfile(alvo)  # noqa: S606
            else:
                messagebox.showwarning("GoDocs", f"Não encontrei {alvo} (o arquivo pode ter sido movido).", parent=pg)
    tv.bind("<Double-1>", lambda e: abrir())
    b = ttk.Frame(pg)
    b.pack(fill="x", pady=(8, 0))
    ttk.Button(b, text="Etiquetar documentos…", style="Grande.TButton", command=adicionar).pack(side="left")
    ttk.Button(b, text="Editar", command=editar).pack(side="left", padx=6)
    ttk.Button(b, text="Tirar etiquetas", command=tirar_).pack(side="left")
    ttk.Button(b, text="Abrir", command=abrir).pack(side="right")
    ttk.Button(b, text="Abrir pasta", command=lambda: abrir(True)).pack(side="right", padx=6)
    pg.tv, pg.lb, pg.atualizar, pg.v_busca, pg.editar, pg.tirar, pg.escolher_tag = tv, lb, atualizar, v_busca, editar, tirar_, escolher_tag
    pg.bind("<Map>", lambda e: atualizar() if e.widget is pg else None)
    atualizar()
    return pg


AJUDA = """
@etiquetas
P: Marca documentos com etiquetas (urgente, pago, aguardando fornecedor…) e observações, para achar depois sem abrir pasta por pasta.
1. Clique em «Etiquetar documentos…» e escolha os arquivos.
2. Escreva as etiquetas (ou clique nas sugestões) e uma observação. Clique em «Salvar».
3. Clique numa etiqueta à esquerda para ver só os documentos dela. Dois cliques abrem o documento.
D: Se o arquivo mudar de pasta, o app reconhece pela impressão digital do conteúdo ao etiquetar de novo.
D: Com a pasta da equipe, todos veem as mesmas etiquetas.
D: «Identificar documentos» pode etiquetar cada arquivo com o tipo (nota, boleto…).
- Buscar: Procura no nome, nas etiquetas e nas observações.
- Etiquetar documentos…: Escolhe arquivos e dá etiquetas e observação.
- Editar: Muda as etiquetas e a observação dos selecionados.
- Tirar etiquetas: Remove etiquetas e observação (o arquivo não é apagado).
- Abrir pasta: Abre a pasta onde o documento está.
"""
