"""Cadastros simples por setor (clientes e funil, fornecedores, contratos, patrimônio, solicitações…), com avisos de prazo."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

import ferramenta_simples as F
import guardados
import leitura
import notificacoes
from ferramenta_simples import ErroFuncao


@dataclass
class K:
    """Campo do cadastro. tipo: texto, memo, valor, data, opcao, email, fone, doc, nota (1 a 5), numero"""
    chave: str
    rotulo: str
    tipo: str = "texto"
    opcoes: list | None = None
    lista: bool = True            # aparece na tabela
    ajuda: str = ""
    largura: int = 120
    obrigatorio: bool = False


@dataclass
class Cad:
    chave: str
    nome: str                     # plural
    um: str                       # singular
    para: str
    campos: list[K]
    situacao: str = ""            # campo "opcao" usado no quadro
    fim: tuple = ()               # situações encerradas (não avisam)
    prazo: str = ""               # campo data que gera aviso
    avisar: int = 5
    texto_prazo: str = ""         # ex.: "Contrato {quando}"
    dicas: list = field(default_factory=list)
    somar: str = ""               # campo valor somado no topo
    acoes: list = field(default_factory=list)   # [(rótulo, "modulo:funcao(pagina, item|None)", dica)]


CADASTROS = {c.chave: c for c in [
    Cad("clientes", "Clientes e vendas", "Cliente", "Acompanha cada cliente ou negócio, do primeiro contato até a venda, e lembra de "
        "retornar na data combinada.", [
            K("nome", "Cliente", obrigatorio=True, largura=190, ajuda="Nome da pessoa ou empresa."),
            K("situacao", "Etapa", "opcao", ["Novo contato", "Proposta enviada", "Negociando", "Vendido", "Perdido"],
              ajuda="Em que ponto está a venda. É a coluna do quadro."),
            K("valor", "Valor (R$)", "valor", ajuda="Valor do negócio ou da proposta."),
            K("retorno", "Retornar em", "data", ajuda="O sino do app avisa neste dia."),
            K("contato", "Falar com", ajuda="Nome de quem atende."), K("fone", "Telefone", "fone", ajuda="Telefone ou WhatsApp com DDD."),
            K("email", "E-mail", "email", largura=170, ajuda="E-mail do cliente."),
            K("doc", "CPF/CNPJ", "doc", lista=False, ajuda="O app confere se o número é válido."),
            K("responsavel", "Vendedor", ajuda="Quem cuida deste cliente."),
            K("origem", "Como chegou", "opcao", ["Indicação", "Instagram", "Site", "Feira", "Ligação", "Outro"], lista=False,
              ajuda="Ajuda o marketing a saber o que funciona."),
            K("obs", "Anotações", "memo", lista=False, ajuda="Histórico das conversas, preferências, objeções.")],
        "situacao", ("Vendido", "Perdido"), "retorno", 0, "Retornar para cliente: {quando}",
        ["No quadro, arraste o cartão de uma etapa para outra."], "valor"),
    Cad("fornecedores", "Fornecedores", "Fornecedor", "Guarda os fornecedores com contatos, condições e a sua avaliação.", [
        K("nome", "Fornecedor", obrigatorio=True, largura=190, ajuda="Razão social ou nome fantasia."),
        K("doc", "CNPJ/CPF", "doc", largura=135, ajuda="O app confere se o número é válido."),
        K("produtos", "O que fornece", largura=170, ajuda="Produtos ou serviços. A busca procura aqui também."),
        K("situacao", "Situação", "opcao", ["Homologado", "Em avaliação", "Bloqueado"], ajuda="Se a empresa pode comprar dele."),
        K("nota", "Avaliação", "nota", largura=80, ajuda="De 1 a 5: qualidade, prazo e atendimento."),
        K("prazo_pag", "Condição de pagamento", ajuda="Exemplo: 28/35 dias.", largura=140),
        K("entrega", "Entrega (dias)", "numero", ajuda="Prazo médio de entrega.", largura=90),
        K("contato", "Vendedor", ajuda="Com quem falar."), K("fone", "Telefone", "fone", ajuda="Com DDD."),
        K("email", "E-mail", "email", largura=170, ajuda="Para pedidos e cotações."),
        K("banco", "Banco/agência/conta", lista=False, ajuda="Ex.: 237/1234/56789-0. O app avisa se um pagamento for para outra conta."),
        K("pix", "Chave Pix", lista=False, ajuda="O app avisa se um QR Code Pix trouxer outra chave."),
        K("obs", "Anotações", "memo", lista=False, ajuda="Combinados, problemas, garantias.")], "situacao"),
    Cad("certidoes", "Certidões de fornecedores", "Certidão", "Guarda as certidões e alvarás dos fornecedores (CND, FGTS, trabalhista, "
        "estadual, municipal) e avisa antes de vencer.", [
            K("fornecedor", "Fornecedor", obrigatorio=True, largura=200, ajuda="Empresa da certidão."),
            K("tipo", "Tipo", "opcao", ["CND Federal", "FGTS (CRF)", "Trabalhista (CNDT)", "Estadual", "Municipal", "Alvará",
                                        "Licença ambiental", "Outra"], largura=140, ajuda="Qual certidão."),
            K("situacao", "Situação", "opcao", ["Válida", "Vencida", "Positiva", "Renovando"],
              ajuda="«Vencida» e «Positiva» pedem atenção antes de pagar."),
            K("cnpj", "CNPJ", "doc", largura=135, ajuda="CNPJ da certidão."),
            K("emissao", "Emitida em", "data", lista=False, ajuda="Data de emissão."),
            K("validade", "Válida até", "data", ajuda="O sino avisa 15 dias antes."),
            K("arquivo", "Arquivo", "arquivo", lista=False, ajuda="O PDF da certidão."),
            K("obs", "Anotações", "memo", lista=False, ajuda="Onde renovar, contato, observações.")],
        "situacao", ("Renovando",), "validade", 15, "Certidão vence {quando}",
        ["Use «Ler certidões (PDF)…» para cadastrar várias de uma vez, com a validade lida do documento."], "",
        [("Ler certidões (PDF)…", "pagamentos:abrir_leitura", "Lê os PDFs e preenche a validade sozinho")]),
    Cad("solicitacoes", "Solicitações de compra", "Solicitação", "Organiza os pedidos internos de compra, de quem pede até a entrega.", [
        K("item", "O que comprar", obrigatorio=True, largura=220, ajuda="Produto ou serviço, com quantidade."),
        K("situacao", "Etapa", "opcao", ["Pedido", "Cotando", "Aprovado", "Comprado", "Entregue", "Recusado"],
          ajuda="Em que ponto está a compra."), K("solicitante", "Quem pediu", ajuda="Pessoa que precisa do item."),
        K("setor", "Setor", ajuda="Setor que vai usar."), K("valor", "Valor estimado (R$)", "valor", ajuda="Valor aproximado."),
        K("urgencia", "Urgência", "opcao", ["Normal", "Alta", "Parou a operação"], ajuda="Ajuda a decidir a ordem."),
        K("precisa", "Preciso até", "data", ajuda="O sino avisa quando a data chegar perto."),
        K("fornecedor", "Fornecedor", ajuda="Escolhido na cotação."), K("obs", "Justificativa", "memo", lista=False, ajuda="Por que comprar.")],
        "situacao", ("Entregue", "Recusado"), "precisa", 3, "Compra necessária: {quando}", [], "valor"),
    Cad("contratos_vig", "Contratos e validades", "Contrato", "Controla vigência de contratos, seguros, alvarás, licenças e garantias, "
        "avisando antes de vencer.", [
            K("nome", "Contrato ou documento", obrigatorio=True, largura=210, ajuda="Exemplo: aluguel da loja, alvará, seguro do carro."),
            K("parte", "Com quem", largura=150, ajuda="Empresa ou órgão do outro lado."),
            K("situacao", "Situação", "opcao", ["Vigente", "Em renovação", "Encerrado"], ajuda="Encerrado não gera aviso."),
            K("inicio", "Início", "data", ajuda="Começo da vigência."), K("fim", "Vence em", "data", ajuda="O app avisa antes desta data."),
            K("valor", "Valor mensal (R$)", "valor", ajuda="Deixe vazio se não houver."),
            K("reajuste", "Reajuste", lista=False, ajuda="Índice e mês. Exemplo: IPCA, em março."),
            K("aviso", "Aviso prévio (dias)", "numero", ajuda="Com quantos dias é preciso avisar para não renovar sozinho. O sino usa "
              "este número.", largura=110),
            K("responsavel", "Responsável", ajuda="Quem cuida da renovação."),
            K("arquivo", "Arquivo", "arquivo", lista=False, ajuda="Caminho do documento assinado."),
            K("obs", "Anotações", "memo", lista=False, ajuda="Multa, condições, contatos.")],
        "situacao", ("Encerrado",), "fim", 30, "Contrato {quando}", ["Renovação automática costuma exigir aviso prévio: preencha o campo e o "
                                                                  "sino avisa a tempo."], "valor"),
    Cad("patrimonio", "Patrimônio", "Bem", "Lista de equipamentos, móveis e veículos: onde está, com quem está e quanto vale hoje.", [
        K("codigo", "Nº patrimônio", ajuda="Número da plaqueta.", largura=100),
        K("nome", "Bem", obrigatorio=True, largura=200, ajuda="Exemplo: notebook Dell 5420."),
        K("situacao", "Situação", "opcao", ["Em uso", "Guardado", "Em conserto", "Baixado"], ajuda="Baixado: vendido, doado ou descartado."),
        K("local", "Local", ajuda="Sala, loja ou filial."), K("responsavel", "Com quem está", ajuda="Pessoa responsável."),
        K("compra", "Comprado em", "data", ajuda="Serve para calcular o valor atual."),
        K("valor", "Valor de compra (R$)", "valor", ajuda="Valor da nota."),
        K("vida", "Vida útil (anos)", "numero", lista=False, ajuda="Para estimar o valor hoje. Computador: 5; móveis: 10. Confirme com o "
          "contador."), K("serie", "Nº de série", lista=False, ajuda="Do fabricante."),
        K("garantia", "Garantia até", "data", ajuda="O sino avisa antes de acabar."),
        K("obs", "Anotações", "memo", lista=False, ajuda="Consertos, nota fiscal, acessórios.")],
        "situacao", ("Baixado",), "garantia", 15, "Garantia {quando}", ["O valor de hoje aparece na exportação, pela conta linear."], "valor"),
    Cad("protocolo", "Protocolo de documentos", "Documento", "Registra documentos que entram e saem: quem entregou, quem recebeu e quando "
        "devolver.", [
            K("numero", "Protocolo", ajuda="Vazio: o app numera sozinho.", largura=90),
            K("nome", "Documento", obrigatorio=True, largura=220, ajuda="O que foi entregue ou recebido."),
            K("tipo", "Movimento", "opcao", ["Recebido", "Enviado"], ajuda="Se entrou ou saiu da empresa."),
            K("situacao", "Situação", "opcao", ["Em andamento", "Concluído"], ajuda="Concluído não gera aviso."),
            K("quem", "Entregue por / para", largura=150, ajuda="Pessoa ou empresa."), K("data", "Data", "data", ajuda="Dia do movimento."),
            K("prazo", "Responder até", "data", ajuda="O sino avisa antes."), K("local", "Onde está", ajuda="Arquivo, sala ou pessoa."),
            K("obs", "Anotações", "memo", lista=False, ajuda="Qualquer detalhe.")],
        "situacao", ("Concluído",), "prazo", 3, "Documento para responder: {quando}"),
    Cad("conteudo", "Calendário de marketing", "Publicação", "Planeja posts, e-mails, campanhas e eventos, com data e responsável.", [
        K("nome", "Publicação ou ação", obrigatorio=True, largura=230, ajuda="Título ou tema."),
        K("situacao", "Etapa", "opcao", ["Ideia", "Produzindo", "Aprovar", "Agendado", "Publicado"], ajuda="Coluna do quadro."),
        K("canal", "Canal", "opcao", ["Instagram", "Facebook", "WhatsApp", "E-mail", "Site", "TikTok", "LinkedIn", "Evento", "Impresso"],
          ajuda="Onde vai sair."), K("data", "Data", "data", ajuda="Dia da publicação. O sino avisa na véspera."),
        K("responsavel", "Responsável", ajuda="Quem faz."), K("campanha", "Campanha", ajuda="Para agrupar ações do mesmo tema."),
        K("valor", "Verba (R$)", "valor", ajuda="Quanto será investido."),
        K("obs", "Texto ou roteiro", "memo", lista=False, ajuda="Legenda, hashtags, links.")],
        "situacao", ("Publicado",), "data", 1, "Publicação de marketing: {quando}", [], "valor"),
    Cad("chamados", "Chamados internos", "Chamado", "Recebe e acompanha pedidos de ajuda: informática, manutenção, limpeza, RH.", [
        K("nome", "O que precisa", obrigatorio=True, largura=240, ajuda="Descreva em uma linha."),
        K("situacao", "Situação", "opcao", ["Aberto", "Atendendo", "Esperando", "Resolvido"], ajuda="Coluna do quadro."),
        K("area", "Área", "opcao", ["Informática", "Manutenção", "Limpeza", "RH", "Financeiro", "Outra"], ajuda="Quem deve atender."),
        K("urgencia", "Urgência", "opcao", ["Normal", "Alta", "Parou o trabalho"], ajuda="Ajuda a decidir a ordem."),
        K("quem", "Quem pediu", ajuda="Pessoa e setor."), K("responsavel", "Quem atende", ajuda="Responsável pela solução."),
        K("prazo", "Resolver até", "data", ajuda="O sino avisa antes."), K("obs", "Detalhes e solução", "memo", lista=False, ajuda="Como foi "
                                                                                                                        "resolvido.")],
        "situacao", ("Resolvido",), "prazo", 1, "Chamado: {quando}"),
    Cad("divergencias", "Divergências", "Divergência", "Acompanha cada problema encontrado nas conferências (cobrança a mais, falta, "
        "preço errado, crédito prometido) até ser resolvido: quem cuida, até quando, o que o fornecedor respondeu e quanto foi "
        "recuperado de verdade.", [
            K("nome", "O que aconteceu", obrigatorio=True, largura=230, ajuda="Descreva em uma linha. Ex.: nota 123 cobrou 20 parafusos a mais."),
            K("situacao", "Situação", "opcao", ["Pendente", "Em análise", "Contestada", "Aguardando crédito", "Resolvida",
                                                "Sem recuperação"], ajuda="Em que ponto está. «Resolvida» e «Sem recuperação» encerram."),
            K("tipo", "Tipo", "opcao", ["Cobrança a mais", "Faltou mercadoria", "Preço diferente", "Produto errado", "Imposto errado",
                                        "Crédito ou devolução prometido", "Documento errado", "Outro"], ajuda="Ajuda nos indicadores."),
            K("fornecedor", "Fornecedor", largura=160, ajuda="Quem precisa corrigir."),
            K("valor", "Valor encontrado (R$)", "valor", largura=150, ajuda="Quanto a empresa perderia se ninguém visse."),
            K("recuperado", "Valor recuperado (R$)", "valor", largura=150, ajuda="Quanto voltou de verdade (desconto, crédito, devolução). "
              "Preencha quando acontecer."),
            K("responsavel", "Responsável", ajuda="Quem vai resolver."), K("setor", "Setor", lista=False, ajuda="Setor do responsável."),
            K("prazo", "Resolver até", "data", ajuda="O sino do app avisa o responsável antes desta data."),
            K("documento", "Documento", "arquivo", lista=False, ajuda="Nota, pedido ou relatório da conferência."),
            K("origem", "Veio de", lista=False, ajuda="Qual conferência encontrou (preenchido sozinho quando vem de uma função)."),
            K("contestado", "Contestado em", "data", lista=False, ajuda="Dia em que o fornecedor foi avisado."),
            K("resposta", "Resposta do fornecedor", "memo", lista=False, ajuda="O que o fornecedor respondeu e o que prometeu."),
            K("correcao", "Correção recebida", "arquivo", lista=False, ajuda="Nota corrigida, carta de correção ou comprovante do crédito."),
            K("resolvida", "Resolvida em", "data", lista=False, ajuda="Preenchida sozinha ao encerrar; usada no tempo médio de solução."),
            K("obs", "Anotações", "memo", lista=False, ajuda="Combinados, contatos, histórico.")],
        "situacao", ("Resolvida", "Sem recuperação"), "prazo", 2, "Divergência para resolver: {quando}",
        ["«Gerar contestação» monta a mensagem para o fornecedor com as diferenças e o documento anexado.",
         "Nas funções de conferência, o botão «Divergência…» já preenche esta ficha."], "valor",
        [("Gerar contestação…", "divergencias:contestar", "Mensagem para o fornecedor com as diferenças e os anexos"),
         ("Indicadores", "divergencias:abrir_indicadores", "Fornecedores com mais erros, tempo médio e valor recuperado")]),
]}

ARQ_LIXEIRA = "lixeira"


def _arq(cad: Cad) -> str:
    return "cad_" + cad.chave


def listar(cad: Cad) -> list[dict]:
    return guardados.ler(_arq(cad))


def limpar(cad: Cad, d: dict) -> dict:
    """Confere e normaliza um registro vindo da tela ou de uma planilha."""
    import dados as DD
    out = {"id": d.get("id") or guardados.novo_id(), "criado": d.get("criado") or dt.date.today().isoformat()}
    for k in cad.campos:
        v = d.get(k.chave)
        v = v.strip() if isinstance(v, str) else v
        if v in (None, ""):
            if k.obrigatorio:
                raise ErroFuncao(f"Preencha «{k.rotulo}».")
            out[k.chave] = k.opcoes[0] if k.chave == cad.situacao else None if k.tipo in ("valor", "numero", "nota", "data") else ""
            continue
        if k.tipo in ("valor", "numero"):
            v = F.numero(v, k.rotulo)
        elif k.tipo == "nota":
            v = int(F.numero(str(v).count("★") or v, k.rotulo))
            if not 1 <= v <= 5:
                raise ErroFuncao(f"«{k.rotulo}» vai de 1 a 5.")
        elif k.tipo == "data":
            v = F.data(v, k.rotulo).isoformat()
        elif k.tipo == "doc":
            n = leitura.digitos(v)
            if len(n) == 11 and DD.cpf_valido(n):
                v = DD.formatar_cpf(n)
            elif DD.cnpj_valido(c := re.sub(r"[^0-9A-Za-z]", "", str(v)).upper()):
                v = DD.formatar_cnpj(c)
            else:
                raise ErroFuncao(f"«{v}» não é um CPF ou CNPJ válido.")
        elif k.tipo == "email":
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(v)):
                raise ErroFuncao(f"O e-mail «{v}» está incompleto.")
        elif k.tipo == "opcao" and k.chave == cad.situacao:
            v = next((o for o in k.opcoes if leitura.norm(o) == leitura.norm(v)), None)
            if v is None:
                raise ErroFuncao(f"«{d[k.chave]}» não é uma opção de «{k.rotulo}». Use: {', '.join(k.opcoes)}.")
        out[k.chave] = v if isinstance(v, (int, float)) else str(v)
    return out


def salvar(cad: Cad, d: dict) -> dict:
    r = limpar(cad, d)
    _encerramento(cad, r)

    def f(lst):
        if cad.chave == "protocolo" and not r["numero"]:
            ns = [int(leitura.digitos(x["numero"])[:9] or 0) for x in lst]
            r["numero"] = f"{max(ns, default=0) + 1:05d}"
        i = next((i for i, x in enumerate(lst) if x["id"] == r["id"]), None)
        if i is None:
            lst.append(r)
        else:
            lst[i] = r
    guardados.mudar(_arq(cad), f)
    return r


def _encerramento(cad: Cad, r: dict) -> None:
    """Divergências: marca sozinho o dia em que foi encerrada (para o tempo médio de solução)."""
    if cad.chave != "divergencias":
        return
    if r.get(cad.situacao) in cad.fim:
        r["resolvida"] = r.get("resolvida") or dt.date.today().isoformat()
    else:
        r["resolvida"] = None


def mover(cad: Cad, ident: str, situacao: str) -> None:
    def f(lst):
        for x in lst:
            if x["id"] == ident:
                x[cad.situacao] = situacao
                _encerramento(cad, x)
    guardados.mudar(_arq(cad), f)


def remover(cad: Cad, ids, quem: str = "") -> int:
    """Tira do cadastro e guarda na Lixeira (dá para recuperar)."""
    ids = set(ids)
    saiu: list[dict] = []

    def f(lst):
        saiu.extend(x for x in lst if x["id"] in ids)
        lst[:] = [x for x in lst if x["id"] not in ids]
    guardados.mudar(_arq(cad), f)
    jogar_na_lixeira(cad.chave, cad.nome, saiu, quem)
    return len(saiu)


def jogar_na_lixeira(origem: str, nome_origem: str, itens: list[dict], quem: str = "") -> None:
    if not itens:
        return
    agora = dt.datetime.now().isoformat(timespec="seconds")
    quem = quem or __import__("os").environ.get("USERNAME", "")

    def f(lst):
        lst.extend({"id": guardados.novo_id(), "origem": origem, "nome_origem": nome_origem, "item": x, "quando": agora,
                    "quem": quem} for x in itens)
        corte = (dt.datetime.now() - dt.timedelta(days=90)).isoformat()      # a lixeira guarda 90 dias
        lst[:] = [x for x in lst if x["quando"] >= corte][-2000:]
    guardados.mudar(ARQ_LIXEIRA, f, [])


def lixeira() -> list[dict]:
    return sorted(guardados.ler(ARQ_LIXEIRA, []), key=lambda x: x["quando"], reverse=True)


def restaurar(ids) -> list[str]:
    """Devolve os itens ao lugar de origem. Devolve avisos (ex.: origem que não existe mais)."""
    ids = set(ids)
    tirar: list[dict] = []
    guardados.mudar(ARQ_LIXEIRA, lambda lst: (tirar.extend(x for x in lst if x["id"] in ids),
                                              lst.__setitem__(slice(None), [x for x in lst if x["id"] not in ids])), [])
    avisos = []
    for x in tirar:
        if x["origem"] in CADASTROS:
            item = x["item"]
            guardados.mudar(_arq(CADASTROS[x["origem"]]), lambda lst, item=item: lst.append(item) if not any(
                y["id"] == item["id"] for y in lst) else None)
        elif x["origem"] == "historico":
            import historico
            historico.restaurar(x["item"])
        else:
            avisos.append(f"Não sei devolver itens de «{x['nome_origem']}».")
    return avisos


def esvaziar_lixeira(ids=None) -> None:
    ids = set(ids) if ids else None
    guardados.mudar(ARQ_LIXEIRA, lambda lst: lst.__setitem__(slice(None), [] if ids is None else [x for x in lst if x["id"] not in ids]), [])


def texto(k: K, v) -> str:
    if v in (None, ""):
        return ""
    if k.tipo == "valor":
        return F.br(v)
    if k.tipo == "data":
        return dt.date.fromisoformat(v).strftime("%d/%m/%Y")
    if k.tipo == "nota":
        return "★" * int(v) + "☆" * (5 - int(v))
    if k.tipo == "numero":
        return F.br(v, 0) if float(v).is_integer() else F.br(v)
    return str(v)


def filtrar(cad: Cad, busca: str = "", situacao: str = "") -> list[dict]:
    b = leitura.norm(busca).split()
    out = []
    for x in listar(cad):
        if situacao and x.get(cad.situacao) != situacao:
            continue
        t = leitura.norm(" ".join(texto(k, x.get(k.chave)) for k in cad.campos)) if b else ""
        if all(p in t for p in b):
            out.append(x)
    ch = cad.prazo or cad.campos[0].chave
    return sorted(out, key=lambda x: (x.get(cad.situacao) in cad.fim, x.get(ch) in (None, ""), str(x.get(ch) or "")))


def cor(cad: Cad, x: dict) -> str | None:
    if x.get(cad.situacao) in cad.fim:
        return "info"
    if cad.prazo and x.get(cad.prazo):
        d = (dt.date.fromisoformat(x[cad.prazo]) - dt.date.today()).days
        return "erro" if d < 0 else "aviso" if d <= max(antecedencia(cad, x), 1) else None
    return None


def antecedencia(cad: Cad, x: dict) -> int:
    return max(int(x.get("aviso") or 0), cad.avisar)


def valor_hoje(x: dict) -> float | None:
    """Patrimônio: depreciação linear pela vida útil."""
    if not (x.get("valor") and x.get("compra") and x.get("vida")):
        return None
    anos = (dt.date.today() - dt.date.fromisoformat(x["compra"])).days / 365.25
    return round(max(x["valor"] * (1 - anos / x["vida"]), 0), 2)


def exportar(cad: Cad, destino: str, itens: list[dict]) -> str:
    extra = ["Valor hoje (R$)"] if cad.chave == "patrimonio" else []

    def nativo(k, x):
        v = x.get(k.chave)
        return dt.date.fromisoformat(v) if k.tipo == "data" and v else float(v) if k.tipo == "valor" and v is not None else v
    ab = F.Aba(cad.nome[:28], [k.rotulo for k in cad.campos] + extra, [[nativo(k, x) for k in cad.campos] + ([valor_hoje(x)] if extra else [])
                                                                       for x in itens], [cor(cad, x) for x in itens])
    r = F.Resultado(f"{len(itens)} registro(s) de {cad.nome.lower()}.", [ab])
    return (F.para_pdf if destino.lower().endswith(".pdf") else F.para_excel)(r, destino, cad.nome)


def importar(cad: Cad, caminho: str) -> tuple[int, int, list[str]]:
    """(novos, repetidos, avisos). As colunas são achadas pelo título; repetido = mesmo nome e mesmo documento."""
    prim = next(k for k in cad.campos if k.obrigatorio)
    sin = {k.chave: [k.rotulo.replace("(R$)", "")] + ([k.chave] if len(k.chave) > 3 else []) for k in cad.campos}
    sin[prim.chave] += ["nome", "razao social", "descricao", "titulo"]
    for k, extra in (("doc", ["cnpj", "cpf", "cpf/cnpj", "documento"]), ("fone", ["telefone", "celular", "whatsapp", "fone"]),
                     ("email", ["e-mail", "email", "e mail"])):
        if k in sin:
            sin[k] += extra
    ls = leitura.tabela(caminho, sin, (prim.chave,))
    ja = {(leitura.norm(x[prim.chave]), x.get("doc") or "") for x in listar(cad)}
    novos, rep, av = [], 0, []
    for i, l in enumerate(ls, 2):
        d = {k: (F.mostrar(v) if isinstance(v, (dt.date, dt.datetime)) else v if isinstance(v, (int, float)) else str(v or ""))
             for k, v in l.items()}
        for k in cad.campos:
            if k.tipo in ("texto", "fone", "doc") and isinstance(d.get(k.chave), float) and d[k.chave].is_integer():
                d[k.chave] = str(int(d[k.chave]))
        try:
            r = limpar(cad, {k: (str(v) if isinstance(v, int) else v) for k, v in d.items()})
        except ErroFuncao as e:
            if str(d.get(prim.chave) or "").strip():
                av.append(f"Linha {i}: {e}")
            continue
        ch = (leitura.norm(r[prim.chave]), r.get("doc") or "")
        if ch in ja:
            rep += 1
            continue
        ja.add(ch)
        novos.append(r)
    guardados.mudar(_arq(cad), lambda lst: lst.extend(novos))
    return len(novos), rep, av


def _verificar() -> list[dict]:
    out = []
    for cad in CADASTROS.values():
        if not cad.prazo:
            continue
        prim = next(k for k in cad.campos if k.obrigatorio)
        for x in listar(cad):
            if x.get(cad.situacao) in cad.fim or not x.get(cad.prazo):
                continue
            d = (dt.date.fromisoformat(x[cad.prazo]) - dt.date.today()).days
            if d > antecedencia(cad, x) or d < -30:
                continue
            quando = (f"era para {-d} dia(s) atrás" if d < 0 else "hoje" if d == 0 else "amanhã" if d == 1 else f"em {d} dias")
            if cad.prazo in ("fim", "garantia"):
                quando = notificacoes.texto_prazo(d)
            marco = "passou" if d < 0 else "0" if d == 0 else "perto" if d <= 3 else "antes"
            out.append({"tipo": "prazo", "titulo": cad.texto_prazo.format(quando=quando), "texto": x[prim.chave], "chave": cad.chave,
                        "arg": x["id"], "urgente": d <= 1, "id_unico": f"cad:{cad.chave}:{x['id']}:{x[cad.prazo]}:{marco}"})
    return out


notificacoes.registrar_verificador("cadastros", _verificar)
