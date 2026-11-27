"""
Script de teste do módulo bolhas.py (Passo 2 do leitor-shaolin).

Processa TODAS as páginas do PDF de entrada e, para cada uma:
  - gera a imagem de debug em uma subpasta de saida/debug/, com a inscrição
    do QR e o número da página no nome;
  - imprime, para as questões 1 a 40, a letra com maior percentual e o valor;
  - avisa quando o número de bolhas detectadas não é 200.

No final, mostra quantas páginas tiveram 200 bolhas e quantas falharam.
O teste não exige gabarito: apenas mostra o que foi lido em cada página.

Uso:
    python teste_bolhas.py [caminho_do_pdf]
"""

import sys
from pathlib import Path

import cv2
import numpy as np
import pymupdf

import bolhas
from debug_imagens import criar_pasta_debug

PASTA_RAIZ = Path(__file__).resolve().parent
PASTA_ENTRADA = PASTA_RAIZ / "entrada"

TOTAL_BOLHAS = bolhas.TOTAL_LINHAS * bolhas.TOTAL_COLUNAS
LIMIAR_MARCACAO = 50.0  # abaixo disto a questão é exibida como "sem marcação"


def obter_pdf():
    """Usa o PDF passado por argumento ou o primeiro PDF de entrada/."""
    if len(sys.argv) > 1:
        caminho = Path(sys.argv[1])
        if not caminho.exists():
            raise SystemExit(f"PDF não encontrado: {caminho}")
        return caminho

    pdfs = sorted(PASTA_ENTRADA.glob("*.pdf"))
    if not pdfs:
        raise SystemExit("Nenhum PDF encontrado em entrada/.")
    return pdfs[0]


def contar_paginas(caminho_pdf):
    """Devolve o número de páginas do PDF."""
    with pymupdf.open(caminho_pdf) as documento:
        return documento.page_count


def testar_medicao_sintetica():
    """Confere que a borda impressa não conta como preenchimento."""
    imagem = np.full((80, 80), 255, np.uint8)

    # Círculo apenas com a borda: o interior deve medir 0%.
    cv2.circle(imagem, (40, 40), 20, 0, 2)
    vazia = bolhas.medir_percentual(imagem, (40, 40), 20)
    assert vazia == 0.0, f"Bolha vazia deveria medir 0%, obtido {vazia:.1f}%."

    # Círculo preenchido: o interior deve ficar próximo de 100%.
    cv2.circle(imagem, (40, 40), 18, 0, -1)
    cheia = bolhas.medir_percentual(imagem, (40, 40), 20)
    assert cheia > 95.0, f"Bolha cheia deveria passar de 95%, obtido {cheia:.1f}%."


def imprimir_leituras(resultados):
    """Imprime, por questão, a alternativa com maior percentual."""
    print(f"{'Questão':>7}  {'Letra':^5}  {'Percentual':>10}  Situação")
    print("-" * 50)
    for item in resultados:
        letra = max(bolhas.LETRAS, key=lambda alternativa: item[alternativa])
        valor = item[letra]
        situacao = "marcada" if valor >= LIMIAR_MARCACAO else "sem marcação"
        print(
            f"{item['questao']:>7}  {letra:^5}  {valor:>9.1f}%  {situacao}"
        )


def conferir_pagina(info):
    """Confere a estrutura lida e devolve os avisos, sem usar gabarito."""
    avisos = []

    if len(info["bolhas"]) != TOTAL_BOLHAS:
        avisos.append(
            f"{len(info['bolhas'])} bolhas detectadas "
            f"(esperado: {TOTAL_BOLHAS})."
        )

    resultados = info["resultados"]
    if len(resultados) != 40:
        avisos.append(f"{len(resultados)} questões montadas (esperado: 40).")
    else:
        for item in resultados:
            for letra in bolhas.LETRAS:
                if letra not in item:
                    avisos.append(
                        f"Alternativa {letra} ausente na questão "
                        f"{item['questao']}."
                    )
                elif not 0.0 <= item[letra] <= 100.0:
                    avisos.append(
                        f"Percentual fora de 0..100 em "
                        f"Q{item['questao']}-{letra}: {item[letra]}."
                    )

    if any(
        bolha["centro"][1] <= info["inicio_respostas"]
        for bolha in info["bolhas"]
    ):
        avisos.append("Há bolha(s) detectada(s) acima da linha de RESPOSTAS.")

    if info["qr"] is None:
        avisos.append("QR Code não localizado; foi usada a linha do cabeçalho.")

    caminho_debug = info["imagem_debug"]
    if caminho_debug is None or not Path(caminho_debug).exists():
        avisos.append("Imagem de debug não foi gerada.")
    elif not Path(caminho_debug).name.isascii():
        avisos.append(f"Nome de debug com acento: {Path(caminho_debug).name}")

    return avisos


def main():
    caminho_pdf = obter_pdf()
    if len(sys.argv) > 2:
        print("Aviso: o teste processa todas as páginas; argumento extra ignorado.")

    total_paginas = contar_paginas(caminho_pdf)
    print(f"Testando: {caminho_pdf.name} | {total_paginas} página(s)")

    pasta_debug = criar_pasta_debug(caminho_pdf)
    print(f"Imagens de debug: {pasta_debug}")

    paginas_com_200 = 0
    paginas_falhas = []

    for pagina in range(1, total_paginas + 1):
        print("\n" + "=" * 72)
        print(f"PÁGINA {pagina}/{total_paginas}")
        print("=" * 72)

        try:
            info = bolhas.analisar_pagina(
                caminho_pdf, pagina, pasta_debug=pasta_debug
            )
        except Exception as erro:
            print(f"FALHOU: {type(erro).__name__}: {erro}")
            paginas_falhas.append((pagina, str(erro)))
            continue

        resultados = info["resultados"]
        quantidade = len(info["bolhas"])
        imagem_debug = info["imagem_debug"]

        print(
            f"Inclinação medida: {info['angulo_medido']:.2f}° | "
            f"corrigida: {info['angulo_corrigido']:.2f}°"
        )
        print(f"Raio médio das bolhas: {info['raio']:.1f} px")
        print(f"Bolhas detectadas: {quantidade}")

        if quantidade == TOTAL_BOLHAS:
            paginas_com_200 += 1

        for aviso in conferir_pagina(info):
            print(f"AVISO: {aviso}")

        if len(resultados) == 40:
            imprimir_leituras(resultados)
        else:
            print("AVISO: as 40 questões não foram montadas; tabela não impressa.")

        if imagem_debug is not None:
            print(f"Imagem de debug: {imagem_debug}")

        motivos = []
        if quantidade != TOTAL_BOLHAS:
            motivos.append(
                f"{quantidade} bolhas detectadas (esperado: {TOTAL_BOLHAS})"
            )
        if len(resultados) != 40:
            motivos.append(f"{len(resultados)} questões montadas")
        if imagem_debug is None or not Path(imagem_debug).exists():
            motivos.append("imagem de debug ausente")
        if motivos:
            paginas_falhas.append((pagina, "; ".join(motivos)))

    problemas_gerais = []

    try:
        testar_medicao_sintetica()
    except AssertionError as erro:
        problemas_gerais.append(f"medição sintética: {erro}")

    if bolhas.nome_seguro("cartão qrcode") != "cartao_qrcode":
        problemas_gerais.append("nome_seguro não gerou um nome ASCII.")

    try:
        bolhas.analisar_pagina(
            caminho_pdf, total_paginas + 1, salvar_debug=False
        )
    except ValueError:
        pass
    else:
        problemas_gerais.append("Página inexistente não gerou ValueError.")

    print("\n" + "=" * 72)
    print("RESUMO")
    print("=" * 72)
    print(f"Páginas processadas: {total_paginas}")
    print(f"Páginas com {TOTAL_BOLHAS} bolhas: {paginas_com_200}")
    print(f"Páginas com falha: {len(paginas_falhas)}")
    for pagina, motivo in paginas_falhas:
        print(f"  - página {pagina}: {motivo}")

    if problemas_gerais:
        print("Verificações gerais com falha:")
        for problema in problemas_gerais:
            print(f"  - {problema}")
    else:
        print("Verificações gerais: OK")

    if paginas_falhas or problemas_gerais:
        print("\nTESTE CONCLUÍDO COM FALHAS.")
        raise SystemExit(1)

    print("\nTODOS OS TESTES PASSARAM.")


if __name__ == "__main__":
    main()
