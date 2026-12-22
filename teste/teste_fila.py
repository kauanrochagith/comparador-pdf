"""Testa a fila de processamento: rodar, erro, cancelar, tentar de novo, pausar e recuperar após queda."""
import os
import shutil
import sys
import time

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_fila")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/saida_fila")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import openpyxl  # noqa: E402

import fila  # noqa: E402

falhas = []


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, "" if ok else extra)
    if not ok:
        falhas.append(nome)


xa, xb = os.path.join(OUT, "a.xlsx"), os.path.join(OUT, "b.xlsx")
for c, preco in ((xa, 1.5), (xb, 1.9)):
    wb = openpyxl.Workbook()
    wb.active.append(["Código", "Produto", "Preço"])
    wb.active.append(["A1", "Parafuso", preco])
    wb.save(c)
fila.definir_pasta(os.path.join(OUT, "resultados"))
dados = {"arquivo_a": xa, "arquivo_b": xb, "chave": "", "tolerancia": 0, "maiusculas": True}
fila.pausar()
a = fila.adicionar("tabelas_celulas", dados)
b = fila.adicionar("tabelas_celulas", dict(dados, arquivo_a=os.path.join(OUT, "nao_existe.xlsx")))
c = fila.adicionar("tabelas_celulas", dados)
ck("pausada não roda", not fila.ocupada() and all(x["estado"] == "Na fila" for x in fila.listar()))
fila.cancelar(c["id"])
ck("cancelar antes de começar", next(x for x in fila.listar() if x["id"] == c["id"])["estado"] == "Cancelada")
fila.continuar()
t0 = time.time()
while (fila.ocupada() or any(x["estado"] in ("Na fila", "Rodando") for x in fila.listar())) and time.time() - t0 < 60:
    time.sleep(0.2)
est = {x["id"]: x for x in fila.listar()}
ck("primeira concluída com resultado", est[a["id"]]["estado"] == "Com problemas" and os.path.isfile(est[a["id"]]["saida"]), est[a["id"]])
ck("segunda com erro explicado", est[b["id"]]["estado"] == "Erro" and "nao_existe" in est[b["id"]]["resultado"], est[b["id"]])
import notificacoes  # noqa: E402

ck("sino avisou", any("Fila:" in n.get("titulo", "") for n in notificacoes.listar()), [n.get("titulo") for n in notificacoes.listar()][:5])
# tentar de novo depois de corrigir o arquivo
shutil.copy(xa, os.path.join(OUT, "nao_existe.xlsx"))
fila.tentar_de_novo(b["id"])
t0 = time.time()
while fila.ocupada() and time.time() - t0 < 60:
    time.sleep(0.2)
ck("tentar de novo funcionou", next(x for x in fila.listar() if x["id"] == b["id"])["estado"] in ("Concluída", "Com problemas"))
# queda de energia: ficou «Rodando»
fila.pausar()
d = fila.adicionar("tabelas_celulas", dados)
fila._mudar(d["id"], estado="Rodando")
ck("recupera interrompida", fila.recuperar_interrompidas() == 1 and next(x for x in fila.listar() if x["id"] == d["id"])["estado"] == "Na fila")
# cancelar durante a execução descarta
fila._estado["cancelar"].add(d["id"])
r = fila.rodar_uma()
ck("cancelada durante a execução descarta", r["estado"] == "Cancelada" and not r["saida"], r)
fila.limpar_concluidas()
ck("limpar terminadas", fila.listar() == [], fila.listar())
fila.continuar()
print("FALHAS:", ", ".join(falhas) if falhas else "nenhuma")
