"""teste/lote: pasta de pedidos x pasta de notas (pares diferentes, um sem par)."""
import os, shutil
from openpyxl import Workbook
for p in ("teste/lote/pedidos", "teste/lote/notas"):
    shutil.rmtree(p, ignore_errors=True); os.makedirs(p)
shutil.copy("teste/pedidos/pedido.pdf", "teste/lote/pedidos/pedido_2318.pdf")
shutil.copy("teste/pedidos/nota.xml", "teste/lote/notas/NFe_123456.xml")
def plan(caminho, itens, titulo):
    wb = Workbook(); ws = wb.active; ws.append([titulo]); ws.append([])
    ws.append(["Código", "Produto", "Qtd", "Preço unitário", "Total"])
    for c, d, q, u in itens: ws.append([c, d, q, u, round(q * u, 2)])
    wb.save(caminho)
P2 = [("6001", "Cabo flexível 2,5mm 100m", 10, 189.0), ("6002", "Disjuntor 20A", 30, 14.5),
      ("6003", "Tomada 10A branca", 50, 7.9), ("6004", "Interruptor simples", 50, 6.4)]
plan("teste/lote/pedidos/pedido_2400.xlsx", P2, "Pedido 2400")
N2 = [list(x) for x in P2]; N2[1][3] = 15.5          # preço divergente
plan("teste/lote/notas/nota_88001.xlsx", N2, "Nota 88001")
P3 = [("7101", "Tinta acrílica 18L", 4, 289.0), ("7102", "Rolo de lã 23cm", 10, 22.0)]
plan("teste/lote/pedidos/pedido_2500.xlsx", P3, "Pedido 2500")        # sem nota
plan("teste/lote/notas/nota_99999.xlsx", [("8801", "Item avulso", 1, 10.0), ("8802", "Outro", 2, 5.0)], "Nota avulsa")
print("ok")
