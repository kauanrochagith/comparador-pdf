"""Usa de verdade: Cópia de segurança, Lixeira, Usuários e permissões, Segurança (senha + trava) e senha ao abrir."""
import os
import shutil
import sys
import time

sys.path.insert(0, "teste")
import kit  # noqa: E402

w = kit.iniciar("smoke_seguranca")
DEST = os.path.join(kit.OUT, "copias")
SENHA = "frase secreta da equipe"


def pag(k):
    w.abrir(k)
    w.update()
    return w.paginas[k]


def roteiro():
    import cadastros as D
    import config
    import cripto
    import ui_seguranca as S
    import usuarios
    erros = []
    w.report_callback_exception = lambda *a: erros.append(str(a[1]))
    cl = D.CADASTROS["clientes"]
    D.salvar(cl, {"nome": "Cliente Um"})
    x2 = D.salvar(cl, {"nome": "Cliente Dois"})

    # ---- cópia de segurança
    p = pag("copia_seguranca")
    p.v_pasta.set(DEST)
    p.agora()
    kit.checar("cópia feita e listada", len(p.tv.get_children()) == 1, kit.ultima())
    p.v_freq.set("Semanal")
    kit.checar("preferências salvas", p.salvar_pref() and config.ler()["copia_seguranca"]["frequencia"] == "Semanal")
    yield from kit.foto("1_copia")
    D.salvar(cl, {"nome": "Cliente Três"})
    p.tv.selection_set(p.tv.get_children()[0])
    kit.respostas["sim"] = True
    p.restaurar()
    kit.checar("restaurou", len(D.listar(cl)) == 2 and "arquivos devolvidos" in kit.ultima(), kit.ultima())
    kit.checar("lista mostra «antes de restaurar»", any(p.tv.set(i, "1") == "antes de restaurar" for i in p.tv.get_children()))
    p.verificar()
    kit.checar("verificar dados", "tudo certo" in kit.ultima(), kit.ultima())

    # ---- lixeira
    D.remover(cl, [x2["id"]])
    p = pag("lixeira")
    p.atualizar()
    kit.checar("item na lixeira", len(p.tv.get_children()) == 1 and "Cliente Dois" in p.tv.set(p.tv.get_children()[0], "2"))
    yield from kit.foto("2_lixeira")
    p.tv.selection_set(p.tv.get_children()[0])
    p.recuperar()
    kit.checar("recuperado", any(x["nome"] == "Cliente Dois" for x in D.listar(cl)) and not p.tv.get_children())

    # ---- usuários
    p = pag("usuarios")
    p.eu_mesmo()
    p.v["setor"].set("Compras")
    p.salvar()
    p.novo()
    p.v["login"].set("estagiario")
    p.v["nome"].set("Estagiário")
    p.v["perfil"].set("Personalizado")
    p.salvar()
    kit.checar("personalizado sem funções recusado", "pelo menos uma função" in kit.ultima(), kit.ultima())
    p.funcoes()
    j = p.janela_funcoes
    j.vs["leitor_pdf"].set(True)
    j.vs["revisar"].set(True)
    j.ok()
    p.salvar()
    p.ligar_desligar()
    kit.checar("usuários e permissões ligadas", usuarios.ativo() and len(p.tv.get_children()) == 2)
    yield from kit.foto("3_usuarios")
    eu = os.environ["USERNAME"]
    os.environ["USERNAME"] = "estagiario"
    kit.checar("estagiário: só o marcado", usuarios.permitido("revisar") and not usuarios.permitido("seguranca"))
    kit.checar("app recusa função bloqueada", w._liberada("seguranca") is False and "não está liberada" in kit.ultima(), kit.ultima())
    os.environ["USERNAME"] = "visitante_x"
    kit.checar("visitante: só leitura", usuarios.permitido("leitor_pdf") and not usuarios.permitido("revisar"))
    os.environ["USERNAME"] = eu
    kit.checar("setor no histórico", usuarios.setor_atual() == "Compras")
    p.ligar_desligar()
    kit.checar("desligou", not usuarios.ativo())

    # ---- segurança: senha dos dados
    p = pag("seguranca")
    p.s1.set(SENHA)
    p.s2.set(SENHA)
    p.proteger()
    pasta = config.pasta_dados()
    kit.checar("dados protegidos", cripto.protegida(pasta) and open(D.guardados.caminho("cad_clientes"), "rb").read().startswith(cripto.MARCA))
    yield from kit.foto("4_seguranca")
    p.vm.set("5 minutos")
    p.salvar_bloqueio()
    import bloqueio
    kit.checar("bloqueio salvo (senha dos dados)", bloqueio.minutos() == 5 and bloqueio.pode_bloquear())

    # ---- trava por inatividade
    w._instalar_trava()
    t = w.trava
    t.ultimo = time.monotonic() - 400
    t._conferir()
    kit.checar("travou sozinho", t.painel is not None)
    yield from kit.foto("5_travado")
    t.sv.set("errada")
    t.ok()
    kit.checar("senha errada não destrava", t.painel is not None)
    t.sv.set(SENHA)
    t.ok()
    kit.checar("destravou", t.painel is None)

    # ---- senha ao abrir
    cripto._chaves.clear()
    kit.checar("sem chave = trancada", pasta in S.pastas_trancadas())

    def preencher(senha, depois=None):
        def f():
            j = getattr(w, "janela_senha", None)
            if not j or not j.winfo_exists():
                w.after(100, f)
                return
            j.sv.set(senha)
            j.ok()
            if depois:
                w.after(200, depois)
        return f

    fotos = {}

    def foto_senha():
        j = w.janela_senha
        if j.winfo_exists():
            from PIL import ImageGrab
            import ctypes
            j.update()
            ImageGrab.grab(window=ctypes.windll.user32.GetParent(j.winfo_id())).save(f"{kit.OUT}/6_senha.png")
            fotos["ok"] = True
            j.sv.set(SENHA)
            j.ok()
    w.after(300, preencher("errada", foto_senha))
    ok = S.pedir_senha(w, pasta)
    kit.checar("pede senha e entra", ok and fotos.get("ok") and D.listar(cl))

    # tirar a senha
    kit.respostas["texto"] = SENHA
    p = pag("seguranca")
    p.tirar()
    kit.checar("senha tirada", not cripto.protegida(pasta) and b"Cliente" in open(D.guardados.caminho("cad_clientes"), "rb").read())
    p.vm.set("Desligado")
    p.salvar_bloqueio()

    # ajuda das telas novas
    import ajuda
    for k in ("copia_seguranca", "lixeira", "seguranca", "usuarios"):
        kit.checar(f"ajuda {k}", bool(ajuda.textos(k)["partes"]))
    kit.checar("sem erros de tela", not erros, erros)
    shutil.rmtree(DEST, ignore_errors=True)


kit.rodar(roteiro())
