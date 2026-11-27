"""
Configurações gerais do Leitor Shaolin.

Este arquivo centraliza os parâmetros que variam entre as provas. A planilha
completa continua sendo gerada como antes; a planilha de cartões usa estes
dados para montar o lote de apuração e o nome do arquivo.
"""

# Quantidade de questões da prova: 40 para o cartão completo ou 20 para o
# cartão reduzido.
qtd_questoes = 40

# Tipo do cartão: "G" para Geral ou "S" para Social.
tipo_cartao = "G"

# Data da prova no formato DD-MM-AAAA. Ajuste se a prova for de outro dia.
data_prova = "11-10-2026"

# Nome da escola. Se estiver preenchido, o sistema considera vestibular escolar
# e inclui o colégio no lote e no nome do arquivo. Se ficar vazio, considera
# vestibular não escolar e omite essa parte.
nome_escola = ""

