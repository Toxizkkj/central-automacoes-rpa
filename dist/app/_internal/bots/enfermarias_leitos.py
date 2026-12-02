import os
from playwright.sync_api import sync_playwright

try:
    import openpyxl
except ImportError:
    openpyxl = None

ENFERMARIAS_PULADAS_PADRAO = {
    "NENHUMA",
    "500", "601", "602", "603", "606", "607", "608",
    "610", "611", "614", "615", "616", "617", "618",
    "619", "620", "621", "622", "623", "624", "625",
    "CORREDOR"
}

SEL_BTN_NOVA_ENF = "body > main > div.enf-cadastro > div.toolbar > button"
SEL_INPUT_ENF = "#f-enf-nome"
SEL_BTN_SALVAR = "#modalConfirmBtn"
SEL_BTN_CANCELAR = "#modalFooter > button.btn.btn-secondary"


def ler_dados_excel(excel_path, log_callback):
    if openpyxl is None:
        raise ValueError("Biblioteca 'openpyxl' não instalada. Rode: pip install openpyxl")

    wb = openpyxl.load_workbook(excel_path, data_only=True)

    if "Enfermarias" not in wb.sheetnames or "Enfermaria x Leitos" not in wb.sheetnames:
        raise ValueError("A planilha precisa conter as abas 'Enfermarias' e 'Enfermaria x Leitos'.")

    ws_enf = wb["Enfermarias"]
    headers_enf = [str(c.value).strip() if c.value is not None else "" for c in ws_enf[1]]
    idx_nome_enf = headers_enf.index("Enfermaria")

    enfermarias_unicas = []
    vistos_enf = set()

    for row in ws_enf.iter_rows(min_row=2, values_only=True):
        val = row[idx_nome_enf]
        if val is None:
            continue
        nome = str(val).strip()
        if not nome or nome.upper() == "NENHUMA":
            continue
        chave = nome.upper()
        if chave not in vistos_enf:
            vistos_enf.add(chave)
            enfermarias_unicas.append(nome)

    ws_leitos = wb["Enfermaria x Leitos"]
    headers_leitos = [str(c.value).strip() if c.value is not None else "" for c in ws_leitos[1]]
    idx_enf_l = headers_leitos.index("Enfermaria")
    idx_lista_l = headers_leitos.index("Leitos")

    mapa_enfermaria_leitos = {}
    ordem_enf_leitos = []

    for row in ws_leitos.iter_rows(min_row=2, values_only=True):
        val_enf = row[idx_enf_l]
        val_leitos = row[idx_lista_l]

        if val_enf is None:
            continue
        nome_enf = str(val_enf).strip()
        if not nome_enf or nome_enf.upper() == "NENHUMA":
            continue

        if nome_enf not in mapa_enfermaria_leitos:
            mapa_enfermaria_leitos[nome_enf] = []
            ordem_enf_leitos.append(nome_enf)

        if val_leitos is not None and str(val_leitos).strip() != "":
            partes = [p.strip() for p in str(val_leitos).split(",") if p.strip()]
            for leito in partes:
                if leito.upper() != "NENHUM" and leito not in mapa_enfermaria_leitos[nome_enf]:
                    mapa_enfermaria_leitos[nome_enf].append(leito)

    lista_relacao = [(enf, mapa_enfermaria_leitos[enf]) for enf in ordem_enf_leitos if mapa_enfermaria_leitos[enf]]

    log_callback(f"- Planilha lida: {len(enfermarias_unicas)} enfermarias e {len(lista_relacao)} enfermarias com leitos.")
    return enfermarias_unicas, lista_relacao


def executar_bot_enfermarias_leitos(excel_path, modo_execucao, log_callback, url, usuario, senha):
    if not excel_path or not os.path.exists(excel_path):
        raise ValueError("Planilha Excel não selecionada ou não encontrada.")

    enfermarias_lista, relacao_leitos = ler_dados_excel(excel_path, log_callback)

    fazer_enfermarias = modo_execucao in ["Enfermarias e Leitos (Completo)", "Apenas Enfermarias"]
    fazer_leitos = modo_execucao in ["Enfermarias e Leitos (Completo)", "Apenas Leitos"]

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=False, channel="chrome")
        except Exception:
            browser = p.chromium.launch(headless=False)

        page = browser.new_page()
        page.on("dialog", lambda dialog: dialog.accept())

        log_callback("Efetuando login no sistema...")
        page.goto(url)
        page.fill('input[type="email"], input[name="email"], #email', usuario)
        page.fill('input[type="password"], input[name="password"], #senha', senha)
        page.click("button:has-text('Entrar'), button[type='submit']")
        page.wait_for_load_state("networkidle")

        try:
            btn_pend = page.locator("#modal-pendencias > div > div.portal-actions > button, button:has-text('Fechar')")
            if btn_pend.is_visible(timeout=3000):
                btn_pend.click()
                page.wait_for_timeout(300)
        except Exception:
            pass

        try:
            page.wait_for_selector("body > section > div > a.system-link.nutricao", timeout=4000)
            page.click("body > section > div > a.system-link.nutricao")
            page.wait_for_load_state("networkidle")
        except Exception:
            pass

        try:
            page.click("#appSidebar > ul > li:nth-child(5) > a", timeout=4000)
            page.wait_for_timeout(300)
        except Exception:
            log_callback("- Erro de navegação: não encontrou o menu Cadastro.")
            browser.close()
            return

        # ======================================================================
        # FASE 1: CADASTRAR TODAS AS ENFERMARIAS PRIMEIRO
        # ======================================================================
        if fazer_enfermarias:
            log_callback("FASE 1: Acessando Cadastro de Enfermarias...")
            page.click("#cadastro-submenu > li:nth-child(3) > a")
            page.wait_for_load_state("networkidle")
            page.wait_for_selector(SEL_BTN_NOVA_ENF, state="visible", timeout=20000)

            cadastradas = 0
            puladas = 0

            for nome_enf in enfermarias_lista:
                if nome_enf.strip().upper() in ENFERMARIAS_PULADAS_PADRAO:
                    puladas += 1
                    continue

                try:
                    # Garante que a tela estabilizou antes de clicar em Nova Enfermaria
                    page.wait_for_load_state("networkidle")
                    page.wait_for_selector(SEL_BTN_NOVA_ENF, state="visible", timeout=10000)

                    # Verifica na tabela visivel se ja esta cadastrada para pular rapido
                    ja_existe = page.locator("table tbody tr td:first-child").filter(
                        has_text=f"{nome_enf}"
                    ).all_inner_texts()
                    if any(t.strip().upper() == nome_enf.strip().upper() for t in ja_existe):
                        puladas += 1
                        log_callback(f" > Enfermaria [{nome_enf}] já existe na lista. Pulando.")
                        continue

                    # Clica exclusivamente no botao Nova Enfermaria
                    page.click(SEL_BTN_NOVA_ENF, timeout=5000)
                    page.wait_for_selector(SEL_INPUT_ENF, state="visible", timeout=5000)

                    page.fill(SEL_INPUT_ENF, "")
                    page.fill(SEL_INPUT_ENF, nome_enf)
                    page.wait_for_timeout(100)

                    # Salva e aguarda a navegacao/reload terminar
                    page.click(SEL_BTN_SALVAR, timeout=5000)
                    page.wait_for_timeout(500)
                    page.wait_for_load_state("networkidle")

                    # Se o modal ainda estiver aberto (ex: ja existe no banco), clica em Cancelar
                    if page.locator(SEL_INPUT_ENF).is_visible():
                        log_callback(f" > Enfermaria [{nome_enf}] já cadastrada. Clicando em Cancelar...")
                        page.click(SEL_BTN_CANCELAR, timeout=3000)
                        page.wait_for_selector(SEL_INPUT_ENF, state="hidden", timeout=3000)
                        puladas += 1
                    else:
                        cadastradas += 1
                        log_callback(f" > Enfermaria cadastrada: [{nome_enf}]")

                except Exception as e:
                    log_callback(f" - Erro na enfermaria [{nome_enf}]: {e}")
                    try:
                        if page.locator(SEL_BTN_CANCELAR).is_visible():
                            page.click(SEL_BTN_CANCELAR, timeout=2000)
                    except Exception:
                        pass

            log_callback(f"- FASE 1 concluída: {cadastradas} enfermarias cadastradas ({puladas} puladas).")

        # ======================================================================
        # FASE 2: CADASTRAR OS LEITOS VINCULADOS A CADA ENFERMARIA
        # ======================================================================
        if fazer_leitos:
            log_callback("FASE 2: Acessando Cadastro de Leitos...")
            page.click("#cadastro-submenu > li:nth-child(4) > a")
            page.wait_for_load_state("networkidle")
            page.wait_for_selector("#buscaEnfermaria", state="visible", timeout=20000)

            js_selecionar_enfermaria_exata = """(nomeAlvo) => {
                const alvo = nomeAlvo.trim().toUpperCase();
                const tables = document.querySelectorAll('table');
                if (tables.length === 0) return false;
                const rows = tables[0].querySelectorAll('tbody tr');
                for (let row of rows) {
                    if (!row.cells || row.cells.length === 0) continue;
                    if (row.offsetParent === null) continue;
                    const textoCol0 = row.cells[0].innerText.trim().toUpperCase();
                    if (textoCol0 === alvo) {
                        row.scrollIntoView({ block: 'nearest' });
                        row.click();
                        return true;
                    }
                }
                return false;
            }"""

            js_leito_ja_existe = """(nomeLeitoAlvo) => {
                const alvo = nomeLeitoAlvo.trim().toUpperCase();
                const tables = document.querySelectorAll('table');
                if (tables.length < 2) return false;
                const rows = tables[1].querySelectorAll('tbody tr');
                for (let row of rows) {
                    if (!row.cells || row.cells.length < 2) continue;
                    const nomeCol1 = row.cells[1].innerText.trim().toUpperCase();
                    if (nomeCol1 === alvo) return true;
                }
                return false;
            }"""

            total_leitos_cadastrados = 0

            for nome_enf, lista_leitos in relacao_leitos:
                log_callback(f"Processando Enfermaria [{nome_enf}] ({len(lista_leitos)} leito(s))...")

                page.wait_for_load_state("networkidle")
                page.fill("#buscaEnfermaria", "")
                page.wait_for_timeout(100)
                page.fill("#buscaEnfermaria", nome_enf)
                page.wait_for_timeout(450)

                selecionou = page.evaluate(js_selecionar_enfermaria_exata, nome_enf)
                if not selecionou:
                    log_callback(f" - Aviso: Enfermaria [{nome_enf}] não encontrada na lista de Leitos. Pulando.")
                    continue

                page.wait_for_timeout(400)

                for nome_leito in lista_leitos:
                    leito_str = str(nome_leito).strip()

                    if page.evaluate(js_leito_ja_existe, leito_str):
                        log_callback(f"   > Leito [{leito_str}] já existe em [{nome_enf}]. Pulando.")
                        continue

                    try:
                        page.click("#btnNovoLeito", timeout=5000)
                        page.wait_for_selector("#f-leito-nome", state="visible", timeout=5000)

                        page.click("#f-leito-nome")
                        page.fill("#f-leito-nome", "")
                        page.fill("#f-leito-nome", leito_str)
                        page.wait_for_timeout(100)

                        page.click(SEL_BTN_SALVAR, timeout=5000)
                        page.wait_for_timeout(500)
                        page.wait_for_load_state("networkidle")

                        if page.locator("#f-leito-nome").is_visible():
                            log_callback(f"   > Leito [{leito_str}] já existe. Clicando em Cancelar...")
                            page.click(SEL_BTN_CANCELAR, timeout=3000)
                            page.wait_for_selector("#f-leito-nome", state="hidden", timeout=3000)
                        else:
                            total_leitos_cadastrados += 1
                            log_callback(f"   > Leito [{leito_str}] vinculado à enfermaria [{nome_enf}]")

                    except Exception as e:
                        log_callback(f"   - Erro ao cadastrar leito [{leito_str}] em [{nome_enf}]: {e}")
                        try:
                            if page.locator(SEL_BTN_CANCELAR).is_visible():
                                page.click(SEL_BTN_CANCELAR, timeout=2000)
                        except Exception:
                            pass

            log_callback(f"- FASE 2 concluída: {total_leitos_cadastrados} leitos cadastrados no total.")

        log_callback("- Execução finalizada com sucesso!")
        browser.close()