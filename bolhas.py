"""
Leitor Shaolin - Passo 2: leitura das bolhas do cartão-resposta.

O que este módulo faz:
  - renderiza uma página do PDF a 300 DPI com o PyMuPDF;
  - usa o QR Code e as linhas do cabeçalho como referência para endireitar a
    página e localizar a região "RESPOSTAS" (as instruções, que têm bolhas de
    exemplo já pintadas, ficam acima dessa região e são ignoradas);
  - detecta a grade de 4 blocos x 10 questões x 5 alternativas (A-E);
  - mede o percentual de pixels escuros apenas no disco interno de cada bolha,
    descartando a borda impressa (bolha vazia fica próxima de 0%);
  - salva uma imagem de debug com os círculos e os percentuais junto de cada
    bolha.

Uso:
    python bolhas.py [caminho_do_pdf] [numero_da_pagina]
"""

import math
import sys
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from debug_imagens import (
    PASTA_DEBUG,
    criar_pasta_debug,
    nome_imagem_debug,
    nome_seguro,
)

# ---------------------------------------------------------------------------
# Parâmetros calibrados para este cartão a 300 DPI
# ---------------------------------------------------------------------------
DPI = 300
LIMIAR_ESCURO = 128          # pixel mais escuro que isto conta como "pintado"
RAIO_INTERNO_FATOR = 0.60    # fração do raio medida (descarta a borda impressa)
MARGEM_REGIAO = 40           # pixels abaixo da linha do cabeçalho antes da grade
TOLERANCIA_AGRUPAMENTO = 0.6  # fração do raio para agrupar centros em linhas/colunas
LIMIAR_ENDIREITAR = 0.20     # graus; abaixo disto não vale a pena girar a imagem

TOTAL_LINHAS = 10            # questões por coluna
TOTAL_COLUNAS = 20           # 4 blocos x 5 alternativas
QUESTOES_POR_BLOCO = 10
LETRAS = "ABCDE"

# Círculos impressos: a 300 DPI o raio medido fica em torno de 23 px.
RAIO_MINIMO = 14
RAIO_MAXIMO = 32
DISTANCIA_MINIMA = 35
PARAM2_HOUGH = 22

PASTA_RAIZ = Path(__file__).resolve().parent


# ---------------------------------------------------------------------------
# Utilitários de grade
# ---------------------------------------------------------------------------
def _agrupar_por_valor(valores, tolerancia):
    """Agrupa valores próximos (ex.: centros de círculos da mesma linha)."""
    valores = sorted(float(v) for v in valores)
    if not valores:
        return []

    grupos = [[valores[0]]]
    for valor in valores[1:]:
        if valor - grupos[-1][-1] <= tolerancia:
            grupos[-1].append(valor)
        else:
            grupos.append([valor])
    return grupos


def _medianas_dos_grupos(grupos, quantidade):
    """Mantém os grupos com mais elementos e devolve suas medianas ordenadas."""
    grupos = sorted(grupos, key=len, reverse=True)[:quantidade]
    return sorted(float(np.median(grupo)) for grupo in grupos)


def _completar_grade(valores, quantidade, limite_min, limite_max):
    """Completa posições faltantes usando o espaçamento típico da grade.

    Isso evita falhar quando uma bolha isolada não é detectada pelo Hough.
    """
    valores = sorted(valores)
    if not valores:
        raise RuntimeError("Não foi possível localizar a grade de bolhas.")

    if len(valores) >= quantidade:
        return valores[:quantidade]

    if len(valores) >= 2:
        passo = float(np.median(np.diff(valores)))
    else:
        passo = (limite_max - limite_min) / float(quantidade)
    if passo <= 0:
        passo = max(1.0, (limite_max - limite_min) / float(quantidade))

    while len(valores) < quantidade:
        if len(valores) >= 2:
            diferencas = np.diff(valores)
            indice = int(np.argmax(diferencas))
            if diferencas[indice] > passo * 1.4:
                # Buraco no meio da grade: insere no ponto médio.
                valores.insert(
                    indice + 1,
                    (valores[indice] + valores[indice + 1]) / 2.0,
                )
                continue

        # Sem buraco evidente: extrapola na borda que ainda cabe na imagem.
        if valores[-1] + passo <= limite_max:
            valores.append(valores[-1] + passo)
        elif valores[0] - passo >= limite_min:
            valores.insert(0, valores[0] - passo)
        else:
            break

    return valores


# ---------------------------------------------------------------------------
# Renderização e referências de alinhamento
# ---------------------------------------------------------------------------
def renderizar_pagina(caminho_pdf, numero_pagina, dpi=DPI):
    """Renderiza uma página do PDF e devolve uma imagem RGB (numpy uint8)."""
    with pymupdf.open(caminho_pdf) as documento:
        if not 1 <= numero_pagina <= documento.page_count:
            raise ValueError(
                f"Página {numero_pagina} inválida: o PDF tem "
                f"{documento.page_count} página(s)."
            )

        pagina = documento[numero_pagina - 1]
        pixmap = pagina.get_pixmap(
            dpi=dpi, colorspace=pymupdf.csRGB, alpha=False
        )
        imagem = np.frombuffer(pixmap.samples, dtype=np.uint8).copy()
        imagem = imagem.reshape(pixmap.height, pixmap.width, pixmap.n)

    return imagem


def localizar_qr(imagem_cinza):
    """Localiza o QR Code e devolve centro, ângulo e cantos (ou None).

    O QR fica no canto superior direito e é uma referência estável do cartão:
    sua aresta superior acompanha a inclinação da folha.
    """
    detector = cv2.QRCodeDetector()
    try:
        encontrado, pontos = detector.detect(imagem_cinza)
    except cv2.error:
        return None

    if not encontrado or pontos is None:
        return None

    pontos = np.asarray(pontos, dtype=np.float32).reshape(4, 2)
    centro = pontos.mean(axis=0)
    angulo = math.degrees(
        math.atan2(
            pontos[1][1] - pontos[0][1],
            pontos[1][0] - pontos[0][0],
        )
    )

    # O QR é quadrado: 90° é ambíguo, então normalizamos para -45..45.
    while angulo > 45.0:
        angulo -= 90.0
    while angulo < -45.0:
        angulo += 90.0

    return {
        "centro": (float(centro[0]), float(centro[1])),
        "angulo": angulo,
        "cantos": pontos,
    }


def _angulo_da_linha_cabecalho(imagem_cinza):
    """Mede a inclinação da linha horizontal mais longa do topo da folha.

    A régua grossa acima de "Dados do Candidato" atravessa quase toda a
    largura e funciona como referência de rotação, sem depender de marcadores
    de canto. O componente conectado mais largo é isolado e uma reta é
    ajustada aos seus pixels, o que funciona mesmo com a página torta.
    """
    altura, largura = imagem_cinza.shape
    topo = imagem_cinza[: int(altura * 0.18), :]
    binaria = (topo < LIMIAR_ESCURO).astype(np.uint8)

    quantidade, rotulos, estatisticas, _centros = (
        cv2.connectedComponentsWithStats(binaria, connectivity=8)
    )

    melhor = None
    for indice in range(1, quantidade):
        _x, _y, largura_comp, altura_comp, _area = (
            int(v) for v in estatisticas[indice]
        )
        if largura_comp < largura * 0.5:
            continue
        if altura_comp > altura * 0.15:
            continue  # componente alto demais para ser uma linha
        if melhor is None or largura_comp > melhor[0]:
            melhor = (largura_comp, indice)

    if melhor is None:
        return None

    ys, xs = np.where(rotulos == melhor[1])
    if len(xs) < 100:
        return None

    pontos = np.column_stack((xs, ys)).astype(np.float32)
    vx, vy, _x0, _y0 = cv2.fitLine(
        pontos, cv2.DIST_L2, 0, 0.01, 0.01
    ).ravel()

    angulo = math.degrees(math.atan2(float(vy), float(vx)))
    while angulo > 45.0:
        angulo -= 90.0
    while angulo < -45.0:
        angulo += 90.0
    return angulo


def _endireitar(imagem_cinza, angulo):
    """Gira a imagem para alinhar a grade aos eixos (deskew)."""
    if abs(angulo) < LIMIAR_ENDIREITAR:
        return imagem_cinza

    altura, largura = imagem_cinza.shape
    # Ângulo medido com y para baixo; o sinal positivo do OpenCV corrige a
    # inclinação no mesmo sentido.
    matriz = cv2.getRotationMatrix2D(
        (largura / 2.0, altura / 2.0), angulo, 1.0
    )
    return cv2.warpAffine(
        imagem_cinza,
        matriz,
        (largura, altura),
        flags=cv2.INTER_LINEAR,
        borderValue=255,
    )


def localizar_inicio_respostas(imagem_cinza):
    """Devolve o y da linha que separa o cabeçalho/instruções da grade.

    A última linha horizontal longa antes da grade é a borda inferior da faixa
    com o título "RESPOSTAS". Tudo acima dela (inclusive as bolhas de exemplo
    das instruções) é ignorado.
    """
    altura, largura = imagem_cinza.shape
    escuros_por_linha = np.count_nonzero(
        imagem_cinza < LIMIAR_ESCURO, axis=1
    )
    limite_y = int(altura * 0.70)
    minimo_pixels = int(largura * 0.55)
    candidatas = np.where(escuros_por_linha[:limite_y] >= minimo_pixels)[0]

    if len(candidatas) == 0:
        # Reserva: assume que a grade começa na metade inferior da folha.
        return int(altura * 0.55)

    # Agrupa linhas consecutivas e usa o centro do último grupo (mais abaixo).
    grupos = []
    inicio = anterior = int(candidatas[0])
    for y in candidatas[1:]:
        y = int(y)
        if y - anterior > 2:
            grupos.append((inicio, anterior))
            inicio = y
        anterior = y
    grupos.append((inicio, anterior))

    y0, y1 = grupos[-1]
    return (y0 + y1) // 2


# ---------------------------------------------------------------------------
# Detecção e medição das bolhas
# ---------------------------------------------------------------------------
def detectar_bolhas(imagem_cinza, inicio_respostas=None):
    """Detecta as bolhas da região RESPOSTAS e monta a grade 10 x 20.

    Devolve (lista_de_bolhas, inicio_respostas, raio_mediano). Cada bolha é um
    dicionário com questão, letra, centro e raio.
    """
    if inicio_respostas is None:
        inicio_respostas = localizar_inicio_respostas(imagem_cinza)

    # A busca começa um pouco abaixo da linha do cabeçalho; assim as bolhas de
    # exemplo das instruções nunca entram na detecção.
    y_inicio = min(
        imagem_cinza.shape[0] - 1, inicio_respostas + MARGEM_REGIAO
    )
    regiao = imagem_cinza[y_inicio:, :]

    circulos = cv2.HoughCircles(
        regiao,
        cv2.HOUGH_GRADIENT,
        dp=1.0,
        minDist=DISTANCIA_MINIMA,
        param1=100,
        param2=PARAM2_HOUGH,
        minRadius=RAIO_MINIMO,
        maxRadius=RAIO_MAXIMO,
    )
    if circulos is None or len(circulos[0]) == 0:
        raise RuntimeError(
            "Nenhuma bolha encontrada na região abaixo de RESPOSTAS."
        )

    centros = np.round(circulos[0]).astype(int)
    centros[:, 1] += y_inicio
    raio = float(np.median(centros[:, 2]))

    # Agrupa os centros em 10 linhas e 20 colunas.
    tolerancia = max(8, int(round(raio * TOLERANCIA_AGRUPAMENTO)))
    grupos_linhas = _agrupar_por_valor(centros[:, 1], tolerancia)
    grupos_colunas = _agrupar_por_valor(centros[:, 0], tolerancia)

    linhas = _medianas_dos_grupos(grupos_linhas, TOTAL_LINHAS)
    colunas = _medianas_dos_grupos(grupos_colunas, TOTAL_COLUNAS)

    linhas = _completar_grade(
        linhas, TOTAL_LINHAS, 0, imagem_cinza.shape[0]
    )
    colunas = _completar_grade(
        colunas, TOTAL_COLUNAS, 0, imagem_cinza.shape[1]
    )

    if len(linhas) != TOTAL_LINHAS or len(colunas) != TOTAL_COLUNAS:
        raise RuntimeError(
            "Não foi possível montar a grade 10x20 de bolhas "
            f"(encontradas {len(linhas)} linhas e {len(colunas)} colunas)."
        )

    # Cada círculo detectado é associado à célula mais próxima da grade.
    grade = {}
    for cx, cy, _raio_detectado in centros:
        iy = int(np.argmin(np.abs(np.asarray(linhas) - cy)))
        ix = int(np.argmin(np.abs(np.asarray(colunas) - cx)))
        distancia = math.hypot(cx - colunas[ix], cy - linhas[iy])
        anterior = grade.get((iy, ix))
        if anterior is None or distancia < anterior[0]:
            grade[(iy, ix)] = (distancia, (float(cx), float(cy)))

    bolhas = []
    for iy, cy in enumerate(linhas):
        for ix, cx in enumerate(colunas):
            _distancia, centro = grade.get((iy, ix), (None, (cx, cy)))
            questao = (ix // len(LETRAS)) * QUESTOES_POR_BLOCO + iy + 1
            letra = LETRAS[ix % len(LETRAS)]
            bolhas.append(
                {
                    "questao": questao,
                    "letra": letra,
                    "centro": centro,
                    "raio": raio,
                }
            )

    return bolhas, inicio_respostas, raio


def medir_percentual(imagem_cinza, centro, raio):
    """Percentual de pixels escuros dentro do disco interno da bolha.

    A máscara usa apenas 60% do raio, o que deixa de fora o traço impresso do
    círculo. Assim uma bolha vazia mede aproximadamente 0%.
    """
    altura, largura = imagem_cinza.shape
    cx = int(round(centro[0]))
    cy = int(round(centro[1]))
    interno = max(3, int(round(raio * RAIO_INTERNO_FATOR)))

    x1, x2 = max(0, cx - interno), min(largura, cx + interno + 1)
    y1, y2 = max(0, cy - interno), min(altura, cy + interno + 1)
    recorte = imagem_cinza[y1:y2, x1:x2]

    yy, xx = np.ogrid[(y1 - cy):(y2 - cy), (x1 - cx):(x2 - cx)]
    mascara = (xx * xx + yy * yy) <= (interno * interno)
    total = int(np.count_nonzero(mascara))
    if total == 0:
        return 0.0

    escuros = int(np.count_nonzero(recorte[mascara] < LIMIAR_ESCURO))
    return 100.0 * escuros / total


def _montar_resultados(bolhas):
    """Organiza as bolhas em 40 questões com as notas das 5 alternativas."""
    percentuais = {
        (bolha["questao"], bolha["letra"]): bolha["percentual"]
        for bolha in bolhas
    }

    resultados = []
    for questao in range(1, QUESTOES_POR_BLOCO * 4 + 1):
        item = {"questao": questao}
        for letra in LETRAS:
            chave = (questao, letra)
            if chave not in percentuais:
                raise RuntimeError(
                    f"Bolha não encontrada: questão {questao}, letra {letra}."
                )
            item[letra] = percentuais[chave]
        resultados.append(item)

    return resultados


# ---------------------------------------------------------------------------
# Imagem de conferência e execução completa
# ---------------------------------------------------------------------------
def desenhar_debug(imagem_cinza, bolhas, inicio_respostas, qr, caminho_saida):
    """Salva a página com um círculo em cada bolha e o percentual junto dela."""
    debug = cv2.cvtColor(imagem_cinza, cv2.COLOR_GRAY2BGR)
    largura = debug.shape[1]

    # Linha azul: limite da região RESPOSTAS (acima dela tudo é ignorado).
    cv2.line(
        debug,
        (0, int(inicio_respostas)),
        (largura - 1, int(inicio_respostas)),
        (255, 0, 0),
        2,
    )

    # Marca o centro do QR Code usado como referência de alinhamento.
    if qr is not None:
        qx = int(round(qr["centro"][0]))
        qy = int(round(qr["centro"][1]))
        cv2.drawMarker(
            debug,
            (qx, qy),
            (255, 255, 0),
            cv2.MARKER_CROSS,
            markerSize=40,
            thickness=2,
        )

    for bolha in bolhas:
        cx = int(round(bolha["centro"][0]))
        cy = int(round(bolha["centro"][1]))
        raio = int(round(bolha["raio"]))
        percentual = bolha["percentual"]

        cv2.circle(debug, (cx, cy), raio, (0, 180, 0), 2)

        # Percentual centralizado logo abaixo da bolha, onde há espaço livre
        # entre uma linha de bolhas e a próxima. Texto vermelho para bolhas
        # preenchidas e preto para as vazias.
        texto = f"{percentual:.1f}%"
        escala = 0.35
        (largura_texto, altura_texto), _base = cv2.getTextSize(
            texto, cv2.FONT_HERSHEY_SIMPLEX, escala, 1
        )
        cor_texto = (0, 0, 255) if percentual >= 50.0 else (0, 0, 0)
        cv2.putText(
            debug,
            texto,
            (cx - largura_texto // 2, cy + raio + altura_texto + 6),
            cv2.FONT_HERSHEY_SIMPLEX,
            escala,
            cor_texto,
            1,
            cv2.LINE_AA,
        )

    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    ok, buffer = cv2.imencode(".png", debug)
    if not ok:
        raise RuntimeError(f"Falha ao gerar a imagem de debug: {caminho_saida}")
    caminho_saida.write_bytes(buffer.tobytes())

    return caminho_saida


def analisar_pagina(
    caminho_pdf,
    numero_pagina,
    dpi=DPI,
    salvar_debug=True,
    pasta_debug=None,
    inscricao=None,
):
    """Executa a leitura completa de uma página e devolve os resultados.

    Retorno (dicionário):
        arquivo, pagina, resultados (40 questões), bolhas, raio,
        angulo_medido, angulo_corrigido, inicio_respostas, qr, inscricao,
        imagem_debug.

    pasta_debug deve ser criada uma vez por PDF com criar_pasta_debug(); se
    não for informada, uma pasta própria é criada para esta página. inscricao
    é o texto do QR já lido pelo chamador; quando ausente, é lido aqui apenas
    para nomear a imagem de conferência.
    """
    imagem_rgb = renderizar_pagina(caminho_pdf, numero_pagina, dpi=dpi)
    imagem_cinza = cv2.cvtColor(imagem_rgb, cv2.COLOR_RGB2GRAY)
    del imagem_rgb

    texto_inscricao = inscricao
    if salvar_debug and texto_inscricao is None:
        try:
            from main import ler_qr

            texto_inscricao = ler_qr(imagem_cinza)
        except Exception:
            texto_inscricao = None

    # 1) Referências de alinhamento: linha do cabeçalho (preferida, por ser
    #    longa) e QR Code (reserva e marcação visual).
    qr = localizar_qr(imagem_cinza)
    angulo = _angulo_da_linha_cabecalho(imagem_cinza)
    if angulo is None and qr is not None:
        angulo = qr["angulo"]

    angulo_aplicado = 0.0
    if angulo is not None and abs(angulo) >= LIMIAR_ENDIREITAR:
        imagem_cinza = _endireitar(imagem_cinza, angulo)
        angulo_aplicado = angulo

    # 2) Localiza a região RESPOSTAS, detecta as 200 bolhas e mede cada uma.
    inicio_respostas = localizar_inicio_respostas(imagem_cinza)
    bolhas, inicio_respostas, raio = detectar_bolhas(
        imagem_cinza, inicio_respostas
    )

    for bolha in bolhas:
        bolha["percentual"] = medir_percentual(
            imagem_cinza, bolha["centro"], bolha["raio"]
        )

    resultados = _montar_resultados(bolhas)

    # 3) Imagem de conferência dentro da pasta exclusiva desta leitura do PDF,
    #    com a inscrição do QR e o número da página no nome.
    qr_debug = localizar_qr(imagem_cinza)
    caminho_debug = None
    if salvar_debug:
        if pasta_debug is None:
            pasta_debug = criar_pasta_debug(caminho_pdf)
        nome_arquivo = nome_imagem_debug(texto_inscricao, numero_pagina)
        caminho_debug = desenhar_debug(
            imagem_cinza,
            bolhas,
            inicio_respostas,
            qr_debug,
            Path(pasta_debug) / nome_arquivo,
        )

    return {
        "arquivo": Path(caminho_pdf).name,
        "pagina": numero_pagina,
        "resultados": resultados,
        "bolhas": bolhas,
        "raio": raio,
        "angulo_corrigido": angulo_aplicado,
        "angulo_medido": angulo if angulo is not None else 0.0,
        "inicio_respostas": inicio_respostas,
        "qr": qr_debug,
        "inscricao": texto_inscricao,
        "imagem_debug": caminho_debug,
    }


def imprimir_resultados(resultados):
    """Imprime uma tabela com os 5 percentuais de cada questão."""
    print(f"{'Questão':>7} " + " ".join(f"{letra:>7}" for letra in LETRAS))
    for item in resultados:
        valores = " ".join(f"{item[letra]:>6.1f}%" for letra in LETRAS)
        print(f"{item['questao']:>7} {valores}")


def main():
    """Processa uma página do primeiro PDF de entrada/ (ou dos argumentos)."""
    if len(sys.argv) > 2:
        try:
            numero_pagina = int(sys.argv[2])
        except ValueError:
            print("Uso: python bolhas.py [caminho_do_pdf] [numero_da_pagina]")
            return
    else:
        numero_pagina = 1

    if len(sys.argv) > 1:
        caminho_pdf = Path(sys.argv[1])
    else:
        pdfs = sorted((PASTA_RAIZ / "entrada").glob("*.pdf"))
        if not pdfs:
            print("Nenhum PDF encontrado em entrada/.")
            return
        caminho_pdf = pdfs[0]

    pasta_debug = criar_pasta_debug(caminho_pdf)
    try:
        info = analisar_pagina(
            caminho_pdf, numero_pagina, pasta_debug=pasta_debug
        )
    except Exception as erro:
        print(f"Erro ao processar {caminho_pdf.name}: {erro}")
        return

    print(f"Arquivo: {info['arquivo']} | página {info['pagina']}")
    if info["inscricao"]:
        print(f"Inscrição (QR): {info['inscricao']}")
    else:
        print("Inscrição (QR): NÃO LIDA")
    print(
        f"Inclinação medida: {info['angulo_medido']:.2f}° | "
        f"corrigida: {info['angulo_corrigido']:.2f}°"
    )
    print(f"Raio médio das bolhas: {info['raio']:.1f} px")
    print()
    imprimir_resultados(info["resultados"])
    print(f"\nImagem de debug: {info['imagem_debug']}")


if __name__ == "__main__":
    main()
