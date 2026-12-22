"""Fiscal: manifestação do destinatário, retenções da NFS-e, guias DARF/GNRE, NCM × CEST × CFOP e exportação para ERP."""
from __future__ import annotations

import datetime as dt
import os
import re

import ferramenta_simples as F
import fiscal
import guardados
import leitura
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado, br

CONFIRME = "As regras fiscais mudam e têm exceções: use como alerta e confirme com o contador."


# ============================================================================ 6. manifestação do destinatário
def manifestacao(v: dict) -> Resultado:
    prazo, ciencia = int(v["prazo"]), int(v["ciencia"])
    feitas = guardados.ler("manifestadas", {})
    hoje = dt.date.today()
    ab = Aba("Notas", ["Situação", "Prazo final", "Dias", "Fornecedor", "Número", "Emissão", "Valor (R$)", "O que fazer",
                       "Chave de acesso"], [], inteiros=(2,))
    erros, vistos, lembretes = [], set(), []
    lin = []
    cnpj = leitura.digitos(v.get("cnpj"))
    for a in v["arquivos"]:
        n = leitura.nota(a, itens=False)
        if n.erro or len(n.chave) != 44 or not n.data:
            erros.append([n.nome, n.erro or "Não é uma NF-e com chave e data"])
            continue
        if n.chave in vistos:
            continue
        vistos.add(n.chave)
        if n.tipo == "CT-e":
            erros.append([n.nome, "É um CT-e: a manifestação daqui vale para NF-e"])
            continue
        if cnpj and cnpj[:8] == leitura.digitos(n.cnpj)[:8]:
            erros.append([n.nome, "Nota emitida pela própria empresa: não se manifesta"])
            continue
        fim = n.data + dt.timedelta(days=prazo)
        dias = (fim - hoje).days
        if n.chave in feitas:
            sit, cor, oque = "Já manifestada", "ok", feitas[n.chave].get("como", "")
        elif dias < 0:
            sit, cor, oque = "Prazo vencido", "erro", "Fale com o contador sobre como regularizar"
        else:
            passou = (hoje - n.data).days > ciencia
            sit = "Urgente" if dias <= 30 else "Pendente"
            cor = "erro" if dias <= 10 else "aviso" if dias <= 30 else None
            oque = "Confirmar, desconhecer ou informar operação não realizada"
            if not passou:
                oque = f"Dar ciência até {n.data + dt.timedelta(days=ciencia):%d/%m/%Y} e depois confirmar"
            lembretes.append((n, fim))
        lin.append((dias if n.chave not in feitas else 99999,
                    [sit, fim, dias, n.emitente, n.numero, n.data, n.total, oque, n.chave], cor))
    for _, l, cor in sorted(lin, key=lambda x: x[0]):
        ab.add(l, cor)
    if v.get("avisar") and lembretes:
        import vencimentos
        vencimentos.salvar_varias([{"descricao": f"Manifestar NF-e {n.numero} — {n.emitente}", "valor": None, "data": f,
                                    "tipo": "lembrete", "avisar": 30, "tela": "manifestacao"}
                                   for n, f in lembretes if f >= hoje])
    pend = sum(1 for l in ab.linhas if l[0] != "Já manifestada")
    urg = sum(1 for l, c in zip(ab.linhas, ab.cores) if c == "erro")
    r = (f"{len(ab.linhas)} nota(s): {pend} sem manifestação marcada, {urg} urgente(s) ou vencida(s)."
         f"\nPrazo usado: {prazo} dias da emissão. A manifestação é feita no site da Sefaz ou no seu emissor; este app só "
         "controla os prazos. " + CONFIRME)
    return Resultado(r, [ab] + ([Aba("Ignorados", ["Arquivo", "Motivo"], erros)] if erros else []), problemas=urg)


def marcar_manifestada(pag) -> None:
    from tkinter import messagebox
    if not pag.res or not pag.tvs or not pag.tvs[0].selection():
        messagebox.showinfo("Manifestação", "Faça a consulta e selecione na lista as notas já manifestadas.")
        return
    ab = pag.res.abas[0]
    chaves = [(ab.linhas[int(i)][8], ab.linhas[int(i)][0]) for i in pag.tvs[0].selection()]
    desfazer = all(s == "Já manifestada" for _, s in chaves)

    def f(d):
        for ch, _ in chaves:
            if desfazer:
                d.pop(ch, None)
            else:
                d[ch] = {"como": f"Marcada em {dt.date.today():%d/%m/%Y}"}
    guardados.mudar("manifestadas", f, {})
    if not desfazer:
        import vencimentos
        nums = {(ab.linhas[int(i)][4], ab.linhas[int(i)][3]) for i in pag.tvs[0].selection()}
        vencimentos.pagar([x["id"] for x in vencimentos.listar() if x["tela"] == "manifestacao" and any(
            x["descricao"] == f"Manifestar NF-e {n} — {e}" for n, e in nums)])
    pag._acionar()


# ============================================================================ 7. retenções da NFS-e
RET = {"IRRF": (("ValorIr", "vRetIRRF"), 1.5), "INSS": (("ValorInss", "vRetCP"), 11.0),
       "CSLL": (("ValorCsll", "vRetCSLL"), 1.0), "PIS": (("ValorPis", "vPis"), 0.65),
       "COFINS": (("ValorCofins", "vCofins"), 3.0)}


def retencoes(v: dict) -> Resultado:
    ab = Aba("Retenções", ["Arquivo", "Prestador", "NFS-e", "Emissão", "Serviço (R$)", "Tributo", "Alíquota", "Retido na nota",
                           "Esperado", "Diferença", "Situação"], [], pct=(6,))
    erros, prob, n_ok = [], 0, 0
    minimo = v["minimo"]
    tot_ret: dict[str, float] = {}
    for a in v["arquivos"]:
        nome = os.path.basename(a)
        try:
            n = fiscal.ler_nfse(a)
            raiz = fiscal._raiz(a)
        except Exception as e:  # noqa: BLE001
            erros.append([nome, str(e).splitlines()[0]])
            continue
        serv = n.valores.get("servicos") or 0
        base = serv - (n.valores.get("deducoes") or 0) if v.get("deduzir") else serv
        inf = {t: fiscal._primeiro_num(raiz, *tags) or 0.0 for t, (tags, _) in RET.items()}
        esp = {t: round(base * v[t.lower()] / 100, 2) for t in RET}
        if n.padrao == "Nacional" and inf["CSLL"] and not v.get("_sep"):
            # no padrão nacional, vRetCSLL pode trazer CSLL + PIS + COFINS somados (4,65%)
            soma = round(esp["CSLL"] + esp["PIS"] + esp["COFINS"], 2)
            if abs(inf["CSLL"] - soma) <= 0.02:
                inf["PIS"], inf["COFINS"] = esp["PIS"], esp["COFINS"]
                inf["CSLL"] = round(inf["CSLL"] - inf["PIS"] - inf["COFINS"], 2)
        csrf = esp["CSLL"] + esp["PIS"] + esp["COFINS"]
        algum = False
        data = leitura._data(n.emissao)
        for t in RET:
            e, i, aliq = esp[t], inf[t], v[t.lower()]
            if not aliq and not i:
                continue
            base_min = csrf if t in ("CSLL", "PIS", "COFINS") else e
            dispensado = base_min <= minimo
            tot_ret[t] = tot_ret.get(t, 0) + i
            if dispensado and not i:
                sit, cor = f"Dispensado (até R$ {br(minimo)})", None
            elif i and abs(i - e) <= 0.02:
                sit, cor = "OK", "ok"
            elif i and dispensado:
                sit, cor = "Reteve, mas o valor fica abaixo do mínimo", "aviso"
            elif not i:
                sit, cor = "Não reteve: veja se este serviço exige", "aviso"
            else:
                sit, cor = f"Valor diferente: equivale a {br(i / base * 100) if base else '?'}%", "erro"
            prob += cor in ("erro", "aviso")
            algum = algum or cor in ("erro", "aviso")
            ab.add([nome, n.prestador, n.numero, data, serv, t, aliq / 100, i, 0.0 if dispensado else e,
                    round(i - (0 if dispensado else e), 2), sit], cor)
        for x in fiscal.conferir_nfse(a):
            if x.gravidade == "erro":
                prob += 1
                algum = True
                ab.add([nome, n.prestador, n.numero, data, serv, x.onde, None, None, None, None,
                        f"{x.descricao} (informado {x.informado}, correto {x.correto})"], "erro")
        n_ok += not algum
    r = (f"{len(v['arquivos']) - len(erros)} nota(s) de serviço: {n_ok} sem apontamentos, {prob} ponto(s) para olhar.\n"
         "Total retido — " + (", ".join(f"{k}: R$ {br(x)}" for k, x in tot_ret.items()) or "nada") + ".\n"
         "Nem todo serviço tem retenção, e empresa do Simples em geral não sofre IRRF e PIS/COFINS/CSLL. " + CONFIRME)
    return Resultado(r, [ab] + ([Aba("Não lidos", ["Arquivo", "Motivo"], erros)] if erros else []), problemas=prob)


# ============================================================================ 10. guias DARF / GNRE
_VAL = r"(?:R\$)?\s*(\d{1,3}(?:\.\d{3})*,\d{2})"


def _rotulo(txt: str, rotulos: list[str], alvo: str) -> str:
    """Valor logo depois do rótulo (mesma linha ou até 3 linhas abaixo)."""
    for r in rotulos:
        for m in re.finditer(r, txt, re.I):
            trecho = txt[m.end():m.end() + 160]
            k = re.search(alvo, "\n".join(trecho.splitlines()[:4]))
            if k:
                return k.group(1)
    return ""


def ler_guia(caminho: str) -> dict:
    txt = leitura.texto(caminho)
    plano = leitura.norm(txt)
    tipo = ("DARF" if "darf" in plano or "arrecadacao de receitas federais" in plano else
            "GNRE" if "gnre" in plano or "recolhimento de tributos estaduais" in plano else
            "DAS" if "simples nacional" in plano and "arrecadacao" in plano else
            "GPS" if "previdencia social" in plano else "FGTS" if "fgts" in plano else "Guia")
    v = leitura.num
    g = {"arquivo": os.path.basename(caminho), "tipo": tipo,
         "principal": v(_rotulo(txt, [r"valor\s+(?:do\s+)?principal", r"\bprincipal\b"], _VAL)),
         "multa": v(_rotulo(txt, [r"valor\s+(?:da\s+)?multa", r"\bmulta\b"], _VAL)),
         "juros": v(_rotulo(txt, [r"\bjuros\b"], _VAL)),
         "total": v(_rotulo(txt, [r"valor\s+total(?:\s+(?:do\s+documento|a\s+recolher))?", r"total\s+a\s+recolher", r"\btotal\b"],
                            _VAL)),
         "vencimento": leitura._data(_rotulo(txt, [r"(?:data\s+(?:de|do)\s+)?vencimento", r"pagar\s+at[ée]"],
                                             r"(\d{2}/\d{2}/\d{4})")),
         "apuracao": _rotulo(txt, [r"per[ií]odo\s+de\s+(?:apura[çc][ãa]o|refer[êe]ncia)", r"compet[êe]ncia"],
                             r"((?:\d{2}/)?\d{2}/\d{4})"),
         "codigo": _rotulo(txt, [r"c[óo]digo\s+(?:da\s+)?receita", r"\bc[óo]digo\b"], r"\b(\d{4,6})\b")}
    import dados
    m = dados._RE_CNPJ.search(txt) or dados._RE_CPF.search(txt)
    g["doc"] = m.group(1) if m else ""
    ls = [fiscal.analisar_linha(x) for x in fiscal.boletos_do_texto(txt)]
    g["linha"] = ls[0] if ls else None
    if "pix" in plano and not ls:
        g["pix"] = True
    return g


def guias(v: dict) -> Resultado:
    hoje = dt.date.today()
    meu = leitura.digitos(v.get("cnpj"))
    ab = Aba("Guias", ["Arquivo", "Guia", "Código", "Apuração", "CNPJ/CPF", "Vencimento", "Principal", "Multa", "Juros", "Total",
                       "Situação"], [])
    prob, soma, vistos, agenda = 0, 0.0, {}, []
    for a in v["arquivos"]:
        try:
            g = ler_guia(a)
        except Exception as e:  # noqa: BLE001
            ab.add([os.path.basename(a), "", "", "", "", None, None, None, None, None, f"Não lida: {str(e).splitlines()[0]}"], "erro")
            prob += 1
            continue
        obs, aviso = [], []
        partes = [g[k] or 0 for k in ("principal", "multa", "juros")]
        if g["principal"] is not None and g["total"] is not None and abs(sum(partes) - g["total"]) > 0.011:
            obs.append(f"Principal + multa + juros = {br(sum(partes))}, mas o total é {br(g['total'])}")
        b = g["linha"]
        if b:
            if b.problemas:
                obs.append("Código de barras com erro: " + b.problemas[0])
            elif b.valor and g["total"] is not None and abs(b.valor - g["total"]) > 0.005:
                obs.append(f"O código de barras cobra R$ {br(b.valor)}, diferente do total escrito")
        elif not g.get("pix"):
            aviso.append("Sem código de barras legível")
        if meu and leitura.digitos(g["doc"]) and leitura.digitos(g["doc"])[:8] != meu[:8]:
            obs.append("CNPJ da guia não é o da sua empresa")
        if g["vencimento"]:
            if g["vencimento"] < hoje:
                aviso.append("Vencida: emita outra guia atualizada")
            elif (g["vencimento"] - hoje).days <= 3:
                aviso.append("Vence em breve")
        else:
            aviso.append("Não achei o vencimento")
        if g["total"] is None:
            aviso.append("Não achei o valor total")
        k = (g["tipo"], g["codigo"], g["apuracao"], leitura.digitos(g["doc"]), g["total"])
        if g["total"] and k in vistos:
            obs.append(f"Igual à guia {vistos[k]}")
        vistos.setdefault(k, g["arquivo"])
        soma += g["total"] or 0
        prob += bool(obs)
        ab.add([g["arquivo"], g["tipo"], g["codigo"], g["apuracao"], g["doc"], g["vencimento"], g["principal"], g["multa"],
                g["juros"], g["total"], "; ".join(obs + aviso) or "OK"], "erro" if obs else "aviso" if aviso else "ok")
        if v.get("agenda") and g["vencimento"] and g["total"] and not obs:
            agenda.append({"descricao": f"{g['tipo']} {g['codigo']} {g['apuracao']}".strip(), "valor": g["total"],
                           "data": g["vencimento"], "tipo": "pagar", "categoria": "Impostos", "arquivo": os.path.abspath(a),
                           "linha": leitura.digitos(b.linha) if b and b.valido else ""})
    extra = ""
    if agenda:
        import vencimentos
        n, _ = vencimentos.salvar_varias(agenda)
        extra = f"\n{n} guia(s) colocadas na agenda de vencimentos."
    return Resultado(f"{len(v['arquivos'])} guia(s), soma R$ {br(soma)}: {prob} com erro.{extra}\n"
                     "Confere contas, código de barras, CNPJ e vencimento. Não confere se o imposto foi calculado certo.",
                     [ab], problemas=prob)


# ============================================================================ 23. NCM × CEST × CFOP
CST_ST = {"10", "30", "60", "70", "201", "202", "203", "500"}
CFOP_ST = {"401", "402", "403", "405", "408", "409", "410", "411", "414", "415", "651", "652", "653", "654", "655", "656",
           "657", "658", "659", "660", "661", "662", "663", "664", "665", "666", "667"}


def conferir_codigos(caminho: str, tabela: dict[str, str] | None = None) -> tuple[list[list], dict]:
    raiz = fiscal._raiz(caminho)
    inf = fiscal._busca(raiz, "infNFe")
    if inf is None:
        raise ErroFuncao("Não é uma NF-e em XML.")
    t, fl = fiscal._txt, fiscal._filho
    ide, emit, dest = fl(inf, "ide"), fl(inf, "emit"), fl(inf, "dest")
    tp, destino, crt = t(ide, "tpNF"), t(ide, "idDest"), t(emit, "CRT")
    uf_e, uf_d = t(emit, "enderEmit", "UF"), t(dest, "enderDest", "UF")
    info = {"numero": t(ide, "nNF"), "emitente": t(emit, "xNome")}
    out = []
    if destino and uf_e and uf_d:
        certo = "3" if uf_d == "EX" else "1" if uf_e == uf_d else "2"
        if destino != certo and not (destino == "1" and certo == "2"):     # venda presencial a cliente de fora
            out.append(["Nota", "", "", "", "", f"Destino da operação ({destino}) não combina com os estados {uf_e} → {uf_d}", "aviso"])
    for det in (c for c in inf if fiscal._local(c.tag) == "det"):
        p, imp = fl(det, "prod"), fl(det, "imposto")
        item = f"{det.get('nItem', '?')} — {t(p, 'xProd')[:50]}"
        ncm, cest, cfop = t(p, "NCM"), t(p, "CEST"), t(p, "CFOP")
        cst = ""
        ic = fl(imp, "ICMS") if imp is not None else None
        if ic is not None:
            g = next(iter(ic), None)
            cst = (t(g, "CST") or t(g, "CSOSN")) if g is not None else ""
        prob = []
        if not re.fullmatch(r"\d{8}", ncm):
            prob.append((f"NCM «{ncm or 'vazio'}» deveria ter 8 dígitos", "erro"))
        elif ncm == "00000000" and not cfop.endswith(("933", "949")):
            prob.append(("NCM zerado só serve para serviço ou casos especiais", "aviso"))
        if cest and not re.fullmatch(r"\d{7}", cest):
            prob.append((f"CEST «{cest}» deveria ter 7 dígitos", "erro"))
        st = cst in CST_ST
        if st and not cest:
            prob.append((f"CST/CSOSN {cst} é de substituição tributária, mas falta o CEST", "erro"))
        if not re.fullmatch(r"\d{4}", cfop):
            prob.append((f"CFOP «{cfop or 'vazio'}» deveria ter 4 dígitos", "erro"))
        else:
            if tp and (cfop[0] in "123") != (tp == "0"):
                prob.append((f"CFOP {cfop} é de {'entrada' if cfop[0] in '123' else 'saída'}, mas a nota é de "
                             f"{'entrada' if tp == '0' else 'saída'}", "erro"))
            elif destino in "123" and destino and cfop[0] not in {"1": "15", "2": "26", "3": "37"}[destino]:
                onde = {"1": "dentro do estado", "2": "para outro estado", "3": "com o exterior"}[destino]
                prob.append((f"Operação {onde}: o CFOP deveria começar com "
                             f"{' ou '.join({'1': '15', '2': '26', '3': '37'}[destino])}, não {cfop[0]}", "erro"))
            eh_st = cfop[1:] in CFOP_ST
            if eh_st and cst and not st and cst not in ("90", "900"):
                prob.append((f"CFOP {cfop} é de substituição tributária, mas o CST/CSOSN é {cst}", "erro"))
            elif st and not eh_st and cfop[1:3] == "10":
                prob.append((f"CST/CSOSN {cst} é de substituição tributária; o CFOP {cfop} é de operação normal", "aviso"))
        if cst and crt:
            if crt in ("1", "4") and len(cst) == 2:
                prob.append((f"Emitente do Simples deveria usar CSOSN (3 dígitos), não CST {cst}", "erro"))
            elif crt == "3" and len(cst) == 3:
                prob.append((f"Emitente do regime normal deveria usar CST (2 dígitos), não CSOSN {cst}", "erro"))
        if tabela and re.fullmatch(r"\d{8}", ncm):
            esp = next((tabela[ncm[:k]] for k in range(8, 1, -1) if ncm[:k] in tabela), None)
            if esp and cest and leitura.digitos(cest) not in esp.split("|"):
                prob.append((f"CEST {cest} diferente da sua tabela para o NCM {ncm} ({esp.replace('|', ' ou ')})", "erro"))
            elif esp and not cest:
                prob.append((f"Sua tabela prevê o CEST {esp.replace('|', ' ou ')} para o NCM {ncm}", "aviso"))
        for txt, cor in prob:
            out.append([item, ncm, cest, cfop, cst, txt, cor])
        info["itens"] = info.get("itens", 0) + 1
    return out, info


def codigos(v: dict) -> Resultado:
    tab = None
    if v.get("tabela"):
        tab = {}
        for l in leitura.tabela(v["tabela"], {"ncm": ["ncm", "ncm/sh"], "cest": ["cest"]}, ("ncm", "cest")):
            n, c = leitura.digitos(l["ncm"]), leitura.digitos(l["cest"]).zfill(7)
            if n and c.strip("0"):
                tab[n] = tab[n] + "|" + c if n in tab and c not in tab[n] else tab.get(n, c)
    ab = Aba("Códigos", ["Arquivo", "Nota", "Emitente", "Item", "NCM", "CEST", "CFOP", "CST/CSOSN", "Problema"], [])
    erros = avisos = itens = limpas = 0
    for a in v["arquivos"]:
        nome = os.path.basename(a)
        try:
            ach, info = conferir_codigos(a, tab)
        except Exception as e:  # noqa: BLE001
            ab.add([nome, "", "", "", "", "", "", "", str(e).splitlines()[0]], "erro")
            erros += 1
            continue
        itens += info.get("itens", 0)
        limpas += not ach
        for x in ach:
            ab.add([nome, info["numero"], info["emitente"], *x[:6]], x[6])
            erros += x[6] == "erro"
            avisos += x[6] == "aviso"
    return Resultado(f"{len(v['arquivos'])} nota(s), {itens} item(ns): {erros} erro(s), {avisos} aviso(s); {limpas} nota(s) sem "
                     f"problema.\n{CONFIRME}", [ab], problemas=erros)


# ============================================================================ descrição das telas
F_MAN = Ferr("manifestacao", "Controla os prazos para confirmar (ou recusar) as notas emitidas contra o CNPJ da sua empresa.",
             ["Adicione os XMLs das notas que chegaram.", "Confira os prazos (o padrão é 180 dias da emissão).",
              "Clique em Ver prazos.", "Depois de manifestar no site da Sefaz ou no seu emissor, selecione a nota e clique em "
              "«Marcar como manifestada»."], "Ver prazos", [
                 C("arquivos", "arquivos", "XMLs das notas:", "NF-e recebidas de fornecedores.", tipos=F.T_XML, obrigatorio=True),
                 C("numero", "prazo", "Prazo final (dias):", "Dias, a partir da emissão, para a resposta definitiva. Ajuste se o seu "
                   "contador indicar outro.", 180, maximo=720),
                 C("numero", "ciencia", "Prazo da ciência (dias):", "Dias para dizer «estou ciente desta nota».", 10, maximo=180),
                 C("texto", "cnpj", "CNPJ da empresa (opcional):", "Serve para ignorar as notas que a própria empresa emitiu.",
                   largura=20),
                 C("marcar", "avisar", "Criar lembrete na agenda de vencimentos", "O sino do app avisa 30 dias antes do fim do "
                   "prazo.", True)],
             manifestacao, ["Este app não envia nada para a Sefaz: ele organiza e lembra."], "manifestacao_do_destinatario",
             "Manifestação do destinatário",
             acoes=[("Marcar como manifestada", marcar_manifestada, "Marca as notas selecionadas na lista. Clicar de novo numa nota já "
                     "marcada desfaz.")])
F_RET = Ferr("retencoes", "Confere se as notas de serviço (NFS-e) retiveram IRRF, INSS, CSLL, PIS e COFINS no valor certo.",
             ["Adicione os XMLs das notas de serviço.", "Confira as alíquotas com as do seu contrato ou contador; coloque 0 no que não "
              "se aplica.", "Clique em Conferir retenções."], "Conferir retenções", [
                 C("arquivos", "arquivos", "XMLs das NFS-e:", "Notas de serviço nos padrões Nacional e ABRASF.", tipos=F.T_XML,
                   obrigatorio=True),
                 *[C("numero", k.lower(), f"{k} (%):", f"Alíquota de {k} esperada. Use 0 se não houver retenção.", a, maximo=100,
                     passo=0.05) for k, (_, a) in RET.items()],
                 C("numero", "minimo", "Dispensar até (R$):", "Retenções de valor muito baixo são dispensadas. Para PIS, COFINS e CSLL "
                   "o app olha a soma das três.", 10, maximo=1000),
                 C("marcar", "deduzir", "Descontar as deduções informadas na nota antes de calcular", "Use quando a retenção incide sobre "
                   "o serviço menos materiais, por exemplo.", False)],
             retencoes, [], "retencoes_nfse", "Retenções da NFS-e")
F_GUI = Ferr("guias", "Confere guias de imposto (DARF, GNRE, DAS e outras): contas, código de barras, CNPJ, vencimento e guia "
             "repetida.", ["Adicione os PDFs das guias.", "Informe o CNPJ da empresa para o app avisar se alguma guia for de outra.",
                           "Clique em Conferir guias."], "Conferir guias", [
                 C("arquivos", "arquivos", "Guias em PDF:", "Uma ou várias guias. PDFs escaneados são lidos com OCR.", tipos=F.T_PDF,
                   obrigatorio=True),
                 C("texto", "cnpj", "CNPJ da empresa (opcional):", "Se informado, marca em vermelho guias emitidas para outro CNPJ.",
                   largura=20),
                 C("marcar", "agenda", "Colocar as guias certas na agenda de vencimentos", "O sino do app avisa antes de vencer.", False)],
             guias, ["Cada órgão tem um desenho de guia: se um campo aparecer vazio, confira no PDF."], "guias_de_imposto",
             "Guias de imposto")
F_COD = Ferr("codigos_fiscais", "Verifica nas notas se NCM, CEST, CFOP e CST combinam entre si, com o estado de destino e com o "
             "regime da empresa.", ["Adicione os XMLs das NF-e.", "Se tiver, escolha a sua tabela NCM → CEST.",
                                    "Clique em Conferir códigos."], "Conferir códigos", [
                 C("arquivos", "arquivos", "XMLs das NF-e:", "Notas emitidas ou recebidas.", tipos=F.T_XML, obrigatorio=True),
                 C("arquivo", "tabela", "Tabela NCM × CEST (opcional):", "Planilha com as colunas NCM e CEST. O NCM pode ter só os "
                   "primeiros dígitos.", tipos=F.T_PLAN)],
             codigos, ["CFOP começa com 5 (dentro do estado), 6 (outro estado) ou 7 (exterior) nas saídas; 1, 2 ou 3 nas entradas."],
             "ncm_cest_cfop", "NCM × CEST × CFOP")

tela_man, tela_ret, tela_gui, tela_cod = map(F.tela, (F_MAN, F_RET, F_GUI, F_COD))
FERRS = [F_MAN, F_RET, F_GUI, F_COD]


# ============================================================================ 5. exportar para o sistema (ERP)
CAMPOS_ERP = {
    "arquivo": "Nome do arquivo", "tipo": "Tipo do documento", "numero": "Número da nota", "serie": "Série", "chave": "Chave de acesso",
    "emissao": "Data de emissão", "vencimento": "Vencimento da parcela", "parcela": "Número da parcela",
    "valor_parcela": "Valor da parcela", "fornecedor": "Nome do fornecedor", "cnpj": "CNPJ do fornecedor (só números)",
    "cnpj_formatado": "CNPJ com pontos", "cliente": "Destinatário", "total": "Total da nota", "item": "Número do item",
    "codigo": "Código do produto", "descricao": "Descrição do produto", "unidade": "Unidade", "quantidade": "Quantidade",
    "valor_unitario": "Valor unitário", "valor_item": "Valor do item", "hoje": "Data de hoje"}
_CP = ("CNPJ=cnpj\nFornecedor=fornecedor\nDocumento=numero\nParcela=parcela\nEmissão=emissao\nVencimento=vencimento\n"
       "Valor=valor_parcela\nCategoria=\"Compras\"\nObservação=chave")
MODELOS_ERP = {
    "Contas a pagar (geral)": ("Parcelas", ";", "dd/mm/aaaa", ",", _CP),
    "Itens das notas (geral)": ("Itens", ";", "dd/mm/aaaa", ",",
                                "Nota=numero\nSérie=serie\nCNPJ=cnpj\nFornecedor=fornecedor\nCódigo=codigo\nDescrição=descricao\n"
                                "Unidade=unidade\nQuantidade=quantidade\nValor unitário=valor_unitario\nValor total=valor_item"),
    "TOTVS Protheus — títulos (ponto de partida)": ("Parcelas", ";", "aaaammdd", ".",
                                                    "E2_PREFIXO=serie\nE2_NUM=numero\nE2_PARCELA=parcela\nE2_TIPO=\"NF\"\nE2_FORNECE=cnpj\n"
                                                    "E2_NOMFOR=fornecedor\nE2_EMISSAO=emissao\nE2_VENCTO=vencimento\nE2_VALOR=valor_parcela"),
    "Omie — contas a pagar (ponto de partida)": ("Parcelas", ";", "dd/mm/aaaa", ",",
                                                 "Fornecedor=fornecedor\nCNPJ/CPF=cnpj_formatado\nCategoria=\"Compra de mercadorias\"\n"
                                                 "Valor da Conta=valor_parcela\nData de Emissão=emissao\nData de Vencimento=vencimento\n"
                                                 "Número do Documento=numero\nParcela=parcela"),
    "Bling — contas a pagar (ponto de partida)": ("Parcelas", ";", "dd/mm/aaaa", ",",
                                                  "Fornecedor=fornecedor\nCNPJ=cnpj_formatado\nNº documento=numero\nEmissão=emissao\n"
                                                  "Vencimento=vencimento\nValor=valor_parcela\nHistórico=tipo"),
    "Conta Azul — contas a pagar (ponto de partida)": ("Parcelas", ";", "dd/mm/aaaa", ",",
                                                       "Data de competência=emissao\nData de vencimento=vencimento\nDescrição=numero\n"
                                                       "Fornecedor=fornecedor\nCNPJ=cnpj_formatado\nValor=valor_parcela"),
}


def ler_colunas(txt: str) -> list[tuple[str, str]]:
    cols = []
    for i, l in enumerate(txt.splitlines(), 1):
        if not l.strip():
            continue
        if "=" not in l:
            raise ErroFuncao(f"Linha {i} das colunas: escreva «Nome da coluna=campo». Está: {l}")
        nome, campo = (x.strip() for x in l.split("=", 1))
        if campo and not campo.startswith('"') and campo not in CAMPOS_ERP:
            raise ErroFuncao(f"Linha {i}: não existe o campo «{campo}». Veja a lista à direita, ou use aspas para um texto fixo.")
        cols.append((nome, campo))
    if not cols:
        raise ErroFuncao("Escreva pelo menos uma coluna.")
    return cols


def linhas_erp(arquivos: list[str], por: str) -> tuple[list[dict], list[str]]:
    import dados
    out, erros = [], []
    for a in arquivos:
        n = leitura.nota(a)
        if n.erro:
            erros.append(f"{n.nome}: {n.erro}")
            continue
        c = leitura.digitos(n.cnpj)
        b = {"arquivo": n.nome, "tipo": n.tipo, "numero": n.numero, "serie": n.serie, "chave": n.chave, "emissao": n.data,
             "fornecedor": n.emitente, "cnpj": c, "cnpj_formatado": dados.formatar_cnpj(c) if len(c) == 14 else n.cnpj,
             "cliente": n.destinatario, "total": n.total, "hoje": dt.date.today(), "vencimento": None, "parcela": "1",
             "valor_parcela": n.total}
        if por == "Parcelas" and n.parcelas:
            out += [dict(b, vencimento=v, valor_parcela=x, parcela=p or str(i)) for i, (v, x, p) in enumerate(n.parcelas, 1)]
        elif por == "Itens":
            if not n.itens:
                erros.append(f"{n.nome}: sem itens")
            out += [dict(b, item=i, codigo=x.codigo, descricao=x.descricao, unidade=x.unidade, quantidade=x.qtd,
                         valor_unitario=x.unit, valor_item=x.total) for i, x in enumerate(n.itens, 1)]
        else:
            out.append(b)
            if por == "Parcelas":
                erros.append(f"{n.nome}: sem parcelas no arquivo; saiu 1 linha com o total e sem vencimento")
    return out, erros


def gerar_erp(destino: str, linhas: list[dict], cols: list[tuple[str, str]], sep: str = ";", fdata: str = "dd/mm/aaaa",
              dec: str = ",", cod: str = "utf-8-sig") -> str:
    import csv
    strf = fdata.replace("dd", "%d").replace("mm", "%m").replace("aaaa", "%Y")

    def valor(l, campo):
        if campo.startswith('"'):
            return campo.strip('"')
        v = l.get(campo) if campo else ""
        if isinstance(v, dt.date):
            return v.strftime(strf)
        if isinstance(v, float):
            casas = 4 if campo in ("valor_unitario", "quantidade") and round(v, 2) != round(v, 4) else 2
            return f"{v:.{casas}f}".replace(".", dec)
        return "" if v is None else str(v)
    if destino.lower().endswith(".xlsx"):
        r = Resultado(f"{len(linhas)} linha(s).", [Aba("Importar", [c for c, _ in cols], [[
            l.get(k) if k and not k.startswith('"') else valor(l, k) for _, k in cols] for l in linhas])])
        F.para_excel(r, destino)
    else:
        with open(destino, "w", encoding=cod, errors="replace", newline="") as f:
            w = csv.writer(f, delimiter=sep)
            w.writerow([c for c, _ in cols])
            w.writerows([[valor(l, k) for _, k in cols] for l in linhas])
    return f"{len(linhas)} linha(s) gravadas. Teste a importação com poucas linhas antes de enviar tudo."


AJUDA = F.ajuda(FERRS) + """
@exportar_erp
P: Transforma notas (XML ou PDF) num arquivo pronto para importar no seu sistema, com as colunas na ordem e com os nomes que ele pede.
1. Adicione as notas.
2. Escolha o modelo do sistema. Ele é um ponto de partida: compare com a planilha de importação do seu próprio sistema.
3. Ajuste as colunas à esquerda (uma por linha, no formato Nome da coluna=campo). Para um texto fixo, use aspas: Categoria="Compras".
4. Clique em Ver como fica e, se estiver certo, em Gerar arquivo.
D: Salve o ajuste com «Salvar modelo» para não precisar refazer. Com pasta da equipe, todos usam o mesmo modelo.
D: Cada sistema muda o seu layout de tempos em tempos. Baixe o modelo de importação atual dentro do seu sistema para conferir os nomes das colunas.
D: Importe primeiro umas poucas linhas como teste.
- Modelo: Conjunto de colunas pronto para cada sistema, ou um que você salvou.
- Uma linha por: Parcelas serve para contas a pagar; Itens, para entrada de produtos; Notas, para um resumo.
- Separador: Caractere entre as colunas do CSV. No Brasil quase sempre é ponto e vírgula.
- Data: Formato em que o sistema espera as datas.
- Decimal: Vírgula (1,50) ou ponto (1.50) nos valores.
- Salvar modelo: Guarda as colunas e os formatos atuais com um nome.
- Ver como fica: Mostra na tabela as primeiras linhas do arquivo, sem gravar.
- Gerar arquivo: Grava em CSV ou Excel.
"""


def tela_erp(pai, status):
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk

    import dois_arquivos
    from ui_ferramentas import TITULO, ListaArquivos, PaginaBase

    class PaginaERP(PaginaBase):
        def __init__(self):
            super().__init__(pai, status, "Leve os dados das notas para o seu sistema (TOTVS, Omie, Bling, Conta Azul ou outro) sem "
                             "digitar. Os modelos são um ponto de partida: ajuste as colunas conforme o seu sistema pede.", "Gerar arquivo…")
            self.lista = ListaArquivos(self.corpo, F.T_TUDO, altura=4)
            self.lista.pack(fill="x")
            o = ttk.Frame(self.corpo)
            o.pack(fill="x", pady=6)
            self.v = {}
            todos = {**MODELOS_ERP, **guardados.ler("modelos_erp", {})}
            self.cb = None
            for rot, k, ops, w in (("Modelo:", "modelo", list(todos), 44), ("Uma linha por:", "por", ["Parcelas", "Itens", "Notas"], 9),
                                   ("Separador:", "sep", [";", ",", "|", "TAB"], 5), ("Data:", "data", [
                                       "dd/mm/aaaa", "aaaa-mm-dd", "aaaammdd", "ddmmaaaa"], 11), ("Decimal:", "dec", [",", "."], 3)):
                ttk.Label(o, text=rot).pack(side="left")
                self.v[k] = tk.StringVar()
                c = ttk.Combobox(o, textvariable=self.v[k], values=ops, state="readonly", width=w)
                c.pack(side="left", padx=(4, 10))
                if k == "modelo":
                    self.cb = c
                    c.bind("<<ComboboxSelected>>", lambda e: self.usar())
            m = ttk.Frame(self.corpo)
            m.pack(fill="x")
            self.txt = tk.Text(m, height=10, width=44, font=("Consolas", 10), relief="solid", bd=1, undo=True)
            self.txt.pack(side="left")
            self.campos = tk.Listbox(m, height=10, width=52, activestyle="none", font=("Segoe UI", 9))
            for k, r in CAMPOS_ERP.items():
                self.campos.insert("end", f"{k}   —   {r}")
            self.campos.pack(side="left", padx=10, fill="both", expand=True)
            self.campos.bind("<Double-1>", lambda e: self.txt.insert("insert", list(CAMPOS_ERP)[self.campos.curselection()[0]]))
            from ui_desktop import Dica
            Dica(self.campos, "Campos que existem nas notas. Dois cliques colocam o campo na linha do cursor.")
            b = ttk.Frame(self.btn.master)
            b.pack(side="left", padx=10)
            ttk.Button(b, text="Ver como fica", command=self.previa).pack(side="left")
            ttk.Button(b, text="Salvar modelo…", command=self.salvar_modelo).pack(side="left", padx=6)
            self.lbl = tk.Label(self.corpo, anchor="w", justify="left", fg="#1e3a5f", font=("Segoe UI", 9, "bold"), wraplength=1050)
            self.lbl.pack(fill="x", pady=4)
            self.res = ttk.Frame(self.corpo)
            self.res.pack(fill="both", expand=True)
            self.v["modelo"].set(list(MODELOS_ERP)[0])
            self.usar()

        def usar(self):
            por, sep, d, dec, cols = {**MODELOS_ERP, **guardados.ler("modelos_erp", {})}[self.v["modelo"].get()]
            for k, x in (("por", por), ("sep", sep), ("data", d), ("dec", dec)):
                self.v[k].set(x)
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", cols)

        def salvar_modelo(self):
            n = simpledialog.askstring(TITULO, "Nome do modelo:", parent=self)
            if not n:
                return
            try:
                ler_colunas(self.txt.get("1.0", "end"))
            except ErroFuncao as e:
                messagebox.showwarning(TITULO, str(e))
                return
            g = [self.v["por"].get(), self.v["sep"].get(), self.v["data"].get(), self.v["dec"].get(), self.txt.get("1.0", "end").strip()]
            guardados.mudar("modelos_erp", lambda d: d.__setitem__(n.strip(), g), {})
            self.cb.configure(values=list({**MODELOS_ERP, **guardados.ler("modelos_erp", {})}))
            self.v["modelo"].set(n.strip())
            status.set(f"Modelo «{n}» salvo.")

        def _pronto(self):
            if not self.lista.caminhos:
                raise ErroFuncao("Adicione as notas primeiro.")
            return list(self.lista.caminhos), self.v["por"].get(), ler_colunas(self.txt.get("1.0", "end"))

        def previa(self):
            try:
                arqs, por, cols = self._pronto()
            except ErroFuncao as e:
                messagebox.showwarning(TITULO, str(e))
                return

            def fim(r):
                linhas, erros = r
                for w in self.res.winfo_children():
                    w.destroy()
                ab = Aba("", [c for c, _ in cols], [[l.get(k) if not k.startswith('"') else k.strip('"') for _, k in cols]
                                                    for l in linhas])
                F.encher(F.arvore(self.res, ab.colunas, altura=6), ab)
                self.lbl.configure(text=f"{len(linhas)} linha(s)." + ("  Avisos: " + "; ".join(erros[:4]) if erros else ""))
                status.set("Confira as colunas com o modelo do seu sistema.")
            self.rodar("Lendo as notas…", lambda: linhas_erp(arqs, por), fim)

        def _acionar(self):
            try:
                arqs, por, cols = self._pronto()
            except ErroFuncao as e:
                messagebox.showwarning(TITULO, str(e))
                return
            d = filedialog.asksaveasfilename(title="Salvar arquivo de importação", defaultextension=".csv",
                                             initialfile="importar.csv", filetypes=[("CSV", "*.csv"), ("Excel", "*.xlsx")])
            if not d:
                return
            sep = {"TAB": "\t"}.get(self.v["sep"].get(), self.v["sep"].get())
            fd, dec = self.v["data"].get(), self.v["dec"].get()

            def fazer(x):
                linhas, erros = linhas_erp(arqs, por)
                if not linhas:
                    raise ErroFuncao("Nenhuma nota pôde ser lida:\n" + "\n".join(erros[:5]))
                return gerar_erp(x, linhas, cols, sep, fd, dec) + ("\n\nAvisos:\n" + "\n".join(erros[:6]) if erros else "")
            self.salvar_um("Gerando…", d, fazer)
    assert dois_arquivos
    return PaginaERP()
