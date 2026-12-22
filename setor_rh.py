"""Administrativo e RH: folha × ponto, holerites em lote e assinatura digital em lote."""
from __future__ import annotations

import os
import re

import ferramenta_simples as F
import leitura
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado
from leitura import hora_txt


# ============================================================================ 11. folha × ponto
CAMPOS_RH = {"nome": ["nome", "funcionario", "colaborador", "empregado"], "matricula": ["matricula", "registro", "chapa", "codigo"],
             "extras": ["horas extras", "hora extra", "extras", "he 50%", "he"], "faltas": ["faltas", "horas de falta", "atrasos", "ausencias"],
             "noturno": ["adicional noturno", "horas noturnas", "noturno"],
             "horas": ["horas trabalhadas", "total de horas", "horas normais", "trabalhadas", "horas", "total"]}
ROT = {"horas": "Horas trabalhadas", "extras": "Horas extras", "faltas": "Faltas", "noturno": "Noturno"}


def _pessoas(caminho: str, rot: str) -> tuple[dict, set]:
    out: dict[str, dict] = {}
    campos = set()
    for l in leitura.tabela(caminho, CAMPOS_RH, (), ("nome", "matricula")):
        nome = str(l.get("nome") or "").strip()
        mat = leitura.digitos(str(l.get("matricula") or "").removesuffix(".0")).lstrip("0")
        if not nome and not mat or leitura.norm(nome).startswith(("total", "subtotal")):
            continue
        k = mat or leitura.norm(nome)
        p = out.setdefault(k, {"nome": nome, "mat": mat, "n": 0})
        p["n"] += 1
        for c in ROT:
            if c in l:
                campos.add(c)
                h = leitura.horas(l[c])
                if h is not None:
                    p[c] = p.get(c, 0) + h           # folha de ponto diária: soma os dias
    if not out:
        raise ErroFuncao(f"Não encontrei funcionários em {rot}.")
    return out, campos


def folha_ponto(v: dict) -> Resultado:
    folha, cf = _pessoas(v["folha"], "folha")
    ponto, cp = _pessoas(v["ponto"], "ponto")
    comuns = [c for c in ROT if c in cf and c in cp]
    if not comuns:
        raise ErroFuncao("As duas planilhas precisam ter pelo menos uma coluna em comum: horas trabalhadas, horas extras, faltas ou "
                         f"adicional noturno.\nFolha tem: {', '.join(ROT[c] for c in cf) or 'nenhuma'}.\n"
                         f"Ponto tem: {', '.join(ROT[c] for c in cp) or 'nenhuma'}.")
    tol = v["tolerancia"] / 60
    pares, livres = [], dict(ponto)
    for k, a in folha.items():
        b = livres.pop(k, None)
        if b is None:
            kk = next((x for x, y in livres.items() if y["nome"] and leitura.norm(y["nome"]) == leitura.norm(a["nome"])
                       and not (y["mat"] and a["mat"])), None)
            b = livres.pop(kk) if kk else None
        pares.append((a, b))
    pares += [(None, b) for b in livres.values()]
    cols = ["Matrícula", "Funcionário"]
    for c in comuns:
        cols += [f"{ROT[c]}: folha", f"{ROT[c]}: ponto", "Diferença"]
    ab = Aba("Folha × ponto", cols + ["Situação"], [])
    prob = 0
    difs = dict.fromkeys(comuns, 0.0)
    for a, b in sorted(pares, key=lambda t: (t[0] or t[1])["nome"]):
        l, obs = [(a or b)["mat"], (a or b)["nome"] or (b or {}).get("nome", "")], []
        for c in comuns:
            x, y = (a or {}).get(c, 0.0 if a else None), (b or {}).get(c, 0.0 if b else None)
            d = x - y if x is not None and y is not None else None
            l += [hora_txt(x), hora_txt(y), hora_txt(d) if d and abs(d) > 1 / 120 else ""]
            if d is not None and abs(d) > tol + 1e-6:
                obs.append(f"{ROT[c]}: folha {'paga' if c != 'faltas' else 'desconta'} {hora_txt(abs(d))} a {'mais' if d > 0 else 'menos'}")
                difs[c] += d
        if a is None:
            obs.append("Bateu ponto, mas não está na folha")
        if b is None:
            obs.append("Está na folha, mas não tem ponto")
        prob += bool(obs)
        ab.add(l + ["; ".join(obs) or "OK"], "erro" if obs else "ok")
    r = f"{len(pares)} funcionário(s): {len(pares) - prob} certos, {prob} com diferença. Comparado: {', '.join(ROT[c].lower() for c in comuns)}."
    r += "".join(f"\n{ROT[c]}: diferença total de {hora_txt(d)} horas." for c, d in difs.items() if abs(d) > 1 / 120)
    return Resultado(r, [ab], problemas=prob)


# ============================================================================ 12. holerites em lote
_RE_NOME = [re.compile(r"(?im)^\s*(?:nome(?:\s+do)?(?:\s+(?:funcion[áa]rio|empregado|colaborador|trabalhador))?|funcion[áa]rio|empregado|"
                       r"colaborador)\s*[:\-]?\s+(?:\d+\s*[-–]?\s*)?([A-ZÀ-Ú][A-Za-zÀ-ú.' ]{5,60})"),
            re.compile(r"(?im)^\s*(?:nome(?:\s+do\s+\w+)?|funcion[áa]rio)\s*:?\s*\n\s*(?:\d+\s*[-–]?\s*)?([A-ZÀ-Ú][A-Za-zÀ-ú.' ]{5,60})")]


def _nome_na_pagina(txt: str) -> str:
    for rx in _RE_NOME:
        m = rx.search(txt)
        if m:
            n = re.split(r"\s{2,}|\bCPF\b|\bCargo\b|\bCBO\b|\bFun[çc][ãa]o\b", m.group(1))[0].strip(" .-")
            if len(n.split()) >= 2:
                return n
    return ""


def holerites(v: dict) -> Resultado:
    import dados
    import pymupdf
    lista = []
    if v.get("lista"):
        for l in leitura.tabela(v["lista"], {"nome": CAMPOS_RH["nome"], "cpf": ["cpf"]}, ("nome", "cpf")):
            c = leitura.digitos(str(l["cpf"] or "").removesuffix(".0")).zfill(11)
            if l["nome"] and c.strip("0"):
                lista.append((leitura.norm(l["nome"]), str(l["nome"]).strip(), c))
    grupos: list[dict] = []
    with pymupdf.open(dados.texto_pdf(v["pdf"])) as txtdoc, pymupdf.open(v["pdf"]) as doc:
        if doc.needs_pass:
            raise ErroFuncao("O PDF dos holerites tem senha. Desbloqueie antes.")
        for pg in txtdoc:
            t = pg.get_text(sort=True)
            plano = leitura.norm(t)
            cpfs = [leitura.digitos(m.group(1)) for m in dados._RE_CPF.finditer(t) if dados.cpf_valido(m.group(1))]
            nome, cpf = "", next(iter(dict.fromkeys(cpfs)), "")
            achou = next((x for x in sorted(lista, key=lambda x: -len(x[0])) if x[0] in plano or (cpf and x[2] == cpf)), None)
            if achou:
                nome, cpf = achou[1], achou[2]
            nome = nome or _nome_na_pagina(t)
            chave = cpf or leitura.norm(nome)
            ult = grupos[-1] if grupos else None
            if ult and (not chave or chave == ult["chave"] or (nome and leitura.norm(nome) == leitura.norm(ult["nome"]))):
                ult["pgs"].append(pg.number)            # continuação, ou 2ª via do mesmo funcionário
                ult["cpf"] = ult["cpf"] or cpf
            else:
                grupos.append({"chave": chave, "nome": nome, "cpf": cpf, "pgs": [pg.number]})
        junto: dict[str, dict] = {}
        for g in grupos:
            if g["chave"] and g["chave"] in junto:
                junto[g["chave"]]["pgs"] += g["pgs"]
            else:
                junto[g["chave"] or f"?{g['pgs'][0]}"] = g
        ab = Aba("Holerites", ["Funcionário", "CPF", "Páginas", "Arquivo", "Senha", "Situação"], [])
        feitos, prob, usados = [], 0, set()
        os.makedirs(v["saida"], exist_ok=True)
        for g in junto.values():
            senha = {"CPF completo (só números)": g["cpf"], "6 primeiros números do CPF": g["cpf"][:6]}.get(v["senha"], "")
            quer = v["senha"] != "Sem senha"
            pags = ", ".join(str(p + 1) for p in g["pgs"])
            mascara = f"***.{g['cpf'][3:6]}.{g['cpf'][6:9]}-**" if g["cpf"] else ""
            if not g["nome"] or quer and not senha:
                prob += 1
                ab.add([g["nome"] or "(nome não encontrado)", mascara, pags, "", "", "NÃO gerado: " + (
                    "não achei o nome" if not g["nome"] else "sem CPF para a senha. Informe a lista de funcionários")], "erro")
                continue
            base = re.sub(r'[<>:"/\\|?*]+', " ", f"{g['nome']} - {v['competencia']}".strip(" -").replace("/", "-")).strip()
            nome, k = base + ".pdf", 2
            while nome.lower() in usados:
                nome, k = f"{base} ({k}).pdf", k + 1
            usados.add(nome.lower())
            novo = pymupdf.open()
            for p in g["pgs"]:
                novo.insert_pdf(doc, from_page=p, to_page=p)
            novo.set_metadata({"title": base})
            destino = os.path.join(v["saida"], nome)
            extra = {}
            if quer:
                import secrets
                extra = {"encryption": pymupdf.PDF_ENCRYPT_AES_256, "user_pw": senha, "owner_pw": secrets.token_urlsafe(16),
                         "permissions": pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ | pymupdf.PDF_PERM_ACCESSIBILITY}
            novo.save(destino, garbage=3, deflate=True, **extra)
            novo.close()
            feitos.append(destino)
            ab.add([g["nome"], mascara, pags, nome, v["senha"].lower() if quer else "sem senha", "OK"], "ok")
        total = doc.page_count
    r = f"{len(feitos)} arquivo(s) criados a partir de {total} página(s)."
    if prob:
        r += f"\n{prob} funcionário(s) sem arquivo: veja as linhas vermelhas."
    if lista:
        feitos_n = {leitura.norm(l[0]) for l in ab.linhas}
        falta = [n for k, n, _ in lista if k not in feitos_n]
        if falta:
            r += f"\nEstão na lista, mas não têm holerite neste PDF: {', '.join(falta[:8])}{'…' if len(falta) > 8 else ''}."
    return Resultado(r, [ab], feitos, problemas=prob)


# ============================================================================ 13. assinatura em lote
def assinar_lote(v: dict) -> Resultado:
    import assinatura_digital as AD
    thumb = None
    if v["certificado"]:
        thumb = v["certificado"].rsplit("|", 1)[-1].strip()
    elif not v["pfx"]:
        raise ErroFuncao("Escolha um certificado do Windows (clique em «Procurar certificados») ou um arquivo .pfx.")
    info = AD.info_certificado(v["pfx"], v["senha"], thumb)
    if info["vencido"]:
        raise ErroFuncao(f"O certificado venceu em {info['valido_ate']}.")
    os.makedirs(v["saida"], exist_ok=True)
    ab = Aba("Assinados", ["Arquivo", "Resultado", "Detalhe"], [])
    feitos, usados = [], set()
    for a in v["arquivos"]:
        base = os.path.splitext(os.path.basename(a))[0]
        nome, k = f"{base}_assinado.pdf", 2
        while nome.lower() in usados:
            nome, k = f"{base}_assinado ({k}).pdf", k + 1
        usados.add(nome.lower())
        d = os.path.join(v["saida"], nome)
        try:
            AD.assinar(a, d, v["pfx"], v["senha"], v["visivel"], -1 if v["pagina"] == "Última" else 0, v["posicao"].lower(),
                       v["motivo"], v["local"], thumb)
            ok = AD.verificar(d)
            if not ok or not ok[-1].integra:
                raise ErroFuncao("a verificação depois de assinar falhou")
            feitos.append(d)
            ab.add([os.path.basename(a), "Assinado", nome], "ok")
        except Exception as e:  # noqa: BLE001
            if os.path.exists(d):
                os.remove(d)
            ab.add([os.path.basename(a), "NÃO assinado", str(e).splitlines()[0]], "erro")
    falhou = len(v["arquivos"]) - len(feitos)
    return Resultado(f"{len(feitos)} de {len(v['arquivos'])} documento(s) assinados por {info['titular']}."
                     + (f"\n{falhou} não foram assinados: veja o motivo na tabela." if falhou else ""), [ab], feitos, problemas=falhou)


def procurar_certificados(pag) -> None:
    import assinatura_digital as AD

    def fim(cs):
        from tkinter import messagebox
        w = pag.widgets["certificado"]
        ops = [f"{c['titular'].split(':')[0]} — até {c['valido_ate']} | {c['thumbprint']}" for c in cs]
        w.configure(values=[""] + ops, width=60)
        if ops:
            pag.vars["certificado"].set(ops[0])
        else:
            messagebox.showinfo("Certificados", "Nenhum certificado encontrado no Windows. Se for token ou cartão, conecte e instale o "
                                "programa dele; se for arquivo, escolha o .pfx.")
    pag.rodar("Procurando certificados no Windows…", AD.certificados_windows, fim)


F_FOL = Ferr("folha_ponto", "Compara as horas da folha de pagamento com as do ponto, funcionário por funcionário, antes de fechar o mês.",
             ["Escolha a planilha da folha e a do ponto (Excel, CSV ou PDF com tabela).", "Clique em Comparar horas.",
              "Corrija as linhas vermelhas antes de pagar."], "Comparar horas", [
                 C("arquivo", "folha", "Folha de pagamento:", "Precisa ter nome ou matrícula e pelo menos uma destas colunas: horas "
                   "trabalhadas, horas extras, faltas ou adicional noturno.", tipos=F.T_PLAN, obrigatorio=True),
                 C("arquivo", "ponto", "Relatório do ponto:", "Pode ter uma linha por funcionário ou uma por dia: o app soma os dias.",
                   tipos=F.T_PLAN, obrigatorio=True),
                 C("numero", "tolerancia", "Tolerância (minutos):", "Diferenças até este tamanho são aceitas.", 10, maximo=600)],
             folha_ponto, ["Aceita horas como 176:30, 176h30 ou 176,5.", "O cruzamento é pela matrícula; sem ela, pelo nome igual."],
             "folha_x_ponto", "Folha × ponto")
F_HOL = Ferr("holerites", "Separa o PDF com os holerites de todos em um arquivo por pessoa, já com senha.",
             ["Escolha o PDF único que o contador enviou.", "Se os holerites não mostram o CPF, escolha uma planilha com nome e CPF.",
              "Escolha a senha e a pasta, e clique em Separar holerites."], "Separar holerites", [
                 C("arquivo", "pdf", "PDF com todos os holerites:", "Um arquivo com várias páginas, uma ou mais por funcionário.",
                   tipos=F.T_PDF, obrigatorio=True),
                 C("arquivo", "lista", "Lista de funcionários (opcional):", "Planilha com as colunas Nome e CPF. Ajuda a acertar o nome e "
                   "é necessária quando o holerite não traz o CPF.", tipos=F.T_PLAN),
                 C("pasta", "saida", "Salvar na pasta:", "Onde ficarão os arquivos individuais.", obrigatorio=True),
                 C("escolha", "senha", "Senha de cada arquivo:", "O funcionário digita esta senha para abrir.", "CPF completo (só números)",
                   opcoes=["CPF completo (só números)", "6 primeiros números do CPF", "Sem senha"], largura=27),
                 C("texto", "competencia", "Mês (vai no nome do arquivo):", "Exemplo: 11-2026.", largura=12)],
             holerites, ["Página sem nome nem CPF é tratada como continuação do funcionário anterior.",
                         "Confira a coluna Páginas antes de enviar: holerite é dado pessoal.",
                         "Sem o CPF, o arquivo não é criado sem senha por engano: a linha fica vermelha."], "holerites")
F_ASS = Ferr("assinar_lote", "Assina vários PDFs de uma vez com certificado digital ICP-Brasil (A1 ou A3).",
             ["Adicione os PDFs.", "Clique em «Procurar certificados» para usar o do Windows ou token, ou escolha o arquivo .pfx e digite a "
              "senha.", "Escolha a pasta e clique em Assinar todos."], "Assinar todos", [
                 C("arquivos", "arquivos", "PDFs para assinar:", "Contratos, recibos, relatórios…", tipos=F.T_PDF, obrigatorio=True,
                   altura=4),
                 C("escolha", "certificado", "Certificado do Windows:", "Certificados instalados ou no token. Clique antes em «Procurar "
                   "certificados».", "", opcoes=[], largura=50),
                 C("arquivo", "pfx", "Ou arquivo do certificado (.pfx):", "Certificado A1 em arquivo.", tipos=[("Certificado", "*.pfx *.p12")]),
                 C("senha", "senha", "Senha do arquivo:", "Só para o .pfx. Não é guardada pelo app.", largura=18),
                 C("pasta", "saida", "Salvar na pasta:", "Os assinados são arquivos novos, terminados em _assinado.", obrigatorio=True),
                 C("escolha", "pagina", "Carimbo na página:", "Onde aparece o carimbo com o nome e a data.", "Última",
                   opcoes=["Última", "Primeira"], largura=9),
                 C("escolha", "posicao", "Posição:", "Canto da página para o carimbo.", "Inferior direita", opcoes=[
                     "Inferior direita", "Inferior centro", "Inferior esquerda", "Superior direita", "Superior esquerda"], largura=17),
                 C("texto", "motivo", "Motivo (opcional):", "Exemplo: aprovação do contrato.", largura=24),
                 C("texto", "local", "Cidade (opcional):", "Fica registrada na assinatura.", largura=16),
                 C("marcar", "visivel", "Mostrar o carimbo na página", "Desmarcado, a assinatura continua válida, mas não aparece impressa.",
                   True)],
             assinar_lote, ["Com token A3, o programa do certificado pode pedir o PIN na primeira assinatura ou em cada uma.",
                            "Cada arquivo é verificado depois de assinado.", "Leia os documentos antes: assinatura digital tem valor legal."],
             "assinados", "Assinatura digital em lote",
             acoes=[("Procurar certificados", procurar_certificados, "Procura os certificados instalados no Windows e nos tokens "
                     "conectados.")])

tela_folha, tela_holerites, tela_assinar = map(F.tela, (F_FOL, F_HOL, F_ASS))
F_HOL.agendar = F_ASS.agendar = False
FERRS = [F_FOL, F_HOL, F_ASS]
AJUDA = F.ajuda(FERRS)
