"""
Configurações gerais do Leitor Shaolin.

Este arquivo centraliza os parâmetros que variam entre as provas. A planilha
completa continua sendo gerada como antes; a planilha de cartões usa estes
dados para montar o lote de apuração e o nome do arquivo. Opcionalmente, a
planilha de cartões também pode ser gerada em XML Spreadsheet 2003.
"""

# Quantidade de questões da prova. O cartão possui 40 questões; use qualquer
# valor entre 1 e 40. O padrão da interface é 20.
qtd_questoes = 20

# Tipo do cartão: "G" para Geral ou "S" para Social. Deixe vazio para
# preencher na interface.
tipo_cartao = ""

# Data da prova no formato DD-MM-AAAA. Deixe vazio para preencher na interface.
data_prova = ""

# Nome da escola. Se estiver preenchido, o sistema considera vestibular escolar
# e inclui o colégio no lote e no nome do arquivo. Se ficar vazio, considera
# vestibular não escolar e omite essa parte. Este é o único campo opcional.
nome_escola = ""

# Gera também a planilha de Cartões CRM no formato XML Spreadsheet 2003 (.xml).
# A planilha .xlsx continua sendo gerada normalmente. Na interface, este é o
# valor inicial da opção "Gerar também planilha XML 2003 dos cartões".
gerar_xml_2003 = False

