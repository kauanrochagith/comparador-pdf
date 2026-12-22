"""Testa cadastros, regras, aprovações, relatório mensal, agendamentos (Windows de verdade), acesso e atualização."""
import datetime as dt
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading

sys.path.insert(0, os.getcwd())
os.environ["APPDATA"] = os.path.abspath("teste/appdata_gestao")
shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
OUT = os.path.abspath("teste/gestao")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

import acesso  # noqa: E402
import agendamentos as G  # noqa: E402
import aprovacoes as A  # noqa: E402
import atualizacao as U  # noqa: E402
import cadastros as D  # noqa: E402
import config  # noqa: E402
import ferramenta_simples as F  # noqa: E402
import notificacoes as N  # noqa: E402
import regras as R  # noqa: E402
import relatorio_mensal as RM  # noqa: E402
import vencimentos as V  # noqa: E402

falhas = []
hoje = dt.date.today()


def ck(nome, ok, extra=""):
    print("OK   " if ok else "FALHA", nome, extra if not ok else "")
    if not ok:
        falhas.append(nome)


def erro(f, *a, **k):
    try:
        f(*a, **k)
    except ValueError as e:
        return str(e)
    return ""


# ---- cadastros
cl, fo, pa, pr = (D.CADASTROS[k] for k in ("clientes", "fornecedores", "patrimonio", "protocolo"))
x = D.salvar(cl, {"nome": "Padaria Sol", "valor": "1.500,00", "retorno": (hoje + dt.timedelta(days=1)).strftime("%d/%m/%Y")})
D.salvar(cl, {"nome": "Mercado Lua", "retorno": hoje.isoformat(), "situacao": "vendido"})
ck("padrões e conversão", x["situacao"] == "Novo contato" and x["valor"] == 1500.0)
D.salvar(cl, dict(x, retorno=hoje.strftime("%d/%m/%Y")))
ck("editar não duplica", len(D.listar(cl)) == 2)
av = D._verificar()
ck("aviso só do que está em andamento", [a["texto"] for a in av] == ["Padaria Sol"] and "hoje" in av[0]["titulo"], av)
D.mover(cl, x["id"], "Negociando")
ck("mover de etapa", D.filtrar(cl, situacao="Negociando")[0]["nome"] == "Padaria Sol")
ck("busca sem acento", D.filtrar(cl, "PADÁRIA") and not D.filtrar(cl, "xyz"))
ck("recusa CPF/e-mail/data errados", "CPF" in erro(D.salvar, fo, {"nome": "X", "doc": "123"}) and "incompleto" in erro(
    D.salvar, fo, {"nome": "X", "email": "a@"}) and "data" in erro(D.salvar, cl, {"nome": "X", "retorno": "32/01/2026"}))
ck("protocolo numera sozinho", [D.salvar(pr, {"nome": "a"})["numero"], D.salvar(pr, {"nome": "b"})["numero"]] == ["00001", "00002"])
b = D.salvar(pa, {"nome": "Notebook", "valor": "5000", "compra": (hoje - dt.timedelta(days=731)).isoformat(), "vida": "5"})
ck("valor hoje do patrimônio", abs(D.valor_hoje(b) - 3000) < 5, D.valor_hoje(b))
from openpyxl import Workbook  # noqa: E402
wb = Workbook()
for l in (["Razão Social", "CNPJ", "Telefone", "Avaliação"], ["Alfa Ltda", 11222333000181, 45999990000, 5], ["Ruim", "123", "", ""],
          ["Alfa Ltda", "11.222.333/0001-81", "", 4]):
    wb.active.append(l)
wb.save(f"{OUT}/f.xlsx")
n, rep, avisos = D.importar(fo, f"{OUT}/f.xlsx")
f0 = D.listar(fo)[0]
ck("importar planilha", (n, rep, len(avisos)) == (1, 1, 1) and f0["doc"] == "11.222.333/0001-81" and f0["fone"] == "45999990000" and f0["nota"] == 5,
   (n, rep, avisos, f0))
for c in D.CADASTROS.values():
    D.exportar(c, f"{OUT}/{c.chave}.xlsx", D.listar(c))
D.exportar(cl, f"{OUT}/cl.pdf", D.listar(cl))

# ---- regras
for e in R.EXEMPLOS:
    R.salvar(e)
ck("frase", R.frase(R.listar()[0]) == "Se «Frete» for maior que 5% de «Total do documento» → aviso", R.frase(R.listar()[0]))


def nfe(nome, frete, info):
    p = f"{OUT}/{nome}.xml"
    open(p, "w", encoding="utf-8").write(
        f"<nfeProc><NFe><infNFe Id='NFe'><ide><nNF>1</nNF><natOp>Venda</natOp><dhEmi>{hoje}T10:00:00</dhEmi></ide><emit><CNPJ>11222333000181</CNPJ>"
        "<xNome>Alfa</xNome><enderEmit><UF>SP</UF></enderEmit></emit><det nItem='1'><prod><cProd>1</cProd><xProd>P</xProd><NCM>1</NCM><CFOP>6102"
        f"</CFOP><qCom>1</qCom><vUnCom>1000</vUnCom><vProd>1000.00</vProd></prod></det><total><ICMSTot><vProd>1000.00</vProd><vFrete>{frete}</vFrete>"
        f"<vNF>{1000 + frete}.00</vNF></ICMSTot></total><cobr><dup><nDup>1</nDup><dVenc>{hoje + dt.timedelta(days=28)}</dVenc><vDup>1</vDup></dup>"
        f"</cobr><infAdic><infCpl>{info}</infCpl></infAdic></infNFe></NFe></nfeProc>")
    return p


n1, n2 = nfe("caro", 200, ""), nfe("bom", 10, "Ref. ao PEDIDO 33")
r = R.aplicar({"arquivos": [n1, n2, "teste/pedidos/nota.pdf"]})
L = {}
for l in r.abas[0].linhas:
    L.setdefault(l[0], []).append(l[3].split(":")[0])
ck("regras pegam o certo", L["caro.xml"] == ["Frete alto", "Sem número do pedido na nota"] and L["bom.xml"] == ["Passou em todas as regras"], L)
ck("sem informação não vira certo", any(l[0] == "nota.pdf" and l[1] == "Frete alto" for l in r.abas[1].linhas), r.abas[1].linhas)
rr = R.listar()[0]
R.salvar(dict(rr, ligada=False))
r = R.aplicar({"arquivos": [n1]})
ck("regra desligada", "Frete alto" not in str(r.abas[0].linhas))
ck("texto: UF", R.avaliar(R.conferir_regra({"nome": "x", "campo": "uf", "op": "é diferente de", "valor": "PR"}), R.dados_de(n1))[0] is True)
ck("regra incompleta é recusada", "nome" in erro(R.salvar, {"nome": "", "campo": "total", "op": "maior que", "valor": "1"}))


# ---- aprovações (duas pessoas na mesma pasta)
def sou(n):
    config.gravar(nome_aprovacao=n)


sou("Ana")
p = A.enviar("teste/a.pdf", ["Beto", "Caio"], "Contrato X", "olhar cláusula 3", True, "", 100.0)
ck("ninguém fora da vez", "vez" in erro(A.decidir, p["id"], True))
sou("caio")
ck("segundo espera o primeiro", "Beto" in erro(A.decidir, p["id"], True) and not A._verificar())
sou("Beto")
ck("aviso para quem é a vez", A._verificar()[0]["titulo"].startswith("Documento esperando"))
A.decidir(p["id"], True, "ok")
sou("Caio")
ck("recusar exige motivo", "motivo" in erro(A.decidir, p["id"], False))
A.decidir(p["id"], True)
ck("aprovado no fim", A.estado(A.ler(p["id"])) == "Aprovado")
sou("Ana")
ck("quem enviou é avisado", A._verificar()[0]["titulo"] == "Seu pedido foi aprovado")
A.comprovante(A.ler(p["id"]), f"{OUT}/comp.pdf")
import pymupdf  # noqa: E402
with pymupdf.open(f"{OUT}/comp.pdf") as d:
    t = d[-1].get_text()
    ck("comprovante", d.page_count == 1 + pymupdf.open("teste/a.pdf").page_count and "APROVADO" in t and "Beto" in t)
p2 = A.enviar("teste/b.pdf", ["Beto"], "Outro")
with open(A.documento(p2), "ab") as f:
    f.write(b"x")
sou("Beto")
ck("documento alterado é bloqueado", "ALTERADO" in erro(A.decidir, p2["id"], True))
ck("só quem enviou cancela", "Só quem" in erro(A.cancelar, p2["id"]))
sou("Ana")
A.cancelar(p2["id"])
ck("cancelado", A.estado(A.ler(p2["id"])) == "Cancelado")
ck("aprovar o próprio pedido sozinho", "próprio" in erro(A.enviar, "teste/a.pdf", ["ana"], ""))

# ---- relatório mensal
mes = RM._mes_passado()
import setor_financeiro as SF  # noqa: E402
ini, fim = SF.mes_de(mes)
c = V.salvar({"descricao": "Luz", "valor": 300, "data": ini, "tipo": "pagar", "centro": "Adm"})
V.pagar(c["id"], fim)
r = RM.montar(mes)
ck("relatório: contas do mês", "Contas pagas: R$ 300,00" in r.resumo, r.resumo)
RM.executar({"mes": mes, "pasta": f"{OUT}/rel", "email": "", "auto": True})
ck("ligar não gera de novo o mês atual", RM._verificar() == [])
pf = RM.preferencias()
pf["feito"] = ""
config.gravar(relatorio_mensal=pf)
av = RM._verificar()
ck("sai sozinho e só uma vez", len(av) == 1 and os.path.isfile(f"{OUT}/rel/relatorio_{ini:%Y-%m}.pdf") and RM._verificar() == [], av)

# ---- linha de comando
env = dict(os.environ, PYTHONIOENCODING="utf-8")
shutil.copy(n1, f"{OUT}/rel/copia.xml")


def cli(*a):
    return subprocess.run([sys.executable, "-W", "ignore", "app.py", *a], capture_output=True, text=True, encoding="utf-8", env=env)


r = cli("--funcao", "duplicadas", f"arquivos={n1}|{OUT}/rel", "guardar=nao", "historico=não", "--saida", f"{OUT}/cli.xlsx")
ck("linha de comando com pasta", r.returncode == 1 and "1 possível" in r.stdout and os.path.isfile(f"{OUT}/cli.xlsx"), r.stdout + r.stderr)
r = cli("--funcao", "duplicadas", "xis=1")
ck("campo errado é explicado", r.returncode == 1 and "xis" in r.stderr, r.stderr)
ck("ajuda na linha de comando", "obrigatório" in cli("--funcao", "cotacoes", "--ajuda").stdout)

# ---- agendador do Windows de verdade (tarefa criada e apagada pelo próprio teste)
dados = {"arquivos": f"{OUT}/rel", "dias": 10, "historico": False, "guardar": False}
a = G.criar("duplicadas", dados, OUT, "Toda semana", "03:15", "terça", nome="Teste automático")
q = G._schtasks("/Query", "/TN", f"{G.PASTA_WIN}\\{a['id']}", "/XML").stdout
ck("tarefa existe no Windows", "<Tuesday" in q and "T03:15:00" in q and a["id"] in q, q[:300])
G.executar(a["id"])
ck("resultado guardado e avisado", "documento" in G.listar()[0]["resultado"] and any("Teste automático" in n["titulo"] for n in N.listar()), G.listar())
G.remover(a["id"])
ck("tarefa apagada do Windows", G._schtasks("/Query", "/TN", f"{G.PASTA_WIN}\\{a['id']}").returncode != 0 and not G.listar())
G._schtasks("/Delete", "/F", "/TN", G.PASTA_WIN)
ck("hora inválida e senha", "08:00" in erro(G.criar, "duplicadas", dados, OUT, "Todo dia", "25:99") and "senha" in erro(
    G.criar, "assinar_lote", {"senha": "1"}, OUT, "Todo dia", "08:00"))

# ---- acesso
ck("desligado libera tudo", acesso.permitido("editar"))
ck("senhas diferentes", "diferentes" in erro(acesso.ligar, "1234", "1235", {"comparar"}))
acesso.ligar("1234", "1234", {"comparar"})
ck("bloqueia o que não está na lista", acesso.permitido("comparar") and not acesso.permitido("editar") and acesso.permitido("area_trabalho"))
ck("senha não fica gravada em texto", "1234" not in json.dumps({k: v for k, v in config.ler()["acesso"].items() if k not in ("hash", "sal")}))
ck("senha errada e certa", not acesso.liberar("9999") and acesso.liberar("1234") and acesso.permitido("editar"))
ck("desligar pede senha", "incorreta" in erro(acesso.desligar, "0"))
acesso.desligar("1234")

# ---- atualização (servidor falso)
corpo = os.urandom(300_000)
rel = {"tag_name": "v9.1", "body": "Novidades", "html_url": "https://x", "assets": [
    {"name": "GoDocs.exe", "size": len(corpo), "digest": "sha256:" + hashlib.sha256(corpo).hexdigest(), "browser_download_url": ""}]}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        b = corpo if self.path == "/exe" else json.dumps(rel).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{s.server_port}"
rel["assets"][0]["browser_download_url"] = base + "/exe"
i = U.consultar(base + "/rel")
ck("acha versão nova", i["nova"] and i["versao"] == "9.1")
ck("2.0 não é mais nova que 2.0.0; 2.10 > 2.9", U.numeros("v2.0") == U.numeros("2.0.0") and U.numeros("2.10") > U.numeros("2.9"))
ck("endereço de fora é recusado", "oficial" in erro(U.baixar, i, OUT))
i["_teste"] = True
novo = U.baixar(i, OUT)
ck("baixa e confere", open(novo, "rb").read() == corpo)
ck("arquivo adulterado é descartado", "diferente" in erro(U.baixar, dict(i, sha256="0" * 64, versao="9.2"), OUT)
   and not os.path.exists(f"{OUT}/GoDocs-9.2.exe"))
open(f"{OUT}/app.exe", "wb").write(b"velho")
U.trocar(novo, f"{OUT}/app.exe")
ck("troca o programa", open(f"{OUT}/app.exe", "rb").read() == corpo and open(f"{OUT}/app.exe.antigo", "rb").read() == b"velho")
open(f"{OUT}/app2.exe", "wb").write(b"velho")
try:
    U.trocar(f"{OUT}/naoexiste.exe", f"{OUT}/app2.exe")
except OSError:
    pass
ck("desfaz se falhar", open(f"{OUT}/app2.exe", "rb").read() == b"velho")
s.shutdown()
print("FALHAS:", falhas or "nenhuma")
