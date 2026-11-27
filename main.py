"""
Leitor Shaolin - Etapa 1: leitura do QR Code dos cartões-resposta.

O que este script faz:
  1. Percorre todos os PDFs da pasta entrada/.
  2. Converte cada página em imagem a 300 DPI com o PyMuPDF.
  3. Salva essa imagem em saida/debug/ para conferência visual.
  4. Tenta ler o QR Code com o OpenCV e, se falhar, com o pyzbar.
  5. Imprime no terminal: nome do arquivo | número da página | texto do QR Code
     (ou "NÃO LIDO" quando o QR Code não pode ser decodificado).

Cada página é renderizada, processada e descartada antes de passar para a
próxima, para que PDFs com centenas de páginas não estourem a memória.
"""

from pathlib import Path

import cv2
import numpy as np
import pymupdf
from pyzbar.pyzbar import decode as pyzbar_decode

# Pastas do projeto (sempre relativas ao local deste arquivo).
PASTA_RAIZ = Path(__file__).resolve().parent
PASTA_ENTRADA = PASTA_RAIZ / "entrada"
PASTA_DEBUG = PASTA_RAIZ / "saida" / "debug"

# Resolução usada na rasterização das páginas do PDF.
DPI = 300


def ler_qr_com_opencv(imagem_cinza: np.ndarray) -> str | None:
    """Tenta decodificar o QR Code com o detector nativo do OpenCV.

    Retorna o texto encontrado ou None se nada for decodificado.
    """
    detector = cv2.QRCodeDetector()
    texto, _pontos, _retificado = detector.detectAndDecode(imagem_cinza)
    # O OpenCV devolve string vazia quando não encontra/decodifica o QR Code.
    return texto.strip() or None


def ler_qr_com_pyzbar(imagem_cinza: np.ndarray) -> str | None:
    """Tenta decodificar o QR Code com o pyzbar (fallback do OpenCV).

    Retorna o texto encontrado ou None se nada for decodificado.
    """
    for codigo in pyzbar_decode(imagem_cinza):
        if codigo.type != "QRCODE":
            continue  # ignora outros tipos de código de barras
        texto = codigo.data.decode("utf-8", errors="replace").strip()
        if texto:
            return texto
    return None


def ler_qr(imagem_cinza: np.ndarray) -> str | None:
    """Lê o QR Code dando prioridade ao OpenCV e usando o pyzbar como reserva."""
    texto = ler_qr_com_opencv(imagem_cinza)
    if texto:
        return texto
    return ler_qr_com_pyzbar(imagem_cinza)


def processar_pdf(caminho_pdf: Path) -> tuple[int, int]:
    """Processa um PDF página por página.

    Retorna uma tupla (páginas com QR lido, páginas sem leitura).
    """
    lidos = 0
    nao_lidos = 0

    with pymupdf.open(caminho_pdf) as documento:
        for numero_pagina, pagina in enumerate(documento, start=1):
            # Renderiza SOMENTE a página atual a 300 DPI (RGB, sem transparência).
            pixmap = pagina.get_pixmap(
                dpi=DPI, colorspace=pymupdf.csRGB, alpha=False
            )

            # Salva a imagem de conferência antes de qualquer processamento.
            nome_imagem = f"{caminho_pdf.stem}_pagina_{numero_pagina:03d}.png"
            caminho_imagem = PASTA_DEBUG / nome_imagem
            pixmap.save(caminho_imagem)

            # Converte o pixmap em um array NumPy em tons de cinza para a leitura.
            imagem_rgb = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
                pixmap.height, pixmap.width, pixmap.n
            )
            imagem_cinza = cv2.cvtColor(imagem_rgb, cv2.COLOR_RGB2GRAY)

            texto_qr = ler_qr(imagem_cinza)

            if texto_qr:
                lidos += 1
                print(f"{caminho_pdf.name} | página {numero_pagina} | {texto_qr}")
            else:
                nao_lidos += 1
                print(f"{caminho_pdf.name} | página {numero_pagina} | NÃO LIDO")

            # Libera a memória da página atual antes de ir para a próxima.
            del imagem_cinza, imagem_rgb, pixmap

    return lidos, nao_lidos


def main() -> None:
    """Ponto de entrada: varre a pasta entrada/ e processa cada PDF."""
    PASTA_DEBUG.mkdir(parents=True, exist_ok=True)

    if not PASTA_ENTRADA.is_dir():
        print(f"Pasta não encontrada: {PASTA_ENTRADA}")
        return

    # Lista apenas arquivos .pdf, em ordem alfabética para saída previsível.
    pdfs = sorted(
        arquivo
        for arquivo in PASTA_ENTRADA.iterdir()
        if arquivo.is_file() and arquivo.suffix.lower() == ".pdf"
    )

    if not pdfs:
        print(f"Nenhum PDF encontrado em {PASTA_ENTRADA}")
        return

    print(f"{len(pdfs)} PDF(s) encontrado(s) em {PASTA_ENTRADA}")
    print(f"Imagens de conferência serão salvas em {PASTA_DEBUG}\n")

    total_lidos = 0
    total_nao_lidos = 0

    for caminho_pdf in pdfs:
        try:
            lidos, nao_lidos = processar_pdf(caminho_pdf)
        except Exception as erro:
            # Um PDF com problema não deve interromper o processamento dos demais.
            print(f"{caminho_pdf.name} | erro ao processar: {erro}")
            continue

        total_lidos += lidos
        total_nao_lidos += nao_lidos

    print(
        f"\nResumo: {total_lidos} página(s) com QR Code lido, "
        f"{total_nao_lidos} página(s) sem leitura."
    )


if __name__ == "__main__":
    main()
