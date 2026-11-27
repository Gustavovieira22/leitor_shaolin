"""
Organização das imagens de debug do Leitor Shaolin.

Cada execução de leitura de um PDF cria uma pasta própria:

    saida/debug/<nome_do_pdf>_<AAAA-MM-DD>/

Se a pasta já existir (mesmo PDF lido novamente no mesmo dia), é criada uma
nova com sufixo _2, _3, etc. As imagens recebem o texto lido no QR Code e o
número da página; quando o QR não é lido, usa-se o prefixo SEM-QR.
"""

from datetime import date
from pathlib import Path
import unicodedata

PASTA_RAIZ = Path(__file__).resolve().parent
PASTA_DEBUG = PASTA_RAIZ / "saida" / "debug"


def nome_seguro(texto):
    """Converte um nome para ASCII, sem acentos, espaços ou pontuação."""
    sem_acento = (
        unicodedata.normalize("NFKD", texto)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    nome = "".join(
        caractere if (caractere.isalnum() or caractere in "-_") else "_"
        for caractere in sem_acento
    )
    while "__" in nome:
        nome = nome.replace("__", "_")
    return nome.strip("_") or "pagina"


def criar_pasta_debug(caminho_pdf, data=None):
    """Cria e devolve a pasta de debug exclusiva desta leitura do PDF.

    O nome base é <nome_do_pdf>_<AAAA-MM-DD>. Se ele já existir, tenta _2,
    _3, ... até encontrar um nome livre, sem sobrescrever leituras anteriores.
    """
    dia = (
        data.strftime("%Y-%m-%d")
        if isinstance(data, date)
        else (data or date.today().isoformat())
    )
    base = f"{nome_seguro(Path(caminho_pdf).stem)}_{dia}"

    PASTA_DEBUG.mkdir(parents=True, exist_ok=True)

    contador = 1
    while True:
        nome = base if contador == 1 else f"{base}_{contador}"
        caminho = PASTA_DEBUG / nome
        try:
            caminho.mkdir()
        except FileExistsError:
            contador += 1
            continue
        return caminho


def nome_imagem_debug(inscricao, numero_pagina):
    """Monta o nome da imagem com a inscrição do QR e o número da página."""
    texto = str(inscricao).strip() if inscricao else ""
    prefixo = nome_seguro(texto) if texto else "SEM-QR"
    return f"{prefixo}_pagina_{numero_pagina:03d}.png"
