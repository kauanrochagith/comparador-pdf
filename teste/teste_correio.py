"""Motor do correio contra servidores falsos locais (nenhuma caixa real é tocada)."""
import os, shutil, sys, time
sys.path[:0] = [os.getcwd(), os.path.join(os.getcwd(), "teste")]
AD = os.path.abspath("teste/appdata_correio"); shutil.rmtree(AD, ignore_errors=True); os.makedirs(AD); os.environ["APPDATA"] = AD
import correio as K, correio_interno as I, servidor_falso as S  # noqa: E402
falhas = []


def C(n, ok, extra=""):
    print("OK   " if ok else "FALHA", n, extra)
    if not ok: falhas.append(n)


def erro(f):
    try: f()
    except K.ErroCorreio as e: return str(e)
    return ""


for move, rot in ((True, True), (False, False)):
    print(f"--- servidor move={move} rótulos={rot}")
    e = S.Estado(move, rot)
    pi, ps = S.imap(e), S.smtp(e)
    for n in range(5):
        m = K.montar(f"p{n}@x.com", f"José Ação {n}", "eu@x.com", f"Cotação nº {n}", f"corpo {n} café", anexos=[("boleto é.pdf", b"%PDF" + bytes(50))] if n == 2 else ())
        e.por("INBOX", m.as_bytes(), ["\\Seen"] if n == 0 else [])
    e.por("INBOX", "From: =?iso-8859-1?Q?Jo=E3o?= <j@x.com>\r\nSubject: =?utf-8?B?w4l0aWNh?=\r\nDate: lixo\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<style>x</style><p>Olá&nbsp;<b>você</b></p><script>alert(1)</script><a href='http://golpe.com'>Banco</a>".encode(), [])
    c = K.salvar_conta({"tipo": "imap", "email": "eu@x.com", "nome": "Eu", "imap": "127.0.0.1", "imap_porta": pi, "smtp": "127.0.0.1", "smtp_porta": ps, "senha": "s3nha ção\"x"})
    m = K.motor(c)
    C("senha não fica em texto", "s3nha" not in open(K._arq_contas(), encoding="utf-8").read())
    C("sincroniza", m.sincronizar("entrada") == 6 and m.sincronizar("entrada") == 0)
    l = m.listar("entrada"); C("cabeçalhos com acento", {"Cotação nº 3", "Ética"} <= {x["assunto"] for x in l} and any(x["de_nome"] == "João" for x in l))
    C("lida/anexo", sum(x["lida"] for x in l) == 1 and [x["assunto"] for x in l if x["anexo"]] == ["Cotação nº 2"])
    C("pastas", m.pastas() == list(K.PASTAS), str(m.mapa))
    u = next(x["uid"] for x in l if x["anexo"]); d = m.abrir("entrada", u)
    C("abrir com anexo", d["anexos"][0]["nome"] == "boleto é.pdf" and "corpo 2 café" in d["texto"])
    C("abrir não marca como lida no servidor", "\\Seen" not in e.msgs["INBOX"][u][0])
    h = m.abrir("entrada", next(x["uid"] for x in l if x["assunto"] == "Ética"))
    C("html vira texto e mostra o link real", h["texto"] == "Olá você\nBanco <http://golpe.com>", repr(h["texto"]))
    C("html seguro sem script", "alert" not in K.html_seguro(h["html"]) and "default-src 'none'" in K.html_seguro(h["html"]))
    m.marcar("entrada", [u], lida=True, estrela=True); C("marcar", {"\\Seen", "\\Flagged"} <= e.msgs["INBOX"][u][0] and len(m.listar("", so_estrela=True)) == 1)
    m.excluir("entrada", [u]); C("excluir vai para a lixeira", u not in e.msgs["INBOX"] and len(e.msgs["Lixeira"]) == 1)
    m.sincronizar("lixeira"); x = m.listar("lixeira")[0]; m.excluir("lixeira", [x["uid"]]); C("excluir de vez", not e.msgs["Lixeira"])
    m.mover("entrada", [m.listar("entrada")[0]["uid"]], "arquivo"); C("arquivar", len(e.msgs["Arquivo"]) == 1)
    C("busca no servidor", m.buscar_servidor("entrada", "café") >= 2 and len(m.listar("entrada", "café")) >= 2)
    with open(os.path.join(AD, "a.txt"), "w") as f: f.write("x")
    m.enviar("Ana <ana@y.com>; b@y.com", "Olá çã", "texto\n.ponto", cc="c@y.com", cco="oculto@y.com", anexos=[os.path.join(AD, "a.txt")], resposta=h | {"msgid": "<1@x>", "referencias": "<0@x>"})
    p, b = e.enviados[-1]; r = K.interpretar(b.replace(b"\r\n..", b"\r\n."))
    C("envio", p == ["ana@y.com", "b@y.com", "c@y.com", "oculto@y.com"] and r["texto"] == "texto\n.ponto" and r["assunto"] == "Olá çã" and r["anexos"][0]["nome"] == "a.txt")
    C("cco não aparece na mensagem", b"oculto" not in b); C("resposta ligada à conversa", r["referencias"] == "<0@x> <1@x>")
    C("cópia em Enviados", len(e.msgs["Enviados"]) == 1)
    m.salvar_rascunho("", "Meu rascunho", "abc"); m.sincronizar("rascunhos"); x = m.listar("rascunhos")[0]
    m.salvar_rascunho("z@y.com", "Meu rascunho 2", "abc", anterior=x["uid"]); m.sincronizar("rascunhos")
    C("rascunho substitui o anterior", [x["assunto"] for x in m.listar("rascunhos")] == ["Meu rascunho 2"])
    e.validade = 2; m.sel = None; m.sincronizar("entrada"); C("pasta renumerada", len(m.listar("entrada")) == len(e.msgs["INBOX"]))
    m.con.sock.close(); C("reconecta sozinho", m.sincronizar("entrada") == 0)
    C("erro claro sem destinatário", "para quem" in erro(lambda: m.enviar("", "a", "b")))
    C("endereço recusado", "recusa@y.com" in erro(lambda: m.enviar("recusa@y.com", "a", "b")))
    C("quebra de linha no assunto não injeta cabeçalho", b"\r\nBcc:" not in K.montar("a@a.com", "", "b@b.com", "x\r\nBcc: z@z.com", "").as_bytes())
    c2 = K.salvar_conta(dict(c, id="ruim", senha="errada")); C("senha errada", "recusou" in erro(lambda: K.motor(c2).sincronizar("entrada"))); K.remover_conta("ruim"); K.remover_conta(c["id"])
C("anexo grande", "20 MB" in erro(lambda: K.montar("a@a.com", "", "b@b.com", "", "", anexos=[("g.bin", bytes(21 << 20))])))
C("contatos", K.contatos()[0]["vezes"] == 2); K.alterar_contato("c@y.com", favorito=True); C("favorito primeiro", K.contatos()[0]["email"] == "c@y.com")
C("endereço incompleto é avisado", "beto" in erro(lambda: K.montar("a@a.com", "", "ana@x.com, beto", "", "")) and K.enderecos('"Souza, Ana" <A@x.com>;; b@y.com,') == [("Souza, Ana", "a@x.com"), ("", "b@y.com")])
C("pasta com acento", K.de_utf7(K.utf7("Lixo & Eletrônico")) == "Lixo & Eletrônico" and K.utf7("Entwürfe") == "Entw&APw-rfe")

print("--- Google"); e = S.Estado(); pi, ps = S.imap(e), S.smtp(e); pg, nav = S.google(e)
K.GOOGLE.update(auth=f"http://127.0.0.1:{pg}/auth", token=f"http://127.0.0.1:{pg}/token", revogar=f"http://127.0.0.1:{pg}/rev")
cred = {"cliente_id": "ID", "cliente_segredo": "SEG"}
C("estado falso é recusado", "concluída" in erro(lambda: K.conectar_google(cred, lambda u: nav(u, "falso"), espera=2)))
C("pessoa nega", "access_denied" in erro(lambda: K.conectar_google(cred, lambda u: nav(u, erro=True), espera=5)))
c = K.conectar_google(cred, nav, espera=10); t = open(K._arq_contas(), encoding="utf-8").read()
C("conectado e cifrado", c["email"] == "teste@gmail.com" and "REN" not in t.replace("renovar", "") and '"SEG"' not in t)
c = K.salvar_conta(dict(c, imap="127.0.0.1", imap_porta=pi, smtp="127.0.0.1", smtp_porta=ps)); m = K.motor(c)
e.por("INBOX", K.montar("a@a.com", "", "teste@gmail.com", "oi", "x").as_bytes()); C("entra com autorização", m.sincronizar("entrada") == 1)
m.enviar("q@q.com", "s", "t"); C("envia e não duplica em Enviados", len(e.enviados) == 1 and not e.msgs["Enviados"] and "Bearer TOK1" in e.logins[-1])
import notificacoes as N  # noqa: E402
K._verificar(); time.sleep(1.1); e.por("INBOX", K.montar("novo@a.com", "", "teste@gmail.com", "Boleto", "x").as_bytes()); a = K._verificar()
C("aviso de mensagem nova", [x["texto"] for x in a] == ["Boleto"] and not K._verificar())
K.remover_conta(c["id"])

print("--- interno"); eq = os.path.join(AD, "equipe"); import config; config.gravar(pasta_dados=eq)  # noqa: E402,E401
a = I.criar("Ana Souza", "Compras"); os.environ["USERNAME"] = "outro"; b = I.criar("Beto Lima", "Financeiro"); z = I.criar("Zé Ação", "Compras")
C("endereços", (a["email"], z["email"]) == ("ana.souza@equipe", "ze.acao@equipe")); C("nome de outra pessoa", "já é de outra" in erro(lambda: I.criar("Ana Souza")))
A, B, Z = (K.motor(x) for x in (a, b, z))
A.enviar("beto.lima", "Pedido 10", "confere?", anexos=[("n.pdf", b"123"), ("n.pdf", b"456")]); l = B.listar("entrada")
d = B.abrir("entrada", l[0]["uid"]); C("entrega com anexos", [(x["nome"], x["dados"]) for x in d["anexos"]] == [("n.pdf", b"123"), ("n (2).pdf", b"456")] and d["de"] == "Ana Souza <ana.souza@equipe>")
B.enviar(d["responder"], "Re: Pedido 10", "ok"); C("resposta", A.listar("entrada")[0]["assunto"] == "Re: Pedido 10" and len(A.listar("enviados")) == 1)
B.enviar("compras", "Setor", "oi"); C("envio por setor", len(Z.listar("entrada")) == 1 and len(A.listar("entrada")) == 2)
Z.enviar("todos", "Aviso", "oi"); C("envio para todos", len(A.listar("entrada")) == 3 and len(B.listar("entrada")) == 2)
A.enviar("ana.souza", "Lembrete", "x"); C("para si mesmo", {x["pasta"] for x in A.listar("", "lembrete")} == {"entrada", "enviados"})
C("internet recusada com explicação", "conta de e-mail" in erro(lambda: A.enviar("x@gmail.com", "a", "b")))
i = B.listar("entrada")[0]["uid"]; B.marcar("entrada", [i], lida=True, estrela=True); B.excluir("entrada", [i]); C("lixeira", B.listar("lixeira")[0]["lida"]); B.excluir("lixeira", [i]); C("apagar de vez", not B.listar("lixeira"))
C("caminho malicioso barrado", "não encontrada" in erro(lambda: B.abrir("entrada", "../ana.souza/" + A.listar("enviados", "lembrete")[0]["uid"])))
print("FALHAS:", falhas or "nenhuma"); sys.exit(bool(falhas))
