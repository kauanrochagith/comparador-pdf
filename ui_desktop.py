"""Área de trabalho estilo Windows: papel de parede, ícones arrastáveis, notas adesivas, widgets,
barra de tarefas (Iniciar, busca, funções abertas e fixadas, sino de notificações, relógio),
menu Iniciar e painel de notificações."""
from __future__ import annotations

import datetime as dt
import os
import threading
import tkinter as tk
import webbrowser
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

import espaco
import notificacoes
import recursos
import ui_inicio as cat

TITULO = "GoDocs"
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
LINHAS = 7

EXT_ICONE = {
    ".pdf": ("#dc2626", "PDF"), ".docx": ("#2563eb", "W"), ".doc": ("#2563eb", "W"), ".odt": ("#2563eb", "W"),
    ".xlsx": ("#16a34a", "X"), ".xls": ("#16a34a", "X"), ".csv": ("#16a34a", "X"), ".ods": ("#16a34a", "X"),
    ".pptx": ("#ea580c", "P"), ".ppt": ("#ea580c", "P"), ".odp": ("#ea580c", "P"), ".xml": ("#b45309", "XML"),
    ".txt": ("#475569", "T"), ".png": ("#7c3aed", "▣"), ".jpg": ("#7c3aed", "▣"), ".jpeg": ("#7c3aed", "▣"),
}


def data_extenso(d: dt.date | None = None) -> str:
    d = d or dt.date.today()
    return f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"


def info_icone(ic: dict) -> tuple[str, str, str]:
    """(cor, símbolo, dica) de um ícone da área de trabalho."""
    t, alvo = ic["tipo"], ic["alvo"]
    if t == "funcao":
        return (cat.CORES.get(alvo, "#475569"), cat.SIMBOLOS.get(alvo, "?"), cat.DESCRICOES.get(alvo, ""))
    if t == "pasta":
        return ("#ca8a04", "▰", alvo)
    if t == "site":
        return ("#0284c7", "◍", alvo)
    cor, s = EXT_ICONE.get(os.path.splitext(alvo)[1].lower(), ("#64748b", "▤"))
    return cor, s, alvo


def _arredondado(cv, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
           x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, **kw)


def _fonte_simbolo(s: str, tam: int):
    return ("Segoe UI", tam, "bold") if s.replace("<", "").replace(">", "").isalnum() else ("Segoe UI Symbol", tam, "bold")


class Dica:
    """Balãozinho de explicação ao parar o mouse em cima."""

    def __init__(self, w, texto_func):
        self.w, self.texto_func, self.jan, self._id = w, texto_func, None, None
        w.bind("<Enter>", self._agendar, add="+")
        w.bind("<Leave>", self._esconder, add="+")
        w.bind("<ButtonPress>", self._esconder, add="+")

    def _agendar(self, _):
        self._id = self.w.after(550, self._mostrar)

    def _mostrar(self):
        t = self.texto_func() if callable(self.texto_func) else self.texto_func
        if not t or not self.w.winfo_exists():
            return
        self.jan = tk.Toplevel(self.w)
        self.jan.wm_overrideredirect(True)
        self.jan.attributes("-topmost", True)
        tk.Label(self.jan, text=t, bg="#111827", fg="white", font=("Segoe UI", 9), padx=8, pady=4,
                 wraplength=300, justify="left").pack()
        x = self.w.winfo_rootx() + 10
        y = self.w.winfo_rooty() - 34
        self.jan.wm_geometry(f"+{x}+{max(y, 0)}")

    def _esconder(self, _=None):
        if self._id:
            self.w.after_cancel(self._id)
            self._id = None
        if self.jan:
            self.jan.destroy()
            self.jan = None


# ====================================================================== área de trabalho
class AreaTrabalho(tk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai, bg="#0b1026")
        self.app = app
        self.cv = tk.Canvas(self, bg="#0b1026", highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self._tam = (0, 0)
        self._agenda_redesenho = None
        self._arrasto = None
        self.selecionado: str | None = None
        self.notas_w: dict[str, tk.Frame] = {}
        self.cv.bind("<Configure>", self._ao_redimensionar)
        self.cv.bind("<Button-3>", self._menu_fundo)
        self.cv.bind("<Button-1>", self._clique_fundo)
        self.cv.bind("<B1-Motion>", self._arrastar)
        self.cv.bind("<ButtonRelease-1>", self._soltar)
        self.cv.bind("<Double-Button-1>", self._duplo)
        self.bind_all("<Delete>", lambda e: self._remover_sel() if self.winfo_ismapped()
                      and e.widget == self.cv else None, add="+")

    # ---------------------------------------------------------------- desenho
    def _ao_redimensionar(self, e):
        if (e.width, e.height) == self._tam:
            return
        self._tam = (e.width, e.height)
        if self._agenda_redesenho:
            self.after_cancel(self._agenda_redesenho)
        self._agenda_redesenho = self.after(120, self.redesenhar)

    def _celula(self):
        tam = int(espaco.ler().get("tamanho_icone", 56))
        h = max(tam + 40, min(tam + 56, (self._tam[1] - 24) // LINHAS))
        return tam, tam + 50, h

    def redesenhar(self) -> None:
        cv = self.cv
        w, h = self._tam
        if w < 10:
            return
        d = espaco.ler()
        cv.delete("all")
        pp = d.get("papel_parede", "capa")
        try:
            if pp.startswith("#"):
                cv.configure(bg=pp)
            else:
                arq = recursos.caminho("papel_parede.jpg") if pp == "capa" else pp
                self._fundo = recursos.imagem_tk(arq, (w, h), "cobre")
                cv.create_image(0, 0, image=self._fundo, anchor="nw", tags="fundo")
        except Exception:  # noqa: BLE001 — imagem apagada/corrompida: fundo liso
            cv.configure(bg="#0b1026")
        tam, larg, alt = self._celula()
        for ic in d["icones"]:
            if ic["tipo"] == "funcao" and ic["alvo"] not in cat.TITULOS:
                continue        # função que não existe nesta versão
            self._desenhar_icone(ic, 14 + ic.get("col", 0) * larg, 14 + ic.get("lin", 0) * alt, tam, larg)
        self._desenhar_widgets(d)
        self._desenhar_notas(d)
        if not d.get("dicas_vistas"):
            self._dica_inicial()

    def _desenhar_icone(self, ic, x, y, tam, larg):
        cv = self.cv
        tag = f"ic:{ic['id']}"
        cor, simb, _ = info_icone(ic)
        cx = x + larg // 2
        sel = ic["id"] == self.selecionado
        if sel:
            _arredondado(cv, x + 2, y - 4, x + larg - 2, y + tam + 46, 8, fill="#4338ca", outline="#a5b4fc",
                         tags=(tag, "icone"))
        _arredondado(cv, cx - tam // 2 + 3, y + 3, cx + tam // 2 + 3, y + tam + 3, tam // 5, fill="#020617",
                     tags=(tag, "icone"))
        _arredondado(cv, cx - tam // 2, y, cx + tam // 2, y + tam, tam // 5, fill=cor, outline="#ffffff",
                     width=1, tags=(tag, "icone"))
        cv.create_text(cx, y + tam // 2, text=simb, fill="white",
                       font=_fonte_simbolo(simb, max(int(tam * (0.24 if len(simb) > 2 else 0.36)), 9)),
                       tags=(tag, "icone"))
        nome = ic["nome"] if len(ic["nome"]) <= 34 else ic["nome"][:32] + "…"
        for dx, dy, c in ((1, 1, "#000000"), (0, 0, "#ffffff")):
            cv.create_text(cx + dx, y + tam + 6 + dy, text=nome, fill=c, width=larg - 8, justify="center",
                           anchor="n", font=("Segoe UI", 9), tags=(tag, "icone"))

    def _icone_em(self, x, y) -> str | None:
        for item in reversed(self.cv.find_overlapping(x - 1, y - 1, x + 1, y + 1)):
            for t in self.cv.gettags(item):
                if t.startswith("ic:"):
                    return t[3:]
        return None

    # ---------------------------------------------------------------- interação com ícones
    def _clique_fundo(self, e):
        self.cv.focus_set()
        ident = self._icone_em(e.x, e.y)
        self._arrasto = {"id": ident, "x": e.x, "y": e.y, "movendo": False} if ident else None
        if ident != self.selecionado:
            self.selecionado = ident
            self.redesenhar()
        if ident and espaco.ler().get("clique_simples"):
            self._arrasto["abrir"] = True

    def _arrastar(self, e):
        a = self._arrasto
        if not a:
            return
        if not a["movendo"] and abs(e.x - a["x"]) + abs(e.y - a["y"]) > 6:
            a["movendo"] = True
            self.cv.tag_raise(f"ic:{a['id']}")
        if a["movendo"]:
            self.cv.move(f"ic:{a['id']}", e.x - a["x"], e.y - a["y"])
            a["x"], a["y"] = e.x, e.y

    def _soltar(self, e):
        a, self._arrasto = self._arrasto, None
        if not a:
            return
        if a["movendo"]:
            _, larg, alt = self._celula()
            col = max(int((e.x - 14) // larg), 0)
            lin = min(max(int((e.y - 14) // alt), 0), LINHAS - 1)
            espaco.alterar_icone(a["id"], col=col, lin=lin)
            self.redesenhar()
        elif a.get("abrir"):
            self.abrir_icone(a["id"])

    def _duplo(self, e):
        ident = self._icone_em(e.x, e.y)
        if ident:
            self.abrir_icone(ident)

    def _icone(self, ident) -> dict | None:
        return next((i for i in espaco.ler()["icones"] if i["id"] == ident), None)

    def abrir_icone(self, ident: str) -> None:
        ic = self._icone(ident)
        if not ic:
            return
        abrir_alvo(self.app, ic["tipo"], ic["alvo"])

    def _remover_sel(self):
        if self.selecionado:
            espaco.remover_icone(self.selecionado)
            self.selecionado = None
            self.redesenhar()

    # ---------------------------------------------------------------- menus de botão direito
    def _menu_fundo(self, e):
        ident = self._icone_em(e.x, e.y)
        m = tk.Menu(self, tearoff=0)
        if ident:
            self.selecionado = ident
            self.redesenhar()
            ic = self._icone(ident)
            m.add_command(label="Abrir", command=lambda: self.abrir_icone(ident), font=("Segoe UI", 9, "bold"))
            if ic["tipo"] == "funcao":
                m.add_command(label="Como usar esta função…",
                              command=lambda: self.app.mostrar_ajuda(ic["alvo"], abrir_tela=True))
                m.add_command(label="Fixar na barra de tarefas", command=lambda: (espaco.fixar(ic["alvo"]),
                                                                                    self.app.barra_tarefas.atualizar()))
            if ic["tipo"] in ("arquivo", "pasta"):
                m.add_command(label="Mostrar no Explorador do Windows", command=lambda: _explorador(ic["alvo"]))
            m.add_separator()
            m.add_command(label="Renomear…", command=lambda: self._renomear(ident))
            m.add_command(label="Remover da área de trabalho", command=self._remover_sel)
        else:
            sub = tk.Menu(m, tearoff=0)
            sub.add_command(label="Função do app…", command=lambda: escolher_funcao(self, self._add_funcao))
            sub.add_command(label="Arquivo…", command=self._add_arquivo)
            sub.add_command(label="Pasta…", command=self._add_pasta)
            sub.add_command(label="Site (endereço da internet)…", command=self._add_site)
            m.add_cascade(label="Novo atalho", menu=sub)
            m.add_command(label="Nova nota adesiva", command=lambda: self._nova_nota(e.x, e.y))
            m.add_command(label="Nova tarefa…", command=self._nova_tarefa)
            m.add_separator()
            m.add_command(label="Organizar ícones por nome", command=lambda: (espaco.organizar_icones(LINHAS),
                                                                              self.redesenhar()))
            m.add_command(label="Trocar papel de parede…", command=lambda: trocar_papel_parede(self, self.redesenhar))
            m.add_command(label="Personalizar (Meu espaço)…", command=lambda: self.app.abrir("meu_espaco"))
            m.add_separator()
            m.add_command(label="Como usar a área de trabalho…",
                          command=lambda: self.app.mostrar_ajuda("area_trabalho"))
        m.tk_popup(e.x_root, e.y_root)

    def _renomear(self, ident):
        ic = self._icone(ident)
        novo = simpledialog.askstring(TITULO, "Novo nome do ícone:", initialvalue=ic["nome"], parent=self)
        if novo and novo.strip():
            espaco.alterar_icone(ident, nome=novo.strip())
            self.redesenhar()

    def _add_funcao(self, chave):
        espaco.adicionar_icone("funcao", chave, cat.TITULOS.get(chave, chave), LINHAS)
        self.redesenhar()

    def _add_arquivo(self):
        for a in filedialog.askopenfilenames(title="Arquivos para colocar na área de trabalho", parent=self):
            espaco.adicionar_icone("arquivo", a, os.path.basename(a), LINHAS)
        self.redesenhar()

    def _add_pasta(self):
        p = filedialog.askdirectory(title="Pasta para colocar na área de trabalho", parent=self)
        if p:
            espaco.adicionar_icone("pasta", p, os.path.basename(p.rstrip("/\\")) or p, LINHAS)
            self.redesenhar()

    def _add_site(self):
        url = simpledialog.askstring(TITULO, "Endereço do site (ex.: www.gov.br/receitafederal):", parent=self)
        if not url:
            return
        url = url.strip()
        if not url.lower().startswith(("http://", "https://")):
            url = "https://" + url
        nome = simpledialog.askstring(TITULO, "Nome do ícone:", initialvalue=url.split("//", 1)[1].split("/")[0],
                                      parent=self) or url
        espaco.adicionar_icone("site", url, nome, LINHAS)
        self.redesenhar()

    # ---------------------------------------------------------------- notas adesivas
    def _nova_nota(self, x, y):
        espaco.adicionar_nota("", x, y)
        self.redesenhar()

    def _desenhar_notas(self, d):
        for w in self.notas_w.values():
            w.destroy()
        self.notas_w.clear()
        for n in d["notas"]:
            f = tk.Frame(self.cv, bg=n["cor"], highlightthickness=1, highlightbackground="#a8a29e")
            cab = tk.Frame(f, bg=n["cor"], cursor="fleur")
            cab.pack(fill="x")
            tk.Label(cab, text="  ≡ nota", bg=n["cor"], fg="#57534e", font=("Segoe UI", 8)).pack(side="left")
            x_btn = tk.Label(cab, text=" × ", bg=n["cor"], fg="#57534e", cursor="hand2", font=("Segoe UI", 10, "bold"))
            x_btn.pack(side="right")
            c_btn = tk.Label(cab, text=" ◐ ", bg=n["cor"], fg="#57534e", cursor="hand2", font=("Segoe UI Symbol", 9))
            c_btn.pack(side="right")
            t = tk.Text(f, width=24, height=7, bg=n["cor"], relief="flat", wrap="word", font=("Segoe UI", 10),
                        padx=6, pady=4, undo=True)
            t.insert("1.0", n["texto"])
            t.pack(fill="both", expand=True)
            item = self.cv.create_window(n["x"], n["y"], window=f, anchor="nw", tags="nota")
            ident = n["id"]

            def salvar(_=None, ident=ident, t=t):
                espaco.alterar_nota(ident, texto=t.get("1.0", "end-1c"))
            t.bind("<FocusOut>", salvar)
            t.bind("<KeyRelease>", lambda e, s=salvar: self._depois(s), add="+")

            def apagar(_=None, ident=ident, t=t):
                if not t.get("1.0", "end-1c").strip() or messagebox.askyesno(TITULO, "Apagar esta nota?", parent=self):
                    espaco.remover_nota(ident)
                    self.redesenhar()
            x_btn.bind("<Button-1>", apagar)

            def cor(_=None, ident=ident, n=n):
                i = espaco.CORES_NOTA.index(n["cor"]) if n["cor"] in espaco.CORES_NOTA else 0
                espaco.alterar_nota(ident, cor=espaco.CORES_NOTA[(i + 1) % len(espaco.CORES_NOTA)])
                self.redesenhar()
            c_btn.bind("<Button-1>", cor)
            Dica(c_btn, "Trocar a cor da nota")

            def ini(e, item=item):
                self._mov_nota = (item, e.x_root, e.y_root)

            def mov(e, item=item):
                _, x0, y0 = self._mov_nota
                self.cv.move(item, e.x_root - x0, e.y_root - y0)
                self._mov_nota = (item, e.x_root, e.y_root)

            def fim(_e, item=item, ident=ident):
                x, y = self.cv.coords(item)
                espaco.alterar_nota(ident, x=int(x), y=int(y))
            for wdg in cab.winfo_children()[:1] + [cab]:
                wdg.bind("<Button-1>", ini)
                wdg.bind("<B1-Motion>", mov)
                wdg.bind("<ButtonRelease-1>", fim)
            self.notas_w[ident] = f

    _pend = None

    def _depois(self, func):
        if self._pend:
            self.after_cancel(self._pend)
        self._pend = self.after(700, func)

    # ---------------------------------------------------------------- widgets (relógio, vencimentos, tarefas)
    def _desenhar_widgets(self, d):
        if hasattr(self, "painel_w"):
            self.painel_w.destroy()
        ws = d["widgets"]
        if not any(ws.values()):
            return
        p = tk.Frame(self.cv, bg="#0f172a", padx=14, pady=10, highlightthickness=1, highlightbackground="#334155")
        self.painel_w = p
        if ws.get("relogio"):
            self.lbl_hora = tk.Label(p, text="", bg="#0f172a", fg="white", font=("Segoe UI Light", 30))
            self.lbl_hora.pack(anchor="w")
            self.lbl_data = tk.Label(p, text="", bg="#0f172a", fg="#a5b4fc", font=("Segoe UI", 10))
            self.lbl_data.pack(anchor="w")
            nome = d.get("nome") or ""
            hora = dt.datetime.now().hour
            sauda = "Bom dia" if hora < 12 else ("Boa tarde" if hora < 18 else "Boa noite")
            tk.Label(p, text=f"{sauda}{', ' + nome if nome else ''}!", bg="#0f172a", fg="#e2e8f0",
                     font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(4, 0))
            self._tique()
        if ws.get("vencimentos"):
            self._secao(p, "Próximos vencimentos", "vencimentos")
            try:
                import vencimentos
                proximos = vencimentos.proximos(15)[:5]
            except Exception:  # noqa: BLE001
                proximos = []
            if not proximos:
                tk.Label(p, text="Nenhum vencimento nos próximos 15 dias.", bg="#0f172a", fg="#94a3b8",
                         font=("Segoe UI", 9)).pack(anchor="w")
            for v in proximos:
                dias = v["dias"]
                cor = "#f87171" if dias <= 1 else ("#fbbf24" if dias <= 5 else "#cbd5e1")
                tk.Label(p, text=f"{v['data_br']}  {v['valor_br'] + '  ' if v['valor_br'] else ''}{v['descricao'][:26]}", bg="#0f172a",
                         fg=cor, font=("Segoe UI", 9)).pack(anchor="w")
        if ws.get("tarefas"):
            self._secao(p, "Tarefas", "meu_espaco")
            linha = tk.Frame(p, bg="#0f172a")
            linha.pack(fill="x", pady=(0, 4))
            ent = tk.Entry(linha, bg="#1e293b", fg="white", insertbackground="white", relief="flat",
                           font=("Segoe UI", 10), width=24)
            ent.pack(side="left", fill="x", expand=True, ipady=3)
            ent.insert(0, "")

            def add(_=None):
                if ent.get().strip():
                    espaco.adicionar_tarefa(ent.get().strip())
                    self.redesenhar()
            ent.bind("<Return>", add)
            b = tk.Label(linha, text=" + ", bg="#4338ca", fg="white", cursor="hand2", font=("Segoe UI", 10, "bold"))
            b.pack(side="left", padx=(4, 0))
            b.bind("<Button-1>", add)
            Dica(b, "Adicionar tarefa (ou tecle Enter)")
            pend = [t for t in d["tarefas"] if not t["feita"]][:7]
            if not pend:
                tk.Label(p, text="Nenhuma tarefa pendente.", bg="#0f172a", fg="#94a3b8",
                         font=("Segoe UI", 9)).pack(anchor="w")
            for t in pend:
                fr = tk.Frame(p, bg="#0f172a")
                fr.pack(fill="x")
                v = tk.BooleanVar(value=False)
                tk.Checkbutton(fr, variable=v, bg="#0f172a", activebackground="#0f172a", selectcolor="#1e293b",
                               command=lambda i=t["id"]: (espaco.alterar_tarefa(i, feita=True),
                                                          self.after(250, self.redesenhar))).pack(side="left")
                txt = t["texto"][:30]
                if t.get("prazo"):
                    txt += f"  ({dt.date.fromisoformat(t['prazo']).strftime('%d/%m')})"
                tk.Label(fr, text=txt, bg="#0f172a", fg="#e2e8f0", font=("Segoe UI", 9)).pack(side="left")
        self.cv.create_window(self._tam[0] - 16, 16, window=p, anchor="ne", tags="widgets")

    def _secao(self, p, titulo, chave):
        f = tk.Frame(p, bg="#0f172a")
        f.pack(fill="x", pady=(12, 4))
        tk.Label(f, text=titulo, bg="#0f172a", fg="#c4b5fd", font=("Segoe UI", 10, "bold")).pack(side="left")
        if chave in cat.TITULOS:
            lk = tk.Label(f, text="abrir ›", bg="#0f172a", fg="#94a3b8", cursor="hand2", font=("Segoe UI", 8))
            lk.pack(side="right")
            lk.bind("<Button-1>", lambda e: self.app.abrir(chave))

    def _tique(self):
        if not getattr(self, "lbl_hora", None) or not self.lbl_hora.winfo_exists():
            return
        agora = dt.datetime.now()
        self.lbl_hora.configure(text=agora.strftime("%H:%M"))
        self.lbl_data.configure(text=data_extenso(agora.date()))
        self.after(20000, self._tique)

    def _nova_tarefa(self):
        nova_tarefa(self)
        self.redesenhar()

    def _dica_inicial(self):
        f = tk.Frame(self.cv, bg="#312e81", padx=14, pady=10, highlightthickness=1, highlightbackground="#a5b4fc")
        tk.Label(f, text="Bem-vindo à sua área de trabalho!", bg="#312e81", fg="white",
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(f, text="• Dois cliques num ícone abrem a função.\n• Arraste os ícones para organizar.\n"
                         "• Botão direito no fundo: novos atalhos, notas e papel de parede.\n"
                         "• Iniciar (canto inferior esquerdo): todas as funções.\n"
                         "• Em cada função, o botão «? Como usar» explica cada parte.",
                 bg="#312e81", fg="#e0e7ff", justify="left", font=("Segoe UI", 10)).pack(anchor="w", pady=4)
        b = ttk.Button(f, text="Entendi", command=lambda: (espaco.alterar(dicas_vistas=True), self.redesenhar()))
        b.pack(anchor="e")
        self.cv.create_window(self._tam[0] // 2, self._tam[1] - 24, window=f, anchor="s", tags="dica")


# ====================================================================== ações comuns
def abrir_alvo(app, tipo: str, alvo: str) -> None:
    if tipo == "funcao":
        app.abrir(alvo)
    elif tipo == "site":
        webbrowser.open(alvo)
    elif not os.path.exists(alvo):
        messagebox.showwarning(TITULO, f"Não encontrei:\n{alvo}\n\nEle pode ter sido movido ou apagado.")
    elif tipo == "arquivo" and hasattr(app, "abrir_arquivo"):
        app.abrir_arquivo(alvo)
    else:
        os.startfile(alvo)  # noqa: S606 — abrir no programa padrão do Windows


def _explorador(caminho: str) -> None:
    import subprocess
    if os.path.isdir(caminho):
        os.startfile(caminho)  # noqa: S606
    else:
        subprocess.Popen(["explorer", "/select,", os.path.normpath(caminho)])  # noqa: S603,S607


def escolher_funcao(pai, ao_escolher, titulo: str = "Escolha a função") -> None:
    """Janelinha com busca para escolher uma função do app."""
    j = tk.Toplevel(pai)
    j.title(titulo)
    j.geometry("460x520")
    j.transient(pai.winfo_toplevel())
    var = tk.StringVar()
    e = ttk.Entry(j, textvariable=var, font=("Segoe UI", 11))
    e.pack(fill="x", padx=10, pady=10)
    lb = tk.Listbox(j, font=("Segoe UI", 10), activestyle="none")
    lb.pack(fill="both", expand=True, padx=10)
    chaves: list[str] = []

    def filtrar(*_):
        termo = cat._sem_acento(var.get())
        lb.delete(0, "end")
        chaves.clear()
        for c, t in sorted(cat.TITULOS.items(), key=lambda kv: cat._sem_acento(kv[1])):
            if c == "area_trabalho":
                continue
            if termo in cat._sem_acento(t + " " + cat.DESCRICOES.get(c, "")):
                chaves.append(c)
                lb.insert("end", f"  {t}   —   {cat.CATEGORIA.get(c, '')}")

    def ok(_=None):
        sel = lb.curselection()
        if sel:
            j.destroy()
            ao_escolher(chaves[sel[0]])
    var.trace_add("write", filtrar)
    filtrar()
    lb.bind("<Double-Button-1>", ok)
    lb.bind("<Return>", ok)
    ttk.Button(j, text="Escolher", command=ok).pack(pady=8)
    e.focus_set()


def trocar_papel_parede(pai, depois) -> None:
    m = tk.Menu(pai, tearoff=0)

    def capa():
        espaco.alterar(papel_parede="capa")
        depois()

    def imagem():
        a = filedialog.askopenfilename(title="Imagem do papel de parede", parent=pai,
                                       filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if a:
            espaco.alterar(papel_parede=a)
            depois()

    def cor():
        c = colorchooser.askcolor(title="Cor do papel de parede", parent=pai)[1]
        if c:
            espaco.alterar(papel_parede=c)
            depois()
    m.add_command(label="Capa do app (padrão)", command=capa)
    m.add_command(label="Uma imagem do computador…", command=imagem)
    m.add_command(label="Uma cor lisa…", command=cor)
    x, y = pai.winfo_pointerxy()
    m.tk_popup(x, y)


def nova_tarefa(pai) -> None:
    texto = simpledialog.askstring(TITULO, "Tarefa:", parent=pai)
    if not texto or not texto.strip():
        return
    prazo = simpledialog.askstring(TITULO, "Prazo (dd/mm/aaaa) — deixe vazio se não tiver:", parent=pai) or ""
    iso = ""
    if prazo.strip():
        try:
            iso = dt.datetime.strptime(prazo.strip(), "%d/%m/%Y").date().isoformat()
        except ValueError:
            messagebox.showwarning(TITULO, "Data inválida; a tarefa foi criada sem prazo.", parent=pai)
    espaco.adicionar_tarefa(texto.strip(), iso)


# ====================================================================== barra de tarefas
class BarraTarefas(tk.Frame):
    FUNDO = "#0b1026"

    def __init__(self, pai, app):
        super().__init__(pai, bg=self.FUNDO, height=46)
        self.app = app
        self.pack_propagate(False)
        ini = tk.Frame(self, bg=self.FUNDO, cursor="hand2", padx=8)
        ini.pack(side="left", fill="y")
        try:
            self._ic = recursos.imagem_tk("icone64.png", (30, 30))
            tk.Label(ini, image=self._ic, bg=self.FUNDO).pack(side="left")
        except Exception:  # noqa: BLE001
            pass
        tk.Label(ini, text=" Iniciar", bg=self.FUNDO, fg="white", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.btn_iniciar = ini
        for w in (ini, *ini.winfo_children()):
            w.bind("<Button-1>", lambda e: self.app.alternar_menu_iniciar())
        Dica(ini, "Menu Iniciar: todas as funções, fixados e mais usadas")

        self.var_busca = tk.StringVar()
        caixa = tk.Frame(self, bg="#1e293b", padx=6)
        caixa.pack(side="left", fill="y", pady=7, padx=(6, 10))
        tk.Label(caixa, text="⌕", bg="#1e293b", fg="#94a3b8", font=("Segoe UI Symbol", 11)).pack(side="left")
        self.ent_busca = tk.Entry(caixa, textvariable=self.var_busca, bg="#1e293b", fg="white", relief="flat",
                                  insertbackground="white", font=("Segoe UI", 10), width=22)
        self.ent_busca.pack(side="left", fill="y")
        self._placeholder()
        self.ent_busca.bind("<FocusIn>", self._limpa_placeholder)
        self.ent_busca.bind("<KeyRelease>", lambda e: self.app.abrir_menu_iniciar(self.var_busca.get())
                            if e.keysym not in ("Escape",) else self.app.fechar_popups())
        self.ent_busca.bind("<Return>", lambda e: self.app.menu_iniciar.abrir_primeiro())

        # direita: área de trabalho, relógio, sino
        mostrar = tk.Frame(self, bg="#334155", width=6, cursor="hand2")
        mostrar.pack(side="right", fill="y")
        mostrar.bind("<Button-1>", lambda e: self.app.abrir("area_trabalho"))
        Dica(mostrar, "Mostrar a área de trabalho")
        self.lbl_relogio = tk.Label(self, bg=self.FUNDO, fg="white", font=("Segoe UI", 9), justify="right", padx=10)
        self.lbl_relogio.pack(side="right")
        Dica(self.lbl_relogio, lambda: data_extenso())
        self.sino = tk.Label(self, text="🔔", bg=self.FUNDO, fg="white", cursor="hand2",
                             font=("Segoe UI Emoji", 13), padx=6)
        self.sino.pack(side="right")
        self.sino.bind("<Button-1>", lambda e: self.app.alternar_notificacoes())
        Dica(self.sino, "Notificações do app (vencimentos, tarefas, mensagens…)")
        self.badge = tk.Label(self, text="", bg="#e11d48", fg="white", font=("Segoe UI", 8, "bold"), padx=4)
        calc = tk.Label(self, text="▦", bg=self.FUNDO, fg="#cbd5e1", cursor="hand2", font=("Segoe UI Symbol", 13),
                        padx=6)
        calc.pack(side="right")
        calc.bind("<Button-1>", lambda e: self.app.abrir("calculadora") if "calculadora" in cat.TITULOS else None)
        Dica(calc, "Calculadora")
        self.botoes = tk.Frame(self, bg=self.FUNDO)
        self.botoes.pack(side="left", fill="both", expand=True)
        self._tique()

    def _placeholder(self):
        if not self.var_busca.get():
            self.ent_busca.configure(fg="#94a3b8")
            self.var_busca.set("Pesquisar funções…")
            self._ph = True

    def _limpa_placeholder(self, _=None):
        if getattr(self, "_ph", False):
            self.var_busca.set("")
            self.ent_busca.configure(fg="white")
            self._ph = False

    def resetar_busca(self):
        self.var_busca.set("")
        self.app.focus_set()
        self._placeholder()

    def _tique(self):
        agora = dt.datetime.now()
        self.lbl_relogio.configure(text=agora.strftime("%H:%M\n%d/%m/%Y"))
        self.after(15000, self._tique)

    def atualizar_badge(self, n: int) -> None:
        if n:
            self.badge.configure(text=str(n) if n < 100 else "99+")
            self.badge.place(in_=self.sino, relx=1.0, x=-4, y=4, anchor="ne")
            self.badge.lift()
        else:
            self.badge.place_forget()

    def atualizar(self) -> None:
        for w in self.botoes.winfo_children():
            w.destroy()
        fixados = [c for c in espaco.ler()["fixados"] if c in cat.TITULOS]
        abertas = [c for c in self.app.abertas if c in cat.TITULOS]
        ordem = fixados + [c for c in abertas if c not in fixados]
        destaque = espaco.ler().get("cor_destaque", "#6d28d9")
        for c in ordem:
            aberta, ativa = c in abertas, c == self.app.atual
            bg = "#1e293b" if ativa else self.FUNDO
            f = tk.Frame(self.botoes, bg=bg, cursor="hand2", padx=6)
            f.pack(side="left", fill="y", padx=1)
            ic = tk.Canvas(f, width=26, height=26, bg=bg, highlightthickness=0)
            ic.pack(side="left", pady=8)
            _arredondado(ic, 1, 1, 25, 25, 6, fill=cat.CORES.get(c, "#475569"))
            s = cat.SIMBOLOS.get(c, "?")
            ic.create_text(13, 13, text=s, fill="white", font=_fonte_simbolo(s, 10 if len(s) < 3 else 7))
            if aberta:
                t = cat.TITULOS[c]
                tk.Label(f, text=t if len(t) <= 18 else t[:17] + "…", bg=bg, fg="white",
                         font=("Segoe UI", 9)).pack(side="left", padx=(5, 2))
                tk.Frame(f, bg=destaque if ativa else "#64748b", height=3).place(relx=0.15, rely=1.0, relwidth=0.7,
                                                                                    anchor="sw")
            for w in (f, *f.winfo_children()):
                w.bind("<Button-1>", lambda e, c=c: self._clique(c))
                w.bind("<Button-3>", lambda e, c=c: self._menu(e, c))
            Dica(f, lambda c=c: f"{cat.TITULOS.get(c, c)}\n{cat.DESCRICOES.get(c, '')}")

    def _clique(self, c):
        if c == self.app.atual:
            self.app.abrir("area_trabalho")      # como no Windows: clicar na janela ativa "minimiza"
        else:
            self.app.abrir(c)

    def _menu(self, e, c):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label=f"Abrir {cat.TITULOS.get(c, c)}", command=lambda: self.app.abrir(c))
        m.add_command(label="Como usar…", command=lambda: self.app.mostrar_ajuda(c, abrir_tela=True))
        if c in espaco.ler()["fixados"]:
            m.add_command(label="Desafixar da barra", command=lambda: (espaco.fixar(c, False), self.atualizar()))
        else:
            m.add_command(label="Fixar na barra", command=lambda: (espaco.fixar(c), self.atualizar()))
        if not espaco.esta_na_area("funcao", c):
            m.add_command(label="Colocar na área de trabalho",
                          command=lambda: (espaco.adicionar_icone("funcao", c, cat.TITULOS.get(c, c), LINHAS),
                                           self.app.area_trabalho.redesenhar()))
        if c in self.app.abertas:
            m.add_separator()
            m.add_command(label="Fechar", command=lambda: self.app.fechar(c))
        m.tk_popup(e.x_root, e.y_root)


# ====================================================================== menu Iniciar
class MenuIniciar(tk.Frame):
    FUNDO = "#111827"

    def __init__(self, pai, app):
        super().__init__(pai, bg=self.FUNDO, highlightthickness=1, highlightbackground="#4c1d95")
        self.app = app
        topo = tk.Frame(self, bg=self.FUNDO, padx=14, pady=12)
        topo.pack(fill="x")
        self.var = tk.StringVar()
        self.ent = tk.Entry(topo, textvariable=self.var, bg="#1f2937", fg="white", insertbackground="white",
                            relief="flat", font=("Segoe UI", 12))
        self.ent.pack(fill="x", ipady=6)
        self.var.trace_add("write", lambda *_: self._montar())
        self.ent.bind("<Return>", lambda e: self.abrir_primeiro())
        self.ent.bind("<Escape>", lambda e: self.app.fechar_popups())
        corpo = tk.Frame(self, bg=self.FUNDO)
        corpo.pack(fill="both", expand=True)
        self.cv = tk.Canvas(corpo, bg=self.FUNDO, highlightthickness=0)
        sb = ttk.Scrollbar(corpo, command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(fill="both", expand=True)
        self.interno = tk.Frame(self.cv, bg=self.FUNDO)
        self._jan = self.cv.create_window(0, 0, window=self.interno, anchor="nw")
        self.interno.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self._jan, width=e.width))
        self.bind_all("<MouseWheel>", self._rolar, add="+")
        rod = tk.Frame(self, bg="#0b1026", padx=12, pady=8)
        rod.pack(fill="x", side="bottom")
        nome = espaco.ler().get("nome") or os.environ.get("USERNAME", "")
        av = tk.Canvas(rod, width=30, height=30, bg="#0b1026", highlightthickness=0)
        av.pack(side="left")
        av.create_oval(1, 1, 29, 29, fill="#6d28d9", outline="")
        av.create_text(15, 15, text=(nome[:1] or "?").upper(), fill="white", font=("Segoe UI", 11, "bold"))
        self.lbl_nome = tk.Label(rod, text=nome, bg="#0b1026", fg="white", font=("Segoe UI", 10))
        self.lbl_nome.pack(side="left", padx=8)
        for txt, cmd in (("Personalizar", lambda: self._ir("meu_espaco")),
                         ("Todas as funções", lambda: self._ir("inicio")),
                         ("Área de trabalho", lambda: self._ir("area_trabalho"))):
            b = tk.Label(rod, text=txt, bg="#0b1026", fg="#c4b5fd", cursor="hand2", font=("Segoe UI", 9, "underline"),
                         padx=6)
            b.pack(side="right")
            b.bind("<Button-1>", lambda e, c=cmd: c())
        self.primeiro: str | None = None

    def _rolar(self, e):
        if self.winfo_ismapped() and str(e.widget).startswith(str(self)):
            self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def _ir(self, c):
        self.app.fechar_popups()
        self.app.abrir(c)

    def abrir_primeiro(self):
        if self.primeiro:
            self._ir(self.primeiro)

    def mostrar(self, termo: str = "") -> None:
        self.lbl_nome.configure(text=espaco.ler().get("nome") or os.environ.get("USERNAME", ""))
        if self.var.get() != termo:
            self.var.set(termo)
        else:
            self._montar()
        self.ent.focus_set()
        self.ent.icursor("end")

    def _titulo(self, texto):
        tk.Label(self.interno, text=texto, bg=self.FUNDO, fg="#c4b5fd", font=("Segoe UI", 10, "bold"),
                 anchor="w", padx=14).pack(fill="x", pady=(10, 4))

    def _linha(self, c, mostrar_cat=False):
        f = tk.Frame(self.interno, bg=self.FUNDO, cursor="hand2", padx=14, pady=3)
        f.pack(fill="x")
        ic = tk.Canvas(f, width=28, height=28, bg=self.FUNDO, highlightthickness=0)
        ic.pack(side="left")
        _arredondado(ic, 1, 1, 27, 27, 6, fill=cat.CORES.get(c, "#475569"))
        s = cat.SIMBOLOS.get(c, "?")
        ic.create_text(14, 14, text=s, fill="white", font=_fonte_simbolo(s, 11 if len(s) < 3 else 7))
        tx = tk.Frame(f, bg=self.FUNDO)
        tx.pack(side="left", padx=10, fill="x", expand=True)
        tk.Label(tx, text=cat.TITULOS.get(c, c), bg=self.FUNDO, fg="white", font=("Segoe UI", 10), anchor="w").pack(
            fill="x")
        sub = cat.DESCRICOES.get(c, "")
        if mostrar_cat:
            sub = f"{cat.CATEGORIA.get(c, '')} · {sub}"
        tk.Label(tx, text=sub, bg=self.FUNDO, fg="#94a3b8", font=("Segoe UI", 8), anchor="w").pack(fill="x")
        todos = [f, ic, tx, *tx.winfo_children()]

        def entra(_):
            for w in todos:
                w.configure(bg="#1f2937")

        def sai(_):
            for w in todos:
                w.configure(bg=self.FUNDO)
        for w in todos:
            w.bind("<Button-1>", lambda e, c=c: self._ir(c))
            w.bind("<Enter>", entra)
            w.bind("<Leave>", sai)
            w.bind("<Button-3>", lambda e, c=c: self.app.barra_tarefas._menu(e, c))

    def _grade(self, chaves):
        g = tk.Frame(self.interno, bg=self.FUNDO, padx=10)
        g.pack(fill="x")
        for i, c in enumerate(chaves):
            f = tk.Frame(g, bg=self.FUNDO, cursor="hand2", width=104, height=78)
            f.grid(row=i // 5, column=i % 5, padx=2, pady=2)
            f.pack_propagate(False)
            ic = tk.Canvas(f, width=36, height=36, bg=self.FUNDO, highlightthickness=0)
            ic.pack(pady=(6, 2))
            _arredondado(ic, 1, 1, 35, 35, 8, fill=cat.CORES.get(c, "#475569"))
            s = cat.SIMBOLOS.get(c, "?")
            ic.create_text(18, 18, text=s, fill="white", font=_fonte_simbolo(s, 13 if len(s) < 3 else 8))
            t = cat.TITULOS.get(c, c)
            tk.Label(f, text=t if len(t) < 26 else t[:24] + "…", bg=self.FUNDO, fg="white", font=("Segoe UI", 8),
                     wraplength=98).pack()
            for w in (f, *f.winfo_children()):
                w.bind("<Button-1>", lambda e, c=c: self._ir(c))
                w.bind("<Button-3>", lambda e, c=c: self.app.barra_tarefas._menu(e, c))
            Dica(f, lambda c=c: cat.DESCRICOES.get(c, ""))

    def _montar(self):
        for w in self.interno.winfo_children():
            w.destroy()
        termo = cat._sem_acento(self.var.get().strip())
        self.primeiro = None
        if termo:
            achados = [c for c, t in cat.TITULOS.items() if c != "area_trabalho" and
                       termo in cat._sem_acento(f"{t} {cat.DESCRICOES.get(c, '')} {cat.CATEGORIA.get(c, '')}")]
            def relevancia(c):
                t = cat._sem_acento(cat.TITULOS[c])
                return (0 if t.startswith(termo) else 1 if termo in t else 2, t)
            achados.sort(key=relevancia)
            self._titulo(f"Resultados ({len(achados)})")
            for c in achados[:40]:
                self._linha(c, True)
            if not achados:
                tk.Label(self.interno, text="Nada encontrado. Tente outra palavra (ex.: nota, boleto, juntar).",
                         bg=self.FUNDO, fg="#94a3b8", padx=14).pack(anchor="w")
            self.primeiro = achados[0] if achados else None
        else:
            fix = [c for c in espaco.ler()["fixados"] if c in cat.TITULOS]
            if fix:
                self._titulo("Fixados")
                self._grade(fix)
            usadas = [c for c in espaco.mais_usadas(6) if c in cat.TITULOS and c not in fix]
            if usadas:
                self._titulo("Mais usadas")
                for c in usadas:
                    self._linha(c)
            for nome, _cor, itens in cat.CATALOGO:
                self._titulo(nome)
                for c, *_ in itens:
                    self._linha(c)
        self.cv.yview_moveto(0)


# ====================================================================== painel de notificações
class PainelNotificacoes(tk.Frame):
    FUNDO = "#111827"

    def __init__(self, pai, app):
        super().__init__(pai, bg=self.FUNDO, highlightthickness=1, highlightbackground="#4c1d95")
        self.app = app
        topo = tk.Frame(self, bg=self.FUNDO, padx=12, pady=10)
        topo.pack(fill="x")
        tk.Label(topo, text="Notificações", bg=self.FUNDO, fg="white", font=("Segoe UI", 13, "bold")).pack(side="left")
        for txt, cmd, dica in (("⚙", lambda: (self.app.fechar_popups(), self.app.abrir("meu_espaco"),
                                              self.app.paginas["meu_espaco"].ir_para("Notificações")),
                                "Escolher quais avisos receber"),
                               ("⟳", self._verificar, "Verificar agora"),
                               ("✓✓", self._todas, "Marcar todas como lidas")):
            b = tk.Label(topo, text=txt, bg=self.FUNDO, fg="#c4b5fd", cursor="hand2", font=("Segoe UI Symbol", 11),
                         padx=5)
            b.pack(side="right")
            b.bind("<Button-1>", lambda e, c=cmd: c())
            Dica(b, dica)
        tk.Label(self, text="Os avisos aparecem só aqui dentro do app.", bg=self.FUNDO, fg="#64748b",
                 font=("Segoe UI", 8), padx=12, anchor="w").pack(fill="x")
        corpo = tk.Frame(self, bg=self.FUNDO)
        corpo.pack(fill="both", expand=True)
        self.cv = tk.Canvas(corpo, bg=self.FUNDO, highlightthickness=0)
        sb = ttk.Scrollbar(corpo, command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(fill="both", expand=True)
        self.interno = tk.Frame(self.cv, bg=self.FUNDO)
        self._jan = self.cv.create_window(0, 0, window=self.interno, anchor="nw")
        self.interno.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self._jan, width=e.width))
        rod = tk.Frame(self, bg="#0b1026", padx=12, pady=6)
        rod.pack(fill="x", side="bottom")
        b = tk.Label(rod, text="Limpar as lidas", bg="#0b1026", fg="#c4b5fd", cursor="hand2",
                     font=("Segoe UI", 9, "underline"))
        b.pack(side="right")
        b.bind("<Button-1>", lambda e: (notificacoes.limpar_lidas(), self.montar()))

    def _verificar(self):
        def trabalho():
            notificacoes.verificar()
            self.after(0, self.montar)
        threading.Thread(target=trabalho, daemon=True).start()

    def _todas(self):
        notificacoes.marcar_todas()
        self.montar()

    def montar(self):
        for w in self.interno.winfo_children():
            w.destroy()
        itens = notificacoes.listar()
        self.app.barra_tarefas.atualizar_badge(sum(1 for i in itens if not i["lida"]))
        if not itens:
            tk.Label(self.interno, text="\nNenhuma notificação.\n\nAqui aparecem avisos como boletos perto de\n"
                                        "vencer, tarefas com prazo e mensagens novas.",
                     bg=self.FUNDO, fg="#94a3b8", font=("Segoe UI", 10), justify="center").pack(pady=20)
            return
        agora = dt.datetime.now()
        for n in itens[:80]:
            bg = "#1f2937" if not n["lida"] else self.FUNDO
            f = tk.Frame(self.interno, bg=bg, padx=10, pady=8)
            f.pack(fill="x", pady=1)
            tk.Frame(f, bg="#e11d48" if n["urgente"] and not n["lida"] else ("#6d28d9" if not n["lida"] else bg),
                     width=4).pack(side="left", fill="y", padx=(0, 8))
            simb = notificacoes.TIPOS.get(n["tipo"], ("", "ℹ"))[1]
            tk.Label(f, text=simb, bg=bg, fg="#c4b5fd", font=("Segoe UI Symbol", 13)).pack(side="left", anchor="n")
            tx = tk.Frame(f, bg=bg)
            tx.pack(side="left", fill="x", expand=True, padx=8)
            tk.Label(tx, text=n["titulo"], bg=bg, fg="white", font=("Segoe UI", 10, "bold" if not n["lida"] else ""),
                     anchor="w", justify="left", wraplength=260).pack(fill="x")
            if n["texto"]:
                tk.Label(tx, text=n["texto"], bg=bg, fg="#cbd5e1", font=("Segoe UI", 9), anchor="w", justify="left",
                         wraplength=260).pack(fill="x")
            try:
                q = dt.datetime.fromisoformat(n["quando"])
                seg = (agora - q).total_seconds()
                quando = ("agora" if seg < 90 else f"há {int(seg // 60)} min" if seg < 3600 else
                          f"há {int(seg // 3600)} h" if seg < 86400 else q.strftime("%d/%m %H:%M"))
            except ValueError:
                quando = ""
            tk.Label(tx, text=quando, bg=bg, fg="#64748b", font=("Segoe UI", 8), anchor="w").pack(fill="x")
            acoes = tk.Frame(f, bg=bg)
            acoes.pack(side="right", anchor="n")
            if n.get("chave") and n["chave"] in cat.TITULOS:
                a = tk.Label(acoes, text="Abrir", bg=bg, fg="#a5b4fc", cursor="hand2", font=("Segoe UI", 9, "underline"))
                a.pack()
                a.bind("<Button-1>", lambda e, n=n: self._abrir(n))
            x = tk.Label(acoes, text="×", bg=bg, fg="#94a3b8", cursor="hand2", font=("Segoe UI", 12))
            x.pack()
            x.bind("<Button-1>", lambda e, i=n["id"]: (notificacoes.remover(i), self.montar()))
            Dica(x, "Apagar este aviso")
            if not n["lida"]:
                for w in (f, tx, *tx.winfo_children()):
                    w.bind("<Button-1>", lambda e, i=n["id"]: (notificacoes.marcar_lida(i), self.montar()))

    def _abrir(self, n):
        notificacoes.marcar_lida(n["id"])
        self.app.fechar_popups()
        self.app.abrir(n["chave"])
        pag = self.app.paginas.get(n["chave"])
        if n.get("arg") and hasattr(pag, "precarregar"):
            try:
                pag.precarregar(n["arg"])
            except Exception:  # noqa: BLE001
                pass
        self.app.barra_tarefas.atualizar_badge(notificacoes.nao_lidas())
