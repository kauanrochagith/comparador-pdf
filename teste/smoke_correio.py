"""Tela do correio com servidores falsos e com o correio interno."""
import os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "teste"))
import kit  # noqa: E402
w = kit.iniciar("smoke_correio")
import correio as K, correio_interno as I, config, servidor_falso as S  # noqa: E402,E401


def roteiro():
    C = kit.checar
    e = S.Estado(); pi, ps = S.imap(e), S.smtp(e)
    for n in range(4):
        e.por("INBOX", K.montar("ana@x.com", "Ana Souza", "eu@x.com", f"Cotação nº {n}", f"Bom dia,\nsegue a cotação {n}: https://exemplo.com/p", cc="outro@x.com" if n == 3 else "", anexos=[("proposta.pdf", b"%PDF-1.4 x")] if n == 3 else ()).as_bytes())
    w.abrir("correio"); yield from kit.pausa(0.5)
    p = w.paginas["correio"]
    yield from kit.foto("1_inicio")
    j = p.conectar_outro(); j.v["prov"].set("E-mail da empresa / outro")
    for k, v in dict(email="eu@x.com", nome="Eu", senha="errada", imap="127.0.0.1", imap_porta=str(pi), smtp="127.0.0.1", smtp_porta=str(ps)).items(): j.v[k].set(v)
    j.ir(); yield from kit.esperar(lambda: kit.msgs, 10)
    C("senha errada não grava a conta", "recusou" in kit.ultima() and not K.contas(), kit.ultima())
    j.v["senha"].set("boa"); j.ir(); yield from kit.esperar(lambda: p.conta and len(p.itens) == 4, 10)
    C("conecta e lista", len(p.itens) == 4 and "(4)" in p.lb.get(0), p.lb.get(0))
    k3 = next(k for k, x in p.itens.items() if x["anexo"]); p.tv.selection_set(k3)
    yield from kit.esperar(lambda: p.msg, 10); yield from kit.pausa(0.5)
    C("abre e marca lida", p.msg["assunto"] == "Cotação nº 3" and p.itens[k3]["lida"] and "(3)" in p.lb.get(0))
    C("link destacado", p.txt.tag_ranges("link") != ()); yield from kit.foto("2_lendo")
    c = p.responder(True); C("responder a todos", "ana@x.com" in c.v["para"].get() and c.v["cc"].get() == "outro@x.com" and c.v["assunto"].get() == "Re: Cotação nº 3" and "> Bom dia," in c.txt.get("1.0", "end"))
    c.txt.insert("1.0", "Segue anexo o pedido."); kit.respostas["sim"] = False; c.enviar(); C("avisa anexo esquecido", "não anexou" in kit.ultima() and not e.enviados)
    f = os.path.join(kit.OUT, "pedido.txt"); open(f, "w").write("x"); c.anexar([f]); yield from kit.foto_janela(c, "3_escrever")
    c.enviar(); yield from kit.esperar(lambda: e.enviados, 10); yield from kit.esperar(lambda: not p.compositores, 10)
    C("enviado", K.interpretar(e.enviados[0][1])["anexos"][0]["nome"] == "pedido.txt" and not p.compositores)
    c = p.escrever(para="beto"); c.v["assunto"].set("x"); n = len(kit.msgs); c.enviar(); yield from kit.esperar(lambda: len(kit.msgs) > n, 10)
    C("endereço incompleto mantém o texto", "incompleto" in kit.ultima() and c.winfo_exists()); c.v["para"].set("beto@x.com"); kit.respostas["sim"] = True; c.fechar()
    yield from kit.esperar(lambda: not p.compositores, 10); C("fechar guarda rascunho", len(e.msgs["Rascunhos"]) == 1)
    p.tv.selection_set(k3); p.trocar_estrela(); yield from kit.esperar(lambda: p.itens[k3]["estrela"], 10); p.abrir_pasta("favoritas"); C("favoritas", len(p.itens) == 1)
    p.abrir_pasta("entrada"); p.tv.selection_set(*p.tv.get_children()[1:3]); p.excluir(); yield from kit.esperar(lambda: len(e.msgs["Lixeira"]) == 2, 10)
    C("excluir várias", len(e.msgs["INBOX"]) == 2); yield from kit.pausa(0.3)
    j = p.contatos(); j.tv.selection_set("ana@x.com"); j.favorito(); yield from kit.foto_janela(j, "4_contatos"); j.tv.selection_set("ana@x.com"); j.hist()
    C("histórico e favorito ao lado", p.contato == "ana@x.com" and len(p.itens) >= 2 and any("☆" in p.lb.get(i) for i in range(p.lb.size())))
    p.abrir_anexo({"nome": "x.exe", "dados": b""}); C("executável não abre", "instalar programas" in kit.ultima())
    j = p.contas(); j.txt.insert("1.0", "Eu da Silva\nCompras"); j.salvar(); c = p.escrever(); C("assinatura", "Eu da Silva" in c.txt.get("1.0", "end")); c.fechar()
    j.destroy()
    config.gravar(pasta_dados=os.path.join(kit.OUT, "equipe"))
    j = p.criar_interno(); j.vn.set("Ana Souza"); j.vs.set("Compras"); yield from kit.foto_janela(j, "5_interno"); j.ir(); yield from kit.pausa(0.4)
    C("correio interno", p.conta["email"] == "ana.souza@equipe")
    I.criar("Beto Lima", "Vendas"); c = p.escrever(para="beto.lima@equipe", assunto="Oi", texto="tudo bem?"); c.enviar(); yield from kit.esperar(lambda: not p.compositores, 10)
    cb = next(x for x in K.contas() if x.get("login") == "beto.lima"); p.recarregar(cb["id"]); yield from kit.pausa(0.4)
    C("colega recebeu", [x["assunto"] for x in p.itens.values()] == ["Oi"]); yield from kit.foto("6_interno")
    j = p.conectar_gmail(); j.var.set("nada.json"); j.ir(); C("credencial inválida explicada", "Google Cloud" in kit.ultima()); yield from kit.foto_janela(j, "7_gmail"); j.destroy()


kit.rodar(roteiro())
