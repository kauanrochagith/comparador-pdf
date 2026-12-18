import pymupdf, csv
from openpyxl import Workbook
P = [("4512","Parafuso sextavado M8 x 40","Tramontina","PS-840",100,0.85),
     ("4513","Porca sextavada M8","Tramontina","PC-08",100,0.32),
     ("7801","Furadeira de impacto 650W","Bosch","GSB 13 RE",3,389.90),
     ("7802","Jogo de brocas aço rápido 13 pçs","Bosch","BR-13",5,74.50),
     ("9020","Fita isolante 19mm x 20m","3M","Imperial",40,6.90),
     ("9021","Luva de proteção nitrílica","Volk","VK-NIT",24,12.40),
     ("3305","Chave de fenda 1/4 x 6","Gedore","CF-146",12,18.75),
     ("3306","Alicate universal 8 pol.","Gedore","AU-8",6,54.00)]
br = lambda v: f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
# 1) Pedido: tabela com bordas
d = pymupdf.open(); p = d.new_page(); p.insert_text((40,50),"PEDIDO DE COMPRA Nº 2318 - Cliente: Ferragens Exemplo Ltda", fontsize=12, fontname="hebo")
cols = [40,85,285,365,420,475,555]; hdr = ["Cód.","Descrição","Marca","Qtd","Vl. Unit.","Vl. Total"]
y = 80; h = 18
def linha(vals, y, bold=False):
    for i,v in enumerate(vals):
        p.draw_rect(pymupdf.Rect(cols[i], y, cols[i+1], y+h), color=(0,0,0), width=0.5)
        p.insert_text((cols[i]+3, y+12.5), str(v), fontsize=8, fontname="hebo" if bold else "helv")
linha(hdr, y, True); tot = 0
for c,dsc,m,mod,q,u in P:
    y += h; t = round(q*u,2); tot += t; linha([c,dsc,m,q,br(u),br(t)], y)
p.insert_text((380, y+40), f"Total do pedido: R$ {br(tot)}", fontsize=10, fontname="hebo")
d.save("teste/pedidos/pedido.pdf")
# 2) Nota fiscal: sem bordas, 2 páginas, outra ordem, divergências
NF = [list(x) for x in P]
NF[0][4] = 120            # 4512 quantidade 100 -> 120
NF[2][5] = 399.90         # 7801 preço 389,90 -> 399,90
del NF[5]                 # 9021 faltando
NF.append(("5555","Trena 5m emborrachada","Stanley","ST-5",4,29.90))  # item a mais
NF = NF[::-1]
d = pymupdf.open(); tot = 0; xs = [40,95,300,345,420,495]
hd = ["CÓDIGO","DESCRIÇÃO DO PRODUTO","UN","QUANT.","VALOR UNIT.","VALOR TOTAL"]
for pg, bloco in enumerate((NF[:5], NF[5:])):
    p = d.new_page(); p.insert_text((40,50), f"NOTA FISCAL ELETRÔNICA 000.123.456 - folha {pg+1}/2", fontsize=11, fontname="hebo")
    for x,t in zip(xs,hd):
        if x >= 345: x = x + 50 - pymupdf.get_text_length(t, fontsize=7, fontname="hebo")
        p.insert_text((x,90), t, fontsize=7, fontname="hebo")
    y = 108
    for c,dsc,m,mod,q,u in bloco:
        t = round(q*u,2)
        if c == "3305": t = 235.00          # erro de conta na nota (12 x 18,75 = 225,00)
        tot += t
        for x,v in zip(xs,[c,dsc,"UN",str(q),br(u),br(t)]):
            if x >= 345: x = x + 50 - pymupdf.get_text_length(v, fontsize=8)  # números alinhados à direita
            p.insert_text((x,y), v, fontsize=8)
        y += 14
    if pg == 1: p.insert_text((380, y+30), f"VALOR TOTAL DA NOTA  R$ {br(tot)}", fontsize=9, fontname="hebo")
d.save("teste/pedidos/nota.pdf")
# 3) Orçamento: linhas livres, sem cabeçalho
d = pymupdf.open(); p = d.new_page(); p.insert_text((40,50),"Orçamento 77 - válido por 10 dias", fontsize=12)
y = 90
for c,dsc,m,mod,q,u in P[:5]:
    p.insert_text((40,y), f"{c} - {dsc} {m}   {q} un x R$ {br(u)} = R$ {br(round(q*u,2))}", fontsize=9); y += 16
d.save("teste/pedidos/orcamento.pdf")
# 4) Planilha com título e fórmulas
wb = Workbook(); ws = wb.active; ws.title = "Pedido"
ws["A1"] = "Controle de pedidos - Dezembro"; ws.append([])
ws.append(["SKU","Produto","Marca","Modelo","Quantidade","Preço","Total"])
for i,(c,dsc,m,mod,q,u) in enumerate(P, start=4):
    ws.append([c if c != "4513" else int(c), dsc, m, mod, q if c != "9020" else 50, u, f"=E{i}*F{i}"])
wb.save("teste/pedidos/planilha.xlsx")
# 5) Tabela de preços CSV (; e vírgula decimal)
with open("teste/pedidos/tabela_precos.csv","w",newline="",encoding="utf-8") as f:
    w = csv.writer(f, delimiter=";"); w.writerow(["Código","Descrição","Preço unitário"])
    for c,dsc,m,mod,q,u in P: w.writerow([c, dsc, br(u if c != "9020" else 6.50)])
