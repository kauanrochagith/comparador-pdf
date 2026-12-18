import pymupdf, sys
A = ["Contrato de prestação de serviços entre as partes.",
     "O prazo de entrega é de 30 dias úteis.",
     "O valor total é de R$ 1.500,00 pago à vista.",
     "Esta cláusula será removida na nova versão.",
     "Foro da comarca de Cascavel."]
B = ["Contrato de prestação de serviços entre as partes.",
     "O prazo de entrega é de 45 dias úteis.",
     "O valor total é de R$ 1.500,00 pago à vista.",
     "Multa de 10% em caso de atraso.",
     "Foro da comarca de Cascavel."]
def gera(linhas, nome):
    d = pymupdf.open()
    for pg in range(2):
        p = d.new_page()
        y = 80
        for l in linhas:
            p.insert_text((60, y), f"{l} (pág {pg+1})", fontsize=12); y += 30
    d.save(nome)
gera(A, "teste/a.pdf"); gera(B, "teste/b.pdf")
