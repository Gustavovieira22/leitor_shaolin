"""
Leitor Shaolin - Passo 3: integração do QR Code e das bolhas no Excel.

Para cada página dos PDFs de entrada/:
  - lê a inscrição no QR Code com main.ler_qr;
  - mede as bolhas com bolhas.analisar_pagina;
  - classifica cada questão conforme LIMITE_MARCADA e LIMITE_VAZIA;
  - grava uma linha em saida/<nome_do_pdf>_<AAAA-MM-DD>.xlsx.

Cada PDF gera sua própria planilha, nomeada com o nome do arquivo lido e a data
do dia da execução.

Uso:
    python planilha.py [caminho_do_pdf]
"""

import sys
from datetime import date
from pathlib import Path

import cv2
import pymupdf
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

import bolhas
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

CABECALHO = (
    ["Inscrição"]
    + [f"Q{questao}" for questao in range(1, TOTAL_QUESTOES + 1)]
    + ["Arquivo", "Página", "Status"]
)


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


def processar_pagina(caminho_pdf, numero_pagina, pasta_debug=None):
    """Lê o QR e as bolhas de uma página e devolve uma linha do Excel.

    pasta_debug deve ser a pasta exclusiva do PDF, criada uma vez em main();
    quando não é informada, bolhas.analisar_pagina cria uma pasta própria.
    """
    inscricao = None
    try:
        inscricao = ler_qr_da_pagina(caminho_pdf, numero_pagina)
    except Exception as erro:
        print(f"  AVISO: falha ao ler o QR Code: {erro}")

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
        print(f"  AVISO: falha ao analisar as bolhas: {erro}")

    status = (
        "OK"
        if inscricao and quantidade_bolhas == TOTAL_BOLHAS
        else "REVISAR"
    )
    print(
        f"  página {numero_pagina}: {inscricao or 'QR NÃO LIDO'} | "
        f"{quantidade_bolhas} bolha(s) | {status}"
    )

    return {
        "inscricao": inscricao or "",
        "respostas": respostas,
        "arquivo": Path(caminho_pdf).name,
        "pagina": numero_pagina,
        "status": status,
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


def main():
    """Processa todos os PDFs e gera uma planilha por PDF em saida/."""
    total = 0
    ok = 0

    for caminho_pdf in obter_pdfs():
        print(f"\nProcessando {caminho_pdf.name}")
        try:
            total_paginas = contar_paginas(caminho_pdf)
        except Exception as erro:
            print(f"  ERRO: não foi possível abrir o PDF: {erro}")
            continue

        pasta_debug = criar_pasta_debug(caminho_pdf)
        print(f"  Imagens de debug: {pasta_debug}")

        linhas = []
        for numero_pagina in range(1, total_paginas + 1):
            try:
                linha = processar_pagina(
                    caminho_pdf, numero_pagina, pasta_debug=pasta_debug
                )
            except Exception as erro:
                # Uma página com problema não interrompe as demais.
                print(f"  ERRO: página {numero_pagina}: {erro}")
                linha = {
                    "inscricao": "",
                    "respostas": ["*"] * TOTAL_QUESTOES,
                    "arquivo": caminho_pdf.name,
                    "pagina": numero_pagina,
                    "status": "REVISAR",
                }
            linhas.append(linha)

        if not linhas:
            print("  Nenhuma página processada.")
            continue

        caminho_excel = caminho_planilha(caminho_pdf)
        try:
            salvar_excel(linhas, caminho_excel)
            print(f"\nPlanilha gerada: {caminho_excel}")
        except Exception as erro:
            print(f"\nERRO ao salvar a planilha: {erro}")

        total += len(linhas)
        ok += sum(1 for linha in linhas if linha["status"] == "OK")

    if total == 0:
        print("\nResumo: 0 página(s) | OK: 0 | REVISAR: 0")
        return

    print(f"Resumo: {total} página(s) | OK: {ok} | REVISAR: {total - ok}")


if __name__ == "__main__":
    main()
