# Leitor Shaolin

Leitor de cartões-resposta em PDF: identifica a inscrição pelo QR Code, mede
as bolhas preenchidas e gera uma planilha Excel por PDF, com as respostas de
cada página, além de uma planilha consolidada de cartões para importação.

## O que o projeto faz

O fluxo de uma página é:

```text
PDF -> imagem a 300 DPI -> leitura do QR Code -> alinhamento da página
    -> detecção das 200 bolhas -> percentual de preenchimento
    -> classificação das 40 questões -> linha no Excel
```

O cartão suportado tem **4 blocos × 10 questões × 5 alternativas (A–E)**,
totalizando 40 questões e 200 bolhas. A medição considera apenas o interior
de cada bolha, descartando a borda impressa; uma bolha vazia fica próxima de
0% e uma bolha pintada fica próxima de 100%.

## Estrutura do projeto

```text
Leitor Shaolin/
├── entrada/                 # PDFs que serão processados
├── saida/
│   ├── debug/               # imagens de conferência geradas
│   ├── <nome_do_pdf>_<AAAA-MM-DD>.xlsx  # uma planilha completa por PDF
│   ├── Cartões <Geral|Social> CRM[ - <escola>].xlsx  # planilha consolidada
│   └── Cartões <Geral|Social> CRM[ - <escola>].xml   # opcional, XML 2003
├── config.py                # valores iniciais dos dados da prova
├── interface.py             # interface gráfica em CustomTkinter
├── main.py                  # Passo 1: leitura do QR Code
├── bolhas.py                # Passo 2: detecção e medição das bolhas
├── teste_bolhas.py          # teste do Passo 2 em todas as páginas
├── planilha.py              # Passo 3: integração e geração das planilhas
├── debug_imagens.py         # organização das pastas e nomes das imagens
├── requirements.txt
└── README.md
```

## Instalação

Requisitos: Python 3.12 e as dependências de `requirements.txt`.

No PowerShell, a partir da pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Se a ativação do ambiente virtual estiver bloqueada pelo PowerShell, use o
interpretador diretamente:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

O projeto usa principalmente `pymupdf`, `opencv-python`, `numpy`,
`pyzbar` (reserva para a leitura do QR Code), `openpyxl` e `customtkinter`
(interface gráfica). No Windows, o `pyzbar` pode exigir a DLL do zbar
instalada; o OpenCV é tentado primeiro.

## Configuração da prova

Os valores iniciais ficam em `config.py` e também podem ser preenchidos
diretamente na interface gráfica:

```python
qtd_questoes = 20        # qualquer valor de 1 a 40; padrão da interface: 20
tipo_cartao = ""         # "G" para Geral ou "S" para Social
data_prova = ""          # DD-MM-AAAA
nome_escola = ""         # preencha para vestibular escolar; vazio = não escolar
gerar_xml_2003 = False   # gera também a planilha de cartões em XML 2003
```

A data deve estar no formato `DD-MM-AAAA`. Na interface, o tipo do cartão e a
data começam vazios e precisam ser preenchidos; a quantidade já vem com `20`.
Ao digitar a data, os traços são inseridos automaticamente e o campo aceita no
máximo 8 dígitos (`DDMMAAAA`). O campo de quantidade aceita apenas números de
1 a 40, com no máximo 2 caracteres.
A interface carrega esses valores de `config.py` como ponto de partida e usa o
que for alterado na tela na execução atual; para tornar uma alteração permanente,
edite `config.py`.
Se `nome_escola` estiver preenchido, o sistema considera automaticamente que o
vestibular é escolar e inclui o colégio no lote e no nome do arquivo. Se o campo
estiver vazio, considera vestibular não escolar e omite essa parte; ele é o
único campo opcional. A planilha completa continua com as 40 colunas de
questões; `qtd_questoes` controla quantas respostas aparecem na coluna
`Respostas` da planilha de cartões.
A opção `gerar_xml_2003` define o estado inicial da caixa **Gerar também
planilha XML 2003 dos cartões** na interface. Quando marcada, além do arquivo
`.xlsx`, o pipeline grava a mesma planilha de Cartões CRM no formato XML
Spreadsheet 2003 (`.xml`). A planilha `.xlsx` continua sendo gerada normalmente.

## Como usar pela interface

Execute:

```powershell
python interface.py
```

Na tela:

1. O primeiro PDF da pasta `entrada/` (em ordem alfabética) já aparece
   selecionado no campo **Arquivo PDF**. Use **Selecionar PDF** para trocar o
   arquivo; a janela de escolha abre na pasta `entrada/`.
2. Selecione **Geral** ou **Social**.
3. Informe a data da prova, por exemplo `27-11-2026`; os traços são inseridos
   automaticamente.
4. Confirme a quantidade de questões (já vem com `20`; pode ser qualquer valor
   de 1 a 40, com no máximo 2 dígitos).
5. Preencha o nome da escola somente para vestibular escolar.
6. Marque **Gerar também planilha XML 2003 dos cartões** se precisar do arquivo
   `.xml` além da planilha `.xlsx` normal.
7. O botão **Processar** é habilitado quando PDF, tipo, data e quantidade estão
   válidos.
8. Acompanhe o andamento na aba **Logs**. Se alguma página tiver QR Code não
   lido ou quantidade de bolhas diferente de 200, ela aparece na aba
   **Páginas para revisão**, com arquivo, página, inscrição e motivo.

O processamento roda em segundo plano, sem travar a janela. As planilhas são
gravadas em `saida/` e as imagens de conferência em `saida/debug/`.

## Como usar pela linha de comando

1. Coloque os PDFs na pasta `entrada/`.
2. Ajuste `config.py` e execute o pipeline completo para gerar o Excel:

```powershell
python planilha.py
```

Também é possível processar somente um PDF:

```powershell
python planilha.py "entrada\meu_arquivo.pdf"
```

Comandos das etapas separadas:

```powershell
# Passo 1: imprime a inscrição lida no QR Code de cada página
python main.py

# Passo 2: testa todas as páginas e mostra as leituras e avisos
python teste_bolhas.py
python teste_bolhas.py "entrada\meu_arquivo.pdf"

# Passo 2 para uma página específica (debug detalhado)
python bolhas.py "entrada\meu_arquivo.pdf" 1
```

As imagens de conferência são gravadas em uma pasta própria por leitura:

```text
saida/debug/<nome_do_pdf>_<AAAA-MM-DD>/
saida/debug/<nome_do_pdf>_<AAAA-MM-DD>_2/   # mesma leitura repetida no dia
```

Dentro dela, cada imagem usa a inscrição lida no QR e o número da página, por
exemplo `CAN-467424-PUCGO_pagina_001.png`. Quando o QR não é lido, o nome fica
`SEM-QR_pagina_001.png`. As pastas são criadas automaticamente e nunca
sobrescrevem uma leitura anterior.

A planilha final é gerada por PDF, em:

```text
saida/<nome_do_pdf>_<AAAA-MM-DD>.xlsx
```

Por exemplo, `entrada/PROVAS TESTE.pdf` gera
`saida/PROVAS_TESTE_2026-11-27.xlsx`. O nome do PDF passa pela mesma
normalização das imagens (sem acentos; espaços e pontuação viram `_`). Se
houver vários PDFs em `entrada/`, cada um gera sua própria planilha. Executar
o mesmo PDF novamente no mesmo dia substitui a planilha daquele PDF; feche o
arquivo no Excel antes de executar novamente, pois o Windows bloqueia a
substituição de arquivos abertos.

Além das planilhas por PDF, o pipeline gera uma única planilha consolidada com
todos os cartões processados:

```text
saida/Cartões Geral CRM.xlsx
saida/Cartões Social CRM - Colégio Teste.xlsx
```

Quando a opção **Gerar também planilha XML 2003 dos cartões** está marcada (ou
`gerar_xml_2003 = True` no `config.py` para a linha de comando), o mesmo
conteúdo também é gravado como XML Spreadsheet 2003:

```text
saida/Cartões Geral CRM.xml
saida/Cartões Social CRM - Colégio Teste.xml
```

O sufixo com o colégio só é incluído quando o nome da escola está preenchido
(no campo da interface ou em `config.nome_escola`). Se houver vários PDFs em
`entrada/`, todos os cartões são reunidos nesse mesmo arquivo, na ordem em que
os PDFs e as páginas foram processados. Feche os arquivos `.xlsx` e `.xml` no
Excel antes de executar novamente, pois o Windows bloqueia a substituição de
arquivos abertos.

## Formato da planilha

O arquivo `saida/<nome_do_pdf>_<AAAA-MM-DD>.xlsx` tem uma linha por página
processada:

| Coluna | Conteúdo |
| --- | --- |
| `Inscrição` | texto lido no QR Code (ex.: `CAN-467424-PUCGO`) |
| `Q1` … `Q40` | letra marcada (`A`–`E`) ou `*` |
| `Arquivo` | nome do PDF de origem |
| `Página` | número da página no PDF |
| `Status` | `OK` ou `REVISAR` |

A classificação usa dois limites definidos no topo de `planilha.py`:

```python
LIMITE_MARCADA = 50  # acima deste valor a bolha é considerada marcada
LIMITE_VAZIA = 15    # abaixo deste valor a bolha é considerada vazia
```

- todas as 5 bolhas abaixo de `LIMITE_VAZIA` → `*` (questão em branco);
- exatamente 1 bolha acima de `LIMITE_MARCADA` e as outras abaixo de
  `LIMITE_VAZIA` → a letra;
- qualquer outro caso (duas ou mais marcadas ou valor intermediário) → `*`.

O `Status` é `OK` somente quando o QR Code foi lido e foram detectadas as
200 bolhas. Caso contrário, é `REVISAR`, e a página continua registrada no
Excel com `*` nas questões que não puderam ser lidas.

### Planilha de cartões

O arquivo consolidado tem uma aba `Cartões` e uma linha por cartão com pelo menos
uma alternativa A-E marcada. Cartões que ficam totalmente com `*` são omitidos:

| Coluna | Conteúdo |
| --- | --- |
| `Inscrição` | inscrição lida no QR Code |
| `Respostas` | respostas na mesma célula, sem separador (ex.: `DABCBDADCBDAABBCACCC`); questões inválidas ficam com `*` |
| `Lote de Apuração` | `DD/MM/AAAA - Unificado Geral Prova`, acrescido de ` - <escola>` quando o nome da escola está preenchido |
| `Prova` | sempre `1`, para controle interno |

Exemplos de lote:

```text
27/11/2026 - Unificado Geral Prova
27/11/2026 - Unificado Social Prova - Colégio Teste
```

A quantidade de respostas vem de `config.qtd_questoes` (ou do campo preenchido
na interface, entre 1 e 40) e o restante das informações vem de
`config.tipo_cartao`, `config.data_prova` e `config.nome_escola`.

O arquivo XML 2003 opcional tem a mesma aba, as mesmas quatro colunas e os
mesmos dados do arquivo `.xlsx`; ele pode ser aberto diretamente pelo Excel.

## Status atual

### Concluído

| Etapa | Arquivos | Situação |
| --- | --- | --- |
| 1. Leitura do QR Code | `main.py` | Funcionando |
| 2. Detecção e medição das bolhas | `bolhas.py`, `teste_bolhas.py` | Funcionando |
| 3. Integração e planilha Excel | `planilha.py` | Funcionando |
| 4. Planilha consolidada de cartões | `planilha.py`, `config.py` | Funcionando |
| 5. Planilha de cartões em XML 2003 (opcional) | `planilha.py`, `config.py` | Funcionando |
| 6. Interface gráfica | `interface.py` | Funcionando |

Validação feita com o PDF de exemplo `entrada/PROVAS TESTE.pdf` (11 páginas):

```text
Páginas processadas: 11
Páginas com 200 bolhas: 11
Páginas com falha: 0
Status no Excel: 11 OK, 0 REVISAR
Planilha de cartões: 9 linhas, 20 respostas por linha
```

O `teste_bolhas.py` valida todas as páginas sem gabarito fixo: confere a
estrutura da grade, os percentuais, a presença do QR Code e gera as imagens de
debug. O `planilha.py` reaproveita `main.ler_qr` e
`bolhas.analisar_pagina`, sem duplicar a lógica de leitura.

### Ainda não implementado

- Comparação automática com um gabarito ou cálculo de nota.
- Suporte a outros layouts de cartão além de 4 blocos × 10 × 5.
- Versão web da interface para operação remota.

### Limitações e observações

- Os parâmetros de detecção foram calibrados para este cartão a 300 DPI.
- A coluna `Inscrição` usa o texto completo do QR Code. Se for necessário
  apenas o número, é preciso ajustar `processar_pagina` em `planilha.py`.
- Questões em branco ou com mais de uma marcação aparecem como `*`; o
  `Status` da página não muda por causa disso, pois ele depende da leitura do
  QR e da quantidade de bolhas.
- Cartões sem nenhuma alternativa A-E reconhecida continuam na planilha completa,
  mas são omitidos da planilha consolidada de cartões.
- Páginas com QR não lido ou quantidade de bolhas diferente de 200 devem ser
  conferidas usando as imagens em `saida/debug/`.
