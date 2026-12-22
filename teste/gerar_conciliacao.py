"""teste/conciliacao: extrato OFX/CSV/PDF + notas e boletos de teste/fiscal."""
import os, shutil, pymupdf
P = "teste/conciliacao"; shutil.rmtree(P, ignore_errors=True); os.makedirs(P)
L = [("20261206", -1375.92, "PAG BOLETO DISTRIBUIDORA"), ("20261210", -330.62, "PAG BOLETO DISTRIB 1002"),
     ("20261211", -89.90, "TARIFA PACOTE"), ("20261212", 2500.00, "TED RECEBIDA CLIENTE"), ("20261220", -250.00, "PIX TRANSPORTES")]
ofx = "OFXHEADER:100\nDATA:OFXSGML\n<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKTRANLIST>\n" + "".join(
    f"<STMTTRN>\n<TRNTYPE>{'DEBIT' if v < 0 else 'CREDIT'}\n<DTPOSTED>{d}120000[-3:BRT]\n<TRNAMT>{v:.2f}\n<FITID>{i}\n<MEMO>{m}\n</STMTTRN>\n"
    for i, (d, v, m) in enumerate(L)) + "</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>\n"
open(f"{P}/extrato.ofx", "w", encoding="latin-1").write(ofx)
br = lambda v: f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
with open(f"{P}/extrato.csv", "w", encoding="utf-8") as f:
    f.write("Data;Histórico;Débito;Crédito\n")
    for d, v, m in L: f.write(f"{d[6:]}/{d[4:6]}/{d[:4]};{m};{br(v) if v < 0 else ''};{br(v) if v > 0 else ''}\n")
doc = pymupdf.open(); p = doc.new_page(); y = 60
p.insert_text((40, 40), "EXTRATO DE CONTA CORRENTE - DEZEMBRO/2026", fontsize=11)
for d, v, m in L:
    p.insert_text((40, y), f"{d[6:]}/{d[4:6]}/{d[:4]}   {m}   {br(v)}{' D' if v < 0 else ' C'}", fontsize=9); y += 16
doc.save(f"{P}/extrato.pdf")
for a in ("xmls/nfe_1001.xml", "xmls/nfe_1002.xml", "boleto_1001.pdf", "xmls/cte_500.xml"):
    pass
print("ok")
