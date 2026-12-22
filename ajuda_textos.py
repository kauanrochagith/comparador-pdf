"""Textos de ajuda de cada função (formato descrito em ajuda.registrar)."""
from ajuda import registrar

registrar("""
@area_trabalho
P: É a sua mesa de trabalho dentro do app, parecida com a área de trabalho do Windows: ícones das funções, arquivos e pastas que você mais usa, notas adesivas e tarefas.
1. Dê dois cliques num ícone para abrir (ou um clique, se ligar essa opção em Personalizar).
2. Arraste um ícone para mudar de lugar.
3. Clique com o botão direito no fundo para adicionar atalhos, criar nota, trocar o papel de parede ou personalizar.
4. Clique com o botão direito num ícone para renomear, remover ou ver a explicação da função.
5. Use o botão Iniciar (canto inferior esquerdo) para achar qualquer função.
D: O sino na barra de baixo mostra avisos do app, como boletos perto de vencer e tarefas com prazo. Os avisos ficam só dentro do app.
D: As funções abertas ficam na barra de baixo; clique para voltar a elas sem perder o que preencheu.
D: Na tela de qualquer função, o botão ☆ coloca essa função na área de trabalho.

@inicio
P: Mostra todas as funções do app em cartões, separadas por categoria. Clique num cartão para abrir a função.
1. Procure a função pela categoria ou digite no campo Buscar (ex.: "boleto", "juntar", "nota").
2. Clique no cartão.
D: A busca ignora acentos e procura também na descrição.
- Buscar: Digite parte do nome ou do que você quer fazer; os cartões são filtrados na hora.

@comparar
P: Compara duas versões de um documento (PDF, Word ou Excel) palavra por palavra e gera dois arquivos: um mostrando as diferenças e outro com o documento corrigido.
1. Em «PDF Original (A)», escolha a versão antiga ou correta.
2. Em «Nova Versão (B)», escolha a versão nova ou que tem erros.
3. Clique em Comparar para ver as diferenças na tabela.
4. Clique em «Gerar os 2 arquivos» para salvar as diferenças e o corrigido de uma vez.
D: PDFs escaneados são lidos com OCR automaticamente.
D: Verde = adicionado, vermelho = removido, amarelo = alterado.
- PDF Original (A): A versão de referência (a antiga, ou a que está certa).
- Nova Versão (B): A versão a conferir (a nova, ou a que pode ter erros).
- Ignorar maiúsculas/minúsculas: Não conta como diferença "Valor" × "valor".
- Ignorar pontuação: Não conta como diferença vírgulas, pontos e similares.
- Lado a lado: O PDF de diferenças mostra as duas versões, uma ao lado da outra.
- Nova versão anotada: O PDF de diferenças é a versão B com as mudanças marcadas e comentadas.
- Corrigir qual PDF: Qual dos dois documentos será corrigido no arquivo "corrigido".
- Usar o outro PDF como referência: Onde for diferente, copia o texto do outro documento.
- Corrigir contas erradas: Refaz contas escritas no texto (ex.: 1 + 1 = 3 vira 1 + 1 = 2).
- Destacar em verde: Pinta de verde o que foi corrigido, para facilitar a conferência.
- Incluir páginas que faltam: Páginas que só existem no outro documento são copiadas na posição certa.
- Remover páginas que só existem: Tira do corrigido as páginas que não existem no outro.
- Comparar: Faz a comparação e mostra o resultado na tabela, sem salvar nada.
- Gerar os 2 arquivos: Salva de uma vez o arquivo de diferenças e o corrigido.
- Só diferenças: Salva só o arquivo de diferenças (fica ativo depois de comparar).
- Só corrigido: Salva só o documento corrigido.
- Revisar na tela: Abre a revisão: uma diferença de cada vez, com aceitar, rejeitar, comentar e relatório com selo.

@pedidos
P: Confere pedido × nota fiscal, planilha × PDF ou pedido × tabela de preços: códigos, quantidades, preços e totais. Gera a conferência em Excel e o documento corrigido.
1. Escolha o arquivo de referência (o pedido ou a tabela de preços).
2. Escolha o documento a conferir (a nota, o XML da NF-e ou a planilha do fornecedor).
3. Escolha o tipo de conferência e clique em Conferir.
4. Veja na tabela os itens divergentes e clique em «Gerar os 2 arquivos».
D: Aceita PDF, Excel, Word, CSV e XML da NF-e.
D: Se um fornecedor tem colunas diferentes, ensine uma vez em «Modelos de fornecedor».
D: Cada conferência entra no Histórico e no painel de Economia.

@alocacao
P: Reorganiza uma lista de pessoas por tópico ou setor seguindo um modelo, e mostra quem está faltando ou sobrando.
1. Arquivo 1: o modelo (quem deveria estar em cada tópico).
2. Arquivo 2: os dados das pessoas, que podem estar incompletos.
3. Escolha o layout do resultado: o do arquivo 1, o do arquivo 2 ou uma lista simples.
4. Gere os arquivos em PDF, Word ou Excel.

@lote
P: Confere muitos documentos de uma vez: uma pasta de pedidos contra uma pasta de notas. O app forma os pares sozinho (pelos códigos e números) e gera um Excel consolidado.
1. Escolha a pasta dos pedidos e a pasta das notas.
2. Clique em Conferir e revise os pares encontrados.
3. Gere o Excel e, se quiser, os documentos corrigidos.
D: Arquivos sem par aparecem na aba Avisos do Excel.

@visual
P: Compara dois PDFs como imagem, pixel a pixel. Serve para achar carimbos, assinaturas, logotipos e imagens alterados, que a comparação de texto não vê.
1. Escolha os dois PDFs.
2. Ajuste a sensibilidade, se precisar.
3. Gere o PDF com as diferenças circuladas.
- Sensibilidade: Mais alta acha diferenças menores, mas pode marcar ruído de digitalização.
- Resolução: Mais pontos por polegada dão mais detalhe, mas o processamento fica mais lento.

@contratos
P: Compara duas versões de um contrato cláusula por cláusula e classifica cada mudança pelo risco: vermelho para prazo, multa, reajuste e rescisão; laranja e amarelo para os demais.
1. Escolha a versão anterior e a nova.
2. Clique em Comparar e salve o PDF.
D: Leia sempre as mudanças vermelhas antes de assinar.

@impostos
P: Confere as contas dos impostos da NF-e (ICMS, IPI, PIS e COFINS: base × alíquota), os totais, o valor da nota, a chave de acesso, o NCM e as suas regras personalizadas.
1. Adicione os XMLs das notas.
2. Se quiser, informe a tabela de NCM (alíquotas esperadas).
3. Clique em Conferir e salve o Excel com os erros e avisos.
D: Confere as contas e a coerência da nota, mas não substitui o contador na escolha da alíquota correta.

@fiscais_excel
P: Coloca vários XMLs (NF-e, CT-e e NFS-e) numa planilha só, com as contas de cada documento conferidas.
1. Adicione os XMLs (pode ser uma pasta inteira).
2. Clique em Gerar e salve o Excel.

@sped
P: Cruza o arquivo do SPED (EFD ICMS/IPI) com a pasta de XMLs: mostra notas escrituradas sem XML, XMLs não escriturados e valores ou ICMS diferentes.
1. Escolha o arquivo .txt do SPED.
2. Escolha a pasta com os XMLs.
3. Clique em Conferir e salve o Excel.

@boletos
P: Confere boletos em PDF: dígitos da linha digitável, banco, vencimento e valor, e se o valor escrito bate com o do código de barras e com a nota.
1. Adicione os boletos (PDF).
2. Se quiser, informe a nota ou o pedido de referência.
3. Clique em Conferir.
D: Os vencimentos encontrados entram na Agenda de vencimentos e geram avisos no sino.

@conciliacao
P: Concilia o extrato do banco com os documentos: diz o que foi pago, o que falta pagar e os lançamentos do extrato sem documento.
1. Escolha o extrato (OFX, CSV, Excel ou PDF).
2. Adicione as notas (XML), boletos, CT-e ou uma planilha de contas a pagar.
3. Ajuste a tolerância de datas e clique em Conciliar.
- Tolerância de datas: Quantos dias de diferença aceitar entre o vencimento e o pagamento no extrato.
- Só os pagamentos: Ignora as entradas (créditos) do extrato e concilia só as saídas.

@painel
P: Mostra quanto as conferências evitaram pagar a mais, mês a mês, e o ranking dos fornecedores que mais erram. Também mostra a economia por centro de custo.
1. Escolha o período (AAAA-MM), se quiser.
2. Clique em Atualizar.
3. Exporte o Excel com gráficos para apresentar à diretoria.
- De (AAAA-MM): Primeiro mês do período, ex.: 2026-01. Vazio = desde o começo.
- Até: Último mês do período. Vazio = até hoje.

@nfe
P: Abre o XML de uma NF-e e mostra os itens e os dados da nota numa planilha do Excel.
1. Escolha o XML.
2. Salve a planilha.

@receita
P: Consulta na Receita Federal (pela internet) a situação cadastral de CNPJs: ativa, inapta ou baixada, além de razão social, endereço e atividade.
1. Digite os CNPJs ou escolha um documento que os contenha.
2. Clique em Consultar.
D: Precisa de internet. Muitas consultas seguidas podem ser limitadas pelo serviço.

@lgpd
P: Procura dados pessoais (CPF, RG, e-mail, telefone, cartão, PIS, data de nascimento e dados de saúde) em todos os arquivos de uma pasta e classifica o risco de cada arquivo.
1. Escolha a pasta.
2. Clique em Mapear e salve o Excel.
D: No relatório, os dados aparecem mascarados, para que o próprio relatório não vire um risco.

@cpf
P: Encontra todos os CPFs e CNPJs do documento (inclusive o CNPJ com letras) e marca os inválidos no PDF.
1. Escolha o arquivo.
2. Gere o PDF marcado e a lista em Excel.

@somas
P: Confere as contas do documento: quantidade × preço, soma dos itens e contas escritas no texto. Inclui uma página de resumo no final.
1. Escolha o arquivo.
2. Gere o PDF conferido.

@busca
P: Procura uma palavra, um CPF, um valor ou um número de nota em todos os arquivos de uma pasta, inclusive PDFs escaneados.
1. Escolha a pasta.
2. Digite o que procurar e escolha o modo da busca.
3. Clique em Buscar. Dê dois cliques num resultado para abrir o arquivo.

@juntar_tabelas
P: Junta as tabelas de itens de vários PDFs e planilhas numa única planilha do Excel, com uma coluna dizendo de qual arquivo veio cada linha.

@renomear
P: Renomeia os arquivos pelo conteúdo, com nomes como "Nota fiscal 123 - Empresa - data".
1. Escolha a pasta.
2. Ajuste o modelo do nome.
3. Clique em Ver prévia, confira e aplique.
D: Nada é renomeado antes de você ver a prévia.

@modelos
P: Ensina ao app as colunas de cada fornecedor (qual coluna é o código, a quantidade, o preço…). Basta fazer uma vez por fornecedor.

@historico
P: Lista tudo o que foi conferido, com o resultado e os arquivos gerados. Cada registro é selado (trilha de auditoria): se alguém alterar ou apagar um registro, a verificação de integridade acusa.
- Verificar integridade: Confere os selos de todos os registros e diz se algum foi alterado ou apagado.
- Este arquivo já foi conferido: Escolha um arquivo para saber se ele já passou por conferência (mesmo se foi renomeado).

@pasta_auto
P: Vigia uma pasta: cada arquivo que chega é processado sozinho (OCR, comprimir, conferir impostos, boletos…). Também pode baixar anexos do Outlook para essa pasta.
1. Escolha a pasta de entrada, a de saída e a ação.
2. Clique em Começar. Deixe o app aberto.

@menu_contexto
P: Coloca as ferramentas do app no clique com o botão direito do Windows, em cima dos arquivos PDF, XML, Excel e outros. Não precisa ser administrador.

@equipe
P: Faz o histórico, os modelos, as aprovações e o correio interno ficarem numa pasta de rede compartilhada pela equipe.
1. Escolha a pasta de rede (ex.: \\\\servidor\\Compras).
2. Confirme. Os dados atuais são levados para lá.

@instalar
P: Instala o app neste computador, só para o seu usuário: cria atalhos no Menu Iniciar e na área de trabalho do Windows e um desinstalador. Não precisa ser administrador.

@juntar
P: Junta vários PDFs (e imagens) num único arquivo, na ordem da lista.
1. Adicione os arquivos.
2. Arrume a ordem com Subir e Descer.
3. Clique em Juntar e escolha onde salvar.

@dividir
P: Separa um PDF em vários arquivos: por intervalos, a cada N páginas ou uma página por arquivo.

@remover
P: Exclui as páginas escolhidas do PDF e salva uma cópia.

@extrair
P: Cria um novo PDF só com as páginas escolhidas.

@organizar
P: Mostra as miniaturas das páginas para você reordenar (arrastando), girar, excluir e inserir páginas.

@girar
P: Gira todas as páginas ou só algumas (90°, 180° ou 270°).

@comprimir
P: Diminui o tamanho do PDF recomprimindo as imagens. Bom para enviar por e-mail.
D: «Forte» deixa o arquivo menor, mas as imagens perdem qualidade.

@reparar
P: Tenta recuperar um PDF danificado, que não abre ou abre com erro.

@ocr
P: Reconhece o texto de PDFs escaneados (em português, com o OCR do próprio Windows). O PDF passa a permitir copiar e pesquisar o texto.

@jpg_pdf
P: Converte imagens (JPG, PNG…) em PDF. Cada imagem vira uma página.

@digitalizar
P: Transforma fotos de documentos (tiradas com o celular) em PDF limpo: corrige a perspectiva, deixa o fundo branco e reconhece o texto.

@word_pdf
P: Converte documentos do Word em PDF (usa o Microsoft Word, se estiver instalado).

@excel_pdf
P: Converte planilhas do Excel em PDF.

@ppt_pdf
P: Converte apresentações do PowerPoint em PDF.

@html_pdf
P: Converte uma página da internet (endereço) ou um arquivo .html em PDF.

@pdf_jpg
P: Converte cada página do PDF em imagem, ou extrai as imagens que estão dentro do PDF.

@pdf_word
P: Converte o PDF num documento do Word editável. Se o PDF for escaneado, usa OCR.

@pdf_excel
P: Leva as tabelas do PDF para o Excel (uma aba por tabela), com os números como números.

@pdf_ppt
P: Transforma cada página do PDF num slide do PowerPoint.

@pdf_pdfa
P: Converte para PDF/A, o formato exigido para arquivamento de longo prazo (órgãos públicos, processos).

@editar
P: Adiciona texto, imagens e realces ao PDF, ou cobre partes da página.

@numeros
P: Numera as páginas na posição e no formato que você quiser (ex.: "Página 1 de 10").

@marca
P: Aplica um texto (ex.: CONFIDENCIAL) ou uma imagem (ex.: logotipo) como marca d'água, por cima ou por trás do conteúdo.

@recortar
P: Corta as margens ou uma área das páginas.

@proteger
P: Protege o PDF com senha (criptografia AES-256) e permite bloquear impressão, cópia e edição.
D: Guarde a senha: sem ela não é possível abrir o arquivo.

@desbloquear
P: Remove a senha e as restrições do PDF. Você precisa saber a senha.

@assinar
P: Coloca a imagem da sua assinatura no PDF: desenhada com o mouse, digitada ou de uma foto. É uma assinatura visual, sem validade jurídica de certificado. Para isso, use «Assinatura digital».

@assinar_digital
P: Assina o PDF com certificado digital ICP-Brasil (A1 em arquivo .pfx, ou A3 em token/cartão instalado no Windows), no padrão PAdES, com validade jurídica.
1. Escolha o PDF.
2. Escolha o certificado: arquivo .pfx (e senha) ou um certificado instalado no Windows.
3. Clique em Assinar.
D: Para assinar vários PDFs de uma vez, use «Assinar em lote».
D: Você recebe um aviso no sino quando o certificado está perto de vencer.

@verificar_assinaturas
P: Mostra quem assinou o PDF, quando, e se o arquivo foi alterado depois da assinatura.

@ocultar
P: Apaga de verdade (não só cobre) CPFs, e-mails, telefones e outros dados do PDF, para compartilhar o arquivo com segurança.
""")
