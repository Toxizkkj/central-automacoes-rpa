import os
import re
import unicodedata
from datetime import datetime
from playwright.sync_api import sync_playwright

try:
    import openpyxl
except ImportError:
    openpyxl = None

SEL_MENU_PACIENTES = "#cadastro-submenu > li:nth-child(1) > a"
SEL_BTN_NOVO_PACIENTE = "body > main > div.paciente-cadastro > div.toolbar > button"

SEL_ADMISSAO = "#f-admissao"
SEL_PRONTUARIO = "#f-prontuario"
SEL_NOME = "#f-nome"
SEL_NASCIMENTO = "#f-nasc"
SEL_IDADE = "#f-idade"
SEL_LEITO = "#f-leito"
SEL_DIAGNOSTICO = "#f-diagnostico"
SEL_OBSERVACOES = "#f-observacoes"

SEL_BTN_SALVAR = "#modalConfirmBtn"
SEL_BTN_CANCELAR = "#modalFooter > button.btn.btn-secondary"
SEL_BTN_CANCELAR_ACOMPANHANTE = "#modalBody > div > button.btn.btn-secondary"


def normalizar_texto(texto):
    if not texto:
        return ""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", str(texto))
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


def formatar_data_iso(valor):
    if valor is None:
        return ""
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d")
    s = str(valor).strip()
    if not s or s.lower() == "nan":
        return ""
    m_br = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", s)
    if m_br:
        return f"{m_br.group(3)}-{m_br.group(2)}-{m_br.group(1)}"
    m_iso = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if m_iso:
        return m_iso.group(1)
    return ""


def mapear_dieta_sistema(dieta_bruta):
    if not dieta_bruta:
        return ""
    texto = str(dieta_bruta).strip()
    if not texto or texto.lower() == "nan":
        return ""

    partes = [p.strip() for p in texto.split(";") if p.strip()]
    trecho_escolhido = partes[0]
    for p in partes:
        if "ALMO" in p.upper():
            trecho_escolhido = p
            break

    limpo = re.sub(r"\([^)]*\)", "", trecho_escolhido).strip()
    limpo_norm = normalizar_texto(limpo)

    if not limpo_norm or limpo_norm in ["zero", "dieta zero", "jejum", "suspensa"]:
        return ""

    if "liquida" in limpo_norm or "liquid" in limpo_norm:
        if "residuo" in limpo_norm or "s/r" in limpo_norm or "sem residuo" in limpo_norm:
            return "Líquida S/resíduos"
        return "Líquida completa"

    if "semi-liquida" in limpo_norm or "semiliquida" in limpo_norm or "semi-liq" in limpo_norm:
        return "Semilíquida"

    if "pastosa" in limpo_norm:
        return "Pastosa"

    if "constipante" in limpo_norm:
        return "B/P Constipante"

    if "branda" in limpo_norm or "normal" in limpo_norm:
        if "renal" in limpo_norm:
            return "Branda renal"
        if "diabetes" in limpo_norm or " db" in limpo_norm:
            return "Branda DB"
        if "laxativa" in limpo_norm or "+ res" in limpo_norm or "mais residuo" in limpo_norm:
            return "Branda laxativa"
        if "gordura" in limpo_norm or "gorsura" in limpo_norm or "s/g" in limpo_norm:
            return "Branda S/ gordura"
        if "residuo" in limpo_norm or "s/r" in limpo_norm:
            return "Branda S/ resíduos"
        if "lactose" in limpo_norm:
            return "Branda sem lactose"
        if "gluten" in limpo_norm:
            return "Branda sem glúten"
        return "Branda"

    fallback = re.sub(r"(?i)^dieta\s+", "", limpo).strip()
    fallback = re.sub(r"(?i)\s+paciente$", "", fallback).strip()
    return fallback


def ler_pacientes_excel(excel_path, log_callback):
    if openpyxl is None:
        raise ValueError("Biblioteca 'openpyxl' nao instalada. Rode: pip install openpyxl")

    wb = openpyxl.load_workbook(excel_path, data_only=True)
    aba = "Pacientes" if "Pacientes" in wb.sheetnames else wb.sheetnames[0]
    ws = wb[aba]

    headers = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]

    def idx_col(nome_esperado):
        for i, h in enumerate(headers):
            if normalizar_texto(h) == normalizar_texto(nome_esperado):
                return i
        return -1

    i_nome = idx_col("Nome do paciente")
    i_adm = idx_col("Data de admissão")
    i_pront = idx_col("Prontuário")
    i_nasc = idx_col("Data de nascimento")
    i_idade = idx_col("Idade")
    i_clinica = idx_col("Clínica")
    i_enf = idx_col("Enfermaria")
    i_leito = idx_col("Leito")
    i_dieta = idx_col("Dieta")
    i_diag = idx_col("Diagnóstico")
    i_obs = idx_col("Observações")
    i_form = idx_col("Fórmulas / suplementos")

    if i_nome == -1:
        raise ValueError("Coluna 'Nome do paciente' nao encontrada na planilha.")

    pacientes = []

    for linha_excel, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        raw_nome = row[i_nome] if i_nome < len(row) else None
        nome = str(raw_nome).strip() if raw_nome is not None else ""

        if not nome or set(nome) == {"?"}:
            continue

        def get_str(idx):
            if idx == -1 or idx >= len(row) or row[idx] is None:
                return ""
            val = str(row[idx]).strip()
            return "" if val.lower() == "nan" else val

        idade_raw = row[i_idade] if (i_idade != -1 and i_idade < len(row)) else None
        idade_str = ""
        if idade_raw is not None and str(idade_raw).strip() != "":
            try:
                idade_str = str(int(float(idade_raw)))
            except ValueError:
                idade_str = str(idade_raw).strip()

        clinica = get_str(i_clinica)
        enfermaria = get_str(i_enf)
        leito = get_str(i_leito)

        if enfermaria.upper() == "NENHUMA":
            enfermaria = ""
        if leito.upper() == "NENHUM":
            leito = ""

        obs = get_str(i_obs)
        formulas = get_str(i_form)
        if formulas:
            obs = f"{obs} | Formulas/Suplementos: {formulas}".strip(" |")

        pacientes.append({
            "linha_excel": linha_excel,
            "admissao": formatar_data_iso(row[i_adm] if i_adm != -1 else None),
            "prontuario": get_str(i_pront),
            "nome": nome,
            "nascimento": formatar_data_iso(row[i_nasc] if i_nasc != -1 else None),
            "idade": idade_str,
            "clinica": clinica,
            "enfermaria": enfermaria,
            "leito": leito,
            "dieta": mapear_dieta_sistema(get_str(i_dieta)),
            "diagnostico": get_str(i_diag),
            "observacoes": obs
        })

    log_callback(f"- Planilha lida: {len(pacientes)} pacientes validos na fila.")
    return pacientes


def preencher_data_seguro(page, seletor, data_iso):
    if not data_iso:
        return
    try:
        page.fill(seletor, data_iso, timeout=2000)
    except Exception:
        pass


def preencher_idade_seguro(page, idade_str):
    """So preenche #f-idade se o sistema nao tiver calculado automaticamente via Data de Nascimento."""
    if not idade_str:
        return
    page.evaluate(
        """({sel, val}) => {
            const el = document.querySelector(sel);
            if (!el) return;
            if (!el.value && !el.readOnly && !el.disabled) {
                el.value = val;
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }""",
        {"sel": SEL_IDADE, "val": idade_str}
    )


def aguardar_opcoes_enfermaria(page, timeout_ms=2500):
    passos = max(1, timeout_ms // 150)
    for _ in range(passos):
        try:
            pronto = page.evaluate(
                """() => {
                    const labels = document.querySelectorAll('#modalBody label, label');
                    for (let lbl of labels) {
                        const t = (lbl.innerText || '').toLowerCase();
                        if (t.includes('enfermaria') && lbl.parentElement) {
                            const sel = lbl.parentElement.querySelector('select');
                            if (sel && !sel.disabled && sel.options.length > 1) {
                                return true;
                            }
                        }
                    }
                    const byId = document.querySelector('#f-enfermaria');
                    if (byId && byId.tagName === 'SELECT' && !byId.disabled && byId.options.length > 1) {
                        return true;
                    }
                    return false;
                }"""
            )
            if pronto:
                return True
        except Exception:
            pass
        page.wait_for_timeout(150)
    return False


def selecionar_dropdown_nativo(page, ids_possiveis, label_texto, valor_desejado, permitir_parcial=False):
    if not valor_desejado:
        return False

    selecionou = page.evaluate(
        r"""({ids, labelAlvo, termo, parcial}) => {
            const norm = (s) => s ? s.normalize('NFD').replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ").trim().toLowerCase() : "";
            const alvo = norm(termo);
            const lblNorm = norm(labelAlvo);

            let selectEl = null;

            for (let idSel of ids) {
                const el = document.querySelector(idSel);
                if (el && el.tagName === 'SELECT') {
                    selectEl = el;
                    break;
                }
            }

            if (!selectEl) {
                const labels = document.querySelectorAll('#modalBody label, label');
                for (let lbl of labels) {
                    if (norm(lbl.innerText).includes(lblNorm)) {
                        const grupo = lbl.parentElement;
                        if (grupo) {
                            const s = grupo.querySelector('select');
                            if (s) {
                                selectEl = s;
                                break;
                            }
                        }
                    }
                }
            }

            if (!selectEl || selectEl.disabled) return false;

            let melhorParcial = null;

            for (let opt of selectEl.options) {
                const txt = norm(opt.text);
                const valNorm = norm(opt.value);
                if (!txt || txt.startsWith('selecione') || txt === 'sexo' || !valNorm) continue;

                if (txt === alvo) {
                    selectEl.value = opt.value;
                    selectEl.dispatchEvent(new Event('change', { bubbles: true }));
                    selectEl.dispatchEvent(new Event('input', { bubbles: true }));
                    return true;
                }
                if (parcial && !melhorParcial && (txt.includes(alvo) || alvo.includes(txt))) {
                    melhorParcial = opt;
                }
            }

            if (melhorParcial) {
                selectEl.value = melhorParcial.value;
                selectEl.dispatchEvent(new Event('change', { bubbles: true }));
                selectEl.dispatchEvent(new Event('input', { bubbles: true }));
                return true;
            }

            return false;
        }""",
        {
            "ids": ids_possiveis,
            "labelAlvo": label_texto,
            "termo": valor_desejado,
            "parcial": permitir_parcial
        }
    )

    page.wait_for_timeout(100)
    return bool(selecionou)


def fechar_modais_abertos(page):
    try:
        btn_acomp = page.locator(SEL_BTN_CANCELAR_ACOMPANHANTE).first
        if btn_acomp.is_visible():
            btn_acomp.click(force=True, timeout=2000)
            page.wait_for_timeout(200)
    except Exception:
        pass

    try:
        btn_canc = page.locator(SEL_BTN_CANCELAR).first
        if btn_canc.is_visible():
            btn_canc.click(force=True, timeout=2000)
            page.wait_for_timeout(200)
    except Exception:
        pass


def executar_bot_pacientes(excel_path, linha_inicial, log_callback, url, usuario, senha):
    if not excel_path or not os.path.exists(excel_path):
        raise ValueError("Planilha Excel de pacientes nao selecionada ou nao encontrada.")

    pacientes = ler_pacientes_excel(excel_path, log_callback)

    try:
        inicio_idx = max(1, int(linha_inicial)) - 1
    except Exception:
        inicio_idx = 0

    if inicio_idx > 0:
        pacientes = pacientes[inicio_idx:]
        log_callback(f"- Iniciando a partir do registro valido #{inicio_idx + 1} ({len(pacientes)} restantes).")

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
            log_callback("- Erro de navegacao: nao encontrou o menu Cadastro.")
            browser.close()
            return

        log_callback("Acessando Cadastro de Pacientes...")
        page.click(SEL_MENU_PACIENTES)
        page.wait_for_load_state("networkidle")
        page.wait_for_selector(SEL_BTN_NOVO_PACIENTE, state="visible", timeout=20000)

        cadastrados = 0
        total = len(pacientes)

        for idx, pac in enumerate(pacientes, start=1):
            nome = pac["nome"]
            pront = pac["prontuario"]
            linha_ex = pac["linha_excel"]

            try:
                # Aguarda qualquer reload pendente da operacao anterior estabilizar
                page.wait_for_load_state("networkidle")
                fechar_modais_abertos(page)
                page.wait_for_selector(SEL_NOME, state="hidden", timeout=5000)
                page.wait_for_selector(SEL_BTN_NOVO_PACIENTE, state="visible", timeout=8000)

                page.click(SEL_BTN_NOVO_PACIENTE, timeout=5000)
                page.wait_for_selector(SEL_NOME, state="visible", timeout=5000)
                page.wait_for_timeout(150)

                if pac["admissao"]:
                    preencher_data_seguro(page, SEL_ADMISSAO, pac["admissao"])

                if pront:
                    page.fill(SEL_PRONTUARIO, pront, timeout=4000)

                page.fill(SEL_NOME, nome, timeout=4000)

                if pac["nascimento"]:
                    preencher_data_seguro(page, SEL_NASCIMENTO, pac["nascimento"])

                preencher_idade_seguro(page, pac["idade"])

                # 1. Clinica primeiro
                clinica_ok = False
                if pac["clinica"]:
                    clinica_ok = selecionar_dropdown_nativo(
                        page,
                        ["#f-clinica", "#f-clinica-busca", "select[name*='clinica']"],
                        "Clínica",
                        pac["clinica"],
                        permitir_parcial=True
                    )
                    if clinica_ok:
                        aguardar_opcoes_enfermaria(page, timeout_ms=2500)

                # 2. Enfermaria depois da clinica
                if clinica_ok and pac["enfermaria"]:
                    selecionar_dropdown_nativo(
                        page,
                        ["#f-enfermaria", "#f-enfermaria-busca", "select[name*='enfermaria']"],
                        "Enfermaria",
                        pac["enfermaria"],
                        permitir_parcial=False
                    )

                if pac["leito"]:
                    page.fill(SEL_LEITO, pac["leito"], timeout=4000)

                if pac["dieta"]:
                    selecionar_dropdown_nativo(
                        page,
                        ["#f-dieta", "#f-dieta-busca", "select[name*='dieta']"],
                        "Dieta",
                        pac["dieta"],
                        permitir_parcial=True
                    )

                if pac["diagnostico"]:
                    page.fill(SEL_DIAGNOSTICO, pac["diagnostico"], timeout=4000)

                if pac["observacoes"]:
                    page.fill(SEL_OBSERVACOES, pac["observacoes"], timeout=4000)

                page.wait_for_timeout(100)

                page.click(SEL_BTN_SALVAR, timeout=5000)
                page.wait_for_timeout(400)
                page.wait_for_load_state("networkidle")

                # Cancela sempre a pergunta de adicionar acompanhante apos salvar e espera o reload terminar
                btn_cancelar_acomp = page.locator(SEL_BTN_CANCELAR_ACOMPANHANTE).first
                try:
                    if btn_cancelar_acomp.is_visible(timeout=1500):
                        btn_cancelar_acomp.click(timeout=3000)
                        page.wait_for_timeout(500)
                        page.wait_for_load_state("networkidle")
                        cadastrados += 1
                        log_callback(f"[{idx}/{total} | Linha {linha_ex}] Cadastrado: {nome}")
                        continue
                except Exception:
                    pass

                if page.locator(SEL_NOME).is_visible():
                    fechar_modais_abertos(page)
                else:
                    page.wait_for_timeout(400)
                    page.wait_for_load_state("networkidle")
                    cadastrados += 1
                    log_callback(f"[{idx}/{total} | Linha {linha_ex}] Cadastrado: {nome}")

            except Exception as e:
                erro_msg = str(e)
                if "closed" in erro_msg.lower():
                    log_callback("- Execucao interrompida: navegador fechado.")
                    break

                erro_principal = erro_msg.splitlines()[0]
                log_callback(f"- Erro principal na linha {linha_ex} ({nome}): {erro_principal}")
                try:
                    page.wait_for_load_state("networkidle")
                    fechar_modais_abertos(page)
                except Exception:
                    pass

        log_callback(f"- Execucao finalizada: {cadastrados} pacientes cadastrados nesta sessao.")
        try:
            browser.close()
        except Exception:
            pass