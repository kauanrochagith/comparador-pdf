"""Gera teste/pedidos/nota.xml: NF-e sintética com os mesmos itens/divergências da nota.pdf."""
P = [("4512","Parafuso sextavado M8 x 40",100,0.85),("4513","Porca sextavada M8",100,0.32),
     ("7801","Furadeira de impacto 650W",3,389.90),("7802","Jogo de brocas aço rápido 13 pçs",5,74.50),
     ("9020","Fita isolante 19mm x 20m",40,6.90),("9021","Luva de proteção nitrílica",24,12.40),
     ("3305","Chave de fenda 1/4 x 6",12,18.75),("3306","Alicate universal 8 pol.",6,54.00)]
NF = [list(x) for x in P]
NF[0][2] = 120; NF[2][3] = 399.90; del NF[5]
NF.append(["5555","Trena 5m emborrachada",4,29.90]); NF = NF[::-1]
dets, tot = [], 0
for i, (c, d, q, u) in enumerate(NF, 1):
    t = round(q*u, 2)
    if c == "3305": t = 235.00
    tot += t
    dets.append(f'''<det nItem="{i}"><prod><cProd>{c}</cProd><cEAN>SEM GTIN</cEAN><xProd>{d}</xProd><NCM>82055900</NCM>
<CFOP>5102</CFOP><uCom>UN</uCom><qCom>{q:.4f}</qCom><vUnCom>{u:.10f}</vUnCom><vProd>{t:.2f}</vProd></prod></det>''')
import sys; sys.path.insert(0, '.'); import fiscal
C43 = '4126121122233300018155001000123456100000001'; CHAVE = C43 + str(fiscal.dv_chave(C43))
xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00"><NFe xmlns="http://www.portalfiscal.inf.br/nfe">
<infNFe Id="NFe{CHAVE}" versao="4.00">
<ide><cUF>41</cUF><mod>55</mod><serie>1</serie><nNF>123456</nNF><dhEmi>2026-12-10T10:00:00-03:00</dhEmi></ide>
<emit><CNPJ>11222333000181</CNPJ><xNome>Distribuidora Exemplo Ltda</xNome></emit>
<dest><CNPJ>11444777000161</CNPJ><xNome>Ferragens Exemplo Ltda</xNome></dest>
{"".join(dets)}
<total><ICMSTot><vProd>{tot:.2f}</vProd><vNF>{tot:.2f}</vNF></ICMSTot></total>
</infNFe></NFe></nfeProc>'''
open("teste/pedidos/nota.xml", "w", encoding="utf-8").write(xml)
print("itens", len(NF), "total", round(tot, 2))
