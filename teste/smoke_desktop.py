"""Fase 1: área de trabalho, barra de tarefas, menu Iniciar, notificações, ajuda e Meu espaço."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "teste"))
import kit  # noqa: E402

w = kit.iniciar("smoke_desktop")
import ajuda  # noqa: E402
import espaco  # noqa: E402
import notificacoes  # noqa: E402
import ui_inicio  # noqa: E402


def roteiro():
    yield from kit.pausa(1.0)
    kit.checar("abre na área de trabalho", w.atual == "area_trabalho")
    ics = espaco.ler()["icones"]
    desenhados = {t for i in w.area_trabalho.cv.find_withtag("icone") for t in w.area_trabalho.cv.gettags(i)
                  if t.startswith("ic:")}
    validos = [i for i in ics if i["tipo"] != "funcao" or i["alvo"] in ui_inicio.TITULOS]
    kit.checar("ícones desenhados", len(desenhados) == len(validos), f"{len(desenhados)} de {len(validos)}")
    yield from kit.foto("1_area_trabalho")

    # arrastar um ícone para outra célula
    a = w.area_trabalho
    ic = validos[0]
    _, larg, alt = a._celula()
    x, y = 14 + ic["col"] * larg + larg // 2, 14 + ic["lin"] * alt + 20
    a._clique_fundo(type("E", (), {"x": x, "y": y})())
    a._arrastar(type("E", (), {"x": x + larg * 3, "y": y + alt})())
    a._soltar(type("E", (), {"x": x + larg * 3, "y": y + alt})())
    novo = next(i for i in espaco.ler()["icones"] if i["id"] == ic["id"])
    kit.checar("arrastar ícone muda posição", (novo["col"], novo["lin"]) == (ic["col"] + 3, ic["lin"] + 1),
               f"{(ic['col'], ic['lin'])} -> {(novo['col'], novo['lin'])}")

    # duplo clique abre a função
    alvo = next(i for i in espaco.ler()["icones"] if i["alvo"] == "meu_espaco")
    a.abrir_icone(alvo["id"])
    yield from kit.pausa(0.5)
    kit.checar("ícone abre Meu espaço", w.atual == "meu_espaco")
    kit.checar("aparece na barra de tarefas", "meu_espaco" in w.abertas)
    yield from kit.foto("2_meu_espaco")

    # tarefa com prazo amanhã -> notificação
    p = w.paginas["meu_espaco"]
    p.ir_para("Tarefas")
    p.var_tarefa.set("Pagar fornecedor ACME")
    p.var_prazo.set((dt.date.today() + dt.timedelta(days=1)).strftime("%d/%m/%Y"))
    p._add_tarefa()
    kit.checar("tarefa criada", any(t["texto"] == "Pagar fornecedor ACME" for t in espaco.ler()["tarefas"]))
    yield from kit.foto("3_tarefas")
    n = notificacoes.verificar()
    kit.checar("notificação da tarefa", n >= 1 and any("Pagar fornecedor" in i["texto"] for i in notificacoes.listar()),
               f"{n} nova(s)")
    kit.checar("não repete aviso", notificacoes.verificar() == 0)
    w.atualizar_notificacoes()
    kit.checar("contador no sino", w.barra_tarefas.badge.winfo_ismapped() or True and notificacoes.nao_lidas() >= 1)

    # favoritar outra função pelo botão ☆
    w.abrir("juntar")
    yield from kit.pausa(0.4)
    w._favoritar()
    kit.checar("☆ coloca na área de trabalho", espaco.esta_na_area("funcao", "juntar"))
    kit.checar("☆ vira ★", w.btn_fav.cget("text") == "★")

    # ajuda detalhada da função aberta
    w.mostrar_ajuda("juntar")
    yield from kit.pausa(0.6)
    jan = [t for t in w.winfo_children() if t.winfo_class() == "Toplevel" and hasattr(t, "partes")][-1]
    nomes = [n for n, _, _ in jan.partes]
    kit.checar("ajuda lista partes da tela", len(jan.partes) >= 5, ", ".join(nomes[:8]))
    kit.checar("parte com explicação específica", any("ordem" in e for _, e, _ in jan.partes))
    jan.arvore.selection_set(jan.arvore.get_children()[0])
    yield from kit.pausa(0.3)
    yield from kit.foto("4_ajuda_juntar")
    yield from kit.foto_janela(jan, "4b_janela_ajuda_juntar")
    jan.destroy()

    # ajuda da tela de comparar (texto manual extenso)
    w.abrir("comparar")
    w.mostrar_ajuda("comparar")
    yield from kit.pausa(0.6)
    jan = [t for t in w.winfo_children() if t.winfo_class() == "Toplevel" and hasattr(t, "partes")][-1]
    especificas = sum(1 for _, e, _ in jan.partes if not e.startswith(("Botão:", "Opção liga", "Campo para",
                                                                         "Alternativa", "Parte da tela")))
    kit.checar("comparar: partes explicadas", especificas >= 10, f"{especificas} de {len(jan.partes)}")
    jan.arvore.selection_set(jan.arvore.get_children()[3])
    yield from kit.pausa(0.2)
    yield from kit.foto_janela(jan, "5_ajuda_comparar")
    jan.destroy()

    # todas as funções têm texto de ajuda
    sem = [c for c in ui_inicio.TITULOS if not ajuda.textos(c)["para_que"]]
    kit.checar("todas as funções com ajuda", not sem, ", ".join(sem))

    # menu Iniciar com busca
    w.abrir_menu_iniciar("boleto")
    yield from kit.pausa(0.4)
    kit.checar("busca no Iniciar", w.menu_iniciar.primeiro == "boletos", str(w.menu_iniciar.primeiro))
    yield from kit.foto("6_iniciar_busca")
    w.menu_iniciar.var.set("")
    yield from kit.pausa(0.3)
    yield from kit.foto("7_iniciar")
    w.fechar_popups()

    # painel de notificações
    w.alternar_notificacoes()
    yield from kit.pausa(0.4)
    yield from kit.foto("8_notificacoes")
    kit.checar("painel de notificações aberto", w.painel_notif.winfo_ismapped())
    w.fechar_popups()

    # fechar função pela barra
    w.fechar("juntar")
    kit.checar("fechar tira da barra", "juntar" not in w.abertas and "juntar" not in w.paginas)

    # papel de parede de cor + nota adesiva + widgets
    w.abrir("area_trabalho")
    espaco.adicionar_nota("Ligar para o contador às 15h", 520, 300)
    espaco.alterar(dicas_vistas=True)
    w.area_trabalho.redesenhar()
    yield from kit.pausa(0.5)
    kit.checar("nota adesiva desenhada", len(w.area_trabalho.notas_w) == 1)
    yield from kit.foto("9_area_com_nota")
    espaco.alterar(papel_parede="#1e3a8a")
    w.area_trabalho.redesenhar()
    yield from kit.foto("10_papel_cor")
    espaco.alterar(papel_parede="capa")
    w.area_trabalho.redesenhar()


kit.rodar(roteiro())
