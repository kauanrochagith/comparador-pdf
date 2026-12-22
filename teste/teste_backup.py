"""Testa cópia de segurança: fazer, listar, guardar só as últimas, restaurar e cópia automática."""
import os
import shutil
import sys
import time
import zipfile

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_backup")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
DEST = os.path.abspath("teste/saida_backup")
shutil.rmtree(DEST, ignore_errors=True)

import backup as B  # noqa: E402
import cadastros as D  # noqa: E402
import config  # noqa: E402

falhas = []


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, "" if ok else extra)
    if not ok:
        falhas.append(nome)


def erro(f, *a, **k):
    try:
        f(*a, **k)
    except Exception as e:  # noqa: BLE001
        return e
    return None


cl = D.CADASTROS["clientes"]
D.salvar(cl, {"nome": "Cliente Original"})
ck("recusa destino dentro dos dados", "dentro da própria pasta" in str(erro(B.fazer, os.path.join(config.pasta_config(), "x"))))
ck("recusa sem pasta", isinstance(erro(B.fazer, ""), B.ErroCopia))

c1 = B.fazer(DEST, 10)
with zipfile.ZipFile(c1) as z:
    nomes = z.namelist()
ck("zip tem manifesto e dados", B.MANIFESTO in nomes and any("cad_clientes" in n for n in nomes), nomes)
lst = B.copias(DEST)
ck("lista a cópia", len(lst) == 1 and lst[0]["motivo"] == "manual" and lst[0]["arquivos"] >= 1, lst)

# muda os dados e restaura
D.salvar(cl, {"nome": "Cliente Novo Depois"})
ck("dados mudaram", len(D.listar(cl)) == 2)
r = B.restaurar(c1)
ck("restaurou", r["arquivos"] >= 1 and [x["nome"] for x in D.listar(cl)] == ["Cliente Original"], (r, D.listar(cl)))
ck("guardou estado antes de restaurar", os.path.isfile(r["antes"])
   and any(c["motivo"] == "antes de restaurar" for c in B.copias(DEST)))

# guardar só as últimas (a «antes de restaurar» fica)
for _ in range(3):
    time.sleep(1.05)
    B.fazer(DEST, 2)
lst = B.copias(DEST)
ck("guarda só 2 + a de antes de restaurar", len([c for c in lst if c["motivo"] != "antes de restaurar"]) == 2
   and any(c["motivo"] == "antes de restaurar" for c in lst), [c["nome"] for c in lst])

# arquivo que não é cópia
falso = os.path.join(DEST, "nao.zip")
with zipfile.ZipFile(falso, "w") as z:
    z.writestr("a.txt", "x")
ck("recusa zip qualquer", "não é uma cópia" in str(erro(B.restaurar, falso)))
with open(os.path.join(DEST, "GoDocs-copia-quebrada.zip"), "wb") as f:
    f.write(b"lixo")
ck("cópia danificada aparece marcada", any(c["motivo"] == "danificada" for c in B.copias(DEST)))
os.remove(os.path.join(DEST, "GoDocs-copia-quebrada.zip"))

# preferências e cópia automática
ck("pede pasta para automática", "pasta" in str(erro(B.gravar_preferencias, frequencia="Diária", pasta="")))
ck("frequência inválida", isinstance(erro(B.gravar_preferencias, frequencia="Mensal"), B.ErroCopia))
auto = os.path.join(DEST, "auto")
B.gravar_preferencias(frequencia="Diária", pasta=auto, manter=3)
n1 = B._verificar()
ck("automática feita e avisada", len(n1) == 1 and n1[0]["titulo"] == "Cópia de segurança feita" and len(B.copias(auto)) == 1, n1)
ck("não repete no mesmo dia", B._verificar() == [] and len(B.copias(auto)) == 1)
B.gravar_preferencias(ultima="2020-01-01T00:00:00", pasta=os.path.join(config.pasta_config(), "dentro"))
n2 = B._verificar()
ck("falha vira aviso urgente", len(n2) == 1 and n2[0].get("urgente"), n2)
B.gravar_preferencias(frequencia="Desligada")
ck("desligada não faz nada", B._verificar() == [])

# verificação de dados ao abrir
arq = os.path.join(config.pasta_dados(), "cad_clientes.json")
D.salvar(cl, {"nome": "Mais um"})
with open(arq, "w", encoding="utf-8") as f:
    f.write("{quebrado")
avisos = B._problemas_dados()
ck("dado danificado consertado e avisado", avisos and "cad_clientes" in avisos[0]["texto"] and D.listar(cl), avisos)

print("FALHAS:", ", ".join(falhas) if falhas else "nenhuma")
