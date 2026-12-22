"""Divergências (ficha, contestação, indicadores), aviso de ficha aberta por outra pessoa e listas de verificação."""
import datetime as dt
import os
import sys

sys.path.insert(0, "teste")
import kit  # noqa: E402

w = kit.iniciar("smoke_divergencias")
H = dt.date.today()


def pag(k):
    w.abrir(k)
    w.update()
    return w.paginas[k]


def tops(p):
    return [x for x in p.winfo_children() if x.winfo_class() == "Toplevel"]


def roteiro():
    import cadastros as D
    import checklists
    import divergencias as V
    import em_uso
    import fitz
    import historico
    erros = []
    w.report_callback_exception = lambda *a: erros.append(str(a[1]))
    CAD = D.CADASTROS["divergencias"]
    forn = D.CADASTROS["fornecedores"]
    D.salvar(forn, {"nome": "Parafusos Silva", "email": "vendas@parafusos.exemplo"})
    doc = os.path.join(kit.OUT, "nota.pdf")
    d = fitz.open()
    d.new_page().insert_text((72, 72), "Nota 123 - 20 parafusos")
    d.save(doc)
    d.close()
    # dados de exemplo (datas antigas para o tempo médio)
    a = D.salvar(CAD, {"nome": "Nota 123 cobrou 20 parafusos a mais", "fornecedor": "Parafusos Silva", "valor": "200",
                       "tipo": "Cobrança a mais", "responsavel": "Ana", "setor": "Compras", "documento": doc})
    b = D.salvar(CAD, {"nome": "Preço do cabo diferente", "fornecedor": "Parafusos Silva", "valor": "50", "tipo": "Preço diferente",
                       "situacao": "Resolvida", "recuperado": "50", "responsavel": "Ana"})
    D.salvar(CAD, {"nome": "Faltou caixa", "fornecedor": "Cabos Sul", "valor": "80", "tipo": "Faltou mercadoria", "responsavel": "Bruno"})

    def mexer(lst):
        for x in lst:
            if x["id"] == b["id"]:
                x["criado"] = (H - dt.timedelta(days=6)).isoformat()
                x["resolvida"] = H.isoformat()
    D.guardados.mudar("cad_divergencias", mexer)
    kit.checar("encerrar marca data", D.listar(CAD) and next(x for x in D.listar(CAD) if x["id"] == b["id"])["resolvida"])

    # ---- tela e ações
    p = pag("divergencias")
    yield from kit.foto("1_divergencias")
    p.tv.selection_set(a["id"])
    kit.respostas["salvar"] = os.path.join(kit.OUT, "contestacao.pdf")
    p.acao("divergencias:contestar")       # sem conta de e-mail: salva PDF e copia texto
    yield from kit.pausa(0.5)
    kit.checar("contestação sem e-mail salva PDF", os.path.isfile(kit.respostas["salvar"]) and "Sem conta de e-mail" in str(
        kit.msgs[-1][1]), kit.ultima())
    txt = w.clipboard_get()
    kit.checar("texto da contestação", "Parafusos Silva" in txt and "R$ 200,00" in txt and "nota.pdf" in txt, txt[:200])
    x = next(x for x in D.listar(CAD) if x["id"] == a["id"])
    kit.checar("vira «Contestada» com data", x["situacao"] == "Contestada" and x["contestado"] == H.isoformat(), x)
    kit.checar("e-mail do fornecedor achado", V._email_fornecedor("parafusos silva") == "vendas@parafusos.exemplo")
    w.abrir("divergencias")

    # ---- indicadores
    p.acao("divergencias:abrir_indicadores")
    w.update()
    pi = w.paginas["indicadores"]
    r = V.indicadores({"de": "", "ate": ""})
    rank = r.abas[0].linhas
    kit.checar("ranking: Parafusos Silva primeiro", rank[0][1] == "Parafusos Silva" and rank[0][2] == 2, rank)
    tempo = r.abas[1].linhas
    kit.checar("tempo médio 6 dias", tempo[0][3] == 6, tempo[:2])
    kit.checar("encontrado × recuperado", r.abas[2].linhas[-1][2] == 330 and r.abas[2].linhas[-1][3] == 50, r.abas[2].linhas)
    kit.checar("resumo", "330,00" in r.resumo and "Tempo médio" in r.resumo, r.resumo)
    pi.vars["de"].set((H + dt.timedelta(days=1)).strftime("%d/%m/%Y"))
    kit.checar("período vazio", V.indicadores({"de": pi.vars["de"].get(), "ate": ""}).abas[0].linhas == [])
    pi.vars["de"].set("")
    pi.btn.invoke()
    yield from kit.esperar(lambda: getattr(pi, "res", None) is not None, 30)
    yield from kit.foto("2_indicadores")

    # ---- registrar divergência a partir de uma conferência
    pd_ = pag("duplicadas")
    pd_.listas["arquivos"].caminhos[:] = [doc] if hasattr(pd_.listas["arquivos"], "caminhos") else []
    antes = set(id(t) for t in tops(w.paginas.get("divergencias") or w))
    V.registrar_de_ferramenta(pd_)
    w.update()
    pdv = w.paginas["divergencias"]
    fichas = [t for t in tops(pdv) if id(t) not in antes]
    kit.checar("ficha pré-preenchida", fichas and fichas[-1].v["origem"].get() == "Nota duplicada"
               and fichas[-1].v["documento"].get() == doc, [f.v["origem"].get() for f in fichas])
    if fichas:
        fichas[-1].v["nome"].set("Boleto repetido")
        fichas[-1].salvar()
    kit.checar("divergência salva", any(x["nome"] == "Boleto repetido" for x in D.listar(CAD)))

    # ---- duas pessoas na mesma ficha
    chave = f"divergencias:{a['id']}"

    def outro(dd):
        dd.setdefault(chave, {})["PC-JOAO:joao:1"] = {"quem": "João", "computador": "PC-JOAO",
                                                       "quando": dt.datetime.now().isoformat(timespec="seconds")}
    D.guardados.mudar("em_uso", outro, {})
    item = next(x for x in D.listar(CAD) if x["id"] == a["id"])
    f = pdv.editar(item)
    w.update()
    avisos = [c for c in f.winfo_children() if c.winfo_class() == "Label" and "João" in c.cget("text")]
    kit.checar("avisa que João está com a ficha", bool(avisos))
    yield from kit.foto_janela(f, "3_ficha_em_uso")
    D.salvar(CAD, dict(item, nome="Mudado pelo João", valor="200", criado=item["criado"],
                       contestado=dt.date.fromisoformat(item["contestado"]).strftime("%d/%m/%Y")))
    kit.respostas["sim"] = False
    f.v["obs"].insert("1.0", "minha anotação")
    f.salvar()
    kit.checar("conflito pergunta antes de sobrescrever", "Outra pessoa mudou" in str(kit.msgs[-1][1]) and f.winfo_exists(), kit.ultima())
    f.destroy()
    w.update()
    kit.checar("soltou ao fechar", em_uso.sessao() not in D.guardados.ler("em_uso", {}).get(chave, {}))
    kit.checar("outro continua marcado", [o["quem"] for o in em_uso.quem(chave)] == ["João"])

    # ---- excluir vai para a lixeira
    kit.respostas["sim"] = True
    pdv.trocar("lista")
    pdv.atualizar()
    pdv.tv.selection_set(b["id"])
    pdv.excluir()
    kit.checar("excluir avisa lixeira", "Lixeira" in str([m for m in kit.msgs if m[0] == "ask"][-1][1]))

    # ---- listas de verificação
    pl = pag("listas_verificacao")
    kit.checar("listas padrão", "Nota fiscal" in checklists.tipos() and pl.lb.size() >= 5)
    pl.nova()
    pl.v_nome.set("Nota de serviço")
    pl.txt.insert("1.0", "ISS retido certo\nCódigo do serviço\n")
    pl.salvar()
    kit.checar("lista nova salva", checklists.listas()["Nota de serviço"] == ["ISS retido certo", "Código do serviço"])
    yield from kit.foto("4_listas")
    j = checklists.dialogo(pl, doc, "Nota de serviço")
    w.update()
    j.vs["ISS retido certo"].set(True)
    yield from kit.foto_janela(j, "5_conferir_lista")
    kit.respostas["sim"] = False
    j.ok()
    h = historico.listar()[-1]
    kit.checar("lista no histórico", h["tipo"] == "Lista de verificação" and h["problemas"] == 1 and "1 de 2" in h["resultado"], h)
    kit.checar("sem erros de tela", not erros, erros)


kit.rodar(roteiro())
