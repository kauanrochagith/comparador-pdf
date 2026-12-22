"""teste/fiscal: NF-e com impostos (e erros plantados), CT-e, NFS-e ABRASF e Nacional, SPED e boletos."""
import os, sys, shutil, datetime as dt
sys.path.insert(0, ".")
import fiscal, pymupdf
P = "teste/fiscal"; shutil.rmtree(P, ignore_errors=True); os.makedirs(P + "/xmls")
NS = 'xmlns="http://www.portalfiscal.inf.br/nfe"'
def chave(cnpj, num, mod="55"):
    c43 = f"4126121{cnpj[1:] if len(cnpj)==15 else cnpj}"[:6] + cnpj + mod + "001" + f"{num:09d}" + "1" + "00000001"
    c43 = ("412612" + cnpj + mod + "001" + f"{num:09d}" + "1" + "00000001")
    return c43 + str(fiscal.dv_chave(c43))
def nfe(num, itens, erros=(), vnf_ajuste=0.0, chave_errada=False):
    dets, s = [], {"p": 0, "icms": 0, "ipi": 0, "pis": 0, "cof": 0}
    for i, (cod, desc, ncm, q, u, picms, pipi) in enumerate(itens, 1):
        v = round(q * u, 2); vicms = round(v * picms / 100, 2); vipi = round(v * pipi / 100, 2)
        vpis = round(v * 1.65 / 100, 2); vcof = round(v * 7.6 / 100, 2)
        if ("icms", i) in erros: vicms = round(vicms + 5, 2)
        s["p"] += v; s["icms"] += vicms; s["ipi"] += vipi; s["pis"] += vpis; s["cof"] += vcof
        dets.append(f'<det nItem="{i}"><prod><cProd>{cod}</cProd><xProd>{desc}</xProd><NCM>{ncm}</NCM><CFOP>5102</CFOP>'
                    f'<uCom>UN</uCom><qCom>{q}</qCom><vUnCom>{u}</vUnCom><vProd>{v:.2f}</vProd></prod><imposto>'
                    f'<ICMS><ICMS00><orig>0</orig><CST>00</CST><vBC>{v:.2f}</vBC><pICMS>{picms}</pICMS><vICMS>{vicms:.2f}</vICMS></ICMS00></ICMS>'
                    f'<IPI><cEnq>999</cEnq><IPITrib><CST>50</CST><vBC>{v:.2f}</vBC><pIPI>{pipi}</pIPI><vIPI>{vipi:.2f}</vIPI></IPITrib></IPI>'
                    f'<PIS><PISAliq><CST>01</CST><vBC>{v:.2f}</vBC><pPIS>1.65</pPIS><vPIS>{vpis:.2f}</vPIS></PISAliq></PIS>'
                    f'<COFINS><COFINSAliq><CST>01</CST><vBC>{v:.2f}</vBC><pCOFINS>7.6</pCOFINS><vCOFINS>{vcof:.2f}</vCOFINS></COFINSAliq></COFINS>'
                    f'</imposto></det>')
    vnf = round(s["p"] + s["ipi"] + vnf_ajuste, 2)
    k = chave("11222333000181", num)
    if chave_errada: k = k[:-1] + str((int(k[-1]) + 1) % 10)
    xml = (f'<?xml version="1.0" encoding="UTF-8"?><nfeProc {NS}><NFe {NS}><infNFe Id="NFe{k}" versao="4.00">'
           f'<ide><mod>55</mod><serie>1</serie><nNF>{num}</nNF><dhEmi>2026-12-05T10:00:00-03:00</dhEmi></ide>'
           f'<emit><CNPJ>11222333000181</CNPJ><xNome>Distribuidora Exemplo Ltda</xNome></emit>'
           f'<dest><CNPJ>11444777000161</CNPJ><xNome>Ferragens Exemplo Ltda</xNome></dest>{"".join(dets)}'
           f'<total><ICMSTot><vBC>{s["p"]:.2f}</vBC><vICMS>{s["icms"]:.2f}</vICMS><vST>0.00</vST><vProd>{s["p"]:.2f}</vProd>'
           f'<vFrete>0.00</vFrete><vSeg>0.00</vSeg><vDesc>0.00</vDesc><vIPI>{s["ipi"]:.2f}</vIPI><vPIS>{s["pis"]:.2f}</vPIS>'
           f'<vCOFINS>{s["cof"]:.2f}</vCOFINS><vOutro>0.00</vOutro><vNF>{vnf:.2f}</vNF></ICMSTot></total></infNFe></NFe></nfeProc>')
    open(f"{P}/xmls/nfe_{num}.xml", "w", encoding="utf-8").write(xml)
    return k, vnf, s
I1 = [("4512", "Parafuso M8", "73181500", 100, 0.85, 18, 5), ("7801", "Furadeira 650W", "84672100", 3, 389.9, 18, 10)]
I2 = [("4512", "Parafuso M8", "73181500", 50, 0.85, 12, 5), ("9020", "Fita isolante", "85462000", 40, 6.9, 18, 0)]
k1, v1, s1 = nfe(1001, I1)                                     # correta
k2, v2, s2 = nfe(1002, I2, erros=[("icms", 2)], vnf_ajuste=10)  # ICMS errado + vNF errado (+ NCM 7318 com 18% e 12%)
k3, v3, s3 = nfe(1003, I1, chave_errada=True)                   # chave com DV errado
open(f"{P}/tabela_ncm.csv", "w", encoding="utf-8").write("NCM;ICMS;IPI\n7318;18;5\n8467;18;10\n8546;18;0\n")
# CT-e transportando 1001 e 1002 (componentes somam 1 real a menos)
open(f"{P}/xmls/cte_500.xml", "w", encoding="utf-8").write(
    f'<?xml version="1.0" encoding="UTF-8"?><cteProc xmlns="http://www.portalfiscal.inf.br/cte"><CTe><infCte Id="CTe{chave("33444555000172", 500, "57")}">'
    '<ide><nCT>500</nCT><dhEmi>2026-12-06T08:00:00-03:00</dhEmi></ide><emit><CNPJ>33444555000172</CNPJ><xNome>Transportes Exemplo Ltda</xNome></emit>'
    '<rem><xNome>Distribuidora Exemplo Ltda</xNome></rem><dest><xNome>Ferragens Exemplo Ltda</xNome></dest>'
    '<vPrest><vTPrest>250.00</vTPrest><vRec>250.00</vRec><Comp><xNome>FRETE PESO</xNome><vComp>200.00</vComp></Comp>'
    '<Comp><xNome>PEDAGIO</xNome><vComp>49.00</vComp></Comp></vPrest>'
    '<imp><ICMS><ICMS00><CST>00</CST><vBC>250.00</vBC><pICMS>12.00</pICMS><vICMS>30.00</vICMS></ICMS00></ICMS></imp>'
    f'<infCTeNorm><infCarga><vCarga>{v1 + v2:.2f}</vCarga></infCarga><infDoc><infNFe><chave>{k1}</chave></infNFe><infNFe><chave>{k2}</chave></infNFe></infDoc></infCTeNorm>'
    '</infCte></CTe></cteProc>')
# NFS-e ABRASF (líquido errado) e Nacional (correta)
open(f"{P}/xmls/nfse_abrasf_77.xml", "w", encoding="utf-8").write(
    '<?xml version="1.0" encoding="UTF-8"?><CompNfse xmlns="http://www.abrasf.org.br/nfse.xsd"><Nfse><InfNfse><Numero>77</Numero>'
    '<DataEmissao>2026-12-07T09:00:00</DataEmissao><Servico><Valores><ValorServicos>1000.00</ValorServicos><ValorDeducoes>0</ValorDeducoes>'
    '<ValorPis>6.50</ValorPis><ValorCofins>30.00</ValorCofins><ValorInss>0</ValorInss><ValorIr>15.00</ValorIr><ValorCsll>10.00</ValorCsll>'
    '<IssRetido>2</IssRetido><ValorIss>50.00</ValorIss><BaseCalculo>1000.00</BaseCalculo><Aliquota>0.05</Aliquota>'
    '<ValorLiquidoNfse>950.00</ValorLiquidoNfse></Valores><Discriminacao>Manutenção de máquinas</Discriminacao></Servico>'
    '<PrestadorServico><IdentificacaoPrestador><Cnpj>11444777000161</Cnpj></IdentificacaoPrestador><RazaoSocial>Manutenção Exemplo Ltda</RazaoSocial></PrestadorServico>'
    '<TomadorServico><RazaoSocial>Ferragens Exemplo Ltda</RazaoSocial></TomadorServico></InfNfse></Nfse></CompNfse>')
open(f"{P}/xmls/nfse_nacional_12.xml", "w", encoding="utf-8").write(
    '<?xml version="1.0" encoding="UTF-8"?><NFSe xmlns="http://www.sped.fazenda.gov.br/nfse"><infNFSe Id="NFS1"><nNFSe>12</nNFSe>'
    '<dhProc>2026-12-08T10:00:00-03:00</dhProc><emit><CNPJ>11444777000161</CNPJ><xNome>Consultoria Exemplo Ltda</xNome></emit>'
    '<valores><vBC>2000.00</vBC><pAliqAplic>2.00</pAliqAplic><vISSQN>40.00</vISSQN><vLiq>2000.00</vLiq></valores>'
    '<DPS><infDPS><toma><xNome>Ferragens Exemplo Ltda</xNome></toma><serv><cServ><xDescServ>Consultoria</xDescServ></cServ></serv>'
    '<valores><vServPrest><vServ>2000.00</vServ></vServPrest></valores></infDPS></DPS></infNFSe></NFSe>')
# SPED: escritura 1001 (ok), 1002 com VL_DOC diferente, uma 1004 sem XML; 1003 não escriturada
def c100(num, k, vdoc, vicms, vipi):
    f = ["", "C100", "0", "1", "F1", "55", "00", "001", str(num), k, "05122026", "06122026", f"{vdoc:.2f}".replace(".", ","),
         "1", "0", "0", f"{vdoc:.2f}".replace(".", ","), "0", "0", "0", "0", "0", f"{vicms:.2f}".replace(".", ","), "0", "0",
         f"{vipi:.2f}".replace(".", ","), "0", "0", "0", "0", ""]
    return "|".join(f)
k4 = chave("11222333000181", 1004)
sped = ["|0000|017|0|01122026|31122026|FERRAGENS EXEMPLO LTDA|11444777000161||PR|||||A|1|",
        c100(1001, k1, v1, s1["icms"], s1["ipi"]), c100(1002, k2, v2 - 10, s2["icms"], s2["ipi"]),
        c100(1004, k4, 500, 90, 0), "|9999|5|"]
open(f"{P}/efd_122026.txt", "w", encoding="latin-1").write("\r\n".join(sped) + "\r\n")
# boletos em PDF (um certo, um com valor escrito diferente da linha)
def linha(valor, venc):
    fator = 1000 + (venc - fiscal.NOVA_BASE).days
    sem = "341" + "9" + f"{fator:04d}" + f"{int(round(valor * 100)):010d}" + "1090000001234567890123456"
    barras = sem[:4] + str(fiscal._mod11_barras(sem)) + sem[4:]
    c1, c2, c3 = barras[0:4] + barras[19:24], barras[24:34], barras[34:44]
    l = c1 + str(fiscal._mod10(c1)) + c2 + str(fiscal._mod10(c2)) + c3 + str(fiscal._mod10(c3)) + barras[4] + barras[5:19]
    return f"{l[:5]}.{l[5:10]} {l[10:15]}.{l[15:21]} {l[21:26]}.{l[26:32]} {l[32]} {l[33:]}"
for nome, val, val_escrito in (("boleto_1001", v1, v1), ("boleto_1002", v2, v2 + 100)):
    d = pymupdf.open(); p = d.new_page()
    br = lambda v: f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    for y, t in ((60, "Banco Itaú S.A.   341-7"), (90, linha(val, dt.date(2027, 1, 15))), (130, "Beneficiário: Distribuidora Exemplo Ltda"),
                 (150, "Vencimento: 15/01/2027"), (170, f"Valor do documento: R$ {br(val_escrito)}")):
        p.insert_text((40, y), t, fontsize=11)
    d.save(f"{P}/{nome}.pdf")
print("ok", v1, v2)
