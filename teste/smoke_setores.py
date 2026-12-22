"""Abre TODAS as telas do app e usa de verdade as novas (com diálogos simulados e capturas)."""
import datetime as dt
import os
import sys

sys.path.insert(0, "teste")
import kit  # noqa: E402

w = kit.iniciar("smoke_setores")
H = dt.date.today()
P = os.path.abspath("teste/pedidos")


def pag(k):
    w.abrir(k)
    w.update()
    return w.paginas[k]


def tops(p):
    return [x for x in p.winfo_children() if x.winfo_class() == "Toplevel"]


def pronto(p):
    return lambda: str(p.btn["state"]) == "normal" and not p.progresso.winfo_ismapped()


def roteiro():
    import ajuda
    import ui_inicio as U
    erros = []
    w.report_callback_exception = lambda *a: erros.append(str(a[1]))
    todas = [i[0] for c in U.CATALOGO for i in c[2]]
    sem, cortadas = [], []
    for k in todas:
        try:
            p = pag(k)
        except Exception as e:  # noqa: BLE001
            erros.append(f"{k}: {e}")
            continue
        partes = ajuda.partes_da_tela(p, k)
        if len(partes) < 2 and k not in ("calculadora",):
            sem.append(k)
        b = getattr(p, "btn", None)
        if b is not None and b.winfo_rooty() + b.winfo_height() > w.winfo_rooty() + w.winfo_height():
            cortadas.append(k)
    kit.checar(f"abre as {len(todas)} telas", not erros, erros[:5])
    kit.checar("todas têm ajuda das partes", not sem, sem)
    kit.checar("botão principal sempre visível", not cortadas, cortadas)
    yield from kit.pausa(0.5)
    for k in list(w.abertas):
        if k not in ("comparar", "pedidos", "alocacao"):
            w.fechar(k)
    w.abrir("inicio")
    yield from kit.foto("01_inicio")

    # função padrão: preencher, rodar, exportar
    p = pag("tres_vias")
    yield from kit.foto("02_vazia")
    p._acionar()
    kit.checar("avisa o que falta", "Pedido de compra" in kit.ultima(), kit.ultima())
    p.vars["pedido"].set(f"{P}/pedido.pdf")
    p.vars["nota"].set(f"{P}/nota.xml")
    p._acionar()
    yield from kit.esperar(lambda: p.res is not None)
    kit.checar("resultado na tabela", p.tvs[0].get_children() and "Cobrado a mais" in p.res.resumo, p.res.resumo)
    yield from kit.foto("03_resultado")
    for ext in (".xlsx", ".pdf"):
        d = kit.respostas["salvar"] = f"{kit.OUT}/res{ext}"
        p.exportar(ext)
        yield from kit.esperar(pronto(p))
        kit.checar(f"exporta {ext}", os.path.isfile(d))
    w.mostrar_ajuda("tres_vias")
    j = [x for x in w.winfo_children() if x.winfo_class() == "Toplevel"][-1]
    yield from kit.foto_janela(j, "04_ajuda")
    j.destroy()

    p = pag("cotacoes")
    p.lista.caminhos += [f"{P}/pedido.pdf", f"{P}/nota.pdf"]
    p._acionar()
    yield from kit.esperar(lambda: p.res is not None)
    p.nb.select(len(p.nb.tabs()) - 1)
    yield from kit.foto("05_grafico")

    # vencimentos
    import vencimentos as V
    for d, n, v, t in ((-2, "Energia", 420.5, "pagar"), (0, "Boleto Sicoob", 1200, "pagar"), (3, "Fornecedor Alfa", 3500, "pagar"),
                       (8, "Cliente Beta", 5000, "receber"), (12, "Renovar alvará", None, "lembrete")):
        V.salvar({"descricao": n, "valor": v, "data": H + dt.timedelta(days=d), "tipo": t, "repetir": "mensal" if n == "Energia" else "",
                  "categoria": "Geral", "centro": "Loja"})
    p = pag("vencimentos")
    p.atualizar()
    yield from kit.foto("06_vencimentos")
    p.importar([os.path.abspath("teste/fiscal/boleto_1001.pdf")])
    j = tops(p)[-1]
    yield from kit.esperar(lambda: j.contas)
    yield from kit.foto_janela(j, "07_importar")
    j.gravar()
    kit.checar("importa boleto pela tela", any(x["linha"] for x in V.listar()))
    e = next(x for x in V.listar() if x["descricao"] == "Energia")
    p.tv.selection_set(e["id"])
    p.pagar()
    kit.checar("baixa cria a próxima", sum(x["descricao"] == "Energia" for x in V.listar()) == 2)
    p.editar({})
    j = tops(p)[-1]
    j.v["descricao"].set("Internet")
    j.v["valor"].set("abc")
    j.salvar()
    kit.checar("valor inválido é explicado", "não é um número" in kit.ultima(), kit.ultima())
    j.v["valor"].set("99,90")
    yield from kit.foto_janela(j, "08_editor")
    j.salvar()
    kit.checar("nova conta", any(x["descricao"] == "Internet" for x in V.listar()))
    w.abrir("area_trabalho")
    w.area_trabalho.redesenhar()
    yield from kit.foto("09_area")

    # cadastros
    import cadastros as D
    for i, (n, s, v) in enumerate((("Padaria Sol", "Novo contato", 800), ("Mercado Lua", "Proposta enviada", 12000), ("Posto Céu", "Negociando", 5500),
                                   ("Loja Mar", "Vendido", 3000), ("Oficina Rio", "Proposta enviada", 900))):
        D.salvar(D.CADASTROS["clientes"], {"nome": n, "situacao": s, "valor": v, "contato": "Maria", "fone": "45 99999-0000",
                                           "retorno": (H + dt.timedelta(days=i - 1)).isoformat()})
    p = pag("clientes")
    p.atualizar()
    yield from kit.foto("10_clientes")
    p.trocar("quadro")
    yield from kit.foto("11_quadro")
    ident, c = next((i, c) for i, c in p._cart.items() if c[0] < p._larg)
    p.cv.event_generate("<ButtonPress-1>", x=int(c[0] + 20), y=int(c[1] + 20))
    p.cv.event_generate("<B1-Motion>", x=int(p._larg * 2.4), y=200)
    p.cv.event_generate("<ButtonRelease-1>", x=int(p._larg * 2.4), y=200)
    w.update()
    kit.checar("arrastar cartão muda a etapa", next(x for x in D.listar(p.cad) if x["id"] == ident)["situacao"] == "Negociando")
    j = p.editar({})
    j.salvar()
    kit.checar("campo obrigatório", "Cliente" in kit.ultima(), kit.ultima())
    yield from kit.foto_janela(j, "12_ficha")
    j.destroy()

    # regras
    p = pag("regras")
    p._acionar()
    yield from kit.esperar(pronto(p), 20)
    p.lista.caminhos += [f"{P}/nota.xml", f"{P}/nota.pdf"]
    import regras
    j = regras.JanelaRegras(p)
    j.exemplos()
    yield from kit.foto_janela(j, "13_regras")
    j.vs["nome"].set("Total alto")
    j.vs["valor"].set("100")
    j.gravar()
    kit.checar("regra criada pela tela", len(regras.listar()) == 6, kit.ultima())
    j.destroy()
    p._acionar()
    yield from kit.esperar(lambda: p.res is not None)
    yield from kit.foto("14_regras_res")

    # aprovações
    import aprovacoes as A
    A.definir_nome("Ana")
    p = pag("aprovacoes")
    j = p.novo(os.path.abspath("teste/a.pdf"))
    j.v["assunto"].set("Compra de impressora")
    j.v["quem"].set("Beto")
    yield from kit.foto_janela(j, "15_pedir")
    j.enviar()
    A.definir_nome("Beto")
    p.v.set("Para eu decidir")
    p.atualizar()
    kit.respostas["texto"] = "De acordo"
    yield from kit.foto("16_aprovar")
    p.decidir(True)
    p.v.set("Todos")
    p.atualizar()
    kit.checar("aprova pela tela", A.estado(A.listar()[0]) == "Aprovado")

    # ERP, QR, agendamento, acesso, atualização
    p = pag("exportar_erp")
    p.lista.caminhos.append(f"{P}/nota.xml")
    p.previa()
    yield from kit.esperar(lambda: p.lbl["text"] != "")
    yield from kit.foto("17_erp")
    kit.respostas["salvar"] = f"{kit.OUT}/erp.csv"
    p._acionar()
    yield from kit.esperar(pronto(p))
    kit.checar("gera arquivo do ERP", os.path.isfile(f"{kit.OUT}/erp.csv"))
    p = pag("criar_qr")
    for k, v in (("principal", "45 99999-0000"), ("nome", "Loja Exemplo"), ("cidade", "Cascavel"), ("valor", "25,00")):
        p.vs[k].set(v)
    yield from kit.foto("18_qr")
    kit.checar("QR do Pix na tela", p.texto.startswith("000201"))
    p = pag("duplicadas")
    p.lista.caminhos.append(f"{P}/nota.xml")
    import agendamentos as G
    G.dialogo(p)
    j = p.janela_agendar
    yield from kit.foto_janela(j, "19_agendar")
    j.destroy()
    pag("agendamentos")
    yield from kit.foto("20_agendamentos")
    p = pag("modo_conferir")
    yield from kit.foto("21_acesso")
    p.s1.set("1234")
    p.s2.set("1234")
    p.ok()
    kit.respostas["texto"] = None
    w.abrir("editar")
    kit.checar("função bloqueada não abre", w.atual == "modo_conferir", w.atual)
    kit.respostas["texto"] = "1234"
    w.abrir("editar")
    kit.checar("com a senha abre", w.atual == "editar", w.atual)
    import acesso
    acesso.desligar("1234")
    pag("atualizar")
    yield from kit.foto("22_atualizar")
    p = pag("formar_preco")
    p.vars["custo"].set("50")
    p._acionar()
    yield from kit.esperar(lambda: p.res is not None)
    yield from kit.foto("23_preco")
    w.geometry("900x660")
    yield from kit.pausa(0.5)
    pag("retencoes")
    yield from kit.foto("24_pequena")
    pag("recibo")
    yield from kit.foto("25_recibo_pequena")
    kit.checar("sem erro escondido na interface", not erros, erros[:5])


kit.rodar(roteiro())
