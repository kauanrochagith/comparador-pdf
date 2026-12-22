"""Conferências fiscais (tudo offline):

- NF-e: impostos item a item (base × alíquota = valor de ICMS, IPI, PIS, COFINS), somatórios contra os
  totais, fórmula do valor da nota, chave de acesso (dígito e coerência) e alíquota por NCM (tabela
  própria opcional ou coerência dentro da nota).
- CT-e e NFS-e (ABRASF e Padrão Nacional): leitura, contas e exportação para Excel.
- SPED EFD ICMS/IPI: lista de documentos (C100) × pasta de XMLs: notas faltando, sobrando e valores.
- Boletos: linha digitável (dígitos verificadores), valor e vencimento, conferidos contra a nota.
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from nfe import _busca, _filho, _local, _num, _txt

TOL = 0.011


class ErroFiscal(ValueError):
    pass


def _br(v) -> str:
    if v is None:
        return "-"
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _raiz(caminho: str):
    try:
        return ET.parse(caminho).getroot()
    except ET.ParseError as e:
        raise ErroFiscal(f"XML inválido: {e}") from None
    except OSError as e:
        raise ErroFiscal(str(e)) from None


@dataclass
class Achado:
    onde: str
    descricao: str
    informado: str = ""
    correto: str = ""
    gravidade: str = "erro"        # erro | aviso | ok


# ============================================================================ chave de acesso (NF-e, CT-e, NFC-e)

def dv_chave(chave43: str) -> int:
    pesos = [2, 3, 4, 5, 6, 7, 8, 9]
    s = sum(int(d) * pesos[i % 8] for i, d in enumerate(reversed(chave43)))
    r = s % 11
    return 0 if r < 2 else 11 - r


def chave_valida(chave: str) -> bool:
    c = re.sub(r"\D", "", chave)
    return len(c) == 44 and dv_chave(c[:43]) == int(c[43])


def decompor_chave(chave: str) -> dict:
    c = re.sub(r"\D", "", chave)
    return {"uf": c[0:2], "aamm": c[2:6], "cnpj": c[6:20], "modelo": c[20:22], "serie": c[22:25],
            "numero": c[25:34], "tp_emis": c[34], "codigo": c[35:43], "dv": c[43]}


# ============================================================================ NF-e: impostos

GRUPOS = {"ICMS": ("vBC", "pICMS", "vICMS"), "IPI": ("vBC", "pIPI", "vIPI"), "PIS": ("vBC", "pPIS", "vPIS"),
          "COFINS": ("vBC", "pCOFINS", "vCOFINS")}


def _grupo_imposto(imposto, nome):
    """Primeiro subgrupo com base/alíquota (ex.: ICMS/ICMS00, IPI/IPITrib, PIS/PISAliq)."""
    g = _filho(imposto, nome)
    if g is None:
        return None
    for sub in g.iter():
        if _filho(sub, GRUPOS[nome][2]) is not None:
            return sub
    return None


def carregar_tabela_ncm(caminho: str) -> dict[str, dict]:
    """CSV/Excel com colunas NCM; ICMS; IPI (alíquotas em %). NCM pode ter 2 a 8 dígitos (prefixo)."""
    linhas = []
    if caminho.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        ws = load_workbook(caminho, data_only=True).active
        linhas = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(values_only=True)]
    else:
        with open(caminho, encoding="utf-8-sig", errors="replace") as f:
            amostra = f.read(2048)
            f.seek(0)
            linhas = list(csv.reader(f, delimiter=";" if amostra.count(";") >= amostra.count(",") else ","))
    tab = {}
    cab = [c.strip().lower() for c in linhas[0]] if linhas else []
    i_ncm = next((i for i, c in enumerate(cab) if "ncm" in c), 0)
    i_icms = next((i for i, c in enumerate(cab) if "icms" in c), None)
    i_ipi = next((i for i, c in enumerate(cab) if "ipi" in c), None)
    for l in linhas[1:]:
        ncm = re.sub(r"\D", "", l[i_ncm] if i_ncm < len(l) else "")
        if not ncm:
            continue

        def num(i):
            try:
                return float(str(l[i]).replace("%", "").replace(",", ".")) if i is not None and l[i] != "" else None
            except (ValueError, IndexError):
                return None
        tab[ncm] = {"ICMS": num(i_icms), "IPI": num(i_ipi)}
    return tab


def _aliq_tabela(tab: dict, ncm: str, imposto: str):
    for n in range(len(ncm), 1, -1):        # prefixo mais longo
        v = tab.get(ncm[:n])
        if v and v.get(imposto) is not None:
            return v[imposto]
    return None


def conferir_nfe(caminho: str, tabela_ncm: dict | None = None) -> tuple[list[Achado], dict]:
    raiz = _raiz(caminho)
    inf = _busca(raiz, "infNFe")
    if inf is None:
        raise ErroFiscal("Este XML não é uma NF-e.")
    ach: list[Achado] = []
    info = {"numero": _txt(_filho(inf, "ide"), "nNF"), "emitente": _txt(_filho(inf, "emit"), "xNome"),
            "itens": 0}
    # chave
    chave = (inf.get("Id") or "").removeprefix("NFe")
    if chave:
        if not chave_valida(chave):
            c = re.sub(r"\D", "", chave)
            ach.append(Achado("Chave de acesso", "Dígito verificador da chave não confere (nota adulterada ou "
                              "digitada errado)", chave, (c[:43] + str(dv_chave(c[:43]))) if len(c) == 44 else ""))
        else:
            k = decompor_chave(chave)
            ide, emit = _filho(inf, "ide"), _filho(inf, "emit")
            for rot, esperado, achado in (("CNPJ do emitente", _txt(emit, "CNPJ"), k["cnpj"]),
                                          ("Número", _txt(ide, "nNF").zfill(9), k["numero"]),
                                          ("Série", _txt(ide, "serie").zfill(3), k["serie"]),
                                          ("Modelo", _txt(ide, "mod"), k["modelo"])):
                if esperado and esperado != achado and not (rot == "CNPJ do emitente" and not esperado.strip("0")):
                    ach.append(Achado("Chave de acesso", f"{rot} na chave diferente do informado na nota",
                                      achado, esperado))
    soma = {"vProd": 0.0, "vICMS": 0.0, "vIPI": 0.0, "vPIS": 0.0, "vCOFINS": 0.0, "vST": 0.0}
    aliq_por_ncm: dict[tuple, set] = {}
    for det in (c for c in inf if _local(c.tag) == "det"):
        info["itens"] += 1
        p = _filho(det, "prod")
        nitem = det.get("nItem", "?")
        cod = _txt(p, "cProd")
        onde = f"Item {nitem} ({cod})"
        q, u, v = _num(p, "qCom"), _num(p, "vUnCom"), _num(p, "vProd")
        if q is not None and u is not None and v is not None and abs(round(q * u, 2) - v) > max(TOL, v * 1e-6):
            ach.append(Achado(onde, "Valor do produto ≠ quantidade × valor unitário", _br(v), _br(round(q * u, 2))))
        soma["vProd"] += v or 0
        imp = _filho(det, "imposto")
        ncm = _txt(p, "NCM")
        for nome, (cb, ca, cv) in GRUPOS.items():
            g = _grupo_imposto(imp, nome) if imp is not None else None
            if g is None:
                continue
            base, aliq, val = _num(g, cb), _num(g, ca), _num(g, cv)
            if val is not None:
                soma["v" + nome] += val
            if base is not None and aliq is not None and val is not None:
                certo = round(base * aliq / 100, 2)
                if abs(certo - val) > TOL:
                    ach.append(Achado(onde, f"{nome}: base × alíquota não bate", f"{_br(val)}",
                                      f"{_br(base)} × {aliq:g}% = {_br(certo)}"))
            if nome in ("ICMS", "IPI") and aliq is not None and ncm:
                aliq_por_ncm.setdefault((ncm, nome), set()).add(round(aliq, 2))
                if tabela_ncm:
                    esperado = _aliq_tabela(tabela_ncm, ncm, nome)
                    if esperado is not None and abs(esperado - aliq) > 0.001:
                        ach.append(Achado(onde, f"{nome}: alíquota diferente da tabela para o NCM {ncm}",
                                          f"{aliq:g}%", f"{esperado:g}%"))
            if nome == "ICMS":
                soma["vST"] += _num(g, "vICMSST") or 0
        if ncm and not re.fullmatch(r"\d{8}", ncm):
            ach.append(Achado(onde, "NCM inválido (deve ter 8 dígitos)", ncm, "", "aviso"))
    for (ncm, nome), aliqs in aliq_por_ncm.items():
        if len(aliqs) > 1:
            ach.append(Achado(f"NCM {ncm}", f"{nome}: o mesmo NCM aparece com alíquotas diferentes na nota",
                              ", ".join(f"{a:g}%" for a in sorted(aliqs)), "", "aviso"))
    tot = _filho(inf, "total", "ICMSTot")
    if tot is not None:
        for campo in ("vProd", "vICMS", "vIPI", "vPIS", "vCOFINS", "vST"):
            t = _num(tot, campo)
            if t is not None and abs(round(soma[campo], 2) - t) > TOL:
                ach.append(Achado("Totais", f"Soma dos itens ({campo}) diferente do total da nota", _br(t),
                                  _br(round(soma[campo], 2))))
        g = {c: _num(tot, c) or 0 for c in ("vProd", "vDesc", "vST", "vFCPST", "vFrete", "vSeg", "vOutro", "vII",
                                            "vIPI", "vIPIDevol", "vICMSDeson", "vNF")}
        vnf = round(g["vProd"] - g["vDesc"] + g["vST"] + g["vFCPST"] + g["vFrete"] + g["vSeg"] + g["vOutro"]
                    + g["vII"] + g["vIPI"] + g["vIPIDevol"], 2)
        if abs(vnf - g["vNF"]) > TOL and abs(vnf - g["vICMSDeson"] - g["vNF"]) > TOL:
            ach.append(Achado("Totais", "Valor da nota ≠ produtos − desconto + ST + frete + seguro + outras + IPI",
                              _br(g["vNF"]), _br(vnf)))
        info["vNF"] = g["vNF"]
    return ach, info


def relatorio_xlsx(blocos: list[tuple[str, list[Achado]]], destino: str, titulo: str = "Conferência fiscal") -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Achados"
    ws.append([titulo])
    ws.cell(1, 1).font = Font(bold=True, size=13)
    ws.append(["Arquivo", "Onde", "Problema", "Informado", "Correto / esperado", "Gravidade"])
    for c in ws[2]:
        c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
    cores = {"erro": "FAD4D4", "aviso": "FFF2A8", "ok": "D6F5DC"}
    for arq, achados in blocos:
        if not achados:
            ws.append([arq, "", "Nenhum problema encontrado", "", "", "ok"])
        for a in achados:
            ws.append([arq, a.onde, a.descricao, a.informado, a.correto, a.gravidade])
        for r in range(ws.max_row - max(len(achados), 1) + 1, ws.max_row + 1):
            ws.cell(r, 6).fill = PatternFill("solid", fgColor=cores.get(ws.cell(r, 6).value, "FFFFFF"))
    for col, w in zip("ABCDEF", (30, 22, 62, 22, 30, 10)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A3"
    wb.save(destino)


def _resumo(blocos) -> str:
    erros = sum(1 for _, a in blocos for x in a if x.gravidade == "erro")
    avisos = sum(1 for _, a in blocos for x in a if x.gravidade == "aviso")
    linhas = [f"• {arq}: {x.onde} — {x.descricao} (informado {x.informado}, correto {x.correto})"
              for arq, a in blocos for x in a if x.gravidade == "erro"][:8]
    return (f"{len(blocos)} documento(s): {erros} erro(s), {avisos} aviso(s)."
            + ("\n" + "\n".join(linhas) if linhas else "\nTodos os cálculos conferem."))


def conferir_impostos(arquivos: list[str], destino: str, tabela_ncm: str | None = None) -> str:
    tab = carregar_tabela_ncm(tabela_ncm) if tabela_ncm else None
    blocos = []
    for a in arquivos:
        try:
            ach, _ = conferir_nfe(a, tab)
        except ErroFiscal as e:
            ach = [Achado("Arquivo", str(e))]
        blocos.append((os.path.basename(a), ach))
    relatorio_xlsx(blocos, destino, "Conferência de impostos da NF-e")
    return _resumo(blocos)


# ============================================================================ CT-e

@dataclass
class CTe:
    numero: str = ""
    emissao: str = ""
    emitente: str = ""
    cnpj: str = ""
    remetente: str = ""
    destinatario: str = ""
    valor_prestacao: float | None = None
    valor_receber: float | None = None
    valor_carga: float | None = None
    componentes: list = field(default_factory=list)
    chaves_nfe: list = field(default_factory=list)
    icms: tuple = (None, None, None)


def ler_cte(caminho: str) -> CTe:
    raiz = _raiz(caminho)
    inf = _busca(raiz, "infCte")
    if inf is None:
        raise ErroFiscal("Este XML não é um CT-e.")
    c = CTe()
    ide = _filho(inf, "ide")
    c.numero, c.emissao = _txt(ide, "nCT"), _txt(ide, "dhEmi")[:10]
    c.emitente, c.cnpj = _txt(_filho(inf, "emit"), "xNome"), _txt(_filho(inf, "emit"), "CNPJ")
    c.remetente, c.destinatario = _txt(_filho(inf, "rem"), "xNome"), _txt(_filho(inf, "dest"), "xNome")
    vp = _filho(inf, "vPrest")
    c.valor_prestacao, c.valor_receber = _num(vp, "vTPrest"), _num(vp, "vRec")
    c.componentes = [(_txt(x, "xNome"), _num(x, "vComp")) for x in (vp if vp is not None else []) if _local(x.tag) == "Comp"]
    c.valor_carga = _num(_busca(inf, "infCarga"), "vCarga") if _busca(inf, "infCarga") is not None else None
    c.chaves_nfe = [(_txt(x, "chave")) for x in inf.iter() if _local(x.tag) == "infNFe" and _txt(x, "chave")]
    g = _busca(inf, "imp")
    if g is not None:
        sub = next((s for s in g.iter() if _filho(s, "vICMS") is not None), None)
        if sub is not None:
            c.icms = (_num(sub, "vBC"), _num(sub, "pICMS"), _num(sub, "vICMS"))
    return c


def conferir_cte(caminho: str, pasta_nfe: str | None = None) -> list[Achado]:
    c = ler_cte(caminho)
    ach = []
    soma = round(sum(v or 0 for _, v in c.componentes), 2)
    if c.componentes and c.valor_prestacao is not None and abs(soma - c.valor_prestacao) > TOL:
        ach.append(Achado("Valor da prestação", "Soma dos componentes do frete ≠ valor total da prestação",
                          _br(c.valor_prestacao), _br(soma)))
    b, p, v = c.icms
    if None not in (b, p, v) and abs(round(b * p / 100, 2) - v) > TOL:
        ach.append(Achado("ICMS do frete", "Base × alíquota não bate", _br(v), f"{_br(b)} × {p:g}% = {_br(b * p / 100)}"))
    for k in c.chaves_nfe:
        if not chave_valida(k):
            ach.append(Achado("NF-e transportada", "Chave de acesso inválida", k))
    if pasta_nfe and c.chaves_nfe:
        import nfe
        notas = {}
        for n in os.listdir(pasta_nfe):
            if n.lower().endswith(".xml"):
                try:
                    x = nfe.ler(os.path.join(pasta_nfe, n))
                    notas[x.chave] = x
                except Exception:  # noqa: BLE001
                    pass
        faltam = [k for k in c.chaves_nfe if k not in notas]
        for k in faltam:
            ach.append(Achado("NF-e transportada", "Nota citada no CT-e não está na pasta de XMLs", k, "", "aviso"))
        if c.valor_carga is not None and not faltam:
            tot = round(sum(notas[k].total or 0 for k in c.chaves_nfe), 2)
            if abs(tot - c.valor_carga) > 0.05:
                ach.append(Achado("Valor da carga", "Valor da carga ≠ soma das notas transportadas",
                                  _br(c.valor_carga), _br(tot)))
    return ach


# ============================================================================ NFS-e

@dataclass
class NFSe:
    padrao: str = ""
    numero: str = ""
    emissao: str = ""
    prestador: str = ""
    cnpj: str = ""
    tomador: str = ""
    descricao: str = ""
    valores: dict = field(default_factory=dict)


def _primeiro(raiz, *nomes):
    for n in nomes:
        e = _busca(raiz, n)
        if e is not None and (e.text or "").strip():
            return e.text.strip()
    return ""


def _primeiro_num(raiz, *nomes):
    t = _primeiro(raiz, *nomes)
    try:
        return float(t.replace(",", ".")) if t else None
    except ValueError:
        return None


def ler_nfse(caminho: str) -> NFSe:
    raiz = _raiz(caminho)
    n = NFSe()
    if _busca(raiz, "infNFSe") is not None:        # Padrão Nacional
        n.padrao = "Nacional"
        inf = _busca(raiz, "infNFSe")
        n.numero = _primeiro(inf, "nNFSe")
        n.emissao = _primeiro(inf, "dhProc", "dhEmi")[:10]
        emit = _busca(inf, "emit")
        n.prestador, n.cnpj = _primeiro(emit, "xNome"), _primeiro(emit, "CNPJ", "CPF")
        toma = _busca(raiz, "toma")
        n.tomador = _primeiro(toma, "xNome") if toma is not None else ""
        n.descricao = _primeiro(raiz, "xDescServ")
        n.valores = {"servicos": _primeiro_num(raiz, "vServ"), "base": _primeiro_num(inf, "vBC"),
                     "aliquota": _primeiro_num(raiz, "pAliqAplic", "pAliq"), "iss": _primeiro_num(inf, "vISSQN"),
                     "liquido": _primeiro_num(inf, "vLiq"), "descontos": _primeiro_num(raiz, "vDescIncond"),
                     "retencoes": sum(v for v in (_primeiro_num(raiz, x) for x in ("vRetCP", "vRetIRRF", "vRetCSLL"))
                                      if v) or None, "iss_retido": _primeiro(raiz, "tpRetISSQN") == "2"}
    elif _busca(raiz, "InfNfse") is not None or _busca(raiz, "ValorServicos") is not None:   # ABRASF
        n.padrao = "ABRASF"
        n.numero = _primeiro(raiz, "Numero")
        n.emissao = _primeiro(raiz, "DataEmissao")[:10]
        prest = _busca(raiz, "PrestadorServico") or _busca(raiz, "Prestador")
        n.prestador = _primeiro(prest if prest is not None else raiz, "RazaoSocial", "NomeFantasia")
        n.cnpj = _primeiro(prest if prest is not None else raiz, "Cnpj", "Cpf")
        tom = _busca(raiz, "TomadorServico") or _busca(raiz, "Tomador")
        n.tomador = _primeiro(tom, "RazaoSocial") if tom is not None else ""
        n.descricao = _primeiro(raiz, "Discriminacao")
        ret = [_primeiro_num(raiz, x) for x in ("ValorPis", "ValorCofins", "ValorInss", "ValorIr", "ValorCsll",
                                                 "OutrasRetencoes")]
        n.valores = {"servicos": _primeiro_num(raiz, "ValorServicos"), "deducoes": _primeiro_num(raiz, "ValorDeducoes"),
                     "base": _primeiro_num(raiz, "BaseCalculo"), "aliquota": _primeiro_num(raiz, "Aliquota"),
                     "iss": _primeiro_num(raiz, "ValorIss"), "liquido": _primeiro_num(raiz, "ValorLiquidoNfse"),
                     "descontos": _primeiro_num(raiz, "DescontoIncondicionado"),
                     "retencoes": round(sum(v for v in ret if v), 2),
                     "iss_retido": _primeiro(raiz, "IssRetido") in ("1", "true")}
    else:
        raise ErroFiscal("Não reconheci este XML como NFS-e (padrões ABRASF ou Nacional).")
    return n


def conferir_nfse(caminho: str) -> list[Achado]:
    n = ler_nfse(caminho)
    v = n.valores
    ach = []
    base, aliq, iss = v.get("base"), v.get("aliquota"), v.get("iss")
    if None not in (base, aliq, iss):
        a = aliq * 100 if aliq < 1 else aliq          # ABRASF às vezes usa 0,05 = 5%
        certo = round(base * a / 100, 2)
        if abs(certo - iss) > TOL:
            ach.append(Achado("ISS", "Base de cálculo × alíquota não bate", _br(iss), f"{_br(base)} × {a:g}% = {_br(certo)}"))
    s, liq = v.get("servicos"), v.get("liquido")
    if n.padrao == "ABRASF" and s is not None and liq is not None:
        certo = round(s - (v.get("retencoes") or 0) - (v.get("descontos") or 0)
                      - (iss if v.get("iss_retido") and iss else 0), 2)
        if abs(certo - liq) > TOL:
            ach.append(Achado("Valor líquido", "Serviços − retenções − desconto (− ISS retido) não bate",
                              _br(liq), _br(certo)))
    if n.cnpj and len(re.sub(r"\D", "", n.cnpj)) == 14:
        import dados
        if not dados.cnpj_valido(n.cnpj):
            ach.append(Achado("Prestador", "CNPJ do prestador inválido", n.cnpj))
    return ach


def documentos_para_excel(arquivos: list[str], destino: str) -> str:
    """NF-e, CT-e e NFS-e (misturados) numa planilha: uma linha por documento + conferência das contas."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    import nfe
    wb = Workbook()
    ws = wb.active
    ws.title = "Documentos"
    ws.append(["Arquivo", "Tipo", "Número", "Emissão", "Emitente / prestador", "CNPJ", "Destinatário / tomador",
               "Valor", "Conferência"])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
    blocos = []
    for a in arquivos:
        nome = os.path.basename(a)
        try:
            txt = open(a, "rb").read(6000).decode("utf-8", "ignore")
            if "infCte" in txt:
                c = ler_cte(a)
                ach = conferir_cte(a)
                ws.append([nome, "CT-e", c.numero, c.emissao, c.emitente, c.cnpj, c.destinatario, c.valor_prestacao])
            elif "infNFe" in txt:
                x = nfe.ler(a)
                ach, _ = conferir_nfe(a)
                ws.append([nome, "NF-e", x.numero, x.emissao, x.emitente, x.cnpj_emitente, x.destinatario, x.total])
            else:
                s = ler_nfse(a)
                ach = conferir_nfse(a)
                ws.append([nome, f"NFS-e ({s.padrao})", s.numero, s.emissao, s.prestador, s.cnpj, s.tomador,
                           s.valores.get("servicos")])
        except Exception as e:  # noqa: BLE001
            ach = [Achado("Arquivo", str(e))]
            ws.append([nome, "?", "", "", "", "", "", None])
        erros = [x for x in ach if x.gravidade == "erro"]
        ws.cell(ws.max_row, 9, "OK" if not erros else f"{len(erros)} erro(s)").fill = PatternFill(
            "solid", fgColor="D6F5DC" if not erros else "FAD4D4")
        ws.cell(ws.max_row, 8).number_format = "#,##0.00"
        blocos.append((nome, ach))
    for col, w in zip("ABCDEFGHI", (30, 14, 10, 11, 36, 17, 36, 13, 12)):
        ws.column_dimensions[col].width = w
    ws.auto_filter.ref = ws.dimensions
    wa = wb.create_sheet("Achados")
    wa.append(["Arquivo", "Onde", "Problema", "Informado", "Correto", "Gravidade"])
    for arq, ach in blocos:
        for x in ach:
            wa.append([arq, x.onde, x.descricao, x.informado, x.correto, x.gravidade])
    for col, w in zip("ABCDEF", (30, 22, 60, 20, 28, 10)):
        wa.column_dimensions[col].width = w
    wb.save(destino)
    return _resumo(blocos)


# ============================================================================ SPED EFD ICMS/IPI × XMLs

def _num_sped(t: str) -> float | None:
    try:
        return float(t.replace(".", "").replace(",", ".")) if t else None
    except ValueError:
        return None


def ler_sped(caminho: str) -> dict:
    """Lê o registro 0000 (empresa/período) e os C100 (documentos)."""
    out = {"empresa": "", "cnpj": "", "periodo": "", "docs": []}
    with open(caminho, encoding="latin-1", errors="replace") as f:
        for linha in f:
            p = linha.rstrip("\r\n").split("|")
            if len(p) < 3:
                continue
            reg = p[1]
            if reg == "0000" and len(p) > 8:
                out["periodo"] = f"{p[4][:2]}/{p[4][2:4]}/{p[4][4:]} a {p[5][:2]}/{p[5][2:4]}/{p[5][4:]}"
                out["empresa"], out["cnpj"] = p[6], p[7]
            elif reg == "C100" and len(p) > 25:
                out["docs"].append({"oper": "Entrada" if p[2] == "0" else "Saída", "emissao_propria": p[3] == "0",
                                    "modelo": p[5], "situacao": p[6], "serie": p[7], "numero": p[8], "chave": p[9],
                                    "data": p[10], "vl_doc": _num_sped(p[12]), "vl_icms": _num_sped(p[22]),
                                    "vl_ipi": _num_sped(p[25])})
            elif reg == "9999":
                break
    if not out["empresa"] and not out["docs"]:
        raise ErroFiscal("Não reconheci este arquivo como SPED EFD ICMS/IPI (registros 0000/C100).")
    return out


def conferir_sped(arquivo_sped: str, pasta_xml: str, destino: str) -> str:
    """Cruza o SPED com os XMLs das NF-e: escrituradas sem XML, XML não escriturado e valores diferentes."""
    import nfe
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    sp = ler_sped(arquivo_sped)
    xmls = {}
    for raiz, _d, nomes in os.walk(pasta_xml):
        for n in nomes:
            if n.lower().endswith(".xml"):
                try:
                    x = nfe.ler(os.path.join(raiz, n))
                    if x.chave:
                        xmls[x.chave] = (x, os.path.join(raiz, n))
                except Exception:  # noqa: BLE001
                    pass
    docs = [d for d in sp["docs"] if d["modelo"] in ("55", "65") and d["situacao"] not in ("02", "03", "04", "05")]
    no_sped = {d["chave"]: d for d in docs if d["chave"]}
    linhas = []
    for k, d in no_sped.items():
        if k not in xmls:
            linhas.append(("Escriturada sem XML", d["numero"], k, d["vl_doc"], None, "XML da nota não está na pasta"))
            continue
        x, _ = xmls[k]
        if d["vl_doc"] is not None and x.total is not None and abs(d["vl_doc"] - x.total) > TOL:
            linhas.append(("Valor diferente", d["numero"], k, d["vl_doc"], x.total, "VL_DOC do SPED ≠ vNF do XML"))
        icms_xml = _num(_filho(_busca(ET.parse(xmls[k][1]).getroot(), "infNFe"), "total", "ICMSTot"), "vICMS")
        if d["vl_icms"] is not None and icms_xml is not None and abs(d["vl_icms"] - icms_xml) > TOL:
            linhas.append(("ICMS diferente", d["numero"], k, d["vl_icms"], icms_xml, "VL_ICMS do SPED ≠ vICMS do XML"))
    for k, (x, cam) in xmls.items():
        if k not in no_sped:
            linhas.append(("XML não escriturado", x.numero, k, None, x.total, os.path.basename(cam)))
    wb = Workbook()
    ws = wb.active
    ws.title = "SPED x XML"
    ws.append([f"SPED: {sp['empresa']} ({sp['cnpj']}) — período {sp['periodo']}"])
    ws.cell(1, 1).font = Font(bold=True, size=12)
    ws.append([f"{len(docs)} NF-e escriturada(s) • {len(xmls)} XML(s) na pasta • {len(linhas)} diferença(s)"])
    ws.append(["Situação", "Número", "Chave de acesso", "Valor no SPED", "Valor no XML", "Detalhe"])
    for c in ws[3]:
        c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
    for l in linhas:
        ws.append(list(l))
        for c in (4, 5):
            ws.cell(ws.max_row, c).number_format = "#,##0.00"
    for col, w in zip("ABCDEF", (22, 11, 48, 15, 15, 40)):
        ws.column_dimensions[col].width = w
    wb.save(destino)
    cont = {}
    for l in linhas:
        cont[l[0]] = cont.get(l[0], 0) + 1
    return (f"SPED de {sp['empresa']} ({sp['periodo']}): {len(docs)} NF-e escriturada(s), {len(xmls)} XML(s).\n"
            + ("\n".join(f"• {k}: {v}" for k, v in cont.items()) if cont else "Tudo confere: cada nota do SPED tem "
               "o XML e os valores batem."))


# ============================================================================ boletos

BASE_FATOR = dt.date(1997, 10, 7)
NOVA_BASE = dt.date(2025, 2, 22)        # fator 1000 a partir de 22/02/2025 (reinício da contagem)


def _mod10(num: str) -> int:
    s = 0
    for i, d in enumerate(reversed(num)):
        p = int(d) * (2 if i % 2 == 0 else 1)
        s += p // 10 + p % 10
    return (10 - s % 10) % 10


def _mod11_barras(num: str) -> int:
    s = sum(int(d) * (2 + i % 8) for i, d in enumerate(reversed(num)))
    r = 11 - s % 11
    return 1 if r in (0, 10, 11) else r


def _mod11_arrec(num: str) -> int:
    s = sum(int(d) * (2 + i % 8) for i, d in enumerate(reversed(num)))
    r = s % 11
    return 0 if r in (0, 1) else 11 - r


def vencimento_do_fator(fator: int, hoje: dt.date | None = None) -> dt.date | None:
    if fator == 0:
        return None
    hoje = hoje or dt.date.today()
    candidatos = [BASE_FATOR + dt.timedelta(days=fator), NOVA_BASE + dt.timedelta(days=fator - 1000)]
    return min(candidatos, key=lambda d: abs((d - hoje).days))


@dataclass
class Boleto:
    linha: str
    tipo: str = ""                # bancário | arrecadação
    valido: bool = False
    problemas: list = field(default_factory=list)
    banco: str = ""
    valor: float | None = None
    vencimento: dt.date | None = None
    barras: str = ""


BANCOS = {"001": "Banco do Brasil", "033": "Santander", "104": "Caixa", "237": "Bradesco", "341": "Itaú",
          "756": "Sicoob", "748": "Sicredi", "077": "Inter", "260": "Nubank", "422": "Safra", "041": "Banrisul",
          "212": "Original", "336": "C6", "070": "BRB", "004": "Banco do Nordeste", "655": "Votorantim"}


def analisar_linha(linha: str, hoje: dt.date | None = None) -> Boleto:
    d = re.sub(r"\D", "", linha)
    b = Boleto(d)
    if len(d) == 47:
        b.tipo = "bancário"
        for rot, campo, dv in (("1º", d[0:9], d[9]), ("2º", d[10:20], d[20]), ("3º", d[21:31], d[31])):
            if _mod10(campo) != int(dv):
                b.problemas.append(f"Dígito do {rot} campo não confere")
        b.barras = d[0:4] + d[32] + d[33:47] + d[4:9] + d[10:20] + d[21:31]
        if _mod11_barras(b.barras[:4] + b.barras[5:]) != int(b.barras[4]):
            b.problemas.append("Dígito verificador geral não confere")
        b.banco = BANCOS.get(d[0:3], f"Banco {d[0:3]}")
        b.valor = int(d[37:47]) / 100
        b.vencimento = vencimento_do_fator(int(d[33:37]), hoje)
    elif len(d) == 48 and d[0] == "8":
        b.tipo = "arrecadação (concessionária/tributo)"
        mod = _mod10 if d[2] in "67" else _mod11_arrec
        blocos = [d[i:i + 12] for i in range(0, 48, 12)]
        for i, bl in enumerate(blocos, 1):
            if mod(bl[:11]) != int(bl[11]):
                b.problemas.append(f"Dígito do bloco {i} não confere")
        b.barras = "".join(bl[:11] for bl in blocos)
        if mod(b.barras[:3] + b.barras[4:]) != int(b.barras[3]):
            b.problemas.append("Dígito verificador geral não confere")
        b.valor = int(b.barras[4:15]) / 100 if d[2] in "68" else None
        b.banco = "Arrecadação"
    else:
        b.problemas.append(f"Linha digitável com {len(d)} dígitos (esperado 47 ou 48)")
    b.valido = not b.problemas
    return b


_RE_LINHA = re.compile(r"(?<!\d)(\d{5}[.\s]?\d{5}\s+\d{5}[.\s]?\d{6}\s+\d{5}[.\s]?\d{6}\s+\d\s+\d{14})(?!\d)"
                       r"|(?<!\d)(8\d{10}[\s-]?\d\s+\d{11}[\s-]?\d\s+\d{11}[\s-]?\d\s+\d{11}[\s-]?\d)(?!\d)"
                       r"|(?<!\d)(\d{47,48})(?!\d)")


def boletos_do_texto(texto: str) -> list[str]:
    return [next(g for g in m.groups() if g) for m in _RE_LINHA.finditer(texto)]


def conferir_boletos(arquivos: list[str], destino: str, referencia: str | None = None) -> str:
    """Lê os boletos (PDF, inclusive escaneado), valida as linhas digitáveis e confere valor/vencimento
    com o que está escrito no próprio boleto e, se informado, com o total da nota/pedido de referência."""
    import pymupdf
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    import dados
    total_ref = None
    if referencia:
        import pedidos_extracao as px
        d = px.extrair(referencia)
        total_ref = d.total_informado if d.total_informado is not None else d.soma_itens
    wb = Workbook()
    ws = wb.active
    ws.title = "Boletos"
    ws.append(["Arquivo", "Pág.", "Linha digitável", "Tipo", "Banco", "Valor (linha)", "Vencimento (linha)",
               "Valor escrito", "Vencimento escrito", "Situação", "Observações"])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
    n_ok = n_prob = 0
    soma = 0.0
    msgs = []
    for arq in arquivos:
        with pymupdf.open(dados.texto_pdf(arq)) as doc:
            for pg in doc:
                texto = pg.get_text()
                linhas = list(dict.fromkeys(boletos_do_texto(texto)))
                for ld in linhas:
                    b = analisar_linha(ld)
                    obs = list(b.problemas)
                    m = re.search(r"vencimento\s*:?\s*(\d{2}/\d{2}/\d{4})", texto, re.I)
                    venc_txt = dt.datetime.strptime(m.group(1), "%d/%m/%Y").date() if m else None
                    m = re.search(r"valor\s+(?:do\s+)?documento\s*:?\s*(?:R\$)?\s*([\d.]+,\d{2})", texto, re.I)
                    valor_txt = float(m.group(1).replace(".", "").replace(",", ".")) if m else None
                    if b.valor is not None and valor_txt is not None and abs(b.valor - valor_txt) > 0.005:
                        obs.append(f"Valor da linha (R$ {_br(b.valor)}) ≠ valor escrito no boleto (R$ {_br(valor_txt)})")
                    if b.vencimento and venc_txt and b.vencimento != venc_txt:
                        obs.append(f"Vencimento da linha ({b.vencimento:%d/%m/%Y}) ≠ vencimento escrito "
                                   f"({venc_txt:%d/%m/%Y})")
                    if b.vencimento and b.vencimento < dt.date.today():
                        obs.append(f"Vencido em {b.vencimento:%d/%m/%Y}")
                    soma += b.valor or 0
                    ok = b.valido and not any("≠" in o for o in obs)
                    n_ok += ok
                    n_prob += not ok
                    ws.append([os.path.basename(arq), pg.number + 1, ld, b.tipo, b.banco, b.valor,
                               b.vencimento.strftime("%d/%m/%Y") if b.vencimento else "",
                               valor_txt, venc_txt.strftime("%d/%m/%Y") if venc_txt else "",
                               "OK" if ok else "PROBLEMA", " • ".join(obs)])
                    ws.cell(ws.max_row, 10).fill = PatternFill("solid", fgColor="D6F5DC" if ok else "FAD4D4")
                    for c in (6, 8):
                        ws.cell(ws.max_row, c).number_format = "#,##0.00"
                    if not ok:
                        msgs.append(f"• {os.path.basename(arq)}: {'; '.join(obs[:2])}")
    if ws.max_row == 1:
        raise ErroFiscal("Nenhuma linha digitável encontrada nos arquivos.")
    if total_ref is not None:
        ws.append([])
        ws.append(["Total dos boletos", "", "", "", "", round(soma, 2)])
        ws.append([f"Total da referência ({os.path.basename(referencia)})", "", "", "", "", round(total_ref, 2)])
        dif = round(soma - total_ref, 2)
        ws.append(["Diferença", "", "", "", "", dif])
        for r in range(ws.max_row - 2, ws.max_row + 1):
            ws.cell(r, 6).number_format = "#,##0.00"
            ws.cell(r, 1).font = Font(bold=True)
        if abs(dif) > 0.005:
            msgs.insert(0, f"• Soma dos boletos R$ {_br(soma)} ≠ total da referência R$ {_br(total_ref)} "
                           f"(diferença R$ {_br(dif)})")
    for col, w in zip("ABCDEFGHIJK", (26, 5, 56, 12, 16, 13, 13, 13, 13, 11, 60)):
        ws.column_dimensions[col].width = w
    wb.save(destino)
    return (f"{n_ok + n_prob} boleto(s): {n_ok} OK, {n_prob} com problema. Soma: R$ {_br(soma)}."
            + ("\n" + "\n".join(msgs[:8]) if msgs else ""))
