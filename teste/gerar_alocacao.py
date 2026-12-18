import pymupdf
from openpyxl import Workbook
from openpyxl.styles import Font
T = ["Setor de Alimentos", "Vigilância Sanitária", "Administrativo", "Logística"]
MODELO = {"Setor de Alimentos": ["Ana Paula Souza", "Bruno Lima", "Elisa Martins"],
          "Vigilância Sanitária": ["Ana Paula Souza", "Carla Mendes", "Elisa Martins"],
          "Administrativo": ["Ana Paula Souza", "Carla Mendes", "Diego Rocha"],
          "Logística": ["Ana Paula Souza", "Bruno Lima", "Fábio Nunes"]}
INFO = [("Ana Paula Souza", "1001", "Coordenadora", "(45) 99999-0001", "Alimentos / Vigilância Sanitária"),
        ("Bruno Lima", "1002", "Auxiliar", "(45) 99999-0002", "Logística"),
        ("CARLA MENDES", "1003", "Fiscal", "(45) 99999-0003", "Vigilância Sanitária"),
        ("Diego Rocha", "1004", "Assistente", "(45) 99999-0004", "Administrativo"),
        ("Elisa Martins", "1005", "Nutricionista", "(45) 99999-0005", "Alimentos, Vigilância Sanitária"),
        ("Gustavo Pereira", "1006", "Motorista", "(45) 99999-0006", "Logística")]
# 1) Modelo em seções (título em negrito + lista de nomes)
d = pymupdf.open(); p = d.new_page(); p.insert_text((50,50), "Distribuição das equipes - MODELO", fontsize=15, fontname="hebo")
y = 85
for t, ps in MODELO.items():
    p.insert_text((50,y), t.upper(), fontsize=11, fontname="hebo"); y += 18
    for n in ps: p.insert_text((65,y), f"- {n}", fontsize=10); y += 15
    y += 12
d.save("teste/alocacao/modelo_secoes.pdf")
# 2) Modelo em matriz (X)
d = pymupdf.open(); p = d.new_page(); p.insert_text((40,50), "Matriz de alocação", fontsize=14, fontname="hebo")
xs = [40, 190, 300, 420, 510]
for x, h in zip(xs, ["Nome"] + T): p.insert_text((x,85), h, fontsize=9, fontname="hebo")
pess = ["Ana Paula Souza","Bruno Lima","Carla Mendes","Diego Rocha","Elisa Martins","Fábio Nunes"]
y = 103
for n in pess:
    p.insert_text((40,y), n, fontsize=9)
    for x, t in zip(xs[1:], T):
        if n in MODELO[t]: p.insert_text((x+15,y), "X", fontsize=9)
    y += 15
d.save("teste/alocacao/modelo_matriz.pdf")
# 3) Documento com informações: tabela com coluna Setor
d = pymupdf.open(); p = d.new_page(width=842, height=595); p.insert_text((40,45), "Relação de colaboradores", fontsize=14, fontname="hebo")
xs = [40, 190, 260, 360, 480]
for x, h in zip(xs, ["Nome", "Matrícula", "Cargo", "Telefone", "Setor"]): p.insert_text((x,80), h, fontsize=9, fontname="hebo")
y = 98
for linha in INFO:
    for x, v in zip(xs, linha): p.insert_text((x,y), v, fontsize=9)
    y += 15
p.insert_text((40, 560), "Página 1 de 1", fontsize=8)
d.save("teste/alocacao/dados_tabela.pdf")
# 4) Documento com informações em seções com tabela por setor (alocação incompleta)
atual = {}
for n, m, c, tel, s in INFO:
    for t in [x.strip() for x in s.replace(",", "/").split("/")]: atual.setdefault(t, []).append((n, m, c, tel))
d = pymupdf.open(); p = d.new_page(); y = 50
for t, ps in atual.items():
    p.insert_text((40,y), t, fontsize=12, fontname="hebo"); y += 20
    for x, h in zip([40,200,280,380], ["Nome","Matrícula","Cargo","Telefone"]): p.insert_text((x,y), h, fontsize=9, fontname="hebo")
    y += 15
    for row in ps:
        for x, v in zip([40,200,280,380], row): p.insert_text((x,y), v, fontsize=9)
        y += 14
    y += 18
d.save("teste/alocacao/dados_secoes.pdf")
# 5) Documento com informações em Excel matriz
wb = Workbook(); ws = wb.active; ws.title = "Colaboradores"
ws.append(["Nome", "Matrícula", "Cargo", "Telefone", "Alimentos", "Vigilância Sanitária", "Administrativo", "Logística"])
for n, m, c, tel, s in INFO:
    ws.append([n, m, c, tel] + ["X" if any(k.lower() in s.lower() for k in [t.replace("Setor de ", "")]) else "" for t in T])
wb.save("teste/alocacao/dados_matriz.xlsx")
