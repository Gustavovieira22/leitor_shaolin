"""
Leitor Shaolin - Passo 3: integração do QR Code e das bolhas no Excel.

Para cada página dos PDFs de entrada/:
  - lê a inscrição no QR Code com main.ler_qr;
  - mede as bolhas com bolhas.analisar_pagina;
  - classifica cada questão conforme LIMITE_MARCADA e LIMITE_VAZIA;
  - grava uma linha em saida/<nome_do_pdf>_<AAAA-MM-DD>.xlsx.

Depois de processar todos os PDFs, gera também uma planilha consolidada de
cartões em saida/Cartões <Geral|Social> CRM[ - <escola>].xlsx, com as colunas
Inscrição, Respostas, Lote de Apuração e Prova. Os dados da prova podem vir de
config.py ou dos parâmetros passados por processar_pdfs; cartões sem nenhuma
alternativa marcada não entram nessa planilha. Opcionalmente, a mesma planilha
de cartões também pode ser gerada no formato XML Spreadsheet 2003 (.xml).

Cada PDF gera sua própria planilha completa, nomeada com o nome do arquivo
lido e a data do dia da execução.

Uso:
    python planilha.py [caminho_do_pdf]
    python interface.py
"""

import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from typing import Callable

import cv2
import pymupdf
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

import bolhas
import config
from debug_imagens import criar_pasta_debug, nome_seguro
from main import ler_qr as ler_qr_do_main

# ---------------------------------------------------------------------------
# Parâmetros fáceis de ajustar (percentuais medidos dentro de cada bolha)
# ---------------------------------------------------------------------------
LIMITE_MARCADA = 50  # acima deste valor a bolha é considerada marcada
LIMITE_VAZIA = 15    # abaixo deste valor a bolha é considerada vazia

TOTAL_BOLHAS = bolhas.TOTAL_LINHAS * bolhas.TOTAL_COLUNAS  # 200
TOTAL_QUESTOES = 40

PASTA_RAIZ = Path(__file__).resolve().parent
PASTA_ENTRADA = PASTA_RAIZ / "entrada"
PASTA_SAIDA = PASTA_RAIZ / "saida"

# Namespaces usados pelo formato XML Spreadsheet 2003, aberto pelo Excel.
NAMESPACE_PLANILHA_XML = "urn:schemas-microsoft-com:office:spreadsheet"
NAMESPACE_OFFICE_XML = "urn:schemas-microsoft-com:office:office"
NAMESPACE_EXCEL_XML = "urn:schemas-microsoft-com:office:excel"

CABECALHO = (
    ["Inscrição"]
    + [f"Q{questao}" for questao in range(1, TOTAL_QUESTOES + 1)]
    + ["Arquivo", "Página", "Status"]
)
CABECALHO_CARTOES = ["Inscrição", "Respostas", "Lote de Apuração", "Prova"]


def classificar_questao(item):
    """Classifica uma questão conforme as regras de marcação.

    Devolve a letra quando exatamente uma bolha está acima de
    LIMITE_MARCADA e todas as outras estão abaixo de LIMITE_VAZIA.
    Nos demais casos (em branco, duas ou mais marcadas ou valor
    intermediário) devolve "*".
    """
    marcadas = [
        letra for letra in bolhas.LETRAS if item[letra] > LIMITE_MARCADA
    ]
    if len(marcadas) != 1:
        return "*"  # nenhuma marcada (em branco) ou duas ou mais marcadas

    letra = marcadas[0]
    outras = [
        alternativa
        for alternativa in bolhas.LETRAS
        if alternativa != letra
    ]
    if all(item[alternativa] < LIMITE_VAZIA for alternativa in outras):
        return letra

    return "*"  # alguma outra bolha ficou com valor intermediário


def ler_qr_da_pagina(caminho_pdf, numero_pagina):
    """Renderiza a página e reaproveita o leitor de QR Code do main.py."""
    imagem_rgb = bolhas.renderizar_pagina(caminho_pdf, numero_pagina)
    imagem_cinza = cv2.cvtColor(imagem_rgb, cv2.COLOR_RGB2GRAY)
    return ler_qr_do_main(imagem_cinza)


def processar_pagina(
    caminho_pdf,
    numero_pagina,
    pasta_debug=None,
    log: Callable[[str], None] | None = print,
):
    """Lê o QR e as bolhas de uma página e devolve uma linha do Excel.

    pasta_debug deve ser a pasta exclusiva do PDF, criada uma vez em
    processar_pdf(); quando não é informada, bolhas.analisar_pagina cria uma
    pasta própria. `log` recebe as mensagens de andamento (a interface gráfica
    usa um callback que envia o texto para a tela).
    """
    registrar = log or (lambda _mensagem: None)
    motivos = []
    inscricao = None
    try:
        inscricao = ler_qr_da_pagina(caminho_pdf, numero_pagina)
    except Exception as erro:
        motivos.append("falha ao ler o QR Code")
        registrar(f"  AVISO: falha ao ler o QR Code: {erro}")

    respostas = ["*"] * TOTAL_QUESTOES
    quantidade_bolhas = 0
    try:
        info = bolhas.analisar_pagina(
            caminho_pdf,
            numero_pagina,
            pasta_debug=pasta_debug,
            inscricao=inscricao,
        )
        quantidade_bolhas = len(info["bolhas"])
        inscricao = inscricao or info.get("inscricao")

        # Usa o número da questão como posição, mantendo sempre Q1..Q40.
        for item in info["resultados"]:
            indice = int(item["questao"]) - 1
            if 0 <= indice < TOTAL_QUESTOES:
                respostas[indice] = classificar_questao(item)
    except Exception as erro:
        motivos.append("falha ao analisar as bolhas")
        registrar(f"  AVISO: falha ao analisar as bolhas: {erro}")

    if not inscricao:
        motivos.append("QR Code não lido")
    if quantidade_bolhas != TOTAL_BOLHAS:
        motivos.append(f"{quantidade_bolhas}/{TOTAL_BOLHAS} bolhas detectadas")

    status = (
        "OK"
        if inscricao and quantidade_bolhas == TOTAL_BOLHAS
        else "REVISAR"
    )
    registrar(
        f"  página {numero_pagina}: {inscricao or 'QR NÃO LIDO'} | "
        f"{quantidade_bolhas} bolha(s) | {status}"
    )

    return {
        "inscricao": inscricao or "",
        "respostas": respostas,
        "arquivo": Path(caminho_pdf).name,
        "pagina": numero_pagina,
        "status": status,
        "motivo": "; ".join(dict.fromkeys(motivos)),
    }


def nome_planilha(caminho_pdf, data=None):
    """Monta <nome_do_pdf>_<AAAA-MM-DD>.xlsx.

    O nome do PDF passa pela mesma normalização usada nas imagens de debug.
    `data` pode ser um date/datetime ou uma string já no formato AAAA-MM-DD;
    quando não é informada, usa a data de hoje.
    """
    if data is None:
        dia = date.today().isoformat()
    elif hasattr(data, "strftime"):
        dia = data.strftime("%Y-%m-%d")
    else:
        dia = str(data)

    return f"{nome_seguro(Path(caminho_pdf).stem)}_{dia}.xlsx"


def caminho_planilha(caminho_pdf, data=None):
    """Devolve o caminho completo da planilha de um PDF."""
    return PASTA_SAIDA / nome_planilha(caminho_pdf, data)


def salvar_excel(linhas, caminho):
    """Grava uma linha por página no arquivo .xlsx."""
    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)

    planilha = Workbook()
    aba = planilha.active
    aba.title = "Resultado"
    aba.append(CABECALHO)

    for linha in linhas:
        aba.append(
            [linha["inscricao"]]
            + linha["respostas"]
            + [linha["arquivo"], linha["pagina"], linha["status"]]
        )

    # Formatação simples para facilitar a conferência da planilha.
    for celula in aba[1]:
        celula.font = Font(bold=True)
        celula.alignment = Alignment(horizontal="center")
    aba.freeze_panes = "B2"

    aba.column_dimensions["A"].width = 24
    for indice in range(2, TOTAL_QUESTOES + 2):
        aba.column_dimensions[get_column_letter(indice)].width = 5
    aba.column_dimensions[get_column_letter(TOTAL_QUESTOES + 2)].width = 32
    aba.column_dimensions[get_column_letter(TOTAL_QUESTOES + 3)].width = 8
    aba.column_dimensions[get_column_letter(TOTAL_QUESTOES + 4)].width = 10

    planilha.save(caminho)
    return caminho


# ---------------------------------------------------------------------------
# Planilha consolidada de cartões
# ---------------------------------------------------------------------------

def validar_qtd_questoes(qtd_questoes=None):
    """Valida e devolve a quantidade de questões da coluna Respostas.

    O cartão possui 40 questões; por isso a quantidade pode variar de 1 a 40.
    """
    if qtd_questoes is None:
        qtd_questoes = config.qtd_questoes

    try:
        quantidade = int(qtd_questoes)
    except (TypeError, ValueError) as erro:
        raise ValueError(
            f"A quantidade de questões deve ser um número entre 1 e {TOTAL_QUESTOES}."
        ) from erro

    if not 1 <= quantidade <= TOTAL_QUESTOES:
        raise ValueError(
            f"A quantidade de questões deve ser um número entre 1 e {TOTAL_QUESTOES}."
        )
    return quantidade


def normalizar_tipo_cartao(tipo_cartao=None):
    """Converte G/S (ou Geral/Social) no nome usado na planilha."""
    if tipo_cartao is None:
        tipo_cartao = config.tipo_cartao

    valor = str(tipo_cartao or "").strip().upper()
    if valor in {"G", "GERAL"}:
        return "Geral"
    if valor in {"S", "SOCIAL"}:
        return "Social"
    raise ValueError(
        'config.tipo_cartao deve ser "G" (Geral) ou "S" (Social).'
    )


def formatar_data_prova(data_prova=None):
    """Converte a data da prova para o formato DD/MM/AAAA."""
    if data_prova is None:
        data_prova = config.data_prova
    if isinstance(data_prova, date):
        return data_prova.strftime("%d/%m/%Y")

    texto = str(data_prova or "").strip()
    for formato in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato).strftime("%d/%m/%Y")
        except ValueError:
            continue
    raise ValueError("A data da prova deve estar no formato DD-MM-AAAA.")


def obter_nome_escola(nome_escola=None):
    """Devolve o nome da escola; campo vazio significa vestibular não escolar."""
    if nome_escola is None:
        nome_escola = config.nome_escola
    return str(nome_escola or "").strip()


def montar_lote_apuracao(
    data_prova=None,
    tipo_cartao=None,
    nome_escola=None,
):
    """Monta o texto da coluna Lote de Apuração."""
    data = formatar_data_prova(data_prova)
    tipo = normalizar_tipo_cartao(tipo_cartao)
    lote = f"{data} - Unificado {tipo} Prova"

    escola = obter_nome_escola(nome_escola)
    if escola:
        lote += f" - {escola}"
    return lote


def tem_resposta_marcada(respostas):
    """Indica se há pelo menos uma alternativa A-E marcada."""
    return any(
        isinstance(resposta, str)
        and len(resposta) == 1
        and resposta in bolhas.LETRAS
        for resposta in (respostas or "")
    )


def montar_respostas(respostas, qtd_questoes=None):
    """Junta as respostas em uma única string, mantendo * nas inválidas."""
    quantidade = validar_qtd_questoes(qtd_questoes)
    lista = list(respostas or [])
    if len(lista) < quantidade:
        lista.extend(["*"] * (quantidade - len(lista)))

    return "".join(
        str(item) if item is not None else "*"
        for item in lista[:quantidade]
    )


def sanitizar_nome_arquivo(nome):
    """Remove apenas caracteres proibidos no Windows, preservando acentos."""
    for caractere in '<>:"/\\|?*':
        nome = nome.replace(caractere, "_")
    return nome.strip().rstrip(".")


def nome_arquivo_cartoes(
    tipo_cartao=None,
    nome_escola=None,
    extensao="xlsx",
):
    """Monta o nome do arquivo consolidado de cartões.

    ``extensao`` permite gerar o mesmo conteúdo em XML 2003 (``"xml"``)
    sem alterar o nome-base usado no arquivo .xlsx.
    """
    tipo = normalizar_tipo_cartao(tipo_cartao)
    nome = f"Cartões {tipo} CRM"

    escola = obter_nome_escola(nome_escola)
    if escola:
        nome += f" - {escola}"

    sufixo = str(extensao or "xlsx").strip().lstrip(".")
    return f"{sanitizar_nome_arquivo(nome)}.{sufixo}"


def gerar_linhas_cartoes(
    linhas,
    qtd_questoes=None,
    tipo_cartao=None,
    data_prova=None,
    nome_escola=None,
):
    """Converte as linhas do resultado completo nas 4 colunas dos cartões.

    Cartões sem nenhuma alternativa marcada são descartados.
    """
    quantidade = validar_qtd_questoes(qtd_questoes)
    lote = montar_lote_apuracao(
        data_prova,
        tipo_cartao,
        nome_escola,
    )

    linhas_cartoes = []
    for linha in linhas:
        inscricao = str(linha.get("inscricao") or "").strip()
        respostas = montar_respostas(linha.get("respostas"), quantidade)
        if not tem_resposta_marcada(respostas):
            continue
        linhas_cartoes.append([inscricao, respostas, lote, 1])
    return linhas_cartoes


def gerar_planilha_cartoes(
    linhas,
    caminho=None,
    qtd_questoes=None,
    tipo_cartao=None,
    data_prova=None,
    nome_escola=None,
):
    """Gera a planilha consolidada de cartões e devolve o caminho criado.

    Somente cartões com pelo menos uma alternativa marcada são incluídos.
    """
    if not linhas:
        return None

    linhas_cartoes = gerar_linhas_cartoes(
        linhas,
        qtd_questoes=qtd_questoes,
        tipo_cartao=tipo_cartao,
        data_prova=data_prova,
        nome_escola=nome_escola,
    )

    if caminho is None:
        caminho = PASTA_SAIDA / nome_arquivo_cartoes(
            tipo_cartao,
            nome_escola,
        )
    else:
        caminho = Path(caminho)

    caminho.parent.mkdir(parents=True, exist_ok=True)
    planilha = Workbook()
    aba = planilha.active
    aba.title = "Cartões"
    aba.append(CABECALHO_CARTOES)
    for linha in linhas_cartoes:
        aba.append(linha)

    for celula in aba[1]:
        celula.font = Font(bold=True)
        celula.alignment = Alignment(horizontal="center")
    aba.freeze_panes = "A2"

    aba.column_dimensions["A"].width = 24
    aba.column_dimensions["B"].width = 45
    aba.column_dimensions["C"].width = 72
    aba.column_dimensions["D"].width = 8

    planilha.save(caminho)
    return caminho


def _tag_xml(namespace, nome):
    """Monta o nome qualificado de uma tag/atributo do XML."""
    return f"{{{namespace}}}{nome}"


def _adicionar_celula_xml(linha, valor, estilo=None):
    """Adiciona uma célula tipada ao XML Spreadsheet 2003."""
    celula = ET.SubElement(
        linha, _tag_xml(NAMESPACE_PLANILHA_XML, "Cell")
    )
    if estilo:
        celula.set(
            _tag_xml(NAMESPACE_PLANILHA_XML, "StyleID"), estilo
        )

    dado = ET.SubElement(
        celula, _tag_xml(NAMESPACE_PLANILHA_XML, "Data")
    )
    if isinstance(valor, bool):
        dado.set(_tag_xml(NAMESPACE_PLANILHA_XML, "Type"), "Boolean")
        dado.text = "1" if valor else "0"
    elif isinstance(valor, (int, float)):
        dado.set(_tag_xml(NAMESPACE_PLANILHA_XML, "Type"), "Number")
        dado.text = str(valor)
    else:
        dado.set(_tag_xml(NAMESPACE_PLANILHA_XML, "Type"), "String")
        dado.text = "" if valor is None else str(valor)


def salvar_xml_2003(linhas_cartoes, caminho):
    """Grava as linhas de cartões no formato XML Spreadsheet 2003.

    O arquivo .xml pode ser aberto diretamente pelo Excel e mantém as mesmas
    quatro colunas da planilha de Cartões CRM (.xlsx).
    """
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)

    ET.register_namespace("ss", NAMESPACE_PLANILHA_XML)
    ET.register_namespace("o", NAMESPACE_OFFICE_XML)
    ET.register_namespace("x", NAMESPACE_EXCEL_XML)

    planilha = ET.Element(
        _tag_xml(NAMESPACE_PLANILHA_XML, "Workbook")
    )

    propriedades = ET.SubElement(
        planilha,
        _tag_xml(NAMESPACE_OFFICE_XML, "DocumentProperties"),
    )
    titulo_documento = ET.SubElement(
        propriedades,
        _tag_xml(NAMESPACE_OFFICE_XML, "Title"),
    )
    titulo_documento.text = caminho.stem

    estilos = ET.SubElement(
        planilha, _tag_xml(NAMESPACE_PLANILHA_XML, "Styles")
    )

    estilo_padrao = ET.SubElement(
        estilos, _tag_xml(NAMESPACE_PLANILHA_XML, "Style")
    )
    estilo_padrao.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "ID"), "Default"
    )
    estilo_padrao.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "Name"), "Normal"
    )
    alinhamento = ET.SubElement(
        estilo_padrao, _tag_xml(NAMESPACE_PLANILHA_XML, "Alignment")
    )
    alinhamento.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "Vertical"), "Bottom"
    )
    fonte = ET.SubElement(
        estilo_padrao, _tag_xml(NAMESPACE_PLANILHA_XML, "Font")
    )
    fonte.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "FontName"), "Calibri"
    )
    fonte.set(_tag_xml(NAMESPACE_EXCEL_XML, "Family"), "Swiss")
    fonte.set(_tag_xml(NAMESPACE_PLANILHA_XML, "Size"), "11")
    fonte.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "Color"), "#000000"
    )

    estilo_cabecalho = ET.SubElement(
        estilos, _tag_xml(NAMESPACE_PLANILHA_XML, "Style")
    )
    estilo_cabecalho.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "ID"), "cabecalho"
    )
    fonte_cabecalho = ET.SubElement(
        estilo_cabecalho,
        _tag_xml(NAMESPACE_PLANILHA_XML, "Font"),
    )
    fonte_cabecalho.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "FontName"), "Calibri"
    )
    fonte_cabecalho.set(
        _tag_xml(NAMESPACE_EXCEL_XML, "Family"), "Swiss"
    )
    fonte_cabecalho.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "Size"), "11"
    )
    fonte_cabecalho.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "Bold"), "1"
    )
    alinhamento_cabecalho = ET.SubElement(
        estilo_cabecalho,
        _tag_xml(NAMESPACE_PLANILHA_XML, "Alignment"),
    )
    alinhamento_cabecalho.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "Horizontal"), "Center"
    )
    alinhamento_cabecalho.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "Vertical"), "Center"
    )

    aba = ET.SubElement(
        planilha, _tag_xml(NAMESPACE_PLANILHA_XML, "Worksheet")
    )
    aba.set(_tag_xml(NAMESPACE_PLANILHA_XML, "Name"), "Cartões")

    tabela = ET.SubElement(
        aba, _tag_xml(NAMESPACE_PLANILHA_XML, "Table")
    )
    tabela.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "ExpandedColumnCount"),
        str(len(CABECALHO_CARTOES)),
    )
    tabela.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "ExpandedRowCount"),
        str(len(linhas_cartoes) + 1),
    )
    tabela.set(_tag_xml(NAMESPACE_EXCEL_XML, "FullColumns"), "1")
    tabela.set(_tag_xml(NAMESPACE_EXCEL_XML, "FullRows"), "1")
    tabela.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "DefaultColumnWidth"), "60"
    )
    tabela.set(
        _tag_xml(NAMESPACE_PLANILHA_XML, "DefaultRowHeight"), "15"
    )
    for largura in (180, 315, 540, 60):
        coluna = ET.SubElement(
            tabela, _tag_xml(NAMESPACE_PLANILHA_XML, "Column")
        )
        coluna.set(
            _tag_xml(NAMESPACE_PLANILHA_XML, "Width"), str(largura)
        )

    linha_cabecalho = ET.SubElement(
        tabela, _tag_xml(NAMESPACE_PLANILHA_XML, "Row")
    )
    for valor in CABECALHO_CARTOES:
        _adicionar_celula_xml(linha_cabecalho, valor, "cabecalho")

    for valores in linhas_cartoes:
        linha = ET.SubElement(
            tabela, _tag_xml(NAMESPACE_PLANILHA_XML, "Row")
        )
        for valor in valores:
            _adicionar_celula_xml(linha, valor)

    opcoes = ET.SubElement(
        aba, _tag_xml(NAMESPACE_EXCEL_XML, "WorksheetOptions")
    )
    for nome in ("FreezePanes", "FrozenNoSplit"):
        ET.SubElement(opcoes, _tag_xml(NAMESPACE_EXCEL_XML, nome))
    for nome, valor in (
        ("SplitHorizontal", "1"),
        ("TopRowBottomPane", "1"),
        ("ActivePane", "2"),
    ):
        elemento = ET.SubElement(
            opcoes, _tag_xml(NAMESPACE_EXCEL_XML, nome)
        )
        elemento.text = valor

    ET.indent(planilha, space="  ")
    conteudo = ET.tostring(
        planilha, encoding="utf-8", xml_declaration=False
    )
    caminho.write_bytes(
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b'<?mso-application progid="Excel.Sheet"?>\n'
        + conteudo
        + b"\n"
    )
    return caminho


def gerar_planilha_cartoes_xml_2003(
    linhas,
    caminho=None,
    qtd_questoes=None,
    tipo_cartao=None,
    data_prova=None,
    nome_escola=None,
):
    """Gera a planilha de cartões em XML Spreadsheet 2003.

    Usa exatamente as mesmas linhas e colunas de ``gerar_planilha_cartoes``;
    a única diferença é o formato do arquivo, salvo com extensão .xml.
    """
    if not linhas:
        return None

    linhas_cartoes = gerar_linhas_cartoes(
        linhas,
        qtd_questoes=qtd_questoes,
        tipo_cartao=tipo_cartao,
        data_prova=data_prova,
        nome_escola=nome_escola,
    )

    if caminho is None:
        caminho = PASTA_SAIDA / nome_arquivo_cartoes(
            tipo_cartao,
            nome_escola,
            "xml",
        )
    else:
        caminho = Path(caminho)

    return salvar_xml_2003(linhas_cartoes, caminho)


def obter_pdfs():
    """Usa o PDF passado por argumento ou todos os PDFs de entrada/."""
    if len(sys.argv) > 1:
        caminho = Path(sys.argv[1])
        if not caminho.is_file():
            raise SystemExit(f"PDF não encontrado: {caminho}")
        return [caminho]

    if not PASTA_ENTRADA.is_dir():
        raise SystemExit(f"Pasta não encontrada: {PASTA_ENTRADA}")

    pdfs = sorted(
        arquivo
        for arquivo in PASTA_ENTRADA.iterdir()
        if arquivo.is_file() and arquivo.suffix.lower() == ".pdf"
    )
    if not pdfs:
        raise SystemExit(f"Nenhum PDF encontrado em {PASTA_ENTRADA}")
    return pdfs


def contar_paginas(caminho_pdf):
    """Devolve o número de páginas do PDF."""
    with pymupdf.open(caminho_pdf) as documento:
        return documento.page_count


def _log(log, mensagem):
    """Envia uma mensagem ao callback de log, quando houver um."""
    if log is not None:
        log(mensagem)


def processar_pdf(
    caminho_pdf,
    *,
    log: Callable[[str], None] | None = print,
):
    """Processa um único PDF e gera a planilha completa.

    Retorna um dicionário com as linhas, o resumo e os caminhos gerados. O
    processamento de cartões é feito por ``processar_pdfs`` depois que todas as
    linhas forem reunidas.
    """
    caminho_pdf = Path(caminho_pdf)
    erros = []
    linhas = []
    pasta_debug = None
    caminho_excel = None

    _log(log, f"\nProcessando {caminho_pdf.name}")
    try:
        total_paginas = contar_paginas(caminho_pdf)
    except Exception as erro:
        mensagem = f"  ERRO: não foi possível abrir o PDF: {erro}"
        _log(log, mensagem)
        return {
            "arquivo": caminho_pdf.name,
            "linhas": linhas,
            "total_paginas": 0,
            "total": 0,
            "ok": 0,
            "revisar": 0,
            "caminho_excel": None,
            "pasta_debug": None,
            "erros": [mensagem],
        }

    try:
        pasta_debug = criar_pasta_debug(caminho_pdf)
        _log(log, f"  Imagens de debug: {pasta_debug}")
    except Exception as erro:
        mensagem = f"  AVISO: não foi possível criar a pasta de debug: {erro}"
        _log(log, mensagem)
        erros.append(mensagem)

    for numero_pagina in range(1, total_paginas + 1):
        try:
            linha = processar_pagina(
                caminho_pdf,
                numero_pagina,
                pasta_debug=pasta_debug,
                log=log,
            )
        except Exception as erro:
            # Uma página com problema não interrompe as demais.
            mensagem = f"  ERRO: página {numero_pagina}: {erro}"
            _log(log, mensagem)
            erros.append(mensagem)
            linha = {
                "inscricao": "",
                "respostas": ["*"] * TOTAL_QUESTOES,
                "arquivo": caminho_pdf.name,
                "pagina": numero_pagina,
                "status": "REVISAR",
                "motivo": f"erro na página: {erro}",
            }
        linhas.append(linha)

    if not linhas:
        _log(log, "  Nenhuma página processada.")
    else:
        caminho_excel = caminho_planilha(caminho_pdf)
        try:
            salvar_excel(linhas, caminho_excel)
            _log(log, f"\nPlanilha gerada: {caminho_excel}")
        except Exception as erro:
            mensagem = f"\nERRO ao salvar a planilha: {erro}"
            _log(log, mensagem)
            erros.append(mensagem)
            caminho_excel = None

    ok = sum(1 for linha in linhas if linha["status"] == "OK")
    return {
        "arquivo": caminho_pdf.name,
        "linhas": linhas,
        "total_paginas": total_paginas,
        "total": len(linhas),
        "ok": ok,
        "revisar": len(linhas) - ok,
        "caminho_excel": caminho_excel,
        "pasta_debug": str(pasta_debug) if pasta_debug else None,
        "erros": erros,
    }


def processar_pdfs(
    caminhos_pdf,
    *,
    qtd_questoes=None,
    tipo_cartao=None,
    data_prova=None,
    nome_escola=None,
    gerar_xml_2003=None,
    log: Callable[[str], None] | None = print,
):
    """Processa um ou mais PDFs e gera as planilhas completa e de cartões.

    Este é o ponto de entrada compartilhado entre a linha de comando e a
    interface gráfica. Os parâmetros de configuração são explícitos para que a
    interface possa usar os valores preenchidos na tela sem alterar config.py.

    Quando ``gerar_xml_2003`` é verdadeiro, além do .xlsx de cartões gera o
    mesmo conteúdo no formato XML Spreadsheet 2003 (.xml). Se for None, usa o
    valor de ``config.gerar_xml_2003``.
    """
    if gerar_xml_2003 is None:
        gerar_xml_2003 = bool(
            getattr(config, "gerar_xml_2003", False)
        )

    resultados = []
    todas_as_linhas = []
    erros = []

    for caminho_pdf in caminhos_pdf:
        resultado = processar_pdf(caminho_pdf, log=log)
        resultados.append(resultado)
        todas_as_linhas.extend(resultado["linhas"])
        erros.extend(resultado.get("erros", []))

    caminho_cartoes = None
    caminho_cartoes_xml = None
    if todas_as_linhas:
        try:
            caminho_cartoes = gerar_planilha_cartoes(
                todas_as_linhas,
                qtd_questoes=qtd_questoes,
                tipo_cartao=tipo_cartao,
                data_prova=data_prova,
                nome_escola=nome_escola,
            )
            if caminho_cartoes:
                _log(log, f"\nPlanilha de cartões gerada: {caminho_cartoes}")
        except Exception as erro:
            mensagem = f"\nERRO ao gerar a planilha de cartões: {erro}"
            _log(log, mensagem)
            erros.append(mensagem)

        if gerar_xml_2003:
            try:
                caminho_cartoes_xml = gerar_planilha_cartoes_xml_2003(
                    todas_as_linhas,
                    qtd_questoes=qtd_questoes,
                    tipo_cartao=tipo_cartao,
                    data_prova=data_prova,
                    nome_escola=nome_escola,
                )
                if caminho_cartoes_xml:
                    _log(
                        log,
                        "\nPlanilha de cartões XML 2003 gerada: "
                        f"{caminho_cartoes_xml}",
                    )
            except Exception as erro:
                mensagem = (
                    "\nERRO ao gerar a planilha de cartões XML 2003: "
                    f"{erro}"
                )
                _log(log, mensagem)
                erros.append(mensagem)

    total = len(todas_as_linhas)
    ok = sum(1 for linha in todas_as_linhas if linha["status"] == "OK")
    revisar = [linha for linha in todas_as_linhas if linha["status"] == "REVISAR"]

    if total == 0:
        _log(log, "\nResumo: 0 página(s) | OK: 0 | REVISAR: 0")
    else:
        _log(log, f"Resumo: {total} página(s) | OK: {ok} | REVISAR: {total - ok}")

    return {
        "resultados": resultados,
        "linhas": todas_as_linhas,
        "revisar": revisar,
        "total": total,
        "ok": ok,
        "caminho_cartoes": caminho_cartoes,
        "caminho_cartoes_xml": caminho_cartoes_xml,
        "caminhos_excel": [
            resultado["caminho_excel"]
            for resultado in resultados
            if resultado.get("caminho_excel")
        ],
        "erros": erros,
    }


def main():
    """Processa os PDFs e gera as planilhas completa e de cartões em saida/."""
    processar_pdfs(
        obter_pdfs(),
        gerar_xml_2003=getattr(config, "gerar_xml_2003", False),
    )


if __name__ == "__main__":
    main()
