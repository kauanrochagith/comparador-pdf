"""Registra no catálogo (tela inicial, menu Iniciar, busca) as funções novas e as telas que as abrem.
As telas só são importadas quando abertas, para o app continuar abrindo rápido."""
from __future__ import annotations

import recursos
import ui_inicio as cat

# chave -> "módulo:Classe"
TELAS = {
    "meu_espaco": "ui_meu_espaco:PaginaMeuEspaco",
    "revisar": "ui_revisao:PaginaRevisao",
    "calculadora": "calculadora:PaginaCalculadora",
    "editor_texto": "editor_texto:EditorTexto",
    "planilha": "planilha:PaginaPlanilha",
    "correio": "ui_correio:PaginaCorreio",
    "leitor_pdf": "leitor_pdf:PaginaLeitor",
    "apresentacao": "apresentacao:PaginaApresentacao",
    # compras
    "tres_vias": "setor_compras:tela_tres", "reajustes": "setor_compras:tela_reaj", "duplicadas": "setor_compras:tela_dup",
    "tabelas_preco": "setor_compras:tela_tab", "cotacoes": "setor_compras:tela_cot",
    # financeiro
    "vencimentos": "ui_vencimentos:PaginaVencimentos", "cartao": "setor_financeiro:tela_cartao",
    "fluxo_previsto": "setor_financeiro:tela_fluxo", "centro_custo": "setor_financeiro:tela_centro",
    "recibo": "setor_financeiro:tela_recibo", "pacote_contador": "setor_financeiro:tela_pacote",
    # fiscal
    "manifestacao": "setor_fiscal:tela_man", "retencoes": "setor_fiscal:tela_ret", "guias": "setor_fiscal:tela_gui",
    "codigos_fiscais": "setor_fiscal:tela_cod", "exportar_erp": "setor_fiscal:tela_erp",
    # vendas e marketing
    "analise_vendas": "setor_vendas:tela_vendas", "formar_preco": "setor_vendas:tela_preco",
    "retorno_campanhas": "setor_vendas:tela_camp", "link_campanha": "setor_vendas:tela_link", "mala_direta": "setor_vendas:tela_mala",
    "ler_qr": "qrcodes:tela_ler", "criar_qr": "qrcodes:criar_tela",
    # administrativo e RH
    "folha_ponto": "setor_rh:tela_folha", "holerites": "setor_rh:tela_holerites", "assinar_lote": "setor_rh:tela_assinar",
    "aprovacoes": "ui_aprovacoes:PaginaAprovacoes",
    # automação
    "regras": "regras:tela_regras", "relatorio_mensal": "relatorio_mensal:tela_relatorio",
    "copia_seguranca": "ui_seguranca:tela_copia", "lixeira": "ui_seguranca:tela_lixeira",
    "seguranca": "ui_seguranca:tela_seguranca", "usuarios": "ui_seguranca:tela_usuarios",
    "agendamentos": "agendamentos:tela_agendamentos", "modo_conferir": "acesso:tela", "atualizar": "atualizacao:tela",
    **{k: f"ui_cadastros:tela_{k}" for k in ("clientes", "fornecedores", "solicitacoes", "contratos_vig", "patrimonio", "protocolo",
                                              "conteudo", "chamados", "divergencias", "certidoes")},
    "conferir_pagamentos": "pagamentos:tela_pagamentos", "cnab": "pagamentos:tela_cnab", "ler_certidoes": "pagamentos:tela_certidoes",
    "indicadores": "divergencias:tela_indicadores", "listas_verificacao": "checklists:tela",
    "pastas_versoes": "comparar_mais:tela_pastas", "linha_tempo": "comparar_mais:tela_linha",
    "tabelas_celulas": "comparar_mais:tela_tabelas", "modelo_varios": "comparar_mais:tela_modelo",
    "tres_versoes": "comparar_mais:tela_tres", "verificar_selo": "comparar_mais:tela_selo", "limpar_envio": "comparar_mais:tela_limpar",
    "classificar_docs": "classificar:tela_classificar", "separar_notas": "classificar:tela_separar", "dossie": "classificar:tela_dossie",
    "endireitar": "classificar:tela_endireitar", "etiquetas": "etiquetas:tela", "scanner": "scanner:tela", "fila": "fila:tela",
    "aparencia": "experiencia:tela_aparencia", "tutorial": "experiencia:tela_tutorial", "reportar": "experiencia:tela_reportar",
    "modulos": "experiencia:tela_modulos", "licenca": "licenca:tela",
}

# (categoria, cor, [(chave, título, descrição, símbolo)], antes_de)
CATEGORIAS: list[tuple[str, str, list, str | None]] = [
    ("Comparar e conferir", "#2563eb", [
        ("revisar", "Revisar diferenças", "Uma mudança de cada vez: aceitar, rejeitar ou comentar, com relatório e selo.", "✓"),
        ("pastas_versoes", "Pastas de versões", "Pasta antiga × pasta nova: o que mudou em cada documento.", "⧉"),
        ("linha_tempo", "Linha do tempo", "A história do documento: o que mudou da v1 para a v2, v3…", "⟿"),
        ("tabelas_celulas", "Tabelas célula a célula", "Preços e quantidades que mudaram, mesmo com linhas fora de ordem.", "▦"),
        ("modelo_varios", "Modelo × vários documentos", "Quem mexeu no texto padrão do contrato ou proposta.", "⊜"),
        ("tres_versoes", "Três versões", "Original, a sua e a da outra parte: conflitos e mudanças escondidas.", "⑂"),
        ("verificar_selo", "Verificar selo", "Confere se o relatório de revisão e os arquivos são autênticos.", "✓"),
        ("divergencias", "Divergências", "Cada problema encontrado até ser resolvido: responsável, prazo, contestação e valor recuperado.", "⚠"),
        ("listas_verificacao", "Listas de verificação", "O que sempre conferir em cada tipo de documento, com registro de quem conferiu.", "☑"),
        ("indicadores", "Indicadores de divergências", "Fornecedores que mais erram, tempo para resolver e dinheiro recuperado.", "▲"),
    ], None),
    ("Meu espaço e escritório", "#6d28d9", [
        ("correio", "Correio", "Gmail, e-mail da empresa e correio interno da equipe num só lugar.", "✉"),
        ("editor_texto", "Documento de texto", "Escreva e formate documentos como no Word; salve em Word e PDF.", "W"),
        ("planilha", "Planilha", "Tabelas com fórmulas, formatos e gráficos, como no Excel; modelos prontos.", "X"),
        ("apresentacao", "Apresentação", "Slides com textos, imagens, gráficos e tela cheia, como no PowerPoint.", "P"),
        ("leitor_pdf", "Leitor de PDF", "Leia e anote: marca-texto, notas, caneta, formulários, busca e impressão.", "L"),
        ("tutorial", "Tutorial com exemplos", "Aprenda as principais funções com documentos fictícios.", "🎓"),
        ("aparencia", "Aparência", "Texto maior e alto contraste para ler melhor.", "Aa"),
        ("calculadora", "Calculadora", "Comum, financeira (juros, parcelas, margem), porcentagem e datas.", "▦"),
    ], None),
    ("Compras", "#0369a1", [
        ("tres_vias", "Pedido × nota × recebimento", "Confere as três pontas antes de pagar: o que pediu, o que cobram e o que chegou.", "⋔"),
        ("cotacoes", "Comparar orçamentos", "Vários fornecedores lado a lado: o mais barato por item e no total.", "⚖"),
        ("reajustes", "Reajuste escondido", "Descobre produtos que subiram de preço sem aviso.", "↑"),
        ("tabelas_preco", "Tabela de preços nova × antiga", "O que subiu, quanto subiu e o impacto no seu mês.", "⇅"),
        ("duplicadas", "Nota duplicada", "Acha notas e boletos repetidos, para não pagar duas vezes.", "⧉"),
        ("solicitacoes", "Solicitações de compra", "Do pedido do setor até a entrega, num quadro por etapas.", "☰"),
        ("fornecedores", "Fornecedores", "Contatos, condições de pagamento e avaliação.", "⚐"),
    ], "Fiscal e financeiro"),
    ("Vendas e marketing", "#be185d", [
        ("clientes", "Clientes e vendas", "Funil de vendas em quadro, com lembrete de retorno.", "☺"),
        ("analise_vendas", "Análise de vendas", "Curva ABC, vendas por mês e clientes que pararam de comprar.", "▲"),
        ("formar_preco", "Formação de preço", "Por quanto vender para ter lucro, e até onde dar desconto.", "$"),
        ("conteudo", "Calendário de marketing", "Posts, e-mails e eventos com data, etapa e responsável.", "▦"),
        ("retorno_campanhas", "Retorno de campanhas", "Quais anúncios dão lucro: custo por contato e por venda.", "%"),
        ("link_campanha", "Link rastreável", "Descubra de onde vem cada visita, com QR Code.", "⛓"),
        ("mala_direta", "Mala direta", "Um documento para cada pessoa da lista.", "✉"),
        ("criar_qr", "Criar QR Code", "Pix, link, WhatsApp, Wi-Fi ou texto.", "▣"),
    ], "Fiscal e financeiro"),
    ("Fiscal e financeiro", "#b45309", [
        ("vencimentos", "Agenda de vencimentos", "Contas a pagar e a receber com calendário e aviso no sino.", "▥"),
        ("fluxo_previsto", "Fluxo de caixa previsto", "Vai faltar dinheiro? Veja os próximos dias.", "∿"),
        ("centro_custo", "Painel por centro de custo", "Quanto cada setor gastou e quem passou do orçamento.", "◔"),
        ("cartao", "Cartão × comprovantes", "Fatura do cartão da empresa contra notas e cupons.", "▤"),
        ("ler_qr", "Ler QR Code de nota e Pix", "Para quem vai e quanto é, antes de pagar.", "▣"),
        ("guias", "Conferir guias de imposto", "DARF, GNRE e outras: contas, código de barras e vencimento.", "§"),
        ("retencoes", "Retenções da NFS-e", "IRRF, INSS, CSLL, PIS e COFINS no valor certo.", "∑"),
        ("codigos_fiscais", "NCM × CEST × CFOP", "Códigos que não combinam entre si ou com o estado.", "#"),
        ("manifestacao", "Manifestação do destinatário", "Prazos das notas emitidas contra o seu CNPJ.", "⏲"),
        ("exportar_erp", "Exportar para o sistema", "Notas em CSV/Excel para TOTVS, Omie, Bling, Conta Azul…", "⇪"),
        ("pacote_contador", "Pacote do contador", "Tudo do mês separado, conferido e num ZIP só.", "⊠"),
        ("recibo", "Recibo", "Com valor por extenso, pronto para assinar.", "✍"),
        ("conferir_pagamentos", "Conferir antes de pagar", "Boleto ou Pix indo para outra empresa, banco ou chave trocados.", "⛨"),
        ("cnab", "Arquivos CNAB do banco", "Remessa e retorno 240/400: totais, repetidos, rejeitados e contas trocadas.", "⇵"),
        ("certidoes", "Certidões de fornecedores", "CND, FGTS, trabalhista, alvarás: validade e aviso antes de vencer.", "⚖"),
        ("ler_certidoes", "Ler certidões (PDF)", "Lê a validade das certidões e cadastra sozinho.", "⎘"),
    ], None),
    ("Administrativo e RH", "#4d7c0f", [
        ("aprovacoes", "Aprovações", "Envie documentos para aprovação, com registro de tudo.", "✔"),
        ("contratos_vig", "Contratos e validades", "Contratos, seguros, alvarás: aviso antes de vencer.", "⌛"),
        ("protocolo", "Protocolo de documentos", "O que entrou, o que saiu e quando responder.", "⇄"),
        ("patrimonio", "Patrimônio", "Equipamentos e móveis: onde estão, com quem e quanto valem.", "⌂"),
        ("chamados", "Chamados internos", "Pedidos de informática, manutenção e outros.", "!"),
        ("folha_ponto", "Folha × ponto", "Horas pagas contra horas batidas, por funcionário.", "⏱"),
        ("holerites", "Holerites em lote", "Um PDF por funcionário, com senha.", "☷"),
        ("assinar_lote", "Assinatura em lote", "Assine vários PDFs com certificado digital.", "✒"),
    ], "Fiscal e financeiro"),
    ("Segurança", "#0f766e", [
        ("copia_seguranca", "Cópia de segurança", "Cópia automática de tudo, num pendrive, na rede ou na nuvem, e restauração.", "⛁"),
        ("lixeira", "Lixeira", "Recupere cadastros e histórico excluídos nos últimos 90 dias.", "♻"),
        ("seguranca", "Segurança", "Senha nos dados (criptografia) e bloqueio da tela sem uso.", "🔒"),
        ("usuarios", "Usuários e permissões", "O que cada pessoa da equipe pode usar, por perfil.", "👥"),
        ("limpar_envio", "Limpar antes de enviar", "Tira autor, comentários, anexos e dados escondidos dos arquivos.", "🧹"),
    ], None),
    ("Dados e conferência", "#0891b2", [
        ("classificar_docs", "Identificar documentos", "Descobre se é nota, boleto, comprovante, contrato, guia… e separa por tipo.", "?"),
        ("dossie", "Dossiê da compra", "Pedido + nota + boleto + comprovante num PDF só, com o que está faltando.", "⊞"),
        ("etiquetas", "Etiquetas e observações", "Marque documentos (urgente, pago…) e ache depois pela etiqueta.", "⌗"),
    ], None),
    ("Organizar PDF", "#ea580c", [
        ("separar_notas", "Separar documentos", "Um PDF com várias notas escaneadas vira um arquivo por nota, já com nome.", "⫽"),
    ], None),
    ("Otimizar", "#16a34a", [
        ("endireitar", "Endireitar escaneados", "Páginas tortas ficam retas, com fundo branco e sem sombras.", "⟂"),
    ], None),
    ("Converter para PDF", "#ca8a04", [
        ("scanner", "Digitalizar do scanner", "Direto do scanner, página por página, num PDF pesquisável.", "⎙"),
    ], None),
    ("Automação", "#4b5563", [
        ("regras", "Regras da empresa", "Crie suas próprias conferências, sem programar.", "⚑"),
        ("fila", "Fila de processamento", "Várias conferências pesadas, uma depois da outra: pausar, cancelar, tentar de novo.", "☰"),
        ("agendamentos", "Tarefas agendadas", "Conferências que rodam sozinhas, no horário marcado.", "⏰"),
        ("relatorio_mensal", "Relatório mensal", "O resumo do mês em PDF; pode sair sozinho.", "▲"),
        ("modo_conferir", "Modo só conferir", "Libera só algumas funções; o resto pede senha.", "⚿"),
        ("atualizar", "Atualizar o app", "Versão atual, novas versões e voltar à anterior.", "⟳"),
        ("modulos", "Escolher módulos", "Mostre só as categorias que a sua empresa usa.", "▤"),
        ("licenca", "Licença", "Uso livre, período de teste ou empresa licenciada.", "🔑"),
        ("reportar", "Reportar problema", "Relatório técnico sem dados dos seus documentos.", "⚑"),
    ], None),
]


def registrar() -> None:
    for chave, alvo in TELAS.items():
        recursos.registrar(chave, alvo)
    for nome, cor, itens, antes in CATEGORIAS:
        cat.adicionar_categoria(nome, cor, itens, antes)


registrar()
