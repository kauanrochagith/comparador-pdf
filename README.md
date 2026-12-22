# GoDocs

*(antes chamado Comparador de PDFs)*

[![Baixar GoDocs.exe](https://img.shields.io/badge/BAIXAR-GoDocs.exe%20%28Windows%29-2ea44f?style=for-the-badge&logo=windows)](https://github.com/kauanrochagith/comparador-pdf/releases/latest/download/GoDocs.exe)

**[⬇ Clique aqui para baixar o GoDocs.exe](https://github.com/kauanrochagith/comparador-pdf/releases/latest/download/GoDocs.exe)** (Windows 10/11, ~120 MB, não precisa instalar)

Aplicativo desktop para Windows (um único `.exe`, sem navegador): escritório, e-mail, setores da empresa e conferência de documentos num só lugar.
Na comparação de dois documentos, **sempre devolve 2 arquivos**:

1. **Diferenças** – o que mudou, o que falta e o que sobra entre os dois;
2. **Corrigido** – o documento consertado, incluindo o conteúdo que estava faltando.

Entradas aceitas: **PDF, Word (.docx), Excel (.xlsx/.xlsm) e CSV**.
Saídas: **PDF, Word ou Excel** (no Excel, com fórmulas).

![Tela do aplicativo](teste/gui.png)

## Funções

O app abre numa **área de trabalho** parecida com a do Windows (ícones, papel de parede, menu Iniciar,
barra de tarefas, relógio e **sino de avisos**). «Todas as funções» mostra os cartões por categoria; cada
função abre numa tela própria, tem uma explicação curta no topo e o botão **«? Como usar»** (ou F1), que
explica o passo a passo e **cada parte da tela** (clique numa parte e ela pisca na janela).

Os avisos (boletos vencendo, aprovações, contratos, certificados, retornos a clientes…) aparecem **só dentro
do app**, nunca por fora.

| Categoria | Funções |
|---|---|
| **Meu espaço e escritório** | Tutorial com exemplos, Aparência (tamanho e contraste), **Meu espaço** (favoritos, tarefas, notas, avisos, totalmente personalizável), **Correio** (Gmail por autorização do Google, outros e-mails por IMAP/SMTP e **correio interno** entre usuários do app: favoritas, frequentes, histórico, lixeira, rascunhos, anexos), **Documento de texto** (como o Word; salva .docx e PDF), **Planilha** (fórmulas, formatos e gráficos; .xlsx e CSV), **Apresentação** (slides; .pptx e PDF), **Leitor de PDF** (marca-texto, notas, caneta, formulários, busca, impressão), **Calculadora** (comum, financeira, porcentagem e datas) |
| **Compras** | Pedido × nota × recebimento, Comparar orçamentos, Reajuste escondido, Tabela de preços nova × antiga, Nota duplicada, Solicitações de compra, Fornecedores |
| **Vendas e marketing** | Clientes e vendas (funil em quadro, com lembrete de retorno), Análise de vendas (curva ABC, clientes parados), Formação de preço, Calendário de marketing, Retorno de campanhas, Link rastreável, Mala direta, Criar QR Code (Pix, link, WhatsApp, Wi-Fi) |
| **Administrativo e RH** | Aprovações (com comprovante e trava contra documento alterado), Contratos e validades, Protocolo de documentos, Patrimônio, Chamados internos, Folha × ponto, Holerites em lote, Assinatura em lote |
| **Automação e gestão** | **Regras da empresa** (crie conferências sem programar), **Tarefas agendadas** (qualquer função roda sozinha no Agendador do Windows), Relatório do mês, **Modo só conferir** (o resto pede senha), **Atualizar o app** (confere o arquivo baixado antes de trocar) |
| **Comparar e conferir** | **Revisar** (aceitar/recusar cada diferença, comentários, relatório selado), **Pastas de versões**, **Linha do tempo** de versões, **Tabelas célula a célula**, **Modelo × vários documentos**, **Três versões** (conflitos), **Verificar selo**, **Divergências** (registro, contestação por e-mail, prazos), **Listas de verificação**, **Indicadores** (ranking, tempo para resolver, recuperado por mês), Comparar documentos (diferenças + corrigido), Conferir pedidos e notas (PDF, Excel, Word, CSV e **XML da NF-e**), Organizar alocação, **Conferência em lote** (pasta de pedidos × pasta de notas, pares automáticos), **Comparação visual** (pixel a pixel), **Comparar contratos** (cláusula a cláusula, com prioridade: prazo, multa, reajuste, rescisão em vermelho) |
| **Fiscal e financeiro** | **Conferir pagamentos** (beneficiário, banco ou Pix diferente do conhecido), **CNAB 240/400** (remessa × retorno, repetidos, contas), **Certidões** (leitura do PDF e aviso de validade), **Conferir impostos da NF-e** (ICMS, IPI, PIS, COFINS, totais, chave de acesso, tabela de NCM), CT-e e NFS-e para Excel, **SPED × XMLs** (EFD ICMS/IPI), **Conferir boletos** (linha digitável, vencimento, valor × documento), **Conciliação bancária** (extrato OFX/CSV/Excel/PDF × notas, boletos e contas), **Agenda de vencimentos** (calendário, importa boletos e notas, aviso no sino), Fluxo de caixa previsto, Painel por centro de custo, Cartão × comprovantes, Pacote do contador, Ler QR Code de nota e Pix, Conferir guias de imposto, Retenções da NFS-e, Manifestação do destinatário, Exportar para o sistema (TOTVS, Omie, Bling, Conta Azul…), Códigos fiscais (CFOP, CST, NCM) |
| **Dados e conferência** | **Classificar documentos** por tipo, **Dossiê** por nota, **Etiquetas**, **Economia e fornecedores** (quanto foi cobrado a mais por mês e ranking de fornecedores, com gráficos), NF-e (XML) para Excel, **Consultar CNPJ na Receita** (situação cadastral), **Mapa LGPD** (dados pessoais em cada arquivo, com risco), Validar CPF e CNPJ (inclusive o CNPJ alfanumérico), Conferir contas, Buscar em vários arquivos, Juntar tabelas no Excel, Renomear pelo conteúdo, Modelos de colunas por fornecedor, Histórico das conferências (**trilha de auditoria** à prova de alteração: cada registro é selado com SHA-256 encadeado) |
| **Automação** | **Fila de trabalhos** (pausar, continuar, retoma após fechar), Módulos visíveis, Licença, Reportar problema, Pasta automática (processa sozinho cada arquivo que chega), Menu do botão direito do Windows, **Anexos do Outlook** na pasta automática, **Pasta da equipe** (histórico e modelos compartilhados na rede), **Instalar no computador** (atalhos, sem administrador) |
| **Organizar PDF** | Separar notas de um PDF só, Juntar, Dividir, Remover páginas, Extrair páginas, Organizar páginas (miniaturas), Girar |
| **Otimizar** | Endireitar e limpar bordas, Comprimir, Reparar, OCR (PDF pesquisável, em português) |
| **Converter para PDF** | Scanner (WIA), Imagem, Digitalizar (fotos de documentos), Word, Excel, PowerPoint, HTML/site |
| **Converter de PDF** | Imagem (JPG/PNG), Word, Excel, PowerPoint, PDF/A |
| **Editar** | Editar (texto, imagem, realce, cobrir), Números de página, Marca d'água, Recortar |
| **Segurança** | Proteger com senha (AES-256), Desbloquear, Assinar (visual), **Assinatura digital** com certificado A1 (.pfx) ou **A3/instalado no Windows** (token, cartão), ICP-Brasil, PAdES, Verificar assinaturas, Ocultar informações (CPF, e-mail…), **Limpar antes de enviar** (metadados, comentários), **Cópia de segurança**, **Lixeira** (90 dias), **Senha dos dados** e bloqueio por inatividade, **Usuários e perfis** |

**OCR:** usa o reconhecimento de texto embutido no Windows 10/11 (idioma do sistema, ex.: português) —
não precisa instalar nada. PDFs escaneados são lidos automaticamente nas comparações.

## Download

1. Clique em **[Baixar GoDocs.exe](https://github.com/kauanrochagith/comparador-pdf/releases/latest/download/GoDocs.exe)**. O download começa direto.
2. Abra o arquivo baixado (fica na pasta *Downloads*). Não precisa instalar.
3. Se aparecer **"O Windows protegeu o computador"**, clique em **Mais informações → Executar assim mesmo**
   (isso acontece porque o programa não tem assinatura digital paga).

Versões anteriores e notas de cada versão: página de [Releases](https://github.com/kauanrochagith/comparador-pdf/releases).

> Em computadores com antivírus corporativo (ex.: WithSecure DataGuard), a gravação em pastas
> protegidas pode ser bloqueada para programas fora de `C:\Program Files`. Nesse caso o app salva
> em `%LOCALAPPDATA%\GoDocs\Saidas` e avisa; para salvar direto na pasta escolhida, o TI
> precisa liberar o `.exe` no antivírus.

## Rodar a partir do código

Requer Python 3.12+.

```bash
pip install -r requirements.txt
python app.py
```

Gerar os executáveis (`.exe` único e versão rápida em pasta, compactada em `dist/GoDocs-rapido.zip`):

```bash
python build.py            # as duas versões
python build.py unico      # só o .exe único
python build.py rapido     # só a versão rápida
```

Assinatura de código (opcional, exige certificado de *code signing* comprado): defina
`CPDF_CODESIGN_PFX` e `CPDF_CODESIGN_SENHA` (e, se quiser, `CPDF_TIMESTAMP`) antes do build.

### Linha de comando

```bash
GoDocs.exe original.pdf nova.docx --saida diferencas.pdf [--anotado]
GoDocs.exe errado.pdf referencia.pdf --corrigir --saida corrigido.pdf [--sem-contas] [--destacar]
GoDocs.exe pedido.pdf nota.docx --conferir --saida conferencia.xlsx [--corrigido nota_corrigida.docx] [--precos]
GoDocs.exe modelo.docx dados.pdf --alocacao --saida organizado.xlsx [--layout arquivo1|arquivo2|nenhum]
GoDocs.exe pasta_pedidos pasta_notas --ferramenta lote --saida conferencia.xlsx
GoDocs.exe a.pdf b.pdf --ferramenta visual --saida comparacao.pdf
GoDocs.exe contrato.pdf --ferramenta cpf --saida marcado.pdf      # também: somas, nfe, juntar_tabelas,
                                                                         # verificar_assinaturas, ocr, comprimir...
GoDocs.exe nota1.xml nota2.xml --ferramenta impostos --saida impostos.xlsx
GoDocs.exe efd.txt pasta_xmls --ferramenta sped --saida sped.xlsx
GoDocs.exe extrato.ofx nota.xml boleto.pdf --ferramenta conciliacao --saida conciliacao.xlsx
GoDocs.exe v1.pdf v2.pdf --ferramenta contratos --saida contrato_comparado.pdf
GoDocs.exe pasta --ferramenta lgpd --saida mapa.xlsx          # também: boletos, fiscais_excel,
GoDocs.exe 00000000000191 --ferramenta receita --saida cnpj.xlsx  # painel
GoDocs.exe --abrir ocr arquivo.pdf                                # abre a tela da ferramenta com o arquivo

GoDocs.exe --funcao duplicadas "arquivos=C:\notas" --saida resultado.xlsx [--email pessoa@empresa.com]
GoDocs.exe --funcao cotacoes --ajuda                              # campos de cada função
```

Código de saída: 0 sem problemas, 1 com problemas ou erro. A tela «Tarefas agendadas» monta o comando de
qualquer função.

## Estrutura

| Arquivo | Função |
|---|---|
| `app.py` | Janela principal (Tkinter), aba de texto e modo linha de comando |
| `ui_inicio.py` | Tela inicial com os cartões das funções e busca |
| `ferramentas_pdf.py`, `ui_ferramentas.py` | Ferramentas de PDF (organizar, converter, editar, segurança) e suas telas |
| `ocr.py` | OCR com o motor do Windows e camada de texto invisível |
| `entradas.py` | Leitura de Word/Excel/CSV e conversão para PDF quando necessário |
| `comparador_core.py`, `paginas.py` | Diferenças palavra a palavra e alinhamento de páginas |
| `corretor.py` | Documento corrigido (por referência e recálculo de contas) |
| `exportadores.py`, `relatorio.py` | Relatórios em PDF, Word e Excel |
| `pedidos_extracao.py`, `pedidos_conferencia.py`, `ui_pedidos.py` | Aba de pedidos e notas |
| `alocacao.py`, `alocacao_export.py`, `ui_alocacao.py` | Aba de alocação |
| `nfe.py` | Leitura do XML da NF-e |
| `dados.py`, `ui_dados.py` | CPF/CNPJ, contas, busca, renomear, juntar tabelas e as telas de dados/automação |
| `lote.py`, `modelos.py`, `historico.py` | Conferência em lote, modelos por fornecedor e histórico |
| `comparacao_visual.py`, `assinatura_digital.py` | Comparação pixel a pixel e assinatura digital (pyHanko) |
| `pasta_automatica.py`, `menu_contexto.py` | Pasta vigiada e menu do botão direito (registro do usuário, sem administrador) |
| `config.py` | Configurações e pasta de dados (local ou da equipe, com trava para gravação simultânea) |
| `painel.py` | Economia por mês e ranking de fornecedores a partir do histórico |
| `fiscal.py` | Impostos da NF-e, chave de acesso, CT-e, NFS-e, SPED e boletos |
| `conciliacao.py` | Leitura de extratos e conciliação com documentos |
| `contratos.py` | Comparação de contratos por cláusula e prioridade |
| `receita.py` | Consulta de CNPJ (BrasilAPI, com cache) |
| `outlook_anexos.py` | Baixa anexos do Outlook (só leitura da caixa) |
| `instalador.py` | Instalação por usuário, atalhos e desinstalação |
| `ui_desktop.py`, `ui_meu_espaco.py`, `espaco.py` | Área de trabalho, Meu espaço e favoritos |
| `correio.py`, `correio_interno.py`, `ui_correio.py`, `cofre.py` | E-mail (Gmail/IMAP/SMTP), correio interno e senhas cifradas pelo Windows |
| `editor_texto.py`, `documento_*.py`, `planilha*.py`, `formulas.py`, `graficos.py`, `apresentacao*.py`, `leitor_pdf.py`, `calculadora.py` | Escritório: texto, planilha, apresentação, leitor de PDF e calculadora |
| `notificacoes.py` | Central de avisos (sino) e verificadores de cada função |
| `ferramenta_simples.py`, `leitura.py`, `guardados.py` | Base das telas de setor: campos, resultado, exportação, ajuda e dados guardados |
| `setor_compras.py`, `setor_vendas.py`, `setor_fiscal.py`, `setor_financeiro.py`, `setor_rh.py`, `qrcodes.py`, `precos.py` | Funções dos setores |
| `vencimentos.py`, `cadastros.py`, `aprovacoes.py`, `regras.py` (+ `ui_*.py`) | Agenda, cadastros com quadro, aprovações e regras |
| `agendamentos.py`, `relatorio_mensal.py`, `acesso.py`, `atualizacao.py`, `versao.py` | Agendador, relatório do mês, modo só conferir e atualização |
| `ajuda.py`, `ajuda_textos.py`, `catalogo_extra.py`, `recursos.py` | Ajuda de cada tela, catálogo de funções e imagens (`assets/`) |
| `revisao.py`, `ui_revisao.py`, `comparar_mais.py` | Revisão das diferenças e comparações extras (versões, tabelas, três versões, selo, limpar envio) |
| `divergencias.py`, `checklists.py`, `em_uso.py` | Divergências e indicadores, listas de verificação e aviso de «em uso por outra pessoa» |
| `classificar.py`, `etiquetas.py`, `scanner.py` | Classificar, separar, dossiê, endireitar; etiquetas; scanner WIA |
| `pagamentos.py` | Conferência de pagamentos, CNAB e certidões |
| `cripto.py`, `backup.py`, `usuarios.py`, `bloqueio.py`, `ui_seguranca.py` | Senha dos dados, cópias de segurança, perfis e bloqueio |
| `fila.py`, `recuperacao.py`, `experiencia.py`, `licenca.py` | Fila de trabalhos, recuperação de arquivos não salvos, assistente/arrastar/aparência/tutorial/erros/módulos e licença |
| `ferramentas_dev/gerar_licenca.py` | Gera arquivos de licença (fica fora do .exe; a chave privada nunca vai para o repositório) |
| `build.py` | Gera o `.exe` único e a versão rápida (zip) |
| `dois_arquivos.py` | Escolha da pasta, gravação dos 2 arquivos e desvio quando a gravação é bloqueada |
| `teste/` | Geradores de arquivos de exemplo (`gerar_*.py`) e testes da interface (`smoke_*.py`) |

## Limitações

- O OCR depende do Windows 10/11 com o idioma instalado (padrão no Brasil).
- Conversões do Office (Word/Excel/PowerPoint → PDF) usam o Microsoft Office instalado; sem ele, a conversão é simplificada.
- Formatos antigos `.doc` e `.xls` não são aceitos: salve como `.docx`/`.xlsx`.
- Assinatura digital: A1 (.pfx/.p12) ou certificado instalado no Windows (A3 com o driver do token/cartão; chaves RSA). A cadeia ICP-Brasil é conferida pelo leitor de PDF ou em validar.iti.gov.br.
- Histórico e modelos ficam em `%APPDATA%\ComparadorPDF` ou na pasta da equipe escolhida; a pasta automática é sempre deste computador.
- Consulta à Receita precisa de internet (usa a BrasilAPI; muitas consultas seguidas podem ser limitadas).
- Anexos do Outlook: precisa do Outlook clássico instalado e aberto com a conta (o "novo Outlook" não aceita automação).
- Conferência de impostos confere as contas e a coerência da nota; não substitui a análise do contador sobre a alíquota correta de cada operação.
- Gmail sem senha: o Google exige uma «credencial de aplicativo» (gratuita) criada uma vez por quem administra o app; sem ela, use senha de app. Outlook.com/Microsoft 365 ainda não são aceitos.
- Correio interno, aprovações e cadastros da equipe funcionam pela «Pasta da equipe» (pasta de rede comum); quem tem acesso à pasta consegue ler os arquivos.
- Os modelos de exportação para sistemas (ERP) e as alíquotas padrão de retenção são ponto de partida: confira com o seu sistema e com o contador.
- Tarefas agendadas só rodam com o computador ligado e o usuário conectado.
- CNAB 400 muda de banco para banco: a leitura cobre o layout mais comum; confira com o manual do seu banco.
- O scanner usa o WIA do Windows (precisa do driver do aparelho instalado).
- O modo de alto contraste troca as cores principais; algumas telas antigas ficam só parcialmente ajustadas.
- A licença vem desligada (`licenca.ATIVA = False`); a assinatura digital de documentos em lote fica para depois.
- Sem certificado de assinatura de código, o Windows SmartScreen e alguns antivírus podem avisar ao abrir o `.exe`.

## Tecnologias

Python, Tkinter, [PyMuPDF](https://pymupdf.readthedocs.io/), python-docx, openpyxl, python-pptx, pdf2docx, Windows.Media.Ocr (winrt), pywin32, [pyHanko](https://github.com/MatthiasValvekens/pyHanko), PyInstaller.
