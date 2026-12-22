"""Arquivos de teste das ferramentas de dados (teste/dados)."""
import pymupdf, shutil
d = pymupdf.open(); p = d.new_page()
linhas = ["CONTRATO DE PRESTAÇÃO DE SERVIÇOS Nº 2026/045", "Data: 05/11/2026",
          "Contratante: Ferragens Exemplo Ltda, CNPJ 11.444.777/0001-61",
          "Contratada: Distribuidora Exemplo Ltda, CNPJ 11.222.333/0001-82",
          "Novo CNPJ alfanumérico: 12.ABC.345/01DE-35",
          "Responsável: Maria Teste, CPF 529.982.247-25", "Testemunha: João Teste, CPF 123.456.789-00",
          "Cálculo das parcelas: 12 x 150 = 1800", "Desconto: 1800 - 200 = 1500", "Taxa: 3 + 4 = 7",
          "Telefone 45999998888 (não é CPF)"]
y = 60
for l in linhas:
    p.insert_text((50, y), l, fontsize=10); y += 20
d.save("teste/dados/contrato.pdf")
shutil.copy("teste/pedidos/nota.pdf", "teste/dados/nota.pdf")
shutil.copy("teste/pedidos/pedido.pdf", "teste/dados/pedido.pdf")
shutil.copy("teste/pedidos/nota.xml", "teste/dados/nota.xml")
shutil.copy("teste/ocr/nota_escaneada.pdf", "teste/dados/nota_escaneada.pdf")
print("ok")
# fornecedor com cabeçalhos fora do padrão
d = pymupdf.open(); p = d.new_page()
p.insert_text((40, 50), "ACME Ferramentas Industriais - CNPJ 11.222.333/0001-81 - Romaneio 778", fontsize=10, fontname="hebo")
xs = [40, 110, 330, 400, 480]; hd = ["Ref. Fab.", "Artigo", "Qde", "Pç Líq.", "Vlr Merc."]
for x, t in zip(xs, hd): p.insert_text((x, 90), t, fontsize=8, fontname="hebo")
it = [("4512", "Parafuso sextavado M8 x 40", 100, 0.85), ("4513", "Porca sextavada M8", 100, 0.32),
      ("7801", "Furadeira de impacto 650W", 3, 389.90)]
br = lambda v: f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
y = 108
for c, ds, q, u in it:
    for x, v in zip(xs, [c, ds, str(q), br(u), br(q * u)]): p.insert_text((x, y), v, fontsize=8)
    y += 14
d.save("teste/dados/fornecedor_acme.pdf")
