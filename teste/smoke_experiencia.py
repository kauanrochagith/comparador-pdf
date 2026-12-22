"""Interface: assistente inicial, tutorial, reportar problema, aparência, módulos, fila, recuperação no editor e arrastar
arquivos de verdade (mensagem WM_DROPFILES do Windows)."""
import ctypes
import os
import sys
import time

sys.path.insert(0, "teste")
import kit  # noqa: E402

w = kit.iniciar("smoke_experiencia")
EX = os.path.join(kit.OUT, "exemplos")


def pag(k):
    w.abrir(k)
    w.update()
    return w.paginas[k]


def soltar_de_verdade(arquivos):
    """Monta um HDROP como o Explorer faz e manda para a janela."""
    from ctypes import wintypes as W
    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
    texto = ("\0".join(arquivos) + "\0\0").encode("utf-16-le")
    cab = (20).to_bytes(4, "little") + (0).to_bytes(8, "little") + (0).to_bytes(4, "little") + (1).to_bytes(4, "little")
    h = k32.GlobalAlloc(0x0042, len(cab) + len(texto))
    p = k32.GlobalLock(h)
    ctypes.memmove(p, cab + texto, len(cab) + len(texto))
    k32.GlobalUnlock(h)
    u32.PostMessageW(w.soltar.hwnd, 0x0233, h, 0)


def roteiro():
    import config
    import experiencia as X
    import recuperacao
    erros = []
    w.report_callback_exception = lambda *a: erros.append(str(a[1]))
    X.pasta_exemplos = lambda: EX

    # ---- assistente
    j = X.assistente(w)
    w.update()
    j.v_setor.set("Compras")
    yield from kit.foto_janela(j, "1_assistente")
    j.v_tut.set(False)
    j.ok()
    w.update()
    import espaco
    alvos = {i["alvo"] for i in espaco.ler()["icones"]}
    kit.checar("assistente pôs atalhos de Compras", {"tres_vias", "conferir_pagamentos", "divergencias"} <= alvos and
               config.ler()["setor"] == "Compras" and not X.precisa_assistente(), alvos)

    # ---- arrastar arquivos (de verdade)
    yield from kit.esperar(lambda: getattr(w, "soltar", None) is not None, 5)
    kit.checar("arrastar ligado", getattr(w, "soltar", None) is not None)
    ex = X.criar_exemplos(EX)
    w.abrir("area_trabalho")
    w.update()
    soltar_de_verdade([ex["contrato_v1"], ex["contrato_v2"]])
    yield from kit.esperar(lambda: w.atual == "comparar", 5)
    kit.checar("soltar 2 arquivos abre a comparação", w.atual == "comparar" and w.var_a.get() == ex["contrato_v1"]
               and w.var_b.get() == ex["contrato_v2"], (w.atual, w.var_a.get()))
    w.abrir("area_trabalho")
    soltar_de_verdade([ex["tabela_nova"]])
    yield from kit.esperar(lambda: w.atual == "planilha", 8)
    kit.checar("soltar planilha abre a Planilha", w.atual == "planilha")
    p = pag("tabelas_celulas")
    soltar_de_verdade([ex["tabela_antiga"]])
    yield from kit.esperar(lambda: p.vars["arquivo_a"].get(), 5)
    kit.checar("soltar numa função preenche o campo", p.vars["arquivo_a"].get() == ex["tabela_antiga"])

    # ---- tutorial
    pt = pag("tutorial")
    yield from kit.foto("2_tutorial")
    pt.fazer("tabelas_celulas")
    w.update()
    pc = w.paginas["tabelas_celulas"]
    kit.checar("lição preenche a função", pc.vars["arquivo_b"].get().endswith("nova.xlsx") and "Comparar tabelas" in w.var_status.get(),
               w.var_status.get())
    pc.btn.invoke()
    yield from kit.esperar(lambda: getattr(pc, "res", None) is not None, 30)
    kit.checar("lição roda", pc.res and "células diferentes" in pc.res.resumo, getattr(pc.res, "resumo", ""))
    pt.fazer("revisar")
    yield from kit.esperar(lambda: getattr(w.paginas["revisar"], "res", None) is not None, 60)
    kit.checar("lição de revisão compara os contratos", w.paginas["revisar"].res and len(w.paginas["revisar"].res.diferencas) >= 4)
    yield from kit.foto("3_licao_revisar")
    w.abrir("tutorial")
    w.update()
    kit.checar("tutorial marca feitas", set(config.ler()["tutorial_feito"]) >= {"tabelas_celulas", "revisar"})

    # ---- reportar problema
    try:
        raise ValueError(r"falhou ao abrir C:\Users\Fulano\nota 55.pdf do CNPJ 12.345.678/0001-95")
    except ValueError:
        X.registrar_erro(*sys.exc_info(), onde="teste")
    pr = pag("reportar")
    pr.desc.insert("1.0", "Cliquei em comparar e travou")
    pr.atualizar()
    txt = pr.prev.get("1.0", "end")
    kit.checar("relatório sem dados pessoais", "Cliquei em comparar" in txt and "Fulano" not in txt and "12.345" not in txt and "nota 55" not in txt
               and "ValueError" in txt, txt[-300:])
    yield from kit.foto("4_reportar")

    # ---- aparência e módulos
    pa = pag("aparencia")
    pa.v_tam.set("Bem maior")
    pa.v_con.set(True)
    pa.salvar()
    kit.checar("aparência salva", X.preferencias_aparencia() == {"tamanho": 130, "contraste": True})
    yield from kit.foto("5_aparencia")
    X.gravar_aparencia(tamanho=100, contraste=False)
    pm = pag("modulos")
    pm.vs["Vendas e marketing"].set(False)
    pm.salvar()
    kit.checar("módulo escondido salvo", "Vendas e marketing" in config.ler()["categorias_ocultas"])
    import ui_inicio as U
    antes = [c[0] for c in U.CATALOGO]
    X.aplicar_modulos()
    kit.checar("aplicar esconde a categoria", "Vendas e marketing" in antes and "Vendas e marketing" not in [c[0] for c in U.CATALOGO])
    yield from kit.foto("6_modulos")

    # ---- recuperação no editor de texto
    pe = pag("editor_texto")
    kit.checar("editor com vigia", getattr(pe, "vigia", None) is not None)
    pe.txt.insert("1.0", "Texto importante que não foi salvo")
    pe.modificado = True
    pe.vigia.tick()
    kit.checar("guardou cópia de recuperação", any(m["chave"] == "editor_texto" for m in recuperacao.pendentes()))
    avisos = recuperacao._verificar()
    kit.checar("sino avisa trabalho não salvo", avisos and avisos[0]["chave"] == "editor_texto")
    import documento_texto as D
    pe.carregar(D.novo())                # «queda de energia»: o editor volta vazio
    pe.modificado = False
    kit.respostas["sim"] = True
    kit.checar("oferece e recupera", pe.vigia.oferecer() and "Texto importante" in pe.txt.get("1.0", "end"))
    kit.respostas["sim"] = False         # fechar sem salvar descarta a cópia
    kit.checar("fechar sem salvar limpa a recuperação", pe.pode_fechar() and not recuperacao.pendentes())
    pe.modificado = False

    # ---- fila na interface
    import fila
    fila.definir_pasta(os.path.join(kit.OUT, "fila"))
    pc = pag("tabelas_celulas")
    fila.por_na_fila(pc)
    pf = pag("fila")
    yield from kit.esperar(lambda: fila.listar() and fila.listar()[0]["estado"] not in ("Na fila", "Rodando"), 60)
    pf.atualizar()
    kit.checar("fila rodou pela interface", fila.listar()[0]["estado"] == "Com problemas" and os.path.isfile(fila.listar()[0]["saida"]),
               fila.listar())
    yield from kit.foto("7_fila")
    kit.checar("sem erros de tela", not erros, erros)


kit.rodar(roteiro())
time.sleep(0.1)
