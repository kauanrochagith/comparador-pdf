"""Grade da planilha: desenho só da parte visível, seleção, teclado e edição dentro da célula."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

import formulas as F
import planilha_modelo as M

ALT, LARG_NUM, ALT_CAB = 22, 46, 22


class Grade(tk.Canvas):
    """Continua leve mesmo com milhares de linhas, porque só desenha o que aparece."""

    cur_edicao = (1, 1)

    def __init__(self, pai, dono):
        super().__init__(pai, bg="white", highlightthickness=0, takefocus=1)
        self.dono = dono
        self.l0 = self.c0 = 1
        self.anc = self.cur = (1, 1)
        self._pend = None
        self._arr = None
        self._fontes = {}
        self.editor: tk.Entry | None = None
        self._ins = None                      # trecho da fórmula inserido por clique (início, fim)
        self.bind("<Configure>", lambda e: self.redesenhar())
        self.bind("<Button-1>", self._clique)
        self.bind("<B1-Motion>", self._arrastar)
        self.bind("<ButtonRelease-1>", self._soltar)
        self.bind("<Double-Button-1>", self._duplo)
        self.bind("<Button-3>", self._menu)
        self.bind("<Motion>", self._mover)
        self.bind("<MouseWheel>", lambda e: self.rolar(-3 if e.delta > 0 else 3, 0))
        self.bind("<Shift-MouseWheel>", lambda e: self.rolar(0, -1 if e.delta > 0 else 1))
        self.bind("<Key>", self._tecla)

    # ------------------------------------------------------------------ geometria
    @property
    def aba(self):
        return self.dono.aba

    def larg(self, c):
        return self.aba.larg.get(c, M.LARGURA_PADRAO)

    def linhas_visiveis(self):
        """[(linha, y)] — inclui a 1ª linha fixa quando congelada."""
        out, y, h = [], ALT_CAB, self.winfo_height()
        l = self.l0
        if self.aba.congelar:
            out.append((1, y))
            y += ALT
            l = max(l, 2)
        while y < h and l <= M.MAX_LINHAS:
            out.append((l, y))
            y += ALT
            l += 1
        return out

    def colunas_visiveis(self):
        out, x, w, c = [], LARG_NUM, self.winfo_width(), self.c0
        while x < w and c <= M.MAX_COLUNAS:
            out.append((c, x, self.larg(c)))
            x += self.larg(c)
            c += 1
        return out

    def em(self, x, y):
        """Posição da tela -> (linha, coluna); 0 = cabeçalho."""
        l = c = 0
        if y >= ALT_CAB:
            l = next((a for a, yy in self.linhas_visiveis() if yy <= y < yy + ALT), self.l0)
        if x >= LARG_NUM:
            cols = self.colunas_visiveis()
            c = next((a for a, xx, w in cols if xx <= x < xx + w), cols[-1][0] if cols else 1)
        return l, c

    def caixa(self, l, c):
        y = next((yy for a, yy in self.linhas_visiveis() if a == l), None)
        x = next(((xx, w) for a, xx, w in self.colunas_visiveis() if a == c), None)
        return None if y is None or x is None else (x[0], y, x[1], ALT)

    def selecao(self):
        (a, b), (c, d) = self.anc, self.cur
        return min(a, c), min(b, d), max(a, c), max(b, d)

    def selecao_usada(self):
        """Seleção cortada na área com dados (coluna inteira não vira 100 mil células)."""
        l1, c1, l2, c2 = self.selecao()
        ul, uc = self.aba.usado()
        return l1, c1, min(l2, max(ul, l1)), min(c2, max(uc, c1))

    def celulas(self):
        """Células para formatar: a seleção exata, ou a parte usada quando é linha/coluna inteira."""
        l1, c1, l2, c2 = self.selecao()
        u = self.selecao_usada()
        if l2 == M.MAX_LINHAS:
            l2 = u[2]
        if c2 == M.MAX_COLUNAS:
            c2 = u[3]
        return [(l, c) for l in range(l1, l2 + 1) for c in range(c1, c2 + 1)]

    # ------------------------------------------------------------------ desenho
    def redesenhar(self):
        if self._pend is None:
            self._pend = self.after_idle(self._desenhar)

    def fonte(self, f):
        k = (bool(f.get("b")), bool(f.get("i")), bool(f.get("u")))
        if k not in self._fontes:
            self._fontes[k] = tkfont.Font(family="Segoe UI", size=9, weight="bold" if k[0] else "normal",
                                          slant="italic" if k[1] else "roman", underline=k[2])
        return self._fontes[k]

    @staticmethod
    def _cabe(txt, fonte, larg, numero):
        if fonte.measure(txt) <= larg:
            return txt
        if numero:
            return "#" * max(int(larg / max(fonte.measure("#"), 1)), 1)
        a, b = 0, len(txt)
        while a < b:
            m = (a + b + 1) // 2
            if fonte.measure(txt[:m]) <= larg:
                a = m
            else:
                b = m - 1
        return txt[:a]

    def _desenhar(self):
        self._pend = None
        self.delete("all")
        aba, p = self.aba, self.dono.pasta
        lins, cols = self.linhas_visiveis(), self.colunas_visiveis()
        W, H = self.winfo_width(), self.winfo_height()
        l1, c1, l2, c2 = self.selecao()
        ativa = self.dono.ativa()
        for l, y in lins:
            for c, x, w in cols:                                  # 1º o fundo, depois os textos por cima
                fundo = aba.fmt.get((l, c), {}).get("fundo") or "white"
                if l1 <= l <= l2 and c1 <= c <= c2 and (l, c) != ativa and fundo == "white":
                    fundo = "#dbeafe"
                self.create_rectangle(x, y, x + w, y + ALT, fill=fundo, outline="#e5e7eb")
            for c, x, w in cols:
                v = p.valor(aba, l, c)
                if v is None or v == "":
                    continue
                f = aba.fmt.get((l, c), {})
                num = isinstance(v, (int, float)) and not isinstance(v, bool)
                txt, fonte = p.texto(aba, l, c), self.fonte(f)
                disp, al = w - 8, f.get("al") or ("right" if num or hasattr(v, "year") else "left")
                if not num and al == "left":                      # texto comprido avança sobre as vizinhas vazias
                    cc = c + 1
                    while fonte.measure(txt) > disp and cc < c + 12 and (l, cc) not in aba.cel:
                        disp += self.larg(cc)
                        cc += 1
                txt = self._cabe(txt, fonte, disp, num)
                cor = "#dc2626" if isinstance(v, F.Erro) else f.get("cor") or "#111827"
                xx = {"left": x + 4, "right": x + w - 4, "center": x + w / 2}[al]
                self.create_text(xx, y + ALT / 2, text=txt, font=fonte, fill=cor,
                                 anchor={"left": "w", "right": "e", "center": "center"}[al])
            for c, x, w in cols:
                if aba.fmt.get((l, c), {}).get("borda"):
                    self.create_rectangle(x, y, x + w, y + ALT, outline="#6b7280")
        for c, x, w in cols:
            self.create_rectangle(x, 0, x + w, ALT_CAB, fill="#bfdbfe" if c1 <= c <= c2 else "#f1f5f9",
                                  outline="#cbd5e1")
            self.create_text(x + w / 2, ALT_CAB / 2, text=F.col_letras(c), font=("Segoe UI", 9), fill="#334155")
        for l, y in lins:
            self.create_rectangle(0, y, LARG_NUM, y + ALT, fill="#bfdbfe" if l1 <= l <= l2 else "#f1f5f9",
                                  outline="#cbd5e1")
            self.create_text(LARG_NUM / 2, y + ALT / 2, text=str(l), font=("Segoe UI", 8), fill="#334155")
        self.create_rectangle(0, 0, LARG_NUM, ALT_CAB, fill="#e2e8f0", outline="#cbd5e1")
        if aba.congelar:
            self.create_line(0, ALT_CAB + ALT, W, ALT_CAB + ALT, fill="#64748b", width=2)
        vl = [y for l, y in lins if l1 <= l <= l2]
        vc = [(x, w) for c, x, w in cols if c1 <= c <= c2]
        if vl and vc:
            self.create_rectangle(vc[0][0], vl[0], vc[-1][0] + vc[-1][1], vl[-1] + ALT, outline="#2563eb", width=2)
        if self.editor and self._aba_edicao is aba:
            cx = self.caixa(*self.cur_edicao)
            if cx:
                larg = max(cx[2] + 1, min(self.fonte({}).measure(self.editor.get()) + 20, 420))
                self.create_window(cx[0], cx[1], window=self.editor, anchor="nw", height=ALT + 1, width=larg)
        self.dono.ao_rolar()

    # ------------------------------------------------------------------ movimento
    def rolar(self, dl, dc):
        self.l0 = max(1, min(self.l0 + dl, M.MAX_LINHAS))
        self.c0 = max(1, min(self.c0 + dc, M.MAX_COLUNAS))
        self.redesenhar()

    def ir(self, l, c, estender=False):
        l, c = max(1, min(l, M.MAX_LINHAS)), max(1, min(c, M.MAX_COLUNAS))
        self.cur = (l, c)
        if not estender:
            self.anc = (l, c)
        self._mostrar(l, c)
        self.dono.selecao_mudou()
        self.redesenhar()

    def _mostrar(self, l, c):
        fixa = self.aba.congelar
        n = max((self.winfo_height() - ALT_CAB) // ALT - (1 if fixa else 0), 1)
        if not (fixa and l == 1):
            base = max(self.l0, 2) if fixa else self.l0
            if l < base:
                self.l0 = l
            elif l >= base + n:
                self.l0 = l - n + 1
        if c < self.c0:
            self.c0 = c
        while self.c0 < c and sum(self.larg(k) for k in range(self.c0, c + 1)) > self.winfo_width() - LARG_NUM:
            self.c0 += 1

    def _salto(self, dl, dc):
        """Ctrl+seta: vai até a borda do bloco de dados."""
        l, c = self.cur
        cel = self.aba.cel
        ul, uc = self.aba.usado()
        cheio = (l + dl, c + dc) in cel
        while True:
            nl, nc = l + dl, c + dc
            if nl < 1 or nc < 1 or nl > max(ul, 1) or nc > max(uc, 1):
                break
            if cheio and (nl, nc) not in cel:
                break
            l, c = nl, nc
            if not cheio and (l, c) in cel:
                break
        return l, c

    # ------------------------------------------------------------------ mouse
    def _borda_coluna(self, x, y):
        if y < ALT_CAB:
            for c, xx, w in self.colunas_visiveis():
                if abs(x - (xx + w)) <= 4:
                    return c
        return None

    def _mover(self, e):
        self.configure(cursor="sb_h_double_arrow" if self._borda_coluna(e.x, e.y) else "")

    def _clique(self, e):
        l, c = self.em(e.x, e.y)
        if l and c and self.em_formula():
            self._arr = ("ref", (l, c))
            self._inserir_ref((l, c), (l, c))
            return "break"
        if self.editor:
            self.confirmar()
        self.focus_set()
        b = self._borda_coluna(e.x, e.y)
        if b:
            self.dono.guardar()
            self._arr = ("larg", b, e.x, self.larg(b))
            return "break"
        shift = bool(e.state & 1)
        if not l and not c:
            self.dono.selecionar_tudo()
        elif not l:
            self._arr = ("col",)
            self.anc = (1, self.anc[1] if shift else c)
            self.cur = (M.MAX_LINHAS, c)
        elif not c:
            self._arr = ("lin",)
            self.anc = (self.anc[0] if shift else l, 1)
            self.cur = (l, M.MAX_COLUNAS)
        else:
            self._arr = ("cel",)
            self.ir(l, c, shift)
        self.dono.selecao_mudou()
        self.redesenhar()
        return "break"

    def _arrastar(self, e):
        if not self._arr:
            return
        tipo = self._arr[0]
        if tipo == "larg":
            _, c, x, w = self._arr
            self.aba.larg[c] = max(w + e.x - x, 16)
            self.dono.modificar()
            return
        if e.y > self.winfo_height():
            self.l0 += 1
        elif e.y < ALT_CAB and tipo != "col":
            self.l0 = max(1, self.l0 - 1)
        if e.x > self.winfo_width():
            self.c0 = min(self.c0 + 1, M.MAX_COLUNAS)
        elif e.x < LARG_NUM and tipo != "lin":
            self.c0 = max(1, self.c0 - 1)
        l, c = self.em(min(max(e.x, LARG_NUM), self.winfo_width() - 1),
                       min(max(e.y, ALT_CAB), self.winfo_height() - 1))
        if tipo == "ref":
            self._inserir_ref(self._arr[1], (l, c))
            return
        self.cur = {"cel": (l, c), "col": (M.MAX_LINHAS, c), "lin": (l, M.MAX_COLUNAS)}[tipo]
        self.dono.selecao_mudou()
        self.redesenhar()

    def _soltar(self, _):
        self._arr = None

    def _duplo(self, e):
        b = self._borda_coluna(e.x, e.y)
        if b:
            self.dono.ajustar_larguras([b])
            return
        l, c = self.em(e.x, e.y)
        if l and c and not self.editor:
            self.editar()

    def _menu(self, e):
        if self.editor:
            self.confirmar()
        l, c = self.em(e.x, e.y)
        l1, c1, l2, c2 = self.selecao()
        if l and c and not (l1 <= l <= l2 and c1 <= c <= c2):
            self.ir(l, c)
        d = self.dono
        m = tk.Menu(self, tearoff=0)
        for t, f in (("Recortar", lambda: d.copiar(True)), ("Copiar", d.copiar), ("Colar", d.colar),
                     ("Apagar conteúdo", d.apagar), (None, None),
                     ("Inserir linha acima", lambda: d.inserir("linha")), ("Excluir linha(s)", lambda: d.excluir("linha")),
                     ("Inserir coluna à esquerda", lambda: d.inserir("coluna")),
                     ("Excluir coluna(s)", lambda: d.excluir("coluna")), (None, None),
                     ("Ordenar A→Z", lambda: d.ordenar(False)), ("Ordenar Z→A", lambda: d.ordenar(True)),
                     ("Criar gráfico…", d.criar_grafico)):
            if t:
                m.add_command(label=t, command=f)
            else:
                m.add_separator()
        m.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------------ teclado
    def _tecla(self, e):
        ctrl, shift = bool(e.state & 4) and not e.state & 0x20000, bool(e.state & 1)
        l, c = self.cur
        setas = {"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}
        if e.keysym in setas:
            dl, dc = setas[e.keysym]
            self.ir(*(self._salto(dl, dc) if ctrl else (l + dl, c + dc)), shift)
            return "break"
        if ctrl:
            d = self.dono
            acao = {"c": d.copiar, "x": lambda: d.copiar(True), "v": d.colar, "z": d.desfazer, "y": d.refazer,
                    "d": d.preencher, "b": lambda: d.alternar("b"), "i": lambda: d.alternar("i"),
                    "u": lambda: d.alternar("u"), "s": d.salvar, "o": d.abrir_dialogo, "n": d.menu_novo,
                    "f": d.localizar, "p": d.imprimir, "a": d.selecionar_tudo, "home": lambda: self.ir(1, 1),
                    "end": lambda: self.ir(*self.aba.usado())}.get(e.keysym.lower())
            if acao:
                acao()
                return "break"
            return None
        pag = max((self.winfo_height() - ALT_CAB) // ALT - 1, 1)
        mov = {"Return": (l + (-1 if shift else 1), c), "Tab": (l, c + (-1 if shift else 1)),
               "ISO_Left_Tab": (l, c - 1), "Home": (l, 1), "Prior": (l - pag, c), "Next": (l + pag, c)}.get(e.keysym)
        if mov:
            self.ir(*mov)
        elif e.keysym == "Delete":
            self.dono.apagar()
        elif e.keysym == "F2":
            self.editar()
        elif e.keysym == "BackSpace":
            self.editar("")
        elif e.char and e.char.isprintable():
            self.editar(e.char)
        else:
            return None
        return "break"

    # ------------------------------------------------------------------ edição na célula
    def editar(self, inicio: str | None = None):
        if self.editor:
            return
        l, c = self.dono.ativa()
        self.ir(l, c)
        self.cur_edicao = (l, c)
        self._aba_edicao = self.aba
        ed = tk.Entry(self, font=("Segoe UI", 9), relief="solid", bd=1, highlightthickness=0)
        ed.insert(0, self.aba.cel.get((l, c), "") if inicio is None else inicio)
        self.editor = ed
        self._ins = None
        for tec, dl, dc in (("<Return>", 1, 0), ("<Shift-Return>", -1, 0), ("<Tab>", 0, 1), ("<Shift-Tab>", 0, -1)):
            ed.bind(tec, lambda e, a=dl, b=dc: (self.confirmar(a, b), "break")[1])
        if inicio is not None:            # digitou direto: setas para cima/baixo confirmam, como no Excel
            ed.bind("<Up>", lambda e: (self.confirmar(-1, 0), "break")[1])
            ed.bind("<Down>", lambda e: (self.confirmar(1, 0), "break")[1])
        ed.bind("<Escape>", lambda e: (self.cancelar(), "break")[1])
        ed.bind("<KeyRelease>", lambda e: self.editando())
        ed.bind("<Key>", lambda e: setattr(self, "_ins", None))
        ed.focus_set()
        ed.icursor("end")
        self.editando()

    def editando(self):
        if self.editor:
            self.dono.var_formula.set(self.editor.get())
            self.redesenhar()

    def em_formula(self):
        """Escrevendo uma fórmula num ponto que aceita referência (depois de = + - ( ; etc.)."""
        ed = self.editor
        if not ed or not ed.get().startswith("="):
            return False
        return self._ins is not None or ed.get()[:ed.index("insert")].rstrip()[-1:] in tuple("=+-*/^&(;:<>")

    def _inserir_ref(self, a, b):
        ed = self.editor
        l1, l2 = sorted((a[0], b[0]))
        c1, c2 = sorted((a[1], b[1]))
        ref = f"{F.col_letras(c1)}{l1}" + (f":{F.col_letras(c2)}{l2}" if a != b else "")
        if self.aba is not self._aba_edicao:
            n = self.aba.nome
            ref = (n if n.isalnum() else f"'{n}'") + "!" + ref
        if self._ins:
            ed.delete(*self._ins)
            pos = self._ins[0]
        else:
            pos = ed.index("insert")
        ed.insert(pos, ref)
        self._ins = (pos, pos + len(ref))
        ed.icursor(pos + len(ref))
        ed.focus_set()
        self.editando()

    def confirmar(self, dl=0, dc=0) -> None:
        if not self.editor:
            return
        txt = self.editor.get()
        if txt.startswith("=") and len(txt) > 1:
            txt += ")" * max(txt.count("(") - txt.count(")"), 0)          # fecha parênteses esquecidos, como o Excel
        aba, (l, c) = self._aba_edicao, self.cur_edicao
        self.editor.destroy()
        self.editor = None
        self._ins = None
        if aba is not self.aba and aba in self.dono.pasta.abas:
            self.dono.trocar_aba(self.dono.pasta.abas.index(aba))
        if txt != aba.cel.get((l, c), ""):
            self.dono.guardar()
            self.dono.pasta.definir(aba, l, c, txt)
            self.dono.modificar()
        self.focus_set()
        self.ir(l + dl, c + dc)

    def cancelar(self):
        if self.editor:
            self.editor.destroy()
            self.editor = None
            self._ins = None
            self.focus_set()
            self.dono.selecao_mudou()
            self.redesenhar()
