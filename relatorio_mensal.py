"""Relatório do mês em PDF: conferências, economia, contas, reajustes, aprovações e vendas. Pode sair sozinho todo mês."""
from __future__ import annotations

import datetime as dt
import os

import config
import ferramenta_simples as F
import guardados
import notificacoes
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado, br


def montar(mes: str) -> Resultado:
    import setor_financeiro as SF
    ini, fim = SF.mes_de(mes)
    a, b = ini.isoformat(), fim.isoformat()

    def no_mes(t):
        return bool(t) and a <= str(t)[:10] <= b
    import historico
    import painel
    import vencimentos as V
    hist = [h for h in historico.listar() if no_mes(h.get("quando"))]
    abas, res = [], []
    por: dict[str, list] = {}
    for h in hist:
        e = por.setdefault(h.get("tipo", "?"), [0, 0, 0])
        e[0] += 1
        if h.get("problemas"):
            e[1] += 1
            e[2] += h["problemas"]
    abas.append(Aba("O que foi conferido", ["Tarefa", "Vezes", "Com problema", "Problemas achados"],
                    [[k, *v] for k, v in sorted(por.items(), key=lambda t: -t[1][0])]))
    res.append(f"{len(hist)} conferência(s) no mês, {sum(v[2] for v in por.values())} problema(s) encontrados.")
    ms, rk = painel.calcular(hist, a[:7], a[:7])
    if rk:
        mais = sum(l.a_mais for l in ms)
        abas.append(Aba("Fornecedores que cobraram a mais", ["Fornecedor", "Documentos", "Cobrado a mais (R$)", "Não entregue (R$)"], [
            [painel.nome_fornecedor(l), l.conferencias, float(l.a_mais), float(l.nao_entregue)] for l in rk[:15]]))
        res.append(f"Cobrança a mais encontrada: R$ {br(mais)}.")
    cs = [x for x in V.listar() if x["tipo"] != "lembrete"]
    pagas = [x for x in cs if x["tipo"] == "pagar" and no_mes(x["pago"])]
    receb = [x for x in cs if x["tipo"] == "receber" and no_mes(x["pago"])]
    venc = [x for x in cs if x["tipo"] == "pagar" and not x["pago"] and x["data"] <= min(b, dt.date.today().isoformat())]
    prox_f = V.somar_meses(fim, 1, 31)
    prox = [x for x in cs if not x["pago"] and b < x["data"] <= prox_f.isoformat()]
    if cs:
        s = lambda l, t=None: round(sum(x["valor"] or 0 for x in l if t is None or x["tipo"] == t), 2)  # noqa: E731
        abas.append(Aba("Contas", ["Grupo", "Quantidade", "Valor (R$)"], [
            ["Pagas no mês", len(pagas), s(pagas)], ["Recebidas no mês", len(receb), s(receb)],
            ["Vencidas e não pagas", len(venc), s(venc)],
            ["A pagar no mês seguinte", sum(x["tipo"] == "pagar" for x in prox), s(prox, "pagar")],
            ["A receber no mês seguinte", sum(x["tipo"] == "receber" for x in prox), s(prox, "receber")]],
            [None, None, "erro" if venc else None, None, None]))
        res.append(f"Contas pagas: R$ {br(s(pagas))}. Recebido: R$ {br(s(receb))}."
                   + (f" ATENÇÃO: R$ {br(s(venc))} vencidos sem baixa." if venc else ""))
        centro: dict[str, float] = {}
        for x in pagas:
            centro[x["centro"] or "(sem centro de custo)"] = centro.get(x["centro"] or "(sem centro de custo)", 0) + x["valor"]
        if len(centro) > 1:
            abas.append(Aba("Pago por centro de custo", ["Centro de custo", "Valor (R$)"],
                            [[k, round(v, 2)] for k, v in sorted(centro.items(), key=lambda t: -t[1])]))
    al = [x for x in guardados.ler("precos", {}).get("alertas", []) if no_mes(x["data"])]
    if al:
        abas.append(Aba("Reajustes de preço", ["Produto e fornecedor"], [[x["texto"]] for x in al[:40]]))
        res.append(f"{len(al)} produto(s) subiram de preço.")
    import aprovacoes
    ap = [p for p in aprovacoes.listar() if no_mes(p["quando"])]
    if ap:
        abas.append(Aba("Aprovações", ["Assunto", "Enviado por", "Valor (R$)", "Situação"],
                        [[p["assunto"], p["de"], p["valor"], aprovacoes.estado(p)] for p in ap]))
    import cadastros
    cl = cadastros.listar(cadastros.CADASTROS["clientes"])
    if cl:
        et: dict[str, list] = {}
        for x in cl:
            e = et.setdefault(x["situacao"], [0, 0.0])
            e[0] += 1
            e[1] += x.get("valor") or 0
        abas.append(Aba("Vendas em andamento (hoje)", ["Etapa", "Clientes", "Valor (R$)"], [[k, v[0], round(v[1], 2)] for k, v in et.items()]))
    gr = None
    if len(por) > 1:
        t = sorted(por.items(), key=lambda t: -t[1][0])[:10]
        gr = ("barras", [k[:24] for k, _ in t], [("Vezes", [v[0] for _, v in t])], f"Conferências em {mes}")
    return Resultado("\n".join(res), abas, grafico=gr)


def gerar_pdf(mes: str, pasta: str) -> str:
    import dois_arquivos
    import setor_financeiro as SF
    ini, _ = SF.mes_de(mes)
    r = montar(mes)
    os.makedirs(pasta, exist_ok=True)
    real, _ = dois_arquivos.gravar(lambda x: F.para_pdf(r, x, f"Relatório de {SF.MESES[ini.month - 1]} de {ini.year}"),
                                   os.path.join(pasta, f"relatorio_{ini:%Y-%m}.pdf"))
    return real


def preferencias() -> dict:
    return config.ler().get("relatorio_mensal") or {"ligado": False, "pasta": "", "email": "", "feito": ""}


def executar(v: dict) -> Resultado:
    if v.get("email") and "@" not in v["email"]:
        raise ErroFuncao("O e-mail está incompleto.")
    if v["auto"] and not v["pasta"]:
        raise ErroFuncao("Para o relatório sair sozinho, escolha a pasta onde ele será salvo.")
    p = preferencias()
    if v["auto"] and not p["ligado"]:
        p["feito"] = _mes_passado()          # começa a valer no próximo mês
    p.update(ligado=bool(v["auto"]), pasta=v["pasta"], email=v["email"])
    config.gravar(relatorio_mensal=p)
    r = montar(v["mes"])
    if v["pasta"]:
        r.arquivos = [gerar_pdf(v["mes"], v["pasta"])]
    r.resumo += "\nTodo começo de mês o relatório do mês anterior sai sozinho, com o app aberto." if v["auto"] else ""
    return r


def _mes_passado() -> str:
    import setor_financeiro as SF
    return SF.mes_passado()


def _verificar() -> list[dict]:
    p = preferencias()
    mes = _mes_passado()
    if not p.get("ligado") or not p.get("pasta") or p.get("feito") == mes:
        return []
    arq = gerar_pdf(mes, p["pasta"])
    p["feito"] = mes
    config.gravar(relatorio_mensal=p)
    txt = f"Salvo em {arq}"
    if p.get("email"):
        try:
            import correio
            correio.enviar_por(None, p["email"], f"Relatório de {mes}", f"Segue o relatório de {mes}, gerado pelo GoDocs.\n\n"
                               + montar(mes).resumo, [arq])
            txt += f" e enviado para {p['email']}"
        except Exception as e:  # noqa: BLE001
            txt += f". NÃO foi enviado por e-mail: {str(e).splitlines()[0]}"
    return [{"tipo": "relatorio", "titulo": f"Relatório de {mes} pronto", "texto": txt, "chave": "relatorio_mensal",
             "id_unico": f"relatorio:{mes}"}]


notificacoes.registrar_verificador("relatorio_mensal", _verificar)

F_REL = Ferr("relatorio_mensal", "Resume o mês num PDF: o que foi conferido, quanto foi cobrado a mais, contas pagas e vencidas, reajustes e "
             "aprovações.", ["Escreva o mês.", "Escolha a pasta se quiser salvar em PDF direto.", "Clique em Montar relatório."],
             "Montar relatório", [
                 C("texto", "mes", "Mês:", "No formato mês/ano, por exemplo 11/2026.", None, largura=9, obrigatorio=True),
                 C("pasta", "pasta", "Salvar o PDF em (opcional):", "Pasta onde o relatório é gravado.", preferencias()["pasta"]),
                 C("texto", "email", "Enviar também para o e-mail (opcional):", "Usa a conta conectada em «Correio». Só é enviado quando o "
                   "relatório sai sozinho.", preferencias()["email"], largura=34),
                 C("marcar", "auto", "Fazer isto sozinho todo começo de mês", "O app gera o relatório do mês anterior na primeira vez que for "
                   "aberto no mês novo e avisa no sino.", preferencias()["ligado"])],
             executar, ["O relatório usa o histórico do app: quanto mais a equipe usa as conferências, mais completo ele fica."],
             "relatorio_mensal")


def tela_relatorio(pai, status):
    p = preferencias()
    for c in F_REL.campos:
        c.padrao = {"mes": _mes_passado(), "pasta": p["pasta"], "email": p["email"], "auto": p["ligado"]}[c.chave]
    return F.tela(F_REL)(pai, status)


tela_relatorio.ferr = F_REL
F_REL.agendar = False
AJUDA = F.ajuda([F_REL])
