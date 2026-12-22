"""Usa de verdade a tela «Revisar diferenças» (rode antes teste_revisao.py, que gera os PDFs)."""
import os
import sys

sys.path.insert(0, "teste")
import kit  # noqa: E402

w = kit.iniciar("smoke_revisao")
D = os.path.abspath("teste/revisao")


def roteiro():
    import config
    import revisao as R
    erros = []
    w.report_callback_exception = lambda *a: erros.append(str(a[1]))
    config.gravar(nome_aprovacao="Ana")
    w.abrir("revisar")
    p = w.paginas["revisar"]
    yield from kit.foto("01_vazia")
    p.comparar()
    kit.checar("pede os arquivos", "Original (A)" in kit.ultima(), kit.ultima())
    p.vA.set(f"{D}/a.pdf")
    p.vB.set(f"{D}/b.pdf")
    p.ops["formatacao"].set(True)
    p.comparar()
    yield from kit.esperar(lambda: p.res is not None, 60)
    kit.checar("comparou e mostrou a 1ª", p.atual == 0 and len(p.tv.get_children()) == len(p.res.diferencas) > 5)
    yield from kit.foto("02_lado_a_lado")
    p.proxima()
    p.proxima()
    kit.checar("próxima", p.atual == 2)
    p.decidir("aceita")
    kit.checar("aceitar vai para a próxima pendente", R.estado(p.rev, p.res.diferencas[2]) == "aceita" and p.atual == 3)
    alvo = next(x for x in p.res.diferencas if x.categoria == "numero" and "1.500" in x.texto_a)
    p.ir(p.lista.index(alvo))
    kit.respostas["texto"] = "Não combinado"
    p.decidir("rejeitada")
    kit.checar("rejeitar com motivo", p.rev["decisoes"][alvo.id]["comentario"] == "Não combinado")
    kit.respostas["texto"] = "Ver com jurídico"
    p.comentar()
    mov = next(i for i, d in enumerate(p.lista) if d.tipo == "movido")
    p.ir(mov)
    p.decidir("aceita")
    d = p.res.diferencas[[x.id for x in p.res.diferencas].index(p.lista[mov].id)]
    kit.checar("aceitar 'mudou de lugar' decide o par", R.estado(p.rev, d.par) == "aceita")
    p.anterior()
    yield from kit.foto("03_decisoes")
    # teclado
    p.tv.focus_set()
    antes = p.atual
    p.winfo_toplevel().event_generate("<Right>")
    w.update()
    kit.checar("tecla → anda", p.atual == antes + 1, (antes, p.atual))
    # filtros
    p.v_tipo.set("Imagem")
    p.preencher()
    kit.checar("filtro por tipo", len(p.lista) == 1 and p.lista[0].categoria == "imagem")
    p.v_tipo.set("Todos")
    p.v_mostrar.set("Rejeitadas")
    p.preencher()
    kit.checar("filtro por decisão", len(p.lista) == 1)
    p.v_mostrar.set("Todas")
    p.preencher()
    # sobreposição e zoom
    p.v_modo.set("sobre")
    p.trocar_modo()
    p.v_transp.set(0.5)
    p._sobre_mudou()
    p.ir(1)
    yield from kit.foto("04_sobreposicao")
    p.v_modo.set("lado")
    p.trocar_modo()
    p.zoom(1.25)
    p.ir(0)
    yield from kit.foto("05_zoom")
    p.zoom(1 / 1.25)
    # resumo simples
    p.resumo()
    yield from kit.foto_janela(p.janela_resumo, "06_resumo")
    p.janela_resumo.destroy()
    # salvar e retomar
    p.salvar()
    kit.checar("guardou", R.revisoes() and not p.mudou)
    import ui_revisao as U
    j = U.JanelaSalvas(p)
    yield from kit.foto_janela(j, "07_salvas")
    j.tv.selection_set(j.revs[0]["id"])
    j.abrir()
    yield from kit.esperar(lambda: p.rev is not None and p.res is not None and p.btn["state"] != "disabled" and p.lista, 60)
    yield from kit.pausa(0.5)
    kit.checar("retomou com as decisões", R.contagem(p.rev, p.res)["rejeitada"] == 1)
    # relatório
    kit.respostas["salvar"] = f"{kit.OUT}/rel.pdf"
    kit.respostas["sim"] = True
    os.startfile = lambda *a: None          # não abre o PDF no visualizador durante o teste
    p.relatorio()
    kit.respostas["sim"] = False
    kit.checar("relatório com selo", os.path.isfile(f"{kit.OUT}/rel.pdf") and R.ler_selo(f"{kit.OUT}/rel.pdf"))
    # áreas ignoradas desenhadas com o mouse
    p.editar_areas()
    ja = p.janela_areas
    yield from kit.pausa(0.6)
    ja.v_nome.set("Fornecedor Teste")
    ja._ini(type("E", (), {"x": ja.ox + 2, "y": ja.oy + 2}))
    ja._mov(type("E", (), {"x": ja.ox + ja.w - 2, "y": ja.oy + int(ja.h * 0.055)}))
    ja._fim(type("E", (), {"x": ja.ox + ja.w - 2, "y": ja.oy + int(ja.h * 0.055)}))
    yield from kit.foto_janela(ja, "08_areas")
    kit.checar("área desenhada", len(ja.areas) == 1)
    ja.salvar()
    n_antes = len(p.res.diferencas)
    kit.respostas["sim"] = False
    p.comparar()
    yield from kit.esperar(lambda: p.btn["state"] != "disabled" and p.res is not None and len(p.res.diferencas) != n_antes, 60)
    kit.checar("perfil tirou o cabeçalho", not any("01/12/2026" in d.texto_a for d in p.res.diferencas), n_antes)
    # opções favoritas
    kit.respostas["texto"] = "Propostas"
    p.ops["so_numeros"].set(True)
    p.salvar_fav()
    p.ops["so_numeros"].set(False)
    p.v_fav.set("Propostas")
    p.usar_fav()
    kit.checar("opções favoritas", p.ops["so_numeros"].get() and p.v_perfil.get() == "Fornecedor Teste")
    # OCR
    p.v_perfil.set("(nenhum)")
    p.ops["so_numeros"].set(False)
    p.vA.set(f"{D}/ocr.pdf")
    p.vB.set(f"{D}/limpo.pdf")
    p.comparar()
    yield from kit.esperar(lambda: p.btn["state"] != "disabled" and p.res is not None and p.sus, 60)
    kit.checar("aviso de leitura duvidosa", "leitura(s) duvidosa(s)" in p.lbl_aviso["text"])
    p.conferir_leitura()
    jl = p.janela_leitura
    yield from kit.foto_janela(jl, "09_leitura")
    jl.vars[0][2].set("100,00")
    jl.usar()
    yield from kit.esperar(lambda: p.btn["state"] != "disabled" and p.res is not None and not p.res.diferencas, 60)
    kit.checar("correção tirou a falsa diferença", not p.res.diferencas and p.lbl_aviso["text"] == "")
    # a partir da tela antiga de comparar
    w.var_a.set(f"{D}/a.pdf")
    w.var_b.set(f"{D}/b.pdf")
    w.abrir("comparar")
    w._revisar()
    yield from kit.esperar(lambda: p.btn["state"] != "disabled" and p.res is not None and p.vA.get().endswith("a.pdf") and p.res.diferencas, 60)
    kit.checar("botão Revisar na tela", w.atual == "revisar" and p.res.diferencas)
    w.geometry("1000x700")
    yield from kit.pausa(0.6)
    yield from kit.foto("10_janela_menor")
    p.mudou = False
    kit.checar("sem erro escondido", not erros, erros[:3])


kit.rodar(roteiro())
