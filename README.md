# Comparador de PDFs

[![Baixar ComparadorPDF.exe](https://img.shields.io/badge/BAIXAR-ComparadorPDF.exe%20%28Windows%29-2ea44f?style=for-the-badge&logo=windows)](https://github.com/kauanrochagith/comparador-pdf/releases/latest/download/ComparadorPDF.exe)

**[⬇ Clique aqui para baixar o ComparadorPDF.exe](https://github.com/kauanrochagith/comparador-pdf/releases/latest/download/ComparadorPDF.exe)** (Windows 10/11, ~51 MB, não precisa instalar)

Aplicativo desktop para Windows (um único `.exe`, sem navegador) que compara dois documentos e
**sempre devolve 2 arquivos**:

1. **Diferenças** – o que mudou, o que falta e o que sobra entre os dois;
2. **Corrigido** – o documento consertado, incluindo o conteúdo que estava faltando.

Entradas aceitas: **PDF, Word (.docx), Excel (.xlsx/.xlsm) e CSV**.
Saídas: **PDF, Word ou Excel** (no Excel, com fórmulas).

![Tela do aplicativo](teste/gui.png)

## Abas

| Aba | Para quê | Exemplo |
|---|---|---|
| **Pedidos e notas** | Confere itens por código: quantidade, preço unitário, total, marca e modelo. Lê tabelas de vários layouts (com ou sem linhas de grade). | Pedido × nota fiscal, pedido × tabela de preços, planilha × PDF |
| **Alocação** | Arquivo 1 é o *modelo* (tópicos/setores e quem vai em cada); arquivo 2 tem os dados das pessoas. Gera o arquivo 2 reorganizado conforme o modelo. Layout do resultado: do arquivo 1, do arquivo 2 ou nenhum. | Lista de servidores por setor |
| **Documentos (texto)** | Compara texto palavra a palavra e alinha páginas (detecta páginas faltando). Corrige pelo outro documento e refaz contas erradas (`1 + 1 = 3` → `1 + 1 = 2`). | Versões de um contrato ou relatório |

## Download

1. Clique em **[Baixar ComparadorPDF.exe](https://github.com/kauanrochagith/comparador-pdf/releases/latest/download/ComparadorPDF.exe)**. O download começa direto.
2. Abra o arquivo baixado (fica na pasta *Downloads*). Não precisa instalar.
3. Se aparecer **"O Windows protegeu o computador"**, clique em **Mais informações → Executar assim mesmo**
   (isso acontece porque o programa não tem assinatura digital paga).

Versões anteriores e notas de cada versão: página de [Releases](https://github.com/kauanrochagith/comparador-pdf/releases).

> Em computadores com antivírus corporativo (ex.: WithSecure DataGuard), a gravação em pastas
> protegidas pode ser bloqueada para programas fora de `C:\Program Files`. Nesse caso o app salva
> em `%LOCALAPPDATA%\ComparadorPDF\Saidas` e avisa; para salvar direto na pasta escolhida, o TI
> precisa liberar o `.exe` no antivírus.

## Rodar a partir do código

Requer Python 3.12+.

```bash
pip install -r requirements.txt
python app.py
```

Gerar o `.exe`:

```bash
python -m PyInstaller --noconfirm --onefile --windowed --name ComparadorPDF --distpath . --workpath build --specpath build app.py
```

### Linha de comando

```bash
ComparadorPDF.exe original.pdf nova.docx --saida diferencas.pdf [--anotado]
ComparadorPDF.exe errado.pdf referencia.pdf --corrigir --saida corrigido.pdf [--sem-contas] [--destacar]
ComparadorPDF.exe pedido.pdf nota.docx --conferir --saida conferencia.xlsx [--corrigido nota_corrigida.docx] [--precos]
ComparadorPDF.exe modelo.docx dados.pdf --alocacao --saida organizado.xlsx [--layout arquivo1|arquivo2|nenhum]
```

## Estrutura

| Arquivo | Função |
|---|---|
| `app.py` | Janela principal (Tkinter), aba de texto e modo linha de comando |
| `entradas.py` | Leitura de Word/Excel/CSV e conversão para PDF quando necessário |
| `comparador_core.py`, `paginas.py` | Diferenças palavra a palavra e alinhamento de páginas |
| `corretor.py` | Documento corrigido (por referência e recálculo de contas) |
| `exportadores.py`, `relatorio.py` | Relatórios em PDF, Word e Excel |
| `pedidos_extracao.py`, `pedidos_conferencia.py`, `ui_pedidos.py` | Aba de pedidos e notas |
| `alocacao.py`, `alocacao_export.py`, `ui_alocacao.py` | Aba de alocação |
| `dois_arquivos.py` | Escolha da pasta, gravação dos 2 arquivos e desvio quando a gravação é bloqueada |
| `teste/` | Geradores de arquivos de exemplo (`gerar_*.py`) e testes da interface (`smoke_*.py`) |

## Limitações

- PDFs escaneados (só imagem, sem texto) não são lidos; seria preciso OCR.
- Formatos antigos `.doc` e `.xls` não são aceitos: salve como `.docx`/`.xlsx`.

## Tecnologias

Python, Tkinter, [PyMuPDF](https://pymupdf.readthedocs.io/), python-docx, openpyxl, PyInstaller.
