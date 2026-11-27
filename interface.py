"""
Leitor Shaolin - Interface gráfica com CustomTkinter.

A tela permite:
  - selecionar o PDF a ser processado (o primeiro PDF de entrada/ já vem
    pré-selecionado);
  - informar tipo do cartão, data da prova, quantidade de questões e escola;
  - opcionalmente, gerar também a planilha de cartões em XML 2003;
  - acompanhar os logs do processamento;
  - ver quais páginas precisam de revisão.

A data é formatada automaticamente com traços e o campo de quantidade aceita
somente números de 1 a 40. A interface usa a mesma rotina de processamento de
planilha.py. As alterações feitas nos campos valem para a execução atual; os
valores iniciais são lidos de config.py.
"""

import queue
import threading
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

import config
import planilha


class AplicativoLeitorShaolin(ctk.CTk):
    """Janela principal do Leitor Shaolin."""

    def __init__(self):
        super().__init__()

        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        self.title("Leitor Shaolin")
        self.geometry("1080x780")
        self.minsize(940, 680)

        self.var_pdf = ctk.StringVar(value=self._pdf_inicial())
        self.var_tipo = ctk.StringVar(value=self._tipo_inicial())
        self.var_data = ctk.StringVar(value=self._data_inicial())
        self.var_quantidade = ctk.StringVar(value=self._quantidade_inicial())
        self.var_escola = ctk.StringVar(value=str(config.nome_escola or "").strip())
        self.var_gerar_xml_2003 = ctk.BooleanVar(
            value=self._gerar_xml_2003_inicial()
        )
        self.var_status = ctk.StringVar(
            value="Selecione um PDF e preencha os dados obrigatórios."
        )

        self.fila_mensagens = queue.Queue()
        self.processando = False
        self._atualizando_mascara_data = False

        self._construir_interface()
        self._configurar_validacao()
        self._atualizar_botao_processar()
        self.after(100, self._processar_fila)

        if self.var_pdf.get():
            self._registrar_log(
                "Bem-vindo ao Leitor Shaolin. "
                f"PDF pré-selecionado da pasta entrada: {self.var_pdf.get()}"
            )
        else:
            self._registrar_log(
                "Bem-vindo ao Leitor Shaolin. Nenhum PDF encontrado em "
                "entrada/; use o botão Selecionar PDF."
            )

    # ------------------------------------------------------------------
    # Construção da tela
    # ------------------------------------------------------------------

    def _construir_interface(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._criar_cabecalho()
        self._criar_formulario()
        self._criar_barra_acoes()
        self._criar_abas()

    def _criar_cabecalho(self):
        cabecalho = ctk.CTkFrame(self, fg_color="transparent")
        cabecalho.grid(row=0, column=0, padx=24, pady=(20, 8), sticky="ew")
        cabecalho.grid_columnconfigure(0, weight=1)

        titulo = ctk.CTkLabel(
            cabecalho,
            text="Leitor Shaolin",
            font=ctk.CTkFont(size=28, weight="bold"),
            anchor="w",
        )
        titulo.grid(row=0, column=0, sticky="w")

        subtitulo = ctk.CTkLabel(
            cabecalho,
            text=(
                "Leitura de QR Code e bolhas dos cartões-resposta em PDF"
            ),
            font=ctk.CTkFont(size=14),
            text_color=("gray35", "gray70"),
            anchor="w",
        )
        subtitulo.grid(row=1, column=0, sticky="w", pady=(2, 0))

    def _criar_formulario(self):
        formulario = ctk.CTkFrame(self)
        formulario.grid(row=1, column=0, padx=24, pady=8, sticky="ew")
        formulario.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            formulario,
            text="Arquivo PDF *",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=0, padx=(18, 12), pady=(18, 8), sticky="w")

        self.entrada_pdf = ctk.CTkEntry(
            formulario,
            textvariable=self.var_pdf,
            state="readonly",
            placeholder_text="Nenhum arquivo selecionado",
        )
        self.entrada_pdf.grid(
            row=0, column=1, padx=(0, 10), pady=(18, 8), sticky="ew"
        )

        self.botao_selecionar_pdf = ctk.CTkButton(
            formulario,
            text="Selecionar PDF",
            width=140,
            command=self._selecionar_pdf,
        )
        self.botao_selecionar_pdf.grid(
            row=0, column=2, padx=(0, 18), pady=(18, 8), sticky="e"
        )

        campos = ctk.CTkFrame(formulario, fg_color="transparent")
        campos.grid(
            row=1, column=0, columnspan=3, padx=18, pady=(4, 10), sticky="ew"
        )
        for coluna in range(4):
            campos.grid_columnconfigure(coluna, weight=1)

        self._criar_campo_tipo(campos, coluna=0)
        self._criar_campo_data(campos, coluna=1)
        self._criar_campo_quantidade(campos, coluna=2)
        self._criar_campo_escola(campos, coluna=3)

        self.checkbox_xml_2003 = ctk.CTkCheckBox(
            formulario,
            text="Gerar também planilha XML 2003 dos cartões",
            variable=self.var_gerar_xml_2003,
            font=ctk.CTkFont(size=13),
        )
        self.checkbox_xml_2003.grid(
            row=2,
            column=0,
            columnspan=3,
            padx=18,
            pady=(0, 16),
            sticky="w",
        )

    def _criar_campo_tipo(self, pai, coluna):
        grupo = ctk.CTkFrame(pai, fg_color="transparent")
        grupo.grid(row=0, column=coluna, padx=(0, 12), sticky="ew")
        grupo.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            grupo,
            text="Tipo do cartão *",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.seletor_tipo = ctk.CTkComboBox(
            grupo,
            values=["", "Geral", "Social"],
            variable=self.var_tipo,
            state="readonly",
        )
        self.seletor_tipo.grid(row=1, column=0, sticky="ew")

    def _criar_campo_data(self, pai, coluna):
        grupo = ctk.CTkFrame(pai, fg_color="transparent")
        grupo.grid(row=0, column=coluna, padx=(0, 12), sticky="ew")
        grupo.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            grupo,
            text="Data da prova *",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.entrada_data = ctk.CTkEntry(
            grupo,
            textvariable=self.var_data,
            placeholder_text="DD-MM-AAAA",
        )
        self.entrada_data.grid(row=1, column=0, sticky="ew")

    def _criar_campo_quantidade(self, pai, coluna):
        grupo = ctk.CTkFrame(pai, fg_color="transparent")
        grupo.grid(row=0, column=coluna, padx=(0, 12), sticky="ew")
        grupo.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            grupo,
            text="Questões (1 a 40) *",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        comando_validacao = self.register(self._validar_quantidade)
        self.entrada_quantidade = ctk.CTkEntry(
            grupo,
            textvariable=self.var_quantidade,
            placeholder_text="20",
            validate="key",
            validatecommand=(comando_validacao, "%P"),
        )
        self.entrada_quantidade.grid(row=1, column=0, sticky="ew")

    def _criar_campo_escola(self, pai, coluna):
        grupo = ctk.CTkFrame(pai, fg_color="transparent")
        grupo.grid(row=0, column=coluna, sticky="ew")
        grupo.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            grupo,
            text="Nome da escola (opcional)",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.entrada_escola = ctk.CTkEntry(
            grupo,
            textvariable=self.var_escola,
            placeholder_text="Opcional",
        )
        self.entrada_escola.grid(row=1, column=0, sticky="ew")

    def _criar_barra_acoes(self):
        barra = ctk.CTkFrame(self, fg_color="transparent")
        barra.grid(row=2, column=0, padx=24, pady=(4, 8), sticky="ew")
        barra.grid_columnconfigure(0, weight=1)

        self.label_status = ctk.CTkLabel(
            barra,
            textvariable=self.var_status,
            anchor="w",
            justify="left",
            text_color=("gray35", "gray70"),
        )
        self.label_status.grid(row=0, column=0, sticky="w")

        self.progresso = ctk.CTkProgressBar(barra, width=180)
        self.progresso.grid(row=0, column=1, padx=(12, 16))
        self.progresso.set(0)

        self.botao_processar = ctk.CTkButton(
            barra,
            text="Processar",
            width=160,
            height=38,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._iniciar_processamento,
        )
        self.botao_processar.grid(row=0, column=2)

    def _criar_abas(self):
        self.abas = ctk.CTkTabview(self)
        self.abas.grid(row=3, column=0, padx=24, pady=(4, 20), sticky="nsew")

        aba_logs = self.abas.add("Logs")
        aba_revisao = self.abas.add("Páginas para revisão")

        self._criar_aba_logs(aba_logs)
        self._criar_aba_revisao(aba_revisao)

    def _criar_aba_logs(self, aba):
        aba.grid_columnconfigure(0, weight=1)
        aba.grid_rowconfigure(0, weight=1)

        self.texto_log = ctk.CTkTextbox(
            aba,
            wrap="word",
            font=ctk.CTkFont(family="Consolas", size=12),
            state="disabled",
        )
        self.texto_log.grid(row=0, column=0, padx=8, pady=8, sticky="nsew")

    def _criar_aba_revisao(self, aba):
        aba.grid_columnconfigure(0, weight=1)
        aba.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            aba,
            text="Páginas com Status REVISAR",
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=8, pady=(8, 4), sticky="w")

        self.quadro_revisao = ctk.CTkFrame(aba)
        self.quadro_revisao.grid(row=1, column=0, padx=8, pady=(0, 8), sticky="nsew")
        self.quadro_revisao.grid_columnconfigure(0, weight=1)
        self.quadro_revisao.grid_rowconfigure(0, weight=1)

        colunas = ("arquivo", "pagina", "inscricao", "motivo")
        self.tabela_revisao = ttk.Treeview(
            self.quadro_revisao,
            columns=colunas,
            show="headings",
            selectmode="browse",
        )
        self.tabela_revisao.heading("arquivo", text="Arquivo")
        self.tabela_revisao.heading("pagina", text="Página")
        self.tabela_revisao.heading("inscricao", text="Inscrição")
        self.tabela_revisao.heading("motivo", text="Motivo")
        self.tabela_revisao.column("arquivo", width=220, anchor="w")
        self.tabela_revisao.column("pagina", width=70, anchor="center")
        self.tabela_revisao.column("inscricao", width=180, anchor="w")
        self.tabela_revisao.column("motivo", width=380, anchor="w")
        self.tabela_revisao.grid(row=0, column=0, sticky="nsew")

        barra_vertical = ttk.Scrollbar(
            self.quadro_revisao,
            orient="vertical",
            command=self.tabela_revisao.yview,
        )
        barra_vertical.grid(row=0, column=1, sticky="ns")
        self.tabela_revisao.configure(yscrollcommand=barra_vertical.set)

        self.label_sem_revisao = ctk.CTkLabel(
            self.quadro_revisao,
            text="Nenhuma página precisa de revisão.",
            text_color=("gray35", "gray70"),
        )
        self.label_sem_revisao.grid(row=0, column=0, columnspan=2, sticky="nsew")

        self.tabela_revisao.grid_remove()
        barra_vertical.grid_remove()
        self._barra_revisao = barra_vertical

    # ------------------------------------------------------------------
    # Validação do formulário
    # ------------------------------------------------------------------

    def _configurar_validacao(self):
        self.var_data.trace_add("write", self._mascarar_data)

        for variavel in (
            self.var_pdf,
            self.var_tipo,
            self.var_data,
            self.var_quantidade,
            self.var_escola,
        ):
            variavel.trace_add("write", self._ao_alterar_campo)

    def _mascarar_data(self, *_args):
        """Mantém a data no formato DD-MM-AAAA enquanto o usuário digita."""
        if self._atualizando_mascara_data:
            return

        atual = self.var_data.get()
        formatada = self._formatar_data_com_mascara(atual)
        if formatada == atual:
            return

        cursor_atual = self.entrada_data.index("insert")
        digitos_antes_cursor = sum(
            caractere.isdigit() for caractere in atual[:cursor_atual]
        )
        destino_cursor = self._posicao_cursor_data(
            formatada, digitos_antes_cursor
        )

        self._atualizando_mascara_data = True
        try:
            # Atualiza o próprio widget, e não apenas a StringVar, para que o
            # texto e o cursor fiquem sincronizados antes da próxima tecla.
            self.entrada_data.delete(0, "end")
            self.entrada_data.insert(0, formatada)
            self.entrada_data.icursor(destino_cursor)
        finally:
            self._atualizando_mascara_data = False

    @staticmethod
    def _validar_quantidade(texto_proposto):
        """Permite apenas 1 ou 2 dígitos, no intervalo de 1 a 40."""
        if texto_proposto == "":
            return True
        if not texto_proposto.isdigit() or len(texto_proposto) > 2:
            return False
        if len(texto_proposto) > 1 and texto_proposto.startswith("0"):
            return False
        return 1 <= int(texto_proposto) <= planilha.TOTAL_QUESTOES

    def _ao_alterar_campo(self, *_args):
        self._atualizar_botao_processar()

    def _avaliar_formulario(self):
        """Retorna (pode_processar, mensagem_para_o_usuário)."""
        caminho_texto = self.var_pdf.get().strip()
        if not caminho_texto:
            return False, "Selecione um arquivo PDF para processar."

        caminho = Path(caminho_texto)
        if not caminho.is_file() or caminho.suffix.lower() != ".pdf":
            return False, "O arquivo selecionado não é um PDF válido."

        tipo = self.var_tipo.get().strip()
        if tipo not in {"Geral", "Social"}:
            return False, "Selecione o tipo do cartão (Geral ou Social)."

        data = self.var_data.get().strip()
        if not data:
            return False, "Informe a data da prova no formato DD-MM-AAAA."
        try:
            planilha.formatar_data_prova(data)
        except ValueError as erro:
            return False, str(erro)

        quantidade = self.var_quantidade.get().strip()
        if not quantidade:
            return False, "Informe a quantidade de questões (1 a 40)."
        try:
            planilha.validar_qtd_questoes(quantidade)
        except ValueError as erro:
            return False, str(erro)

        return True, "Pronto para processar."

    def _atualizar_botao_processar(self, atualizar_status=True):
        if self.processando:
            return

        valido, mensagem = self._avaliar_formulario()
        if atualizar_status:
            self.var_status.set(mensagem)
        self.botao_processar.configure(
            state="normal" if valido else "disabled",
            text="Processar",
        )

    # ------------------------------------------------------------------
    # Ações
    # ------------------------------------------------------------------

    def _selecionar_pdf(self):
        opcoes = {
            "parent": self,
            "title": "Selecione o PDF do cartão-resposta",
            "filetypes": [("Arquivos PDF", "*.pdf")],
        }
        if planilha.PASTA_ENTRADA.is_dir():
            opcoes["initialdir"] = str(planilha.PASTA_ENTRADA)

        caminho = filedialog.askopenfilename(**opcoes)
        if not caminho:
            return

        self.var_pdf.set(caminho)
        self._registrar_log(f"PDF selecionado: {caminho}")

    def _obter_dados_formulario(self):
        valido, mensagem = self._avaliar_formulario()
        if not valido:
            messagebox.showwarning("Dados incompletos", mensagem, parent=self)
            return None

        tipo = self.var_tipo.get().strip()
        return {
            "pdf": Path(self.var_pdf.get().strip()),
            "tipo_cartao": "G" if tipo == "Geral" else "S",
            "data_prova": self.var_data.get().strip(),
            "qtd_questoes": int(self.var_quantidade.get().strip()),
            "nome_escola": self.var_escola.get().strip(),
            "gerar_xml_2003": bool(self.var_gerar_xml_2003.get()),
        }

    def _iniciar_processamento(self):
        if self.processando:
            return

        dados = self._obter_dados_formulario()
        if dados is None:
            return

        self.processando = True
        self.botao_processar.configure(state="disabled", text="Processando...")
        self.var_status.set("Processando... acompanhe os logs abaixo.")
        self.progresso.start()
        self._bloquear_campos(True)
        self._limpar_revisao()
        self.abas.set("Logs")
        self._registrar_log("\n" + "-" * 72)
        xml_2003 = "sim" if dados["gerar_xml_2003"] else "não"
        self._registrar_log(
            f"Iniciando processamento de {dados['pdf'].name} | "
            f"{dados['tipo_cartao']} | {dados['data_prova']} | "
            f"{dados['qtd_questoes']} questões | XML 2003: {xml_2003}"
        )

        thread = threading.Thread(
            target=self._executar_processamento,
            args=(dados,),
            daemon=True,
        )
        thread.start()

    def _executar_processamento(self, dados):
        """Executa o pipeline fora da thread da interface."""
        try:
            resultado = planilha.processar_pdfs(
                [dados["pdf"]],
                qtd_questoes=dados["qtd_questoes"],
                tipo_cartao=dados["tipo_cartao"],
                data_prova=dados["data_prova"],
                nome_escola=dados["nome_escola"],
                gerar_xml_2003=dados["gerar_xml_2003"],
                log=lambda mensagem: self.fila_mensagens.put(
                    ("log", mensagem)
                ),
            )
            self.fila_mensagens.put(("fim", resultado))
        except Exception as erro:
            self.fila_mensagens.put(
                ("erro", f"{type(erro).__name__}: {erro}")
            )

    def _processar_fila(self):
        try:
            while True:
                tipo, conteudo = self.fila_mensagens.get_nowait()
                if tipo == "log":
                    self._registrar_log(conteudo)
                elif tipo == "fim":
                    self._finalizar_processamento(conteudo)
                elif tipo == "erro":
                    self._tratar_erro(conteudo)
        except queue.Empty:
            pass

        self.after(100, self._processar_fila)

    def _finalizar_processamento(self, resultado):
        total = resultado.get("total", 0)
        ok = resultado.get("ok", 0)
        revisar = resultado.get("revisar", [])
        erros = resultado.get("erros", [])

        self.processando = False
        self.progresso.stop()
        self.progresso.set(0)
        self._bloquear_campos(False)
        self._preencher_revisao(revisar)

        if total == 0:
            if erros:
                self.var_status.set("Não foi possível processar o PDF. Veja os logs.")
            else:
                self.var_status.set("Nenhuma página foi processada.")
            self._registrar_log("Nenhuma página foi processada.")
        else:
            avisos = " | Com avisos" if erros else ""
            self.var_status.set(
                f"Concluído: {total} página(s) | OK: {ok} | "
                f"REVISAR: {len(revisar)}{avisos}"
            )
            self._registrar_log(
                f"Concluído: {total} página(s) | OK: {ok} | "
                f"REVISAR: {len(revisar)}{avisos}"
            )

        if revisar:
            self.abas.set("Páginas para revisão")
            self._registrar_log(
                f"{len(revisar)} página(s) precisam de revisão. "
                "Veja a aba 'Páginas para revisão'."
            )
        else:
            self._registrar_log("Nenhuma página precisa de revisão.")

        self._atualizar_botao_processar(atualizar_status=False)

    def _tratar_erro(self, mensagem):
        self.processando = False
        self.progresso.stop()
        self.progresso.set(0)
        self._bloquear_campos(False)
        self.var_status.set("O processamento falhou. Veja os logs.")
        self._registrar_log(f"ERRO: {mensagem}")
        self._atualizar_botao_processar(atualizar_status=False)
        messagebox.showerror(
            "Erro no processamento",
            f"Não foi possível concluir o processamento:\n\n{mensagem}",
            parent=self,
        )

    # ------------------------------------------------------------------
    # Utilidades de tela
    # ------------------------------------------------------------------

    def _registrar_log(self, mensagem):
        self.texto_log.configure(state="normal")
        self.texto_log.insert("end", f"{mensagem}\n")
        self.texto_log.see("end")
        self.texto_log.configure(state="disabled")

    def _limpar_revisao(self):
        for item in self.tabela_revisao.get_children():
            self.tabela_revisao.delete(item)
        self.tabela_revisao.grid_remove()
        self._barra_revisao.grid_remove()
        self.label_sem_revisao.grid()

    def _preencher_revisao(self, linhas):
        self._limpar_revisao()
        if not linhas:
            return

        self.label_sem_revisao.grid_remove()
        self.tabela_revisao.grid()
        self._barra_revisao.grid()

        for linha in linhas:
            self.tabela_revisao.insert(
                "",
                "end",
                values=(
                    linha.get("arquivo", ""),
                    linha.get("pagina", ""),
                    linha.get("inscricao") or "—",
                    linha.get("motivo") or "Status REVISAR",
                ),
            )

    def _bloquear_campos(self, bloquear):
        estado_entrada = "disabled" if bloquear else "normal"
        for entrada in (
            self.entrada_data,
            self.entrada_quantidade,
            self.entrada_escola,
        ):
            entrada.configure(state=estado_entrada)

        self.seletor_tipo.configure(
            state="disabled" if bloquear else "readonly"
        )
        self.botao_selecionar_pdf.configure(
            state="disabled" if bloquear else "normal"
        )
        self.checkbox_xml_2003.configure(
            state="disabled" if bloquear else "normal"
        )

    @staticmethod
    def _formatar_data_com_mascara(texto):
        """Extrai até 8 dígitos e devolve no formato DD-MM-AAAA parcial."""
        digitos = "".join(
            caractere for caractere in str(texto or "") if caractere.isdigit()
        )[:8]
        partes = [digitos[:2]]
        if len(digitos) > 2:
            partes.append(digitos[2:4])
        if len(digitos) > 4:
            partes.append(digitos[4:8])
        return "-".join(partes)

    @staticmethod
    def _posicao_cursor_data(texto_formatado, digitos_antes_cursor):
        """Converte a quantidade de dígitos antes do cursor no índice formatado."""
        if digitos_antes_cursor <= 0:
            return 0

        vistos = 0
        for indice, caractere in enumerate(texto_formatado):
            if not caractere.isdigit():
                continue
            vistos += 1
            if vistos == digitos_antes_cursor:
                posicao = indice + 1
                if (
                    posicao < len(texto_formatado)
                    and texto_formatado[posicao] == "-"
                ):
                    posicao += 1
                return posicao
        return len(texto_formatado)

    @staticmethod
    def _data_inicial():
        valor = str(config.data_prova or "").strip()
        if not valor:
            return ""
        try:
            return planilha.formatar_data_prova(valor).replace("/", "-")
        except ValueError:
            return AplicativoLeitorShaolin._formatar_data_com_mascara(valor)

    @staticmethod
    def _quantidade_inicial():
        try:
            return str(planilha.validar_qtd_questoes(config.qtd_questoes))
        except ValueError:
            return "20"

    @staticmethod
    def _gerar_xml_2003_inicial():
        return bool(getattr(config, "gerar_xml_2003", False))

    @staticmethod
    def _pdf_inicial():
        """Devolve o primeiro PDF da pasta entrada/, em ordem alfabética."""
        pasta = planilha.PASTA_ENTRADA
        if not pasta.is_dir():
            return ""
        try:
            pdfs = sorted(
                arquivo
                for arquivo in pasta.iterdir()
                if arquivo.is_file() and arquivo.suffix.lower() == ".pdf"
            )
        except OSError:
            return ""
        return str(pdfs[0]) if pdfs else ""

    @staticmethod
    def _tipo_inicial():
        valor = str(config.tipo_cartao or "").strip()
        if not valor:
            return ""
        try:
            return planilha.normalizar_tipo_cartao(valor)
        except ValueError:
            return ""


def main():
    aplicativo = AplicativoLeitorShaolin()
    aplicativo.mainloop()


if __name__ == "__main__":
    main()
