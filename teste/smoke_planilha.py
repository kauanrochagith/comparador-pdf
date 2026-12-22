"""Planilha: digitação, fórmulas por clique, formatos, ordenar, gráficos, arquivos."""
import os, sys, time
sys.path.insert(0, os.path.join(os.getcwd(), "teste"))
import kit  # noqa: E402
w = kit.iniciar("smoke_planilha")


class Ev:
    def __init__(s, keysym="", char="", state=0, x=0, y=0):
        s.keysym, s.char, s.state, s.x, s.y = keysym, char, state, x, y


def roteiro():
    w.abrir("planilha")
    yield from kit.pausa(0.6)
    p = w.paginas["planilha"]
    g = p.grade
    C = kit.checar

    def dig(ref, txt):
        p.selecionar(ref); g.editar(txt); g.confirmar(1, 0)

    def clicar(l, c):
        x = g.caixa(l, c); g._clique(Ev(x=x[0] + 8, y=x[1] + 5)); g._soltar(None)

    for i, (n, q, v) in enumerate([("Produto", "Qtd", "Preço"), ("Caneta", "10", "R$ 1,50"),
                                   ("Caderno", "4", "R$ 12,90"), ("Borracha", "25", "R$ 0,80")], 1):
        dig(f"A{i}", n); dig(f"B{i}", q); dig(f"C{i}", v)
    dig("D1", "Total")
    p.selecionar("D2"); g._tecla(Ev("equal", "="))
    clicar(2, 2); g.editor.insert("end", "*"); g._ins = None; clicar(2, 3)
    C("clicar na célula insere a referência", g.editor.get() == "=B2*C2", g.editor.get())
    g.confirmar(1, 0)
    p.selecionar("D2:D4"); p.preencher()
    C("preencher para baixo", p.aba.cel[(4, 4)] == "=B4*C4")
    p.formato_numero("moeda"); p.autosoma()
    C("autosoma", p.aba.cel.get((5, 4)) == "=SOMA(D2:D4)" and p.pasta.texto(p.aba, 5, 4) == "R$ 86,60",
      p.pasta.texto(p.aba, 5, 4))
    p.selecionar("B2:B4")
    C("barra de status soma", "Soma: 39,00" in p.lbl_info.cget("text"), p.lbl_info.cget("text"))
    p.selecionar("A1:D1"); p.alternar("b"); p.formatar(fundo="#1f4e79", cor="#ffffff")
    g.anc, g.cur = (1, 4), (4, 1); p.ordenar(False)
    C("ordenar com cabeçalho e fórmulas", [p.aba.cel[(l, 1)] for l in range(1, 5)] ==
      ["Produto", "Borracha", "Caderno", "Caneta"] and p.pasta.texto(p.aba, 5, 4) == "R$ 86,60"
      and p.aba.cel[(2, 4)] == "=B2*C2")
    p.desfazer(); C("desfazer", p.aba.cel[(2, 1)] == "Caneta")
    p.refazer(); C("refazer", p.aba.cel[(2, 1)] == "Borracha")
    p.selecionar("D2"); p.copiar(); p.selecionar("F3"); p.colar()
    C("colar ajusta fórmula", p.aba.cel[(3, 6)] == "=D3*E3", p.aba.cel.get((3, 6))); p.desfazer()
    w.clipboard_clear(); w.clipboard_append("x\t5\r\ny\t7,5\r\n"); p.selecionar("F1"); p.colar()
    C("colar do Excel", p.aba.cel[(2, 7)] == "7,5" and p.pasta.valor(p.aba, 2, 7) == 7.5); p.desfazer()
    p.selecionar("A2"); p.inserir("linha")
    C("inserir linha ajusta soma", p.aba.cel[(6, 4)] == "=SOMA(D3:D5)", p.aba.cel[(6, 4)]); p.desfazer()
    g._clique(Ev(x=g.caixa(1, 2)[0] + 20, y=5)); g._soltar(None); p.formatar(al="center")
    C("coluna inteira", p.aba.fmt[(3, 2)]["al"] == "center" and len(p.aba.fmt) < 60 and p.var_nome.get() == "B1",
      str(len(p.aba.fmt)))
    p.selecionar("H9:I10"); p.formatar(borda=True)
    C("formatar células vazias", (10, 9) in p.aba.fmt); p.desfazer()
    p.nova_aba("Resumo"); dig("A1", "=Planilha1!D5*2")
    C("referência a outra aba", p.pasta.valor(p.aba, 1, 1) == 173.2, str(p.pasta.valor(p.aba, 1, 1)))
    kit.respostas["texto"] = "Vendas 2026"; p.renomear_aba(0)
    C("renomear aba atualiza fórmulas", p.aba.cel[(1, 1)] == "='Vendas 2026'!D5*2"
      and p.pasta.valor(p.aba, 1, 1) == 173.2, p.aba.cel[(1, 1)])
    p.trocar_aba(0)
    p.selecionar("F1"); g.editar("=SOMA("); p.trocar_aba(1); clicar(1, 1); g.confirmar()
    C("clicar em outra aba durante a fórmula", p.pasta.abas[0].cel.get((1, 6)) == "=SOMA(Resumo!A1)" and p.i_aba == 0,
      str(p.pasta.abas[0].cel.get((1, 6)))); p.desfazer()
    p.var_formula.set("=1+"); p.selecionar("G1"); p.ent_formula.delete(0, "end"); p.ent_formula.insert(0, "=2*3")
    p._formula_digitada(Ev("3")); p._formula_confirmada()
    C("barra de fórmulas", p.pasta.valor(p.aba, 1, 7) == 6.0); p.desfazer()
    p.selecionar("A1:B4"); j = p.criar_grafico(); j.v_tit.set("Quantidades")
    yield from kit.foto_janela(j, "2_grafico")
    j.inserir(); C("gráfico guardado", len(p.aba.graficos) == 1)
    p.selecionar("A1"); yield from kit.foto("1_planilha")
    kit.respostas["salvar"] = arq = os.path.join(kit.OUT, "vendas.xlsx")
    C("salvar", p.salvar() and not p.modificado)
    p.abrir_arquivo(arq)
    C("reabrir", p.pasta.texto(p.aba, 5, 4) == "R$ 86,60" and p.aba.fmt[(1, 1)]["b"] and len(p.pasta.abas) == 2)
    C("avisa gráficos não carregados", p._perdas == ["gráficos"], p.status.get())
    kit.respostas.update(sim=False, salvar=os.path.join(kit.OUT, "v.pdf"))
    C("pdf", os.path.getsize(p.exportar(".pdf")) > 2000)
    kit.respostas["salvar"] = os.path.join(kit.OUT, "v.csv")
    C("csv", "Borracha;25;R$ 0,80" in open(p.exportar(".csv"), encoding="utf-8-sig").read())
    d = p.escolher_funcao(); d.busca.set("procura")
    C("busca de função", "PROCV" in d.tv.get_children())
    p.selecionar("H1"); d.tv.selection_set("PROCV"); d.usar()
    C("inserir função", g.editor.get() == "=PROCV("); g.cancelar()
    C("localizar", p.localizar("caderno") == (3, 1))
    import planilha_modelo as M, planilha_modelos as P
    for n in P.MODELOS:
        p.modificado = False; p.novo(n)
        if n.startswith(("Fluxo", "Cotação", "Orçamento")):
            yield from kit.foto("3_" + n[:6])
    q = M.Pasta(); a = q.abas[0]
    for l in range(1, 20001):
        for c in range(1, 6):
            a.cel[(l, c)] = str(l * c)
    a.cel[(1, 7)] = "=SOMA(A1:E20000)"
    p._carregar(q); w.update()
    t = time.time(); g.rolar(500, 0); w.update(); t1 = time.time() - t
    g.rolar(-500, 0); w.update()
    t = time.time(); dig("A2", "5"); w.update(); t2 = time.time() - t
    C("100 mil células fluido", t1 < 0.3 and t2 < 1.5, f"{t1:.2f}s rolar, {t2:.2f}s editar")
    p.modificado = False


kit.rodar(roteiro())
