import os
import sys
import threading
import subprocess
from datetime import datetime
import customtkinter as ctk
from PIL import Image, ImageDraw
from customtkinter import filedialog

from bots.patrimonio import executar_bot_patrimonio
from bots.cardapios import executar_bot_cardapios
from bots.enfermarias_leitos import executar_bot_enfermarias_leitos
from bots.pacientes import executar_bot_pacientes


def configurar_caminho_playwright():
    if hasattr(sys, '_MEIPASS'):
        caminho_temp = os.path.join(sys._MEIPASS, "ms-playwright")
        if os.path.exists(caminho_temp):
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = caminho_temp
            return

    caminho_executavel = os.path.dirname(os.path.abspath(sys.argv[0]))
    caminho_local = os.path.join(caminho_executavel, "ms-playwright")
    if os.path.exists(caminho_local):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = caminho_local


configurar_caminho_playwright()

ctk.set_appearance_mode("Light")

COR_BRANCO_PURO = "#FFFFFF"
COR_CARD_BG = "#FFFFFF"
COR_CARD_TOPO_VERDE = "#06373A"
COR_BORDA = "#E2E8F0"
COR_TEXTO_TITULO = "#0F172A"
COR_TEXTO_PADRAO = "#334155"
COR_TEXTO_MUTED = "#64748B"
COR_INPUT_BG = "#F8FAFC"
COR_AZUL_BOTAO = "#0284C7"
COR_AZUL_HOVER = "#0369A1"
COR_TEAL_MENU = "#0F766E"

LISTA_UNIDADES = [
    "São Geraldo (Matriz)", "Assim Saúde (São Jose)", "CAPS III Maria do Socorro ( Rocinha)",
    "Centro Pediátrico da Lagoa", "Cliente Teste", "Hospital Estadual Tavares de Macedo (HETM)",
    "Hospital Federal Cardoso Fontes", "Hospital Federal de Bonsucesso", "Hospital Federal de Ipanema",
    "Hospital Municipal Lourenço Jorge", "Hospital Municipal Oceânico", "Hospital municipal Paulino Werneck",
    "Med Sênior - Campo Grande", "Pronto Baby", "UERJ"
]

LISTA_CATEGORIAS_DIETA = ["Básica / Oral", "Enteral", "Fórmula", "Suplemento", "Outro"]

LISTA_MODOS_ENF_LEITOS = [
    "Enfermarias e Leitos (Completo)",
    "Apenas Enfermarias",
    "Apenas Leitos"
]

EXEMPLOS_FORMATO = {
    "Cadastro de Patrimônio (Equipamentos)": (
        "Exemplo do formato esperado:\n\n"
        "Suporte de TI:\n"
        "Desktop - 6024 - - \n"
        "Etiquetadora - 0384 - Elgin - L42 pro Full\n"
        "Monitor - 7575 - AOC -"
    ),
    "Cadastro de Cardápios (Nutrição)": (
        "Clique em 'Selecionar Arquivos PDF' (pode selecionar varios de uma vez).\n"
        "O robo processara todos em fila e salvara o progresso na pasta de logs."
    ),
    "Cadastro de Enfermarias e Leitos (Nutrição)": (
        "Escolha o modo (Enfermarias e Leitos, Apenas Enfermarias ou Apenas Leitos)\n"
        "e selecione a planilha Excel (.xlsx) exportada do SGNH."
    ),
    "Cadastro de Pacientes (Nutrição)": (
        "Selecione a planilha Excel (.xlsx) de pacientes.\n"
        "Registros com '?' no nome sao pulados automaticamente; dietas sao mapeadas para o sistema."
    )
}


def obter_caminho_recurso(nome_arquivo):
    if hasattr(sys, '_MEIPASS'):
        caminho_temp = os.path.join(sys._MEIPASS, nome_arquivo)
        if os.path.exists(caminho_temp):
            return caminho_temp
    caminho_local = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), nome_arquivo)
    if os.path.exists(caminho_local):
        return caminho_local
    return os.path.join(os.path.abspath("."), nome_arquivo)


def arredondar_cantos_imagem(imagem, raio=12):
    imagem = imagem.convert("RGBA")
    mascara = Image.new("L", imagem.size, 0)
    draw = ImageDraw.Draw(mascara)
    draw.rounded_rectangle((0, 0, imagem.size[0], imagem.size[1]), radius=raio, fill=255)
    img_arredondada = Image.new("RGBA", imagem.size, (0, 0, 0, 0))
    img_arredondada.paste(imagem, (0, 0), mask=mascara)
    return img_arredondada


class CentralAutomacaoApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Central de Automações - São Geraldo Service")
        self.geometry("900x920")
        self.minsize(850, 750)
        self.configure(fg_color=COR_BRANCO_PURO)
        self.URL_SISTEMA = "http://192.168.0.253"

        self.caminhos_pdfs_selecionados = []
        self.caminho_excel_selecionado = None
        self.arquivo_log_atual = None

        base_dir = os.path.dirname(os.path.abspath(sys.argv[0])) if hasattr(sys, '_MEIPASS') else os.path.abspath(".")
        self.pasta_logs = os.path.join(base_dir, "logs")
        os.makedirs(self.pasta_logs, exist_ok=True)

        self.criar_widgets()

    def criar_widgets(self):
        self.frame_topo = ctk.CTkFrame(self, fg_color=COR_CARD_TOPO_VERDE, corner_radius=12)
        self.frame_topo.pack(fill="x", padx=25, pady=(15, 10))

        caminho_logo = obter_caminho_recurso("logo.png")
        if os.path.exists(caminho_logo):
            try:
                img_original = Image.open(caminho_logo)
                w, h = img_original.size
                altura = 48
                largura = int(w * (altura / h))
                img_redimensionada = img_original.resize((largura, altura), Image.Resampling.LANCZOS)
                img_com_cantos = arredondar_cantos_imagem(img_redimensionada, raio=10)
                img_logo = ctk.CTkImage(light_image=img_com_cantos, dark_image=img_com_cantos, size=(largura, altura))
                self.lbl_logo = ctk.CTkLabel(self.frame_topo, image=img_logo, text="")
                self.lbl_logo.pack(side="left", padx=16, pady=12)
            except Exception:
                pass

        self.frame_titulos = ctk.CTkFrame(self.frame_topo, fg_color="transparent")
        self.frame_titulos.pack(side="left", fill="y", expand=True, padx=10, pady=12)
        self.lbl_titulo = ctk.CTkLabel(self.frame_titulos, text="Central de Automações RPA", font=ctk.CTkFont(size=20, weight="bold"), text_color="#FFFFFF", anchor="w")
        self.lbl_titulo.pack(anchor="w")
        self.lbl_subtitulo = ctk.CTkLabel(self.frame_titulos, text="Módulo de Integração e Cadastro Automatizado", font=ctk.CTkFont(size=12), text_color="#99F6E4", anchor="w")
        self.lbl_subtitulo.pack(anchor="w")

        self.frame_login = ctk.CTkFrame(self, fg_color=COR_CARD_BG, border_color=COR_BORDA, border_width=1, corner_radius=12)
        self.frame_login.pack(fill="x", padx=25, pady=(0, 10))
        self.lbl_login_info = ctk.CTkLabel(self.frame_login, text="Credenciais do Sistema", font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_TEXTO_TITULO)
        self.lbl_login_info.pack(anchor="w", padx=15, pady=(10, 4))
        self.frame_campos_login = ctk.CTkFrame(self.frame_login, fg_color="transparent")
        self.frame_campos_login.pack(fill="x", padx=15, pady=(0, 12))
        self.txt_usuario = ctk.CTkEntry(self.frame_campos_login, placeholder_text="E-mail de Login", fg_color=COR_INPUT_BG, border_color=COR_BORDA, text_color=COR_TEXTO_PADRAO, height=36)
        self.txt_usuario.pack(side="left", padx=(0, 10), expand=True, fill="x")
        self.txt_senha = ctk.CTkEntry(self.frame_campos_login, placeholder_text="Senha", show="*", fg_color=COR_INPUT_BG, border_color=COR_BORDA, text_color=COR_TEXTO_PADRAO, height=36)
        self.txt_senha.pack(side="left", expand=True, fill="x")

        self.frame_config = ctk.CTkFrame(self, fg_color=COR_CARD_BG, border_color=COR_BORDA, border_width=1, corner_radius=12)
        self.frame_config.pack(fill="x", padx=25, pady=(0, 10))
        self.frame_selecao = ctk.CTkFrame(self.frame_config, fg_color="transparent")
        self.frame_selecao.pack(fill="x", padx=15, pady=12)

        self.frame_col_robo = ctk.CTkFrame(self.frame_selecao, fg_color="transparent")
        self.frame_col_robo.pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.lbl_robo = ctk.CTkLabel(self.frame_col_robo, text="Módulo / Robô:", font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_TEXTO_TITULO)
        self.lbl_robo.pack(anchor="w", pady=(0, 4))
        self.combo_robos = ctk.CTkOptionMenu(
            self.frame_col_robo,
            values=[
                "Cadastro de Patrimônio (Equipamentos)",
                "Cadastro de Cardápios (Nutrição)",
                "Cadastro de Enfermarias e Leitos (Nutrição)",
                "Cadastro de Pacientes (Nutrição)"
            ],
            command=self.ao_trocar_robo, fg_color=COR_TEAL_MENU, button_color="#115E59", height=36
        )
        self.combo_robos.pack(fill="x")

        # Coluna especifica: Patrimonio
        self.frame_col_patrimonio = ctk.CTkFrame(self.frame_selecao, fg_color="transparent")
        self.lbl_unidade = ctk.CTkLabel(self.frame_col_patrimonio, text="Unidade (Local):", font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_TEXTO_TITULO)
        self.lbl_unidade.pack(anchor="w", pady=(0, 4))
        self.combo_unidades = ctk.CTkOptionMenu(self.frame_col_patrimonio, values=LISTA_UNIDADES, fg_color=COR_TEAL_MENU, button_color="#115E59", height=36)
        self.combo_unidades.pack(fill="x", pady=(0, 10))
        self.lbl_tipo_eq = ctk.CTkLabel(self.frame_col_patrimonio, text="Tipo (Patrimônio):", font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_TEXTO_TITULO)
        self.lbl_tipo_eq.pack(anchor="w", pady=(0, 4))
        self.combo_tipo_eq = ctk.CTkOptionMenu(self.frame_col_patrimonio, values=["Equipamento de TI", "Equipamento da manutenção de nutrição"], fg_color=COR_TEAL_MENU, button_color="#115E59", height=36)
        self.combo_tipo_eq.pack(fill="x")

        # Coluna especifica: Cardapios
        self.frame_col_nutricao = ctk.CTkFrame(self.frame_selecao, fg_color="transparent")
        self.lbl_categoria_dieta = ctk.CTkLabel(self.frame_col_nutricao, text="Categoria (Dietas):", font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_TEXTO_TITULO)
        self.lbl_categoria_dieta.pack(anchor="w", pady=(0, 4))
        self.combo_categoria_dieta = ctk.CTkOptionMenu(self.frame_col_nutricao, values=LISTA_CATEGORIAS_DIETA, fg_color=COR_TEAL_MENU, button_color="#115E59", height=36)
        self.combo_categoria_dieta.pack(fill="x", pady=(0, 10))

        # Coluna especifica: Enfermarias e Leitos
        self.frame_col_enf_leitos = ctk.CTkFrame(self.frame_selecao, fg_color="transparent")
        self.lbl_modo_enf_leitos = ctk.CTkLabel(self.frame_col_enf_leitos, text="O que cadastrar:", font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_TEXTO_TITULO)
        self.lbl_modo_enf_leitos.pack(anchor="w", pady=(0, 4))
        self.combo_modo_enf_leitos = ctk.CTkOptionMenu(self.frame_col_enf_leitos, values=LISTA_MODOS_ENF_LEITOS, fg_color=COR_TEAL_MENU, button_color="#115E59", height=36)
        self.combo_modo_enf_leitos.pack(fill="x", pady=(0, 10))

        # Coluna especifica: Pacientes
        self.frame_col_pacientes = ctk.CTkFrame(self.frame_selecao, fg_color="transparent")
        self.lbl_linha_inicial = ctk.CTkLabel(self.frame_col_pacientes, text="Iniciar a partir do paciente nº:", font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_TEXTO_TITULO)
        self.lbl_linha_inicial.pack(anchor="w", pady=(0, 4))
        self.txt_linha_inicial = ctk.CTkEntry(self.frame_col_pacientes, placeholder_text="1", fg_color=COR_INPUT_BG, border_color=COR_BORDA, text_color=COR_TEXTO_PADRAO, height=36)
        self.txt_linha_inicial.insert(0, "1")
        self.txt_linha_inicial.pack(fill="x", pady=(0, 10))

        self.frame_col_patrimonio.pack(side="left", expand=True, fill="x", padx=(5, 5))

        self.frame_dados = ctk.CTkFrame(self, fg_color=COR_CARD_BG, border_color=COR_BORDA, border_width=1, corner_radius=12)
        self.frame_dados.pack(fill="x", padx=25, pady=(0, 10))
        self.lbl_dados = ctk.CTkLabel(self.frame_dados, text="Dados de Entrada:", font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_TEXTO_TITULO)
        self.lbl_dados.pack(anchor="w", padx=15, pady=(10, 2))

        self.frame_exemplo = ctk.CTkFrame(self.frame_dados, fg_color="#F1F5F9", corner_radius=6)
        self.frame_exemplo.pack(fill="x", padx=15, pady=(0, 8))
        self.lbl_exemplo = ctk.CTkLabel(self.frame_exemplo, text=EXEMPLOS_FORMATO["Cadastro de Patrimônio (Equipamentos)"], font=ctk.CTkFont(family="Consolas", size=11), text_color=COR_TEXTO_MUTED, justify="left", anchor="w")
        self.lbl_exemplo.pack(fill="x", padx=10, pady=6)

        # Frame de upload PDF (Cardapios)
        self.frame_pdf = ctk.CTkFrame(self.frame_dados, fg_color="transparent")
        self.btn_selecionar_pdf = ctk.CTkButton(self.frame_pdf, text="Selecionar Arquivos PDF (1 ou mais)", font=ctk.CTkFont(size=14, weight="bold"), fg_color=COR_TEAL_MENU, hover_color="#115E59", height=40, command=self.selecionar_pdfs)
        self.btn_selecionar_pdf.pack(fill="x", padx=15, pady=(0, 5))
        self.lbl_pdf_selecionado = ctk.CTkLabel(self.frame_pdf, text="Nenhum arquivo selecionado.", font=ctk.CTkFont(size=11), text_color=COR_TEXTO_MUTED, justify="left")
        self.lbl_pdf_selecionado.pack(anchor="w", padx=20, pady=(0, 10))

        # Frame de upload Excel (Enfermarias/Leitos e Pacientes)
        self.frame_excel = ctk.CTkFrame(self.frame_dados, fg_color="transparent")
        self.btn_selecionar_excel = ctk.CTkButton(self.frame_excel, text="Selecionar Planilha Excel (.xlsx)", font=ctk.CTkFont(size=14, weight="bold"), fg_color=COR_TEAL_MENU, hover_color="#115E59", height=40, command=self.selecionar_excel)
        self.btn_selecionar_excel.pack(fill="x", padx=15, pady=(0, 5))
        self.lbl_excel_selecionado = ctk.CTkLabel(self.frame_excel, text="Nenhuma planilha selecionada.", font=ctk.CTkFont(size=11), text_color=COR_TEXTO_MUTED, justify="left")
        self.lbl_excel_selecionado.pack(anchor="w", padx=20, pady=(0, 10))

        self.txt_entrada = ctk.CTkTextbox(self.frame_dados, height=115, font=ctk.CTkFont(family="Consolas", size=12), fg_color=COR_INPUT_BG, border_color=COR_BORDA, border_width=1, text_color=COR_TEXTO_PADRAO)
        self.txt_entrada.pack(fill="x", padx=15, pady=(0, 12))

        self.btn_iniciar = ctk.CTkButton(self, text="Iniciar Cadastro Automático", font=ctk.CTkFont(size=15, weight="bold"), text_color="#FFFFFF", fg_color=COR_AZUL_BOTAO, hover_color=COR_AZUL_HOVER, height=42, corner_radius=8, command=self.iniciar_em_segundo_plano)
        self.btn_iniciar.pack(fill="x", padx=25, pady=(0, 10))

        self.frame_logs = ctk.CTkFrame(self, fg_color=COR_CARD_BG, border_color=COR_BORDA, border_width=1, corner_radius=12)
        self.frame_logs.pack(fill="both", expand=True, padx=25, pady=(0, 15))

        self.frame_log_header = ctk.CTkFrame(self.frame_logs, fg_color="transparent")
        self.frame_log_header.pack(fill="x", padx=15, pady=(10, 4))

        self.lbl_log = ctk.CTkLabel(self.frame_log_header, text="Progresso da Execução:", font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_TEXTO_TITULO)
        self.lbl_log.pack(side="left")

        self.btn_abrir_logs = ctk.CTkButton(self.frame_log_header, text="Abrir Pasta de Logs", font=ctk.CTkFont(size=11, weight="bold"), fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=COR_TEXTO_TITULO, height=26, width=130, command=self.abrir_pasta_logs)
        self.btn_abrir_logs.pack(side="right")

        self.txt_log = ctk.CTkTextbox(self.frame_logs, height=110, font=ctk.CTkFont(family="Consolas", size=11), fg_color=COR_INPUT_BG, border_color=COR_BORDA, border_width=1, text_color="#0369A1", state="disabled")
        self.txt_log.pack(fill="both", expand=True, padx=15, pady=(0, 12))

    def abrir_pasta_logs(self):
        if os.path.exists(self.pasta_logs):
            if sys.platform == "win32":
                os.startfile(self.pasta_logs)
            else:
                subprocess.Popen(["xdg-open", self.pasta_logs])

    def selecionar_pdfs(self):
        caminhos = filedialog.askopenfilenames(title="Selecione os PDFs dos Cardápios", filetypes=[("Arquivos PDF", "*.pdf")])
        if caminhos:
            self.caminhos_pdfs_selecionados = list(caminhos)
            qtd = len(self.caminhos_pdfs_selecionados)
            nomes = ", ".join([os.path.basename(c) for c in self.caminhos_pdfs_selecionados])
            if len(nomes) > 95:
                nomes = nomes[:92] + "..."
            self.lbl_pdf_selecionado.configure(text=f"{qtd} arquivo(s) na fila: {nomes}", text_color="#059669")

    def selecionar_excel(self):
        caminho = filedialog.askopenfilename(title="Selecione a Planilha Excel", filetypes=[("Planilhas Excel", "*.xlsx *.xls")])
        if caminho:
            self.caminho_excel_selecionado = caminho
            self.lbl_excel_selecionado.configure(text=f"Selecionado: {os.path.basename(caminho)}", text_color="#059669")

    def ao_trocar_robo(self, escolha):
        self.frame_col_patrimonio.pack_forget()
        self.frame_col_nutricao.pack_forget()
        self.frame_col_enf_leitos.pack_forget()
        self.frame_col_pacientes.pack_forget()
        self.frame_pdf.pack_forget()
        self.frame_excel.pack_forget()
        self.txt_entrada.pack_forget()

        if escolha == "Cadastro de Cardápios (Nutrição)":
            self.frame_col_nutricao.pack(side="left", expand=True, fill="x", padx=(5, 0))
            self.frame_pdf.pack(fill="x", expand=True)
            self.txt_entrada.pack(fill="x", padx=15, pady=(0, 12))
        elif escolha == "Cadastro de Enfermarias e Leitos (Nutrição)":
            self.frame_col_enf_leitos.pack(side="left", expand=True, fill="x", padx=(5, 0))
            self.frame_excel.pack(fill="x", expand=True)
        elif escolha == "Cadastro de Pacientes (Nutrição)":
            self.frame_col_pacientes.pack(side="left", expand=True, fill="x", padx=(5, 0))
            self.frame_excel.pack(fill="x", expand=True)
        else:
            self.frame_col_patrimonio.pack(side="left", expand=True, fill="x", padx=(5, 5))
            self.txt_entrada.pack(fill="x", padx=15, pady=(0, 12))

        if escolha in EXEMPLOS_FORMATO:
            self.lbl_exemplo.configure(text=EXEMPLOS_FORMATO[escolha])

    def iniciar_novo_arquivo_log(self, robo_nome):
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        if "Cardápios" in robo_nome:
            prefixo = "cardapios"
        elif "Enfermarias" in robo_nome:
            prefixo = "enfermarias_leitos"
        elif "Pacientes" in robo_nome:
            prefixo = "pacientes"
        else:
            prefixo = "patrimonio"
        nome_arquivo = f"log_{prefixo}_{timestamp}.txt"
        self.arquivo_log_atual = os.path.join(self.pasta_logs, nome_arquivo)
        with open(self.arquivo_log_atual, "w", encoding="utf-8") as f:
            f.write(f"=== INICIO DA EXECUCAO: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')} ===\n")
            f.write(f"Modulo: {robo_nome}\n")
            f.write("=" * 55 + "\n\n")

    def adicionar_log(self, mensagem):
        hora_atual = datetime.now().strftime("%H:%M:%S")
        linha_formatada = f"[{hora_atual}] {mensagem}"

        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", f"{linha_formatada}\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

        if self.arquivo_log_atual:
            try:
                with open(self.arquivo_log_atual, "a", encoding="utf-8") as f:
                    f.write(f"{linha_formatada}\n")
            except Exception:
                pass

    def iniciar_em_segundo_plano(self):
        usuario = self.txt_usuario.get().strip()
        senha = self.txt_senha.get().strip()
        unidade = self.combo_unidades.get()
        tipo_equipamento = self.combo_tipo_eq.get()
        categoria_dieta = self.combo_categoria_dieta.get()
        modo_enf_leitos = self.combo_modo_enf_leitos.get()
        linha_inicial = self.txt_linha_inicial.get().strip() or "1"
        robo_selecionado = self.combo_robos.get()
        texto = self.txt_entrada.get("1.0", "end").strip()

        if not usuario or not senha:
            self.adicionar_log("- Informe o e-mail e a senha de acesso antes de iniciar.")
            return

        if robo_selecionado == "Cadastro de Cardápios (Nutrição)":
            if not texto.lower().startswith("apagar card") and not self.caminhos_pdfs_selecionados:
                self.adicionar_log("- Selecione pelo menos um arquivo PDF antes de iniciar o cadastro.")
                return
        elif robo_selecionado in ["Cadastro de Enfermarias e Leitos (Nutrição)", "Cadastro de Pacientes (Nutrição)"]:
            if not self.caminho_excel_selecionado:
                self.adicionar_log("- Selecione a planilha Excel (.xlsx) antes de iniciar o cadastro.")
                return
        else:
            if not texto:
                self.adicionar_log("- Cole os dados na caixa de texto antes de iniciar.")
                return

        self.iniciar_novo_arquivo_log(robo_selecionado)
        self.adicionar_log(f"Arquivo de log criado em: {os.path.basename(self.arquivo_log_atual)}")
        self.btn_iniciar.configure(state="disabled", text="- Executando...")

        def tarefa():
            try:
                if robo_selecionado == "Cadastro de Patrimônio (Equipamentos)":
                    executar_bot_patrimonio(texto, self.adicionar_log, self.URL_SISTEMA, usuario, senha, unidade, tipo_equipamento_selecionado=tipo_equipamento)
                elif robo_selecionado == "Cadastro de Cardápios (Nutrição)":
                    executar_bot_cardapios(texto, self.caminhos_pdfs_selecionados, self.adicionar_log, self.URL_SISTEMA, usuario, senha, categoria_selecionada=categoria_dieta)
                elif robo_selecionado == "Cadastro de Enfermarias e Leitos (Nutrição)":
                    executar_bot_enfermarias_leitos(self.caminho_excel_selecionado, modo_enf_leitos, self.adicionar_log, self.URL_SISTEMA, usuario, senha)
                elif robo_selecionado == "Cadastro de Pacientes (Nutrição)":
                    executar_bot_pacientes(self.caminho_excel_selecionado, linha_inicial, self.adicionar_log, self.URL_SISTEMA, usuario, senha)
            except ValueError as ve:
                self.adicionar_log(f"- Erro: {ve}")
            except Exception as e:
                self.adicionar_log(f"- Erro durante a execucao: {e}")
            finally:
                self.btn_iniciar.configure(state="normal", text="Iniciar Cadastro Automático")

        threading.Thread(target=tarefa, daemon=True).start()


if __name__ == "__main__":
    app = CentralAutomacaoApp()
    app.mainloop()