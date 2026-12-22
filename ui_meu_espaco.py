"""Tela «Meu espaço»: personalização completa (aparência, ícones, barra de tarefas, tarefas, notificações)."""
from __future__ import annotations

import datetime as dt
import os
import threading
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

import espaco
import notificacoes
import recursos
import ui_inicio as cat
from ui_desktop import LINHAS, escolher_funcao

TITULO = "GoDocs"

AJUDA = """
@meu_espaco
P: Aqui você deixa o app do seu jeito: papel de parede, cor, tamanho dos ícones, quais atalhos ficam na área de trabalho e na barra de tarefas, suas tarefas com prazo e quais avisos quer receber no sino.
1. Escolha uma aba (Aparência, Área de trabalho, Barra de tarefas, Tarefas, Notificações).
2. Faça as mudanças — elas são salvas e aplicadas na hora.
3. Volte para a área de trabalho para ver o resultado.
D: Tudo fica guardado só para o seu usuário neste computador.
D: Também dá para personalizar direto na área de trabalho com o botão direito do mouse.
- Seu nome: Aparece na saudação da área de trabalho e no menu Iniciar.
- Papel de parede: A imagem ou cor do fundo da área de trabalho. «Capa do app» é a imagem padrão.
- Cor de destaque: Cor que marca a função ativa na barra de tarefas.
- Tamanho dos ícones: Tamanho dos ícones da área de trabalho.
- Abrir ícones com um clique: Se marcado, um clique abre; senão, são dois cliques, como no Windows.
- Mostrar o relógio: Mostra hora, data e saudação no canto da área de trabalho.
- Mostrar os próximos vencimentos: Mostra os boletos e as contas que vencem nos próximos 15 dias.
- Mostrar as tarefas: Mostra as tarefas pendentes, com campo para criar uma nova rapidamente.
- Adicionar função: Coloca o ícone de uma função do app na área de trabalho.
- Adicionar arquivo: Coloca um atalho para um arquivo do computador (dois cliques abrem o arquivo).
- Adicionar pasta: Coloca um atalho para uma pasta do computador.
- Adicionar site: Coloca um atalho para um endereço da internet.
- Renomear: Muda o nome que aparece embaixo do ícone.
- Organizar por nome: Coloca os ícones em ordem alfabética, em colunas.
- Restaurar o padrão: Volta os ícones da área de trabalho para os do começo.
- Fixar função: Coloca a função na barra de tarefas (embaixo), sempre à mão.
- Desafixar: Tira a função da barra de tarefas.
- Nova tarefa: Cria uma tarefa; se tiver prazo, você recebe aviso no sino perto da data.
- Concluir / reabrir: Marca a tarefa selecionada como feita (ou volta a pendente).
- Avisar com quantos dias de antecedência: Quantos dias antes do vencimento os avisos começam a aparecer.
- Verificar a cada: De quantos em quantos minutos o app procura novidades para avisar.
- Verificar agora: Procura novidades na hora.
"""


class PaginaMeuEspaco(ttk.Frame):
    def __init__(self, pai, status):
        super().__init__(pai)
        self.status = status
        ttk.Label(self, text="Personalize a sua área de trabalho, os atalhos, as tarefas e os avisos. As mudanças "
                             "são salvas na hora.", foreground="#444", padding=(14, 10, 14, 4)).pack(fill="x")
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        self._aparencia()
        self._icones()
        self._barra()
        self._tarefas()
        self._notificacoes()

    # ------------------------------------------------------------------ utilidades
    def _app(self):
        return self.winfo_toplevel()

    def _aplicar(self):
        app = self._app()
        if hasattr(app, "area_trabalho"):
            app.area_trabalho.redesenhar()
            app.barra_tarefas.atualizar()

    def ir_para(self, aba: str) -> None:
        for i in range(self.nb.index("end")):
            if aba.lower() in self.nb.tab(i, "text").lower():
                self.nb.select(i)

    # ------------------------------------------------------------------ aparência
    def _aparencia(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="  Aparência  ")
        d = espaco.ler()
        ttk.Label(f, text="Seu nome:").grid(row=0, column=0, sticky="w", pady=4)
        self.var_nome = tk.StringVar(value=d.get("nome", ""))
        e = ttk.Entry(f, textvariable=self.var_nome, width=30)
        e.grid(row=0, column=1, sticky="w")
        e.bind("<FocusOut>", lambda _: (espaco.alterar(nome=self.var_nome.get().strip()), self._aplicar()))
        e.bind("<Return>", lambda _: (espaco.alterar(nome=self.var_nome.get().strip()), self._aplicar()))

        ttk.Label(f, text="Papel de parede:").grid(row=1, column=0, sticky="nw", pady=8)
        pp = ttk.Frame(f)
        pp.grid(row=1, column=1, sticky="w", pady=8)
        self.prev = tk.Canvas(pp, width=240, height=135, highlightthickness=1, highlightbackground="#cbd5e1")
        self.prev.grid(row=0, column=0, rowspan=4, padx=(0, 12))
        ttk.Button(pp, text="Capa do app", command=lambda: self._papel("capa")).grid(row=0, column=1, sticky="ew")
        ttk.Button(pp, text="Imagem do computador…", command=self._papel_img).grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Button(pp, text="Cor lisa…", command=self._papel_cor).grid(row=2, column=1, sticky="ew")
        self._mostrar_prev()

        ttk.Label(f, text="Cor de destaque:").grid(row=2, column=0, sticky="w", pady=4)
        self.amostra = tk.Label(f, text="      ", bg=d.get("cor_destaque", "#6d28d9"), cursor="hand2", relief="ridge")
        self.amostra.grid(row=2, column=1, sticky="w")
        self.amostra.bind("<Button-1>", self._cor_destaque)

        ttk.Label(f, text="Tamanho dos ícones:").grid(row=3, column=0, sticky="w", pady=4)
        self.var_tam = tk.StringVar(value={44: "Pequeno", 56: "Médio", 70: "Grande"}.get(d.get("tamanho_icone"), "Médio"))
        cb = ttk.Combobox(f, textvariable=self.var_tam, values=["Pequeno", "Médio", "Grande"], state="readonly", width=12)
        cb.grid(row=3, column=1, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda _: (espaco.alterar(
            tamanho_icone={"Pequeno": 44, "Médio": 56, "Grande": 70}[self.var_tam.get()]), self._aplicar()))

        self.var_um = tk.BooleanVar(value=d.get("clique_simples", False))
        ttk.Checkbutton(f, text="Abrir ícones com um clique (em vez de dois)", variable=self.var_um,
                        command=lambda: espaco.alterar(clique_simples=self.var_um.get())).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(10, 2))
        self.vars_w = {}
        for i, (k, txt) in enumerate((("relogio", "Mostrar o relógio e a saudação"),
                                      ("vencimentos", "Mostrar os próximos vencimentos"),
                                      ("tarefas", "Mostrar as tarefas pendentes"))):
            v = tk.BooleanVar(value=d["widgets"].get(k, True))
            self.vars_w[k] = v
            ttk.Checkbutton(f, text=txt, variable=v, command=self._widgets).grid(row=5 + i, column=0, columnspan=2,
                                                                                 sticky="w", pady=2)
        ttk.Button(f, text="Mostrar de novo as dicas de boas-vindas",
                   command=lambda: (espaco.alterar(dicas_vistas=False), self._aplicar())).grid(
            row=9, column=0, columnspan=2, sticky="w", pady=(14, 0))

    def _mostrar_prev(self):
        pp = espaco.ler().get("papel_parede", "capa")
        self.prev.delete("all")
        if pp.startswith("#"):
            self.prev.configure(bg=pp)
            return
        try:
            self._img_prev = recursos.imagem_tk(recursos.caminho("papel_parede.jpg") if pp == "capa" else pp,
                                                (240, 135), "cobre")
            self.prev.create_image(0, 0, image=self._img_prev, anchor="nw")
        except Exception:  # noqa: BLE001
            self.prev.create_text(120, 67, text="(imagem não encontrada)")

    def _papel(self, valor):
        espaco.alterar(papel_parede=valor)
        self._mostrar_prev()
        self._aplicar()

    def _papel_img(self):
        a = filedialog.askopenfilename(title="Imagem do papel de parede",
                                       filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if a:
            self._papel(a)

    def _papel_cor(self):
        c = colorchooser.askcolor(title="Cor do papel de parede")[1]
        if c:
            self._papel(c)

    def _cor_destaque(self, _=None):
        c = colorchooser.askcolor(title="Cor de destaque", initialcolor=espaco.ler().get("cor_destaque"))[1]
        if c:
            espaco.alterar(cor_destaque=c)
            self.amostra.configure(bg=c)
            self._aplicar()

    def _widgets(self):
        espaco.alterar(widgets={k: v.get() for k, v in self.vars_w.items()})
        self._aplicar()

    # ------------------------------------------------------------------ ícones da área de trabalho
    def _icones(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="  Área de trabalho  ")
        ttk.Label(f, text="Atalhos que aparecem na sua área de trabalho:").pack(anchor="w")
        corpo = ttk.Frame(f)
        corpo.pack(fill="both", expand=True, pady=6)
        self.tv_ic = ttk.Treeview(corpo, columns=("nome", "tipo", "alvo"), show="headings", height=12)
        for c, t, w in (("nome", "Nome", 220), ("tipo", "Tipo", 90), ("alvo", "Abre", 380)):
            self.tv_ic.heading(c, text=t)
            self.tv_ic.column(c, width=w, stretch=c == "alvo")
        self.tv_ic.pack(side="left", fill="both", expand=True)
        bt = ttk.Frame(corpo, padding=(8, 0))
        bt.pack(side="left", fill="y")
        for txt, cmd in (("Adicionar função…", lambda: escolher_funcao(self, self._add_funcao)),
                         ("Adicionar arquivo…", self._add_arq), ("Adicionar pasta…", self._add_pasta),
                         ("Adicionar site…", self._add_site), ("Renomear…", self._renomear),
                         ("Remover", self._remover), ("Organizar por nome", self._organizar),
                         ("Restaurar o padrão", self._restaurar)):
            ttk.Button(bt, text=txt, command=cmd).pack(fill="x", pady=2)
        self._listar_icones()

    _TIPOS = {"funcao": "Função", "arquivo": "Arquivo", "pasta": "Pasta", "site": "Site"}

    def _listar_icones(self):
        self.tv_ic.delete(*self.tv_ic.get_children())
        for i in espaco.ler()["icones"]:
            alvo = cat.TITULOS.get(i["alvo"], i["alvo"]) if i["tipo"] == "funcao" else i["alvo"]
            self.tv_ic.insert("", "end", iid=i["id"], values=(i["nome"], self._TIPOS.get(i["tipo"], ""), alvo))

    def _depois_icones(self):
        self._listar_icones()
        self._aplicar()

    def _add_funcao(self, c):
        espaco.adicionar_icone("funcao", c, cat.TITULOS.get(c, c), LINHAS)
        self._depois_icones()

    def _add_arq(self):
        for a in filedialog.askopenfilenames(title="Arquivos"):
            espaco.adicionar_icone("arquivo", a, os.path.basename(a), LINHAS)
        self._depois_icones()

    def _add_pasta(self):
        p = filedialog.askdirectory(title="Pasta")
        if p:
            espaco.adicionar_icone("pasta", p, os.path.basename(p.rstrip("/\\")) or p, LINHAS)
            self._depois_icones()

    def _add_site(self):
        url = simpledialog.askstring(TITULO, "Endereço do site:", parent=self)
        if url and url.strip():
            url = url.strip() if url.strip().lower().startswith("http") else "https://" + url.strip()
            espaco.adicionar_icone("site", url, url.split("//", 1)[1].split("/")[0], LINHAS)
            self._depois_icones()

    def _sel(self):
        s = self.tv_ic.selection()
        if not s:
            messagebox.showinfo(TITULO, "Selecione um atalho na lista.", parent=self)
        return s[0] if s else None

    def _renomear(self):
        i = self._sel()
        if i:
            novo = simpledialog.askstring(TITULO, "Novo nome:", initialvalue=self.tv_ic.set(i, "nome"), parent=self)
            if novo and novo.strip():
                espaco.alterar_icone(i, nome=novo.strip())
                self._depois_icones()

    def _remover(self):
        i = self._sel()
        if i:
            espaco.remover_icone(i)
            self._depois_icones()

    def _organizar(self):
        espaco.organizar_icones(LINHAS)
        self._depois_icones()

    def _restaurar(self):
        if messagebox.askyesno(TITULO, "Voltar os ícones da área de trabalho para os do começo?", parent=self):
            d = espaco.ler()
            d["icones"] = espaco._padrao()["icones"]
            espaco.gravar(d)
            self._depois_icones()

    # ------------------------------------------------------------------ barra de tarefas
    def _barra(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="  Barra de tarefas  ")
        ttk.Label(f, text="Funções fixadas na barra de baixo (sempre visíveis, um clique para abrir):").pack(anchor="w")
        corpo = ttk.Frame(f)
        corpo.pack(fill="both", expand=True, pady=6)
        self.lb_fix = tk.Listbox(corpo, font=("Segoe UI", 10), height=12)
        self.lb_fix.pack(side="left", fill="both", expand=True)
        bt = ttk.Frame(corpo, padding=(8, 0))
        bt.pack(side="left", fill="y")
        ttk.Button(bt, text="Fixar função…", command=lambda: escolher_funcao(self, self._fixar)).pack(fill="x", pady=2)
        ttk.Button(bt, text="Desafixar", command=self._desafixar).pack(fill="x", pady=2)
        ttk.Button(bt, text="▲ Subir", command=lambda: self._mover_fix(-1)).pack(fill="x", pady=2)
        ttk.Button(bt, text="▼ Descer", command=lambda: self._mover_fix(1)).pack(fill="x", pady=2)
        self._listar_fix()

    def _listar_fix(self):
        self.lb_fix.delete(0, "end")
        self._fix = [c for c in espaco.ler()["fixados"]]
        for c in self._fix:
            self.lb_fix.insert("end", "  " + cat.TITULOS.get(c, c))

    def _fixar(self, c):
        espaco.fixar(c)
        self._listar_fix()
        self._aplicar()

    def _desafixar(self):
        s = self.lb_fix.curselection()
        if s:
            espaco.fixar(self._fix[s[0]], False)
            self._listar_fix()
            self._aplicar()

    def _mover_fix(self, d):
        s = self.lb_fix.curselection()
        if not s:
            return
        i, j = s[0], s[0] + d
        if 0 <= j < len(self._fix):
            self._fix[i], self._fix[j] = self._fix[j], self._fix[i]
            espaco.alterar(fixados=self._fix)
            self._listar_fix()
            self.lb_fix.selection_set(j)
            self._aplicar()

    # ------------------------------------------------------------------ tarefas
    def _tarefas(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="  Tarefas  ")
        linha = ttk.Frame(f)
        linha.pack(fill="x")
        ttk.Label(linha, text="Nova tarefa:").pack(side="left")
        self.var_tarefa = tk.StringVar()
        e = ttk.Entry(linha, textvariable=self.var_tarefa, width=44)
        e.pack(side="left", padx=6)
        ttk.Label(linha, text="Prazo (dd/mm/aaaa):").pack(side="left")
        self.var_prazo = tk.StringVar()
        ttk.Entry(linha, textvariable=self.var_prazo, width=12).pack(side="left", padx=6)
        ttk.Button(linha, text="Adicionar", command=self._add_tarefa).pack(side="left")
        e.bind("<Return>", lambda _: self._add_tarefa())
        corpo = ttk.Frame(f)
        corpo.pack(fill="both", expand=True, pady=8)
        self.tv_t = ttk.Treeview(corpo, columns=("sit", "texto", "prazo"), show="headings", height=12)
        for c, t, w in (("sit", "Situação", 100), ("texto", "Tarefa", 420), ("prazo", "Prazo", 160)):
            self.tv_t.heading(c, text=t)
            self.tv_t.column(c, width=w, stretch=c == "texto")
        self.tv_t.tag_configure("atrasada", foreground="#b91c1c")
        self.tv_t.tag_configure("feita", foreground="#9ca3af")
        self.tv_t.pack(side="left", fill="both", expand=True)
        bt = ttk.Frame(corpo, padding=(8, 0))
        bt.pack(side="left", fill="y")
        ttk.Button(bt, text="Concluir / reabrir", command=self._concluir).pack(fill="x", pady=2)
        ttk.Button(bt, text="Mudar prazo…", command=self._prazo).pack(fill="x", pady=2)
        ttk.Button(bt, text="Apagar", command=self._apagar_tarefa).pack(fill="x", pady=2)
        ttk.Button(bt, text="Apagar as concluídas", command=self._apagar_feitas).pack(fill="x", pady=2)
        self._listar_tarefas()

    def _listar_tarefas(self):
        self.tv_t.delete(*self.tv_t.get_children())
        hoje = dt.date.today()
        ts = sorted(espaco.ler()["tarefas"], key=lambda t: (t["feita"], t.get("prazo") or "9999"))
        for t in ts:
            prazo, tag = "", ()
            if t.get("prazo"):
                d = dt.date.fromisoformat(t["prazo"])
                prazo = d.strftime("%d/%m/%Y") + ("  (" + notificacoes.texto_prazo((d - hoje).days) + ")"
                                                   if not t["feita"] else "")
                if d < hoje and not t["feita"]:
                    tag = ("atrasada",)
            if t["feita"]:
                tag = ("feita",)
            self.tv_t.insert("", "end", iid=t["id"], values=("✔ Feita" if t["feita"] else "Pendente", t["texto"],
                                                             prazo), tags=tag)

    def _data(self, s: str) -> str | None:
        s = s.strip()
        if not s:
            return ""
        try:
            return dt.datetime.strptime(s, "%d/%m/%Y").date().isoformat()
        except ValueError:
            messagebox.showwarning(TITULO, "Use a data no formato dd/mm/aaaa (ex.: 25/12/2026).", parent=self)
            return None

    def _add_tarefa(self):
        texto = self.var_tarefa.get().strip()
        prazo = self._data(self.var_prazo.get())
        if not texto or prazo is None:
            return
        espaco.adicionar_tarefa(texto, prazo)
        self.var_tarefa.set("")
        self.var_prazo.set("")
        self._listar_tarefas()
        self._aplicar()

    def _tsel(self):
        s = self.tv_t.selection()
        return s[0] if s else None

    def _concluir(self):
        i = self._tsel()
        if i:
            feita = next(t["feita"] for t in espaco.ler()["tarefas"] if t["id"] == i)
            espaco.alterar_tarefa(i, feita=not feita)
            self._listar_tarefas()
            self._aplicar()

    def _prazo(self):
        i = self._tsel()
        if i:
            p = self._data(simpledialog.askstring(TITULO, "Novo prazo (dd/mm/aaaa), vazio = sem prazo:",
                                                  parent=self) or "")
            if p is not None:
                espaco.alterar_tarefa(i, prazo=p)
                self._listar_tarefas()
                self._aplicar()

    def _apagar_tarefa(self):
        i = self._tsel()
        if i:
            espaco.remover_tarefa(i)
            self._listar_tarefas()
            self._aplicar()

    def _apagar_feitas(self):
        d = espaco.ler()
        d["tarefas"] = [t for t in d["tarefas"] if not t["feita"]]
        espaco.gravar(d)
        self._listar_tarefas()
        self._aplicar()

    # ------------------------------------------------------------------ notificações
    def _notificacoes(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="  Notificações  ")
        ttk.Label(f, text="Quais avisos você quer receber no sino (eles aparecem só dentro do app):").pack(anchor="w")
        pref = notificacoes.preferencias()
        self.vars_n = {}
        caixa = ttk.Frame(f, padding=(0, 6))
        caixa.pack(fill="x")
        for i, (k, (txt, _s)) in enumerate(notificacoes.TIPOS.items()):
            v = tk.BooleanVar(value=pref["tipos"].get(k, True))
            self.vars_n[k] = v
            ttk.Checkbutton(caixa, text=txt, variable=v, command=self._gravar_n).grid(row=i // 2, column=i % 2,
                                                                                      sticky="w", padx=(0, 30), pady=2)
        linha = ttk.Frame(f, padding=(0, 10))
        linha.pack(fill="x")
        ttk.Label(linha, text="Avisar com quantos dias de antecedência:").pack(side="left")
        self.var_dias = tk.IntVar(value=pref["dias"])
        sp = ttk.Spinbox(linha, from_=0, to=60, textvariable=self.var_dias, width=5, command=self._gravar_n)
        sp.pack(side="left", padx=6)
        sp.bind("<FocusOut>", lambda _: self._gravar_n())
        ttk.Label(linha, text="   Verificar a cada:").pack(side="left")
        self.var_int = tk.IntVar(value=pref["intervalo_min"])
        sp2 = ttk.Spinbox(linha, from_=1, to=240, textvariable=self.var_int, width=5, command=self._gravar_n)
        sp2.pack(side="left", padx=6)
        sp2.bind("<FocusOut>", lambda _: self._gravar_n())
        ttk.Label(linha, text="minutos").pack(side="left")
        self.lbl_n = ttk.Label(f, text="", foreground="#065f46")
        ttk.Button(f, text="Verificar agora", command=self._verificar).pack(anchor="w", pady=6)
        self.lbl_n.pack(anchor="w")

    def _gravar_n(self):
        try:
            dias, inter = int(self.var_dias.get()), int(self.var_int.get())
        except (tk.TclError, ValueError):
            return
        notificacoes.gravar_preferencias({k: v.get() for k, v in self.vars_n.items()}, dias, inter)

    def _verificar(self):
        self.lbl_n.configure(text="Verificando…")

        def trabalho():
            n = notificacoes.verificar()
            self.after(0, lambda: (self.lbl_n.configure(text=f"Pronto: {n} aviso(s) novo(s)."),
                                   self._app().atualizar_notificacoes()
                                   if hasattr(self._app(), "atualizar_notificacoes") else None))
        threading.Thread(target=trabalho, daemon=True).start()
