"""Smoke das telas novas (dados, lote, automação): executa cada uma com diálogos simulados + capturas."""
import sys, os, ctypes, time, shutil
sys.path.insert(0, os.getcwd()); sys.argv = ["app"]
os.environ["APPDATA"] = os.path.abspath("teste/appdata")       # não mexe no histórico/modelos reais
shutil.rmtree("teste/appdata", ignore_errors=True); os.makedirs("teste/appdata")
ctypes.windll.shcore.SetProcessDpiAwareness(1)
from tkinter import filedialog, messagebox, simpledialog
import app
from PIL import ImageGrab
OUT = os.path.abspath("teste/smoke_dados"); shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
msgs = []
for n in ("showinfo", "showwarning", "showerror"):
    setattr(messagebox, n, lambda t, m, n=n, **k: msgs.append((n, m)))
messagebox.askyesno = lambda t, m, **k: (msgs.append(("ask", m)), False)[1]
saida = {"v": ""}
filedialog.asksaveasfilename = lambda **k: saida["v"]
w = app.App()
def bombear(cond=lambda: False, t=120):
    yield (cond, t)
def foto(nome):
    yield (lambda: False, 0.4); w.update(); h = ctypes.windll.user32.GetParent(w.winfo_id()); ImageGrab.grab(window=h).save(f"{OUT}/{nome}.png")
def esperar(p):
    yield (lambda: str(p.btn["state"]) == "normal" and not p.progresso.winfo_ismapped(), 300)
falhas = []
def checar(nome, ok, extra=""):
    print(("OK   " if ok else "FALHA"), nome, extra); (None if ok else falhas.append(nome))
def ultima():
    return msgs[-1][1].splitlines()[0][:110] if msgs else ""

def roteiro():
    yield from foto("0_inicio")
    w.paginas["inicio"].var_busca.set("conferir")
    yield from foto("0_inicio_busca"); w.paginas["inicio"].var_busca.set("")

    # ferramentas simples
    casos = [("nfe", "teste/dados/nota.xml", ".xlsx"), ("cpf", "teste/dados/contrato.pdf", ".pdf"),
             ("somas", "teste/dados/nota.pdf", ".pdf"), ("verificar_assinaturas", "teste/assinatura/pedido_2ass.pdf", None)]
    for chave, arq, ext in casos:
        w.abrir(chave); p = w.paginas[chave]; p.precarregar(os.path.abspath(arq))
        destino = f"{OUT}/{chave}{ext}" if ext else ""
        saida["v"] = destino; n0 = len(msgs); p._acionar()
        yield from esperar(p)
        checar(chave, len(msgs) > n0 and (not ext or os.path.exists(destino)), ultima())
        yield from foto(f"1_{chave}")
    w.abrir("juntar_tabelas"); p = w.paginas["juntar_tabelas"]
    for a in ("teste/dados/pedido.pdf", "teste/dados/nota.xml", "teste/dados/nota_escaneada.pdf"): p.precarregar(os.path.abspath(a))
    saida["v"] = f"{OUT}/tabelas.xlsx"; p._acionar()
    yield from esperar(p); checar("juntar_tabelas", os.path.exists(saida["v"]), ultima())
    yield from foto("1_juntar_tabelas")
    w.abrir("assinar_digital"); p = w.paginas["assinar_digital"]; p.precarregar(os.path.abspath("teste/pedidos/pedido.pdf"))
    p.opcoes.vars["pfx"][1].set(os.path.abspath("teste/assinatura/teste.pfx")); p.opcoes.vars["senha"][1].set("errada")
    n0 = len(msgs); p._acionar()
    yield from bombear(t=0.5); checar("assinar senha errada", "senha" in msgs[-1][1].lower(), ultima())
    p.opcoes.vars["senha"][1].set("1234"); saida["v"] = f"{OUT}/assinado.pdf"; p._acionar()
    yield from esperar(p)
    import assinatura_digital as ad
    checar("assinar_digital", os.path.exists(saida["v"]) and ad.verificar(saida["v"])[0].integra, ultima())
    yield from foto("1_assinar_digital")

    # comparação visual
    w.abrir("visual"); p = w.paginas["visual"]
    p.precarregar(os.path.abspath("teste/pedidos/pedido.pdf")); p.precarregar(os.path.abspath("teste/visual/pedido_carimbado.pdf"))
    saida["v"] = f"{OUT}/visual.pdf"; p._acionar()
    yield from esperar(p); checar("visual", os.path.exists(saida["v"]), ultima())
    yield from foto("2_visual")

    # busca
    w.abrir("busca"); p = w.paginas["busca"]; p.precarregar(os.path.abspath("teste/dados")); p.var_termo.set("furadeira")
    p._acionar()
    yield from esperar(p); n = len(p.tv.get_children()); checar("busca", n >= 4, f"{n} resultados")
    yield from foto("3_busca")
    saida["v"] = f"{OUT}/busca.xlsx"; p._exportar()
    yield from esperar(p); checar("busca exportar", os.path.exists(saida["v"]))

    # renomear (copia para Renomeados dentro de uma cópia da pasta)
    pasta_ren = f"{OUT}/renomear"; shutil.copytree("teste/dados", pasta_ren, ignore=shutil.ignore_patterns("out_*", "vis_*", "*.json", "*.xlsx"))
    w.abrir("renomear"); p = w.paginas["renomear"]; p.precarregar(pasta_ren); p._previa()
    yield from esperar(p)
    n = len(p.tv.get_children())
    yield from foto("4_renomear"); p._acionar()
    yield from esperar(p)
    feitos = os.listdir(f"{pasta_ren}/Renomeados") if os.path.isdir(f"{pasta_ren}/Renomeados") else []
    checar("renomear", n > 0 and len(feitos) == n, f"{n} previstos, {len(feitos)} copiados: {feitos[:3]}")

    # lote
    w.abrir("lote"); p = w.paginas["lote"]; p.precarregar(os.path.abspath("teste/lote/pedidos")); p.precarregar(os.path.abspath("teste/lote/notas"))
    saida["v"] = f"{OUT}/lote/conferencia.xlsx"; os.makedirs(f"{OUT}/lote"); p._acionar()
    yield from esperar(p)
    checar("lote", os.path.exists(saida["v"]) and len(os.listdir(f"{OUT}/lote/Corrigidos")) == 2, ultima())
    yield from foto("5_lote")

    # modelos
    w.abrir("modelos"); p = w.paginas["modelos"]; p.precarregar(os.path.abspath("teste/dados/fornecedor_acme.pdf"))
    yield from esperar(p)
    p.linhas.selection_set(0); p._escolher_linha(); 
    rot = p.rotulos
    for h, v in p.vars_col:
        v.set({"Qde": rot["qtd"], "Pç Líq.": rot["unit"]}.get(h, v.get()))
    p.var_nome.set("ACME")
    yield from foto("6_modelos"); p._acionar()
    import modelos, pedidos_extracao as px
    d = px.extrair("teste/dados/fornecedor_acme.pdf")
    checar("modelos", len(modelos.carregar()) == 1 and all(i.qtd for i in d.itens), f"ident {modelos.carregar()[0].identificadores if modelos.carregar() else '-'}")

    # histórico
    w.abrir("historico"); p = w.paginas["historico"]; p.atualizar(); n = len(p.tv.get_children())
    yield from foto("7_historico")
    saida["v"] = f"{OUT}/historico.xlsx"; p._acionar()
    yield from esperar(p); checar("historico", n >= 6 and os.path.exists(saida["v"]), f"{n} registros")

    # pasta automática
    ent = f"{OUT}/auto/Entrada"; os.makedirs(ent); shutil.copy("teste/dados/contrato.pdf", ent)
    w.abrir("pasta_auto"); p = w.paginas["pasta_auto"]; p.ent.var.set(ent); p.sai.var.set(f"{OUT}/auto/Saida")
    p.var_acao.set(__import__("pasta_automatica").ACOES["cpf"].rotulo); p._acionar()
    yield from bombear(lambda: os.path.isdir(f"{OUT}/auto/Saida") and os.listdir(f"{OUT}/auto/Saida"), 60)
    yield from foto("8_pasta_auto"); p._acionar()
    checar("pasta_auto", os.listdir(f"{OUT}/auto/Saida") == ["contrato_cpf_cnpj.pdf"], str(p.log.get(0, "end")[-1:]))

    # ---------------- bloco 2 de ideias
    for chave, ent, ext in [("impostos", ["teste/fiscal/xmls/nfe_1001.xml", "teste/fiscal/xmls/nfe_1002.xml"], ".xlsx"),
                            ("fiscais_excel", ["teste/fiscal/xmls/cte_500.xml", "teste/fiscal/xmls/nfse_abrasf_77.xml"], ".xlsx"),
                            ("boletos", ["teste/fiscal/boleto_1001.pdf", "teste/fiscal/boleto_1002.pdf"], ".xlsx"),
                            ("lgpd", ["teste/lgpd"], ".xlsx")]:
        w.abrir(chave); p = w.paginas[chave]
        for e in ent: p.precarregar(os.path.abspath(e))
        if chave == "impostos": p.opcoes.vars["tabela"][1].set(os.path.abspath("teste/fiscal/tabela_ncm.csv"))
        saida["v"] = f"{OUT}/{chave}{ext}"; n0 = len(msgs); p._acionar()
        yield from esperar(p)
        checar(chave, os.path.exists(saida["v"]), ultima())
        yield from foto(f"b_{chave}")
    w.abrir("contratos"); p = w.paginas["contratos"]
    p.precarregar(os.path.abspath("teste/contratos/contrato_v1.pdf")); p.precarregar(os.path.abspath("teste/contratos/contrato_v2.pdf"))
    saida["v"] = f"{OUT}/contratos.pdf"; p._acionar()
    yield from esperar(p); checar("contratos", os.path.exists(saida["v"]) and "risco alto" in ultima(), ultima())
    yield from foto("b_contratos")
    w.abrir("sped"); p = w.paginas["sped"]
    p.precarregar(os.path.abspath("teste/fiscal/efd_122026.txt")); p.precarregar(os.path.abspath("teste/fiscal/xmls"))
    saida["v"] = f"{OUT}/sped.xlsx"; p._acionar()
    yield from esperar(p); checar("sped", os.path.exists(saida["v"]), ultima())
    w.abrir("conciliacao"); p = w.paginas["conciliacao"]
    p.precarregar(os.path.abspath("teste/conciliacao/extrato.ofx"))
    for a in ("teste/fiscal/xmls/nfe_1001.xml", "teste/fiscal/boleto_1002.pdf", "teste/fiscal/xmls/cte_500.xml"):
        p.precarregar(os.path.abspath(a))
    saida["v"] = f"{OUT}/conciliacao.xlsx"; p._acionar()
    yield from esperar(p); checar("conciliacao", os.path.exists(saida["v"]), ultima())
    yield from foto("b_conciliacao")
    w.abrir("receita"); p = w.paginas["receita"]; p.var_cnpj.set("00.000.000/0001-91")
    p._acionar()
    yield from esperar(p)
    vals = [p.tv.item(i)["values"] for i in p.tv.get_children()]
    checar("receita", vals and "ATIVA" in str(vals[0]), str(vals[:1]))
    yield from foto("b_receita")
    w.abrir("painel"); p = w.paginas["painel"]; p.atualizar()
    yield from foto("b_painel")
    saida["v"] = f"{OUT}/painel.xlsx"; p._acionar()
    yield from esperar(p); checar("painel", os.path.exists(saida["v"]) and len(p.tv_f.get_children()) >= 1, p.lbl["text"][:90])
    w.abrir("historico"); p = w.paginas["historico"]
    import historico as H
    checar("auditoria", H.verificar_cadeia() == [] and len(H.listar()) >= 10, f"{len(H.listar())} registros íntegros")
    w.abrir("equipe"); p = w.paginas["equipe"]; rede = f"{OUT}/rede"; os.makedirs(rede); p.pasta.var.set(rede); p._acionar()
    import config, modelos
    checar("equipe", config.pasta_dados() == rede and len(H.listar()) >= 10 and len(modelos.carregar()) == 1,
           f"{len(H.listar())} registros e {len(modelos.carregar())} modelo na pasta compartilhada")
    p._local()
    yield from foto("b_equipe")
    w.abrir("instalar")
    yield from foto("b_instalar")
    w.abrir("assinar_digital"); p = w.paginas["assinar_digital"]
    yield from bombear(lambda: len(p.opcoes.widgets["cert_win"][0]["values"]) > 0, 20)
    checar("lista certificados Windows", len(p.opcoes.widgets["cert_win"][0]["values"]) >= 1)

    # menu do botão direito (só abre a tela; não instala)
    w.abrir("menu_contexto")
    yield from foto("9_menu_contexto")

def driver(g):
    try:
        cond, t = next(g)
    except StopIteration:
        print("FALHAS:", falhas or "nenhuma"); w.destroy(); return
    except Exception:
        import traceback; traceback.print_exc(); falhas.append("EXCEÇÃO"); print("FALHAS:", falhas); w.destroy(); return
    t0 = time.time()
    def poll():
        if cond() or time.time() - t0 > t:
            if time.time() - t0 > t and t > 1: print("   (tempo esgotado)")
            w.after(10, driver, g)
        else:
            w.after(50, poll)
    w.after(50, poll)
w.after(300, driver, roteiro())
w.mainloop()
