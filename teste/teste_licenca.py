"""Testa a licença (assinatura, teste de 30 dias, expiração) e a anonimização do relatório de problema."""
import datetime as dt
import json
import os
import shutil
import sys

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "ferramentas_dev"))
os.environ["APPDATA"] = os.path.abspath("teste/appdata_lic")
os.environ["LOCALAPPDATA"] = os.path.abspath("teste/appdata_lic/local")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/saida_lic")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import config  # noqa: E402
import experiencia as X  # noqa: E402
import gerar_licenca as G  # noqa: E402
import licenca as L  # noqa: E402

falhas = []
H = dt.date.today()


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, "" if ok else extra)
    if not ok:
        falhas.append(nome)


ck("desligada por padrão = uso livre", L.ATIVA is False and L.estado()["modo"] == "livre" and L.permitido("revisar"))
e = L.estado(ativa=True)
ck("teste começa com 30 dias", e["modo"] == "teste" and e["dias"] == 30, e)
config.gravar(teste_inicio=(H - dt.timedelta(days=31)).isoformat())
with open(L._marca_teste(), "w") as f:
    f.write((H - dt.timedelta(days=31)).isoformat())
ck("teste acabou", L.estado(ativa=True)["modo"] == "expirada" and not L.permitido("revisar", ativa=True)
   and L.permitido("leitor_pdf", ativa=True))
config.gravar(teste_inicio=H.isoformat())          # tentar recomeçar apagando só a configuração
ck("não recomeça o teste mudando só a configuração", L.estado(ativa=True)["modo"] == "expirada")
if os.path.isfile(G.PADRAO):
    lic = G.gerar("Cliente Exemplo LTDA", (H + dt.timedelta(days=365)).isoformat())
    arq = os.path.join(OUT, "cliente.lic")
    with open(arq, "w", encoding="utf-8") as f:
        json.dump(lic, f)
    L.ativar(arq)
    e = L.estado(ativa=True)
    ck("licença ativada", e["modo"] == "licenciada" and "Cliente Exemplo" in e["texto"], e)
    falsa = dict(lic, empresa="Outra Empresa")
    with open(os.path.join(OUT, "falsa.lic"), "w", encoding="utf-8") as f:
        json.dump(falsa, f)
    try:
        L.ativar(os.path.join(OUT, "falsa.lic"))
        ck("recusa licença alterada", False)
    except Exception as ex:  # noqa: BLE001
        ck("recusa licença alterada", "não é válida" in str(ex), ex)
    vencida = G.gerar("Velha LTDA", (H - dt.timedelta(days=1)).isoformat())
    ck("licença vencida reconhecida", L.assinatura_valida(vencida) and L.estado(ativa=True)["modo"] == "licenciada")
    config.gravar(licenca=vencida)
    ck("licença vencida bloqueia", L.estado(ativa=True)["modo"] == "expirada")
else:
    print("(sem chave privada neste computador: pulei a geração de licença)")

t = X.anonimizar(r'File "C:\Users\Fulano\Desktop\Notas\nota 123.pdf", CNPJ 12.345.678/0001-95, fulano@empresa.com.br, valor 1.234,56; '
                 r'File "C:\app\revisao.py", line 10')
ck("anonimiza caminho, CNPJ, e-mail e valor", "Fulano" not in t and "12.345" not in t and "@" not in t and "1.234,56" not in t
   and "<arquivo:revisao.py>" in t, t)
print("FALHAS:", ", ".join(falhas) if falhas else "nenhuma")
