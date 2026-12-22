"""Pagamentos seguros: golpe do boleto/Pix trocado, arquivos CNAB do banco e certidões dos fornecedores.

- Conferir pagamentos: beneficiário do boleto ≠ emitente da nota; banco, conta ou chave Pix do fornecedor mudou.
- CNAB 240/400: lê remessa e retorno, confere totais, CPF/CNPJ, códigos de barras, repetidos e o que o banco rejeitou.
- Certidões: lê CND, FGTS, trabalhista, estadual, municipal e alvarás; guarda a validade e avisa antes de vencer.
"""
from __future__ import annotations

import datetime as dt
import os
import re

import cadastros as D
import ferramenta_simples as F
import guardados
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado

ARQ_CONHECIDOS = "dados_bancarios_conhecidos"


def _digs(t) -> str:
    return re.sub(r"\D", "", str(t or ""))


def _plano(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").lower()


# ================================================================== conferir pagamentos (29, 30)
_RE_CNPJ_CPF = re.compile(r"\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}|\d{3}\.\d{3}\.\d{3}-\d{2}")


def _beneficiario(texto: str) -> tuple[str, str]:
    """(nome, CNPJ/CPF) do beneficiário/cedente do boleto."""
    linhas = texto.splitlines()
    for i, l in enumerate(linhas):
        p = _plano(l)
        if "beneficiario" in p or "cedente" in p:
            if "sacador" in p and "beneficiario" not in p.split("sacador")[0]:
                continue
            trecho = " ".join(linhas[i:i + 3])
            depois = re.split(r"(?i)benefici[aá]rio(?:\s*final)?|cedente", trecho, maxsplit=1)[-1]
            m = _RE_CNPJ_CPF.search(depois)
            doc = m.group(0) if m else ""
            nome = depois[:m.start()] if m else depois
            nome = re.sub(r"(?i)\b(cnpj|cpf|ag[eê]ncia.*|c[oó]digo.*)\b.*$", "", nome)
            nome = " ".join(nome.replace(":", " ").replace("/", " ").split()).strip(" -–")
            return nome[:80], doc
    return "", ""


def _conhecidos() -> dict:
    return guardados.ler(ARQ_CONHECIDOS, {})


def _chave_forn(cnpj: str, nome: str) -> str:
    d = _digs(cnpj)
    return d[:8] if len(d) == 14 else (d or _plano(nome).strip())


def _guardar(chave: str, nome: str, **dados) -> None:
    def f(d):
        x = d.setdefault(chave, {"nome": nome, "bancos": [], "pix": [], "beneficiarios": []})
        x["nome"] = nome or x.get("nome", "")
        for campo, valor in dados.items():
            if valor and valor not in x.setdefault(campo, []):
                x[campo].append(valor)
        x["visto"] = dt.date.today().isoformat()
    guardados.mudar(ARQ_CONHECIDOS, f, {})


def _fornecedor_cadastrado(cnpj: str, nome: str) -> dict | None:
    d, n = _digs(cnpj), _plano(nome).strip()
    for x in D.listar(D.CADASTROS["fornecedores"]):
        if d and _digs(x.get("doc"))[:8] == d[:8]:
            return x
        if n and _plano(x.get("nome", "")).strip() == n:
            return x
    return None


def conferir_pagamentos(v: dict) -> Resultado:
    import classificar
    import fiscal
    import qrcodes
    docs = []
    for arq in v["arquivos"]:
        try:
            i = classificar.info(arq)
        except Exception as e:  # noqa: BLE001
            i = {"tipo": "Outro", "texto": "", "erro": str(e), "valor": None, "cnpj": "", "empresa": "", "numero": ""}
        i["arquivo"] = arq
        i["pix"] = []
        if arq.lower().endswith((".pdf", ".png", ".jpg", ".jpeg")):
            try:
                for _, t in qrcodes.ler_arquivo(arq):
                    p = qrcodes.analisar_pix(t)
                    if p:
                        i["pix"].append(p)
            except Exception:  # noqa: BLE001
                pass
        docs.append(i)
    notas = [d for d in docs if d["tipo"] == "Nota fiscal"]
    conh = _conhecidos()
    alertas = Aba("Alertas", ["Gravidade", "Documento", "O que foi visto", "Por que preocupa"], [])
    lista = Aba("Pagamentos", ["Documento", "Tipo", "Beneficiário", "CNPJ/CPF do beneficiário", "Banco", "Chave Pix", "Valor",
                               "Nota correspondente", "Situação"], [])
    graves = 0
    for d in docs:
        if d["tipo"] not in ("Boleto", "Comprovante de pagamento") and not d["pix"]:
            continue
        nome, doc_b = _beneficiario(d["texto"]) if d["tipo"] == "Boleto" else ("", "")
        if d["pix"]:
            nome = nome or d["pix"][0]["nome"]
        linhas = fiscal.boletos_do_texto(d["texto"]) if d["texto"] else []
        bol = fiscal.analisar_linha(linhas[0]) if linhas else None
        banco = bol.linha[:3] if bol and bol.tipo == "bancário" else ""
        valor = d.get("valor") if d.get("valor") is not None else (bol.valor if bol else None)
        pix = d["pix"][0]["chave"] if d["pix"] else ""
        # a nota deste pagamento (número citado, valor igual ou mesmo CNPJ)
        nota = None
        if notas:
            nota = max(notas, key=lambda n: classificar._pontos(dict(d, cnpj=doc_b or d.get("cnpj")), n))
            if classificar._pontos(dict(d, cnpj=doc_b or d.get("cnpj")), nota) < 2:
                nota = None
        forn_cnpj = (nota or {}).get("cnpj") or ""
        forn_nome = (nota or {}).get("empresa") or nome
        cad = _fornecedor_cadastrado(forn_cnpj or doc_b, forn_nome)
        if cad and not forn_cnpj:
            forn_cnpj = cad.get("doc") or ""
        problemas = []
        base = os.path.basename(d["arquivo"])
        if doc_b and forn_cnpj and _digs(doc_b)[:8] != _digs(forn_cnpj)[:8]:
            problemas.append(("ALTO", f"Beneficiário {nome or ''} ({doc_b})",
                              f"O boleto paga outra empresa, não o emitente da nota ({forn_cnpj}). Golpe comum: boleto adulterado."))
        elif nome and forn_nome and nota and not doc_b and _plano(nome).split()[:1] != _plano(forn_nome).split()[:1]:
            problemas.append(("MÉDIO", f"Beneficiário «{nome}»", f"O nome não parece com o emitente da nota («{forn_nome}»). Confira."))
        chave = _chave_forn(forn_cnpj or doc_b, forn_nome)
        antes = conh.get(chave, {})
        if banco and antes.get("bancos") and banco not in antes["bancos"]:
            ant = ", ".join(fiscal.BANCOS.get(b, b) for b in antes["bancos"])
            problemas.append(("ALTO", f"Banco do boleto: {fiscal.BANCOS.get(banco, banco)}",
                              f"Os boletos anteriores deste fornecedor eram de {ant}. Ligue para o fornecedor (num telefone que você já "
                              "tinha) antes de pagar."))
        pix_cad = (cad or {}).get("pix") or ""
        conhecidas = set(antes.get("pix", [])) | ({pix_cad} if pix_cad else set())
        if pix and conhecidas and pix not in conhecidas:
            problemas.append(("ALTO", f"Chave Pix: {pix}", f"Diferente da chave conhecida ({', '.join(sorted(conhecidas))})."))
        if d["pix"] and not d["pix"][0].get("valido", True):
            problemas.append(("ALTO", "Pix copia e cola com dígito errado", "O código foi alterado ou está corrompido."))
        if bol and bol.problemas:
            problemas.append(("ALTO", "Linha digitável inválida", "; ".join(bol.problemas)))
        if nota and valor is not None and nota.get("valor") is not None and abs(valor - nota["valor"]) >= 0.01:
            problemas.append(("MÉDIO", f"Valor R$ {F.br(valor)}", f"A nota é de R$ {F.br(nota['valor'])}."))
        for g, visto, porque in problemas:
            alertas.add([g, base, visto, porque], "erro" if g == "ALTO" else "aviso")
            graves += g == "ALTO"
        novo = not antes and (banco or pix)
        lista.add([base, d["tipo"], nome, doc_b, fiscal.BANCOS.get(banco, banco), pix, valor, os.path.basename((nota or {}).get("arquivo", "")),
                   "ATENÇÃO" if problemas else ("Primeira vez: dados guardados" if novo else "OK")],
                  "erro" if any(p[0] == "ALTO" for p in problemas) else "aviso" if problemas else "ok")
        if v.get("guardar", True) and (not problemas or v.get("confirmo")):
            _guardar(chave, forn_nome, bancos=banco, pix=pix, beneficiarios=_digs(doc_b))
    if not lista.linhas:
        raise ErroFuncao("Não encontrei boletos, comprovantes nem QR Codes Pix entre os arquivos.")
    resumo = (f"{len(lista.linhas)} pagamentos conferidos • {graves} alertas graves" + (" — NÃO pague antes de confirmar com o fornecedor "
              "por telefone." if graves else " • nada suspeito encontrado."))
    return Resultado(resumo, [alertas, lista] if alertas.linhas else [lista], problemas=len(alertas.linhas))


# ================================================================== CNAB (9)
OCORR_240 = {"00": "Crédito ou débito efetuado", "BD": "Incluído com sucesso", "BE": "Incluído com alteração", "AA": "Controle inválido",
             "AB": "Tipo de operação inválido", "AE": "Data de pagamento inválida", "AG": "Agência/conta inválida",
             "AJ": "Tipo de movimento inválido", "AL": "Código do banco do favorecido inválido", "AM": "Agência do favorecido inválida",
             "AN": "Conta do favorecido inválida", "AP": "Data do lançamento inválida", "AR": "Valor do lançamento inválido",
             "BF": "Agendado", "BG": "Agendado com alteração", "HA": "Lote não aceito", "HD": "Saldo insuficiente",
             "HF": "Conta corrente da empresa com saldo insuficiente", "IA": "Favorecido inválido", "ZA": "Agência/conta do favorecido "
             "substituída", "TA": "Lote não aceito: totais com diferença", "YA": "Título não encontrado"}
OCORR_COBRANCA = {"02": "Entrada confirmada", "03": "Entrada rejeitada", "06": "Liquidação", "09": "Baixa", "10": "Baixa por instrução",
                  "12": "Abatimento concedido", "14": "Vencimento alterado", "17": "Liquidação após baixa", "28": "Débito de tarifas",
                  "30": "Alteração rejeitada"}


def _n(t: str, casas: int = 2) -> float:
    t = t.strip()
    return int(t) / 10 ** casas if t.isdigit() else 0.0


def _data8(t: str) -> dt.date | None:
    t = t.strip()
    try:
        return dt.datetime.strptime(t, "%d%m%Y").date() if len(t) == 8 and t.isdigit() and t != "00000000" else None
    except ValueError:
        return None


def _data6(t: str) -> dt.date | None:
    t = t.strip()
    try:
        return dt.datetime.strptime(t, "%d%m%y").date() if len(t) == 6 and t.isdigit() and t != "000000" else None
    except ValueError:
        return None


def _doc_ok(d: str) -> bool | None:
    import dados
    d = _digs(d).lstrip("0")
    if not d:
        return None
    if len(d) <= 11:
        return dados.cpf_valido(d.zfill(11))
    return dados.cnpj_valido(d.zfill(14))


def _barras_ok(b: str) -> bool:
    import fiscal
    b = _digs(b)
    return len(b) == 44 and fiscal._mod11_barras(b[:4] + b[5:]) == int(b[4])


def ler_cnab(caminho: str) -> dict:
    with open(caminho, "rb") as f:
        bruto = f.read()
    txt = bruto.decode("latin-1")
    linhas = [l for l in txt.replace("\r\n", "\n").replace("\r", "\n").split("\n") if l.strip()]
    if not linhas:
        raise ErroFuncao(f"«{os.path.basename(caminho)}» está vazio.")
    tam = len(linhas[0])
    problemas = [f"Linha {i + 1} tem {len(l)} caracteres (esperado {tam})" for i, l in enumerate(linhas) if len(l) != tam][:20]
    if tam == 240:
        return _cnab240(linhas, problemas)
    if tam == 400:
        return _cnab400(linhas, problemas)
    raise ErroFuncao(f"«{os.path.basename(caminho)}» não parece um arquivo CNAB (linhas com {tam} caracteres; esperado 240 ou 400).")


def _cnab240(linhas: list[str], problemas: list[str]) -> dict:
    h = linhas[0]
    out = {"layout": "CNAB 240", "banco": h[0:3], "empresa": h[72:102].strip(), "tipo": "Retorno" if h[142:143] == "2" else "Remessa",
           "titulos": [], "problemas": problemas}
    atual = None
    soma_lotes = 0.0
    for i, l in enumerate(linhas, 1):
        reg, seg = l[7:8], l[13:14]
        if reg == "3" and seg in "AJPT":
            atual = {"linha": i, "segmento": seg, "nome": "", "doc": "", "valor": 0.0, "data": None, "seu": "", "nosso": "", "barras": "",
                     "banco_fav": "", "agencia": "", "conta": "", "ocorrencia": "", "valor_pago": None}
            if seg == "A":
                atual.update(banco_fav=l[20:23], agencia=l[23:28].lstrip("0"), conta=l[29:41].lstrip("0") + "-" + l[41:42].strip(),
                             nome=l[43:73].strip(), seu=l[73:93].strip(), data=_data8(l[93:101]), valor=_n(l[119:134]),
                             nosso=l[134:154].strip(), ocorrencia=l[230:240].strip())
            elif seg == "J":
                atual.update(barras=l[17:61], nome=l[61:91].strip(), data=_data8(l[91:99]), valor=_n(l[99:114]), seu=l[182:202].strip(),
                             ocorrencia=l[230:240].strip())
                vp = _n(l[152:167])
                atual["valor_pago"] = vp or None
            elif seg == "P":
                atual.update(nosso=l[37:57].strip(), seu=l[62:77].strip(), data=_data8(l[77:85]), valor=_n(l[85:100]),
                             ocorrencia=l[15:17])
            elif seg == "T":
                atual.update(ocorrencia=l[15:17], nosso=l[37:57].strip(), seu=l[58:73].strip(), data=_data8(l[73:81]),
                             valor=_n(l[81:96]), doc=l[132:148].strip(), nome=l[148:188].strip())
            out["titulos"].append(atual)
        elif reg == "3" and atual is not None:
            if seg == "B":
                atual["doc"] = l[18:32]
            elif seg == "Q":
                atual.update(doc=l[18:33], nome=l[33:73].strip())
            elif seg == "U":
                atual["valor_pago"] = _n(l[77:92]) or None
                atual["data_ocorrencia"] = _data8(l[137:145])
        elif reg == "5":
            n_reg = int(l[17:23]) if l[17:23].strip().isdigit() else None
            soma = _n(l[23:41])
            soma_lotes += soma
            lote = l[3:7]
            reg_lote = sum(1 for x in linhas if x[3:7] == lote and x[7:8] in "135")
            if n_reg is not None and n_reg != reg_lote:
                problemas.append(f"Lote {lote}: trailer diz {n_reg} registros, mas há {reg_lote}")
            tot = sum(t["valor"] for t in out["titulos"] if linhas[t["linha"] - 1][3:7] == lote and t["segmento"] in "AJ")
            if soma and abs(soma - tot) > 0.005:
                problemas.append(f"Lote {lote}: total no trailer R$ {F.br(soma)} ≠ soma dos pagamentos R$ {F.br(tot)}")
        elif reg == "9":
            n = int(l[23:29]) if l[23:29].strip().isdigit() else None
            if n is not None and n != len(linhas):
                problemas.append(f"Trailer do arquivo diz {n} registros, mas há {len(linhas)}")
    return out


def _cnab400(linhas: list[str], problemas: list[str]) -> dict:
    h = linhas[0]
    out = {"layout": "CNAB 400 (cobrança)", "banco": h[76:79], "empresa": h[46:76].strip(),
           "tipo": "Retorno" if h[1:2] == "2" else "Remessa", "titulos": [], "problemas": problemas}
    for i, l in enumerate(linhas, 1):
        if l[0:1] != "1":
            continue
        if out["tipo"] == "Retorno":
            t = {"linha": i, "segmento": "1", "ocorrencia": l[108:110], "seu": l[116:126].strip(), "data": _data6(l[146:152]),
                 "valor": _n(l[152:165]), "valor_pago": _n(l[253:266]) or None, "nosso": l[70:82].strip(), "nome": "", "doc": "",
                 "barras": "", "banco_fav": ""}
        else:
            t = {"linha": i, "segmento": "1", "ocorrencia": l[108:110], "seu": l[110:120].strip(), "data": _data6(l[120:126]),
                 "valor": _n(l[126:139]), "nosso": l[70:82].strip(), "doc": l[220:234], "nome": l[234:274].strip(), "barras": "",
                 "banco_fav": "", "valor_pago": None}
        out["titulos"].append(t)
    tr = linhas[-1]
    if tr[0:1] == "9":
        seq = tr[394:400]
        if seq.isdigit() and int(seq) != len(linhas):
            problemas.append(f"Último registro tem sequência {int(seq)}, mas o arquivo tem {len(linhas)} linhas")
    else:
        problemas.append("Falta o registro final (trailer «9»)")
    return out


def cnab(v: dict) -> Resultado:
    import fiscal
    rem = ler_cnab(v["remessa"])
    ret = ler_cnab(v["retorno"]) if v.get("retorno") else None
    hoje = dt.date.today()
    a = Aba("Títulos e pagamentos", ["Linha", "Seu número", "Nosso número", "Favorecido/pagador", "CPF/CNPJ", "Banco/agência/conta",
                                     "Vencimento/pagamento", "Valor", "Situação"], [])
    vistos = {}
    for t in rem["titulos"]:
        sit = []
        ok_doc = _doc_ok(t["doc"])
        if ok_doc is False:
            sit.append("CPF/CNPJ inválido")
        if t["segmento"] == "J" and not _barras_ok(t["barras"]):
            sit.append("código de barras inválido")
        if t["valor"] <= 0:
            sit.append("valor zerado")
        if t["data"] and t["data"] < hoje and rem["tipo"] == "Remessa":
            sit.append("data já passou")
        k = (t["seu"], round(t["valor"], 2)) if t["seu"] else (t["nome"], round(t["valor"], 2), t["data"])
        if k in vistos:
            sit.append(f"repetido (igual à linha {vistos[k]})")
        vistos.setdefault(k, t["linha"])
        if t.get("banco_fav"):
            cad = _fornecedor_cadastrado(t["doc"], t["nome"])
            conh = _conhecidos().get(_chave_forn(t["doc"], t["nome"]), {})
            conta = f"{t['banco_fav']}/{t['agencia']}/{t['conta']}"
            contas = set(conh.get("contas", [])) | ({(cad or {}).get("banco")} if (cad or {}).get("banco") else set())
            if contas and _digs(conta) not in {_digs(c) for c in contas}:
                sit.append(f"CONTA DIFERENTE da conhecida ({', '.join(sorted(contas))})")
            elif v.get("guardar", True):
                _guardar(_chave_forn(t["doc"], t["nome"]), t["nome"], contas=conta)
        bancoconta = (f"{fiscal.BANCOS.get(t['banco_fav'], t['banco_fav'])} ag {t['agencia']} cc {t['conta']}" if t.get("banco_fav")
                      else (fiscal.BANCOS.get(t["barras"][:3], "") if t["barras"] else ""))
        a.add([t["linha"], t["seu"], t["nosso"], t["nome"], _digs(t["doc"]).lstrip("0"), bancoconta, t["data"], t["valor"],
               "; ".join(sit) or "OK"], "erro" if sit else "ok")
    abas = [a]
    rejeitados = pagos_dif = faltam = 0
    if ret:
        b = Aba("Retorno do banco", ["Seu número", "Favorecido/pagador", "Valor enviado", "Valor pago", "Ocorrência", "Situação"], [])
        idx: dict[str, list] = {}
        for t in ret["titulos"]:
            idx.setdefault(t["seu"] or t["nosso"], []).append(t)
        for t in rem["titulos"]:
            fila = idx.get(t["seu"] or t["nosso"]) or []
            r = fila.pop(0) if fila else None
            if r is None:
                faltam += 1
                b.add([t["seu"], t["nome"], t["valor"], None, "", "Não veio no retorno"], "aviso")
                continue
            cods = [r["ocorrencia"][i:i + 2] for i in range(0, len(r["ocorrencia"]), 2)] if ret["layout"] == "CNAB 240" and \
                r["segmento"] in "AJ" else [r["ocorrencia"]]
            dic = OCORR_240 if ret["layout"] == "CNAB 240" and r["segmento"] in "AJ" else OCORR_COBRANCA
            texto = "; ".join(dic.get(c, f"código {c}") for c in cods if c.strip())
            ok_cods = {"00", "BD", "BE", "BF", "BG", "02", "06", "17"}
            rej = any(c.strip() and c not in ok_cods for c in cods)
            vp = r.get("valor_pago")
            dif = vp is not None and abs(vp - t["valor"]) >= 0.01 and not rej
            rejeitados += rej
            pagos_dif += dif
            b.add([t["seu"], t["nome"] or r["nome"], t["valor"], vp, texto,
                   "REJEITADO" if rej else (f"Pago com diferença de R$ {F.br(vp - t['valor'])}" if dif else "OK")],
                  "erro" if rej or dif else "ok")
        abas.append(b)
    pr = Aba("Conferência do arquivo", ["Item", "Resultado"], [])
    pr.add(["Layout", rem["layout"]])
    pr.add(["Tipo", rem["tipo"]])
    pr.add(["Banco", fiscal.BANCOS.get(rem["banco"], rem["banco"])])
    pr.add(["Empresa", rem["empresa"]])
    pr.add(["Títulos/pagamentos", len(rem["titulos"])])
    pr.add(["Valor total", sum(t["valor"] for t in rem["titulos"])])
    for p in rem["problemas"]:
        pr.add(["Problema", p], "erro")
    if ret:
        for p in ret["problemas"]:
            pr.add(["Problema no retorno", p], "erro")
    abas.append(pr)
    ruins = sum(1 for c in a.cores if c == "erro")
    resumo = (f"{rem['layout']} — {rem['tipo'].lower()} do {fiscal.BANCOS.get(rem['banco'], 'banco ' + rem['banco'])}: "
              f"{len(rem['titulos'])} títulos, R$ {F.br(sum(t['valor'] for t in rem['titulos']))} • {ruins} com problema"
              + (f" • {len(rem['problemas'])} problemas na estrutura" if rem["problemas"] else ""))
    if ret:
        resumo += f"\nRetorno: {rejeitados} rejeitados • {pagos_dif} pagos com valor diferente • {faltam} não vieram no retorno"
    return Resultado(resumo, abas, problemas=ruins + len(rem["problemas"]) + rejeitados + pagos_dif)


# ================================================================== certidões (10)
TIPOS_CERT = [("CND Federal", ("receita federal", "divida ativa da uniao", "tributos federais")),
              ("FGTS (CRF)", ("certificado de regularidade do fgts", "crf", "fgts")),
              ("Trabalhista (CNDT)", ("debitos trabalhistas", "cndt", "justica do trabalho")),
              ("Estadual", ("estadual", "secretaria da fazenda", "sefaz", "icms")),
              ("Municipal", ("municipal", "prefeitura", "tributos municipais", "iss")),
              ("Alvará", ("alvara",)), ("Licença ambiental", ("licenca ambiental",))]
_RE_VALIDADE = [re.compile(r"(?i)v[aá]lid[ao]\s*(?:at[eé]|por)?\s*:?\s*(\d{2}/\d{2}/\d{4})"),
                re.compile(r"(?i)validade\s*:?\s*(?:de\s*)?\d{2}/\d{2}/\d{4}\s*(?:a|at[eé])\s*(\d{2}/\d{2}/\d{4})"),
                re.compile(r"(?i)validade\s*:?\s*(\d{2}/\d{2}/\d{4})"),
                re.compile(r"(?i)vencimento\s*:?\s*(\d{2}/\d{2}/\d{4})")]


def ler_certidao(arquivo: str) -> dict:
    import classificar
    txt = "\n".join(classificar._texto_paginas(arquivo, 3))
    p = _plano(txt)
    tipo = next((t for t, ks in TIPOS_CERT if any(k in p for k in ks)), "Outra")
    validade = None
    for r in _RE_VALIDADE:
        m = r.search(txt)
        if m:
            try:
                validade = dt.datetime.strptime(m.group(1), "%d/%m/%Y").date()
                break
            except ValueError:
                pass
    emissao = None
    m = re.search(r"(?i)emitid[ao]\s*(?:em|no dia)?\s*:?\s*(\d{2}/\d{2}/\d{4})", txt)
    if m:
        try:
            emissao = dt.datetime.strptime(m.group(1), "%d/%m/%Y").date()
        except ValueError:
            pass
    if validade is None and emissao and tipo in ("CND Federal", "Trabalhista (CNDT)"):
        validade = emissao + dt.timedelta(days=180)
    m = _RE_CNPJ_CPF.search(txt)
    positiva = bool(re.search(r"(?i)certid[aã]o\s+positiva(?!\s+com\s+efeitos)", txt))
    efeitos = "efeitos de negativa" in p
    nome = ""
    mm = re.search(r"(?i)(?:nome|raz[aã]o social|empresa|contribuinte|empregador)\s*:?\s*([^\n]{3,90})", txt)
    if mm:
        nome = " ".join(mm.group(1).split()).strip(" :")
    return {"tipo": tipo, "validade": validade, "emissao": emissao, "cnpj": m.group(0) if m else "", "nome": nome,
            "resultado": "Positiva" if positiva else ("Positiva com efeitos de negativa" if efeitos else "Negativa/Regular")}


def certidoes(v: dict) -> Resultado:
    hoje = dt.date.today()
    dias = int(v.get("dias") or 15)
    a = Aba("Certidões", ["Arquivo", "Fornecedor", "CNPJ", "Tipo", "Resultado", "Emitida em", "Válida até", "Situação"], [])
    cad = D.CADASTROS["certidoes"]
    salvas = 0
    for arq in v["arquivos"]:
        try:
            c = ler_certidao(arq)
        except Exception as e:  # noqa: BLE001
            a.add([os.path.basename(arq), "", "", "", "", None, None, f"Não deu para ler: {e}"], "erro")
            continue
        forn = _fornecedor_cadastrado(c["cnpj"], c["nome"])
        nome = (forn or {}).get("nome") or c["nome"]
        if c["validade"] is None:
            sit, cor = "Validade não encontrada: confira", "aviso"
        elif c["validade"] < hoje:
            sit, cor = f"VENCIDA há {(hoje - c['validade']).days} dias", "erro"
        elif (c["validade"] - hoje).days <= dias:
            sit, cor = f"Vence em {(c['validade'] - hoje).days} dias", "aviso"
        else:
            sit, cor = "Válida", "ok"
        if c["resultado"] == "Positiva":
            sit, cor = "POSITIVA (há débitos)", "erro"
        a.add([os.path.basename(arq), nome, c["cnpj"], c["tipo"], c["resultado"], c["emissao"], c["validade"], sit], cor)
        if v.get("guardar", True):
            existentes = D.listar(cad)
            achou = next((x for x in existentes if _digs(x.get("cnpj")) == _digs(c["cnpj"]) and x.get("tipo") == c["tipo"]
                          and c["cnpj"]), None)
            reg = dict(achou or {}, fornecedor=nome or os.path.basename(arq), cnpj=c["cnpj"], tipo=c["tipo"],
                       validade=c["validade"].strftime("%d/%m/%Y") if c["validade"] else "",
                       emissao=c["emissao"].strftime("%d/%m/%Y") if c["emissao"] else "", arquivo=arq,
                       situacao="Positiva" if c["resultado"] == "Positiva" else ("Vencida" if c["validade"] and c["validade"] < hoje
                                                                                 else "Válida"))
            if achou:
                reg["criado"] = achou.get("criado")
            for k in ("validade", "emissao"):
                if not reg[k]:
                    reg.pop(k)
            D.salvar(cad, reg)
            salvas += 1
    venc = sum(1 for c in a.cores if c == "erro")
    perto = sum(1 for c in a.cores if c == "aviso")
    return Resultado(f"{len(a.linhas)} certidões lidas: {venc} vencidas ou positivas, {perto} vencendo ou a conferir"
                     + (f" • {salvas} guardadas em «Certidões» (o sino avisa antes de vencer)" if salvas else ""), [a], problemas=venc + perto)


def abrir_leitura(pagina, item=None):
    pagina._root().abrir("ler_certidoes")


T_DOCS = [("Documentos", "*.pdf *.png *.jpg *.jpeg *.xml")]
F_PAG = Ferr("conferir_pagamentos", "Antes de pagar: confere se o boleto ou o Pix vai mesmo para o fornecedor da nota. Avisa quando o "
             "beneficiário é outra empresa, quando o banco do boleto mudou e quando a chave Pix é diferente da conhecida.",
             ["Adicione as notas e os boletos/QR Codes Pix do pagamento (pode misturar).", "Clique em «Conferir antes de pagar».",
              "Alerta vermelho: ligue para o fornecedor num telefone que você já tinha, antes de pagar."], "Conferir antes de pagar", [
                 C("arquivos", "arquivos", "Notas, boletos e QR Codes:", "PDF, imagem ou XML.", obrigatorio=True, tipos=T_DOCS),
                 C("marcar", "guardar", "Guardar banco e Pix de quem está tudo certo (para comparar nas próximas)", "", True),
                 C("marcar", "confirmo", "Confirmei por telefone as mudanças: guardar mesmo com alerta", "", False)],
             conferir_pagamentos, ["Golpe comum: o boleto chega por e-mail adulterado, com outro beneficiário ou outro banco.",
                                   "Cadastre banco/conta e chave Pix em «Fornecedores» para o app comparar desde o primeiro pagamento."],
             "conferencia_pagamentos", "Conferir pagamentos")
F_CNAB = Ferr("cnab", "Lê os arquivos CNAB do banco (240 e 400): confere totais, CPF/CNPJ, códigos de barras, pagamentos repetidos e "
              "contas que mudaram. Com o retorno, mostra o que o banco rejeitou ou pagou com valor diferente.",
              ["Escolha o arquivo de remessa (o que vai para o banco).", "Se tiver, escolha o retorno (o que o banco devolveu).",
               "Clique em «Conferir CNAB»."], "Conferir CNAB", [
                  C("arquivo", "remessa", "Remessa (ou um retorno sozinho):", "Arquivo .rem, .txt ou .ret.", obrigatorio=True,
                    tipos=[("CNAB", "*.rem *.ret *.txt *.cnab *.*")]),
                  C("arquivo", "retorno", "Retorno do banco (opcional):", "Para cruzar com a remessa.", tipos=[("CNAB", "*.ret *.txt *.*")]),
                  C("marcar", "guardar", "Guardar as contas dos favorecidos para comparar nas próximas", "", True)],
              cnab, ["Pagamentos (segmentos A, B e J) e cobrança (P, Q, T e U) no CNAB 240; cobrança no CNAB 400.",
                     "Cada banco tem pequenas variações no CNAB 400: confira se os campos fazem sentido."], "conferencia_cnab", "CNAB")
F_CERT = Ferr("ler_certidoes", "Lê certidões de fornecedores (CND federal, FGTS, trabalhista, estadual, municipal, alvarás): tipo, "
              "validade e se é positiva. Guarda tudo em «Certidões» e o sino avisa antes de vencer.",
              ["Adicione os PDFs das certidões.", "Clique em «Ler certidões».", "Confira as vermelhas (vencidas ou positivas)."],
              "Ler certidões", [
                  C("arquivos", "arquivos", "Certidões (PDF):", "Baixadas dos sites oficiais ou escaneadas.", obrigatorio=True,
                    tipos=[("PDF", "*.pdf *.png *.jpg")]),
                  C("numero", "dias", "Avisar com quantos dias de antecedência:", "", 15, maximo=120),
                  C("marcar", "guardar", "Guardar em «Certidões de fornecedores»", "Atualiza a certidão do mesmo tipo e CNPJ.", True)],
              certidoes, ["Quando a certidão não traz a validade (algumas CND), o app considera 180 dias da emissão e avisa para conferir."],
              "certidoes_fornecedores", "Ler certidões")
FERRS = [F_PAG, F_CNAB, F_CERT]
tela_pagamentos, tela_cnab, tela_certidoes = map(F.tela, FERRS)
AJUDA = F.ajuda(FERRS)
