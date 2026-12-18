"""Gera entradas de teste em Word (.docx) e Excel para as 3 abas."""
import os
import docx
from openpyxl import Workbook

AQUI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "word")
os.makedirs(AQUI, exist_ok=True)


def p(caminho):
    return os.path.join(AQUI, caminho)


# --- aba Documentos (texto) ---
for nome, linhas in (("texto_a.docx", ["Relatório de contas", "1 + 1 = 2", "2 + 2 = 4",
                                       "Este parágrafo só existe no original."]),
                     ("texto_b.docx", ["Relatório de contas", "1 + 1 = 3", "2 + 2 = 5"])):
    d = docx.Document()
    d.add_heading(linhas[0], 1)
    for l in linhas[1:]:
        d.add_paragraph(l)
    d.save(p(nome))

wb = Workbook(); ws = wb.active
for r in (["Conta", "Resultado"], ["1 + 1", "= 3"], ["2 + 2", "= 5"]):
    ws.append(r)
wb.save(p("texto_b.xlsx"))

# --- aba Pedidos: nota em Word com erros (7801 preço, 9021 qtd, falta 3306, sobra 5555) ---
itens = [("4512", "Parafuso sextavado M8 x 40", "Tramontina", 100, 0.85),
         ("4513", "Porca sextavada M8", "Tramontina", 100, 0.32),
         ("7801", "Furadeira de impacto 650W", "Bosch", 3, 399.90),
         ("7802", "Jogo de brocas aço rápido 13 pçs", "Bosch", 5, 74.50),
         ("9020", "Fita isolante 19mm x 20m", "3M", 40, 6.90),
         ("9021", "Luva de proteção nitrílica", "Volk", 20, 12.40),
         ("3305", "Chave de fenda 1/4 x 6", "Gedore", 12, 18.75),
         ("5555", "Item extra não pedido", "Genérica", 1, 10.00)]


def br(v):
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


d = docx.Document()
d.add_heading("Nota Fiscal nº 4471", 1)
d.add_paragraph("Cliente: Ferragens Exemplo Ltda")
t = d.add_table(rows=1, cols=6)
t.style = "Table Grid"
for c, h in zip(t.rows[0].cells, ("Cód.", "Descrição", "Marca", "Qtd", "Vl Unit", "Vl Total")):
    c.text = h
soma = 0.0
for cod, desc, marca, q, u in itens:
    tot = round(q * u, 2); soma += tot
    for c, v in zip(t.add_row().cells, (cod, desc, marca, str(q), br(u), br(tot))):
        c.text = v
d.add_paragraph(f"Total da nota: R$ {br(soma)}")
d.save(p("nota.docx"))

# --- aba Alocação: modelo em seções e dados em tabela ---
d = docx.Document()
d.add_heading("Distribuição por setor", 0)
for top, nomes in (("SETOR DE ALIMENTOS", ["Ana Paula Souza", "Bruno Lima", "Elisa Martins"]),
                   ("VIGILÂNCIA SANITÁRIA", ["Ana Paula Souza", "Carla Mendes", "Elisa Martins"]),
                   ("ADMINISTRATIVO", ["Ana Paula Souza", "Carla Mendes", "Diego Rocha"]),
                   ("LOGÍSTICA", ["Ana Paula Souza", "Bruno Lima", "Fábio Nunes"])):
    d.add_heading(top, 1)
    for n in nomes:
        d.add_paragraph(n, style="List Bullet")
d.save(p("modelo_secoes.docx"))

d = docx.Document()
d.add_heading("Cadastro de servidores", 1)
t = d.add_table(rows=1, cols=5); t.style = "Table Grid"
for c, h in zip(t.rows[0].cells, ("Nome", "Matrícula", "Cargo", "Setor", "Telefone")):
    c.text = h
for linha in (("Ana Paula Souza", "1001", "Coordenadora", "Alimentos, Vigilância Sanitária", "(45) 99999-0001"),
              ("Bruno Lima", "1002", "Auxiliar", "Logística", "(45) 99999-0002"),
              ("CARLA MENDES", "1003", "Fiscal", "Vigilância Sanitária", "(45) 99999-0003"),
              ("Diego Rocha", "1004", "Assistente", "Administrativo", "(45) 99999-0004"),
              ("Elisa Martins", "1005", "Nutricionista", "Alimentos, Vigilância Sanitária", "(45) 99999-0005"),
              ("Gustavo Pereira", "1006", "Motorista", "Logística", "(45) 99999-0006")):
    for c, v in zip(t.add_row().cells, linha):
        c.text = v
d.save(p("dados_tabela.docx"))
print("ok", AQUI)
