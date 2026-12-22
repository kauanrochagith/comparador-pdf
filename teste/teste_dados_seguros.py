"""Testa proteção por senha da pasta de dados, conserto de arquivo danificado e lixeira."""
import os
import shutil
import sys

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_seguros")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)

import cadastros as D  # noqa: E402
import config  # noqa: E402
import cripto  # noqa: E402
import guardados  # noqa: E402
import historico  # noqa: E402

falhas = []


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, "" if ok else extra)
    if not ok:
        falhas.append(nome)


def erro(f, *a, tipo=Exception):
    try:
        f(*a)
    except tipo as e:
        return e
    return None


pasta = config.pasta_dados()
cl = D.CADASTROS["clientes"]
x = D.salvar(cl, {"nome": "Padaria Sigilosa", "valor": "900"})
historico.registrar("Teste", [], "ok", [], 0)
arq = guardados.caminho("cad_clientes")

# ---- danificado volta da cópia
D.salvar(cl, dict(x, valor="950"))          # agora existe .bak com a versão anterior
with open(arq, "w", encoding="utf-8") as f:
    f.write('[{"id": "quebrado"')            # queda de energia no meio
lst = D.listar(cl)
ck("arquivo danificado volta da cópia", lst and lst[0]["nome"] == "Padaria Sigilosa" and os.path.isfile(arq + ".danificado"), lst)
ck("problema anotado", any("cad_clientes" in p for p in cripto.problemas))
with open(arq, "w", encoding="utf-8") as f:
    f.write("lixo")
ck("verificação ao abrir conserta", any("cad_clientes" in p for p in cripto.verificar([pasta])) and D.listar(cl))

# ---- proteção por senha
ck("senha curta recusada", "8 caracteres" in str(erro(cripto.ligar, pasta, "123", "123")))
ck("senhas diferentes", "diferentes" in str(erro(cripto.ligar, pasta, "segredo123", "segredo124")))
n = cripto.ligar(pasta, "segredo da equipe", "segredo da equipe")
ck("arquivos cifrados", n >= 2 and b"Padaria" not in open(arq, "rb").read() and open(arq, "rb").read().startswith(cripto.MARCA)
   and b"Teste" not in open(historico._arquivo(), "rb").read(), n)
ck("com a chave na sessão, tudo funciona", D.listar(cl)[0]["nome"] == "Padaria Sigilosa" and historico.listar())
D.salvar(cl, {"nome": "Mercado Novo"})
ck("grava cifrado", b"Mercado" not in open(arq, "rb").read() and len(D.listar(cl)) == 2)
cripto._chaves.clear()                         # app aberto de novo: ainda sem senha
ck("sem senha não lê", isinstance(erro(D.listar, cl), cripto.PrecisaSenha))
ck("sem senha não grava", isinstance(erro(D.salvar, cl, {"nome": "X"}), cripto.PrecisaSenha))
ck("histórico sem senha não grava por cima", (historico.registrar("X", [], "x"), True)[1] and b"GODOCS-ENC1" in open(historico._arquivo(), "rb").read())
ck("senha errada", isinstance(erro(cripto.desbloquear, pasta, "errada"), cripto.SenhaErrada))
cripto.desbloquear(pasta, "segredo da equipe", lembrar=True)
ck("senha certa", len(D.listar(cl)) == 2)
cripto._chaves.clear()
ck("lembrada neste usuário (cifrada pelo Windows)", len(D.listar(cl)) == 2 and "segredo" not in open(config._arq(), encoding="utf-8").read())
cripto.esquecer(pasta)
ck("esquecer", isinstance(erro(D.listar, cl), cripto.PrecisaSenha))
ck("desligar pede a senha certa", isinstance(erro(cripto.desligar, pasta, "x"), cripto.SenhaErrada))
cripto.desligar(pasta, "segredo da equipe")
ck("desligar volta ao normal", b"Padaria" in open(arq, "rb").read() and not cripto.protegida(pasta) and len(D.listar(cl)) == 2)

# ---- lixeira
ids = [c["id"] for c in D.listar(cl)]
D.remover(cl, ids[:1], "Ana")
ck("excluído vai para a lixeira", len(D.listar(cl)) == 1 and D.lixeira()[0]["quem"] == "Ana")
D.restaurar([D.lixeira()[0]["id"]])
ck("restaurar devolve", len(D.listar(cl)) == 2 and not D.lixeira())
n_hist = len(historico.listar())
historico.limpar()
ck("limpar histórico vai para a lixeira", historico.listar() == [] and D.lixeira()[0]["origem"] == "historico")
historico.registrar("Depois", [], "ok")
D.restaurar([D.lixeira()[0]["id"]])
ck("histórico restaurado junto com o novo", len(historico.listar()) == n_hist + 1, len(historico.listar()))
D.remover(cl, ids[1:])
D.esvaziar_lixeira()
ck("esvaziar", D.lixeira() == [])
print("FALHAS:", falhas or "nenhuma")
