"""Modelos prontos de documentos (abrem no editor de texto para completar).
Os trechos entre colchetes [ASSIM] são para trocar pelos dados reais."""
from __future__ import annotations

import datetime as dt
from tkinter import simpledialog

import documento_texto as D
import extenso

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def _hoje() -> str:
    d = dt.date.today()
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def P(texto="", estilo="normal", al="left", lista=None, **fmt):
    return D.paragrafo(texto, estilo, al, lista, **fmt)


def _runs(*partes, estilo="normal", al="left"):
    p = D.paragrafo("", estilo, al)
    for x in partes:
        p["runs"].append(D.run(x[0], **x[1]) if isinstance(x, tuple) else D.run(x))
    return p


def _doc(blocos, **cfg):
    d = D.novo()
    d["blocos"] = blocos
    d["config"].update(cfg)
    return d


def carta(_):
    return _doc([
        P("[NOME DA EMPRESA]", al="right", b=True), P("[Endereço] — [Cidade/UF] — [Telefone] — [E-mail]", al="right"),
        P(""), P(f"[Cidade], {_hoje()}."), P(""),
        P("A"), P("[Nome do destinatário]", b=True), P("[Empresa do destinatário]"), P("[Endereço]"), P(""),
        _runs(("Assunto: ", {"b": True}), "[assunto da carta]"), P(""),
        P("Prezado(a) Senhor(a),"), P(""),
        P("[Escreva aqui o primeiro parágrafo, apresentando o motivo da carta.]", al="justify"),
        P("[Desenvolva o assunto no segundo parágrafo.]", al="justify"),
        P("[Conclua com o que espera do destinatário.]", al="justify"), P(""),
        P("Atenciosamente,"), P(""), P(""), P("____________________________________"),
        P("[Seu nome]", b=True), P("[Cargo]")])


def oficio(_):
    return _doc([
        P("[ÓRGÃO / EMPRESA]", "t2", "center"), P(""),
        _runs(("Ofício nº ", {"b": True}), f"[000]/{dt.date.today().year}"),
        P(f"[Cidade], {_hoje()}.", al="right"), P(""),
        P("A Sua Senhoria o(a) Senhor(a)"), P("[Nome]", b=True), P("[Cargo]"), P("[Órgão / Empresa]"), P(""),
        _runs(("Assunto: ", {"b": True}), "[resumo do assunto]"), P(""),
        P("Senhor(a) [cargo],"), P(""),
        P("1. [Exposição do assunto.]", al="justify"), P("2. [Detalhamento / solicitação.]", al="justify"),
        P("3. [Encerramento.]", al="justify"), P(""), P("Respeitosamente,"), P(""), P(""),
        P("____________________________________", al="center"), P("[Nome]", al="center", b=True),
        P("[Cargo]", al="center")])


def declaracao(_):
    return _doc([
        P("DECLARAÇÃO", "titulo", "center"), P(""),
        P("Declaro, para os devidos fins, que [NOME COMPLETO], inscrito(a) no CPF sob o nº [000.000.000-00], "
          "[descreva o que está sendo declarado, ex.: trabalha nesta empresa desde 00/00/0000, no cargo de …].",
          al="justify"), P(""),
        P("Por ser verdade, firmo a presente declaração.", al="justify"), P(""),
        P(f"[Cidade], {_hoje()}.", al="right"), P(""), P(""),
        P("____________________________________", al="center"), P("[Nome do declarante]", al="center", b=True),
        P("[Cargo / CPF ou CNPJ]", al="center")])


def recibo(editor):
    valor_txt = simpledialog.askstring("Recibo", "Valor do recibo (ex.: 1.250,00):", parent=editor)
    valor = None
    if valor_txt:
        try:
            valor = float(valor_txt.replace("R$", "").replace(".", "").replace(",", ".").strip())
        except ValueError:
            valor = None
    v = f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if valor is not None else "R$ [VALOR]"
    ext = extenso.reais(valor) if valor is not None else "[valor por extenso]"
    return _doc([
        P("RECIBO", "titulo", "center"), _runs((v, {"b": True, "tam": 16}), al="right"), P(""),
        _runs("Recebi(emos) de ", ("[NOME DE QUEM PAGOU]", {"b": True}), ", CPF/CNPJ [000.000.000-00], a importância de ",
              (f"{v} ({ext})", {"b": True}), ", referente a [descrição do serviço ou produto].", al="justify"), P(""),
        P("Para clareza, firmo(amos) o presente recibo, dando plena quitação do valor recebido.", al="justify"), P(""),
        P(f"[Cidade], {_hoje()}.", al="right"), P(""), P(""),
        P("____________________________________", al="center"), P("[NOME DE QUEM RECEBEU]", al="center", b=True),
        P("CPF/CNPJ: [000.000.000-00]", al="center")])


def memorando(_):
    return _doc([
        P("MEMORANDO INTERNO", "titulo"),
        _runs(("Nº: ", {"b": True}), f"[000]/{dt.date.today().year}"),
        _runs(("Data: ", {"b": True}), dt.date.today().strftime("%d/%m/%Y")),
        _runs(("De: ", {"b": True}), "[setor / pessoa]"), _runs(("Para: ", {"b": True}), "[setor / pessoa]"),
        _runs(("Assunto: ", {"b": True}), "[assunto]"), P(""),
        P("[Texto do memorando.]", al="justify"), P(""), P("[Nome]"), P("[Cargo]")])


def ata(_):
    return _doc([
        P("ATA DE REUNIÃO", "titulo", "center"),
        _runs(("Data: ", {"b": True}), dt.date.today().strftime("%d/%m/%Y"), ("    Horário: ", {"b": True}),
              "[00h00] às [00h00]"),
        _runs(("Local: ", {"b": True}), "[sala / on-line]"), P("Participantes", "t1"),
        P("[Nome — setor]", lista="marcador"), P("[Nome — setor]", lista="marcador"), P("Pauta", "t1"),
        P("[Assunto 1]", lista="numero"), P("[Assunto 2]", lista="numero"), P("Discussões e decisões", "t1"),
        P("[Resumo do que foi discutido e decidido em cada item da pauta.]", al="justify"),
        P("Encaminhamentos", "t1"),
        {"tipo": "tabela", "cabecalho": True, "linhas": [["Ação", "Responsável", "Prazo"], ["", "", ""], ["", "", ""]]},
        P(""), P("Próxima reunião: [data]")])


def proposta(_):
    return _doc([
        P("PROPOSTA COMERCIAL", "titulo"), _runs(("Nº ", {"b": True}), f"[000]/{dt.date.today().year}"),
        _runs(("Cliente: ", {"b": True}), "[Nome do cliente]"),
        _runs(("Validade: ", {"b": True}), (dt.date.today() + dt.timedelta(days=15)).strftime("%d/%m/%Y")),
        P("Apresentação", "t1"),
        P("[Breve apresentação da empresa e do entendimento da necessidade do cliente.]", al="justify"),
        P("Escopo", "t1"), P("[Item do escopo]", lista="marcador"), P("[Item do escopo]", lista="marcador"),
        P("Investimento", "t1"),
        {"tipo": "tabela", "cabecalho": True, "linhas": [["Item", "Qtd", "Valor unitário", "Total"],
                                                          ["", "", "R$", "R$"], ["", "", "R$", "R$"],
                                                          ["TOTAL", "", "", "R$"]]},
        P("Condições", "t1"), _runs(("Pagamento: ", {"b": True}), "[à vista / 30-60-90 dias]"),
        _runs(("Prazo de entrega: ", {"b": True}), "[00 dias]"), P(""), P("Atenciosamente,"), P("[Nome — Cargo]"),
        P("[Telefone — E-mail]")])


def relatorio(_):
    return _doc([
        P("[TÍTULO DO RELATÓRIO]", "titulo"), P(f"[Setor] — {_hoje()}", cor="#6b7280"),
        P("1. Objetivo", "t1"), P("[O que este relatório apresenta.]", al="justify"),
        P("2. Resultados", "t1"), P("[Principais números e fatos.]", al="justify"),
        {"tipo": "tabela", "cabecalho": True, "linhas": [["Indicador", "Meta", "Realizado", "%"], ["", "", "", ""]]},
        P("3. Análise", "t1"), P("[Interpretação dos resultados.]", al="justify"),
        P("4. Próximos passos", "t1"), P("[Ação]", lista="marcador"), P("[Ação]", lista="marcador")],
        rodape="[Empresa] — uso interno")


def contrato(_):
    return _doc([
        P("CONTRATO DE PRESTAÇÃO DE SERVIÇOS", "titulo", "center"), P(""),
        _runs(("CONTRATANTE: ", {"b": True}), "[Nome/Razão social], CPF/CNPJ [000], com sede em [endereço].",
              al="justify"),
        _runs(("CONTRATADA: ", {"b": True}), "[Nome/Razão social], CPF/CNPJ [000], com sede em [endereço].",
              al="justify"), P(""),
        P("As partes acima identificadas têm entre si justo e acertado o presente contrato, que se regerá pelas "
          "cláusulas seguintes.", al="justify"),
        P("CLÁUSULA 1ª — DO OBJETO", "t3"), P("[Descrição detalhada do serviço.]", al="justify"),
        P("CLÁUSULA 2ª — DO PRAZO", "t3"),
        P("O presente contrato vigorará de [00/00/0000] a [00/00/0000].", al="justify"),
        P("CLÁUSULA 3ª — DO VALOR E DO PAGAMENTO", "t3"),
        P("Pelos serviços, a CONTRATANTE pagará R$ [valor] ([por extenso]), da seguinte forma: [condições].",
          al="justify"),
        P("CLÁUSULA 4ª — DO REAJUSTE", "t3"), P("[Índice e periodicidade do reajuste.]", al="justify"),
        P("CLÁUSULA 5ª — DA RESCISÃO", "t3"),
        P("[Condições de rescisão, aviso prévio e multa.]", al="justify"),
        P("CLÁUSULA 6ª — DO FORO", "t3"),
        P("Fica eleito o foro da comarca de [cidade/UF] para dirimir questões oriundas deste contrato.",
          al="justify"), P(""), P(f"[Cidade], {_hoje()}.", al="right"), P(""),
        P("____________________________          ____________________________", al="center"),
        P("CONTRATANTE                                        CONTRATADA", al="center"), P(""),
        P("Testemunhas: ____________________          ____________________", al="center"),
        P("Observação: modelo genérico — revise com o jurídico/advogado antes de assinar.", cor="#9ca3af", tam=8)])


def comunicado(_):
    return _doc([
        P("COMUNICADO", "titulo", "center"), P(f"{_hoje()}", al="center", cor="#6b7280"), P(""),
        P("Prezados colaboradores,"), P(""), P("[Texto do comunicado.]", al="justify"), P(""),
        P("Em caso de dúvidas, procurar [setor/pessoa]."), P(""), P("[Nome]"), P("[Cargo]")])


def curriculo(_):
    return _doc([
        P("[SEU NOME]", "titulo"), P("[Cidade/UF] · [telefone] · [e-mail] · [LinkedIn]", cor="#4b5563"),
        P("Objetivo", "t1"), P("[Cargo ou área de interesse.]"),
        P("Experiência", "t1"), _runs(("[Empresa] — [Cargo]", {"b": True}), "  ([mês/ano] – [mês/ano])"),
        P("[Principal atividade ou resultado]", lista="marcador"),
        P("[Principal atividade ou resultado]", lista="marcador"),
        P("Formação", "t1"), P("[Curso] — [Instituição] ([ano])"),
        P("Habilidades", "t1"), P("[Habilidade]", lista="marcador"), P("[Habilidade]", lista="marcador")])


MODELOS = {
    "Carta comercial": carta, "Ofício": oficio, "Declaração": declaracao, "Recibo (com valor por extenso)": recibo,
    "Memorando interno": memorando, "Ata de reunião": ata, "Proposta comercial": proposta,
    "Relatório": relatorio, "Contrato de prestação de serviços": contrato, "Comunicado aos colaboradores": comunicado,
    "Currículo": curriculo,
}


def gerar(nome: str, editor=None) -> dict | None:
    return MODELOS[nome](editor)
